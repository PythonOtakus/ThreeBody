#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Install the staged MotionTransfer source assets into project Content.

Default is --dry-run (no writes). --apply only ADDS new files at the original
/Game relative paths recorded in Selection/manifest.json; it never overwrites
or modifies an existing project file. A conflict aborts the whole apply before
any write. Every created file is recorded in a ledger under
Stage/Animation/MotionTransfer/Backups/<stamp>/install_ledger.json so --restore can
remove exactly those files (after re-checking their sha256).

Writes only: project Content/<staged_rel> for manifest-listed files, and the
ledger inside Stage/Animation/MotionTransfer/Backups/. Does not touch Source/, Config/,
Tools/, Script/, existing Content assets, git, or run any UE process.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import pathlib
import sys
from typing import Any, Dict, List

STAGE = pathlib.Path(__file__).resolve().parent.parent
REPO = STAGE.parents[2]
PROJECT_CONTENT = REPO / "Content"
STAGED_ROOT = STAGE / "StagedContent"
SELECTION_DIR = STAGE / "Selection"
BACKUPS_DIR = STAGE / "Backups"


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel(rel: str) -> pathlib.Path:
    p = pathlib.PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"unsafe staged_rel: {rel}")
    return pathlib.Path(*p.parts)


def load_manifest() -> Dict[str, Any]:
    mpath = SELECTION_DIR / "manifest.json"
    if not mpath.exists():
        raise FileNotFoundError(f"missing manifest: {mpath} (run build_manifest.py first)")
    return json.loads(mpath.read_text(encoding="utf-8"))


def planned_items(manifest: Dict[str, Any], scope: str = "pilot") -> List[Dict[str, Any]]:
    items = []
    for s in manifest["support_assets"]:
        items.append({"staged_rel": s["staged_rel"], "sha256": s["sha256"], "bytes": s["bytes"], "package": s["package"], "kind": "support"})
    for c in manifest["clips"]:
        if scope == "pilot" and not c["pilot"]:
            continue
        if scope == "expansion" and c["pilot"]:
            continue
        items.append({"staged_rel": c["staged_rel"], "sha256": c["sha256"], "bytes": c["bytes"], "package": c["package"], "kind": "clip", "pilot": c["pilot"]})
    return sorted(items, key=lambda i: i["staged_rel"])


def verify_staged(items: List[Dict[str, Any]]) -> List[str]:
    errors = []
    for it in items:
        src = STAGED_ROOT / safe_rel(it["staged_rel"])
        if not src.exists():
            errors.append(f"staged file missing: {it['staged_rel']}")
            continue
        if sha256_file(src) != it["sha256"]:
            errors.append(f"staged hash mismatch: {it['staged_rel']}")
    return errors


def cmd_plan(manifest: Dict[str, Any], scope: str = "pilot") -> int:
    items = planned_items(manifest, scope)
    errors = verify_staged(items)
    creates, skips, conflicts = [], [], []
    for it in items:
        dest = PROJECT_CONTENT / safe_rel(it["staged_rel"])
        if not dest.exists():
            creates.append(it)
        else:
            if dest.is_file() and sha256_file(dest) == it["sha256"]:
                skips.append(it)
            else:
                conflicts.append(it)
    out = {
        "mode": "dry-run",
        "scope": scope,
        "manifest_sha256": sha256_file(SELECTION_DIR / "manifest.json"),
        "staged_files": len(items),
        "staged_bytes": sum(i["bytes"] for i in items),
        "staged_verify_errors": errors,
        "would_create": [{"staged_rel": i["staged_rel"], "bytes": i["bytes"], "kind": i["kind"]} for i in creates],
        "already_identical": [i["staged_rel"] for i in skips],
        "conflicts": [{"staged_rel": i["staged_rel"], "package": i["package"]} for i in conflicts],
        "content_root": str(PROJECT_CONTENT),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not errors and not conflicts else 2


def cmd_apply(manifest: Dict[str, Any], scope: str = "pilot") -> int:
    items = planned_items(manifest, scope)
    errors = verify_staged(items)
    if errors:
        print(json.dumps({"ok": False, "error": "staged verification failed", "details": errors}, ensure_ascii=False, indent=2))
        return 2
    # Preflight all destinations before writing anything.
    creates, skips, conflicts = [], [], []
    for it in items:
        dest = PROJECT_CONTENT / safe_rel(it["staged_rel"])
        if not dest.exists():
            creates.append((it, dest))
        elif dest.is_file() and sha256_file(dest) == it["sha256"]:
            skips.append(it)
        else:
            conflicts.append(it)
    if conflicts:
        print(json.dumps({
            "ok": False,
            "error": "refusing to overwrite existing project files; nothing was written",
            "conflicts": [{"staged_rel": c["staged_rel"], "package": c["package"]} for c in conflicts],
        }, ensure_ascii=False, indent=2))
        return 3

    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    ledger_dir = BACKUPS_DIR / stamp
    ledger_dir.mkdir(parents=True, exist_ok=True)
    created = []
    for it, dest in creates:
        src = STAGED_ROOT / safe_rel(it["staged_rel"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".mt_tmp")
        tmp.write_bytes(src.read_bytes())
        if sha256_file(tmp) != it["sha256"]:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"copy hash mismatch: {it['staged_rel']}")
        tmp.replace(dest)
        created.append({"staged_rel": it["staged_rel"], "dest": str(dest), "sha256": it["sha256"], "bytes": it["bytes"], "kind": it["kind"], "package": it["package"]})
    ledger = {
        "schema": 1,
        "created_at": stamp,
        "scope": scope,
        "manifest_sha256": sha256_file(SELECTION_DIR / "manifest.json"),
        "content_root": str(PROJECT_CONTENT),
        "created": created,
        "already_identical": [i["staged_rel"] for i in skips],
        "note": "No existing file was overwritten. Restore deletes only files listed in created after re-checking sha256.",
    }
    ledger_path = ledger_dir / "install_ledger.json"
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "scope": scope,
        "created_count": len(created),
        "already_identical_count": len(skips),
        "created_bytes": sum(c["bytes"] for c in created),
        "ledger": str(ledger_path),
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_restore(ledger_path: pathlib.Path) -> int:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    content_root = pathlib.Path(ledger["content_root"]).resolve()
    removed, kept, refused = [], [], []
    for rec in ledger.get("created", []):
        dest = (content_root / safe_rel(rec["staged_rel"])).resolve()
        if content_root not in dest.parents:
            refused.append({"dest": str(dest), "reason": "outside content root"})
            continue
        if not dest.exists():
            kept.append({"dest": str(dest), "reason": "already absent"})
            continue
        if not dest.is_file() or sha256_file(dest) != rec["sha256"]:
            refused.append({"dest": str(dest), "reason": "hash changed; refusing to delete"})
            continue
        dest.unlink()
        removed.append(str(dest))
        # prune empty parent directories up to content root
        parent = dest.parent
        while parent != content_root and content_root in parent.parents:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    out = {"ok": not refused, "removed_count": len(removed), "removed": removed, "not_present": kept, "refused": refused}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not refused else 2


def main() -> int:
    ap = argparse.ArgumentParser(description="Install MotionTransfer staged source assets (dry-run default; add-only).")
    ap.add_argument("--scope", choices=["pilot", "expansion", "all"], default="pilot",
                    help="Which clip subset to install (support assets are always installed). Default: pilot.")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="Default: print the plan, write nothing.")
    g.add_argument("--apply", action="store_true", help="Copy staged assets into project Content (add-only, no overwrite).")
    g.add_argument("--restore", metavar="LEDGER_JSON", help="Remove files created by a previous --apply ledger.")
    args = ap.parse_args()
    if args.restore:
        return cmd_restore(pathlib.Path(args.restore))
    manifest = load_manifest()
    if args.apply:
        return cmd_apply(manifest, args.scope)
    return cmd_plan(manifest, args.scope)


if __name__ == "__main__":
    raise SystemExit(main())
