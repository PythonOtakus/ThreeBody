#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add-only installer for the 10 extra GASP source copies used by the GaitStudio extension retarget.

Copies Stage/Animation/GaitStudio/StagedContent/<staged_rel> to <repo>/Content/<staged_rel>, exactly like
Stage/Animation/MotionTransfer/Tools/install_assets.py does for its own selected clips. These copies are
temporary inputs for MotionTransfer's official ue_ik_retarget.run_apply(manifest_path=...); that
tool deletes them again after retargeting (manifest clips + staged_rel). If retarget is not run
or fails before cleanup, --restore removes only this installer's created files.

Default is dry-run. --apply writes files + ledger under Stage/Animation/GaitStudio/Backups/. Refuses any
conflicting existing file unless its sha256 already matches (idempotent). Supports --repo-root
for offline sandbox verification. Never writes outside <repo>/Content and Stage/Animation/GaitStudio/Backups.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
from typing import Any, Dict, List

STAGE = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_REPO = STAGE.parents[2]
MANIFEST = STAGE / "Selection" / "gait_extra_manifest.json"
BACKUPS = STAGE / "Backups"


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_json(p: pathlib.Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def cmd_install(repo: pathlib.Path, apply: bool, backup_root_dir: pathlib.Path) -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: List[str] = []
    actions: List[Dict[str, Any]] = []
    for c in manifest["clips"]:
        rel = c["staged_rel"]
        src = STAGE / "StagedContent" / rel
        dst = repo / "Content" / rel
        if not src.exists():
            errors.append(f"staged source missing: {src}")
            continue
        ssha = sha(src)
        if ssha != c["sha256"]:
            errors.append(f"staged source hash mismatch: {rel}")
            continue
        exists = dst.exists()
        if exists:
            dsha = sha(dst)
            if dsha != ssha:
                errors.append(f"conflict: existing Content file differs: Content/{rel}")
                continue
            action = "noop_identical"
        else:
            action = "create"
        actions.append({"rel": "Content/" + rel, "clip_id": c["id"], "staged_rel": rel, "sha256": ssha, "action": action})
    report: Dict[str, Any] = {"ok": not errors, "dry_run": not apply, "repo_root": str(repo),
                              "clips": len(actions), "errors": errors, "actions": actions}
    if errors:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2
    if not apply:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    to_create = [a for a in actions if a["action"] == "create"]
    if not to_create:
        report["installed"] = 0
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    ledger_dir = backup_root_dir / ("extra_sources_" + stamp)
    ledger = {"schema": 1, "kind": "extra_sources_install", "stamp": stamp, "repo_root": str(repo),
              "created": [], "pre_existing_identical": [a["rel"] for a in actions if a["action"] == "noop_identical"]}
    for a in to_create:
        src = STAGE / "StagedContent" / a["staged_rel"]
        dst = repo / a["rel"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sha(dst) != a["sha256"]:
            report["ok"] = False
            report["errors"].append(f"post-copy hash mismatch: {a['rel']}")
            write_json(ledger_dir / "ledger.json", ledger)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 4
        ledger["created"].append({"rel": a["rel"], "sha256": a["sha256"], "clip_id": a["clip_id"]})
    write_json(ledger_dir / "ledger.json", ledger)
    report["ledger"] = str(ledger_dir / "ledger.json")
    report["installed"] = len(to_create)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_restore(ledger_path: pathlib.Path, repo: pathlib.Path, force: bool) -> int:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    errors: List[str] = []
    actions: List[Dict[str, Any]] = []
    stop_rel = "Characters/UEFN_Mannequin/Animations"
    for rec in reversed(ledger.get("created", [])):
        dst = repo / rec["rel"]
        if not dst.exists():
            actions.append({"rel": rec["rel"], "action": "absent_already_removed"})
            continue
        cur = sha(dst)
        if cur != rec["sha256"] and not force:
            errors.append(f"modified since install, refusing remove: {rec['rel']}")
            continue
        dst.unlink()
        actions.append({"rel": rec["rel"], "action": "removed"})
        curdir = dst.parent
        root = (repo / stop_rel).resolve()
        while curdir.resolve() != root and root in curdir.resolve().parents:
            try:
                curdir.rmdir()
            except OSError:
                break
            curdir = curdir.parent
    report = {"ok": not errors, "ledger": str(ledger_path), "errors": errors, "actions": actions}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors else 3


def main() -> int:
    ap = argparse.ArgumentParser(description="Install GaitStudio extra GASP source copies (dry-run default)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--repo-root", default=str(DEFAULT_REPO))
    ap.add_argument("--backup-root", default=str(BACKUPS))
    ap.add_argument("--restore-ledger", default="")
    args = ap.parse_args()
    repo = pathlib.Path(args.repo_root).resolve()
    if args.restore_ledger:
        return cmd_restore(pathlib.Path(args.restore_ledger).resolve(), repo, args.force)
    return cmd_install(repo, bool(args.apply and not args.dry_run), pathlib.Path(args.backup_root).resolve())


if __name__ == "__main__":
    raise SystemExit(main())
