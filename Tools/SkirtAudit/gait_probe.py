#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Continuous gait penetration probe for ThreeBody traveler (HeroNext / SK_Guard).

Two modes:
  1. Live PIE capture (official resident editor MCP only):
       python Tools/SkirtAudit/gait_probe.py --expected-pid <PID> --out-dir <dir>
     * refuses unless the official MCP server reports the expected resident editor PID + project;
     * never starts/stops PIE, never closes/restarts/kills processes, never opens standalone windows,
       never edits Source/Config/Assets, never compiles;
     * registers a Python Slate post-tick callback in the already-running editor for the duration of
       each phase and captures every rendered tick while MCP InputToolset holds W / Shift+W;
     * samples hero velocity, body cloth runtime flags + UClothingSimulationInteractor telemetry
       (num_cloths / dynamic / kinematic particles / iterations / simulation time ms), and world-space
       bone transforms of the 78 bones used by SK_Guard section 0 (MI_Guard_Skirt) + leg collider bone;
     * drives idle / walk / jog across multiple stride cycles, repeating each phase once if needed.
     * Offline analysis then CPU-skins section 0 (rest mesh + real soft-vertex weights from
       SK_Guard.uasset) with the captured bone transforms to measure the **cloth-disabled baseline**
       penetration against the real PHYS_Guard thigh/calf capsules (negative = inside capsule surface).
     * Because UE Python does not expose simulated cloth particle positions, this skinned baseline is
       not the simulated cloth result: live cloth health is verified via the interactor telemetry and
       actual cloth-particle clearance is computed only when optional cloth_positions_world data
       (see Docs/CLOTH_DIAG_DRAFT.md) is present in frames. No claim of PIE validation is made here.
  2. Offline analysis / self-test (no UE required):
       python Tools/SkirtAudit/gait_probe.py --analyze-frames <raw_or_report.json> --out-dir <dir>
       python Tools/SkirtAudit/gait_probe.py --self-test

Metrics per frame and per continuous gait window / estimated stride cycle:
  penetrating_vertices, max_depth_cm, min_clearance_cm, near_within_3cm, penetrating frame ratio,
  longest penetrating run (frames/s), estimated stride cycles, per-cycle stats.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT_ROOT = next((p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists()), None)
if PROJECT_ROOT is None:
    # stage overlay path: <project>/Stage/Animation/SkirtAudit/Tools/SkirtAudit/gait_probe.py
    cand = next((p for p in SCRIPT.parents if p.name == "Stage"), None)
    PROJECT_ROOT = cand.parent if cand is not None else SCRIPT.parents[-1]
sys.path.insert(0, str(SCRIPT.parent))
import uasset_cloth as uc  # noqa: E402

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
CLOTH_ASSET_NAME = "Wuxia_Clothing"
SKIRT_SECTION_INDEX = 0
LEG_BONES = ("thigh_l", "calf_l", "thigh_r", "calf_r")


# --------------------------------------------------------------------------- math helpers
def rotator_to_quat(pitch: float, yaw: float, roll: float) -> Tuple[float, float, float, float]:
    return uc.rotator_quat(pitch, yaw, roll)


rotator_quat = rotator_to_quat


def tf_quat_trans_point(q: Sequence[float], t: Sequence[float], p: Sequence[float]) -> Tuple[float, float, float]:
    r = uc.qrot(q, p)
    return (t[0] + r[0], t[1] + r[1], t[2] + r[2])


def invert_rigid(q: Sequence[float], t: Sequence[float]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]:
    qi = uc.qconj(q)
    rt = uc.qrot(qi, t)
    return (qi, (-rt[0], -rt[1], -rt[2]))


def compose_rigid(qa: Sequence[float], ta: Sequence[float], qb: Sequence[float], tb: Sequence[float]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]:
    q = uc.qmul(qa, qb)
    rt = uc.qrot(qa, tb)
    return (q, (ta[0] + rt[0], ta[1] + rt[1], ta[2] + rt[2]))


def quat_to_matrix3(q: Sequence[float]) -> List[List[float]]:
    x, y, z, w = uc.qnorm(q)
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        [1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz), 2.0 * (xz + wy)],
        [2.0 * (xy + wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx)],
        [2.0 * (xz - wy), 2.0 * (yz + wx), 1.0 - 2.0 * (xx + yy)],
    ]


def mat3_mul_vec(m: Sequence[Sequence[float]], v: Sequence[float]) -> Tuple[float, float, float]:
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
            m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


# --------------------------------------------------------------------------- rig / asset cache
def load_rig(project_root: pathlib.Path) -> Dict[str, Any]:
    guard = project_root / "Content/Guard/Characters/Guard"
    sk_path = guard / "SK_Guard.uasset"
    phys_path = guard / "PHYS_Guard.uasset"
    sk = uc.parse_sk_guard(sk_path, geometry_sections=(SKIRT_SECTION_INDEX,))
    phys = uc.parse_phys_guard(phys_path, sk["_bones"], geometry_sections=sk["_geometry"])
    bones = sk["_bones"]
    bone_names = [b["name"] for b in bones]
    geo = sk["_geometry"][SKIRT_SECTION_INDEX]
    sec0 = sk["sections"][SKIRT_SECTION_INDEX]

    # leg capsule local definitions from PHYS_Guard
    leg_shapes: List[Dict[str, Any]] = []
    for bname in LEG_BONES:
        body = next((b for b in phys["bodies"] if b["bone"] == bname), None)
        if body is None:
            raise ValueError(f"PHYS_Guard body for {bname} missing")
        cap = next((s for s in body["shapes"] if s["type"] == "KSphylElem"), None)
        if cap is None:
            raise ValueError(f"PHYS_Guard capsule for {bname} missing")
        pitch, yaw, roll = cap["Rotation"]
        leg_shapes.append({
            "bone": bname,
            "center_local": [float(x) for x in cap["Center"]],
            "q_local": rotator_quat(pitch, yaw, roll),
            "length": float(cap["Length"]),
            "radius": float(cap["Radius"]),
        })

    capture_bones = sorted(set(sec0["bone_map_names"]) | set(LEG_BONES) | {"pelvis", "foot_l", "foot_r"})
    rest_local_comp = {b["name"]: (tuple(b["rest_component"]["q"]), tuple(b["rest_component"]["t"])) for b in bones}
    rest_inv: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]] = {}
    for name, (q, t) in rest_local_comp.items():
        rest_inv[name] = invert_rigid(q, t)

    # flattened influences for section 0 (only skeleton bone indices already in weights)
    vertices = geo["vertices"]
    weights = geo["weights"]
    needed_bones = sorted({bone_names[bi] for infl in weights for bi, _ in infl})
    missing_capture = [n for n in needed_bones if n not in capture_bones]
    if missing_capture:
        capture_bones = sorted(set(capture_bones) | set(needed_bones))
    bone_to_index = {n: i for i, n in enumerate(capture_bones)}
    flat_vi: List[int] = []
    flat_bi: List[int] = []
    flat_w: List[float] = []
    for vi, infl in enumerate(weights):
        for bi, w in infl:
            flat_vi.append(vi)
            flat_bi.append(bone_to_index[bone_names[bi]])
            flat_w.append(float(w))
    return {
        "project_root": project_root,
        "sk_path": sk_path,
        "phys_path": phys_path,
        "sk_guard": sk,
        "phys_guard": phys,
        "bones": bones,
        "bone_names": bone_names,
        "bone_by_name": {b["name"]: b for b in bones},
        "rest_local_comp": rest_local_comp,
        "rest_inv": rest_inv,
        "vertices": vertices,
        "weights": weights,
        "capture_bones": capture_bones,
        "bone_to_index": bone_to_index,
        "flat_vi": flat_vi,
        "flat_bi": flat_bi,
        "flat_w": flat_w,
        "leg_shapes": leg_shapes,
        "section0": sec0,
    }


_RIG_CACHE: Dict[str, Dict[str, Any]] = {}


def get_rig(project_root: pathlib.Path) -> Dict[str, Any]:
    key = str(project_root.resolve())
    if key not in _RIG_CACHE:
        _RIG_CACHE[key] = load_rig(project_root)
    return _RIG_CACHE[key]


# --------------------------------------------------------------------------- frame transform extraction
def _bone_world_tf(frame: Dict[str, Any], bone_name: str) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]:
    bones = frame.get("bones")
    if not isinstance(bones, dict) or bone_name not in bones:
        raise KeyError(f"missing bone transform: {bone_name}")
    v = bones[bone_name]
    if isinstance(v, dict):
        t = v.get("t") or v.get("translation")
        q = v.get("q") or v.get("rotation")
    else:
        t = v[0:3]
        q = v[3:7]
    return uc.qnorm(q), (float(t[0]), float(t[1]), float(t[2]))


def _body_world_tf(frame: Dict[str, Any]) -> Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]:
    bw = frame.get("body_world")
    if isinstance(bw, dict):
        if "q" in bw and "t" in bw:
            return uc.qnorm(bw["q"]), tuple(float(x) for x in bw["t"])  # type: ignore
        if "rotator" in bw and "t" in bw:
            p, y, r = bw["rotator"]
            return rotator_to_quat(float(p), float(y), float(r)), tuple(float(x) for x in bw["t"])  # type: ignore
    if "body_world_loc" in frame:
        t = tuple(float(x) for x in frame["body_world_loc"])
        rot = frame.get("body_world_rotator") or [0.0, 0.0, 0.0]
        return rotator_to_quat(float(rot[0]), float(rot[1]), float(rot[2])), t  # type: ignore
    # fallback: hero actor transform (Body is attached under Source yaw offset only in some paths; not preferred)
    raise KeyError("frame missing body_world transform")


def _frame_bones_component(frame: Dict[str, Any], rig: Dict[str, Any],
                           needed: Iterable[str]) -> Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]]:
    bw_q, bw_t = _body_world_tf(frame)
    inv_q, inv_t = invert_rigid(bw_q, bw_t)
    out: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]] = {}
    for name in needed:
        bq, bt = _bone_world_tf(frame, name)
        cq, ct = compose_rigid(inv_q, inv_t, bq, bt)
        out[name] = (cq, ct)
    return out


def capsules_from_bones(comp_bones: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]],
                        leg_shapes: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    caps: List[Dict[str, Any]] = []
    for shape in leg_shapes:
        bq, bt = comp_bones[shape["bone"]]
        c = tf_quat_trans_point(bq, bt, shape["center_local"])
        wq = uc.qnorm(uc.qmul(bq, shape["q_local"]))
        axis = uc.qrot(wq, (0.0, 0.0, 1.0))
        half = shape["length"] * 0.5
        caps.append({
            "bone": shape["bone"],
            "a": [c[i] + axis[i] * half for i in range(3)],
            "b": [c[i] - axis[i] * half for i in range(3)],
            "radius": shape["radius"],
        })
    return caps


# --------------------------------------------------------------------------- numpy / fallback penetration
def _signed_distances_points_np(points: Any, caps: Sequence[Dict[str, Any]]) -> Any:
    pts = np.asarray(points, dtype=np.float64)
    out = np.full((pts.shape[0],), np.inf, dtype=np.float64)
    for cap in caps:
        a = np.asarray(cap["a"], dtype=np.float64)
        b = np.asarray(cap["b"], dtype=np.float64)
        ab = b - a
        l2 = float(np.dot(ab, ab))
        if l2 <= 1e-12:
            t = np.zeros((pts.shape[0],), dtype=np.float64)
        else:
            t = ((pts - a) @ ab) / l2
            np.clip(t, 0.0, 1.0, out=t)
        closest = a + t[:, None] * ab[None, :]
        d = np.sqrt(np.sum((pts - closest) ** 2, axis=1)) - float(cap["radius"])
        np.minimum(out, d, out=out)
    return out


def _signed_distances_points_py(points: Sequence[Sequence[float]], caps: Sequence[Dict[str, Any]]) -> List[float]:
    return [min(uc.capsule_signed_distance(p, c) for c in caps) for p in points]


def _metrics_from_signed_np(signed: Any) -> Dict[str, Any]:
    pen = signed < 0.0
    depth = np.maximum(-signed, 0.0)
    npen = int(np.count_nonzero(pen))
    return {
        "penetrating_vertices": npen,
        "near_within_3cm": int(np.count_nonzero(signed < 3.0)),
        "min_clearance_cm": round(float(signed.min()), 3),
        "max_depth_cm": round(float(depth.max()), 3),
        "p95_depth_penetrating_cm": round(float(np.percentile(depth[pen], 95)), 3) if npen else 0.0,
    }


def _metrics_from_signed_py(signed: Sequence[float]) -> Dict[str, Any]:
    s = sorted(signed)
    depth = sorted(max(-x, 0.0) for x in signed)
    npen = sum(1 for x in signed if x < 0.0)
    p95 = 0.0
    if npen:
        pen_depths = sorted(-x for x in signed if x < 0.0)
        p95 = pen_depths[max(0, min(len(pen_depths) - 1, int(math.ceil(0.95 * len(pen_depths))) - 1))]
    return {
        "penetrating_vertices": npen,
        "near_within_3cm": sum(1 for x in signed if x < 3.0),
        "min_clearance_cm": round(s[0], 3) if s else None,
        "max_depth_cm": round(depth[-1], 3) if depth else 0.0,
        "p95_depth_penetrating_cm": round(p95, 3),
    }


def _skin_frame_np(rig: Dict[str, Any], comp_bones: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]]) -> Any:
    capture = rig["capture_bones"]
    rest_inv = rig["rest_inv"]
    n_bones = len(capture)
    R = np.empty((n_bones, 3, 3), dtype=np.float64)
    T = np.empty((n_bones, 3), dtype=np.float64)
    for i, name in enumerate(capture):
        rq, rt = comp_bones[name]
        iq, it = rest_inv[name]
        dq = uc.qnorm(uc.qmul(rq, iq))
        dtr = uc.qrot(rq, it)
        R[i] = np.asarray(quat_to_matrix3(dq), dtype=np.float64)
        T[i] = np.asarray((rt[0] + dtr[0], rt[1] + dtr[1], rt[2] + dtr[2]), dtype=np.float64)
    vi = np.asarray(rig["flat_vi"], dtype=np.int64)
    bi = np.asarray(rig["flat_bi"], dtype=np.int64)
    wi = np.asarray(rig["flat_w"], dtype=np.float64)
    rest_v = np.asarray(rig["vertices"], dtype=np.float64)
    p = np.einsum("mij,mj->mi", R[bi], rest_v[vi]) + T[bi]
    out = np.zeros((rest_v.shape[0], 3), dtype=np.float64)
    np.add.at(out, vi, p * wi[:, None])
    return out


def _skin_frame_py(rig: Dict[str, Any], comp_bones: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]]) -> List[Tuple[float, float, float]]:
    capture = rig["capture_bones"]
    rest_inv = rig["rest_inv"]
    R: Dict[str, List[List[float]]] = {}
    T: Dict[str, Tuple[float, float, float]] = {}
    for name in capture:
        rq, rt = comp_bones[name]
        iq, it = rest_inv[name]
        dq = uc.qnorm(uc.qmul(rq, iq))
        dtr = uc.qrot(rq, it)
        R[name] = quat_to_matrix3(dq)
        T[name] = (rt[0] + dtr[0], rt[1] + dtr[1], rt[2] + dtr[2])
    bone_names = rig["bone_names"]
    out: List[Tuple[float, float, float]] = []
    rots = [R[n] for n in capture]
    trans = [T[n] for n in capture]
    for vi, infl in enumerate(rig["weights"]):
        v = rig["vertices"][vi]
        ax = ay = az = 0.0
        for bi, w in infl:
            bname = bone_names[bi]
            if bname not in R:
                # influence bone not in capture list (should not happen)
                continue
            m = rots[rig["bone_to_index"][bname]]
            t = trans[rig["bone_to_index"][bname]]
            p = mat3_mul_vec(m, v)
            ax += w * (p[0] + t[0])
            ay += w * (p[1] + t[1])
            az += w * (p[2] + t[2])
        out.append((ax, ay, az))
    return out


def analyze_skinned_frame(rig: Dict[str, Any], frame: Dict[str, Any]) -> Dict[str, Any]:
    comp_bones = _frame_bones_component(frame, rig, rig["capture_bones"])
    caps = capsules_from_bones(comp_bones, rig["leg_shapes"])
    if np is not None:
        skinned = _skin_frame_np(rig, comp_bones)
        signed = _signed_distances_points_np(skinned, caps)
        m = _metrics_from_signed_np(signed)
    else:
        skinned = _skin_frame_py(rig, comp_bones)
        signed = _signed_distances_points_py(skinned, caps)
        m = _metrics_from_signed_py(signed)
    # per-leg penetration counts / max depth (cheap additional diagnostics)
    if np is not None and isinstance(skinned, np.ndarray):
        per_leg = {}
        for cap in caps:
            sd = _signed_distances_points_np(skinned, [cap])
            per_leg[cap["bone"]] = {
                "penetrating_vertices": int(np.count_nonzero(sd < 0.0)),
                "max_depth_cm": round(float(np.maximum(-sd, 0.0).max()), 3),
            }
        m["per_leg"] = per_leg
    return m


def analyze_cloth_particles_frame(rig: Dict[str, Any], frame: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    pos = frame.get("cloth_positions_world")
    if pos is None and isinstance(frame.get("cloth"), dict):
        pos = frame["cloth"].get("cloth_positions_world")
    if not pos:
        return None
    if len(pos) != 2352:
        # allow any particle count but note the expected count
        pass
    # compute capsules in world space from world bone transforms
    needed = sorted({s["bone"] for s in rig["leg_shapes"]})
    bw_q, bw_t = _body_world_tf(frame)
    world_bones: Dict[str, Tuple[Tuple[float, float, float, float], Tuple[float, float, float]]] = {}
    for name in needed:
        bq, bt = _bone_world_tf(frame, name)
        world_bones[name] = (bq, bt)
    caps = capsules_from_bones(world_bones, rig["leg_shapes"])
    if np is not None:
        signed = _signed_distances_points_np(pos, caps)
        m = _metrics_from_signed_np(signed)
    else:
        signed = _signed_distances_points_py(pos, caps)
        m = _metrics_from_signed_py(signed)
    m["particles"] = len(pos)
    m["max_depth_cm"] = round(float(m["max_depth_cm"]), 3)
    return m


# --------------------------------------------------------------------------- analysis / metrics
def _percentile(vals: Sequence[float], p: float) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, int(math.ceil(p * len(s))) - 1))
    return round(float(s[idx]), 3)


def _stats(vals: Sequence[float]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0}
    return {
        "n": len(vals),
        "mean": round(sum(vals) / len(vals), 3),
        "min": round(min(vals), 3),
        "max": round(max(vals), 3),
        "p50": _percentile(vals, 0.50),
        "p95": _percentile(vals, 0.95),
    }


def _contiguous_runs(flags: Sequence[bool], times: Sequence[float]) -> List[Dict[str, Any]]:
    runs: List[Dict[str, Any]] = []
    start = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        if (not f) and start is not None:
            runs.append({"start_index": start, "end_index": i - 1, "frames": i - start,
                         "duration_s": round(times[i - 1] - times[start], 3) if i - 1 < len(times) else 0.0})
            start = None
    if start is not None:
        runs.append({"start_index": start, "end_index": len(flags) - 1, "frames": len(flags) - start,
                     "duration_s": round(times[-1] - times[start], 3) if times else 0.0})
    return runs


def _estimate_cycles(rig: Dict[str, Any], frames: Sequence[Dict[str, Any]], window_indices: Sequence[int],
                     per_frame: Sequence[Dict[str, Any]], times: Sequence[float]) -> List[Dict[str, Any]]:
    """Estimate stride cycles from left/right foot forward oscillation in component space."""
    if len(window_indices) < 6:
        return []
    # component-space forward (y) difference foot_l - foot_r
    signal: List[float] = []
    for idx in window_indices:
        fr = frames[idx]
        try:
            comp = _frame_bones_component(fr, rig, ("foot_l", "foot_r"))
            yl = comp["foot_l"][1][1]
            yr = comp["foot_r"][1][1]
            signal.append(float(yl - yr))
        except Exception:
            return []
    # center + moving average smooth
    n = len(signal)
    if n < 4:
        return []
    mean = sum(signal) / n
    centered = [x - mean for x in signal]
    smooth = []
    for i in range(n):
        a = centered[max(0, i - 1)]
        b = centered[i]
        c = centered[min(n - 1, i + 1)]
        smooth.append((a + 2.0 * b + c) / 4.0)
    # local maxima separated by >= max(6 frames, 0.35*gait cycle heuristic)
    t0 = times[window_indices[0]]
    t1 = times[window_indices[-1]]
    dur = max(1e-6, t1 - t0)
    min_sep_s = max(0.25, min(0.8, dur / 6.0))
    peaks: List[int] = []
    for i in range(1, n - 1):
        if smooth[i] >= smooth[i - 1] and smooth[i] > smooth[i + 1]:
            if peaks:
                dt = times[window_indices[i]] - times[window_indices[peaks[-1]]]
                if dt < min_sep_s:
                    if abs(smooth[i]) >= abs(smooth[peaks[-1]]):
                        peaks[-1] = i
                    continue
            if abs(smooth[i]) > 0.1:
                peaks.append(i)
    if len(peaks) < 2:
        # fallback: split window into two halves if long enough, else single cycle
        if dur >= 0.7:
            mid = len(window_indices) // 2
            local_bounds = [0, mid, n]
        else:
            local_bounds = [0, n]
    else:
        # one stride cycle per pair of consecutive same-direction foot peaks; leading/trailing
        # partial swings remain in the continuous gait window but are not counted as full cycles.
        local_bounds = peaks
    cycles: List[Dict[str, Any]] = []
    for ci in range(len(local_bounds) - 1):
        a = local_bounds[ci]
        b = local_bounds[ci + 1]
        if b <= a:
            continue
        sub_indices = window_indices[a:b]
        if len(sub_indices) < 2:
            continue
        frames_metrics = [per_frame[i] for i in sub_indices]
        pen_flags = [(m.get("penetrating_vertices", 0) or 0) > 0 for m in frames_metrics]
        runs = _contiguous_runs(pen_flags, [times[i] for i in sub_indices])
        longest = max((r["frames"] for r in runs), default=0)
        cycles.append({
            "cycle_index": ci,
            "start_index": int(sub_indices[0]),
            "end_index": int(sub_indices[-1]),
            "start_time_s": round(times[sub_indices[0]], 3),
            "end_time_s": round(times[sub_indices[-1]], 3),
            "duration_s": round(times[sub_indices[-1]] - times[sub_indices[0]], 3),
            "frames": len(sub_indices),
            "penetrating_frames": sum(1 for x in pen_flags if x),
            "penetration_frame_ratio": round(sum(1 for x in pen_flags if x) / len(pen_flags), 4),
            "penetrating_vertices_max": max((m.get("penetrating_vertices", 0) for m in frames_metrics), default=0),
            "penetrating_vertices_mean": round(sum((m.get("penetrating_vertices", 0) for m in frames_metrics), 0.0) / len(frames_metrics), 2),
            "max_depth_cm": round(max((m.get("max_depth_cm", 0.0) for m in frames_metrics), default=0.0), 3),
            "longest_penetrating_run_frames": longest,
        })
    return cycles


def analyze_phase(rig: Dict[str, Any], phase_name: str, frames: Sequence[Dict[str, Any]],
                  min_speed: float = 40.0) -> Dict[str, Any]:
    frames_sorted = list(frames)
    # derive times from world_time when present else cumulative dt
    times: List[float] = []
    dts: List[float] = []
    t_acc = 0.0
    last_wt = None
    for fr in frames_sorted:
        dt = fr.get("dt")
        try:
            dt_f = float(dt) if dt is not None else None
        except Exception:
            dt_f = None
        wt = fr.get("world_time")
        if wt is not None:
            wt_f = float(wt)
            if last_wt is not None and wt_f >= last_wt:
                t_acc += (wt_f - last_wt)
            last_wt = wt_f
        else:
            if dt_f is not None:
                t_acc += dt_f
        times.append(t_acc)
        if dt_f is not None:
            dts.append(dt_f)
    if not times:
        return {"phase": phase_name, "frames": 0, "error": "no frames captured"}

    per_frame: List[Dict[str, Any]] = []
    cloth_particle_frames: List[Optional[Dict[str, Any]]] = []
    sim_ms: List[float] = []
    dynamic_vals: List[float] = []
    kinematic_vals: List[float] = []
    num_cloths_vals: List[float] = []
    for idx, fr in enumerate(frames_sorted):
        try:
            skinned_m = analyze_skinned_frame(rig, fr)
        except Exception as exc:
            skinned_m = {"error": str(exc)}
        cloth_p = None
        try:
            cloth_p = analyze_cloth_particles_frame(rig, fr)
        except Exception as exc:
            cloth_p = {"error": str(exc)}
        cloth_particle_frames.append(cloth_p)
        speed = fr.get("hero_speed")
        if speed is None:
            vel = fr.get("hero_vel") or [0.0, 0.0, 0.0]
            speed = math.hypot(float(vel[0]), float(vel[1]))
        row: Dict[str, Any] = {
            "index": idx,
            "time_s": round(times[idx], 4),
            "world_time": fr.get("world_time"),
            "speed_cm_s": round(float(speed), 2),
            "penetrating_vertices": skinned_m.get("penetrating_vertices", 0),
            "near_within_3cm": skinned_m.get("near_within_3cm", 0),
            "min_clearance_cm": skinned_m.get("min_clearance_cm"),
            "max_depth_cm": skinned_m.get("max_depth_cm", 0.0),
            "p95_depth_penetrating_cm": skinned_m.get("p95_depth_penetrating_cm", 0.0),
        }
        if "error" in skinned_m:
            row["skinned_error"] = skinned_m["error"]
        if "per_leg" in skinned_m:
            row["per_leg"] = skinned_m["per_leg"]
        if cloth_p is not None:
            row["cloth_particles"] = cloth_p
        cl = fr.get("cloth") or {}
        itr = cl.get("interactor") if isinstance(cl, dict) else None
        if isinstance(itr, dict):
            row["cloth_runtime"] = {
                "num_cloths": itr.get("num_cloths"),
                "dynamic_particles": itr.get("dynamic_particles"),
                "kinematic_particles": itr.get("kinematic_particles"),
                "simulation_time_ms": itr.get("simulation_time_ms"),
            }
            for key, lst in (("simulation_time_ms", sim_ms), ("dynamic_particles", dynamic_vals),
                             ("kinematic_particles", kinematic_vals), ("num_cloths", num_cloths_vals)):
                val = itr.get(key)
                if isinstance(val, (int, float)):
                    lst.append(float(val))
        per_frame.append(row)

    speeds = [r["speed_cm_s"] for r in per_frame]
    pen_counts = [int(r["penetrating_vertices"] or 0) for r in per_frame]
    depths = [float(r["max_depth_cm"] or 0.0) for r in per_frame]
    clearances = [r["min_clearance_cm"] for r in per_frame if isinstance(r.get("min_clearance_cm"), (int, float))]
    pen_flags = [x > 0 for x in pen_counts]
    total_runs = _contiguous_runs(pen_flags, times)
    for r in total_runs:
        r["max_vertices"] = max(pen_counts[r["start_index"]:r["end_index"] + 1])
        r["max_depth_cm"] = round(max(depths[r["start_index"]:r["end_index"] + 1]), 3)
    longest_total_run = max((r["frames"] for r in total_runs), default=0)

    gait_window_indices = [i for i, sp in enumerate(speeds) if sp >= float(min_speed)]
    gait_window = {
        "min_speed_cm_s": float(min_speed),
        "frames": len(gait_window_indices),
        "duration_s": round(times[gait_window_indices[-1]] - times[gait_window_indices[0]], 3) if len(gait_window_indices) >= 2 else 0.0,
        "ratio_of_phase_frames": round(len(gait_window_indices) / len(per_frame), 4),
    }
    cycles: List[Dict[str, Any]] = []
    if gait_window_indices:
        w_flags = [pen_flags[i] for i in gait_window_indices]
        w_times = [times[i] for i in gait_window_indices]
        w_runs = _contiguous_runs(w_flags, w_times)
        for r in w_runs:
            gi0 = gait_window_indices[r["start_index"]]
            gi1 = gait_window_indices[r["end_index"]]
            r["max_vertices"] = max(pen_counts[gi0:gi1 + 1])
            r["max_depth_cm"] = round(max(depths[gi0:gi1 + 1]), 3)
        cycles = _estimate_cycles(rig, frames_sorted, gait_window_indices, per_frame, times)
        gait_window.update({
            "penetrating_frames": sum(1 for f in w_flags if f),
            "penetration_frame_ratio": round(sum(1 for f in w_flags if f) / len(w_flags), 4),
            "penetrating_vertices_mean": round(sum(pen_counts[i] for i in gait_window_indices) / len(gait_window_indices), 2),
            "penetrating_vertices_max": max(pen_counts[i] for i in gait_window_indices),
            "max_depth_cm": round(max(depths[i] for i in gait_window_indices), 3),
            "min_clearance_cm": round(min(r["min_clearance_cm"] for r in per_frame if isinstance(r.get("min_clearance_cm"), (int, float))), 3) if clearances else None,
            "longest_penetrating_run_frames": max((r["frames"] for r in w_runs), default=0),
            "runs": w_runs,
            "stride_cycles_estimated": len(cycles),
        })
    else:
        gait_window.update({
            "penetrating_frames": 0, "penetration_frame_ratio": 0.0,
            "penetrating_vertices_mean": 0.0, "penetrating_vertices_max": 0,
            "max_depth_cm": 0.0, "longest_penetrating_run_frames": 0, "runs": [],
            "stride_cycles_estimated": 0,
        })

    summary: Dict[str, Any] = {
        "method": "skinned_baseline_without_cloth",
        "note": "CPU linear-blend-skins SK_Guard section 0 (MI_Guard_Skirt) with captured bone transforms; models the cloth-disabled outer skirt, not the ChaosCloth-simulated skirt.",
        "vertices": len(rig["vertices"]),
        "frames": len(per_frame),
        "duration_s": round(times[-1] - times[0], 3) if len(times) > 1 else 0.0,
        "fps_from_callback_dt": _stats([1.0 / d for d in dts if d > 0]),
        "speed_cm_s": _stats(speeds),
        "penetrating_vertices_per_frame": _stats(pen_counts),
        "max_depth_cm_per_frame": _stats(depths),
        "min_clearance_cm_per_frame": _stats(clearances),
        "penetrating_frames": sum(1 for f in pen_flags if f),
        "penetration_frame_ratio": round(sum(1 for f in pen_flags if f) / len(pen_flags), 4),
        "longest_penetrating_run_frames": longest_total_run,
        "longest_penetrating_run_s": round(max((r["duration_s"] for r in total_runs), default=0.0), 3),
        "runs": total_runs,
        "continuous_gait_window": gait_window,
        "cycles": cycles,
        "per_frame": per_frame,
    }
    if sim_ms:
        summary["cloth_runtime"] = {
            "samples": len(sim_ms),
            "num_cloths": sorted(set(int(x) for x in num_cloths_vals)),
            "dynamic_particles": sorted(set(int(x) for x in dynamic_vals)),
            "kinematic_particles": sorted(set(int(x) for x in kinematic_vals)),
            "simulation_time_ms": _stats(sim_ms),
        }
    # cloth particle stats when present (true simulated particles ingested from optional diagnostic)
    valid_cp = [m for m in cloth_particle_frames if isinstance(m, dict) and "penetrating_vertices" in m]
    if valid_cp:
        cp_counts = [int(m["penetrating_vertices"]) for m in valid_cp]
        cp_depths = [float(m["max_depth_cm"]) for m in valid_cp]
        cp_clear = [float(m["min_clearance_cm"]) for m in valid_cp if m.get("min_clearance_cm") is not None]
        cp_flags = [x > 0 for x in cp_counts]
        cp_runs = _contiguous_runs(cp_flags, times[:len(valid_cp)])
        # per-cycle cloth particle stats reuse cycle boundaries if available
        cp_summary: Dict[str, Any] = {
            "method": "simulated_cloth_particles_vs_PHYS_Guard_leg_capsules",
            "particles": max((int(m.get("particles", 0)) for m in valid_cp), default=0),
            "frames": len(valid_cp),
            "penetrating_particles_per_frame": _stats(cp_counts),
            "max_depth_cm_per_frame": _stats(cp_depths),
            "min_clearance_cm_per_frame": _stats(cp_clear),
            "penetrating_frames": sum(1 for f in cp_flags if f),
            "penetration_frame_ratio": round(sum(1 for f in cp_flags if f) / len(cp_flags), 4),
            "longest_penetrating_run_frames": max((r["frames"] for r in cp_runs), default=0),
            "runs": cp_runs,
        }
        if gait_window_indices and len(valid_cp) == len(frames_sorted):
            w_cp = [cp_counts[i] for i in gait_window_indices]
            w_cp_depths = [cp_depths[i] for i in gait_window_indices]
            cp_summary["continuous_gait_window"] = {
                "frames": len(w_cp),
                "penetrating_frames": sum(1 for x in w_cp if x > 0),
                "penetration_frame_ratio": round(sum(1 for x in w_cp if x > 0) / len(w_cp), 4),
                "penetrating_particles_mean": round(sum(w_cp) / len(w_cp), 2),
                "penetrating_particles_max": max(w_cp),
                "max_depth_cm": round(max(w_cp_depths), 3),
            }
        summary["cloth_particles"] = cp_summary
    return {"phase": phase_name, "summary": summary}


# --------------------------------------------------------------------------- live PIE scripts
_START_CAPTURE = r'''
import unreal, builtins, json, math, time
prefix = __PREFIX__
BONES = __BONES__
MAX_FRAMES = __MAX_FRAMES__
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
if hero is None:
    raise RuntimeError("no PIE player character")
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
body = comps.get(prefix + "_Body")
if body is None:
    raise RuntimeError("hero Body component missing: " + str(prefix + "_Body"))

def _vec(v):
    return [float(v.x), float(v.y), float(v.z)]

def _rot_to_quat(r):
    p = math.radians(float(r.pitch)) * 0.5
    y = math.radians(float(r.yaw)) * 0.5
    ro = math.radians(float(r.roll)) * 0.5
    # Rz(yaw) * Ry(pitch) * Rx(roll)
    sr, cr = math.sin(ro), math.cos(ro)
    sp, cp = math.sin(p), math.cos(p)
    sy, cy = math.sin(y), math.cos(y)
    qx = (sr, 0.0, 0.0, cr)
    qy = (0.0, sp, 0.0, cp)
    qz = (0.0, 0.0, sy, cy)
    def qm(a, b):
        ax, ay, az, aw = a; bx, by, bz, bw = b
        return (aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw, aw*bw-ax*bx-ay*by-az*bz)
    q = qm(qz, qm(qy, qx))
    n = math.sqrt(sum(v*v for v in q)) or 1.0
    return [q[0]/n, q[1]/n, q[2]/n, q[3]/n]

def _tx_to_tq(v):
    tr = getattr(v, "translation", None)
    if tr is None:
        tr = v
    rot = getattr(v, "rotation", None)
    q = None
    if rot is not None:
        if hasattr(rot, "x") and hasattr(rot, "w"):
            q = [float(rot.x), float(rot.y), float(rot.z), float(rot.w)]
        elif hasattr(rot, "quaternion"):
            qq = rot.quaternion()
            q = [float(qq.x), float(qq.y), float(qq.z), float(qq.w)]
        elif hasattr(rot, "pitch"):
            q = _rot_to_quat(rot)
    if q is None:
        q = [0.0, 0.0, 0.0, 1.0]
    return [float(tr.x), float(tr.y), float(tr.z), q[0], q[1], q[2], q[3]]

def _cloth_info(comp):
    d = {}
    for pn in ("allow_cloth_actors", "disable_cloth_simulation", "cloth_blend_weight", "cloth_max_distance_scale"):
        try:
            d[pn] = comp.get_editor_property(pn)
        except Exception:
            pass
    try:
        d["suspended"] = bool(comp.is_clothing_simulation_suspended())
    except Exception:
        pass
    itr = None
    try:
        itr = comp.get_clothing_simulation_interactor()
    except Exception as exc:
        d["interactor_error"] = str(exc)
    if itr is not None:
        ii = {}
        try:
            ii["class"] = itr.get_class().get_name()
        except Exception:
            ii["class"] = "UClothingSimulationInteractor"
        for key, meth in (("num_cloths", "get_num_cloths"),
                          ("kinematic_particles", "get_num_kinematic_particles"),
                          ("dynamic_particles", "get_num_dynamic_particles"),
                          ("num_iterations", "get_num_iterations"),
                          ("num_substeps", "get_num_substeps"),
                          ("simulation_time_ms", "get_simulation_time")):
            fn = getattr(itr, meth, None)
            if fn is not None:
                try:
                    val = fn()
                    ii[key] = float(val) if key == "simulation_time_ms" else int(val)
                except Exception as exc:
                    ii[key + "_err"] = str(exc)
        try:
            name_obj = unreal.Name("Wuxia_Clothing") if hasattr(unreal, "Name") else "Wuxia_Clothing"
            ci = itr.get_clothing_interactor(name_obj)
            if ci is not None:
                ii["cloth_interactor_class"] = ci.get_class().get_name()
        except Exception as exc:
            ii["cloth_interactor_err"] = str(exc)
        d["interactor"] = ii
    return d

def _tick(dt):
    st = getattr(builtins, "_skirtaudit_probe", None)
    if st is None or not st.get("active"):
        return
    if len(st["samples"]) >= st["max_frames"]:
        st["active"] = False
        return
    try:
        ww = st["world"]
        hh = st["hero"]
        bb = st["body"]
        wt = float(unreal.GameplayStatics.get_time_seconds(ww))
        hl = hh.get_actor_location()
        hr = hh.get_actor_rotation()
        vel = None
        try:
            vel = hh.get_velocity()
        except Exception:
            vel = None
        vv = _vec(vel) if vel is not None else [0.0, 0.0, 0.0]
        bw_loc = bb.get_world_location()
        bw_rot = bb.get_world_rotation()
        bones = {}
        tr_space = unreal.RelativeTransformSpace.RTS_WORLD
        for bn in st["bones"]:
            try:
                bones[bn] = _tx_to_tq(bb.get_socket_transform(bn, tr_space))
            except Exception:
                bones[bn] = None
        sample = {
            "dt": float(dt),
            "wall": time.time(),
            "world_time": wt,
            "hero_loc": _vec(hl),
            "hero_yaw": float(hr.yaw),
            "hero_vel": vv,
            "hero_speed": math.hypot(vv[0], vv[1]),
            "body_world": {"t": _vec(bw_loc), "rotator": [float(bw_rot.pitch), float(bw_rot.yaw), float(bw_rot.roll)]},
            "bones": bones,
            "cloth": _cloth_info(bb),
        }
        st["samples"].append(sample)
    except Exception as exc:
        st["errors"].append(str(exc))
        if len(st["errors"]) >= 5:
            st["active"] = False

state = {"active": True, "samples": [], "errors": [], "world": w, "hero": hero, "body": body,
         "bones": BONES, "max_frames": int(MAX_FRAMES), "handle": None}
state["handle"] = unreal.register_slate_post_tick_callback(_tick)
builtins._skirtaudit_probe = state
json.dumps({"ok": True, "bones": len(BONES), "max_frames": int(MAX_FRAMES)})
'''

_STOP_CAPTURE = r'''
import unreal, builtins, json, os
st = getattr(builtins, "_skirtaudit_probe", None)
out_path = __OUT_PATH__
result = {"ok": False}
if st is None:
    result["error"] = "no active capture state"
else:
    st["active"] = False
    try:
        unreal.unregister_slate_post_tick_callback(st["handle"])
    except Exception as exc:
        result["unregister_error"] = str(exc)
    samples = st.get("samples", [])
    errors = st.get("errors", [])
    try:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump({"schema": 1, "samples": samples, "errors": errors}, fh, ensure_ascii=True)
        result.update({"ok": True, "file": out_path, "frames": len(samples), "errors": errors[:8]})
    except Exception as exc:
        result["error"] = "write failed: " + str(exc)
    for k in ("world", "hero", "body"):
        st[k] = None
    st["samples"] = []
    try:
        delattr(builtins, "_skirtaudit_probe")
    except Exception:
        builtins._skirtaudit_probe = None
    result["buffer_frames"] = len(samples)
json.dumps(result)
'''

_INSPECT_HERO = r'''
import unreal, json
prefix = __PREFIX__
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
if hero is None:
    raise RuntimeError("no PIE player character")
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}

def _info(comp):
    if comp is None:
        return None
    d = {"name": comp.get_name(), "class": comp.get_class().get_name()}
    for pn in ("allow_cloth_actors", "disable_cloth_simulation", "cloth_blend_weight", "cloth_max_distance_scale",
               "forced_lod_model", "skeletal_mesh_asset", "anim_class", "leader_pose_component"):
        try:
            v = comp.get_editor_property(pn)
            if hasattr(v, "get_path_name"):
                v = v.get_path_name()
            d[pn] = v
        except Exception:
            pass
    try:
        d["visible"] = bool(comp.is_visible())
    except Exception:
        pass
    try:
        d["tick_enabled"] = bool(comp.is_component_tick_enabled())
    except Exception:
        pass
    try:
        d["num_lods"] = int(comp.get_num_lods())
    except Exception:
        pass
    try:
        d["animation_mode"] = str(comp.get_editor_property("animation_mode"))
    except Exception:
        pass
    itr = None
    try:
        itr = comp.get_clothing_simulation_interactor()
    except Exception as exc:
        d["interactor_error"] = str(exc)
    if itr is not None:
        ii = {"class": itr.get_class().get_name() if hasattr(itr, "get_class") else "?"}
        for key, meth in (("num_cloths", "get_num_cloths"),
                          ("kinematic_particles", "get_num_kinematic_particles"),
                          ("dynamic_particles", "get_num_dynamic_particles"),
                          ("num_iterations", "get_num_iterations"),
                          ("num_substeps", "get_num_substeps"),
                          ("simulation_time_ms", "get_simulation_time")):
            fn = getattr(itr, meth, None)
            if fn is not None:
                try:
                    val = fn()
                    ii[key] = float(val) if key == "simulation_time_ms" else int(val)
                except Exception as exc:
                    ii[key + "_err"] = str(exc)
        try:
            name_obj = unreal.Name("Wuxia_Clothing") if hasattr(unreal, "Name") else "Wuxia_Clothing"
            ci = itr.get_clothing_interactor(name_obj)
            if ci is not None:
                ii["cloth_interactor_class"] = ci.get_class().get_name()
        except Exception as exc:
            ii["cloth_interactor_err"] = str(exc)
        d["interactor"] = ii
    return d

out = {
    "worldTimeSeconds": float(unreal.GameplayStatics.get_time_seconds(w)),
    "heroName": hero.get_name(),
    "components": {
        "Body": _info(comps.get(prefix + "_Body")),
        "Head": _info(comps.get(prefix + "_Head")),
        "Groom0": _info(comps.get(prefix + "_Groom0")),
        "Groom1": _info(comps.get(prefix + "_Groom1")),
        "Source": _info(comps.get(prefix + "_Source")),
    },
}
json.dumps(out)
'''

_TELEPORT = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
tx, ty, actor_yaw, ctrl_yaw, pitch, arm, fov, target_z, fallback = __ARGS__
def hit_ground_z():
    start = unreal.Vector(x=float(tx), y=float(ty), z=60000.0)
    end = unreal.Vector(x=float(tx), y=float(ty), z=-5000.0)
    hit = unreal.SystemLibrary.line_trace_single(
        w, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [],
        unreal.DrawDebugTrace.NONE, True)
    if hit is None:
        return None
    try:
        d = hit.to_dict()
        for key in ("location", "impact_point", "trace_end"):
            v = d.get(key) if isinstance(d, dict) else None
            if isinstance(v, dict) and "z" in v:
                return float(v["z"])
    except Exception:
        pass
    for attr in ("location", "impact_point"):
        try:
            v = getattr(hit, attr, None)
            if v is not None:
                return float(v.z)
        except Exception:
            pass
    return None
gz = hit_ground_z()
if gz is None:
    gz = float(fallback)
cap = hero.get_component_by_class(unreal.CapsuleComponent)
half = 88.0
if cap is not None:
    try:
        half = float(cap.get_unscaled_capsule_half_height())
    except Exception:
        try:
            half = float(cap.get_editor_property("capsule_half_height"))
        except Exception:
            half = 88.0
hero.set_actor_location(unreal.Vector(x=float(tx), y=float(ty), z=float(gz) + half + 4.0), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=float(actor_yaw), roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=float(pitch), yaw=float(ctrl_yaw), roll=0.0))
sa = hero.get_component_by_class(unreal.SpringArmComponent)
if sa is not None:
    for name, value in (("target_arm_length", float(arm)), ("do_collision_test", False), ("enable_camera_lag", False),
                        ("socket_offset", unreal.Vector(x=0.0, y=0.0, z=0.0)),
                        ("target_offset", unreal.Vector(x=0.0, y=0.0, z=float(target_z))),
                        ("use_pawn_control_rotation", True)):
        try:
            sa.set_editor_property(name, value)
        except Exception:
            pass
cam = hero.get_component_by_class(unreal.CameraComponent)
if cam is not None:
    try:
        cam.set_editor_property("field_of_view", float(fov))
    except Exception:
        pass
json.dumps({"ok": True, "groundZ": float(gz), "heroLoc": [float(tx), float(ty), float(gz) + half + 4.0]})
'''


def py_from_result(value: Any) -> Any:
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        value = value["returnValue"]
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


class LiveProbe:
    def __init__(self, args: argparse.Namespace, project_root: pathlib.Path, rig: Dict[str, Any], out_dir: pathlib.Path) -> None:
        self.args = args
        self.project_root = project_root
        self.rig = rig
        self.out_dir = out_dir
        self.raw_dir = out_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        # import ResidentReview MCP client from project
        sys.path.insert(0, str(project_root / "Tools" / "ResidentReview"))
        from resident_mcp import LOG_PATH, ResidentMcpClient, add_common_args, get_pie_world, iso_now  # type: ignore
        self.LOG_PATH = LOG_PATH
        self.iso_now = iso_now
        self.client = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 90.0)).connect()
        if not self.client.is_pie_running():
            raise RuntimeError("REFUSED: no active PIE (start via Tools/ResidentReview/start_pie.py first)")
        pie = get_pie_world(self.client)
        if not pie:
            raise RuntimeError("REFUSED: no PIE world")
        self.ref = (pie.get("world") or {}).get("refPath")
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        cfg_path = project_root / "Content/Data/threebody-hero-next.json"
        self.config = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        self.prefix = self.config.get("appearance", {}).get("component_prefix", "HeroNext")
        self.review = self.config.get("review", {})

    def retry(self, fn, attempts: int = 90, delay: float = 1.0) -> Any:
        last = None
        for _ in range(attempts):
            try:
                return fn()
            except Exception as exc:
                last = exc
                s = str(exc).lower()
                if "slow task" in s or "blocks editor tools" in s or "timed out" in s or "timeout" in s:
                    time.sleep(delay)
                    continue
                raise
        raise last

    def exec_py(self, code: str) -> Any:
        return py_from_result(self.retry(lambda: self.client.call_toolset(
            TS_PY, "execute_python", {"script": {"content": code, "language": "Python"}})))

    def press(self, keys: Any, hold: float = 0.08) -> Any:
        names = [keys] if isinstance(keys, str) else list(keys)
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in names]
        return self.retry(lambda: self.client.apply_input(entries, duration=hold, world_ref=self.ref))

    def inspect_hero(self) -> Dict[str, Any]:
        code = _INSPECT_HERO.replace("__PREFIX__", json.dumps(self.prefix))
        return self.exec_py(code) or {}

    def teleport_spot(self, yaw: float, settle: float = 0.5) -> Any:
        if self.args.no_teleport:
            return {"ok": True, "skipped": True}
        spot = self.review.get("test_spot_cm", [-70400.0, 20400.0, 1200.0])
        mid = float(self.review.get("front_arm_cm", 400.0))
        args = (float(spot[0]), float(spot[1]), float(yaw), float(yaw), -8.0, mid + 80.0, 60.0, 62.0, float(spot[2]))
        code = _TELEPORT.replace("__ARGS__", repr(args))
        res = self.exec_py(code) or {}
        time.sleep(settle)
        return res

    def start_capture(self, max_frames: int) -> Dict[str, Any]:
        code = (_START_CAPTURE
                .replace("__PREFIX__", json.dumps(self.prefix))
                .replace("__BONES__", json.dumps(self.rig["capture_bones"]))
                .replace("__MAX_FRAMES__", str(int(max_frames))))
        return self.exec_py(code) or {}

    def stop_capture(self, phase: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        out_path = (self.raw_dir / f"{phase}.json").as_posix()
        code = _STOP_CAPTURE.replace("__OUT_PATH__", json.dumps(out_path))
        info = self.exec_py(code) or {}
        samples: List[Dict[str, Any]] = []
        errors: List[str] = []
        if info.get("ok") and pathlib.Path(out_path).exists():
            raw = json.loads(pathlib.Path(out_path).read_text(encoding="utf-8"))
            samples = raw.get("samples", [])
            errors = raw.get("errors", [])
        else:
            errors = [str(info.get("error") or info)]
        return samples, {"info": info, "errors": errors, "file": out_path if pathlib.Path(out_path).exists() else None}

    def capture_phase(self, phase: str, keys: Optional[Any], duration: float, settle_before: float,
                      yaw: float) -> Dict[str, Any]:
        self.teleport_spot(yaw, settle=settle_before)
        max_frames = int(max(120, math.ceil((duration + 1.0) * 120)))
        start_info = self.start_capture(max_frames)
        samples: List[Dict[str, Any]] = []
        stop_meta: Dict[str, Any] = {}
        apply_error = None
        try:
            if keys:
                if callable(keys):
                    keys()
                else:
                    names = [keys] if isinstance(keys, str) else list(keys)
                    entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in names]
                    self.retry(lambda: self.client.apply_input(entries, duration=duration, world_ref=self.ref))
            else:
                time.sleep(duration)
        except Exception as exc:
            apply_error = str(exc)
        finally:
            try:
                samples, stop_meta = self.stop_capture(phase)
            except Exception as exc:
                stop_meta = {"errors": [f"stop_capture failed: {exc}"]}
        if apply_error:
            stop_meta.setdefault("errors", []).append(f"input error: {apply_error}")
        return {"phase": phase, "start": start_info, "stop": stop_meta, "samples": samples}

    def log_text(self) -> str:
        try:
            data = self.LOG_PATH.read_bytes()
        except Exception:
            return ""
        start = self.log_start if 0 <= self.log_start <= len(data) else 0
        return data[start:].decode("utf-8", "replace")

    def run(self) -> int:
        args = self.args
        wall_start = time.time()
        # wait for hero components to be built
        ready = False
        last = None
        for _ in range(90):
            try:
                last = self.inspect_hero()
                comps = (last or {}).get("components", {})
                if comps.get("Body") and comps.get("Head"):
                    ready = True
                    break
            except Exception as exc:
                last = {"error": str(exc)}
            time.sleep(0.5)
        if not ready:
            raise RuntimeError(f"hero appearance not ready in PIE: {last}")
        time.sleep(0.6)
        initial = self.inspect_hero()
        try:
            self.press("H", 0.08)
            time.sleep(0.25)
        except Exception:
            pass
        yaw = float(self.review.get("test_yaw_deg", 0.0))
        phases_raw: Dict[str, Any] = {}
        analysis: Dict[str, Any] = {}
        thresholds = {"idle": 0.0, "walk": float(args.walk_min_speed), "jog": float(args.jog_min_speed)}

        def do_phase(name: str, keys: Any, duration: float, settle: float) -> None:
            res = self.capture_phase(name, keys, duration, settle, yaw)
            phases_raw[name] = res
            phase_frames = res["samples"]
            if not phase_frames:
                analysis[name] = {"phase": name, "summary": {"frames": 0, "error": "no frames captured", "stop": res["stop"]}}
                return
            try:
                res_a = analyze_phase(self.rig, name, phase_frames, min_speed=thresholds.get(name, 40.0))
                if res["stop"].get("errors"):
                    res_a["summary"]["capture_errors"] = res["stop"]["errors"]
                analysis[name] = res_a
            except Exception as exc:
                analysis[name] = {"phase": name, "summary": {"frames": len(phase_frames), "error": f"analysis failed: {exc}"}}

        do_phase("idle", None, float(args.idle_duration), 0.5)
        do_phase("walk", "W", float(args.walk_duration), 0.45)
        # reset velocity before jog
        self.teleport_spot(yaw, settle=0.35)
        do_phase("jog", ["LeftShift", "W"], float(args.jog_duration), 0.45)
        if args.repeat_phases:
            # repeat walk/jog once from the rest spot to reduce single-pass noise
            do_phase("walk_2", "W", float(args.walk_duration), 0.45)
            self.teleport_spot(yaw, settle=0.35)
            do_phase("jog_2", ["LeftShift", "W"], float(args.jog_duration), 0.45)

        logs = self.log_text()
        hero_log_lines = [ln for ln in logs.splitlines() if "ThreeBodyHeroNext" in ln]
        build_lines = [ln for ln in hero_log_lines if "HERO_BUILD" in ln]
        cloth_disabled_log = any("cloth_disabled=1" in ln for ln in build_lines)
        cloth_enabled_log = any("cloth_disabled=0" in ln for ln in build_lines)
        body = ((initial.get("components") or {}).get("Body") or {})
        itr = body.get("interactor") or {}
        cloth_runtime = {
            "allow_cloth_actors": body.get("allow_cloth_actors"),
            "disable_cloth_simulation": body.get("disable_cloth_simulation"),
            "cloth_blend_weight": body.get("cloth_blend_weight"),
            "cloth_max_distance_scale": body.get("cloth_max_distance_scale"),
            "interactor": itr,
            "hero_build_lines": build_lines[-3:],
            "cloth_enabled_log": cloth_enabled_log,
            "cloth_disabled_log": cloth_disabled_log,
        }
        cloth_active = (body.get("allow_cloth_actors") is True and body.get("disable_cloth_simulation") is False
                        and isinstance(itr, dict) and int(itr.get("num_cloths") or 0) >= 1
                        and int(itr.get("dynamic_particles") or 0) > 0 and int(itr.get("kinematic_particles") or 0) > 0)
        # write raw samples compactly (already written raw files)
        report = {
            "schema": 1,
            "tool": "Tools/SkirtAudit/gait_probe.py",
            "mode": "live_pie",
            "generatedAt": self.iso_now(),
            "wallSeconds": round(time.time() - wall_start, 3),
            "projectRoot": str(self.project_root),
            "editorPid": int(self.client.instance_meta.get("processId")),
            "engineVersion": self.client.instance_meta.get("engineVersion"),
            "pieWorld": self.ref,
            "rig": {
                "sk_guard": str(self.rig["sk_path"].relative_to(self.project_root)).replace("\\", "/"),
                "phys_guard": str(self.rig["phys_path"].relative_to(self.project_root)).replace("\\", "/"),
                "section": 0,
                "clothing_asset": CLOTH_ASSET_NAME,
                "collision_thickness_cm": 3.0,
                "vertices": len(self.rig["vertices"]),
                "capture_bones": len(self.rig["capture_bones"]),
            },
            "initial": initial,
            "cloth_runtime": cloth_runtime,
            "phases": {k: v["summary"] for k, v in analysis.items()},
            "rawPhases": {k: {"frames": len(v["samples"]), "errors": v["stop"].get("errors", []),
                              "rawFile": v["stop"].get("file")} for k, v in phases_raw.items()},
            "acceptance": {
                "cloth_runtime_active": cloth_active,
                "cloth_simulation_time_ms": itr.get("simulation_time_ms") if isinstance(itr, dict) else None,
                "cloth_dynamic_particles": itr.get("dynamic_particles") if isinstance(itr, dict) else None,
                "cloth_kinematic_particles": itr.get("kinematic_particles") if isinstance(itr, dict) else None,
                "cloth_vertex_clearance_available": any(
                    (analysis.get(p, {}).get("summary", {}).get("cloth_particles") is not None)
                    for p in analysis),
                "note": "skinned_baseline_without_cloth metrics quantify the outer-skirt/leg penetration that ChaosCloth is enabled to avoid; actual simulated cloth vertices are not exposed by official UE Python. Use review_hero_next.py screenshots and optional cloth diag draft for visual/particle proof.",
                "result": "SAMPLED" if cloth_active and phases_raw else "CHECK",
            },
        }
        out_path = self.out_dir / "gait_report.json"
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # also write a compact phase report without per-frame arrays for quick reading
        compact = dict(report)
        compact["phases"] = {}
        for k, v in analysis.items():
            s = dict(v["summary"])
            s.pop("per_frame", None)
            compact["phases"][k] = s
        (self.out_dir / "gait_report_summary.json").write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] live gait report: {out_path}")
        for k, v in analysis.items():
            s = v["summary"]
            gw = s.get("continuous_gait_window", {})
            print(f"[PHASE] {k}: frames={s.get('frames')} dur={s.get('duration_s')} speed_mean={s.get('speed_cm_s', {}).get('mean')} "
                  f"skinned_pen_ratio={s.get('penetration_frame_ratio')} pen_frames={s.get('penetrating_frames')} "
                  f"max_depth={s.get('max_depth_cm_per_frame', {}).get('max')} window_pen_ratio={gw.get('penetration_frame_ratio')} "
                  f"window_max_vertices={gw.get('penetrating_vertices_max')} cycles={gw.get('stride_cycles_estimated')}")
        print(f"[CLOTH] active={cloth_active} flags=allow:{body.get('allow_cloth_actors')}/disable:{body.get('disable_cloth_simulation')} "
              f"interactor={itr} log_enabled={cloth_enabled_log}")
        return 0 if cloth_active else 1


# --------------------------------------------------------------------------- offline modes
def load_frames_file(path: pathlib.Path) -> Dict[str, List[Dict[str, Any]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    phases: Dict[str, List[Dict[str, Any]]] = {}
    if isinstance(data, dict) and "samples" in data:
        phases["frames"] = data["samples"]
    elif isinstance(data, dict) and "phases" in data:
        for k, v in data["phases"].items():
            if isinstance(v, dict) and "per_frame" in v:
                # cannot reconstruct raw frames from analyzed report
                raise ValueError("file is an analyzed report; provide raw capture JSON with samples")
            if isinstance(v, list):
                phases[k] = v
        if "rawPhases" in data:
            raw_root = path.parent
            for k, meta in data["rawPhases"].items():
                rf = meta.get("rawFile")
                if rf and pathlib.Path(rf).exists():
                    rd = json.loads(pathlib.Path(rf).read_text(encoding="utf-8"))
                    phases[k] = rd.get("samples", [])
    elif isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and ("bones" in v[0] or "cloth_positions_world" in v[0]):
                phases[k] = v
    elif isinstance(data, list):
        phases["frames"] = data
    if not phases:
        raise ValueError(f"no frame samples found in {path}")
    return phases


def analyze_offline_file(project_root: pathlib.Path, file_path: pathlib.Path, out_dir: pathlib.Path,
                         min_speeds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    rig = get_rig(project_root)
    phases = load_frames_file(file_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: Dict[str, Any] = {"schema": 1, "tool": "Tools/SkirtAudit/gait_probe.py", "mode": "offline_analysis",
                              "sourceFile": str(file_path), "projectRoot": str(project_root), "phases": {}}
    for name, frames in phases.items():
        ms = 40.0
        if min_speeds and name in min_speeds:
            ms = min_speeds[name]
        elif name.startswith("walk"):
            ms = 40.0
        elif name.startswith("jog"):
            ms = 100.0
        res = analyze_phase(rig, name, frames, min_speed=ms)
        report["phases"][name] = res["summary"]
    out_path = out_dir / "gait_report_offline.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def _synth_frames(rig: Dict[str, Any], n_frames: int, fps: float, mode: str,
                  cloth_override: Optional[Dict[int, List[float]]] = None) -> List[Dict[str, Any]]:
    """Build synthetic world-identity frames using real rest transforms + animated thigh rotation."""
    frames: List[Dict[str, Any]] = []
    rest = rig["rest_local_comp"]
    for fi in range(n_frames):
        t = fi / fps
        bones: Dict[str, List[float]] = {}
        for name in rig["capture_bones"]:
            q, tr = rest[name]
            bones[name] = [tr[0], tr[1], tr[2], q[0], q[1], q[2], q[3]]
        if mode in ("walk", "jog"):
            freq = 1.5 if mode == "walk" else 1.8
            amp = 28.0 if mode == "walk" else 40.0
            phase = 2.0 * math.pi * freq * t
            ang_l = amp * math.sin(phase)
            ang_r = -ang_l
            # rotate thigh_l/r about world X around their rest translation; rotate calf_l/r additionally
            for bone_name, ang_deg, extra in (("thigh_l", ang_l, -0.5 * abs(ang_l)), ("thigh_r", ang_r, -0.5 * abs(ang_r))):
                qr, trr = rest[bone_name]
                # rotation about X combined with rest rotation: q_new = qx * qr? local bend around bone-space axis; use world X for capsule swing
                half = math.radians(ang_deg) * 0.5
                qx = (math.sin(half), 0.0, 0.0, math.cos(half))
                # rotate rest bone world orientation about X; keep translation equal to rest translation
                qn = uc.qnorm(uc.qmul(qx, qr))
                bones[bone_name] = [trr[0], trr[1], trr[2], qn[0], qn[1], qn[2], qn[3]]
                # calf follows thigh swing + extra bend
                cname = "calf_l" if bone_name == "thigh_l" else "calf_r"
                cq, ct = rest[cname]
                chalf = math.radians(ang_deg + extra) * 0.5
                qcx = (math.sin(chalf), 0.0, 0.0, math.cos(chalf))
                qcn = uc.qnorm(uc.qmul(qcx, cq))
                # calf translation should rotate with thigh around hip; approximate by rotating offset around thigh rest position
                hip = trr
                off = (ct[0] - hip[0], ct[1] - hip[1], ct[2] - hip[2])
                off_rot = uc.qrot(qx, off)
                bones[cname] = [hip[0] + off_rot[0], hip[1] + off_rot[1], hip[2] + off_rot[2],
                                qcn[0], qcn[1], qcn[2], qcn[3]]
                # foot follows calf swing around hip (keeps the foot signal oscillating for cycle detection)
                fname = "foot_l" if bone_name == "thigh_l" else "foot_r"
                fq, ft = rest[fname]
                fcn = uc.qnorm(uc.qmul(qcx, fq))
                foff = (ft[0] - hip[0], ft[1] - hip[1], ft[2] - hip[2])
                foff_rot = uc.qrot(qx, foff)
                bones[fname] = [hip[0] + foff_rot[0], hip[1] + foff_rot[1], hip[2] + foff_rot[2],
                                fcn[0], fcn[1], fcn[2], fcn[3]]
            speed = 170.0 if mode == "walk" else 450.0
        else:
            speed = 0.0
        fr: Dict[str, Any] = {
            "dt": 1.0 / fps,
            "world_time": t,
            "hero_loc": [0.0, 0.0, 100.0],
            "hero_yaw": 0.0,
            "hero_vel": [speed, 0.0, 0.0],
            "hero_speed": speed,
            "body_world": {"t": [0.0, 0.0, 0.0], "rotator": [0.0, 0.0, 0.0]},
            "bones": bones,
            "cloth": {"allow_cloth_actors": True, "disable_cloth_simulation": False,
                      "interactor": {"num_cloths": 1, "dynamic_particles": 2079, "kinematic_particles": 273,
                                     "simulation_time_ms": 0.5 + 0.01 * fi}},
        }
        if cloth_override is not None and fi in cloth_override:
            fr["cloth_positions_world"] = cloth_override[fi]
        frames.append(fr)
    return frames


def run_self_test(project_root: pathlib.Path) -> Dict[str, Any]:
    rig = get_rig(project_root)
    checks: List[Dict[str, Any]] = []

    def check(name: str, cond: bool, detail: Any = "") -> None:
        checks.append({"name": name, "pass": bool(cond), "detail": detail})

    # 1) rest-idle CPU skinning reproduces real rest vertices and rest clearance stats
    idle = analyze_skinned_frame(rig, _synth_frames(rig, 1, 60.0, "idle")[0])
    ev = uc.collect_evidence(project_root)
    exp0 = ev["rest_clearance"]["render_section0_MI_Guard_Skirt"]
    check("rest CPU skinning penetrating_vertices == 0", idle["penetrating_vertices"] == 0, idle)
    check("rest CPU skinning near_within_3cm matches asset rest stat", abs(idle["near_within_3cm"] - exp0["near_within_3cm"]) <= 2,
          {"got": idle["near_within_3cm"], "expected": exp0["near_within_3cm"]})
    check("rest CPU skinning min_clearance matches asset rest stat",
          abs(float(idle["min_clearance_cm"]) - float(exp0["min_cm"])) < 0.15,
          {"got": idle["min_clearance_cm"], "expected": exp0["min_cm"]})

    # 2) synthetic walk phase => non-trivial skinned-baseline penetration, runs and cycles populated
    walk_frames = _synth_frames(rig, 72, 30.0, "walk")
    walk = analyze_phase(rig, "walk", walk_frames, min_speed=40.0)["summary"]
    check("synthetic walk captures frames/duration", walk["frames"] == 72 and walk["duration_s"] > 0.0, walk["duration_s"])
    check("synthetic walk produces skinned penetration (penetrating frames > 0)",
          walk["penetrating_frames"] > 0 and walk["penetration_frame_ratio"] > 0.0,
          {"pen_frames": walk["penetrating_frames"], "ratio": walk["penetration_frame_ratio"]})
    check("synthetic walk max penetration depth > 0.5 cm", float(walk["max_depth_cm_per_frame"]["max"]) > 0.5,
          walk["max_depth_cm_per_frame"])
    gw = walk["continuous_gait_window"]
    check("synthetic walk continuous gait window detected (>=80% frames)",
          gw["frames"] >= 0.8 * len(walk_frames), {"window": gw["frames"], "total": len(walk_frames)})
    check("synthetic walk stride cycles estimated", len(walk["cycles"]) >= 2,
          {"cycles": len(walk["cycles"]), "gw_cycles": gw.get("stride_cycles_estimated"),
           "cycle_durations": [c["duration_s"] for c in walk["cycles"]]})
    check("synthetic walk runs include contiguous fields",
          all(("frames" in r and "max_vertices" in r and "max_depth_cm" in r) for r in walk["runs"]),
          walk["runs"][:2])
    check("per-frame series contains required metrics",
          all(k in walk["per_frame"][0] for k in ("penetrating_vertices", "max_depth_cm", "min_clearance_cm", "speed_cm_s")),
          sorted(walk["per_frame"][0].keys()))

    # 3) synthetic cloth particles: place 7 points inside capsule surface with known depths; expect 7
    rest_particles = rig["sk_guard"]["cloth_asset"]["_physical_vertices"]
    leg_caps = rig["phys_guard"]["_leg_capsules_clean"]
    cap = leg_caps[0]
    mid = [(cap["a"][i] + cap["b"][i]) * 0.5 for i in range(3)]
    # points along radius direction: center itself is depth = radius; 2cm inside surface is depth 2
    test_points: List[List[float]] = []
    for k in range(7):
        d = (k + 1) * 0.5  # depth 0.5..3.5 cm
        # move from midpoint toward center? midpoint is on axis so signed dist = -radius; instead offset radially
        # sign distance = |p - closest| - radius; choose offset (radius - d) along +X from axis midpoint
        rr = max(0.01, cap["radius"] - d)
        test_points.append([mid[0] + rr, mid[1], mid[2]])
    # other particles placed far away from capsules (shift +200 X)
    far = [[p[0] + 200.0, p[1], p[2]] for p in rest_particles[7:]]
    cloth_pos = test_points + far
    cframes = _synth_frames(rig, 2, 30.0, "idle", cloth_override={0: cloth_pos, 1: cloth_pos})
    cm = analyze_cloth_particles_frame(rig, cframes[0])
    check("cloth particle analysis counts 7 synthetic penetrations", cm is not None and cm["penetrating_vertices"] == 7, cm)
    check("cloth particle max depth matches ~3.5cm", cm is not None and abs(cm["max_depth_cm"] - 3.5) <= 0.05, cm)
    cp_phase = analyze_phase(rig, "idle", cframes, min_speed=0.0)["summary"]
    check("cloth particles phase summary computed", "cloth_particles" in cp_phase and cp_phase["cloth_particles"]["frames"] == 2,
          cp_phase.get("cloth_particles", {}).get("penetrating_frames"))

    # 4) continuous run accounting: synthetic flags via cloth particles phase? test _contiguous_runs directly
    runs = _contiguous_runs([True, True, False, True, False, False, True, True, True], [i * 0.1 for i in range(9)])
    check("contiguous run helper counts 3 runs and longest 3 frames",
          len(runs) == 3 and max(r["frames"] for r in runs) == 3 and abs(runs[0]["duration_s"] - 0.1) < 1e-6, runs)

    # 5) cloth runtime natural particles / kinematic counts in asset evidence
    ca = ev["sk_guard"]["cloth_asset"]["physical_mesh"]
    wm1 = ca["weight_maps"]["1"]
    check("asset MaxDistance map has 2352 values / 273 zeros / 2079 positive",
          wm1["num_values"] == 2352 and wm1["zeros"] == 273 and wm1["positive"] == 2079, wm1)

    passed = sum(1 for c in checks if c["pass"])
    return {"ok": passed == len(checks), "passed": passed, "failed": len(checks) - passed, "checks": checks}


def main() -> int:
    ap = argparse.ArgumentParser(description="Continuous gait penetration probe for ThreeBody traveler (official resident MCP only in live mode)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    ap.add_argument("--expected-pid", type=int, default=27876)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--project-root", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--idle-duration", type=float, default=0.8)
    ap.add_argument("--walk-duration", type=float, default=2.4)
    ap.add_argument("--jog-duration", type=float, default=2.0)
    ap.add_argument("--walk-min-speed", type=float, default=40.0)
    ap.add_argument("--jog-min-speed", type=float, default=100.0)
    ap.add_argument("--repeat-phases", action="store_true")
    ap.add_argument("--no-teleport", action="store_true", help="do not reset hero to configured review test spot before phases")
    ap.add_argument("--analyze-frames", default="", help="offline: analyze raw capture JSON / NDJSON frame list")
    ap.add_argument("--self-test", action="store_true", help="offline geometry + metrics self-test (no UE)")
    args = ap.parse_args()
    project_root = pathlib.Path(args.project_root).resolve() if args.project_root else (PROJECT_ROOT or pathlib.Path.cwd())
    if args.self_test:
        res = run_self_test(project_root)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if args.analyze_frames:
        out_dir = pathlib.Path(args.out_dir) if args.out_dir else pathlib.Path(args.analyze_frames).resolve().parent
        rep = analyze_offline_file(project_root, pathlib.Path(args.analyze_frames).resolve(), out_dir)
        print(json.dumps({k: {"frames": v.get("frames"), "penetration_frame_ratio": v.get("penetration_frame_ratio"),
                              "max_depth_cm": v.get("max_depth_cm_per_frame", {}).get("max"),
                              "gait_window": v.get("continuous_gait_window", {}).get("frames"),
                              "cloth_particles": v.get("cloth_particles", {}).get("penetrating_frames")}
                          for k, v in rep["phases"].items()}, ensure_ascii=False, indent=2))
        print(f"[OK] offline report: {out_dir / 'gait_report_offline.json'}")
        return 0
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else (project_root / "Saved" / "ResidentReview" / ("skirtaudit_" + time.strftime("%Y%m%d_%H%M%S")))
    out_dir = out_dir.resolve()
    try:
        rig = get_rig(project_root)
        probe = LiveProbe(args, project_root, rig, out_dir)
        return probe.run()
    except Exception as exc:
        print(f"GAIT PROBE FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
