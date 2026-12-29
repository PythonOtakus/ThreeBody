# -*- coding: utf-8 -*-
"""Capture live project input hashes into Stage/Animation/IdleRescue/Baseline/prepare_snapshot.json.

Read-only against the live project. Run once before/while preparing the stage so the offline
verifier can prove which live inputs were present and unchanged. GaitStudio assets may be
updated by another session; their hashes are recorded as a snapshot, not treated as immutable.
"""
from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
STAGE = TOOLS.parent
REPO = STAGE.parents[2]
OUT = STAGE / "Baseline" / "prepare_snapshot.json"

FILES = [
    "ThreeBody.uproject",
    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
    "Source/ThreeBody/ThreeBodyHeroGait.inl",
    "Source/ThreeBody/ThreeBodyHeroAppearance.cpp",
    "Source/ThreeBody/ThreeBodyHeroAppearance.h",
    "Content/Data/threebody-hero-next.json",
    "Config/DefaultEngine.ini",
    "Config/DefaultGame.ini",
    "Config/DefaultInput.ini",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.uasset",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run.uasset",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.uasset",
    "Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop.uasset",
    "Content/Guard/Blueprints/ABP_Guard.uasset",
    "Content/Guard/Characters/Guard/SK_Guard.uasset",
    "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.uasset",
    "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
    "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
    "Saved/GaitStudio/runtime_tuning.json",
    "Saved/GaitStudio/Reports/build_step2_bs_v2.json",
    "Saved/GaitStudio/Reports/build_step3_abp_v2.json",
    "Tools/LocomotionQA/locomotion_qa.py",
    "Tools/LocomotionQA/qa_analysis.py",
    "Tools/LocomotionQA/qa_common.py",
    "Tools/ResidentReview/resident_mcp.py",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    out = {
        "schema": 1,
        "tool": "Stage/Animation/IdleRescue/Tools/snapshot_inputs.py",
        "captured_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Read-only snapshot of live inputs. Stage/Animation/IdleRescue did not modify any of these files (except none); GaitStudio assets are owned by the running integration session and may change later.",
        "files": {},
    }
    for rel in FILES:
        p = REPO / rel
        if p.exists():
            st = p.stat()
            out["files"][rel] = {"exists": True, "bytes": st.st_size, "sha256": sha256(p), "mtime_ns": st.st_mtime_ns}
        else:
            out["files"][rel] = {"exists": False}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
