#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LocomotionQA: reusable baseline / post-change locomotion replay & capture tool.

Runs inside an ALREADY-RUNNING embedded Selected Viewport PIE of the single resident
UE 5.9 editor (official local MCP endpoint, PID verified against --expected-pid).

Hard boundaries (same as ThreeBody AGENTS.md / Tools/ResidentReview):
  * never starts/stops PIE, never launches a UE/game process/window, never kills/restarts anything;
  * never edits Source/Config/Assets/.uproject, never compiles/Live Coding, never touches user input devices;
  * all outputs are written under Saved/LocomotionQA/<run>/ (screenshots, pose CSV, perf CSV, sheets, clips);
  * drives real gameplay through official InputToolset.ApplyInput (W/S/A/D, LeftShift, SpaceBar, C, H,
    MouseScrollUp/Down) while sampling rendered bones via PythonScriptingTools.execute_python and capturing
    real PIE frames via SceneCaptureToolset.CaptureGameViewport;
  * frame-time measurement is done in separate passes WITHOUT screenshots/pose snapshots;
  * every runtime state change (HUD, camera wheel zoom, TargetOffset, t.MaxFPS, crouch) is restored in finally.

Usage:
  python Tools/LocomotionQA/locomotion_qa.py --expected-pid 11876 --tag baseline
  python Tools/LocomotionQA/locomotion_qa.py --expected-pid 11876 --analyze-only Saved/LocomotionQA/<run>
  python Tools/LocomotionQA/locomotion_qa.py --compare Saved/LocomotionQA/<baseline> Saved/LocomotionQA/<candidate>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCRIPT = Path(__file__).resolve()
PROJECT_ROOT = next((p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists()), SCRIPT.parents[2])
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))

import qa_common as qc  # noqa: E402
from resident_mcp import (  # noqa: E402
    LOG_PATH, ResidentMcpClient, ResidentMcpError, extract_png_bytes, get_pie_world,
)

TS_PY = qc.TS_PY
TS_CAPTURE = qc.TS_CAPTURE


# ============================================================================
# Embedded editor-Python snippets (official PythonScriptingTools.execute_python)
# Each snippet ends with json.dumps(...) as its last expression (returnValue).
# ============================================================================

_APPEARANCE_AUDIT = r'''
import unreal, json, math, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or hero is None:
    raise RuntimeError("no PIE controller/character")
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
def vec(v):
    try:
        if hasattr(v, "translation"):
            v = v.translation
        return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
    except Exception:
        return None
def rot(r):
    try:
        return [round(float(r.pitch), 2), round(float(r.yaw), 2), round(float(r.roll), 2)]
    except Exception:
        return None
def prop(o, n, d=None):
    try:
        v = o.get_editor_property(n)
        if isinstance(v, (bool, int, float, str)) or v is None:
            return v
        return str(v)
    except Exception:
        return d
def path_of(o):
    try:
        return o.get_path_name() if o is not None else None
    except Exception:
        return None
def comp_info(c):
    if c is None:
        return None
    out = {"name": c.get_name(), "class": c.get_class().get_name(), "visible": bool(c.is_visible()) if hasattr(c, "is_visible") else None,
           "tick_enabled": bool(c.is_component_tick_enabled()) if hasattr(c, "is_component_tick_enabled") else None,
           "parent": c.get_attach_parent().get_name() if c.get_attach_parent() else None,
           "world_loc": vec(c.get_world_location())}
    if isinstance(c, unreal.SkeletalMeshComponent):
        try:
            mesh = c.get_editor_property("skeletal_mesh_asset")
        except Exception:
            mesh = None
        inst = c.get_anim_instance() if hasattr(c, "get_anim_instance") else None
        out.update({
            "mesh": path_of(mesh), "mesh_name": mesh.get_name() if mesh is not None else None,
            "anim_class": path_of(prop(c, "anim_class")), "anim_instance": path_of(inst),
            "num_lods": c.get_num_lods() if hasattr(c, "get_num_lods") else None,
            "num_materials": c.get_num_materials(),
            "materials": [path_of(c.get_material(i)) for i in range(c.get_num_materials())],
            "material_classes": [c.get_material(i).get_class().get_name() if c.get_material(i) else None for i in range(c.get_num_materials())],
        })
        try:
            out["shown_slots"] = [bool(c.is_material_section_shown(i, 0)) for i in range(c.get_num_materials())]
        except Exception as exc:
            out["shown_slots_err"] = str(exc)[:120]
        try:
            out["forced_lod"] = int(c.get_editor_property("forced_lod_model"))
        except Exception:
            try:
                out["forced_lod"] = int(c.get_forced_lod())
            except Exception as exc:
                out["forced_lod_err"] = str(exc)[:80]
        for nm in ("disable_cloth_simulation", "allow_cloth_actors", "cloth_blend_weight", "cloth_geometry_scale",
                   "cloth_max_distance_scale", "cloth_velocity_scale"):
            out[nm] = prop(c, nm)
        try:
            out["clothing_sim_suspended"] = bool(c.is_clothing_simulation_suspended())
        except Exception as exc:
            out["clothing_sim_suspended_err"] = str(exc)[:80]
        itr = None
        try:
            itr = c.get_clothing_simulation_interactor()
        except Exception:
            itr = None
        out["clothing_interactor"] = path_of(itr)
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
                        ii[key + "_err"] = str(exc)[:80]
            out["clothing_interactor_info"] = ii
        try:
            out["visibility_based_anim_tick_option"] = str(prop(c, "visibility_based_anim_tick_option"))
        except Exception:
            pass
    gcls = c.get_class().get_name()
    if "Groom" in gcls:
        try:
            ga = c.get_editor_property("groom_asset")
        except Exception:
            ga = None
        try:
            ba = c.get_editor_property("binding_asset")
        except Exception:
            ba = None
        out.update({"groom_asset": path_of(ga), "groom_asset_name": ga.get_name() if ga is not None else None,
                    "binding_asset": path_of(ba)})
        try:
            out["num_materials"] = c.get_num_materials()
            out["materials"] = [path_of(c.get_material(i)) for i in range(c.get_num_materials())]
        except Exception:
            pass
        try:
            out["sim_settings"] = str(prop(c, "simulation_settings"))
        except Exception:
            pass
    return out
body = comps.get("HeroNext_Body")
src = comps.get("HeroNext_Source")
head = comps.get("HeroNext_Head")
out = {
    "wall": round(time.time(), 3),
    "worldTimeSeconds": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    "heroName": hero.get_name(),
    "heroLoc": vec(hero.get_actor_location()),
    "heroRot": rot(hero.get_actor_rotation()),
    "controlRot": rot(pc.get_control_rotation()),
    "viewTarget": pc.get_view_target().get_name() if pc.get_view_target() else None,
    "components": {k: comp_info(comps.get("HeroNext_" + k)) for k in ("VisualRoot", "Source", "Body", "Head", "Groom0", "Groom1", "Cowl", "Scroll")},
    "allComponentNames": sorted(comps.keys()),
}
try:
    sa = hero.get_component_by_class(unreal.SpringArmComponent)
    cam = hero.get_component_by_class(unreal.CameraComponent)
    out["springArm"] = {
        "target_arm_length": round(float(prop(sa, "target_arm_length", -1.0)), 2),
        "socket_offset": vec(sa.get_editor_property("socket_offset")),
        "target_offset": vec(sa.get_editor_property("target_offset")),
        "do_collision_test": bool(prop(sa, "do_collision_test", False)),
        "enable_camera_lag": bool(prop(sa, "enable_camera_lag", False)),
        "use_pawn_control_rotation": bool(prop(sa, "use_pawn_control_rotation", False)),
        "camera_lag_speed": round(float(prop(sa, "camera_lag_speed", -1.0)), 2),
        "probe_size": round(float(prop(sa, "probe_size", -1.0)), 2),
        "target_zoom_cm_field": None,
    }
    out["heroCamera"] = {"field_of_view": round(float(prop(cam, "field_of_view", -1.0)), 2), "worldLoc": vec(cam.get_world_location()), "worldRot": rot(cam.get_world_rotation())}
except Exception as exc:
    out["camera_err"] = str(exc)[:200]
try:
    pcm = pc.get_editor_property("player_camera_manager")
    out["cameraManager"] = {"fov": round(float(pcm.get_fov_angle()), 2), "loc": vec(pcm.get_camera_location()), "rot": rot(pcm.get_camera_rotation())}
except Exception as exc:
    out["cameraManager_err"] = str(exc)[:200]
if body is not None:
    try:
        nb = body.get_num_bones()
        out["bodyBoneCount"] = int(nb)
        out["bodyBoneNames"] = [str(body.get_bone_name(i)) for i in range(nb)]
        out["skirtBones"] = [n for n in out["bodyBoneNames"] if n.startswith("skirt_") or n.startswith("front_")]
        out["skirtBoneCount"] = len(out["skirtBones"])
    except Exception as exc:
        out["bone_err"] = str(exc)[:200]
if src is not None:
    try:
        inst = src.get_anim_instance()
        if inst is not None:
            if hasattr(inst, "get_animation_asset"):
                a = inst.get_animation_asset()
                out["sourceAnimAsset"] = a.get_path_name() if a else None
                out["sourceAnimLength"] = round(float(inst.get_length()), 3)
            else:
                out["sourceAnimAsset"] = None
                out["sourceAnimClass"] = inst.get_class().get_name()
    except Exception as exc:
        out["sourceAnim_err"] = str(exc)[:160]
# Lighting snapshot
lights = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.DirectionalLight):
    try:
        lc = a.get_editor_property("light_component")
    except Exception:
        lc = None
    f = a.get_actor_forward_vector()
    lights.append({"name": a.get_name(), "class": a.get_class().get_name(),
                   "forward": [round(float(f.x), 4), round(float(f.y), 4), round(float(f.z), 4)],
                   "rotation": rot(a.get_actor_rotation()),
                   "intensity": round(float(prop(lc, "intensity", 0.0)), 4) if lc else None,
                   "color": vec(lc.get_light_color()) if lc and hasattr(lc, "get_light_color") else None,
                   "atmosphere_sun_light": bool(prop(lc, "atmosphere_sun_light", False)) if lc else None})
out["directionalLights"] = lights
skies = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.SkyLight):
    lc = None
    try:
        lc = a.get_editor_property("light_component")
    except Exception:
        pass
    skies.append({"name": a.get_name(), "intensity": round(float(prop(lc, "intensity", 0.0)), 4) if lc else None})
out["skyLights"] = skies
# Ground at QA center (world cm)
SL = unreal.SystemLibrary
def gz(x, y):
    try:
        hit = SL.line_trace_single(w, unreal.Vector(x=float(x), y=float(y), z=60000.0), unreal.Vector(x=float(x), y=float(y), z=-5000.0),
                                   unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            return None
        return round(float(hit.to_dict()["location"].z), 2)
    except Exception:
        return None
out["qaCenterGroundZ"] = gz(__QA_X__, __QA_Y__)
json.dumps(out, ensure_ascii=False)
'''

_SNAPSHOT_TEMPLATE = r'''
import unreal, json, time
BONES = __BONES__
SL = unreal.SystemLibrary
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
body = comps.get("HeroNext_Body")
src = comps.get("HeroNext_Source")
W = unreal.RelativeTransformSpace.RTS_WORLD
bones = {}
for n in BONES:
    try:
        v = body.get_socket_transform(n, W)
        t = v.translation
        bones[n] = [round(float(t.x), 2), round(float(t.y), 2), round(float(t.z), 2)]
    except Exception:
        bones[n] = None
loc = hero.get_actor_location(); rot = hero.get_actor_rotation(); vel = hero.get_velocity()
cap = hero.get_component_by_class(unreal.CapsuleComponent)
move = hero.get_component_by_class(unreal.CharacterMovementComponent)
try:
    caph = float(cap.get_unscaled_capsule_half_height())
except Exception:
    caph = None
fall = False
try:
    fall = bool(move.is_falling())
except Exception:
    pass
crouch = False
try:
    crouch = bool(hero.is_crouched)
except Exception:
    try:
        crouch = bool(hero.get_editor_property("is_crouched"))
    except Exception:
        pass
anim = None
try:
    inst = src.get_anim_instance() if src is not None else None
    if inst is not None:
        if hasattr(inst, "get_animation_asset"):
            a = inst.get_animation_asset()
            anim = a.get_name() if a else None
        else:
            anim = inst.get_class().get_name()
except Exception:
    anim = "ERR"
try:
    pcm = pc.get_editor_property("player_camera_manager")
    cl = pcm.get_camera_location(); cr = pcm.get_camera_rotation(); fov = float(pcm.get_fov_angle())
except Exception:
    cl = None; cr = None; fov = None
def gz(x, y):
    try:
        hit = SL.line_trace_single(w, unreal.Vector(x=float(x), y=float(y), z=60000.0), unreal.Vector(x=float(x), y=float(y), z=-5000.0),
                                   unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
        if hit is None:
            return None
        return round(float(hit.to_dict()["location"].z), 2)
    except Exception:
        return None
fl = bones.get("foot_l"); fr = bones.get("foot_r")
out = {"wall": round(time.time(), 3), "wt": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
 "x": round(float(loc.x), 2), "y": round(float(loc.y), 2), "z": round(float(loc.z), 2), "yaw": round(float(rot.yaw), 2),
 "vx": round(float(vel.x), 1), "vy": round(float(vel.y), 1), "vz": round(float(vel.z), 1),
 "fall": bool(fall), "crouch": bool(crouch), "caph": round(float(caph), 1) if caph is not None else None,
 "anim": anim,
 "cx": round(float(cl.x), 1) if cl is not None else None, "cy": round(float(cl.y), 1) if cl is not None else None,
 "cz": round(float(cl.z), 1) if cl is not None else None,
 "cam_yaw": round(float(cr.yaw), 1) if cr is not None else None, "cam_pitch": round(float(cr.pitch), 1) if cr is not None else None,
 "fov": round(float(fov), 1) if fov is not None else None,
 "gz": gz(loc.x, loc.y),
 "gzl": gz(fl[0], fl[1]) if fl is not None else None,
 "gzr": gz(fr[0], fr[1]) if fr is not None else None,
 "bones": bones}
json.dumps(out, separators=(",", ":"))
'''

_TELEPORT_TEMPLATE = r'''
import unreal, json, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or hero is None:
    raise RuntimeError("no PIE controller/character")
tx, ty, actor_yaw, ctrl_yaw, pitch, target_z = __ARGS__
hit = unreal.SystemLibrary.line_trace_single(w, unreal.Vector(x=float(tx), y=float(ty), z=60000.0), unreal.Vector(x=float(tx), y=float(ty), z=-5000.0),
                                             unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
if hit is None:
    raise RuntimeError("no ground trace at QA spot")
gz = float(hit.to_dict()["location"].z)
cap = hero.get_component_by_class(unreal.CapsuleComponent)
half = float(cap.get_unscaled_capsule_half_height())
move = hero.get_component_by_class(unreal.CharacterMovementComponent)
try:
    move.stop_movement_immediately()
except Exception:
    pass
hero.set_actor_location(unreal.Vector(x=float(tx), y=float(ty), z=gz + half + 4.0), False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=float(actor_yaw), roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=float(pitch), yaw=float(ctrl_yaw), roll=0.0))
sa = hero.get_component_by_class(unreal.SpringArmComponent)
if sa is not None:
    sa.set_editor_property("target_offset", unreal.Vector(x=0.0, y=0.0, z=float(target_z)))
json.dumps({"ok": True, "groundZ": round(gz, 2), "heroZ": round(gz + half + 4.0, 2),
            "actorYaw": round(float(hero.get_actor_rotation().yaw), 2),
            "ctrlYaw": round(float(pc.get_control_rotation().yaw), 2),
            "ctrlPitch": round(float(pc.get_control_rotation().pitch), 2),
            "arm": round(float(sa.get_editor_property("target_arm_length")), 2) if sa is not None else None,
            "targetOffsetZ": round(float(sa.get_editor_property("target_offset").z), 2) if sa is not None else None})
'''

_CAMERA_STATE = r'''
import unreal, json, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
sa = hero.get_component_by_class(unreal.SpringArmComponent)
cam = hero.get_component_by_class(unreal.CameraComponent)
pcm = pc.get_editor_property("player_camera_manager")
def vec(v):
    return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
json.dumps({"wall": round(time.time(), 3), "world_time": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
            "arm": round(float(sa.get_editor_property("target_arm_length")), 2),
            "socket_offset": vec(sa.get_editor_property("socket_offset")),
            "target_offset": vec(sa.get_editor_property("target_offset")),
            "do_collision_test": bool(sa.get_editor_property("do_collision_test")),
            "enable_camera_lag": bool(sa.get_editor_property("enable_camera_lag")),
            "use_pawn_control_rotation": bool(sa.get_editor_property("use_pawn_control_rotation")),
            "camera_lag_speed": round(float(sa.get_editor_property("camera_lag_speed")), 2),
            "probe_size": round(float(sa.get_editor_property("probe_size")), 2),
            "camera_fov_prop": round(float(cam.get_editor_property("field_of_view")), 2),
            "camera_manager_fov": round(float(pcm.get_fov_angle()), 2),
            "camera_loc": vec(pcm.get_camera_location()), "camera_rot": [round(float(pcm.get_camera_rotation().pitch), 2), round(float(pcm.get_camera_rotation().yaw), 2)],
            "control_rot": [round(float(pc.get_control_rotation().pitch), 2), round(float(pc.get_control_rotation().yaw), 2)],
            "view_target": pc.get_view_target().get_name() if pc.get_view_target() else None,
            "hud": None})
'''

_CONSOLE_TEMPLATE = r'''
import unreal, json, time
SL = unreal.SystemLibrary
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
cmd = __CMD__
def getfps():
    try:
        return int(SL.get_console_variable_int_value("t.MaxFPS"))
    except Exception as exc:
        return "ERR:" + str(exc)[:80]
before = getfps()
if cmd:
    SL.execute_console_command(w, cmd)
after = getfps()
json.dumps({"cmd": cmd, "before": before, "after": after, "wall": round(time.time(), 3)})
'''

_RESTORE_CAMERA = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
sa = hero.get_component_by_class(unreal.SpringArmComponent)
sa.set_editor_property("target_offset", unreal.Vector(x=0.0, y=0.0, z=__TZ__))
json.dumps({"ok": True, "target_offset": [round(float(sa.get_editor_property("target_offset").x), 2), round(float(sa.get_editor_property("target_offset").y), 2), round(float(sa.get_editor_property("target_offset").z), 2)]})
'''

_READY_PROBE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0) if w is not None else None
body = None; anim = None
if hero is not None:
    for c in hero.get_components_by_class(unreal.SceneComponent):
        if c.get_name() == "HeroNext_Body":
            body = c
        if c.get_name() == "HeroNext_Source":
            try:
                inst = c.get_anim_instance()
                if inst is not None and hasattr(inst, "get_animation_asset"):
                    a = inst.get_animation_asset()
                    anim = a.get_path_name() if a is not None else None
                elif inst is not None:
                    anim = inst.get_class().get_name()
            except Exception:
                anim = None
json.dumps({"world": w is not None, "hero": hero is not None, "body": body is not None, "anim": anim})
'''


# ============================================================================
# Runner
# ============================================================================

class Runner:
    def __init__(self, args: argparse.Namespace, out_dir: Path) -> None:
        self.args = args
        self.out_dir = qc.ensure_dir(out_dir)
        self.shots_dir = qc.ensure_dir(out_dir / "screenshots")
        self.sheets_dir = qc.ensure_dir(out_dir / "contact_sheets")
        self.clips_dir = qc.ensure_dir(out_dir / "clips")
        self.logs_dir = qc.ensure_dir(out_dir / "logs")
        self.expected_pid = int(args.expected_pid)
        self.actor: Optional[ResidentMcpClient] = None
        self.obs: Optional[ResidentMcpClient] = None
        self.ref = ""
        self.samples: List[Dict[str, Any]] = []
        self.shots: List[Dict[str, Any]] = []
        self.runs: List[Dict[str, Any]] = []
        self.input_events: List[Dict[str, Any]] = []
        self.perf_passes: List[Dict[str, Any]] = []
        self.perf_samples: Dict[str, List[Dict[str, Any]]] = {}
        self.checks: List[Dict[str, Any]] = []
        self.shot_idx = 0
        self.zoom_steps_applied = 0
        self.hud_hidden_by_tool = False
        self.console_original: Optional[int] = None
        self.console_changed = False
        self.audit: Dict[str, Any] = {}
        self.camera_setup: Dict[str, Any] = {}
        self.qa_x, self.qa_y = float(args.center[0]), float(args.center[1])
        self.lit_ctrl_yaw = 33.5
        self.sun_forward = [1.0, 0.0, 0.0]
        self.only = set(x.strip() for x in (args.only or "").split(",") if x.strip())
        self.crouched_by_tool = False
        self.runtime_changes = {"zoomScrollStepsApplied": 0, "hudHiddenByTool": False, "consoleOriginalTMaxFps": None}
        self.started_at = qc.iso_now()
        self.run_start_wall = time.time()
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        self.internal_error: Optional[str] = None

    # ------------------------------------------------------------------ utility
    def check(self, name: str, cond: bool, detail: Any = "") -> bool:
        rec = {"name": name, "pass": bool(cond), "detail": detail}
        self.checks.append(rec)
        print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + json.dumps(detail, ensure_ascii=False)[:300]) if detail != "" else ""))
        return bool(cond)

    def enabled(self, name: str) -> bool:
        return (not self.only) or (name in self.only)

    def py(self, code: str, attempts: int = 3) -> Any:
        last: Optional[Exception] = None
        for k in range(attempts):
            try:
                val = self.obs.execute_python(code)  # type: ignore[union-attr]
                return qc.unwrap_py_result(val)
            except Exception as exc:
                last = exc
                s = str(exc).lower()
                if k + 1 < attempts and any(t in s for t in ("slow task", "blocks editor", "timeout", "timed out", "busy")):
                    time.sleep(0.6)
                    continue
                raise
        raise last if last else RuntimeError("py failed")

    def capture_raw(self, max_res: int) -> bytes:
        last: Optional[Exception] = None
        for k in range(3):
            try:
                raw = self.obs.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {  # type: ignore[union-attr]
                    "world": {"refPath": self.ref}, "maxResolution": int(max_res),
                })
                return extract_png_bytes(raw)
            except Exception as exc:
                last = exc
                if k < 2:
                    time.sleep(0.4)
                    continue
                raise
        raise last if last else RuntimeError("capture failed")

    def snapshot(self) -> Dict[str, Any]:
        code = _SNAPSHOT_TEMPLATE.replace("__BONES__", json.dumps(qc.BONE_ORDER))
        d = self.py(code)
        if not isinstance(d, dict) or "bones" not in d:
            raise RuntimeError("bad snapshot result: %r" % (str(d)[:200],))
        d["speed2d"] = round(math.hypot(float(d.get("vx") or 0.0), float(d.get("vy") or 0.0)), 1)
        return d

    def record_sample(self, snap: Dict[str, Any], seq: str, pass_name: str, t0: float) -> Dict[str, Any]:
        row = dict(snap)
        row["seq"] = seq
        row["pass"] = pass_name
        row["t_rel"] = round(float(snap.get("wall", 0.0)) - float(t0), 3)
        self.samples.append(row)
        return row

    def capture(self, label: str, seq: str, pass_name: str, kind: str, res: int,
                t0: Optional[float] = None, target_t: Optional[float] = None, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        ws = time.time()
        png = self.capture_raw(res)
        we = time.time()
        wm = 0.5 * (ws + we)
        self.shot_idx += 1
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)
        fname = "%03d_%s_%s.png" % (self.shot_idx, seq, safe)
        path = self.shots_dir / fname
        path.write_bytes(png)
        dims = qc.png_dimensions(png)
        rec = {
            "index": self.shot_idx, "file": fname, "rel_path": "screenshots/" + fname, "seq": seq, "pass": pass_name,
            "kind": kind, "label": label, "maxResolution": int(res), "bytes": len(png), "sha256": qc.sha256_bytes(png),
            "pngWidth": dims[0] if dims else None, "pngHeight": dims[1] if dims else None,
            "wall_start": round(ws, 3), "wall_mid": round(wm, 3), "wall_end": round(we, 3),
            "capture_seconds": round(we - ws, 3),
            "t_rel": round(wm - t0, 3) if t0 is not None else None,
            "target_t_rel": round(float(target_t), 3) if target_t is not None else None,
        }
        if extra:
            rec.update(extra)
        self.shots.append(rec)
        print("[SHOT] %s %sx%s %d KB %.2fs t=%s" % (fname, rec["pngWidth"], rec["pngHeight"], len(png) // 1024, we - ws, rec["t_rel"]))
        return rec

    # ------------------------------------------------------------------ official input
    def apply_input(self, keys: Sequence[str], duration: float, note: str = "", seq: str = "", pass_name: str = "",
                    expect_handler: bool = True, sleep_after: float = 0.0) -> Dict[str, Any]:
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys]
        ws = time.time()
        result = self.actor.apply_input(entries, duration=float(duration), world_ref=self.ref)  # type: ignore[union-attr]
        we = time.time()
        ev = {
            "seq": seq, "pass": pass_name, "note": note, "keys": list(keys), "duration": float(duration),
            "start_wall": round(ws, 3), "end_wall": round(we, 3), "elapsed": round(we - ws, 3),
            "expect_handler": bool(expect_handler), "result": result,
        }
        self.input_events.append(ev)
        if sleep_after > 0:
            time.sleep(sleep_after)
        return ev

    def press_keys(self, keys: Sequence[str], duration: float = 0.08, note: str = "", seq: str = "", pass_name: str = "",
                   expect_handler: bool = True, sleep_after: float = 0.0) -> Dict[str, Any]:
        ev = self.apply_input(keys, duration, note=note, seq=seq, pass_name=pass_name, expect_handler=expect_handler, sleep_after=sleep_after)
        res = ev.get("result") or {}
        ents = res.get("entries") if isinstance(res, dict) else None
        ev["handled"] = bool(isinstance(ents, list) and ents and all(int(e.get("handledTicks") or 0) > 0 or bool(e.get("bHasHandler")) for e in ents))
        return ev

    # ------------------------------------------------------------------ console / camera / zoom
    def console_cmd(self, cmd: str) -> Dict[str, Any]:
        code = _CONSOLE_TEMPLATE.replace("__CMD__", json.dumps(cmd))
        d = self.py(code)
        return d if isinstance(d, dict) else {"cmd": cmd, "raw": str(d)[:200]}

    def camera_state(self) -> Dict[str, Any]:
        d = self.py(_CAMERA_STATE)
        return d if isinstance(d, dict) else {}

    def roi_luma(self, shot: Dict[str, Any]) -> Optional[float]:
        """Quick ROI mean luma (0-255) for orientation sanity checks of key stills (no game interaction)."""
        try:
            from PIL import Image
            import numpy as np
        except Exception:
            return None
        try:
            p = self.out_dir / shot["rel_path"]
            im = Image.open(p).convert("L")
            w, h = im.size
            box = (int(0.34 * w), int(0.20 * h), int(0.50 * w), int(0.94 * h))
            arr = np.asarray(im.crop(box), dtype=np.float32)
            return round(float(arr.mean()), 2)
        except Exception:
            return None

    def capture_backlit_verified(self, label: str, seq: str, lit_luma: Optional[float], tries: int = 3) -> Dict[str, Any]:
        """Capture a backlit still; retry if a stale viewport hitch returned a lit-looking frame."""
        rec: Optional[Dict[str, Any]] = None
        for attempt in range(max(1, tries)):
            if attempt > 0:
                time.sleep(0.5)
            rec = self.capture(label + ("" if attempt == 0 else "_retry%d" % attempt), seq, "visual", "backlight", 960)
            lum = self.roi_luma(rec)
            rec["roiMeanLuma"] = lum
            if lum is None or lit_luma is None or lum <= lit_luma - 8.0:
                return rec
            print("[WARN] backlit capture %s ROI luma %.1f not clearly darker than lit %.1f (stale frame?); retrying" % (rec["file"], lum, lit_luma))
        return rec  # type: ignore[return-value]

    def restore_camera(self, target_z: float) -> Dict[str, Any]:
        d = self.py(_RESTORE_CAMERA.replace("__TZ__", repr(float(target_z))))
        return d if isinstance(d, dict) else {}

    def teleport(self, actor_yaw: float, ctrl_yaw: float, pitch: float = qc.QA_PITCH_DEG,
                 target_z: float = qc.CLOSE_TARGET_Z, settle: float = 0.6) -> Dict[str, Any]:
        args = (self.qa_x, self.qa_y, float(actor_yaw), float(ctrl_yaw), float(pitch), float(target_z))
        code = _TELEPORT_TEMPLATE.replace("__ARGS__", repr(args))
        res = self.py(code)
        if settle > 0:
            time.sleep(settle)
        return res if isinstance(res, dict) else {"raw": str(res)[:200]}

    def apply_scroll(self, key: str, steps: int, seq: str, note: str) -> List[Dict[str, Any]]:
        evs = []
        for i in range(max(0, int(steps))):
            ev = self.apply_input([key], 0.08, note="%s#%d" % (note, i + 1), seq=seq, pass_name="setup", expect_handler=False)
            evs.append(ev)
            time.sleep(0.12)
        return evs

    # ------------------------------------------------------------------ audit
    def wait_ready(self, timeout: float = 90.0) -> Dict[str, Any]:
        t0 = time.time()
        last: Any = None
        while time.time() - t0 < timeout:
            try:
                last = self.py(_READY_PROBE)
                if isinstance(last, dict) and last.get("body") and last.get("anim"):
                    return last
            except Exception as exc:
                last = str(exc)[:200]
            time.sleep(0.8)
        raise RuntimeError("hero appearance not ready within %.0fs: %r" % (timeout, last))

    def audit_scene(self) -> Dict[str, Any]:
        code = _APPEARANCE_AUDIT.replace("__QA_X__", repr(self.qa_x)).replace("__QA_Y__", repr(self.qa_y))
        d = self.py(code)
        if not isinstance(d, dict):
            raise RuntimeError("appearance audit failed: %r" % (str(d)[:300],))
        self.audit = d
        lights = d.get("directionalLights") or []
        sun = None
        for l in lights:
            if l.get("atmosphere_sun_light"):
                sun = l
                break
        if sun is None and lights:
            sun = max(lights, key=lambda l: float(l.get("intensity") or 0.0))
        if sun and sun.get("forward"):
            f = [float(x) for x in sun["forward"]]
            self.sun_forward = f
            self.lit_ctrl_yaw = round(math.degrees(math.atan2(f[1], f[0])), 3)
        cfg = qc.json_load(qc.CONFIG_PATH, {}) or {}
        mapping = {}
        try:
            txt = qc.DEFAULT_INPUT_PATH.read_text(encoding="utf-8-sig", errors="replace")
            for axis, scale, key in re.findall(r'\+AxisMappings=\(AxisName="([^"]+)",Scale=([-0-9.]+),Key=([A-Za-z0-9_]+)\)', txt):
                mapping.setdefault(axis, {})[key] = float(scale)
        except Exception as exc:
            mapping = {"error": str(exc)}
        self.audit["configPerformance"] = cfg.get("performance", {})
        self.audit["configAnimation"] = cfg.get("animation", {})
        self.audit["inputAxisMappings"] = mapping
        self.audit["sunChosen"] = sun
        self.audit["sunYawDeg"] = self.lit_ctrl_yaw
        self.audit["backlitCtrlYawDeg"] = round(qc.wrap_deg(self.lit_ctrl_yaw + 180.0), 3)
        return d

    def read_log_slice(self) -> str:
        try:
            data = LOG_PATH.read_bytes()
        except Exception:
            return ""
        start = self.log_start if 0 <= self.log_start <= len(data) else 0
        return data[start:].decode("utf-8", "replace")

    # ------------------------------------------------------------------ teleport preset helpers
    def view_yaw(self, view: str, ctrl_yaw: float) -> float:
        if view == "front":
            return qc.wrap_deg(ctrl_yaw + 180.0)
        if view == "back":
            return qc.wrap_deg(ctrl_yaw)
        if view == "side_L":
            return qc.wrap_deg(ctrl_yaw - 90.0)
        if view == "side_R":
            return qc.wrap_deg(ctrl_yaw + 90.0)
        if view == "threequarter":
            return qc.wrap_deg(ctrl_yaw + 135.0)
        return qc.wrap_deg(ctrl_yaw)

    # ------------------------------------------------------------------ sequence runner
    def run_sequence(self, seq_id: str, label: str, phase: str, steps: List[Dict[str, Any]], *,
                     pass_name: str = "metrics", ctrl_yaw: float, actor_yaw: float,
                     pitch: float = qc.QA_PITCH_DEG, target_z: float = qc.CLOSE_TARGET_Z,
                     teleport: bool = True, settle: float = 0.55, pre_roll: float = 0.28, pre_samples: int = 4,
                     post_roll: float = 1.25, sampling: bool = True, sample_interval: float = 0.05,
                     shots_window: Optional[Dict[str, Any]] = None, shots_times: Optional[List[float]] = None,
                     post_shots: Optional[List[float]] = None, pre_press: Optional[List[List[str]]] = None,
                     pre_press_wait: float = 0.42, extra: Optional[Dict[str, Any]] = None,
                     skip_actor: bool = False) -> Dict[str, Any]:
        """Replay real input steps while sampling poses/captures concurrently (2 MCP sessions)."""
        run_id = "%s:%s" % (seq_id, pass_name)
        meta: Dict[str, Any] = {
            "runId": run_id, "seq": seq_id, "pass": pass_name, "label": label, "phase": phase,
            "steps": [{"keys": list(s["keys"]), "duration": float(s["duration"])} for s in steps],
            "ctrlYawDeg": round(float(ctrl_yaw), 3), "actorYawDeg": round(float(actor_yaw), 3),
            "pitchDeg": float(pitch), "targetOffsetZ": float(target_z), "joining": (pass_name == "visual"),
        }
        tp = None
        if teleport:
            tp = self.teleport(actor_yaw=actor_yaw, ctrl_yaw=ctrl_yaw, pitch=pitch, target_z=target_z, settle=settle)
            meta["teleport"] = tp
        pre_events = []
        if pre_press:
            time.sleep(0.15)
            for keys in pre_press:
                ev = self.press_keys(list(keys), 0.08, note="pre_press", seq=seq_id, pass_name=pass_name)
                pre_events.append(ev)
                time.sleep(pre_press_wait)
        meta["prePress"] = pre_events
        t0 = time.time()
        # Pre-roll samples (idle / crouch idle before input start), recorded with negative t_rel.
        n_pre = max(0, int(pre_samples)) if sampling else 0
        pre_snaps: List[Dict[str, Any]] = []
        for i in range(n_pre):
            pre_snaps.append(self.snapshot())
            if i < n_pre - 1:
                time.sleep(max(0.02, pre_roll / max(1, n_pre)))
        events: List[Dict[str, Any]] = []

        def actor_fn() -> None:
            for i, st in enumerate(steps):
                keys = list(st["keys"])
                dur = float(st["duration"])
                ent = {"seq": seq_id, "pass": pass_name, "note": label, "step": i, "keys": keys, "duration": dur,
                       "start_wall": 0.0, "end_wall": 0.0, "t_start": 0.0, "t_end": 0.0, "result": None}
                sw = time.time()
                ent["start_wall"] = round(sw, 3)
                ent["t_start"] = round(sw - t0, 3)
                events.append(ent)  # visible to observer loop while ApplyInput holds the keys
                res = self.actor.apply_input([{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys],
                                             duration=dur, world_ref=self.ref)  # type: ignore[union-attr]
                ew = time.time()
                ent.update({"end_wall": round(ew, 3), "t_end": round(ew - t0, 3), "result": res})
                self.input_events.append({k: v for k, v in ent.items() if k != "result"} | {"result": res})
            return None

        th: Optional[threading.Thread] = None
        if not skip_actor and steps:
            # Reset t0 right before thread start so t_rel aligns with press start; emit pre-roll samples now.
            t0 = time.time()
            for snap in pre_snaps:
                self.record_sample(snap, seq_id, pass_name, t0)
            th = threading.Thread(target=actor_fn, name="LocomotionQA-actor", daemon=True)
            th.start()
        elif skip_actor or not steps:
            th = None
            for snap in pre_snaps:
                self.record_sample(snap, seq_id, pass_name, t0)
        # Plan shots
        win = None
        if shots_window and "start" in shots_window and "end" in shots_window:
            win = {"start": float(shots_window["start"]), "end": float(shots_window["end"]), "max": int(shots_window.get("max", 10)),
                   "res": int(shots_window.get("res", 800)), "kind": shots_window.get("kind", "burst"),
                   "key": shots_window.get("key", "frame"), "taken": 0, "next": float(shots_window["start"])}
        shot_res_default = int((shots_window or {}).get("res", 800))
        times_pending = sorted([float(x) for x in (shots_times or [])])
        post_pending = []
        post_targets_wall: List[float] = []
        release_wall: Optional[float] = None
        post_roll_eff = max(float(post_roll), (max(post_shots) + 0.3) if post_shots else 0.0)
        next_sample = time.time()
        hard_end = None
        while True:
            now = time.time()
            # 1) sampling first when due: keeps pose/camera labels aligned to captured frames even
            #    during back-to-back burst captures (otherwise capture calls would starve sampling).
            if sampling and now >= next_sample:
                ts_snap = time.time()
                snap = self.snapshot()
                self.record_sample(snap, seq_id, pass_name, t0)
                next_sample = ts_snap + max(0.02, float(sample_interval))
                if next_sample < time.time():
                    next_sample = time.time() + 0.012
                continue
            # 2) scheduled real-frame capture (one frame per loop, interleaved with pose sampling)
            capture_due = None
            if win is not None and th is not None and events:
                t_cur = now - t0
                if win["start"] <= t_cur <= win["end"] and win["taken"] < win["max"] and now >= win["next"]:
                    capture_due = ("window", t_cur)
            if capture_due is None and times_pending and now >= t0 + times_pending[0] - 0.005:
                capture_due = ("times", times_pending.pop(0))
            if capture_due is None and post_pending and now >= post_pending[0][0]:
                capture_due = ("post", post_pending.pop(0))
            if capture_due is not None:
                kind, target_t = capture_due
                post_off = None
                if kind == "post":
                    post_off = float(target_t[1])
                    target_t = float(target_t[0])
                if kind == "window":
                    label_suffix = "%s_%02d" % (win["key"], win["taken"] + 1)
                elif kind == "times":
                    label_suffix = "t_%03d" % int(round(float(target_t) * 100))
                else:
                    label_suffix = "post_%03d" % int(round(float(post_off) * 100))
                res_cap = int(win["res"]) if (win and kind == "window") else shot_res_default
                if kind == "window":
                    shot_kind = str(win.get("kind") or "burst")
                elif kind == "times":
                    shot_kind = str((shots_window or {}).get("kind") or "burst")
                else:
                    shot_kind = "post"
                self.capture(label_suffix, seq_id, pass_name, shot_kind, res_cap, t0=t0,
                             target_t=float(post_off) if kind == "post" else float(target_t),
                             extra={"postWallTarget": round(target_t, 3) if kind == "post" else None})
                if win and kind == "window":
                    win["taken"] += 1
                    win["next"] = time.time()
                continue
            # 3) loop termination
            actor_alive = th is not None and th.is_alive()
            if release_wall is None and (not actor_alive) and (not steps or events):
                release_wall = events[-1]["end_wall"] if events else t0
                if post_shots:
                    post_pending = [(release_wall + float(off), float(off)) for off in post_shots]
                hard_end = (release_wall or t0) + post_roll_eff + 2.5
            if release_wall is not None and (not actor_alive) and time.time() >= (release_wall + post_roll_eff) and not post_pending:
                break
            if hard_end is not None and time.time() > hard_end:
                break
            # if skip_actor/no steps: set release at t0
            if actor_alive is False and release_wall is None and not steps:
                release_wall = t0
            time.sleep(0.012)
        if th is not None:
            th.join(timeout=8.0)
        if release_wall is None:
            release_wall = events[-1]["end_wall"] if events else t0
        meta.update({
            "t0": round(t0, 3), "releaseWall": round(release_wall, 3),
            "events": [dict(e) for e in events],
            "shots": [s["index"] for s in self.shots if s["seq"] == seq_id and s["pass"] == pass_name],
            "sampleCount": sum(1 for s in self.samples if s["seq"] == seq_id and s["pass"] == pass_name),
            "postRoll": post_roll_eff, "preRoll": pre_roll,
        })
        if extra:
            meta.update(extra)
        self.runs.append(meta)
        print("[RUN] %-28s %-8s samples=%-3d shots=%d" % (seq_id, pass_name, meta["sampleCount"], len(meta["shots"])))
        return meta

    # ------------------------------------------------------------------ perf pass
    def run_perf_pass(self, seq_id: str, cap_fps: int, hold: float = 2.2, post: float = 0.45) -> Dict[str, Any]:
        seq = "fps_cap%d" % cap_fps
        actor_yaw = qc.wrap_deg(self.lit_ctrl_yaw)
        self.teleport(actor_yaw=actor_yaw, ctrl_yaw=self.lit_ctrl_yaw, pitch=qc.QA_PITCH_DEG, target_z=qc.CLOSE_TARGET_Z, settle=0.55)
        time.sleep(0.25)
        steps = [{"keys": ["W"], "duration": float(hold)}]
        events: List[Dict[str, Any]] = []
        samples: List[Dict[str, Any]] = []
        t0 = time.time()

        def actor_fn() -> None:
            for i, st in enumerate(steps):
                ent = {"seq": seq, "pass": "perf", "note": "perf W", "step": i, "keys": st["keys"], "duration": st["duration"],
                       "start_wall": 0.0, "end_wall": 0.0, "t_start": 0.0, "t_end": 0.0, "result": None}
                sw = time.time()
                ent["start_wall"] = round(sw, 3)
                ent["t_start"] = round(sw - t0, 3)
                events.append(ent)
                res = self.actor.apply_input([{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in st["keys"]],
                                             duration=st["duration"], world_ref=self.ref)  # type: ignore[union-attr]
                ew = time.time()
                ent.update({"end_wall": round(ew, 3), "t_end": round(ew - t0, 3), "result": res})
                self.input_events.append({k: v for k, v in ent.items() if k != "result"} | {"result": res})

        th = threading.Thread(target=actor_fn, name="LocomotionQA-perf-actor", daemon=True)
        th.start()
        next_t = time.time()
        release_wall = None
        while True:
            now = time.time()
            if now >= next_t:
                ts = time.time()
                try:
                    ft = self.obs.frame_timings()  # type: ignore[union-attr]
                except Exception as exc:
                    ft = {"error": str(exc)[:120]}
                te = time.time()
                rec = {"wall": round(ts, 3), "wall_end": round(te, 3), "t_rel": round(ts - t0, 3)}
                for k in ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs"):
                    try:
                        rec[k] = float(ft.get(k)) if ft and ft.get(k) is not None else None
                    except Exception:
                        rec[k] = None
                if ft and ft.get("error"):
                    rec["error"] = ft["error"]
                samples.append(rec)
                next_t = time.time() + 0.03
            if release_wall is None and not th.is_alive() and events:
                release_wall = events[-1]["end_wall"]
            if release_wall is not None and not th.is_alive() and time.time() >= release_wall + post:
                break
            if time.time() > t0 + hold + post + 6.0:
                break
            time.sleep(0.004)
        th.join(timeout=5.0)
        pass_id = "%s:perf" % seq
        self.perf_samples[pass_id] = samples
        meta = {"runId": pass_id, "seq": seq, "pass": "perf", "capFps": int(cap_fps), "t0": round(t0, 3),
                "releaseWall": round(release_wall or t0, 3), "events": events, "sampleCount": len(samples)}
        self.perf_passes.append(meta)
        fm = [s["frameMs"] for s in samples if s.get("frameMs")]
        print("[PERF] cap=%-3s samples=%-3d frameMean=%s ms (est %.1f fps)" % (
            cap_fps, len(samples), round(qc.mean(fm), 2) if fm else None, (1000.0 / qc.mean(fm)) if fm else 0.0))
        return meta

    # ------------------------------------------------------------------ main flow
    def run(self) -> int:
        # Connect two official MCP sessions (actor input + observer sampling/capture) - max 2 concurrent.
        self.actor = ResidentMcpClient(self.args.url, self.expected_pid, max(60.0, float(self.args.timeout))).connect()
        self.obs = ResidentMcpClient(self.args.url, self.expected_pid, max(60.0, float(self.args.timeout))).connect()
        if not self.obs.is_pie_running():
            print("REFUSED: no active PIE (use embedded Selected Viewport PIE via Tools/ResidentReview/start_pie.py first)", file=sys.stderr)
            return 2
        pie = get_pie_world(self.obs)
        if not pie or not (pie.get("world") or {}).get("refPath"):
            print("REFUSED: no PIE world ref", file=sys.stderr)
            return 2
        self.ref = pie["world"]["refPath"]
        print("[INFO] editorPID=%s engine=%s PIE world=%s" % (self.expected_pid, self.obs.instance_meta.get("engineVersion"), self.ref))
        try:
            self.wait_ready(90.0)
            st = self.audit_scene()
            self.check("PIE world active & resident editor PID matched", self.obs.is_pie_running() and int(self.obs.instance_meta.get("processId")) == self.expected_pid)
            comps = st.get("components", {})
            body = comps.get("Body") or {}
            head = comps.get("Head") or {}
            src = comps.get("Source") or {}
            g0 = comps.get("Groom0") or {}
            g1 = comps.get("Groom1") or {}
            self.check("Body mesh is /Game/Guard SK_Guard", "SK_Guard." in str(body.get("mesh") or ""), body.get("mesh"))
            self.check("Head mesh is /Game/Guard SK_Guard_Head leader-posed to Body",
                       "SK_Guard_Head." in str(head.get("mesh") or "") and str(head.get("parent") or "") == "HeroNext_Body",
                       {"mesh": head.get("mesh"), "parent": head.get("parent")})
            self.check("Source animation mesh hidden (single-node driver)", src.get("visible") is False and "SKM_" in str(src.get("mesh") or ""),
                       {"mesh": src.get("mesh"), "visible": src.get("visible")})
            cfg_disable_cloth = (st.get("configPerformance") or {}).get("disable_cloth")
            itr_info = body.get("clothing_interactor_info") or {}
            if cfg_disable_cloth is False:
                cloth_state_ok = (body.get("disable_cloth_simulation") is False and body.get("allow_cloth_actors") is True
                                  and int(itr_info.get("num_cloths") or 0) >= 1
                                  and int(itr_info.get("dynamic_particles") or 0) > 0
                                  and float(itr_info.get("simulation_time_ms") or 0.0) > 0.0)
            elif cfg_disable_cloth is True:
                cloth_state_ok = body.get("disable_cloth_simulation") is True and body.get("allow_cloth_actors") is False
            else:
                cloth_state_ok = body.get("disable_cloth_simulation") is (body.get("allow_cloth_actors") is not True)
            self.check("Runtime cloth state matches hero config on Body (disabled if config true; enabled+active interactor if false)",
                       cloth_state_ok,
                       {"config_disable_cloth": cfg_disable_cloth,
                        "disable_cloth_simulation": body.get("disable_cloth_simulation"), "allow_cloth_actors": body.get("allow_cloth_actors"),
                        "cloth_blend_weight": body.get("cloth_blend_weight"), "clothing_sim_suspended": body.get("clothing_sim_suspended"),
                        "clothing_interactor": body.get("clothing_interactor"), "interactor": itr_info})
            self.check("SK_Guard LOD clamped (asset has 1 LOD as HERO_LOD log)", body.get("num_lods") in (1, None), {"num_lods": body.get("num_lods"), "forced_lod": body.get("forced_lod")})
            self.check("Skirt/front bones present on rendered SK_Guard (skinned; cloth may simulate outer skirt)",
                       int(st.get("skirtBoneCount") or 0) >= 60, {"skirtBoneCount": st.get("skirtBoneCount"), "sample": (st.get("skirtBones") or [])[:8]})
            mats = [str(m or "") for m in (body.get("materials") or [])]
            self.check("Body keeps finished Guard materials & all slots shown",
                       all(any(k in m for m in mats) for k in ("MI_Guard_Skirt", "MI_Guard_Pants", "MI_Guard_Clo", "MI_Guard_Weapon", "MI_Guard_Misc"))
                       and "MaterialInstanceDynamic" not in (body.get("material_classes") or []),
                       {"materials": mats, "classes": body.get("material_classes"), "shown": body.get("shown_slots")})
            self.check("Two groom bindings present (hair sim off; default materials)", bool(g0.get("groom_asset")) and bool(g1.get("groom_asset")),
                       {"g0": g0.get("groom_asset"), "g1": g1.get("groom_asset")})
            self.check("Sun directional light identified for lighting geometry", bool(st.get("sunChosen")), st.get("sunChosen"))
            # Original CVars / HUD / camera baseline
            fps0 = self.console_cmd("")
            self.console_original = int(fps0.get("before")) if isinstance(fps0.get("before"), (int, float)) else 0
            self.audit["tMaxFpsAtStart"] = self.console_original
            self.runtime_changes["consoleOriginalTMaxFps"] = self.console_original
            cam0 = self.camera_state()
            self.audit["cameraAtStart"] = cam0

            # ---------------------------------------------------------- 1) default HUD + default follow camera stills
            if self.enabled("default_hud"):
                self.teleport(actor_yaw=self.view_yaw("front", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw,
                              pitch=-10.0, target_z=qc.DEFAULT_TARGET_Z, settle=0.75)
                self.capture("01_default_hud_idle_front_defaultcam", "default_hud", "visual", "hud", 1280)
                self.teleport(actor_yaw=self.view_yaw("back", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw,
                              pitch=-10.0, target_z=qc.DEFAULT_TARGET_Z, settle=0.75)
                self.capture("02_default_hud_idle_back_defaultcam", "default_hud", "visual", "hud", 1280)

            # ---------------------------------------------------------- 2) hide HUD with real H input + close zoom with real wheel input
            if self.enabled("setup_close"):
                ev_h = self.press_keys(["H"], 0.08, note="hide HUD (real H key)", seq="setup", pass_name="setup", sleep_after=0.38)
                self.hud_hidden_by_tool = bool(ev_h.get("handled"))
                self.runtime_changes["hudHiddenByTool"] = bool(self.hud_hidden_by_tool)
                self.check("Real H input handled (HUD hidden for clear frames)", bool(ev_h.get("handled")), {"handled": ev_h.get("handled"), "result": ev_h.get("result")})
                # Close zoom via REAL mouse wheel input: compute steps from current spring arm length toward ~490 cm.
                arm0 = float(cam0.get("arm") or 740.0)
                steps_up = int(round((arm0 - 490.0) / 125.0))
                steps_up = max(0, min(6, steps_up))
                scroll_ev = self.apply_scroll("MouseScrollUp", steps_up, "setup", "zoom in wheel")
                self.zoom_steps_applied = steps_up
                self.runtime_changes["zoomScrollStepsApplied"] = int(self.runtime_changes.get("zoomScrollStepsApplied") or 0) + steps_up
                time.sleep(0.85)
                cam1 = self.camera_state()
                self.camera_setup = {"before": cam0, "afterZoom": cam1, "scrollSteps": steps_up, "scrollEvents": scroll_ev}
                self.check("Real wheel zoom moved follow camera closer (target ~490 cm, no camera property override)",
                           steps_up > 0 and float(cam1.get("arm") or 9999.0) < arm0 - 150.0,
                           {"beforeArm": arm0, "afterArm": cam1.get("arm"), "steps": steps_up})
                self.check("Default follow-camera offsets/lag/collision preserved",
                           cam1.get("socket_offset") == [0.0, 42.0, 0.0] and bool(cam1.get("enable_camera_lag")) is True
                           and bool(cam1.get("do_collision_test")) is True and bool(cam1.get("use_pawn_control_rotation")) is True
                           and cam1.get("view_target") == cam0.get("view_target"),
                           {"socket": cam1.get("socket_offset"), "lag": cam1.get("enable_camera_lag"), "collision": cam1.get("do_collision_test"),
                            "useCtrl": cam1.get("use_pawn_control_rotation"), "viewTarget": cam1.get("view_target")})
                # Temporary TargetOffset Z=18 cm only for full-body framing (restored to 58 cm at end)
                self.restore_camera(qc.CLOSE_TARGET_Z)
                time.sleep(0.35)

            # ---------------------------------------------------------- 3) idle lit reference + idle trajectory sampling
            lit_idle_shots: Dict[str, Dict[str, Any]] = {}
            if self.enabled("idle"):
                self.teleport(actor_yaw=self.view_yaw("front", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw, settle=0.85)
                lit_idle_shots["front"] = self.capture("03_idle_front_lit", "idle_lit", "visual", "idle", 960)
                self.run_sequence("idle_front", "Idle 2.0s lit front (sampled)", "idle", [],
                                  pass_name="metrics", ctrl_yaw=self.lit_ctrl_yaw, actor_yaw=self.view_yaw("front", self.lit_ctrl_yaw),
                                  teleport=False, pre_roll=0.0, pre_samples=0, post_roll=2.0, sampling=True, sample_interval=0.055, skip_actor=True)
                self.teleport(actor_yaw=self.view_yaw("side_R", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw, settle=0.8)
                self.capture("04_idle_side_lit", "idle_lit", "visual", "idle", 960)
                self.teleport(actor_yaw=self.view_yaw("back", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw, settle=0.85)
                lit_idle_shots["back"] = self.capture("05_idle_back_lit", "idle_lit", "visual", "idle", 960)

            # ---------------------------------------------------------- 4) backlit idle pair (same camera zoom/offset/framing)
            if self.enabled("backlight"):
                bl_ctrl = qc.wrap_deg(self.lit_ctrl_yaw + 180.0)
                self.teleport(actor_yaw=self.view_yaw("front", bl_ctrl), ctrl_yaw=bl_ctrl, settle=0.85)
                time.sleep(0.2)
                lit_front = self.roi_luma(lit_idle_shots.get("front") or {}) if lit_idle_shots.get("front") else None
                self.capture_backlit_verified("06_idle_front_BACKLIT", "backlight_idle", lit_front)
                self.teleport(actor_yaw=self.view_yaw("back", bl_ctrl), ctrl_yaw=bl_ctrl, settle=0.85)
                time.sleep(0.2)
                lit_back = self.roi_luma(lit_idle_shots.get("back") or {}) if lit_idle_shots.get("back") else None
                self.capture_backlit_verified("07_idle_back_BACKLIT", "backlight_idle", lit_back)

            # ---------------------------------------------------------- 5) primary gait scenarios (metrics pass + visual pass)
            for sc in qc.GAIT_SCENARIOS:
                sid = sc["id"]
                if not self.enabled(sid):
                    continue
                ctrl = self.lit_ctrl_yaw
                ayaw = self.view_yaw(sc["view"], ctrl)
                steps = [{"keys": list(sc["keys"]), "duration": float(sc["hold"])}]
                extra = {"view": sc["view"], "keys": list(sc["keys"]), "hold": float(sc["hold"]), "scenarioLabel": sc["label"]}
                if sc.get("crouch"):
                    # Crouch-walk: real C toggle before each pass; verify capsule + crouch state, then restore.
                    self.teleport(actor_yaw=ayaw, ctrl_yaw=ctrl, settle=0.55)
                    ev_c = self.press_keys(["C"], 0.08, note="crouch ON", seq=sid, pass_name="metrics", sleep_after=0.45)
                    snap_c = self.snapshot()
                    self.crouched_by_tool = True
                    self.check("Crouch-walk metrics: real C applied (crouched/capsule 40)", bool(snap_c.get("crouch")) and abs(float(snap_c.get("caph") or 0) - 40.0) < 6.0,
                               {"crouch": snap_c.get("crouch"), "caph": snap_c.get("caph"), "handled": ev_c.get("handled")})
                    self.run_sequence(sid, sc["label"] + " [metrics]", "gait", steps, pass_name="metrics",
                                      ctrl_yaw=ctrl, actor_yaw=ayaw, teleport=False, settle=0.0, pre_roll=0.25, pre_samples=3,
                                      post_roll=1.25, sample_interval=0.05, extra=extra)
                    ev_u = self.press_keys(["C"], 0.08, note="crouch OFF", seq=sid, pass_name="metrics", sleep_after=0.45)
                    snap_u = self.snapshot()
                    self.crouched_by_tool = False
                    self.check("Crouch-walk metrics: real C restored stand (crouched=false/capsule 88)",
                               (not snap_u.get("crouch")) and abs(float(snap_u.get("caph") or 0) - 88.0) < 4.0,
                               {"crouch": snap_u.get("crouch"), "caph": snap_u.get("caph"), "handled": ev_u.get("handled")})
                    # visual pass
                    self.teleport(actor_yaw=ayaw, ctrl_yaw=ctrl, settle=0.55)
                    ev_c2 = self.press_keys(["C"], 0.08, note="crouch ON", seq=sid, pass_name="visual", sleep_after=0.45)
                    self.crouched_by_tool = True
                    self.capture("crouch_idle_back", sid, "visual", "pose", int(sc["res"]) - 160 if int(sc["res"]) > 800 else 800, t0=time.time())
                    self.run_sequence(sid, sc["label"] + " [visual]", "gait", steps, pass_name="visual",
                                      ctrl_yaw=ctrl, actor_yaw=ayaw, teleport=False, settle=0.0, pre_roll=0.2, pre_samples=3,
                                      post_roll=1.05, sampling=True, sample_interval=0.06,
                                      shots_window={"start": float(sc["win_start"]), "end": float(sc["hold"]) - 0.12, "max": int(sc["win_max"]), "res": int(sc["res"]), "kind": "gait"},
                                      post_shots=sc.get("post_shots"), extra=extra)
                    ev_u2 = self.press_keys(["C"], 0.08, note="crouch OFF", seq=sid, pass_name="visual", sleep_after=0.45)
                    self.crouched_by_tool = False
                    snap_u2 = self.snapshot()
                    self.check("Crouch-walk visual: stand restored after frames", (not snap_u2.get("crouch")) and abs(float(snap_u2.get("caph") or 0) - 88.0) < 4.0,
                               {"crouch": snap_u2.get("crouch"), "caph": snap_u2.get("caph")})
                    continue
                # normal gait metrics pass
                self.run_sequence(sid, sc["label"] + " [metrics]", "gait", steps, pass_name="metrics",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.3, pre_samples=4, post_roll=1.3,
                                  sampling=True, sample_interval=0.05, settle=0.55, extra=extra)
                # visual pass (burst frames during real hold + post-release stop frames)
                self.run_sequence(sid, sc["label"] + " [visual]", "gait", steps, pass_name="visual",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.22, pre_samples=3, post_roll=1.05,
                                  sampling=True, sample_interval=0.06, settle=0.55,
                                  shots_window={"start": float(sc["win_start"]), "end": float(sc["hold"]) - 0.12, "max": int(sc["win_max"]), "res": int(sc["res"]), "kind": "gait"},
                                  post_shots=sc.get("post_shots"), extra=extra)

            # ---------------------------------------------------------- 6) sharp turns (90 and 180)
            for turn_id, keys2, title in (("turn_90", "A", "Sharp 90deg turn: W 1.2s -> A 1.5s"),
                                          ("turn_180", "S", "Sharp 180deg reversal: W 1.2s -> S 1.5s")):
                if not self.enabled(turn_id):
                    continue
                ctrl = self.lit_ctrl_yaw
                ayaw = self.view_yaw("back", ctrl)
                steps = [{"keys": ["W"], "duration": 1.2}, {"keys": [keys2], "duration": 1.5}]
                extra = {"keys": ["W", keys2], "hold": 2.7, "view": "back", "scenarioLabel": title}
                self.run_sequence(turn_id, title + " [metrics]", "turn", steps, pass_name="metrics",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.25, pre_samples=3, post_roll=1.15,
                                  sample_interval=0.05, settle=0.55, extra=extra)
                self.run_sequence(turn_id, title + " [visual]", "turn", steps, pass_name="visual",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.2, pre_samples=3, post_roll=1.0,
                                  sample_interval=0.06, settle=0.55,
                                  shots_window={"start": 0.85, "end": 2.62, "max": 8, "res": 800, "kind": "turn"},
                                  extra=extra)

            # ---------------------------------------------------------- 7) jump / fall / land (side view)
            if self.enabled("jump"):
                ctrl = self.lit_ctrl_yaw
                ayaw = self.view_yaw("side_R", ctrl)
                steps = [{"keys": ["SpaceBar"], "duration": 0.10}]
                extra = {"keys": ["SpaceBar"], "hold": 0.1, "view": "side_R", "scenarioLabel": "Jump / fall / land (SpaceBar, side view)"}
                self.run_sequence("jump", "Jump/fall/land [metrics]", "jump", steps, pass_name="metrics",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.25, pre_samples=3, post_roll=1.9,
                                  sample_interval=0.045, settle=0.55, extra=extra)
                self.run_sequence("jump", "Jump/fall/land [visual]", "jump", steps, pass_name="visual",
                                  ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.18, pre_samples=2, post_roll=1.9,
                                  sample_interval=0.06, settle=0.55,
                                  shots_times=[0.16, 0.50, 0.84, 1.18, 1.62],
                                  shots_window={"res": 800, "kind": "jump"}, extra=extra)

            # ---------------------------------------------------------- 8) backlit jog front visual
            if self.enabled("backlight"):
                bl_ctrl = qc.wrap_deg(self.lit_ctrl_yaw + 180.0)
                ayaw = self.view_yaw("front", bl_ctrl)
                steps = [{"keys": ["S"], "duration": 2.4}]
                self.run_sequence("backlit_jog_front", "Backlit normal jog front (S 2.4s)", "backlight", steps, pass_name="visual",
                                  ctrl_yaw=bl_ctrl, actor_yaw=ayaw, pre_roll=0.2, pre_samples=3, post_roll=0.7,
                                  sample_interval=0.06, settle=0.55,
                                  shots_window={"start": 0.45, "end": 2.2, "max": 5, "res": 800, "kind": "backlight"},
                                  extra={"keys": ["S"], "hold": 2.4, "view": "front", "lighting": "backlit", "scenarioLabel": "Backlit jog front view"})

            # ---------------------------------------------------------- 9) frame-rate caps: perf pass (separate) + gait pass + visual pair
            if self.enabled("fps"):
                caps = [30, 60, 0]
                for cap in caps:
                    r = self.console_cmd("t.MaxFPS %d" % cap)
                    self.console_changed = True
                    time.sleep(0.45)
                    rb = self.console_cmd("")
                    print("[FPS] cap=%s -> t.MaxFPS=%s" % (cap, rb.get("before")))
                    self.check("t.MaxFPS %d applied in-memory (verified by official console variable read)" % cap,
                               int(rb.get("before") if isinstance(rb.get("before"), (int, float)) else -1) == cap,
                               {"set": r, "readback": rb})
                    perf_meta = self.run_perf_pass("fps_cap%d" % cap, cap, hold=2.2, post=0.45)
                    # Gait trajectory pass under this cap (no screenshots)
                    ctrl = self.lit_ctrl_yaw
                    ayaw = self.view_yaw("back", ctrl)
                    self.run_sequence("fps_cap%d" % cap, "FPS cap %d gait metrics (W 2.8s)" % cap, "fps_gait",
                                      [{"keys": ["W"], "duration": 2.8}], pass_name="metrics_gait",
                                      ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.28, pre_samples=3, post_roll=1.25,
                                      sample_interval=0.05, settle=0.55,
                                      extra={"capFps": cap, "keys": ["W"], "hold": 2.8, "view": "back"})
                    # Short visual pair under this cap
                    self.run_sequence("fps_cap%d" % cap, "FPS cap %d visual pair (W 1.9s)" % cap, "fps_gait",
                                      [{"keys": ["W"], "duration": 1.9}], pass_name="visual",
                                      ctrl_yaw=ctrl, actor_yaw=ayaw, pre_roll=0.2, pre_samples=2, post_roll=0.55,
                                      sample_interval=0.06, settle=0.55,
                                      shots_window={"start": 0.5, "end": 1.76, "max": 2, "res": 800, "kind": "fps"},
                                      extra={"capFps": cap, "keys": ["W"], "hold": 1.9, "view": "back"})
                    time.sleep(0.15)

            # ---------------------------------------------------------- 10) restore runtime state & final visual state proof
            self.restore_all()
            self.teleport(actor_yaw=self.view_yaw("front", self.lit_ctrl_yaw), ctrl_yaw=self.lit_ctrl_yaw, pitch=-10.0, target_z=qc.DEFAULT_TARGET_Z, settle=0.8)
            self.capture("99_restored_default_hud_defaultcam", "restore", "visual", "restore", 1280)
            cam_end = self.camera_state()
            arm_start = float((self.audit.get("cameraAtStart") or {}).get("arm") or 740.0)
            self.check("Runtime restore: camera arm length back to start value",
                       abs(float(cam_end.get("arm") or 0.0) - arm_start) < 30.0,
                       {"startArm": arm_start, "endArm": cam_end.get("arm"), "endTargetOffset": cam_end.get("target_offset")})
            self.check("Runtime restore: TargetOffset Z=58 default, FOV 55, same view target",
                       abs(float((cam_end.get("target_offset") or [0, 0, 0])[2]) - 58.0) < 0.6
                       and abs(float(cam_end.get("camera_fov_prop") or 0.0) - 55.0) < 1.0
                       and cam_end.get("view_target") == (self.audit.get("cameraAtStart") or {}).get("view_target"),
                       {"targetOffset": cam_end.get("target_offset"), "fov": cam_end.get("camera_fov_prop"), "viewTarget": cam_end.get("view_target")})
            if self.console_original is not None:
                self.check("Runtime restore: t.MaxFPS back to original value", self.console_cmd("").get("before") == self.console_original,
                           {"original": self.console_original, "now": self.console_cmd("").get("before")})
            self.check("PIE still running under same resident editor PID", self.obs.is_pie_running() and int(self.obs.instance_meta.get("processId")) == self.expected_pid)
        except Exception as exc:
            self.internal_error = "%s: %s" % (type(exc).__name__, exc)
            print("[ERROR] " + self.internal_error, file=sys.stderr)
            try:
                self.restore_all(best_effort=True)
            except Exception as exc2:
                print("[ERROR] restore_all failed: %s" % exc2, file=sys.stderr)
            self.check("Capture completed without internal exception", False, self.internal_error)
        self.write_outputs()
        return 0 if not self.internal_error else 1

    def restore_all(self, best_effort: bool = False) -> None:
        """Restore all runtime-only state changed for QA (no files/config touched)."""
        try:
            if self.crouched_by_tool and self.actor is not None:
                self.press_keys(["C"], 0.08, note="emergency crouch OFF", seq="restore", pass_name="restore", sleep_after=0.45)
                self.crouched_by_tool = False
            if self.zoom_steps_applied > 0 and self.actor is not None:
                self.apply_scroll("MouseScrollDown", self.zoom_steps_applied, "restore", "zoom restore wheel")
                self.zoom_steps_applied = 0
            if self.obs is not None:
                self.restore_camera(qc.DEFAULT_TARGET_Z)
            if self.console_changed and self.console_original is not None and self.obs is not None:
                self.console_cmd("t.MaxFPS %d" % self.console_original)
                self.console_changed = False
            if self.hud_hidden_by_tool and self.actor is not None:
                self.press_keys(["H"], 0.08, note="show HUD restore", seq="restore", pass_name="restore", expect_handler=True, sleep_after=0.35)
                self.hud_hidden_by_tool = False
            time.sleep(0.8)
        except Exception as exc:
            if not best_effort:
                raise
            print("[WARN] restore_all partial: %s" % exc, file=sys.stderr)

    # ------------------------------------------------------------------ output writing
    def write_outputs(self) -> None:
        # pose CSV
        csv_path = self.out_dir / "pose_samples.csv"
        bone_cols = []
        for b in qc.BONE_ORDER:
            bone_cols += ["b_%s_x" % b, "b_%s_y" % b, "b_%s_z" % b]
        base_cols = ["seq", "pass", "wall", "t_rel", "wt", "x", "y", "z", "yaw", "vx", "vy", "vz", "speed2d", "fall", "crouch",
                     "caph", "anim", "cx", "cy", "cz", "cam_yaw", "cam_pitch", "fov", "gz", "gzl", "gzr"]
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh)
            wr.writerow(base_cols + bone_cols)
            for r in self.samples:
                row = [r.get(k) for k in base_cols]
                bones = r.get("bones") or {}
                for b in qc.BONE_ORDER:
                    p = bones.get(b)
                    if isinstance(p, (list, tuple)) and len(p) >= 3:
                        row += [p[0], p[1], p[2]]
                    else:
                        row += ["", "", ""]
                wr.writerow(row)
        # shots raw
        qc.json_dump(self.out_dir / "shots.json", {"shots": self.shots})
        # input events
        qc.json_dump(self.out_dir / "input_events.json", {"events": self.input_events})
        # perf samples raw
        qc.json_dump(self.out_dir / "perf_samples.json", {
            "passes": [{k: v for k, v in p.items() if k != "samples"} for p in self.perf_passes],
            "samples": self.perf_samples,
        })
        # log slice + hero events
        log_slice = self.read_log_slice()
        (self.logs_dir / "ThreeBody_session_slice.log").write_text(log_slice, encoding="utf-8")
        hero_lines = [ln for ln in log_slice.splitlines() if "ThreeBodyHeroNext:" in ln or "ThreeBodyHeroNext" in ln]
        # also include latest build block from full log (PIE may have loaded before our slice)
        try:
            full_txt = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        except Exception:
            full_txt = ""
        build_idx = full_txt.rfind("ThreeBodyHeroNext: HERO_BUILD")
        build_context = full_txt[max(0, full_txt.rfind("ThreeBodyHeroNext: HERO_LOAD_REQUEST", 0, build_idx if build_idx > 0 else len(full_txt))):][-12000:] if build_idx >= 0 else ""
        all_hero = full_txt.splitlines()
        last_build = max((i for i, ln in enumerate(all_hero) if "ThreeBodyHeroNext: HERO_BUILD" in ln), default=-1)
        session_hero_lines = [ln for ln in all_hero[last_build - 12 if last_build >= 0 else 0:] if "ThreeBodyHeroNext" in ln]
        gait_lines_all = [ln for ln in (log_slice + "\n" + "\n".join(session_hero_lines)).splitlines()
                          if ("HERO_GAIT " in ln or "HERO_GAIT_READY" in ln or "HERO_GAIT_FALLBACK" in ln)]
        gait_ready_ok = any(("HERO_GAIT_READY" in ln and "driver=abp" in ln) for ln in gait_lines_all)
        gait_fallback_seen = any("HERO_GAIT_FALLBACK" in ln for ln in gait_lines_all)
        gait_roles_seen = sorted(set(re.findall(r"HERO_GAIT driver=\w+ role=([a-z_]+)", "\n".join(gait_lines_all))))
        _gait_overlays = re.findall(r"HERO_GAIT driver=\w+ role=[a-z_]+ overlay=([a-z_]+)", "\n".join(gait_lines_all))
        gait_overlay_switches = sum(1 for _a, _b in zip(_gait_overlays, _gait_overlays[1:]) if _a != _b)
        log_summary = {
            "gaitReady": gait_ready_ok,
            "gaitFallback": gait_fallback_seen,
            "gaitRoles": gait_roles_seen,
            "gaitOverlayTransitions": gait_overlay_switches,
            "gaitLines": gait_lines_all[-40:],
            "sliceBytes": len(log_slice.encode("utf-8", "replace")),
            "sliceLines": len(log_slice.splitlines()),
            "heroLinesInSlice": len(hero_lines),
            "keysAnimInSlice": sorted(set(re.findall(r"HERO_ANIM key=([a-z]+)", log_slice))),
            "keysAnimInSession": sorted(set(re.findall(r"HERO_ANIM key=([a-z]+)", "\n".join(session_hero_lines)))),
            "noteAnimLog": "Current hero code logs HERO_ANIM only for the initial idle key (Update calls ApplyNativeAnimation(..., bLog=false)); runtime transitions log HERO_STATE, while actual playing single-node asset is sampled every snapshot via get_animation_asset().",
            "statesInSlice": sorted(set(re.findall(r"HERO_STATE key=([a-z]+)", log_slice))),
            "stateKeysInSlice": sorted(set(re.findall(r"HERO_STATE key=([a-z]+)", log_slice))),
            "crouchOn": "HERO_CROUCH on=1" in log_slice,
            "crouchOff": "HERO_CROUCH on=0" in log_slice,
            "animSwitchLines": [ln for ln in log_slice.splitlines() if "HERO_ANIM key=" in ln][-30:],
            "stateSwitchSamples": [ln for ln in log_slice.splitlines() if "HERO_STATE key=" in ln][-20:],
            "crouchLines": [ln for ln in log_slice.splitlines() if "HERO_CROUCH" in ln][-10:],
            "errorLines": [ln for ln in log_slice.splitlines() if "ThreeBodyHeroNext" in ln and any(k in ln for k in ("Error", "ERROR", "FAILED"))][-10:],
            "releaseLines": [ln for ln in log_slice.splitlines() if "HERO_RELEASE" in ln][-3:],
            "sessionHeroLines": session_hero_lines[-80:],
            "buildLogHasClothDisabled": "cloth_disabled=1" in "\n".join(session_hero_lines),
            "buildLogClothFlag": (int(_m.group(1)) if (_m := re.search(r"HERO_BUILD[^\n]*cloth_disabled=(\d+)", "\n".join(session_hero_lines))) else None),
            "buildLogHasGroomSimOff": "groom_sim=0" in "\n".join(session_hero_lines),
            "buildLogHasLodClamp": any("HERO_LOD" in ln for ln in session_hero_lines),
        }
        qc.json_dump(self.logs_dir / "hero_events.json", log_summary)
        # summary
        failed = [c for c in self.checks if not c["pass"]]
        summary = {
            "tool": "LocomotionQA", "toolVersion": qc.TOOL_VERSION, "tag": self.args.tag,
            "startedAt": self.started_at, "finishedAt": qc.iso_now(), "wallSeconds": round(time.time() - self.run_start_wall, 2),
            "editorPid": self.expected_pid, "engineVersion": (self.obs.instance_meta.get("engineVersion") if self.obs else None),
            "projectDirectory": (self.obs.instance_meta.get("projectDirectory") if self.obs else None),
            "pieWorldRef": self.ref, "qaCenter": [self.qa_x, self.qa_y], "outDir": str(self.out_dir),
            "onlyFilter": sorted(self.only) if self.only else None,
            "inputMethod": {
                "tool": "InputToolset.InputToolset.ApplyInput (official local editor MCP)",
                "kind": "official low-level legacy key/axis injection via ApplyInput; NOT physical mouse/keyboard events; no OS input or desktop windows touched",
                "concurrency": "2 official MCP sessions: actor (ApplyInput holds) + observer (pose sampling / viewport capture / GetFrameTimings)",
            },
            "cameraMethod": {
                "base": "default hero SpringArm + Camera follow camera (target 740 cm, FOV 55 game-driven, SocketOffset (0,42,0), CameraLag on, collision probe on)",
                "closeView": "2 real MouseScrollUp game-input steps move TargetZoomCm to ~490 cm; temporary runtime SpringArm TargetOffset Z=18 cm (restored to 58); FOV/lag/collision/rotation never overridden by tests except t.MaxFPS in-memory during fps phase",
                "framing": "HUD hidden with real H key for close frames; restored with H at end; final 1280x720 restore shot",
            },
            "runtimeRestores": self.runtime_changes,
            "appearanceAudit": self.audit, "cameraSetup": self.camera_setup,
            "sequences": self.runs, "perfPasses": [{k: v for k, v in p.items() if k != "samples"} for p in self.perf_passes],
            "screenshots": [{k: v for k, v in s.items()} for s in self.shots],
            "inputEventCount": len(self.input_events),
            "poseSampleCount": len(self.samples),
            "logs": log_summary,
            "checks": self.checks, "passed": len(self.checks) - len(failed), "failed": len(failed),
            "result": "PASS" if not failed else "FAIL", "internalError": self.internal_error,
        }
        qc.json_dump(self.out_dir / "summary.json", summary)
        print("[RESULT] capture checks: passed=%d failed=%d result=%s" % (summary["passed"], summary["failed"], summary["result"]))
        print("[OUT] %s" % self.out_dir)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="LocomotionQA baseline/replay capture & independent acceptance tool (official resident MCP only)")
    ap.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    ap.add_argument("--expected-pid", type=int, default=11876)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--center", default="%g,%g" % (qc.QA_CENTER[0], qc.QA_CENTER[1]), help="QA ground spot X,Y in world cm")
    ap.add_argument("--only", default="", help="comma list of phase ids for debugging (default: all)")
    ap.add_argument("--no-media", action="store_true", help="skip contact sheets / clips (analysis still runs)")
    ap.add_argument("--analyze-only", default="", help="offline: analyze an existing run directory")
    ap.add_argument("--compare", nargs=2, metavar=("BASELINE_DIR", "CANDIDATE_DIR"), default=None, help="offline: compare two run directories")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.center = tuple(float(x) for x in str(args.center).split(","))[:2]
        if len(args.center) != 2:
            raise ValueError("center needs X,Y")
    except Exception as exc:
        print("bad --center: %s" % exc, file=sys.stderr)
        return 2
    # Lazy import analysis module (same folder).
    import qa_analysis  # noqa: E402
    if args.analyze_only:
        return qa_analysis.analyze_cli(Path(args.analyze_only), make_media=not args.no_media)
    if args.compare:
        return qa_analysis.compare_cli(Path(args.compare[0]), Path(args.compare[1]))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out_dir) if args.out_dir else (qc.OUT_ROOT / ("%s_%s" % (args.tag, stamp)))
    runner = Runner(args, out_dir)
    rc = runner.run()
    try:
        qa_analysis.analyze_run(out_dir, make_media=not args.no_media)
    except Exception as exc:
        print("ANALYSIS FAILED: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1 if rc == 0 else rc
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
