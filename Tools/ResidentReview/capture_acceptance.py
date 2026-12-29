#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Capture the three gameplay-HUD acceptance screenshots + frame timings.

Manual step 4 (run after start_pie.py, in the same resident editor PIE).
Uses only official local editor MCP toolsets:
  * PythonScriptingTools.execute_python to place the existing PIE hero/camera
    at three deterministic gameplay viewpoints (through unreal APIs);
  * SceneCaptureToolset.CaptureGameViewport for PIE screenshots that include
    the normal in-game HUD;
  * PerfToolset.StatsToolset.GetFrameTimings for low-overhead frame timing
    samples (wall frame, game/render/RHI/GPU thread ms).

Never starts/stops PIE, never closes the editor, never opens a window,
never launches standalone processes, never edits Source/Config.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from resident_mcp import (
    DEFAULT_URL, OUT_ROOT, ResidentMcpClient, add_common_args,
    ensure_dir, extract_png_bytes, get_pie_world, iso_now, pie_worlds_summary,
    parse_tool_result, worlds_summary,
)

TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
TS_STATS = "PerfToolset.StatsToolset"

# Coordinates are UE world cm: X east, Y south, Z up. Ground Z is found by an
# in-PIE downward line trace; fallback values are from the exported terrain grid.
SHOTS = [
    {
        "key": "A_third_person",
        "filename": "01_A_third_person.png",
        "title": "A 灰白曙光 · 第三人称（正常 HUD）",
        "description": "A 出生点默认第三人称镜头，面向主线金线/周文王方向，正常游戏 HUD。",
        "x_cm": -70400.0,
        "y_cm": 20400.0,
        "yaw_deg": -23.6294,
        "pitch_deg": -10.0,
        "ground_fallback_cm": 1200.73,
        "settle_seconds": 2.0,
    },
    {
        "key": "wenwang_crates",
        "filename": "02_wenwang_crates.png",
        "title": "周文王 / 五层木箱附近（正常 HUD）",
        "description": "距周文王约 4.8m（交互范围 6.5m 内），均速平视略俯，展示周文王与其背后五层木箱及交互提示。",
        "x_cm": -69584.0,
        "y_cm": 19788.0,
        "yaw_deg": -36.8699,
        "pitch_deg": -8.0,
        "ground_fallback_cm": 1172.90,
        "settle_seconds": 1.8,
    },
    {
        "key": "B_fire_scene",
        "filename": "03_B_fire_scene.png",
        "title": "B 枯树火场（正常 HUD）",
        "description": "距 B 营火约 5.0m，从西北侧看向营火与南侧枯树群，正常 HUD 含 B 火塘面板。",
        "x_cm": -50700.0,
        "y_cm": 8300.0,
        "yaw_deg": 36.8699,
        "pitch_deg": -8.0,
        "ground_fallback_cm": 2382.91,
        "settle_seconds": 1.8,
    },
]

_POSITION_TEMPLATE = r'''
import unreal
import json
import math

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
        for key in ('location', 'impact_point', 'trace_end'):
            v = d.get(key) if isinstance(d, dict) else None
            if isinstance(v, dict) and 'z' in v:
                return float(v['z'])
    except Exception:
        pass
    for attr in ('location', 'impact_point'):
        try:
            v = getattr(hit, attr, None)
            if v is not None:
                return float(v.z)
        except Exception:
            pass
    return None

world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if world is None:
    world = unreal.EditorLevelLibrary.get_game_world()
if world is None:
    raise RuntimeError('no active PIE game world')
pc = unreal.GameplayStatics.get_player_controller(world, 0)
hero = unreal.GameplayStatics.get_player_character(world, 0)
if pc is None or hero is None:
    raise RuntimeError('no PIE player controller/character')

tx = __TX__
ty = __TY__
yaw = __YAW__
pitch = __PITCH__
gz = hit_ground_z(world, tx, ty)
trace_hit = gz is not None
if gz is None:
    gz = __FALLBACK__
half_height = 88.0
new_loc = unreal.Vector(x=tx, y=ty, z=float(gz) + half_height + 4.0)
hero.set_actor_location(new_loc, False, True)
hero.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=yaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=yaw, roll=0.0))

hl = hero.get_actor_location()
ar = hero.get_actor_rotation()
cr = pc.get_control_rotation()
json.dumps({
    'traceHit': bool(trace_hit),
    'groundZ': float(gz),
    'target': [tx, ty, float(gz) + half_height + 4.0],
    'heroLocation': [float(hl.x), float(hl.y), float(hl.z)],
    'actorYaw': float(ar.yaw),
    'controlPitch': float(cr.pitch),
    'controlYaw': float(cr.yaw),
    'worldTimeSeconds': float(unreal.GameplayStatics.get_time_seconds(world)),
})
'''

_STATE_TEMPLATE = r'''
import unreal
import json

world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if world is None:
    world = unreal.EditorLevelLibrary.get_game_world()
if world is None:
    raise RuntimeError('no active PIE game world')
pc = unreal.GameplayStatics.get_player_controller(world, 0)
hero = unreal.GameplayStatics.get_player_character(world, 0)
if pc is None or hero is None:
    raise RuntimeError('no PIE player controller/character')
hl = hero.get_actor_location()
ar = hero.get_actor_rotation()
cr = pc.get_control_rotation()
json.dumps({
    'heroLocation': [float(hl.x), float(hl.y), float(hl.z)],
    'actorYaw': float(ar.yaw),
    'controlPitch': float(cr.pitch),
    'controlYaw': float(cr.yaw),
    'worldTimeSeconds': float(unreal.GameplayStatics.get_time_seconds(world)),
})
'''

TIMING_FIELDS = ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs")


def _json_from_python_result(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def _position_shot(client: ResidentMcpClient, shot: Dict[str, Any]) -> Dict[str, Any]:
    code = (_POSITION_TEMPLATE
            .replace("__TX__", "%.3f" % shot["x_cm"])
            .replace("__TY__", "%.3f" % shot["y_cm"])
            .replace("__YAW__", "%.4f" % shot["yaw_deg"])
            .replace("__PITCH__", "%.4f" % shot["pitch_deg"])
            .replace("__FALLBACK__", "%.3f" % shot["ground_fallback_cm"]))
    return _json_from_python_result(client.execute_python(code))


def _read_hero_state(client: ResidentMcpClient) -> Dict[str, Any]:
    return _json_from_python_result(client.execute_python(_STATE_TEMPLATE))


def _png_dimensions(data: bytes) -> Optional[List[int]]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    try:
        w, h = struct.unpack(">II", data[16:24])
        return [int(w), int(h)]
    except Exception:
        return None


def _percentile(sorted_values: List[float], pct: float) -> float:
    n = len(sorted_values)
    if n == 0:
        return 0.0
    idx = int(math.ceil(pct * n)) - 1
    idx = max(0, min(n - 1, idx))
    return sorted_values[idx]


def _stats(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {"n": 0}
    s = sorted(values)
    mean = sum(s) / len(s)
    return {
        "n": len(s),
        "mean": round(mean, 4),
        "min": round(s[0], 4),
        "max": round(s[-1], 4),
        "p50": round(_percentile(s, 0.50), 4),
        "p95": round(_percentile(s, 0.95), 4),
    }


def _summarize_timings(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for field in TIMING_FIELDS:
        vals = [float(r[field]) for r in rows if r.get(field) is not None]
        out[field] = _stats(vals)
    mean_frame = out.get("frameMs", {}).get("mean", 0.0)
    out["impliedFpsFromMeanFrameMs"] = round(1000.0 / mean_frame, 3) if mean_frame and mean_frame > 0 else None
    return out


def _sample_timings(client: ResidentMcpClient, count: int, interval: float) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    count = max(1, int(count))
    for idx in range(count):
        t = time.time()
        ft = client.frame_timings() or {}
        row: Dict[str, Any] = {
            "sample": idx,
            "wallTime": round(t, 3),
            "worldTimeSeconds": None,
        }
        for field in TIMING_FIELDS:
            try:
                row[field] = float(ft.get(field, 0.0))
            except Exception:
                row[field] = None
        rows.append(row)
        if idx < count - 1 and interval > 0:
            time.sleep(interval)
    return rows


def _sanitize_result(result: Any) -> Any:
    if isinstance(result, dict):
        out = {}
        for k, v in result.items():
            if k == "data" and isinstance(v, str) and len(v) > 200:
                out[k] = "<base64 image omitted: %d chars>" % len(v)
            else:
                out[k] = _sanitize_result(v)
        return out
    if isinstance(result, list):
        return [_sanitize_result(v) for v in result]
    return result


def _capture_viewport(client: ResidentMcpClient, world_ref: str, max_resolution: int) -> Dict[str, Any]:
    raw = client.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
        "world": {"refPath": world_ref},
        "maxResolution": int(max_resolution),
    })
    png = extract_png_bytes(raw)
    parsed = parse_tool_result(raw)
    return {
        "png": png,
        "parsed": parsed if isinstance(parsed, dict) else {"raw": parsed},
        "rawSanitized": _sanitize_result(raw),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Three normal-HUD PIE screenshots + frame timings")
    add_common_args(parser)
    parser.add_argument("--resolution", type=int, default=1280,
                        help="longest edge of captured PNG (default: 1280)")
    parser.add_argument("--samples", type=int, default=24,
                        help="GetFrameTimings samples per shot (default: 24)")
    parser.add_argument("--interval", type=float, default=0.05,
                        help="seconds between frame timing samples (default: 0.05)")
    parser.add_argument("--settle-scale", type=float, default=1.0,
                        help="multiplier for per-shot settle wait (default: 1.0)")
    parser.add_argument("--out-dir", default="",
                        help="optional output directory (default: Saved/ResidentReview/acceptance_<timestamp>)")
    args = parser.parse_args()

    try:
        client = ResidentMcpClient(args.url, args.expected_pid, args.timeout).connect()
        editor_pid = int(client.instance_meta.get("processId"))
        if not client.is_pie_running():
            print("REFUSED: no active PIE (editor PID %s). Run start_pie.py first." % editor_pid, file=sys.stderr)
            return 2
        worlds = client.list_worlds()
        pie_world = get_pie_world(client)
        if pie_world is None:
            print("REFUSED: PIE active but no PIE world found in ListWorlds.", file=sys.stderr)
            return 2
        pie_ref = (pie_world.get("world") or {}).get("refPath")
        if not pie_ref:
            print("REFUSED: PIE world has no refPath.", file=sys.stderr)
            return 2

        stamp = time.strftime("%Y%m%d_%H%M%S")
        if args.out_dir:
            out_dir = ensure_dir(Path(args.out_dir).resolve())
        else:
            out_dir = ensure_dir(OUT_ROOT / ("acceptance_%s" % stamp))
        shots_dir = ensure_dir(out_dir / "screenshots")

        summary: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "capture_acceptance",
            "editorPid": editor_pid,
            "engineVersion": client.instance_meta.get("engineVersion"),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieWorld": (pie_world.get("world") or {}),
            "pieWorldMap": pie_world.get("mapPath"),
            "pieWorldInstance": pie_world.get("pIEInstance"),
            "worlds": worlds_summary(worlds),
            "config": {
                "resolution": args.resolution,
                "samplesPerShot": args.samples,
                "sampleIntervalSeconds": args.interval,
                "settleScale": args.settle_scale,
            },
            "captureNotes": [
                "Screenshots are captured with official SceneCaptureToolset.CaptureGameViewport (PIE viewport incl. HUD).",
                "Frame timings are sampled with official PerfToolset.StatsToolset.GetFrameTimings immediately before each screenshot.",
                "Requires fresh normal-HUD PIE started by start_pie.py; do not open map or hide HUD before running.",
            ],
            "shots": [],
        }

        all_rows: List[Dict[str, Any]] = []
        print("editor PID %s | PIE world %s | output %s" % (editor_pid, pie_ref, out_dir))

        for shot in SHOTS:
            print("[%s] positioning hero/camera..." % shot["key"])
            pos = _position_shot(client, shot)
            if not isinstance(pos, dict) or "heroLocation" not in pos:
                raise RuntimeError("unexpected position result for %s: %r" % (shot["key"], pos))

            settle = max(0.0, float(shot["settle_seconds"]) * float(args.settle_scale))
            time.sleep(settle)
            state = _read_hero_state(client)
            target = pos.get("target") or [shot["x_cm"], shot["y_cm"], 0.0]
            hero_loc = state.get("heroLocation") or [0.0, 0.0, 0.0]
            position_error = math.sqrt(sum((float(hero_loc[i]) - float(target[i])) ** 2 for i in range(3)))

            print("[%s] sampling %d frame timings (%.2fs interval)..." % (shot["key"], args.samples, args.interval))
            rows = _sample_timings(client, args.samples, args.interval)
            timing_stats = _summarize_timings(rows)
            for r in rows:
                rr = dict(r)
                rr["shotKey"] = shot["key"]
                all_rows.append(rr)

            print("[%s] capturing viewport (maxResolution=%d)..." % (shot["key"], args.resolution))
            cap = _capture_viewport(client, pie_ref, args.resolution)
            png = cap["png"]
            shot_path = shots_dir / shot["filename"]
            shot_path.write_bytes(png)
            dims = _png_dimensions(png)
            sha256 = hashlib.sha256(png).hexdigest()

            shot_report = {
                "key": shot["key"],
                "title": shot["title"],
                "description": shot["description"],
                "requested": {
                    "x_cm": shot["x_cm"],
                    "y_cm": shot["y_cm"],
                    "yaw_deg": shot["yaw_deg"],
                    "pitch_deg": shot["pitch_deg"],
                    "settleSeconds": settle,
                },
                "positioning": pos,
                "stateAfterSettle": state,
                "positionErrorCm": round(position_error, 3),
                "frameTimings": timing_stats,
                "frameTimingSamples": rows,
                "screenshot": {
                    "file": str(shot_path),
                    "bytes": len(png),
                    "width": dims[0] if dims else None,
                    "height": dims[1] if dims else None,
                    "sha256": sha256,
                    "captureResult": cap["rawSanitized"],
                },
            }
            summary["shots"].append(shot_report)
            print("[%s] saved %s (%d bytes%s) | frame mean %.2f ms p95 %.2f ms | posErr %.1f cm" % (
                shot["key"], shot_path.name, len(png),
                (", %dx%d" % (dims[0], dims[1])) if dims else "",
                timing_stats.get("frameMs", {}).get("mean", 0.0),
                timing_stats.get("frameMs", {}).get("p95", 0.0),
                position_error))

        summary["completed"] = True
        summary["completedAt"] = iso_now()
        summary_path = out_dir / "summary.json"
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        csv_path = out_dir / "frame_times.csv"
        fields = ["shotKey", "sample", "wallTime", "worldTimeSeconds"] + list(TIMING_FIELDS)
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for r in all_rows:
                writer.writerow({k: r.get(k) for k in fields})

        print("summary: %s" % summary_path)
        print("frame csv: %s" % csv_path)
        return 0
    except Exception as exc:
        print("CAPTURE FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
