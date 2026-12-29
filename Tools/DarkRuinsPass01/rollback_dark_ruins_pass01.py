#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safe rollback for Dark Ruins Pass01 created content assets.

Dry-run by default. Only deletes files listed under "created_content" in
Saved/ResidentReview/dark_ruins_pass01_manifest.json whose on-disk SHA-256
still matches the manifest. Never touches pre-existing project files.

Runtime code degrades gracefully when these files are removed:
- missing config -> ThreeBodyDarkRuinsPass01::Build skips with a warning;
- missing meshes -> DR_ASSET_MISSING, no rocks built / no crash.
To fully remove code hooks, delete the 4 ThreeBodyDarkRuinsPass01 hook lines
in Source/ThreeBody/ThreeBodyWorldDirector.cpp and ThreeBodyDarkRuinsPass01.inl
(see docs/UE5/DARK_RUINS_PASS01.md). Guard Pass02 lighting is config-driven
(Content/Data/threebody-guard-pass01.json preview.lights / camera).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "Saved/ResidentReview/dark_ruins_pass01_manifest.json"


def sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Rollback Dark Ruins created content files (dry-run default)")
    ap.add_argument("--execute", action="store_true", help="actually delete verified created files")
    args = ap.parse_args()
    if not MANIFEST.exists():
        print("manifest missing:", MANIFEST)
        return 2
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    plan = []
    for item in m.get("created_content", []):
        p = ROOT / item["path"]
        if not p.exists():
            plan.append((item["path"], "already_absent"))
            continue
        if sha(p) != item["sha256"]:
            plan.append((item["path"], "HASH_MISMATCH_refused"))
            continue
        plan.append((item["path"], "delete"))
    bad = [x for x in plan if x[1].startswith("HASH")]
    for path, action in plan:
        print(f"{action:20s} {path}")
    if bad:
        print("REFUSED: modified files do not match manifest; nothing deleted.")
        return 1
    if not args.execute:
        print("DRY-RUN only. Re-run with --execute to delete the listed created files.")
        return 0
    for path, action in plan:
        if action == "delete":
            (ROOT / path).unlink()
    print(f"ROLLBACK DONE: deleted {sum(1 for _, a in plan if a == 'delete')} created files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
