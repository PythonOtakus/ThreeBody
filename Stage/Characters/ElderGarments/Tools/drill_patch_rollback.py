#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sandbox drill: apply WenwangCast patch 01 + ElderGarments patch, verify, roll back byte-exact.

Writes only under Stage/Characters/ElderGarments/Sandbox and Reports.  Never touches Source/.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
SB = STAGE / "Sandbox" / "patch_drill"


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def git(args, cwd):
    env = dict(os.environ)
    env["GIT_CEILING_DIRECTORIES"] = str(STAGE / "Sandbox")
    cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "apply"] + args
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return {"rc": r.returncode, "stderr": r.stderr.strip()[:600], "stdout": r.stdout.strip()[:300]}


def main():
    if SB.exists():
        shutil.rmtree(SB)
    (SB / "Source" / "ThreeBody").mkdir(parents=True, exist_ok=True)
    real_wd = ROOT / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    real_sha = sha(real_wd)
    shutil.copy2(real_wd, SB / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp")
    orig = sha(SB / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp")
    p_wc = ROOT / "Stage" / "Characters" / "WenwangCast" / "Patches" / "01_real_wenwang_runtime.patch"
    p_eg = STAGE / "Patches" / "01_ThreeBodyWenwang.elder_garments.patch"
    rep = {"sandbox": str(SB), "steps": [], "real_source_unchanged": False, "ok": False}
    rep["steps"].append({"name": "check_wenwangcast_prereq_patch", **git(["--check", str(p_wc)], SB)})
    rep["steps"].append({"name": "apply_wenwangcast_prereq_patch", **git([str(p_wc)], SB)})
    rep["steps"].append({"name": "check_elder_garments_patch", **git(["--check", str(p_eg)], SB)})
    rep["steps"].append({"name": "apply_elder_garments_patch", **git([str(p_eg)], SB)})
    wc_ok = (SB / "Source/ThreeBody/ThreeBodyWenwang.inl").exists()
    eg_ok = (SB / "Source/ThreeBody/ThreeBodyWenwangElderGarments.inl").exists()
    # check hook text
    txt = (SB / "Source/ThreeBody/ThreeBodyWenwang.inl").read_text(encoding="utf-8", errors="replace") if wc_ok else ""
    hooks_ok = ("ThreeBodyWenwangElderGarments::AttachToWenwang" in txt and "ThreeBodyWenwangElderGarments::Detach" in txt)
    # backup candidate bytes
    cand_wc_sha = sha(SB / "Source/ThreeBody/ThreeBodyWenwang.inl")
    rep["steps"].append({"name": "reverse_elder_garments_patch", **git(["-R", str(p_eg)], SB)})
    rep["steps"].append({"name": "reverse_wenwangcast_patch", **git(["-R", str(p_wc)], SB)})
    restored = sha(SB / "Source/ThreeBody/ThreeBodyWorldDirector.cpp") == orig
    clean = not (SB / "Source/ThreeBody/ThreeBodyWenwang.inl").exists() and not (SB / "Source/ThreeBody/ThreeBodyWenwangElderGarments.inl").exists()
    rep["checks"] = {
        "prereq_files_created": wc_ok, "elder_file_created": eg_ok, "hooks_present": hooks_ok,
        "candidate_wenwang_sha256": cand_wc_sha, "rollback_byte_exact": restored, "rollback_new_files_removed": clean,
        "real_source_unchanged": sha(real_wd) == real_sha,
    }
    rep["ok"] = all(rep["checks"][k] for k in ("prereq_files_created", "elder_file_created", "hooks_present", "rollback_byte_exact", "rollback_new_files_removed", "real_source_unchanged")) and all(s["rc"] == 0 for s in rep["steps"])
    out = STAGE / "Reports" / "patch_rollback_drill.json"
    out.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
