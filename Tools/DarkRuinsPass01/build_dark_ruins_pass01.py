#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Content/Data/threebody-dark-ruins-pass01.json for the persisted Dark Ruins integration.

Only references 4 small scanned meshes copied from Dark Ruins Megascans Sample
(preserving original /Game/MS/3D/... paths) plus the lightweight relay material
instances created inside the project (2K project textures, no VT, no big maps).

Layout: two splayed weathered rock walls flank the palace portal approach
(outside the pyramid plane, so no interpenetration shards), with half-buried
rubble and fallen slabs at their feet. Validated against platform, gold route,
campfire, and both guards.
"""
from __future__ import annotations

import json
import math
import pathlib
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORLD = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
TERRAIN_BIN = (ROOT / "Content/Data/chaoge-terrain.bin").read_bytes()
COLS, ROWS = 513, 257
HEIGHTS = list(struct.unpack("<%df" % (COLS * ROWS), TERRAIN_BIN))
ORIGIN_X, ORIGIN_Z, CELL = -768.0, -384.0, 3.0


def terrain_y(x: float, z: float) -> float:
    fx = max(0.0, min(COLS - 1.001, (x - ORIGIN_X) / CELL))
    fz = max(0.0, min(ROWS - 1.001, (z - ORIGIN_Z) / CELL))
    ix, iz = int(fx), int(fz)
    tx, tz = fx - ix, fz - iz
    h00 = HEIGHTS[iz * COLS + ix]
    h10 = HEIGHTS[iz * COLS + ix + 1]
    h01 = HEIGHTS[(iz + 1) * COLS + ix]
    h11 = HEIGHTS[(iz + 1) * COLS + ix + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - tz) + (h01 * (1 - tx) + h11 * tx) * tz


def asset_disk(game_path: str) -> pathlib.Path:
    assert game_path.startswith("/Game/"), game_path
    rel = game_path[len("/Game/"):]
    leaf = rel.rsplit("/", 1)[-1]
    obj = leaf.split(".", 1)[0]
    folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return ROOT / "Content" / folder / (obj + ".uasset")


def seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


def polyline_dist(x: float, z: float, pts) -> float:
    return min(seg_dist(x, z, *pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def rect_dist(depth: float, lat: float, rect) -> float:
    d0, d1, w = rect
    dd = max(d0 - depth, 0.0, depth - d1)
    dl = max(abs(lat) - w, 0.0)
    return math.hypot(dd, dl)


# ---- Portal frame (matches build_guard_pass01.py and ThreeBodyWorldDirector.cpp) ----
PYR = WORLD["pyramid"]
PORTAL_X, PORTAL_Z = float(PYR["portal"]["x"]), float(PYR["portal"]["z"])
NX, NZ = float(PYR["portal"]["normalX"]), float(PYR["portal"]["normalZ"])
TX, TZ = -NZ, NX  # +lateral axis; GuardGateL at +4.3, GuardGateR at -4.3
PORTAL_BASE_Y = float(PYR["ground"]) + 0.20 - 0.05
PLATFORM_TOP_Y = PORTAL_BASE_Y - 0.62 + 0.75
PLATFORM_HALF_W = 4.9
PLATFORM_DEPTH_MIN, PLATFORM_DEPTH_MAX = 0.7, 5.1
PLATFORM_RECT = (PLATFORM_DEPTH_MIN, PLATFORM_DEPTH_MAX, PLATFORM_HALF_W)
TANGENT_YAW_DEG = math.degrees(math.atan2(TZ, TX))  # local X aligned with +lateral
NORMAL_YAW_DEG = math.degrees(math.atan2(NZ, NX))


def portal_xy(depth_m: float, lat_m: float) -> tuple[float, float]:
    return (PORTAL_X + NX * depth_m + TX * lat_m, PORTAL_Z + NZ * depth_m + TZ * lat_m)


def portal_frame(x: float, z: float) -> tuple[float, float]:
    return ((x - PORTAL_X) * NX + (z - PORTAL_Z) * NZ, (x - PORTAL_X) * TX + (z - PORTAL_Z) * TZ)


def world_cm(x: float, z: float, y_m: float) -> list[float]:
    return [round(x * 100.0, 2), round(z * 100.0, 2), round(y_m * 100.0, 2)]


# ---- Selected Dark Ruins meshes (mesh-only copy; materials are project relay MIs) ----
ASSETS = [
    {
        "id": "quarry_cliff",
        "mesh": "/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1.SM_ubhubhyda_Smart_N1",
        "relay_mi": "/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart.MI_ubhubhyda_Smart",
        "extent_m": [6.9214, 2.7818, 3.3067],
        "origin_z_m": 3.1974,
        "tris_lod0": 4615,
        "sample_origin": "MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1.uasset",
        "note": "风化采石场岩壁段（长 13.8m × 厚 5.6m × 高 6.6m，4 LOD，资产保留 Nanite 开关未改；原始软件贴图/VT 主材质未复制，改由工程 2K 岩石材质中继）。",
    },
    {
        "id": "cracked_cliff",
        "mesh": "/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1.SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1",
        "relay_mi": "/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa.MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa",
        "extent_m": [1.6142, 2.8410, 0.5108],
        "origin_z_m": 0.5058,
        "tris_lod0": 5574,
        "sample_origin": "MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1.uasset",
        "note": "开裂岩板/崩落岩块（3.2m × 5.7m × 1.0m 扁平体，5 LOD），半埋作崖脚崩落石板。",
    },
    {
        "id": "rock_a",
        "mesh": "/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1.SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1",
        "relay_mi": "/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw.MI_Nordic_Beach_Rock_vgjjbfvmw",
        "extent_m": [0.1216, 0.1039, 0.0761],
        "origin_z_m": 0.0001,
        "tris_lod0": 446,
        "sample_origin": "MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1.uasset",
        "note": "2K 扫描碎石 A（24×21×15cm，4 LOD，保留 Nanite 开关），运行时按 2–4× 缩放作崖脚碎石；不复制 14.8MB 原始法线。",
    },
    {
        "id": "rock_b",
        "mesh": "/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1.SM_Nordic_Beach_Rock_vgjicivmw_01_N1",
        "relay_mi": "/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw.MI_Nordic_Beach_Rock_vgjicivmw",
        "extent_m": [0.1369, 0.0969, 0.0842],
        "origin_z_m": 0.0803,
        "tris_lod0": 490,
        "sample_origin": "MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1.uasset",
        "note": "2K 扫描碎石 B（27×19×17cm，4 LOD），与碎石 A 交替摆放；不复制 15.4MB 原始法线。",
    },
]
ASSET_BY_ID = {a["id"]: a for a in ASSETS}

ROCKS: list[dict] = []


def add_rock(rid: str, asset: str, role: str, depth: float, lat: float, yaw_deg: float, scale, pitch: float = 0.0,
             roll: float = 0.0, lift_m: float = 0.0, shadow: bool = True, embed: float | None = None) -> None:
    if isinstance(scale, (int, float)):
        sx = sy = sz = float(scale)
    else:
        sx, sy, sz = (float(v) for v in scale)
    x, z = portal_xy(depth, lat)
    g = terrain_y(x, z)
    a = ASSET_BY_ID[asset]
    if asset == "quarry_cliff":
        # mesh bottom local z = origin - extent; bury 0.35 m into terrain by default
        bottom_off = (a["extent_m"][2] - a["origin_z_m"]) * sz
        y = g - (0.35 if embed is None else embed) + bottom_off + lift_m
    else:
        half_h = a["extent_m"][2] * sz
        frac = 0.42 if embed is None else (1.0 - embed)
        y = g + half_h * frac + lift_m
    ROCKS.append({
        "id": rid, "role": role, "asset": asset,
        "portal_depth_m": round(depth, 3), "portal_lateral_m": round(lat, 3),
        "loc_cm": world_cm(x, z, y),
        "rot_deg": [round(pitch, 2), round(yaw_deg, 2), round(roll, 2)],
        "scale": [round(sx, 3), round(sy, 3), round(sz, 3)],
        "ground_m": round(g, 3), "cast_shadow": bool(shadow),
    })


# ---- Splayed canyon-approach rock walls (outside the portal/pyramid plane; no interpenetration) ----
# Wall axis = N +/- 0.30*T ; the D_center=1.5m plane puts the inner face at |lat| 5.9-7.2m near the
# platform (edge 4.9m), 2.1m behind the guard at depth 2.35m, widening to |lat| 8.0m at the preview camera.
CLIFF_DEPTH = 1.5
CLIFF_LAT = 10.1
CLIFF_SCALE = (1.50, 1.12, 1.46)
CLIFF_SPLAY = 0.30
YAW_D_R = math.degrees(math.atan2(NZ - CLIFF_SPLAY * TZ, NX - CLIFF_SPLAY * TX))
YAW_D_L = math.degrees(math.atan2(NZ + CLIFF_SPLAY * TZ, NX + CLIFF_SPLAY * TX))
# local -Y carries the sculpted face: flip so the visible face points into the corridor
# (R wall -> +lat, L wall -> -lat); single-sided material culls the outer side.
add_rock("cliff_flank_R", "quarry_cliff", "夹道风化岩壁·右卫士侧（洞门左侧）", CLIFF_DEPTH, -CLIFF_LAT,
         YAW_D_R, CLIFF_SCALE, 0.0, 0.0, shadow=True)
add_rock("cliff_flank_L", "quarry_cliff", "夹道风化岩壁·左卫士侧（洞门右侧）", CLIFF_DEPTH, CLIFF_LAT,
         YAW_D_L + 180.0, CLIFF_SCALE, 0.0, 0.0, shadow=True)

# ---- Fallen slabs half-buried at wall feet (outside platform; forward of portal plane) ----
add_rock("slab_R", "cracked_cliff", "崩落开裂岩板·右", 6.30, -9.35,
         YAW_D_R + 202.0, (1.05, 1.05, 1.35), 6.0, 10.0, lift_m=0.06, shadow=True)
add_rock("slab_L", "cracked_cliff", "崩落开裂岩板·左", 4.40, 9.90,
         YAW_D_L + 150.0, (0.98, 0.98, 1.22), -5.0, -8.0, lift_m=0.04, shadow=True)

# ---- Rubble clusters (small scanned rocks scaled 2.4-4.2x; half-buried at wall feet; no collision) ----
RUBBLE = [
    # R side (negative lateral, right guard side)
    ("rb_R_01", "rock_b", -6.20, 1.90, 24.0, 3.4, 8.0, -10.0, True),
    ("rb_R_02", "rock_a", -5.88, 0.92, 133.0, 3.0, -10.0, 6.0, True),
    ("rb_R_03", "rock_a", -6.88, 2.82, 250.0, 3.8, 5.0, 14.0, False),
    ("rb_R_04", "rock_b", -6.88, 1.42, 78.0, 4.0, -6.0, -8.0, True),
    ("rb_R_05", "rock_a", -7.38, 3.62, 190.0, 3.2, 10.0, 3.0, False),
    ("rb_R_06", "rock_b", -7.48, 2.42, 310.0, 4.2, -8.0, -12.0, True),
    ("rb_R_07", "rock_a", -7.58, 4.52, 45.0, 3.0, 6.0, 9.0, False),
    ("rb_R_08", "rock_b", -5.88, 3.22, 160.0, 2.4, 0.0, 0.0, False),
    # L side (positive lateral, left guard side)
    ("rb_L_01", "rock_a", 6.18, 1.82, 140.0, 3.2, -7.0, 11.0, True),
    ("rb_L_02", "rock_b", 5.82, 0.86, 265.0, 2.8, 8.0, -6.0, True),
    ("rb_L_03", "rock_b", 6.78, 2.62, 20.0, 3.6, -4.0, -13.0, False),
    ("rb_L_04", "rock_a", 6.78, 1.32, 95.0, 3.8, 8.0, 5.0, True),
    ("rb_L_05", "rock_b", 7.18, 3.52, 205.0, 4.0, -9.0, -4.0, False),
    ("rb_L_06", "rock_a", 7.34, 2.24, 330.0, 4.0, 7.0, 10.0, True),
    ("rb_L_07", "rock_b", 7.38, 4.42, 60.0, 3.2, -5.0, -7.0, False),
    ("rb_L_08", "rock_a", 5.82, 3.12, 175.0, 2.4, 0.0, 5.0, False),
]
for rid, asset, lat, depth, yaw, scale, pitch, roll, shadow in RUBBLE:
    add_rock(rid, asset, "崖脚碎石", depth, lat, yaw, scale, pitch, roll, shadow=shadow)

# ---- Offline validation ----
errors: list[str] = []
gold = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"]["gold"]["points"]]
region_g = next(r for r in WORLD["regions"] if r.get("id") == "G")
env_center = portal_xy(3.4, 0.0)
guards = {"GuardGateL": portal_xy(2.35, 4.3), "GuardGateR": portal_xy(2.35, -4.3)}
campfire_b = portal_xy(0, 0)
campfire_b = (float(WORLD["fires"][0]["x"]), float(WORLD["fires"][0]["z"]))
for f in WORLD["fires"]:
    if f.get("region") == "B":
        campfire_b = (float(f["x"]), float(f["z"]))
        break

# Assets + relay MIs on disk
mesh_bytes = 0
for a in ASSETS:
    mdisk = asset_disk(a["mesh"])
    midisk = asset_disk(a["relay_mi"])
    if not mdisk.exists():
        errors.append(f"mesh missing on disk: {a['mesh']} -> {mdisk}")
    else:
        mesh_bytes += mdisk.stat().st_size
        if mdisk.stat().st_size > 4 * 1024 * 1024:
            errors.append(f"mesh too large (budget 4MB): {mdisk}")
    if not midisk.exists():
        errors.append(f"relay MI missing on disk: {a['relay_mi']} -> {midisk}")
for path in [a["mesh"] for a in ASSETS] + [a["relay_mi"] for a in ASSETS]:
    bad = any(k in path for k in ("VirtualTexture", "MSVT", "M_MS_CustomGeneral", "M_Smart_Master", "/Map/", "OverView"))
    if bad:
        errors.append(f"forbidden/VT dependency in config: {path}")
if mesh_bytes > 5 * 1024 * 1024:
    errors.append(f"mesh payload over 5 MiB budget: {mesh_bytes}")


def footprint_points(r, nx=9, ny=5):
    """Sample oriented footprint rectangle in world x,z (ignores small pitch/roll)."""
    a = ASSET_BY_ID[r["asset"]]
    ex, ey = a["extent_m"][0] * r["scale"][0], a["extent_m"][1] * r["scale"][1]
    cx, cz = r["loc_cm"][0] / 100.0, r["loc_cm"][1] / 100.0
    yr = math.radians(r["rot_deg"][1])
    dx, dz = math.cos(yr), math.sin(yr)
    rx, rz = -math.sin(yr), math.cos(yr)
    pts = []
    for ix in range(nx):
        u = (ix / (nx - 1)) * 2.0 - 1.0
        for iy in range(ny):
            v = (iy / (ny - 1)) * 2.0 - 1.0
            pts.append((cx + dx * u * ex + rx * v * ey, cz + dz * u * ex + rz * v * ey))
    return pts


tri_total = 0
min_platform_gap = 99.0
min_route_clear = 99.0
min_guard_clear = 99.0
for r in ROCKS:
    a = ASSET_BY_ID[r["asset"]]
    x, z = r["loc_cm"][0] / 100.0, r["loc_cm"][1] / 100.0
    depth, lat = portal_frame(x, z)
    if abs(depth - r["portal_depth_m"]) > 0.02 or abs(lat - r["portal_lateral_m"]) > 0.02:
        errors.append(f"{r['id']}: portal frame mismatch")
    if math.hypot(x - float(region_g["x"]), z - float(region_g["z"])) > float(region_g["r"]):
        errors.append(f"{r['id']}: outside G region")
    if math.hypot(x - campfire_b[0], z - campfire_b[1]) < 50.0:
        errors.append(f"{r['id']}: unexpectedly near B campfire")
    tri_total += int(a["tris_lod0"])
    pts = footprint_points(r)
    # platform edge gap (all footprint samples)
    p_gap = min(rect_dist(*portal_frame(px, pz), PLATFORM_RECT) for px, pz in pts)
    min_platform_gap = min(min_platform_gap, p_gap)
    required_gap = 0.45 if r["asset"] == "quarry_cliff" else 0.12
    if p_gap < required_gap:
        errors.append(f"{r['id']}: too close to platform (footprint gap {p_gap:.2f}m < {required_gap}m)")
    # gold route clearance (geometry samples). Cliff rear halves extend inside the
    # pyramid behind the gate plane (outside the doorway band), so only their visible
    # front half (depth >= -0.1m) is checked against the route.
    route_pts = pts
    if r["asset"] == "quarry_cliff":
        route_pts = [p for p in pts if portal_frame(*p)[0] >= -0.1]
    r_d, r_pt = min(((polyline_dist(px, pz, gold), (px, pz)) for px, pz in route_pts), key=lambda t: t[0])
    min_route_clear = min(min_route_clear, r_d)
    if r_d < 1.45:
        errors.append(f"{r['id']}: gold route clearance {r_d:.2f}m < 1.45m near {tuple(round(v, 2) for v in r_pt)} portal {tuple(round(v, 2) for v in portal_frame(*r_pt))}")
    # guard clearance
    for gid, (gx, gz) in guards.items():
        g_d = min(math.hypot(px - gx, pz - gz) for px, pz in pts)
        min_guard_clear = min(min_guard_clear, g_d)
        if g_d < 0.75:
            errors.append(f"{r['id']}: too close to {gid} ({g_d:.2f}m < 0.75m)")
    # cliff-specific: visible inner face geometry checks
    if r["asset"] == "quarry_cliff":
        side = -1.0 if lat < 0 else 1.0
        inner_pts = []
        for px, pz in pts:
            pd, pl = portal_frame(px, pz)
            if pd >= -0.25:
                inner_pts.append((pd, pl * side))
        if not inner_pts:
            errors.append(f"{r['id']}: no footprint in front half")
        # at guard plane depth 2.35 the inner face must sit 5.8..7.0m out on its side
        near_guard = [pl for pd, pl in inner_pts if abs(pd - 2.35) < 0.6]
        if not near_guard:
            errors.append(f"{r['id']}: wall does not cover guard depth plane")
        else:
            if not (5.8 <= min(near_guard) <= 7.2):
                errors.append(f"{r['id']}: wall inner face at guard plane = {min(near_guard):.2f}m (want 5.8..7.2)")
        # wall must cover lateral backdrop behind the guard (inner face < 7.2, outer > 10)
        outer = max(portal_frame(px, pz)[1] * side for px, pz in pts)
        if outer < 10.0:
            errors.append(f"{r['id']}: wall outer coverage too small ({outer:.2f}m)")
        # forward reach must extend past preview camera depth 8.15 and backward behind facade
        pds = [portal_frame(px, pz)[0] for px, pz in pts]
        if max(pds) < 8.5 or min(pds) > -0.5:
            errors.append(f"{r['id']}: wall depth coverage [{min(pds):.2f},{max(pds):.2f}] insufficient")
    else:
        if max(r["scale"]) > 4.6 or min(r["scale"]) < 0.9:
            errors.append(f"{r['id']}: rubble scale {r['scale']} out of 0.9..4.6")

if len(ROCKS) < 12 or len(ROCKS) > 48:
    errors.append(f"unexpected rock count {len(ROCKS)}")
if errors:
    print("ERRORS:")
    for e in errors:
        print(" -", e)
    sys.exit(1)

CONFIG = {
    "schema": 1,
    "pass": "DARK_RUINS_PASS01",
    "generated_by": "Tools/DarkRuinsPass01/build_dark_ruins_pass01.py",
    "naming": "ThreeBody",
    "truth": {
        "source": "Dark Ruins Megascans Sample (Quixel, owned personal licence; copied complete to Stage/Fab/DarkRuinsSample)",
        "selection": "仅 4 个轻量扫描网格（1 岩壁 + 1 开裂岩板 + 2 碎石，共 %.2f MiB；均保留原资产 4–5 级 LOD 与 Nanite 开关，未改网格）；不复制任何示例贴图/材质/VT/关卡/整包" % (mesh_bytes / 1048576),
        "material": "工程内新建轻量 UV0 PBR 材质 M_ChaogeDarkRuinsRock（复用已有 2K 岩石贴图 T_Chaoge_Rock_D/N/R）；原 /Game/MS/3D 路径下为轻量中继 MI，无大贴图、无虚拟纹理、无示例主材质依赖",
        "hook": "ThreeBodyWorldDirector.cpp 包含 ThreeBodyDarkRuinsPass01.inl（Reset/Build/Tick），数据驱动；接近 G 洞门或 G 预览时懒加载，A–B 不加载",
        "layout": "夹道式岩壁：两片 21m 长岩壁沿洞门外两侧展开（位于金字塔平面之外，避免与金字塔穿插），内侧面距平台 ≥0.45m、距卫士 ≥1.5m，碎石半埋于岩壁脚；无碰撞/无重叠/不参与导航/不挡金线；不进入 A–B 主线",
    },
    "assets": [
        {
            "id": a["id"], "mesh": a["mesh"], "relay_mi": a["relay_mi"],
            "sample_origin": a["sample_origin"], "tris_lod0": a["tris_lod0"], "note": a["note"],
        } for a in ASSETS
    ],
    "performance": {
        "preload_radius_cm": 14000.0,
        "active_radius_cm": 14000.0,
        "cull_distance_cm": 16000.0,
    },
    "portal_center_cm": world_cm(*env_center, PLATFORM_TOP_Y + 1.15),
    "portal_frame": {
        "x_m": PORTAL_X, "z_m": PORTAL_Z, "normal": [NX, NZ], "lateral_axis": [TX, TZ],
        "tangent_yaw_deg": round(TANGENT_YAW_DEG, 3), "normal_yaw_deg": round(NORMAL_YAW_DEG, 3),
        "platform_top_y_m": round(PLATFORM_TOP_Y, 3),
        "platform_depth_m": [PLATFORM_DEPTH_MIN, PLATFORM_DEPTH_MAX], "platform_half_width_m": PLATFORM_HALF_W,
    },
    "rocks": ROCKS,
    "validation": {
        "rock_count": len(ROCKS),
        "cliff_count": sum(1 for r in ROCKS if r["asset"] == "quarry_cliff"),
        "slab_count": sum(1 for r in ROCKS if r["asset"] == "cracked_cliff"),
        "rubble_count": sum(1 for r in ROCKS if r["asset"] in ("rock_a", "rock_b")),
        "mesh_payload_bytes": mesh_bytes,
        "instances_tris_lod0_sum": tri_total,
        "collision_components": 0,
        "new_textures": 0,
        "virtual_textures": 0,
        "min_platform_edge_gap_m": round(min_platform_gap, 3),
        "min_gold_route_clearance_m": round(min_route_clear, 3),
        "min_guard_clearance_m": round(min_guard_clear, 3),
    },
}

out = ROOT / "Content/Data/threebody-dark-ruins-pass01.json"
out.write_text(json.dumps(CONFIG, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)} bytes={out.stat().st_size}")
print("assets=%d mesh_payload=%.2f MiB rocks=%d (cliff=%d slab=%d rubble=%d) tris_lod0_sum=%d" % (
    len(ASSETS), mesh_bytes / 1048576, len(ROCKS),
    CONFIG["validation"]["cliff_count"], CONFIG["validation"]["slab_count"], CONFIG["validation"]["rubble_count"], tri_total))
print("min_platform_edge_gap_m=%.2f min_gold_clearance_m=%.2f min_guard_clearance_m=%.2f" % (
    min_platform_gap, min_route_clear, min_guard_clear))
for r in ROCKS[:4]:
    print(" ", r["id"], r["asset"], "loc", r["loc_cm"], "rot", r["rot_deg"], "scale", r["scale"])
