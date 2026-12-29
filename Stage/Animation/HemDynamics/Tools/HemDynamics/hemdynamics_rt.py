#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HemDynamics runtime tuning / telemetry helper for a RESIDENT, ALREADY-RUNNING PIE session.

Hard boundaries:
  * Never starts, stops, restarts, or focuses Unreal Editor / PIE / any game process.
  * Never edits Source/Content/Assets/Config or compiles/Live Coding while running.
  * Runtime modes talk only to the already-running resident editor's official local MCP endpoint,
    with --expected-pid verification; offline modes (--self-test/--list-presets/--print-calls)
    do not import/use MCP at all.

Runtime usage (later session):
  python hemdynamics_rt.py --expected-pid <PID> --inspect
  python hemdynamics_rt.py --expected-pid <PID> --apply balanced --inspect --out Saved\\HemDynamics\\rt_balanced.json
  python hemdynamics_rt.py --print-calls balanced
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from typing import Any, Dict, List, Optional, Sequence

sys.dont_write_bytecode = True

SCRIPT = pathlib.Path(__file__).resolve()
ALLOWED_METHODS = {
    "set_wind", "set_damping", "set_collision", "set_anim_drive", "set_velocity_scale",
    "set_gravity", "set_velocity_clamps", "set_num_iterations", "set_max_num_iterations",
    "set_num_substeps",
}


def find_project_root(script: pathlib.Path) -> pathlib.Path:
    for parent in [script.parent, *script.parents]:
        if (parent / "ThreeBody.uproject").exists():
            return parent
    # Stage/Animation/HemDynamics/Tools/HemDynamics/hemdynamics_rt.py -> project root is 4 levels above Tools.
    return script.parents[4]


def find_stage_root(script: pathlib.Path) -> Optional[pathlib.Path]:
    for parent in [script.parent, *script.parents]:
        if (parent / "Content" / "Data" / "threebody-hem-dynamics.json").exists() and (parent / "Source" / "ThreeBody" / "ThreeBodyHemDynamics.inl").exists():
            return parent
    return None


def resolve_config(script: pathlib.Path, explicit: str = "") -> pathlib.Path:
    if explicit:
        p = pathlib.Path(explicit).resolve()
        if not p.exists():
            raise FileNotFoundError("config not found: %s" % p)
        return p
    project = find_project_root(script)
    installed = project / "Content" / "Data" / "threebody-hem-dynamics.json"
    if installed.exists():
        return installed
    stage = find_stage_root(script)
    if stage:
        p = stage / "Content" / "Data" / "threebody-hem-dynamics.json"
        if p.exists():
            return p
    raise FileNotFoundError("threebody-hem-dynamics.json not found (project Content/Data or Stage/Animation/HemDynamics/Content/Data)")


def load_config(path: pathlib.Path) -> Dict[str, Any]:
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict) or cfg.get("pass") != "HEM_DYNAMICS":
        raise ValueError("config pass != HEM_DYNAMICS")
    return cfg


def _v2(seq: Sequence[Any]) -> Dict[str, List[float]]:
    if len(seq) == 1:
        seq = [seq[0], seq[0]]
    return {"vec2": [float(seq[0]), float(seq[1])]}


def _v3(seq: Sequence[Any]) -> Dict[str, List[float]]:
    return {"vec3": [float(seq[0]), float(seq[1]), float(seq[2])]}


def preset_to_calls(cfg: Dict[str, Any], preset_name: str) -> List[Dict[str, Any]]:
    presets = cfg.get("presets") or {}
    if preset_name not in presets:
        raise KeyError("preset not found: %s (available: %s)" % (preset_name, ", ".join(presets.keys())))
    p = presets[preset_name]
    calls: List[Dict[str, Any]] = []
    wind = p.get("wind")
    if isinstance(wind, dict):
        air_kg_m3 = float(wind.get("air_density_kg_m3", 1.225))
        calls.append({
            "target": "cloth", "method": "set_wind",
            "kwargs": {
                "drag": _v2(wind.get("drag", [0.0, 0.0])),
                "lift": _v2(wind.get("lift", [0.0, 0.0])),
                "air_density": air_kg_m3 * 1.0e-6,
                "wind_velocity": _v3(wind.get("wind_velocity_cm_s", [0.0, 0.0, 0.0])),
                "outer_drag": _v2(wind.get("outer_drag", [0.0, 0.0])),
                "outer_lift": _v2(wind.get("outer_lift", [0.0, 0.0])),
            },
        })
    damping = p.get("damping")
    if isinstance(damping, dict):
        calls.append({
            "target": "cloth", "method": "set_damping",
            "kwargs": {
                "damping_coefficient": float(damping.get("coefficient", 0.12)),
                "local_damping_coefficient": float(damping.get("local_coefficient", 0.0)),
            },
        })
    collision = p.get("collision")
    if isinstance(collision, dict):
        calls.append({
            "target": "cloth", "method": "set_collision",
            "kwargs": {
                "collision_thickness": float(collision.get("thickness", 3.0)),
                "friction_coefficient": float(collision.get("friction", 0.0)),
                "use_ccd": bool(collision.get("use_ccd", True)),
                "self_collision_thickness": float(collision.get("self_collision_thickness", 2.0)),
            },
        })
    anim = p.get("anim_drive")
    if isinstance(anim, dict):
        calls.append({
            "target": "cloth", "method": "set_anim_drive",
            "kwargs": {
                "anim_drive_stiffness": _v2(anim.get("stiffness", [0.4, 1.0])),
                "anim_drive_damping": _v2(anim.get("damping", [0.0, 1.0])),
            },
        })
    vel = p.get("velocity_scale")
    if isinstance(vel, dict):
        calls.append({
            "target": "cloth", "method": "set_velocity_scale",
            "kwargs": {
                "linear_velocity_scale": _v3(vel.get("linear", [0.75, 0.75, 0.75])),
                "angular_velocity_scale": float(vel.get("angular", 0.75)),
                "fictitious_angular_scale": float(vel.get("fictitious_angular", 1.0)),
            },
        })
    grav = p.get("gravity")
    if isinstance(grav, dict):
        calls.append({
            "target": "cloth", "method": "set_gravity",
            "kwargs": {
                "gravity_scale": float(grav.get("scale", 1.0)),
                "is_gravity_overridden": bool(grav.get("override", False)),
                "gravity_override": _v3(grav.get("override_vector_cm_s2", [0.0, 0.0, -980.665])),
            },
        })
    clamps = p.get("velocity_clamps")
    if isinstance(clamps, dict):
        calls.append({
            "target": "cloth", "method": "set_velocity_clamps",
            "kwargs": {
                "enable_linear_velocity_clamping": bool(clamps.get("enable_linear_velocity", False)),
                "max_linear_velocity": _v3(clamps.get("max_linear_velocity_cm_s", [1000.0, 1000.0, 1000.0])),
                "enable_linear_acceleration_clamping": bool(clamps.get("enable_linear_acceleration", False)),
                "max_linear_acceleration": _v3(clamps.get("max_linear_acceleration_cm_s2", [60000.0, 60000.0, 60000.0])),
                "enable_angular_velocity_clamping": bool(clamps.get("enable_angular_velocity", False)),
                "max_angular_velocity": float(clamps.get("max_angular_velocity_rad_s", 200.0)),
                "enable_angular_acceleration_clamping": bool(clamps.get("enable_angular_acceleration", False)),
                "max_angular_acceleration": float(clamps.get("max_angular_acceleration_rad_s2", 12000.0)),
            },
        })
    solver = p.get("solver")
    if isinstance(solver, dict):
        if "max_iterations" in solver:
            calls.append({"target": "main", "method": "set_max_num_iterations",
                          "kwargs": {"max_num_iterations": int(solver["max_iterations"])}})
        if "iterations" in solver:
            calls.append({"target": "main", "method": "set_num_iterations",
                          "kwargs": {"num_iterations": int(solver["iterations"])}})
        if "substeps" in solver:
            calls.append({"target": "main", "method": "set_num_substeps",
                          "kwargs": {"num_substeps": int(solver["substeps"])}})
    return calls


def _validate_calls(cfg: Dict[str, Any]) -> None:
    for name in (cfg.get("presets") or {}):
        if name == "asset_default":
            assert preset_to_calls(cfg, name) == [], "asset_default must have no commands"
            continue
        calls = preset_to_calls(cfg, name)
        for c in calls:
            assert c["method"] in ALLOWED_METHODS, "unexpected method %s" % c["method"]
            assert c["target"] in ("cloth", "main")
            raw = json.dumps(c)
            for bad in ("disable_cloth", "bDisableClothSimulation", "bAllowClothActors", "hide_bone", "set_visibility"):
                assert bad not in raw, "forbidden operation token in %s" % name


def self_test(script: pathlib.Path) -> int:
    cfg_path = resolve_config(script)
    cfg = load_config(cfg_path)
    _validate_calls(cfg)
    assert isinstance(cfg.get("diagnostics"), dict) and cfg["diagnostics"].get("enable") is False

    c_bal = preset_to_calls(cfg, "balanced")
    methods = [c["method"] for c in c_bal]
    assert methods == ["set_wind", "set_damping", "set_num_iterations"], methods
    wind = c_bal[0]["kwargs"]
    assert wind["drag"] == {"vec2": [0.0, 0.0]} and wind["lift"] == {"vec2": [0.0, 0.0]}
    assert abs(wind["air_density"] - 1.225e-6) < 1e-15
    assert c_bal[1]["kwargs"] == {"damping_coefficient": 0.12, "local_damping_coefficient": 0.0}
    assert c_bal[2]["kwargs"] == {"num_iterations": 1}

    c_min = preset_to_calls(cfg, "minimal")
    assert [c["method"] for c in c_min] == ["set_wind"]

    c_fast = preset_to_calls(cfg, "fast")
    assert [c["method"] for c in c_fast] == ["set_wind", "set_damping", "set_collision", "set_num_iterations"]
    assert c_fast[2]["kwargs"]["use_ccd"] is False

    c_rob = preset_to_calls(cfg, "robust")
    assert [c["method"] for c in c_rob] == [
        "set_wind", "set_damping", "set_collision", "set_anim_drive",
        "set_max_num_iterations", "set_num_iterations", "set_num_substeps",
    ]
    assert c_rob[2]["kwargs"]["collision_thickness"] == 4.5 and c_rob[2]["kwargs"]["use_ccd"] is True
    assert abs(c_rob[2]["kwargs"]["friction_coefficient"] - 0.12) < 1e-9
    assert c_rob[3]["kwargs"]["anim_drive_stiffness"] == {"vec2": [0.55, 1.0]}
    assert c_rob[6]["kwargs"]["num_substeps"] == 2

    print("hemdynamics_rt self-test PASS config=%s presets=%s" % (cfg_path, ",".join(cfg["presets"].keys())))
    return 0


# ============================================================================
# Runtime snippets (official MCP execute_python on an already-running PIE)
# ============================================================================
SNIPPET_INSPECT = r'''
import unreal, json, time
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
if hero is None:
    raise RuntimeError("no PIE player character")
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
body = comps.get("HeroNext_Body")
out = {"world": w.get_name(), "world_time": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3),
       "wall": round(time.time(), 3), "hero": hero.get_name(), "body": body is not None}
if body is not None:
    try:
        itr = body.get_clothing_simulation_interactor()
    except Exception as exc:
        itr = None
        out["interactor_err"] = str(exc)[:200]
    out["interactor"] = itr.get_path_name() if itr else None
    wait_flag = None
    for prop_name in ("wait_for_parallel_cloth_task", "bWaitForParallelClothTask"):
        try:
            wait_flag = bool(body.get_editor_property(prop_name))
            break
        except Exception:
            pass
    out["cloth_enabled_flags"] = {
        "allow_cloth_actors": bool(body.get_editor_property("allow_cloth_actors")),
        "disable_cloth_simulation": bool(body.get_editor_property("disable_cloth_simulation")),
        "cloth_blend_weight": float(body.get_editor_property("cloth_blend_weight")),
        "cloth_max_distance_scale": float(body.get_editor_property("cloth_max_distance_scale")),
        "wait_for_parallel_cloth_task": wait_flag,
    }
    if itr is not None:
        tel = {"class": itr.get_class().get_name()}
        for key, meth in (("num_cloths", "get_num_cloths"), ("kinematic_particles", "get_num_kinematic_particles"),
                          ("dynamic_particles", "get_num_dynamic_particles"), ("num_iterations", "get_num_iterations"),
                          ("num_substeps", "get_num_substeps"), ("simulation_time_ms", "get_simulation_time")):
            fn = getattr(itr, meth, None)
            if fn is not None:
                try:
                    v = fn()
                    tel[key] = round(float(v), 4) if key == "simulation_time_ms" else int(v)
                except Exception as exc:
                    tel[key + "_err"] = str(exc)[:100]
        out["telemetry"] = tel
        ci = None
        out["cloth_lookup_errors"] = []
        for nm in ("Wuxia_Clothing_0", "Wuxia_Clothing"):
            try:
                arg = unreal.Name(nm) if hasattr(unreal, "Name") else nm
                cand = itr.get_clothing_interactor(arg)
                if cand is not None and cand.get_class().get_name() == "ChaosClothingInteractor":
                    ci = cand
                    out["cloth_interactor_key"] = nm
                    break
            except Exception as exc:
                out["cloth_lookup_errors"].append("%s: %s" % (nm, str(exc)[:120]))
        out["cloth_class"] = ci.get_class().get_name() if ci is not None else None
        if ci is not None:
            out["cloth_methods"] = [m for m in dir(ci) if not m.startswith("_") and m.startswith("set_")]
        try:
            out["setters_main"] = [m for m in dir(itr) if not m.startswith("_") and (m.startswith("set_") or m.startswith("get_"))]
        except Exception:
            pass
    cvars = {}
    SL = unreal.SystemLibrary
    for name, kind in (("p.ChaosCloth.UseLegacyEvolution", "float"), ("p.ChaosCloth.UseTimeStepSmoothing", "float"),
                       ("p.ChaosCloth.Solver.DisableTimeDependentNumIterations", "int"), ("p.ClothPhysics", "int"),
                       ("p.ClothPhysics.LODThreshold", "int"), ("t.MaxFPS", "int")):
        try:
            if kind == "float":
                cvars[name] = round(float(SL.get_console_variable_float_value(name)), 4)
            else:
                cvars[name] = int(SL.get_console_variable_int_value(name))
        except Exception as exc:
            cvars[name] = "ERR:" + str(exc)[:80]
    out["cvars"] = cvars
json.dumps(out, ensure_ascii=False)
'''

SNIPPET_APPLY = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
if hero is None:
    raise RuntimeError("no PIE player character")
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
body = comps.get("HeroNext_Body")
if body is None:
    raise RuntimeError("HeroNext_Body not found")
itr = body.get_clothing_simulation_interactor()
if itr is None:
    raise RuntimeError("clothing simulation interactor is null (cloth disabled or not created)")
ci = None
cloth_name = None
for nm in ("Wuxia_Clothing_0", "Wuxia_Clothing"):
    try:
        arg = unreal.Name(nm) if hasattr(unreal, "Name") else nm
        cand = itr.get_clothing_interactor(arg)
        if cand is not None and cand.get_class().get_name() == "ChaosClothingInteractor":
            ci = cand
            cloth_name = nm
            break
    except Exception:
        pass
if ci is None:
    raise RuntimeError("ChaosClothingInteractor not found")
def v2(t):
    return unreal.Vector2D(float(t[0]), float(t[1]))
def v3(t):
    return unreal.Vector(float(t[0]), float(t[1]), float(t[2]))
calls = json.loads(__CALLS__)
res = []
for call in calls:
    target = itr if call.get("target", "cloth") == "main" else ci
    meth = call["method"]
    conv = []
    for a in call.get("args", []):
        if isinstance(a, dict) and "vec2" in a: a = v2(a["vec2"])
        elif isinstance(a, dict) and "vec3" in a: a = v3(a["vec3"])
        conv.append(a)
    ck = {}
    for k, a in (call.get("kwargs") or {}).items():
        if isinstance(a, dict) and "vec2" in a: a = v2(a["vec2"])
        elif isinstance(a, dict) and "vec3" in a: a = v3(a["vec3"])
        ck[k] = a
    try:
        r = getattr(target, meth)(*conv, **ck)
        res.append({"ok": True, "target": call.get("target", "cloth"), "method": meth, "result": str(r)[:80]})
    except Exception as exc:
        res.append({"ok": False, "target": call.get("target", "cloth"), "method": meth, "error": str(exc)[:500]})
json.dumps({"cloth_interactor_key": cloth_name, "applied": res})
'''

SNIPPET_TEL = r'''
import unreal, json
w = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
if w is None:
    w = unreal.EditorLevelLibrary.get_game_world()
if w is None:
    raise RuntimeError("no active PIE world")
hero = unreal.GameplayStatics.get_player_character(w, 0)
comps = {c.get_name(): c for c in hero.get_components_by_class(unreal.SceneComponent)}
body = comps.get("HeroNext_Body")
itr = body.get_clothing_simulation_interactor() if body is not None else None
out = {"world_time": round(float(unreal.GameplayStatics.get_time_seconds(w)), 3)}
if body is not None:
    out["allow_cloth_actors"] = bool(body.get_editor_property("allow_cloth_actors"))
    out["disable_cloth_simulation"] = bool(body.get_editor_property("disable_cloth_simulation"))
if itr is not None:
    out.update({k: (round(float(fn()), 4) if k == "simulation_time_ms" else int(fn())) for k, fn in (
        ("num_cloths", itr.get_num_cloths), ("kinematic_particles", itr.get_num_kinematic_particles),
        ("dynamic_particles", itr.get_num_dynamic_particles), ("num_iterations", itr.get_num_iterations),
        ("num_substeps", itr.get_num_substeps), ("simulation_time_ms", itr.get_simulation_time))})
json.dumps(out)
'''


def _connect(expected_pid: int):
    project = find_project_root(SCRIPT)
    sys.path.insert(0, str(project / "Tools" / "ResidentReview"))
    from resident_mcp import ResidentMcpClient, get_pie_world  # noqa: E402
    client = ResidentMcpClient("http://127.0.0.1:8000/mcp", int(expected_pid), 60.0).connect()
    if not client.is_pie_running():
        raise RuntimeError("REFUSED: no active PIE for expected resident editor PID %s" % expected_pid)
    _world = get_pie_world(client)
    return client


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="HemDynamics official-MCP runtime helper (does not start/stop PIE).")
    ap.add_argument("--config", default="", help="Override sidecar JSON path (offline modes)")
    ap.add_argument("--list-presets", action="store_true")
    ap.add_argument("--print-calls", default="", help="Print JSON runtime calls for a preset (offline)")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--expected-pid", type=int, default=0)
    ap.add_argument("--inspect", action="store_true")
    ap.add_argument("--telemetry", action="store_true")
    ap.add_argument("--apply", default="", help="Preset name to apply via interactor (runtime only)")
    ap.add_argument("--wait", type=float, default=0.8)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test(SCRIPT)

    if args.list_presets or args.print_calls:
        cfg_path = resolve_config(SCRIPT, args.config)
        cfg = load_config(cfg_path)
        if args.list_presets:
            for key, val in cfg.get("presets", {}).items():
                print("%-14s %-36s %s" % (key, val.get("status", ""), val.get("label", "")))
            print("configured default:", cfg.get("preset"))
            return 0
        calls = preset_to_calls(cfg, args.print_calls)
        print(json.dumps({"preset": args.print_calls, "config": str(cfg_path), "calls": calls}, ensure_ascii=False, indent=2))
        return 0

    if not args.expected_pid:
        ap.error("--expected-pid is required for runtime MCP modes")
    if not (args.inspect or args.telemetry or args.apply):
        ap.error("choose --inspect, --telemetry, and/or --apply <preset>")

    cfg_path = resolve_config(SCRIPT, args.config)
    cfg = load_config(cfg_path)
    calls = preset_to_calls(cfg, args.apply) if args.apply else None
    if args.apply and not calls:
        print("NOTE: preset %s has no runtime commands (asset_default/no-op)" % args.apply, file=sys.stderr)

    client = _connect(args.expected_pid)
    result: Dict[str, Any] = {"config": str(cfg_path), "expected_pid": int(args.expected_pid)}
    if calls:
        code = SNIPPET_APPLY.replace("__CALLS__", repr(json.dumps(calls)))
        result["apply"] = client.execute_python(code)
        if args.wait > 0:
            time.sleep(args.wait)
    if args.inspect:
        result["inspect"] = client.execute_python(SNIPPET_INSPECT)
    if args.telemetry or calls:
        result["telemetry_after"] = client.execute_python(SNIPPET_TEL)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    print(text)
    if args.out:
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
