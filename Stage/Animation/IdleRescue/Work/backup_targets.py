#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline read-only backup + hash inventory for IdleRescue execution.

Copies the two allowed target assets and runtime_tuning.json into
Stage/Animation/IdleRescue/Work/backups/<label>/ and records SHA-256 for every file under
Content/Guard/GaitStudio plus key untouched source assets. Never modifies originals.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import pathlib
import shutil

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
WORK = REPO / "Stage" / "Animation" / "IdleRescue" / "Work"
BACKUP_TARGETS = [
    "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
    "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
    "Saved/GaitStudio/runtime_tuning.json",
]
INVENTORY_ROOTS = [
    "Content/Guard/GaitStudio",
]
INVENTORY_FILES = [
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.uasset",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run.uasset",
    "Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop.uasset",
    "Saved/GaitStudio/runtime_tuning.json",
]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_record(rel: str) -> dict:
    p = REPO / rel
    if not p.exists():
        return {"rel": rel, "exists": False}
    st = p.stat()
    return {
        "rel": rel,
        "exists": True,
        "bytes": st.st_size,
        "sha256": sha256_file(p),
        "mtime": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
    }


def inventory() -> dict:
    files = {}
    for root in INVENTORY_ROOTS:
        rp = REPO / root
        if not rp.exists():
            continue
        for p in sorted(rp.rglob("*")):
            if p.is_file():
                rel = p.relative_to(REPO).as_posix()
                files[rel] = file_record(rel)
    for rel in INVENTORY_FILES:
        files[rel] = file_record(rel)
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    label = args.label or ("pre_" + stamp)
    bdir = pathlib.Path(args.out_dir) if args.out_dir else (WORK / "backups" / label)
    bdir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema": 1,
        "kind": "offline_read_only_backup_and_inventory",
        "label": label,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "backup_dir": str(bdir.relative_to(REPO)).replace("\\", "/"),
        "backed_up": [],
        "inventory": inventory(),
    }
    for rel in BACKUP_TARGETS:
        src = REPO / rel
        if not src.exists():
            manifest["backed_up"].append({"rel": rel, "exists": False})
            continue
        dst = bdir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        rec = file_record(rel)
        rec["backup"] = str(dst.relative_to(REPO)).replace("\\", "/")
        rec["backup_sha256_verified"] = (sha256_file(dst) == rec["sha256"])
        rec["backup_bytes"] = dst.stat().st_size
        manifest["backed_up"].append(rec)
        if not rec["backup_sha256_verified"]:
            raise SystemExit("backup hash verification failed for " + rel)
    (bdir / "backup_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "backup_dir": manifest["backup_dir"],
        "backed_up": manifest["backed_up"],
        "inventory_count": len(manifest["inventory"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
