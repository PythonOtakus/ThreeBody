#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regenerate Patches/01_real_wenwang_runtime.patch from Baseline/Overlay (read-only on live repo).

The patch contains only:
  - Source/ThreeBody/ThreeBodyWorldDirector.cpp (5 minimal hooks)
  - new Source/ThreeBody/ThreeBodyWenwang.inl
  - new Source/ThreeBody/ThreeBodyWenwangWardrobe.inl
No git writes/commits; only writes the patch under Stage/Characters/WenwangCast/Patches.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
PATCH = STAGE / "Patches" / "01_real_wenwang_runtime.patch"


def _run(args: list[str]) -> str:
    r = subprocess.run(args, cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode not in (0, 1):
        raise RuntimeError("git failed: " + r.stderr.decode("utf-8", errors="replace"))
    return r.stdout.decode("utf-8", errors="replace")


def build_patch_text() -> str:
    base = "Stage/Characters/WenwangCast/Baseline/Source/ThreeBody/ThreeBodyWorldDirector.cpp"
    over = "Stage/Characters/WenwangCast/Overlay/Source/ThreeBody/ThreeBodyWorldDirector.cpp"
    parts = []
    d = _run(["git", "-c", "core.quotePath=false", "diff", "--no-index", "--", base, over])
    d = d.replace("a/" + base, "a/Source/ThreeBody/ThreeBodyWorldDirector.cpp")
    d = d.replace("b/" + over, "b/Source/ThreeBody/ThreeBodyWorldDirector.cpp")
    parts.append(d)
    for name in ("ThreeBodyWenwang.inl", "ThreeBodyWenwangWardrobe.inl"):
        ov = "Stage/Characters/WenwangCast/Overlay/Source/ThreeBody/" + name
        d = _run(["git", "-c", "core.quotePath=false", "diff", "--no-index", "--", "/dev/null", ov])
        d = d.replace("a/" + ov, "a/Source/ThreeBody/" + name).replace("b/" + ov, "b/Source/ThreeBody/" + name)
        d = re.sub(r"^diff --git .*$", "diff --git a/Source/ThreeBody/" + name + " b/Source/ThreeBody/" + name, d, flags=re.M)
        parts.append(d)
    return "".join(parts)


def main() -> int:
    text = build_patch_text()
    if "--check" in sys.argv:
        current = PATCH.read_text(encoding="utf-8") if PATCH.is_file() else ""
        ok = current == text
        print("PATCH_CURRENT" if ok else "PATCH_DRIFT")
        return 0 if ok else 1
    PATCH.parent.mkdir(parents=True, exist_ok=True)
    PATCH.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", PATCH, "bytes", PATCH.stat().st_size, "lines", len(text.splitlines()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
