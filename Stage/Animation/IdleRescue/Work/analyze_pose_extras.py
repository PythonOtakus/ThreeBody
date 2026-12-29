#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline extended idle-pose analysis for baseline/current QA runs.

Computes T-pose / lean / skirt-leg proximity proxies from real pose_samples.csv
world-space body bones so the final verifier can add non-relaxed checks.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import sys

REPO = pathlib.Path(r"E:/Projects/ThreeBody")

SKIRT_BONES = [
    "skirt_main", "skirt_4", "skirt_8", "skirt_12", "skirt_16", "skirt_20",
    "skirt_24", "skirt_28", "skirt_32", "skirt_36", "skirt_40", "skirt_44",
    "skirt_48", "skirt_52", "skirt_56", "front_l_5", "front_r_5",
]


def v(row, b):
    return (float(row[f"b_{b}_x"]), float(row[f"b_{b}_y"]), float(row[f"b_{b}_z"]))


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(max(0.0, dot(a, a)))


def ang(a, b):
    na, nb = norm(a), norm(b)
    if na < 1e-9 or nb < 1e-9:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, dot(a, b) / (na * nb)))))


def point_segment_dist(p, a, b):
    ab = sub(b, a)
    ap = sub(p, a)
    d = dot(ab, ab)
    t = 0.0 if d < 1e-9 else max(0.0, min(1.0, dot(ap, ab) / d))
    q = add(a, mul(ab, t))
    return norm(sub(p, q))


def summarize(vals):
    if not vals:
        return {"n": 0, "mean": None, "min": None, "max": None}
    return {
        "n": len(vals),
        "mean": round(sum(vals) / len(vals), 3),
        "min": round(min(vals), 3),
        "max": round(max(vals), 3),
    }


def analyze(path: pathlib.Path, seq: str = "idle_front"):
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))
    sel = [r for r in rows if r.get("seq") == seq and r.get("pass") == "metrics"]
    if not sel:
        sel = [r for r in rows if r.get("seq") == seq]
    leans, arm_l, arm_r, arm_down_l, arm_down_r = [], [], [], [], []
    hand_below_l, hand_below_r, hem_d, pelvis, head = [], [], [], [], []
    for r in sel:
        pel = v(r, "pelvis")
        hd = v(r, "head")
        neck = v(r, "neck_01")
        up = sub(neck, pel)
        leans.append(ang(up, (0.0, 0.0, 1.0)))
        for side in ("l", "r"):
            ua = v(r, "upperarm_" + side)
            hand = v(r, "hand_" + side)
            av = sub(hand, ua)
            a_torso = ang(av, mul(up, -1.0))
            a_down = ang(av, (0.0, 0.0, -1.0))
            dz = hand[2] - ua[2]
            if side == "l":
                arm_l.append(a_torso)
                arm_down_l.append(a_down)
                hand_below_l.append(dz)
            else:
                arm_r.append(a_torso)
                arm_down_r.append(a_down)
                hand_below_r.append(dz)
        tL, cL = v(r, "thigh_l"), v(r, "calf_l")
        tR, cR = v(r, "thigh_r"), v(r, "calf_r")
        dmin = 1e9
        for sb in SKIRT_BONES:
            try:
                p = v(r, sb)
            except Exception:
                continue
            dmin = min(dmin, point_segment_dist(p, tL, cL), point_segment_dist(p, tR, cR))
        hem_d.append(dmin)
        pelvis.append(pel)
        head.append(hd)
    return {
        "path": path.as_posix(),
        "seq": seq,
        "rows": len(sel),
        "torso_lean_deg": summarize(leans),
        "arm_angle_vs_torso_l_deg": summarize(arm_l),
        "arm_angle_vs_torso_r_deg": summarize(arm_r),
        "arm_angle_vs_down_l_deg": summarize(arm_down_l),
        "arm_angle_vs_down_r_deg": summarize(arm_down_r),
        "hand_minus_upperarm_z_l_cm": summarize(hand_below_l),
        "hand_minus_upperarm_z_r_cm": summarize(hand_below_r),
        "hem_leg_min_dist_cm": summarize(hem_d),
    }


def main() -> int:
    runs = sys.argv[1:] or [
        "baseline_20261222_135410",
        "gaitstudio_v2_20261222_181615",
        "gaitstudio_final2_20261222_183900",
    ]
    out = []
    for name in runs:
        p = REPO / "Saved" / "LocomotionQA" / name / "pose_samples.csv"
        if not p.exists():
            out.append({"name": name, "missing": p.as_posix()})
            continue
        rec = analyze(p)
        rec["name"] = name
        out.append(rec)
        print("===", name)
        print(json.dumps({k: rec[k] for k in (
            "rows", "torso_lean_deg", "arm_angle_vs_torso_l_deg", "arm_angle_vs_torso_r_deg",
            "arm_angle_vs_down_l_deg", "arm_angle_vs_down_r_deg",
            "hand_minus_upperarm_z_l_cm", "hand_minus_upperarm_z_r_cm", "hem_leg_min_dist_cm",
        )}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
