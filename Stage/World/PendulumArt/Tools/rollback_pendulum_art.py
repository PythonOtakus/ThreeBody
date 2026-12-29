#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manual rollback for PendulumArt runtime patch (default = dry-run).

Restores files from the newest (or --stamp specified) backup created by
Tools/apply_pendulum_art.py under Stage/World/PendulumArt/Backups/<stamp>/files/.
Removes files that did not exist before install (existed=false in manifest).
Does not touch UE content assets; those are removed separately with UE-side
rollback_content_ue.py if desired.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(STAGE.parents[2]))
    ap.add_argument("--stamp", default=None)
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    root = pathlib.Path(args.root).resolve()
    back_root = STAGE / "Backups"
    if not back_root.is_dir():
        print("NO BACKUPS in", back_root)
        return 2
    if args.stamp:
        backup_dir = back_root / args.stamp
    else:
        cands = sorted([d for d in back_root.iterdir() if (d / "manifest.json").is_file()])
        if not cands:
            print("NO BACKUP MANIFEST FOUND")
            return 2
        backup_dir = cands[-1]
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    print("ROLLBACK backup=%s root=%s execute=%s" % (backup_dir.name, root, args.execute))
    for it in manifest["files"]:
        rel = it["path"]
        dst = root / rel
        if it["existed"]:
            src = backup_dir / "files" / rel
            if not src.is_file() or sha256(src) != it["sha256"]:
                print("REFUSED: backup file missing/hash mismatch", rel)
                return 3
            print("  restore", rel)
            if args.execute:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                if sha256(dst) != it["sha256"]:
                    print("ERROR restore hash mismatch", rel)
                    return 4
        else:
            print("  remove_new", rel)
            if args.execute and dst.exists():
                dst.unlink()
    print("ROLLBACK DONE" if args.execute else "DRY-RUN OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
