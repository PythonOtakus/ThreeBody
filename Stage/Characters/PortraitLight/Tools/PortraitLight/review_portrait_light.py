#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE A/B + performance acceptance for PortraitLight (official resident MCP only).

Assumes an already-running embedded Selected Viewport PIE on the expected resident editor PID
(started by the operator via Tools/ResidentReview/start_pie.py). Never starts/stops PIE,
never closes/restarts/kills processes, never launches standalone windows, never edits
Source/Config/Content. Only writes its output directory under Saved/ResidentReview/.

What it does in one PIE:
  1. Structural checks: 3 lights exist, channel-1 only, shadows=0, volumetric/indirect=0,
     low specular; character primitives channel0+1; non-tagged world primitives never channel1.
  2. Same-camera A/B pairs (pl.PortraitLight.Enable 0 -> 1, identical camera/weather):
       dusk default spawn HUD, dusk backlit hero front/3q/side, dusk sunlit hero front/back,
       dusk trio Wenwang/Bo, night backlit hero, night campfire hero (real E gameplay),
       night guards portal, heat backlit hero, blue backlit hero front/back.
     For each pair: character readability lift, clipping/highlight fractions, added-tint
     non-red check, ground/world delta near zero (channel isolation), night frame delta.
  3. 360-degree camera orbit at the hero spot: readable, bounded, no clip/flip.
  4. Guard preview (G): PortraitLight fades to zero (no double lighting/regression), then resumes.
  5. Frame/GPU timing A/B at hero and guards sites (PerfToolset.StatsToolset.GetFrameTimings).
  6. Restores HUD/camera/cvar defaults; writes summary.json + frame_timings.json + metrics.json.
Post-PIE cleanup: --cleanup-log checks PL_RELEASE after the last PL_BUILD in Saved/Logs/ThreeBody.log.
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
PROJECT_ROOT = next((p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists()), SCRIPT.parents[2] if len(SCRIPT.parents) > 2 else SCRIPT_DIR)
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
WOOD_PICKUPS = [(-49400.0, 9500.0, 2403.7), (-51500.0, 9100.0, 2294.9), (-49900.0, 7600.0, 2423.7)]
FIRE_VANTAGE = [-50600.0, 8400.0, 2420.0]
FIRE_YAW = 1.7
G_GUARD_VANTAGE = [66000.0, -14000.0, 3770.0]
# Aim toward left guard side (King/guard readable) while keeping animated braziers out of the right frame edge.
G_GUARD_YAW = -128.0

ROIS = {
    "hero_near_front": {
        "char_roi": [575, 320, 730, 720], "ground_roi": [880, 480, 1160, 650],
        "world_roi": [40, 80, 330, 220], "face_roi": [608, 340, 676, 408], "clothes_roi": [598, 414, 704, 650],
    },
    "hero_near_wide": {
        "char_roi": [535, 300, 760, 720], "ground_roi": [880, 480, 1160, 650],
        "world_roi": [40, 80, 330, 220], "face_roi": [600, 340, 690, 415], "clothes_roi": [585, 414, 712, 650],
    },
    "default_spawn": {
        "char_roi": [470, 340, 740, 710], "ground_roi": [880, 520, 1180, 650],
    },
    "trio": {
        "char_roi": [300, 180, 1000, 740], "ground_roi": [1040, 480, 1230, 650],
        "world_roi": [30, 60, 280, 190],
    },
    "campfire": {
        # Hero only (x~480-610); excludes animated campfire flames on the right.
        "char_roi": [430, 290, 680, 710], "ground_roi": [1010, 540, 1230, 680],
        "world_roi": [30, 70, 300, 200],
    },
    "guards_portal": {
        "char_roi": [0, 180, 760, 740], "ground_roi": [880, 470, 1180, 630],
        "world_roi": [30, 60, 300, 170],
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
                out["lights"][n] = {"intensity": round(float(prop(c, "intensity", 0.0) or 0.0), 4), "loc": [round(float(c.get_world_location().x),1), round(float(c.get_world_location().y),1), round(float(c.get_world_location().z),1)]}
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
out["heroLoc"] = [round(float(hero.get_actor_location().x),1), round(float(hero.get_actor_location().y),1), round(float(hero.get_actor_location().z),1)] if hero else None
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
json.dumps({"ok": True, "groundZ": float(gz)})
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
        self.summary: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "portrait_light_review",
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
            if refl > 20.0 and amb > 0.05 and stable:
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
        self.summary["phases"].setdefault("timings", {})[label] = stats
        print(f"[PERF] {label}: frame mean {stats['frameMs']['mean']} p95 {stats['frameMs']['p95']} ms | GPU p95 {stats['gpuMs']['p95']} ms")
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
                   {"frame_p95_off": off["frameMs"]["p95"], "frame_p95_on": on["frameMs"]["p95"], "delta_ms": round(dframe, 3)})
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
                                 rois.get("world_roi"), rois.get("face_roi"), rois.get("clothes_roi"))
        checks = pm.evaluate_ab_checks(scenario, kind, analysis, THRESHOLDS)
        for c in checks:
            self.check(c["name"], c["pass"], c.get("detail"))
        pair = {
            "scenario": scenario, "kind": kind, "a_file": f"screenshots/{a_name}", "b_file": f"screenshots/{b_name}",
            "rois": rois, "analysis": analysis, "checks": checks,
            "camera": self.inspect(detailed=False).get("cameraLoc"),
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

        # ---------------- 1) default spawn HUD A/B (normal gameplay camera, untouched camera) ----------------
        self.capture_ab("dusk_default_spawn_hud", "day", "01_default_spawn_hud", ROIS["default_spawn"])

        # ---------------- hide HUD for clean character A/B captures ----------------
        self.press("H", 0.08)
        self.hud_hidden = True
        time.sleep(0.4)

        sx, sy = TEST_SPOT[0], TEST_SPOT[1]
        yaw = TEST_YAW
        # ---------------- 2) dusk: backlit directions + sunlit controls ----------------
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
        self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("dusk_backlit_hero_front", "day", "02_dusk_backlit_front", ROIS["hero_near_front"])
        self.set_cam(yaw, yaw + 135.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("dusk_backlit_hero_threequarter", "day", "03_dusk_backlit_3q", ROIS["hero_near_wide"])
        self.set_cam(yaw, yaw + 90.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("dusk_backlit_hero_side", "day", "04_dusk_backlit_side", ROIS["hero_near_wide"])
        # sunlit front (same camera family as existing 05b control): hero turned to sun, camera on sun side
        self.set_cam(yaw + 180.0, yaw, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("dusk_sunlit_hero_front", "sunlit", "05_dusk_sunlit_front", ROIS["hero_near_front"])
        self.set_cam(yaw, yaw, -4.0, 160.0, 42.0, 74.0, 0.8)
        rois_back = dict(ROIS["hero_near_wide"])
        rois_back["face_roi"] = None
        rois_back["clothes_roi"] = None
        self.capture_ab("dusk_sunlit_hero_back", "sunlit", "06_dusk_sunlit_back", rois_back)

        # 360 orbit consistency (fill on); tight central character box for luminance stability.
        self.set_cvar(1)
        self.wait_lights_on()
        orbit_rows = []
        orbit_roi = [590, 340, 710, 690]
        for idx, ang in enumerate(range(0, 360, 45)):
            self.set_cam(yaw, yaw + float(ang), -4.0, 160.0, 42.0, 74.0, 0.9)
            name = f"07_orbit_{ang:03d}.png"
            self.capture(name)
            rgb = pm.load_rgb(self.shots / name)
            st = pm.roi_stats(rgb, orbit_roi)
            lm = self.light_intensity_map()
            orbit_rows.append({"angle": ang, "file": name, "char_p50": st.get("luma_p50"), "char_p90": st.get("luma_p90"),
                               "char_ge_245": st.get("frac_ge_245"), "roi": orbit_roi, "lights": lm})
        self.summary["phases"]["orbit360"] = orbit_rows
        p50s = [float(r["char_p50"] or 0.0) for r in orbit_rows]
        steps = [abs(p50s[i + 1] - p50s[i]) for i in range(len(p50s) - 1)] + [abs(p50s[0] - p50s[-1])]
        refl_vals = [max([v for k, v in r["lights"].items() if "Reflector" in k] or [0.0]) for r in orbit_rows]
        refl_spread = (max(refl_vals) - min(refl_vals)) / max(1.0, sum(refl_vals) / len(refl_vals))
        self.check("360 orbit: character readable in every direction (tight center box)",
                   min(p50s) >= float(THRESHOLDS.get("day_character_median_min", 24.0))
                   and max(p50s) <= float(THRESHOLDS["backlit_face_median_max"]),
                   {"p50_per_angle": p50s, "roi": orbit_roi})
        self.check("360 orbit: no clipping and no abrupt luminance jump",
                   all(float(r["char_ge_245"] or 0.0) <= float(THRESHOLDS["character_clip_band_245_frac_max"]) for r in orbit_rows)
                   and max(steps) <= 50.0,
                   {"max_adjacent_p50_delta": round(max(steps), 2), "p50s": p50s})
        self.check("360 orbit: reflector intensity stable (no camera-turn jumps)",
                   refl_spread <= 0.12, {"reflector_intensity_per_angle": [round(x, 1) for x in refl_vals], "relative_spread": round(refl_spread, 4)})

        # trio Wenwang/Bo at A
        self.teleport(COMPANION_VANTAGE[0], COMPANION_VANTAGE[1], COMPANION_YAW, COMPANION_YAW, -8.0, 420.0, 55.0, 58.0, COMPANION_VANTAGE[2] - 92.0, 0.9)
        self.capture_ab("dusk_trio_wenwang_bo", "day", "08_dusk_trio", ROIS["trio"])

        # perf at hero near spot (dusk)
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
        self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.perf_pair("dusk_hero_near")

        # Preload guards during dusk (cold DDC load can take tens of seconds; avoids long night / hypothermia).
        marker = len(self.log_text())
        self.teleport(G_GUARD_VANTAGE[0], G_GUARD_VANTAGE[1], G_GUARD_YAW, G_GUARD_YAW, -8.0, 420.0, 55.0, 58.0, G_GUARD_VANTAGE[2], 1.0)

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

        # ---------------- 3) night (short phase): hero backlit, campfire, cached guards, G preview ----------------
        self.press_T_and_wait("night")
        ration_res = self.press("R", 0.08)  # real gameplay ration (+45 warmth) prevents hypothermia reset during night checks
        time.sleep(0.25)
        self.summary["phases"]["night_ration"] = ration_res
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
        self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("night_backlit_hero_front", "night", "09_night_backlit_front", ROIS["hero_near_front"])

        if not self.skip_campfire:
            if self.ignite_campfire():
                self.teleport(FIRE_VANTAGE[0], FIRE_VANTAGE[1], FIRE_YAW, FIRE_YAW, -10.0, 430.0, 55.0, 58.0, FIRE_VANTAGE[2], 0.9)
                self.capture_ab("night_campfire_hero", "fire", "10_night_campfire", ROIS["campfire"])

        # guards portal at night (guards already loaded during dusk; normal gameplay proximity, not preview)
        self.teleport(G_GUARD_VANTAGE[0], G_GUARD_VANTAGE[1], G_GUARD_YAW, G_GUARD_YAW, -8.0, 420.0, 55.0, 58.0, G_GUARD_VANTAGE[2], 0.9)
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

        # ---------------- 4) heat + blue day ----------------
        self.press_T_and_wait("heat")
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
        self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("heat_backlit_hero_front", "day", "13_heat_backlit_front", ROIS["hero_near_front"])

        self.press_T_and_wait("blue")
        self.teleport(sx, sy, yaw, yaw + 180.0, -6.0, 400.0, 55.0, 58.0, TEST_SPOT[2], 0.9)
        self.set_cam(yaw, yaw + 180.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("blue_backlit_hero_front", "day", "14_blue_backlit_front", ROIS["hero_near_front"])
        self.set_cam(yaw, yaw + 135.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("blue_backlit_hero_threequarter", "day", "15_blue_backlit_3q", ROIS["hero_near_wide"])
        self.set_cam(yaw, yaw + 90.0, -4.0, 160.0, 42.0, 74.0, 0.8)
        self.capture_ab("blue_backlit_hero_side", "day", "16_blue_backlit_side", ROIS["hero_near_wide"])

        # ---------------- 5) final detailed audit + logs ----------------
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
        self.summary["phases"]["logs_final"] = [ln for ln in logs_all.splitlines() if "ThreeBodyPortraitLight" in ln][-160:]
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
                "scenario": p["scenario"], "kind": p["kind"], "a_file": f"screenshots/{p['a_file']}", "b_file": f"screenshots/{p['b_file']}",
                "char_roi": r["char_roi"], "ground_roi": r["ground_roi"], "world_roi": r.get("world_roi"),
                "face_roi": r.get("face_roi"), "clothes_roi": r.get("clothes_roi"),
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
    ap.add_argument("--samples", type=int, default=24)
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
        print(f"PORTRAIT LIGHT REVIEW FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
