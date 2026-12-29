#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exercise the new crate, companion following and B campfire in the resident PIE.

Manual step 5 (optional gameplay probe, run in the same PIE as start_pie.py):
  * Box: teleport near the crate, send real E key presses through the official
    InputToolset, capture prompt/toast/visual progression and new journal lines.
  * Companions: talk to Wenwang to start following, measure both companion root
    positions before/after, walk forward with a real W hold and re-measure.
  * Campfire: pick the three wood bundles with E, strike the B campfire three
    times with the 0.62 s lock respected, capture the lit fire.

Never starts/stops PIE, never closes the editor, never launches processes,
never edits Source/Config. Only official local MCP calls on the resident PID.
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

from resident_mcp import (
    LOG_PATH, OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    extract_png_bytes, get_pie_world, iso_now,
)

TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"

# Known world coordinates (cm) from Source/ThreeBody and runtime log.
BOX_CM = [-69304.0, 19401.0, 1215.0]
BOX_VANTAGE = [-69440.0, 19275.0, 1335.0]
WENWANG_CM = [-69200.0, 19500.0, 1178.4]
FOLLOWER_CM = [-68600.0, 19800.0, 1119.1]
COMPANION_VANTAGE = [-69584.0, 19788.0, 1265.0]
FIRE_CM = [-50300.0, 8600.0, 0.0]
FIRE_VANTAGE = [-50600.0, 8400.0, 2510.0]
WOOD_PICKUPS = [
    (-49400.0, 9500.0, 2403.7),
    (-51500.0, 9100.0, 2294.9),
    (-49900.0, 7600.0, 2423.7),
]

_TELEPORT = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or h is None:
    raise RuntimeError('no PIE controller/character')
tx, ty, tz, ayaw, vyaw, pitch = __ARGS__
h.set_actor_location(unreal.Vector(x=tx, y=ty, z=tz), False, True)
h.set_actor_rotation(unreal.Rotator(pitch=0.0, yaw=ayaw, roll=0.0), True)
pc.set_control_rotation(unreal.Rotator(pitch=pitch, yaw=vyaw, roll=0.0))
json.dumps({'ok': True})
"""

_STATE = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
hl = h.get_actor_location()
cr = pc.get_control_rotation()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
comps = d.get_components_by_class(unreal.SceneComponent)
by_name = {c.get_name(): c for c in comps}
def pos(name):
    c = by_name.get(name)
    if c is None:
        return None
    l = c.get_world_location()
    return [round(float(l.x), 1), round(float(l.y), 1), round(float(l.z), 1)]
names = __NAMES__
json.dumps({
    'hero': [round(float(hl.x), 1), round(float(hl.y), 1), round(float(hl.z), 1)],
    'controlYaw': round(float(cr.yaw), 2),
    'controlPitch': round(float(cr.pitch), 2),
    'worldTime': round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    'wenwang': pos(names.get('wenwang', '')),
    'follower': pos(names.get('follower', '')),
})
"""

_DISCOVER_COMPANIONS = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
cs = d.get_components_by_class(unreal.SceneComponent)
targets = {'wenwang': __W__, 'follower': __F__}
out = {}
for c in cs:
    par = c.get_attach_parent()
    if par is None or par.get_name() != 'SceneRoot':
        continue
    l = c.get_world_location()
    for key, t in targets.items():
        if key in out:
            continue
        dx = float(l.x) - t[0]; dy = float(l.y) - t[1]; dz = float(l.z) - t[2]
        if dx * dx + dy * dy < 90.0 * 90.0 and abs(dz) < 180.0:
            out[key] = c.get_name()
json.dumps(out)
"""


def _from_py(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
        return _from_py(value["returnValue"])
    return value


def _dist3(a: List[float], b: List[float]) -> float:
    return math.sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))


class Probe:
    def __init__(self, client: ResidentMcpClient, out_dir: Path, world_ref: str) -> None:
        self.c = client
        self.out = out_dir
        self.ref = world_ref
        self.names: Dict[str, str] = {}
        self.evidence: Dict[str, Any] = {
            "timestamp": iso_now(),
            "action": "interaction_probe",
            "editorPid": int(client.instance_meta.get("processId")),
            "worldRef": world_ref,
            "phases": {},
            "screenshots": {},
        }
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0

    def py(self, code: str) -> Any:
        return _from_py(self.c.execute_python(code))

    def teleport(self, x: float, y: float, z: float, yaw: float, pitch: float = -8.0,
                 settle: float = 0.9, view_yaw: Any = None) -> Dict[str, Any]:
        vyaw = yaw if view_yaw is None else float(view_yaw)
        code = _TELEPORT.replace("__ARGS__", repr((float(x), float(y), float(z), float(yaw), float(vyaw), float(pitch))))
        self.py(code)
        time.sleep(settle)
        return self.state()

    def state(self) -> Dict[str, Any]:
        return self.py(_STATE.replace("__NAMES__", json.dumps(self.names)))

    def discover_companions(self) -> Dict[str, str]:
        code = (_DISCOVER_COMPANIONS
                .replace("__W__", json.dumps(WENWANG_CM))
                .replace("__F__", json.dumps(FOLLOWER_CM)))
        self.names = self.py(code) or {}
        return self.names

    def press(self, key: str, note: str, hold: float = 0.08) -> Dict[str, Any]:
        started = time.time()
        res = self.c.apply_input(
            [{"key": {"keyName": key}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}],
            duration=hold, world_ref=self.ref,
        )
        entry = {}
        if isinstance(res, dict) and res.get("entries"):
            entry = res["entries"][0]
        return {
            "key": key,
            "note": note,
            "heldTicks": entry.get("heldTicks"),
            "handledTicks": entry.get("handledTicks"),
            "hasHandler": entry.get("bHasHandler"),
            "wallSeconds": round(time.time() - started, 3),
        }

    def capture(self, name: str) -> Dict[str, Any]:
        raw = self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280,
        })
        png = extract_png_bytes(raw)
        path = self.out / name
        path.write_bytes(png)
        info = {"file": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest()}
        self.evidence["screenshots"][name] = info
        return info

    def run(self) -> Dict[str, Any]:
        self.discover_companions()
        self.evidence["companionComponents"] = self.names

        # ---------------- Phase 1: five-layer sand crate ----------------
        box: Dict[str, Any] = {"inputs": [], "states": [], "shots": []}
        self.evidence["phases"]["box"] = box
        box["before"] = self.teleport(*BOX_VANTAGE, 43.6, -9.0, view_yaw=75.0)
        box["shots"].append(self.capture("01_box_00_prompt.png"))
        for idx, wait_s in enumerate((1.05, 1.05, 0.85, 1.35, 1.25), 1):
            box["inputs"].append(self.press("E", "crate step %d" % idx))
            time.sleep(wait_s)
            box["states"].append(self.state())
            box["shots"].append(self.capture("02_box_%02d_after_e.png" % idx))
        box["cooldownWaitSeconds"] = 2.2
        time.sleep(box["cooldownWaitSeconds"])
        box["afterStreaming"] = self.state()
        box["shots"].append(self.capture("03_box_06_stream_done.png"))

        # ---------------- Phase 2: Wenwang & follower ----------------
        comp: Dict[str, Any] = {"inputs": [], "states": [], "shots": []}
        self.evidence["phases"]["companions"] = comp
        comp["beforeTalk"] = self.teleport(*COMPANION_VANTAGE, -36.8699, -8.0)
        comp["shots"].append(self.capture("04_companions_00_before_talk.png"))
        comp["inputs"].append(self.press("E", "talk Wenwang / start following"))
        time.sleep(2.2)
        comp["afterTalk"] = self.state()
        comp["shots"].append(self.capture("05_companions_01_following.png"))
        comp["inputs"].append(self.press("W", "walk forward with companions", hold=0.9))
        time.sleep(2.6)
        comp["afterWalk"] = self.state()
        comp["shots"].append(self.capture("06_companions_02_after_walk.png"))
        b, a, w = comp["beforeTalk"], comp["afterTalk"], comp["afterWalk"]
        comp["metrics"] = {
            "wenwangMoveAfterTalkCm": round(_dist3(b["wenwang"], a["wenwang"]), 1) if b.get("wenwang") and a.get("wenwang") else None,
            "followerMoveAfterTalkCm": round(_dist3(b["follower"], a["follower"]), 1) if b.get("follower") and a.get("follower") else None,
            "heroMoveAfterWalkCm": round(_dist3(a["hero"], w["hero"]), 1),
            "wenwangMoveAfterWalkCm": round(_dist3(a["wenwang"], w["wenwang"]), 1) if a.get("wenwang") and w.get("wenwang") else None,
            "followerMoveAfterWalkCm": round(_dist3(a["follower"], w["follower"]), 1) if a.get("follower") and w.get("follower") else None,
            "wenwangDistToHeroAfterWalkCm": round(_dist3(w["hero"], w["wenwang"]), 1) if w.get("wenwang") else None,
            "followerDistToHeroAfterWalkCm": round(_dist3(w["hero"], w["follower"]), 1) if w.get("follower") else None,
        }

        # ---------------- Phase 3: B campfire ----------------
        fire: Dict[str, Any] = {"inputs": [], "states": [], "woodPositions": [], "shots": []}
        self.evidence["phases"]["campfire"] = fire
        for idx, (wx, wz, ground) in enumerate(WOOD_PICKUPS):
            st = self.teleport(wx - 60.0, wz - 30.0, ground + 105.0, 0.0, -12.0, settle=0.85)
            fire["woodPositions"].append(st)
            fire["inputs"].append(self.press("E", "pick wood %d" % (idx + 1)))
            time.sleep(0.55)
        fire["afterWood"] = self.state()
        fire["beforeStrike"] = self.teleport(*FIRE_VANTAGE, 1.7, -10.0, settle=1.0)
        fire["shots"].append(self.capture("07_fire_00_unlit_side.png"))
        for idx, wait_s in enumerate((1.0, 1.0, 1.65), 1):
            fire["inputs"].append(self.press("E", "strike campfire %d" % idx))
            time.sleep(wait_s)
            if idx < 3:
                fire["states"].append(self.state())
        fire["afterLit"] = self.state()
        fire["shots"].append(self.capture("08_fire_01_lit_side.png"))
        time.sleep(1.2)
        fire["shots"].append(self.capture("09_fire_02_lit_steady.png"))

        # ---------------- Log evidence since probe start ----------------
        journal: List[str] = []
        if LOG_PATH.exists():
            with LOG_PATH.open("rb") as fh:
                fh.seek(self.log_start)
                new_text = fh.read().decode("utf-8", "replace")
            for line in new_text.splitlines():
                if "LogThreeBody: [日志]" in line:
                    journal.append(line)
        self.evidence["newJournalLines"] = journal
        self.evidence["completed"] = True
        self.evidence["completedAt"] = iso_now()
        return self.evidence


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe box/companion/campfire interactions in resident PIE")
    add_common_args(parser)
    args = parser.parse_args()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out_dir = ensure_dir(OUT_ROOT / ("interaction_%s" % stamp))
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(args.timeout, 45.0)).connect()
        if not client.is_pie_running():
            print("REFUSED: no active PIE (editor PID %s). Run start_pie.py first." % args.expected_pid, file=sys.stderr)
            return 2
        pie = get_pie_world(client)
        pie_ref = (pie or {}).get("world", {}).get("refPath") if pie else None
        if not pie_ref:
            print("REFUSED: PIE world ref not found.", file=sys.stderr)
            return 2
        probe = Probe(client, out_dir, pie_ref)
        evidence = probe.run()
        summary = out_dir / "summary.json"
        summary.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        comp = evidence["phases"]["companions"]["metrics"]
        fire_inputs = evidence["phases"]["campfire"]["inputs"]
        box_inputs = evidence["phases"]["box"]["inputs"]
        print("box inputs handled: %s" % [x.get("handledTicks") for x in box_inputs])
        print("companion metrics: %s" % json.dumps(comp, ensure_ascii=True))
        print("campfire inputs handled: %s" % [x.get("handledTicks") for x in fire_inputs])
        print("new journal lines: %d" % len(evidence.get("newJournalLines", [])))
        for line in evidence.get("newJournalLines", []):
            print("  " + line.encode("ascii", "backslashreplace").decode("ascii"))
        print("summary: %s" % summary)
        return 0
    except Exception as exc:
        print("INTERACTION PROBE FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
