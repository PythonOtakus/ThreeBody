#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE acceptance probe for ThreeBody Dark Ruins Pass01 (official MCP only).

Assumes a Selected Viewport PIE is running on the expected resident editor PID
(e.g. right after review_guard_pass01.py finished and exited preview, hero at A).
Never starts/stops PIE, never closes/restarts processes, never edits assets.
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Tools" / "ResidentReview"))
from resident_mcp import (  # noqa: E402
    LOG_PATH, OUT_ROOT, ResidentMcpClient, add_common_args, ensure_dir,
    extract_png_bytes, get_pie_world, iso_now, pie_worlds_summary, text_from_result,
)

TS_CAPTURE = "SceneCaptureToolset.SceneCaptureToolset"
CONFIG_PATH = ROOT / "Content/Data/threebody-dark-ruins-pass01.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
GUARD_PREVIEW = json.loads((ROOT / "Content/Data/threebody-guard-pass01.json").read_text(encoding="utf-8"))["preview"]
EXPECTED_LIGHTS = len(GUARD_PREVIEW["lights"])

_INSPECT = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
comps = d.get_components_by_class(unreal.SceneComponent)
by_name = {c.get_name(): c for c in comps}

def vec(v):
    return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]

rocks = []
for name, c in sorted(by_name.items()):
    if name.startswith("DarkRuins_") and isinstance(c, unreal.StaticMeshComponent):
        sm = None
        try: sm = c.get_editor_property("static_mesh")
        except Exception: pass
        try: mats = [c.get_material(i).get_path_name() for i in range(c.get_num_materials())]
        except Exception: mats = []
        try: col = str(c.get_collision_enabled())
        except Exception: col = None
        try: cull = float(c.get_editor_property("ld_max_draw_distance"))
        except Exception: cull = None
        rocks.append({
            "name": name, "mesh": sm.get_path_name() if sm else None, "visible": bool(c.is_visible()),
            "collision": col, "cast_shadow": bool(c.get_editor_property("cast_shadow")),
            "cull_distance": cull, "materials": mats,
            "loc": vec(c.get_world_location()),
            "scale": vec(c.get_world_transform().scale3d),
        })
root = by_name.get("DarkRuinsPass01_Root")
root_info = {"exists": root is not None, "visible": bool(root.is_visible()) if root else None}
lights = []
for name, c in sorted(by_name.items()):
    if name.startswith("GuardLight_") and isinstance(c, unreal.PointLightComponent):
        lc = c.light_color
        lights.append({
            "name": name, "intensity": round(float(c.intensity), 2), "radius_cm": round(float(c.attenuation_radius), 1),
            "color": [round(float(lc.r), 3), round(float(lc.g), 3), round(float(lc.b), 3)],
            "loc": vec(c.get_world_location()), "cast_shadows": bool(c.get_editor_property("cast_shadows")),
            "source_radius": round(float(c.get_editor_property("source_radius")), 1),
            "volumetric": round(float(c.get_editor_property("volumetric_scattering_intensity")), 2),
        })
cam = None
try:
    cam = vec(pc.player_camera_manager.get_camera_location())
except Exception:
    pass
vt = pc.get_view_target()
json.dumps({
    "worldTime": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    "viewTarget": vt.get_name() if vt else None,
    "camera": cam,
    "heroLocation": vec(hero.get_actor_location()) if hero else None,
    "root": root_info, "rockCount": len(rocks), "rocks": rocks,
    "lightCount": len(lights), "lights": lights,
    "directorComponentCount": len(comps),
}, ensure_ascii=False)
'''

_MOVE_CAM = r'''
import unreal, math, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
cam = None
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.CameraActor):
    tags = [str(t) for t in (a.get_editor_property("tags") or [])]
    if "ThreeBodyGuardPass01Preview" in tags:
        cam = a; break
if cam is None:
    raise RuntimeError("preview camera actor not found")
tx,ty,tz, lx,ly,lz, fov = __ARGS__
dx,dy,dz = lx-tx, ly-ty, lz-tz
yaw = math.degrees(math.atan2(dy, dx))
pitch = math.degrees(math.atan2(dz, math.hypot(dx,dy)))
cam.set_actor_location_and_rotation(unreal.Vector(x=tx,y=ty,z=tz), unreal.Rotator(pitch=pitch,yaw=yaw,roll=0), False, True)
cc = cam.get_component_by_class(unreal.CameraComponent)
if cc: cc.set_field_of_view(float(fov))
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
    def __init__(self, client: ResidentMcpClient, out_dir: Path, ref: str, samples: int, interval: float) -> None:
        self.c = client
        self.out = ensure_dir(out_dir)
        self.shots_dir = ensure_dir(out_dir / "screenshots")
        self.ref = ref
        self.samples = samples
        self.interval = interval
        self.log_start = LOG_PATH.stat().st_size if LOG_PATH.exists() else 0
        self.summary: Dict[str, Any] = {
            "timestamp": iso_now(), "action": "dark_ruins_pass01_review",
            "editorPid": int(client.instance_meta.get("processId")),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieWorld": ref, "config": CONFIG, "checks": [], "screenshots": [], "phases": {},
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
        return data[self.log_start:].decode("utf-8", "replace")

    def current_pie_log(self) -> str:
        try:
            text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        marker = text.rfind("ThreeBodyDarkRuinsPass01: DR_RELEASE")
        return text[marker:] if marker >= 0 else text

    def retry(self, fn, attempts: int = 60, delay: float = 1.0) -> Any:
        last = None
        for _ in range(attempts):
            try:
                return fn()
            except Exception as exc:
                last = exc
                s = str(exc).lower()
                if any(k in s for k in ("slow task", "blocks editor tools", "timed out", "timeout")):
                    time.sleep(delay); continue
                raise
        raise last

    def exec_py(self, code: str) -> Any:
        return self.retry(lambda: self.c.execute_python(code))

    def inspect(self) -> Dict[str, Any]:
        return py_from_result(self.exec_py(_INSPECT)) or {}

    def press(self, key: str, hold: float = 0.08) -> Any:
        return self.retry(lambda: self.c.apply_input(
            [{"key": {"keyName": key}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}], duration=hold, world_ref=self.ref))

    def capture(self, filename: str) -> Dict[str, Any]:
        raw = self.retry(lambda: self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280}))
        png = extract_png_bytes(raw)
        path = self.shots_dir / filename
        path.write_bytes(png)
        info = {"file": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest(),
                "pngWidth": int.from_bytes(png[16:20], "big") if len(png) > 24 else None,
                "pngHeight": int.from_bytes(png[20:24], "big") if len(png) > 24 else None}
        self.summary["screenshots"].append(info)
        print(f"[SHOT] {path.name} ({len(png)} B)")
        return info

    def move_camera(self, loc, target, fov: float) -> Any:
        code = _MOVE_CAM.replace("__ARGS__", repr((float(loc[0]), float(loc[1]), float(loc[2]),
                                                   float(target[0]), float(target[1]), float(target[2]), float(fov))))
        return py_from_result(self.exec_py(code))

    def sample_timings(self, label: str) -> Dict[str, Any]:
        rows = []
        fields = ("frameMs", "gameThreadMs", "renderThreadMs", "gpuMs")
        for idx in range(max(1, self.samples)):
            ft = self.c.frame_timings() or {}
            row = {"sample": idx, "wall": round(time.time(), 3)}
            for f in fields:
                try: row[f] = float(ft.get(f, 0.0))
                except Exception: row[f] = None
            rows.append(row)
            if idx < self.samples - 1 and self.interval > 0:
                time.sleep(self.interval)
        stats = {f: percentiles([float(r[f]) for r in rows if r.get(f) is not None]) for f in fields}
        stats["label"] = label
        stats["samples"] = rows
        self.summary["phases"].setdefault("timings", {})[label] = stats
        print(f"[PERF] {label}: frame mean {stats['frameMs']['mean']} p50 {stats['frameMs']['p50']} p95 {stats['frameMs']['p95']} | GPU p95 {stats['gpuMs']['p95']}")
        return stats

    def portal_cm(self, depth_m: float, lat_m: float, z_cm: float) -> List[float]:
        px, pz = float(CONFIG["portal_frame"]["x_m"]), float(CONFIG["portal_frame"]["z_m"])
        nx, nz = CONFIG["portal_frame"]["normal"]
        tx, tz = CONFIG["portal_frame"]["lateral_axis"]
        return [(px + nx * depth_m + tx * lat_m) * 100.0, (pz + nz * depth_m + tz * lat_m) * 100.0, z_cm]

    def wait_until(self, predicate, timeout: float, step: float = 0.25):
        start = time.time(); last = None
        while time.time() - start < timeout:
            try:
                last = predicate()
                if last: return True, round(time.time() - start, 3), last
            except Exception as exc:
                last = {"error": str(exc)}
            time.sleep(step)
        return False, round(time.time() - start, 3), last

    def run(self) -> int:
        perf = CONFIG["performance"]
        pre = self.inspect()
        if not (pre.get("root") or {}).get("exists"):
            # Fresh PIE (no earlier guard review): perform one G preview cycle and exit so the
            # remaining checks still run against the deferred hero-at-A state.
            self.summary["phases"]["bootstrap"] = {"mode": "fresh_pie_G_cycle", "root_before": pre.get("root"),
                                                   "lights_before": pre.get("lightCount")}
            self.press("G")
            ok_boot, wait_boot, _ = self.wait_until(
                lambda: (lambda s: s["root"]["exists"] and s["lightCount"] == EXPECTED_LIGHTS)(self.inspect()), 20.0, 0.3)
            time.sleep(2.5)
            self.press("G")
            self.wait_until(lambda: (lambda s: (not s["root"]["visible"]) and all(l["intensity"] < 1.0 for l in s["lights"]))(self.inspect()), 20.0, 0.5)
            self.summary["phases"]["bootstrap"].update({"loaded_ok": ok_boot, "loaded_wait_s": wait_boot})
        elif pre.get("lightCount"):
            # Previous review just exited preview: wait for the exponential light fade tail to settle to 0.
            self.wait_until(lambda: all(l["intensity"] < 1.0 for l in self.inspect()["lights"]), 20.0, 0.5)
        st = self.inspect()
        self.summary["phases"]["before"] = st
        logs_pie = self.current_pie_log()
        lines = [ln for ln in logs_pie.splitlines() if "ThreeBodyDarkRuinsPass01" in ln]
        self.summary["phases"]["log_lines_before"] = lines[-60:]

        # --- Deferred / lazy evidence from this PIE (guard review already triggered G once; hero at A) ---
        self.check("config lazy hook logged", any("DR_BUILD" in l and "lazy_load=1" in l for l in lines))
        self.check("deferred log present (A-B no load)", any("DR_DEFERRED" in l and "assets_loaded=0" in l for l in lines))
        self.check("load trigger logged for guard preview", any("DR_LOAD_TRIGGER" in l and "reason=guard_preview" in l for l in lines))
        self.check("load done logged with 4 assets/20 rocks", any("DR_LOAD_DONE" in l and "built=20/20" in l and "assets=4" in l for l in lines), lines[-12:])
        self.check("no asset/mesh missing", not any("DR_ASSET_MISSING" in l for l in lines))

        # --- Hero far from G: rocks hidden, env/preview lights off ---
        root = st.get("root") or {}
        self.check("rocks built (root + 20 visual-only components exist)", bool(root.get("exists")) and st.get("rockCount") == 20, {"root": root, "rocks": st.get("rockCount")})
        self.check("rocks hidden when hero far from G (preview off)", root.get("visible") is False)
        self.check("all rock components hidden when inactive", all(not r["visible"] for r in st["rocks"]))
        self.check("rock meshes only from selected 4 Dark Ruins assets",
                   all(r["mesh"] and "/Game/MS/3D/" in r["mesh"] for r in st["rocks"]),
                   sorted(set((r["mesh"] or "").split(".")[0].split("/")[-1] for r in st["rocks"])))
        self.check("rock materials resolve to lightweight relay MIs (no sample master/VT)",
                   all(r["materials"] and all(("/Game/MS/3D/" in m and m.endswith("_N1") is False) for m in r["materials"]) for r in st["rocks"])
                   and not any("M_MS_CustomGeneral" in (m or "") or "Smart_Master" in (m or "") or "VirtualTexture" in (m or "") for r in st["rocks"] for m in r["materials"]),
                   sorted(set(m for r in st["rocks"] for m in r["materials"]))[:3])
        self.check("all rocks collision-free (NoCollision)", all(r["collision"] and "NO_COLLISION" in r["collision"].upper() for r in st["rocks"]),
                   sorted(set(r["collision"] for r in st["rocks"])))
        self.check("cull distance configured on all rocks", all(r["cull_distance"] == float(perf["cull_distance_cm"]) for r in st["rocks"]),
                   sorted(set(r["cull_distance"] for r in st["rocks"])))
        n_shadow = sum(1 for r in st["rocks"] if r["cast_shadow"])
        self.check("cliffs + slabs cast shadows, rubble does not (<=14 shadow casters)", 8 <= n_shadow <= 14, n_shadow)
        self.check(f"{EXPECTED_LIGHTS} configured point lights created", st.get("lightCount") == EXPECTED_LIGHTS, st.get("lightCount"))
        self.check("all lights shadowless and zero volumetric scattering",
                   all((not l["cast_shadows"]) and l["volumetric"] == 0.0 for l in st["lights"]))
        self.check("lights are off at A (hero far)", all(l["intensity"] < 1.0 for l in st["lights"]),
                   {l["name"]: l["intensity"] for l in st["lights"]})
        self.check("no ThreeBodyDarkRuinsPass01 errors in log",
                   not any(("Error" in l or "MISSING" in l) for l in lines))
        self.check("no VT/material-load warnings for Dark Ruins",
                   "VirtualTexture" not in "\n".join(lines) and "M_MS_CustomGeneral" not in "\n".join(lines))

        # --- Enter G preview: rocks visible + lights on ---
        self.press("G")
        ok, wait_s, last = self.wait_until(lambda: self.inspect()["root"]["visible"], 15.0, 0.3)
        time.sleep(2.5)  # let lights ramp to target
        st2 = self.inspect()
        self.summary["phases"]["preview_on"] = st2
        self.check("G preview makes rocks visible", st2["root"]["visible"] is True and all(r["visible"] for r in st2["rocks"]),
                   {"wait_s": wait_s, "visible": sum(1 for r in st2["rocks"] if r["visible"])})
        l2 = {l["name"]: l for l in st2["lights"]}
        self.summary["phases"]["lights_on"] = {k: v["intensity"] for k, v in l2.items()}
        self.check("preview beauty lights active (R key/fill/rim + L fill)",
                   all(l2.get(k, {}).get("intensity", 0) > 300 for k in ("GuardLight_PreviewKeyR", "GuardLight_PreviewFillR", "GuardLight_PreviewRimR", "GuardLight_PreviewFillL")),
                   {k: l2.get(k, {}).get("intensity") for k in ("GuardLight_PreviewKeyR", "GuardLight_PreviewFillR", "GuardLight_PreviewRimR", "GuardLight_PreviewFillL")})
        self.check("portal env lights active (warm/cool + flank wall wash)",
                   all(l2.get(k, {}).get("intensity", 0) > 1000 for k in ("GuardLight_EnvGateWarm", "GuardLight_EnvGateCool", "GuardLight_EnvWallWashR", "GuardLight_EnvWallWashL")),
                   {k: l2.get(k, {}).get("intensity") for k in ("GuardLight_EnvGateWarm", "GuardLight_EnvGateCool", "GuardLight_EnvWallWashR", "GuardLight_EnvWallWashL")})
        self.press("H")  # hide HUD for clean rock screenshots (restored before exit)
        time.sleep(0.5)
        logs = self.current_pie_log()
        self.check("preview light rig active log + per-light PREVIEW_FILL logs",
                   "PREVIEW_LIGHT_RIG active=1" in logs and logs.count("PREVIEW_FILL") >= EXPECTED_LIGHTS)

        # --- Screenshots + timings ---
        pv = GUARD_PREVIEW
        self.move_camera(pv["camera_location_cm"], pv["camera_target_cm"], float(pv["fov_deg"]))
        time.sleep(0.8)
        self.capture("01_rocks_overview_preview.png")
        self.sample_timings("preview_with_rocks_and_lights")
        top = float(CONFIG["portal_frame"]["platform_top_y_m"]) * 100.0
        self.move_camera(self.portal_cm(5.4, -5.6, top + 1.65), self.portal_cm(-1.6, -8.8, top + 2.7), 56.0)
        time.sleep(0.7)
        self.capture("02_rocks_R_flank_closeup.png")
        self.move_camera(self.portal_cm(6.20, 5.00, top + 1.42), self.portal_cm(0.80, 8.20, top + 1.05), 52.0)
        time.sleep(0.7)
        self.capture("03_rocks_L_flank_closeup.png")
        self.move_camera(self.portal_cm(5.60, -5.10, top + 0.98), self.portal_cm(2.60, -6.95, top + 0.42), 50.0)
        time.sleep(0.7)
        self.capture("04_rocks_rubble_closeup.png")

        # --- Exit preview: env/preview lights off, rocks hidden again at A ---
        self.move_camera(pv["camera_location_cm"], pv["camera_target_cm"], float(pv["fov_deg"]))
        time.sleep(0.3)
        self.press("G")
        ok_off, wait_off, _ = self.wait_until(
            lambda: (lambda s: (not s["root"]["visible"]) and all(l["intensity"] < 1.0 for l in s["lights"]))(self.inspect()),
            20.0, 0.5)
        self.summary["phases"]["lights_off_wait_s"] = wait_off
        st3 = self.inspect()
        self.summary["phases"]["after_exit"] = st3
        self.check("rocks return hidden after exit (hero far at A)", st3["root"]["visible"] is False and all(not r["visible"] for r in st3["rocks"]))
        self.check("all lights fade to off after exit at A", all(l["intensity"] < 5.0 for l in st3["lights"]),
                   {l["name"]: l["intensity"] for l in st3["lights"]})
        self.press("H")  # restore HUD
        time.sleep(0.4)
        self.check("preview light rig logged off", "PREVIEW_LIGHT_RIG active=0" in self.log_text())
        self.check("hero location unchanged", st["heroLocation"] == st3["heroLocation"], {"before": st["heroLocation"], "after": st3["heroLocation"]})

        failed = [c for c in self.summary["checks"] if not c["pass"]]
        self.summary["passed"] = len(self.summary["checks"]) - len(failed)
        self.summary["failed"] = len(failed)
        self.summary["result"] = "PASS" if not failed else "FAIL"
        self.summary["completedAt"] = iso_now()
        out_path = self.out / "summary.json"
        out_path.write_text(json.dumps(self.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.out / "frame_timings.json").write_text(json.dumps(self.summary["phases"].get("timings", {}), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {self.summary['result']} passed={self.summary['passed']} failed={self.summary['failed']}")
        print(f"summary: {out_path}")
        return 0 if not failed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Dark Ruins Pass01 in-PIE acceptance probe (official MCP only)")
    add_common_args(ap)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--samples", type=int, default=30)
    ap.add_argument("--interval", type=float, default=0.05)
    args = ap.parse_args()
    try:
        client = ResidentMcpClient(args.url, args.expected_pid, max(float(args.timeout), 90.0)).connect()
        if not client.is_pie_running():
            print("REFUSED: no active PIE (run start_pie.py first)", file=sys.stderr)
            return 2
        pie = get_pie_world(client)
        if not pie:
            print("REFUSED: no PIE world", file=sys.stderr)
            return 2
        ref = (pie.get("world") or {}).get("refPath")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = Path(args.out_dir) if args.out_dir else (OUT_ROOT / ("dark_ruins_pass01_" + stamp))
        return Probe(client, out_dir, ref, args.samples, args.interval).run()
    except Exception as exc:
        print(f"DARK RUINS REVIEW FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
