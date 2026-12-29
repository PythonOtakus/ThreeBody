#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""朝歌之路 AdventureNext · 常驻 UE 官方 MCP 真实路线自动化。

严格区分：
  * route 模式（默认）：从全新 Selected Viewport PIE 的 A 出生点出发，仅用官方 InputToolset.ApplyInput
    发送真实按键（W/A/S/D/LeftShift/C/Space/E/R）完成 A→H→长夜；不按 1–8 传送、不按 T/V/G/F/M，
    不写角色位置/状态。execute_python 只用于**读取**角色/世界时间，以及把 PlayerController 的
    控制朝向瞄准下一路点（等价于鼠标转镜头）。每段位移、按键 handledTicks、检查点日志与可选截图都写入 summary。
  * --dry-run：不连接 MCP、不启动/操作 UE；只读取工程导出的地形/玩法数据验证全部路点/路段的可行走性、
    路线长度与按键白名单，并输出计划摘要（离线可行性，不冒充 UE 实测）。
  * --suite route（默认）完整通关；--suite retry 是真实行走到 C 后故意两次热倒再换影的失败恢复实测。
  * 不启动/停止 PIE，不编译，不重启/关闭编辑器，不修改 Source/Config/Content/Tools。

使用（由调度方在允许操作常驻 UE 时手动执行）：
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --dry-run --branch upper
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --suite route --branch upper
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --suite route --branch lower
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --suite route --branch ladder
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --suite route --branch patrol
  python Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py --suite retry
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
PROJECT_ROOT = STAGE.parents[2]
DATA_OVERLAY = STAGE / "Content" / "Data" / "threebody-adventure-next.json"
DATA_MERGED = PROJECT_ROOT / "Content" / "Data" / "threebody-adventure-next.json"

ALLOWED_KEYS = {"W", "A", "S", "D", "LeftShift", "C", "SpaceBar", "E", "R"}
FORBIDDEN_KEYS = {"One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "T", "V", "G", "F", "M", "Tab"}

_STATE_PY = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or h is None:
    raise RuntimeError('no PIE controller/character')
hl = h.get_actor_location()
ar = h.get_actor_rotation()
cr = pc.get_control_rotation()
json.dumps({
    'x': float(hl.x), 'y': float(hl.y), 'z': float(hl.z),
    'actorYaw': float(ar.yaw), 'controlYaw': float(cr.yaw), 'controlPitch': float(cr.pitch),
    'time': float(unreal.GameplayStatics.get_time_seconds(w)),
})
"""

_AIM_STATE_PY = r"""
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
h = unreal.GameplayStatics.get_player_character(w, 0)
if pc is None or h is None:
    raise RuntimeError('no PIE controller/character')
pc.set_control_rotation(unreal.Rotator(pitch=__PITCH__, yaw=__YAW__, roll=0.0))
hl = h.get_actor_location()
ar = h.get_actor_rotation()
cr = pc.get_control_rotation()
json.dumps({
    'x': float(hl.x), 'y': float(hl.y), 'z': float(hl.z),
    'actorYaw': float(ar.yaw), 'controlYaw': float(cr.yaw), 'controlPitch': float(cr.pitch),
    'time': float(unreal.GameplayStatics.get_time_seconds(w)),
})
"""


def load_data():
    world = json.loads((PROJECT_ROOT / "Content" / "Data" / "chaoge-world.json").read_text(encoding="utf-8-sig"))
    adv_path = DATA_MERGED if DATA_MERGED.exists() else DATA_OVERLAY
    adv = json.loads(adv_path.read_text(encoding="utf-8"))
    return world, adv, adv_path


def route_pts(world: Dict[str, Any], key: str) -> List[Tuple[float, float]]:
    return [(float(p["x"]), float(p["z"])) for p in world["routes"][key]["points"]]


class OfflineWorld:
    def __init__(self, world: Dict[str, Any]):
        T = world["terrain"]
        self.GX, self.GZ, self.H = T["cols"], T["rows"], T["heights"]
        self.Hot = world["lakes"]["hot"]
        self.Soak = world["lakes"]["soak"]

    def gy(self, x: float, z: float) -> float:
        GX, GZ, H = self.GX, self.GZ, self.H
        u = min(GX - 1 - 1e-4, max(0.0, (x + 768.0) / 3.0))
        v = min(GZ - 1 - 1e-4, max(0.0, (z + 384.0) / 3.0))
        ix, iz = int(math.floor(u)), int(math.floor(v))
        fx, fz = u - ix, v - iz
        i0 = iz * GX + ix
        h00, h10 = H[i0], H[i0 + 1]
        h01, h11 = H[i0 + GX], H[i0 + GX + 1]
        if fx + fz <= 1.0:
            return h00 + (h10 - h00) * fx + (h01 - h00) * fz
        return h11 + (h01 - h11) * (1.0 - fx) + (h10 - h11) * (1.0 - fz)

    def slope(self, x: float, z: float) -> float:
        e = 1.5
        return math.hypot((self.gy(x + e, z) - self.gy(x - e, z)) / (2 * e),
                          (self.gy(x, z + e) - self.gy(x, z - e)) / (2 * e))

    def lake_q(self, lk: Dict[str, Any], x: float, z: float) -> float:
        dx, dz = x - lk["x"], z - lk["z"]
        c, s = math.cos(lk["rot"]), math.sin(lk["rot"])
        u = (dx * c - dz * s) / lk["rx"]
        v = (dx * s + dz * c) / lk["rz"]
        a = math.atan2(v, u)
        r = math.hypot(u, v)
        w = 1.0 + 0.085 * math.sin(3 * a + 0.7 + lk["x"] * 0.01) + 0.045 * math.sin(5 * a + 1.9) + 0.028 * math.sin(2 * a - 0.6)
        return r / w

    def deep(self, x: float, z: float, g: float) -> bool:
        if self.lake_q(self.Hot, x, z) < 1.32 and g < self.Hot["y"] - 0.30:
            return True
        if self.lake_q(self.Soak, x, z) < 1.32 and g < self.Soak["y"] - 0.30:
            return True
        return False

    def walkable(self, x: float, z: float) -> bool:
        if x < -756.0 or x > 756.0 or z < -378.0 or z > 378.0:
            return False
        g = self.gy(x, z)
        if self.deep(x, z, g):
            return False
        return self.slope(x, z) <= 1.36

    def check_segment(self, a: Tuple[float, float], b: Tuple[float, float]) -> Dict[str, Any]:
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(math.ceil(L / 1.5)))
        bad = 0
        max_s = 0.0
        for i in range(n + 1):
            t = i / n
            x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            max_s = max(max_s, self.slope(x, z))
            if not self.walkable(x, z):
                bad += 1
        return {"length_m": round(L, 2), "max_slope": round(max_s, 3), "blocked_samples": bad}


class Runner:
    def __init__(self, args, world: Dict[str, Any], adv: Dict[str, Any], adv_path: pathlib.Path):
        self.args = args
        self.world = world
        self.adv = adv
        self.adv_path = adv_path
        self.oworld = OfflineWorld(world)
        self.dry = bool(args.dry_run)
        self.branch = args.branch
        self.suite = args.suite
        self.points = adv["points"]
        self.tuning = adv["tuning"]
        self.gold = route_pts(world, "gold")
        self.alt_lower = route_pts(world, "altLower")
        self.alt_patrol = route_pts(world, "altPatrol")
        self.out_dir: pathlib.Path = pathlib.Path(args.out_dir).resolve() if args.out_dir else (PROJECT_ROOT / "Saved" / "AdventureNext" / time.strftime("%Y%m%d_%H%M%S"))
        self.summary: Dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "tool": "Stage/Gameplay/AdventureNext/Tools/mcp_route_automation.py",
            "suite": self.suite, "branch": self.branch, "mode": "offline_dry_run" if self.dry else "real_walkthrough_official_mcp",
            "startedAsFreshPie": False, "forbiddenKeysUsed": [], "usedKeys": [], "legs": [], "inputs": [],
            "markers": [], "screenshots": [], "totalPlannedWalkM": 0.0, "completed": False,
        }
        self.used_keys: set = set()
        self.sim_pos: Tuple[float, float] = (-704.0, 204.0)
        self.sim_time = 0.0
        self.client = None
        self.world_ref = ""
        self.log_path = PROJECT_ROOT / "Saved" / "Logs" / "ThreeBody.log"
        self.log_pos = 0
        self.log_lines: List[str] = []
        self.leg_count = 0
        self.press_count = 0
        # 防篡改护栏：Python 片段只读角色/时间，或只把 PlayerController 控制朝向对准路点；绝不写位置/剧情状态。
        snippet_text = _STATE_PY + _AIM_STATE_PY
        for forbidden_api in ["set_actor_location", "set_actor_rotation", "teleport", "set_actor_hidden",
                              "destroy_actor", "spawn_actor", "set_actor_scale3d"]:
            if forbidden_api in snippet_text:
                raise RuntimeError("tamper guard: forbidden API in execute_python snippet: " + forbidden_api)
        if "set_control_rotation" not in _AIM_STATE_PY:
            raise RuntimeError("tamper guard: aim helper must only rotate PlayerController")
        self.summary["tamperGuards"] = {
            "pythonMutationApis": [],
            "cameraAimApi": "PlayerController.set_control_rotation (camera only)",
            "movementInputs": "InputToolset.ApplyInput keys only: " + ",".join(sorted(ALLOWED_KEYS)),
            "forbiddenInputs": sorted(FORBIDDEN_KEYS),
            "usesTeleportOrDebugKeys": False,
        }

    # ------------------------------------------------------------------ MCP / IO
    def connect(self) -> None:
        sys.path.insert(0, str(PROJECT_ROOT / "Tools" / "ResidentReview"))
        from resident_mcp import ResidentMcpClient, LOG_PATH, extract_png_bytes  # type: ignore
        self._extract_png_bytes = extract_png_bytes
        self.log_path = LOG_PATH
        self.client = ResidentMcpClient(self.args.url, self.args.expected_pid, max(float(self.args.timeout), 45.0)).connect()
        if not self.client.is_pie_running():
            raise RuntimeError("no active PIE in resident editor; refusing (run Tools/ResidentReview/start_pie.py manually first)")
        worlds = self.client.list_worlds()
        pie = [w for w in worlds if str(w.get("worldType", "")).lower() == "pie"]
        if not pie:
            raise RuntimeError("PIE active but no PIE world ref found")
        self.world_ref = (pie[0].get("world") or {}).get("refPath") or ""
        if not self.world_ref:
            raise RuntimeError("PIE world has no refPath")
        self.summary["editorPid"] = int(self.client.instance_meta.get("processId"))
        self.summary["worldRef"] = self.world_ref
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log_pos = self.log_path.stat().st_size if self.log_path.exists() else 0

    def _from_py(self, value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return value
        if isinstance(value, dict) and set(value.keys()) == {"returnValue"}:
            return self._from_py(value["returnValue"])
        return value

    def state(self) -> Dict[str, Any]:
        if self.dry:
            return {"x": self.sim_pos[0] * 100.0, "y": self.sim_pos[1] * 100.0, "z": self.oworld.gy(*self.sim_pos) * 100.0,
                    "time": self.sim_time, "vx": 0.0, "vy": 0.0, "vz": 0.0,
                    "controlYaw": 0.0, "controlPitch": -10.0, "actorYaw": 0.0}
        val = self._from_py(self.client.execute_python(_STATE_PY))
        if not isinstance(val, dict) or "x" not in val:
            raise RuntimeError("unexpected state result: %r" % (val,))
        return val

    def aim_and_state(self, yaw_deg: float, pitch_deg: float = -12.0) -> Dict[str, Any]:
        self.sim_time += 0.05 if self.dry else 0.0
        if self.dry:
            st = self.state()
            st["controlYaw"] = yaw_deg
            st["controlPitch"] = pitch_deg
            return st
        code = _AIM_STATE_PY.replace("__YAW__", "%.4f" % yaw_deg).replace("__PITCH__", "%.4f" % pitch_deg)
        val = self._from_py(self.client.execute_python(code))
        if not isinstance(val, dict) or "x" not in val:
            raise RuntimeError("unexpected aim state result: %r" % (val,))
        return val

    def apply_input(self, key: str, hold: float, note: str = "") -> int:
        if key not in ALLOWED_KEYS:
            raise RuntimeError("key not in AdventureNext real-walkthrough allowlist: " + key)
        if key in FORBIDDEN_KEYS:
            self.summary["forbiddenKeysUsed"].append(key)
            raise RuntimeError("forbidden/debug key requested: " + key)
        self.used_keys.add(key)
        self.press_count += 1
        entry = {"key": key, "note": note, "hold": round(float(hold), 3)}
        if self.dry:
            self.sim_time += min(float(hold), 0.5) if key in ("E", "C", "SpaceBar") else 0.05
            self.summary["inputs"].append(entry)
            return 1
        res = self.client.apply_input(
            [{"key": {"keyName": key}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}],
            duration=float(hold), world_ref=self.world_ref)
        handled = None
        if isinstance(res, dict) and res.get("entries"):
            handled = res["entries"][0].get("handledTicks")
        entry["handledTicks"] = handled
        self.summary["inputs"].append(entry)
        return 0 if handled is None else int(handled)

    def apply_input_multi(self, keys: List[str], hold: float, note: str = "") -> None:
        for k in keys:
            if k not in ALLOWED_KEYS or k in FORBIDDEN_KEYS:
                raise RuntimeError("key not allowed: " + k)
            self.used_keys.add(k)
        self.press_count += 1
        entry = {"keys": keys, "note": note, "hold": round(float(hold), 3)}
        if self.dry:
            self.sim_time += min(float(hold), 0.5)
            self.summary["inputs"].append(entry)
            return
        entries = [{"key": {"keyName": k}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}} for k in keys]
        res = self.client.apply_input(entries, duration=float(hold), world_ref=self.world_ref)
        if isinstance(res, dict) and res.get("entries"):
            entry["handledTicks"] = [e.get("handledTicks") for e in res["entries"]]
        self.summary["inputs"].append(entry)

    def sleep(self, seconds: float) -> None:
        if self.dry:
            self.sim_time += float(seconds)
        else:
            time.sleep(max(0.0, float(seconds)))

    def read_log(self) -> str:
        if self.dry or not self.log_path.exists():
            return ""
        with self.log_path.open("rb") as fh:
            fh.seek(self.log_pos)
            raw = fh.read()
            self.log_pos = fh.tell()
        text = raw.decode("utf-8", "replace")
        self.log_lines.extend(text.splitlines())
        return text

    def wait_for_log(self, needle: str, timeout: float = 8.0, note: str = "") -> bool:
        marker = {"needle": needle, "note": note, "dryRunPlanned": self.dry}
        self.summary["markers"].append(marker)
        if self.dry:
            self.sim_time += 0.3
            marker["ok"] = True
            return True
        deadline = time.time() + timeout
        while True:
            text = self.read_log()
            if needle in text or any(needle in ln for ln in self.log_lines[-80:]):
                marker["ok"] = True
                return True
            if time.time() >= deadline:
                marker["ok"] = False
                raise RuntimeError("log marker not observed within %.1fs: %s (%s)" % (timeout, needle, note))
            time.sleep(0.15)

    def screenshot(self, name: str) -> None:
        shot = {"name": name, "dryRunPlanned": self.dry}
        if self.dry:
            self.summary["screenshots"].append(shot)
            return
        if not self.args.screenshots:
            self.summary["screenshots"].append({"name": name, "skipped": "disabled"})
            return
        raw = self.client.call_toolset_raw("SceneCaptureToolset.SceneCaptureToolset", "CaptureGameViewport",
                                           {"world": {"refPath": self.world_ref}, "maxResolution": int(self.args.resolution)})
        png = self._extract_png_bytes(raw)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        p = self.out_dir / name
        p.write_bytes(png)
        shot.update({"file": str(p), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest()})
        self.summary["screenshots"].append(shot)

    # ------------------------------------------------------------------ movement
    def _validate_leg(self, a: Tuple[float, float], b: Tuple[float, float], tol: float) -> None:
        if not self.oworld.walkable(*b):
            raise RuntimeError("target waypoint not walkable: %r" % (b,))
        st = self.oworld.check_segment(a, b)
        if st["blocked_samples"] > 0:
            raise RuntimeError("segment not walkable in offline feasibility: %r -> %r %s" % (a, b, st))

    def walk_to(self, target_cm_or_m: Tuple[float, float], tol_m: float = 1.25, sprint: bool = True, note: str = "walk") -> None:
        # 统一入参为米坐标（与导出数据一致）
        tx, tz = float(target_cm_or_m[0]), float(target_cm_or_m[1])
        a = self.sim_pos
        self._validate_leg(a, (tx, tz), tol_m)
        leg: Dict[str, Any] = {"note": note, "from": [round(a[0], 2), round(a[1], 2)], "to": [round(tx, 2), round(tz, 2)],
                               "tolM": tol_m, "sprint": bool(sprint), "dryRunPlanned": self.dry}
        if self.dry:
            d = math.hypot(tx - a[0], tz - a[1])
            self.summary["totalPlannedWalkM"] += d
            self.sim_time += d / (6.9 if sprint else 3.7)
            self.sim_pos = (tx, tz)
            self.used_keys.add("W")
            if sprint:
                self.used_keys.add("LeftShift")
            leg.update({"movedM": round(d, 2), "ok": True})
            self.summary["legs"].append(leg)
            self.leg_count += 1
            return
        start_st = self.state()
        sx, sy = start_st["x"] / 100.0, start_st["y"] / 100.0
        leg["start"] = [round(sx, 2), round(sy, 2)]
        deadline = time.time() + float(self.args.leg_timeout)
        max_chunk = float(self.args.max_chunk)
        stuck = 0
        last_x, last_y = sx, sy
        while True:
            st = self.state()
            cx, cy = st["x"] / 100.0, st["y"] / 100.0
            dx, dz = tx - cx, tz - cy
            dist = math.hypot(dx, dz)
            if dist <= tol_m:
                break
            if time.time() > deadline:
                raise RuntimeError("walk_to timeout %.1fs at (%.1f,%.1f) target (%.1f,%.1f) note=%s" % (
                    self.args.leg_timeout, cx, cy, tx, tz, note))
            yaw = math.degrees(math.atan2(dz, dx))
            speed_est = (6.9 if sprint else 3.7)
            hold = max(0.10, min(max_chunk, (dist - tol_m * 0.35) / speed_est))
            self.aim_and_state(yaw, -12.0)
            keys = ["W", "LeftShift"] if sprint else ["W"]
            self.apply_input_multi(keys, hold, note)
            time.sleep(0.05)
            st2 = self.state()
            nx, ny = st2["x"] / 100.0, st2["y"] / 100.0
            moved = math.hypot(nx - last_x, ny - last_y)
            if moved < 0.03:
                stuck += 1
                if stuck >= 5:
                    # 尝试轻微横移绕开边缘凸起（仍只使用真实按键 A/D）
                    self.apply_input("A" if (len(self.summary["legs"]) % 2 == 0) else "D", 0.25, "unstuck sidestep")
                    time.sleep(0.06)
                    stuck = 0
            else:
                stuck = 0
            last_x, last_y = nx, ny
        end_st = self.state()
        ex, ey = end_st["x"] / 100.0, end_st["y"] / 100.0
        moved_total = math.hypot(ex - sx, ey - sy)
        leg.update({"end": [round(ex, 2), round(ey, 2)], "movedM": round(moved_total, 2), "ok": True})
        self.summary["totalPlannedWalkM"] += moved_total
        self.summary["legs"].append(leg)
        self.sim_pos = (ex, ey)
        self.leg_count += 1
        if moved_total < 0.2 and math.hypot(tx - sx, tz - sy) > tol_m:
            raise RuntimeError("walk_to made no progress: %s" % note)

    def go(self, pts: List[Tuple[float, float]], tol_m: float = 1.25, sprint: bool = True, note: str = "route") -> None:
        for i, p in enumerate(pts):
            self.walk_to(p, tol_m, sprint, "%s[%d]" % (note, i))

    def press(self, key: str, hold: float = 0.09, wait: float = 0.25, note: str = "") -> None:
        self.apply_input(key, hold, note)
        self.sleep(wait)

    def press_E(self, times: int = 1, wait_each: float = 0.45, note: str = "") -> None:
        for i in range(times):
            self.press("E", 0.09, wait_each, "%s#%d" % (note, i + 1))

    def aim_at(self, target_m: Tuple[float, float], pitch: float = -12.0) -> None:
        st = self.state()
        dx = target_m[0] - st["x"] / 100.0
        dz = target_m[1] - st["y"] / 100.0
        self.aim_and_state(math.degrees(math.atan2(dz, dx)), pitch)

    def cross_pendulum_line(self, start: Tuple[float, float], end: Tuple[float, float], label: str) -> None:
        """在真实同步相位安全窗内，用一次连续 W+Shift 输入冲过摆线。"""
        self.walk_to(start, tol_m=0.55, sprint=True, note=label + "_stage")
        dx, dz = end[0] - start[0], end[1] - start[1]
        yaw = math.degrees(math.atan2(dz, dx))
        dist = math.hypot(dx, dz)
        hold = max(0.7, min(1.8, dist / 6.6))
        if self.dry:
            self.sim_time += hold
            self.sim_pos = end
            self.used_keys.update(["W", "LeftShift"])
            self.summary["legs"].append({"note": label + "_cross_dry", "from": list(start), "to": list(end),
                                         "plannedHoldSeconds": round(hold, 2), "ok": True, "dryRunPlanned": True})
            self.summary["totalPlannedWalkM"] += dist
            return
        # 同步摆：angle = sin(t*omega)*amp，危险在 |sin| 小时；安全窗中心 |sin|=1。
        # 等到安全窗开启后约 0.2s（q≈0.70~0.95 rad）再起跑，10m 用时约 1.45s，在窗口结束前留 >0.6s。
        omega = 0.784
        deadline = time.time() + float(self.args.wait_timeout)
        while True:
            st = self.state()
            q = (st["time"] * omega) % math.pi
            # 用安全窗中心前 ~0.6s 开跑；考虑无需读取内部相位，留出世界时间差余量。
            if 0.82 <= q <= 0.96:
                break
            if time.time() > deadline:
                raise RuntimeError("timed out waiting for pendulum safe window before " + label)
            time.sleep(0.03)
        self.aim_and_state(yaw, -14.0)
        self.apply_input_multi(["W", "LeftShift"], hold, label + "_cross")
        time.sleep(0.18)
        st2 = self.state()
        ex, ey = st2["x"] / 100.0, st2["y"] / 100.0
        self.summary["legs"].append({"note": label + "_cross", "from": list(start), "to": list(end),
                                     "end": [round(ex, 2), round(ey, 2)], "holdSeconds": round(hold, 2), "ok": True})
        # 接受停在出口附近（允许 2.5m 偏差），否则失败，不能靠日志冒充穿摆
        if math.hypot(ex - end[0], ey - end[1]) > 2.8:
            raise RuntimeError("%s did not reach crossing exit: (%.1f,%.1f) vs (%.1f,%.1f)" % (label, ex, ey, end[0], end[1]))
        self.sim_pos = (ex, ey)
        self.summary["totalPlannedWalkM"] += math.hypot(ex - start[0], ey - start[1])

    def cross_ice_zone(self, center: Tuple[float, float], direction: Tuple[float, float], radius_m: float, label: str) -> None:
        ln = math.hypot(direction[0], direction[1])
        ux, uz = direction[0] / ln, direction[1] / ln
        start = (center[0] - ux * (radius_m + 1.1), center[1] - uz * (radius_m + 1.1))
        end = (center[0] + ux * (radius_m + 1.1), center[1] + uz * (radius_m + 1.1))
        self.walk_to(start, tol_m=0.75, sprint=True, note=label + "_approach")
        yaw = math.degrees(math.atan2(end[1] - start[1], end[0] - start[0]))
        dist = math.hypot(end[0] - start[0], end[1] - start[1])
        hold = max(0.75, min(1.35, dist / 6.4 + 0.12))
        if self.dry:
            self.sim_time += hold
            self.sim_pos = end
            self.used_keys.update(["W", "LeftShift"])
            self.summary["legs"].append({"note": label + "_cross_dry", "from": list(start), "to": list(end),
                                         "plannedHoldSeconds": round(hold, 2), "ok": True, "dryRunPlanned": True})
            self.summary["totalPlannedWalkM"] += dist
            return
        self.aim_and_state(yaw, -14.0)
        self.apply_input_multi(["W", "LeftShift"], hold, label + "_cross")
        time.sleep(0.15)
        st = self.state()
        ex, ey = st["x"] / 100.0, st["y"] / 100.0
        if math.hypot(ex - end[0], ey - end[1]) > 2.2:
            raise RuntimeError("%s did not clear thin ice: (%.1f,%.1f) vs (%.1f,%.1f)" % (label, ex, ey, end[0], end[1]))
        self.sim_pos = (ex, ey)
        self.summary["legs"].append({"note": label + "_cross", "from": list(start), "to": list(end),
                                     "end": [round(ex, 2), round(ey, 2)], "holdSeconds": round(hold, 2), "ok": True})
        self.summary["totalPlannedWalkM"] += math.hypot(ex - start[0], ey - start[1])

    # ------------------------------------------------------------------ scenario shared helpers
    def group_line_count(self, key: str) -> int:
        for grp in self.adv.get("dialogues", []):
            if isinstance(grp, dict) and grp.get("key") == key:
                return len(grp.get("lines", []))
        return 0

    def do_A(self) -> None:
        # A 出生点 -> 木箱观察点（与现有 ResidentReview interaction_probe 一致的箱前位置）-> 五层流沙完整 12 步 E -> 周文王同行
        self.walk_to((-694.4, 192.75), tol_m=0.8, sprint=False, note="A_to_box")
        self.press_E(1, 0.35, "box_step1"); self.sleep(0.9)
        self.press_E(1, 0.35, "box_step2"); self.sleep(0.9)
        self.press_E(1, 0.35, "box_step3"); self.sleep(0.75)
        self.press_E(1, 0.35, "box_step4"); self.sleep(1.2)
        self.press_E(1, 0.35, "box_step5_sand"); self.sleep(3.25)
        self.press_E(1, 0.35, "box_step6_first_dawn"); self.sleep(2.55)
        self.press_E(1, 0.35, "box_step7_compare"); self.sleep(0.7)
        self.press_E(4, 0.55, "box_dialogue"); self.sleep(0.4)
        self.press_E(1, 0.35, "box_step8_review"); self.sleep(0.5)
        self.wait_for_log("五层流沙与两次光向已记入日志", 4.0, "A box done")
        self.screenshot("01_A_box_done.png")
        self.walk_to((-693.0, 196.0), tol_m=0.8, sprint=False, note="A_to_wenwang")
        self.press_E(1, 0.35, "A_follow_wenwang"); self.sleep(0.8)
        self.wait_for_log("朝歌", 15.0, "A follow multi-round dialogue")
        self.screenshot("02_A_companions.png")

    def do_B(self) -> None:
        self.go([self.gold[1], self.gold[2], self.gold[3], self.gold[4]], tol_m=1.4, sprint=True, note="B_gold")
        # 拾取三捆碎柴（真实靠近每个拾取点按 E）
        wood = self.world["woodPickups"]
        for i, wp in enumerate(wood):
            self.walk_to((wp["x"], wp["z"]), tol_m=1.3, sprint=True, note="B_wood_%d" % (i + 1))
            self.press_E(1, 0.35, "pick_wood_%d" % (i + 1)); self.sleep(0.35)
        self.wait_for_log("三捆碎柴已在手", 3.0, "B wood 3/3")
        # 到 B 火塘旁，间隔 > 0.62s 输入锁，共 3 次打火
        self.walk_to((-505.5, 86.0), tol_m=0.9, sprint=True, note="B_fire")
        self.press_E(1, 0.35, "strike_1"); self.sleep(0.9)
        self.press_E(1, 0.35, "strike_2"); self.sleep(0.9)
        self.press_E(1, 0.35, "strike_3"); self.sleep(1.3)
        self.wait_for_log("营火重新燃起", 4.0, "B campfire lit")
        self.wait_for_log("烧些脱水者", 8.0, "B canon dialogue after fire")
        self.screenshot("03_B_fire_lit.png")

    def do_C(self, intentional_failures: int = 0) -> None:
        # 走 B→C 金线路点（到 C 区触发 Heat）
        self.go([self.gold[5], self.gold[6], self.gold[7], self.gold[8]], tol_m=1.4, sprint=True, note="C_gold")
        self.wait_for_log("大太阳临空", 4.0, "C heat triggered")
        if intentional_failures > 0:
            # 失败重试实测：站在旧影外烈日下直到热暴露 100，验证及时复位与第二次辅助
            self.walk_to((-288.0, 146.0), tol_m=1.0, sprint=False, note="C_heat_fail_spot")
            for n in range(intentional_failures):
                self.sleep(0.2)
            self.wait_for_log("热暴露达到 100", 28.0, "C heat failure respawn")
            self.wait_for_log("缩影岩前", 4.0, "C respawn checkpoint")
            if intentional_failures >= 2:
                self.wait_for_log("烈日", 4.0, "C second failure aid")
        # 旧影：先到岩旁按 E 蒙皮遮头，再到旧影点停 2.4s
        self.walk_to((-295.0, 158.0), tol_m=0.55, sprint=True, note="C_old_shade")
        self.press_E(1, 0.35, "cover_head"); self.sleep(2.55)
        self.wait_for_log("旧影里热浪暂退", 4.0, "C old shade hold 2s")
        # 留在旧影等待过顶（4.5s + 热值 >50 时先降温；留足 7s）
        self.sleep(6.2)
        self.wait_for_log("太阳过顶", 5.0, "C overhead announced")
        self.walk_to((-303.0, 158.0), tol_m=0.55, sprint=True, note="C_new_shade")
        self.sleep(2.55)
        self.wait_for_log("新影里热浪退去", 4.0, "C new shade hold 2s")
        self.screenshot("04_C_shade_handoff.png")
        # 岩脚交接：4 段 E（断粮→询问→承诺→交接），新影点到交接点 < 11.5m
        self.press_E(4, 0.55, "C_handoff")
        self.sleep(0.5)
        self.wait_for_log("接住周文王卷好的皮卷", 4.0, "C scroll handoff")
        self.wait_for_log("负重使平地速度变为", 4.0, "C scroll burden")
        self.screenshot("05_C_scroll.png")

    def do_rift_to_D(self) -> None:
        if self.branch in ("upper", "patrol"):
            self.walk_to(self.gold[8], tol_m=1.2, sprint=True, note="rift_upper_to_gold")
            self.walk_to(self.gold[9], tol_m=0.85, sprint=True, note="rift_upper_anchor1")
            self.press_E(1, 0.35, "upper_vault_E"); self.sleep(1.15)
            if self.dry:
                self.sim_pos = tuple(self.points["upper_anchor_1_to"])
                self.summary["legs"].append({"note": "upper_vault_traverse_dry", "from": list(self.points["upper_anchor_1"]),
                                             "to": list(self.points["upper_anchor_1_to"]), "ok": True, "dryRunPlanned": True})
            self.wait_for_log("翻过窄岩阶", 4.0, "upper vault done")
            self.walk_to(self.gold[10], tol_m=0.85, sprint=True, note="rift_upper_anchor2")
            self.press_E(1, 0.35, "upper_climb_E"); self.sleep(1.35)
            if self.dry:
                self.sim_pos = tuple(self.points["upper_anchor_2_to"])
                self.summary["legs"].append({"note": "upper_climb_traverse_dry", "from": list(self.points["upper_anchor_2"]),
                                             "to": list(self.points["upper_anchor_2_to"]), "ok": True, "dryRunPlanned": True})
            self.wait_for_log("抓住岩缝上攀", 4.0, "upper climb done")
            self.walk_to(self.gold[11], tol_m=1.3, sprint=True, note="rift_upper_to_D1")
            self.walk_to(self.gold[12], tol_m=1.3, sprint=True, note="rift_upper_to_D2")
        elif self.branch == "lower":
            self.walk_to(self.gold[8], tol_m=1.3, sprint=True, note="rift_lower_start")
            self.walk_to(self.alt_lower[1], tol_m=1.3, sprint=True, note="rift_lower_1")
            self.walk_to(self.alt_lower[2], tol_m=1.3, sprint=True, note="rift_lower_2")
            # 干台检查点 + 干柴支线
            self.walk_to(tuple(self.points["lower_dry_checkpoint"]), tol_m=1.1, sprint=True, note="rift_lower_dry")
            self.walk_to(tuple(self.points["lower_kindling"]), tol_m=0.9, sprint=True, note="rift_lower_kindling")
            self.press_E(1, 0.35, "pick_kindling"); self.sleep(0.35)
            self.wait_for_log("干柴", 3.0, "lower kindling pickup")
            # 两块薄冰：单次连续 W+Shift 冲刺穿过（真实按键）
            dir1 = (-97.0 - (-110.0), 101.0 - 133.0)
            self.cross_ice_zone((-110.0, 133.0), dir1, float(self.adv["ice_zones"][0]["radius_m"]), "ice1")
            self.cross_ice_zone((-97.0, 101.0), dir1, float(self.adv["ice_zones"][1]["radius_m"]), "ice2")
            self.walk_to(tuple(self.points["lower_exit"]), tol_m=1.2, sprint=True, note="rift_lower_exit")
            self.walk_to(self.alt_lower[4], tol_m=1.3, sprint=True, note="rift_lower_to_D")
            self.wait_for_log("连续跨过薄冰", 4.0, "lower ice route done")
        elif self.branch == "ladder":
            self.walk_to(self.gold[8], tol_m=1.3, sprint=True, note="rift_ladder_start")
            self.walk_to(self.alt_lower[1], tol_m=1.3, sprint=True, note="rift_ladder_1")
            self.walk_to(self.alt_lower[2], tol_m=1.3, sprint=True, note="rift_ladder_2")
            self.walk_to(tuple(self.points["lower_dry_checkpoint"]), tol_m=1.1, sprint=True, note="rift_ladder_dry")
            self.walk_to(tuple(self.points["ladder_foot"]), tol_m=1.1, sprint=True, note="rift_ladder_foot")
            self.press_E(1, 0.35, "ladder_unlock"); self.sleep(0.55)
            self.wait_for_log("拉开卡在崖壁的绳梯", 4.0, "ladder unlocked")
            self.press_E(1, 0.35, "ladder_climb"); self.sleep(3.75)
            if self.dry:
                self.sim_pos = tuple(self.points["ladder_top"])
                self.summary["legs"].append({"note": "ladder_traverse_dry", "from": list(self.points["ladder_foot"]),
                                             "to": list(self.points["ladder_top"]), "ok": True, "dryRunPlanned": True})
            self.wait_for_log("沿绳梯攀过崖壁", 5.0, "ladder climb traverse done")
            self.walk_to((-167.0, 16.0), tol_m=1.4, sprint=True, note="rift_ladder_top_to_gold2")
            self.walk_to(self.gold[11], tol_m=1.3, sprint=True, note="rift_ladder_to_D1")
            self.walk_to(self.gold[12], tol_m=1.3, sprint=True, note="rift_ladder_to_D2")
        else:
            raise RuntimeError("unknown branch for C-D: " + self.branch)

    def do_lake_to_E(self) -> None:
        # D→E 避暑湖：沿金线南岸接近干石架 26m 触发，随后沿旱岸到干石架
        self.walk_to(self.gold[13], tol_m=1.3, sprint=True, note="lake_approach_1")
        self.walk_to((18.0, -3.0), tol_m=1.2, sprint=False, note="lake_trigger_point")
        self.wait_for_log("暴热压来", 4.0, "lake heat event triggered")
        self.go([(15.0, -5.0), (15.0, -7.0), (18.0, -9.0), (21.0, -12.0), (24.0, -15.0), (27.0, -18.0), (30.0, -21.0),
                 tuple(self.points["lake_shelf"])], tol_m=1.1, sprint=True, note="lake_shore_to_shelf")
        shelf = tuple(self.points["lake_shelf"])
        self.aim_at(tuple(self.points["lake_follower"]))
        self.press_E(1, 0.35, "lake_place_follower"); self.sleep(0.55)
        self.wait_for_log("安顿在高于水位的干石架", 4.0, "lake follower shelf")
        self.press_E(1, 0.35, "lake_unload_box_scroll"); self.sleep(0.55)
        self.wait_for_log("卸下木箱", 4.0, "lake box+scroll shelf")
        self.walk_to(tuple(self.points["lake_shallow"]), tol_m=0.8, sprint=False, note="lake_shallow_soak")
        self.sleep(float(self.tuning["lake_soak_seconds"]) + 1.0)
        self.wait_for_log("暴热退去", 4.0, "lake soak complete")
        self.screenshot("06_lake_soak.png")
        self.walk_to(shelf, tol_m=0.9, sprint=True, note="lake_back_to_shelf")
        self.press_E(1, 0.35, "lake_retrieve_scroll_box"); self.sleep(0.55)
        self.wait_for_log("取回皮卷与木箱", 4.0, "lake scroll/box retrieved")
        # 回金线 -> E 台地
        self.go([(30.0, -21.0), (27.0, -18.0), (24.0, -15.0), (21.0, -12.0), (18.0, -9.0), (15.0, -7.0),
                 (29.0, -1.0), self.gold[14], self.gold[15], self.gold[16]], tol_m=1.3, sprint=True, note="E_to_plateau")
        # 两次观测（按 E 后静止 2.4s）
        self.press_E(1, 0.35, "observe_1"); self.sleep(2.55)
        self.wait_for_log("第一次观测", 4.0, "E observe 1")
        self.press_E(1, 0.35, "observe_2"); self.sleep(2.55)
        self.wait_for_log("两次观测叠合", 4.0, "E observe 2")
        # 与周文王多轮对话（按 JSON 中 e_stars 实际行数逐句 E），完成后目标转 F
        star_lines = self.group_line_count("e_stars")
        if star_lines <= 0:
            raise RuntimeError("missing e_stars dialogue group in AdventureNext data")
        self.press_E(star_lines, 0.55, "E_stars_dialogue")
        self.wait_for_log("飞星与朝歌的预言已记入日志", 4.0, "E stars dialogue complete")
        self.screenshot("07_E_observatory.png")

    def do_F_to_G(self) -> None:
        self.go([self.gold[17], self.gold[18], self.gold[19], self.gold[20]], tol_m=1.4, sprint=True, note="F_gold_approach")
        # 第一道塔脚凹室听号子
        self.walk_to(tuple(self.points["f_alcove_1"]), tol_m=0.9, sprint=True, note="F_alcove1")
        self.press_E(1, 0.35, "F_observe_rhythm"); self.sleep(0.55)
        self.wait_for_log("号子记录", 4.0, "F rhythm observed")
        if self.branch == "patrol":
            # 南侧巡道：按 C 低身过低洞，再按 E 攀检修台
            self.walk_to(self.alt_patrol[1], tol_m=1.3, sprint=True, note="F_patrol_to_low")
            self.press("C", 0.09, 0.35, "F_patrol_crouch")
            self.walk_to(tuple(self.points["patrol_low"]), tol_m=1.0, sprint=False, note="F_patrol_low_zone")
            self.sleep(0.95)
            self.wait_for_log("低身穿过撑木低洞", 4.0, "F patrol low crouched")
            self.press("C", 0.09, 0.35, "F_patrol_stand")
            self.walk_to(tuple(self.points["patrol_climb"]), tol_m=1.0, sprint=True, note="F_patrol_climb_point")
            self.press_E(1, 0.35, "F_patrol_climb_E"); self.sleep(1.2)
            if self.dry:
                self.sim_pos = tuple(self.points["patrol_climb_to"])
                self.summary["legs"].append({"note": "patrol_climb_traverse_dry", "from": list(self.points["patrol_climb"]),
                                             "to": list(self.points["patrol_climb_to"]), "ok": True, "dryRunPlanned": True})
            self.wait_for_log("登上检修台", 4.0, "F patrol climb done")
            self.wait_for_log("外围巡道走通", 4.0, "F patrol route passed")
            self.walk_to(self.alt_patrol[3], tol_m=1.4, sprint=True, note="F_patrol_to_G")
            self.walk_to((660.0, -140.0), tol_m=1.2, sprint=True, note="G_spawn_patrol")
        else:
            # 直接路：等待真实同步相位安全窗，冲刺穿过两道真实摆线
            self.walk_to((416.0, -67.0), tol_m=0.6, sprint=True, note="F_gate1_stage")
            self.cross_pendulum_line((416.0, -67.0), (416.0, -77.0), "gate1")
            self.wait_for_log("穿过第一道同步巨摆线", 3.0, "F gate1 passed")
            self.walk_to((471.0, -106.0), tol_m=0.7, sprint=True, note="F_to_gate2_stage")
            self.cross_pendulum_line((471.0, -106.0), (477.0, -98.0), "gate2")
            self.wait_for_log("穿过两道同步巨摆线", 3.0, "F gate2 passed")
            self.screenshot("08_F_pendulum.png")
            self.walk_to(self.gold[21], tol_m=1.3, sprint=True, note="F_after_gate_gold")
            self.walk_to(self.gold[22], tol_m=1.4, sprint=True, note="F_to_G_gold")
            self.walk_to((660.0, -140.0), tol_m=1.2, sprint=True, note="G_spawn")
        # G 殿前通报 3 段
        self.press_E(3, 0.55, "G_report")
        self.wait_for_log("纣王准你入殿占卜", 4.0, "G report done")
        # 走到洞门外交互点，按 C 俯身，按 E 进入长隧
        portal = self.world["pyramid"]["portal"]
        portal_out = (portal["x"] + portal["normalX"] * 1.3, portal["z"] + portal["normalZ"] * 1.3)
        self.walk_to(portal_out, tol_m=0.75, sprint=True, note="G_portal_out")
        self.press("C", 0.09, 0.35, "G_crouch_enter")
        self.press_E(1, 0.35, "G_enter"); self.sleep(2.35)
        self.wait_for_log("长隧窄而黑", 4.0, "G inside")
        # 六段占卜，每段等 > 0.75s 冷却
        for i in range(6):
            self.press_E(1, 0.35, "prophecy_%d" % (i + 1))
            self.sleep(0.95)
        self.wait_for_log("六段预测全部印证", 4.0, "G prophecy complete")
        self.screenshot("09_G_prophecy.png")
        # 原路退出：保持俯身，按 E（冷却 0.5s）
        self.sleep(0.65)
        self.press_E(1, 0.35, "G_exit"); self.sleep(0.55)
        self.wait_for_log("洞外已从黑夜化作晴昼", 4.0, "G exit to daylight")
        # 退出后 C 仍蹲着；再按 C 起身，方便奔跑
        self.press("C", 0.09, 0.35, "G_stand_after_exit")

    def do_H_and_ending(self) -> None:
        # G -> H 沿金线反向（避开洞门中心碰撞，走门外->598,-193->574,-256->H）
        self.walk_to((640.0, -170.0), tol_m=1.3, sprint=True, note="H_gold_leave_G")
        self.walk_to(self.gold[24], tol_m=1.4, sprint=True, note="H_gold_1")
        self.walk_to(self.gold[25], tol_m=1.4, sprint=True, note="H_gold_2")
        self.walk_to((512.0, -268.0), tol_m=1.3, sprint=True, note="H_spawn")
        # 循环搬 10 捆皮卷，记录八日观察
        scrolls = self.world["scrollPickups"]
        for i, sp in enumerate(scrolls):
            self.walk_to((sp["x"], sp["z"]), tol_m=1.3, sprint=True, note="H_scroll_%d_pick" % (i + 1))
            self.press_E(1, 0.35, "pick_scroll_%d" % (i + 1)); self.sleep(0.3)
            self.walk_to((512.0, -272.0), tol_m=1.0, sprint=True, note="H_scroll_%d_deliver" % (i + 1))
            self.press_E(1, 0.35, "deliver_scroll_%d" % (i + 1)); self.sleep(0.45)
            if i == 0:
                self.wait_for_log("第一车皮卷入仓", 4.0, "H transport unlocked")
            if i < 8:
                self.wait_for_log("浸泡第 %d 日" % (i + 1), 3.5, "H soak day %d" % (i + 1))
        self.wait_for_log("十捆皮卷全部入仓", 4.0, "H all scrolls")
        self.screenshot("10_H_store_days.png")
        # 湖边追随者：查看双结皮卷 -> 扶起喂水，两段 E
        self.walk_to((510.0, -281.0), tol_m=0.9, sprint=True, note="H_follower_shore")
        self.press_E(1, 0.35, "H_inspect_follower"); self.sleep(0.55)
        self.wait_for_log("带双结的皮卷", 4.0, "H inspect double-knot scroll")
        self.press_E(1, 0.35, "H_revive_follower"); self.sleep(0.65)
        self.wait_for_log("重新抓住岸石", 4.0, "H follower revived")
        # 广场中央第八夜庆典
        self.walk_to((512.0, -272.0), tol_m=1.0, sprint=True, note="H_plaza_festival")
        self.press_E(1, 0.35, "H_celebration"); self.sleep(0.65)
        self.wait_for_log("太阳再也没有升起来", 4.0, "H eighth night no sunrise")
        self.screenshot("11_H_festival.png")
        # 回 G 王宫洞门复命：H->gold24->gold23 方向，避开洞门中心到门外
        self.walk_to(self.gold[25], tol_m=1.4, sprint=True, note="H_return_1")
        self.walk_to(self.gold[24], tol_m=1.4, sprint=True, note="H_return_2")
        self.walk_to((640.0, -170.0), tol_m=1.3, sprint=True, note="H_return_3")
        self.walk_to((660.0, -140.0), tol_m=1.2, sprint=True, note="G_final_audience_point")
        self.press_E(3, 0.95, "G_final_audience")
        self.sleep(0.8)
        self.wait_for_log("三颗飞星", 5.0, "final audience three flying stars")
        self.wait_for_log("四十八年", 5.0, "ending 48 years / 137 civilization")
        self.screenshot("12_long_night_ending.png")

    def run_suite(self) -> None:
        if not self.dry:
            st = self.state()
            dist_a = math.hypot(st["x"] / 100.0 - (-704.0), st["y"] / 100.0 - 204.0)
            if dist_a > 8.0:
                raise RuntimeError("REFUSED: PIE hero is not at fresh A spawn (dist %.1fm); start a fresh PIE before route automation" % dist_a)
            self.summary["startedAsFreshPie"] = True
            self.summary["startState"] = st
        else:
            self.summary["startedAsFreshPie"] = True
        if self.suite == "retry":
            self.do_A(); self.do_B(); self.do_C(intentional_failures=2)
            # 仍须换影成功不算完整通关：retry suite 明确以 C 失败恢复为验收点
            self.summary["scopeNote"] = "retry suite: real walking to C + intentional heat failures x2 + shade recovery; not full A-H clear"
        else:
            self.do_A(); self.do_B(); self.do_C(0)
            self.do_rift_to_D()
            self.do_lake_to_E()
            self.do_F_to_G()
            self.do_H_and_ending()
            self.summary["scopeNote"] = "full real-walkthrough A-B-C-D-E-F-G-H to long-night ending; branch=%s" % self.branch
        self.summary["usedKeys"] = sorted(self.used_keys)
        self.summary["forbiddenKeysUsed"] = sorted(set(self.summary["forbiddenKeysUsed"]))
        if self.summary["forbiddenKeysUsed"]:
            raise RuntimeError("forbidden keys were used: " + str(self.summary["forbiddenKeysUsed"]))
        self.summary["pressActions"] = self.press_count
        self.summary["legsCompleted"] = self.leg_count
        self.summary["totalWalkM"] = round(self.summary["totalPlannedWalkM"], 1)
        self.summary["completed"] = True


def main() -> int:
    parser = argparse.ArgumentParser(description="AdventureNext resident MCP real-route automation")
    parser.add_argument("--url", default="http://127.0.0.1:8000/mcp")
    parser.add_argument("--expected-pid", type=int, default=27876)
    parser.add_argument("--timeout", type=float, default=45.0)
    parser.add_argument("--suite", choices=["route", "retry"], default="route")
    parser.add_argument("--branch", choices=["upper", "lower", "ladder", "patrol"], default="upper")
    parser.add_argument("--dry-run", action="store_true", help="offline validate waypoints/segments/keys without MCP")
    parser.add_argument("--screenshots", action="store_true", default=False, help="capture key PIE viewport screenshots via official SceneCaptureToolset")
    parser.add_argument("--resolution", type=int, default=1280)
    parser.add_argument("--max-chunk", type=float, default=1.2)
    parser.add_argument("--leg-timeout", type=float, default=90.0)
    parser.add_argument("--wait-timeout", type=float, default=30.0)
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args()

    world, adv, adv_path = load_data()
    runner = Runner(args, world, adv, adv_path)
    try:
        if not args.dry_run:
            runner.connect()
        runner.run_suite()
        out_dir = runner.out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        summary_path = out_dir / ("dryrun_summary.json" if args.dry_run else "summary.json")
        summary_path.write_text(json.dumps(runner.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print("MODE=%s SUITE=%s BRANCH=%s OK legs=%d inputs=%d walkM=%.1f keys=%s" % (
            runner.summary["mode"], args.suite, args.branch, runner.leg_count, runner.press_count,
            runner.summary.get("totalPlannedWalkM", 0.0), ",".join(sorted(runner.used_keys))))
        print("summary: %s" % summary_path)
        return 0
    except Exception as exc:
        runner.summary["completed"] = False
        runner.summary["error"] = str(exc)
        try:
            runner.out_dir.mkdir(parents=True, exist_ok=True)
            (runner.out_dir / ("dryrun_error.json" if args.dry_run else "error.json")).write_text(
                json.dumps(runner.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        print("ROUTE AUTOMATION FAILED: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
