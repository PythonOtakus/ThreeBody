#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline evidence collection for Stage/Animation/ContactMotion (read-only w.r.t. existing project files).

Produces:
  Reports/root_cause_evidence.json : real measurements from existing PIE samples, MT assets,
                                     skeletons, IK Rig / retargeter binaries and source clips.
  Reports/selection_metrics.json   : selected / rejected action metrics with reasons.
Writes only inside Stage/Animation/ContactMotion/Reports.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import pathlib
import struct
import sys
from typing import Any, Dict, List

sys.dont_write_bytecode = True

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
MSR = REPO / "Stage" / "Animation" / "MotionSourceReview"
sys.path.insert(0, str(MSR / "Tools"))
sys.path.insert(0, str(REPO / "Stage" / "Animation" / "MotionTransfer" / "Tools"))
import msr_uasset as mu  # noqa: E402
import mt_uasset as mt  # noqa: E402

REPORTS = STAGE / "Reports"
SK_UEFN = REPO / "Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset"
SK_MAN = REPO / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.uasset"
SK_GUARD = REPO / "Content/Guard/Characters/Guard/SKEL_Guard.uasset"


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def ang(a, b, c) -> float:
    v1 = (a[0] - b[0], a[1] - b[1], a[2] - b[2])
    v2 = (c[0] - b[0], c[1] - b[1], c[2] - b[2])
    d = sum(x * y for x, y in zip(v1, v2))
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, d / (n1 * n2)))))


def pose_metrics(anim_path: pathlib.Path, skel: Dict[str, Any], frame: int | None = None) -> Dict[str, Any]:
    anim = mu.inspect_anim_sequence(anim_path)
    pose = mu.build_pose_keys(skel, anim)
    tr = pose["tracks"]
    n = len(tr["pelvis"])
    frames = [0, n // 2, n - 1] if frame is None else [min(max(0, frame), n - 1)]
    out = []
    for f in frames:
        local = {b: tr[b][f] for b in tr}
        comp = mu.component_pose(skel["final_bones"], local)
        p = lambda b: comp[b][1]
        root = p("root")
        out.append({
            "frame": f,
            "root_rel": [round(root[i] - p("root")[i], 4) for i in range(3)],
            "pelvis_z": round(p("pelvis")[2] - root[2], 3),
            "head_z": round(p("head")[2] - root[2], 3),
            "knee_ext_l_deg": round(ang(p("thigh_l"), p("calf_l"), p("foot_l")), 2),
            "knee_ext_r_deg": round(ang(p("thigh_r"), p("calf_r"), p("foot_r")), 2),
            "foot_l_z": round(p("foot_l")[2] - root[2], 3),
            "foot_r_z": round(p("foot_r")[2] - root[2], 3),
            "ball_l_z": round(p("ball_l")[2] - root[2], 3),
            "ball_r_z": round(p("ball_r")[2] - root[2], 3),
            "calf_l_z": round(p("calf_l")[2] - root[2], 3),
            "calf_r_z": round(p("calf_r")[2] - root[2], 3),
            "hand_l_z": round(p("hand_l")[2] - root[2], 3),
            "hand_r_z": round(p("hand_r")[2] - root[2], 3),
        })
    return {"path": str(anim_path.relative_to(REPO)).replace("\\", "/"), "frames": n - 1,
            "length_sec": round(anim["length"], 4), "root_motion_enabled": anim["root_motion_enabled"],
            "root_motion_lock": anim["root_motion_root_lock_name"], "samples": out}


def pie_sample_metrics() -> Dict[str, Any]:
    base = REPO / "Saved/IdleRescue/20261222_1905/full"
    out: Dict[str, Any] = {}
    for name in ["samples_idle_front.json", "samples_crouch_idle.json", "samples_stand_after_crouch.json"]:
        p = base / name
        rows = json.loads(p.read_text(encoding="utf-8"))
        valid = [r for r in rows if r.get("bones") and r.get("ground_z") is not None]
        if not valid:
            continue
        s0 = valid[0]
        g = lambda r, b, i: r["bones"][b][i] - r["ground_z"]
        rec = {
            "source": str(p.relative_to(REPO)).replace("\\", "/"),
            "n": len(valid),
            "actor_loc_first": s0.get("loc"), "caph": sorted({r.get("caph") for r in valid}),
            "ground_z": s0.get("ground_z"), "terrain_z": s0.get("terrain_z"),
            "crouched": sorted({bool(r.get("crouched")) for r in valid}),
            "root_world_z_first": s0["bones"]["root"][2],
            "root_minus_ground_first": round(s0["bones"]["root"][2] - s0["ground_z"], 3),
            "mean": {}, "min": {},
        }
        for b in ["pelvis", "head", "foot_l", "foot_r", "ball_l", "ball_r", "calf_l", "calf_r",
                  "hand_l", "hand_r", "weapon_1", "weapon_2", "weapon_3", "weapon_4"]:
            if all(b in r["bones"] for r in valid):
                vals = [g(r, b, 2) for r in valid]
                rec["mean"][b] = round(sum(vals) / len(vals), 3)
                rec["min"][b] = round(min(vals), 3)
        kl, kr = [], []
        for r in valid:
            kl.append(ang(r["bones"]["thigh_l"], r["bones"]["calf_l"], r["bones"]["foot_l"]))
            kr.append(ang(r["bones"]["thigh_r"], r["bones"]["calf_r"], r["bones"]["foot_r"]))
        rec["mean"]["knee_ext_l_deg"] = round(sum(kl) / len(kl), 3)
        rec["mean"]["knee_ext_r_deg"] = round(sum(kr) / len(kr), 3)
        rec["mean"]["speed2d"] = round(sum(float(r.get("speed2d", 0)) for r in valid) / len(valid), 3)
        out[name.replace("samples_", "").replace(".json", "")] = rec
    return out


def parse_ik_solver(rel: str) -> Dict[str, Any]:
    p = REPO / rel
    data = p.read_bytes()
    pkg = mt.parse_package(data)
    names = pkg["names"]
    res: Dict[str, Any] = {"file": rel, "bytes": len(data)}
    for e in pkg["exports"]:
        if mt.export_class_name(pkg, e) != "IKRigDefinition":
            continue
        props = mt._read_props_first(data, names, e["offset"], e["offset"] + e["size"]) or []
        for pr in props:
            if pr["name"] == "SolverStack":
                v = pr["value"]
                cnt = struct.unpack_from("<i", v, 0)[0]
                stype, size = struct.unpack_from("<ii", v, 4)
                blob = v[12:12 + size]
                ps, _ = mt._read_props(blob, names, 0, len(blob))
                settings = [x for x in ps if x["name"] == "Settings"][0]["value"]
                inn, _ = mt._read_props(settings, names, 0, len(settings))
                for q in inn:
                    vv = q["value"]
                    t = "".join(q["types"])
                    if q["name"] == "RootBone" and len(vv) == 8:
                        i, _ = struct.unpack("<ii", vv)
                        res["root_bone"] = names[i]
                    elif q["name"] in ("Iterations", "SubIterations") and len(vv) == 4:
                        res[q["name"].lower()] = struct.unpack("<i", vv)[0]
                    elif q["name"] in ("MassMultiplier", "GlobalPullChainAlpha", "MaxAngle", "OverRelaxation") and len(vv) == 4:
                        res[q["name"]] = round(struct.unpack("<f", vv)[0], 4)
                    elif q["name"] == "bAllowStretch":
                        res["bAllowStretch"] = bool(q["flags"] & 0x10)
                    elif q["name"] == "RootBehavior" and len(vv) == 8:
                        i, _ = struct.unpack("<ii", vv)
                        res["root_behavior"] = names[i]
                for q in ps:
                    if q["name"] == "bIsEnabled":
                        res["solver_enabled"] = bool(q["flags"] & 0x10)
                    if q["name"] in ("AllGoalSettings", "AllBoneSettings"):
                        res[q["name"] + "_count"] = struct.unpack_from("<i", q["value"], 0)[0]
        break
    return res


def parse_rtg_guard() -> Dict[str, Any]:
    rel = "Content/Guard/Characters/Guard/RTG_Guard.uasset"
    data = (REPO / rel).read_bytes()
    pkg = mt.parse_package(data)
    names = pkg["names"]
    e = pkg["exports"][0]
    props = mt._read_props_first(data, names, e["offset"], e["offset"] + e["size"]) or []
    v = [p for p in props if p["name"] == "RetargetOps"][0]["value"]
    ops = []
    pos = 4
    while pos + 8 <= len(v):
        stype, size = struct.unpack_from("<ii", v, pos)
        imp = pkg["imports"][-stype - 1] if stype < 0 else None
        blob = v[pos + 8:pos + 8 + size]
        ps, _ = mt._read_props(blob, names, 0, len(blob))
        rec: Dict[str, Any] = {"type": imp["name"] if imp else stype, "size": size}
        for p in ps:
            if p["name"] == "bIsEnabled":
                rec["enabled"] = bool(p["flags"] & 0x10)
            elif p["name"] == "Name" and len(p["value"]) == 8:
                i, _ = struct.unpack("<ii", p["value"])
                rec["name"] = names[i]
            elif p["name"] == "Settings":
                val = p["value"]
                try:
                    inn, _ = mt._read_props(val, names, 0, len(val))
                    for q in inn:
                        if q["name"] in ("TranslationAlpha", "RotationAlpha", "ScaleVertical", "ScaleHorizontal",
                                         "BlendToSourceTranslation", "TranslationOffsetGlobal", "TranslationOffsetLocal"):
                            vv = q["value"]
                            t = "".join(q["types"])
                            if "DoubleProperty" in t and len(vv) == 8:
                                rec[q["name"]] = round(struct.unpack("<d", vv)[0], 4)
                            elif "Vector" in t and len(vv) == 24:
                                rec[q["name"]] = [round(x, 4) for x in struct.unpack("<3d", vv)]
                        if q["name"] in ("ChainsToRetarget",):
                            rec["chain_count"] = struct.unpack_from("<i", q["value"], 0)[0]
                except Exception:
                    pass
        ops.append(rec)
        pos += 8 + size
    # source/target rig refs
    refs = mt.typed_refs(pkg)
    return {"file": rel, "ops": ops, "refs": refs}


def ref_skeleton_summary() -> Dict[str, Any]:
    out = {}
    for label, p in [("UEFN_Mannequin", SK_UEFN), ("SK_Mannequin", SK_MAN), ("SKEL_Guard", SK_GUARD)]:
        sk = mu.parse_skeleton_file(p)
        rc = sk["ref_component"]
        out[label] = {
            "file": str(p.relative_to(REPO)).replace("\\", "/"),
            "raw_bones": len(sk["raw_bones"]), "final_bones": len(sk["final_bones"]),
            "ref_component_cm": {b: [round(x, 3) for x in rc[b][1]] for b in
                                 ("pelvis", "head", "thigh_l", "calf_l", "foot_l", "ball_l", "hand_l")},
        }
    return out


def main() -> int:
    sk_u = mu.parse_skeleton_file(SK_UEFN)
    sk_m = mu.parse_skeleton_file(SK_MAN)
    pie = pie_sample_metrics()
    mt_v01 = pose_metrics(REPO / "Content/Guard/MotionTransfer/Anims/MT_M_Neutral_Crouch_Idle_Break_v01.uasset", sk_m)
    mt_walk = pose_metrics(REPO / "Content/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_crouch_loop.uasset", sk_m)
    src_idle = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Crouch_Idle_Loop.uasset", sk_u)
    src_break = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Crouch_Idle_Break_v01.uasset", sk_u)
    src_walk = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Crouch/M_Neutral_Crouch_Loop_F.uasset", sk_u)
    src_s2c = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Crouch/M_Relaxed_Transition_Stand_to_Crouch.uasset", sk_u)
    src_c2s = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Crouch/M_Relaxed_Transition_Crouch_to_Stand.uasset", sk_u)
    src_stop = pose_metrics(REPO / "Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations/Crouch/M_Neutral_Crouch_Stop_F_Lfoot.uasset", sk_u)
    refs = ref_skeleton_summary()
    evidence = {
        "schema": 1, "kind": "contact_motion_root_cause_evidence", "generated_at": now(),
        "scope_note": "All data read from existing project assets/reports; no UE/editor/PIE operation in this stage.",
        "capsule_and_visual_root": {
            "source_file": "Source/ThreeBody/ThreeBodyCharacter.cpp",
            "init_capsule_radius_cm": 34.0, "init_capsule_half_height_cm": 88.0,
            "movement_crouched_half_height_default_cm": 40.0,
            "visual_root_relative_z_rule": "ThreeBodyHeroGuardPass.inl Update(): VisualRoot z = -Capsule->GetScaledCapsuleHalfHeight()",
            "a_character_crouch_behavior": "bCrouchMaintainsBaseLocation=true default: capsule shrinks 88->40 and capsule center moves down 48cm, capsule bottom stays at ground; ACharacter::OnStartCrouch only offsets built-in Mesh, not project VisualRoot (VisualRoot updates every Tick).",
            "pie_standing": {"actor_z": 1158.8, "caph": 88.0, "ground_z": 1070.796, "root_bone_z": 1070.796},
            "pie_crouched": {"actor_z": 1110.8, "caph": 40.0, "ground_z": 1070.796, "root_bone_z": 1070.796},
            "conclusion": "Capsule bottom/VisualRoot baseline is correct (root stays on ground); the 22.89cm pelvis and sunk legs come from animation/retarget pose, not a VisualRoot double offset.",
            "capsule_fits_168cm_door": {"standing_capsule_cm": 176.0, "crouched_capsule_cm": 80.0, "door_clearance_cm": 168.0,
                                        "crouched_clearance_margin_cm": 88.0},
        },
        "source_visual_transform": {
            "source_mesh": "/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Quinn_Simple",
            "body_mesh": "/Game/Guard/Characters/Guard/SK_Guard",
            "source_relative_rotation_yaw_deg": -90.0, "source_relative_scale": 1.0,
            "body_relative_transform_to_source": "zero (Body attached to Source)",
            "body_driver": "ABP_Guard AnimGraphNode_RetargetPoseFromMesh -> RTG_Guard (IK_SKM_Manny_Simple -> IK_Guard) -> SK_Guard",
            "source_driver": "ABP_GuardGaitSource (duplicate of ABP_Unarmed; ControlRig FootIK alpha=0; DefaultSlot Montage for crouch)",
        },
        "ref_skeletons": refs,
        "retarget_guard": parse_rtg_guard(),
        "ik_guard_solver": parse_ik_solver("Content/Guard/Characters/Guard/IK_Guard.uasset"),
        "ik_manny_simple_solver": parse_ik_solver("Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/IK_SKM_Manny_Simple.uasset"),
        "pie_measurements": pie,
        "animation_measurements": {
            "official_source_crouch_idle_loop": src_idle,
            "official_source_crouch_idle_break_v01": src_break,
            "official_source_crouch_walk_loop_F": src_walk,
            "official_source_stand_to_crouch": src_s2c,
            "official_source_crouch_to_stand": src_c2s,
            "official_source_crouch_stop_F_Lfoot": src_stop,
            "existing_MT_crouch_idle_break_v01": mt_v01,
            "existing_MT_crouch_walk_LookAtPOI": mt_walk,
        },
        "root_cause_chain": [
            "1) Official M_Neutral_Crouch_Idle_Loop is a legitimate deep crouch: pelvis 43.44cm, knees 55.0/39.0deg, foot 9.5/15.6cm, ball 3.17/3.18cm, calf_r 24.0cm, head 98.3cm, root=0.",
            "2) Existing MT_M_Neutral_Crouch_Idle_Break_v01 (UEFN->SK_Mannequin via RTG_UEFN_to_Manny) is already distorted: pelvis 36.54cm (-6.9cm), knees 23.3/18.7deg, foot 18.7/30.2cm, ball 8.5/13.6cm, calf_r 12.3cm; feet lifted and knees folded.",
            "3) Runtime Body (SK_Mannequin->SK_Guard via ABP_Guard+RTG_Guard) further collapses deep crouch: PIE pelvis 21.45cm (mean 22.89), knees 5.75/23.88deg, ball 11.13/13.31cm, foot 23.33/29.48cm, calf_r -7.50cm BELOW ground, head 88.19cm. Screenshot shows truncated/buried legs.",
            "4) RTG_Guard Pelvis Motion is proportional scaling (SK_Guard/SK_Mannequin ref pelvis 105.23/95.897 = 1.0973), but Run IK Rig is enabled with IK_Guard FBIK: RootBone=pelvis, Iterations=20, RootBehavior=Free, effectors on ball_l/ball_r/hand_l/hand_r. A free solver root lets FBIK translate pelvis/spine/head down 12-18cm and fold legs into ground in extreme crouch.",
            "5) Current CrouchIdle (22.89cm pelvis) vs CrouchWalk (PIE ~65.44cm pelvis) has ~42cm height gap; C++ uses Montage crossfades (0.28/0.30s) with no stand<->crouch transition clips; prior QA gate only checked pelvis<=70cm and drop>=25cm, so ground penetration passed.",
            "6) Root motion: existing 33 MT clips are rootless (root track removed, lock ZERO, HasRootMotion=false); PickSequence rejects HasRootMotion clips. Official Crouch_Stop_F_Lfoot is preserve_root with +477.62cm/5s root displacement, incompatible with current rootless overlay/capsule stop (~0.13s), so it is rejected for direct integration.",
        ],
        "crouch_gap_cm": {
            "pie_crouch_idle_pelvis_cm": pie.get("crouch_idle", {}).get("mean", {}).get("pelvis"),
            "mt_crouch_walk_pelvis_cm": round(sum(s["pelvis_z"] for s in mt_walk["samples"]) / len(mt_walk["samples"]), 2),
            "existing_pie_crouch_walk_pelvis_cm_from_GAIT_STUDIO_RESULT": 65.44,
            "gap_vs_pie_crouch_idle_cm": round(65.44 - (pie.get("crouch_idle", {}).get("mean", {}).get("pelvis") or 0.0), 2),
        },
    }
    write_json(REPORTS / "root_cause_evidence.json", evidence)

    # Selection metrics from bundle verify + source/rejected data
    bv = json.loads((REPORTS / "bundle_verify.json").read_text(encoding="utf-8"))
    sel = {"schema": 1, "kind": "contact_motion_selection_metrics", "generated_at": now(),
           "selected": [], "rejected": []}
    reasons = {
        "Crouch_Loop_F": "Official Neutral high-crouch forward loop, 3.7s/111f, 225.0cm/s root speed (removed to rootless in-place), pelvis 68.38cm, knees ~98.5/99.8deg, contact_l/r+phase curves; clean neutral family matching deep crouch idle; fits 1.68m door (source head <=106.7cm, scaled ~121cm).",
        "Stand_to_Crouch": "Official Relaxed stand->deep crouch transition, 2.5s/75f, root=0, f0=Relaxed Stand Idle, f75=deep crouch idle; feet stay grounded (ball 3.0..7.1cm source); native Montage one-shot; head crosses 168cm at ~f4.",
        "Crouch_to_Stand": "Official deep crouch->Relaxed Stand Idle transition, 2.5s/75f, root=0; reverse family; feet grounded; native Montage one-shot.",
        "CM_Crouch_Idle_Loop": "Official M_Neutral_Crouch_Idle_Loop, 10s/300f, root=0, deep crouch stationary: pelvis 43.44cm, knees 55.0/39.0deg, ball 3.17/3.18cm, foot 9.5/15.6cm, calf_r 24.0cm; clean source of existing Break_v01..05 (max 0.004cm f0).",
    }
    for b in bv["bundles"]:
        m = b["source_metrics"]
        sel["selected"].append({
            "clip_id": b["clip_id"], "output_asset_name": b["output_asset_name"],
            "bundle_file": b["bundle_file"], "bundle_sha256": b["sha256"],
            "root_policy": b["root_policy"], "length_sec": m["length_sec"], "frames": m["frames"],
            "root_net_xyz_cm": m["root"]["net_xyz_cm"], "root_avg_speed_cm_s": m["root"]["avg_speed_cm_s"],
            "pelvis_height_avg_cm": m["pelvis"]["height_avg_cm"],
            "pelvis_height_min_max_cm": [m["pelvis"]["height_min_cm"], m["pelvis"]["height_max_cm"]],
            "feet": {k: {"height_avg_cm": v["height_avg_cm"], "height_min_cm": v["height_min_cm"],
                         "height_max_cm": v["height_max_cm"], "contact_duty": v.get("contact_duty")}
                     for k, v in m["feet"].items()},
            "curves": b["curves"], "reason": reasons.get(b["clip_id"], ""),
        })
    sel["rejected"] = [
        {"clip": "M_Neutral_Crouch_Stop_F_Lfoot (MSR preserve_root)", "reason": "preserve_root root +477.62cm over 5.0s (f66 root stop); current capsule brakes 230->0cm/s in ~0.13s; playing rootless would slide feet ~477cm, playing root motion would need new root-motion consumption. Not in-place / not foot-fixed for current pipeline."},
        {"clip": "MT_M_Neutral_Crouch_Idle_Break_v01/v04 (existing)", "reason": "Already retarget-distorted on SK_Mannequin (pelvis 36.54, knees 23/19deg, balls 8.5/13.6cm) and further collapsed by RTG_Guard FBIK to PIE pelvis 22.89cm, calf_r -7.5cm below ground; do not use."},
        {"clip": "MT_LookAtPOI_test_crouch_loop (existing crouch_walk)", "reason": "Forward crouch walk but LookAtPOI family, no phase/contact curves (only face curves), retarget-distorted feet; superseded by clean official Neutral Crouch_Loop_F with real contact/phase."},
        {"clip": "M_Neutral_Crouch_Start_F_Lfoot", "reason": "preserve_root forward start (+552cm/2.57s), not in-place; deep-crouch->high-crouch start cannot be used rootless without slide."},
        {"clip": "M_Relaxed_Crouch_Loop_F / M_Neutral_Crouch_Idle_Loop Tier-B MT outputs", "reason": "Not present in existing 33 MT clips (Tier B/PoseSearch outputs unavailable); official raw keys for Idle_Loop and Crouch_Loop_F are used through MotionSourceReview clean bundles instead."},
        {"clip": "M_Neutral_Crouch_Idle_Break_v01..05 direct", "reason": "Same deep crouch family as Idle_Loop; Idle_Loop is a longer 10s clean loop with contact/movedata curves; Break clips are shorter variants."},
    ]
    write_json(REPORTS / "selection_metrics.json", sel)
    print(json.dumps({"ok": True, "evidence": str(REPORTS / "root_cause_evidence.json"),
                      "selection": str(REPORTS / "selection_metrics.json")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
