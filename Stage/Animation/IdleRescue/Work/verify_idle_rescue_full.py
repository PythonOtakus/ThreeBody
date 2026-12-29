#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Focused PIE acceptance verifier for IdleRescue (official resident-editor MCP only).

Reads/writes nothing in Content/, Config/, Source/, Tools/; all outputs go under --out-dir.
Never starts/stops PIE or launches/kills any process. The operator starts/stops PIE via
Tools/ResidentReview scripts and runs this script against the selected-viewport PIE.

Modes:
  full    : zero-input idle (default spawn + QA front/side), W hold -> release -> return to stand,
            explicit C crouch idle -> C stand again, screenshots, log/instance checks, runtime restore.
  reenter : after stop/start PIE, verify persisted zero-input idle, ABP instance, log readiness,
            capture default/front screenshots, restore runtime framing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import struct
import sys
import threading
import time
from typing import Any, Dict, List, Optional

REPO = pathlib.Path(r"E:/Projects/ThreeBody")
TOOLS = REPO / "Stage" / "Animation" / "IdleRescue" / "Tools"
WORK = REPO / "Stage" / "Animation" / "IdleRescue" / "Work"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "Tools" / "ResidentReview"))
import idle_rescue_lib as lib  # noqa: E402
import resident_mcp as rm  # noqa: E402

LOG_PATH = REPO / "Saved" / "Logs" / "ThreeBody.log"
QA_X, QA_Y = -68800.0, 21200.0
DEFAULT_TARGET_Z = 58.0
CLOSE_TARGET_Z = 18.0
QA_PITCH = -10.0

BONES = [
    "root", "pelvis", "spine_03", "spine_04", "spine_05", "neck_01", "head",
    "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
    "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "thigh_r", "calf_r", "foot_r", "ball_r",
    "skirt_main", "skirt_4", "skirt_8", "skirt_12", "skirt_16", "skirt_20",
    "skirt_24", "skirt_28", "skirt_32", "skirt_36", "skirt_40", "skirt_44",
    "skirt_48", "skirt_52", "skirt_56", "front_l_5", "front_r_5",
]
SKIRT_BONES = [b for b in BONES if b.startswith("skirt_") or b.startswith("front_")]

# Strict gates requested by the user (never looser than Stage/Animation/IdleRescue/Tools/idle_rescue_lib.py).
STRICT_GATES: Dict[str, Dict[str, Optional[float]]] = {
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
    # Anti T-pose / bent-over sprint stance proxies (baseline MM_Idle: lean 4.7 deg,
    # arm-vs-down L/R 14.5/9.3 deg, hand-upperarm z -55/-56 cm). Generous vs baseline but rejects T pose/lean.
    "torso_lean_mean_deg": {"min": None, "max": 15.0},
    "arm_down_l_mean_deg": {"min": None, "max": 45.0},
    "arm_down_r_mean_deg": {"min": None, "max": 45.0},
    "hand_minus_upperarm_z_l_cm": {"min": None, "max": -20.0},
    "hand_minus_upperarm_z_r_cm": {"min": None, "max": -20.0},
}

SNAPSHOT_CODE = r'''
import unreal, json, time
BONES = __BONES__
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0) if w is not None else None
pc = unreal.GameplayStatics.get_player_controller(w, 0) if w is not None else None
out = {"world": w is not None, "hero": hero is not None, "wall": round(time.time(), 4)}
if w is not None:
    try:
        out["world_time"] = round(float(unreal.GameplayStatics.get_time_seconds(w)), 3)
    except Exception:
        pass
if hero is not None:
    comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
    body = comps.get("HeroNext_Body"); src = comps.get("HeroNext_Source"); head = comps.get("HeroNext_Head")
    W = unreal.RelativeTransformSpace.RTS_WORLD
    def b(bn):
        try:
            t = body.get_socket_transform(bn, W).translation
            return [round(float(t.x), 3), round(float(t.y), 3), round(float(t.z), 3)]
        except Exception:
            return None
    out["bones"] = {bn: b(bn) for bn in BONES}
    def pname(o):
        try: return o.get_path_name()
        except Exception: return None
    def cname(o):
        try: return o.get_class().get_name()
        except Exception: return None
    if src is not None:
        d = {"class": cname(src), "anim_instance_class": cname(src.get_anim_instance())}
        try: d["anim_mode"] = str(src.get_editor_property("animation_mode"))
        except Exception as e: d["anim_mode_err"] = repr(e)
        try: d["tick_enabled"] = bool(src.is_component_tick_enabled())
        except Exception: pass
        inst = src.get_anim_instance()
        if inst is not None:
            for prop in ["ShouldMove", "GroundSpeed", "Direction", "IsFalling"]:
                try: d[prop] = str(inst.get_editor_property(prop))
                except Exception:
                    try: d[prop] = str(getattr(inst, prop.lower()))
                    except Exception: pass
            for c in ["contact_l", "contact_r", "movedata_speed", "DisableFaceOverride"]:
                try: d["curve_" + c] = round(float(inst.get_curve_value(unreal.Name(c))), 3)
                except Exception: pass
        out["source"] = d
    if body is not None:
        d = {"class": cname(body), "anim_instance_class": cname(body.get_anim_instance())}
        try: d["num_bones"] = int(body.get_num_bones())
        except Exception: pass
        out["body"] = d
    if head is not None:
        out["head"] = {"anim_instance_class": cname(head.get_anim_instance())}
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
    if pc is not None:
        try:
            pcm = pc.get_editor_property("player_camera_manager")
            cl = pcm.get_camera_location(); cr = pcm.get_camera_rotation()
            out["cam"] = {"fov": round(float(pcm.get_fov_angle()), 2),
                          "loc": [round(float(cl.x), 2), round(float(cl.y), 2), round(float(cl.z), 2)],
                          "rot": [round(float(cr.pitch), 2), round(float(cr.yaw), 2)]}
        except Exception as e:
            out["cam_err"] = repr(e)
json.dumps(out, ensure_ascii=False)
'''.replace("__BONES__", json.dumps(BONES))

READY_CODE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0) if w is not None else None
out = {"world": w is not None, "hero": hero is not None}
if hero is not None:
    comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
    body = comps.get("HeroNext_Body"); src = comps.get("HeroNext_Source")
    out["body"] = body is not None; out["source"] = src is not None
    if src is not None:
        try: out["anim_instance_class"] = src.get_anim_instance().get_class().get_name()
        except Exception: out["anim_instance_class"] = None
json.dumps(out)
'''

SUN_CODE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
out = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.DirectionalLight):
    f = a.get_actor_forward_vector()
    inten = 0.0
    try:
        lc = a.get_editor_property("light_component")
        inten = float(lc.get_editor_property("intensity"))
        atm = bool(lc.get_editor_property("atmosphere_sun_light"))
    except Exception:
        atm = False
    out.append({"name": a.get_name(), "forward": [float(f.x), float(f.y), float(f.z)], "intensity": inten, "atmosphere": atm})
json.dumps(out)
'''

CAMERA_STATE = r'''
import unreal, json, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
pc = unreal.GameplayStatics.get_player_controller(w, 0)
sa = hero.get_component_by_class(unreal.SpringArmComponent)
cam = hero.get_component_by_class(unreal.CameraComponent)
pcm = pc.get_editor_property("player_camera_manager")
def vec(v): return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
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
    "camera_loc": vec(pcm.get_camera_location()),
    "camera_rot": [round(float(pcm.get_camera_rotation().pitch), 2), round(float(pcm.get_camera_rotation().yaw), 2)],
    "control_rot": [round(float(pc.get_control_rotation().pitch), 2), round(float(pc.get_control_rotation().yaw), 2)],
    "view_target": pc.get_view_target().get_name() if pc.get_view_target() else None})
'''

TELEPORT_CODE = r'''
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

SET_TARGET_Z = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
hero = unreal.GameplayStatics.get_player_character(w, 0)
sa = hero.get_component_by_class(unreal.SpringArmComponent)
sa.set_editor_property("target_offset", unreal.Vector(x=0.0, y=0.0, z=__TZ__))
json.dumps({"ok": True, "target_offset": [round(float(sa.get_editor_property("target_offset").x), 2), round(float(sa.get_editor_property("target_offset").y), 2), round(float(sa.get_editor_property("target_offset").z), 2)]})
'''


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


def py_call(client, code: str, attempts: int = 3) -> Any:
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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> Optional[str]:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def png_dims(data: bytes):
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            return struct.unpack(">II", data[16:24])
    except Exception:
        pass
    return (None, None)


def wrap_deg(x: float) -> float:
    return (float(x) + 180.0) % 360.0 - 180.0


class Verifier:
    def __init__(self, args):
        self.args = args
        self.out_dir = pathlib.Path(args.out_dir)
        if not self.out_dir.is_absolute():
            self.out_dir = REPO / self.out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.shots_dir = self.out_dir / "screenshots"
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.ref = ""
        self.obs = None
        self.actor = None
        self.checks: List[Dict[str, Any]] = []
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.shots: List[Dict[str, Any]] = []
        self.input_events: List[Dict[str, Any]] = []
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        self.zoom_steps = 0
        self.hud_hidden = False
        self.crouched_by_tool = False
        self.lit_ctrl_yaw = 33.52
        self.raw_samples: Dict[str, List[Dict[str, Any]]] = {}
        self.report: Dict[str, Any] = {}

    # ---------------------------------------------------------------- checks / outputs
    def check(self, name: str, cond: bool, detail: Any = None) -> bool:
        rec = {"name": name, "pass": bool(cond)}
        if detail is not None:
            rec["detail"] = detail
        self.checks.append(rec)
        if not cond:
            self.warnings.append("check failed: " + name)
        return bool(cond)

    def save_json(self, name: str, obj: Any) -> pathlib.Path:
        p = self.out_dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return p

    # ---------------------------------------------------------------- connection
    def connect(self):
        self.obs = rm.ResidentMcpClient(self.args.url, self.args.expected_pid, self.args.timeout).connect()
        self.actor = rm.ResidentMcpClient(self.args.url, self.args.expected_pid, self.args.timeout).connect()
        if not self.obs.is_pie_running():
            raise RuntimeError("PIE is not running; start embedded Selected Viewport PIE first via Tools/ResidentReview/start_pie.py")
        pie = rm.get_pie_world(self.obs)
        if not pie:
            raise RuntimeError("no capturable PIE world")
        self.ref = (pie.get("world") or {}).get("refPath")
        self.report["env"] = {
            "editor_pid": int(self.obs.instance_meta.get("processId")),
            "project": self.obs.instance_meta.get("projectDirectory"),
            "engine": self.obs.instance_meta.get("engineVersion"),
            "server": self.obs.server_info,
            "pie_world_ref": self.ref,
            "pie_worlds": rm.pie_worlds_summary(self.obs.list_worlds()),
        }

    def wait_ready(self, timeout: float = 75.0) -> Dict[str, Any]:
        last = None
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                d = py_call(self.obs, READY_CODE)
                last = d
                if isinstance(d, dict) and d.get("body") and d.get("source") and "ABP_GuardGaitSource" in str(d.get("anim_instance_class")):
                    return d
            except Exception as e:
                last = str(e)[:200]
            time.sleep(0.7)
        raise RuntimeError("PIE hero not ready within %.0fs: %r" % (timeout, last))

    # ---------------------------------------------------------------- sampling / capture / input
    def sample(self) -> Dict[str, Any]:
        d = py_call(self.obs, SNAPSHOT_CODE)
        if not isinstance(d, dict):
            raise RuntimeError("bad snapshot: %r" % (str(d)[:200],))
        d["host_wall"] = round(time.time(), 4)
        return d

    def sample_for(self, seconds: float, interval: float = 0.055) -> List[Dict[str, Any]]:
        rows = []
        t0 = time.time()
        while time.time() - t0 < max(0.05, seconds):
            try:
                rows.append(self.sample())
            except Exception as e:
                rows.append({"error": repr(e), "host_wall": round(time.time(), 4)})
            time.sleep(max(0.0, interval))
        return rows

    def capture(self, name: str, res: int = 960, note: str = "") -> Dict[str, Any]:
        last = None
        for k in range(3):
            try:
                raw = self.obs.call_toolset_raw(
                    "SceneCaptureToolset.SceneCaptureToolset", "CaptureGameViewport",
                    {"world": {"refPath": self.ref}, "maxResolution": int(res)},
                )
                data = rm.extract_png_bytes(raw)
                break
            except Exception as e:
                last = e
                if k < 2:
                    time.sleep(0.35)
                    continue
                raise
        else:
            raise last  # type: ignore
        safe = "".join(ch if (ch.isalnum() or ch in "_.-") else "_" for ch in name)
        if not safe.lower().endswith(".png"):
            safe += ".png"
        p = self.shots_dir / safe
        p.write_bytes(data)
        w, h = png_dims(data)
        rec = {
            "file": "screenshots/" + safe,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "width": w,
            "height": h,
            "maxResolution": int(res),
            "note": note,
            "captured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "wall": round(time.time(), 4),
        }
        self.shots.append(rec)
        print("[SHOT] %s %sx%s %d KB" % (safe, w, h, len(data) // 1024))
        return rec

    def apply_input(self, keys: List[str], duration: float, note: str = "") -> Dict[str, Any]:
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys]
        ws = time.time()
        res = self.actor.apply_input(entries, duration=float(duration), world_ref=self.ref)
        we = time.time()
        ents = res.get("entries") if isinstance(res, dict) else None
        handled = bool(isinstance(ents, list) and ents and all(
            int(e.get("handledTicks") or 0) > 0 or bool(e.get("bHasHandler")) for e in ents))
        ev = {"keys": list(keys), "duration": float(duration), "note": note,
              "start_wall": round(ws, 3), "end_wall": round(we, 3), "elapsed": round(we - ws, 3),
              "handled": handled, "result": res}
        self.input_events.append(ev)
        return ev

    def press(self, keys: List[str], note: str = "", duration: float = 0.08, sleep_after: float = 0.0) -> Dict[str, Any]:
        ev = self.apply_input(keys, duration, note=note)
        if sleep_after > 0:
            time.sleep(sleep_after)
        return ev

    # ---------------------------------------------------------------- runtime framing
    def camera_state(self) -> Dict[str, Any]:
        d = py_call(self.obs, CAMERA_STATE)
        return d if isinstance(d, dict) else {}

    def set_target_z(self, z: float) -> Dict[str, Any]:
        d = py_call(self.obs, SET_TARGET_Z.replace("__TZ__", repr(float(z))))
        return d if isinstance(d, dict) else {}

    def teleport(self, actor_yaw: float, ctrl_yaw: float, pitch: float = QA_PITCH,
                 target_z: float = CLOSE_TARGET_Z, settle: float = 0.8) -> Dict[str, Any]:
        code = TELEPORT_CODE.replace("__ARGS__", repr((QA_X, QA_Y, float(actor_yaw), float(ctrl_yaw), float(pitch), float(target_z))))
        res = py_call(self.obs, code)
        if settle > 0:
            time.sleep(settle)
        return res if isinstance(res, dict) else {"raw": str(res)[:200]}

    def setup_close_framing(self) -> Dict[str, Any]:
        info = {"before": self.camera_state()}
        ev_h = self.press(["H"], note="hide HUD (real H)", sleep_after=0.38)
        self.hud_hidden = bool(ev_h.get("handled"))
        info["h_event"] = {"handled": ev_h.get("handled"), "elapsed": ev_h.get("elapsed"), "result": ev_h.get("result")}
        arm0 = float((info["before"] or {}).get("arm") or 740.0)
        steps = max(0, min(6, int(round((arm0 - 490.0) / 125.0))))
        scroll_evs = []
        for i in range(steps):
            ev = self.press(["MouseScrollUp"], note="zoom in #%d" % (i + 1), sleep_after=0.12)
            scroll_evs.append({"handled": ev.get("handled"), "elapsed": ev.get("elapsed")})
        self.zoom_steps = steps
        time.sleep(0.85)
        tz = self.set_target_z(CLOSE_TARGET_Z)
        time.sleep(0.35)
        info.update({"steps": steps, "scroll_events": scroll_evs, "after_zoom": self.camera_state(), "set_target_z": tz})
        self.check("real H input handled (HUD hidden)", bool(ev_h.get("handled")), info["h_event"])
        cam1 = info["after_zoom"]
        self.check("real wheel zoom moved follow camera closer",
                   steps > 0 and float(cam1.get("arm") or 9999.0) < arm0 - 150.0,
                   {"arm_before": arm0, "arm_after": cam1.get("arm"), "steps": steps})
        self.check("default follow camera offsets/lag/collision preserved during close framing",
                   cam1.get("socket_offset") == [0.0, 42.0, 0.0] and cam1.get("enable_camera_lag") is True
                   and cam1.get("do_collision_test") is True and cam1.get("use_pawn_control_rotation") is True,
                   {"socket": cam1.get("socket_offset"), "lag": cam1.get("enable_camera_lag"),
                    "collision": cam1.get("do_collision_test"), "useCtrl": cam1.get("use_pawn_control_rotation")})
        return info

    def restore_runtime(self) -> Dict[str, Any]:
        out = {"errors": []}
        try:
            if self.crouched_by_tool and self.actor is not None:
                ev = self.press(["C"], note="emergency crouch OFF", sleep_after=0.45)
                out["emergency_c_off"] = ev.get("handled")
                self.crouched_by_tool = False
            if self.zoom_steps > 0 and self.actor is not None:
                evs = []
                for i in range(self.zoom_steps):
                    ev = self.press(["MouseScrollDown"], note="zoom restore #%d" % (i + 1), sleep_after=0.12)
                    evs.append({"handled": ev.get("handled")})
                out["zoom_restore_events"] = evs
                self.zoom_steps = 0
            out["set_target_z_58"] = self.set_target_z(DEFAULT_TARGET_Z)
            if self.hud_hidden and self.actor is not None:
                ev = self.press(["H"], note="show HUD restore", sleep_after=0.35)
                out["h_restore_handled"] = ev.get("handled")
                self.hud_hidden = False
            time.sleep(0.8)
            out["camera_after"] = self.camera_state()
            cinfo = out["camera_after"]
            out["restored"] = bool(
                abs(float(cinfo.get("arm") or 0.0) - 740.0) < 30.0
                and cinfo.get("target_offset") == [0.0, 0.0, 58.0]
                and cinfo.get("socket_offset") == [0.0, 42.0, 0.0]
                and cinfo.get("enable_camera_lag") is True
                and cinfo.get("do_collision_test") is True
                and cinfo.get("use_pawn_control_rotation") is True
            )
            self.check("runtime framing restored (HUD, wheel zoom, TargetOffset Z=58, default camera flags)",
                       out["restored"], {"arm": cinfo.get("arm"), "target_offset": cinfo.get("target_offset"),
                                         "socket_offset": cinfo.get("socket_offset"), "hud_hidden": self.hud_hidden})
        except Exception as e:
            out["errors"].append(repr(e))
            self.errors.append("restore_runtime: %r" % (e,))
        return out

    # ---------------------------------------------------------------- metrics
    def valid_rows(self, rows: List[Dict[str, Any]], need_extras: bool = False) -> List[Dict[str, Any]]:
        need = lib.CORE_BONES + ["hand_l", "hand_r", "spine_04"]
        if need_extras:
            need += ["neck_01", "upperarm_l", "upperarm_r"]
        out = []
        for r in rows:
            if not (r.get("hero") and isinstance(r.get("bones"), dict) and r.get("ground_z") is not None):
                continue
            if any(not r["bones"].get(b) for b in need):
                continue
            out.append(r)
        return out

    def rows_to_records(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        recs = []
        for r in rows:
            recs.append({
                "bones": r["bones"],
                "ground_z": float(r["ground_z"]),
                "speed": float(r.get("speed2d", 0.0) or 0.0),
                "crouched": bool(r.get("crouched")),
                "anim": (r.get("source") or {}).get("anim_instance_class"),
            })
        return recs

    def _extra_metrics(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        def vv(r, b):
            p = r["bones"][b]
            return (float(p[0]), float(p[1]), float(p[2]))

        def sub(a, b):
            return (a[0] - b[0], a[1] - b[1], a[2] - b[2])

        def dot(a, b):
            return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

        def norm(a):
            return math.sqrt(max(0.0, dot(a, a)))

        def ang(a, b):
            na, nb = norm(a), norm(b)
            if na < 1e-9 or nb < 1e-9:
                return None
            return math.degrees(math.acos(max(-1.0, min(1.0, dot(a, b) / (na * nb)))))

        leans, arm_l, arm_r, hand_dz_l, hand_dz_r = [], [], [], [], []
        for r in records:
            pel, neck = vv(r, "pelvis"), vv(r, "neck_01")
            up = sub(neck, pel)
            leans.append(ang(up, (0.0, 0.0, 1.0)))
            for side in ("l", "r"):
                ua, hd = vv(r, "upperarm_" + side), vv(r, "hand_" + side)
                av = sub(hd, ua)
                a = ang(av, (0.0, 0.0, -1.0))
                dz = hd[2] - ua[2]
                if side == "l":
                    arm_l.append(a); hand_dz_l.append(dz)
                else:
                    arm_r.append(a); hand_dz_r.append(dz)

        def mean(vals):
            vals = [x for x in vals if x is not None]
            return round(sum(vals) / len(vals), 3) if vals else None

        return {
            "torso_lean_mean_deg": mean(leans),
            "arm_down_l_mean_deg": mean(arm_l),
            "arm_down_r_mean_deg": mean(arm_r),
            "hand_minus_upperarm_z_l_cm": mean(hand_dz_l),
            "hand_minus_upperarm_z_r_cm": mean(hand_dz_r),
        }

    def evaluate_stand(self, rows: List[Dict[str, Any]], label: str) -> Dict[str, Any]:
        vrows = self.valid_rows(rows, need_extras=True)
        if len(vrows) < 8:
            return {"label": label, "pass": False, "error": "insufficient valid samples: %d/%d" % (len(vrows), len(rows)),
                    "sample_count": len(vrows)}
        records = self.rows_to_records(vrows)
        agg = lib.aggregate_pose_records(records)
        lib_eval = lib.evaluate_idle_metrics(agg)
        extras = self._extra_metrics(records)
        checks = []
        series = agg.get("series", {})
        vals = {
            "pelvis_above_ground_mean_cm": agg.get("pelvis_above_ground_mean_cm"),
            "knee_ext_l_mean_deg": agg.get("knee_ext_l_mean_deg"),
            "knee_ext_r_mean_deg": agg.get("knee_ext_r_mean_deg"),
            "knee_ext_all_samples_min_deg": min((series.get("knee_ext_l") or {}).get("min") or 999,
                                                (series.get("knee_ext_r") or {}).get("min") or 999),
            "knee_ext_all_samples_max_deg": max((series.get("knee_ext_l") or {}).get("max") or 0,
                                                (series.get("knee_ext_r") or {}).get("max") or 0),
            "knee_ext_lr_diff_deg": agg.get("knee_ext_lr_diff_deg"),
            "ball_l_mean_cm": agg.get("ball_l_mean_cm"),
            "ball_r_mean_cm": agg.get("ball_r_mean_cm"),
            "ball_abs_worst_cm": agg.get("ball_abs_worst_cm"),
            "ball_lr_diff_cm": agg.get("ball_lr_diff_cm"),
            "foot_l_mean_cm": agg.get("foot_l_mean_cm"),
            "foot_r_mean_cm": agg.get("foot_r_mean_cm"),
            "head_above_ground_mean_cm": agg.get("head_above_ground_mean_cm"),
            "sway_head_max_disp_cm": agg.get("sway_head_max_disp_cm"),
            "sway_hand_l_max_disp_cm": agg.get("sway_hand_l_max_disp_cm"),
            "sway_hand_r_max_disp_cm": agg.get("sway_hand_r_max_disp_cm"),
            "sway_pelvis_max_disp_cm": agg.get("sway_pelvis_max_disp_cm"),
            "sway_foot_l_max_disp_cm": agg.get("sway_foot_l_max_disp_cm"),
            "sway_foot_r_max_disp_cm": agg.get("sway_foot_r_max_disp_cm"),
            "hero_speed_mean_cm_s": agg.get("hero_speed_mean_cm_s"),
        }
        vals.update(extras)
        for key, gate in STRICT_GATES.items():
            val = vals.get(key)
            ok = val is not None
            if ok and gate.get("min") is not None:
                ok = ok and float(val) >= float(gate["min"])
            if ok and gate.get("max") is not None:
                ok = ok and float(val) <= float(gate["max"])
            checks.append({"id": key, "value": val, "min": gate.get("min"), "max": gate.get("max"), "pass": bool(ok)})
        failed = [c["id"] for c in checks if not c["pass"]]
        anims = sorted({str((r.get("source") or {}).get("anim_instance_class")) for r in vrows})
        source_ok = all("ABP_GuardGaitSource" in a for a in anims)
        checks.append({"id": "source_anim_instance_abp_guard", "value": anims, "pass": bool(source_ok)})
        if not source_ok:
            failed.append("source_anim_instance_abp_guard")
        grounded = [r for r in vrows if r.get("crouched") is not True]
        if len(grounded) != len(vrows):
            checks.append({"id": "standing_not_crouched", "value": False, "pass": False})
            failed.append("standing_not_crouched")
        else:
            checks.append({"id": "standing_not_crouched", "value": True, "pass": True})
        return {
            "label": label,
            "pass": len(failed) == 0,
            "failed": failed,
            "sample_count": len(vrows),
            "aggregate": agg,
            "lib_eval": lib_eval,
            "strict_gates": STRICT_GATES,
            "strict_checks": checks,
            "values": vals,
            "extras": extras,
            "anim_instance_classes": anims,
        }

    def evaluate_crouch(self, rows: List[Dict[str, Any]], stand_agg: Dict[str, Any], label: str) -> Dict[str, Any]:
        vrows = self.valid_rows(rows)
        if len(vrows) < 4:
            return {"label": label, "pass": False, "error": "insufficient crouch samples: %d/%d" % (len(vrows), len(rows))}
        agg = lib.aggregate_pose_records(self.rows_to_records(vrows))
        ev = lib.evaluate_crouch_metrics(agg, stand_agg)
        crouched_flag = any(bool(r.get("crouched")) for r in vrows)
        caphs = sorted({round(float(r.get("caph") or 0.0), 1) for r in vrows})
        ok = bool(ev.get("pass") and crouched_flag)
        return {"label": label, "pass": ok, "sample_count": len(vrows), "aggregate": agg,
                "evaluation": ev, "crouched_flag_true": crouched_flag, "caph_values": caphs}

    # ---------------------------------------------------------------- logs
    def read_log_slice(self) -> Dict[str, Any]:
        if not LOG_PATH.exists():
            return {"exists": False, "lines": [], "slice": []}
        full = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        idx = full.rfind("ThreeBodyHeroNext: HERO_LOAD_REQUEST")
        from_load = idx >= 0
        text = full[idx:] if from_load else (full[self.log_start:] if 0 <= self.log_start <= len(full) else full)
        keys = ("HERO_GAIT", "HERO_ANIM", "HERO_LOAD", "HERO_STATE", "HERO_BUILD", "HERO_CROUCH", "HERO_TUNING")
        lines = [ln for ln in text.splitlines() if any(k in ln for k in keys)]
        gait = [ln for ln in lines if "HERO_GAIT" in ln]
        roles = sorted(set(re.findall(r"HERO_GAIT driver=\w+ role=([a-z_]+)", "\n".join(gait))))
        return {
            "exists": True,
            "from_last_load_request": from_load,
            "slice_all": lines[-400:],
            "gait": gait[-240:],
            "roles_seen": roles,
            "errors": [ln for ln in lines if any(k in ln for k in ("HERO_LOAD_ERROR", "HERO_GAIT_FALLBACK", "HERO_GAIT_MONTAGE_FAIL", "HERO_GAIT_SEQ_SKIP"))],
        }

    def log_checks(self, log: Dict[str, Any], stage: str = "") -> Dict[str, Any]:
        gait = log.get("gait") or []
        checks = {
            "log_driver_ready_abp": any("HERO_GAIT_READY" in l and "driver=abp" in l and "ABP_GuardGaitSource" in l for l in gait),
            "log_no_fallback": not any("HERO_GAIT_FALLBACK" in l for l in gait),
            "log_no_montage_fail": not any("HERO_GAIT_MONTAGE_FAIL" in l for l in gait),
            "log_no_load_error": not any("HERO_LOAD_ERROR" in l for l in (log.get("slice_all") or [])),
            "log_idle_role_seen": any("HERO_GAIT driver=abp role=idle" in l for l in gait),
        }
        for k, v in checks.items():
            self.check(("reenter " if stage == "reenter" else "") + k, bool(v), None)
        return checks

    # ---------------------------------------------------------------- full mode
    def _log_sections_after(self, byte_pos: int) -> Dict[str, Any]:
        data = LOG_PATH.read_bytes()
        text = data[byte_pos:].decode("utf-8", "replace") if 0 <= byte_pos <= len(data) else data.decode("utf-8", "replace")
        gait = [ln for ln in text.splitlines() if "HERO_GAIT" in ln]
        return {"gait": gait, "roles": sorted(set(re.findall(r"HERO_GAIT driver=\w+ role=([a-z_]+)", "\n".join(gait))))}

    def _find_sun_yaw(self) -> Dict[str, Any]:
        try:
            lights = py_call(self.obs, SUN_CODE)
            if isinstance(lights, list) and lights:
                sun = None
                for l in lights:
                    if l.get("atmosphere"):
                        sun = l; break
                if sun is None:
                    sun = max(lights, key=lambda x: float(x.get("intensity") or 0.0))
                f = sun.get("forward") or [1.0, 0.0, 0.0]
                yaw = round(math.degrees(math.atan2(float(f[1]), float(f[0]))), 3)
                self.lit_ctrl_yaw = yaw
                return {"sun": sun, "lit_ctrl_yaw": yaw}
        except Exception as e:
            self.warnings.append("sun query failed: %r" % (e,))
        return {"sun": None, "lit_ctrl_yaw": self.lit_ctrl_yaw, "fallback": True}

    def _view_yaw(self, view: str, ctrl_yaw: float) -> float:
        if view == "front":
            return wrap_deg(ctrl_yaw + 180.0)
        if view == "back":
            return wrap_deg(ctrl_yaw)
        if view == "side_R":
            return wrap_deg(ctrl_yaw + 90.0)
        if view == "side_L":
            return wrap_deg(ctrl_yaw - 90.0)
        return wrap_deg(ctrl_yaw)

    def run_full(self):
        self.report.update({"mode": "full", "tag": self.args.tag, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        self.connect()
        ready = self.wait_ready()
        self.report["ready"] = ready
        time.sleep(max(0.6, self.args.settle))
        try:
            cam_default = self.camera_state()
            self.report["camera_default"] = cam_default
            self.check("initial camera is default follow camera (arm~740, target_offset Z=58, socket (0,42,0))",
                       abs(float(cam_default.get("arm") or 0) - 740.0) < 30.0
                       and cam_default.get("target_offset") == [0.0, 0.0, 58.0]
                       and cam_default.get("socket_offset") == [0.0, 42.0, 0.0],
                       {"arm": cam_default.get("arm"), "target_offset": cam_default.get("target_offset"),
                        "socket_offset": cam_default.get("socket_offset")})
            self.report["sun"] = self._find_sun_yaw()

            # 1) default view at spawn (HUD visible, default camera) + zero-input sampling
            self.report["default_view_shot"] = self.capture("01_default_view_spawn_hud.png", 1280, "default spawn view with HUD before any framing change")
            spawn_rows = self.sample_for(self.args.duration, self.args.interval)
            self.raw_samples["spawn_idle"] = spawn_rows
            self.report["idle_spawn"] = self.evaluate_stand(spawn_rows, "spawn_idle")
            self.report["idle_spawn"]["shot"] = "screenshots/01_default_view_spawn_hud.png"
            spawn_eval = self.report["idle_spawn"]
            self.check("zero-input idle at default spawn passes stand gates", spawn_eval.get("pass") is True,
                       {"failed": spawn_eval.get("failed"), "sample_count": spawn_eval.get("sample_count")})

            # 2) QA-standard close framing: H hide HUD, real wheel zoom, TargetOffset Z=18
            self.report["framing"] = self.setup_close_framing()
            ctrl = self.lit_ctrl_yaw

            # 3) idle front lit close (matches existing QA 003 framing) + primary zero-input sampling
            self.report["teleport_front"] = self.teleport(self._view_yaw("front", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.85)
            self.report["idle_front_shot"] = self.capture("02_idle_front_lit_close.png", 960, "idle front lit close framing (QA-style)")
            front_rows = self.sample_for(self.args.duration, self.args.interval)
            self.raw_samples["idle_front"] = front_rows
            self.report["idle_front"] = self.evaluate_stand(front_rows, "idle_front")
            self.report["idle_front"]["shot"] = "screenshots/02_idle_front_lit_close.png"
            idle_eval = self.report["idle_front"]
            self.check("zero-input idle front passes strict stand gates (pelvis/knee 150-165/no hyperextension/feet/sway)", idle_eval.get("pass") is True,
                       {"failed": idle_eval.get("failed"), "values": idle_eval.get("values"), "sample_count": idle_eval.get("sample_count")})

            # 4) idle side lit close
            self.report["teleport_side"] = self.teleport(self._view_yaw("side_R", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.8)
            self.report["idle_side_shot"] = self.capture("03_idle_side_lit_close.png", 960, "idle side lit close framing (QA-style)")
            side_rows = self.sample_for(1.2, self.args.interval)
            self.raw_samples["idle_side"] = side_rows
            self.report["idle_side"] = self.evaluate_stand(side_rows, "idle_side")
            self.report["idle_side"]["shot"] = "screenshots/03_idle_side_lit_close.png"
            self.check("zero-input idle side passes strict stand gates", self.report["idle_side"].get("pass") is True,
                       {"failed": self.report["idle_side"].get("failed")})

            # 5) start walking (real W hold) -> release -> return to stand + stop shots
            walk = {"steps": [{"keys": ["W"], "duration": self.args.walk_hold}]}
            self.teleport(self._view_yaw("back", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.6)
            pre_rows = [self.sample() for _ in range(9)]
            pre_eval = self.evaluate_stand(pre_rows, "pre_walk_idle")
            walk["pre_idle"] = pre_eval
            log_pos_walk = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
            hold_state: Dict[str, Any] = {}

            def actor_walk():
                hold_state["start_wall"] = time.time()
                try:
                    hold_state["event"] = self.apply_input(["W"], self.args.walk_hold, note="start walking W hold")
                except Exception as e:
                    hold_state["error"] = repr(e)
                hold_state["end_wall"] = time.time()

            th = threading.Thread(target=actor_walk, daemon=True)
            th.start()
            walk_rows: List[Dict[str, Any]] = []
            while th.is_alive():
                try:
                    walk_rows.append(self.sample())
                except Exception as e:
                    walk_rows.append({"error": repr(e), "host_wall": round(time.time(), 4)})
                time.sleep(0.045)
            th.join(timeout=5.0)
            release_wall = float(hold_state.get("end_wall") or time.time())
            self.raw_samples["walk_hold"] = walk_rows
            hold_valid = self.valid_rows(walk_rows)
            speeds = [float(r.get("speed2d") or 0.0) for r in hold_valid]
            locs = [r.get("loc") for r in hold_valid if r.get("loc")]
            moved = 0.0
            if len(locs) >= 2:
                moved = math.dist(locs[0][:2], locs[-1][:2])
            wev = hold_state.get("event") or {}
            walk.update({
                "event_handled": bool(wev.get("handled")),
                "start_wall": hold_state.get("start_wall"),
                "release_wall": release_wall,
                "sample_count": len(hold_valid),
                "max_speed_cm_s": round(max(speeds), 2) if speeds else 0.0,
                "mean_speed_cm_s": round(sum(speeds) / len(speeds), 2) if speeds else 0.0,
                "moved_xy_cm": round(moved, 2),
                "anim_instance_classes": sorted({str((r.get("source") or {}).get("anim_instance_class")) for r in hold_valid}),
            })
            self.check("W start handled and hero really starts moving", bool(wev.get("handled")) and (max(speeds) if speeds else 0.0) > 80.0 and moved > 60.0,
                       {"handled": wev.get("handled"), "max_speed_cm_s": walk["max_speed_cm_s"],
                        "mean_speed_cm_s": walk["mean_speed_cm_s"], "moved_xy_cm": walk["moved_xy_cm"],
                        "samples": len(hold_valid)})
            # post-release sampling + two stop-transition frames (0.35s / 0.90s)
            post_rows: List[Dict[str, Any]] = []
            stop_shot_targets = [(0.35, "04_stop_release_0.35s.png"), (0.90, "05_stop_release_0.90s.png")]
            stop_shots = []
            t_end = release_wall + self.args.post_hold
            screen_events = []
            while time.time() < t_end:
                elapsed = time.time() - release_wall
                if stop_shot_targets and elapsed >= stop_shot_targets[0][0]:
                    off, fname = stop_shot_targets.pop(0)
                    rec = self.capture(fname, 960, "stop transition %.2fs after W release" % off)
                    rec["release_offset_s"] = round(time.time() - release_wall, 3)
                    stop_shots.append(rec)
                    screen_events.append({"offset": rec["release_offset_s"], "file": rec["file"]})
                try:
                    post_rows.append(self.sample())
                except Exception as e:
                    post_rows.append({"error": repr(e), "host_wall": round(time.time(), 4)})
                time.sleep(0.05)
            self.raw_samples["walk_post_release"] = post_rows
            # metrics on settled post-release tail (>= 1.05s after release)
            settled_rows = [r for r in post_rows if float(r.get("host_wall") or 0.0) >= release_wall + 1.05]
            stop_eval = self.evaluate_stand(settled_rows, "post_walk_release_stand")
            post_valid = self.valid_rows(post_rows)
            last_speed = float(post_valid[-1].get("speed2d") or 0.0) if post_valid else None
            time_to_slow = None
            for r in post_valid:
                if float(r.get("speed2d") or 0.0) <= 1.0:
                    time_to_slow = round(float(r.get("host_wall") or 0.0) - release_wall, 3)
                    break
            walk.update({
                "post_sample_count": len(post_valid),
                "settled_sample_count": stop_eval.get("sample_count"),
                "last_speed_cm_s": last_speed,
                "time_to_speed_le_1cm_s_after_release": time_to_slow,
                "stop_eval": stop_eval,
                "stop_shots": stop_shots,
            })
            self.report["walk"] = walk
            self.check("after releasing W hero returns to zero-speed standing idle (strict gates)",
                       stop_eval.get("pass") is True and (last_speed is not None and last_speed <= 5.0),
                       {"failed": stop_eval.get("failed"), "last_speed_cm_s": last_speed,
                        "settled_samples": stop_eval.get("sample_count"), "values": stop_eval.get("values")})
            log_walk = self._log_sections_after(log_pos_walk)
            walk["log_roles"] = log_walk["roles"]
            self.check("walk start/stop logged non-idle role then idle role (no fallback)",
                       any(r != "idle" and r != "crouch_idle" for r in log_walk["roles"])
                       and "idle" in log_walk["roles"]
                       and not any("HERO_GAIT_FALLBACK" in l for l in log_walk["gait"]),
                       {"roles": log_walk["roles"]})
            # settled front stop screenshot (teleport only for view framing, state already standing)
            self.teleport(self._view_yaw("front", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.8)
            self.report["stopped_idle_front_shot"] = self.capture("06_stopped_idle_front.png", 960, "settled standing idle front after W release/stop")
            stop_front_rows = self.sample_for(1.2, self.args.interval)
            self.raw_samples["stopped_front"] = stop_front_rows
            self.report["stopped_front"] = self.evaluate_stand(stop_front_rows, "stopped_front_idle")
            self.report["stopped_front"]["shot"] = "screenshots/06_stopped_idle_front.png"
            self.check("stopped front idle passes strict stand gates", self.report["stopped_front"].get("pass") is True,
                       {"failed": self.report["stopped_front"].get("failed")})

            # 6) explicit crouch (real C) -> crouch idle -> C again -> stand
            log_pos_crouch = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
            ev_c_on = self.press(["C"], note="explicit crouch ON (real C)", sleep_after=0.90)
            self.crouched_by_tool = bool(ev_c_on.get("handled"))
            crouch_rows = self.sample_for(self.args.crouch_duration, self.args.interval)
            self.raw_samples["crouch_idle"] = crouch_rows
            crouch_eval = self.evaluate_crouch(crouch_rows, idle_eval["aggregate"], "crouch_idle")
            crouch_shot = self.capture("07_crouch_idle_front.png", 960, "explicit crouch idle (C pressed)")
            self.report["crouch"] = {
                "press_c_on": {"handled": ev_c_on.get("handled"), "elapsed": ev_c_on.get("elapsed"), "result": ev_c_on.get("result")},
                "evaluation": crouch_eval,
                "shot": crouch_shot["file"],
            }
            self.check("explicit C crouch enters real crouch idle", bool(ev_c_on.get("handled")) and crouch_eval.get("pass") is True,
                       {"handled": ev_c_on.get("handled"), "pass": crouch_eval.get("pass"),
                        "failed": (crouch_eval.get("evaluation") or {}).get("failed"),
                        "pelvis": (crouch_eval.get("aggregate") or {}).get("pelvis_above_ground_mean_cm"),
                        "caph": crouch_eval.get("caph_values")})
            ev_c_off = self.press(["C"], note="explicit crouch OFF (real C)", sleep_after=1.05)
            self.crouched_by_tool = False
            stand_after_rows = self.sample_for(self.args.duration, self.args.interval)
            self.raw_samples["stand_after_crouch"] = stand_after_rows
            stand_after_eval = self.evaluate_stand(stand_after_rows, "stand_after_crouch")
            self.report["teleport_front_after_crouch"] = self.teleport(self._view_yaw("front", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.8)
            stand_after_shot = self.capture("08_stand_after_crouch_front.png", 960, "standing idle restored after second C")
            stand_after_eval["shot"] = stand_after_shot["file"]
            self.report["stand_after_crouch"] = {
                "press_c_off": {"handled": ev_c_off.get("handled"), "elapsed": ev_c_off.get("elapsed"), "result": ev_c_off.get("result")},
                "evaluation": stand_after_eval,
            }
            self.check("second C exits crouch and returns to standing idle (strict gates)",
                       bool(ev_c_off.get("handled")) and stand_after_eval.get("pass") is True,
                       {"handled": ev_c_off.get("handled"), "failed": stand_after_eval.get("failed"),
                        "values": stand_after_eval.get("values")})
            log_crouch = self._log_sections_after(log_pos_crouch)
            self.report["crouch"]["log_roles"] = log_crouch["roles"]
            self.check("crouch idle role logged and no fallback",
                       "crouch_idle" in log_crouch["roles"] and "idle" in log_crouch["roles"]
                       and not any("HERO_GAIT_FALLBACK" in l for l in log_crouch["gait"]),
                       {"roles": log_crouch["roles"], "gait_tail": log_crouch["gait"][-12:]})

            # 7) final logs/instance checks for the whole full run
            log = self.read_log_slice()
            log_checks = self.log_checks(log, "full")
            self.report["logs"] = {"checks": log_checks, "roles_seen": log.get("roles_seen"),
                                   "errors": log.get("errors"), "gait_tail": (log.get("gait") or [])[-30:],
                                   "slice_tail": (log.get("slice_all") or [])[-60:]}
            (self.out_dir / "logs_slice.log").write_text("\n".join(log.get("slice_all") or []), encoding="utf-8")
            self.report["host_files"] = {
                rel: sha256_file(REPO / rel) for rel in (
                    "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
                    "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
                    "Saved/GaitStudio/runtime_tuning.json",
                )
            }
        finally:
            try:
                self.report["restore"] = self.restore_runtime()
            except Exception as e:
                self.report.setdefault("restore", {})["errors"] = [repr(e)]
                self.errors.append("restore_runtime outer: %r" % (e,))
            self.finish()

    # ---------------------------------------------------------------- reenter mode
    def run_reenter(self):
        self.report.update({"mode": "reenter", "tag": self.args.tag, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        self.connect()
        ready = self.wait_ready()
        self.report["ready"] = ready
        time.sleep(max(0.6, self.args.settle))
        try:
            cam_default = self.camera_state()
            self.report["camera_default"] = cam_default
            self.report["world_time_at_connect"] = cam_default.get("world_time")
            self.check("re-entered PIE has fresh world time and default follow camera",
                       float(cam_default.get("world_time") or 999) < 120.0
                       and abs(float(cam_default.get("arm") or 0) - 740.0) < 30.0
                       and cam_default.get("target_offset") == [0.0, 0.0, 58.0]
                       and cam_default.get("socket_offset") == [0.0, 42.0, 0.0],
                       {"world_time": cam_default.get("world_time"), "arm": cam_default.get("arm"),
                        "target_offset": cam_default.get("target_offset"), "socket_offset": cam_default.get("socket_offset")})
            self.report["sun"] = self._find_sun_yaw()
            self.report["default_view_shot"] = self.capture("10_reenter_default_view_spawn_hud.png", 1280, "re-entered PIE default spawn view with HUD")
            spawn_rows = self.sample_for(self.args.duration, self.args.interval)
            self.raw_samples["reenter_spawn_idle"] = spawn_rows
            self.report["idle_spawn"] = self.evaluate_stand(spawn_rows, "reenter_spawn_idle")
            self.report["idle_spawn"]["shot"] = "screenshots/10_reenter_default_view_spawn_hud.png"
            self.check("re-enter zero-input idle at default spawn passes strict stand gates", self.report["idle_spawn"].get("pass") is True,
                       {"failed": self.report["idle_spawn"].get("failed"), "sample_count": self.report["idle_spawn"].get("sample_count")})
            self.report["framing"] = self.setup_close_framing()
            ctrl = self.lit_ctrl_yaw
            self.report["teleport_front"] = self.teleport(self._view_yaw("front", ctrl), ctrl, target_z=CLOSE_TARGET_Z, settle=0.85)
            self.report["idle_front_shot"] = self.capture("11_reenter_idle_front_lit_close.png", 960, "re-entered PIE idle front lit close framing")
            front_rows = self.sample_for(self.args.duration, self.args.interval)
            self.raw_samples["reenter_front_idle"] = front_rows
            self.report["idle_front"] = self.evaluate_stand(front_rows, "reenter_idle_front")
            self.report["idle_front"]["shot"] = "screenshots/11_reenter_idle_front_lit_close.png"
            self.check("re-enter zero-input idle front passes strict stand gates", self.report["idle_front"].get("pass") is True,
                       {"failed": self.report["idle_front"].get("failed"), "values": self.report["idle_front"].get("values")})
            log = self.read_log_slice()
            log_checks = self.log_checks(log, "reenter")
            self.report["logs"] = {"checks": log_checks, "roles_seen": log.get("roles_seen"),
                                   "errors": log.get("errors"), "gait_tail": (log.get("gait") or [])[-30:],
                                   "slice_tail": (log.get("slice_all") or [])[-60:]}
            (self.out_dir / "logs_slice.log").write_text("\n".join(log.get("slice_all") or []), encoding="utf-8")
            self.report["host_files"] = {
                rel: sha256_file(REPO / rel) for rel in (
                    "Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset",
                    "Content/Guard/GaitStudio/BS_GuardGaitStand.uasset",
                    "Saved/GaitStudio/runtime_tuning.json",
                )
            }
        finally:
            try:
                self.report["restore"] = self.restore_runtime()
            except Exception as e:
                self.report.setdefault("restore", {})["errors"] = [repr(e)]
                self.errors.append("restore_runtime outer: %r" % (e,))
            self.finish_reenter()

    # ---------------------------------------------------------------- finish
    def _write_common(self):
        self.report["checks"] = self.checks
        self.report["warnings"] = self.warnings
        self.report["errors"] = self.errors + [c["name"] for c in self.checks if not c["pass"]]
        self.report["shots"] = self.shots
        self.report["input_events"] = self.input_events
        self.report["raw_sample_files"] = {}
        for k, rows in self.raw_samples.items():
            name = "samples_%s.json" % k
            self.save_json(name, rows)
            self.report["raw_sample_files"][k] = name
        self.save_json("shots.json", {"shots": self.shots})
        self.save_json("input_events.json", self.input_events)

    def finish(self):
        self._write_common()
        ok = bool(not [c for c in self.checks if not c["pass"]] and not self.errors)
        # ensure every check category expected for full mode exists
        for req in ("zero-input idle front passes strict stand gates", "W start handled and hero really starts moving",
                    "after releasing W hero returns to zero-speed standing idle (strict gates)",
                    "explicit C crouch enters real crouch idle", "second C exits crouch and returns to standing idle (strict gates)"):
            if not any(req in c["name"] for c in self.checks):
                ok = False
                self.errors.append("missing required check: " + req)
        self.report["ok"] = ok
        self.report["failed_checks"] = [c["name"] for c in self.checks if not c["pass"]]
        self.report["errors"] = self.errors
        self.save_json("report.json", self.report)
        print("FULL verify ok=%s checks=%d failed=%d out=%s" % (
            ok, len(self.checks), len(self.report["failed_checks"]), self.out_dir))
        for c in self.checks:
            if not c["pass"]:
                print("  FAIL:", c["name"], json.dumps(c.get("detail"), ensure_ascii=False)[:500])
        if isinstance(self.report.get("idle_front"), dict):
            v = self.report["idle_front"].get("values") or {}
            print("  idle_front: pelvis=%.2fcm knee=%.1f/%.1f deg ball=%.2f/%.2f cm foot=%.2f/%.2f cm head=%.2f cm" % (
                v.get("pelvis_above_ground_mean_cm") or -1, v.get("knee_ext_l_mean_deg") or -1,
                v.get("knee_ext_r_mean_deg") or -1, v.get("ball_l_mean_cm") or 0, v.get("ball_r_mean_cm") or 0,
                v.get("foot_l_mean_cm") or 0, v.get("foot_r_mean_cm") or 0, v.get("head_above_ground_mean_cm") or -1))

    def finish_reenter(self):
        self._write_common()
        ok = bool(not [c for c in self.checks if not c["pass"]] and not self.errors)
        self.report["ok"] = ok
        self.report["failed_checks"] = [c["name"] for c in self.checks if not c["pass"]]
        self.report["errors"] = self.errors
        self.save_json("report.json", self.report)
        print("REENTER verify ok=%s checks=%d failed=%d out=%s" % (
            ok, len(self.checks), len(self.report["failed_checks"]), self.out_dir))
        for c in self.checks:
            if not c["pass"]:
                print("  FAIL:", c["name"], json.dumps(c.get("detail"), ensure_ascii=False)[:500])


def main() -> int:
    ap = argparse.ArgumentParser(description="Focused official-MCP PIE verifier for IdleRescue")
    ap.add_argument("--expected-pid", type=int, default=11876)
    ap.add_argument("--mode", choices=["full", "reenter"], default="full")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tag", default="idle_rescue")
    ap.add_argument("--url", default=rm.DEFAULT_URL)
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--settle", type=float, default=1.0)
    ap.add_argument("--duration", type=float, default=2.2)
    ap.add_argument("--interval", type=float, default=0.055)
    ap.add_argument("--walk-hold", type=float, default=1.5)
    ap.add_argument("--post-hold", type=float, default=2.8)
    ap.add_argument("--crouch-duration", type=float, default=1.0)
    args = ap.parse_args()
    v = Verifier(args)
    try:
        if args.mode == "full":
            v.run_full()
        else:
            v.run_reenter()
        rep = v.report
        return 0 if rep.get("ok") else 1
    except Exception as e:
        import traceback
        v.report.setdefault("mode", args.mode)
        v.report["fatal"] = traceback.format_exc()
        v.report["ok"] = False
        v.report["errors"] = (v.report.get("errors") or []) + ["fatal: %r" % (e,)]
        v.save_json("report.json", v.report)
        print("VERIFY FATAL: %r" % (e,))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
