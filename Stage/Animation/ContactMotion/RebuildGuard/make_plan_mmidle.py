#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ContactMotion RebuildGuard copy of Saved/GaitStudio/Tools/make_plan.py.

Only change: native MM_Idle is used for the idle row and ABP idle override so a later
GaitStudio rebuild cannot regenerate the old half-squat MT idle. Output goes to
Stage/Animation/ContactMotion/RebuildGuard/asset_plan.MM_Idle.json; original Saved/GaitStudio files are untouched.
"""
import json
import pathlib

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
STRIDE_PLAN = REPO / "Stage/Animation/StridePhase/Selection/stride_plan.json"
OUT = REPO / "Stage/Animation/ContactMotion/RebuildGuard/asset_plan.MM_Idle.json"
OUT.parent.mkdir(parents=True, exist_ok=True)

sp = json.loads(STRIDE_PLAN.read_text(encoding="utf-8"))
markers_by_id = {t["clip_id"]: t for t in sp["marker_targets"]}

# Run_F / F_Alt were derived by MotionExtra by rotating only the root track; real pose-space
# pelvis facing and stance-foot velocity remain diagonal FL/FR (verified in PIE + AnimPose).
# They are therefore NOT used as forward run. Forward run uses the clean forward sprint loop
# at the clamped 0.75 RateScale (StridePhase predicted ankle residual ~17 cm/s at 435 cm/s).
run_f_markers = markers_by_id["LookAtPOI_test_sprint_loop"]["markers"]

GAIT_DIR = "/Game/Guard/GaitStudio"
ANIM_SRC = "/Game/Guard/MotionTransfer/Anims"

clips = {
    "MM_Idle": {"src": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle", "length": 7.5667, "natural_speed": 0.0, "markers": [], "copy": False},
    "LookAtPOI_test_walk_loop": {"src": f"{ANIM_SRC}/MT_LookAtPOI_test_walk_loop", "length": 4.1, "natural_speed": 170.45, "markers": markers_by_id["LookAtPOI_test_walk_loop"]["markers"], "copy": True},
    "LookAtPOI_test_sprint_loop": {"src": f"{ANIM_SRC}/MT_LookAtPOI_test_sprint_loop", "length": 2.0, "natural_speed": 723.14, "markers": markers_by_id["LookAtPOI_test_sprint_loop"]["markers"], "copy": True},
    "M_Relaxed_Run_Loop_F": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Run_Loop_F", "length": 2.9, "natural_speed": 387.39, "markers": run_f_markers, "copy": False, "excluded": True, "excluded_reason": "pose-space pelvis/stance-foot direction remains diagonal FL; root-only yaw edit did not rotate body pose"},
    "M_Relaxed_Run_Loop_FL": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Run_Loop_FL", "length": 2.9, "natural_speed": 387.39, "markers": markers_by_id["M_Relaxed_Run_Loop_FL"]["markers"], "copy": True},
    "M_Relaxed_Run_Loop_FR": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Run_Loop_FR", "length": 2.9, "natural_speed": 387.39, "markers": markers_by_id["M_Relaxed_Run_Loop_FR"]["markers"], "copy": True},
    "M_Relaxed_Run_Loop_BL": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Run_Loop_BL", "length": 2.6, "natural_speed": 387.39, "markers": markers_by_id["M_Relaxed_Run_Loop_BL"]["markers"], "copy": True},
    "M_Relaxed_Run_Loop_BR": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Run_Loop_BR", "length": 2.6, "natural_speed": 387.39, "markers": markers_by_id["M_Relaxed_Run_Loop_BR"]["markers"], "copy": True},
    "LookAtPOI_test_crouch_loop": {"src": f"{ANIM_SRC}/MT_LookAtPOI_test_crouch_loop", "length": 3.7, "natural_speed": 232.44, "markers": [], "copy": False},
    "M_Neutral_Crouch_Idle_Break_v01": {"src": f"{ANIM_SRC}/MT_M_Neutral_Crouch_Idle_Break_v01", "length": 2.4667, "natural_speed": 0.0, "markers": [], "copy": False},
    "M_Neutral_Crouch_Idle_Break_v04": {"src": f"{ANIM_SRC}/MT_M_Neutral_Crouch_Idle_Break_v04", "length": 2.7667, "natural_speed": 0.0, "markers": [], "copy": False},
    "M_Relaxed_Jump_Loop_Fall": {"src": f"{ANIM_SRC}/MT_M_Relaxed_Jump_Loop_Fall", "length": 3.3333, "natural_speed": 0.0, "markers": [], "copy": False},
}
for cid, c in clips.items():
    c["sp"] = f"{GAIT_DIR}/Anims/{cid}_SP" if c["copy"] else c["src"]
    c["obj"] = c["sp"] + "." + c["sp"].rsplit("/", 1)[-1]

RATE_LO, RATE_HI = 0.75, 1.35

def rate(anchor, natural):
    return round(max(RATE_LO, min(RATE_HI, anchor / natural)), 4)

rows = []
# Idle row: 9 directions
for d in [-180.0, -135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0, 180.0]:
    rows.append({"row": "idle", "direction": d, "speed": 0.0, "role": "idle", "clip_id": "MM_Idle", "rate_scale": 1.0})
# Walk row: only forward clean; diagonals fallback to forward (documented limitation)
for d, role in [(-135.0, "walk_bl"), (-45.0, "walk_fl"), (0.0, "walk_f"), (45.0, "walk_fr"), (135.0, "walk_br")]:
    rows.append({"row": "walk", "direction": d, "speed": 230.0, "role": role, "clip_id": "LookAtPOI_test_walk_loop", "rate_scale": rate(230.0, 170.45)})
# Run row: clean diagonals + clean forward sprint fallback at 435 (rate clamp 0.75).
# (MotionExtra Run_F pose is still diagonal FL and is excluded; see clips above.)
run_map = {-135.0: ("M_Relaxed_Run_Loop_BL", rate(435.0, 387.39)),
           -45.0: ("M_Relaxed_Run_Loop_FL", rate(435.0, 387.39)),
           0.0: ("LookAtPOI_test_sprint_loop", max(RATE_LO, min(RATE_HI, 435.0 / 723.14))),
           45.0: ("M_Relaxed_Run_Loop_FR", rate(435.0, 387.39)),
           135.0: ("M_Relaxed_Run_Loop_BR", rate(435.0, 387.39))}
for d, (cid, rs) in run_map.items():
    rows.append({"row": "run", "direction": d, "speed": 435.0, "role": "run", "clip_id": cid, "rate_scale": round(rs, 4)})
# Sprint row: only forward clean; diagonals fallback to forward
for d, role in [(-45.0, "sprint_fl"), (0.0, "sprint_f"), (45.0, "sprint_fr")]:
    rows.append({"row": "sprint", "direction": d, "speed": 810.0, "role": role, "clip_id": "LookAtPOI_test_sprint_loop", "rate_scale": rate(810.0, 723.14)})

for s in rows:
    c = clips[s["clip_id"]]
    s["package"] = c["obj"]
    s["natural_speed_cm_s"] = c["natural_speed"]
    s["fallback_used"] = s["role"] in ("walk_bl", "walk_fl", "walk_fr", "walk_br", "sprint_fl", "sprint_fr")

plan = {
    "schema": 1,
    "generated_by": "Stage/Animation/ContactMotion/RebuildGuard/make_plan_mmidle.py",
    "sources": {"stride_plan": str(STRIDE_PLAN), "available_outputs_dir": ANIM_SRC},
    "output_dir": GAIT_DIR,
    "new_assets": {
        "blendspace": f"{GAIT_DIR}/BS_GuardGaitStand",
        "anim_blueprint": f"{GAIT_DIR}/ABP_GuardGaitSource",
        "anim_blueprint_class": f"{GAIT_DIR}/ABP_GuardGaitSource.ABP_GuardGaitSource_C",
    },
    "clips": clips,
    "sp_copies": [cid for cid, c in clips.items() if c["copy"]],
    "blendspace": {
        "template": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run",
        "axes": [
            {"name": "Direction", "min": -180.0, "max": 180.0, "grid": 8, "snap": True, "wrap": False},
            {"name": "Speed", "min": 0.0, "max": 900.0, "grid": 9, "snap": False, "wrap": False},
        ],
        "rate_scale_clamp": [RATE_LO, RATE_HI],
        "samples": rows,
        "sample_count": len(rows),
        "expected_sample_index_with_markers": next(i for i, s in enumerate(rows) if s["speed"] > 0),
        "marker_pattern_expected": "cyclic alternating L_Foot/R_Foot (8 markers, 4 cycles)",
    },
    "abp_overrides": [
        {"target": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run", "override": f"{GAIT_DIR}/BS_GuardGaitStand", "kind": "BlendSpace"},
        {"target": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle", "override": clips["MM_Idle"]["obj"], "kind": "AnimSequence", "clip_id": "MM_Idle"},
        {"target": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/Jump/MM_Fall_Loop", "override": clips["M_Relaxed_Jump_Loop_Fall"]["obj"], "kind": "AnimSequence", "clip_id": "M_Relaxed_Jump_Loop_Fall"},
    ],
    "abp_keep_native": ["MM_Jump", "MM_Land", "DefaultSlot", "CR_Mannequin_FootIK"],
    "crouch_roles": {
        "crouch_idle": ["CM_M_Neutral_Crouch_Idle_Loop"],
        "crouch_walk": ["CM_M_Neutral_Crouch_Loop_F"],
        "crouch_walk_natural_speed_cm_s": 254.25,
        "crouch_walk_rate_at_230": round(230.0 / 254.25, 4),
    },
    "idle_anti_regression": {
        "idle_animation": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle",
        "forbid_idle_animation": "MT_LookAtPOI_test_relaxed_idle_loop",
        "zero_speed_samples": 9,
        "note": "GaitStudio rebuild scripts must keep MM_Idle for ABP Idle SequencePlayer and BS Speed==0 samples; see RebuildGuard copies and verify_no_idle_regression.py.",
    },
    "tier_b_unavailable": {
        "pose_search_class_loadable": False,
        "missing_outputs": ["MT_M_Neutral_Crouch_Loop_F", "MT_M_Relaxed_Crouch_Loop_F", "MT_M_Relaxed_Stand_Idle_Loop", "MT_M_Relaxed_Walk_Loop_F", "MT_M_Relaxed_Walk_Loop_FL", "MT_M_Relaxed_Walk_Loop_FR", "MT_M_Neutral_Run_Loop_F", "MT_M_Neutral_Sprint_Loop_F", "MT_M_Relaxed_Sprint_Loop_F", "MT_M_Relaxed_Jump_F_Start_Stand_Lfoot", "MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot"],
    },
}
OUT.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", OUT)
print("sp_copies", plan["sp_copies"])
print("samples", len(rows), "expected_marker_index", plan["blendspace"]["expected_sample_index_with_markers"])
for r in rows:
    print(r["row"], r["direction"], r["speed"], r["clip_id"], r["rate_scale"])
