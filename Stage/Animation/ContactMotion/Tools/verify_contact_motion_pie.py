#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resident PIE acceptance verifier for Stage/Animation/ContactMotion (official resident editor MCP only).

Prerequisites (performed by the integration/scheduling session, NOT by this tool):
  * Stage/Animation/ContactMotion/Tools/ue_contact_motion_assets.py --mode apply already succeeded
  * Stage/Animation/ContactMotion/Tools/apply_patch.py --apply already applied (Source/JSON/runtime_tuning)
  * same resident UnrealEditor PID is running embedded Selected Viewport PIE

This tool NEVER starts/stops PIE, never launches/kills processes, never edits assets/config.
It samples HeroNext_Body/Source bones via official MCP execute_python, injects real game input
through InputToolset.ApplyInput (C/W), checks real thresholds, and writes reports only under
Stage/Animation/ContactMotion/Reports/pie_contact_motion_<stamp>/ (or --out-dir).
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import threading
import time
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import resident_mcp as rm  # noqa: E402

LOG_PATH = REPO / "Saved" / "Logs" / "ThreeBody.log"
BONES = ["root", "pelvis", "spine_03", "spine_04", "spine_05", "neck_01", "head",
         "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
         "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
         "thigh_l", "calf_l", "foot_l", "ball_l",
         "thigh_r", "calf_r", "foot_r", "ball_r",
         "weapon_1", "weapon_2", "weapon_3", "weapon_4"]
SOURCE_BONES = ["root", "pelvis", "foot_l", "foot_r", "ball_l", "ball_r", "hand_l", "hand_r"]
REQUIRED_BONES = ["root", "pelvis", "head", "thigh_l", "calf_l", "foot_l", "ball_l",
                  "thigh_r", "calf_r", "foot_r", "ball_r", "hand_l", "hand_r"]

SAMPLE_CODE = r'''
import unreal, json, time
BONES = __BONES__
SBONES = __SBONES__
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0) if w is not None else None
out = {"world": w is not None, "hero": hero is not None, "wall": round(time.time(), 4)}
if w is not None:
    try: out["world_time"] = round(float(unreal.GameplayStatics.get_time_seconds(w)), 3)
    except Exception: pass
if hero is not None:
    comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
    body = comps.get("HeroNext_Body"); src = comps.get("HeroNext_Source"); head = comps.get("HeroNext_Head")
    W = unreal.RelativeTransformSpace.RTS_WORLD
    def b(comp, bn):
        try:
            t = comp.get_socket_transform(bn, W).translation
            return [round(float(t.x), 3), round(float(t.y), 3), round(float(t.z), 3)]
        except Exception:
            return None
    def cname(o):
        try: return o.get_class().get_name()
        except Exception: return None
    def vis(o):
        try: return bool(o.is_visible())
        except Exception: return None
    out["bones"] = {bn: b(body, bn) for bn in BONES} if body is not None else {}
    if src is not None:
        out["source_bones"] = {bn: b(src, bn) for bn in SBONES}
        d = {"class": cname(src), "anim_instance_class": cname(src.get_anim_instance()), "visible": vis(src)}
        try: d["anim_mode"] = str(src.get_editor_property("animation_mode"))
        except Exception as e: d["anim_mode_err"] = repr(e)
        try: d["tick_enabled"] = bool(src.is_component_tick_enabled())
        except Exception: pass
        inst = src.get_anim_instance()
        if inst is not None:
            for c in ["contact_l", "contact_r", "movedata_speed"]:
                try: d["curve_" + c] = round(float(inst.get_curve_value(unreal.Name(c))), 3)
                except Exception: pass
        out["source"] = d
    if body is not None:
        d = {"class": cname(body), "anim_instance_class": cname(body.get_anim_instance()), "visible": vis(body)}
        try: d["num_bones"] = int(body.get_num_bones())
        except Exception: pass
        out["body"] = d
    if head is not None:
        out["head"] = {"anim_instance_class": cname(head.get_anim_instance()), "visible": vis(head)}
    loc = hero.get_actor_location(); rot = hero.get_actor_rotation(); vel = hero.get_velocity()
    cap = hero.get_component_by_class(unreal.CapsuleComponent)
    move = hero.get_component_by_class(unreal.CharacterMovementComponent)
    try: caph = float(cap.get_unscaled_capsule_half_height())
    except Exception: caph = None
    out["loc"] = [round(float(loc.x), 2), round(float(loc.y), 2), round(float(loc.z), 2)]
    out["yaw"] = round(float(rot.yaw), 2)
    out["vel"] = [round(float(vel.x), 2), round(float(vel.y), 2), round(float(vel.z), 2)]
    out["speed2d"] = round((float(vel.x) ** 2 + float(vel.y) ** 2) ** 0.5, 3)
    out["caph"] = caph
    out["ground_z"] = round(float(loc.z) - caph, 3) if caph is not None else None
    try: out["crouched"] = bool(hero.is_crouched)
    except Exception: out["crouched"] = None
    try: out["falling"] = bool(move.is_falling())
    except Exception: out["falling"] = None
    try:
        hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x=float(loc.x), y=float(loc.y), z=60000.0),
            unreal.Vector(x=float(loc.x), y=float(loc.y), z=-5000.0), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
            True, [], unreal.DrawDebugTrace.NONE, True)
        out["terrain_z"] = round(float(hit.to_dict()["location"].z), 3) if hit is not None else None
    except Exception:
        out["terrain_z"] = None
json.dumps(out, ensure_ascii=False)
'''.replace("__BONES__", json.dumps(BONES)).replace("__SBONES__", json.dumps(SOURCE_BONES))

STAND_GATES: Dict[str, Dict[str, Optional[float]]] = {
    "pelvis_above_ground_mean_cm": {"min": 99.0, "max": 106.0},
    "knee_ext_l_mean_deg": {"min": 150.0, "max": 165.0},
    "knee_ext_r_mean_deg": {"min": 150.0, "max": 165.0},
    "knee_ext_all_samples_min_deg": {"min": 145.0, "max": None},
    "knee_ext_all_samples_max_deg": {"min": None, "max": 166.0},
    "knee_ext_lr_diff_deg": {"min": None, "max": 15.0},
    "ball_l_mean_cm": {"min": -2.5, "max": 2.5},
    "ball_r_mean_cm": {"min": -2.5, "max": 2.5},
    "ball_abs_worst_cm": {"min": None, "max": 3.5},
    "ball_lr_diff_cm": {"min": None, "max": 2.0},
    "foot_l_mean_cm": {"min": 6.5, "max": 14.0},
    "foot_r_mean_cm": {"min": 6.5, "max": 14.0},
    "head_above_ground_mean_cm": {"min": 167.0, "max": 176.0},
    "sway_head_max_disp_cm": {"min": 0.15, "max": 2.5},
    "sway_hand_l_max_disp_cm": {"min": 0.2, "max": 6.0},
    "sway_hand_r_max_disp_cm": {"min": 0.2, "max": 6.0},
    "sway_pelvis_max_disp_cm": {"min": None, "max": 1.2},
    "sway_foot_l_max_disp_cm": {"min": None, "max": 0.6},
    "sway_foot_r_max_disp_cm": {"min": None, "max": 0.6},
    "hero_speed_mean_cm_s": {"min": None, "max": 1.0},
    "torso_lean_mean_deg": {"min": None, "max": 15.0},
    "arm_down_l_mean_deg": {"min": None, "max": 45.0},
    "arm_down_r_mean_deg": {"min": None, "max": 45.0},
    "hand_minus_upperarm_z_l_cm": {"min": None, "max": -20.0},
    "hand_minus_upperarm_z_r_cm": {"min": None, "max": -20.0},
}

CROUCH_IDLE_GATES = {
    "pelvis_cm": (35.0, 65.0), "head_cm_max": (None, 140.0), "door_head_cm_max": (None, 168.0),
    "knee_l_deg": (25.0, 90.0), "knee_r_deg": (25.0, 90.0),
    "ball_l_cm": (-1.5, 4.5), "ball_r_cm": (-1.5, 4.5),
    "foot_l_cm": (6.0, 22.0), "foot_r_cm": (6.0, 22.0),
    "calf_l_min_cm": (8.0, None), "calf_r_min_cm": (8.0, None),
    "hand_l_cm": (15.0, None), "hand_r_cm": (15.0, None),
    "sway_pelvis_cm": (None, 2.5), "sway_foot_l_cm": (None, 1.5), "sway_foot_r_cm": (None, 1.5),
    "speed_cm_s": (None, 1.0), "pelvis_drop_vs_stand_cm": (35.0, None),
}
CROUCH_WALK_GATES = {
    "speed_cm_s": (180.0, 245.0), "pelvis_cm": (55.0, 90.0), "head_cm_max": (None, 168.0),
    "knee_l_deg": (65.0, 140.0), "knee_r_deg": (65.0, 140.0),
    "ball_l_min_cm": (-2.5, None), "ball_r_min_cm": (-2.5, None),
    "calf_l_min_cm": (5.0, None), "calf_r_min_cm": (5.0, None),
    "foot_l_min_cm": (5.0, None), "foot_r_min_cm": (5.0, None),
}


def unwrap(v: Any) -> Any:
    if isinstance(v, dict) and set(v.keys()) == {"returnValue"}:
        v = v["returnValue"]
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return json.loads(s)
        except Exception:
            return v
    return v


def py_call(client: "rm.ResidentMcpClient", code: str, attempts: int = 3) -> Any:
    last = None
    for k in range(attempts):
        try:
            return unwrap(client.execute_python(code))
        except Exception as e:
            last = e
            s = str(e).lower()
            if k + 1 < attempts and any(t in s for t in ("slow task", "blocks editor", "timeout", "timed out", "busy")):
                time.sleep(0.5)
                continue
            raise
    raise last if last else RuntimeError("execute_python failed")


def ang(a, b, c) -> Optional[float]:
    if not a or not b or not c:
        return None
    v1 = [a[i] - b[i] for i in range(3)]
    v2 = [c[i] - b[i] for i in range(3)]
    d = sum(x * y for x, y in zip(v1, v2))
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 < 1e-9 or n2 < 1e-9:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, d / (n1 * n2)))))


def valid_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in rows:
        if not r.get("hero") or not isinstance(r.get("bones"), dict) or r.get("ground_z") is None:
            continue
        if all(r["bones"].get(b) is not None for b in REQUIRED_BONES):
            out.append(r)
    return out


def rel_heights(rows: List[Dict[str, Any]], bone: str) -> List[float]:
    vals = []
    for r in rows:
        p = (r.get("bones") or {}).get(bone)
        if p is not None:
            vals.append(float(p[2]) - float(r["ground_z"]))
    return vals


def mean(vals: List[float]) -> Optional[float]:
    return sum(vals) / len(vals) if vals else None


def max_disp(rows: List[Dict[str, Any]], bone: str) -> Optional[float]:
    pts = [(r.get("bones") or {}).get(bone) for r in rows]
    pts = [p for p in pts if p is not None]
    if len(pts) < 2:
        return None
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    cz = sum(p[2] for p in pts) / len(pts)
    return max(math.sqrt((p[0] - cx) ** 2 + (p[1] - cy) ** 2 + (p[2] - cz) ** 2) for p in pts)


def eval_stand(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    v = valid_rows(rows)
    if len(v) < 8:
        return {"pass": False, "error": "insufficient valid samples: %d/%d" % (len(v), len(rows)), "sample_count": len(v)}
    pelvis = rel_heights(v, "pelvis")
    head = rel_heights(v, "head")
    ball_l, ball_r = rel_heights(v, "ball_l"), rel_heights(v, "ball_r")
    foot_l, foot_r = rel_heights(v, "foot_l"), rel_heights(v, "foot_r")
    kl = [ang(r["bones"]["thigh_l"], r["bones"]["calf_l"], r["bones"]["foot_l"]) for r in v]
    kr = [ang(r["bones"]["thigh_r"], r["bones"]["calf_r"], r["bones"]["foot_r"]) for r in v]
    kl = [x for x in kl if x is not None]
    kr = [x for x in kr if x is not None]
    leans, arm_l, arm_r, hdz_l, hdz_r = [], [], [], [], []
    for r in v:
        b = r["bones"]
        up = [b["neck_01"][i] - b["pelvis"][i] for i in range(3)]
        n = math.sqrt(sum(x * x for x in up))
        leans.append(math.degrees(math.acos(max(-1.0, min(1.0, up[2] / max(1e-9, n))))))
        for side, arr, dzs in (("l", arm_l, hdz_l), ("r", arm_r, hdz_r)):
            av = [b["hand_" + side][i] - b["upperarm_" + side][i] for i in range(3)]
            n2 = math.sqrt(sum(x * x for x in av))
            arr.append(math.degrees(math.acos(max(-1.0, min(1.0, -av[2] / max(1e-9, n2))))))
            dzs.append(b["hand_" + side][2] - b["upperarm_" + side][2])
    vals: Dict[str, Optional[float]] = {
        "pelvis_above_ground_mean_cm": mean(pelvis),
        "knee_ext_l_mean_deg": mean(kl), "knee_ext_r_mean_deg": mean(kr),
        "knee_ext_all_samples_min_deg": min(kl + kr) if kl and kr else None,
        "knee_ext_all_samples_max_deg": max(kl + kr) if kl and kr else None,
        "knee_ext_lr_diff_deg": abs(mean(kl) - mean(kr)) if kl and kr else None,
        "ball_l_mean_cm": mean(ball_l), "ball_r_mean_cm": mean(ball_r),
        "ball_abs_worst_cm": max(abs(x) for x in ball_l + ball_r) if ball_l and ball_r else None,
        "ball_lr_diff_cm": abs(mean(ball_l) - mean(ball_r)) if ball_l and ball_r else None,
        "foot_l_mean_cm": mean(foot_l), "foot_r_mean_cm": mean(foot_r),
        "head_above_ground_mean_cm": mean(head),
        "sway_head_max_disp_cm": max_disp(v, "head"), "sway_hand_l_max_disp_cm": max_disp(v, "hand_l"),
        "sway_hand_r_max_disp_cm": max_disp(v, "hand_r"), "sway_pelvis_max_disp_cm": max_disp(v, "pelvis"),
        "sway_foot_l_max_disp_cm": max_disp(v, "foot_l"), "sway_foot_r_max_disp_cm": max_disp(v, "foot_r"),
        "hero_speed_mean_cm_s": mean([float(r.get("speed2d") or 0.0) for r in v]),
        "torso_lean_mean_deg": mean(leans), "arm_down_l_mean_deg": mean(arm_l), "arm_down_r_mean_deg": mean(arm_r),
        "hand_minus_upperarm_z_l_cm": mean(hdz_l), "hand_minus_upperarm_z_r_cm": mean(hdz_r),
    }
    checks = []
    failed = []
    for key, gate in STAND_GATES.items():
        val = vals.get(key)
        ok = val is not None
        if ok and gate.get("min") is not None:
            ok = ok and float(val) >= float(gate["min"])
        if ok and gate.get("max") is not None:
            ok = ok and float(val) <= float(gate["max"])
        checks.append({"id": key, "value": None if val is None else round(val, 3), "min": gate.get("min"), "max": gate.get("max"), "pass": bool(ok)})
        if not ok:
            failed.append(key)
    if not all(r.get("crouched") is False for r in v):
        failed.append("standing_not_crouched")
    if not all(abs(float(r.get("caph") or 0.0) - 88.0) < 0.01 for r in v):
        failed.append("standing_capsule_half_88")
    return {"pass": not failed, "failed": failed, "sample_count": len(v), "values": {k: (round(v, 3) if v is not None else None) for k, v in vals.items()}, "checks": checks}


def eval_crouch_idle(rows: List[Dict[str, Any]], stand_pelvis: float) -> Dict[str, Any]:
    v = valid_rows(rows)
    if len(v) < 4:
        return {"pass": False, "error": "insufficient valid samples: %d/%d" % (len(v), len(rows)), "sample_count": len(v)}
    pelvis = rel_heights(v, "pelvis")
    head = rel_heights(v, "head")
    ball_l, ball_r = rel_heights(v, "ball_l"), rel_heights(v, "ball_r")
    foot_l, foot_r = rel_heights(v, "foot_l"), rel_heights(v, "foot_r")
    calf_l, calf_r = rel_heights(v, "calf_l"), rel_heights(v, "calf_r")
    hand_l, hand_r = rel_heights(v, "hand_l"), rel_heights(v, "hand_r")
    kl = [ang(r["bones"]["thigh_l"], r["bones"]["calf_l"], r["bones"]["foot_l"]) for r in v]
    kr = [ang(r["bones"]["thigh_r"], r["bones"]["calf_r"], r["bones"]["foot_r"]) for r in v]
    kl = [x for x in kl if x is not None]
    kr = [x for x in kr if x is not None]
    vals: Dict[str, Optional[float]] = {
        "pelvis_cm": mean(pelvis), "head_cm": mean(head),
        "knee_l_deg": mean(kl), "knee_r_deg": mean(kr),
        "ball_l_cm": mean(ball_l), "ball_r_cm": mean(ball_r),
        "foot_l_cm": mean(foot_l), "foot_r_cm": mean(foot_r),
        "calf_l_min_cm": min(calf_l) if calf_l else None, "calf_r_min_cm": min(calf_r) if calf_r else None,
        "hand_l_cm": mean(hand_l), "hand_r_cm": mean(hand_r),
        "sway_pelvis_cm": max_disp(v, "pelvis"), "sway_foot_l_cm": max_disp(v, "foot_l"), "sway_foot_r_cm": max_disp(v, "foot_r"),
        "speed_cm_s": mean([float(r.get("speed2d") or 0.0) for r in v]),
        "pelvis_drop_vs_stand_cm": (stand_pelvis - mean(pelvis)) if pelvis else None,
    }
    checks = []
    failed = []
    for key, (lo, hi) in CROUCH_IDLE_GATES.items():
        if key == "door_head_cm_max":
            val = vals.get("head_cm")
        elif key == "head_cm_max":
            val = vals.get("head_cm")
        else:
            val = vals.get(key)
        ok = val is not None
        if ok and lo is not None:
            ok = ok and float(val) >= float(lo)
        if ok and hi is not None:
            ok = ok and float(val) <= float(hi)
        checks.append({"id": key, "value": None if val is None else round(val, 3), "min": lo, "max": hi, "pass": bool(ok)})
        if not ok:
            failed.append(key)
    if not all(r.get("crouched") is True for r in v):
        failed.append("crouched_flag_true")
    if not all(abs(float(r.get("caph") or 0.0) - 40.0) < 0.01 for r in v):
        failed.append("crouch_capsule_half_40")
    return {"pass": not failed, "failed": failed, "sample_count": len(v), "values": {k: (round(x, 3) if x is not None else None) for k, x in vals.items()}, "checks": checks}


def eval_crouch_walk(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    v = valid_rows(rows)
    if len(v) < 5:
        return {"pass": False, "error": "insufficient valid samples: %d/%d" % (len(v), len(rows)), "sample_count": len(v)}
    pelvis = rel_heights(v, "pelvis")
    head = rel_heights(v, "head")
    ball_l, ball_r = rel_heights(v, "ball_l"), rel_heights(v, "ball_r")
    foot_l, foot_r = rel_heights(v, "foot_l"), rel_heights(v, "foot_r")
    calf_l, calf_r = rel_heights(v, "calf_l"), rel_heights(v, "calf_r")
    kl = [ang(r["bones"]["thigh_l"], r["bones"]["calf_l"], r["bones"]["foot_l"]) for r in v]
    kr = [ang(r["bones"]["thigh_r"], r["bones"]["calf_r"], r["bones"]["foot_r"]) for r in v]
    kl = [x for x in kl if x is not None]
    kr = [x for x in kr if x is not None]
    vals: Dict[str, Optional[float]] = {
        "speed_cm_s": mean([float(r.get("speed2d") or 0.0) for r in v]),
        "pelvis_cm": mean(pelvis), "head_cm": mean(head),
        "knee_l_deg": mean(kl), "knee_r_deg": mean(kr),
        "ball_l_min_cm": min(ball_l) if ball_l else None, "ball_r_min_cm": min(ball_r) if ball_r else None,
        "calf_l_min_cm": min(calf_l) if calf_l else None, "calf_r_min_cm": min(calf_r) if calf_r else None,
        "foot_l_min_cm": min(foot_l) if foot_l else None, "foot_r_min_cm": min(foot_r) if foot_r else None,
    }
    checks = []
    failed = []
    for key, (lo, hi) in CROUCH_WALK_GATES.items():
        val = vals.get(key)
        ok = val is not None
        if ok and lo is not None:
            ok = ok and float(val) >= float(lo)
        if ok and hi is not None:
            ok = ok and float(val) <= float(hi)
        checks.append({"id": key, "value": None if val is None else round(val, 3), "min": lo, "max": hi, "pass": bool(ok)})
        if not ok:
            failed.append(key)
    if not all(r.get("crouched") is True for r in v):
        failed.append("crouched_flag_true")
    if not all(abs(float(r.get("caph") or 0.0) - 40.0) < 0.01 for r in v):
        failed.append("crouch_capsule_half_40")
    # contact-foot height + horizontal slide proxy when contact curves available on Source
    contact_stats = {}
    for side in ("l", "r"):
        heights = []
        slides = []
        prev = None
        for r in v:
            cv = float((r.get("source") or {}).get("curve_contact_" + side, 0.0) or 0.0)
            p = r["bones"].get("ball_" + side)
            if cv > 0.5 and p is not None:
                heights.append(float(p[2]) - float(r["ground_z"]))
                if prev is not None and r.get("wall") is not None and prev.get("wall") is not None:
                    dt = max(0.005, float(r["wall"]) - float(prev["wall"]))
                    pp = prev["bones"].get("ball_" + side)
                    if pp is not None:
                        slides.append(math.hypot(p[0] - pp[0], p[1] - pp[1]) / dt)
            prev = r
        if heights:
            contact_stats["ball_" + side] = {"n": len(heights), "height_mean_cm": round(mean(heights) or 0.0, 3),
                                             "height_min_cm": round(min(heights), 3), "height_max_cm": round(max(heights), 3),
                                             "xy_speed_mean_cm_s": round(mean(slides) or 0.0, 2) if slides else None,
                                             "xy_speed_max_cm_s": round(max(slides), 2) if slides else None}
            if min(heights) < -2.5 or max(heights) > 8.0:
                failed.append("contact_height_" + side)
            if slides and (mean(slides) or 0.0) > 260.0:
                failed.append("contact_slide_" + side)
    return {"pass": not failed, "failed": failed, "sample_count": len(v),
            "values": {k: (round(x, 3) if x is not None else None) for k, x in vals.items()},
            "contact_stats": contact_stats, "checks": checks}


def min_heights(rows: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    v = valid_rows(rows)
    out: Dict[str, Optional[float]] = {}
    for bn in ("ball_l", "ball_r", "calf_l", "calf_r", "foot_l", "foot_r", "hand_l", "hand_r", "weapon_1", "weapon_2", "weapon_3", "weapon_4"):
        vals = rel_heights(v, bn)
        out[bn] = round(min(vals), 3) if vals else None
    return out


def read_log_slice(log_start: int) -> Dict[str, Any]:
    if not LOG_PATH.exists():
        return {"exists": False, "slice": [], "gait": [], "roles": [], "seq": {}, "errors": []}
    txt = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    idx = txt.rfind("ThreeBodyHeroNext: HERO_LOAD_REQUEST")
    text = txt[idx:] if idx >= 0 else txt[log_start:]
    keys = ("HERO_GAIT", "HERO_ANIM", "HERO_LOAD", "HERO_STATE", "HERO_BUILD", "HERO_CROUCH", "HERO_TUNING")
    lines = [ln for ln in text.splitlines() if any(k in ln for k in keys)]
    gait = [ln for ln in lines if "HERO_GAIT" in ln]
    roles = sorted(set(re.findall(r"HERO_GAIT driver=\w+ role=([a-z_]+)", "\n".join(gait))))
    seqs: Dict[str, str] = {}
    for ln in lines:
        m = re.search(r"HERO_GAIT_SEQ role=(\w+) path=(\S+)", ln)
        if m:
            seqs.setdefault(m.group(1), m.group(2))
    return {"exists": True, "from_last_load_request": idx >= 0, "slice": lines[-500:], "gait": gait[-300:],
            "roles": roles, "seq": seqs,
            "errors": [ln for ln in lines if any(k in ln for k in ("HERO_LOAD_ERROR", "HERO_GAIT_FALLBACK", "HERO_GAIT_MONTAGE_FAIL", "HERO_GAIT_SEQ_SKIP"))]}


def log_since(byte_pos: int) -> Dict[str, Any]:
    if not LOG_PATH.exists():
        return {"gait": [], "roles": [], "errors": []}
    data = LOG_PATH.read_bytes()
    text = data[byte_pos:].decode("utf-8", "replace") if 0 <= byte_pos <= len(data) else data.decode("utf-8", "replace")
    gait = [ln for ln in text.splitlines() if "HERO_GAIT" in ln]
    roles = sorted(set(re.findall(r"HERO_GAIT driver=\w+ role=([a-z_]+)", "\n".join(gait))))
    return {"gait": gait[-200:], "roles": roles,
            "errors": [ln for ln in gait if any(k in ln for k in ("HERO_GAIT_FALLBACK", "HERO_GAIT_MONTAGE_FAIL", "HERO_GAIT_SEQ_SKIP"))]}


def main() -> int:
    ap = argparse.ArgumentParser(description="PIE acceptance verifier for Stage/Animation/ContactMotion")
    ap.add_argument("--expected-pid", type=int, required=True)
    ap.add_argument("--url", default=rm.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--tag", default="contact_motion")
    ap.add_argument("--settle", type=float, default=1.0)
    ap.add_argument("--duration", type=float, default=2.2)
    ap.add_argument("--interval", type=float, default=0.06)
    ap.add_argument("--with-screenshots", action="store_true")
    ap.add_argument("--with-low-door", action="store_true")
    args = ap.parse_args()

    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else (STAGE / "Reports" / ("pie_%s_%s" % (args.tag, stamp)))
    out_dir.mkdir(parents=True, exist_ok=True)
    log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    report: Dict[str, Any] = {"schema": 1, "kind": "contact_motion_pie_verify", "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                              "expected_pid": args.expected_pid, "ok": False, "errors": [], "stages": {}}
    obs = None
    actor = None
    try:
        obs = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        if not obs.is_pie_running():
            report["refused"] = "PIE is not running; start embedded Selected Viewport PIE via scheduling session first (this tool never starts/stops PIE)."
            (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(json.dumps({"ok": False, "refused": report["refused"]}, ensure_ascii=False))
            return 2
        pie = rm.get_pie_world(obs)
        if not pie:
            report["refused"] = "no capturable PIE world found"
            (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            return 2
        ref = (pie.get("world") or {}).get("refPath")
        report["pie_world"] = {"refPath": ref, "pieWorlds": rm.pie_worlds_summary(obs.list_worlds())}
        actor = rm.ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
    except Exception as e:
        report["errors"].append("MCP connect/PIE state failed: %r" % (e,))
        (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return 2

    def take_sample() -> Dict[str, Any]:
        try:
            d = py_call(obs, SAMPLE_CODE)
            return d if isinstance(d, dict) else {"error": "bad sample type"}
        except Exception as e:
            return {"error": repr(e), "wall": time.time()}

    def sample_for(seconds: float, interval: float) -> List[Dict[str, Any]]:
        rows = []
        t0 = time.time()
        while time.time() - t0 < max(0.0, seconds):
            rows.append(take_sample())
            time.sleep(max(0.0, interval))
        return rows

    def apply_input(keys: List[str], duration: float) -> Dict[str, Any]:
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys]
        res = actor.apply_input(entries, duration=float(duration), world_ref=ref)
        ents = res.get("entries") if isinstance(res, dict) else None
        handled = bool(isinstance(ents, list) and ents and all(int(e.get("handledTicks") or 0) > 0 or bool(e.get("bHasHandler")) for e in ents))
        return {"keys": keys, "duration": duration, "handled": handled, "result": res}

    def capture(name: str, res: int = 960) -> Optional[str]:
        if not args.with_screenshots:
            return None
        try:
            raw = obs.call_toolset_raw("SceneCaptureToolset.SceneCaptureToolset", "CaptureGameViewport",
                                       {"world": {"refPath": ref}, "maxResolution": int(res)})
            data = rm.extract_png_bytes(raw)
            (out_dir / name).write_bytes(data)
            return name
        except Exception as e:
            report.setdefault("capture_warnings", []).append("%s: %r" % (name, e))
            return None

    def fail(err: str) -> None:
        report["errors"].append(err)

    time.sleep(max(0.0, args.settle))

    # 1) standing regression
    idle_rows = sample_for(args.duration, args.interval)
    (out_dir / "samples_idle_stand.json").write_text(json.dumps(idle_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    idle_eval = eval_stand(idle_rows)
    report["stages"]["idle_stand"] = {"evaluation": idle_eval, "shot": capture("01_idle_stand.png")}
    first_valid = (valid_rows(idle_rows) or [{}])[0]
    report["stages"]["idle_stand"]["body_anim_instance"] = (first_valid.get("body") or {}).get("anim_instance_class")
    report["stages"]["idle_stand"]["source_anim_instance"] = (first_valid.get("source") or {}).get("anim_instance_class")
    if not idle_eval.get("pass"):
        fail("idle_stand thresholds failed: %r" % (idle_eval.get("failed"),))
    if "ABP_Guard_ContactMotion" not in ((first_valid.get("body") or {}).get("anim_instance_class") or ""):
        fail("Body anim instance is not ABP_Guard_ContactMotion (config patch/assets not active?)")
    if "ABP_GuardGaitSource" not in ((first_valid.get("source") or {}).get("anim_instance_class") or ""):
        fail("Source anim instance is not ABP_GuardGaitSource_C")
    if ((first_valid.get("body") or {}).get("visible") is False) or ((first_valid.get("source") or {}).get("visible") is True):
        fail("visibility regression: Body must be visible and Source hidden")
    stand_pelvis = (idle_eval.get("values") or {}).get("pelvis_above_ground_mean_cm") or 102.45

    # 2) C crouch enter -> idle
    log_pos = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    t_press = time.time()
    press1 = apply_input(["C"], 0.08)
    enter_rows = sample_for(3.0, args.interval)
    (out_dir / "samples_crouch_enter.json").write_text(json.dumps(enter_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    valid_enter = valid_rows(enter_rows)
    settle_enter = valid_enter[-10:] if len(valid_enter) >= 10 else valid_enter
    enter_settled_eval = eval_crouch_idle(settle_enter, stand_pelvis)
    enter_min = min_heights(enter_rows)
    enter_log = log_since(log_pos)
    enter_checks = {
        "press_c_handled": bool(press1.get("handled")),
        "role_crouch_enter_seen": "crouch_enter" in enter_log["roles"],
        "role_crouch_idle_seen": "crouch_idle" in enter_log["roles"],
        "settled_crouch_idle_pass": bool(enter_settled_eval.get("pass")),
        "no_penetration_during_enter": (enter_min.get("ball_l") is not None and enter_min["ball_l"] >= -2.5
                                        and enter_min["ball_r"] >= -2.5
                                        and enter_min["calf_l"] >= 5.0 and enter_min["calf_r"] >= 5.0
                                        and enter_min["foot_l"] >= 5.0 and enter_min["foot_r"] >= 5.0),
        "transition_not_instant": True,
        "no_fallback": not enter_log["errors"],
    }
    # transition duration proxy: time until pelvis <= 65cm should be >= 0.2s (official 2.5s clip)
    t_deep = None
    for r in valid_enter:
        p = rel_heights([r], "pelvis")
        if p and p[0] <= 65.0:
            t_deep = float(r.get("wall") or time.time()) - t_press
            break
    if t_deep is not None and t_deep < 0.20:
        enter_checks["transition_not_instant"] = False
    # max per-sample pelvis drop check
    pel_seq = [rel_heights([r], "pelvis")[0] for r in valid_enter if rel_heights([r], "pelvis")]
    max_drop = max((pel_seq[i] - pel_seq[i + 1] for i in range(len(pel_seq) - 1)), default=0.0)
    if max_drop > 20.0:
        enter_checks["transition_not_instant"] = False
    report["stages"]["crouch_enter"] = {"press": press1, "min_heights": enter_min, "time_to_deep_s": None if t_deep is None else round(t_deep, 3),
                                        "max_per_sample_pelvis_drop_cm": round(max_drop, 3),
                                        "settled_evaluation": enter_settled_eval, "log_roles": enter_log["roles"],
                                        "checks": enter_checks, "shot": capture("02_crouch_idle.png")}
    if not all(enter_checks.values()):
        fail("crouch_enter failed: %r" % ([k for k, v in enter_checks.items() if not v],))
    report["stages"]["crouch_enter"]["settled_values"] = (enter_settled_eval.get("values") or {})

    # 3) W crouch walk
    log_pos = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    hold_state: Dict[str, Any] = {}
    def walk_worker():
        hold_state["start"] = time.time()
        try:
            hold_state["event"] = apply_input(["W"], 2.4)
        except Exception as e:
            hold_state["error"] = repr(e)
        hold_state["end"] = time.time()
    th = threading.Thread(target=walk_worker, daemon=True)
    th.start()
    walk_rows = []
    while th.is_alive():
        walk_rows.append(take_sample())
        time.sleep(max(0.0, args.interval))
    th.join(timeout=1.0)
    t_walk_start = hold_state.get("start", time.time() - 2.4)
    (out_dir / "samples_crouch_walk.json").write_text(json.dumps(walk_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # settled window: after 0.7s from W start, until W ends
    walk_valid = [r for r in valid_rows(walk_rows) if float(r.get("wall") or 0.0) >= t_walk_start + 0.7]
    walk_eval = eval_crouch_walk(walk_valid)
    walk_min = min_heights(walk_rows)
    walk_log = log_since(log_pos)
    walk_checks = {
        "w_handled": bool((hold_state.get("event") or {}).get("handled")),
        "role_crouch_walk_seen": "crouch_walk" in walk_log["roles"],
        "crouch_walk_gates_pass": bool(walk_eval.get("pass")),
        "no_penetration_during_walk": (walk_min.get("ball_l") is not None and walk_min["ball_l"] >= -2.5
                                       and walk_min["ball_r"] >= -2.5
                                       and walk_min["calf_l"] >= 5.0 and walk_min["calf_r"] >= 5.0
                                       and walk_min["foot_l"] >= 5.0 and walk_min["foot_r"] >= 5.0),
        "no_fallback": not walk_log["errors"],
    }
    report["stages"]["crouch_walk"] = {"hold": {k: v for k, v in hold_state.items() if k != "event"}, "w_handled": bool((hold_state.get("event") or {}).get("handled")),
                                       "min_heights": walk_min, "evaluation": walk_eval, "log_roles": walk_log["roles"],
                                       "checks": walk_checks, "shot": capture("03_crouch_walk.png")}
    if not all(walk_checks.values()):
        fail("crouch_walk failed: %r" % ([k for k, v in walk_checks.items() if not v],))

    # 4) release W -> crouch stop -> crouch idle
    log_pos = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    stop_rows = sample_for(2.8, args.interval)
    (out_dir / "samples_crouch_stop.json").write_text(json.dumps(stop_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    stop_valid = valid_rows(stop_rows)
    stop_settled = stop_valid[-10:] if len(stop_valid) >= 10 else stop_valid
    stop_eval = eval_crouch_idle(stop_settled, stand_pelvis)
    stop_min = min_heights(stop_rows)
    stop_log = log_since(log_pos)
    # deceleration time from release
    t_rel = hold_state.get("end", time.time())
    t_still = None
    for r in stop_valid:
        if float(r.get("speed2d") or 0.0) <= 5.0 and float(r.get("wall") or 0.0) >= t_rel:
            t_still = float(r["wall"]) - t_rel
            break
    pel_stop = [rel_heights([r], "pelvis")[0] for r in stop_valid if rel_heights([r], "pelvis")]
    max_stop_drop = max((pel_stop[i] - pel_stop[i + 1] for i in range(len(pel_stop) - 1)), default=0.0)
    stop_checks = {
        "decelerates_to_still": t_still is not None and t_still <= 1.0,
        "role_crouch_idle_after_walk": "crouch_idle" in stop_log["roles"],
        "settled_crouch_idle_pass": bool(stop_eval.get("pass")),
        "no_penetration_during_stop": (stop_min.get("ball_l") is not None and stop_min["ball_l"] >= -2.5
                                       and stop_min["ball_r"] >= -2.5
                                       and stop_min["calf_l"] >= 5.0 and stop_min["calf_r"] >= 5.0
                                       and stop_min["foot_l"] >= 5.0 and stop_min["foot_r"] >= 5.0),
        "stop_not_instant": max_stop_drop <= 15.0,
        "no_fallback": not stop_log["errors"],
    }
    report["stages"]["crouch_stop"] = {"time_to_still_s": None if t_still is None else round(t_still, 3),
                                       "max_per_sample_pelvis_drop_cm": round(max_stop_drop, 3),
                                       "min_heights": stop_min, "settled_evaluation": stop_eval,
                                       "log_roles": stop_log["roles"], "checks": stop_checks,
                                       "shot": capture("04_crouch_stop_idle.png")}
    if not all(stop_checks.values()):
        fail("crouch_stop failed: %r" % ([k for k, v in stop_checks.items() if not v],))

    # 5) C stand up -> idle stand strict regression
    log_pos = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
    t_stand_press = time.time()
    press2 = apply_input(["C"], 0.08)
    stand_rows = sample_for(3.0, args.interval)
    (out_dir / "samples_stand_after_crouch.json").write_text(json.dumps(stand_rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    stand_valid = valid_rows(stand_rows)
    stand_settled = stand_valid[-12:] if len(stand_valid) >= 12 else stand_valid
    stand_eval2 = eval_stand(stand_settled)
    stand_min = min_heights(stand_rows)
    stand_log = log_since(log_pos)
    # transition duration proxy: time until pelvis >= 95cm should be >= 0.4s (official 2.5s clip)
    t_up = None
    for r in stand_valid:
        p = rel_heights([r], "pelvis")
        if p and p[0] >= 95.0:
            t_up = float(r.get("wall") or time.time()) - t_stand_press
            break
    pel_rise = [rel_heights([r], "pelvis")[0] for r in stand_valid if rel_heights([r], "pelvis")]
    max_rise = max((pel_rise[i + 1] - pel_rise[i] for i in range(len(pel_rise) - 1)), default=0.0)
    stand_checks = {
        "press_c_handled": bool(press2.get("handled")),
        "role_crouch_exit_seen": "crouch_exit" in stand_log["roles"],
        "role_idle_seen": "idle" in stand_log["roles"],
        "final_stand_strict_pass": bool(stand_eval2.get("pass")),
        "no_penetration_during_stand": (stand_min.get("ball_l") is not None and stand_min["ball_l"] >= -2.5
                                        and stand_min["ball_r"] >= -2.5
                                        and stand_min["calf_l"] >= 5.0 and stand_min["calf_r"] >= 5.0
                                        and stand_min["foot_l"] >= 5.0 and stand_min["foot_r"] >= 5.0),
        "transition_not_instant": (t_up is not None and t_up >= 0.4 and max_rise <= 20.0),
        "no_fallback": not stand_log["errors"],
    }
    report["stages"]["stand_after_crouch"] = {"press": press2, "time_to_stand_s": None if t_up is None else round(t_up, 3),
                                              "max_per_sample_pelvis_rise_cm": round(max_rise, 3),
                                              "min_heights": stand_min, "evaluation": stand_eval2,
                                              "log_roles": stand_log["roles"], "checks": stand_checks,
                                              "shot": capture("05_stand_after_crouch.png")}
    if not all(stand_checks.values()):
        fail("stand_after_crouch failed: %r" % ([k for k, v in stand_checks.items() if not v],))

    # 6) log / path / instance checks
    log = read_log_slice(log_start)
    seq = log.get("seq") or {}
    path_checks = {
        "log_driver_ready_abp": any("HERO_GAIT_READY" in l and "driver=abp" in l and "ABP_GuardGaitSource" in l for l in log["gait"]),
        "no_load_error": not any("HERO_LOAD_ERROR" in l for l in log["slice"]),
        "no_fallback": not any("HERO_GAIT_FALLBACK" in l for l in log["gait"]),
        "no_montage_fail": not any("HERO_GAIT_MONTAGE_FAIL" in l for l in log["gait"]),
        "no_seq_skip": not any("HERO_GAIT_SEQ_SKIP" in l for l in log["slice"]),
        "role_idle": "idle" in log["roles"],
        "role_crouch_enter": "crouch_enter" in log["roles"],
        "role_crouch_idle": "crouch_idle" in log["roles"],
        "role_crouch_walk": "crouch_walk" in log["roles"],
        "role_crouch_exit": "crouch_exit" in log["roles"],
        "seq_crouch_idle_cm": "CM_M_Neutral_Crouch_Idle_Loop" in (seq.get("crouch_idle") or ""),
        "seq_crouch_walk_cm": "CM_M_Neutral_Crouch_Loop_F" in (seq.get("crouch_walk") or ""),
        "seq_stand_to_crouch_cm": "CM_M_Relaxed_Transition_Stand_to_Crouch" in (seq.get("stand_to_crouch") or ""),
        "seq_crouch_to_stand_cm": "CM_M_Relaxed_Transition_Crouch_to_Stand" in (seq.get("crouch_to_stand") or ""),
        "no_old_crouch_idle_selected": "MT_M_Neutral_Crouch_Idle_Break" not in (seq.get("crouch_idle") or ""),
        "no_old_crouch_walk_selected": "MT_LookAtPOI_test_crouch_loop" not in (seq.get("crouch_walk") or ""),
    }
    report["logs"] = {"roles": log["roles"], "seq_paths": seq, "error_lines": log["errors"], "checks": path_checks,
                      "gait_tail": log["gait"][-40:]}
    if not all(path_checks.values()):
        fail("log/path checks failed: %r" % ([k for k, v in path_checks.items() if not v],))

    # 7) optional low door (王宫洞门 PortalX=661.5m PortalZ=-151.9m, base 37.75m, clearance 1.68m)
    if args.with_low_door:
        try:
            # Save hero state first
            before_rows = sample_for(0.1, 0.1)
            before = valid_rows(before_rows)[0] if valid_rows(before_rows) else None
            if before is None:
                raise RuntimeError("no valid hero sample before low-door test")
            out_x, out_y = -0.25, 0.9683  # portal outward normal in world X/Y (from PortalNormalX/Z)
            portal_x_cm, portal_y_cm = 661.5 * 100.0, -151.9 * 100.0
            tx = portal_x_cm + out_x * 180.0
            ty = portal_y_cm + out_y * 180.0
            inward_yaw = math.degrees(math.atan2(-out_y, -out_x))
            code = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
tx, ty, yaw = __ARGS__
hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x=float(tx), y=float(ty), z=60000.0),
    unreal.Vector(x=float(tx), y=float(ty), z=-5000.0), unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
if hit is None: raise RuntimeError("no ground at low door outside point")
gz = float(hit.to_dict()["location"].z)
cap = hero.get_component_by_class(unreal.CapsuleComponent)
half = float(cap.get_unscaled_capsule_half_height())
move = hero.get_component_by_class(unreal.CharacterMovementComponent)
try: move.stop_movement_immediately()
except Exception: pass
hero.set_actor_location(unreal.Vector(x=float(tx), y=float(ty), z=gz + half + 4.0), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0))
json.dumps({"ok": True, "ground_z": round(gz, 3), "hero_z": round(gz + half + 4.0, 3), "yaw": float(yaw)})
'''.replace("__ARGS__", repr((tx, ty, inward_yaw)))
            tp = py_call(obs, code)
            # crouch, settle, check head <=168cm and capsule 40
            apply_input(["C"], 0.08)
            time.sleep(2.8)
            door_crouch_rows = sample_for(1.2, args.interval)
            door_crouch_eval = eval_crouch_idle(valid_rows(door_crouch_rows)[-10:], stand_pelvis)
            door_head = (door_crouch_eval.get("values") or {}).get("head_cm")
            # walk through gate: W 2.2s; measure inward displacement along -out
            log_pos = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
            st = {}
            def door_walk():
                st["start"] = time.time()
                try: st["event"] = apply_input(["W"], 2.2)
                except Exception as e: st["error"] = repr(e)
            th2 = threading.Thread(target=door_walk, daemon=True)
            th2.start()
            door_rows = []
            while th2.is_alive():
                door_rows.append(take_sample())
                time.sleep(max(0.0, args.interval))
            th2.join(timeout=1.0)
            dv = valid_rows(door_rows)
            if dv:
                p0, p1 = dv[0]["loc"], dv[-1]["loc"]
                inward = (p1[0] - p0[0]) * (-out_x) + (p1[1] - p0[1]) * (-out_y)
            else:
                inward = 0.0
            door_min = min_heights(door_rows)
            door_log = log_since(log_pos)
            door_checks = {
                "head_below_168cm_crouch": door_head is not None and door_head <= 168.0,
                "crouch_capsule_half_40": all(abs(float(r.get("caph") or 0.0) - 40.0) < 0.01 for r in dv) if dv else False,
                "walked_inward_gt_250cm": inward > 250.0,
                "crouch_walk_role_seen": "crouch_walk" in door_log["roles"],
                "no_penetration": (door_min.get("ball_l") is not None and door_min["ball_l"] >= -2.5 and door_min["ball_r"] >= -2.5
                                   and door_min["calf_l"] >= 5.0 and door_min["calf_r"] >= 5.0),
            }
            report["stages"]["low_door"] = {"teleport": tp, "inward_displacement_cm": round(inward, 2),
                                            "crouch_head_cm": door_head, "min_heights": door_min,
                                            "log_roles": door_log["roles"], "checks": door_checks,
                                            "shot": capture("06_low_door.png")}
            if not all(door_checks.values()):
                fail("low_door failed: %r" % ([k for k, v in door_checks.items() if not v],))
            # restore hero location/yaw/control first, then uncrouch in a safe open spot
            loc = before.get("loc") or [0, 0, 0]
            yaw = before.get("yaw") or 0.0
            restore_code = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
x, y, z, yaw = __ARGS__
move = hero.get_component_by_class(unreal.CharacterMovementComponent)
try: move.stop_movement_immediately()
except Exception: pass
hero.set_actor_location(unreal.Vector(x=float(x), y=float(y), z=float(z)), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=0.0, yaw=float(yaw), roll=0.0))
json.dumps({"ok": True})
'''.replace("__ARGS__", repr((loc[0], loc[1], loc[2], yaw)))
            report["stages"]["low_door"]["restore"] = py_call(obs, restore_code)
            try:
                apply_input(["C"], 0.08)
                time.sleep(2.8)
            except Exception:
                pass
        except Exception as e:
            report["stages"]["low_door"] = {"error": repr(e)}
            fail("low_door exception: %r" % (e,))

    report["ok"] = not report["errors"]
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("ContactMotion PIE verify: ok=%s out=%s" % (report["ok"], out_dir))
    for name in ("idle_stand", "crouch_enter", "crouch_walk", "crouch_stop", "stand_after_crouch"):
        st = report["stages"].get(name) or {}
        ev = st.get("evaluation") or st.get("settled_evaluation") or {}
        vals = ev.get("values") or st.get("settled_values") or {}
        print("  %-18s pass=%s vals=%s" % (name, ev.get("pass"), json.dumps(vals, ensure_ascii=False)[:240]))
    for e in report["errors"]:
        print("  ERROR:", e)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
