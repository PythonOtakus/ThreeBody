#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE CameraReview verification for the mouse-Y (LookUp) direction fix.

Runs inside an already-running Selected Viewport PIE of the resident editor
(PID checked by ResidentMcpClient). Uses only the official local editor MCP:
  * InputToolset.InputToolset.ApplyInput for low-level key/axis injection
  * PythonScriptingTools.execute_python for read-only sampling and test setup
  * SceneCaptureToolset.SceneCaptureToolset.CaptureGameViewport for PNGs
  * Perf-free, no editor restart, no standalone process, no system mouse.

Injected input is labeled honestly: physical mouse events are not generated.
Official axis injection of key "MouseY"/"MouseX" with a float X value goes
through the same legacy axis mapping / PlayerController path that a physical
mouse delta uses. UE engine source (SceneViewport.cpp) maps physical mouse UP
to positive MouseY, so the target behavior is:
  MouseY > 0  -> Pitch increases (look up)
  MouseY < 0  -> Pitch decreases (look down)
  MouseX > 0  -> Yaw increases (turn right), MouseX < 0 -> Yaw decreases.

Never starts/stops PIE, never edits files outside its own output directory.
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

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
from resident_mcp import (  # type: ignore
    ResidentMcpClient, add_common_args, ensure_dir, extract_png_bytes,
    get_pie_world, iso_now,
)

OUT_ROOT = PROJECT_ROOT / "Saved" / "CameraReview"

TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"

_STATE = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
pcm = pc.get_editor_property("player_camera_manager")
cr = pc.get_control_rotation()
cam = pcm.get_camera_rotation()
cl = pcm.get_camera_location()
vt = pc.get_view_target()
hero = unreal.GameplayStatics.get_player_character(w, 0)
hl = hero.get_actor_location() if hero else None
hr = hero.get_actor_rotation() if hero else None
def r(x): return round(float(x), 4)
json.dumps({
  "control": {"pitch": r(cr.pitch), "yaw": r(cr.yaw), "roll": r(cr.roll)},
  "camera": {"pitch": r(cam.pitch), "yaw": r(cam.yaw), "roll": r(cam.roll)},
  "cameraLocation": [r(cl.x), r(cl.y), r(cl.z)] if cl else None,
  "fov": r(pcm.get_fov_angle()),
  "showMouseCursor": bool(pc.get_editor_property("show_mouse_cursor")),
  "viewTarget": str(vt.get_class().get_name()) if vt else None,
  "viewTargetName": str(vt.get_name()) if vt else None,
  "heroLocation": [r(hl.x), r(hl.y), r(hl.z)] if hl else None,
  "heroRotation": {"pitch": r(hr.pitch), "yaw": r(hr.yaw), "roll": r(hr.roll)} if hr else None,
  "worldTime": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
})
"""

_MAPPING = r"""
import unreal, json
s = unreal.InputSettings.get_input_settings()
axis_mappings = []
for m in s.get_editor_property("axis_mappings"):
    axis_mappings.append({
        "axis": str(m.get_editor_property("axis_name")),
        "key": str(m.get_editor_property("key").get_editor_property("key_name")),
        "scale": float(m.get_editor_property("scale")),
    })
axis_config = []
for e in s.get_editor_property("axis_config"):
    kn = str(e.get_editor_property("axis_key_name"))
    if kn in ("MouseX", "MouseY"):
        p = e.get_editor_property("axis_properties")
        axis_config.append({
            "key": kn,
            "sensitivity": float(p.get_editor_property("sensitivity")),
            "deadzone": float(p.get_editor_property("dead_zone")),
            "exponent": float(p.get_editor_property("exponent")),
            "invert": bool(p.get_editor_property("invert")),
        })
player_input_info = None
try:
    w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    pc = unreal.GameplayStatics.get_player_controller(w, 0)
    pi = pc.get_editor_property("player_input")
    player_input_info = {"class": pi.get_class().get_name() if pi else None}
    if pi:
        try:
            player_input_info["invertedAxis"] = [str(x) for x in pi.get_editor_property("inverted_axis")]
        except Exception as exc:
            player_input_info["invertedAxisNote"] = str(exc)
except Exception as exc:
    player_input_info = {"note": str(exc)}
json.dumps({
  "axisMappings": axis_mappings,
  "lookUp": [m for m in axis_mappings if m["axis"] == "LookUp"],
  "turn": [m for m in axis_mappings if m["axis"] == "Turn"],
  "axisConfig": axis_config,
  "enableLegacyInputScales": bool(s.get_editor_property("enable_legacy_input_scales")),
  "enableFovScaling": bool(s.get_editor_property("enable_fov_scaling")),
  "enableMouseSmoothing": bool(s.get_editor_property("enable_mouse_smoothing")),
  "fovScale": float(s.get_editor_property("fov_scale")),
  "playerInputInfo": player_input_info,
})
"""

_RESET_POSE = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
pc.set_control_rotation(unreal.Rotator(pitch=__PITCH__, yaw=__YAW__, roll=0.0))
json.dumps({"ok": True})
"""

_TELEPORT_BOX = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or h is None:
    raise RuntimeError('no PIE controller/character')
h.set_actor_location(unreal.Vector(x=-69440.0, y=19275.0, z=1335.0), False, True)
h.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=43.6, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=-6.0, yaw=75.0, roll=0.0))
json.dumps({"ok": True})
"""


def _parse(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        return _parse(value["returnValue"])
    return value


class Review:
    def __init__(self, client: ResidentMcpClient, ref: str, out_dir: Path, tag: str) -> None:
        self.c = client
        self.ref = ref
        self.out_dir = out_dir
        self.tag = tag
        self.shots_dir = ensure_dir(out_dir / "screenshots")
        self.screenshots: Dict[str, Any] = {}
        self.checks: List[Dict[str, Any]] = []
        self.tests: Dict[str, Any] = {}
        self.mapping: Dict[str, Any] = {}
        self.summary: Dict[str, Any] = {}

    # ------------------------------------------------------------ helpers
    def py(self, code: str) -> Any:
        return _parse(self.c.execute_python(code))

    def state(self) -> Dict[str, Any]:
        val = self.py(_STATE)
        if not isinstance(val, dict) or "control" not in val:
            raise RuntimeError("unexpected PIE state result: %r" % (val,))
        return val

    def set_pose(self, pitch: float, yaw: float) -> None:
        code = (_RESET_POSE
                .replace("__PITCH__", repr(float(pitch)))
                .replace("__YAW__", repr(float(yaw))))
        self.py(code)
        time.sleep(0.12)

    def apply_key(self, key: str, x: float, duration: float = 0.2) -> Any:
        res = self.c.apply_input(
            [{"key": {"keyName": key}, "value": {"x": float(x), "y": 0.0, "z": 0.0}}],
            duration=float(duration), world_ref=self.ref,
        )
        time.sleep(0.12)
        return res

    def capture(self, name: str) -> Dict[str, Any]:
        raw = self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280,
        })
        png = extract_png_bytes(raw)
        safe = "%s_%s" % (self.tag, name)
        path = self.shots_dir / safe
        path.write_bytes(png)
        info = {
            "file": str(path),
            "bytes": len(png),
            "sha256": hashlib.sha256(png).hexdigest(),
        }
        self.screenshots[name] = info
        return info

    def check(self, name: str, cond: bool, detail: Any) -> bool:
        self.checks.append({"name": name, "pass": bool(cond), "detail": detail})
        return bool(cond)

    @staticmethod
    def d(before: Dict[str, Any], after: Dict[str, Any], group: str, axis: str) -> float:
        return round(float(after[group][axis]) - float(before[group][axis]), 4)

    def base(self, pitch: float, yaw: float) -> Dict[str, Any]:
        self.set_pose(pitch, yaw)
        return self.state()

    def expected_delta(self, x: float, mult: float, fov: float) -> float:
        fov_scale = float(self.mapping.get("fovScale", 0.011110000312328339))
        sens = 0.07
        return float(x) * sens * (fov_scale * float(fov)) * mult

    # ------------------------------------------------------------ tests
    def test_mapping(self) -> None:
        m = self.mapping
        disk_path = PROJECT_ROOT / "Config" / "DefaultInput.ini"
        disk_raw = disk_path.read_bytes()
        disk_text = disk_raw.decode("utf-8-sig", "replace")
        disk = {
            "path": str(disk_path),
            "sha256": hashlib.sha256(disk_raw).hexdigest(),
            "hasLookUpPlus1": '+AxisMappings=(AxisName="LookUp",Scale=1.000000,Key=MouseY)' in disk_text,
            "hasLookUpMinus1": '+AxisMappings=(AxisName="LookUp",Scale=-1.000000,Key=MouseY)' in disk_text,
            "invertedAxisLines": [ln.strip() for ln in disk_text.splitlines()
                                  if "InvertedAxis" in ln and not ln.strip().startswith("-")],
        }
        m["disk"] = disk
        look = m.get("lookUp") or []
        turn = m.get("turn") or []
        cfg = {c["key"]: c for c in m.get("axisConfig", [])}
        ok_look = (len(look) == 1 and look[0]["key"] == "MouseY" and abs(look[0]["scale"] - 1.0) < 1e-6)
        ok_turn = (len(turn) == 1 and turn[0]["key"] == "MouseX" and abs(turn[0]["scale"] - 1.0) < 1e-6)
        self.check("mapping.LookUp_MouseY_scale_plus1", ok_look, look)
        self.check("mapping.Turn_MouseX_scale_plus1", ok_turn, turn)
        sens_ok = True
        for key in ("MouseX", "MouseY"):
            c = cfg.get(key, {})
            sens_ok = sens_ok and abs(c.get("sensitivity", 0.0) - 0.07) < 1e-6 and abs(c.get("deadzone", 1.0)) < 1e-9 \
                and abs(c.get("exponent", 0.0) - 1.0) < 1e-6 and c.get("invert", True) is False
        self.check("mapping.axis_config_MouseX_MouseY_unchanged", sens_ok, cfg)
        self.check("mapping.legacy_scales_on", m.get("enableLegacyInputScales") is True, m.get("enableLegacyInputScales"))
        self.check("mapping.fov_scaling_on", m.get("enableFovScaling") is True, m.get("enableFovScaling"))
        self.check("mapping.mouse_smoothing_off", m.get("enableMouseSmoothing") is False, m.get("enableMouseSmoothing"))
        self.check("mapping.fov_scale_0.01111_unchanged", abs(float(m.get("fovScale", 0.0)) - 0.01111) < 1e-5, m.get("fovScale"))
        self.check("mapping.disk_DefaultInput_LookUp_plus1_no_InvertedAxis",
                   bool(disk.get("hasLookUpPlus1")) and not disk.get("hasLookUpMinus1") and not disk.get("invertedAxisLines"),
                   disk)

    def test_neutral(self) -> None:
        s0 = self.state()
        time.sleep(0.3)
        s1 = self.state()
        dp = self.d(s0, s1, "control", "pitch")
        dy = self.d(s0, s1, "control", "yaw")
        dcp = self.d(s0, s1, "camera", "pitch")
        ok = abs(dp) < 1e-3 and abs(dy) < 1e-3 and abs(dcp) < 1e-3
        self.tests["neutral_no_input"] = {"before": s0, "after": s1, "dControlPitch": dp, "dControlYaw": dy, "dCameraPitch": dcp}
        self.check("neutral.no_drift", ok, {"dControlPitch": dp, "dControlYaw": dy, "dCameraPitch": dcp})

    def test_mouseY(self, name: str, x: float, expect_sign: int, pitch0: float = 10.0, yaw0: float = 0.0) -> Dict[str, Any]:
        before = self.base(pitch0, yaw0)
        res = self.apply_key("MouseY", x, 0.2)
        after = self.state()
        fov = before["fov"]
        expected = self.expected_delta(x, 1.45, fov)
        dp = self.d(before, after, "control", "pitch")
        dy = self.d(before, after, "control", "yaw")
        dcp = self.d(before, after, "camera", "pitch")
        dcy = self.d(before, after, "camera", "yaw")
        rec = {
            "key": "MouseY", "injectedX": x, "duration": 0.2,
            "before": before, "after": after,
            "dControlPitch": dp, "dControlYaw": dy, "dCameraPitch": dcp, "dCameraYaw": dcy,
            "expectedControlPitch": round(expected, 4),
            "applyResult": res,
        }
        self.tests[name] = rec
        self.check(name + ".direction", (dp > 0.5) if expect_sign > 0 else (dp < -0.5),
                   {"dControlPitch": dp, "expectedSign": expect_sign})
        self.check(name + ".magnitude_unchanged_sensitivity", abs(dp - expected) <= 0.05,
                   {"dControlPitch": dp, "expected": round(expected, 4)})
        self.check(name + ".camera_pov_follows_control", abs(dcp - dp) <= 0.05 and (dcp > 0.5 if expect_sign > 0 else dcp < -0.5),
                   {"dCameraPitch": dcp, "dControlPitch": dp})
        self.check(name + ".yaw_and_roll_unchanged", abs(dy) <= 0.01 and abs(dcy) <= 0.01 and abs(after["control"]["roll"]) <= 0.01,
                   {"dControlYaw": dy, "dCameraYaw": dcy, "roll": after["control"]["roll"]})
        return rec

    def test_mouseX(self, name: str, x: float, expect_sign: int, pitch0: float = 5.0, yaw0: float = 0.0) -> Dict[str, Any]:
        before = self.base(pitch0, yaw0)
        res = self.apply_key("MouseX", x, 0.2)
        after = self.state()
        fov = before["fov"]
        expected = self.expected_delta(x, 1.65, fov)
        dy = self.d(before, after, "control", "yaw")
        dp = self.d(before, after, "control", "pitch")
        dcy = self.d(before, after, "camera", "yaw")
        dcp = self.d(before, after, "camera", "pitch")
        rec = {
            "key": "MouseX", "injectedX": x, "duration": 0.2,
            "before": before, "after": after,
            "dControlYaw": dy, "dControlPitch": dp, "dCameraYaw": dcy, "dCameraPitch": dcp,
            "expectedControlYaw": round(expected, 4),
            "applyResult": res,
        }
        self.tests[name] = rec
        self.check(name + ".direction", (dy > 0.5) if expect_sign > 0 else (dy < -0.5),
                   {"dControlYaw": dy, "expectedSign": expect_sign})
        self.check(name + ".magnitude_unchanged_sensitivity", abs(dy - expected) <= 0.05,
                   {"dControlYaw": dy, "expected": round(expected, 4)})
        self.check(name + ".camera_pov_follows_control", abs(dcy - dy) <= 0.05,
                   {"dCameraYaw": dcy, "dControlYaw": dy})
        self.check(name + ".pitch_and_roll_unchanged", abs(dp) <= 0.01 and abs(dcp) <= 0.01 and abs(after["control"]["roll"]) <= 0.01,
                   {"dControlPitch": dp, "dCameraPitch": dcp})
        return rec

    def test_linear_sensitivity(self) -> None:
        before = self.base(10.0, 0.0)
        res = self.apply_key("MouseY", 40.0, 0.2)
        after = self.state()
        expected = self.expected_delta(40.0, 1.45, before["fov"])
        dp = self.d(before, after, "control", "pitch")
        self.tests["sensitivity_MouseY_x40"] = {
            "before": before, "after": after, "dControlPitch": dp,
            "expectedControlPitch": round(expected, 4), "applyResult": res,
        }
        self.check("sensitivity.MouseY_x40_half_of_x80", abs(dp - expected) <= 0.05 and dp > 0.5,
                   {"dControlPitch": dp, "expected": round(expected, 4)})
        up = self.tests.get("mouseY_positive_up", {})
        right = self.tests.get("mouseX_positive_right", {})
        if up and right:
            ratio = abs(float(right["dControlYaw"])) / max(1e-6, abs(float(up["dControlPitch"])))
            expected_ratio = 1.65 / 1.45
            self.tests["sensitivity_ratio_yaw_over_pitch"] = {
                "measured": round(ratio, 5), "expected": round(expected_ratio, 5),
                "note": "same injected |x|=80, same duration; Turn 1.65 vs LookUp 1.45",
            }
            self.check("sensitivity.yaw_pitch_ratio_unchanged", abs(ratio - expected_ratio) <= 0.02,
                       {"ratio": round(ratio, 5), "expected": round(expected_ratio, 5)})

    def test_clamps(self) -> None:
        # Upper clamp +72.0; use official MouseY +200 (raw +12.404 deg) from 65.
        b1 = self.base(65.0, 0.0)
        r1 = self.apply_key("MouseY", 200.0, 0.2)
        a1 = self.state()
        b2p = a1
        r2 = self.apply_key("MouseY", 200.0, 0.2)
        a2 = self.state()
        self.tests["pitch_clamp_upper_plus72"] = {
            "start": b1, "afterFirstPlus200": a1, "afterSecondPlus200": a2,
            "applyFirst": r1, "applySecond": r2,
        }
        self.check("clamp.upper_reaches_exact_72", abs(a1["control"]["pitch"] - 72.0) <= 0.01 and abs(a1["camera"]["pitch"] - 72.0) <= 0.05,
                   {"controlPitch": a1["control"]["pitch"], "cameraPitch": a1["camera"]["pitch"]})
        self.check("clamp.upper_stays_72", abs(a2["control"]["pitch"] - a1["control"]["pitch"]) < 1e-4 and abs(a2["control"]["pitch"] - 72.0) <= 0.01,
                   {"before": a1["control"]["pitch"], "after": a2["control"]["pitch"]})
        self.check("clamp.upper_yaw_unchanged", abs(self.d(b1, a1, "control", "yaw")) <= 0.01, self.d(b1, a1, "control", "yaw"))

        # Lower clamp -35.0; MouseY -200 (raw -12.404 deg) from -25.
        c1 = self.base(-25.0, 0.0)
        r3 = self.apply_key("MouseY", -200.0, 0.2)
        d1 = self.state()
        r4 = self.apply_key("MouseY", -200.0, 0.2)
        d2 = self.state()
        self.tests["pitch_clamp_lower_minus35"] = {
            "start": c1, "afterFirstMinus200": d1, "afterSecondMinus200": d2,
            "applyFirst": r3, "applySecond": r4,
        }
        self.check("clamp.lower_reaches_exact_minus35", abs(d1["control"]["pitch"] + 35.0) <= 0.01 and abs(d1["camera"]["pitch"] + 35.0) <= 0.05,
                   {"controlPitch": d1["control"]["pitch"], "cameraPitch": d1["camera"]["pitch"]})
        self.check("clamp.lower_stays_minus35", abs(d2["control"]["pitch"] - d1["control"]["pitch"]) < 1e-3 and abs(d2["control"]["pitch"] + 35.0) <= 0.01,
                   {"before": d1["control"]["pitch"], "after": d2["control"]["pitch"]})
        self.check("clamp.lower_yaw_unchanged", abs(self.d(c1, d1, "control", "yaw")) <= 0.01, self.d(c1, d1, "control", "yaw"))

    def test_ui_block(self) -> None:
        before = self.base(5.0, 10.0)
        res_open = self.apply_key("M", 1.0, 0.08)
        time.sleep(0.45)
        open_state = self.state()
        shot_open = self.capture("03_map_open.png")
        r_in_y = self.apply_key("MouseY", 200.0, 0.2)
        r_in_x = self.apply_key("MouseX", 200.0, 0.2)
        time.sleep(0.1)
        after_inputs = self.state()
        shot_after = self.capture("04_map_open_after_mouse_inputs.png")
        res_close = self.apply_key("M", 1.0, 0.08)
        time.sleep(0.45)
        closed_state = self.state()
        r_after_close = self.apply_key("MouseY", 80.0, 0.2)
        after_close_look = self.state()
        shot_closed = self.capture("05_map_closed_look_up.png")
        self.tests["ui_map_blocking"] = {
            "beforeOpen": before, "afterOpen": open_state, "openApply": res_open,
            "afterMouseInputsWhileOpen": after_inputs, "inputYApply": r_in_y, "inputXApply": r_in_x,
            "afterClose": closed_state, "closeApply": res_close,
            "afterCloseMouseYUp": after_close_look, "afterCloseApply": r_after_close,
            "shots": [shot_open["file"], shot_after["file"], shot_closed["file"]],
        }
        self.check("ui.map_opened_cursor_visible", open_state.get("showMouseCursor") is True, open_state.get("showMouseCursor"))
        self.check("ui.map_blocks_mouseY",
                   abs(self.d(open_state, after_inputs, "control", "pitch")) <= 1e-3
                   and abs(self.d(open_state, after_inputs, "camera", "pitch")) <= 1e-3,
                   {"dPitch": self.d(open_state, after_inputs, "control", "pitch")})
        self.check("ui.map_blocks_mouseX",
                   abs(self.d(open_state, after_inputs, "control", "yaw")) <= 1e-3
                   and abs(self.d(open_state, after_inputs, "camera", "yaw")) <= 1e-3,
                   {"dYaw": self.d(open_state, after_inputs, "control", "yaw")})
        self.check("ui.map_still_open_after_inputs", after_inputs.get("showMouseCursor") is True, after_inputs.get("showMouseCursor"))
        self.check("ui.map_closed_cursor_hidden", closed_state.get("showMouseCursor") is False, closed_state.get("showMouseCursor"))
        dp = self.d(closed_state, after_close_look, "control", "pitch")
        expected = self.expected_delta(80.0, 1.45, closed_state["fov"])
        self.check("ui.after_close_mouseY_positive_looks_up",
                   dp > 0.5 and abs(dp - expected) <= 0.05 and abs(self.d(closed_state, after_close_look, "control", "yaw")) <= 0.01,
                   {"dPitch": dp, "expected": round(expected, 4)})

    def test_visual_shots(self, spawn_yaw: float) -> None:
        rec: Dict[str, Any] = {"spawnYaw": spawn_yaw}
        # Mid-range up (+15.5 deg) and down (-15.5 deg) for natural comparison.
        b = self.base(0.0, spawn_yaw)
        r = self.apply_key("MouseY", 250.0, 0.2)
        a_up = self.state()
        shot_up = self.capture("06_look_up_mid_positive_mouseY.png")
        exp_up = self.expected_delta(250.0, 1.45, b["fov"])
        self.check("visual.mid_up_pitch_positive", abs(a_up["control"]["pitch"] - exp_up) <= 0.05 and abs(a_up["camera"]["pitch"] - exp_up) <= 0.05,
                   {"pitch": a_up["control"]["pitch"], "cameraPitch": a_up["camera"]["pitch"], "expected": round(exp_up, 4)})
        b = self.base(0.0, spawn_yaw)
        r2 = self.apply_key("MouseY", -250.0, 0.2)
        a_down = self.state()
        shot_down = self.capture("07_look_down_mid_negative_mouseY.png")
        exp_down = self.expected_delta(-250.0, 1.45, b["fov"])
        self.check("visual.mid_down_pitch_negative", abs(a_down["control"]["pitch"] - exp_down) <= 0.05 and abs(a_down["camera"]["pitch"] - exp_down) <= 0.05,
                   {"pitch": a_down["control"]["pitch"], "cameraPitch": a_down["camera"]["pitch"], "expected": round(exp_down, 4)})
        # Input-driven clamps to +72 / -35 for visual evidence.
        b = self.base(40.0, spawn_yaw)
        r3 = self.apply_key("MouseY", 600.0, 0.2)
        a_max = self.state()
        shot_max = self.capture("08_look_up_clamped_72.png")
        b = self.base(-10.0, spawn_yaw)
        r4 = self.apply_key("MouseY", -600.0, 0.2)
        a_min = self.state()
        shot_min = self.capture("09_look_down_clamped_minus35.png")
        rec.update({
            "midUp": {"before": b, "after": a_up, "apply": r, "expected": round(exp_up, 4), "shot": shot_up["file"]},
            "midDown": {"after": a_down, "expected": round(exp_down, 4), "shot": shot_down["file"]},
            "max": {"startPitch": 40.0, "after": a_max, "apply": r3, "shot": shot_max["file"]},
            "min": {"startPitch": -10.0, "after": a_min, "apply": r4, "shot": shot_min["file"]},
        })
        self.tests["visual_up_down"] = rec
        self.check("visual.input_driven_max_72", abs(a_max["control"]["pitch"] - 72.0) <= 0.01 and abs(a_max["camera"]["pitch"] - 72.0) <= 0.05,
                   {"controlPitch": a_max["control"]["pitch"], "cameraPitch": a_max["camera"]["pitch"]})
        self.check("visual.input_driven_min_minus35", abs(a_min["control"]["pitch"] + 35.0) <= 0.01 and abs(a_min["camera"]["pitch"] + 35.0) <= 0.05,
                   {"controlPitch": a_min["control"]["pitch"], "cameraPitch": a_min["camera"]["pitch"]})

    def test_transition(self) -> None:
        self.py(_TELEPORT_BOX)
        time.sleep(0.9)
        before = self.state()
        shot_before = self.capture("10_box_before_obs_transition.png")
        res_e = self.apply_key("E", 1.0, 0.08)
        time.sleep(0.9)
        in_cam = self.state()
        shot_in = self.capture("11_box_obs_camera_active.png")
        entry_ctrl = {"pitch": before["control"]["pitch"], "yaw": before["control"]["yaw"]}
        active = in_cam.get("viewTarget") not in (None, "ThreeBodyCharacter")
        res_y = self.apply_key("MouseY", 80.0, 0.2)
        time.sleep(0.15)
        in_cam_look = self.state()
        shot_in_look = self.capture("12_box_obs_camera_after_mouseY_up.png")
        res_w = self.apply_key("W", 1.0, 0.22)
        time.sleep(1.0)
        exited = self.state()
        shot_exit = self.capture("13_box_after_exit_restored.png")
        res_y2 = self.apply_key("MouseY", 80.0, 0.2)
        time.sleep(0.15)
        after_exit_look = self.state()
        shot_exit_look = self.capture("14_box_after_exit_look_up.png")

        d_ctrl = self.d(in_cam, in_cam_look, "control", "pitch")
        d_cam = self.d(in_cam, in_cam_look, "camera", "pitch")
        expected = self.expected_delta(80.0, 1.45, in_cam["fov"])
        d_exit_ctrl = self.d(exited, after_exit_look, "control", "pitch")
        expected_exit = self.expected_delta(80.0, 1.45, exited["fov"])
        rec = {
            "teleport": "set_actor_location (-69440,19275,1335) yaw 43.6; control rotation pitch -6 yaw 75 (setup only)",
            "before": before, "eApply": res_e, "inObsCamera": in_cam, "active": active,
            "duringMouseYUp": {"state": in_cam_look, "apply": res_y, "dControlPitch": d_ctrl, "dCameraPitch": d_cam, "expectedControlPitch": round(expected, 4)},
            "breakMoveW": res_w, "afterExit": exited,
            "afterExitMouseYUp": {"state": after_exit_look, "apply": res_y2, "dControlPitch": d_exit_ctrl, "expectedControlPitch": round(expected_exit, 4)},
            "entryControlRotation": entry_ctrl,
            "shots": [shot_before["file"], shot_in["file"], shot_in_look["file"], shot_exit["file"], shot_exit_look["file"]],
        }
        self.tests["camera_transition_box_obs_camera"] = rec
        self.check("transition.obs_camera_entered", active, {"viewTarget": in_cam.get("viewTarget"), "name": in_cam.get("viewTargetName")})
        self.check("transition.mouseY_positive_updates_control_pitch", d_ctrl > 0.5 and abs(d_ctrl - expected) <= 0.05,
                   {"dControlPitch": d_ctrl, "expected": round(expected, 4)})
        self.check("transition.obs_camera_pitch_follows_same_sign", d_cam > 0.1 and d_cam * d_ctrl > 0,
                   {"dCameraPitch": d_cam, "dControlPitch": d_ctrl, "cameraPitchBefore": in_cam["camera"]["pitch"], "cameraPitchAfter": in_cam_look["camera"]["pitch"]})
        self.check("transition.moved_out_restores_pawn_view",
                   exited.get("viewTarget") == "ThreeBodyCharacter",
                   {"viewTarget": exited.get("viewTarget"), "name": exited.get("viewTargetName")})
        self.check("transition.control_rotation_restored_to_entry",
                   abs(exited["control"]["pitch"] - entry_ctrl["pitch"]) <= 0.05 and abs(exited["control"]["yaw"] - entry_ctrl["yaw"]) <= 0.05,
                   {"entry": entry_ctrl, "exited": exited["control"]})
        self.check("transition.mouseY_positive_still_works_after_exit",
                   d_exit_ctrl > 0.5 and abs(d_exit_ctrl - expected_exit) <= 0.05,
                   {"dControlPitch": d_exit_ctrl, "expected": round(expected_exit, 4)})

    # ------------------------------------------------------------ run
    def run(self, run_transition: bool = True) -> Dict[str, Any]:
        # Official protocol: read_me once before execute_python (read-only doc call).
        self.py("import unreal, json")  # warm check that execute_python works
        self.mapping = self.py(_MAPPING)
        initial = self.state()
        shot_default = self.capture("01_spawn_default.png")
        self.test_mapping()
        self.test_neutral()

        # Direction / camera follow / sensitivity.
        self.test_mouseY("mouseY_positive_up", 80.0, +1)
        self.test_mouseY("mouseY_negative_down", -80.0, -1)
        self.test_mouseX("mouseX_positive_right", 80.0, +1)
        self.test_mouseX("mouseX_negative_left", -80.0, -1)
        self.test_linear_sensitivity()
        self.test_clamps()
        self.test_ui_block()
        self.test_visual_shots(initial["control"]["yaw"])
        if run_transition:
            self.test_transition()

        failed = [c for c in self.checks if not c["pass"]]
        self.summary = {
            "timestamp": iso_now(),
            "tag": self.tag,
            "action": "camera_y_review",
            "editorPid": int(self.c.instance_meta.get("processId")),
            "projectDirectory": self.c.instance_meta.get("projectDirectory"),
            "engineVersion": self.c.instance_meta.get("engineVersion"),
            "pieWorldRef": self.ref,
            "inputMethod": {
                "tool": "InputToolset.InputToolset.ApplyInput (official local editor MCP)",
                "kind": "official low-level legacy axis/key injection via ApplyInput; NOT physical mouse events; no system mouse touched",
                "engineSemantics": "UE SceneViewport.cpp: MouseDelta.Y -= CursorDelta.Y; physical mouse UP gives positive MouseY; "
                                   "FRotator::Vector Z=sin(Pitch), so positive Pitch looks up. Target: MouseY+ => Pitch+.",
            },
            "initialState": initial,
            "mapping": self.mapping,
            "tests": self.tests,
            "screenshots": self.screenshots,
            "checks": self.checks,
            "failedChecks": failed,
            "passedChecks": len(self.checks) - len(failed),
            "totalChecks": len(self.checks),
            "allPassed": len(failed) == 0,
        }
        return self.summary


def main() -> int:
    parser = argparse.ArgumentParser(description="In-PIE CameraReview mouse-Y direction & regression verification")
    add_common_args(parser)
    parser.set_defaults(expected_pid=11876)
    parser.add_argument("--tag", default=None, help="label for output directory / screenshot prefix")
    parser.add_argument("--out-dir", default=None, help="explicit output directory")
    parser.add_argument("--skip-transition", action="store_true")
    parser.add_argument("--allow-fail", action="store_true", help="write summary and return 0 even if checks fail (baseline use)")
    args = parser.parse_args()

    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(args.timeout, 45.0)).connect()
        pie = get_pie_world(client)
        if not pie:
            print("REFUSED: no active PIE (editor PID %s). Start Selected Viewport PIE first." % args.expected_pid,
                  file=sys.stderr)
            return 2
        ref = (pie.get("world") or {}).get("refPath")
        if not ref:
            print("REFUSED: PIE world ref not found.", file=sys.stderr)
            return 2
        stamp = time.strftime("%Y%m%d_%H%M%S")
        tag = args.tag or ("run_%s" % stamp)
        out_dir = Path(args.out_dir).resolve() if args.out_dir else (OUT_ROOT / ("review_%s_%s" % (tag, stamp)))
        ensure_dir(out_dir)
        client.call_toolset(TS_PY, "read_me", {})
        review = Review(client, ref, out_dir, tag)
        summary = review.run(run_transition=not args.skip_transition)
        summary["outputDir"] = str(out_dir)
        sp = out_dir / "summary.json"
        sp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print("tag=%s editor_pid=%s pie=%s" % (tag, summary["editorPid"], ref))
        print("mapping LookUp=%s Turn=%s" % (json.dumps(summary["mapping"].get("lookUp")), json.dumps(summary["mapping"].get("turn"))))
        for key in ["mouseY_positive_up", "mouseY_negative_down", "mouseX_positive_right", "mouseX_negative_left"]:
            t = summary["tests"].get(key)
            if t:
                print("  %-24s dPitch=%+.4f dCamPitch=%+.4f dYaw=%+.4f dCamYaw=%+.4f expectedPitch=%s expectedYaw=%s" % (
                    key, t.get("dControlPitch", 0.0), t.get("dCameraPitch", 0.0),
                    t.get("dControlYaw", 0.0), t.get("dCameraYaw", 0.0),
                    t.get("expectedControlPitch", t.get("expectedControlYaw")),
                    t.get("expectedControlYaw", "-")))
        print("checks: %d/%d passed, allPassed=%s" % (summary["passedChecks"], summary["totalChecks"], summary["allPassed"]))
        for c in summary["failedChecks"]:
            print("  FAIL", c["name"], json.dumps(c["detail"], ensure_ascii=False))
        print("summary: %s" % sp)
        if summary["allPassed"] or args.allow_fail:
            return 0
        return 4
    except Exception as exc:
        print("CAMERA REVIEW FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
