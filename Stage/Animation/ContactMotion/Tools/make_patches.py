#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate unified diff patch copies under Stage/Animation/ContactMotion/Patches from expected files.
Writes only inside Stage/Animation/ContactMotion/Patches. Never modifies formal files.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
EXPECTED = STAGE / "Patches" / "expected"
PATCHES = STAGE / "Patches"

TARGETS = [
    ("Source/ThreeBody/ThreeBodyHeroGait.inl", "ThreeBodyHeroGait.inl",
     "01_threebody_hero_gait_contact_motion.patch"),
    ("Content/Data/threebody-hero-next.json", "threebody-hero-next.json",
     "02_threebody_hero_next_abp_contact_motion.patch"),
    ("Saved/GaitStudio/runtime_tuning.json", "runtime_tuning.json",
     "03_runtime_tuning_contact_motion.patch"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    manifest = {"schema": 1, "kind": "contact_motion_patch_manifest", "files": []}
    for rel, exp_name, patch_name in TARGETS:
        src_path = REPO / rel
        exp_path = EXPECTED / exp_name
        a = src_path.read_text(encoding="utf-8").splitlines(keepends=True)
        b = exp_path.read_text(encoding="utf-8").splitlines(keepends=True)
        diff = list(difflib.unified_diff(a, b, fromfile="a/" + rel, tofile="b/" + rel, n=3))
        patch_text = "".join(diff)
        if not patch_text:
            raise RuntimeError("empty diff for " + rel)
        if not patch_text.endswith("\n"):
            patch_text += "\n"
        pp = PATCHES / patch_name
        pp.write_text(patch_text, encoding="utf-8", newline="\n")
        manifest["files"].append({
            "target": rel, "expected": "Patches/expected/" + exp_name,
            "patch": "Patches/" + patch_name,
            "pre_sha256": sha(src_path.read_bytes()),
            "pre_bytes": src_path.stat().st_size,
            "post_sha256": sha(exp_path.read_bytes()),
            "post_bytes": exp_path.stat().st_size,
            "patch_sha256": sha(pp.read_bytes()),
            "changed_lines": sum(1 for ln in diff if ln.startswith(("+", "-")) and not ln.startswith(("+++", "---"))),
        })
    (PATCHES / "rollback_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                                                    encoding="utf-8", newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
