#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valley P1 deterministic free-camera capture in the resident PIE.

Assumes the PIE was started via Tools/ResidentReview/start_pie.py and gm hud/fly
have already been toggled (or will be toggled by this script on first use).
Never starts/stops PIE, never restarts the editor, never launches standalone.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from resident_mcp import (
    ResidentMcpClient, add_common_args, ensure_dir, extract_png_bytes,
    get_pie_world, iso_now,
)

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"

# Desired camera eye position (UE cm) and rotation (pitch, yaw, roll). The
# resident flight camera is positioned by compensating hero location for the
# fixed +58 cm Z / +42 cm right offsets.
SHOTS: Dict[str, Dict[str, Any]] = {
    "c_shelter": {
        "eye_cm": [-30500.0, 17000.0, 1135.0],
        "pitch": 2.0, "yaw": -64.0,
        "note": "C 缩影岩入口，岩檐与支撑正面低机位",
    },
    "c_shelter_front": {
        "eye_cm": [-29300.0, 16900.0, 1085.0],
        "pitch": 2.0, "yaw": -98.0,
        "note": "C 缩影岩东侧入口",
    },
    "d_tent": {
        "eye_cm": [-8100.0, 1750.0, 3000.0],
        "pitch": 1.0, "yaw": -23.0,
        "note": "D 皮帐入口：拉绳、毡垫与石窗/营火",
    },
    "d_junction": {
        "eye_cm": [-7000.0, 4000.0, 3200.0],
        "pitch": -3.0, "yaw": -49.0,
        "note": "D 营地前缘分岔：断裂岩片、脚印与石窗营火",
    },
    "d_lake": {
        "eye_cm": [2600.0, -2050.0, 2870.0],
        "pitch": -7.0, "yaw": -30.0,
        "note": "D 避热湖北岸浅湾：水线湿带、沉积与湖面逆光",
    },
}

_POSE = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or hero is None:
    raise RuntimeError('no PIE controller/character')
eye = unreal.Vector(x=__EX__, y=__EY__, z=__EZ__)
pitch = __PITCH__
yaw = __YAW__
roll = __ROLL__
# Flight-mode camera = hero + (0,0,58) + right(yaw)*42.
right = unreal.Vector(x=-math.sin(math.radians(yaw)), y=math.cos(math.radians(yaw)), z=0.0)
hero_loc = eye - unreal.Vector(x=right.x * 42.0, y=right.y * 42.0, z=58.0)
hero.set_actor_location(hero_loc, False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=yaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=yaw, roll=roll))
json.dumps({'ok': True})
'''

_STATE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
cam = pc.player_camera_manager
cl = cam.get_camera_location(); cr = cam.get_camera_rotation()
json.dumps({
 'cam': [round(float(cl.x),1), round(float(cl.y),1), round(float(cl.z),1)],
 'rot': [round(float(cr.pitch),2), round(float(cr.yaw),2), round(float(cr.roll),2)],
 'fov': round(float(cam.get_fov_angle()),2),
})
'''

_CONSOLE = r'''
import unreal
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
unreal.SystemLibrary.execute_console_command(w, '__CMD__')
'''

_SETUP = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
# Detect flight via spring arm target length through side effect-free probe of
# actor scale is impossible; instead rely on command idempotence below.
out = {}
for attr in ['gm_current_sky', 'sky']:
    pass
# Use climate snapshot console output not accessible here; camera FOV only.
cam = pc.player_camera_manager
out['cam'] = [float(cam.get_camera_location().x), float(cam.get_camera_location().y), float(cam.get_camera_location().z)]
json.dumps(out)
'''


def _from_py(v: Any) -> Any:
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return v
    if isinstance(v, dict) and set(v.keys()) == {"returnValue"}:
        return _from_py(v["returnValue"])
    return v


def console(client: ResidentMcpClient, cmd: str) -> None:
    client.execute_python(_CONSOLE.replace("__CMD__", cmd))


def set_pose(client: ResidentMcpClient, eye: List[float], pitch: float, yaw: float, roll: float = 0.0) -> None:
    code = (_POSE
            .replace("__EX__", "%.2f" % eye[0])
            .replace("__EY__", "%.2f" % eye[1])
            .replace("__EZ__", "%.2f" % eye[2])
            .replace("__PITCH__", "%.3f" % pitch)
            .replace("__YAW__", "%.3f" % yaw)
            .replace("__ROLL__", "%.3f" % roll))
    client.execute_python(code)


def capture(client: ResidentMcpClient, world_ref: str, resolution: int, path: Path) -> Dict[str, Any]:
    raw = client.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
        "world": {"refPath": world_ref},
        "maxResolution": int(resolution),
    })
    png = extract_png_bytes(raw)
    path.write_bytes(png)
    return {"path": str(path), "bytes": len(png)}


def main() -> int:
    parser = argparse.ArgumentParser()
    add_common_args(parser)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--resolution", type=int, default=1280)
    parser.add_argument("--shots", default="c_shelter,d_tent,d_lake")
    parser.add_argument("--mode", default="normal", choices=["normal", "wireframe", "unlit", "collision", "normals"])
    parser.add_argument("--no-setup", action="store_true")
    parser.add_argument("--custom", action="append", default=[],
                        help="name:ex_m:ey_m:ez_m:pitch:yaw (metres for eye XYZ)")
    args = parser.parse_args()
    client = ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
    if not client.is_pie_running():
        print("REFUSED: no active PIE", file=sys.stderr)
        return 2
    pw = get_pie_world(client)
    if not pw:
        print("REFUSED: no PIE world", file=sys.stderr)
        return 2
    ref = (pw.get("world") or {}).get("refPath")
    out = ensure_dir(Path(args.out_dir).resolve())
    if not args.no_setup:
        console(client, "gm hud")      # initial PIE has HUD visible -> hide
        console(client, "gm fly")      # enter flight view once
        time.sleep(0.8)
    if args.mode == "wireframe":
        console(client, "viewmode wireframe")
    elif args.mode == "unlit":
        console(client, "viewmode unlit")
    elif args.mode == "normals":
        console(client, "viewmode buffervisualization")
    elif args.mode == "collision":
        console(client, "show collision")
    if args.mode != "normal":
        time.sleep(0.5)
    summary = {"timestamp": iso_now(), "mode": args.mode, "shots": []}
    custom = {}
    for spec in args.custom:
        name, ex, ey, ez, pitch, yaw = spec.split(":")
        custom[name] = {"eye_cm": [float(ex) * 100.0, float(ey) * 100.0, float(ez) * 100.0],
                        "pitch": float(pitch), "yaw": float(yaw), "note": "custom scout shot"}
    keys = [s.strip() for s in args.shots.split(",") if s.strip()] if args.shots and args.shots != "none" else []
    keys += list(custom.keys())
    for key in keys:
        shot = custom.get(key) or SHOTS[key]
        set_pose(client, shot["eye_cm"], shot["pitch"], shot["yaw"])
        time.sleep(1.2)
        state = _from_py(client.execute_python(_STATE))
        cap = capture(client, ref, args.resolution, out / (key + ".png"))
        item = {"key": key, "note": shot["note"], "state": state, "capture": cap}
        summary["shots"].append(item)
        print(key, state, cap["bytes"])
    (out / ("summary_" + args.mode + ".json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.mode == "wireframe":
        console(client, "viewmode lit")
    elif args.mode == "unlit":
        console(client, "viewmode lit")
    elif args.mode == "normals":
        console(client, "viewmode lit")
    elif args.mode == "collision":
        console(client, "show collision")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
