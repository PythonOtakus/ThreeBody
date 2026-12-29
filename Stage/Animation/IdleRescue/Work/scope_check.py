#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline scope check: compare current files with a backup_targets.py inventory.

Proves that only explicitly allowed paths changed; never modifies any file.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib

REPO = pathlib.Path(r"E:/Projects/ThreeBody")


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, help="backup_manifest.json path (relative to repo or absolute)")
    ap.add_argument("--allow-changed", default="", help="comma-separated repo-relative paths allowed to change")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    mp = pathlib.Path(args.manifest)
    if not mp.is_absolute():
        mp = REPO / mp
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    allow = {x.strip().replace("\\", "/") for x in args.allow_changed.split(",") if x.strip()}
    inv = manifest.get("inventory") or {}
    changes, missing, same = [], [], []
    for rel, before in sorted(inv.items()):
        p = REPO / rel
        if not p.exists():
            if before.get("exists"):
                missing.append(rel)
            continue
        now = {"exists": True, "bytes": p.stat().st_size, "sha256": sha256_file(p)}
        if before.get("exists") and before.get("sha256") == now["sha256"] and before.get("bytes") == now["bytes"]:
            same.append(rel)
        else:
            changes.append({
                "rel": rel,
                "allowed": rel in allow or rel.replace("\\", "/") in allow,
                "before": {"bytes": before.get("bytes"), "sha256": before.get("sha256")},
                "after": {"bytes": now["bytes"], "sha256": now["sha256"]},
            })
    unexpected = [c for c in changes if not c["allowed"]]
    result = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Work/scope_check.py",
        "offline_only": True,
        "at": datetime.datetime.now().isoformat(timespec="seconds"),
        "manifest": str(mp),
        "allow_changed": sorted(allow),
        "ok": not unexpected and not missing,
        "unchanged_count": len(same),
        "changes": changes,
        "unexpected_changes": unexpected,
        "missing": missing,
    }
    if args.out:
        op = pathlib.Path(args.out)
        if not op.is_absolute():
            op = REPO / op
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": result["ok"], "unchanged_count": len(same),
        "changes": [{"rel": c["rel"], "allowed": c["allowed"], "sha_before": (c["before"]["sha256"] or "")[:12],
                     "sha_after": (c["after"]["sha256"] or "")[:12]} for c in changes],
        "unexpected": [c["rel"] for c in unexpected], "missing": missing,
    }, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
