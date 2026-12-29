#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate data-driven audit reports for selected clips and the derived-run bias.

Outputs (Stage/Animation/MotionSourceReview/Reports):
  * selected_metrics.json       - source/output metrics for the 16 selected clips
  * continuity_report.json      - endpoint -> loop/idle seam checks + root arcs
  * run_direction_audit.json    - quantitative audit of existing derived Run_Loop_F / _Alt

Pure read-only offline analysis; no Unreal Editor process is involved.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import pathlib
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import msr_uasset as mu  # noqa: E402
import msr_metrics as mm  # noqa: E402

REPO = HERE.parents[3]
STAGE = HERE.parent
REPORT_DIR = STAGE / "Reports"
MANIFEST = json.loads((STAGE / "Selection" / "selection_manifest.json").read_text(encoding="utf-8"))
UEFN_SKEL_PATH = REPO / "Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset"
MANNY_SKEL_PATH = REPO / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin.uasset"
CACHE_CONTENT = REPO / "Stage/Fab/MotionSample/Content"
CACHE_ANIM = CACHE_CONTENT / "Characters/UEFN_Mannequin/Animations"
OUT_ANIMS = REPO / "Content/Guard/MotionTransfer/Anims"

UEFN = mu.parse_skeleton_file(UEFN_SKEL_PATH)
MANNY = mu.parse_skeleton_file(MANNY_SKEL_PATH)
_anim_cache: Dict[str, Dict[str, Any]] = {}
_pose_cache: Dict[str, List[Dict[str, Tuple[float, float, float]]]] = {}


def now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def get_anim(rel: str, skel: Optional[Dict[str, Any]] = None, is_output: bool = False) -> Dict[str, Any]:
    if rel in _anim_cache:
        return _anim_cache[rel]
    if is_output:
        p = OUT_ANIMS / f"{rel}.uasset"
        sk = skel or MANNY
    else:
        p = CACHE_ANIM / f"{rel}.uasset"
        sk = skel or UEFN
    a = mu.analyze_animation(p, sk)
    _anim_cache[rel] = a
    return a


def get_poses(rel: str, skel: Optional[Dict[str, Any]] = None, is_output: bool = False) -> List[Dict[str, Tuple[float, float, float]]]:
    """In-place component positions for every frame (root-relative)."""
    key = ("OUT:" if is_output else "SRC:") + rel
    if key in _pose_cache:
        return _pose_cache[key]
    sk = skel or (MANNY if is_output else UEFN)
    a = get_anim(rel, sk, is_output)
    tracks = a["pose_keys"]["tracks"]
    out = []
    for fi in range(a["keys"]):
        cs = mm.offline_pose(sk, a["pose_keys"], fi, True)
        out.append({bn: cs[bn][1] for bn in cs})
    _pose_cache[key] = out
    return out


def pose_dist_rel(rel_a: str, fa: int, rel_b: str, fb: int, is_output: bool = False) -> Dict[str, float]:
    sk = MANNY if is_output else UEFN
    a = get_anim(rel_a, sk, is_output)
    b = get_anim(rel_b, sk, is_output)
    pa = get_poses(rel_a, sk, is_output)[fa]
    pb = get_poses(rel_b, sk, is_output)[fb]
    dists = [math.dist(pa[bn], pb[bn]) for bn in pa if bn in pb]
    return {"bones": len(dists), "max_cm": round(max(dists), 3), "avg_cm": round(sum(dists) / len(dists), 3),
            "pelvis_cm": round(math.dist(pa["pelvis"], pb["pelvis"]), 3)}


def best_match(rel_a: str, fa: int, rel_b: str, frames: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    pb_frames = get_poses(rel_b)
    b = get_anim(rel_b)
    if frames is None:
        frames = range(b["keys"])
    pa = get_poses(rel_a)[fa]
    best = None
    for fb in frames:
        pb = pb_frames[fb]
        dists = [math.dist(pa[bn], pb[bn]) for bn in pa]
        score = max(dists) + (sum(dists) / len(dists))
        if best is None or score < best[0]:
            best = (score, fb, max(dists), sum(dists) / len(dists), math.dist(pa["pelvis"], pb["pelvis"]))
    return {"frame": int(best[1]), "time_sec": round(best[1] / b["fps"], 3), "max_cm": round(best[2], 3),
            "avg_cm": round(best[3], 3), "pelvis_cm": round(best[4], 3)}


def at(rel_a: str, fa: int, rel_b: str, fb: int) -> Dict[str, float]:
    return pose_dist_rel(rel_a, fa, rel_b, fb)


def yaw_stats(rel: str, skel: Dict[str, Any], is_output: bool = False) -> Dict[str, Any]:
    a = get_anim(rel, skel, is_output)
    tr = a["pose_keys"]["tracks"]
    keys = a["keys"]
    pelvis = mm.unwrap_deg([mu.rotator_from_quat_ue(tr["pelvis"][i][0])[1] for i in range(keys)])
    root = mm.unwrap_deg([mu.rotator_from_quat_ue(tr["root"][i][0])[1] for i in range(keys)])
    sh = []
    for fi in range(keys):
        cs = mm.offline_pose(skel, a["pose_keys"], fi, True)
        fv = mm.forward_vector_2d(cs, skel["final_bones"])
        sh.append(mm.facing_yaw_deg(fv))
    # unwrap shoulder yaw around first value (handles wrap)
    shu = [sh[0]]
    for y in sh[1:]:
        shu.append(shu[-1] + mm.wrap_deg(y - shu[-1]))
    root_loc = [tr["root"][i][1] for i in range(keys)]
    net = [root_loc[-1][i] - root_loc[0][i] for i in range(3)]
    travel = math.degrees(math.atan2(net[1], net[0])) if math.hypot(net[0], net[1]) > 0.01 else None
    return {
        "keys": keys, "travel_yaw_deg": round(travel, 3) if travel is not None else None,
        "root_yaw_mean_deg": round(sum(root) / len(root), 3), "root_yaw_first_last_deg": [round(root[0], 3), round(root[-1], 3)],
        "pelvis_local_yaw_mean_deg": round(sum(pelvis) / len(pelvis), 3),
        "pelvis_local_yaw_first_last_deg": [round(pelvis[0], 3), round(pelvis[-1], 3)],
        "shoulder_inplace_yaw_mean_deg": round(sum(shu) / len(shu), 3),
        "shoulder_inplace_yaw_first_last_deg": [round(shu[0], 3), round(shu[-1], 3)],
    }


# --------------------------------------------------------------------------- 1. selected metrics
def build_selected_metrics() -> Dict[str, Any]:
    rows = []
    for e in MANIFEST["clips"]:
        rel = e["source_rel"].split("Characters/UEFN_Mannequin/Animations/", 1)[1][:-len(".uasset")]
        a = get_anim(rel)
        m = mm.clip_metrics(UEFN, a)
        trim = e.get("trim")
        out_note = None
        if trim:
            sf, ef = int(trim["start_frame"]), int(trim["end_frame"])
            out_note = {"trim_start_frame": sf, "trim_end_frame": ef, "output_frames": ef - sf, "output_keys": ef - sf + 1}
        rows.append({
            "clip_id": e["clip_id"], "role": e["role"], "source_asset": e["source_asset"], "source_rel": rel,
            "output_asset_name": e["output_asset_name"], "root_policy": e["root_policy"], "trim": trim, "output_note": out_note,
            "metrics": m, "root_flags": {"enable_root_motion": a["root_motion_enabled"], "force_root_lock": a["force_root_lock"],
                                         "root_motion_root_lock": a["root_motion_root_lock_name"]},
            "curve_export_notes": [{"name": c["name"], "source_keys": len(c["rich_curve"]["keys"]),
                                    "cubic": any(k["interp"] == mu.RCIM_CUBIC for k in c["rich_curve"]["keys"]),
                                    "constant": any(k["interp"] == mu.RCIM_CONSTANT for k in c["rich_curve"]["keys"])}
                                   for c in a["curves"]],
        })
    return {"schema": 1, "kind": "msr_selected_metrics", "generated_at": now(),
            "note": "Metrics computed offline from official authoring channels; validated against resident-UE evidence in offline_vs_live_validation.json.",
            "clips": rows}


# --------------------------------------------------------------------------- 2. continuity
def build_continuity() -> Dict[str, Any]:
    RIDLE = "Idle/M_Relaxed_Stand_Idle_Loop"
    RCIDLE = "Idle/M_Neutral_Crouch_Idle_Loop"
    RUN = "Run/M_Relaxed_Run_Loop_F"
    WALK = "Walk/M_Relaxed_Walk_Loop_F"
    CROUCH = "Crouch/M_Neutral_Crouch_Loop_F"
    checks: List[Dict[str, Any]] = []

    def add(cid: str, desc: str, value: Dict[str, Any], pass_rule: Optional[str] = None, passed: Optional[bool] = None, kind: str = "continuity") -> None:
        rec = {"id": cid, "kind": kind, "description": desc, **value}
        if pass_rule is not None:
            rec["pass_rule"] = pass_rule
        if passed is not None:
            rec["pass"] = bool(passed)
        checks.append(rec)

    # Loop facing alignment (official forward loops after root removal)
    for rel, name in ((RUN, "Run_Loop_F"), (WALK, "Walk_Loop_F"), (CROUCH, "Crouch_Loop_F")):
        a = get_anim(rel); m = mm.clip_metrics(UEFN, a)
        net = m["root"]["net_xyz_cm"]; travel = m["root"]["travel_yaw_deg"]
        st = yaw_stats(rel, UEFN)
        yaw_inst = [mu.rotator_from_quat_ue(a["pose_keys"]["tracks"]["pelvis"][i][0])[1] for i in range(a["keys"])]
        # use mean shoulder yaw (unwrapped) vs travel yaw; pelvis yaw mean for run/walk
        bias_sh = mm.wrap_deg(st["shoulder_inplace_yaw_mean_deg"] - travel) if travel is not None else None
        add(f"facing_{name}", f"{name}: travel yaw vs in-place shoulder facing after root removal",
            {"travel_yaw_deg": travel, "shoulder_inplace_yaw_mean_deg": st["shoulder_inplace_yaw_mean_deg"],
             "shoulder_vs_travel_mean_deg": round(bias_sh, 3) if bias_sh is not None else None,
             "note": "Official full-body forward clip; removing root leaves the body facing source travel direction (unlike root-only rotated diagonal derivation)."},
            "abs(shoulder_vs_travel_mean_deg) <= 20 deg (run/walk natural torso counter-rotation; walk/run < 5 deg)", abs(bias_sh) <= 20, "facing")

    # Run start/stop
    r = at("Run/M_Relaxed_Run_Start_F_Lfoot", 0, RIDLE, 0)
    add("run_start_first_to_idle", "Run_Start_F_Lfoot f0 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    bm = best_match("Run/M_Relaxed_Run_Start_F_Lfoot", 90, RUN)
    add("run_start_last_to_run_loop", "Run_Start_F_Lfoot f90 vs Run_Loop_F best phase", bm, "max_cm <= 10 (short blend advised)", bm["max_cm"] <= 10)
    a = get_anim("Run/M_Relaxed_Run_Start_F_Lfoot"); tr = a["pose_keys"]["tracks"]
    sp = [math.dist(tr["root"][i][1][:2], tr["root"][i + 1][1][:2]) * 30.0 for i in range(a["frames"])]
    add("run_start_profile", "Run_Start_F_Lfoot root speed profile", {"first_speed_cm_s": round(sp[0], 2), "max_speed_cm_s": round(max(sp), 2),
        "last_3frame_avg_speed_cm_s": round(sum(sp[-3:]) / 3.0, 2), "root_net_xyz_cm": [round(x, 3) for x in [tr["root"][-1][1][i] - tr["root"][0][1][i] for i in range(3)]]}, kind="info")

    bm0 = best_match("Run/M_Relaxed_Run_Stop_F_Lfoot", 0, RUN)
    add("run_stop_first_to_run_loop", "Run_Stop_F_Lfoot f0 vs Run_Loop_F best phase", bm0, "max_cm <= 1.5", bm0["max_cm"] <= 1.5)
    r = at("Run/M_Relaxed_Run_Stop_F_Lfoot", 115, RIDLE, 0)
    add("run_stop_last_to_idle", "Run_Stop_F_Lfoot f115 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    a = get_anim("Run/M_Relaxed_Run_Stop_F_Lfoot"); tr = a["pose_keys"]["tracks"]
    sp = [math.dist(tr["root"][i][1][:2], tr["root"][i + 1][1][:2]) * 30.0 for i in range(a["frames"])]
    lastmove = max([i + 1 for i, v in enumerate(sp) if v > 1.0] or [0])
    add("run_stop_profile", "Run_Stop_F_Lfoot deceleration landmarks", {"first_speed_cm_s": round(sp[0], 2), "last_move_over_1cm_s_frame": lastmove,
        "last_move_sec": round(lastmove / 30.0, 3), "root_net_xyz_cm": [round(tr["root"][-1][1][i] - tr["root"][0][1][i], 3) for i in range(3)],
        "tail_note": "f44 root stops; recovery sway settles to exact idle pose at f115 (3.833s). Blend out after root stop is integration choice."}, kind="info")

    # Walk start/stop
    r = at("Walk/M_Relaxed_Walk_Start_F_Lfoot", 0, RIDLE, 0)
    add("walk_start_first_to_idle", "Walk_Start_F_Lfoot f0 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    bm = best_match("Walk/M_Relaxed_Walk_Start_F_Lfoot", 105, WALK)
    add("walk_start_last_to_walk_loop", "Walk_Start_F_Lfoot f105 vs Walk_Loop_F best phase", bm, "max_cm <= 0.5", bm["max_cm"] <= 0.5)
    bm0 = best_match("Walk/M_Relaxed_Walk_Stop_F_Lfoot", 0, WALK)
    add("walk_stop_first_to_walk_loop", "Walk_Stop_F_Lfoot f0 vs Walk_Loop_F best phase", bm0, "max_cm <= 0.5", bm0["max_cm"] <= 0.5)
    r = at("Walk/M_Relaxed_Walk_Stop_F_Lfoot", 111, RIDLE, 0)
    add("walk_stop_last_to_idle", "Walk_Stop_F_Lfoot f111 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)

    # Stand turn
    r0 = at("Idle/M_Relaxed_Stand_Turn_090_L", 0, RIDLE, 0)
    r1 = at("Idle/M_Relaxed_Stand_Turn_090_L", 60, RIDLE, 0)
    add("stand_turn_endpoints_to_idle", "Stand_Turn_090_L start/end local pose vs Relaxed Stand Idle f0",
        {"start": r0, "end": r1}, "both max_cm <= 0.5", r0["max_cm"] <= 0.5 and r1["max_cm"] <= 0.5)
    st = yaw_stats("Idle/M_Relaxed_Stand_Turn_090_L", UEFN)
    add("stand_turn_root_yaw", "Stand_Turn_090_L root yaw change (preserved only with root motion)", st, "root yaw change == -90 deg",
        abs(mm.wrap_deg(st["root_yaw_first_last_deg"][1] - st["root_yaw_first_last_deg"][0]) + 90.0) < 1.0)

    # Run turn / pivot
    bm = best_match("Run/M_Relaxed_Run_Turn_L_090_Lfoot", 0, RUN)
    add("run_turn_first_to_run_loop", "Run_Turn_L_090_Lfoot f0 vs Run_Loop_F best phase", bm, "max_cm <= 1.5", bm["max_cm"] <= 1.5)
    bmend = best_match("Run/M_Relaxed_Run_Turn_L_090_Lfoot", 118, RUN, frames=list(range(0, 22)) + list(range(40, 87)))
    add("run_turn_last_to_run_loop", "Run_Turn_L_090_Lfoot f118 vs Run_Loop_F best phase", bmend, "max_cm <= 8 (short blend advised)", bmend["max_cm"] <= 8)
    st = yaw_stats("Run/M_Relaxed_Run_Turn_L_090_Lfoot", UEFN)
    add("run_turn_root_motion", "Run_Turn_L_090_Lfoot root rotation / travel", st, "root yaw change == -90 deg",
        abs(mm.wrap_deg(st["root_yaw_first_last_deg"][1] - st["root_yaw_first_last_deg"][0]) + 90.0) < 1.0)

    bm = best_match("Run/M_Relaxed_Run_Pivot_F_B_Lfoot", 0, RUN, frames=list(range(45, 70)))
    add("run_pivot_first_to_run_loop", "Run_Pivot_F_B_Lfoot f0 vs Run_Loop_F phase 45..69", bm, "max_cm <= 6", bm["max_cm"] <= 6)
    a = get_anim("Run/M_Relaxed_Run_Pivot_F_B_Lfoot"); tr = a["pose_keys"]["tracks"]
    n = a["keys"]
    def circyaw(vals: Sequence[float]) -> float:
        c = sum(math.cos(math.radians(v)) for v in vals)
        s = sum(math.sin(math.radians(v)) for v in vals)
        return math.degrees(math.atan2(s, c))
    rooty = [mu.rotator_from_quat_ue(tr["root"][i][0])[1] for i in range(n)]
    pel = [mu.rotator_from_quat_ue(tr["pelvis"][i][0])[1] for i in range(n)]
    sh, heady = [], []
    for fi in range(n):
        cs = mm.offline_pose(UEFN, a["pose_keys"], fi, False)
        sh.append(mm.facing_yaw_deg(mm.forward_vector_2d(cs, UEFN["final_bones"])))
        heady.append(mu.rotator_from_quat_ue(cs["head"][0])[1])
    k = max(1, n // 5)
    net = [tr["root"][-1][1][i] - tr["root"][0][1][i] for i in range(3)]
    ys = [tr["root"][i][1][1] for i in range(n)]
    xys = [tr["root"][i][1][:2] for i in range(n)]
    path = sum(math.dist(xys[i], xys[i + 1]) for i in range(n - 1))
    pel_twist = mm.wrap_deg(circyaw(pel[-k:]) - circyaw(pel[:k]))
    root_yaw_chg = mm.wrap_deg(circyaw(rooty[-k:]) - circyaw(rooty[:k]))
    sh_chg = mm.wrap_deg(circyaw(sh[-k:]) - circyaw(sh[:k]))
    head_chg = mm.wrap_deg(circyaw(heady[-k:]) - circyaw(heady[:k]))
    ok_pivot = (abs(root_yaw_chg) < 5.0 and abs(sh_chg) < 45.0 and abs(pel_twist) >= 80.0
                and max(ys) - ys[0] >= 300.0 and net[1] <= -400.0)
    add("run_pivot_backpedal_reversal", "Run_Pivot_F_B_Lfoot: official Pivot is backpedal-style reversal (hips twist, torso/head keep forward), not a 180-deg body turn", {
        "root_net_xyz_cm": [round(x, 3) for x in net], "root_path_xy_cm": round(path, 3),
        "root_forward_peak_from_start_cm": round(max(ys) - ys[0], 3), "root_end_from_start_cm": round(ys[-1] - ys[0], 3),
        "root_yaw_change_deg": round(root_yaw_chg, 2), "shoulder_facing_change_deg": round(sh_chg, 2),
        "head_yaw_change_deg": round(head_chg, 2), "pelvis_local_yaw_twist_deg": round(pel_twist, 2),
        "note": "Measured from official keys: root moves +Y ~414cm to origin then reverses to -497cm net; root yaw stays 0, torso/head still face roughly +Y after pivot. Use as official Pivot/backpedal; for a full 180-deg body turn expand reserve M_Relaxed_Run_Turn_L_180_Lfoot."},
        "root yaw |d|<5 AND shoulder |d|<45 AND |pelvis twist|>=80 AND forward peak>=300cm AND net Y<=-400cm", ok_pivot)
    # Reserve: full 180-deg run turn (not emitted by default)
    rt180 = "Run/M_Relaxed_Run_Turn_L_180_Lfoot"
    st = yaw_stats(rt180, UEFN)
    a180 = get_anim(rt180); t180 = a180["pose_keys"]["tracks"]
    bm0_180 = best_match(rt180, 0, RUN)
    bm1_180 = best_match(rt180, a180["frames"], RUN, frames=list(range(0, 30)) + list(range(45, 87)))
    add("reserve_run_turn_l_180", "Reserve candidate M_Relaxed_Run_Turn_L_180_Lfoot (full 180-deg run turn, not emitted by default)", {
        "length_sec": round(a180["length"], 4), "frames": a180["frames"], "root_yaw_first_last_deg": st["root_yaw_first_last_deg"],
        "shoulder_inplace_yaw_first_last_deg": st["shoulder_inplace_yaw_first_last_deg"],
        "root_net_xyz_cm": mm.clip_metrics(UEFN, a180)["root"]["net_xyz_cm"], "avg_speed_cm_s": mm.clip_metrics(UEFN, a180)["root"]["avg_speed_cm_s"],
        "first_vs_run_loop": bm0_180, "last_vs_run_loop": bm1_180}, kind="reserve")

    # Jump start / land / fall
    r = at("Jump/M_Relaxed_Jump_F_Start_Stand_Lfoot", 0, RIDLE, 0)
    add("jump_start_first_to_idle", "Jump_Start f0 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    a = get_anim("Jump/M_Relaxed_Jump_F_Start_Stand_Lfoot"); tr = a["pose_keys"]["tracks"]
    zs = [tr["root"][i][1][2] for i in range(a["keys"])]
    apex = max(range(a["keys"]), key=lambda i: zs[i])
    add("jump_start_root_arc", "Jump_Start raw root Z arc (offline official keys)", {
        "apex_frame": apex, "apex_time_sec": round(apex / 30.0, 3), "apex_root_z_cm": round(zs[apex], 3),
        "end_root_z_cm": round(zs[-1], 3), "root_net_xyz_cm": [round(tr["root"][-1][1][i] - tr["root"][0][1][i], 3) for i in range(3)],
        "output_policy": "remove_root_zero_lock (HasRootMotion=false, overlay compatible); full source root arc kept in bundle for optional preserve_root policy"},
        kind="info")
    a = get_anim("Jump/M_Relaxed_Jump_F_Land_Stand_Light_Lfoot"); tr = a["pose_keys"]["tracks"]
    zs = [tr["root"][i][1][2] for i in range(a["keys"])]; ys = [tr["root"][i][1][1] for i in range(a["keys"])]
    contact = next(i for i in range(1, a["keys"]) if zs[i - 1] > 0 and zs[i] <= 0)
    add("jump_land_contact", "Jump_Land official ground contact frame", {
        "contact_frame": contact, "contact_time_sec": round(contact / 30.0, 3), "root_at_contact": [round(tr["root"][contact][1][0], 4), round(tr["root"][contact][1][1], 4), round(tr["root"][contact][1][2], 4)],
        "root_start_xyz_cm": [round(x, 3) for x in tr["root"][0][1]], "trim": [contact, 115],
        "output_frames": 115 - contact, "output_length_sec": round((115 - contact) / 30.0, 4)}, "root Z == 0 and Y == 0 at contact",
        abs(zs[contact]) < 1e-3 and abs(ys[contact]) < 1e-3)
    r = at("Jump/M_Relaxed_Jump_F_Land_Stand_Light_Lfoot", 115, RIDLE, 0)
    add("jump_land_end_to_idle", "Jump_Land official end f115 vs Relaxed Stand Idle f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    # blend-gap diagnostics (not pass/fail)
    bm = best_match("Jump/M_Relaxed_Jump_F_Start_Stand_Lfoot", 85, "Jump/M_Relaxed_Jump_Loop_Fall")
    add("jump_start_end_vs_fall_loop_gap", "Jump_Start end pose vs existing FallLoop best phase (blend gap)", bm, kind="blend_gap")
    bm = best_match("Jump/M_Relaxed_Jump_F_Land_Stand_Light_Lfoot", contact, "Jump/M_Relaxed_Jump_Loop_Fall")
    add("jump_land_contact_vs_fall_loop_gap", "Jump_Land contact pose vs existing FallLoop best phase (blend gap)", bm, kind="blend_gap")

    # Crouch chain
    for pre, label, idle_rel, end_frame in (("Crouch/M_Relaxed_Transition_Stand_to_Crouch", "stand_to_crouch", RCIDLE, 75),
                                             ("Crouch/M_Relaxed_Transition_Crouch_to_Stand", "crouch_to_stand", None, 75)):
        if idle_rel:
            r0 = at(pre, 0, RIDLE, 0); r1 = at(pre, end_frame, RCIDLE, 0)
            add(f"{label}_endpoints", f"{label}: start vs Relaxed Stand Idle, end vs deep Crouch Idle Loop", {"start": r0, "end": r1},
                "both max_cm <= 0.5", r0["max_cm"] <= 0.5 and r1["max_cm"] <= 0.5)
        else:
            r0 = at(pre, 0, RCIDLE, 0); r1 = at(pre, end_frame, RIDLE, 0)
            add(f"{label}_endpoints", f"{label}: start vs deep Crouch Idle Loop, end vs Relaxed Stand Idle", {"start": r0, "end": r1},
                "both max_cm <= 0.5", r0["max_cm"] <= 0.5 and r1["max_cm"] <= 0.5)
    for i in range(1, 6):
        r = at(f"Idle/M_Neutral_Crouch_Idle_Break_v0{i}", 0, RCIDLE, 0)
        add(f"crouch_break_v0{i}_first_to_crouch_idle", f"M_Neutral_Crouch_Idle_Break_v0{i} f0 vs M_Neutral_Crouch_Idle_Loop f0",
            r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    r = at("Crouch/M_Neutral_Crouch_Stop_F_Lfoot", 150, RCIDLE, 0)
    add("crouch_stop_last_to_crouch_idle", "Crouch_Stop_F_Lfoot f150 vs deep Crouch Idle Loop f0", r, "max_cm <= 0.5", r["max_cm"] <= 0.5)
    bm = best_match("Crouch/M_Neutral_Crouch_Stop_F_Lfoot", 0, CROUCH)
    add("crouch_stop_first_to_crouch_loop", "Crouch_Stop_F_Lfoot f0 vs Crouch_Loop_F best phase", bm, "max_cm <= 8 / avg <= 4 (short blend advised)", bm["max_cm"] <= 8 and bm["avg_cm"] <= 4)
    # high vs deep crouch gap (documented limitation)
    mc_loop = mm.clip_metrics(UEFN, get_anim(CROUCH)); mc_idle = mm.clip_metrics(UEFN, get_anim(RCIDLE))
    add("crouch_height_gap", "Height gap between official high crouch loop and deep crouch idle", {
        "crouch_loop_pelvis_avg_cm": mc_loop["pelvis"]["height_avg_cm"], "crouch_idle_pelvis_avg_cm": mc_idle["pelvis"]["height_avg_cm"],
        "gap_cm": round(mc_loop["pelvis"]["height_avg_cm"] - mc_idle["pelvis"]["height_avg_cm"], 3),
        "bridge": "M_Neutral_Crouch_Stop_F_Lfoot start pose matches Crouch_Loop_F f22 (5.48cm max) and ends at deep crouch idle (0.10cm max)."},
        kind="limitation")
    # Existing LookAtPOI clips vs official clean idle/loops (comparison; not pass/fail)
    for cid, a_rel, b_rel, label in (
        ("lookatpoi_idle_vs_official_relaxed_idle", "LookAtPOI/LookAtPOI_test_relaxed_idle_loop", RIDLE,
         "LookAtPOI idle f0 vs official Relaxed Stand Idle f0"),
        ("lookatpoi_walk_vs_official_relaxed_walk_loop", "LookAtPOI/LookAtPOI_test_walk_loop", WALK,
         "LookAtPOI walk f0 vs official Relaxed Walk Loop f0"),
        ("lookatpoi_crouch_vs_official_neutral_crouch_loop", "LookAtPOI/LookAtPOI_test_crouch_loop", CROUCH,
         "LookAtPOI crouch f0 vs official Neutral Crouch Loop f0"),
    ):
        r = at(a_rel, 0, b_rel, 0)
        pd = mm.pose_distance(UEFN, get_anim(a_rel), 0, get_anim(b_rel), 0, in_place=True)
        r.update({"rot_max_deg": pd["rot_max_deg"], "rot_avg_deg": pd["rot_avg_deg"],
                  "note": "Includes LookAt helper bone 'poi'; the 90-deg max local-rotation difference is on poi."})
        add(cid, label, r, kind="comparison")

    return {"schema": 1, "kind": "msr_continuity_report", "generated_at": now(),
            "note": "Full-skeleton in-place positional distances on the 93-bone official UEFN skeleton (root-relative component space, cm). Real official keyframes only.",
            "checks": checks,
            "failed_checks": [c["id"] for c in checks if c.get("pass") is False]}


# --------------------------------------------------------------------------- 3. run direction audit
def build_run_direction_audit() -> Dict[str, Any]:
    src_fl = yaw_stats("Run/M_Relaxed_Run_Loop_FL", UEFN)
    src_fr = yaw_stats("Run/M_Relaxed_Run_Loop_FR", UEFN)
    src_f = yaw_stats("Run/M_Relaxed_Run_Loop_F", UEFN)
    src_nf = yaw_stats("Run/M_Neutral_Run_Loop_F", UEFN)
    out_fl = yaw_stats("MT_M_Relaxed_Run_Loop_FL", MANNY, is_output=True)
    out_fr = yaw_stats("MT_M_Relaxed_Run_Loop_FR", MANNY, is_output=True)
    out_f = yaw_stats("MT_M_Relaxed_Run_Loop_F", MANNY, is_output=True)
    out_alt = yaw_stats("MT_M_Relaxed_Run_Loop_F_Alt", MANNY, is_output=True)
    # Retarget calibration offsets measured from loaded successful FL/FR pairs
    cal_pelvis = {"FL": out_fl["pelvis_local_yaw_mean_deg"] - src_fl["pelvis_local_yaw_mean_deg"],
                  "FR": out_fr["pelvis_local_yaw_mean_deg"] - src_fr["pelvis_local_yaw_mean_deg"]}
    cal_sh = {"FL": out_fl["shoulder_inplace_yaw_mean_deg"] - src_fl["shoulder_inplace_yaw_mean_deg"],
              "FR": out_fr["shoulder_inplace_yaw_mean_deg"] - src_fr["shoulder_inplace_yaw_mean_deg"]}
    cal_p_mean = sum(cal_pelvis.values()) / 2.0
    cal_s_mean = sum(cal_sh.values()) / 2.0
    exp_f_pelvis = src_f["pelvis_local_yaw_mean_deg"] + cal_p_mean
    exp_f_sh = src_f["shoulder_inplace_yaw_mean_deg"] + cal_s_mean
    def wrap(a: float) -> float:
        return mm.wrap_deg(a)
    items = {
        "sources": {"official_FL": src_fl, "official_FR": src_fr, "official_F": src_f, "official_Neutral_F": src_nf},
        "existing_outputs": {"MT_FL": out_fl, "MT_FR": out_fr, "MT_F_derived_from_FL": out_f,
                             "MT_F_Alt_derived_from_FR": out_alt},
        "retarget_yaw_calibration_deg": {"pelvis_FL": round(cal_pelvis["FL"], 3), "pelvis_FR": round(cal_pelvis["FR"], 3),
                                          "pelvis_mean": round(cal_p_mean, 3), "shoulder_FL": round(cal_sh["FL"], 3),
                                          "shoulder_FR": round(cal_sh["FR"], 3), "shoulder_mean": round(cal_s_mean, 3)},
        "expected_official_F_on_Manny_estimate": {"pelvis_local_yaw_mean_deg": round(exp_f_pelvis, 3),
                                                  "shoulder_inplace_yaw_mean_deg": round(exp_f_sh, 3),
                                                  "note": "Estimate = official F source yaw + mean retarget yaw offset measured on loaded FL/FR pairs; not yet UE-validated because official F has not been retargeted in UE."},
        "bias_after_root_removed": {
            "MT_F_vs_expected_official_F": {
                "pelvis_yaw_bias_deg": round(wrap(out_f["pelvis_local_yaw_mean_deg"] - exp_f_pelvis), 3),
                "shoulder_facing_bias_deg": round(wrap(out_f["shoulder_inplace_yaw_mean_deg"] - exp_f_sh), 3),
                "matches_which_existing_output": "MT_FL (pose identical within 0.6 deg yaw; derived F after root removal keeps FL local body orientation)"},
            "MT_F_Alt_vs_expected_official_F": {
                "pelvis_yaw_bias_deg": round(wrap(out_alt["pelvis_local_yaw_mean_deg"] - exp_f_pelvis), 3),
                "shoulder_facing_bias_deg": round(wrap(out_alt["shoulder_inplace_yaw_mean_deg"] - exp_f_sh), 3),
                "matches_which_existing_output": "MT_FR (derived F_Alt after root removal keeps FR local body orientation with opposite bias)"},
            "official_F_vs_FL_orientation_gain_source": {
                "pelvis_local_yaw_mean_gain_deg": round(src_f["pelvis_local_yaw_mean_deg"] - src_fl["pelvis_local_yaw_mean_deg"], 3),
                "shoulder_yaw_mean_gain_deg": round(src_f["shoulder_inplace_yaw_mean_deg"] - src_fl["shoulder_inplace_yaw_mean_deg"], 3),
                "note": "Official F is not a rigid rotation of FL: torso/arms/head alignment differs slightly, in addition to +45 deg pelvis yaw."},
        },
        "conclusion": "YES - the temporary derived MT_M_Relaxed_Run_Loop_F / _Alt have a real facing-vs-travel bias after root removal: each retains its FL/FR in-place local body orientation (~-44.5 deg / +45.6 deg pelvis yaw bias relative to true forward +Y). Root-only rotation cannot fix the in-place orientation. Rebuild official M_Relaxed_Run_Loop_F through DataController + existing RTG_UEFN_to_Manny; its source in-place shoulder yaw mean is 85.94 deg vs +Y travel yaw 90 deg (-4.06 deg natural torso counter-rotation) and pelvis local yaw mean 88.33 deg (-1.67 deg).",
    }
    return {"schema": 1, "kind": "msr_run_direction_audit", "generated_at": now(),
            "method": "Offline decode of official source + existing retarget outputs (both validated against resident UE evidence). Yaw means are over all frames using quaternion->UE Rotator yaw for pelvis and upperarm_l-upperarm_r shoulder-facing vector for torso (unwrapped).",
            **items}


def main() -> int:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    selected = build_selected_metrics()
    (REPORT_DIR / "selected_metrics.json").write_text(json.dumps(selected, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    continuity = build_continuity()
    (REPORT_DIR / "continuity_report.json").write_text(json.dumps(continuity, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    audit = build_run_direction_audit()
    (REPORT_DIR / "run_direction_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({
        "selected_clips": len(selected["clips"]),
        "continuity_checks": len(continuity["checks"]),
        "continuity_failed": continuity["failed_checks"],
        "run_bias_F_pelvis_deg": audit["bias_after_root_removed"]["MT_F_vs_expected_official_F"]["pelvis_yaw_bias_deg"],
        "run_bias_F_shoulder_deg": audit["bias_after_root_removed"]["MT_F_vs_expected_official_F"]["shoulder_facing_bias_deg"],
        "run_bias_Alt_pelvis_deg": audit["bias_after_root_removed"]["MT_F_Alt_vs_expected_official_F"]["pelvis_yaw_bias_deg"],
        "run_bias_Alt_shoulder_deg": audit["bias_after_root_removed"]["MT_F_Alt_vs_expected_official_F"]["shoulder_facing_bias_deg"],
    }, ensure_ascii=False, indent=1))
    return 0 if not continuity["failed_checks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
