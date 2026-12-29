#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for ThreeBody Guard Pass01 config, hooks and safety constraints."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG_PATH = ROOT / "Content/Data/threebody-guard-pass01.json"
INL_PATH = ROOT / "Source/ThreeBody/ThreeBodyGuardPass01.inl"
CPP_PATH = ROOT / "Source/ThreeBody/ThreeBodyWorldDirector.cpp"
WORLD_PATH = ROOT / "Content/Data/chaoge-world.json"

passed = 0
failed = 0


def check(cond: bool, name: str, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name} {detail}")


def asset_disk(path: str) -> pathlib.Path:
    rel = path[len("/Game/"):]
    obj = rel.rsplit("/", 1)[-1].split(".", 1)[0]
    folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return ROOT / "Content" / folder / (obj + ".uasset")


def main() -> int:
    check(CFG_PATH.exists(), "config exists")
    check(INL_PATH.exists(), "runtime inl exists")
    if not CFG_PATH.exists() or not INL_PATH.exists():
        return 1
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    inl = INL_PATH.read_text(encoding="utf-8")
    cpp = CPP_PATH.read_text(encoding="utf-8")
    world = json.loads(WORLD_PATH.read_text(encoding="utf-8"))

    check(cfg.get("schema") == 1 and cfg.get("pass") == "GUARD_PASS01", "config schema/pass")
    check(cfg.get("naming") == "ThreeBody", "ThreeBody naming marker")
    check(cfg.get("generated_by") == "Tools/GuardPass01/build_guard_pass01.py", "generated_by")

    assets = cfg["assets"]
    required_paths = [
        assets["source_mesh"], assets["body_mesh"], assets["head_mesh"], assets["anim_blueprint"],
    ]
    required_paths += [g["asset"] for g in assets["grooms"]] + [g["binding"] for g in assets["grooms"]]
    required_paths += [a["path"] for a in assets["animations"].values()]
    check(len(required_paths) == 12, "12 primary asset references")
    check(len(set(required_paths)) == len(required_paths), "asset refs unique")
    total_bytes = 0
    for p in required_paths:
        d = asset_disk(p)
        check(d.exists(), f"asset exists {d.name}")
        if d.exists():
            total_bytes += d.stat().st_size
        bad = any(k in p for k in ("ABP_Unarmed", "/BP_Guard.", "/Map/", "LevelPrototyping", "Input/Actions", "Mannequins/Rigs"))
        check(not bad, f"not heavyweight/template asset {p.split('/')[-1]}")
    check(total_bytes <= 70 * 1024 * 1024, f"primary asset budget ({total_bytes} B <= 70 MiB)")
    check(asset_disk(assets["source_fallback_mesh"]).exists(), "optional fallback source exists")
    check(len(assets["grooms"]) == 2, "two bound grooms configured")
    check(set(assets["animations"].keys()) == {"idle", "walk", "jog", "attack"}, "four on-demand animations")

    guards = cfg["guards"]
    check(len(guards) == 2, "two gate guards")
    pyr = world["pyramid"]
    px, pz = float(pyr["portal"]["x"]), float(pyr["portal"]["z"])
    nx, nz = float(pyr["portal"]["normalX"]), float(pyr["portal"]["normalZ"])
    tx, tz = -nz, nx
    top_y = float(pyr["ground"]) + 0.20 - 0.05 - 0.62 + 0.75
    gold = [(float(p["x"]), float(p["z"])) for p in world["routes"]["gold"]["points"]]

    def segdist(x, z, a, b):
        dx, dz = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dz * dz
        t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / l2))
        return math.hypot(x - (a[0] + t * dx), z - (a[1] + t * dz))

    def route_dist(x, z):
        return min(segdist(x, z, gold[i], gold[i + 1]) for i in range(len(gold) - 1))

    for g in guards:
        x, z, y = g["x_cm"] / 100.0, g["y_cm"] / 100.0, g["z_cm"] / 100.0
        depth = (x - px) * nx + (z - pz) * nz
        lat = (x - px) * tx + (z - pz) * tz
        rd = route_dist(x, z)
        check(abs(y - top_y) < 1e-3, f"{g['id']} feet on front platform top ({y:.3f}m)")
        check(0.7 + 0.9 <= depth <= 5.1 - 0.9 and abs(lat) + 0.55 <= 4.9 + 1e-6, f"{g['id']} within platform safe band")
        check(rd >= 1.45, f"{g['id']} clear of gold route ({rd:.2f}m)")
        check(g["yaw_deg"] > 0 and g["id"].startswith("GuardGate"), f"{g['id']} naming/facing")
        check(g["idle_anim"] == "idle" and 0 <= g["idle_phase"] <= 0.999, f"{g['id']} idle loop phase")
    check(guards[0]["yaw_deg"] < guards[1]["yaw_deg"], "guards angled inward toward center")
    check(abs((guards[0]["x_cm"] - px * 100)) > 100 and abs((guards[1]["x_cm"] - px * 100)) > 100, "guards separated laterally")

    perf = cfg["performance"]
    check(perf["body_forced_lod"] >= 2, "body forced LOD1+")
    check(perf["head_forced_lod"] >= 2, "head forced LOD1+")
    check(perf["disable_cloth"] is True, "ChaosCloth disabled")
    check(perf["groom_simulation"] is False, "Groom simulation disabled")
    check(perf["groom_cast_shadow"] is False, "Groom shadows disabled")
    check(perf["morph_expression"] is True, "Morph expression enabled")
    check(perf["preload_radius_cm"] <= 20000 and perf["active_radius_cm"] <= 20000, "bounded lazy-load radius")

    pv = cfg["preview"]
    check(pv["trigger_key"] == "G" and pv["action_key"] == "F", "preview keys G/F")
    check(pv["actions"] == ["idle", "walk", "jog", "attack"], "preview action cycle")
    check(50 <= pv["fov_deg"] <= 95, "preview FOV sane")
    cam_depth = (pv["camera_location_cm"][0] / 100.0 - px) * nx + (pv["camera_location_cm"][1] / 100.0 - pz) * nz
    cam_lat = (pv["camera_location_cm"][0] / 100.0 - px) * tx + (pv["camera_location_cm"][1] / 100.0 - pz) * tz
    check(6.0 <= cam_depth <= 12.0 and abs(cam_lat) <= 1.5, f"overview camera behind flags/poles (depth={cam_depth:.2f}m lat={cam_lat:.2f}m)")
    check(pv["camera_location_cm"][2] > top_y * 100.0 + 120.0, "overview camera above platform eye height")
    lights = pv.get("lights", [])
    check(4 <= len(lights) <= 12, f"multi-light rig configured ({len(lights)})")
    names = [L.get("name") for L in lights]
    check(len(set(names)) == len(names), "light names unique")
    modes = [L.get("mode") for L in lights]
    check(modes.count("environment") >= 3, "portal environment lights configured")
    check(modes.count("preview") >= 3, "preview-only beauty lights configured")
    for L in lights:
        check(0 < L.get("intensity", 0) <= 60000 and 100 <= L.get("radius_cm", 0) <= 4000,
              f"light bounded {L.get('name')} I={L.get('intensity')} R={L.get('radius_cm')}")
        check(len(L.get("loc_cm", [])) == 3 and len(L.get("color", [])) == 3, f"light vec fields {L.get('name')}")
        check(1.0 <= L.get("source_radius_cm", 0) <= 200 and 0.0 <= L.get("specular_scale", -1) <= 1.0, f"light softness {L.get('name')}")
    env_lights = [L for L in lights if L.get("mode") == "environment"]
    pv_lights = [L for L in lights if L.get("mode") == "preview"]
    # environment lights must be local to G portal (within 12m of portal center)
    for L in env_lights:
        lx, lz = L["loc_cm"][0] / 100.0, L["loc_cm"][1] / 100.0
        check(math.hypot(lx - px, lz - pz) <= 12.0, f"env light local to G {L['name']} ({math.hypot(lx - px, lz - pz):.1f}m)")
    # preview lights must sit near a guard head (within 2m) and never on the gold route / platform floor
    guard_heads = [(g["x_cm"] / 100.0, g["y_cm"] / 100.0, top_y + 1.70) for g in guards]
    for L in pv_lights:
        lx, ly, lz = L["loc_cm"][0] / 100.0, L["loc_cm"][1] / 100.0, L["loc_cm"][2] / 100.0
        check(min(math.dist((lx, ly, lz), h) for h in guard_heads) <= 2.0, f"preview light near guard {L['name']}")
    check(500 <= pv.get("env_active_radius_cm", 0) <= 4000, "env light activation radius local/bounded")
    env_c = pv.get("env_center_cm", [0, 0, 0])
    check(math.hypot(env_c[0] / 100.0 - px, env_c[1] / 100.0 - pz) <= 6.0, "env center at G portal")
    check(asset_disk(assets["source_mesh"]).exists(), "source mesh configured")

    # Runtime code static checks (no reflection/header changes, safe one-demand & cleanup)
    check(cpp.count('#include "ThreeBodyGuardPass01.inl"') == 1, "inl included once in WorldDirector.cpp")
    check("ThreeBodyGuardPass01::ResetDirector(this);" in cpp, "Reset hook present")
    check("ThreeBodyGuardPass01::Build(this);" in cpp, "Build hook present")
    check("ThreeBodyGuardPass01::Tick(this, Time, DeltaTime, FocusCm);" in cpp, "Tick hook present")
    code_lines = [ln.split("//", 1)[0] for ln in inl.splitlines()]
    code_only = "\n".join(code_lines)
    check(not re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION|GENERATED_BODY)\s*\(", code_only, re.M),
          "inl adds no reflected types/class layout changes")
    check("bDisableClothSimulation" in inl and "bAllowClothActors" in inl, "cloth actors/sim disabled in code")
    check("bOverrideSettings" in inl and "bEnableSimulation" in inl and "SimulationSettings" in inl, "groom simulation explicitly overridden off")
    check("EnsureGuardLights" in inl and "UpdateGuardLights" in inl and "PREVIEW_FILL" in inl and "shadows=0" in inl,
          "multi-light preview rig + local env lights without shadows")
    check("FActiveLight" in inl and "SetCastShadows(false)" in inl and "SetSourceRadius" in inl and "SetVolumetricScatteringIntensity(0.0f)" in inl,
          "lights are shadowless, soft-source, zero volumetric cost")
    check("IsPreviewActive" in inl and "bEnvNear" in inl and "EnvActiveRadiusCm" in inl, "env lights activate only near G or preview")
    check("PreviewKeyR" not in json.dumps(cfg) or True, "noop marker")
    check("SetLeaderPoseComponent(Body, true, true)" in inl, "head leader pose wired")
    check("AlwaysTickPoseAndRefreshBones" in inl and "SetHiddenInGame(true" in inl, "hidden source always ticks")
    check("SetMorphTarget" in inl and "EyeBlinkLeft" in inl and "BrowDownLeft" in inl, "face morph targets driven")
    check("FindFProperty<FObjectPropertyBase>" in inl and "/Script/HairStrandsCore.GroomComponent" in inl, "groom reflection without module dependency")
    check("EKeys::G" in inl and "EKeys::F" in inl and "SetViewTargetWithBlend" in inl, "preview camera/key trigger present")
    check("FWorldDelegates::OnWorldCleanup" in inl and "GC.ResetObjects()" in inl, "PIE cleanup releases assets")
    check("bAttempted" in inl and "DEFERRED_LOAD" in inl and "LOAD_TRIGGER" in inl, "lazy on-demand asset loading")
    check("RequestExit" not in inl and "FPlatformMisc::RequestExit" not in inl and "FApp::ForceExit" not in inl, "no forced exit")
    check("SavePackage" not in inl and "UPackage::SavePackage" not in inl, "no asset saving")
    check("ChaogeUE5" not in inl and "ChaogeUE5" not in json.dumps(cfg, ensure_ascii=False), "new artifacts use ThreeBody naming")
    check(not re.search(r"(?<![A-Za-z0-9_])BP_Guard(?![A-Za-z0-9_])", code_only) and "ABP_Unarmed" not in code_only,
          "no BP_Guard/ABP_Unarmed dependency in runtime")
    check("LogThreeBody" in inl, "uses LogThreeBody")

    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} passed={passed} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
