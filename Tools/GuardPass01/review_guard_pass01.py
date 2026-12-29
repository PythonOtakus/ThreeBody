#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-PIE acceptance probe for ThreeBody Guard Pass01 (official editor MCP only).

Assumes a fresh normal Selected Viewport PIE started by start_pie.py on the
expected resident editor PID. Never starts/stops PIE, never closes/restarts/kills
processes, never opens a window, never edits Source/Config/Assets.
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
TS_PY = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
CONFIG_PATH = ROOT / "Content/Data/threebody-guard-pass01.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
WORLD = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
GUARD_IDS = [g["id"] for g in CONFIG["guards"]]

_INSPECT = r'''
import unreal, json, math, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
pc = unreal.GameplayStatics.get_player_controller(w, 0)
hero = unreal.GameplayStatics.get_player_character(w, 0)
directors = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)
if not directors:
    raise RuntimeError("no ThreeBodyWorldDirector in PIE")
d = directors[0]
comps = d.get_components_by_class(unreal.SceneComponent)
by_name = {c.get_name(): c for c in comps}

def vec(v):
    return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]

def prop(obj, name, default=None):
    try:
        return obj.get_editor_property(name)
    except Exception:
        return default

def path_of(obj):
    try:
        return obj.get_path_name() if obj is not None else None
    except Exception:
        return None

def bone_world(comp, name):
    for meth, args in (("get_socket_transform", (name, unreal.RelativeTransformSpace.RTS_WORLD)),
                       ("get_socket_location", (name, unreal.RelativeTransformSpace.RTS_WORLD))):
        fn = getattr(comp, meth, None)
        if fn is None:
            continue
        try:
            v = fn(*args)
            if hasattr(v, "translation"):
                v = v.translation
            if hasattr(v, "x"):
                return [round(float(v.x), 2), round(float(v.y), 2), round(float(v.z), 2)]
        except Exception:
            continue
    return None

def comp_info(comp, prefix):
    if comp is None:
        return None
    out = {
        "name": comp.get_name(),
        "class": comp.get_class().get_name(),
        "visible": bool(comp.is_visible()) if hasattr(comp, "is_visible") else None,
        "tick_enabled": bool(comp.is_component_tick_enabled()) if hasattr(comp, "is_component_tick_enabled") else None,
        "parent": comp.get_attach_parent().get_name() if comp.get_attach_parent() else None,
        "world_loc": vec(comp.get_world_location()),
    }
    try:
        wr = comp.get_world_rotation().rotator()
        out["world_rot"] = vec(wr)
    except Exception:
        out["world_rot"] = None
    if isinstance(comp, unreal.SkeletalMeshComponent):
        mesh = prop(comp, "skeletal_mesh_asset")
        out.update({
            "mesh": path_of(mesh),
            "anim_class": path_of(prop(comp, "anim_class")),
            "anim_instance": path_of(comp.get_anim_instance()) if hasattr(comp, "get_anim_instance") and comp.get_anim_instance() else None,
            "forced_lod": prop(comp, "forced_lod_model"),
            "num_lods": comp.get_num_lods() if hasattr(comp, "get_num_lods") else None,
            "predicted_lod": prop(comp, "predicted_lod_level"),
            "leader_pose": path_of(prop(comp, "leader_pose_component")),
            "allow_cloth_actors": prop(comp, "allow_cloth_actors"),
            "disable_cloth_simulation": prop(comp, "disable_cloth_simulation"),
            "visibility_based_anim_tick_option": str(prop(comp, "visibility_based_anim_tick_option")),
            "cast_shadow": prop(comp, "cast_shadow"),
            "num_materials": comp.get_num_materials(),
            "materials": [path_of(comp.get_material(i)) for i in range(comp.get_num_materials())],
        })
        pos = getattr(comp, "get_position", None)
        if pos is not None:
            try:
                out["anim_position"] = round(float(pos()), 4)
            except Exception as exc:
                out["anim_position_err"] = str(exc)
        try:
            out["morph_weights"] = {n: round(float(comp.get_morph_target(n)), 4) for n in __MORPH_CHECK__}
        except Exception as exc:
            out["morph_weights_err"] = str(exc)
        if prefix == "Body":
            out["bones"] = {b: bone_world(comp, b) for b in ("root", "pelvis", "spine_03", "head", "neck_01", "hand_l", "hand_r", "foot_l", "foot_r", "weapon_1")}
        if prefix == "Head":
            out["bones"] = {b: bone_world(comp, b) for b in ("head", "neck_01")}
    if "Groom" in comp.get_class().get_name():
        out.update({
            "groom_asset": path_of(prop(comp, "groom_asset")),
            "binding_asset": path_of(prop(comp, "binding_asset")),
        })
    return out

guards = {}
for gid in __GUARD_IDS__:
    entry = {"components": {}}
    for suffix, key in (("Root", "Root"), ("Source", "Source"), ("Body", "Body"), ("Head", "Head"),
                        ("Groom0", "Groom0"), ("Groom1", "Groom1")):
        c = by_name.get(gid + "_" + suffix)
        entry["components"][key] = comp_info(c, suffix.replace("Groom0", "Groom").replace("Groom1", "Groom"))
    root = by_name.get(gid + "_Root")
    if root is not None:
        entry["root_visible"] = bool(root.is_visible())
    body = by_name.get(gid + "_Body")
    if body is not None:
        t0 = {b: bone_world(body, b) for b in ("head", "hand_l", "hand_r", "foot_l", "foot_r")}
        entry["pose_t0"] = t0
        if t0.get("hand_l") and t0.get("hand_r") and t0.get("head"):
            hl, hr, hd = t0["hand_l"], t0["hand_r"], t0["head"]
            entry["arm_check"] = {
                "hands_dist_cm": round(math.dist(hl, hr), 2),
                "hand_avg_z_minus_head_z_cm": round(((hl[2] + hr[2]) * 0.5) - hd[2], 2),
                "head_height_above_feet_cm": None,
            }
            fl = t0.get("foot_l")
            if fl:
                entry["arm_check"]["head_height_above_feet_cm"] = round(hd[2] - fl[2], 2)
    guards[gid] = entry

# preview camera / view target
preview_cams = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.CameraActor):
    tags = prop(a, "tags") or []
    tag_s = [str(t) for t in tags]
    if "ThreeBodyGuardPass01Preview" in tag_s:
        cam = a.get_component_by_class(unreal.CameraComponent)
        preview_cams.append({
            "actor": a.get_name(),
            "location": vec(a.get_actor_location()),
            "fov": float(prop(cam, "field_of_view")) if cam else None,
            "constrain_aspect": bool(prop(cam, "constrain_aspect_ratio")) if cam else None,
        })
vt = pc.get_view_target() if hasattr(pc, "get_view_target") else None
vt_name = vt.get_name() if vt else None
hero_loc = hero.get_actor_location() if hero else None
hero_rot = hero.get_actor_rotation() if hero else None
ctrl = pc.get_control_rotation() if pc else None
info = {
    "worldTimeSeconds": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
    "heroLocation": vec(hero_loc) if hero_loc else None,
    "heroYaw": round(float(hero_rot.yaw), 3) if hero_rot else None,
    "controlYaw": round(float(ctrl.yaw), 3) if ctrl else None,
    "viewTarget": vt_name,
    "previewCameraActive": bool(vt and vt_name in [c["actor"] for c in preview_cams]),
    "previewCameras": preview_cams,
    "directorComponentCount": len(comps),
    "guardRoots": {gid: (gid + "_Root") in by_name for gid in __GUARD_IDS__},
    "guardBodies": {gid: (gid + "_Body") in by_name for gid in __GUARD_IDS__},
    "guardGrooms": {gid: ((gid + "_Groom0") in by_name, (gid + "_Groom1") in by_name) for gid in __GUARD_IDS__},
    "guards": guards,
    "boPresent": any("BP_Bo_UE_Optimized_Low" in a.get_class().get_name() or "BP_Bo_UE_Optimized_Low" in a.get_name()
                     for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor)),
    "worldActorCount": len(unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor)),
}
json.dumps(info, ensure_ascii=False)
'''

_MOVE_CAM = r'''
import unreal, json, math
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
pc = unreal.GameplayStatics.get_player_controller(w, 0)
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
json.dumps({"ok": True, "loc": [tx,ty,tz], "yaw": yaw, "pitch": pitch, "fov": fov})
'''

_BONE_POS = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
comps = {c.get_name(): c for c in d.get_components_by_class(unreal.SceneComponent)}
out = {}
for gid in __GUARD_IDS__:
    b = comps.get(gid + "_Body")
    if not b: continue
    def bw(name):
        for fn_name in ("get_socket_transform",):
            try:
                v = getattr(b, fn_name)(name, unreal.RelativeTransformSpace.RTS_WORLD)
                if hasattr(v, "translation"): v = v.translation
                return [float(v.x), float(v.y), float(v.z)]
            except Exception:
                pass
        return None
    out[gid] = {n: bw(n) for n in ("root", "head", "hand_l", "hand_r", "foot_l", "foot_r")}
json.dumps(out)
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
    return {
        "n": len(s), "mean": round(sum(s) / len(s), 4), "min": round(s[0], 4), "max": round(s[-1], 4),
        "p50": round(pct(0.50), 4), "p95": round(pct(0.95), 4),
    }


_POSE_SAMPLE = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
d = unreal.GameplayStatics.get_all_actors_of_class(w, unreal.ThreeBodyWorldDirector)[0]
comps = {c.get_name(): c for c in d.get_components_by_class(unreal.SceneComponent)}
def bw(comp, name):
    for fn_name in ("get_socket_transform",):
        try:
            v = getattr(comp, fn_name)(name, unreal.RelativeTransformSpace.RTS_WORLD)
            if hasattr(v, "translation"): v = v.translation
            return [float(v.x), float(v.y), float(v.z)]
        except Exception:
            pass
    return None
out = {}
for gid in __GUARD_IDS__:
    src = comps.get(gid + "_Source"); body = comps.get(gid + "_Body")
    if body is None:
        continue
    sp = None
    if src is not None:
        try: sp = float(src.get_position())
        except Exception: pass
    out[gid] = {
        "source_pos": sp,
        "bones": {n: bw(body, n) for n in ("head", "hand_l", "hand_r", "foot_l", "foot_r")},
    }
json.dumps(out)
'''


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
            "timestamp": iso_now(),
            "action": "guard_pass01_review",
            "editorPid": int(client.instance_meta.get("processId")),
            "engineVersion": client.instance_meta.get("engineVersion"),
            "projectDirectory": client.instance_meta.get("projectDirectory"),
            "pieWorld": ref,
            "configPath": str(CONFIG_PATH),
            "config": CONFIG,
            "checks": [],
            "screenshots": [],
            "phases": {},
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
        start = self.log_start if 0 <= self.log_start <= len(data) else 0
        return data[start:].decode("utf-8", "replace")

    def current_pie_log_text(self) -> str:
        """Whole log from the most recent guard runtime RELEASE (previous PIE) onward."""
        try:
            text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        marker = text.rfind("ThreeBodyGuardPass01: RELEASE")
        return text[marker:] if marker >= 0 else text

    def retry(self, fn, attempts: int = 90, delay: float = 1.0) -> Any:
        last = None
        for _ in range(attempts):
            try:
                return fn()
            except Exception as exc:
                last = exc
                s = str(exc).lower()
                if "slow task" in s or "blocks editor tools" in s or "timed out" in s or "timeout" in s:
                    time.sleep(delay)
                    continue
                raise
        raise last

    def exec_py(self, code: str) -> Any:
        return self.retry(lambda: self.c.execute_python(code))

    def pose_sample(self) -> Dict[str, Any]:
        return py_from_result(self.exec_py(_POSE_SAMPLE.replace("__GUARD_IDS__", json.dumps(GUARD_IDS)))) or {}

    def inspect(self) -> Dict[str, Any]:
        code = (_INSPECT
                .replace("__GUARD_IDS__", json.dumps(GUARD_IDS))
                .replace("__MORPH_CHECK__", json.dumps(["EyeBlinkLeft", "EyeBlinkRight", "BrowDownLeft", "BrowDownRight", "EyeSquintLeft", "EyeSquintRight", "MouthPressLeft", "MouthPressRight"])))
        return py_from_result(self.exec_py(code))

    def press(self, key: str, hold: float = 0.08) -> Any:
        return self.retry(lambda: self.c.apply_input(
            [{"key": {"keyName": key}, "value": {"x": 1.0, "y": 0.0, "z": 0.0}}],
            duration=hold, world_ref=self.ref))

    def capture(self, filename: str) -> Dict[str, Any]:
        raw = self.retry(lambda: self.c.call_toolset_raw(TS_CAPTURE, "CaptureGameViewport", {
            "world": {"refPath": self.ref}, "maxResolution": 1280,
        }))
        png = extract_png_bytes(raw)
        path = self.shots_dir / filename
        path.write_bytes(png)
        info = {
            "file": str(path), "bytes": len(png), "sha256": hashlib.sha256(png).hexdigest(),
            "pngWidth": int.from_bytes(png[16:20], "big") if len(png) > 24 else None,
            "pngHeight": int.from_bytes(png[20:24], "big") if len(png) > 24 else None,
        }
        self.summary["screenshots"].append(info)
        print(f"[SHOT] {path.name} ({len(png)} B)")
        return info

    def sample_timings(self, label: str) -> Dict[str, Any]:
        rows = []
        fields = ("frameMs", "gameThreadMs", "renderThreadMs", "rhiThreadMs", "gpuMs")
        for idx in range(max(1, self.samples)):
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
        stats = {}
        for field in fields:
            stats[field] = percentiles([float(r[field]) for r in rows if r.get(field) is not None])
        stats["label"] = label
        stats["samples"] = rows
        self.summary["phases"].setdefault("timings", {})[label] = stats
        print(f"[PERF] {label}: frame mean {stats['frameMs']['mean']} ms p50 {stats['frameMs']['p50']} p95 {stats['frameMs']['p95']} | GPU p95 {stats['gpuMs']['p95']}")
        return stats

    def move_camera(self, loc, target, fov: float) -> Any:
        code = _MOVE_CAM.replace("__ARGS__", repr((float(loc[0]), float(loc[1]), float(loc[2]),
                                                   float(target[0]), float(target[1]), float(target[2]), float(fov))))
        return py_from_result(self.exec_py(code))

    def wait_until(self, predicate, timeout: float, step: float = 0.25) -> tuple[bool, float, Any]:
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

    def run(self) -> int:
        perf = CONFIG["performance"]
        # ---------------- Phase 0: default A state, guards deferred ----------------
        state0 = self.inspect()
        self.summary["phases"]["initial"] = state0
        self.check("editor PID expected", int(self.c.instance_meta.get("processId")) == int(self.c.expected_pid))
        self.check("A default state: guard placeholder roots exist", all(state0["guardRoots"].values()), state0["guardRoots"])
        self.check("A default state: guard assets deferred (no Body/Groom loaded)", not any(state0["guardBodies"].values()) and not any(any(v) for v in state0["guardGrooms"].values()))
        self.check("Bo still present", bool(state0.get("boPresent")))
        self.capture("00_A_default_deferred.png")

        # ---------------- Phase 1: G preview trigger + on-demand load ----------------
        t_trigger = time.time()
        self.press("G")
        ok, wait_s, last = self.wait_until(lambda: (
            (lambda s: bool(s["previewCameraActive"]) and all(s["guardBodies"].values()) and all(all(v) for v in s["guardGrooms"].values()))(self.inspect())
        ), timeout=45.0, step=0.4)
        load_wall = round(time.time() - t_trigger, 3)
        print(f"[INFO] G preview ready={ok} wait={load_wall}s")
        time.sleep(3.8)  # let toast fade and assets/shaders settle
        # Hide HUD for clean guard screenshots (restore later).
        self.press("H")
        time.sleep(0.6)
        idle = self.inspect()
        # Two host-side samples prove hidden source animation advances and guard skeleton pose genuinely moves.
        ps0 = self.pose_sample()
        time.sleep(0.55)
        ps1 = self.pose_sample()
        for gid in GUARD_IDS:
            a, b = ps0.get(gid) or {}, ps1.get(gid) or {}
            if gid in idle["guards"]:
                ab, bb = a.get("bones") or {}, b.get("bones") or {}
                deltas = []
                for bn in ("head", "hand_l", "hand_r"):
                    if ab.get(bn) and bb.get(bn):
                        deltas.append(math.dist(ab[bn], bb[bn]))
                idle["guards"][gid]["pose_delta_cm"] = round(max(deltas), 4) if deltas else None
                if a.get("source_pos") is not None and b.get("source_pos") is not None:
                    idle["guards"][gid]["source_anim_advance"] = round(abs(b["source_pos"] - a["source_pos"]), 4)
                    idle["guards"][gid]["source_pos_samples"] = [a["source_pos"], b["source_pos"]]
        self.summary["phases"]["preview_idle"] = idle
        self.check("G trigger entered preview camera", bool(idle["previewCameraActive"]), idle["viewTarget"])
        self.check("on-demand load built both guards", all(idle["guardBodies"].values()), {"wallSeconds": load_wall, "waitSeconds": wait_s})
        self.check("two bound Grooms per guard built", all(all(v) for v in idle["guardGrooms"].values()), idle["guardGrooms"])

        for gid in GUARD_IDS:
            g = idle["guards"][gid]
            c = g["components"]
            src, body, head = c.get("Source"), c.get("Body"), c.get("Head")
            grooms = [c.get("Groom0"), c.get("Groom1")]
            self.check(f"{gid} Root visible in preview", bool(g.get("root_visible")))
            self.check(f"{gid} source mesh loaded", bool(src and src.get("mesh") and "SKM_" in src["mesh"]), src.get("mesh") if src else None)
            self.check(f"{gid} source hidden", bool(src and not src.get("visible")))
            self.check(f"{gid} body SK_Guard loaded", bool(body and body.get("mesh") and "SK_Guard." in body["mesh"]), body.get("mesh") if body else None)
            self.check(f"{gid} body ABP_Guard active", bool(body and body.get("anim_instance") and "ABP_Guard" in body["anim_instance"]), body.get("anim_instance") if body else None)
            self.check(f"{gid} body cloth simulation disabled", bool(body and body.get("disable_cloth_simulation") is True and body.get("allow_cloth_actors") is False),
                       {"disable": body.get("disable_cloth_simulation"), "allow": body.get("allow_cloth_actors")} if body else None)
            self.check(f"{gid} body forced LOD matches requested clamped to actual LOD count",
                       bool(body and body.get("forced_lod") is not None and int(body.get("forced_lod")) == min(int(perf["body_forced_lod"]), int(body.get("num_lods") or 1))),
                       {"forced": body.get("forced_lod"), "lods": body.get("num_lods")} if body else None)
            self.check(f"{gid} head SK_Guard_Head leader-posed to body", bool(head and head.get("mesh") and "SK_Guard_Head." in head["mesh"] and head.get("leader_pose") and head["leader_pose"].endswith("_Body")),
                       {"mesh": head.get("mesh"), "leader": head.get("leader_pose")} if head else None)
            self.check(f"{gid} head texture/material slots kept", bool(head and (head.get("num_materials") or 0) >= 6), head.get("materials") if head else None)
            self.check(f"{gid} two Grooms visible with assets+bindings bound to head",
                       all(gr and gr.get("visible") and gr.get("groom_asset") and gr.get("binding_asset") and gr.get("parent") == gid + "_Head" for gr in grooms),
                       [{"asset": gr.get("groom_asset"), "binding": gr.get("binding_asset"), "parent": gr.get("parent"), "vis": gr.get("visible")} for gr in grooms if gr])
            ac = g.get("arm_check") or {}
            self.check(f"{gid} not T-pose (arms lowered, natural width/hand-to-head spread)",
                       bool(ac.get("hand_avg_z_minus_head_z_cm", 0) < -25.0 and ac.get("hands_dist_cm", 999) < 110.0 and ac.get("head_height_above_feet_cm", 0) > 135.0), ac)
            self.check(f"{gid} source animation position advancing", bool((g.get("source_anim_advance") or 0) > 0.01), {"advance": g.get("source_anim_advance"), "samples": g.get("source_pos_samples")})
            self.check(f"{gid} skeleton pose animating (pose_delta_cm > 0.01)", bool((g.get("pose_delta_cm") or 0) > 0.01), g.get("pose_delta_cm"))

        logs = self.log_text()
        self.summary["phases"]["logs_after_load"] = [ln for ln in logs.splitlines() if "ThreeBodyGuardPass01" in ln][-60:]
        self.check("LOAD_SHARED elapsed logged and loaded=1", "LOAD_SHARED" in logs and "loaded=1" in logs)
        self.check("no LOAD_FAILED/LOAD_INCOMPLETE", "LOAD_FAILED" not in logs and "LOAD_INCOMPLETE" not in logs)
        self.check("guard components created by ThreeBodyGuardPass01 logs", "GUARD_BUILT" in logs and ": ACTIVE " in logs)
        self.check("expression morph setup resolved=8/8", "EXPR_SETUP" in logs and "resolved=8/8" in logs)
        self.check("expression state logged", "EXPR_STATE" in logs)
        self.check("Groom override applied without HairStrands simulation override warning",
                   not any("[Groom]" in ln and "GuardGate" in ln for ln in logs.splitlines()))
        self.check("multi-light preview + portal env rig active without shadows",
                   "PREVIEW_FILL" in logs and "shadows=0" in logs and "PREVIEW_LIGHT_RIG active=1" in logs)

        # ---------------- Phase 2: overview + close-ups + timings ----------------
        self.capture("01_overview_idle_clean.png")
        self.sample_timings("preview_idle")

        # Compute robust camera poses from real skeleton/root at runtime.
        pose = self.inspect()
        root_locs = {gid: pose["guards"][gid]["components"]["Root"]["world_loc"] for gid in GUARD_IDS}
        head_locs = {gid: pose["guards"][gid]["components"]["Body"]["bones"].get("head") or [
            root_locs[gid][0], root_locs[gid][1], root_locs[gid][2] + 165.0] for gid in GUARD_IDS}
        yaw_by_id = {g["id"]: float(g["yaw_deg"]) for g in CONFIG["guards"]}

        def basis(yaw_deg: float):
            yr = math.radians(yaw_deg)
            return (math.cos(yr), math.sin(yr)), (-math.sin(yr), math.cos(yr))

        def offset(base, fwd, right, f: float, r: float, u: float):
            return [base[0] + fwd[0] * f + right[0] * r,
                    base[1] + fwd[1] * f + right[1] * r,
                    base[2] + u]

        target_id = "GuardGateL" if "GuardGateL" in root_locs else GUARD_IDS[0]
        rloc = root_locs[target_id]
        fwd, right = basis(yaw_by_id[target_id])
        head_bone = head_locs[target_id]
        self.summary["phases"]["camera_reference"] = {"target": target_id, "root": rloc, "head_bone": head_bone, "yaw": yaw_by_id[target_id], "all_roots": root_locs, "all_heads": head_locs}

        # Composition: 3/4 portrait from the portal-centre side of each guard so the background opens
        # onto sunlit desert/sky and the lit Dark Ruins rock flank instead of the unlit pyramid slab.
        guard_lat = {g["id"]: (4.3 if g["id"] == "GuardGateL" else -4.3) for g in CONFIG["guards"]}
        side_l = 1.0 if guard_lat[target_id] < 0 else -1.0  # +right moves toward portal centre for lat<0
        face_target = offset(head_bone, fwd, right, 6.0, 0.0, 3.0)
        cam_face = offset(head_bone, fwd, right, 140.0, 95.0 * side_l, 8.0)
        self.summary["phases"]["camera_reference"]["l_face_cam"] = cam_face
        self.move_camera(cam_face, face_target, 34.0)
        time.sleep(0.6)
        self.capture("02_closeup_idle_face_L.png")
        cam_side = offset(head_bone, fwd, right, 20.0, 100.0, 10.0)
        side_target = offset(head_bone, fwd, right, 2.0, 0.0, 4.0)
        self.move_camera(cam_side, side_target, 34.0)
        time.sleep(0.6)
        self.capture("03_closeup_idle_hair_side_L.png")

        # Portal frame helpers for clean body framing outside the banner-pole line.
        pyr = WORLD["pyramid"]
        px, pz = float(pyr["portal"]["x"]), float(pyr["portal"]["z"])
        nx, nz = float(pyr["portal"]["normalX"]), float(pyr["portal"]["normalZ"])
        tx, tz = -nz, nx
        def portal_cm(depth_m: float, lat_m: float, z_cm: float):
            return [(px + nx * depth_m + tx * lat_m) * 100.0, (pz + nz * depth_m + tz * lat_m) * 100.0, z_cm]
        platform_top_cm = float(rloc[2])
        body_target = [rloc[0] - right[0] * 55.0 * side_l, rloc[1] - right[1] * 55.0 * side_l, rloc[2] + 120.0]
        # 2.5m front-right 3/4 body framing (inside the banner-pole line), aim shifted toward the rock wall
        # so the guard sits on a third and the dark gate pillar stays out of frame.
        cam_body = offset(head_bone, fwd, right, 250.0, 95.0 * side_l, 27.0)
        self.summary["phases"]["camera_reference"]["l_body_cam"] = cam_body
        self.move_camera(cam_body, body_target, 68.0)
        time.sleep(0.6)
        self.capture("04_closeup_idle_body_full_L.png")

        # Right guard (backlit side): composition opens to sunlit desert/sky; preview rig + env lights
        # keep face, hair strands and armor readable with modeled light/shadow.
        rid = "GuardGateR" if "GuardGateR" in root_locs else GUARD_IDS[-1]
        rfwd, rright = basis(yaw_by_id[rid])
        rhead = head_locs[rid]
        rroot = root_locs[rid]
        side_r = 1.0 if guard_lat[rid] < 0 else -1.0
        face_r_target = offset(rhead, rfwd, rright, 6.0, 0.0, 3.0)
        cam_face_r = offset(rhead, rfwd, rright, 140.0, 95.0 * side_r, 8.0)
        self.summary["phases"]["camera_reference"]["r_face_cam"] = cam_face_r
        self.move_camera(cam_face_r, face_r_target, 34.0)
        time.sleep(0.6)
        self.capture("02b_closeup_idle_face_R_fill.png")
        hair_r_cam = offset(rhead, rfwd, rright, 20.0, -100.0 * side_r, 10.0)
        hair_r_target = offset(rhead, rfwd, rright, 2.0, 0.0, 4.0)
        self.move_camera(hair_r_cam, hair_r_target, 34.0)
        time.sleep(0.6)
        self.capture("03b_closeup_idle_hair_side_R_fill.png")
        cam_r_body = offset(rhead, rfwd, rright, 250.0, 95.0 * side_r, 27.0)
        r_body_target = [rroot[0] - rright[0] * 55.0 * side_r, rroot[1] - rright[1] * 55.0 * side_r, rroot[2] + 120.0]
        self.summary["phases"]["camera_reference"]["r_body_cam"] = cam_r_body
        self.move_camera(cam_r_body, r_body_target, 68.0)
        time.sleep(0.6)
        self.capture("04b_closeup_idle_body_full_R_fill.png")

        # ---------------- Phase 3: F cycles walk/jog/attack ----------------
        pv = CONFIG["preview"]
        cam_overview = pv["camera_location_cm"]
        cam_target = pv["camera_target_cm"]
        cam_fov = float(pv["fov_deg"])
        self.move_camera(cam_overview, cam_target, cam_fov)
        time.sleep(0.5)
        action_logs = {}
        for action_idx, action_key in enumerate(["walk", "jog", "attack"], start=1):
            self.press("F")
            time.sleep(0.75 if action_key != "attack" else 0.38)
            info = self.inspect()
            poses = py_from_result(self.exec_py(_BONE_POS.replace("__GUARD_IDS__", json.dumps(GUARD_IDS)))) or {}
            self.summary["phases"].setdefault("actions", {})[action_key] = {
                "inspect": {gid: {
                    "anim_position": info["guards"][gid]["components"]["Body"].get("anim_position") if info["guards"][gid]["components"].get("Body") else None,
                    "pose_delta_cm": info["guards"][gid].get("pose_delta_cm"),
                    "arm_check": info["guards"][gid].get("arm_check"),
                } for gid in GUARD_IDS},
                "bone_positions": poses,
            }
            self.capture(f"05_action_{action_key}_overview.png")
            if action_key == "attack":
                self.move_camera(cam_face, face_target, 34.0)
                time.sleep(0.26)
                self.capture("06_action_attack_face_L.png")
                self.move_camera(cam_body, body_target, 48.0)
                time.sleep(0.30)
                self.capture("07_action_attack_body_L.png")
                self.move_camera(cam_overview, cam_target, cam_fov)
                time.sleep(0.2)
        self.press("F")  # attack -> idle
        time.sleep(1.0)
        idle2 = self.inspect()
        self.summary["phases"]["preview_idle_after_actions"] = {
            "actions": {gid: {"anim_pos": idle2["guards"][gid]["components"]["Body"].get("anim_position"),
                              "morph_weights": idle2["guards"][gid]["components"]["Head"].get("morph_weights")}
                        for gid in GUARD_IDS}
        }
        logs = self.log_text()
        self.check("all 4 animations selected in preview (ANIM_LOAD + ANIM lines)",
                   all(f"ANIM_LOAD key={k}" in logs for k in ("idle", "walk", "jog", "attack")) and "PREVIEW_ACTION" in logs)
        self.check("attack expression state logged", "action=attack" in logs and "EXPR_STATE" in logs)
        self.check("blink morph evidence logged", "EXPR_BLINK" in logs)
        self.check("groom simulation warning absent after override", not any("[Groom]" in ln and "GuardGate" in ln for ln in logs.splitlines()))
        # Compare bone positions across actions to prove real retarget motion (not frozen/T-pose).
        action_phase = self.summary["phases"].get("actions", {})
        if "attack" in action_phase and "walk" in action_phase:
            diffs = []
            for gid in GUARD_IDS:
                a = action_phase["attack"]["bone_positions"].get(gid) or {}
                w = action_phase["walk"]["bone_positions"].get(gid) or {}
                if a.get("hand_l") and w.get("hand_l"):
                    diffs.append(round(math.dist(a["hand_l"], w["hand_l"]), 2))
            self.check("retargeted pose differs across walk vs attack", bool(diffs and max(diffs) > 8.0), diffs)

        self.capture("08_overview_idle_after_actions.png")
        self.sample_timings("preview_idle_after_all_anim_loaded")

        # ---------------- Phase 4: exit preview, restore HUD/camera, verify state ----------------
        self.move_camera(cam_overview, cam_target, cam_fov)
        time.sleep(0.3)
        self.press("H")  # restore HUD
        time.sleep(0.4)
        self.press("G")
        time.sleep(1.1)
        after = self.inspect()
        self.summary["phases"]["after_exit"] = after
        self.check("G toggles preview off and restores hero view target", not bool(after["previewCameraActive"]), after["viewTarget"])
        self.check("hero location unchanged by preview mode", state0["heroLocation"] == after["heroLocation"], {"before": state0["heroLocation"], "after": after["heroLocation"]})
        self.check("guards deactivate when hero is far from gate after preview",
                   all(after["guards"][gid].get("root_visible") is False and
                       bool(((after["guards"][gid]["components"].get("Body") or {}).get("tick_enabled")) is False)
                       for gid in GUARD_IDS),
                   {gid: {"root": after["guards"][gid].get("root_visible"),
                          "body_tick": (after["guards"][gid]["components"].get("Body") or {}).get("tick_enabled")} for gid in GUARD_IDS})
        self.capture("09_exit_return_hero_view.png")

        logs = self.log_text()
        current_logs = self.current_pie_log_text()
        self.summary["phases"]["guard_log_lines"] = [ln for ln in current_logs.splitlines() if "ThreeBodyGuardPass01" in ln]
        self.summary["phases"]["story_log_lines"] = [ln for ln in current_logs.splitlines() if any(k in ln for k in ("FireBridge", "ThreeBodyFollower: ACCEPT", "朝歌之路已启动", "LogThreeBody"))][-80:]
        self.check("C# FireBridge takeover preserved", "UnrealSharp C# 营火规则已接管" in current_logs and "C++ 营火规则回退生效" not in current_logs)
        self.check("Bo real MetaHuman still accepted", "ThreeBodyFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low" in current_logs)
        self.check("main story start log present", "朝歌之路已启动" in current_logs)
        self.check("preview light rig logged off after exit", "PREVIEW_LIGHT_RIG active=0" in current_logs)
        self.check("no ThreeBodyGuardPass01 errors/failures in log", not any(("Error" in ln or "FAILED" in ln or "LOAD_INCOMPLETE" in ln) for ln in logs.splitlines() if "ThreeBodyGuardPass01" in ln))

        # Also verify preview G can be re-entered without reloading assets (persistent runtime, quick).
        self.press("G")
        time.sleep(1.4)
        reenter = self.inspect()
        self.summary["phases"]["reenter_preview"] = reenter
        self.check("preview re-enters from cached runtime after exit", bool(reenter["previewCameraActive"]) and all(reenter["guardBodies"].values()))
        logs_re = self.log_text()
        self.check("no second LOAD_BEGIN after re-enter (assets cached)", logs_re.count("ThreeBodyGuardPass01: LOAD_BEGIN") == 1, logs_re.count("ThreeBodyGuardPass01: LOAD_BEGIN"))
        self.capture("10_preview_reenter_cached.png")
        self.press("G")
        time.sleep(0.8)

        failed = [c for c in self.summary["checks"] if not c["pass"]]
        self.summary["passed"] = len(self.summary["checks"]) - len(failed)
        self.summary["failed"] = len(failed)
        self.summary["result"] = "PASS" if not failed else "FAIL"
        self.summary["completedAt"] = iso_now()
        out_path = self.out / "summary.json"
        out_path.write_text(json.dumps(self.summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"RESULT: {self.summary['result']} passed={self.summary['passed']} failed={self.summary['failed']}")
        print(f"summary: {out_path}")
        if self.summary["phases"].get("timings"):
            (self.out / "frame_timings.json").write_text(json.dumps(self.summary["phases"]["timings"], ensure_ascii=False, indent=2), encoding="utf-8")
        return 0 if not failed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Guard Pass01 in-PIE acceptance probe (official MCP only)")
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
        out_dir = Path(args.out_dir) if args.out_dir else (OUT_ROOT / ("guard_pass01_" + stamp))
        return Probe(client, out_dir, ref, args.samples, args.interval).run()
    except Exception as exc:
        print(f"GUARD REVIEW FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
