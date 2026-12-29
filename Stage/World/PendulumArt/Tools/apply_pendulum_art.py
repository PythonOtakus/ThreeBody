#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manual integration applier for PendulumArt runtime patch (NOT executed by the
asset staging session; default = dry-run).

What it does on --execute:
  1. Verifies formal Source/ThreeBody/ThreeBodyWorldDirector.cpp SHA-256 equals
     Governance/baseline_hashes.json (refuses if the project moved on).
  2. Backs up the existing file(s) under Stage/World/PendulumArt/Backups/<stamp>/files/
     with manifest.json (SHA-256, sizes).
  3. Installs:
       Source/ThreeBody/ThreeBodyPendulumArt.inl        (new file)
       Source/ThreeBody/ThreeBodyWorldDirector.cpp      (patched copy)
       Content/Data/threebody-pendulum-art.json         (runtime config)
  4. Prints next steps (UE import tool batches + Live Coding).

Rollback: Tools/rollback_pendulum_art.py --execute (restores from backup).
Use --root <dir> to rehearse on a mock project tree inside Stage/World/PendulumArt/Work.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
PROJECT_ROOT = STAGE.parents[2]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def baseline_sha(rel: str) -> str:
    doc = json.loads((STAGE / "Governance" / "baseline_hashes.json").read_text(encoding="utf-8"))
    for it in doc["files"]:
        if it["path"] == rel and it.get("exists"):
            return it["sha256"]
    raise RuntimeError("baseline hash missing for " + rel)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(PROJECT_ROOT), help="project root (mock root allowed for drill)")
    ap.add_argument("--execute", action="store_true", help="actually write (default dry-run)")
    args = ap.parse_args()
    root = pathlib.Path(args.root).resolve()

    src_cpp = root / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    dst_cpp = root / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    dst_inl = root / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl"
    dst_cfg = root / "Content" / "Data" / "threebody-pendulum-art.json"
    patch_cpp = STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    patch_inl = STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl"
    cfg = STAGE / "Config" / "threebody-pendulum-art.json"

    expected = baseline_sha("Source/ThreeBody/ThreeBodyWorldDirector.cpp")
    if not src_cpp.is_file():
        print("REFUSED: missing " + str(src_cpp))
        return 2
    cur = sha256(src_cpp)
    if cur != expected:
        print("REFUSED: ThreeBodyWorldDirector.cpp hash differs from baseline (project changed; rebuild patch). cur=%s expected=%s" % (cur, expected))
        return 3
    if dst_inl.exists() and sha256(dst_inl) != sha256(patch_inl):
        print("REFUSED: existing ThreeBodyPendulumArt.inl differs and is not owned by this patch; refusing overwrite")
        return 4
    plan = [
        ("install_new", patch_inl, dst_inl),
        ("replace", patch_cpp, dst_cpp),
        ("install_new", cfg, dst_cfg),
    ]
    print("APPLY root=%s execute=%s" % (root, args.execute))
    for op, src, dst in plan:
        print("  %-12s %s -> %s" % (op, src.relative_to(src.parents[len(src.parts) - 1]) if False else src.name, dst.relative_to(root)))
    if not args.execute:
        return 0

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = STAGE / "Backups" / stamp
    files_dir = backup_dir / "files"
    manifest = {"schema": "pendulumart_backup_v1", "stamp": stamp, "root": str(root), "files": []}
    for rel in ("Source/ThreeBody/ThreeBodyWorldDirector.cpp", "Source/ThreeBody/ThreeBodyPendulumArt.inl", "Content/Data/threebody-pendulum-art.json"):
        cur_path = root / rel
        if cur_path.is_file():
            dst = files_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cur_path, dst)
            manifest["files"].append({"path": rel, "existed": True, "bytes": dst.stat().st_size, "sha256": sha256(dst)})
        else:
            manifest["files"].append({"path": rel, "existed": False})
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    dst_inl.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(patch_inl, dst_inl)
    shutil.copy2(patch_cpp, dst_cpp)
    dst_cfg.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cfg, dst_cfg)
    print("APPLIED backup=%s cpp_sha=%s inl_sha=%s cfg_sha=%s" % (backup_dir, sha256(dst_cpp)[:16], sha256(dst_inl)[:16], sha256(dst_cfg)[:16]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
