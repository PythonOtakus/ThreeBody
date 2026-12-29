# -*- coding: utf-8 -*-
"""Generate the small metadata-only text patch for Saved/GaitStudio/runtime_tuning.json.

The real idle fix is an asset mutation (BS_GuardGaitStand + ABP_GuardGaitSource) executed in
the resident editor by run_ue_idle_rescue.py; uasset binaries cannot be reviewed/applied as a
text diff. This patch only updates the informational assets.idle_clip metadata from the
retargeted clip name to MM_Idle (C++ does not read assets.*; behavior unchanged by this patch).
"""
from __future__ import annotations

import difflib
import json
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
STAGE = TOOLS.parent
REPO = STAGE.parents[2]
SRC = REPO / "Saved" / "GaitStudio" / "runtime_tuning.json"
BASE = STAGE / "Baseline" / "runtime_tuning.prepare.json"
PATCH = STAGE / "Patches" / "01_runtime_tuning_idle_clip.patch"
EXPECTED = STAGE / "Patches" / "expected" / "runtime_tuning.idle_native.json"


def main() -> int:
    if not BASE.exists():
        BASE.parent.mkdir(parents=True, exist_ok=True)
        BASE.write_text(SRC.read_text(encoding="utf-8-sig"), encoding="utf-8", newline="\n")
    raw = BASE.read_text(encoding="utf-8-sig")
    old = '"idle_clip": "LookAtPOI_test_relaxed_idle_loop"'
    new = '"idle_clip": "MM_Idle"'
    if old in raw:
        patched = raw.replace(old, new, 1)
    elif new in raw:
        patched = raw  # baseline already patched; expected copy still equal
    else:
        raise SystemExit("idle_clip field not found in %s" % BASE)
    PATCH.parent.mkdir(parents=True, exist_ok=True)
    EXPECTED.parent.mkdir(parents=True, exist_ok=True)
    diff = list(difflib.unified_diff(
        raw.splitlines(keepends=True), patched.splitlines(keepends=True),
        fromfile="a/Saved/GaitStudio/runtime_tuning.json",
        tofile="b/Saved/GaitStudio/runtime_tuning.json", n=3))
    PATCH.write_text("".join(diff), encoding="utf-8", newline="\n")
    EXPECTED.write_text(patched, encoding="utf-8", newline="\n")
    # verify idempotent content
    doc = json.loads(patched)
    assert doc["assets"]["idle_clip"] == "MM_Idle"
    print("wrote", PATCH, "bytes", PATCH.stat().st_size)
    print("wrote", EXPECTED)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
