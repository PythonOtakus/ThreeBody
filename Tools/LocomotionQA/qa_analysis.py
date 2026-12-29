#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline analysis, media generation and run-to-run comparison for LocomotionQA.

Reads only raw artifacts written by locomotion_qa.py inside Saved/LocomotionQA/<run>/
and writes analysis.json / metrics.json / shots_labeled.json / frame_timings.* /
contact_sheets/*.jpg / clips/*.mp4 inside the same run directory. No UE process,
editor MCP or game file is touched from this module.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import qa_common as qc  # noqa: E402

CONTACT_LIFT_CM = 6.0          # foot counts as "stance" when ankle joint is within min_gap + 6 cm of terrain
STEADY_SKIP_START_S = 0.55
STEADY_SKIP_END_S = 0.10
STEP_DEBOUNCE_S = 0.12


# ============================================================================
# Raw artifact loaders
# ============================================================================

def _num(v: Any) -> Any:
    if v is None or v == "":
        return None
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in str(v) and "e" not in str(v).lower() else f
    except Exception:
        return v


def load_pose_csv(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        cols = rd.fieldnames or []
        bone_axes: Dict[str, Dict[str, str]] = {}
        for c in cols:
            if c.startswith("b_") and (c.endswith("_x") or c.endswith("_y") or c.endswith("_z")):
                base, axis = c[2:-2], c[-1]
                bone_axes.setdefault(base, {})[axis] = c
        for raw in rd:
            r: Dict[str, Any] = {
                "seq": raw.get("seq"), "pass": raw.get("pass"), "anim": raw.get("anim") or None,
                "wall": float(raw["wall"]) if raw.get("wall") not in (None, "") else None,
                "t_rel": float(raw["t_rel"]) if raw.get("t_rel") not in (None, "") else None,
            }
            for k in ("wt", "x", "y", "z", "yaw", "vx", "vy", "vz", "speed2d", "caph", "cx", "cy", "cz",
                      "cam_yaw", "cam_pitch", "fov", "gz", "gzl", "gzr"):
                r[k] = float(raw[k]) if raw.get(k) not in (None, "") else None
            for k in ("fall", "crouch"):
                v = raw.get(k)
                r[k] = str(v).strip().lower() in ("1", "true", "yes") if v not in (None, "") else False
            bones: Dict[str, List[float]] = {}
            for bn, ax in bone_axes.items():
                try:
                    bones[bn] = [float(raw[ax["x"]]), float(raw[ax["y"]]), float(raw[ax["z"]])]
                except Exception:
                    pass
            r["bones"] = bones
            rows.append(r)
    rows.sort(key=lambda s: s.get("wall") or 0.0)
    return rows


def nearest_sample(samples: Sequence[Dict[str, Any]], wall: float, max_dt: Optional[float] = None) -> Optional[Dict[str, Any]]:
    best = None
    bd = None
    for s in samples:
        if s.get("wall") is None:
            continue
        d = abs(float(s["wall"]) - float(wall))
        if bd is None or d < bd:
            bd, best = d, s
    if best is not None and max_dt is not None and bd is not None and bd > max_dt:
        return None
    return best


def get_bone(s: Dict[str, Any], name: str) -> Optional[Tuple[float, float, float]]:
    p = (s.get("bones") or {}).get(name)
    if isinstance(p, (list, tuple)) and len(p) == 3:
        return float(p[0]), float(p[1]), float(p[2])
    return None


def foot_gaps(s: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    fl, fr = get_bone(s, "foot_l"), get_bone(s, "foot_r")
    gzl, gzr, gz = s.get("gzl"), s.get("gzr"), s.get("gz")
    gl = (fl[2] - gzl) if (fl is not None and gzl is not None) else ((fl[2] - gz) if (fl is not None and gz is not None) else None)
    gr = (fr[2] - gzr) if (fr is not None and gzr is not None) else ((fr[2] - gz) if (fr is not None and gz is not None) else None)
    return gl, gr


def hero_ground(s: Dict[str, Any]) -> Optional[float]:
    return s.get("gz")


def events_for(runs: Sequence[Dict[str, Any]], seq: str, pass_name: str) -> List[Dict[str, Any]]:
    for m in runs:
        if m.get("seq") == seq and m.get("pass") == pass_name:
            return list(m.get("events") or [])
    return []


def run_meta(runs: Sequence[Dict[str, Any]], seq: str, pass_name: str) -> Dict[str, Any]:
    for m in runs:
        if m.get("seq") == seq and m.get("pass") == pass_name:
            return m
    return {}


# ============================================================================
# Kinematics helpers
# ============================================================================

def local_axes(yaw_deg: float) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    f = qc.yaw_forward(yaw_deg)
    r = qc.yaw_right(yaw_deg)
    return f, r, (0.0, 0.0, 1.0)


def limb_angles(s: Dict[str, Any]) -> Dict[str, Any]:
    yaw = float(s.get("yaw") or 0.0)
    fwd, right, up = local_axes(yaw)
    out: Dict[str, Any] = {}

    def proj_angle(v: Sequence[float]) -> float:
        # 0 = straight down, positive = toward character forward
        return math.degrees(math.atan2(qc.vdot(v, fwd), -qc.vdot(v, up)))

    for side in ("l", "r"):
        hip, knee, ankle = get_bone(s, "thigh_" + side), get_bone(s, "calf_" + side), get_bone(s, "foot_" + side)
        if hip and knee and ankle:
            thigh_v = qc.vsub(knee, hip)
            calf_v = qc.vsub(ankle, knee)
            out["thigh_flex_" + side] = proj_angle(thigh_v)
            out["knee_flex_" + side] = qc.angle_deg(thigh_v, calf_v)
        sh, el, wr = get_bone(s, "upperarm_" + side), get_bone(s, "lowerarm_" + side), get_bone(s, "hand_" + side)
        if sh and el and wr:
            ua = qc.vsub(el, sh)
            la = qc.vsub(wr, el)
            out["arm_flex_" + side] = proj_angle(ua)
            out["elbow_flex_" + side] = qc.angle_deg(ua, la)
    pel = get_bone(s, "pelvis")
    cl, cr = get_bone(s, "clavicle_l"), get_bone(s, "clavicle_r")
    tl, tr = get_bone(s, "thigh_l"), get_bone(s, "thigh_r")
    if pel and cl and cr:
        sc = qc.vmul(qc.vadd(cl, cr), 0.5)
        torso = qc.vsub(sc, pel)
        out["torso_lean_sagittal"] = math.degrees(math.atan2(qc.vdot(torso, fwd), qc.vdot(torso, up)))
        sh_yaw = math.degrees(math.atan2(cr[1] - cl[1], cr[0] - cl[0]))
        out["shoulder_yaw_rel"] = qc.wrap_deg(sh_yaw - yaw)
        if tl and tr:
            hip_yaw = math.degrees(math.atan2(tr[1] - tl[1], tr[0] - tl[0]))
            out["hip_yaw_rel"] = qc.wrap_deg(hip_yaw - yaw)
            out["torso_twist"] = qc.wrap_deg(out["shoulder_yaw_rel"] - out["hip_yaw_rel"])
    return out


def range_of(vals: Sequence[Optional[float]]) -> Optional[float]:
    v = [float(x) for x in vals if x is not None]
    if not v:
        return None
    return max(v) - min(v)


def abs_range(vals: Sequence[Optional[float]]) -> Optional[float]:
    v = [float(x) for x in vals if x is not None]
    if not v:
        return None
    return max(v) - min(v)


# ============================================================================
# Gait metrics
# ============================================================================

def compute_gait(samples: Sequence[Dict[str, Any]], runs: Sequence[Dict[str, Any]], seq: str, pass_name: str = "metrics") -> Dict[str, Any]:
    seq_samples = [s for s in samples if s.get("seq") == seq and s.get("pass") == pass_name and s.get("wall") is not None]
    seq_samples.sort(key=lambda s: s["wall"])
    evs = events_for(runs, seq, pass_name)
    res: Dict[str, Any] = {"seq": seq, "pass": pass_name, "sampleCount": len(seq_samples), "passes": {}}
    if len(seq_samples) < 8:
        res["error"] = "insufficient samples"
        return res
    # Sample dt / effective rate
    dts = [seq_samples[i]["wall"] - seq_samples[i - 1]["wall"] for i in range(1, len(seq_samples))]
    dts_pos = [d for d in dts if d > 0.001]
    res["sampleRateHz"] = round(1.0 / qc.median(dts_pos), 2) if dts_pos else None
    start_wall = float(evs[0]["start_wall"]) if evs else (seq_samples[0]["wall"] + 0.3)
    end_wall = float(evs[-1]["end_wall"]) if evs else (seq_samples[-1]["wall"] - 1.0)
    release_wall = float(evs[-1]["end_wall"]) if evs else end_wall
    res["inputStartWall"] = round(start_wall, 3)
    res["inputEndWall"] = round(end_wall, 3)
    res["inputHoldS"] = round(end_wall - start_wall, 3)
    # steady window
    steady = [s for s in seq_samples if start_wall + STEADY_SKIP_START_S <= s["wall"] <= end_wall - STEADY_SKIP_END_S]
    if len(steady) < 6:
        steady = [s for s in seq_samples if start_wall + 0.32 <= s["wall"] <= end_wall - 0.04]
    res["steadySampleCount"] = len(steady)
    if len(steady) < 4:
        res["error"] = "insufficient steady samples"
        return res
    steady_w0, steady_w1 = steady[0]["wall"], steady[-1]["wall"]
    res["steadyWindowS"] = round(steady_w1 - steady_w0, 3)

    # Foot contact thresholds from foot-above-terrain gaps during steady window
    gls = [foot_gaps(s)[0] for s in seq_samples]
    grs = [foot_gaps(s)[1] for s in seq_samples]
    sgl = [foot_gaps(s)[0] for s in steady if foot_gaps(s)[0] is not None]
    sgr = [foot_gaps(s)[1] for s in steady if foot_gaps(s)[1] is not None]
    if len(sgl) < 3 or len(sgr) < 3:
        res["error"] = "foot ground gaps unavailable"
        return res
    min_l, min_r = min(sgl), min(sgr)
    th_l, th_r = min_l + CONTACT_LIFT_CM, min_r + CONTACT_LIFT_CM
    res["footGapMinCm"] = {"l": round(min_l, 2), "r": round(min_r, 2)}
    res["footGapRangeCm"] = {"l": round(max(sgl) - min_l, 2), "r": round(max(sgr) - min_r, 2)}
    res["contactThresholdCm"] = {"l": round(th_l, 2), "r": round(th_r, 2), "liftAboveMin": CONTACT_LIFT_CM}

    def stance_of(s: Dict[str, Any]) -> Tuple[bool, bool]:
        gl, gr = foot_gaps(s)
        return ((gl is not None and gl <= th_l), (gr is not None and gr <= th_r))

    # per-steady-sample kinematics & pose
    angles = [limb_angles(s) for s in steady]
    speeds = [float(s.get("speed2d") or 0.0) for s in steady]
    res["steadySpeedCmS"] = {"mean": round(qc.mean(speeds), 2), "median": round(float(qc.percentile(speeds, 0.5)), 2),
                             "min": round(min(speeds), 2), "max": round(max(speeds), 2)}
    res["animAssetsSteady"] = sorted(set(str(s.get("anim") or "") for s in steady))
    orders: List[str] = []
    for s in seq_samples:
        a = str(s.get("anim") or "")
        if a and (not orders or orders[-1] != a):
            orders.append(a)
    res["animAssetOrder"] = orders
    # Direction / slip
    slip_angles = []
    vel_dirs = []
    for s in steady:
        vx, vy = float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)
        sp = math.hypot(vx, vy)
        if sp > 60.0:
            vdir = math.degrees(math.atan2(vy, vx))
            vel_dirs.append(vdir)
            slip_angles.append(abs(qc.wrap_deg(vdir - float(s.get("yaw") or 0.0))))
    res["velocityDirectionSteadyDeg"] = round(qc.mean([math.degrees(math.atan2(math.sin(math.radians(d)), math.cos(math.radians(d)))) for d in vel_dirs]), 2) if vel_dirs else None
    res["slipAngleSteadyDeg"] = {"mean": round(qc.mean(slip_angles), 2) if slip_angles else None,
                                 "max": round(max(slip_angles), 2) if slip_angles else None}

    # Joint ranges / stiffness indicators
    key_angles = ["thigh_flex_l", "thigh_flex_r", "knee_flex_l", "knee_flex_r", "arm_flex_l", "arm_flex_r",
                  "elbow_flex_l", "elbow_flex_r", "torso_lean_sagittal", "shoulder_yaw_rel", "hip_yaw_rel", "torso_twist"]
    ang_stats: Dict[str, Any] = {}
    for k in key_angles:
        vals = [a.get(k) for a in angles]
        ang_stats[k] = {"range": qc.rnd(range_of(vals), 2), "mean": qc.rnd(qc.mean([v for v in vals if v is not None]), 2),
                        "min": qc.rnd(min([v for v in vals if v is not None]) if any(v is not None for v in vals) else None, 2),
                        "max": qc.rnd(max([v for v in vals if v is not None]) if any(v is not None for v in vals) else None, 2)}
    res["jointAnglesDeg"] = ang_stats
    res["stiffnessIndicators"] = {
        "thighSwingRangeAvgDeg": qc.rnd(qc.mean([x for x in (ang_stats["thigh_flex_l"]["range"], ang_stats["thigh_flex_r"]["range"]) if x is not None]), 2),
        "kneeFlexRangeAvgDeg": qc.rnd(qc.mean([x for x in (ang_stats["knee_flex_l"]["range"], ang_stats["knee_flex_r"]["range"]) if x is not None]), 2),
        "armSwingRangeAvgDeg": qc.rnd(qc.mean([x for x in (ang_stats["arm_flex_l"]["range"], ang_stats["arm_flex_r"]["range"]) if x is not None]), 2),
        "elbowFlexRangeAvgDeg": qc.rnd(qc.mean([x for x in (ang_stats["elbow_flex_l"]["range"], ang_stats["elbow_flex_r"]["range"]) if x is not None]), 2),
        "torsoTwistRangeDeg": ang_stats["torso_twist"]["range"],
        "torsoLeanRangeDeg": ang_stats["torso_lean_sagittal"]["range"],
    }
    # Pelvis bob / lateral sway relative to local terrain
    pel_h, sway = [], []
    pel_xy = []
    for s in steady:
        pel = get_bone(s, "pelvis")
        gz = hero_ground(s)
        if pel and gz is not None:
            pel_h.append(pel[2] - gz)
        if pel:
            pel_xy.append((pel[0], pel[1]))
        fw, rt, up = local_axes(float(s.get("yaw") or 0.0))
        # pelvis lateral position relative to actor center
        if pel:
            sway.append((pel[0] - float(s["x"])) * rt[0] + (pel[1] - float(s["y"])) * rt[1])
    res["pelvis"] = {"bobRangeCm": qc.rnd(abs_range(pel_h), 2), "lateralSwayRangeCm": qc.rnd(abs_range(sway), 2),
                     "heightAboveGroundMeanCm": qc.rnd(qc.mean(pel_h), 2)}

    # Foot slide in steady window (sensitivity over contact lift thresholds; primary = CONTACT_LIFT_CM)
    def compute_slide(lift_cm: float) -> Dict[str, Any]:
        sl: List[float] = []
        sr: List[float] = []
        st_time = {"l": 0.0, "r": 0.0}
        sl_dist = {"l": 0.0, "r": 0.0}
        thl, thr = min_l + lift_cm, min_r + lift_cm
        for i in range(1, len(seq_samples)):
            s0, s1 = seq_samples[i - 1], seq_samples[i]
            dt = s1["wall"] - s0["wall"]
            if dt <= 0.002 or dt > 0.25:
                continue
            if not (s1["wall"] >= steady_w0 - 0.05 and s0["wall"] <= steady_w1 + 0.05):
                continue
            g0l, g0r = foot_gaps(s0)
            g1l, g1r = foot_gaps(s1)
            f0l, f1l = get_bone(s0, "foot_l"), get_bone(s1, "foot_l")
            f0r, f1r = get_bone(s0, "foot_r"), get_bone(s1, "foot_r")
            if g0l is not None and g1l is not None and f0l and f1l and g0l <= thl and g1l <= thl:
                v = math.hypot(f1l[0] - f0l[0], f1l[1] - f0l[1]) / dt
                sl.append(v); st_time["l"] += dt; sl_dist["l"] += v * dt
            if g0r is not None and g1r is not None and f0r and f1r and g0r <= thr and g1r <= thr:
                v = math.hypot(f1r[0] - f0r[0], f1r[1] - f0r[1]) / dt
                sr.append(v); st_time["r"] += dt; sl_dist["r"] += v * dt

        def slide_stats(vals: List[float]) -> Dict[str, Any]:
            if not vals:
                return {"n": 0}
            return {"n": len(vals), "meanCmS": round(qc.mean(vals), 2), "medianCmS": round(float(qc.percentile(vals, 0.5)), 2),
                    "p95CmS": round(float(qc.percentile(vals, 0.95)), 2), "maxCmS": round(max(vals), 2)}

        return {
            "liftThresholdCm": lift_cm, "left": slide_stats(sl), "right": slide_stats(sr),
            "meanStanceSpeedCmS": qc.rnd(qc.mean([qc.mean(sl) if sl else None, qc.mean(sr) if sr else None]), 2),
            "stanceTimeS": {k: round(v, 2) for k, v in st_time.items()},
            "slideDistanceCm": {k: round(v, 2) for k, v in sl_dist.items()},
            "slideCmPerStanceSecond": {k: qc.rnd(sl_dist[k] / st_time[k], 2) if st_time[k] > 0.05 else None for k in ("l", "r")},
        }

    res["footSlide"] = compute_slide(CONTACT_LIFT_CM)
    res["footSlideSensitivity"] = {("lift%gcm" % l): compute_slide(l) for l in (3.0, 6.0, 8.0)}
    timeline = [(s, stance_of(s)[0], stance_of(s)[1]) for s in seq_samples]

    # Stance episodes / strikes inside steady window.
    # Primary detection uses CONTACT_LIFT_CM (6cm). High-flight run/sprint support phases can be
    # shorter than the ~15-19Hz serialized sample interval, so lift6 may miss contacts on one side.
    # If lift6 yields fewer than 2 strikes per side or no complete same-side cycle, retry actual
    # contact detection with wider lift thresholds (10/12/15cm) and record the threshold used.
    # Primary footSlide metrics stay on lift6 for baseline comparability.
    def compute_gait_events(lift_cm: float) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        thl, thr = min_l + lift_cm, min_r + lift_cm

        def stance_lift(s: Dict[str, Any]) -> Tuple[bool, bool]:
            gl, gr = foot_gaps(s)
            return ((gl is not None and gl <= thl), (gr is not None and gr <= thr))

        def episodes_lift(side: str) -> List[Tuple[float, float]]:
            out = []
            in_ep = False
            t0 = 0.0
            for s in seq_samples:
                w = s["wall"]
                if w < steady_w0 - 0.25 or w > steady_w1 + 0.05:
                    continue
                st = stance_lift(s)[0 if side == "l" else 1]
                if st and not in_ep:
                    in_ep = True
                    t0 = w
                elif not st and in_ep:
                    in_ep = False
                    if w - t0 >= 0.06:
                        out.append((t0, w))
            if in_ep:
                out.append((t0, seq_samples[-1]["wall"]))
            return out

        ep_l, ep_r = episodes_lift("l"), episodes_lift("r")
        strikes = []
        for side, eps in (("L", ep_l), ("R", ep_r)):
            for (t0, t1) in eps:
                if t0 > steady_w0 and t0 < steady_w1:  # ignore episode already in progress at window start
                    ref = nearest_sample(seq_samples, t0)
                    strikes.append((t0, side, ref))
        strikes.sort(key=lambda x: x[0])
        step_lengths, step_times = [], []
        for i in range(1, len(strikes)):
            (t0, sd0, s0), (t1, sd1, s1) = strikes[i - 1], strikes[i]
            if sd0 != sd1 and s0 and s1:
                step_times.append(t1 - t0)
                step_lengths.append(qc.xy_dist((s0["x"], s0["y"], 0), (s1["x"], s1["y"], 0)))
        cycle_times, stride_lengths = [], []
        for side in ("L", "R"):
            st_side = [x for x in strikes if x[1] == side]
            for i in range(1, len(st_side)):
                (t0, _, s0), (t1, _, s1) = st_side[i - 1], st_side[i]
                if s0 and s1:
                    cycle_times.append(t1 - t0)
                    stride_lengths.append(qc.xy_dist((s0["x"], s0["y"], 0), (s1["x"], s1["y"], 0)))
        step_times = [x for x in step_times if x > 1e-3]
        cycle_times = [x for x in cycle_times if x > 1e-3]
        step_med = float(qc.percentile(step_times, 0.5)) if step_times else None
        cyc_med = float(qc.percentile(cycle_times, 0.5)) if cycle_times else None
        step_len_med = float(qc.percentile(step_lengths, 0.5)) if step_lengths else None
        stride_med = float(qc.percentile(stride_lengths, 0.5)) if stride_lengths else None
        ge = {
            "contactLiftCm": round(lift_cm, 2),
            "strikeCount": len(strikes), "strikes": [{"tRel": round(t - start_wall, 3), "side": sd} for t, sd, _ in strikes],
            "stepCount": len(step_lengths),
            "stepLengthCm": {"mean": qc.rnd(qc.mean(step_lengths), 1), "min": qc.rnd(min(step_lengths) if step_lengths else None, 1),
                             "max": qc.rnd(max(step_lengths) if step_lengths else None, 1), "values": [round(x, 1) for x in step_lengths],
                             "median": qc.rnd(step_len_med, 1)},
            "stepTimeS": {"mean": qc.rnd(qc.mean(step_times), 3), "values": [round(x, 3) for x in step_times],
                          "median": qc.rnd(step_med, 3)},
            "cadenceStepsPerMin": qc.rnd(60.0 / qc.mean(step_times), 1) if step_times else None,
            "cadenceStepsPerMinMedian": qc.rnd(60.0 / step_med, 1) if (step_med is not None and step_med > 1e-3) else None,
            "cycleTimeS": {"mean": qc.rnd(qc.mean(cycle_times), 3), "values": [round(x, 3) for x in cycle_times],
                           "median": qc.rnd(cyc_med, 3)},
            "strideLengthCm": {"mean": qc.rnd(qc.mean(stride_lengths), 1), "values": [round(x, 1) for x in stride_lengths],
                               "median": qc.rnd(stride_med, 1)},
            "observedStrikesL": sum(1 for x in strikes if x[1] == "L"), "observedStrikesR": sum(1 for x in strikes if x[1] == "R"),
            "dutyFactor": {sd: qc.rnd(sum(t1 - t0 for t0, t1 in eps) / max(1e-6, steady_w1 - steady_w0), 3) for sd, eps in (("l", ep_l), ("r", ep_r))},
        }
        fp = {"leftStanceSamples": sum(1 for s in steady if stance_lift(s)[0]),
              "rightStanceSamples": sum(1 for s in steady if stance_lift(s)[1]),
              "bothSamples": sum(1 for s in steady if stance_lift(s)[0] and stance_lift(s)[1]),
              "flightSamples": sum(1 for s in steady if (not stance_lift(s)[0]) and (not stance_lift(s)[1]))}
        return ge, fp

    def _consistency_score(ge: Dict[str, Any]):
        cycles = (ge.get("cycleTimeS") or {}).get("values") or []
        steps = (ge.get("stepTimeS") or {}).get("values") or []
        L = ge.get("observedStrikesL") or 0
        R = ge.get("observedStrikesR") or 0
        if L < 2 or R < 2 or not cycles or not steps:
            return None
        mc = float(qc.percentile(cycles, 0.5)); ms = float(qc.percentile(steps, 0.5))
        if mc <= 0.05 or ms <= 0.03:
            return None
        good_c = sum(1 for c in cycles if abs(c - mc) <= 0.25 * mc)
        good_s = sum(1 for s in steps if abs(s - ms) <= 0.25 * ms)
        ratio_ok = 1 if 0.70 <= (mc / (2.0 * ms)) <= 1.40 else 0
        return (ratio_ok, good_c, good_s, min(L, R), len(cycles), -mc)

    primary_ge, _primary_fp = compute_gait_events(CONTACT_LIFT_CM)
    primary_score = _consistency_score(primary_ge)
    adaptive = {"triggered": False, "primaryLiftCm": CONTACT_LIFT_CM,
                "primaryObservedStrikesL": primary_ge.get("observedStrikesL"),
                "primaryObservedStrikesR": primary_ge.get("observedStrikesR"),
                "primaryCycleCount": len((primary_ge.get("cycleTimeS") or {}).get("values") or []),
                "primaryConsistencyScore": list(primary_score) if primary_score else None}
    events = primary_ge
    used_fp = _primary_fp
    used_lift = CONTACT_LIFT_CM
    # keep primary lift6 when its strike events are already consistent (preserves baseline behavior)
    primary_good = bool(primary_score and primary_score[0] == 1 and primary_score[1] >= 2)
    if not primary_good:
        best = None
        candidates = {}
        for cand_lift in (10.0, 12.0, 15.0, 18.0):
            ge2, fp2 = compute_gait_events(cand_lift)
            sc = _consistency_score(ge2)
            candidates[str(cand_lift)] = {"score": list(sc) if sc else None,
                                          "strikesL": ge2.get("observedStrikesL"), "strikesR": ge2.get("observedStrikesR"),
                                          "cycles": (ge2.get("cycleTimeS") or {}).get("values")}
            if sc is not None and (best is None or sc > best[0]):
                best = (sc, cand_lift, ge2, fp2)
        adaptive["candidateScores"] = candidates
        if best is not None:
            _sc, cand_lift, ge2, fp2 = best
            events = ge2
            used_fp = fp2
            used_lift = cand_lift
            adaptive.update({"triggered": True, "usedLiftCm": cand_lift, "selectedScore": list(_sc)})
    events["adaptiveContactFallback"] = adaptive
    if adaptive.get("triggered"):
        # sparse high-flight sampling: use robust median for cadence/cycle/step/stride means
        events["rawMean"] = {
            "cadenceStepsPerMin": events.get("cadenceStepsPerMin"),
            "cycleTimeS": (events.get("cycleTimeS") or {}).get("mean"),
            "stepLengthCm": (events.get("stepLengthCm") or {}).get("mean"),
            "strideLengthCm": (events.get("strideLengthCm") or {}).get("mean"),
        }
        if events.get("cadenceStepsPerMinMedian") is not None:
            events["cadenceStepsPerMin"] = events["cadenceStepsPerMinMedian"]
        if (events.get("cycleTimeS") or {}).get("median") is not None:
            events["cycleTimeS"]["mean"] = events["cycleTimeS"]["median"]
        if (events.get("stepLengthCm") or {}).get("median") is not None:
            events["stepLengthCm"]["mean"] = events["stepLengthCm"]["median"]
        if (events.get("strideLengthCm") or {}).get("median") is not None:
            events["strideLengthCm"]["mean"] = events["strideLengthCm"]["median"]
        events["robustMedianUsed"] = True
    res["gaitEvents"] = events
    res["footSlideAdaptive"] = compute_slide(used_lift)
    res["footSlideAdaptive"]["adaptiveUsed"] = bool(adaptive.get("triggered"))
    res["footSlideAdaptive"]["primaryLiftCm"] = CONTACT_LIFT_CM
    # Both leg phases / ground coverage check (primary lift6 stance_of for comparability with baseline)
    st_l_count = sum(1 for s in steady if stance_of(s)[0])
    st_r_count = sum(1 for s in steady if stance_of(s)[1])
    both = sum(1 for s in steady if stance_of(s)[0] and stance_of(s)[1])
    neither = sum(1 for s in steady if (not stance_of(s)[0]) and (not stance_of(s)[1]))
    n = len(steady)
    res["footPhases"] = {"leftStanceSamples": st_l_count, "rightStanceSamples": st_r_count, "bothSamples": both, "flightSamples": neither,
                         "leftStanceFraction": round(st_l_count / n, 3), "rightStanceFraction": round(st_r_count / n, 3),
                         "flightFraction": round(neither / n, 3), "phaseCovered": bool(st_l_count >= 1 and st_r_count >= 1),
                         "primaryLiftCm": CONTACT_LIFT_CM}
    if adaptive.get("triggered"):
        n2 = max(1, len(steady))
        res["footPhases"].update({
            "adaptiveLiftCm": used_lift,
            "adaptiveLeftStanceFraction": round((used_fp.get("leftStanceSamples") or 0) / n2, 3),
            "adaptiveRightStanceFraction": round((used_fp.get("rightStanceSamples") or 0) / n2, 3),
            "adaptiveFlightFraction": round((used_fp.get("flightSamples") or 0) / n2, 3),
        })

    # Skirt / hem metrics (SK_Guard 57 skirt + 10 front bones; sampled hem tips)
    hem_bones = list(qc.BONES_HEM)
    hem_local: Dict[str, Dict[str, List[float]]] = {b: {"fwd": [], "right": [], "up": []} for b in hem_bones}
    hem_rigid: Dict[str, Dict[str, List[float]]] = {b: {"fwd": [], "right": [], "up": [], "dist": []} for b in hem_bones}
    hem_above_ground: Dict[str, List[float]] = {b: [] for b in hem_bones}
    min_hem_leg = None
    near_frames = 0
    for s in steady:
        pel = get_bone(s, "pelvis")
        gz = hero_ground(s)
        fw, rt, up = local_axes(float(s.get("yaw") or 0.0))
        if pel is None:
            continue
        # Pelvis-rigid frame from hip line (thigh_l -> thigh_r) so pelvis yaw/tilt does not masquerade as skirt swing.
        tl_b, tr_b = get_bone(s, "thigh_l"), get_bone(s, "thigh_r")
        if tl_b and tr_b:
            hyaw = math.degrees(math.atan2(tr_b[1] - tl_b[1], tr_b[0] - tl_b[0]))
            hfw, hrt, hup = local_axes(hyaw)
        else:
            hfw, hrt, hup = fw, rt, up
        legs = {}
        for side in ("l", "r"):
            hip, knee, ankle = get_bone(s, "thigh_" + side), get_bone(s, "calf_" + side), get_bone(s, "foot_" + side)
            if hip and knee and ankle:
                legs[side] = ((hip, knee), (knee, ankle))
        frame_min = None
        for b in hem_bones:
            p = get_bone(s, b)
            if p is None:
                continue
            d = qc.vsub(p, pel)
            hem_local[b]["fwd"].append(qc.vdot(d, fw))
            hem_local[b]["right"].append(qc.vdot(d, rt))
            hem_local[b]["up"].append(qc.vdot(d, up))
            hem_rigid[b]["fwd"].append(qc.vdot(d, hfw))
            hem_rigid[b]["right"].append(qc.vdot(d, hrt))
            hem_rigid[b]["up"].append(qc.vdot(d, hup))
            hem_rigid[b]["dist"].append(qc.vlen(d))
            if gz is not None:
                hem_above_ground[b].append(p[2] - gz)
            for side, segs in legs.items():
                for a, c in segs:
                    dist = qc.point_segment_distance(p, a, c)
                    if min_hem_leg is None or dist < min_hem_leg["dist"]:
                        min_hem_leg = {"hemBone": b, "legSide": side, "dist": float(dist), "distCm": round(dist, 2),
                                       "wall": round(s["wall"], 3), "tRel": round(s["wall"] - start_wall, 3)}
                    if frame_min is None or dist < frame_min:
                        frame_min = dist
        if frame_min is not None and frame_min < 4.0:
            near_frames += 1
    hem_stats = {}
    rigid_ranges = []
    rigid_dist_ranges = []
    for b in hem_bones:
        h = hem_local[b]
        rg = hem_rigid[b]
        fr = max(abs_range(rg["fwd"]) or 0.0, abs_range(rg["right"]) or 0.0, abs_range(rg["up"]) or 0.0)
        dr = abs_range(rg["dist"]) or 0.0
        if rg["fwd"]:
            rigid_ranges.append(fr)
            rigid_dist_ranges.append(dr)
        hem_stats[b] = {
            "fwdRangeCm": qc.rnd(abs_range(h["fwd"]), 2), "lateralRangeCm": qc.rnd(abs_range(h["right"]), 2),
            "verticalRangeCm": qc.rnd(abs_range(h["up"]), 2),
            "pelvisRigidFrameRangeCm": qc.rnd(fr, 2), "pelvisDistanceRangeCm": qc.rnd(dr, 2),
            "heightAboveGroundMeanCm": qc.rnd(qc.mean(hem_above_ground[b]), 2),
            "heightAboveGroundMinCm": qc.rnd(min(hem_above_ground[b]) if hem_above_ground[b] else None, 2),
        }
    all_ranges = [max(v["fwdRangeCm"] or 0.0, v["lateralRangeCm"] or 0.0, v["verticalRangeCm"] or 0.0) for v in hem_stats.values()]
    all_vertical = [v["verticalRangeCm"] for v in hem_stats.values() if v["verticalRangeCm"] is not None]
    res["skirtHem"] = {
        "sampledHemBones": hem_bones,
        "relativeToPelvisWorldYawFrameMaxRangeCm": qc.rnd(max(all_ranges) if all_ranges else None, 2),
        "relativeToPelvisWorldYawFrameMeanRangeCm": qc.rnd(qc.mean(all_ranges), 2) if all_ranges else None,
        "pelvisRigidFrameMaxRangeCm": qc.rnd(max(rigid_ranges) if rigid_ranges else None, 2),
        "pelvisRigidFrameMeanRangeCm": qc.rnd(qc.mean(rigid_ranges), 2) if rigid_ranges else None,
        "pelvisDistanceRangeMaxCm": qc.rnd(max(rigid_dist_ranges) if rigid_dist_ranges else None, 2),
        "verticalRelativeRangeMaxCm": qc.rnd(max(all_vertical) if all_vertical else None, 2),
        "minHeightAboveGroundCm": qc.rnd(min([v["heightAboveGroundMinCm"] for v in hem_stats.values() if v["heightAboveGroundMinCm"] is not None]), 2) if hem_stats else None,
        "hemLegMinDistCm": min_hem_leg["distCm"] if min_hem_leg else None,
        "hemLegClosest": min_hem_leg,
        "samplesWithHemWithin4cmOfLegBone": near_frames,
        "note": "Distance is hem TIP BONE to leg BONE AXIS (thigh/calf segments); mesh surface interpenetration must be confirmed on real frames.",
        "perBone": hem_stats,
    }

    # Start/stop/return-to-idle metrics
    pre_samples = [s for s in seq_samples if s["wall"] < start_wall - 0.02]
    post_samples = [s for s in seq_samples if s["wall"] > release_wall + 0.01]
    pre_speed = round(qc.mean([s.get("speed2d") or 0.0 for s in pre_samples[-3:]]) if pre_samples else 0.0, 2)
    steady_med = float(res["steadySpeedCmS"]["median"])
    accel_t = None
    accel_dist = None
    s_start = nearest_sample(seq_samples, start_wall)
    for s in seq_samples:
        if s["wall"] >= start_wall and (s.get("speed2d") or 0.0) >= 0.9 * steady_med:
            accel_t = s["wall"] - start_wall
            if s_start:
                accel_dist = qc.xy_dist((s["x"], s["y"], 0), (s_start["x"], s_start["y"], 0))
            break
    stop_t = stop_dist = None
    s_rel = nearest_sample(seq_samples, release_wall)
    for s in post_samples:
        if (s.get("speed2d") or 0.0) <= 20.0:
            # require it stays slow for the following sample
            stop_t = s["wall"] - release_wall
            if s_rel:
                stop_dist = qc.xy_dist((s["x"], s["y"], 0), (s_rel["x"], s_rel["y"], 0))
            break
    idle_lat = None
    for s in post_samples:
        if "Idle" in str(s.get("anim") or ""):
            idle_lat = s["wall"] - release_wall
            break
    res["transition"] = {
        "preInputMeanSpeedCmS": pre_speed, "steadyMedianSpeedCmS": round(steady_med, 2),
        "accelTimeTo90PctS": qc.rnd(accel_t, 3), "accelDistanceCm": qc.rnd(accel_dist, 1),
        "stopTimeTo20CmSS": qc.rnd(stop_t, 3), "stopDistanceCm": qc.rnd(stop_dist, 1),
        "returnToIdleAnimLatencyS": qc.rnd(idle_lat, 3),
        "maxVzCmS": qc.rnd(max([abs(float(s.get("vz") or 0.0)) for s in seq_samples]), 1),
        "maxFallFlag": any(bool(s.get("fall")) for s in seq_samples),
        "crouchFlagSeen": any(bool(s.get("crouch")) for s in seq_samples),
        "caphRangeCm": qc.rnd(abs_range([s.get("caph") for s in seq_samples]), 1),
    }
    return res


# ============================================================================
# Idle / Turn / Jump metrics
# ============================================================================

def compute_idle(samples: Sequence[Dict[str, Any]], runs: Sequence[Dict[str, Any]], seq: str) -> Dict[str, Any]:
    ss = [s for s in samples if s.get("seq") == seq and s.get("pass") == "metrics" and s.get("wall")]
    ss.sort(key=lambda s: s["wall"])
    res: Dict[str, Any] = {"seq": seq, "sampleCount": len(ss)}
    if len(ss) < 4:
        return res
    dur = ss[-1]["wall"] - ss[0]["wall"]
    res["durationS"] = round(dur, 2)
    res["speedMeanCmS"] = round(qc.mean([s.get("speed2d") or 0.0 for s in ss]), 2)
    res["animAssets"] = sorted(set(str(s.get("anim") or "") for s in ss))
    sway = {}
    for b in ("head", "hand_l", "hand_r", "spine_04", "pelvis", "foot_l", "foot_r"):
        pts = [get_bone(s, b) for s in ss]
        pts = [p for p in pts if p]
        if len(pts) < 3:
            continue
        mean_p = (qc.mean([p[0] for p in pts]), qc.mean([p[1] for p in pts]), qc.mean([p[2] for p in pts]))
        disp = [qc.vdist(p, mean_p) for p in pts]
        sway[b] = {"maxDispFromMeanCm": round(max(disp), 3), "rangeX": round(abs_range([p[0] for p in pts]), 3),
                   "rangeY": round(abs_range([p[1] for p in pts]), 3), "rangeZ": round(abs_range([p[2] for p in pts]), 3)}
    res["sway"] = sway
    res["maxSwayCm"] = round(max([v["maxDispFromMeanCm"] for v in sway.values()], default=0.0), 3)
    gl = [foot_gaps(s)[0] for s in ss if foot_gaps(s)[0] is not None]
    gr = [foot_gaps(s)[1] for s in ss if foot_gaps(s)[1] is not None]
    res["footGapMeanCm"] = {"l": qc.rnd(qc.mean(gl), 2), "r": qc.rnd(qc.mean(gr), 2)}
    res["footGapStdCm"] = {"l": qc.rnd(qc.stdev(gl), 3), "r": qc.rnd(qc.stdev(gr), 3)}
    res["crouchSeen"] = any(bool(s.get("crouch")) for s in ss)
    res["caphValues"] = sorted(set(s.get("caph") for s in ss if s.get("caph") is not None))
    res["note"] = "Sway amplitude in cm quantifies visible idle motion (skeleton sway, not breathing morphs)."
    return res


def compute_turn(samples: Sequence[Dict[str, Any]], runs: Sequence[Dict[str, Any]], seq: str) -> Dict[str, Any]:
    ss = [s for s in samples if s.get("seq") == seq and s.get("pass") == "metrics" and s.get("wall")]
    ss.sort(key=lambda s: s["wall"])
    evs = events_for(runs, seq, "metrics")
    res: Dict[str, Any] = {"seq": seq, "sampleCount": len(ss), "turnDegRequested": 90.0 if seq.endswith("90") else 180.0}
    if len(evs) < 2 or len(ss) < 10:
        res["error"] = "missing events/samples"
        return res
    t_turn = float(evs[1]["start_wall"])
    w_first_start, w_first_end = float(evs[0]["start_wall"]), float(evs[0]["end_wall"])
    w_second_end = float(evs[1]["end_wall"])
    pre_s = [s for s in ss if w_first_start + 0.45 <= s["wall"] <= w_first_end - 0.03]
    post_s = [s for s in ss if t_turn + 0.85 <= s["wall"] <= w_second_end - 0.04]

    def mean_dir(arr: Sequence[Dict[str, Any]]) -> Optional[float]:
        vx = [float(s.get("vx") or 0.0) for s in arr if math.hypot(float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)) > 80.0]
        vy = [float(s.get("vy") or 0.0) for s in arr if math.hypot(float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)) > 80.0]
        if not vx:
            return None
        return math.degrees(math.atan2(qc.mean(vy), qc.mean(vx)))

    def mean_yaw(arr: Sequence[Dict[str, Any]]) -> Optional[float]:
        vals = [float(s.get("yaw") or 0.0) for s in arr]
        if not vals:
            return None
        return math.degrees(math.atan2(qc.mean([math.sin(math.radians(v)) for v in vals]), qc.mean([math.cos(math.radians(v)) for v in vals])))

    pre_vdir, post_vdir = mean_dir(pre_s), mean_dir(post_s)
    pre_yaw, post_yaw = mean_yaw(pre_s), mean_yaw(post_s)
    res["preVelocityDirectionDeg"] = qc.rnd(pre_vdir, 2)
    res["postVelocityDirectionDeg"] = qc.rnd(post_vdir, 2)
    res["preActorYawDeg"] = qc.rnd(pre_yaw, 2)
    res["postActorYawDeg"] = qc.rnd(post_yaw, 2)
    vel_change = abs(qc.wrap_deg((post_vdir or 0.0) - (pre_vdir or 0.0))) if pre_vdir is not None and post_vdir is not None else None
    yaw_change = abs(qc.wrap_deg((post_yaw or 0.0) - (pre_yaw or 0.0))) if pre_yaw is not None and post_yaw is not None else None
    res["velocityDirectionChangeDeg"] = qc.rnd(vel_change, 1)
    res["actorYawChangeDeg"] = qc.rnd(yaw_change, 1)
    res["turnEventWall"] = round(t_turn, 3)
    # Progress times
    def progress_time(use_yaw: bool, target_deg: float, base_dir: float) -> Tuple[Optional[float], Optional[float]]:
        t90 = None
        first_dir = None
        for s in ss:
            if s["wall"] < t_turn:
                continue
            if use_yaw:
                cur = float(s.get("yaw") or 0.0)
            else:
                vx, vy = float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)
                if math.hypot(vx, vy) < 80.0:
                    continue
                cur = math.degrees(math.atan2(vy, vx))
            prog = abs(qc.wrap_deg(cur - base_dir))
            if first_dir is None:
                first_dir = cur
            if target_deg > 1.0 and prog >= 0.9 * target_deg:
                t90 = s["wall"] - t_turn
                break
        return t90, first_dir
    if pre_vdir is not None and vel_change:
        t90v, _ = progress_time(False, vel_change, pre_vdir)
        res["velocityReach90PctTimeS"] = qc.rnd(t90v, 3)
    if pre_yaw is not None and yaw_change:
        t90y, _ = progress_time(True, yaw_change, pre_yaw)
        res["actorYawReach90PctTimeS"] = qc.rnd(t90y, 3)
    # speed, slip, foot slide during turn
    turn_window = [s for s in ss if t_turn - 0.05 <= s["wall"] <= t_turn + 1.1]
    speeds = [float(s.get("speed2d") or 0.0) for s in turn_window]
    res["minSpeedDuringTurnCmS"] = qc.rnd(min(speeds), 1) if speeds else None
    res["meanSpeedDuringTurnCmS"] = qc.rnd(qc.mean(speeds), 1) if speeds else None
    res["speedDropPctVsPre"] = qc.rnd((1.0 - (min(speeds) / max(1.0, qc.mean([float(s.get("speed2d") or 0.0) for s in pre_s])))) * 100.0, 1) if speeds and pre_s else None
    slips = []
    for s in turn_window:
        vx, vy = float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)
        if math.hypot(vx, vy) > 60.0:
            slips.append((abs(qc.wrap_deg(math.degrees(math.atan2(vy, vx)) - float(s.get("yaw") or 0.0))), s["wall"] - t_turn))
    res["slipAngleTurnDeg"] = {"max": qc.rnd(max([x[0] for x in slips]) if slips else None, 1),
                               "mean": qc.rnd(qc.mean([x[0] for x in slips]) if slips else None, 1)}
    settle = None
    for s in ss:
        if s["wall"] < t_turn + 0.1:
            continue
        vx, vy = float(s.get("vx") or 0.0), float(s.get("vy") or 0.0)
        if math.hypot(vx, vy) > 60.0:
            sl = abs(qc.wrap_deg(math.degrees(math.atan2(vy, vx)) - float(s.get("yaw") or 0.0)))
            if sl <= 12.0:
                settle = s["wall"] - t_turn
                break
    res["slipBelow12DegTimeS"] = qc.rnd(settle, 3)
    # Foot slide during turn window: reuse min gaps over first 0.6s and thresholds
    seg = [s for s in ss if w_first_start + 0.45 <= s["wall"] <= w_second_end - 0.04]
    gl = [foot_gaps(s)[0] for s in seg if foot_gaps(s)[0] is not None]
    gr = [foot_gaps(s)[1] for s in seg if foot_gaps(s)[1] is not None]
    if len(gl) >= 3 and len(gr) >= 3:
        thl, thr = min(gl) + CONTACT_LIFT_CM, min(gr) + CONTACT_LIFT_CM
        sl = []
        tslide = 0.0
        for i in range(1, len(ss)):
            s0, s1 = ss[i - 1], ss[i]
            if s0["wall"] < t_turn or s1["wall"] > min(t_turn + 0.9, w_second_end):
                continue
            dt = s1["wall"] - s0["wall"]
            if not (0.002 < dt < 0.3):
                continue
            g0l, g0r = foot_gaps(s0); g1l, g1r = foot_gaps(s1)
            f0l, f1l = get_bone(s0, "foot_l"), get_bone(s1, "foot_l")
            f0r, f1r = get_bone(s0, "foot_r"), get_bone(s1, "foot_r")
            if g0l is not None and g1l is not None and g0l <= thl and g1l <= thl and f0l and f1l:
                v = math.hypot(f1l[0] - f0l[0], f1l[1] - f0l[1]) / dt
                sl.append(v); tslide += v * dt
            if g0r is not None and g1r is not None and g0r <= thr and g1r <= thr and f0r and f1r:
                v = math.hypot(f1r[0] - f0r[0], f1r[1] - f0r[1]) / dt
                sl.append(v); tslide += v * dt
        res["footSlideDuringTurn"] = {"n": len(sl), "meanCmS": qc.rnd(qc.mean(sl), 2) if sl else None,
                                      "p95CmS": qc.rnd(qc.percentile(sl, 0.95), 2) if sl else None,
                                      "totalSlideCm": qc.rnd(tslide, 2)}
    res["animAssetOrder"] = []
    for s in ss:
        a = str(s.get("anim") or "")
        if a and (not res["animAssetOrder"] or res["animAssetOrder"][-1] != a):
            res["animAssetOrder"].append(a)
    return res


def compute_jump(samples: Sequence[Dict[str, Any]], runs: Sequence[Dict[str, Any]], seq: str = "jump") -> Dict[str, Any]:
    ss = [s for s in samples if s.get("seq") == seq and s.get("pass") == "metrics" and s.get("wall")]
    ss.sort(key=lambda s: s["wall"])
    evs = events_for(runs, seq, "metrics")
    res: Dict[str, Any] = {"seq": seq, "sampleCount": len(ss)}
    if len(ss) < 8:
        res["error"] = "insufficient samples"
        return res
    press_wall = float(evs[0]["start_wall"]) if evs else ss[0]["wall"]
    fall_flags = [bool(s.get("fall")) for s in ss]
    air_idx = [i for i, f in enumerate(fall_flags) if f]
    res["pressWall"] = round(press_wall, 3)
    res["airSamples"] = len(air_idx)
    if not air_idx:
        res["error"] = "no airborne samples"
        return res
    first_air, last_air = ss[air_idx[0]], ss[air_idx[-1]]
    res["takeoffTimeAfterPressS"] = round(first_air["wall"] - press_wall, 3)
    res["airborneFlagDurationS"] = round(last_air["wall"] - first_air["wall"], 3)
    # include half sample on both sides as estimate bounds
    dt_med = qc.median([ss[i]["wall"] - ss[i - 1]["wall"] for i in range(1, len(ss)) if ss[i]["wall"] > ss[i - 1]["wall"]])
    res["airborneEstimatedS"] = round((last_air["wall"] - first_air["wall"]) + (dt_med or 0.05), 3)
    land_after = [s for s in ss if s["wall"] > last_air["wall"] and not bool(s.get("fall"))]
    res["landingSampleWall"] = round(land_after[0]["wall"], 3) if land_after else None
    res["landingAfterPressS"] = round(land_after[0]["wall"] - press_wall, 3) if land_after else None
    air_h = []
    for s in ss[air_idx[0]:air_idx[-1] + 1]:
        gz = hero_ground(s)
        if gz is not None:
            air_h.append((s["z"] - float(s.get("caph") or 88.0)) - gz)
    res["maxFeetClearanceCm"] = qc.rnd(max(air_h) if air_h else None, 1)
    res["maxVzCmS"] = qc.rnd(max([float(s.get("vz") or 0.0) for s in ss]), 1)
    res["minVzCmS"] = qc.rnd(min([float(s.get("vz") or 0.0) for s in ss]), 1)
    res["peakPelvisAboveGroundCm"] = qc.rnd(max([(get_bone(s, "pelvis")[2] - hero_ground(s)) for s in ss if get_bone(s, "pelvis") and hero_ground(s) is not None] or [None]), 1)
    order = []
    for s in ss:
        a = str(s.get("anim") or "")
        if a and (not order or order[-1] != a):
            order.append(a)
    res["animAssetOrder"] = order
    # landing -> idle recovery
    rec = None
    for s in ss:
        if land_after and s["wall"] >= land_after[0]["wall"] and "Idle" in str(s.get("anim") or ""):
            rec = s["wall"] - land_after[0]["wall"]
            break
    res["landToIdleAnimLatencyS"] = qc.rnd(rec, 3)
    # Pre/post stance & hem disturbance proxy
    res["caphValues"] = sorted(set(s.get("caph") for s in ss if s.get("caph") is not None))
    # Skirt hem range during air+landing relative pelvis
    hem_v = {}
    for b in ("skirt_4", "skirt_28", "skirt_32", "skirt_56", "front_l_5", "front_r_5"):
        vals = []
        for s in ss:
            pel, hp = get_bone(s, "pelvis"), get_bone(s, b)
            if pel and hp:
                vals.append(hp[2] - pel[2])
        if vals:
            hem_v[b] = {"verticalRangeCm": qc.rnd(abs_range(vals), 2)}
    res["hemRelativeVerticalRangeCm"] = hem_v
    return res


# ============================================================================
# Perf stats & backlight luma
# ============================================================================

def compute_perf(perf_raw: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    passes = perf_raw.get("passes") or []
    samples_by_id = perf_raw.get("samples") or {}
    summary: Dict[str, Any] = {"passes": {}}
    rows: List[Dict[str, Any]] = []
    for p in passes:
        pid = p.get("runId")
        cap = p.get("capFps")
        ss = samples_by_id.get(pid) or []
        fields = ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs")
        stats = {}
        for f in fields:
            vals = [float(s[f]) for s in ss if s.get(f) is not None]
            stats[f] = qc.summary_stats(vals)
        fm = [float(s["frameMs"]) for s in ss if s.get("frameMs")]
        wall_span = (ss[-1]["wall"] - ss[0]["wall"]) if len(ss) >= 2 else None
        fps_inst = [1000.0 / x for x in fm if x and x > 0.0]
        cap_res = {
            "capFps": cap, "sampleCount": len(ss), "validFrameSamples": len(fm),
            "frameMs": stats["frameMs"], "gameThreadMs": stats["gameThreadMs"], "renderThreadMs": stats["renderThreadMs"],
            "rhiThreadMs": stats["rhiThreadMs"], "gpuMs": stats["gpuMs"],
            "estimatedFpsFromMeanFrameMs": qc.rnd(1000.0 / qc.mean(fm), 2) if fm else None,
            "fpsSampleMean": qc.rnd(qc.mean(fps_inst), 2) if fps_inst else None,
            "fpsSampleP05": qc.rnd(qc.percentile(fps_inst, 0.05), 2) if fps_inst else None,
            "fpsSampleP95": qc.rnd(qc.percentile(fps_inst, 0.95), 2) if fps_inst else None,
            "wallSpanS": qc.rnd(wall_span, 3), "wallSamplingHz": qc.rnd(len(ss) / wall_span, 1) if wall_span else None,
        }
        summary["passes"][str(cap)] = cap_res
        for s in ss:
            rows.append({"pass": pid, "capFps": cap, "wall": s.get("wall"), "t_rel": s.get("t_rel"),
                         "frameMs": s.get("frameMs"), "gameThreadMs": s.get("gameThreadMs"),
                         "renderThreadMs": s.get("renderThreadMs"), "rhiThreadMs": s.get("rhiThreadMs"), "gpuMs": s.get("gpuMs")})
    return summary, rows


def write_frame_tables(out_dir: Path, perf_summary: Dict[str, Any], rows: List[Dict[str, Any]]) -> None:
    qc.json_dump(out_dir / "frame_timings.json", perf_summary)
    cols = ["pass", "capFps", "wall", "t_rel", "frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs"]
    with (out_dir / "frame_timings.csv").open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols)
        wr.writeheader()
        for r in rows:
            wr.writerow(r)


def luma_stats_for_shot(shot_path: Path, roi: Tuple[float, float, float, float]) -> Optional[Dict[str, Any]]:
    try:
        from PIL import Image
        import numpy as np
    except Exception:
        return None
    try:
        im = Image.open(shot_path).convert("RGB")
        w, h = im.size
        x0, y0, x1, y1 = [int(round(v)) for v in (roi[0] * w, roi[1] * h, roi[2] * w, roi[3] * h)]
        arr = np.asarray(im.crop((max(0, x0), max(0, y0), min(w, x1), min(h, y1))).convert("L"), dtype=np.float32)
        if arr.size == 0:
            return None
        return {"roiPx": [max(0, x0), max(0, y0), min(w, x1), min(h, y1)], "roiNorm": list(roi),
                "meanLuma": round(float(arr.mean()), 2), "medianLuma": round(float(np.median(arr)), 2),
                "p10Luma": round(float(np.percentile(arr, 10)), 2), "p90Luma": round(float(np.percentile(arr, 90)), 2),
                "darkFracLt40": round(float((arr < 40).mean()), 3), "darkFracLt60": round(float((arr < 60).mean()), 3)}
    except Exception:
        return None


# ============================================================================
# Contact sheets and clips
# ============================================================================

def _load_font(size: int):
    try:
        from PIL import ImageFont
        for cand in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\msyh.ttc"):
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                continue
    except Exception:
        pass
    try:
        from PIL import ImageFont
        return ImageFont.load_default()
    except Exception:
        return None


def _short_anim(anim: Optional[str]) -> str:
    if not anim:
        return "?"
    s = str(anim)
    for pref in ("MF_Unarmed_", "MM_"):
        if s.startswith(pref):
            s = s[len(pref):]
    return s.replace("_Fwd", "").replace("_Loop", "")


def _label_text(n: int, shot: Dict[str, Any], info: Optional[Dict[str, Any]]) -> str:
    parts = ["#%02d" % n]
    t = shot.get("t_rel")
    if t is not None:
        parts.append("t=%.2fs" % t)
    if info:
        parts.append("v=%d" % round(float(info.get("speed2d") or 0.0)))
        parts.append(_short_anim(info.get("anim")))
        fl = info.get("feet")
        if fl:
            parts.append("L:%s R:%s" % (fl[0], fl[1]))
    return "  ".join(parts)


def make_contact_sheet(out_path: Path, title: str, shots: Sequence[Dict[str, Any]], out_dir: Path,
                       infos: Sequence[Optional[Dict[str, Any]]], cols: int = 3, crop: Optional[str] = None,
                       tile_w: int = 480, tile_h: int = 270) -> Optional[Dict[str, Any]]:
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    if not shots:
        return None
    cap_h, title_h, gap = 34, 44, 12
    if tile_h == 270 and crop != "hem":
        tile_h = 290  # match 1280x772 / 960x579 / 800x483 capture aspect (~1.658) without vertical squash
    rows = int(math.ceil(len(shots) / float(cols)))
    W = cols * tile_w + (cols + 1) * gap
    H = title_h + rows * (tile_h + cap_h + gap) + gap
    sheet = Image.new("RGB", (W, H), (18, 20, 24))
    dr = ImageDraw.Draw(sheet)
    f_title, f_cap = _load_font(20), _load_font(15)
    dr.text((gap, 10), title, fill=(240, 240, 240), font=f_title)
    for i, (sh, info) in enumerate(zip(shots, infos)):
        r, c = divmod(i, cols)
        x = gap + c * (tile_w + gap)
        y = title_h + r * (tile_h + cap_h + gap)
        p = out_dir / sh.get("rel_path", ("screenshots/" + sh.get("file", "")))
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        if crop == "hem":
            box = sh.get("hemCropBox") or (0.20 * im.width, 0.22 * im.height, 0.64 * im.width, 0.99 * im.height)
            x0, y0, x1, y1 = [int(round(v)) for v in box]
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(im.width, x1), min(im.height, y1)
            if x1 - x0 > 30 and y1 - y0 > 30:
                im = im.crop((x0, y0, x1, y1))
        im = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y))
        dr.rectangle([x, y + tile_h, x + tile_w, y + tile_h + cap_h], fill=(28, 31, 38))
        dr.text((x + 6, y + tile_h + 6), _label_text(i + 1, sh, info), fill=(225, 228, 232), font=f_cap)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=89, optimize=True)
    return {"file": out_path.name, "rel_path": str(out_path.relative_to(out_dir)).replace("\\", "/"), "width": W, "height": H,
            "bytes": out_path.stat().st_size, "frames": len(shots), "crop": crop or "full"}


def build_hem_crop_box(shot: Dict[str, Any], info: Optional[Dict[str, Any]], out_dir: Path) -> Optional[List[float]]:
    if not info:
        return None
    W, H = shot.get("pngWidth"), shot.get("pngHeight")
    cx, cy, cz = info.get("cx"), info.get("cy"), info.get("cz")
    cp, cyaw, fov = info.get("cam_pitch"), info.get("cam_yaw"), info.get("fov")
    if not (W and H and cx is not None and cz is not None and cp is not None and cyaw is not None and fov):
        return None
    bones = ["pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"] + list(qc.BONES_HEM)
    pts = []
    for b in bones:
        p = (info.get("bones") or {}).get(b)
        if not p:
            continue
        pr = qc.project_point(p, (cx, cy, cz), cp, cyaw, fov, W, H)
        if pr is not None and 0 <= pr[0] <= W + 150 and 0 <= pr[1] <= H + 80:
            pts.append((max(0, min(W, pr[0])), max(0, min(H, pr[1]))))
    if len(pts) < 4:
        return None
    xs = sorted(p[0] for p in pts); ys = sorted(p[1] for p in pts)
    x0, x1 = xs[0], xs[-1]
    y0, y1 = ys[0], ys[-1]
    if x1 - x0 < 30 or y1 - y0 < 50:
        return None
    pad_x = max(30.0, (x1 - x0) * 0.35)
    pad_top = max(25.0, (y1 - y0) * 0.15)
    pad_bot = max(25.0, (y1 - y0) * 0.18)
    x0, x1 = max(0, x0 - pad_x), min(W, x1 + pad_x)
    y0, y1 = max(0, y0 - pad_top), min(H, y1 + pad_bot)
    # normalize to a 4:3-ish crop for the zoom tile
    cw = x1 - x0; ch = y1 - y0
    target_ar = 440.0 / 300.0
    if cw / max(1.0, ch) < target_ar:
        mid = (x0 + x1) * 0.5; cw = ch * target_ar; x0, x1 = mid - cw / 2, mid + cw / 2
    else:
        mid = (y0 + y1) * 0.5; ch = cw / target_ar; y0, y1 = mid - ch / 2, mid + ch / 2
    # shift inside frame while preserving size
    cw, ch = min(W, x1 - x0), min(H, y1 - y0)
    x0 = max(0, min(W - cw, x0)); y0 = max(0, min(H - ch, y0))
    return [round(x0, 1), round(y0, 1), round(x0 + cw, 1), round(y0 + ch, 1)]


def build_clip(out_dir: Path, seq: str, shots: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    ff = shutil.which("ffmpeg")
    if not ff or len(shots) < 4:
        return None
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    lst = clips_dir / ("_concat_%s.txt" % seq)
    lines = []
    for i, sh in enumerate(shots):
        p = (out_dir / sh["rel_path"]).resolve()
        if not p.exists():
            continue
        if i + 1 < len(shots):
            dur = max(0.08, min(0.8, float(shots[i + 1].get("t_rel") or 0.0) - float(sh.get("t_rel") or 0.0)))
        else:
            dur = 0.35
        lines.append("file '%s'" % str(p).replace("\\", "/").replace("'", "'\\''"))
        lines.append("duration %.3f" % dur)
    if len(lines) < 8:
        return None
    # concat demuxer needs last file repeated to honor its duration
    lines.append(lines[-2])
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = clips_dir / ("%s.mp4" % seq)
    cmd = [ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
           "-vf", "scale=640:-2:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "27", "-movflags", "+faststart", str(out)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if r.returncode == 0 and out.exists() and out.stat().st_size > 1000:
            return {"file": out.name, "rel_path": "clips/" + out.name, "bytes": out.stat().st_size,
                    "frames": len(shots), "durationS": round(sum(float(l.split()[1]) for l in lines[1::2]), 2)}
    except Exception:
        return None
    return None


# ============================================================================
# Analyze whole run
# ============================================================================

def analyze_run(out_dir: Path, make_media: bool = True) -> Dict[str, Any]:
    out_dir = Path(out_dir)
    summary_path = out_dir / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError("summary.json missing in %s" % out_dir)
    summary = qc.json_load(summary_path, {}) or {}
    runs: List[Dict[str, Any]] = summary.get("sequences") or []
    shots_raw = qc.json_load(out_dir / "shots.json", {}) or {}
    shots: List[Dict[str, Any]] = shots_raw.get("shots") or summary.get("screenshots") or []
    perf_raw = qc.json_load(out_dir / "perf_samples.json", {}) or {}
    samples = load_pose_csv(out_dir / "pose_samples.csv")
    print("[ANALYZE] samples=%d shots=%d runs=%d" % (len(samples), len(shots), len(runs)))
    # ---------------- visual enrich: nearest sample + foot states + hem crop boxes
    by_seq_pass: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for s in samples:
        by_seq_pass.setdefault((s.get("seq"), s.get("pass")), []).append(s)
    # per-visual-pass foot contact thresholds (approx for labels only)
    vis_thresholds: Dict[Tuple[str, str], Dict[str, float]] = {}
    for (seq, pn), arr in by_seq_pass.items():
        if pn != "visual":
            continue
        gl = [foot_gaps(s)[0] for s in arr if s.get("speed2d", 0) and (s.get("speed2d") or 0) > 80 and foot_gaps(s)[0] is not None]
        gr = [foot_gaps(s)[1] for s in arr if (s.get("speed2d") or 0) > 80 and foot_gaps(s)[1] is not None]
        if gl and gr:
            vis_thresholds[(seq, pn)] = {"l": min(gl) + CONTACT_LIFT_CM, "r": min(gr) + CONTACT_LIFT_CM}
    shots_labeled: List[Dict[str, Any]] = []
    shot_infos: List[Optional[Dict[str, Any]]] = []
    for sh in shots:
        seq, pn = sh.get("seq"), sh.get("pass")
        info = nearest_sample(by_seq_pass.get((seq, pn), []), sh.get("wall_mid"))
        inf = None
        if info is not None and abs(float(info.get("wall") or 0.0) - float(sh.get("wall_mid") or 0.0)) > 0.45:
            info = None  # stale sample: do not attach misleading labels / crop boxes
        if info is not None:
            gl, gr = foot_gaps(info)
            th = vis_thresholds.get((seq, pn))
            feet = None
            if gl is not None and gr is not None and th:
                feet = ("down" if gl <= th["l"] else "up", "down" if gr <= th["r"] else "up")
            inf = {"sampleWall": info.get("wall"), "sampleDeltaS": round(info["wall"] - float(sh.get("wall_mid") or 0.0), 3),
                   "tRelSample": info.get("t_rel"), "speed2d": info.get("speed2d"), "anim": info.get("anim"),
                   "crouch": info.get("crouch"), "fall": info.get("fall"), "feet": feet,
                   "bones": info.get("bones"), "cx": info.get("cx"), "cy": info.get("cy"), "cz": info.get("cz"),
                   "cam_pitch": info.get("cam_pitch"), "cam_yaw": info.get("cam_yaw"), "fov": info.get("fov")}
        enr = dict(sh)
        enr["labelInfo"] = {k: v for k, v in (inf or {}).items() if k != "bones"}
        if inf:
            box = build_hem_crop_box(sh, inf, out_dir)
            if box:
                enr["hemCropBox"] = box
        shots_labeled.append(enr)
        shot_infos.append(inf)
    qc.json_dump(out_dir / "shots_labeled.json", {"shots": shots_labeled})

    # ---------------- gait metrics
    gait_ids = [sc["id"] for sc in qc.GAIT_SCENARIOS]
    gait: Dict[str, Any] = {}
    for sid in gait_ids:
        gait[sid] = compute_gait(samples, runs, sid, "metrics")
    # FPS passes
    perf_summary, perf_rows = compute_perf(perf_raw)
    write_frame_tables(out_dir, perf_summary, perf_rows)
    fps_gait: Dict[str, Any] = {}
    for cap in sorted(perf_summary.get("passes", {}).keys(), key=lambda x: int(x)):
        seq = "fps_cap%s" % cap
        fps_gait[cap] = {"perf": perf_summary["passes"][cap], "gait": compute_gait(samples, runs, seq, "metrics_gait")}
    # idle, turns, jump
    idle = compute_idle(samples, runs, "idle_front")
    turns = {}
    for tid in ("turn_90", "turn_180"):
        if any(r.get("seq") == tid for r in runs):
            turns[tid] = compute_turn(samples, runs, tid)
    jump = compute_jump(samples, runs, "jump") if any(r.get("seq") == "jump" for r in runs) else {}
    # ---------------- backlight luma stats (fixed tight hero ROI; same framing & idle pose) + jog frames avg
    roi = (0.34, 0.20, 0.50, 0.94)
    backlight: Dict[str, Any] = {"roiNote": "ROI normalized on 960x579 (and 800x483) close follow frames; tight body box x=0.34-0.50W, y=0.20-0.94H; luma 0-255 sRGB; includes thin background margin.",
                                 "shots": {}}
    for sh in shots_labeled:
        key = None
        if sh.get("seq") == "idle_lit" and sh.get("kind") == "idle":
            if "front" in sh["file"]:
                key = "front_lit"
            elif "back" in sh["file"]:
                key = "back_lit"
        elif sh.get("seq") == "backlight_idle" and sh.get("kind") == "backlight":
            if "front" in sh["file"]:
                key = "front_backlit"
            elif "back" in sh["file"]:
                key = "back_backlit"
        if key:
            st = luma_stats_for_shot(out_dir / sh["rel_path"], roi)
            if st:
                st["file"] = sh["file"]
                prev = backlight["shots"].get(key)
                # If a retry frame exists (stale-frame guard), keep the darker (true backlit) capture.
                if prev is None or (key.endswith("backlit") and st["meanLuma"] < prev["meanLuma"]) or (not key.endswith("backlit") and prev.get("file", "") > sh["file"]):
                    backlight["shots"][key] = st
    for pair in (("front_lit", "front_backlit"), ("back_lit", "back_backlit")):
        if pair[0] in backlight["shots"] and pair[1] in backlight["shots"]:
            a, b = backlight["shots"][pair[0]], backlight["shots"][pair[1]]
            backlight["delta_" + pair[0] + "_vs_" + pair[1]] = {
                "meanLumaDelta": round(b["meanLuma"] - a["meanLuma"], 2),
                "meanLumaDropPct": round((1.0 - b["meanLuma"] / max(1e-6, a["meanLuma"])) * 100.0, 1),
                "darkFracLt60Delta": round(b["darkFracLt60"] - a["darkFracLt60"], 3),
            }
    # jog front lit vs backlit average luma over captured frames
    for key, seq in (("jog_front_lit_frames", "jog_front"), ("jog_front_backlit_frames", "backlit_jog_front")):
        arr = []
        for sh in shots_labeled:
            if sh.get("seq") == seq and sh.get("kind") in ("burst", "backlight"):
                st = luma_stats_for_shot(out_dir / sh["rel_path"], roi)
                if st:
                    arr.append(st["meanLuma"])
        if arr:
            backlight[key] = {"frames": len(arr), "meanLumaAvg": round(qc.mean(arr), 2), "values": arr}

    # ---------------- visual coverage & frames metadata
    visual: Dict[str, Any] = {}
    seq_groups: Dict[str, List[Dict[str, Any]]] = {}
    for sh in shots_labeled:
        seq_groups.setdefault(sh.get("seq") or "", []).append(sh)
    for seq, arr in seq_groups.items():
        arr_sorted = sorted(arr, key=lambda x: x.get("wall_mid") or 0.0)
        main_frames = [x for x in arr_sorted if x.get("kind") in ("burst", "gait", "turn", "jump", "backlight", "fps")]
        span = None
        if len(main_frames) >= 2:
            span = round((main_frames[-1].get("wall_mid") or 0.0) - (main_frames[0].get("wall_mid") or 0.0), 3)
        visual[seq] = {"frames": len(arr), "mainFrames": len(main_frames), "spanS": span,
                       "resolutions": sorted(set("%sx%s" % (x.get("pngWidth"), x.get("pngHeight")) for x in arr)),
                       "bytes": sum(int(x.get("bytes") or 0) for x in arr)}
    # attach gait cycle period to visual span coverage
    for sid, gm in gait.items():
        cyc = ((gm.get("gaitEvents") or {}).get("cycleTimeS") or {}).get("mean")
        v = visual.get(sid)
        if v is not None and cyc:
            v["gaitCyclePeriodS"] = cyc
            v["spanCycles"] = round((v.get("spanS") or 0.0) / cyc, 2) if cyc else None

    # ---------------- contact sheets + clips
    media: Dict[str, Any] = {"contactSheets": [], "hemSheets": [], "clips": []}
    if make_media:
        try:
            for seq in seq_groups:
                arr = [x for x in seq_groups[seq] if x.get("kind") in ("burst", "gait", "turn", "jump", "backlight", "fps", "post", "hud", "idle", "pose")]
                if len(arr) < 2:
                    continue
                infos = [shot_infos[shots_labeled.index(x)] for x in arr]
                cols = 3 if len(arr) <= 9 else 4
                title = "%s - %s (%d frames)" % (seq, next((r.get("label") for r in runs if r.get("seq") == seq and r.get("pass") == "visual"), ""), len(arr))
                outp = out_dir / "contact_sheets" / ("sheet_%s.jpg" % seq)
                meta = make_contact_sheet(outp, title[:120], arr, out_dir, infos, cols=cols)
                if meta:
                    media["contactSheets"].append(meta)
                if any(sc["id"] == seq and sc.get("hem") for sc in qc.GAIT_SCENARIOS):
                    outp2 = out_dir / "contact_sheets" / ("hem_%s.jpg" % seq)
                    meta2 = make_contact_sheet(outp2, "HEM ZOOM - " + title[:100], arr, out_dir, infos, cols=3, crop="hem", tile_w=440, tile_h=300)
                    if meta2:
                        media["hemSheets"].append(meta2)
            for seq in ["jog_back", "jog_front", "jog_side_L", "jog_side_R", "sprint_back", "crouch_walk_back", "turn_90", "turn_180", "jump"]:
                arr = [x for x in seq_groups.get(seq, []) if x.get("kind") in ("burst", "gait", "turn", "jump")]
                if arr:
                    cl = build_clip(out_dir, seq, arr)
                    if cl:
                        media["clips"].append(dict(cl, seq=seq))
        except Exception as exc:
            media["error"] = "%s: %s" % (type(exc).__name__, exc)

    # ---------------- analysis checks (acceptance tool)
    achk: List[Dict[str, Any]] = []

    def acheck(name: str, cond: bool, detail: Any = "") -> None:
        achk.append({"name": "analysis: " + name, "pass": bool(cond), "detail": detail})
        print(("[PASS] " if cond else "[FAIL] ") + "analysis: " + name + ((" | " + json.dumps(detail, ensure_ascii=False)[:260]) if detail != "" else ""))

    for sid in gait_ids:
        if sid not in visual and not any(r.get("seq") == sid for r in runs):
            continue
        gm = gait.get(sid, {})
        v = visual.get(sid, {})
        cyc = ((gm.get("gaitEvents") or {}).get("cycleTimeS") or {}).get("mean")
        span = v.get("spanS") or 0.0
        acheck("%s: >=6 real input frames covering >=1 gait cycle" % sid,
               int(v.get("mainFrames") or 0) >= 6 and (cyc is not None and span >= 0.95 * cyc),
               {"mainFrames": v.get("mainFrames"), "spanS": span, "cyclePeriodS": cyc, "spanCycles": v.get("spanCycles")})
        fp = gm.get("footPhases") or {}
        acheck("%s: both left & right stance phases observed in steady gait" % sid,
               bool(fp.get("phaseCovered")) and (gm.get("sampleCount") or 0) >= 10,
               {"leftStanceSamples": fp.get("leftStanceSamples"), "rightStanceSamples": fp.get("rightStanceSamples"),
                "flightFraction": fp.get("flightFraction"), "sampleRateHz": gm.get("sampleRateHz")})
    # turns
    for tid in turns:
        m = turns[tid]
        v = visual.get(tid, {})
        acheck("%s: captured frames during real sharp turn" % tid, int(v.get("mainFrames") or 0) >= 5, {"mainFrames": v.get("mainFrames")})
        acheck("%s: actor yaw rotated > 60%% of requested angle" % tid,
               (m.get("actorYawChangeDeg") or 0) > (0.6 * (m.get("turnDegRequested") or 90)), {"actorYawChangeDeg": m.get("actorYawChangeDeg"), "requested": m.get("turnDegRequested")})
    _logs_head = summary.get("logs") or {}
    _gait_ready = bool(_logs_head.get("gaitReady"))
    if jump:
        acheck("jump: airborne (isFalling) observed with plausible airtime and landing recovery",
               (jump.get("airborneEstimatedS") or 0) > 0.35 and jump.get("landingSampleWall") is not None,
               {"airborneEstimatedS": jump.get("airborneEstimatedS"), "maxFeetClearanceCm": jump.get("maxFeetClearanceCm"), "animOrder": jump.get("animAssetOrder")})
        if _gait_ready:
            _jstates = set(_logs_head.get("stateKeysInSlice") or _logs_head.get("statesInSlice") or [])
            _jroles = set(_logs_head.get("gaitRoles") or [])
            acheck("jump: GaitStudio ABP air/land phases observed (HERO_STATE jump/fall/land + HERO_GAIT roles)",
                   all(k in _jstates for k in ("jump", "fall", "land")) and bool(_jroles & {"air_jump", "air_fall", "land_overlay", "idle"}),
                   {"states": sorted(_jstates), "gaitRoles": sorted(_jroles), "snapshotAnimOrder": jump.get("animAssetOrder")})
        else:
            acheck("jump: Jump + Fall + Land native animation assets observed", all(
                any(k in a for a in (jump.get("animAssetOrder") or [])) for k in ("Jump", "Fall", "Land")), jump.get("animAssetOrder"))
        vj = visual.get("jump", {})
        acheck("jump: >=4 real frames captured", int(vj.get("mainFrames") or 0) >= 4, {"mainFrames": vj.get("mainFrames")})
    if idle:
        acheck("idle: sampled idle animation active (skeleton sways / non-zero max sway)", (idle.get("sampleCount") or 0) >= 10 and (idle.get("maxSwayCm") or 0) > 0.05,
               {"samples": idle.get("sampleCount"), "maxSwayCm": idle.get("maxSwayCm"), "speedMeanCmS": idle.get("speedMeanCmS")})
    # backlight parity
    acheck("backlight: lit & backlit idle front/back + jog frames captured (same framing)",
           all(k in backlight.get("shots", {}) for k in ("front_lit", "front_backlit")) and (backlight.get("jog_front_backlit_frames", {}).get("frames", 0) >= 4),
           {"lumaStatsKeys": sorted(backlight.get("shots", {}).keys()), "backlitJogFrames": (backlight.get("jog_front_backlit_frames") or {}).get("frames")})
    # fps
    if perf_summary.get("passes"):
        for cap in sorted(perf_summary["passes"].keys(), key=lambda x: int(x)):
            p = perf_summary["passes"][cap]
            acheck("fps cap %s: perf samples collected in screenshot-free pass" % cap, int(p.get("validFrameSamples") or 0) >= 20,
                   {"samples": p.get("sampleCount"), "frameMsMean": (p.get("frameMs") or {}).get("mean"), "estFps": p.get("estimatedFpsFromMeanFrameMs")})
        caps = {int(k): v for k, v in perf_summary["passes"].items()}
        if 30 in caps and 60 in caps:
            acheck("fps: cap 30 significantly slower than cap 60 (real frame pacing change)",
                   (caps[30].get("estimatedFpsFromMeanFrameMs") or 999) < 40.0 and (caps[60].get("estimatedFpsFromMeanFrameMs") or 0) > (caps[30].get("estimatedFpsFromMeanFrameMs") or 0) * 1.3,
                   {"cap30Fps": caps[30].get("estimatedFpsFromMeanFrameMs"), "cap60Fps": caps[60].get("estimatedFpsFromMeanFrameMs"),
                    "cap0Fps": caps.get(0, {}).get("estimatedFpsFromMeanFrameMs")})
        for cap, rec in fps_gait.items():
            g = rec.get("gait") or {}
            acheck("fps cap %s: gait replayed & quantified under that cap" % cap,
                   (g.get("sampleCount") or 0) >= 8 and bool((g.get("footPhases") or {}).get("phaseCovered")),
                   {"speedMedian": (g.get("steadySpeedCmS") or {}).get("median"), "cadence": (g.get("gaitEvents") or {}).get("cadenceStepsPerMin"),
                    "stepLen": ((g.get("gaitEvents") or {}).get("stepLengthCm") or {}).get("mean"),
                    "slideCmS": (g.get("footSlide") or {}).get("meanStanceSpeedCmS")})
    # logs + sampled native single-node asset names
    logs = summary.get("logs") or {}
    seen_assets = sorted(set(str(s.get("anim") or "") for s in samples if s.get("anim")))
    need_assets = {"MM_Idle": "idle", "MF_Unarmed_Walk_Fwd": "walk", "MF_Unarmed_Jog_Fwd": "jog",
                   "MM_Jump": "jump", "MM_Fall_Loop": "fall", "MM_Land": "land"}
    missing_assets = [k for k in need_assets if not any(k in a for a in seen_assets)]
    if logs.get("gaitReady"):
        _need_roles = {"idle", "walk", "run", "sprint", "crouch_idle", "crouch_walk", "air_fall"}
        _seen_roles = set(logs.get("gaitRoles") or [])
        _missing_roles = sorted(_need_roles - _seen_roles)
        acheck("GaitStudio ABP driver active; HERO_GAIT roles cover idle/walk/run/sprint/crouch/air",
               not _missing_roles and not logs.get("gaitFallback"),
               {"seenRoles": sorted(_seen_roles), "missing": _missing_roles, "fallback": logs.get("gaitFallback"),
                "overlayTransitions": logs.get("gaitOverlayTransitions")})
    else:
        acheck("sampled single-node animation assets cover idle/walk/jog/jump/fall/land", not missing_assets,
               {"seenAssets": seen_assets, "missing": missing_assets})
    state_keys = set(logs.get("stateKeysInSlice") or logs.get("statesInSlice") or [])
    missing_states = [k for k in qc.EXPECTED_LOG_ANIM_KEYS if k not in state_keys]
    acheck("logs: HERO_STATE keys walk/jog/idle/jump/fall/land observed in this run slice", not missing_states,
           {"seen": sorted(state_keys), "missing": missing_states})
    acheck("logs: HERO_ANIM idle build key observed & note explains transition logging", "idle" in (logs.get("keysAnimInSession") or logs.get("keysAnimInSlice") or []),
           {"animLogKeys": logs.get("keysAnimInSession"), "stateKeys": sorted(state_keys)})
    acheck("logs: crouch on & off logged", bool(logs.get("crouchOn")) and bool(logs.get("crouchOff")), {"on": logs.get("crouchOn"), "off": logs.get("crouchOff")})
    cfg_cloth = ((summary.get("appearanceAudit") or {}).get("configPerformance") or {}).get("disable_cloth")
    cloth_flag = logs.get("buildLogClothFlag")
    if cloth_flag is None:
        joined_hero = "\n".join(logs.get("sessionHeroLines") or [])
        cloth_flag = 1 if logs.get("buildLogHasClothDisabled") else (0 if "cloth_disabled=0" in joined_hero else None)
    cloth_log_ok = (cloth_flag == 1) if cfg_cloth is True else ((cloth_flag == 0) if cfg_cloth is False else (cloth_flag in (0, 1)))
    acheck("logs: build block cloth_disabled matches config (config=%s log=%s), groom_sim=0, no HERO errors in session" % (cfg_cloth, cloth_flag),
           bool(cloth_log_ok) and bool(logs.get("buildLogHasGroomSimOff")) and not (logs.get("errorLines") or []),
           {"configDisableCloth": cfg_cloth, "buildLogClothFlag": cloth_flag, "cloth": logs.get("buildLogHasClothDisabled"),
            "groom": logs.get("buildLogHasGroomSimOff"), "errors": logs.get("errorLines")})

    # ---------------- runtime cloth state (enabled or disabled, config-consistent)
    cloth_body = ((summary.get("appearanceAudit") or {}).get("components") or {}).get("Body") or {}
    cloth_runtime = {
        "configDisableCloth": ((summary.get("appearanceAudit") or {}).get("configPerformance") or {}).get("disable_cloth"),
        "disableClothSimulation": cloth_body.get("disable_cloth_simulation"),
        "allowClothActors": cloth_body.get("allow_cloth_actors"),
        "clothBlendWeight": cloth_body.get("cloth_blend_weight"),
        "clothingSimSuspended": cloth_body.get("clothing_sim_suspended"),
        "clothingInteractor": cloth_body.get("clothing_interactor"),
        "interactor": cloth_body.get("clothing_interactor_info"),
        "buildLogClothFlag": cloth_flag,
        "note": "Runtime switch + UClothingSimulationInteractor telemetry only; simulated cloth particle positions are not exposed to official Python.",
    }

    # ---------------- write analysis.json / metrics.json
    analysis = {
        "runDir": str(out_dir), "summaryTag": summary.get("tag"), "editorPid": summary.get("editorPid"),
        "qaCenter": summary.get("qaCenter"), "generatedAt": qc.iso_now(),
        "gait": gait, "fps": fps_gait, "idle": idle, "turns": turns, "jump": jump,
        "backlight": backlight, "cloth": cloth_runtime, "visual": visual, "media": media, "analysisChecks": achk,
        "limitations": [
            "All input is official MCP InputToolset low-level legacy key/axis injection, not physical keyboard/mouse events and not OS desktop automation.",
            "Pose sampling is serialized over MCP (1 observer session) and read via execute_python; actual rate is reported (sampleRateHz), serialized capture frames temporarily reduce it.",
            "Foot contact is inferred from ankle(foot bone)-to-terrain trace gap threshold (min+%gcm) and is ground-truthed by real screenshots, not by engine foot IK/footstep events. Primary footSlide stays at min+6cm; if lift6 strike detection yields <2 strikes on a side or no complete same-side cycle (high-flight run/sprint sampled at ~15-19Hz), gaitEvents/cycle detection retries actual contact detection at 10/12/15cm and records contactLiftCm + adaptiveContactFallback; footSlideAdaptive reports stance speed at that used lift (primary footPhases retains lift6 counts plus adaptive-lift fractions)." % CONTACT_LIFT_CM,
            "Hem/leg proximity uses sampled hem TIP BONE to leg BONE AXIS distance, not mesh-mesh collision; surface interpenetration is verified visually on real frames.",
            "Hem relative-to-pelvis world-yaw frame range (~24-27 cm) reflects pelvis rotation during gait, NOT independent skirt swing; paired with hem-to-pelvis Euclidean distance range (~0.02 cm) it shows the sampled hem bones stay rigidly attached to the pelvis (no independent skirt-bone animation).",
            "Cloth/ChaosCloth runtime state and UClothingSimulationInteractor telemetry (num_cloths/dynamic/kinematic particles/iterations/substeps/simulation_time_ms) are recorded from the live PIE and hero config; simulated cloth particle positions are not exposed to official Python, so surface interpenetration is verified visually on real frames. Groom simulation remains disabled (groom_sim=0).",
            "Close frames use real game wheel zoom (2 x MouseScrollUp -> ~490 cm) + temporary runtime SpringArm TargetOffset Z=18 cm; game FOV is 55 (up to 58.4 sprint), lag/collision/socket offset stay default.",
            "Backlight luma is a fixed normalized body ROI mean over real captured sRGB pixels (includes thin background margin), not a segmentation mask.",
            "Captured PNG resolutions follow the editor viewport aspect (~1.658): 1280x772 default-camera/HUD stills, 960x579 primary gait frames, 800x483 secondary/turn/jump/fps/backlit frames.",
            "Pose sampling over MCP achieves ~15-17 Hz (observer RPC latency ~60 ms); sprint (cycle ~0.32 s) has only ~5 samples per cycle, so sprint cadence/slide metrics have coarser timing resolution than jog/walk.",
            "t.MaxFPS is changed only in-memory via official console command and restored; 0 = engine uncapped (actual editor frame rate measured).",
        ],
    }
    qc.json_dump(out_dir / "analysis.json", analysis)
    metrics = build_flat_metrics(analysis)
    qc.json_dump(out_dir / "metrics.json", metrics)
    # merge analysis checks + summary back into summary.json
    checks = list(summary.get("checks") or []) + achk
    failed = [c for c in checks if not c.get("pass")]
    summary["checks"] = checks
    summary["passed"] = len(checks) - len(failed)
    summary["failed"] = len(failed)
    summary["result"] = "PASS" if not failed else "FAIL"
    summary["analysis"] = {
        "generatedAt": analysis["generatedAt"],
        "metricsFile": "metrics.json", "analysisFile": "analysis.json",
        "gaitSummary": {k: compact_gait(v) for k, v in gait.items()},
        "fpsSummary": {k: {"perf": compact_perf(v.get("perf") or {}), "gait": compact_gait(v.get("gait") or {})} for k, v in fps_gait.items()},
        "idleSummary": compact_idle(idle), "turnsSummary": {k: compact_turn(v) for k, v in turns.items()},
        "jumpSummary": compact_jump(jump), "backlightSummary": compact_backlight(backlight),
        "media": {"contactSheets": len(media.get("contactSheets", [])), "hemSheets": len(media.get("hemSheets", [])), "clips": len(media.get("clips", []))},
    }
    qc.json_dump(out_dir / "summary.json", summary)
    sizes = dir_sizes(out_dir)
    summary["analysis"]["diskUsageBytes"] = sizes
    qc.json_dump(out_dir / "summary.json", summary)
    print("[ANALYZE] result=%s passed=%d failed=%d sheets=%d hem=%d clips=%d size=%.1fMB" % (
        summary["result"], summary["passed"], summary["failed"], len(media.get("contactSheets", [])), len(media.get("hemSheets", [])),
        len(media.get("clips", [])), sizes.get("total", 0) / 1048576.0))
    return {"summary": summary, "analysis": analysis, "metrics": metrics}


def dir_sizes(root: Path) -> Dict[str, int]:
    out: Dict[str, int] = {"total": 0}
    for p in root.rglob("*"):
        if p.is_file():
            sz = p.stat().st_size
            out["total"] = out.get("total", 0) + sz
            top = p.relative_to(root).parts[0]
            out[top] = out.get(top, 0) + sz
    return out


def compact_gait(g: Dict[str, Any]) -> Dict[str, Any]:
    if not g or g.get("error"):
        return {"error": (g or {}).get("error")}
    ge = g.get("gaitEvents") or {}; fs = g.get("footSlide") or {}; st = g.get("stiffnessIndicators") or {}
    cadence_val = ge.get("cadenceStepsPerMin")
    cyc_raw = (ge.get("cycleTimeS") or {}).get("mean")
    cyc_derived = qc.rnd(120.0 / cadence_val, 3) if cadence_val else cyc_raw
    return {
        "speedMedianCmS": (g.get("steadySpeedCmS") or {}).get("median"), "sampleRateHz": g.get("sampleRateHz"),
        "cadenceStepsPerMin": cadence_val, "stepLengthCmMean": (ge.get("stepLengthCm") or {}).get("mean"),
        "strideLengthCmMean": (ge.get("strideLengthCm") or {}).get("mean"),
        "cycleTimeS": cyc_derived, "cycleTimeRawSameSideMeanS": cyc_raw,
        "gaitEventsContactLiftCm": ge.get("contactLiftCm"),
        "gaitEventsAdaptiveContactFallback": ge.get("adaptiveContactFallback"),
        "footSlideAdaptiveLiftCm": (g.get("footSlideAdaptive") or {}).get("liftThresholdCm"),
        "footSlideAdaptiveMeanCmS": (g.get("footSlideAdaptive") or {}).get("meanStanceSpeedCmS"),
        "footSlideAdaptiveUsed": (g.get("footSlideAdaptive") or {}).get("adaptiveUsed"),
        "footSlideMeanCmS": fs.get("meanStanceSpeedCmS"), "footSlideP95CmS": max((fs.get("left") or {}).get("p95CmS") or 0, (fs.get("right") or {}).get("p95CmS") or 0) or None,
        "slideDistCm": fs.get("slideDistanceCm"),
        "footSlideSensitivityCmS": {k: v.get("meanStanceSpeedCmS") for k, v in (g.get("footSlideSensitivity") or {}).items()},
        "thighSwingRangeDeg": st.get("thighSwingRangeAvgDeg"), "kneeFlexRangeDeg": st.get("kneeFlexRangeAvgDeg"),
        "armSwingRangeDeg": st.get("armSwingRangeAvgDeg"), "elbowFlexRangeDeg": st.get("elbowFlexRangeAvgDeg"),
        "torsoTwistRangeDeg": st.get("torsoTwistRangeDeg"), "torsoLeanRangeDeg": st.get("torsoLeanRangeDeg"),
        "pelvisBobCm": (g.get("pelvis") or {}).get("bobRangeCm"), "pelvisSwayCm": (g.get("pelvis") or {}).get("lateralSwayRangeCm"),
        "pelvisDistanceRangeCm": (g.get("skirtHem") or {}).get("pelvisDistanceRangeMaxCm"),
        "hemPelvisWorldFrameRangeCm": (g.get("skirtHem") or {}).get("relativeToPelvisWorldYawFrameMaxRangeCm"),
        "hemLegMinDistCm": (g.get("skirtHem") or {}).get("hemLegMinDistCm"),
        "hemLegClosest": (g.get("skirtHem") or {}).get("hemLegClosest"),
        "phaseCovered": (g.get("footPhases") or {}).get("phaseCovered"),
        "leftStanceFrac": (g.get("footPhases") or {}).get("leftStanceFraction"), "rightStanceFrac": (g.get("footPhases") or {}).get("rightStanceFraction"),
        "flightFrac": (g.get("footPhases") or {}).get("flightFraction"),
        "accelTimeS": (g.get("transition") or {}).get("accelTimeTo90PctS"), "stopTimeS": (g.get("transition") or {}).get("stopTimeTo20CmSS"),
        "stopDistCm": (g.get("transition") or {}).get("stopDistanceCm"), "idleLatencyS": (g.get("transition") or {}).get("returnToIdleAnimLatencyS"),
        "animOrder": g.get("animAssetOrder"),
    }


def compact_perf(p: Dict[str, Any]) -> Dict[str, Any]:
    return {"capFps": p.get("capFps"), "validFrameSamples": p.get("validFrameSamples"),
            "frameMsMean": (p.get("frameMs") or {}).get("mean"), "frameMsP95": (p.get("frameMs") or {}).get("p95"),
            "gpuMsMean": (p.get("gpuMs") or {}).get("mean"), "gpuMsP95": (p.get("gpuMs") or {}).get("p95"),
            "estFps": p.get("estimatedFpsFromMeanFrameMs"), "fpsSampleP05": p.get("fpsSampleP05")}


def compact_idle(i: Dict[str, Any]) -> Dict[str, Any]:
    return {"durationS": i.get("durationS"), "speedMeanCmS": i.get("speedMeanCmS"), "maxSwayCm": i.get("maxSwayCm"),
            "animAssets": i.get("animAssets"), "sway": {k: v.get("maxDispFromMeanCm") for k, v in (i.get("sway") or {}).items()}}


def compact_turn(t: Dict[str, Any]) -> Dict[str, Any]:
    return {"turnDegRequested": t.get("turnDegRequested"), "velocityDirectionChangeDeg": t.get("velocityDirectionChangeDeg"),
            "actorYawChangeDeg": t.get("actorYawChangeDeg"), "velocityReach90PctTimeS": t.get("velocityReach90PctTimeS"),
            "actorYawReach90PctTimeS": t.get("actorYawReach90PctTimeS"), "minSpeedDuringTurnCmS": t.get("minSpeedDuringTurnCmS"),
            "speedDropPctVsPre": t.get("speedDropPctVsPre"), "slipAngleTurnMaxDeg": (t.get("slipAngleTurnDeg") or {}).get("max"),
            "slipBelow12DegTimeS": t.get("slipBelow12DegTimeS"), "footSlideDuringTurn": t.get("footSlideDuringTurn"),
            "animOrder": t.get("animAssetOrder")}


def compact_jump(j: Dict[str, Any]) -> Dict[str, Any]:
    return {k: j.get(k) for k in ("airborneEstimatedS", "takeoffTimeAfterPressS", "maxFeetClearanceCm", "maxVzCmS", "peakPelvisAboveGroundCm",
                                  "animAssetOrder", "landToIdleAnimLatencyS", "caphValues") if k in j}


def compact_backlight(b: Dict[str, Any]) -> Dict[str, Any]:
    out = {"shots": {k: {kk: vv for kk, vv in v.items() if kk != "file"} for k, v in (b.get("shots") or {}).items()}}
    for k, v in b.items():
        if k.startswith("delta_") or k.endswith("_frames"):
            out[k] = v
    out["roiNote"] = b.get("roiNote")
    return out


def build_flat_metrics(analysis: Dict[str, Any]) -> Dict[str, Any]:
    m: Dict[str, Any] = {"gait": {}, "fps": {}, "idle": {}, "turns": {}, "jump": {}, "backlight": {}, "visual": {}}
    for sid, g in (analysis.get("gait") or {}).items():
        m["gait"][sid] = compact_gait(g) if g and not g.get("error") else {}
    for cap, rec in (analysis.get("fps") or {}).items():
        m["fps"]["cap" + str(cap)] = {"perf": compact_perf(rec.get("perf") or {}), "gait": compact_gait(rec.get("gait") or {})}
    m["idle"] = compact_idle(analysis.get("idle") or {})
    for tid, t in (analysis.get("turns") or {}).items():
        m["turns"][tid] = compact_turn(t)
    m["jump"] = compact_jump(analysis.get("jump") or {})
    m["backlight"] = compact_backlight(analysis.get("backlight") or {})
    cloth = analysis.get("cloth") or {}
    itr = cloth.get("interactor") or {}
    m["cloth"] = {
        "configDisableCloth": cloth.get("configDisableCloth"),
        "disableClothSimulation": cloth.get("disableClothSimulation"),
        "allowClothActors": cloth.get("allowClothActors"),
        "numCloths": itr.get("num_cloths"),
        "dynamicParticles": itr.get("dynamic_particles"),
        "kinematicParticles": itr.get("kinematic_particles"),
        "simulationTimeMs": itr.get("simulation_time_ms"),
    }
    for seq, v in (analysis.get("visual") or {}).items():
        m["visual"][seq] = {k: v.get(k) for k in ("frames", "mainFrames", "spanS", "spanCycles")}
    return m


# ============================================================================
# CLI entry points
# ============================================================================

def analyze_cli(run_dir: Path, make_media: bool = True) -> int:
    try:
        res = analyze_run(run_dir, make_media=make_media)
        s = res["summary"]
        print("RESULT: %s passed=%d failed=%d" % (s.get("result"), s.get("passed"), s.get("failed")))
        print("analysis: %s" % (Path(run_dir) / "analysis.json"))
        print("metrics:  %s" % (Path(run_dir) / "metrics.json"))
        return 0 if s.get("result") == "PASS" else 1
    except Exception as exc:
        print("ANALYZE FAILED: %s: %s" % (type(exc).__name__, exc), sys.stderr)
        return 1


def _flatten(d: Any, prefix: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if isinstance(d, dict):
        for k, v in d.items():
            p = ("%s.%s" % (prefix, k)) if prefix else str(k)
            out.update(_flatten(v, p))
    elif isinstance(d, (int, float)) and not isinstance(d, bool) and d is not None:
        out[prefix] = d
    return out


def compare_runs(base_dir: Path, cand_dir: Path) -> Dict[str, Any]:
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    bm = qc.json_load(base_dir / "metrics.json")
    cm = qc.json_load(cand_dir / "metrics.json")
    if bm is None or cm is None:
        # try analyzing first
        if bm is None:
            bm = analyze_run(base_dir, make_media=False)["metrics"]
        if cm is None:
            cm = analyze_run(cand_dir, make_media=False)["metrics"]
    bf, cf = _flatten(bm), _flatten(cm)
    keys = sorted(set(bf) | set(cf))
    rows = []
    for k in keys:
        b, c = bf.get(k), cf.get(k)
        if not isinstance(b, (int, float)) and not isinstance(c, (int, float)):
            continue
        delta = (c - b) if isinstance(b, (int, float)) and isinstance(c, (int, float)) else None
        pct = (100.0 * delta / b) if (delta is not None and isinstance(b, (int, float)) and abs(b) > 1e-9) else None
        rows.append({"metric": k, "baseline": b, "candidate": c, "delta": round(delta, 4) if delta is not None else None,
                     "pct": round(pct, 2) if pct is not None else None})
    bs = qc.json_load(base_dir / "summary.json", {}) or {}
    cs = qc.json_load(cand_dir / "summary.json", {}) or {}
    out = {
        "baseline": str(base_dir.resolve()), "candidate": str(cand_dir.resolve()), "generatedAt": qc.iso_now(),
        "baselineResult": bs.get("result"), "candidateResult": cs.get("result"),
        "baselineFailedChecks": [c.get("name") for c in (bs.get("checks") or []) if not c.get("pass")],
        "candidateFailedChecks": [c.get("name") for c in (cs.get("checks") or []) if not c.get("pass")],
        "rows": rows,
        "focusDeltas": {r["metric"]: r for r in rows if any(t in r["metric"] for t in (
            "footSlideMeanCmS", "hemLegMinDistCm", "cadenceStepsPerMin", "stepLengthCmMean", "kneeFlexRangeDeg", "thighSwingRangeDeg", "armSwingRangeDeg", "torsoTwistRangeDeg", "pelvisBobCm", "pelvisDistanceRangeCm",
            "hemPelvisWorldFrameRangeCm", "meanLuma", "estFps", "frameMsMean", "accelTimeS", "stopTimeS", "velocityReach90PctTimeS",
            "actorYawReach90PctTimeS", "maxFeetClearanceCm", "airborneEstimatedS"))},
    }
    return out


def compare_cli(base_dir: Path, cand_dir: Path) -> int:
    try:
        res = compare_runs(base_dir, cand_dir)
        out_path = Path(cand_dir) / ("compare_to_%s.json" % Path(base_dir).name)
        qc.json_dump(out_path, res)
        print("BASELINE : %s (%s)" % (res["baseline"], res["baselineResult"]))
        print("CANDIDATE: %s (%s)" % (res["candidate"], res["candidateResult"]))
        if res["candidateFailedChecks"]:
            print("CANDIDATE FAILED CHECKS: %s" % res["candidateFailedChecks"])
        print("\nFOCUS METRIC DELTAS (candidate - baseline):")
        for k, r in sorted(res["focusDeltas"].items()):
            print("  %-70s base=%-10s cand=%-10s delta=%-10s pct=%s" % (k, r["baseline"], r["candidate"], r["delta"], r["pct"]))
        print("\ncompare json: %s" % out_path)
        return 0
    except Exception as exc:
        print("COMPARE FAILED: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="LocomotionQA offline analysis / comparison")
    ap.add_argument("--analyze", default="")
    ap.add_argument("--compare", nargs=2, default=None)
    ap.add_argument("--no-media", action="store_true")
    a = ap.parse_args()
    if a.compare:
        raise SystemExit(compare_cli(Path(a.compare[0]), Path(a.compare[1])))
    if a.analyze:
        raise SystemExit(analyze_cli(Path(a.analyze), make_media=not a.no_media))
    ap.print_help()
    raise SystemExit(2)
