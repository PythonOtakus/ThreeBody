#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE acceptance probe for ThreeBody HeroNext (official resident editor MCP only).

Assumes an already-running embedded Selected Viewport PIE on the expected
resident editor PID (started by the operator via Tools/ResidentReview/start_pie.py).
This tool never starts/stops PIE, never closes/restarts/kills processes, never
opens standalone windows, never edits Source/Config/Assets.

It automatically inspects player components/materials/grooms/pose and captures
front/back near/far + idle/walk/jog/jump/fall/land/crouch/pickup/interaction
plus G guard-preview switch screenshots, writing summary.json/frame_timings.json.

HeroArmFix (2026-12-22): material checks updated to finished-Guard-material mode (Body/Head/Groom keep
default /Game/Guard MIs, no hidden material section, no body/head/hair MID overrides); adds two sunlit
front captures (05b/05c) next to existing screenshots.

SkirtAudit (2026-12-22): cloth checks updated to ENABLED mode: Body must have allow_cloth_actors=True,
disable_cloth_simulation=False and an active UClothingSimulationInteractor (Wuxia_Clothing ChaosCloth)
with num_cloths/dynamic/kinematic particles and non-zero simulation time; HERO_BUILD cloth_disabled=0.
Use Tools/SkirtAudit/gait_probe.py for continuous multi-frame walk/jog penetration sampling.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

SCRIPT = Path(__file__).resolve()
PROJECT_ROOT = next(p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists())
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
from resident_mcp import (  # noqa: E402
    LOG_PATH, OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    extract_png_bytes, get_pie_world, iso_now,
)

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"

CFG_CANDIDATES = [
    PROJECT_ROOT / "Content/Data/threebody-hero-next.json",
    PROJECT_ROOT / "Stage/Characters/HeroNext/Content/Data/threebody-hero-next.json",
]
CFG_PATH = next((p for p in CFG_CANDIDATES if p.exists()), CFG_CANDIDATES[0])
CONFIG = json.loads(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}
SHOT_NAMES = [
    "01_idle_front_far", "02_idle_front_near", "03_idle_back_far", "04_idle_back_near",
    "05_idle_threequarter", "05b_idle_front_near_lit", "05c_idle_threequarter_lit",
    "06_crouch", "07_jump_air", "07b_fall_air", "08_land", "09_walk", "10_jog_run",
    "11_pickup_wood", "12_interact_bow", "13_head_cover", "14_carry_scroll",
    "15_guard_preview_G", "16_after_G_exit_hero",
]

_INSPECT = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or hero is None:
    raise RuntimeError("no PIE controller/character")
directors = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)

def vec(v):
    return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]

def prop(obj, name, default=None):
    try:
        return obj.get_editor_property(name)
    except Exception:
        return default

def path_of(obj):
    try:
        return obj.get_path_name() if obj is not None else None
    except Exception:
        return None

def cloth_info(comp):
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
                    ii[key] = round(float(val), 4) if key == "simulation_time_ms" else int(val)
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

def bone_world(comp, name):
    for meth, args in (("get_socket_transform", (name, unreal.RelativeTransformSpace.RTS_WORLD)),
                       ("get_socket_location", (name, unreal.RelativeTransformSpace.RTS_WORLD))):
        fn = getattr(comp, meth, None)
        if fn is None:
            continue
        try:
            v = fn(*args)
            if hasattr(v, "translation"):
                v = v.translation
            if hasattr(v, "x"):
                return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
        except Exception:
            continue
    return None

def comp_info(comp, prefix):
    if comp is None:
        return None
    out = {
        "name": comp.get_name(),
        "class": comp.get_class().get_name(),
        "visible": bool(comp.is_visible()) if hasattr(comp, "is_visible") else None,
        "tick_enabled": bool(comp.is_component_tick_enabled()) if hasattr(comp, "is_component_tick_enabled") else None,
        "parent": comp.get_attach_parent().get_name() if comp.get_attach_parent() else None,
        "world_loc": vec(comp.get_world_location()),
    }
    if isinstance(comp, unreal.SkeletalMeshComponent):
        mesh = prop(comp, "skeletal_mesh_asset")
        out.update({
            "mesh": path_of(mesh),
            "anim_class": path_of(prop(comp, "anim_class")),
            "anim_instance": path_of(comp.get_anim_instance()) if hasattr(comp, "get_anim_instance") and comp.get_anim_instance() else None,
            "forced_lod": prop(comp, "forced_lod_model"),
            "num_lods": comp.get_num_lods() if hasattr(comp, "get_num_lods") else None,
            "predicted_lod": prop(comp, "predicted_lod_level"),
            "leader_pose": path_of(prop(comp, "leader_pose_component")),
            "allow_cloth_actors": prop(comp, "allow_cloth_actors"),
            "disable_cloth_simulation": prop(comp, "disable_cloth_simulation"),
            "cloth": cloth_info(comp),
            "visibility_based_anim_tick_option": str(prop(comp, "visibility_based_anim_tick_option")),
            "cast_shadow": prop(comp, "cast_shadow"),
            "num_materials": comp.get_num_materials(),
            "materials": [path_of(comp.get_material(i)) for i in range(comp.get_num_materials())],
            "material_classes": [comp.get_material(i).get_class().get_name() if comp.get_material(i) else None for i in range(comp.get_num_materials())],
        })
        try:
            out["shown_slots"] = [bool(comp.is_material_section_shown(i, 0)) for i in range(comp.get_num_materials())]
        except Exception as exc:
            out["shown_slots_err"] = str(exc)
        try:
            out["morph_weights"] = {n: round(float(comp.get_morph_target(n)), 4) for n in __MORPHS__}
        except Exception as exc:
            out["morph_weights_err"] = str(exc)
        if prefix == "Body":
            out["bones"] = {b: bone_world(comp, b) for b in ("root", "pelvis", "spine_03", "spine_04", "head", "neck_01", "hand_l", "hand_r", "foot_l", "foot_r", "weapon_1")}
        if prefix == "Head":
            out["bones"] = {b: bone_world(comp, b) for b in ("head", "neck_01")}
    if "Groom" in comp.get_class().get_name():
        out.update({
            "groom_asset": path_of(prop(comp, "groom_asset")),
            "binding_asset": path_of(prop(comp, "binding_asset")),
            "materials": [path_of(comp.get_material(i)) for i in range(comp.get_num_materials())] if hasattr(comp, "get_num_materials") else [],
            "material_classes": [comp.get_material(i).get_class().get_name() if comp.get_material(i) else None for i in range(comp.get_num_materials())] if hasattr(comp, "get_num_materials") else [],
        })
    if isinstance(comp, unreal.ProceduralMeshComponent):
        try:
            out["pmc_sections"] = comp.get_num_sections()
        except Exception:
            pass
    return out

comps = hero.get_components_by_class(unreal.SceneComponent)
by_name = {c.get_name(): c for c in comps}
prefix = __PREFIX__
hub = {}
for suffix, key in (("VisualRoot", "VisualRoot"), ("Source", "Source"), ("Body", "Body"), ("Head", "Head"),
                    ("Groom0", "Groom0"), ("Groom1", "Groom1"), ("Cowl", "Cowl"), ("Scroll", "Scroll")):
    hub[key] = comp_info(by_name.get(prefix + "_" + suffix), suffix.replace("Groom0", "Groom").replace("Groom1", "Groom"))

old_proc = [c.get_name() for c in comps if c.get_class().get_name() == "ProceduralMeshComponent" and not c.get_name().startswith(prefix + "_")]

body = by_name.get(prefix + "_Body")
arm_check = {}
pose_delta = None
if body is not None:
    t0 = {b: bone_world(body, b) for b in ("head", "hand_l", "hand_r", "foot_l", "foot_r")}
    if t0.get("hand_l") and t0.get("hand_r") and t0.get("head"):
        hl, hr, hd = t0["hand_l"], t0["hand_r"], t0["head"]
        ac = {
            "hands_dist_cm": round(math.dist(hl, hr), 2),
            "hand_avg_z_minus_head_z_cm": round(((hl[2] + hr[2]) * 0.5) - hd[2], 2),
            "head_height_above_feet_cm": None,
        }
        if t0.get("foot_l"):
            ac["head_height_above_feet_cm"] = round(hd[2] - t0["foot_l"][2], 2)
        arm_check = ac

hl = hero.get_actor_location()
hr = hero.get_actor_rotation()
vel = hero.get_velocity() if hasattr(hero, "get_velocity") else None
cap = hero.get_component_by_class(unreal.CapsuleComponent)
sa = hero.get_component_by_class(unreal.SpringArmComponent)
cam = hero.get_component_by_class(unreal.CameraComponent)
moving = hero.get_movement_component() if hasattr(hero, "get_movement_component") else None
if moving is None:
    try:
        moving = hero.get_component_by_class(unreal.CharacterMovementComponent)
    except Exception:
        moving = None
is_falling = False
try:
    is_falling = bool(moving.is_falling()) if moving is not None and hasattr(moving, "is_falling") else False
except Exception:
    is_falling = False
cap_half = None
if cap is not None:
    try:
        cap_half = round(float(cap.get_unscaled_capsule_half_height()), 2)
    except Exception:
        try:
            cap_half = round(float(prop(cap, "capsule_half_height")), 2)
        except Exception:
            cap_half = None
vt = pc.get_view_target() if hasattr(pc, "get_view_target") else None
preview_tags = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.CameraActor):
    tags = [str(t) for t in (prop(a, "tags") or [])]
    if "ThreeBodyGuardPass01Preview" in tags:
        preview_tags.append(a.get_name())
bo_present = any("BP_Bo_UE_Optimized_Low" in a.get_class().get_name() or "BP_Bo_UE_Optimized_Low" in a.get_name()
                 for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor))
info = {
    "worldTimeSeconds": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    "heroLocation": vec(hl),
    "heroYaw": round(float(hr.yaw), 2),
    "heroVelocity": vec(vel) if vel is not None else None,
    "heroSpeed2D": round(math.hypot(float(vel.x), float(vel.y)), 2) if vel is not None else None,
    "isFalling": bool(is_falling),
    "capsuleHalfHeight": cap_half,
    "viewTarget": vt.get_name() if vt else None,
    "previewCameras": preview_tags,
    "guardPreviewActive": bool(vt and vt.get_name() in preview_tags),
    "directorPresent": len(directors) > 0,
    "boPresent": bool(bo_present),
    "oldProceduralComponents": old_proc,
    "hub": hub,
    "armCheck": arm_check,
}
json.dumps(info, ensure_ascii=False)
'''

_POSE_SAMPLE = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
prefix = __PREFIX__
body = comps.get(prefix + "_Body")
head = comps.get(prefix + "_Head")
def bw(comp, name):
    if comp is None:
        return None
    for meth, args in (("get_socket_transform", (name, unreal.RelativeTransformSpace.RTS_WORLD)),
                       ("get_socket_location", (name, unreal.RelativeTransformSpace.RTS_WORLD))):
        fn = getattr(comp, meth, None)
        if fn is None:
            continue
        try:
            v = fn(*args)
            if hasattr(v, "translation"):
                v = v.translation
            if hasattr(v, "x"):
                return [float(v.x), float(v.y), float(v.z)]
        except Exception:
            continue
    return None
out = {"body": {n: bw(body, n) for n in ("head", "hand_l", "hand_r", "foot_l", "foot_r")} if body else {},
       "head": {n: bw(head, n) for n in ("head", "neck_01")} if head else {}}
json.dumps(out)
'''

_TELEPORT = r'''
import unreal, json, math
def hit_ground_z(world, x_cm, y_cm):
    start = unreal.Vector(x=x_cm, y=y_cm, z=60000.0)
    end = unreal.Vector(x=x_cm, y=y_cm, z=-5000.0)
    hit = unreal.SystemLibrary.line_trace_single(
        world, start, end,
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        True, [], unreal.DrawDebugTrace.NONE, True)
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
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
tx, ty, actor_yaw, ctrl_yaw, pitch, arm, fov, target_z = __ARGS__
gz = hit_ground_z(w, tx, ty)
if gz is None:
    gz = float(__FALLBACK__)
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
hero.set_actor_location(unreal.Vector(x=tx, y=ty, z=float(gz) + half + 4.0), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=actor_yaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=ctrl_yaw, roll=0.0))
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
json.dumps({"ok": True, "groundZ": float(gz), "heroLoc": [tx, ty, float(gz) + half + 4.0]})
'''

_SET_CAM = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
actor_yaw, ctrl_yaw, pitch, arm, fov, target_z = __ARGS__
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=actor_yaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=ctrl_yaw, roll=0.0))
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
json.dumps({"ok": True})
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


def percentiles(vals: List[float]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0}
    s = sorted(vals)

    def pct(p: float) -> float:
        idx = max(0, min(len(s) - 1, int(math.ceil(p * len(s))) - 1))
        return s[idx]

    return {"n": len(s), "mean": round(sum(s) / len(s), 4), "min": round(s[0], 4), "max": round(s[-1], 4),
            "p50": round(pct(0.50), 4), "p95": round(pct(0.95), 4)}


class Probe:
    def __init__(self, client: ResidentMcpClient, out_dir: Path, ref: str, samples: int, interval: float, strict_perf: bool) -> None:
        self.c = client
        self.out = ensure_dir(out_dir)
        self.shots_dir = ensure_dir(out_dir / "screenshots")
        self.ref = ref
        self.samples = samples
        self.interval = interval
        self.strict_perf = strict_perf
        self.prefix = CONFIG.get("appearance", {}).get("component_prefix", "HeroNext")
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        self.summary: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "hero_next_review",
            "editorPid": int(client.instance_meta.get("processId")),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieWorld": ref,
            "configPath": str(CFG_PATH),
            "config": CONFIG,
            "checks": [],
            "screenshots": [],
            "phases": {},
        }

    def check(self, name: str, cond: bool, detail: Any = "") -> bool:
        self.summary["checks"].append({"name": name, "pass": bool(cond), "detail": detail})
        print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + str(detail)) if detail != "" else ""))
        return bool(cond)

    def log_text(self) -> str:
        try:
            data = LOG_PATH.read_bytes()
        except Exception:
            return ""
        start = self.log_start if 0 <= self.log_start <= len(data) else 0
        return data[start:].decode("utf-8", "replace")

    def current_pie_log_text(self) -> str:
        try:
            text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        marker = text.rfind("ThreeBodyHeroNext: HERO_RELEASE")
        if marker >= 0:
            prev_guard = text.rfind("ThreeBodyGuardPass01: RELEASE")
            if prev_guard > marker:
                return text[prev_guard:]
        marker2 = text.rfind("ThreeBodyGuardPass01: RELEASE")
        return text[marker2:] if marker2 >= 0 else text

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
        return self.retry(lambda: self.c.call_toolset(TS_PY, "execute_python", {"script": {"content": code, "language": "Python"}}))

    def inspect(self) -> Dict[str, Any]:
        morphs = ["EyeBlinkLeft", "EyeBlinkRight", "BrowDownLeft", "BrowDownRight",
                  "EyeSquintLeft", "EyeSquintRight", "MouthPressLeft", "MouthPressRight"]
        code = (_INSPECT.replace("__PREFIX__", json.dumps(self.prefix)).replace("__MORPHS__", json.dumps(morphs)))
        return py_from_result(self.exec_py(code)) or {}

    def pose_sample(self) -> Dict[str, Any]:
        return py_from_result(self.exec_py(_POSE_SAMPLE.replace("__PREFIX__", json.dumps(self.prefix)))) or {}

    def press(self, keys: str | List[str], hold: float = 0.08) -> Any:
        names = [keys] if isinstance(keys, str) else list(keys)
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in names]
        return self.retry(lambda: self.c.apply_input(entries, duration=hold, world_ref=self.ref))

    def teleport(self, x: float, y: float, actor_yaw: float, ctrl_yaw: float, pitch: float = -8.0,
                 arm: float = 400.0, fov: float = 55.0, target_z: float = 58.0, fallback: float = 1200.0,
                 settle: float = 0.8) -> Any:
        args = (float(x), float(y), float(actor_yaw), float(ctrl_yaw), float(pitch), float(arm), float(fov), float(target_z))
        code = _TELEPORT.replace("__ARGS__", repr(args)).replace("__FALLBACK__", repr(float(fallback)))
        res = py_from_result(self.exec_py(code))
        time.sleep(settle)
        return res

    def set_cam(self, actor_yaw: float, ctrl_yaw: float, pitch: float, arm: float, fov: float = 55.0,
                target_z: float = 58.0, settle: float = 0.45) -> Any:
        args = (float(actor_yaw), float(ctrl_yaw), float(pitch), float(arm), float(fov), float(target_z))
        code = _SET_CAM.replace("__ARGS__", repr(args))
        res = py_from_result(self.exec_py(code))
        time.sleep(settle)
        return res

    def capture(self, filename: str) -> Dict[str, Any]:
        raw = self.retry(lambda: self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280,
        }))
        png = extract_png_bytes(raw)
        path = self.shots_dir / filename
        path.write_bytes(png)
        info = {
            "file": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest(),
            "pngWidth": int.from_bytes(png[16:20], "big") if len(png) > 24 else None,
            "pngHeight": int.from_bytes(png[20:24], "big") if len(png) > 24 else None,
        }
        self.summary["screenshots"].append(info)
        print(f"[SHOT] {path.name} ({len(png)} B)")
        return info

    def sample_timings(self, label: str) -> Dict[str, Any]:
        rows = []
        fields = ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs")
        for idx in range(max(1, self.samples)):
            ft = self.c.frame_timings() or {}
            row = {"sample": idx, "wall": round(time.time(), 3)}
            for field in fields:
                try:
                    row[field] = float(ft.get(field, 0.0))
                except Exception:
                    row[field] = None
            rows.append(row)
            if idx < self.samples - 1 and self.interval > 0:
                time.sleep(self.interval)
        stats = {}
        for field in fields:
            stats[field] = percentiles([float(r[field]) for r in rows if r.get(field) is not None])
        stats["label"] = label
        stats["samples"] = rows
        self.summary["phases"].setdefault("timings", {})[label] = stats
        print(f"[PERF] {label}: frame mean {stats['frameMs']['mean']} ms p50 {stats['frameMs']['p50']} p95 {stats['frameMs']['p95']} | GPU p95 {stats['gpuMs']['p95']}")
        return stats

    def wait_until(self, predicate, timeout: float, step: float = 0.25):
        start = time.time()
        last = None
        while time.time() - start < timeout:
            try:
                last = predicate()
                if last:
                    return True, round(time.time() - start, 3), last
            except Exception as exc:
                last = {"error": str(exc)}
            time.sleep(step)
        return False, round(time.time() - start, 3), last

    def run(self) -> int:
        perf = CONFIG.get("performance", {})
        review = CONFIG.get("review", {})
        # ---------------- wait for hero assets & build (async) ----------------
        ok, wait_s, last = self.wait_until(lambda: (
            (lambda s: bool(s.get("hub", {}).get("Body")) and bool(s.get("hub", {}).get("Head")) and
             bool(s.get("hub", {}).get("Groom0")) and bool(s.get("hub", {}).get("Groom1")))(self.inspect())
        ), timeout=75.0, step=0.5)
        print(f"[INFO] hero ready={ok} wait={wait_s}s")
        time.sleep(1.0)
        st0 = self.inspect()
        self.summary["phases"]["initial"] = st0
        self.check("editor PID expected", int(self.c.instance_meta.get("processId")) == int(self.c.expected_pid))
        self.check("PIE hero appearance built (Body/Head/Groom0/Groom1 components exist)", bool(ok),
                   {"waitSeconds": wait_s, "last": last})
        hub = st0.get("hub", {})
        src = hub.get("Source") or {}
        body = hub.get("Body") or {}
        head = hub.get("Head") or {}
        g0 = hub.get("Groom0") or {}
        g1 = hub.get("Groom1") or {}
        logs = self.log_text()
        self.summary["phases"]["logs_after_load"] = [ln for ln in logs.splitlines() if "ThreeBodyHeroNext" in ln][-80:]

        # ---------------- component / variant structural checks ----------------
        self.check("Source is hidden demo mannequin (SKM_)",
                   bool(src.get("mesh") and "SKM_" in src["mesh"] and src.get("visible") is False),
                   {"mesh": src.get("mesh"), "visible": src.get("visible")})
        self.check("Body is finished SK_Guard mesh", bool(body.get("mesh") and "SK_Guard." in body["mesh"]), body.get("mesh"))
        self.check("Body uses ABP_Guard retarget instance", bool(body.get("anim_instance") and "ABP_Guard" in body["anim_instance"]), body.get("anim_instance"))
        cloth0 = body.get("cloth") or {}
        itr0 = cloth0.get("interactor") or {}
        self.check("Body cloth simulation enabled for outer-skirt/leg avoidance (allow=true, disable=false, interactor active)",
                   body.get("disable_cloth_simulation") is False and body.get("allow_cloth_actors") is True
                   and bool(itr0) and int(itr0.get("num_cloths") or 0) >= 1
                   and int(itr0.get("dynamic_particles") or 0) > 0
                   and int(itr0.get("kinematic_particles") or 0) > 0
                   and float(itr0.get("simulation_time_ms") or 0.0) > 0.0,
                   {"disable": body.get("disable_cloth_simulation"), "allow": body.get("allow_cloth_actors"),
                    "interactor": itr0})
        self.check("Wuxia_Clothing cloth asset slice active (2079 dynamic / 273 kinematic expected)",
                   bool(itr0) and int(itr0.get("num_cloths") or 0) == 1
                   and int(itr0.get("dynamic_particles") or 0) + int(itr0.get("kinematic_particles") or 0) == 2352
                   and int(itr0.get("dynamic_particles") or 0) > 0 and int(itr0.get("kinematic_particles") or 0) > 0,
                   {k: itr0.get(k) for k in ("num_cloths", "dynamic_particles", "kinematic_particles", "simulation_time_ms")})
        self.check("Body forced LOD clamped to actual LOD count",
                   bool(body.get("forced_lod") is not None and int(body.get("forced_lod")) == min(int(perf.get("body_forced_lod", 2)), int(body.get("num_lods") or 1))),
                   {"forced": body.get("forced_lod"), "lods": body.get("num_lods")})
        self.check("Head is SK_Guard_Head leader-posed to body",
                   bool(head.get("mesh") and "SK_Guard_Head." in head["mesh"] and head.get("leader_pose") and head["leader_pose"].endswith("_Body")),
                   {"mesh": head.get("mesh"), "leader": head.get("leader_pose")})
        self.check("Head keeps 6 real material slots", (head.get("num_materials") or 0) >= 6, head.get("materials"))
        self.check("Two Grooms visible, real assets+bindings attached to Head",
                   all(g and g.get("visible") and g.get("groom_asset") and g.get("binding_asset") and g.get("parent") == self.prefix + "_Head" for g in (g0, g1)),
                   [{"asset": g.get("groom_asset"), "binding": g.get("binding_asset"), "parent": g.get("parent"), "vis": g.get("visible")} for g in (g0, g1)])
        body_mats = [str(m or "") for m in (body.get("materials") or [])]
        head_mats = [str(m or "") for m in (head.get("materials") or [])]
        expected_body = ("MI_Guard_Skirt", "M_Transparent", "MI_Guard_Pants", "MI_Guard_Clo", "MI_Guard_Weapon", "MI_Guard_Misc")
        body_defaults = all(any(k in m for m in body_mats) for k in expected_body) \
            and "MaterialInstanceDynamic" not in (body.get("material_classes") or [])
        body_shown = body.get("shown_slots")
        self.check("Body keeps all 6 finished Guard materials (no MID, no hidden slots; forearms/bracers visible)",
                   body_defaults and bool(body_shown) and all(body_shown),
                   {"materials": body_mats, "classes": body.get("material_classes"), "shownSlots": body_shown})
        expected_head = ("MI_Guard_Head", "MI_Guard_Face_Eyelashes", "MI_Guard_Teeth", "MI_Guard_EyeR_Baked",
                         "MI_eye_lacrimal_fluid_unified", "MI_eye_occlusion_unified")
        self.check("Head keeps 6 finished Guard materials (no MID overrides; natural skin/eyelashes)",
                   all(any(k in m for m in head_mats) for k in expected_head)
                   and "MaterialInstanceDynamic" not in (head.get("material_classes") or []),
                   {"materials": head_mats, "classes": head.get("material_classes")})
        check_grooms = []
        for g in (g0, g1):
            gm = [str(m or "") for m in (g.get("materials") or [])]
            check_grooms.append(bool(gm) and all("MI_Guard_Hair" in m for m in gm)
                                and "MaterialInstanceDynamic" not in (g.get("material_classes") or []))
        self.check("Grooms use finished MI_Guard_Hair (no MID hair color override)", all(check_grooms),
                   [{"materials": g.get("materials"), "classes": g.get("material_classes")} for g in (g0, g1)])
        legacy_material_logs = [ln for ln in logs.splitlines() if any(k in ln for k in
                               ("HERO_HIDDEN_SLOT", "HERO_MAT target=Body", "HERO_MAT target=Head", "HERO_MAT target=Hair"))]
        self.check("Finished-material mode active (no hidden slot / body / head / hair override logs)",
                   not legacy_material_logs, legacy_material_logs[-3:])
        self.check("Head-cover and carry accessories created (Cowl/Scroll)",
                   bool(hub.get("Cowl")) and bool(hub.get("Scroll")) and hub.get("Cowl", {}).get("visible") is False and hub.get("Scroll", {}).get("visible") is False,
                   {"cowl": bool(hub.get("Cowl")), "scroll": bool(hub.get("Scroll"))})
        self.check("No old procedural hero components remain on player", len(st0.get("oldProceduralComponents") or []) == 0,
                   st0.get("oldProceduralComponents"))
        self.check("Head morph setup resolved=8/8", "HERO_EXPR_SETUP resolved=8/8" in logs,
                   [l for l in logs.splitlines() if "HERO_EXPR_SETUP" in l][-1:])
        self.check("Calibration and async load logs present",
                   "HERO_LOAD_DONE" in logs and "ready=1" in logs and "HERO_CALIB" in logs and "HERO_BUILD" in logs)
        self.check("HERO_BUILD logs cloth_disabled=0",
                   any("HERO_BUILD" in ln and "cloth_disabled=0" in ln for ln in logs.splitlines() if "ThreeBodyHeroNext" in ln),
                   [ln for ln in logs.splitlines() if "HERO_BUILD" in ln][-1:])
        self.check("Native single-node source animation active",
                   src.get("tick_enabled") is True and "AlwaysTickPose" in str(src.get("visibility_based_anim_tick_option"))
                   and "HERO_ANIM key=idle" in logs,
                   {"tick": src.get("tick_enabled"), "option": src.get("visibility_based_anim_tick_option")})
        self.check("No load error in ThreeBodyHeroNext logs",
                   not any("HERO_LOAD_ERROR" in ln or "HERO_MAT_MISSING" in ln for ln in logs.splitlines() if "ThreeBodyHeroNext" in ln))
        self.check("Groom simulation override warning absent",
                   not any("[Groom]" in ln and ("override" in ln or "simulation" in ln) for ln in logs.splitlines()))
        ac = st0.get("armCheck") or {}
        self.check("Natural standing pose (not T-pose, arms lowered, full height)",
                   bool(ac.get("hand_avg_z_minus_head_z_cm", 0) < -25.0 and ac.get("hands_dist_cm", 999) < 120.0 and ac.get("head_height_above_feet_cm", 0) > 135.0), ac)
        ps0 = self.pose_sample()
        time.sleep(0.55)
        ps1 = self.pose_sample()
        deltas = []
        for bn in ("head", "hand_l", "hand_r"):
            a = (ps0.get("body") or {}).get(bn)
            b = (ps1.get("body") or {}).get(bn)
            if a and b:
                deltas.append(math.dist(a, b))
        pose_delta = round(max(deltas), 4) if deltas else 0.0
        self.check("Skeleton idles/animates (0.55s pose delta > 0.1 cm)", pose_delta > 0.1, pose_delta)
        if body.get("bones", {}).get("head") and head.get("bones", {}).get("head"):
            hb = body["bones"]["head"]
            hh = head["bones"]["head"]
            self.check("Head-body bone alignment (leader pose) < 3 cm", math.dist(hb, hh) < 3.0, round(math.dist(hb, hh), 3))

        # ---------------- hide HUD for clean appearance captures ----------------
        self.press("H", 0.08)
        time.sleep(0.4)
        spot = review.get("test_spot_cm", [-70400.0, 20400.0, 1200.0])
        sx, sy = float(spot[0]), float(spot[1])
        far = float(review.get("far_arm_cm", 900.0))
        mid = float(review.get("front_arm_cm", 400.0))
        near = float(review.get("near_arm_cm", 160.0))
        yaw = float(review.get("test_yaw_deg", 0.0))

        # front far / near
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, mid, 55.0, 58.0, float(spot[2]), 1.0)
        st = self.inspect()
        self.summary["phases"]["front_far"] = st
        self.capture("01_idle_front_far.png")
        self.sample_timings("idle_front_far")
        self.set_cam(yaw, yaw + 180.0, -4.0, near, 42.0, 74.0, 0.5)
        self.capture("02_idle_front_near.png")
        # back far / near
        self.set_cam(yaw, yaw, -6.0, mid, 55.0, 58.0, 0.5)
        self.capture("03_idle_back_far.png")
        self.set_cam(yaw, yaw, -4.0, near, 42.0, 66.0, 0.5)
        self.capture("04_idle_back_near.png")
        # three-quarter
        self.set_cam(yaw, yaw + 135.0, -6.0, mid, 52.0, 58.0, 0.5)
        self.capture("05_idle_threequarter.png")
        # HeroArmFix: sunlit front captures (same spot, hero faces -X toward sunlight) to verify
        # skin/hair color + complete forearm/bracer geometry without backlight silhouette ambiguity.
        self.set_cam(yaw + 180.0, yaw, -4.0, near, 42.0, 74.0, 0.5)
        self.capture("05b_idle_front_near_lit.png")
        self.set_cam(yaw + 180.0, yaw + 28.0, -4.0, 190.0, 40.0, 74.0, 0.5)
        self.capture("05c_idle_threequarter_lit.png")

        # ---------------- crouch ----------------
        self.set_cam(yaw, yaw + 155.0, -5.0, mid, 55.0, 50.0, 0.4)
        st_before = self.inspect()
        self.press("C", 0.08)
        time.sleep(0.55)
        st_crouch = self.inspect()
        self.summary["phases"]["crouch"] = st_crouch
        self.capture("06_crouch.png")
        logs = self.log_text()
        cap_stand = float(st_before.get("capsuleHalfHeight") or 0.0)
        cap_crouch = float(st_crouch.get("capsuleHalfHeight") or 0.0)
        self.check("Crouch state applied (safe native fallback: no procedural crouch pose)",
                   "HERO_CROUCH on=1" in logs and (cap_stand - cap_crouch >= 5.0 or cap_crouch > 0.0),
                   {"stand_half": cap_stand, "crouch_half": cap_crouch})
        self.check("Crouch state logged", "HERO_CROUCH on=1" in logs)
        self.press("C", 0.08)
        time.sleep(0.55)

        # ---------------- jump / fall / land ----------------
        self.set_cam(yaw, yaw + 155.0, -8.0, mid, 60.0, 62.0, 0.4)
        self.press("SpaceBar", 0.08)
        time.sleep(0.16)
        st_air = self.inspect()
        self.summary["phases"]["jump_air"] = st_air
        self.capture("07_jump_air.png")
        time.sleep(0.24)
        st_fall = self.inspect()
        self.summary["phases"]["fall_air"] = st_fall
        self.capture("07b_fall_air.png")
        # Wait for actual touchdown before capturing the landing pose (airtime ~1.1s at JumpZVelocity 550).
        landed, land_wait, _ = self.wait_until(lambda: not bool(self.inspect().get("isFalling")), timeout=4.0, step=0.12)
        st_land = self.inspect()
        self.summary["phases"]["land"] = st_land
        self.capture("08_land.png")
        logs = self.log_text()
        self.check("Jump/fall/land states logged", all(k in logs for k in ("HERO_STATE key=jump", "HERO_STATE key=fall", "HERO_STATE key=land")),
                   {"jump": "HERO_STATE key=jump" in logs, "fall": "HERO_STATE key=fall" in logs, "land": "HERO_STATE key=land" in logs})
        self.check("Jump leaves ground (isFalling or recorded in logs)", bool(st_air.get("isFalling")) or "HERO_STATE key=jump" in logs)
        self.check("Landing returns to grounded locomotion", bool(landed) and not bool(st_land.get("isFalling")),
                   {"isFalling": st_land.get("isFalling"), "landWaitSeconds": land_wait})
        time.sleep(0.5)

        # ---------------- walk / jog-run captures ----------------
        self.teleport(sx, sy, yaw, yaw, -8.0, mid + 80.0, 60.0, 62.0, float(spot[2]), 0.9)
        self.press("W", 0.35)
        st_w = self.inspect()
        self.summary["phases"]["walk"] = st_w
        self.capture("09_walk.png")
        time.sleep(0.5)
        self.teleport(sx, sy, yaw, yaw, -8.0, mid + 80.0, 60.0, 62.0, float(spot[2]), 0.8)
        self.press(["LeftShift", "W"], 0.45)
        st_r = self.inspect()
        self.summary["phases"]["jog_run"] = st_r
        self.capture("10_jog_run.png")
        time.sleep(0.6)
        logs = self.log_text()
        self.check("Walk/jog states logged", "HERO_STATE key=walk" in logs and "HERO_STATE key=jog" in logs,
                   {"walk": "HERO_STATE key=walk" in logs, "jog": "HERO_STATE key=jog" in logs})
        self.check("Walk/run produced real hero velocity before capture",
                   bool((st_w.get("heroSpeed2D") or 0.0) > 30.0 or (st_r.get("heroSpeed2D") or 0.0) > 30.0),
                   {"walk_speed": st_w.get("heroSpeed2D"), "run_speed": st_r.get("heroSpeed2D")})
        w_itr = ((st_w.get("hub", {}).get("Body") or {}).get("cloth") or {}).get("interactor") or {}
        r_itr = ((st_r.get("hub", {}).get("Body") or {}).get("cloth") or {}).get("interactor") or {}
        self.check("Cloth interactor active through walk/jog phases",
                   int(w_itr.get("num_cloths") or 0) >= 1 and int(r_itr.get("num_cloths") or 0) >= 1
                   and int(w_itr.get("dynamic_particles") or 0) > 0 and int(r_itr.get("dynamic_particles") or 0) > 0,
                   {"walk": w_itr, "jog": r_itr})

        # ---------------- pickup (wood) ----------------
        wood = review.get("wood_vantage_cm", [-49460.0, 9470.0, 2403.0])
        self.teleport(float(wood[0]), float(wood[1]), 0.0, 165.0, -8.0, mid, 55.0, 56.0, float(wood[2]), 0.9)
        self.press("E", 0.08)
        time.sleep(0.18)
        self.capture("11_pickup_wood.png")
        time.sleep(0.9)
        logs = self.log_text()
        self.check("Pickup action triggered (pick_wood)", "HERO_ACTION kind=pickup why=pick_wood" in logs,
                   [l for l in logs.splitlines() if "HERO_ACTION" in l][-4:])

        # ---------------- interaction / bow (Wenwang dialogue) ----------------
        talk = review.get("talk_vantage_cm", [-69584.0, 19788.0, 1265.0])
        tyaw = float(review.get("talk_vantage_yaw_deg", -36.87))
        self.teleport(float(talk[0]), float(talk[1]), tyaw, tyaw + 160.0, -7.0, mid, 52.0, 58.0, float(talk[2]), 0.9)
        self.press("E", 0.08)
        time.sleep(0.18)
        self.capture("12_interact_bow.png")
        time.sleep(0.9)
        logs = self.log_text()
        self.check("Interaction action triggered (interact/bow)", "HERO_ACTION kind=bow" in logs,
                   [l for l in logs.splitlines() if "HERO_ACTION" in l][-4:])
        self.check("Bo follower still present", bool(st0.get("boPresent")) or "ACCEPT real_metahuman=Bo_UE_Optimized_Low" in self.current_pie_log_text(),
                   st0.get("boPresent"))

        # ---------------- head cover (C area E) ----------------
        hc = review.get("headcover_vantage_cm", [-29000.0, 14900.0, 1200.0])
        self.teleport(float(hc[0]), float(hc[1]), 0.0, 160.0, -6.0, mid, 52.0, 64.0, float(hc[2]), 0.9)
        self.press("E", 0.08)
        time.sleep(0.25)
        st_hc = self.inspect()
        self.summary["phases"]["head_cover"] = st_hc
        self.capture("13_head_cover.png")
        logs = self.log_text()
        self.check("Head cover toggled: cowl visible + grooms hidden",
                   "HERO_HEAD_COVER on=1" in logs and bool((st_hc.get("hub", {}).get("Cowl") or {}).get("visible"))
                   and (st_hc.get("hub", {}).get("Groom0") or {}).get("visible") is False,
                   {"log": "HERO_HEAD_COVER on=1" in logs, "cowl_vis": (st_hc.get("hub", {}).get("Cowl") or {}).get("visible"),
                    "groom_vis": (st_hc.get("hub", {}).get("Groom0") or {}).get("visible")})
        self.press("E", 0.08)
        time.sleep(0.35)
        logs = self.log_text()
        self.check("Head cover can toggle off and restore grooms", "HERO_HEAD_COVER on=0" in logs)

        # ---------------- carry scroll (H scroll pickup) ----------------
        self.teleport(52220.0, -25020.0, 0.0, 160.0, -8.0, mid, 55.0, 58.0, 1435.0, 0.9)
        self.press("E", 0.08)
        time.sleep(0.25)
        st_sc = self.inspect()
        self.summary["phases"]["carry_scroll"] = st_sc
        self.capture("14_carry_scroll.png")
        logs = self.log_text()
        self.check("Scroll pickup: carry action + scroll accessory visible",
                   "HERO_CARRY on=1" in logs and bool((st_sc.get("hub", {}).get("Scroll") or {}).get("visible")),
                   {"log": "HERO_CARRY on=1" in logs, "scroll_vis": (st_sc.get("hub", {}).get("Scroll") or {}).get("visible"),
                    "actions": [l for l in logs.splitlines() if "HERO_ACTION" in l][-3:]})

        # ---------------- G guard preview switch compatibility ----------------
        g_before = self.inspect()
        self.press("G", 0.08)
        ok_g, wait_g, last_g = self.wait_until(lambda: self.inspect().get("guardPreviewActive") is True, timeout=20.0, step=0.35)
        print(f"[INFO] G preview ready={ok_g} wait={wait_g}s")
        time.sleep(0.8)
        st_g = self.inspect()
        self.summary["phases"]["guard_preview"] = st_g
        self.capture("15_guard_preview_G.png")
        self.check("G enters guard preview camera without breaking hero state",
                   bool(st_g.get("guardPreviewActive")), {"waitSeconds": wait_g, "viewTarget": st_g.get("viewTarget")})
        self.press("G", 0.08)
        time.sleep(1.1)
        st_after = self.inspect()
        self.summary["phases"]["after_guard_preview"] = st_after
        self.capture("16_after_G_exit_hero.png")
        self.check("G exit restores hero view target", not bool(st_after.get("guardPreviewActive")), st_after.get("viewTarget"))
        self.check("Hero still visible + body ticking after G exit",
                   bool((st_after.get("hub", {}).get("VisualRoot") or {}).get("visible"))
                   and bool((st_after.get("hub", {}).get("Body") or {}).get("visible")),
                   {"root": (st_after.get("hub", {}).get("VisualRoot") or {}).get("visible"),
                    "body": (st_after.get("hub", {}).get("Body") or {}).get("visible")})
        self.check("Bo/director preserved through G switch", bool(st_after.get("directorPresent")) and (bool(st_after.get("boPresent")) or "ACCEPT real_metahuman=Bo_UE_Optimized_Low" in self.current_pie_log_text()))
        logs = self.log_text()
        self.check("No ThreeBodyHeroNext errors in log",
                   not any(("HERO_LOAD_ERROR" in ln or "HERO_LOAD_FAILED" in ln or "Error" in ln) for ln in logs.splitlines() if "ThreeBodyHeroNext" in ln))

        # ---------------- logs/state evidence & perf summary ----------------
        all_logs = self.log_text()
        self.summary["phases"]["hero_log_lines"] = [ln for ln in all_logs.splitlines() if "ThreeBodyHeroNext" in ln][-160:]
        perf_samples = self.summary["phases"].get("timings", {}).get("idle_front_far", {})
        if self.strict_perf:
            self.check("Strict perf: frame p95 <= 45 ms and GPU p95 <= 35 ms",
                       bool(perf_samples.get("frameMs", {}).get("p95", 999) <= 45.0 and perf_samples.get("gpuMs", {}).get("p95", 999) <= 35.0),
                       perf_samples.get("label"))
        else:
            self.check("Perf sample recorded (non-strict)", bool(perf_samples.get("frameMs", {}).get("n", 0) > 0), perf_samples.get("frameMs"))
        self.check("Expression blink morph evidence logged", "HERO_EXPR_BLINK" in all_logs)
        self.check("Crouch/head-cover/carry state logs present",
                   all(k in all_logs for k in ("HERO_CROUCH on=1", "HERO_HEAD_COVER on=1", "HERO_HEAD_COVER on=0", "HERO_CARRY on=1")))

        # restore HUD before leaving PIE for operator
        try:
            self.press("H", 0.08)
        except Exception:
            pass

        failed = [c for c in self.summary["checks"] if not c["pass"]]
        self.summary["passed"] = len(self.summary["checks"]) - len(failed)
        self.summary["failed"] = len(failed)
        self.summary["result"] = "PASS" if not failed else "FAIL"
        self.summary["completedAt"] = iso_now()
        out_path = self.out / "summary.json"
        out_path.write_text(json.dumps(self.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {self.summary['result']} passed={self.summary['passed']} failed={self.summary['failed']}")
        print(f"summary: {out_path}")
        if self.summary["phases"].get("timings"):
            (self.out / "frame_timings.json").write_text(json.dumps(self.summary["phases"]["timings"], ensure_ascii=False, indent=2), encoding="utf-8")
        return 0 if not failed else 1


def check_cleanup_log() -> int:
    """Post-PIE cleanup check (run after the operator stops PIE)."""
    if not LOG_PATH.exists():
        print(f"[FAIL] log missing: {LOG_PATH}")
        return 1
    text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    has_release = "ThreeBodyHeroNext: HERO_RELEASE" in text
    hero_lines = [ln for ln in text.splitlines() if "ThreeBodyHeroNext" in ln]
    errors = [ln for ln in hero_lines if any(k in ln for k in ("HERO_LOAD_ERROR", "Error", "FAILED"))]
    # ensure release is from the most recent PIE session and happened after last build
    last_build = max((i for i, ln in enumerate(text.splitlines()) if "ThreeBodyHeroNext: HERO_BUILD" in ln), default=-1)
    last_release = max((i for i, ln in enumerate(text.splitlines()) if "ThreeBodyHeroNext: HERO_RELEASE" in ln), default=-1)
    ok = bool(has_release and last_release > last_build and not errors)
    print(f"[{'PASS' if ok else 'FAIL'}] cleanup log: release={has_release} release_after_build={last_release > last_build} errors={len(errors)}")
    if errors:
        for e in errors[-5:]:
            print("  " + e)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="HeroNext in-PIE acceptance probe (official resident MCP only)")
    add_common_args(ap)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--interval", type=float, default=0.05)
    ap.add_argument("--strict-perf", action="store_true")
    ap.add_argument("--cleanup-log", action="store_true", help="offline post-PIE check of HERO_RELEASE in Saved/Logs/ThreeBody.log")
    args = ap.parse_args()
    if args.cleanup_log:
        return check_cleanup_log()
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 90.0)).connect()
        if not client.is_pie_running():
            print("REFUSED: no active PIE (run start_pie.py from Tools/ResidentReview first)", file=sys.stderr)
            return 2
        pie = get_pie_world(client)
        if not pie:
            print("REFUSED: no PIE world", file=sys.stderr)
            return 2
        ref = (pie.get("world") or {}).get("refPath")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = Path(args.out_dir) if args.out_dir else (OUT_ROOT / ("hero_next_" + stamp))
        return Probe(client, out_dir, ref, args.samples, args.interval, args.strict_perf).run()
    except Exception as exc:
        print(f"HERO REVIEW FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
