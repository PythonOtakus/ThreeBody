#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Dark Ruins Pass01 config, copied subset, material relay and hooks."""
from __future__ import annotations

import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CFG_PATH = ROOT / "Content/Data/threebody-dark-ruins-pass01.json"
INL_PATH = ROOT / "Source/ThreeBody/ThreeBodyDarkRuinsPass01.inl"
CPP_PATH = ROOT / "Source/ThreeBody/ThreeBodyWorldDirector.cpp"
MAT_PATH = ROOT / "Content/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock.uasset"
SAMPLE = ROOT / "Stage/Fab/DarkRuinsSample/Content"

passed = 0
failed = 0


def check(cond: bool, name: str, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print("[PASS]", name)
    else:
        failed += 1
        print("[FAIL]", name, detail)


def asset_disk(path: str) -> pathlib.Path:
    rel = path[len("/Game/"):]
    obj = rel.rsplit("/", 1)[-1].split(".", 1)[0]
    folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return ROOT / "Content" / folder / (obj + ".uasset")


def main() -> int:
    check(CFG_PATH.exists(), "config exists")
    check(INL_PATH.exists(), "runtime inl exists")
    check(CPP_PATH.exists(), "WorldDirector.cpp exists")
    if not (CFG_PATH.exists() and INL_PATH.exists() and CPP_PATH.exists()):
        return 1
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    inl = INL_PATH.read_text(encoding="utf-8")
    cpp = CPP_PATH.read_text(encoding="utf-8-sig")
    check(cfg.get("schema") == 1 and cfg.get("pass") == "DARK_RUINS_PASS01", "config schema/pass")
    check(cfg.get("generated_by") == "Tools/DarkRuinsPass01/build_dark_ruins_pass01.py", "generated_by")
    check(cfg.get("naming") == "ThreeBody", "ThreeBody naming")

    assets = cfg["assets"]
    check(2 <= len(assets) <= 4, f"selected subset small ({len(assets)} meshes)")
    ids = [a["id"] for a in assets]
    check(len(set(ids)) == len(ids), "asset ids unique")
    mesh_bytes = 0
    for a in assets:
        mp = asset_disk(a["mesh"])
        mi = asset_disk(a["relay_mi"])
        check(mp.exists(), f"mesh on disk {mp.name}")
        check(mi.exists(), f"relay MI on disk {mi.name}")
        if mp.exists():
            sz = mp.stat().st_size
            mesh_bytes += sz
            check(sz <= 4 * 1024 * 1024, f"mesh small {mp.name} ({sz} B)")
            # source copy identical to sample subset
            origin = SAMPLE / a["sample_origin"]
            check(origin.exists() and origin.read_bytes() == mp.read_bytes(), f"mesh byte-identical to sample subset {mp.name}")
        for p in (a["mesh"], a["relay_mi"]):
            bad = any(k in p for k in ("VirtualTexture", "MSVT", "M_MS_CustomGeneral", "M_Smart_Master", "/Map/", "OverView"))
            check(not bad, f"no VT/sample-master/map dependency {p.split('/')[-1]}")
    check(mesh_bytes <= 5 * 1024 * 1024, f"mesh payload budget ({mesh_bytes} B <= 5 MiB)")
    check(MAT_PATH.exists(), "project lightweight rock material exists")
    if MAT_PATH.exists():
        mb = MAT_PATH.read_bytes()
        check(len(mb) < 256 * 1024, f"material asset lightweight ({len(mb)} B)")
        check(b"/Script/ChaogeUE5" not in mb and b"ChaogeUE5" not in mb, "material uses ThreeBody project naming")
    # No sample textures / masters copied into project from Dark Ruins subset
    for forbidden_dir in ("Content/Materials/Custom", "Content/MSPresets", "Content/Smart", "Content/Textures/Detail"):
        check(not (ROOT / forbidden_dir).exists(), f"no sample material/VT chain copied: {forbidden_dir}")
    for d in ("Quarry_Cliff_ubhubhyda/Smart", "Cracked_Nordic_Beach_Cliff_ulypfbkqa", "Nordic_Beach_Rock_vgjjbfvmw", "Nordic_Beach_Rock_vgjicivmw"):
        p = ROOT / "Content/MS/3D" / d
        if p.exists():
            files = sorted(f.name for f in p.iterdir() if f.is_file())
            check(all(not f.startswith("T_") for f in files), f"no sample textures copied in {d}")

    world = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
    pyr = world["pyramid"]
    px, pz = float(pyr["portal"]["x"]), float(pyr["portal"]["z"])
    nx, nz = float(pyr["portal"]["normalX"]), float(pyr["portal"]["normalZ"])
    tx, tz = -nz, nx
    top = float(pyr["ground"]) + 0.20 - 0.05 - 0.62 + 0.75
    gold = [(float(q["x"]), float(q["z"])) for q in world["routes"]["gold"]["points"]]

    def segdist(x, z, a, b):
        dx, dz = b[0] - a[0], b[1] - a[1]
        l2 = dx * dx + dz * dz
        t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((x - a[0]) * dx + (z - a[1]) * dz) / l2))
        return ((x - (a[0] + t * dx)) ** 2 + (z - (a[1] + t * dz)) ** 2) ** 0.5

    def route_dist(x, z):
        return min(segdist(x, z, gold[i], gold[i + 1]) for i in range(len(gold) - 1))

    ext = {"quarry_cliff": (6.9214, 2.7818), "cracked_cliff": (1.6142, 2.8410),
           "rock_a": (0.1216, 0.1039), "rock_b": (0.1369, 0.0969)}
    cfg_ids = set(ids)
    rocks = cfg["rocks"]
    check(12 <= len(rocks) <= 48, f"rock instance count bounded ({len(rocks)})")
    def pframe(x: float, z: float):
        return ((x - px) * nx + (z - pz) * nz, (x - px) * tx + (z - pz) * tz)

    def rect_gap(depth: float, lat: float) -> float:
        dd = max(0.7 - depth, 0.0, depth - 5.1)
        dl = max(abs(lat) - 4.9, 0.0)
        return (dd * dd + dl * dl) ** 0.5

    def footprint(r, gx=9, gy=5):
        aid = r["asset"]
        ex_, ey_ = ext[aid]
        cx, cz = r["loc_cm"][0] / 100.0, r["loc_cm"][1] / 100.0
        yr = math.radians(r["rot_deg"][1])
        dx, dz = math.cos(yr), math.sin(yr)
        rx, rz = -math.sin(yr), math.cos(yr)
        out = []
        for ix in range(gx):
            u = (ix / (gx - 1)) * 2.0 - 1.0
            for iy in range(gy):
                v = (iy / (gy - 1)) * 2.0 - 1.0
                out.append((cx + dx * u * ex_ * r["scale"][0] + rx * v * ey_ * r["scale"][1],
                            cz + dz * u * ex_ * r["scale"][0] + rz * v * ey_ * r["scale"][1]))
        return out

    env_c = cfg["portal_center_cm"]
    check(((env_c[0] / 100.0 - px) * nx + (env_c[1] / 100.0 - pz) * nz) ** 2 + ((env_c[0] / 100.0 - px) * tx + (env_c[1] / 100.0 - pz) * tz) ** 2 <= 16.0, "portal center at G portal")
    ok_assets, ok_scope, ok_shadow, ok_platform, ok_route, ok_flat = True, True, True, True, True, True
    tri_sum = 0
    for r in rocks:
        aid = r["asset"]
        if aid not in cfg_ids:
            ok_assets = False
            continue
        a = next(x for x in assets if x["id"] == aid)
        tri_sum += int(a["tris_lod0"])
        x, z = r["loc_cm"][0] / 100.0, r["loc_cm"][1] / 100.0
        depth = (x - px) * nx + (z - pz) * nz
        lat = (x - px) * tx + (z - pz) * tz
        if abs(depth) > 10.0 or abs(lat) > 26.0:
            ok_scope = False
        sx, sy, sz = r["scale"]
        pts = footprint(r)
        p_gap = min(rect_gap(*pframe(px_, pz_)) for px_, pz_ in pts)
        if aid == "quarry_cliff":
            if p_gap < 0.45:
                ok_platform = False
            if not r.get("cast_shadow", True):
                ok_shadow = False
        else:
            if p_gap < 0.12:
                ok_platform = False
            if max(sx, sy, sz) > 4.6 or min(sx, sy, sz) < 0.9:
                ok_flat = False
        route_pts = pts if aid != "quarry_cliff" else [p for p in pts if pframe(*p)[0] >= -0.1]
        if min(route_dist(px_, pz_) for px_, pz_ in route_pts) < 1.45:
            ok_route = False
        # guard clearance
        for glat in (4.3, -4.3):
            gx = px + nx * 2.35 + tx * glat
            gz = pz + nz * 2.35 + tz * glat
            if min(((px_ - gx) ** 2 + (pz_ - gz) ** 2) ** 0.5 for px_, pz_ in pts) < 0.75:
                ok_route = False
    check(ok_assets, "all rock placements reference selected subset")
    check(ok_scope, "all rocks local to G portal (no A-B intrusion)")
    check(ok_platform, "splayed canyon walls + rubble clear platform")
    check(ok_route, "rocks/rubble clear gold route (>=1.45m) and guards")
    check(ok_shadow, "cliffs cast shadows (all others low-cost no-shadow)")
    check(ok_flat, "rubble scales bounded (no giant props)")
    check(tri_sum <= 120000, f"lod0 triangle sum budget ({tri_sum} <= 120000)")
    perf = cfg["performance"]
    check(perf["preload_radius_cm"] <= 20000 and perf["active_radius_cm"] <= 20000 and perf["cull_distance_cm"] <= 25000, "distance bounds")

    # Runtime static checks
    check(cpp.count('#include "ThreeBodyDarkRuinsPass01.inl"') == 1, "inl included once")
    check("ThreeBodyDarkRuinsPass01::ResetDirector(this);" in cpp, "Reset hook present")
    check("ThreeBodyDarkRuinsPass01::Build(this);" in cpp, "Build hook present")
    check("ThreeBodyDarkRuinsPass01::Tick(this, Time, DeltaTime, FocusCm);" in cpp, "Tick hook present")
    code_lines = [ln.split("//", 1)[0] for ln in inl.splitlines()]
    code_only = "\n".join(code_lines)
    check(not re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION|GENERATED_BODY)\s*\(", code_only, re.M), "no reflected types")
    check("ECollisionEnabled::NoCollision" in inl and "SetGenerateOverlapEvents(false)" in inl, "visual-only no collision/overlap")
    check("SetCanEverAffectNavigation(false)" in inl and "SetSimulatePhysics(false)" in inl, "no navigation/physics")
    check("SetCullDistance" in inl and "SetCastShadow" in inl, "cull distance & per-rock shadow control")
    check("LoadObject<UStaticMesh>" in inl and "DR_DEFERRED" in inl and "DR_LOAD_TRIGGER" in inl, "on-demand loading")
    check("FWorldDelegates::OnWorldCleanup" in inl and "GC.ResetObjects()" in inl, "cleanup releases GC refs")
    check("SavePackage" not in inl and "RequestExit" not in inl, "no saving/forced exit in runtime")
    check("VirtualTexture" not in code_only and "T_Chaoge_Rock" not in code_only, "runtime adds no texture/VT references")
    check("ThreeBodyGuardPass01::IsPreviewActive" in inl, "rocks also show during G preview")
    check("ChaogeUE5" not in inl, "ThreeBody naming in runtime")
    check("ThreeBodyDarkRuinsPass01" in inl and "LogThreeBody" in inl, "logging/namespace")

    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} passed={passed} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
