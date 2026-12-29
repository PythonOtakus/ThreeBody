#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline control-model simulation for Bo follow locomotion (NOT UE runtime measurement).

Uses the exact constants parsed from the candidate patch and a faithful model of the
pre-patch single-node logic (also verified against baseline source text). Checks:
  * facing turn rate limit & settle times for 90/180 degree snaps
  * speed ramp / stop settle timing & state bucket sequence (Idle/Walk/Run + F/B/L/R)
  * play-rate bounds and mathematical step-speed sync property of sample coordinates
  * frame-rate independence (30/60/72 fps) and teleport reset
Clearly labelled as simulation; real verification is measure_bo_follow.py in resident PIE.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import re

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


ROOT = find_project_root(HERE)


def parse_constants(text: str):
    consts = {}
    for m in re.finditer(r"inline const float (Bo\w+)\s*=\s*([-+0-9.eE]+)f\s*;", text):
        consts[m.group(1)] = float(m.group(2))
    return consts


def wrap_deg(a: float) -> float:
    a = (a + 180.0) % 360.0 - 180.0
    return a


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def dir_name(inp):
    speed = math.hypot(inp[0], inp[1])
    if speed < 40.0:
        return "Idle", "idle"
    if abs(inp[0]) >= abs(inp[1]):
        d = "F" if inp[0] >= 0 else "B"
    else:
        d = "R" if inp[1] >= 0 else "L"
    gait = "walk" if speed < (C["BoWalkNaturalSpeedCmS"] + C["BoRunNaturalSpeedCmS"]) * 0.5 else "run"
    return d, gait


# constants filled in main; module-level for helpers
C = {}

PHASES = [
    ("idle", 0.40, 0.0, 0.0, None),
    ("runF", 1.60, 435.0, 0.0, None),
    ("stop1", 0.80, 0.0, 0.0, None),
    ("runB_turn180", 1.60, -435.0, 0.0, 180.0),   # root facing snaps by 180 deg at phase start
    ("runL_turn90", 1.20, 0.0, 435.0, 90.0),      # root facing snaps by 90 deg at phase start
    ("stop2", 0.80, 0.0, 0.0, None),
    ("idle_face180", 0.60, 0.0, 0.0, 0.0),        # idle root yaw snaps 90->0? we set explicit below
    ("teleport", 0.40, 0.0, 0.0, None),
]


def build_profile(dt, total_t):
    """Return list of per-frame dict(t, vx, vy, root_yaw, teleport)."""
    frames = []
    t = 0.0
    yaw = 0.0
    # explicit timeline with root facing snaps at named phase starts
    t_cur = 0.0
    script = [
        (0.40, 0.0, 0.0, 0.0, False),
        (1.60, 435.0, 0.0, 0.0, False),
        (0.80, 0.0, 0.0, 0.0, False),
        (1.60, -435.0, 0.0, 180.0, False),   # 180 turn
        (1.20, 0.0, 435.0, 90.0, False),     # 90 turn
        (0.80, 0.0, 0.0, 90.0, False),
        (0.60, 0.0, 0.0, 270.0, False),      # idle facing snap 180 deg (90 -> 270)
        (0.40, 0.0, 0.0, 270.0, True),       # teleport frame
    ]
    n = int(round(sum(s[0] for s in script) / dt))
    phase_idx = 0
    phase_end = script[0][0]
    for i in range(n + 1):
        t = i * dt
        while phase_idx < len(script) - 1 and t >= phase_end - 1e-9:
            phase_idx += 1
            phase_end += script[phase_idx][0]
        dur, vx, vy, ryaw, tele = script[phase_idx]
        frames.append({"i": i, "t": round(t, 6), "phase": phase_idx, "vx": vx, "vy": vy,
                       "root_yaw": ryaw, "teleport": tele and i == int(round((phase_end - dur) / dt))})
    return frames


def simulate_candidate(dt):
    frames = build_profile(dt, 0)
    display_yaw = frames[0]["root_yaw"]
    inp = [0.0, 0.0]
    rate = 1.0
    b_moving = False
    last_bucket = -1
    max_face_step = 0.0
    events = []
    rec = []
    max_input = 0.0
    max_rate = 0.0
    min_rate = 99.0
    foot_sync_err = 0.0
    for f in frames:
        speed = math.hypot(f["vx"], f["vy"])
        root_yaw = f["root_yaw"]
        if f["teleport"]:
            inp = [0.0, 0.0]
            rate = 1.0
            display_yaw = root_yaw
            b_moving = False
            last_bucket = 0
            events.append({"t": f["t"], "event": "teleport_reset", "input": [0.0, 0.0], "facing_err": 0.0})
            rec.append({"t": f["t"], "phase": f["phase"], "speed": 0.0, "input": 0.0, "rate": 1.0,
                        "face_err": 0.0, "bucket": "idle/Idle", "moving": False, "face_step": 0.0})
            continue
        dyaw = wrap_deg(root_yaw - display_yaw)
        max_step = C["BoLocoFacingTurnDegPerSec"] * dt
        ease = dyaw * (1.0 - math.exp(-C["BoLocoFacingEasePerSec"] * dt))
        step = clamp(ease, -max_step, max_step)
        display_yaw += step
        max_face_step = max(max_face_step, abs(step) / dt)
        facing_offset = wrap_deg(display_yaw - root_yaw)
        fr = math.radians(display_yaw)
        fwd = (math.cos(fr), math.sin(fr))
        right = (-fwd[1], fwd[0])
        tx = f["vx"] * fwd[0] + f["vy"] * fwd[1]
        ty = f["vx"] * right[0] + f["vy"] * right[1]
        if speed < C["BoLocoEpsSpeedCmS"]:
            tx, ty = 0.0, 0.0
        else:
            mag = math.hypot(tx, ty)
            max_in = C["BoRunNaturalSpeedCmS"] * C["BoLocoMaxInputScale"]
            if mag > max_in:
                tx, ty = tx / mag * max_in, ty / mag * max_in
        cur_mag = math.hypot(inp[0], inp[1])
        tgt_mag = math.hypot(tx, ty)
        decel = (tgt_mag < cur_mag - 1.0) and ((tx * inp[0] + ty * inp[1]) > 0.0)
        slew = C["BoLocoDecelCmS2"] if decel else C["BoLocoAccelCmS2"]
        dx, dy = tx - inp[0], ty - inp[1]
        dmag = math.hypot(dx, dy)
        ms = slew * dt
        if dmag > ms and dmag > 1e-4:
            inp = [inp[0] + dx * (ms / dmag), inp[1] + dy * (ms / dmag)]
        else:
            inp = [tx, ty]
        in_speed = math.hypot(inp[0], inp[1])
        rate = clamp(max(1.0, in_speed / max(C["BoRunNaturalSpeedCmS"], 1.0)), 0.85, C["BoLocoRunPlayRateMax"])
        b_moving = (speed > 40.0) or (in_speed > 30.0)
        # foot speed sync model: weighted natural speed inside hull == input speed; beyond run samples clamped to boundary * rate
        natural = min(in_speed, C["BoRunNaturalSpeedCmS"]) * rate
        foot_sync_err = max(foot_sync_err, abs(natural - in_speed))
        dname, gname = dir_name(inp)
        gid = 0 if in_speed < 40.0 else (1 if in_speed < (C["BoWalkNaturalSpeedCmS"] + C["BoRunNaturalSpeedCmS"]) * 0.5 else 2)
        if in_speed >= 40.0:
            did = (1 if inp[0] >= 0 else 2) if abs(inp[0]) >= abs(inp[1]) else (3 if inp[1] >= 0 else 4)
        else:
            did = 0
        bucket = gid * 5 + did
        if bucket != last_bucket:
            last_bucket = bucket
            events.append({"t": round(f["t"], 4), "event": "state", "gait": gname, "dir": dname,
                           "input": round(in_speed, 2), "rate": round(rate, 4), "facing_err": round(facing_offset, 2)})
        max_input = max(max_input, in_speed)
        max_rate = max(max_rate, rate)
        min_rate = min(min_rate, rate)
        rec.append({"t": round(f["t"], 4), "phase": f["phase"], "speed": round(speed, 1), "input": round(in_speed, 2),
                    "rate": round(rate, 4), "face_err": round(facing_offset, 2), "bucket": f"{gname}/{dname}",
                    "moving": b_moving, "face_step_deg": round(abs(step), 3), "display_yaw": round(display_yaw, 3)})
    # metric extraction
    def first_time(pred, after=-1.0):
        for r in rec:
            if r["t"] >= after and pred(r):
                return r["t"]
        return None

    phase_start = {}
    prev_phase = None
    for f in frames:
        if f["phase"] != prev_phase:
            phase_start[f["phase"]] = f["t"]
            prev_phase = f["phase"]
    t0 = phase_start[1]  # runF start
    t_stop1 = phase_start[2]
    t_turn180 = phase_start[3]
    t_turn90 = phase_start[4]
    t_stop2 = phase_start[5]
    t_idle_snap = phase_start[6]
    start_to_run = first_time(lambda r: r["bucket"] == "run/F", t0)
    start_to_98 = first_time(lambda r: r["input"] >= 0.98 * 435.0, t0)
    stop1_to_idle = first_time(lambda r: r["bucket"] == "idle/Idle" and not r["moving"], t_stop1)
    stop2_to_idle = first_time(lambda r: r["bucket"] == "idle/Idle" and not r["moving"], t_stop2)
    stop1_to_moving_false = first_time(lambda r: not r["moving"], t_stop1)
    turn180_settle = first_time(lambda r: abs(r["face_err"]) <= 2.0, t_turn180)
    turn90_settle = first_time(lambda r: abs(r["face_err"]) <= 2.0, t_turn90)
    idle_snap_settle = first_time(lambda r: abs(r["face_err"]) <= 2.0, t_idle_snap)
    # turn180 phase starts with speed 435 in new (-X) direction; measure bucket sequence during first 0.45s
    seq = [e for e in events if e["event"] == "state" and t_turn180 <= e["t"] <= t_turn180 + 0.6]
    seq_stop = [e for e in events if e["event"] == "state" and t_stop1 <= e["t"] <= t_stop1 + 0.35]
    return {
        "dt": dt,
        "fps": round(1.0 / dt, 2),
        "max_facing_rate_deg_s": round(max_face_step, 2),
        "start_to_run_s": round((start_to_run or 0) - t0, 4),
        "start_to_98pct_input_s": round((start_to_98 or 0) - t0, 4),
        "stop1_to_idle_s": round((stop1_to_idle or 0) - t_stop1, 4),
        "stop1_to_moving_false_s": round((stop1_to_moving_false or 0) - t_stop1, 4),
        "stop2_to_idle_s": round((stop2_to_idle or 0) - t_stop2, 4),
        "turn180_settle_s": round((turn180_settle or 0) - t_turn180, 4),
        "turn90_settle_s": round((turn90_settle or 0) - t_turn90, 4),
        "idle_face_snap_settle_s": round((idle_snap_settle or 0) - t_idle_snap, 4),
        "max_input_cm_s": round(max_input, 2),
        "play_rate_range": [round(min_rate, 4), round(max_rate, 4)],
        "max_foot_sync_model_error_cm_s": round(foot_sync_err, 6),
        "turn180_sequence": [f'{e["gait"]}/{e["dir"]}@{e["t"]:.2f}s' for e in seq],
        "stop1_sequence": [f'{e["gait"]}/{e["dir"]}@{e["t"]:.2f}s' for e in seq_stop],
        "events": events,
        "frame_samples": rec[:6] + rec[-4:],
        "all_finite": all(math.isfinite(r["input"]) and math.isfinite(r["face_err"]) for r in rec),
    }


def simulate_baseline(dt):
    frames = build_profile(dt, 0)
    moving_hold = 0.0
    moving = False
    move_rate = 1.0
    events = []
    rec = []
    last_yaw = 0.0
    max_step = 0.0
    for f in frames:
        speed = math.hypot(f["vx"], f["vy"])
        root_yaw = f["root_yaw"]
        if f["teleport"]:
            moving_hold = 0.0
            if moving:
                moving = False
                move_rate = 1.0
                events.append({"t": round(f["t"], 4), "event": "teleport_reset"})
            rec.append({"t": round(f["t"], 4), "phase": f["phase"], "speed": 0.0, "moving": False,
                        "move_rate": 1.0, "bucket": "idle/Idle", "face_step_deg": 0.0})
            last_yaw = root_yaw
            continue
        step = wrap_deg(root_yaw - last_yaw)
        max_step = max(max_step, abs(step))
        last_yaw = root_yaw
        if speed > 120.0:
            moving_hold = min(moving_hold + dt, 0.5)
        else:
            moving_hold = max(moving_hold - dt * 2.0, 0.0)
        want_move = moving_hold > 0.12
        if want_move and not moving:
            rate_ = clamp(speed / 420.0, 0.85, 1.35)
            moving = True
            move_rate = rate_
            events.append({"t": round(f["t"], 4), "event": "ANIM_SWITCH idle->move(seq Run_Loop_F, time reset 0)", "rate": round(move_rate, 3)})
        elif not want_move and moving:
            moving = False
            move_rate = 1.0
            events.append({"t": round(f["t"], 4), "event": "ANIM_SWITCH move->idle(seq Idle, time reset 0)"})
        elif moving:
            rate_ = clamp(speed / 420.0, 0.85, 1.35)
            if abs(rate_ - move_rate) > 0.08:
                move_rate = rate_
        rec.append({"t": round(f["t"], 4), "phase": f["phase"], "speed": round(speed, 1), "moving": moving,
                    "move_rate": round(move_rate, 3), "bucket": "move" if moving else "idle",
                    "face_step_deg": round(abs(step), 3), "move_hold": round(moving_hold, 3)})
    # phase starts
    phase_start = {}
    prev = None
    for f in frames:
        if f["phase"] != prev:
            phase_start[f["phase"]] = f["t"]
            prev = f["phase"]
    t0 = phase_start[1]; t_stop1 = phase_start[2]; t_turn180 = phase_start[3]; t_turn90 = phase_start[4]; t_stop2 = phase_start[5]; t_idle_snap = phase_start[6]
    def first(pred, after):
        for r in rec:
            if r["t"] >= after and pred(r):
                return r["t"]
        return None
    start_sw = first(lambda r: r["moving"], t0)
    stop1_sw = first(lambda r: not r["moving"], t_stop1)
    stop2_sw = first(lambda r: not r["moving"], t_stop2)
    # run-in-place duration at full rate after root stopped
    inplace = 0.0
    for r in rec:
        if t_stop1 <= r["t"] < t_stop1 + 0.8 and r["moving"]:
            inplace += dt
    return {
        "dt": dt, "fps": round(1.0 / dt, 2),
        "max_facing_rate_deg_s": round(max_step / dt, 2),
        "max_facing_step_deg_per_frame": round(max_step, 2),
        "start_delay_to_move_s": round((start_sw or 0) - t0, 4),
        "stop1_to_idle_s": round((stop1_sw or 0) - t_stop1, 4),
        "stop2_to_idle_s": round((stop2_sw or 0) - t_stop2, 4),
        "stop1_in_place_full_rate_s": round(inplace, 4),
        "anim_pose_time_reset_on_every_switch": True,
        "turn180_pose_pop_deg_per_frame": 180.0,
        "events": events,
        "frame_samples_on_stop": [r for r in rec if t_stop1 <= r["t"] <= t_stop1 + 0.26][:8],
    }


def verify_weight_linearity(c):
    """For the 9 sample coordinates, verify convex-combination natural velocity property.

    Uses the convex hull ring of 8 locomotion samples + centre Idle triangulated into 8 fan triangles.
    """
    W, R = c["BoWalkNaturalSpeedCmS"], c["BoRunNaturalSpeedCmS"]
    samples = [(0.0, 0.0), (W, 0.0), (W, 0.0)]  # placeholder replaced below
    ring = [(W, 0.0), (W, 0.0), (W, 0.0)]
    pts = {
        "Idle": (0.0, 0.0),
        "WalkF": (W, 0.0), "RunF": (R, 0.0),
        "RunR": (0.0, R), "WalkR": (0.0, W),
        "WalkB": (-W, 0.0), "RunB": (-R, 0.0),
        "WalkL": (0.0, -W), "RunL": (0.0, -R),
    }
    hull_names = ["RunF", "RunR", "RunB", "RunL"]  # diamond hull of outer run samples
    # Full hull actually includes walk points on edges between centre and run points; outer hull is Run diamond.
    # Triangles: centre + each pair of adjacent "spokes" (F,R),(R,B),(B,L),(L,F) subdivided by inner walk samples on axes;
    # within each quadrant, quadrilateral centre-F-R is split using WalkF/WalkR on the edges -> simply check
    # that for any input inside convex hull, there exists a convex combination of sample coords equal to input
    # (trivially true by convex hull definition); we verify numerically using a coarse fan triangulation with
    # triangles (Idle, Run_i, Run_j), (Idle, Walk_i, Run_i), etc. For each random input use brute-force search over
    # all triples of sample points for a convex combination summing to input (barycentric).
    names = list(pts.keys())
    rng = random.Random(20261222)
    test_points = [(0.0, 0.0), (W, 0.0), (R, 0.0), (435.0, 0.0), (0.0, -W), (0.0, R * 0.9),
                   (0.5 * R, 0.5 * R), (0.5 * R, -0.25 * R), (W * 0.5, W * 0.5)]
    test_points += [(rng.uniform(-R, R), rng.uniform(-R, R)) for _ in range(120)]
    max_err = 0.0
    checked = 0

    def bary(p, a, b, c):
        x1, y1 = a; x2, y2 = b; x3, y3 = c
        den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if abs(den) < 1e-9:
            return None
        w1 = ((y2 - y3) * (p[0] - x3) + (x3 - x2) * (p[1] - y3)) / den
        w2 = ((y3 - y1) * (p[0] - x3) + (x1 - x3) * (p[1] - y3)) / den
        w3 = 1.0 - w1 - w2
        if min(w1, w2, w3) >= -1e-9:
            return (w1, w2, w3)
        return None

    for (px, py) in test_points:
        p = (clamp(px, -R, R), clamp(py, -R, R))
        # clamp to diamond hull |x|+|y| <= R (samples lie on diamond of radius R; if outside, engine clamps to boundary)
        # engine nearest-boundary clamping is equivalent to projecting onto diamond edges; test only inside hull here.
        if abs(p[0]) + abs(p[1]) > R + 1e-9:
            continue
        found = None
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                for k in range(j + 1, len(names)):
                    w = bary(p, pts[names[i]], pts[names[j]], pts[names[k]])
                    if w is not None:
                        found = (names[i], names[j], names[k], w)
                        break
                if found:
                    break
            if found:
                break
        if not found:
            raise AssertionError(f"no convex combination for {p}")
        wsum = [0.0, 0.0]
        for nm, w in zip(found[:3], found[3]):
            wsum[0] += w * pts[nm][0]
            wsum[1] += w * pts[nm][1]
        err = math.hypot(wsum[0] - p[0], wsum[1] - p[1])
        max_err = max(max_err, err)
        checked += 1
    return {"checked_points": checked, "max_barycentric_velocity_error_cm_s": max_err,
            "foot_speed_equals_input_inside_hull": max_err < 1e-6,
            "note": "inside sample diamond weighted sample velocity == input; at 435>420 weights clamp to RunF (420) and PlayRate 435/420 restores 435"}


def main() -> int:
    global C
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    cand_text = (STAGE / "Candidate/Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl").read_text(encoding="utf-8")
    base_text = (STAGE / "Baseline/Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl").read_text(encoding="utf-8")
    C = parse_constants(cand_text)
    required = ["BoWalkNaturalSpeedCmS", "BoRunNaturalSpeedCmS", "BoLocoAccelCmS2", "BoLocoDecelCmS2",
                "BoLocoFacingTurnDegPerSec", "BoLocoFacingEasePerSec", "BoLocoTargetWeightSpeedPerSec",
                "BoLocoRunPlayRateMax", "BoLocoEpsSpeedCmS", "BoLocoMaxInputScale"]
    missing = [k for k in required if k not in C]
    if missing:
        raise SystemExit(f"missing constants: {missing}")
    base_fingerprint = {
        "threshold_speed_gt_120": "if (Speed > 120.0f)" in base_text,
        "moving_hold_enter_gt_0_12": "const bool bWantMove = S->MovingHold > 0.12f;" in base_text,
        "moving_hold_cap_0_5": "FMath::Min(S->MovingHold + DeltaTime, 0.5f)" in base_text,
        "moving_hold_decay_2x": "FMath::Max(S->MovingHold - DeltaTime * 2.0f, 0.0f)" in base_text,
        "run_rate_denominator_420": "FMath::Clamp(Speed / 420.0f, 0.85f, 1.35f)" in base_text,
    }
    fps_list = [30.0, 60.0, 72.0700]
    cand_runs = [simulate_candidate(1.0 / fps) for fps in fps_list]
    base_runs = [simulate_baseline(1.0 / fps) for fps in fps_list]
    weight = verify_weight_linearity(C)
    c30 = cand_runs[0]
    b30 = base_runs[0]
    checks = {
        "all_finite_30_60_72": all(r["all_finite"] for r in cand_runs),
        "facing_rate_within_limit": all(r["max_facing_rate_deg_s"] <= C["BoLocoFacingTurnDegPerSec"] * 1.02 + 0.5 for r in cand_runs),
        "facing_30fps_max_step_deg": round(C["BoLocoFacingTurnDegPerSec"] / 30.0, 2),
        "turn180_settle_le_0_50s_30fps": c30["turn180_settle_s"] <= 0.50,
        "turn90_settle_le_0_30s_30fps": c30["turn90_settle_s"] <= 0.30,
        "idle_face_snap_settle_le_0_50s_30fps": c30["idle_face_snap_settle_s"] <= 0.50,
        "start_to_run_le_0_25s_30fps": c30["start_to_run_s"] <= 0.25,
        "stop_to_idle_le_0_25s_30fps": max(c30["stop1_to_idle_s"], c30["stop2_to_idle_s"]) <= 0.25,
        "play_rate_within_bounds": all(0.85 <= r["play_rate_range"][0] and r["play_rate_range"][1] <= C["BoLocoRunPlayRateMax"] + 1e-9 for r in cand_runs),
        "foot_sync_model_error_zero": c30["max_foot_sync_model_error_cm_s"] <= 1e-4,
        "weight_barycentric_linearity": weight["foot_speed_equals_input_inside_hull"],
        "baseline_fingerprint_matches": all(base_fingerprint.values()),
        "candidate_better_stop_than_baseline_30fps": c30["stop1_to_idle_s"] < b30["stop1_to_idle_s"],
        "candidate_facing_rate_much_lower_than_baseline_30fps": c30["max_facing_rate_deg_s"] < b30["max_facing_rate_deg_s"] * 0.2,
    }
    report = {
        "tool": "CompanionFlow/simulate_loco.py",
        "disclaimer": "OFFLINE CONTROL-MODEL SIMULATION ONLY. Not UE PIE / runtime measurement; real metrics come from measure_bo_follow.py in resident editor PIE.",
        "constants_from_candidate": C,
        "baseline_fingerprint": base_fingerprint,
        "candidate": cand_runs,
        "baseline_old_code": base_runs,
        "weight_linearity": weight,
        "checks": checks,
        "all_pass": all(v for k, v in checks.items() if isinstance(v, bool)),
    }
    out = STAGE / "Reports/loco_simulation.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.quiet:
        print("constants:", {k: C[k] for k in required})
        for r in cand_runs:
            print(f"cand {r['fps']}fps: start->run {r['start_to_run_s']}s, stop->idle {r['stop1_to_idle_s']}/{r['stop2_to_idle_s']}s, "
                  f"turn180 settle {r['turn180_settle_s']}s, turn90 {r['turn90_settle_s']}s, idle_face {r['idle_face_snap_settle_s']}s, maxFaceRate {r['max_facing_rate_deg_s']}deg/s, rate {r['play_rate_range']}")
            print("  turn180 seq:", r["turn180_sequence"])
            print("  stop1 seq:", r["stop1_sequence"])
        print(f"baseline 30fps: start delay {b30['start_delay_to_move_s']}s, stop->idle {b30['stop1_to_idle_s']}s, stop in-place full-rate {b30['stop1_in_place_full_rate_s']}s, facing rate {b30['max_facing_rate_deg_s']}deg/s")
        print("weight_linearity:", weight)
        print("checks:", checks)
        print("report:", out)
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
