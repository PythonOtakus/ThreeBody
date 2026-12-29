#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-Python motion naturalness metrics for MotionAudit (no UE dependency).

Input samples are produced by measure_motion.py's in-editor Slate tick sampler:
  {
    "seq": int, "t": float (world seconds), "wall": float (host-independent),
    "dt": float (sampler tick delta, seconds),
    "hero": [x, y, z] cm, "yaw": deg, "vel": [vx, vy, vz] cm/s,
    "speed2d": cm/s, "falling": bool, "capsule_half": cm,
    "bones": {"pelvis": [x,y,z], "foot_l": [...], "foot_r": [...], ...},
    "landing": bool, "crouched": bool
  }
All metric names are exported in JSON; thresholds are provisional and must be
calibrated against real PIE captures before being treated as release gates.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DEFAULT_THRESHOLDS: Dict[str, float] = {
    "foot_contact_band_cm": 3.0,
    "foot_contact_vz_cm_s": 35.0,
    "foot_slip_cm_s_p95": 45.0,
    "foot_slip_pct_p95": 22.0,
    "pose_step_spike_cm": 40.0,
    "pose_step_spike_factor": 3.5,
    "pose_step_spikes_max": 0,
    "frame_gap_max": 0,
    "snap_yaw_step_deg": 18.0,
    "turn_dir_step_max_deg": 25.0,
    "action_missing_max": 0,
    "action_fail_max": 0,
}

TRACKED_BONES = (
    "root", "pelvis", "spine_03", "spine_04", "neck_01", "head",
    "hand_l", "hand_r", "lowerarm_l", "lowerarm_r", "foot_l", "foot_r",
    "ball_l", "ball_r",
)


def wrap180(deg: float) -> float:
    a = math.fmod(deg + 180.0, 360.0)
    if a < 0.0:
        a += 360.0
    return a - 180.0


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(float(v) for v in values)
    idx = int(math.ceil(max(0.0, min(1.0, p)) * len(s))) - 1
    return s[max(0, min(len(s) - 1, idx))]


def stats(values: Sequence[float]) -> Dict[str, float]:
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not vals:
        return {"n": 0, "mean": 0.0, "min": 0.0, "max": 0.0, "p50": 0.0, "p95": 0.0}
    return {
        "n": len(vals),
        "mean": round(sum(vals) / len(vals), 4),
        "min": round(min(vals), 4),
        "max": round(max(vals), 4),
        "p50": round(percentile(vals, 0.50), 4),
        "p95": round(percentile(vals, 0.95), 4),
    }


def _dist3(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))


def _dist2(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def _sample_dt(samples: Sequence[Dict[str, Any]], i: int) -> float:
    if i <= 0:
        return float(samples[i].get("dt") or 0.0)
    a = samples[i - 1].get("t")
    b = samples[i].get("t")
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and b > a:
        return float(b - a)
    return float(samples[i].get("dt") or 0.0)


def foot_metrics(samples: Sequence[Dict[str, Any]], thresholds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    th = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        th.update(thresholds)
    band = float(th["foot_contact_band_cm"])
    vz_limit = float(th["foot_contact_vz_cm_s"])
    out: Dict[str, Any] = {"assumption": "world-space contact from foot height above capsule bottom; flat/mild test spot"}
    all_contact_speeds: List[float] = []
    all_contact_pct: List[float] = []
    for foot in ("foot_l", "foot_r"):
        rel_z: List[Optional[float]] = []
        valid_idx: List[int] = []
        for i, s in enumerate(samples):
            bones = s.get("bones") or {}
            f = bones.get(foot)
            if not isinstance(f, (list, tuple)) or len(f) < 3:
                rel_z.append(None)
                continue
            hero = s.get("hero")
            cap_half = s.get("capsule_half")
            base = None
            if isinstance(hero, (list, tuple)) and len(hero) >= 3:
                base = float(hero[2]) - float(cap_half if isinstance(cap_half, (int, float)) else 88.0)
            else:
                base = 0.0
            rel_z.append(float(f[2]) - float(base))
            valid_idx.append(i)
        if not valid_idx:
            out[foot] = {"n": 0}
            continue
        usable = [float(rel_z[i]) for i in valid_idx if rel_z[i] is not None]
        floor_rel = min(usable)
        contact: List[bool] = [False] * len(samples)
        for i in valid_idx:
            if bool(samples[i].get("falling")):
                continue
            z = float(rel_z[i] or 0.0)
            dt = _sample_dt(samples, i)
            if dt <= 1e-6:
                continue
            pz = rel_z[i - 1] if i > 0 else None
            vz = abs((z - float(pz)) / dt) if pz is not None else 0.0
            if z <= floor_rel + band and vz <= vz_limit:
                contact[i] = True
        speeds: List[float] = []
        pcts: List[float] = []
        run_drifts: List[float] = []
        run_max_steps: List[float] = []
        contact_frames = 0
        i = 0
        n = len(samples)
        while i < n:
            if not contact[i]:
                i += 1
                continue
            start = i
            while i + 1 < n and contact[i + 1]:
                i += 1
            end = i
            contact_frames += end - start + 1
            for j in range(start + 1, end + 1):
                dt = _sample_dt(samples, j)
                if dt <= 1e-6:
                    continue
                fa = (samples[j - 1].get("bones") or {}).get(foot)
                fb = (samples[j].get("bones") or {}).get(foot)
                if not fa or not fb:
                    continue
                step = _dist2(fa, fb)
                v = step / dt
                speeds.append(v)
                hero_v = max(float(samples[j].get("speed2d") or 0.0), float(samples[j].get("speed") or 0.0))
                if hero_v > 30.0:
                    pcts.append(v / hero_v * 100.0)
            fa = (samples[start].get("bones") or {}).get(foot)
            fb = (samples[end].get("bones") or {}).get(foot)
            t0, t1 = samples[start].get("t"), samples[end].get("t")
            if fa and fb and isinstance(t0, (int, float)) and isinstance(t1, (int, float)) and t1 > t0 + 1e-6:
                run_drifts.append(_dist2(fa, fb) / float(t1 - t0))
                run_max_steps.append(_dist2(fa, fb))
            i += 1
        all_contact_speeds.extend(speeds)
        all_contact_pct.extend(pcts)
        out[foot] = {
            "valid_frames": len(valid_idx),
            "contact_frames": contact_frames,
            "contact_fraction": round(contact_frames / max(1, len(samples)), 4),
            "stance_slip_cm_s": stats(speeds),
            "stance_slip_pct_of_hero_speed": stats(pcts),
            "stance_run_count": len(run_drifts),
            "stance_run_speed_cm_s": stats(run_drifts),
            "stance_run_displacement_cm": stats(run_max_steps),
        }
    out["combined"] = {
        "stance_slip_cm_s": stats(all_contact_speeds),
        "stance_slip_pct_of_hero_speed": stats(all_contact_pct),
        "contact_ratio": round(
            (sum(float((out.get(f) or {}).get("contact_fraction") or 0.0) for f in ("foot_l", "foot_r"))) / 2.0, 4),
    }
    return out


def pose_jump_metrics(samples: Sequence[Dict[str, Any]], thresholds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    th = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        th.update(thresholds)
    step_cm: List[float] = []
    step_speed: List[float] = []
    per_bone_max: Dict[str, float] = {}
    timeline: List[Dict[str, Any]] = []
    for i in range(1, len(samples)):
        dt = _sample_dt(samples, i)
        if dt <= 1e-6:
            continue
        ba = samples[i - 1].get("bones") or {}
        bb = samples[i].get("bones") or {}
        worst = 0.0
        worst_bone = ""
        for bone in TRACKED_BONES:
            a, b = ba.get(bone), bb.get(bone)
            if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)):
                continue
            d = _dist3(a, b)
            if d > per_bone_max.get(bone, 0.0):
                per_bone_max[bone] = d
            if d > worst:
                worst, worst_bone = d, bone
        if worst > 0.0:
            step_cm.append(worst)
            step_speed.append(worst / dt)
            timeline.append({"seq": samples[i].get("seq"), "t": samples[i].get("t"), "step_cm": round(worst, 3),
                             "speed_cm_s": round(worst / dt, 2), "bone": worst_bone})
    med = percentile(step_cm, 0.50)
    spike_cut = max(float(th["pose_step_spike_cm"]), med * float(th["pose_step_spike_factor"]))
    spikes = [x for x in timeline if x["step_cm"] > spike_cut]
    return {
        "frames_analyzed": len(step_cm),
        "pose_step_cm": stats(step_cm),
        "pose_step_speed_cm_s": stats(step_speed),
        "per_bone_max_step_cm": {k: round(v, 3) for k, v in sorted(per_bone_max.items())},
        "spike_cutoff_cm": round(spike_cut, 3),
        "spike_count": len(spikes),
        "top_spikes": sorted(timeline, key=lambda x: x["step_cm"], reverse=True)[:8],
    }


def frame_timing_metrics(samples: Sequence[Dict[str, Any]], thresholds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    th = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        th.update(thresholds)
    dts: List[float] = []
    gaps: List[Dict[str, Any]] = []
    for i in range(1, len(samples)):
        dt = _sample_dt(samples, i)
        if dt <= 0.0:
            continue
        dts.append(dt)
        if dt > max(0.08, float(percentile(dts, 0.50) if len(dts) > 3 else 0.0333) * 2.5):
            gaps.append({"seq": samples[i].get("seq"), "t": samples[i].get("t"), "dt": round(dt, 4)})
    dt_stats = stats(dts)
    return {
        "dt_seconds": dt_stats,
        "estimated_sample_hz": round(1.0 / dt_stats["p50"], 2) if dt_stats["p50"] > 0.0 else 0.0,
        "frame_gap_count": len(gaps),
        "frame_gaps": gaps[:12],
        "frame_gap_limit": int(th["frame_gap_max"]),
    }


def turn_metrics(samples: Sequence[Dict[str, Any]], thresholds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    th = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        th.update(thresholds)
    yaw_rates: List[float] = []
    yaw_accels: List[float] = []
    yaw_steps: List[float] = []
    dir_steps: List[float] = []
    snap_frames: List[Dict[str, Any]] = []
    dir_spikes: List[Dict[str, Any]] = []
    prev_yaw: Optional[float] = None
    prev_dir: Optional[float] = None
    prev_rate: Optional[float] = None
    for i, s in enumerate(samples):
        dt = _sample_dt(samples, i)
        if dt <= 1e-6 or i == 0:
            prev_yaw = float(s.get("yaw")) if isinstance(s.get("yaw"), (int, float)) else prev_yaw
            vel = s.get("vel")
            if isinstance(vel, (list, tuple)) and len(vel) >= 2 and math.hypot(float(vel[0]), float(vel[1])) > 8.0:
                prev_dir = math.degrees(math.atan2(float(vel[1]), float(vel[0])))
            continue
        if isinstance(s.get("yaw"), (int, float)) and prev_yaw is not None:
            dyaw = wrap180(float(s["yaw"]) - prev_yaw)
            rate = dyaw / dt
            yaw_steps.append(abs(dyaw))
            yaw_rates.append(abs(rate))
            if prev_rate is not None:
                yaw_accels.append(abs(rate - prev_rate) / dt)
            prev_rate = rate
            if abs(dyaw) > float(th["snap_yaw_step_deg"]):
                snap_frames.append({"seq": s.get("seq"), "t": s.get("t"), "dyaw_deg": round(dyaw, 2), "rate_deg_s": round(rate, 1)})
            prev_yaw = float(s["yaw"])
        vel = s.get("vel")
        if isinstance(vel, (list, tuple)) and len(vel) >= 2 and math.hypot(float(vel[0]), float(vel[1])) > 8.0:
            cur_dir = math.degrees(math.atan2(float(vel[1]), float(vel[0])))
            if prev_dir is not None:
                dd = wrap180(cur_dir - prev_dir)
                dir_steps.append(abs(dd))
                if abs(dd) > float(th["turn_dir_step_max_deg"]):
                    dir_spikes.append({"seq": s.get("seq"), "t": s.get("t"), "dvel_dir_deg": round(dd, 2)})
            prev_dir = cur_dir
    return {
        "yaw_step_deg": stats(yaw_steps),
        "yaw_rate_deg_s": stats(yaw_rates),
        "yaw_accel_deg_s2": stats(yaw_accels),
        "snap_yaw_count": len(snap_frames),
        "snap_yaw_frames": snap_frames[:12],
        "velocity_dir_step_deg": stats(dir_steps),
        "velocity_dir_spikes": len(dir_spikes),
        "velocity_dir_spike_samples": dir_spikes[:12],
    }


def analyze_action_logs(log_lines: Sequence[str], mapped_kinds: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    action_re = re.compile(r"HERO_ACTION kind=(\w+) why=(\w+) duration=([0-9.]+)")
    anim_re = re.compile(r"HERO_ACTION_ANIM(?: driver=(\w+))? kind=(\w+) why=(\w+).*?repeat=(\d+) rapid=(\d+)")
    fail_re = re.compile(r"HERO_ACTION_ANIM_FAIL(?: driver=(\w+))? kind=(\w+)")
    triggers: List[Dict[str, Any]] = []
    anims: List[Dict[str, Any]] = []
    fails: List[Dict[str, Any]] = []
    for line in log_lines:
        if "ThreeBodyHeroNext:" not in line:
            continue
        m = action_re.search(line)
        if m:
            triggers.append({"line": line, "kind": m.group(1), "why": m.group(2), "duration": float(m.group(3))})
        m = anim_re.search(line)
        if m:
            anims.append({"line": line, "kind": m.group(2), "why": m.group(3), "repeat": int(m.group(4)), "rapid": int(m.group(5))})
        m = fail_re.search(line)
        if m:
            fails.append({"line": line, "kind": m.group(2)})
    mapped = set(mapped_kinds or [a["kind"] for a in anims])
    problems: List[str] = []
    per_kind: Dict[str, Dict[str, Any]] = {}
    for kind in sorted({t["kind"] for t in triggers} | {a["kind"] for a in anims} | mapped):
        tk = [t for t in triggers if t["kind"] == kind]
        ak = [a for a in anims if a["kind"] == kind]
        entry: Dict[str, Any] = {"triggers": len(tk), "anims": len(ak), "mapped": kind in mapped}
        if kind in mapped:
            if len(tk) > len(ak):
                entry["missing_anims"] = len(tk) - len(ak)
                problems.append(f"mapped kind={kind} triggers={len(tk)} > anims={len(ak)}")
            elif len(ak) > len(tk):
                entry["orphan_anims"] = len(ak) - len(tk)
                problems.append(f"mapped kind={kind} anims={len(ak)} > triggers={len(tk)}")
        else:
            if len(ak) > 0:
                entry["unexpected_anims"] = len(ak)
                problems.append(f"unmapped kind={kind} unexpectedly animated={len(ak)}")
        entry["repeat_flags"] = sum(1 for a in ak if a["repeat"])
        per_kind[kind] = entry
    if fails:
        problems.append(f"animation_fail_logs={len(fails)}")
    return {
        "triggers_total": len(triggers),
        "anims_total": len(anims),
        "fail_logs": len(fails),
        "per_kind": per_kind,
        "repeat_flags": sum(1 for a in anims if a["repeat"]),
        "rapid_flags": sum(1 for a in anims if a["rapid"]),
        "anims": anims,
        "problems": problems,
        "mapped_kinds": sorted(mapped),
    }


def evaluate_scenario(name: str, samples: Sequence[Dict[str, Any]], log_lines: Optional[Sequence[str]] = None,
                      mapped_kinds: Optional[Sequence[str]] = None,
                      thresholds: Optional[Dict[str, float]] = None,
                      expect_triggers: Optional[Dict[str, int]] = None,
                      scenario_kind: str = "generic") -> Dict[str, Any]:
    th = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        th.update(thresholds)
    fm = foot_metrics(samples, th)
    pj = pose_jump_metrics(samples, th)
    ft = frame_timing_metrics(samples, th)
    tm = turn_metrics(samples, th)
    al = analyze_action_logs(log_lines or [], mapped_kinds)
    checks: List[Dict[str, Any]] = []

    def check(cid: str, ok: bool, detail: Any = "") -> None:
        checks.append({"id": cid, "pass": bool(ok), "detail": detail})

    combined = fm["combined"]
    if samples:
        check("foot_slip_cm_s_p95", combined["stance_slip_cm_s"]["p95"] <= float(th["foot_slip_cm_s_p95"]),
              combined["stance_slip_cm_s"])
        pct = combined["stance_slip_pct_of_hero_speed"]
        if pct["n"] > 0:
            check("foot_slip_pct_p95", pct["p95"] <= float(th["foot_slip_pct_p95"]), pct)
        else:
            check("foot_slip_pct_p95", True, "no locomotion-speed contact samples (idle/action scenario)")
    check("pose_step_spikes", pj["spike_count"] <= int(th["pose_step_spikes_max"]),
          {"spikes": pj["spike_count"], "cutoff_cm": pj["spike_cutoff_cm"], "max_cm": pj["pose_step_cm"]["max"]})
    check("frame_gaps", ft["frame_gap_count"] <= int(th["frame_gap_max"]),
          {"gaps": ft["frame_gap_count"], "dt_p95": ft["dt_seconds"]["p95"]})
    check("yaw_snap", tm["snap_yaw_count"] == 0,
          {"snap": tm["snap_yaw_count"], "max_step_deg": tm["yaw_step_deg"]["max"], "max_rate_deg_s": tm["yaw_rate_deg_s"]["max"]})
    if scenario_kind in ("turn", "loco"):
        check("velocity_dir_smooth", tm["velocity_dir_spikes"] == 0,
              {"spikes": tm["velocity_dir_spikes"], "max_step_deg": tm["velocity_dir_step_deg"]["max"]})
    if log_lines is not None:
        check("action_logs_consistent", len(al["problems"]) == 0, al["problems"])
        check("action_anim_fail", al["fail_logs"] <= int(th["action_fail_max"]), al["fail_logs"])
        if expect_triggers is not None:
            for kind, want in sorted(expect_triggers.items()):
                got = al["per_kind"].get(kind, {}).get("triggers", 0)
                check(f"expected_triggers_{kind}", got >= want, {"want_at_least": want, "got": got})
    failed = [c for c in checks if not c["pass"]]
    return {
        "scenario": name, "kind": scenario_kind, "sample_count": len(samples),
        "metrics": {"foot": fm, "pose": pj, "timing": ft, "turn": tm, "actions": al},
        "checks": checks, "regression_free": len(failed) == 0,
        "failed_checks": [c["id"] for c in failed],
        "thresholds": th,
    }
