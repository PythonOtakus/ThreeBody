#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline native-single-node state simulation for ThreeBody HeroNext.

Pure-Python model of the C++ locomotion weights, jump/fall/land state machine,
animation key selection and playrate clamps. It performs no manual pose math and
never loads or runs Unreal Engine.
"""
from __future__ import annotations

import json
import math
import pathlib
from typing import Dict, List, Tuple

ROOT = pathlib.Path(__file__).resolve()
PROJECT = next(p for p in ROOT.parents if (p / "ThreeBody.uproject").exists())
STAGE = ROOT.parents[2] if ROOT.parents[2].parent.parent.name == "Stage" else None
CONFIG_PATH = (STAGE or PROJECT) / "Content/Data/threebody-hero-next.json"


def smooth01(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def damp(cur: float, target: float, dt: float, rate: float) -> float:
    return cur + (target - cur) * (1.0 - math.exp(-max(0.0, rate) * max(0.0, dt)))


def weights(speed: float, cfg: dict) -> Tuple[float, float, float]:
    idle_in = smooth01(speed / max(1.0, cfg["idle_speed_in_cm_s"]))
    lo = cfg["walk_to_jog_speed_lo_cm_s"]
    hi = max(lo + 20.0, cfg["walk_to_jog_speed_hi_cm_s"])
    jog_in = smooth01((speed - lo) / max(1.0, hi - lo))
    return 1.0 - idle_in, (1.0 - jog_in) * idle_in, jog_in


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def select_ground_key(speed: float, cfg: dict) -> Tuple[str, float]:
    idle_w, walk_w, jog_w = weights(speed, cfg)
    if jog_w > 0.5:
        rate = clamp(speed / max(1.0, cfg["jog_natural_speed_fallback"]), cfg["jog_playrate_min"], cfg["jog_playrate_max"])
        return "jog", max(1.0, rate)
    if walk_w > 0.25:
        rate = clamp(speed / max(1.0, cfg["walk_natural_speed_fallback"]), cfg["walk_playrate_min"], cfg["walk_playrate_max"])
        return "walk", max(1.0, rate)
    return "idle", 1.0


def run() -> Dict:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    anim = cfg["animation"]
    anims = cfg["assets"]["animations"]
    failures: List[str] = []

    def check(cond: bool, name: str, detail="") -> None:
        if not cond:
            failures.append(f"{name}: {detail}")

    # 1) Locomotion weights (kept thresholds) + native key/playrate selection
    for speed in (0.0, 45.0, 90.0, 230.0, 435.0, 810.0):
        w = weights(speed, anim)
        check(abs(sum(w) - 1.0) < 1e-6, f"weights sum speed={speed}", w)
        check(min(w) >= -1e-9, f"weights non-negative speed={speed}", w)
    idle0 = weights(0.0, anim)
    check(idle0[0] > 0.999, "idle speed selects idle", idle0)
    crouch_w = weights(230.0, anim)
    check(crouch_w[1] > 0.99, "crouch speed selects walk", crouch_w)
    walk_w = weights(435.0, anim)
    check(walk_w[2] > 0.99, "normal travel selects jog", walk_w)
    sprint_w = weights(810.0, anim)
    check(sprint_w[2] > 0.99, "sprint selects jog sample", sprint_w)
    check(anim["jog_playrate_max"] >= 810.0 / anim["jog_natural_speed_fallback"], "jog playrate covers sprint speed")

    key_rates = {}
    for speed in (0.0, 230.0, 435.0, 810.0):
        key, rate = select_ground_key(speed, anim)
        key_rates[str(speed)] = {"key": key, "rate": round(rate, 4)}
        check(key in anims, f"selected key configured speed={speed}", key)
        check(anims[key]["loop"] is True, f"ground key loops speed={speed}", key)
        if key == "walk":
            check(anim["walk_playrate_min"] - 1e-6 <= rate <= anim["walk_playrate_max"] + 1e-6, "walk rate clamped", rate)
        if key == "jog":
            check(anim["jog_playrate_min"] - 1e-6 <= rate <= anim["jog_playrate_max"] + 1e-6, "jog rate clamped", rate)

    # 2) 60 Hz jump/fall/land native state simulation (~0.73s airtime)
    dt = 1.0 / 60.0
    air_mode = 0
    was_air = False
    jump_t = 0.0
    fall_t = 0.0
    land_t = 0.0
    vertical = 0.0
    airborne = False
    modes_seen: List[int] = []
    keys_seen: List[str] = []
    jump_len = 0.9
    fall_len = 0.8
    land_len = 0.7
    fade_end = land_len * clamp(anim["land_fade_end_ratio"], 0.2, 1.0)
    for frame in range(int(1.8 / dt)):
        if frame == 1:
            airborne = True
            vertical = 550.0
        elif frame > 1:
            if airborne:
                vertical -= 1500.0 * dt
                if vertical <= -550.0:
                    vertical = -550.0
                    airborne = False
            else:
                vertical = 0.0
        if airborne and not was_air:
            air_mode = 1 if vertical > max(20.0, -anim["jump_to_fall_velocity_cm_s"]) else 2
            jump_t = 0.0
            fall_t = 0.0
        elif not airborne and was_air:
            air_mode = 3
            land_t = 0.0
        if airborne:
            if air_mode == 1:
                jump_t += dt
                if jump_t >= jump_len * 0.78 or vertical < anim["jump_to_fall_velocity_cm_s"]:
                    air_mode = 2
                    fall_t = 0.0
            elif air_mode == 2:
                fall_t = math.fmod(fall_t + dt, fall_len)
        else:
            if air_mode == 3:
                land_t += dt
                if land_t >= fade_end:
                    air_mode = 0
            else:
                air_mode = 0
        was_air = airborne
        if frame >= 1 and air_mode not in modes_seen:
            modes_seen.append(air_mode)
        key = {1: "jump", 2: "fall", 3: "land"}.get(air_mode, "idle")
        if not keys_seen or keys_seen[-1] != key:
            keys_seen.append(key)
    check(modes_seen == [1, 2, 3, 0], "air state sequence jump->fall->land->ground", modes_seen)
    check(keys_seen == ["idle", "jump", "fall", "land", "idle"], "native single-node key sequence", keys_seen)
    for key in ("jump", "fall", "land"):
        check(key in anims, f"air key configured {key}", key)
    check(anims["jump"]["loop"] is False and anims["land"]["loop"] is False and anims["fall"]["loop"] is True,
          "air loop flags match native single-node switching")
    check(len(keys_seen) >= 4, "native transitions recorded", keys_seen)

    # 3) Action trigger durations remain positive/loggable (visuals use safe native sequences only)
    action_durations = {
        "pickup": float(anim["pickup_duration"]),
        "strike": float(anim["strike_duration"]),
        "bow": float(anim["bow_duration"]),
        "cover": float(anim["cover_duration"]),
    }
    for name, dur in action_durations.items():
        check(dur >= 0.3, f"action duration positive {name}", dur)

    native_transitions = []
    for i in range(len(keys_seen) - 1):
        native_transitions.append({"from": keys_seen[i], "to": keys_seen[i + 1]})
    check(len(native_transitions) >= 4, "native_transitions list complete", native_transitions)

    report = {
        "ok": not failures,
        "config": str(CONFIG_PATH),
        "mode": "native_single_node",
        "weights": {
            "idle": [round(x, 4) for x in idle0],
            "crouch_230": [round(x, 4) for x in crouch_w],
            "walk_435": [round(x, 4) for x in walk_w],
            "sprint_810": [round(x, 4) for x in sprint_w],
        },
        "key_rates": key_rates,
        "air_modes_seen": modes_seen,
        "keys_seen": keys_seen,
        "native_transitions": native_transitions,
        "action_durations": action_durations,
        "failures": failures,
    }
    return report


def main() -> int:
    report = run()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("MOTION_SIM:", "PASS" if report["ok"] else "FAIL")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
