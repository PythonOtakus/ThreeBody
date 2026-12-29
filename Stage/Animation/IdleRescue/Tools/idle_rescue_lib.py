# -*- coding: utf-8 -*-
"""Shared offline/PIE metric definitions and thresholds for the idle rescue.

Pure Python (no unreal import) so it can run on the host for offline verification and be
imported by the PIE verifier. All geometry follows the LocomotionQA convention:
  * body skeleton (SK_Guard, 152 bones) sampled in world space (cm)
  * ground_z = hero_actor_z - capsule_half_height (idle: actor_z - 88)
  * knee extension angle (deg) = 180 - angle(calf - thigh, foot - calf); 180 = straight leg
Thresholds below are derived from real baseline_20261222_135410 MM_Idle data versus
gaitstudio_20261222_175707 / gaitstudio_v2_20261222_181615 and are documented in
Docs/IDLE_RESCUE.md. They are offline-derived acceptance gates and must still be confirmed
in a real PIE run before claiming a visual pass.
"""
from __future__ import annotations

import math
import statistics as st
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

CORE_BONES = ["pelvis", "head", "thigh_l", "calf_l", "foot_l", "ball_l",
              "thigh_r", "calf_r", "foot_r", "ball_r"]
SWAY_BONES = ["head", "hand_l", "hand_r", "spine_04", "pelvis", "foot_l", "foot_r"]

# Offline-derived acceptance thresholds (idle standing state, body skeleton).
THRESHOLDS: Dict[str, Dict[str, float]] = {
    # Baseline 102.43 cm; current v2 92.61 cm; v1 94.64 cm.
    "pelvis_above_ground_mean_cm": {"min": 99.0, "max": 106.0},
    # Baseline extension (180=straight): L 156.48 / R 158.71; v1 134.53/132.60; v2 112.17/116.82.
    "knee_ext_l_mean_deg": {"min": 148.0},
    "knee_ext_r_mean_deg": {"min": 148.0},
    "knee_ext_lr_diff_deg": {"max": 15.0},
    # Ball-of-foot height above ground. Baseline +0.73/+0.75; v1 -1.36/-1.51; v2 +9.13/+9.77.
    "ball_l_mean_cm": {"min": -2.5, "max": 2.5},
    "ball_r_mean_cm": {"min": -2.5, "max": 2.5},
    "ball_abs_worst_cm": {"max": 3.5},
    "ball_lr_diff_cm": {"max": 2.0},
    # Ankle height. Baseline 9.61/9.86; v1 7.15/6.98; v2 18.51/19.93.
    "foot_l_mean_cm": {"min": 6.5, "max": 14.0},
    "foot_r_mean_cm": {"min": 6.5, "max": 14.0},
    # Head above ground. Baseline 170.10; v1 162.29; v2 160.45.
    "head_above_ground_mean_cm": {"min": 167.0, "max": 176.0},
    # Natural idle motion / stability (max 3D displacement from mean over 2-2.5 s).
    # Baseline QA: head 0.759, hand_l 2.877, hand_r 2.035, pelvis 0.236, foot 0.090/0.081.
    # v2 QA: head 4.383, hand_l 4.400, hand_r 3.617, pelvis 3.670, foot_l 0.593, foot_r 0.698.
    "sway_head_max_disp_cm": {"min": 0.15, "max": 2.5},
    "sway_hand_l_max_disp_cm": {"min": 0.2, "max": 6.0},
    "sway_hand_r_max_disp_cm": {"min": 0.2, "max": 6.0},
    "sway_pelvis_max_disp_cm": {"max": 1.2},
    "sway_foot_l_max_disp_cm": {"max": 0.6},
    "sway_foot_r_max_disp_cm": {"max": 0.6},
    "hero_speed_mean_cm_s": {"max": 1.0},
}

# Crouch regression gates (real crouch must remain). v2 QA crouch_walk_back body pelvis mean
# was 48.63 cm above root; standing 92.61 cm -> real drop ~44 cm. Native baseline had no crouch
# animation (pelvis 96.61 cm, drop only 6.26 cm, capsule-only crouch).
CROUCH_THRESHOLDS: Dict[str, Dict[str, float]] = {
    "crouch_pelvis_above_ground_mean_cm": {"max": 70.0},
    "crouch_pelvis_drop_vs_stand_cm": {"min": 25.0},
}


def vsub(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (float(a[0]) - float(b[0]), float(a[1]) - float(b[1]), float(a[2]) - float(b[2]))


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return float(a[0]) * float(b[0]) + float(a[1]) * float(b[1]) + float(a[2]) * float(b[2])


def norm(a: Sequence[float]) -> float:
    return math.sqrt(max(0.0, dot(a, a)))


def dist(a: Sequence[float], b: Sequence[float]) -> float:
    return norm(vsub(a, b))


def angle_between_deg(a: Sequence[float], b: Sequence[float]) -> float:
    na, nb = norm(a), norm(b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    c = max(-1.0, min(1.0, dot(a, b) / (na * nb)))
    return math.degrees(math.acos(c))


def knee_extension_deg(thigh: Sequence[float], calf: Sequence[float], foot: Sequence[float]) -> float:
    """180 deg = perfectly straight leg; smaller values = more knee flexion."""
    return 180.0 - angle_between_deg(vsub(calf, thigh), vsub(foot, calf))


def summarize(values: Sequence[float]) -> Dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "min": None, "max": None, "range": None, "stdev": None}
    return {
        "n": len(values),
        "mean": round(st.mean(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "range": round(max(values) - min(values), 3),
        "stdev": round(st.pstdev(values), 3) if len(values) > 1 else 0.0,
    }


def mean_vec(points: Sequence[Sequence[float]]) -> Tuple[float, float, float]:
    n = float(len(points))
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n, sum(p[2] for p in points) / n)


def aggregate_pose_records(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute idle metrics from normalized pose records.

    Each record: {"bones": {bone: [x,y,z]}, "ground_z": float, "speed": float,
                  "crouched": bool?, "anim": str?}
    """
    if not records:
        raise ValueError("no pose records")
    series: Dict[str, List[float]] = {
        "pelvis_above_ground": [], "head_above_ground": [],
        "foot_l_above_ground": [], "foot_r_above_ground": [],
        "ball_l_above_ground": [], "ball_r_above_ground": [],
        "knee_ext_l": [], "knee_ext_r": [], "hero_speed": [],
    }
    world_tracks: Dict[str, List[Tuple[float, float, float]]] = {b: [] for b in SWAY_BONES}
    missing = set()
    for rec in records:
        bones = rec.get("bones") or {}
        for b in CORE_BONES + ["hand_l", "hand_r", "spine_04"]:
            if not isinstance(bones.get(b), (list, tuple)) or len(bones[b]) < 3:
                missing.add(b)
        if missing:
            continue
        ground = float(rec["ground_z"])
        get = lambda b: [float(bones[b][0]), float(bones[b][1]), float(bones[b][2])]
        series["pelvis_above_ground"].append(get("pelvis")[2] - ground)
        series["head_above_ground"].append(get("head")[2] - ground)
        series["foot_l_above_ground"].append(get("foot_l")[2] - ground)
        series["foot_r_above_ground"].append(get("foot_r")[2] - ground)
        series["ball_l_above_ground"].append(get("ball_l")[2] - ground)
        series["ball_r_above_ground"].append(get("ball_r")[2] - ground)
        series["knee_ext_l"].append(knee_extension_deg(get("thigh_l"), get("calf_l"), get("foot_l")))
        series["knee_ext_r"].append(knee_extension_deg(get("thigh_r"), get("calf_r"), get("foot_r")))
        series["hero_speed"].append(float(rec.get("speed", 0.0) or 0.0))
        for b in SWAY_BONES:
            p = get(b)
            world_tracks[b].append((p[0], p[1], p[2]))
    if missing:
        raise ValueError("pose records missing required bones: %s" % ", ".join(sorted(missing)))

    sway: Dict[str, Any] = {}
    for b, pts in world_tracks.items():
        m = mean_vec(pts)
        disps = [dist(p, m) for p in pts]
        rng = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        sway[b] = {
            "max_disp_from_mean_cm": round(max(disps), 3),
            "mean_disp_from_mean_cm": round(st.mean(disps), 3),
            "range_xyz_cm": [round(x, 3) for x in rng],
        }

    ball_abs_worst = max(
        max(abs(v) for v in series["ball_l_above_ground"]),
        max(abs(v) for v in series["ball_r_above_ground"]),
    )
    agg: Dict[str, Any] = {
        "n": len(records),
        "series": {k: summarize(v) for k, v in series.items()},
        "pelvis_above_ground_mean_cm": round(st.mean(series["pelvis_above_ground"]), 3),
        "pelvis_above_ground_min_cm": round(min(series["pelvis_above_ground"]), 3),
        "pelvis_above_ground_max_cm": round(max(series["pelvis_above_ground"]), 3),
        "head_above_ground_mean_cm": round(st.mean(series["head_above_ground"]), 3),
        "knee_ext_l_mean_deg": round(st.mean(series["knee_ext_l"]), 3),
        "knee_ext_r_mean_deg": round(st.mean(series["knee_ext_r"]), 3),
        "knee_ext_lr_diff_deg": round(abs(st.mean(series["knee_ext_l"]) - st.mean(series["knee_ext_r"])), 3),
        "ball_l_mean_cm": round(st.mean(series["ball_l_above_ground"]), 3),
        "ball_r_mean_cm": round(st.mean(series["ball_r_above_ground"]), 3),
        "ball_lr_diff_cm": round(abs(st.mean(series["ball_l_above_ground"]) - st.mean(series["ball_r_above_ground"])), 3),
        "ball_abs_worst_cm": round(ball_abs_worst, 3),
        "foot_l_mean_cm": round(st.mean(series["foot_l_above_ground"]), 3),
        "foot_r_mean_cm": round(st.mean(series["foot_r_above_ground"]), 3),
        "sway": sway,
        "sway_head_max_disp_cm": sway["head"]["max_disp_from_mean_cm"],
        "sway_hand_l_max_disp_cm": sway["hand_l"]["max_disp_from_mean_cm"],
        "sway_hand_r_max_disp_cm": sway["hand_r"]["max_disp_from_mean_cm"],
        "sway_pelvis_max_disp_cm": sway["pelvis"]["max_disp_from_mean_cm"],
        "sway_foot_l_max_disp_cm": sway["foot_l"]["max_disp_from_mean_cm"],
        "sway_foot_r_max_disp_cm": sway["foot_r"]["max_disp_from_mean_cm"],
        "hero_speed_mean_cm_s": round(st.mean(series["hero_speed"]), 3),
        "breathing_proxy": {
            "head_z_range_cm": round(max(series["head_above_ground"]) - min(series["head_above_ground"]), 3),
            "pelvis_z_range_cm": round(max(series["pelvis_above_ground"]) - min(series["pelvis_above_ground"]), 3),
        },
        "crouched_any": any(bool(r.get("crouched")) for r in records),
        "anim_assets": sorted({str(r.get("anim")) for r in records if r.get("anim")}),
    }
    return agg


def _check(cid: str, label: str, value: Optional[float], lo: Optional[float], hi: Optional[float]) -> Dict[str, Any]:
    ok = value is not None
    if ok and lo is not None:
        ok = ok and value >= lo
    if ok and hi is not None:
        ok = ok and value <= hi
    return {
        "id": cid, "label": label, "value": value,
        "min": lo, "max": hi, "pass": bool(ok),
    }


def evaluate_idle_metrics(agg: Dict[str, Any], thresholds: Optional[Dict[str, Dict[str, float]]] = None) -> Dict[str, Any]:
    th = thresholds or THRESHOLDS
    t = lambda k: th.get(k, {})
    checks: List[Dict[str, Any]] = []

    def add(cid: str, key: str, label: str) -> None:
        checks.append(_check(cid, label, agg.get(key), t(key).get("min"), t(key).get("max")))

    add("pelvis_height", "pelvis_above_ground_mean_cm", "骨盆站高（相对地面）")
    add("knee_ext_l", "knee_ext_l_mean_deg", "左膝伸展角（180=伸直接近）")
    add("knee_ext_r", "knee_ext_r_mean_deg", "右膝伸展角")
    add("knee_ext_balance", "knee_ext_lr_diff_deg", "左右膝伸展角差")
    add("ball_l_ground", "ball_l_mean_cm", "左球骨贴地高度")
    add("ball_r_ground", "ball_r_mean_cm", "右球骨贴地高度")
    add("ball_worst", "ball_abs_worst_cm", "球骨最大离地/穿地幅度")
    add("ball_lr_balance", "ball_lr_diff_cm", "左右球骨高度差")
    add("foot_l_height", "foot_l_mean_cm", "左脚踝高度（辅助）")
    add("foot_r_height", "foot_r_mean_cm", "右脚踝高度（辅助）")
    add("head_height", "head_above_ground_mean_cm", "头顶高度（相对地面）")
    add("breathing_head", "sway_head_max_disp_cm", "自然呼吸/头部微动（防僵死且不过晃）")
    add("hand_motion_l", "sway_hand_l_max_disp_cm", "左手自然微动")
    add("hand_motion_r", "sway_hand_r_max_disp_cm", "右手自然微动")
    add("pelvis_stability", "sway_pelvis_max_disp_cm", "骨盆稳定（最大偏移）")
    add("foot_stability_l", "sway_foot_l_max_disp_cm", "左脚稳定（最大位移）")
    add("foot_stability_r", "sway_foot_r_max_disp_cm", "右脚稳定（最大位移）")
    add("speed_still", "hero_speed_mean_cm_s", "零输入静止速度")
    failed = [c["id"] for c in checks if not c["pass"]]
    return {"pass": len(failed) == 0, "failed": failed, "checks": checks, "thresholds": th}


def evaluate_crouch_metrics(crouch_agg: Dict[str, Any], stand_agg: Dict[str, Any],
                            thresholds: Optional[Dict[str, Dict[str, float]]] = None) -> Dict[str, Any]:
    th = thresholds or CROUCH_THRESHOLDS
    drop = float(stand_agg.get("pelvis_above_ground_mean_cm", 0.0)) - float(crouch_agg.get("pelvis_above_ground_mean_cm", 0.0))
    checks = [
        _check("crouch_pelvis_depth", "蹲伏骨盆高度（真实下蹲）", crouch_agg.get("pelvis_above_ground_mean_cm"),
               None, th["crouch_pelvis_above_ground_mean_cm"]["max"]),
        _check("crouch_pelvis_drop", "蹲伏相对站立骨盆下降量", round(drop, 3),
               th["crouch_pelvis_drop_vs_stand_cm"]["min"], None),
        {"id": "crouch_flag", "label": "角色 crouched 标志为 True", "value": bool(crouch_agg.get("crouched_any")),
         "min": None, "max": None, "pass": bool(crouch_agg.get("crouched_any"))},
    ]
    failed = [c["id"] for c in checks if not c["pass"]]
    return {"pass": len(failed) == 0, "failed": failed, "checks": checks, "thresholds": th}


def offline_record_from_csv_row(row: Dict[str, str]) -> Dict[str, Any]:
    """Convert a LocomotionQA pose_samples.csv row to a normalized body pose record."""
    def p(b: str) -> List[float]:
        return [float(row[f"b_{b}_x"]), float(row[f"b_{b}_y"]), float(row[f"b_{b}_z"])]
    caph = float(row.get("caph") or 88.0)
    hero_z = float(row["z"])
    bones = {b: p(b) for b in [
        "root", "head", "spine_04", "pelvis",
        "thigh_l", "calf_l", "foot_l", "ball_l",
        "thigh_r", "calf_r", "foot_r", "ball_r",
        "hand_l", "hand_r",
    ]}
    speed = row.get("speed2d")
    if speed is None:
        speed = math.hypot(float(row.get("vx") or 0.0), float(row.get("vy") or 0.0))
    return {
        "bones": bones,
        "ground_z": hero_z - caph,
        "speed": float(speed),
        "crouched": str(row.get("crouch", "")).strip().lower() == "true",
        "anim": row.get("anim"),
    }
