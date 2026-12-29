#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline motion metrics / continuity helpers for Stage/Animation/MotionSourceReview."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import msr_uasset as mu


def wrap_deg(a: float) -> float:
    return ((a + 180.0) % 360.0) - 180.0


def quat_angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    """Angle between orientations using atan2 (stable near identity)."""
    # relative = b * conj(a)
    ax, ay, az, aw = (float(a[0]), float(a[1]), float(a[2]), float(a[3]))
    bx, by, bz, bw = (float(b[0]), float(b[1]), float(b[2]), float(b[3]))
    cx = bw * (-ax) + bx * aw + by * (-az) - bz * (-ay)
    cy = bw * (-ay) - bx * (-az) + by * aw + bz * (-ax)
    cz = bw * (-az) + bx * (-ay) - by * (-ax) + bz * aw
    cw = bw * aw - bx * (-ax) - by * (-ay) - bz * (-az)
    s = math.sqrt(cx * cx + cy * cy + cz * cz)
    return math.degrees(2.0 * math.atan2(s, abs(cw)))


def forward_vector_2d(cs: Dict[str, Any], bones: Sequence[Dict[str, Any]]) -> Optional[Tuple[float, float]]:
    """Estimate body facing direction from shoulder line (skeleton-agnostic).

    UE is left-handed (X forward, Y right): left side = (sin yaw, -cos yaw),
    therefore forward = (-left.y, left.x).  Uses upperarm_l - upperarm_r.
    """
    if "upperarm_l" not in cs or "upperarm_r" not in cs:
        return None
    l = cs["upperarm_l"][1]
    r = cs["upperarm_r"][1]
    lx, ly = l[0] - r[0], l[1] - r[1]
    n = math.hypot(lx, ly)
    if n < 1e-6:
        return None
    lx /= n; ly /= n
    # lat = upperarm_l - upperarm_r points to the character's LEFT.
    # UE left-handed: facing yaw has forward=(cos,sin), left=(sin,-cos) => forward=(-ly,lx).
    return (-ly, lx)


def facing_yaw_deg(vec: Sequence[float]) -> float:
    return math.degrees(math.atan2(vec[1], vec[0]))


def offline_pose(skeleton: Dict[str, Any], pose_keys: Dict[str, Any], frame: int,
                 in_place: bool = True) -> Dict[str, Any]:
    local = {bn: pose_keys["tracks"][bn][frame] for bn in pose_keys["tracks"]}
    cs = mu.component_pose(skeleton["final_bones"], local)
    if not in_place:
        return cs
    rg = cs["root"]
    return {bn: mu.relative_transform(cs[bn], rg) for bn in cs}


def pose_distance(skeleton: Dict[str, Any], a: Dict[str, Any], fa: int,
                  b: Dict[str, Any], fb: int, in_place: bool = True) -> Dict[str, float]:
    """Full-skeleton positional/rotational difference between two clips/frames."""
    ca = offline_pose(skeleton, a["pose_keys"], fa, in_place=in_place)
    cb = offline_pose(skeleton, b["pose_keys"], fb, in_place=in_place)
    common = [bn for bn in ca if bn in cb]
    pos = []
    ang = []
    for bn in common:
        pos.append(math.dist(ca[bn][1], cb[bn][1]))
        ang.append(quat_angle_deg(ca[bn][0], cb[bn][0]))
    return {"bones": len(common), "pos_max_cm": round(max(pos), 3), "pos_avg_cm": round(sum(pos) / len(pos), 3),
            "rot_max_deg": round(max(ang), 3), "rot_avg_deg": round(sum(ang) / len(ang), 3),
            "pelvis_pos_cm": round(math.dist(ca["pelvis"][1], cb["pelvis"][1]), 3) if "pelvis" in ca and "pelvis" in cb else None}


def frame_yaw_track(skeleton: Dict[str, Any], anim: Dict[str, Any], bone: str = "root") -> List[float]:
    tracks = anim["pose_keys"]["tracks"]
    out = []
    for fi in range(anim["keys"]):
        _p, y, _r = mu.rotator_from_quat_ue(tracks[bone][fi][0])
        out.append(y)
    return out


def unwrap_deg(angles: Sequence[float]) -> List[float]:
    out = [float(angles[0])]
    for a in angles[1:]:
        prev = out[-1]
        d = wrap_deg(a - prev)
        out.append(prev + d)
    return out


def clip_metrics(skeleton: Dict[str, Any], anim: Dict[str, Any]) -> Dict[str, Any]:
    nf = anim["frames"]
    keys = anim["keys"]
    fps = anim["fps"]
    length = anim["length"]
    tracks = anim["pose_keys"]["tracks"]
    curves_l = {c["name"].lower(): c for c in anim["curves"]}

    # Root trajectory from root local track
    root_loc = [tracks["root"][fi][1] for fi in range(keys)]
    root_yaw = unwrap_deg([mu.rotator_from_quat_ue(tracks["root"][fi][0])[1] for fi in range(keys)])
    path_xy = sum(math.dist(root_loc[i][:2], root_loc[i + 1][:2]) for i in range(keys - 1))
    net = [root_loc[-1][i] - root_loc[0][i] for i in range(3)]
    net_xy = math.hypot(net[0], net[1])
    max_xy = max(math.hypot(t[0] - root_loc[0][0], t[1] - root_loc[0][1]) for t in root_loc)
    speed_inst = [math.hypot(root_loc[i + 1][0] - root_loc[i][0], root_loc[i + 1][1] - root_loc[i][1]) * fps for i in range(keys - 1)]
    max_speed = max(speed_inst) if speed_inst else 0.0
    root_has_track = any(mu.channel_has_data(ch) for kind in ("Translation", "Rotation", "Scale")
                         for ch in anim["transforms"].get("root_CONTROL", {}).get(kind, []))
    travel_yaw = math.degrees(math.atan2(net[1], net[0])) if net_xy > 0.01 else None

    # In-place pose matches how root-locked clips are played; global pose includes root yaw.
    in_place = True
    cs_keys = {fi: offline_pose(skeleton, anim["pose_keys"], fi, in_place=in_place) for fi in range(keys)}
    cs_glob = {fi: offline_pose(skeleton, anim["pose_keys"], fi, in_place=False) for fi in range(keys)}
    pz = [cs_keys[i]["pelvis"][1][2] for i in range(keys)]
    pxy = [cs_keys[i]["pelvis"][1][:2] for i in range(keys)]
    pelvis_yaw = [mu.rotator_from_quat_ue(tracks["pelvis"][fi][0])[1] for fi in range(keys)]
    facing_in, facing_gl = [], []
    for fi in range(keys):
        fvi = forward_vector_2d(cs_keys[fi], skeleton["final_bones"])
        fvg = forward_vector_2d(cs_glob[fi], skeleton["final_bones"])
        facing_in.append(facing_yaw_deg(fvi) if fvi else None)
        facing_gl.append(facing_yaw_deg(fvg) if fvg else None)
    f0, fm, fn = facing_gl[0], facing_gl[nf // 2], facing_gl[-1]
    fi0, fin = facing_in[0], facing_in[-1]
    facing_change = wrap_deg(fn - f0) if f0 is not None and fn is not None else None
    facing_in_change = wrap_deg(fin - fi0) if fi0 is not None and fin is not None else None
    pelvis_change = wrap_deg(pelvis_yaw[-1] - pelvis_yaw[0])

    # Feet height / contact curves
    feet = {}
    pframes = list(range(keys))
    for side in ("foot_l", "foot_r"):
        hz = [cs_keys[i][side][1][2] for i in pframes]
        c = curves_l.get("contact_" + side[-1])
        if c is not None:
            vals = [mu.eval_rich_curve(c["rich_curve"], fi / fps) for fi in pframes]
            duty = sum(1 for v in vals if v > 0.5) / len(vals)
            csrc = "curve"
        else:
            vals = None
            th = min(hz) + 2.5
            duty = sum(1 for v in hz if v <= th) / len(hz)
            csrc = "height_min+2.5cm"
        feet[side] = {"height_avg_cm": round(sum(hz) / len(hz), 3), "height_min_cm": round(min(hz), 3),
                      "height_max_cm": round(max(hz), 3), "contact_duty": round(duty, 4), "contact_source": csrc,
                      "height_first_cm": round(hz[0], 3), "height_last_cm": round(hz[-1], 3)}

    # Loop seam (in-place full pose)
    seam = pose_distance(skeleton, anim, 0, anim, nf, in_place=True)

    curves_info = [{"name": c["name"], "keys": len(c["rich_curve"]["keys"]), "source": c["source"]} for c in anim["curves"]]
    return {
        "length_sec": round(length, 6), "frames": nf, "keys": keys, "fps": fps,
        "root_motion_enabled": anim["root_motion_enabled"], "force_root_lock": anim["force_root_lock"],
        "root_lock": anim["root_motion_root_lock_name"],
        "root_has_track_data": root_has_track,
        "root": {
            "net_xyz_cm": [round(x, 3) for x in net], "net_xy_cm": round(net_xy, 3), "path_xy_cm": round(path_xy, 3),
            "max_xy_cm": round(max_xy, 3), "avg_speed_cm_s": round(path_xy / length, 2) if length else 0.0,
            "max_speed_cm_s": round(max_speed, 2), "speed_first_last_cm_s": [round(speed_inst[0], 2) if speed_inst else 0.0,
                                                                             round(speed_inst[-1], 2) if speed_inst else 0.0],
            "travel_yaw_deg": round(travel_yaw, 2) if travel_yaw is not None else None,
            "yaw_first": round(root_yaw[0], 2), "yaw_mid": round(root_yaw[keys // 2], 2), "yaw_last": round(root_yaw[-1], 2),
            "yaw_change_deg": round(root_yaw[-1] - root_yaw[0], 2),
            "yaw_abs_path_deg": round(sum(abs(root_yaw[i + 1] - root_yaw[i]) for i in range(keys - 1)), 2),
            "z_min_cm": round(min(t[2] for t in root_loc), 3), "z_max_cm": round(max(t[2] for t in root_loc), 3),
        },
        "pelvis": {
            "height_avg_cm": round(sum(pz) / len(pz), 3), "height_min_cm": round(min(pz), 3), "height_max_cm": round(max(pz), 3),
            "height_first_cm": round(pz[0], 3), "height_last_cm": round(pz[-1], 3),
            "xy_span_cm": [round(max(x for x, _ in pxy) - min(x for x, _ in pxy), 3),
                           round(max(y for _, y in pxy) - min(y for _, y in pxy), 3)],
            "local_yaw_first": round(pelvis_yaw[0], 2), "local_yaw_mid": round(pelvis_yaw[keys // 2], 2),
            "local_yaw_last": round(pelvis_yaw[-1], 2), "local_yaw_change_deg": round(pelvis_change, 2),
            "facing_yaw_first": round(f0, 2) if f0 is not None else None,
            "facing_yaw_mid": round(fm, 2) if fm is not None else None,
            "facing_yaw_last": round(fn, 2) if fn is not None else None,
            "facing_change_deg": round(facing_change, 2) if facing_change is not None else None,
            "inplace_facing_yaw_first": round(fi0, 2) if fi0 is not None else None,
            "inplace_facing_yaw_last": round(fin, 2) if fin is not None else None,
            "inplace_facing_change_deg": round(facing_in_change, 2) if facing_in_change is not None else None,
        },
        "feet": feet,
        "loop_seam": seam,
        "curves": curves_info,
    }
