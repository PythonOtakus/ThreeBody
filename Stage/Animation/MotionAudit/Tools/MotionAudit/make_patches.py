#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create deterministic unified patches for Stage/Animation/MotionAudit and verify via a sandbox copy.

Writes only under Stage/Animation/MotionAudit (Patches/ and .verify_sandbox/).
The main project Source/Content trees are never modified.
"""
from __future__ import annotations

import difflib
import hashlib
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve()
PROJECT = next(p for p in HERE.parents if (p / "ThreeBody.uproject").exists())
STAGE = HERE.parents[2] if (HERE.parents[2] / "Candidate").exists() else (PROJECT / "Stage" / "Animation" / "MotionAudit")
PATCHES = STAGE / "Patches"
BASELINE = STAGE / "Baseline"
CANDIDATE = STAGE / "Candidate"

INL_REL = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
JSON_REL = "Content/Data/threebody-hero-motion.json"
HERO_JSON_REL = "Content/Data/threebody-hero-next.json"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diff_existing(rel: str) -> str:
    old = (BASELINE / rel).read_text(encoding="utf-8")
    new = (CANDIDATE / rel).read_text(encoding="utf-8")
    lines = list(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                      fromfile="a/" + rel, tofile="b/" + rel, n=4))
    return f"diff --git a/{rel} b/{rel}\n" + "".join(lines)


def diff_new(rel: str) -> str:
    new = (CANDIDATE / rel).read_text(encoding="utf-8")
    lines = list(difflib.unified_diff([], new.splitlines(keepends=True),
                                      fromfile="/dev/null", tofile="b/" + rel, n=3))
    return f"diff --git a/{rel} b/{rel}\nnew file mode 100644\n" + "".join(lines)


def main() -> int:
    PATCHES.mkdir(parents=True, exist_ok=True)
    p1 = PATCHES / "01_ThreeBodyHeroGuardPass.inl.patch"
    p2 = PATCHES / "02_threebody-hero-motion.json.patch"
    p1.write_text(diff_existing(INL_REL), encoding="utf-8", newline="\n")
    p2.write_text(diff_new(JSON_REL), encoding="utf-8", newline="\n")
    combined = PATCHES / "MotionAudit_combined.patch"
    combined.write_text(p1.read_text(encoding="utf-8") + p2.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    print("WROTE", p1, p1.stat().st_size, sha(p1)[:16])
    print("WROTE", p2, p2.stat().st_size, sha(p2)[:16])
    print("WROTE", combined, combined.stat().st_size, sha(combined)[:16])

    # Sandbox real git apply --check + apply (only writes Stage/Animation/MotionAudit/.verify_sandbox)
    box = STAGE / ".verify_sandbox"
    if box.exists():
        shutil.rmtree(box)
    (box / "Source/ThreeBody").mkdir(parents=True)
    (box / "Content/Data").mkdir(parents=True)
    shutil.copy2(BASELINE / INL_REL, box / INL_REL)
    shutil.copy2(BASELINE / HERO_JSON_REL, box / HERO_JSON_REL)
    try:
        import os
        env = dict(os.environ)
        env["GIT_CEILING_DIRECTORIES"] = str(box.parent)
        git_base = ["git", "-c", "core.autocrlf=false", "apply"]
        for patch in (p1, p2):
            chk = subprocess.run(git_base + ["--check", str(patch)], cwd=str(box), capture_output=True, text=True, env=env)
            if chk.returncode != 0:
                print("GIT_APPLY_CHECK_FAIL", patch.name, chk.stderr)
                return 1
        for patch in (p1, p2):
            r = subprocess.run(git_base + [str(patch)], cwd=str(box), capture_output=True, text=True, env=env)
            if r.returncode != 0:
                print("GIT_APPLY_FAIL", patch.name, r.stderr)
                return 1
        if sha(box / INL_REL) != sha(CANDIDATE / INL_REL):
            print("SANDBOX_INL_MISMATCH")
            return 1
        if sha(box / JSON_REL) != sha(CANDIDATE / JSON_REL):
            print("SANDBOX_JSON_MISMATCH")
            return 1
        if sha(box / HERO_JSON_REL) != sha(BASELINE / HERO_JSON_REL):
            print("SANDBOX_HERO_JSON_TOUCHED")
            return 1
        print("SANDBOX_GIT_APPLY_OK byte-exact candidate; hero config untouched")
    finally:
        if box.exists():
            shutil.rmtree(box)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
