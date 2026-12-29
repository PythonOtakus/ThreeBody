#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE A/B + performance acceptance for PortraitLight (official resident MCP only).

v2 (2026-12-22 in-PIE tuned):
  * Real same-camera A/B pairs with fixed exposure (A: pl.PortraitLight.Enable 0, B: 1).
  * Sub-region (face/clothes/hair) stats use the fill-changed character mask, so unchanged bright
    background inside a small ROI cannot masquerade as skin/cloth. Raw ROI stats are kept too.
  * Adds close-up A/B scenarios captured via a temporarily overridden hero CameraComponent
    absolute transform (BoFit-proven pattern, fully restored afterwards; no spawned actors):
    hero backlit face close-up, 3/4, side light, sunlit front, back cloth close-up,
    Wenwang / Bo close-ups, night backlit hero close-up.
  * 360 orbit captures A/B pairs at 8 angles to separate main-sun directionality from fill-light
    stability: checks readability, clipping, reflector intensity/stand-off stability and fill lift
    consistency (no camera-turn light pop).
  * Structural / channel isolation / logging / perf checks unchanged in spirit.

Assumes an already-running embedded Selected Viewport PIE on the expected resident editor PID
(started by the operator via Tools/ResidentReview/start_pie.py). Never starts/stops PIE,
never closes/restarts/kills processes, never launches standalone windows, never edits
Source/Config/Content. Only writes its output directory under Saved/ResidentReview/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT.parent
PROJECT_ROOT = next((p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists()),
                    SCRIPT.parents[2] if len(SCRIPT.parents) > 2 else SCRIPT_DIR)
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
sys.path.insert(0, str(SCRIPT_DIR))
import portrait_metrics as pm  # noqa: E402
from resident_mcp import (  # noqa: E402
    LOG_PATH, ResidentMcpClient, add_common_args, ensure_dir, extract_png_bytes,
    get_pie_world, iso_now,
)

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"

CFG_CANDIDATES = [
    PROJECT_ROOT / "Content/Data/threebody-portrait-light.json",
    PROJECT_ROOT / "Stage/Characters/PortraitLight/Content/Data/threebody-portrait-light.json",
]
CFG_PATH = next((p for p in CFG_CANDIDATES if p.exists()), CFG_CANDIDATES[-1])
CONFIG = json.loads(CFG_PATH.read_text(encoding="utf-8")) if CFG_PATH.exists() else {}
THRESHOLDS = CONFIG.get("review", {}).get("thresholds", {})

# Coordinates from Source/ThreeBody generated data and existing ResidentReview probes (UE cm).
TEST_SPOT = [-70400.0, 20400.0, 1200.73]
TEST_YAW = 0.0
COMPANION_VANTAGE = [-69584.0, 19788.0, 1265.0]
COMPANION_YAW = -36.87
COMPANION_BETWEEN = [-68950.0, 19750.0, 1200.0]
WOOD_PICKUPS = [(-49400.0, 9500.0, 2403.7), (-51500.0, 9100.0, 2294.9), (-49900.0, 7600.0, 2423.7)]
FIRE_VANTAGE = [-50600.0, 8400.0, 2420.0]
FIRE_YAW = 1.7
G_GUARD_VANTAGE = [66000.0, -14000.0, 3770.0]
G_GUARD_YAW = -128.0
# Camera control yaw (UE degrees) whose forward vector points toward the sun of each sky,
# derived from ThreeBodyWorldData::Skies[i].SunDir: ToSun_UE = (SunDirX, SunDirZ, SunDirY).
# Dusk (-0.77,-0.51) -> 213.52; Night (-0.30,-0.70) -> 246.80; Heat (-0.20,-0.26) -> 232.43;
# Blue (+0.36,-0.83) -> 293.44. Backlit camera = face the sun; sunlit camera = sun behind camera.
SUN_YAW = {"dusk": 213.52, "night": 246.80, "heat": 232.43, "blue": 293.44}


def wrap_yaw(deg: float) -> float:
    x = deg % 360.0
    return x if x <= 180.0 else x - 360.0


def actor_forward_right(yaw_deg: float):
    rad = math.radians(yaw_deg)
    fx, fy = math.cos(rad), math.sin(rad)
    rx, ry = -fy, fx
    return (fx, fy), (rx, ry)

ROIS = {
    "hero_near_front": {
        "char_roi": [575, 320, 730, 720], "ground_roi": [880, 480, 1160, 650],
        "world_roi": [40, 80, 330, 220],
        "face_roi": [626, 350, 666, 402], "clothes_roi": [598, 414, 708, 655],
        "hair_roi": [616, 328, 672, 358],
    },
    "hero_near_wide": {
        "char_roi": [535, 300, 760, 720], "ground_roi": [880, 480, 1160, 650],
        "world_roi": [40, 80, 330, 220],
    },
    "default_spawn": {
        "char_roi": [470, 340, 740, 710], "ground_roi": [880, 520, 1180, 650],
    },
    "trio": {
        "char_roi": [300, 180, 1000, 740], "ground_roi": [1040, 480, 1230, 650],
        "world_roi": [30, 60, 280, 190],
    },
    "campfire": {
        "char_roi": [430, 290, 680, 710], "ground_roi": [1010, 540, 1230, 680],
        "world_roi": [30, 70, 300, 200],
    },
    "guards_portal": {
        "char_roi": [0, 180, 760, 740], "ground_roi": [880, 470, 1180, 630],
        "world_roi": [30, 60, 300, 170],
    },
    # Close-up ROIs (camera distance ~155cm, FOV stays 55 because game Tick owns FOV; calibrated on 1280x772).
    "hero_close_front": {
        "char_roi": [250, 40, 1030, 740], "ground_roi": [1050, 570, 1270, 710],
        "face_roi": [572, 235, 702, 392], "clothes_roi": [420, 430, 940, 745],
        "hair_roi": [532, 130, 728, 232],
    },
    "hero_close_wide": {
        "char_roi": [220, 40, 1060, 740], "ground_roi": [1050, 570, 1270, 710],
    },
    "hero_close_back_cloth": {
        "char_roi": [280, 40, 1020, 740], "ground_roi": [1050, 570, 1270, 710],
    },
    "wenwang_close": {
        "char_roi": [230, 60, 1030, 740], "ground_roi": [1080, 580, 1270, 740],
        "face_roi": [550, 155, 735, 300], "clothes_roi": [360, 460, 980, 750],
    },
    "bo_close": {
        "char_roi": [320, 60, 1040, 740], "ground_roi": [1070, 580, 1270, 740],
        "face_roi": [520, 185, 640, 330], "clothes_roi": [480, 360, 860, 740],
    },
}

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
director = directors[0] if directors else None

def vec(v):
    return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
def prop(o, n, d=None):
    try:
        return o.get_editor_property(n)
    except Exception:
        return d
def channels_of(comp):
    lc = prop(comp, "lighting_channels")
    if lc is None:
        return {"ch0": None, "ch1": None, "ch2": None, "raw": None}
    def bit(idx):
        for k in ("b_channel%d" % idx, "channel%d" % idx, "bChannel%d" % idx, "b_channel_%d" % idx, "channel_%d" % idx):
            try:
                return bool(getattr(lc, k))
            except Exception:
                pass
        if isinstance(lc, dict):
            for k in ("bChannel%d" % idx, "b_channel%d" % idx, "channel%d" % idx):
                if k in lc:
                    return bool(lc[k])
        s = str(lc).lower().replace(" ", "")
        for k in ("bchannel%d" % idx, "channel%d" % idx):
            pos = s.find(k)
            if pos >= 0:
                seg = s[pos:pos+28]
                if "true" in seg or "=1" in seg or ":1" in seg:
                    return True
                if "false" in seg or "=0" in seg or ":0" in seg:
                    return False
        return None
    return {"ch0": bit(0), "ch1": bit(1), "ch2": bit(2), "raw": str(lc)}
def tags_of(comp):
    raw = prop(comp, "component_tags")
    out = []
    if raw:
        for t in raw:
            try:
                out.append(str(t))
            except Exception:
                out.append(repr(t))
    return out
def fwd_of(c):
    try:
        return vec(c.get_forward_vector())
    except Exception:
        return None
def color_of(comp):
    v = prop(comp, "light_color")
    if v is None:
        return None
    for rn, gn, bn in (("R", "G", "B"), ("r", "g", "b")):
        try:
            return [round(float(getattr(v, rn)), 4), round(float(getattr(v, gn)), 4), round(float(getattr(v, bn)), 4)]
        except Exception:
            pass
    return str(v)

# --- 3 PortraitLight components (quick) ---
lights = {}
for cls in (unreal.DirectionalLightComponent, unreal.PointLightComponent):
    for c in director.get_components_by_class(cls):
        n = c.get_name()
        if not n.startswith("PortraitLight_"):
            continue
        lights[n] = {
            "class": c.get_class().get_name(),
            "intensity": round(float(prop(c, "intensity", 0.0) or 0.0), 4),
            "channels": channels_of(c),
            "cast_shadows": prop(c, "cast_shadows"),
            "specular_scale": prop(c, "specular_scale"),
            "indirect_lighting_intensity": prop(c, "indirect_lighting_intensity"),
            "volumetric_scattering_intensity": prop(c, "volumetric_scattering_intensity"),
            "attenuation_radius": prop(c, "attenuation_radius"),
            "source_radius": prop(c, "source_radius"),
            "soft_source_radius": prop(c, "soft_source_radius"),
            "color": color_of(c),
            "loc": vec(c.get_world_location()),
            "forward": fwd_of(c),
        }

# --- actors / view ---
vt = pc.get_view_target() if hasattr(pc, "get_view_target") else None
preview_cams = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.CameraActor):
    tv = prop(a, "tags") or []
    if any("ThreeBodyGuardPass01Preview" in str(t) for t in tv):
        preview_cams.append(a.get_name())
bo_actor = None
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
    cn = a.get_class().get_name()
    if "BP_Bo_UE_Optimized_Low" in cn or "BP_Bo_UE_Optimized_Low" in a.get_name():
        bo_actor = a
        break
hl = hero.get_actor_location()
hr = hero.get_actor_rotation()
cam_comp = hero.get_component_by_class(unreal.CameraComponent)
cl = None
cr = None
if cam_comp is not None:
    try:
        cl = cam_comp.get_world_location()
    except Exception:
        cl = None
    try:
        cr = cam_comp.get_world_rotation()
    except Exception:
        cr = None
out = {
    "worldTimeSeconds": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    "heroLoc": vec(hl),
    "heroYaw": round(float(hr.yaw), 2),
    "cameraLoc": vec(cl) if cl else None,
    "cameraRot": [round(float(cr.pitch), 2), round(float(cr.yaw), 2), round(float(cr.roll), 2)] if cr else None,
    "viewTarget": vt.get_name() if vt else None,
    "guardPreviewActive": bool(vt and vt.get_name() in preview_cams),
    "previewCameras": preview_cams,
    "directorPresent": director is not None,
    "boPresent": bo_actor is not None,
    "lights": lights,
}

# --- detailed character-channel / world-channel audit (optional heavy scan) ---
if __DETAILED__:
    scene_comps = []
    seen = set()
    actors = [director, hero, bo_actor]
    for a in actors:
        if a is None:
            continue
        for c in a.get_components_by_class(unreal.SceneComponent):
            try:
                key = c.get_path_name()
            except Exception:
                key = id(c)
            if key in seen:
                continue
            seen.add(key)
            scene_comps.append(c)
    tagged = []
    bad = []
    by_group = {"hero": 0, "bo": 0, "director_other": 0}
    samples = {}
    for c in scene_comps:
        tags = tags_of(c)
        if "PortraitLightCharacter" not in tags:
            continue
        ch = channels_of(c)
        n = c.get_name()
        cls = c.get_class().get_name()
        owner = "None"
        try:
            o = c.get_owner()
            if o is not None:
                owner = o.get_name()
        except Exception:
            pass
        rec = {"name": n, "class": cls, "owner": owner, "channels": {k: ch[k] for k in ("ch0", "ch1", "ch2")}}
        tagged.append(rec)
        if ch["ch0"] is True and ch["ch1"] is True and ch["ch2"] is False:
            pass
        else:
            bad.append(rec)
        grp = "hero" if (hero is not None and owner == hero.get_name()) else ("bo" if (bo_actor is not None and owner == bo_actor.get_name()) else "director_other")
        by_group[grp] = by_group.get(grp, 0) + 1
        samples.setdefault(grp, [])
        if len(samples[grp]) < 12:
            samples[grp].append("%s:%s" % (cls, n))
    world_ch1 = []
    world_checked = 0
    for c in scene_comps:
        try:
            owner_ok = (director is not None and c.get_owner() == director)
        except Exception:
            owner_ok = False
        if not owner_ok:
            continue
        tags = tags_of(c)
        if "PortraitLightCharacter" in tags:
            continue
        cls = c.get_class().get_name()
        if cls not in ("StaticMeshComponent", "ProceduralMeshComponent", "InstancedStaticMeshComponent"):
            continue
        world_checked += 1
        ch = channels_of(c)
        if ch["ch1"] is True:
            world_ch1.append({"name": c.get_name(), "class": cls, "channels": ch})
            if len(world_ch1) >= 12:
                break
    out["audit"] = {
        "taggedCount": len(tagged),
        "taggedGoodCount": len(tagged) - len(bad),
        "taggedBad": bad[:12],
        "byGroup": by_group,
        "samples": samples,
        "worldPrimitivesChecked": world_checked,
        "worldChannel1Violations": world_ch1,
    }

json.dumps(out, ensure_ascii=False)
'''

_LIGHTS_ONLY = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)
d = d[0] if d else None
def prop(o, n, default=None):
    try:
        return o.get_editor_property(n)
    except Exception:
        return default
out = {"lights": {}}
if d is not None:
    for cls in (unreal.DirectionalLightComponent, unreal.PointLightComponent):
        for c in d.get_components_by_class(cls):
            n = c.get_name()
            if n.startswith("PortraitLight_"):
                loc = c.get_world_location()
                fwd = c.get_forward_vector()
                out["lights"][n] = {"intensity": round(float(prop(c, "intensity", 0.0) or 0.0), 4),
                                    "loc": [round(float(loc.x), 1), round(float(loc.y), 1), round(float(loc.z), 1)],
                                    "forward": [round(float(fwd.x), 4), round(float(fwd.y), 4), round(float(fwd.z), 4)]}
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
out["heroLoc"] = [round(float(hero.get_actor_location().x), 1), round(float(hero.get_actor_location().y), 1), round(float(hero.get_actor_location().z), 1)] if hero else None
json.dumps(out)
'''

_FIGURE_ROOTS = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)
d = d[0] if d else None
out = {}
if d is not None:
    for c in d.get_components_by_class(unreal.SceneComponent):
        try:
            tags = [str(t) for t in (c.get_editor_property("component_tags") or [])]
        except Exception:
            tags = []
        if "PortraitLightFigureRoot" not in tags:
            continue
        key = None
        if "PortraitLightFigure_0" in tags:
            key = "wenwang"
        elif "PortraitLightFigure_1" in tags:
            key = "bo"
        if key is None:
            continue
        loc = c.get_world_location()
        rot = c.get_world_rotation()
        out[key] = {"loc": [float(loc.x), float(loc.y), float(loc.z)], "yaw": float(rot.yaw), "name": c.get_name()}
json.dumps(out)
'''

_TELEPORT = r'''
import unreal, json
def hit_ground_z(world, x_cm, y_cm):
    start = unreal.Vector(x=x_cm, y=y_cm, z=60000.0)
    end = unreal.Vector(x=x_cm, y=y_cm, z=-5000.0)
    hit = unreal.SystemLibrary.line_trace_single(world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, [], unreal.DrawDebugTrace.NONE, True)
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

_SET_ABS_CAM = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
cam = hero.get_component_by_class(unreal.CameraComponent)
def getv(obj, name):
    try:
        return obj.get_editor_property(name)
    except Exception:
        return getattr(obj, name)
def vec3(v):
    return [float(v.x), float(v.y), float(v.z)]
lx, ly, lz, tx, ty, tz = __ARGS__
dx, dy, dz = tx - lx, ty - ly, tz - lz
yaw = math.degrees(math.atan2(dy, dx))
pitch = math.degrees(math.atan2(dz, math.hypot(dx, dy)))
rel_loc = vec3(getv(cam, "relative_location"))
rel_rot = getv(cam, "relative_rotation")
orig = {
    "rel_loc": rel_loc,
    "rel_rot": [float(rel_rot.pitch), float(rel_rot.yaw), float(rel_rot.roll)],
    "abs_loc": bool(getv(cam, "absolute_location")),
    "abs_rot": bool(getv(cam, "absolute_rotation")),
    "abs_scale": bool(getv(cam, "absolute_scale")),
}
cam.set_absolute(True, True, False)
cam.set_world_location_and_rotation(unreal.Vector(x=lx, y=ly, z=lz),
                                    unreal.Rotator(pitch=pitch, yaw=yaw, roll=0.0), False, True)
json.dumps({"ok": True, "orig": orig, "loc": [lx, ly, lz], "yaw": round(yaw, 2), "pitch": round(pitch, 2)})
'''

_RESTORE_ABS_CAM = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
cam = hero.get_component_by_class(unreal.CameraComponent)
orig = __ORIG__
cam.set_absolute(bool(orig["abs_loc"]), bool(orig["abs_rot"]), bool(orig["abs_scale"]))
rl = orig["rel_loc"]
rr = orig["rel_rot"]
cam.set_relative_location_and_rotation(
    unreal.Vector(x=rl[0], y=rl[1], z=rl[2]),
    unreal.Rotator(pitch=rr[0], yaw=rr[1], roll=rr[2]), False, True)
json.dumps({"ok": True})
'''

_MOVE_ABS = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
tx, ty, tz, ayaw, vyaw, pitch = __ARGS__
h.set_actor_location(unreal.Vector(x=tx, y=ty, z=tz), False, True)
h.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=ayaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=vyaw, roll=0.0))
json.dumps({"ok": True})
'''

_SET_CVAR = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
unreal.SystemLibrary.execute_console_command(w, "pl.PortraitLight.Enable __VAL__")
json.dumps({"ok": True})
'''

_SET_CTRL_ROT = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
pc.set_control_rotation(unreal.Rotator(pitch=__PITCH__, yaw=__YAW__, roll=0.0))
json.dumps({"ok": True})
'''

_SET_BO_PLAY_RATE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
rate = __RATE__
names = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
    if "BP_Bo" in a.get_class().get_name():
        for s in a.get_components_by_class(unreal.SkeletalMeshComponent):
            try:
                s.set_play_rate(float(rate))
                names.append(s.get_name())
            except Exception:
                pass
json.dumps({"ok": True, "rate": rate, "components": names})
'''

_RESTORE_CAMERA = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
sa = hero.get_component_by_class(unreal.SpringArmComponent) if hero else None
if sa is not None:
    for name, value in (("target_arm_length", 740.0), ("do_collision_test", True), ("enable_camera_lag", True),
                        ("socket_offset", unreal.Vector(x=0.0, y=42.0, z=0.0)),
                        ("target_offset", unreal.Vector(x=0.0, y=0.0, z=58.0)),
                        ("use_pawn_control_rotation", True), ("camera_lag_speed", 9.0)):
        try:
            sa.set_editor_property(name, value)
        except Exception:
            pass
cam = hero.get_component_by_class(unreal.CameraComponent) if hero else None
if cam is not None:
    try:
        cam.set_editor_property("field_of_view", 55.0)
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
    def __init__(self, client: ResidentMcpClient, out_dir: Path, ref: str, samples: int, interval: float,
                 skip_campfire: bool) -> None:
        self.c = client
        self.out = ensure_dir(out_dir)
        self.shots = ensure_dir(out_dir / "screenshots")
        self.ref = ref
        self.samples = max(1, int(samples))
        self.interval = float(interval)
        self.skip_campfire = bool(skip_campfire)
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        self.hud_hidden = False
        self.cvar_state = 1
        self.abs_orig: Optional[Dict[str, Any]] = None
        self.abs_active = False
        self.summary: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "portrait_light_review",
            "toolVersion": "v2-masked-rois-closeups-orbit-ab",
            "editorPid": int(client.instance_meta.get("processId")),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieWorld": ref,
            "configPath": str(CFG_PATH),
            "thresholds": THRESHOLDS,
            "checks": [],
            "pairs": [],
            "screenshots": [],
            "phases": {},
        }

    def check(self, name: str, cond: bool, detail: Any = "") -> bool:
        self.summary["checks"].append({"name": name, "pass": bool(cond), "detail": detail})
        print(("[PASS] " if cond else "[FAIL] ") + name + ((" | " + str(detail)) if detail != "" else ""))
        return bool(cond)

    def log_text(self, from_start: bool = True) -> str:
        try:
            data = LOG_PATH.read_bytes()
        except Exception:
            return ""
        start = self.log_start if from_start and 0 <= self.log_start <= len(data) else 0
        return data[start:].decode("utf-8", "replace")

    def pie_log_text(self) -> str:
        """Current PIE PortraitLight log slice starting at the most recent PL_BUILD."""
        try:
            text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        idx = text.rfind("ThreeBodyPortraitLight: PL_BUILD")
        return text[idx:] if idx >= 0 else ""

    def exec_py(self, code: str) -> Any:
        res = self.c.execute_python(code)
        return py_from_result(res)

    def call_retry(self, fn, attempts: int = 20, delay: float = 0.3) -> Any:
        last = None
        for _ in range(attempts):
            try:
                return fn()
            except Exception as exc:
                last = exc
                time.sleep(delay)
        raise RuntimeError(f"retry failed: {last}")

    def inspect(self, detailed: bool = False) -> Dict[str, Any]:
        code = _INSPECT.replace("__DETAILED__", "True" if detailed else "False")
        return py_from_result(self.call_retry(lambda: self.exec_py(code))) or {}

    def lights_state(self) -> Dict[str, Any]:
        return py_from_result(self.call_retry(lambda: self.exec_py(_LIGHTS_ONLY))) or {}

    def figure_roots(self) -> Dict[str, Any]:
        return py_from_result(self.call_retry(lambda: self.exec_py(_FIGURE_ROOTS))) or {}

    def press(self, keys: Any, hold: float = 0.08) -> Any:
        names = [keys] if isinstance(keys, str) else list(keys)
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in names]
        return self.call_retry(lambda: self.c.apply_input(entries, duration=hold, world_ref=self.ref))

    def capture(self, filename: str) -> Dict[str, Any]:
        raw = self.call_retry(lambda: self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280,
        }))
        png = extract_png_bytes(raw)
        path = self.shots / filename
        path.write_bytes(png)
        info = {
            "file": filename, "path": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest(),
            "pngWidth": int.from_bytes(png[16:20], "big") if len(png) > 24 else None,
            "pngHeight": int.from_bytes(png[20:24], "big") if len(png) > 24 else None,
        }
        self.summary["screenshots"].append(info)
        print(f"[SHOT] {filename} ({len(png)} B)")
        return info

    def teleport(self, x: float, y: float, actor_yaw: float, ctrl_yaw: float, pitch: float = -8.0,
                 arm: float = 400.0, fov: float = 55.0, target_z: float = 58.0, fallback: float = 1200.0,
                 settle: float = 0.8) -> Any:
        args = (float(x), float(y), float(actor_yaw), float(ctrl_yaw), float(pitch), float(arm), float(fov), float(target_z))
        code = _TELEPORT.replace("__ARGS__", repr(args)).replace("__FALLBACK__", repr(float(fallback)))
        res = self.exec_py(code)
        time.sleep(settle)
        return res

    def set_cam(self, actor_yaw: float, ctrl_yaw: float, pitch: float, arm: float, fov: float = 55.0,
                target_z: float = 58.0, settle: float = 0.75) -> Any:
        args = (float(actor_yaw), float(ctrl_yaw), float(pitch), float(arm), float(fov), float(target_z))
        res = self.exec_py(_SET_CAM.replace("__ARGS__", repr(args)))
        time.sleep(settle)
        return res

    def set_abs_cam(self, loc: Any, target: Any, settle: float = 0.45) -> Any:
        args = tuple(float(v) for v in (*loc, *target))
        res = self.exec_py(_SET_ABS_CAM.replace("__ARGS__", repr(args)))
        if self.abs_orig is None and isinstance(res, dict) and res.get("orig"):
            self.abs_orig = res["orig"]
        self.abs_active = True
        time.sleep(settle)
        return res

    def restore_abs_cam(self) -> None:
        if self.abs_orig is not None:
            try:
                self.exec_py(_RESTORE_ABS_CAM.replace("__ORIG__", repr(self.abs_orig)))
            except Exception as exc:
                print(f"[WARN] restore_abs_cam failed: {exc}")
            self.abs_orig = None
        self.abs_active = False
        time.sleep(0.35)

    def move_abs(self, x: float, y: float, z: float, actor_yaw: float, ctrl_yaw: Any = None, pitch: float = -10.0,
                 settle: float = 0.8) -> Any:
        vyaw = actor_yaw if ctrl_yaw is None else float(ctrl_yaw)
        args = (float(x), float(y), float(z), float(actor_yaw), float(vyaw), float(pitch))
        res = self.exec_py(_MOVE_ABS.replace("__ARGS__", repr(args)))
        time.sleep(settle)
        return res

    def set_cvar(self, value: int) -> None:
        self.exec_py(_SET_CVAR.replace("__VAL__", str(int(value))))
        self.cvar_state = int(value)
        time.sleep(0.15)

    def light_intensity_map(self) -> Dict[str, float]:
        st = self.lights_state().get("lights", {})
        return {k: float(v.get("intensity", 0.0)) for k, v in st.items()}

    def wait_lights_off(self, timeout: float = 8.0) -> bool:
        start = time.time()
        while time.time() - start < timeout:
            m = self.light_intensity_map()
            if m and max(m.values()) < 0.5:
                return True
            time.sleep(0.2)
        return False

    def wait_lights_on(self, timeout: float = 8.0) -> bool:
        start = time.time()
        prev: Optional[Dict[str, float]] = None
        while time.time() - start < timeout:
            m = self.light_intensity_map()
            refl = max([v for k, v in m.items() if "Reflector" in k] or [0.0])
            amb = sum(v for k, v in m.items() if "SkyWrap" in k or "GroundBounce" in k)
            stable = False
            if prev is not None and set(prev.keys()) == set(m.keys()):
                stable = all(abs(m[k] - prev[k]) <= max(0.5, abs(m[k]) * 0.015) for k in m)
            if refl > 20.0 and amb > 0.02 and stable:
                return True
            prev = m
            time.sleep(0.2)
        return False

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

    def wait_log(self, needle: str, timeout: float = 10.0, after_marker: int = 0) -> bool:
        start = time.time()
        while time.time() - start < timeout:
            text = self.log_text()[after_marker:]
            if needle in text:
                return True
            time.sleep(0.2)
        return False

    def sample_timings(self, label: str) -> Dict[str, Any]:
        rows = []
        fields = ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs")
        for idx in range(self.samples):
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
        stats: Dict[str, Any] = {}
        for field in fields:
            stats[field] = percentiles([float(r[field]) for r in rows if r.get(field) is not None])
        stats["label"] = label
        stats["samples"] = rows
        fr_vals = [float(r["frameMs"]) for r in rows if r.get("frameMs") is not None]
        if fr_vals:
            p50 = stats["frameMs"]["p50"]
            stats["frameOutliersGtP50Plus3ms"] = sum(1 for v in fr_vals if v > p50 + 3.0)
        self.summary["phases"].setdefault("timings", {})[label] = stats
        print(f"[PERF] {label}: frame mean {stats['frameMs']['mean']} p50 {stats['frameMs']['p50']} p95 {stats['frameMs']['p95']} ms | GPU p95 {stats['gpuMs']['p95']} ms | outliers>p50+3ms={stats.get('frameOutliersGtP50Plus3ms')}")
        return stats

    def perf_pair(self, site: str) -> None:
        self.set_cvar(0)
        ok_off = self.wait_lights_off()
        self.sample_timings(f"{site}_off")
        self.set_cvar(1)
        ok_on = self.wait_lights_on()
        self.sample_timings(f"{site}_on")
        self.check(f"perf {site}: cvar A/B states reached (off={ok_off}, on={ok_on})", ok_off and ok_on)
        timings = self.summary["phases"]["timings"]
        off, on = timings[f"{site}_off"], timings[f"{site}_on"]
        dframe = on["frameMs"]["p95"] - off["frameMs"]["p95"]
        dgpu = on["gpuMs"]["p95"] - off["gpuMs"]["p95"]
        self.check(f"perf {site}: frame p95 delta bounded",
                   dframe <= float(THRESHOLDS.get("perf_frame_p95_delta_ms_max", 1.5)),
                   {"frame_p95_off": off["frameMs"]["p95"], "frame_p95_on": on["frameMs"]["p95"], "delta_ms": round(dframe, 3),
                    "frame_p50_delta_ms": round(on["frameMs"]["p50"] - off["frameMs"]["p50"], 3),
                    "outliers_off": off.get("frameOutliersGtP50Plus3ms"), "outliers_on": on.get("frameOutliersGtP50Plus3ms"),
                    "samples": self.samples})
        self.check(f"perf {site}: GPU p95 delta bounded",
                   dgpu <= float(THRESHOLDS.get("perf_gpu_p95_delta_ms_max", 0.8)),
                   {"gpu_p95_off": off["gpuMs"]["p95"], "gpu_p95_on": on["gpuMs"]["p95"], "delta_ms": round(dgpu, 3)})

    def capture_ab(self, scenario: str, kind: str, prefix: str, rois: Dict[str, Any]) -> None:
        self.set_cvar(0)
        ok_off = self.wait_lights_off()
        time.sleep(0.2)
        a_name = f"{prefix}_A_off.png"
        self.capture(a_name)
        self.set_cvar(1)
        ok_on = self.wait_lights_on()
        time.sleep(0.25)
        b_name = f"{prefix}_B_on.png"
        self.capture(b_name)
        self.check(f"{scenario}: A/B light states settled", ok_off and ok_on, {"off": ok_off, "on": ok_on})
        a_path = self.shots / a_name
        b_path = self.shots / b_name
        analysis = pm.compare_ab(a_path, b_path, rois["char_roi"], rois["ground_roi"],
                                 rois.get("world_roi"), rois.get("face_roi"), rois.get("clothes_roi"),
                                 rois.get("hair_roi"))
        checks = pm.evaluate_ab_checks(scenario, kind, analysis, THRESHOLDS)
        for c in checks:
            self.check(c["name"], c["pass"], c.get("detail"))
        pair = {
            "scenario": scenario, "kind": kind, "a_file": f"screenshots/{a_name}", "b_file": f"screenshots/{b_name}",
            "rois": rois, "analysis": analysis, "checks": checks,
            "camera": self.inspect(detailed=False).get("cameraLoc"),
            "lightsOn": self.lights_state(),
        }
        self.summary["pairs"].append(pair)

    def ignite_campfire(self) -> bool:
        handled = []
        for idx, (wx, wz, gz) in enumerate(WOOD_PICKUPS):
            self.move_abs(wx - 60.0, wz - 30.0, gz + 105.0, 0.0, 0.0, -12.0, settle=0.75)
            handled.append(self.press("E", 0.08))
            time.sleep(0.35)
        self.move_abs(*FIRE_VANTAGE[:2], FIRE_VANTAGE[2] + 92.0, FIRE_YAW, FIRE_YAW, -10.0, settle=0.9)
        for _ in range(3):
            handled.append(self.press("E", 0.08))
            time.sleep(0.8)
        time.sleep(0.8)
        logs = self.log_text()
        lit = ("CAMPFIRE_STATE fire=0 lit=1" in logs) or ("营火重新燃起" in logs) or ("营火已燃" in logs)
        self.check("campfire lit via real E gameplay inputs (wood x3 + strike x3)", lit,
                   {"handledTicks": [h.get("handledTicks") if isinstance(h, dict) else None for h in handled]})
        return lit

    def press_T_and_wait(self, expected_sky: str) -> bool:
        marker = len(self.log_text())
        self.press("T", 0.08)
        ok = self.wait_log(f"PL_SKY sky={expected_sky}", timeout=6.0, after_marker=marker)
        self.check(f"sky cycled via real T key -> {expected_sky}", ok)
        time.sleep(0.5)  # profile/fade settle
        return ok

    def orbit_360(self, yaw: float) -> None:
        """8-angle orbit with same-camera A/B pairs to isolate fill stability from main sun directionality."""
        orbit_char = [560, 310, 740, 720]
        orbit_ground = [880, 480, 1160, 650]
        orbit_world = [40, 80, 330, 220]
        rows = []
        for idx, ang in enumerate(range(0, 360, 45)):
            self.set_cam(yaw, yaw + float(ang), -4.0, 160.0, 42.0, 74.0, 0.9)
            self.set_cvar(0)
            ok_off = self.wait_lights_off()
            time.sleep(0.15)
            a_name = f"07_orbit_{ang:03d}_A_off.png"
            self.capture(a_name)
            self.set_cvar(1)
            ok_on = self.wait_lights_on()
            time.sleep(0.2)
            b_name = f"07_orbit_{ang:03d}_B_on.png"
            self.capture(b_name)
            analysis = pm.compare_ab(self.shots / a_name, self.shots / b_name, orbit_char, orbit_ground, orbit_world)
            ch = analysis.get("character", {}) if analysis.get("ok") else {}
            ls = self.lights_state()
            lights = ls.get("lights", {})
            hero_loc = ls.get("heroLoc")
            refl = next((v for k, v in lights.items() if "Reflector" in k), {})
            rloc = refl.get("loc")
            rdist = None
            if rloc and hero_loc:
                rdist = round(math.sqrt(sum((float(rloc[i]) - float(hero_loc[i])) ** 2 for i in range(3))), 2)
            rows.append({
                "angle": ang, "a_file": a_name, "b_file": b_name,
                "settled": bool(ok_off and ok_on),
                "changed_pixels": analysis.get("changed_pixels"),
                "A_p50": ch.get("A_luma_p50"), "B_p50": ch.get("B_luma_p50"),
                "B_p90": ch.get("B_luma_p90"), "B_ge_245": ch.get("B_frac_ge_245"),
                "lift": ch.get("median_lift"), "tint": ch.get("added_tint"),
                "ground_median_delta": (analysis.get("ground") or {}).get("median_delta"),
                "lights": {k: {"intensity": v.get("intensity"), "loc": v.get("loc")} for k, v in lights.items()},
                "reflectorDistCm": rdist,
            })
        self.summary["phases"]["orbit360"] = rows
        p50s = [float(r["B_p50"] or 0.0) for r in rows]
        lifts = [float(r["lift"] or 0.0) for r in rows]
        refl_vals = [float(r["lights"].get("PortraitLight_Reflector", {}).get("intensity") or 0.0) for r in rows]
        rdist_vals = [float(r["reflectorDistCm"]) for r in rows if r.get("reflectorDistCm") is not None]
        refl_spread = (max(refl_vals) - min(refl_vals)) / max(1.0, sum(refl_vals) / max(1, len(refl_vals)))
        steps_lift = [abs(lifts[i + 1] - lifts[i]) for i in range(len(lifts) - 1)] + [abs(lifts[0] - lifts[-1])]
        rdist_spread = (max(rdist_vals) - min(rdist_vals)) if rdist_vals else 999.0
        orbit_min = float(THRESHOLDS.get("day_character_median_min", 24.0))
        orbit_max = float(THRESHOLDS.get("backlit_face_median_max", 170.0))
        self.check("360 orbit: character readable in every direction (same-camera B)",
                   min(p50s) >= orbit_min and max(p50s) <= orbit_max,
                   {"B_p50_per_angle": p50s, "band": [orbit_min, orbit_max]})
        self.check("360 orbit: no clipping in any direction",
                   all(float(r.get("B_ge_245") or 0.0) <= float(THRESHOLDS["character_clip_band_245_frac_max"]) for r in rows),
                   {"B_ge_245_per_angle": [r.get("B_ge_245") for r in rows]})
        # Reflector intensity is intentionally sun-facing modulated; check it stays bounded and active
        # while the continuous turn sweep below verifies smooth follow (no sudden jump).
        refl_ok = (min(refl_vals) > 20.0
                   and max(refl_vals) <= float(CONFIG.get("skies", {}).get("dusk", {}).get("local_intensity", 3000.0)) * 1.05)
        self.check("360 orbit: reflector intensity bounded and active (sun-aware modulation; smoothness in turn sweep)",
                   refl_ok,
                   {"reflector_intensity_per_angle": [round(x, 1) for x in refl_vals],
                    "min": round(min(refl_vals), 2), "max": round(max(refl_vals), 2)})
        self.check("360 orbit: reflector stand-off distance constant to hero (no positional jump)",
                   rdist_spread <= float(THRESHOLDS.get("orbit_reflector_distance_spread_cm_max", 3.0)),
                   {"distance_per_angle_cm": rdist_vals, "spread_cm": round(rdist_spread, 3)})
        backlit_rows = [r for r in rows if float(r.get("A_p50") or 0.0) < 10.0]
        self.check("360 orbit: fill active in backlit views and present in other views (sun-aware, no wash)",
                   len(backlit_rows) >= 2
                   and all(float(r.get("lift") or 0.0) >= float(THRESHOLDS.get("backlit_min_lift_delta", 12.0)) for r in backlit_rows)
                   and min(lifts) >= float(THRESHOLDS.get("orbit_fill_lift_min", 0.5)),
                   {"lift_per_angle": lifts, "backlit_angles": [r["angle"] for r in backlit_rows],
                    "backlit_min_lift": round(min([float(r.get("lift") or 0.0) for r in backlit_rows] or [0.0]), 2),
                    "other_min_lift": round(min(lifts), 2)})
        self.check("360 orbit: all A/B pairs settled + ground isolation",
                   all(r["settled"] and abs(float(r.get("ground_median_delta") or 0.0)) <= 1.0 for r in rows),
                   {"ground_deltas": [r.get("ground_median_delta") for r in rows]})

    def turn_sweep(self, actor_yaw: float) -> None:
        """Continuous 360-degree camera turn with lights on: verify reflector intensity/stand-off and
        light direction follow smoothly (no sudden jump when the camera turns)."""
        self.set_cvar(1)
        self.wait_lights_on()
        rows = []
        steps = 32
        last = None
        for i in range(steps + 1):
            ctrl = actor_yaw + 360.0 * i / steps
            code = _SET_CTRL_ROT.replace("__PITCH__", "-4.0").replace("__YAW__", repr(float(ctrl)))
            self.exec_py(code)
            time.sleep(0.09)
            st = self.lights_state()
            lights = st.get("lights", {})
            hero = st.get("heroLoc")
            t = time.time()
            refl = lights.get("PortraitLight_Reflector", {})
            rloc = refl.get("loc")
            rdist = None
            if rloc and hero:
                rdist = round(math.sqrt(sum((float(rloc[k]) - float(hero[k])) ** 2 for k in range(3))), 2)
            row = {
                "step": i, "ctrl_yaw": round(ctrl % 360.0, 2), "wall": round(t, 3),
                "intensity": round(float(refl.get("intensity") or 0.0), 2),
                "sky": round(float((lights.get("PortraitLight_SkyWrap") or {}).get("intensity") or 0.0), 4),
                "bounce": round(float((lights.get("PortraitLight_GroundBounce") or {}).get("intensity") or 0.0), 4),
                "reflectorDistCm": rdist,
                "sky_fwd": (lights.get("PortraitLight_SkyWrap") or {}).get("forward"),
                "bounce_fwd": (lights.get("PortraitLight_GroundBounce") or {}).get("forward"),
            }
            if last is not None:
                dt = max(0.02, t - last["wall"])
                row["dt"] = round(dt, 3)
                row["intensityRelStep"] = round(abs(row["intensity"] - last["intensity"]) / max(1.0, max(row["intensity"], last["intensity"])), 4)
                def ang(a, b):
                    if not a or not b:
                        return None
                    dot = sum(float(a[k]) * float(b[k]) for k in range(3))
                    return round(math.degrees(math.acos(max(-1.0, min(1.0, dot)))), 2)
                row["skyFwdStepDeg"] = ang(row["sky_fwd"], last["sky_fwd"])
                row["bounceFwdStepDeg"] = ang(row["bounce_fwd"], last["bounce_fwd"])
            rows.append(row)
            last = row
        self.summary["phases"]["turnSweep"] = rows
        rel_steps = [float(r["intensityRelStep"]) for r in rows if "intensityRelStep" in r]
        rel_rates = [float(r["intensityRelStep"]) / max(0.02, float(r.get("dt", 0.1))) for r in rows if "intensityRelStep" in r]
        pos_steps = [abs(float(rows[i]["reflectorDistCm"]) - float(rows[i - 1]["reflectorDistCm"])) for i in range(1, len(rows))
                     if rows[i].get("reflectorDistCm") is not None and rows[i - 1].get("reflectorDistCm") is not None]
        dir_steps = [max(float(r.get("skyFwdStepDeg") or 0.0), float(r.get("bounceFwdStepDeg") or 0.0)) for r in rows if r.get("skyFwdStepDeg") is not None]
        rint = [float(r["intensity"]) for r in rows]
        # Smooth follow: code uses 3.2/s exponential follow for sun-aware fill and 3.2/s for ambient
        # direction; 32 samples over a 360 turn => relative change per second must stay near that rate
        # (no teleport/step discontinuity), and reflector position must never jump.
        self.check("turn sweep: reflector intensity follows smoothly (no sudden jump)",
                   max(rel_rates) <= float(THRESHOLDS.get("turn_sweep_intensity_rel_rate_max", 4.0))
                   and max(rel_steps) <= float(THRESHOLDS.get("turn_sweep_intensity_rel_step_max", 0.45))
                   and min(rint) > 20.0,
                   {"max_rel_rate_per_s": round(max(rel_rates), 3), "max_rel_step": round(max(rel_steps), 4),
                    "min_intensity": round(min(rint), 2), "max_intensity": round(max(rint), 2), "samples": len(rows)})
        self.check("turn sweep: reflector stand-off constant through 360 turn",
                   max(pos_steps) <= float(THRESHOLDS.get("turn_sweep_reflector_pos_step_cm_max", 2.5)),
                   {"max_step_cm": round(max(pos_steps), 3)})
        self.check("turn sweep: fill light directions rotate smoothly",
                   max(dir_steps) <= float(THRESHOLDS.get("turn_sweep_direction_step_deg_max", 24.0)),
                   {"max_direction_step_deg": round(max(dir_steps), 2), "samples": len(dir_steps)})

    def run(self) -> int:
        # ---------------- wait for world / hero / guards-ready PortraitLight build ----------------
        def portrait_ready() -> bool:
            plog = self.pie_log_text()
            if "PL_ACTIVE" not in plog:
                return False
            import re as _re
            for ln in plog.splitlines():
                if "PL_TAGGED" in ln:
                    mh = _re.search(r"hero=(\d+)", ln)
                    if mh and int(mh.group(1)) >= 4:
                        return True
            return False

        ok_ready, wait_s, _ = self.wait_until(portrait_ready, timeout=95.0, step=0.5)
        print(f"[INFO] PortraitLight active + hero tagged wait={wait_s}s ok={ok_ready}")
        logs = self.pie_log_text()
        st0 = self.inspect(detailed=True)
        self.summary["phases"]["initial"] = st0
        self.summary["phases"]["logs_initial"] = [ln for ln in logs.splitlines() if "ThreeBodyPortraitLight" in ln][-40:]
        self.check("editor PID expected", int(self.c.instance_meta.get("processId")) == int(self.c.expected_pid))
        self.check("PortraitLight build/active/hero-tagged logs present",
                   ok_ready and "PL_BUILD" in logs and "channel=1" in logs and "shadows=0" in logs and "PL_ACTIVE" in logs,
                   {"waitSeconds": wait_s})
        lights = st0.get("lights", {})
        expected_lights = {"PortraitLight_SkyWrap", "PortraitLight_GroundBounce", "PortraitLight_Reflector"}
        self.check("three PortraitLight components exist", expected_lights.issubset(set(lights.keys())), sorted(lights.keys()))
        for name in sorted(expected_lights):
            l = lights.get(name, {})
            ch = l.get("channels", {})
            self.check(f"{name}: channel-1 only, no shadows/volumetric/indirect, low spec",
                       ch.get("ch0") is False and ch.get("ch1") is True and ch.get("ch2") is False
                       and l.get("cast_shadows") is False
                       and float(l.get("volumetric_scattering_intensity") or 0.0) == 0.0
                       and float(l.get("indirect_lighting_intensity") or 0.0) == 0.0
                       and float(l.get("specular_scale") or 0.0) <= 0.06,
                       {"channels": {k: ch.get(k) for k in ("ch0", "ch1", "ch2")}, "shadows": l.get("cast_shadows"),
                        "specular": l.get("specular_scale"), "volumetric": l.get("volumetric_scattering_intensity"),
                        "indirect": l.get("indirect_lighting_intensity")})
        audit = st0.get("audit", {})
        self.check("character primitives tagged and on channels 0+1 (channel2 off)",
                   int(audit.get("taggedCount", 0)) > 0 and len(audit.get("taggedBad", [])) == 0,
                   {"tagged": audit.get("taggedCount"), "bad": audit.get("taggedBad"), "groups": audit.get("byGroup")})
        self.check("hero Body/Head/Groom components covered",
                   int((audit.get("byGroup") or {}).get("hero", 0)) >= 4, audit.get("byGroup"))
        self.check("Bo follower components covered",
                   int((audit.get("byGroup") or {}).get("bo", 0)) >= 4, audit.get("byGroup"))
        self.check("world primitives sampled have no channel-1 leak",
                   int(audit.get("worldPrimitivesChecked", 0)) > 0 and len(audit.get("worldChannel1Violations", [])) == 0,
                   {"checked": audit.get("worldPrimitivesChecked"), "violations": audit.get("worldChannel1Violations")})

        sx, sy = TEST_SPOT[0], TEST_SPOT[1]
        yaw = TEST_YAW
        try:
            # ---------------- 1) default spawn HUD A/B (normal gameplay camera, untouched camera) ----------------
            self.capture_ab("dusk_default_spawn_hud", "day", "01_default_spawn_hud", ROIS["default_spawn"])

            # ---------------- hide HUD for clean character A/B captures ----------------
            self.press("H", 0.08)
            self.hud_hidden = True
            time.sleep(0.4)

            # ---------------- 2) dusk medium: true backlit directions + sunlit controls ----------------
            dk_sun = SUN_YAW["dusk"]
            dk_actor = wrap_yaw(dk_sun - 180.0)  # backlit actor faces the camera (away from sun)
            self.teleport(sx, sy, dk_actor, dk_sun, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
            self.set_cam(dk_actor, dk_sun, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("dusk_backlit_hero_front", "day", "02_dusk_backlit_front", ROIS["hero_near_front"])
            self.set_cam(dk_actor, dk_sun - 45.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("dusk_backlit_hero_threequarter", "day", "03_dusk_backlit_3q", ROIS["hero_near_wide"])
            self.set_cam(dk_actor, dk_sun - 90.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("dusk_backlit_hero_side", "day", "04_dusk_backlit_side", ROIS["hero_near_wide"])
            # sunlit front: hero faces the sun, camera on the sun side looking back
            self.set_cam(dk_sun, dk_sun - 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("dusk_sunlit_hero_front", "sunlit", "05_dusk_sunlit_front", ROIS["hero_near_front"])
            # sunlit back: hero back faces the sun, camera behind hero (sun behind camera)
            self.set_cam(wrap_yaw(dk_sun - 180.0), wrap_yaw(dk_sun - 180.0), -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("dusk_sunlit_hero_back", "sunlit", "06_dusk_sunlit_back", ROIS["hero_near_wide"])

            # ---------------- 3) dusk hero close-ups (absolute camera transform, restored later) ----------------
            self.set_cam(dk_actor, dk_sun, -4.0, 160.0, 42.0, 74.0, 0.5)
            hl = (self.lights_state().get("heroLoc") or [sx, sy, 1291.3])
            hx, hy, hz = float(hl[0]), float(hl[1]), float(hl[2])
            (fx, fy), (rx, ry) = actor_forward_right(dk_actor)
            self.set_abs_cam((hx + fx * 155.0 + rx * 14.0, hy + fy * 155.0 + ry * 14.0, hz + 78.0), (hx, hy, hz + 74.0))
            self.capture_ab("dusk_hero_close_front", "day", "17_dusk_hero_close_front", ROIS["hero_close_front"])
            self.set_abs_cam((hx + fx * 110.0 + rx * 110.0, hy + fy * 110.0 + ry * 110.0, hz + 78.0), (hx, hy, hz + 74.0))
            self.capture_ab("dusk_hero_close_3q", "day", "18_dusk_hero_close_3q", ROIS["hero_close_wide"])
            self.set_abs_cam((hx - rx * 155.0, hy - ry * 155.0, hz + 78.0), (hx, hy, hz + 74.0))
            self.capture_ab("dusk_hero_close_side", "day", "19_dusk_hero_close_side", ROIS["hero_close_wide"])
            self.set_abs_cam((hx - fx * 235.0 + rx * 10.0, hy - fy * 235.0 + ry * 10.0, hz + 12.0), (hx, hy, hz - 12.0))
            self.capture_ab("dusk_hero_close_back_cloth", "day", "20_dusk_hero_close_back_cloth", ROIS["hero_close_back_cloth"])
            # sunlit close front (hero faces the sun, camera in front on the sun side)
            self.teleport(sx, sy, dk_sun, dk_sun - 180.0, -4.0, 160.0, 42.0, 74.0, TEST_SPOT[2], 0.6)
            hl2 = (self.lights_state().get("heroLoc") or [sx, sy, 1291.3])
            hx2, hy2, hz2 = float(hl2[0]), float(hl2[1]), float(hl2[2])
            (fx2, fy2), (rx2, ry2) = actor_forward_right(dk_sun)
            self.set_abs_cam((hx2 + fx2 * 155.0 + rx2 * 14.0, hy2 + fy2 * 155.0 + ry2 * 14.0, hz2 + 78.0), (hx2, hy2, hz2 + 74.0))
            self.capture_ab("dusk_sunlit_hero_close_front", "sunlit", "20b_dusk_sunlit_close_front", ROIS["hero_close_front"])
            self.restore_abs_cam()

            # Wenwang / Bo close-ups (hero placed between them; camera in front of each NPC)
            self.teleport(COMPANION_BETWEEN[0], COMPANION_BETWEEN[1], -30.0, -30.0, -4.0, 400.0, 55.0, 58.0, COMPANION_BETWEEN[2], 0.9)
            figs = self.figure_roots()
            wroot = figs.get("wenwang")
            broot = figs.get("bo")
            if wroot:
                wx, wy, wz = wroot["loc"]
                wr = math.radians(float(wroot["yaw"]))
                ffx, ffy = math.cos(wr), math.sin(wr)
                self.set_abs_cam((wx + ffx * 150.0, wy + ffy * 150.0, wz + 155.0), (wx, wy, wz + 150.0))
                self.capture_ab("dusk_wenwang_close", "companion", "21_dusk_wenwang_close", ROIS["wenwang_close"])
            else:
                self.check("Wenwang figure root found for close-up", False)
            if broot:
                bx, by, bz = broot["loc"]
                br = math.radians(float(broot["yaw"]))
                ffx, ffy = math.cos(br), math.sin(br)
                self.set_abs_cam((bx + ffx * 170.0, by + ffy * 170.0, bz + 162.0), (bx, by, bz + 148.0))
                # Freeze Bo's idle pose for the A/B pair (public component play-rate API; restored after).
                frozen = self.exec_py(_SET_BO_PLAY_RATE.replace("__RATE__", "0.0"))
                self.summary["phases"]["boPoseFreeze"] = frozen
                time.sleep(0.25)
                try:
                    self.capture_ab("dusk_bo_close", "companion", "22_dusk_bo_close", ROIS["bo_close"])
                finally:
                    self.exec_py(_SET_BO_PLAY_RATE.replace("__RATE__", "1.0"))
            else:
                self.check("Bo figure root found for close-up", False)
            self.restore_abs_cam()

            # ---------------- 4) 360 orbit consistency (dusk, A/B per angle) ----------------
            self.set_cam(dk_actor, dk_sun, -4.0, 160.0, 42.0, 74.0, 0.6)
            self.set_cvar(1)
            self.wait_lights_on()
            self.orbit_360(dk_actor)
            self.turn_sweep(dk_actor)
            self.set_cam(dk_actor, dk_sun, -4.0, 160.0, 42.0, 74.0, 0.5)

            # trio Wenwang/Bo at A (medium, normal camera)
            self.teleport(COMPANION_VANTAGE[0], COMPANION_VANTAGE[1], COMPANION_YAW, COMPANION_YAW, -8.0, 420.0, 55.0, 58.0,
                          COMPANION_VANTAGE[2] - 92.0, 0.9)
            self.capture_ab("dusk_trio_wenwang_bo", "companion", "08_dusk_trio", ROIS["trio"])

            # perf at hero near spot (dusk)
            self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
            self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.perf_pair("dusk_hero_near")

            # Preload guards during dusk
            marker = len(self.log_text())
            self.teleport(G_GUARD_VANTAGE[0], G_GUARD_VANTAGE[1], G_GUARD_YAW, G_GUARD_YAW, -8.0, 420.0, 55.0, 58.0,
                          G_GUARD_VANTAGE[2], 1.0)

            def guards_tagged() -> bool:
                import re as _re
                for ln in self.log_text()[marker:].splitlines():
                    if "PL_TAGGED" in ln:
                        mg = _re.search(r"guards=(\d+)", ln)
                        if mg and int(mg.group(1)) > 0:
                            return True
                return False

            ok_g, wait_g, _ = self.wait_until(guards_tagged, timeout=70.0, step=0.5)
            self.check("guards/grooms tagged near G portal (lazy load)", ok_g, {"waitSeconds": wait_g})
            time.sleep(0.6)
            self.capture_ab("dusk_guards_portal", "portal", "08b_dusk_guards", ROIS["guards_portal"])
            self.perf_pair("dusk_guards_portal")

            # ---------------- 5) night (short phase): hero backlit + close-up, campfire, guards, G preview ----------------
            self.press_T_and_wait("night")
            ration_res = self.press("R", 0.08)  # real gameplay ration (+45 warmth) prevents hypothermia reset
            time.sleep(0.25)
            self.summary["phases"]["night_ration"] = ration_res
            nt_sun = SUN_YAW["night"]
            nt_actor = wrap_yaw(nt_sun - 180.0)
            self.teleport(sx, sy, nt_actor, nt_sun, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
            self.set_cam(nt_actor, nt_sun, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("night_backlit_hero_front", "night", "09_night_backlit_front", ROIS["hero_near_front"])
            # night close-up: face/hair/upper cloth readability under night profile
            hln = (self.lights_state().get("heroLoc") or [sx, sy, 1291.3])
            hxn, hyn, hzn = float(hln[0]), float(hln[1]), float(hln[2])
            (nfx, nfy), (nrx, nry) = actor_forward_right(nt_actor)
            self.set_abs_cam((hxn + nfx * 155.0 + nrx * 14.0, hyn + nfy * 155.0 + nry * 14.0, hzn + 78.0),
                             (hxn, hyn, hzn + 74.0))
            self.capture_ab("night_backlit_hero_close_front", "night", "09b_night_hero_close_front", ROIS["hero_close_front"])
            self.restore_abs_cam()

            if not self.skip_campfire:
                if self.ignite_campfire():
                    self.teleport(FIRE_VANTAGE[0], FIRE_VANTAGE[1], FIRE_YAW, FIRE_YAW, -10.0, 430.0, 55.0, 58.0, FIRE_VANTAGE[2], 0.9)
                    self.capture_ab("night_campfire_hero", "fire", "10_night_campfire", ROIS["campfire"])

            self.teleport(G_GUARD_VANTAGE[0], G_GUARD_VANTAGE[1], G_GUARD_YAW, G_GUARD_YAW, -8.0, 420.0, 55.0, 58.0,
                          G_GUARD_VANTAGE[2], 0.9)
            time.sleep(0.5)
            self.capture_ab("night_guards_portal", "night", "11_night_guards", ROIS["guards_portal"])

            # guard preview (G): PortraitLight suppressed, then resumes
            marker = len(self.log_text())
            self.press("G", 0.08)
            ok_prev, wait_prev, _ = self.wait_until(lambda: bool(self.inspect(False).get("guardPreviewActive")), timeout=25.0, step=0.35)
            time.sleep(1.1)
            prev_int = self.light_intensity_map()
            max_prev = max(prev_int.values()) if prev_int else 0.0
            self.capture("12_guard_preview_suppressed.png")
            self.check("G preview entered", ok_prev, {"waitSeconds": wait_prev})
            self.check("G preview: PortraitLight suppressed (residual intensity <= threshold)",
                       max_prev <= float(THRESHOLDS.get("guard_preview_suppress_residual_intensity_max", 1.0))
                       and "PL_SUPPRESS active=1" in self.log_text()[marker:],
                       {"max_intensity": max_prev, "lights": prev_int})
            self.press("G", 0.08)
            ok_exit, wait_exit, _ = self.wait_until(lambda: not bool(self.inspect(False).get("guardPreviewActive")), timeout=15.0, step=0.3)
            ok_resume, _, _ = self.wait_until(lambda: self.wait_lights_on(timeout=0.8), timeout=8.0, step=0.4)
            self.check("G preview exit restores third-person camera and PortraitLight",
                       ok_exit and ok_resume and "PL_SUPPRESS active=0" in self.log_text()[marker:],
                       {"exitWait": wait_exit, "resume": ok_resume})

            # ---------------- 6) heat + blue day (true sun-facing backlit/3q/side frames) ----------------
            self.press_T_and_wait("heat")
            ht_sun = SUN_YAW["heat"]
            ht_actor = wrap_yaw(ht_sun - 180.0)
            self.teleport(sx, sy, ht_actor, ht_sun, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
            self.set_cam(ht_actor, ht_sun, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("heat_backlit_hero_front", "day", "13_heat_backlit_front", ROIS["hero_near_front"])

            self.press_T_and_wait("blue")
            bl_sun = SUN_YAW["blue"]
            bl_actor = wrap_yaw(bl_sun - 180.0)
            self.teleport(sx, sy, bl_actor, bl_sun, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
            self.set_cam(bl_actor, bl_sun, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("blue_backlit_hero_front", "day", "14_blue_backlit_front", ROIS["hero_near_front"])
            self.set_cam(bl_actor, bl_sun - 45.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("blue_backlit_hero_threequarter", "day", "15_blue_backlit_3q", ROIS["hero_near_wide"])
            self.set_cam(bl_actor, bl_sun - 90.0, -4.0, 160.0, 42.0, 74.0, 0.8)
            self.capture_ab("blue_backlit_hero_side", "day", "16_blue_backlit_side", ROIS["hero_near_wide"])
        finally:
            try:
                self.restore_abs_cam()
            except Exception:
                pass
            try:
                self.set_cvar(1)
            except Exception:
                pass

        # ---------------- 7) final detailed audit + logs ----------------
        self.set_cvar(1)
        self.wait_lights_on()
        st_end = self.inspect(detailed=True)
        self.summary["phases"]["final"] = st_end
        audit_end = st_end.get("audit", {})
        self.check("final audit: all tagged character primitives still channel0+1",
                   int(audit_end.get("taggedCount", 0)) > int(audit.get("taggedCount", 0))
                   and len(audit_end.get("taggedBad", [])) == 0,
                   {"initial": audit.get("taggedCount"), "final": audit_end.get("taggedCount"), "groups": audit_end.get("byGroup")})
        self.check("final audit: guards/grooms covered",
                   int((audit_end.get("byGroup") or {}).get("director_other", 0)) >= 6, audit_end.get("byGroup"))
        self.check("final audit: no world channel-1 leaks",
                   len(audit_end.get("worldChannel1Violations", [])) == 0,
                   {"checked": audit_end.get("worldPrimitivesChecked"), "violations": audit_end.get("worldChannel1Violations")})
        logs_all = self.pie_log_text()
        self.summary["phases"]["logs_final"] = [ln for ln in logs_all.splitlines() if "ThreeBodyPortraitLight" in ln][-200:]
        self.check("PL_FOCUS subject=Hero logged",
                   "PL_FOCUS subject=Hero" in logs_all and len([ln for ln in logs_all.splitlines() if "PL_FOCUS subject=" in ln]) >= 1)
        self.check("CVar A/B toggles logged (enabled=0 and enabled=1)",
                   "PL_CVAR enabled=0" in logs_all and "PL_CVAR enabled=1" in logs_all)
        self.check("no ThreeBodyPortraitLight error/warning lines in this PIE",
                   not any(("Error" in ln or "parse_failed" in ln or "missing" in ln) for ln in logs_all.splitlines() if "ThreeBodyPortraitLight" in ln))

        # ---------------- restore UI/camera/cvar ----------------
        self.set_cvar(1)
        self.exec_py(_RESTORE_CAMERA)
        if self.hud_hidden:
            try:
                self.press("H", 0.08)
                self.hud_hidden = False
            except Exception:
                pass
        time.sleep(0.3)

        failed = [c for c in self.summary["checks"] if not c["pass"]]
        self.summary["passed"] = len(self.summary["checks"]) - len(failed)
        self.summary["failed"] = len(failed)
        self.summary["result"] = "PASS" if not failed else "FAIL"
        self.summary["completedAt"] = iso_now()
        out_path = self.out / "summary.json"
        out_path.write_text(json.dumps(self.summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if self.summary["phases"].get("timings"):
            (self.out / "frame_timings.json").write_text(json.dumps(self.summary["phases"]["timings"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # metrics view for analyze_screenshots.py --review-dir
        metrics_pairs = []
        for p in self.summary["pairs"]:
            r = p["rois"]
            metrics_pairs.append({
                "scenario": p["scenario"], "kind": p["kind"], "a_file": f"screenshots/{p['a_file']}",
                "b_file": f"screenshots/{p['b_file']}",
                "char_roi": r["char_roi"], "ground_roi": r["ground_roi"], "world_roi": r.get("world_roi"),
                "face_roi": r.get("face_roi"), "clothes_roi": r.get("clothes_roi"), "hair_roi": r.get("hair_roi"),
            })
        (self.out / "summary_metrics_view.json").write_text(json.dumps({"pairs": metrics_pairs}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {self.summary['result']} passed={self.summary['passed']} failed={self.summary['failed']}")
        print(f"summary: {out_path}")
        return 0 if not failed else 1


def check_cleanup_log() -> int:
    if not LOG_PATH.exists():
        print(f"[FAIL] log missing: {LOG_PATH}")
        return 1
    text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    build_pos = text.rfind("ThreeBodyPortraitLight: PL_BUILD")
    session = text[build_pos:] if build_pos >= 0 else ""
    all_lines = text.splitlines()
    build_idx = [i for i, ln in enumerate(all_lines) if "ThreeBodyPortraitLight: PL_BUILD" in ln]
    rel_idx = [i for i, ln in enumerate(all_lines) if "ThreeBodyPortraitLight: PL_RELEASE" in ln]
    pl_lines = [ln for ln in session.splitlines() if "ThreeBodyPortraitLight" in ln]
    errors = [ln for ln in pl_lines if ("Error" in ln or "parse_failed" in ln)]
    ok = bool(build_idx and rel_idx and max(rel_idx) > max(build_idx) and not errors and session)
    print(f"[{'PASS' if ok else 'FAIL'}] cleanup log: build={len(build_idx)} release={len(rel_idx)} release_after_build={bool(rel_idx and build_idx and max(rel_idx) > max(build_idx))} errors={len(errors)}")
    if rel_idx:
        print("  last: " + all_lines[max(rel_idx)])
    for e in errors[-5:]:
        print("  " + e)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="PortraitLight in-PIE A/B + performance probe (official resident MCP only)")
    add_common_args(ap)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--interval", type=float, default=0.05)
    ap.add_argument("--skip-campfire", action="store_true", help="skip real E gameplay campfire ignition (faster rerun)")
    ap.add_argument("--cleanup-log", action="store_true", help="offline post-PIE check of PL_RELEASE after last PL_BUILD")
    args = ap.parse_args()
    if args.cleanup_log:
        return check_cleanup_log()
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 90.0)).connect()
        if not client.is_pie_running():
            print("REFUSED: no active PIE (run start_pie.py first)", file=sys.stderr)
            return 2
        pie = get_pie_world(client)
        if not pie:
            print("REFUSED: no PIE world", file=sys.stderr)
            return 2
        ref = (pie.get("world") or {}).get("refPath") or pie.get("refPath")
        if not ref:
            print(f"REFUSED: PIE world has no refPath: {pie}", file=sys.stderr)
            return 2
        out_dir = Path(args.out_dir).resolve() if args.out_dir else (PROJECT_ROOT / "Saved/ResidentReview" / ("portrait_light_" + time.strftime("%Y%m%d_%H%M%S")))
        probe = Probe(client, out_dir, ref, args.samples, args.interval, args.skip_campfire)
        return probe.run()
    except Exception as exc:
        print(f"REVIEW FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
