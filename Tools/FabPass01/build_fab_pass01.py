#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Content/Data/chaoge-fab-pass01.json for the persisted Fab Pass01 runtime integration.

Places sealed Megascans boulders in the A-B corridor with clearances matching
the existing FabScene rules, and wires the installed Perfect Fire VFX small Niagara + looping SFX
to B campfire index 0. Output is deterministic and validated before writing.
"""
from __future__ import annotations
import json, math, pathlib, random, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORLD = json.loads((ROOT / "Content/Data/chaoge-world.json").read_text(encoding="utf-8"))
TERRAIN_BIN = (ROOT / "Content/Data/chaoge-terrain.bin").read_bytes()
COLS, ROWS = 513, 257
HEIGHTS = list(__import__("struct").unpack("<%df" % (COLS * ROWS), TERRAIN_BIN))
ORIGIN_X, ORIGIN_Z, CELL = -768.0, -384.0, 3.0

def terrain_y(x, z):
    fx = max(0.0, min(COLS - 1.001, (x - ORIGIN_X) / CELL))
    fz = max(0.0, min(ROWS - 1.001, (z - ORIGIN_Z) / CELL))
    ix, iz = int(fx), int(fz)
    tx, tz = fx - ix, fz - iz
    h00 = HEIGHTS[iz * COLS + ix]; h10 = HEIGHTS[iz * COLS + ix + 1]
    h01 = HEIGHTS[(iz + 1) * COLS + ix]; h11 = HEIGHTS[(iz + 1) * COLS + ix + 1]
    return (h00 * (1 - tx) + h10 * tx) * (1 - tz) + (h01 * (1 - tx) + h11 * tx) * tz

def seg_dist(px, pz, ax, az, bx, bz):
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / L2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))

def polyline_dist(x, z, pts):
    return min(seg_dist(x, z, *pts[i], *pts[i + 1]) for i in range(len(pts) - 1))

def get_gold_points():
    return [(float(p["x"]), float(p["z"])) for p in WORLD["routes"]["gold"]["points"]]

GOLD = get_gold_points()
SPAWNS = [(float(v[0]), float(v[1])) for v in WORLD["spawns"].values()]
TREES = [(float(t["x"]), float(t["z"])) for t in WORLD["trees"]]
WOOD = [(float(p["x"]), float(p["z"])) for p in WORLD["woodPickups"]]
FIRE = (float(WORLD["fires"][0]["x"]), float(WORLD["fires"][0]["z"]))
FIGURES = [(-692.0, 195.0), (-686.0, 198.0), (-693.04, 194.01)]

def clearances(x, z):
    return {
        "gold": polyline_dist(x, z, GOLD),
        "fire": math.hypot(x - FIRE[0], z - FIRE[1]),
        "spawn": min(math.hypot(x - sx, z - sz) for sx, sz in SPAWNS),
        "tree": min(math.hypot(x - tx, z - tz) for tx, tz in TREES),
        "wood": min(math.hypot(x - wx, z - wz) for wx, wz in WOOD),
        "figure": min(math.hypot(x - fx, z - fz) for fx, fz in FIGURES),
    }

def valid_rock(x, z):
    c = clearances(x, z)
    return (c["gold"] >= 4.2 and c["fire"] >= 8.5 and c["spawn"] >= 4.5 and c["tree"] >= 2.2
            and c["wood"] >= 2.4 and c["figure"] >= 2.5)

ROCK_TONES = [
    {"tint": [0.029557, 0.03434, 0.042311], "tint_strength": 0.66, "rock_amount": 1.0, "normal_strength": 0.72, "roughness_scale": 1.0},
    {"tint": [0.107023, 0.097587, 0.088656], "tint_strength": 0.548, "rock_amount": 1.0, "normal_strength": 0.72, "roughness_scale": 1.0},
    {"tint": [0.371238, 0.417885, 0.445201], "tint_strength": 0.38, "rock_amount": 1.0, "normal_strength": 0.72, "roughness_scale": 1.0},
]

# 已由旧 FabScene 清单与真实地形净空核验过的 4 个 A-B 锚点，再补充 2 个 A 起点前方/B 火场外侧锚点（逐一校验净空）。
ANCHORS = [
    ("AB_FabOutcrop_01", -640.65, 178.50, 25.0),
    ("AB_FabOutcrop_02", -628.51, 149.70, 145.0),
    ("AB_FabOutcrop_03", -607.66, 114.40, 260.0),
    ("AB_FabOutcrop_04", -586.52, 118.49, 80.0),
]
# search a couple of foreground anchors on both sides of the A->B gold route (first leg)
for side in (1.0, -1.0):
    idx = 1
    ax, az = GOLD[idx]; bx, bz = GOLD[idx + 1]
    dx, dz = bx - ax, bz - az
    L = math.hypot(dx, dz) or 1.0
    nx, nz = -dz / L, dx / L
    for lateral in (6.5, 8.0, 5.5):
        cx, cz = ax + (bx - ax) * 0.35 + nx * side * lateral, az + (bz - az) * 0.35 + nz * side * lateral
        if valid_rock(cx, cz) and all(math.hypot(cx - ox, cz - oz) > 14.0 for _, ox, oz, _ in ANCHORS):
            ANCHORS.append(("AB_FabOutcrop_0%d" % (5 if side > 0 else 6), round(cx, 2), round(cz, 2), 10.0 if side > 0 else 190.0))
            break
# one extra B-fire outer outcrop at 10-13.5m, clear of route/pickups/wood/figures
for radius in (11.5, 12.5, 10.5, 13.5):
    found = False
    for deg in range(0, 360, 15):
        a = math.radians(deg)
        cx, cz = FIRE[0] + math.cos(a) * radius, FIRE[1] + math.sin(a) * radius
        if clearances(cx, cz)["gold"] < 5.0 or clearances(cx, cz)["wood"] < 3.0:
            continue
        if valid_rock(cx, cz) and all(math.hypot(cx - ox, cz - oz) > 14.0 for _, ox, oz, _ in ANCHORS):
            ANCHORS.append(("AB_FabOutcrop_07", round(cx, 2), round(cz, 2), round(deg + 35.0, 1)))
            found = True
            break
    if found:
        break

# Object path, fallback triangles and scale for a 4.5 m rock.
MESHES = [('/Game/MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1', 4316, 3.9), ('/Game/MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1', 4434, 2.42)]
MAT = "/Game/Chaoge/SurfaceNext/Materials/M_ChaogeStrata.M_ChaogeStrata"
rng = random.Random(20261222)
rocks = []
for gi, (gid, cx, cz, yaw) in enumerate(ANCHORS):
    hero_mesh = MESHES[gi % 2]
    pieces = [
        # dx, dz, scale, sink_cm, collision, yaw_offset, mesh_idx
        (0.0, 0.0, 0.56 if gi < 4 else 0.44, 12.0, True, 0.0, gi % 2),
        (-1.55 if gi % 2 == 0 else 1.55, 0.75, 0.36, 16.0, True, 74.0, (gi + 1) % 2),
        (1.35 if gi % 2 == 0 else -1.35, -0.95, 0.30, 20.0, False, 143.0, gi % 2),
    ]
    for pi, (dx, dz, sc, sink, col, yaw_off, mi) in enumerate(pieces):
        x = cx + dx + rng.uniform(-0.15, 0.15)
        z = cz + dz + rng.uniform(-0.15, 0.15)
        if not valid_rock(x, z):
            # fall back to group center if a secondary piece clips a rule
            x, z = cx, cz
        mesh_path, tris, size_factor = MESHES[mi]
        tone = ROCK_TONES[(gi + pi) % len(ROCK_TONES)]
        spec = {
            "id": "%s_%d" % (gid, pi),
            "mesh": mesh_path,
            "material": MAT,
            "x": round(x, 3), "z": round(z, 3),
            "yaw": round((yaw + yaw_off + rng.uniform(-18, 18)) % 360, 2),
            "scale": round(round(sc * rng.uniform(0.95, 1.05), 3) * size_factor, 3),
            "scale_x": 1.0, "scale_y": 1.0, "scale_z": round(rng.uniform(0.90, 1.12), 2),
            "sink_cm": sink + 14.0,
            "cull_cm": 15000,
            "collision": True,
            "cast_shadow": True,
            "triangles": tris,
            **tone,
        }
        rocks.append(spec)

campfire = {
    "fireIndex": 0,
    "system": "/Game/Vefects/Free_Fire/Shared/Particles/NS_Fire_Small_Simple.NS_Fire_Small_Simple",
    "sound": "/Game/Vefects/Free_Fire/Shared/Audio/SFX_FireSmall_L.SFX_FireSmall_L",
    "scale": 1.10,
    "offset_cm": [0.0, 0.0, 16.0],
    "active_radius_cm": 9000.0,
    "sound_volume": 0.55,
    "suppress_legacy_fire0": True,
}
config = {
    "schema": 1,
    "pass": "FAB_PASS01",
    "generated_by": "Tools/FabPass01/build_fab_pass01.py",
    "truth": {
        "perfect_fire_listing": "d2136c01-8d35-403f-a637-146e8173bdb3",
        "rock_mesh_note": "封闭的 Megascans Beach Boulder 扫描岩体，按厘米包围盒定标。",
        "collision_note": "角色与镜头使用自带凸包。"
    },
    "campfire_vfx": campfire,
    "rocks": rocks,
    "foliage": [],
}
# ---- offline validation ----
errors = []
if len(rocks) > 18: errors.append("too many rock instances")
if sum(r["triangles"] for r in rocks) > 260000: errors.append("rock LOD0 triangle budget exceeded")
for r in rocks:
    c = clearances(r["x"], r["z"])
    if c["gold"] < 4.0 or c["fire"] < 8.0 or c["spawn"] < 4.0 or c["tree"] < 2.0 or c["wood"] < 2.0:
        errors.append("clearance %s %s" % (r["id"], c))
if errors:
    print("ERRORS:", errors); sys.exit(1)
out = ROOT / "Content/Data/chaoge-fab-pass01.json"
out.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", out, "rocks", len(rocks), "rock_tris", sum(r["triangles"] for r in rocks),
      "collision", sum(1 for r in rocks if r["collision"]),
      "groups", len(ANCHORS), "size", out.stat().st_size)
for gid, cx, cz, yaw in ANCHORS:
    print(" anchor", gid, cx, cz, "y", round(terrain_y(cx, cz), 2), "clear", {k: round(v, 1) for k, v in clearances(cx, cz).items()})
