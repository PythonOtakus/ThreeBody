#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight rollback rehearsal on a mock project root inside Stage/World/PendulumArt/Work.
Never touches formal Source/ or Content/."""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
DRILL = STAGE / "Work" / "drill_root"
OUT = STAGE / "Evidence" / "rollback_drill_report.json"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    if DRILL.exists():
        shutil.rmtree(DRILL)
    (DRILL / "Source" / "ThreeBody").mkdir(parents=True, exist_ok=True)
    (DRILL / "Content" / "Data").mkdir(parents=True, exist_ok=True)
    orig_src = ROOT / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    dst = DRILL / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    shutil.copy2(orig_src, dst)
    orig_hash = sha256(orig_src)
    steps = {}

    r1 = subprocess.run([sys.executable, str(STAGE / "Tools" / "apply_pendulum_art.py"), "--root", str(DRILL), "--execute"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    steps["apply_rc"] = r1.returncode
    steps["apply_out"] = r1.stdout.strip().splitlines()[-1] if r1.stdout.strip() else ""
    patched_hash = sha256(dst)
    inl_dst = DRILL / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl"
    cfg_dst = DRILL / "Content" / "Data" / "threebody-pendulum-art.json"
    steps["applied_hashes_match"] = (
        patched_hash == sha256(STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp")
        and inl_dst.is_file() and sha256(inl_dst) == sha256(STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl")
        and cfg_dst.is_file() and sha256(cfg_dst) == sha256(STAGE / "Config" / "threebody-pendulum-art.json")
    )
    steps["applied_changed"] = patched_hash != orig_hash
    # BuildFigureParts tail identical in applied file
    sig = "void AThreeBodyWorldDirector::BuildFigureParts(USceneComponent* Root, int32 Style)"
    o_txt = orig_src.read_text(encoding="utf-8-sig")
    p_txt = dst.read_text(encoding="utf-8-sig")
    steps["build_figure_parts_tail_identical_after_apply"] = o_txt[o_txt.index(sig):] == p_txt[p_txt.index(sig):]

    # find latest backup stamp
    baks = sorted([d for d in (STAGE / "Backups").iterdir() if (d / "manifest.json").is_file()])
    latest = baks[-1].name if baks else ""
    steps["backup_created"] = latest
    r2 = subprocess.run([sys.executable, str(STAGE / "Tools" / "rollback_pendulum_art.py"), "--root", str(DRILL), "--execute", "--stamp", latest],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    steps["rollback_rc"] = r2.returncode
    steps["rollback_out"] = r2.stdout.strip().splitlines()[-1] if r2.stdout.strip() else ""
    restored_hash = sha256(dst)
    steps["rolled_back_hash_equals_original"] = restored_hash == orig_hash
    steps["new_files_removed_after_rollback"] = (not inl_dst.exists()) and (not cfg_dst.exists())
    ok = (steps["apply_rc"] == 0 and steps["applied_hashes_match"] and steps["applied_changed"]
          and steps["build_figure_parts_tail_identical_after_apply"] and steps["rollback_rc"] == 0
          and steps["rolled_back_hash_equals_original"] and steps["new_files_removed_after_rollback"])
    steps["ok"] = ok
    steps["original_sha256"] = orig_hash
    steps["patched_sha256"] = patched_hash
    OUT.write_text(json.dumps(steps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ROLLBACK_DRILL ok=%s apply_rc=%s rollback_rc=%s restored=%s new_removed=%s backup=%s" % (
        ok, steps["apply_rc"], steps["rollback_rc"], steps["rolled_back_hash_equals_original"],
        steps["new_files_removed_after_rollback"], latest))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
