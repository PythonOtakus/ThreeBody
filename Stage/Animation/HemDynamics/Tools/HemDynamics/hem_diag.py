#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline analyzer for HemDynamics diagnostic NDJSON (physical cloth particles vs PHYS_Guard leg capsules).

Expected input lines are written by the optional ThreeBodyHemDynamics::Sample() hook to:
  Saved/HemDynamics/hem_cloth_diag.ndjson

Each line: {"wall":..., "wt":..., "dt":..., "pts":2352, "pen0":..., "pen1":..., "pen3":...,
            "max_depth_cm":..., "min_clear_cm":..., "leg_inside":[4 ints], "leg_min_cm":[4 floats]}

This tool is strictly offline: it never launches or touches Unreal Editor/PIE.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
from typing import Any, Dict, List, Optional, Sequence

LEG_NAMES = ["thigh_l", "calf_l", "thigh_r", "calf_r"]


def analyze_records(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    frames = [r for r in records if isinstance(r, dict) and int(r.get("pts") or 0) > 0]
    if not frames:
        return {
            "result": "EMPTY",
            "frames": 0,
            "note": "No frames with simulated positions. Merge the optional Sample() hook, set diagnostics.enable=true, enter PIE, and re-check.",
        }

    def series(key: str, default: float = 0.0) -> List[float]:
        vals = []
        for r in frames:
            v = r.get(key, default)
            try:
                fv = float(v)
            except Exception:
                fv = default
            vals.append(fv)
        return vals

    wt = series("wt")
    walls = series("wall")
    dtv = [v for v in series("dt") if v > 0]
    pen0 = [int(r.get("pen0") or 0) for r in frames]
    pen1 = [int(r.get("pen1") or 0) for r in frames]
    pen3 = [int(r.get("pen3") or 0) for r in frames]
    max_depth = series("max_depth_cm")
    min_clear = series("min_clear_cm", 1.0e9)
    token_frames = [r for r in frames if int(r.get("pen0") or 0) > 0]

    # How many consecutive frames (in sample order) contain any particle inside a leg capsule.
    longest_run = 0
    cur = 0
    for v in pen0:
        if v > 0:
            cur += 1
            longest_run = max(longest_run, cur)
        else:
            cur = 0

    leg_inside_max = []
    leg_min_overall = []
    for i in range(4):
        mx = 0
        mn = 1.0e9
        for r in frames:
            arr = r.get("leg_inside") if isinstance(r.get("leg_inside"), list) else []
            if i < len(arr):
                try:
                    mx = max(mx, int(arr[i] or 0))
                except Exception:
                    pass
            arr2 = r.get("leg_min_cm") if isinstance(r.get("leg_min_cm"), list) else []
            if i < len(arr2):
                try:
                    fv = float(arr2[i])
                    if math.isfinite(fv) and fv < mn:
                        mn = fv
                except Exception:
                    pass
        leg_inside_max.append(mx)
        leg_min_overall.append(round(mn, 4) if mn < 1.0e8 else None)

    duration_s = round(max(wt) - min(wt), 3) if len(wt) >= 2 else 0.0
    wall_span = round(max(walls) - min(walls), 3) if len(walls) >= 2 and max(walls) > 0 else 0.0
    fps_mean = round(sum(1.0 / d for d in dtv) / len(dtv), 2) if dtv else None

    return {
        "frames": len(frames),
        "duration_s": duration_s,
        "wall_span_s": wall_span,
        "fps_mean_from_dt": fps_mean,
        "positions_per_frame": sorted(set(int(r.get("pts") or 0) for r in frames)),
        "frames_with_penetration_lt_0": len(token_frames),
        "penetration_frame_ratio": round(len(token_frames) / len(frames), 4),
        "longest_penetrating_run_frames": longest_run,
        "any_penetration_total_frames": len(token_frames),
        "max_pen0_per_frame": max(pen0),
        "mean_pen0_per_frame": round(sum(pen0) / len(pen0), 2),
        "max_pen1_per_frame": max(pen1),
        "max_pen3_per_frame": max(pen3),
        "worst_depth_cm": round(max(max_depth), 4),
        "worst_min_clear_cm": round(min(min_clear), 4),
        "per_leg_max_inside_particles": {LEG_NAMES[i]: leg_inside_max[i] for i in range(4)},
        "per_leg_min_clear_cm": {LEG_NAMES[i]: leg_min_overall[i] for i in range(4)},
        "note": "Signed distance is physical cloth particle to PHYS_Guard leg capsule surface (negative = inside leg capsule). Outer skirt surface still maps from these particles via the asset's cloth deformer; combine with screenshots.",
    }


def classify(stats: Dict[str, Any], pass_depth_cm: float = 0.5, fail_depth_cm: float = 1.5) -> Dict[str, Any]:
    out = dict(stats)
    if out.get("frames", 0) == 0:
        out["result"] = "EMPTY"
        return out
    worst = float(out.get("worst_depth_cm") or 0.0)
    if worst <= 0.0:
        out["result"] = "PASS_CLEAN"
    elif worst <= pass_depth_cm:
        out["result"] = "PASS_MINOR"
    elif worst <= fail_depth_cm:
        out["result"] = "WARN"
    else:
        out["result"] = "FAIL_PENETRATION"
    out["thresholds_cm"] = {"pass": pass_depth_cm, "warn": fail_depth_cm}
    return out


def load_ndjson(path: pathlib.Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    if not path.exists():
        return records
    for lineno, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                obj["_line"] = lineno
                records.append(obj)
        except Exception:
            continue
    return records


def simulate_check(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Synthetic parser fixtures with known penetration depths (not a geometry simulation)."""
    from_tool = []
    # Two synthetic records: one deep inside capsule (depth 9.75 cm), one 1.5 cm outside surface.
    from_tool.append({"pts": 1, "pen0": 1, "pen1": 1, "pen3": 1, "max_depth_cm": 9.75, "min_clear_cm": -9.75})
    from_tool.append({"pts": 1, "pen0": 0, "pen1": 0, "pen3": 1, "max_depth_cm": 0.0, "min_clear_cm": 1.5})
    return from_tool


def self_test() -> int:
    # 1) clean records -> PASS_CLEAN
    clean = [{"pts": 2352, "pen0": 0, "pen1": 0, "pen3": 120, "max_depth_cm": 0.0, "min_clear_cm": 0.8,
              "leg_inside": [0, 0, 0, 0], "leg_min_cm": [0.8, 1.2, 2.0, 2.1], "wt": 1.0, "dt": 0.0333, "wall": 10.0},
             {"pts": 2352, "pen0": 0, "pen1": 1, "pen3": 130, "max_depth_cm": 0.0, "min_clear_cm": 0.7,
              "leg_inside": [0, 0, 0, 0], "leg_min_cm": [0.7, 1.1, 2.0, 1.9], "wt": 1.033, "dt": 0.0333, "wall": 10.033}]
    st = classify(analyze_records(clean))
    assert st["result"] == "PASS_CLEAN", st
    assert st["frames"] == 2 and st["positions_per_frame"] == [2352]
    assert abs(st["per_leg_min_clear_cm"]["thigh_l"] - 0.7) < 1e-6

    # 2) two frames with penetration (2.0 cm -> FAIL) and a clean frame after -> ratio/run checks.
    bad = [{"pts": 2352, "pen0": 3, "pen1": 5, "pen3": 50, "max_depth_cm": 2.0, "min_clear_cm": -2.0,
            "leg_inside": [3, 0, 0, 0], "leg_min_cm": [-2.0, 1.0, 2.0, 2.0], "wt": 2.0, "dt": 0.0333, "wall": 20.0},
           {"pts": 2352, "pen0": 1, "pen1": 2, "pen3": 30, "max_depth_cm": 0.4, "min_clear_cm": -0.4,
            "leg_inside": [0, 1, 0, 0], "leg_min_cm": [0.5, -0.4, 2.0, 2.0], "wt": 2.033, "dt": 0.0333, "wall": 20.033},
           {"pts": 2352, "pen0": 0, "pen1": 0, "pen3": 20, "max_depth_cm": 0.0, "min_clear_cm": 0.3,
            "leg_inside": [0, 0, 0, 0], "leg_min_cm": [0.3, 0.6, 1.0, 1.0], "wt": 2.066, "dt": 0.0333, "wall": 20.066}]
    st2 = classify(analyze_records(bad))
    assert st2["result"] == "FAIL_PENETRATION", st2
    assert st2["frames_with_penetration_lt_0"] == 2
    assert st2["longest_penetrating_run_frames"] == 2
    assert st2["max_pen0_per_frame"] == 3
    assert st2["worst_depth_cm"] == 2.0
    assert st2["per_leg_max_inside_particles"]["thigh_l"] == 3
    assert st2["per_leg_max_inside_particles"]["calf_l"] == 1

    # 3) empty input.
    assert classify(analyze_records([]))["result"] == "EMPTY"

    # 4) synthetic geometry helper shape.
    helper = analyze_records(simulate_check([]))
    assert helper["frames"] == 2 and helper["worst_depth_cm"] == 9.75

    print("hem_diag self-test PASS (clean/minor, penetrating run/ratio, per-leg attribution, empty input, synthetic capsule depth)")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Analyze HemDynamics cloth-vs-leg-capsule NDJSON diagnostics (offline).")
    ap.add_argument("ndjson", nargs="?", help="Saved/HemDynamics/hem_cloth_diag.ndjson")
    ap.add_argument("--out", default="", help="Optional output JSON path")
    ap.add_argument("--pass-depth-cm", type=float, default=0.5)
    ap.add_argument("--fail-depth-cm", type=float, default=1.5)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()
    if not args.ndjson:
        ap.error("ndjson path is required unless --self-test")
    path = pathlib.Path(args.ndjson)
    if not path.exists():
        print("REFUSED: file not found: %s" % path, file=sys.stderr)
        return 2
    records = load_ndjson(path)
    report = {
        "tool": "HemDynamics/hem_diag.py",
        "source": str(path.resolve()),
        "results": classify(analyze_records(records), args.pass_depth_cm, args.fail_depth_cm),
    }
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
