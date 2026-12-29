#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Host-side safe patch applier / rollback for Stage/Animation/ContactMotion patches.

Default is --dry-run (no writes). --apply requires exact pre_sha256 match for every target,
backs up original bytes under Stage/Animation/ContactMotion/Backups/<stamp>/ first, writes the expected
copy, and verifies post_sha256. --rollback restores from a backup ledger after post_sha256 check.
--sandbox <root> applies/rolls back against a copied tree under Stage/Animation/ContactMotion for drills.

This script NEVER runs UE, never touches Tools/OpenEditor.ps1, and never modifies other Stage dirs.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
PATCHES = STAGE / "Patches"
MANIFEST = PATCHES / "rollback_manifest.json"


def now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Safe patch/rollback for Stage/Animation/ContactMotion")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="check only (default)")
    g.add_argument("--apply", action="store_true", help="backup + apply expected files")
    g.add_argument("--rollback", default="", help="backup dir to restore from")
    ap.add_argument("--sandbox", default="", help="optional copied repo root for drill (relative to Stage/Animation/ContactMotion or absolute)")
    ap.add_argument("--backup-dir", default="", help="backup dir override (for sandbox drills)")
    ap.add_argument("--force-rollback", action="store_true")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    root = pathlib.Path(args.sandbox) if args.sandbox else REPO
    if args.sandbox and not root.is_absolute():
        root = STAGE / root
    if args.sandbox:
        try:
            root.resolve().relative_to(STAGE.resolve())
        except Exception:
            raise SystemExit("sandbox root must be inside Stage/Animation/ContactMotion")

    if args.rollback:
        bdir = pathlib.Path(args.rollback)
        if not bdir.is_absolute():
            bdir = STAGE / bdir
        ledger_path = bdir / "ledger.json"
        if not ledger_path.exists():
            raise SystemExit("missing backup ledger: %s" % ledger_path)
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        report: Dict[str, Any] = {"mode": "rollback", "at": now(), "backup_dir": str(bdir),
                                  "ok": False, "restored": [], "errors": []}
        for rec in ledger.get("files", []):
            rel = rec["target"]
            cur = root / rel
            bak = bdir / rec["backup_rel"]
            if not cur.exists() or not bak.exists():
                report["errors"].append("missing current/backup for %s" % rel)
                continue
            if not args.force_rollback and sha(cur) != rec["post_sha256"]:
                report["errors"].append("current hash differs from applied post_sha256 for %s; refusing" % rel)
                continue
            cur.write_bytes(bak.read_bytes())
            got = sha(cur)
            if got != rec["pre_sha256"]:
                report["errors"].append("restored hash mismatch for %s: %s" % (rel, got))
            else:
                report["restored"].append({"target": rel, "sha256": got})
        report["ok"] = not report["errors"]
        out = bdir / "rollback_report.json"
        write_json(out, report)
        print(json.dumps({"ok": report["ok"], "restored": len(report["restored"]), "errors": report["errors"], "report": str(out)}, ensure_ascii=False, indent=1))
        return 0 if report["ok"] else 1

    # dry-run / apply
    mode = "apply" if args.apply else "dry-run"
    report = {"mode": mode, "at": now(), "root": str(root), "ok": False, "planned": [], "applied": [], "errors": []}
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = pathlib.Path(args.backup_dir) if args.backup_dir else (STAGE / "Backups" / stamp)
    if not bdir.is_absolute():
        bdir = STAGE / bdir
    # preflight all targets before writing anything
    checks = []
    for rec in manifest["files"]:
        rel = rec["target"]
        cur = root / rel
        exp = STAGE / rec["expected"]
        c = {"target": rel, "current_exists": cur.exists(), "expected_exists": exp.exists()}
        c["current_sha256"] = sha(cur) if cur.exists() else None
        c["expected_sha256"] = sha(exp) if exp.exists() else None
        c["pre_ok"] = c["current_sha256"] == rec["pre_sha256"]
        c["expected_ok"] = c["expected_sha256"] == rec["post_sha256"]
        checks.append((rec, cur, exp, c))
        report["planned"].append(c)
        if not (c["pre_ok"] and c["expected_ok"]):
            report["errors"].append("precondition failed for %s (current/pre or expected/post mismatch)" % rel)
    if args.apply and not report["errors"]:
        bdir.mkdir(parents=True, exist_ok=True)
        ledger = {"schema": 1, "kind": "contact_motion_backup_ledger", "created_at": now(), "root": str(root), "files": []}
        for rec, cur, exp, c in checks:
            rel = rec["target"]
            bak = bdir / rel
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cur, bak)
            bak_sha = sha(bak)
            if bak_sha != rec["pre_sha256"]:
                report["errors"].append("backup hash mismatch for " + rel)
                break
            cur.write_bytes(exp.read_bytes())
            got = sha(cur)
            if got != rec["post_sha256"]:
                report["errors"].append("post-apply hash mismatch for " + rel)
                break
            ledger["files"].append({"target": rel, "backup_rel": rel, "pre_sha256": rec["pre_sha256"],
                                    "post_sha256": rec["post_sha256"], "backup_sha256": bak_sha})
            report["applied"].append({"target": rel, "sha256": got})
        write_json(bdir / "ledger.json", ledger)
        report["backup_dir"] = str(bdir)
    report["ok"] = not report["errors"] and (mode == "dry-run" or len(report["applied"]) == len(manifest["files"]))
    out_path = (STAGE / "Reports" / ("patch_%s.json" % mode)) if not args.sandbox else (bdir.parent / ("patch_%s_%s.json" % (mode, bdir.name)))
    if mode == "dry-run" and not args.sandbox:
        write_json(out_path, report)
    print(json.dumps({"ok": report["ok"], "mode": mode, "planned": len(report["planned"]),
                      "applied": len(report["applied"]), "errors": report["errors"],
                      "report": str(out_path)}, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
