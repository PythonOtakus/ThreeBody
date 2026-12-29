#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline synthetic self-tests for metrics_motion.py.

These fixtures are deterministic SYNTHETIC data used only to prove the metric
formulas and thresholds behave as intended. They are NOT UE/PIE measurements.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
from typing import Any, Dict, List

import metrics_motion as mm


def make_samples(kind: str) -> List[Dict[str, Any]]:
    samples: List[Dict[str, Any]] = []
    dt = 1.0 / 60.0
    speed = 300.0 if kind in ("good_walk", "sliding_walk") else 0.0
    for i in range(72):
        t = i * dt
        hero_x = speed * t
        hero = [hero_x, 0.0, 88.0]
        bones: Dict[str, List[float]] = {
            "root": [hero_x, 0.0, 0.0],
            "pelvis": [hero_x, 0.0, 92.0],
            "spine_04": [hero_x, 0.0, 120.0],
            "head": [hero_x, 0.0, 160.0],
            "hand_l": [hero_x, -30.0, 105.0],
            "hand_r": [hero_x, 30.0, 105.0],
            "foot_l": [hero_x, -10.0, 20.0],
            "foot_r": [hero_x, 10.0, 20.0],
            "ball_l": [hero_x, -10.0, 18.0],
            "ball_r": [hero_x, 10.0, 18.0],
        }
        # contact bands: left planted for i in [0,24], right for [30,54]
        contact_l = 0 <= i <= 24
        contact_r = 30 <= i <= 54
        if contact_l:
            flx = hero_x if kind == "sliding_walk" else 0.0
            bones["foot_l"] = [flx, -10.0, 5.0]
        elif i <= 35:
            k = (i - 24) / 11.0
            bones["foot_l"] = [0.0 + 70.0 * k, -10.0, 5.0 + 15.0 * math.sin(math.pi * k)]
        else:
            bones["foot_l"] = [70.0, -10.0, 20.0]
        if contact_r:
            frx = hero_x if kind == "sliding_walk" else 70.0
            bones["foot_r"] = [frx, 10.0, 5.0]
        elif i < 30:
            bones["foot_r"] = [70.0, 10.0, 20.0]
        else:
            k = (i - 54) / 17.0
            bones["foot_r"] = [70.0 - 70.0 * k, 10.0, 5.0 + 15.0 * math.sin(math.pi * k)]
        bones["ball_l"] = [bones["foot_l"][0], bones["foot_l"][1], bones["foot_l"][2] - 1.0]
        bones["ball_r"] = [bones["foot_r"][0], bones["foot_r"][1], bones["foot_r"][2] - 1.0]
        yaw = 0.0
        if kind == "turn_snap" and i == 20:
            yaw = 35.0
        elif kind == "turn_snap" and i > 20:
            yaw = 35.0
        if kind == "jump_pop" and 30 <= i <= 34:
            for b in list(bones.keys()):
                bones[b] = [bones[b][0], bones[b][1], bones[b][2] + 60.0]
        sample = {
            "seq": i, "t": round(t, 6), "wall": round(t, 6), "dt": dt if not (kind == "frame_gap" and i == 37) else 0.25,
            "hero": hero, "yaw": yaw, "vel": [speed, 0.0, 0.0], "speed2d": speed,
            "falling": False, "capsule_half": 88.0, "bones": bones,
        }
        if kind == "frame_gap" and i >= 37:
            sample["t"] = round(t + 0.20, 6)
        samples.append(sample)
    return samples


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    results: Dict[str, Any] = {"synthetic_only": True, "note": "formula self-test fixtures, NOT PIE measurements", "tests": []}

    def add(name: str, ok: bool, detail: Any = "") -> None:
        results["tests"].append({"name": name, "pass": bool(ok), "detail": detail})

    good = mm.evaluate_scenario("good_walk", make_samples("good_walk"), scenario_kind="loco")
    add("planted walk passes all checks", good["regression_free"], good["failed_checks"])
    add("planted walk stance slip < 10 cm/s p95",
        good["metrics"]["foot"]["combined"]["stance_slip_cm_s"]["p95"] < 10.0,
        good["metrics"]["foot"]["combined"]["stance_slip_cm_s"])

    slide = mm.evaluate_scenario("sliding_walk", make_samples("sliding_walk"), scenario_kind="loco")
    add("sliding walk fails foot slip p95", not slide["regression_free"] and "foot_slip_cm_s_p95" in slide["failed_checks"],
        {"failed": slide["failed_checks"], "slip": slide["metrics"]["foot"]["combined"]["stance_slip_cm_s"]})
    add("sliding walk detects ~100% hero-speed slip",
        slide["metrics"]["foot"]["combined"]["stance_slip_pct_of_hero_speed"]["p95"] > 80.0,
        slide["metrics"]["foot"]["combined"]["stance_slip_pct_of_hero_speed"])

    pop = mm.evaluate_scenario("jump_pop", make_samples("jump_pop"), scenario_kind="generic")
    add("pose pop detected as spike", "pose_step_spikes" in pop["failed_checks"] and pop["metrics"]["pose"]["spike_count"] >= 1,
        {"failed": pop["failed_checks"], "spikes": pop["metrics"]["pose"]["spike_count"]})

    gap = mm.evaluate_scenario("frame_gap", make_samples("frame_gap"), scenario_kind="generic")
    add("frame gap detected", "frame_gaps" in gap["failed_checks"] and gap["metrics"]["timing"]["frame_gap_count"] >= 1,
        {"failed": gap["failed_checks"], "gaps": gap["metrics"]["timing"]["frame_gap_count"]})

    snap = mm.evaluate_scenario("turn_snap", make_samples("turn_snap"), scenario_kind="turn")
    add("snap yaw detected", "yaw_snap" in snap["failed_checks"], {"failed": snap["failed_checks"], "step": snap["metrics"]["turn"]["yaw_step_deg"]})

    logs = [
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION kind=strike why=fire_strike duration=0.70",
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION_ANIM driver=native_abp kind=strike why=fire_strike cand=1/1 anim=X slot=DefaultSlot blend_in=0.12 blend_out=0.18 play_rate=1.00 repeat=0 rapid=0 montage_len=1.000 state_dur=0.70",
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION kind=strike why=fire_strike duration=0.70",
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION_ANIM driver=native_abp kind=strike why=fire_strike cand=1/1 anim=X slot=DefaultSlot blend_in=0.12 blend_out=0.18 play_rate=1.00 repeat=1 rapid=1 montage_len=1.000 state_dur=0.70",
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION kind=strike why=fire_strike duration=0.70",
        "LogThreeBody: ThreeBodyHeroNext: HERO_ACTION_ANIM driver=native_abp kind=strike why=fire_strike cand=1/1 anim=X slot=DefaultSlot blend_in=0.12 blend_out=0.18 play_rate=1.00 repeat=1 rapid=1 montage_len=1.000 state_dur=0.70",
    ]
    repeat = mm.analyze_action_logs(logs, mapped_kinds=["strike"])
    add("repeat triggers consistent (3 triggers -> 3 anim logs, repeat flags=2)",
        len(repeat["problems"]) == 0 and repeat["per_kind"]["strike"]["triggers"] == 3
        and repeat["per_kind"]["strike"]["anims"] == 3 and repeat["repeat_flags"] == 2, repeat["per_kind"])
    missing = mm.analyze_action_logs(logs[:3], mapped_kinds=["strike"])
    add("missing action anim detected", len(missing["problems"]) >= 1 and missing["per_kind"]["strike"].get("missing_anims") == 1,
        missing["problems"])
    unmapped = mm.analyze_action_logs([
        "ThreeBodyHeroNext: HERO_ACTION kind=pickup why=pick_wood duration=0.85",
        "ThreeBodyHeroNext: HERO_ACTION_ANIM driver=native_abp kind=pickup why=pick_wood cand=1/1 anim=Y slot=DefaultSlot blend_in=0.12 blend_out=0.18 play_rate=1.00 repeat=0 rapid=0 montage_len=1.000 state_dur=0.85",
    ], mapped_kinds=["strike"])
    add("unmapped kind unexpected anim detected", len(unmapped["problems"]) == 1, unmapped["problems"])

    passed = sum(1 for t in results["tests"] if t["pass"])
    results["passed"] = passed
    results["failed"] = len(results["tests"]) - passed
    results["result"] = "PASS" if results["failed"] == 0 else "FAIL"
    for t in results["tests"]:
        print(("[PASS] " if t["pass"] else "[FAIL] ") + t["name"] + ((" | " + str(t["detail"])) if not t["pass"] else ""))
    print("SYNTHETIC FORMULA SELF-TEST:", results["result"], f"{passed}/{len(results['tests'])}")
    if args.report:
        p = pathlib.Path(args.report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if results["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
