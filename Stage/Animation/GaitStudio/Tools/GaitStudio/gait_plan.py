#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure planning / calibration helpers for Stage/Animation/GaitStudio (no `unreal` import).

Used both by the resident-editor build script (build_gait_assets.py) and by the offline
verifier (verify_gaitstudio.py), so the sample layout, fallback order and speed-rate math
can be exercised on real selection manifests and synthetic fixtures without touching UE.

All outputs are deterministic data. Nothing here runs UE, compiles code, or writes files.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

RATE_SCALE_MIN_DEFAULT = 0.75
RATE_SCALE_MAX_DEFAULT = 1.35
MIN_USABLE_NATURAL_SPEED = 25.0


def role_family(role: str) -> str:
    if role.startswith("crouch_walk"):
        return "crouch_walk"
    if role.startswith("crouch"):
        return "crouch"
    if role.startswith("walk"):
        return "walk"
    if role.startswith("run"):
        return "run"
    if role.startswith("sprint"):
        return "sprint"
    if role.startswith("idle"):
        return "idle"
    return role


def finite_pos(v: Any, minimum: float = MIN_USABLE_NATURAL_SPEED) -> Optional[float]:
    try:
        f = float(v)
    except Exception:
        return None
    if not math.isfinite(f) or f < minimum:
        return None
    return f


def merge_motion_summaries(summaries: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Merge MotionTransfer motion_summary documents (oldest first). Keyed by clip id.

    Each output record carries the measured natural-speed hints that MotionTransfer already
    computes from the real retargeted clip:
      * motion.movedata_speed.avg (baked motion curve, cm/s)
      * postprocess.pre_root_motion.avg_speed_cm_s (source-root speed before root stripping)
      * motion.feet.*.contact_slide_speed_avg_cm_s (in-place stance foot speed magnitude)
    """
    out: Dict[str, Dict[str, Any]] = {}
    for s in summaries:
        if not isinstance(s, dict):
            continue
        hints = s.get("speed_hints") or {}
        for o in s.get("outputs") or []:
            cid = o.get("id")
            if not cid:
                continue
            motion = o.get("motion") or {}
            post = o.get("postprocess") or {}
            pre = post.get("pre_root_motion") or {}
            hint = hints.get(cid) or {}
            md_avg = finite_pos((motion.get("movedata_speed") or {}).get("avg"))
            pre_avg = finite_pos(pre.get("avg_speed_cm_s"))
            if md_avg is None:
                md_avg = finite_pos(hint.get("movedata_speed_avg"))
            if pre_avg is None:
                pre_avg = finite_pos(hint.get("pre_root_avg_speed_cm_s"))
            foot_speeds = []
            for foot in ("foot_l", "foot_r"):
                fd = (motion.get("feet") or {}).get(foot) or {}
                v = finite_pos(fd.get("contact_slide_speed_avg_cm_s"))
                if v is not None:
                    foot_speeds.append(v)
            contact_avg = sum(foot_speeds) / len(foot_speeds) if foot_speeds else None
            out[cid] = {
                "clip_id": cid,
                "status": "retargeted",
                "length_sec": finite_pos(motion.get("length_sec"), 0.01) or finite_pos(o.get("length_sec"), 0.01),
                "movedata_speed_avg": md_avg,
                "pre_root_speed_avg_cm_s": pre_avg,
                "contact_slide_avg_cm_s": contact_avg,
                "motion_report": o.get("motion_report"),
                "root": motion.get("root"),
                "feet": motion.get("feet"),
            }
        for sk in s.get("skipped") or []:
            cid = sk.get("id")
            if cid and cid not in out:
                out[cid] = {"clip_id": cid, "status": sk.get("status") or "skipped", "reason": sk.get("reason")}
        for fl in s.get("failed") or []:
            cid = fl.get("id")
            if cid:
                out[cid] = {"clip_id": cid, "status": fl.get("status") or "failed", "reason": fl.get("reason")}
    return out


def measured_speed_for(clip_id: str, reports: Dict[str, Dict[str, Any]]) -> Tuple[Optional[float], str]:
    rec = reports.get(clip_id)
    if not rec:
        return None, "missing_report"
    for key in ("movedata_speed_avg", "pre_root_speed_avg_cm_s"):
        v = finite_pos(rec.get(key))
        if v is not None:
            return v, key
    # Stance-foot speed in an in-place root-stripped clip is a speed magnitude, usable as last resort
    # for reporting/calibration but explicitly labelled; MotionTransfer's movedata curve is preferred.
    v = finite_pos(rec.get("contact_slide_avg_cm_s"))
    if v is not None:
        return v, "contact_slide_avg_cm_s"
    return None, "no_usable_speed"


def select_roles(asset_map: Dict[str, Any], available: Iterable[str]) -> Dict[str, Any]:
    """Pick the first available candidate for every runtime role.

    `available` contains real output package paths that exist and passed validation in UE.
    Returns {"selected": {role: entry|None}, "tried": {role: [...]}, "problems": [...]}.
    """
    avail = set(available)
    roles = asset_map.get("roles") or {}
    selected: Dict[str, Optional[Dict[str, Any]]] = {}
    tried: Dict[str, List[str]] = {}
    problems: List[str] = []
    for role, cands in roles.items():
        picked = None
        tr = []
        for c in cands:
            pkg = c.get("package")
            tr.append(pkg)
            if pkg in avail:
                picked = c
                break
        selected[role] = picked
        tried[role] = tr
    for role in ("idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk"):
        if selected.get(role) is None:
            problems.append(f"required role unresolved: {role}")
    # ABP overrides need idle + fall; BS needs idle + walk_f + run_f + sprint_f.
    return {"selected": selected, "tried": tried, "problems": problems}


def build_bs_samples(
    asset_map: Dict[str, Any],
    selected: Dict[str, Optional[Dict[str, Any]]],
    reports: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Resolve the BlendSpace sample layout from asset_map['blendspace']['sample_rows'].

    - Each sample resolves `role`, then optional `fallback_role`; optional samples are skipped
      when unresolved instead of being faked with a wrong-direction clip.
    - RateScale = clamp(anchor_speed / natural_speed, [0.75, 1.35]); natural speed comes from the
      real MotionTransfer motion report when available, else a conservative default. Sprint is
      therefore never played faster than 1.35x (no unbounded sprint speed-up).
    """
    reports = reports or {}
    bs = asset_map.get("blendspace") or {}
    axes = bs.get("axes") or []
    lo, hi = bs.get("rate_scale_clamp") or [RATE_SCALE_MIN_DEFAULT, RATE_SCALE_MAX_DEFAULT]
    defaults = bs.get("default_natural_speeds_cm_s") or {}
    samples: List[Dict[str, Any]] = []
    problems: List[str] = []
    skipped: List[Dict[str, Any]] = []
    used_roles: Dict[str, int] = {}
    speeds_used: Dict[str, Dict[str, Any]] = {}
    seen = set()

    def axis_range(i: int) -> Tuple[float, float]:
        if i < len(axes):
            return float(axes[i]["min"]), float(axes[i]["max"])
        return -1.0e9, 1.0e9

    xmin, xmax = axis_range(0)
    ymin, ymax = axis_range(1)
    for row in bs.get("sample_rows") or []:
        speed = float(row.get("speed", 0.0))
        for spec in row.get("samples") or []:
            direction = float(spec.get("direction", 0.0))
            role = spec.get("role")
            entry = selected.get(role)
            role_used = role
            if entry is None:
                fb = spec.get("fallback_role")
                if fb and selected.get(fb) is not None:
                    entry = selected.get(fb)
                    role_used = fb
            if entry is None:
                item = {"row": row.get("row"), "direction": direction, "speed": speed, "role": role,
                        "optional": bool(spec.get("optional"))}
                if spec.get("optional"):
                    skipped.append(item)
                else:
                    problems.append(f"unresolved sample {row.get('row')} dir={direction} role={role}")
                continue
            if not (xmin <= direction <= xmax) or not (ymin <= speed <= ymax):
                problems.append(f"sample out of axis range: dir={direction} speed={speed}")
                continue
            key = (round(direction, 4), round(speed, 4))
            if key in seen:
                problems.append(f"duplicate sample coordinate: {key}")
                continue
            seen.add(key)
            fam = role_family(role)
            default_nat = float(defaults.get(fam, defaults.get("walk", 175.0)))
            measured, src = measured_speed_for(entry["clip_id"], reports)
            if measured is None and role_used != role:
                measured, src = measured_speed_for(selected[role_used]["clip_id"] if selected.get(role_used) else entry["clip_id"], reports)
            if speed <= 0.0:
                rate, natural, rate_src = 1.0, 0.0, "idle"
            else:
                if measured is not None and role_used == role:
                    natural, rate_src = measured, src
                else:
                    # For a fallback clip its own measured speed (if any) still applies.
                    natural, rate_src = (measured, src) if measured is not None else (default_nat, "default")
                rate = max(float(lo), min(float(hi), speed / max(1.0, natural)))
            if speed > 0.0:
                speeds_used[entry["clip_id"]] = {"clip_id": entry["clip_id"], "role": role_used,
                                                 "natural_speed_cm_s": round(natural, 3),
                                                 "speed_source": rate_src, "anchor_speed_cm_s": speed,
                                                 "rate_scale": round(rate, 4)}
            samples.append({
                "role": role_used,
                "role_requested": role,
                "clip_id": entry["clip_id"],
                "package": entry["package"],
                "direction": direction,
                "speed": speed,
                "rate_scale": round(rate, 4),
                "natural_speed_cm_s": round(natural, 3),
                "speed_source": rate_src,
                "fallback_used": role_used != role,
            })
            used_roles[role_used] = used_roles.get(role_used, 0) + 1
    return {
        "samples": samples,
        "problems": problems,
        "skipped_optional": skipped,
        "used_roles": used_roles,
        "clip_calibration": speeds_used,
        "rate_scale_clamp": [float(lo), float(hi)],
    }


# --------------------------------------------------------------------------- jump / land overlay timing heuristics
def _sample_contact_flags(s: Dict[str, Any]) -> Tuple[bool, bool]:
    curves = s.get("curves") or {}
    cl = curves.get("contact_l")
    cr = curves.get("contact_r")
    if cl is not None and cr is not None:
        return float(cl) > 0.5, float(cr) > 0.5
    return False, False


def _bone_z(s: Dict[str, Any], name: str) -> Optional[float]:
    b = (s.get("bones") or {}).get(name)
    if isinstance(b, (list, tuple)) and len(b) >= 3:
        try:
            return float(b[2])
        except Exception:
            return None
    return None


def analyze_jump_takeoff_hold(samples: Sequence[Dict[str, Any]], blend_out_sec: float = 0.14) -> Dict[str, Any]:
    """Estimate how long to hold GASP Jump Start overlay before blending to the fall/base state.

    Heuristic using real retargeted motion-report samples: takeoff is the first sustained frame
    where contact curves for both feet are 0 (or, if curves are absent, when both feet are raised
    >4 cm above their start height). Returns ok=False when samples are insufficient; the builder
    then leaves the jump overlay disabled (base ABP template jump/fall/land still works).
    """
    if not samples or len(samples) < 10:
        return {"ok": False, "hold_sec": None, "reason": "insufficient_samples"}
    t = []
    for s in samples:
        try:
            t.append(float(s.get("t")))
        except Exception:
            t.append(0.0)
    if t[-1] - t[0] < 0.5:
        return {"ok": False, "hold_sec": None, "reason": "clip_too_short"}
    has_curves = all(("contact_l" in (s.get("curves") or {}) and "contact_r" in (s.get("curves") or {})) for s in samples[:5])
    zl0, zr0 = _bone_z(samples[0], "foot_l"), _bone_z(samples[0], "foot_r")
    takeoff_t = None
    for i in range(1, len(samples) - 1):
        if has_curves:
            a = _sample_contact_flags(samples[i])
            b = _sample_contact_flags(samples[i + 1])
            if (not a[0] and not a[1]) and (not b[0] and not b[1]):
                takeoff_t = t[i]
                break
        else:
            zli, zri = _bone_z(samples[i], "foot_l"), _bone_z(samples[i], "foot_r")
            if None in (zl0, zr0, zli, zri):
                continue
            if (zli - zl0 > 4.0) and (zri - zr0 > 4.0):
                takeoff_t = t[i]
                break
    if takeoff_t is None:
        return {"ok": False, "hold_sec": None, "reason": "takeoff_not_found", "contact_curves": has_curves}
    hold = takeoff_t - min(0.05, blend_out_sec * 0.4)
    hold = max(0.22, min(1.20, hold))
    return {
        "ok": True,
        "hold_sec": round(hold, 3),
        "takeoff_t": round(takeoff_t, 3),
        "blend_out_sec": round(blend_out_sec, 3),
        "contact_curves": has_curves,
        "reason": "estimated_from_motion_report",
    }


def analyze_land_recovery_hold(samples: Sequence[Dict[str, Any]], blend_out_sec: float = 0.25) -> Dict[str, Any]:
    """Estimate how long to play the GASP Land overlay before blending back to base locomotion.

    Heuristic: find the pelvis height trough near landing, then the time when pelvis returns to
    within 2.5 cm of the final (settled) pelvis height and stays within 3.0 cm. Clamped to
    [0.45, 1.50] s so the overlay never plays the long idle tail of the 3.83 s source clip.
    """
    if not samples or len(samples) < 12:
        return {"ok": False, "hold_sec": None, "reason": "insufficient_samples"}
    t, z = [], []
    for s in samples:
        pz = _bone_z(s, "pelvis")
        if pz is None:
            return {"ok": False, "hold_sec": None, "reason": "missing_pelvis"}
        try:
            t.append(float(s.get("t")))
        except Exception:
            t.append(0.0)
        z.append(pz)
    if t[-1] - t[0] < 1.0:
        return {"ok": False, "hold_sec": None, "reason": "clip_too_short"}
    n = len(z)
    settled = sum(z[int(n * 0.85):]) / max(1, len(z[int(n * 0.85):]))
    trough_i = min(range(n), key=lambda i: z[i])
    hold_t = None
    for i in range(trough_i, n - 1):
        if abs(z[i] - settled) <= 2.5 and abs(z[i + 1] - settled) <= 3.0:
            # require the next ~0.1s to remain settled
            ok = True
            for j in range(i, min(n, i + 4)):
                if abs(z[j] - settled) > 3.5:
                    ok = False
                    break
            if ok:
                hold_t = t[i]
                break
    if hold_t is None:
        return {"ok": False, "hold_sec": None, "reason": "recovery_not_found", "trough_t": round(t[trough_i], 3)}
    hold = max(0.45, min(1.50, hold_t - 0.10))
    return {
        "ok": True,
        "hold_sec": round(hold, 3),
        "recovery_t": round(hold_t, 3),
        "trough_t": round(t[trough_i], 3),
        "settled_pelvis_z": round(settled, 3),
        "blend_out_sec": round(blend_out_sec, 3),
        "reason": "estimated_from_motion_report",
    }


def clamp_number(v: Any, lo: float, hi: float, default: float) -> float:
    try:
        f = float(v)
    except Exception:
        return default
    if not math.isfinite(f):
        return default
    return max(lo, min(hi, f))
