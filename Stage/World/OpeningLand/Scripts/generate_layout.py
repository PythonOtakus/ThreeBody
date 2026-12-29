#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the OpeningLand rock/pebble layout, C++ data table and manifests.

Offline only: reads existing project data and the DarkRuinsSample source subset,
never modifies Content/Source/Config/Tools.  Outputs (inside Stage/World/OpeningLand):
  Source/OpeningLandRocks.inl       pure-data include (no UCLASS/UPROPERTY/static UObject)
  Data/layout_plan.json             human/audit friendly placements
  Data/assets_manifest.json         mesh copy + relay MI plan with SHA-256
  Data/layout_stats.json            counts, budgets, clearance summary
The C++ runtime normalises each scanned mesh by UStaticMesh::GetBounds() so the
plan uses guaranteed MaxRadius / target Height budgets and never trusts native
mesh units.  See Source/ThreeBodyLandscape.cpp for the runtime implementation.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import random

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[4]
STAGE = pathlib.Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "Stage/Fab/DarkRuinsSample/Content"
WORLD_PATH = ROOT / "Content/Data/chaoge-world.json"
TERRAIN_PATH = ROOT / "Content/Data/chaoge-terrain.bin"
SRC_TERRITORY = ROOT / "Source/ThreeBody/ThreeBodyLandscape.cpp"

TONES = ["Buff", "Cold", "Dark"]
TONE_INDEX = {name: i for i, name in enumerate(TONES)}

# ---------------------------------------------------------------------------
# Asset manifest (idx order is part of the generated .inl ABI).
# Existing project assets are reused byte-for-byte; new copies are additive.
# ---------------------------------------------------------------------------
ASSET_DEFS = [
    dict(id="quarry_cliff", existing=True, mesh="/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1", relay="/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart", rel="MS/3D/Quarry_Cliff_ubhubhyda/Smart/SM_ubhubhyda_Smart_N1.uasset", relay_rel="MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart.uasset", role="cliff buttress / near wall chunk", approx_tris=4615),
    dict(id="cracked_cliff", existing=True, mesh="/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1", relay="/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa", rel="MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/SM_Cracked_Nordic_Beach_Cliff_ulypfbkqa_01_N1.uasset", relay_rel="MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa.uasset", role="fractured slab / low ledge", approx_tris=5574),
    dict(id="rock_a", existing=True, mesh="/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1", relay="/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw", rel="MS/3D/Nordic_Beach_Rock_vgjjbfvmw/SM_Nordic_Beach_Rock_vgjjbfvmw_01_N1.uasset", relay_rel="MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw.uasset", role="cobble / pebble scan A", approx_tris=446),
    dict(id="rock_b", existing=True, mesh="/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1", relay="/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw", rel="MS/3D/Nordic_Beach_Rock_vgjicivmw/SM_Nordic_Beach_Rock_vgjicivmw_01_N1.uasset", relay_rel="MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw.uasset", role="cobble / pebble scan B", approx_tris=490),
    dict(id="iceland_assembly", existing=False, mesh="/Game/MS/3D/Icelandic_Rock_Assembly_tdbmcflda/SM_Icelandic_Rock_Assembly_tdbmcflda_N1", relay="/Game/MS/3D/Icelandic_Rock_Assembly_tdbmcflda/MI_Icelandic_Rock_Assembly_tdbmcflda", rel="MS/3D/Icelandic_Rock_Assembly_tdbmcflda/SM_Icelandic_Rock_Assembly_tdbmcflda_N1.uasset", relay_rel="MS/3D/Icelandic_Rock_Assembly_tdbmcflda/MI_Icelandic_Rock_Assembly_tdbmcflda.uasset", role="wind-eroded clustered rock assembly", approx_tris=None),
    dict(id="iceland_plates", existing=False, mesh="/Game/MS/3D/Icelandic_Rock_Plates_skxfS/SM_Icelandic_Rock_Plates_skxfS_N1", relay="/Game/MS/3D/Icelandic_Rock_Plates_skxfS/MI_Icelandic_Rock_Plates_skxfS", rel="MS/3D/Icelandic_Rock_Plates_skxfS/SM_Icelandic_Rock_Plates_skxfS_N1.uasset", relay_rel="MS/3D/Icelandic_Rock_Plates_skxfS/MI_Icelandic_Rock_Plates_skxfS.uasset", role="layered wind-eroded plates / bench", approx_tris=None),
    dict(id="boulder_a", existing=False, mesh="/Game/MS/3D/Beach_Boulder_ukopeijs/SM_Beach_Boulder_ukopeijs_01_N1", relay="/Game/MS/3D/Beach_Boulder_ukopeijs/MI_Beach_Boulder_ukopeijs", rel="MS/3D/Beach_Boulder_ukopeijs/SM_Beach_Boulder_ukopeijs_01_N1.uasset", relay_rel="MS/3D/Beach_Boulder_ukopeijs/MI_Beach_Boulder_ukopeijs.uasset", role="medium half-buried boulder A", approx_tris=None),
    dict(id="boulder_b", existing=False, mesh="/Game/MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1", relay="/Game/MS/3D/Beach_Boulder_ukopeess/MI_Beach_Boulder_ukopeess", rel="MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1.uasset", relay_rel="MS/3D/Beach_Boulder_ukopeess/MI_Beach_Boulder_ukopeess.uasset", role="medium half-buried boulder B", approx_tris=None),
    dict(id="boulder_c", existing=False, mesh="/Game/MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1", relay="/Game/MS/3D/Beach_Boulder_uisjbbis/MI_Beach_Boulder_uisjbbis", rel="MS/3D/Beach_Boulder_uisjbbis/SM_Beach_Boulder_uisjbbis_01_N1.uasset", relay_rel="MS/3D/Beach_Boulder_uisjbbis/MI_Beach_Boulder_uisjbbis.uasset", role="medium half-buried boulder C", approx_tris=None),
    dict(id="pebble_c", existing=False, mesh="/Game/MS/3D/Beach_Rock_wenobjws/SM_Beach_Rock_wenobjws_01_N1", relay="/Game/MS/3D/Beach_Rock_wenobjws/MI_Beach_Rock_wenobjws", rel="MS/3D/Beach_Rock_wenobjws/SM_Beach_Rock_wenobjws_01_N1.uasset", relay_rel="MS/3D/Beach_Rock_wenobjws/MI_Beach_Rock_wenobjws.uasset", role="small cobble / pebble scan C", approx_tris=None),
    dict(id="pebble_d", existing=False, mesh="/Game/MS/3D/Nordic_Beach_Rock_uknnfet/SM_Nordic_Beach_Rock_uknnfet_02_N1", relay="/Game/MS/3D/Nordic_Beach_Rock_uknnfet/MI_Nordic_Beach_Rock_uknnfet_01", rel="MS/3D/Nordic_Beach_Rock_uknnfet/SM_Nordic_Beach_Rock_uknnfet_02_N1.uasset", relay_rel="MS/3D/Nordic_Beach_Rock_uknnfet/MI_Nordic_Beach_Rock_uknnfet_01.uasset", role="small cobble / pebble scan D", approx_tris=None),
    dict(id="quarry_ridge", existing=False, mesh="/Game/MS/3D/Quarry_Cliff_ubjuddqda/Smart/SM_ubjuddqda_Smart_00_N1", relay="/Game/MS/3D/Quarry_Cliff_ubjuddqda/Smart/MI_ubjuddqda_Smart", rel="MS/3D/Quarry_Cliff_ubjuddqda/Smart/SM_ubjuddqda_Smart_00_N1.uasset", relay_rel="MS/3D/Quarry_Cliff_ubjuddqda/Smart/MI_ubjuddqda_Smart.uasset", role="broken ridge / upper wall clast", approx_tris=None),
    dict(id="coastal_cliff", existing=False, mesh="/Game/MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/SM_Huge_Nordic_Coastal_Cliff_venrdcgga_03_N1", relay="/Game/MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/MI_Huge_Nordic_Coastal_Cliff_venrdcgga_01", rel="MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/SM_Huge_Nordic_Coastal_Cliff_venrdcgga_03_N1.uasset", relay_rel="MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/MI_Huge_Nordic_Coastal_Cliff_venrdcgga_01.uasset", role="large coastal cliff block (wall buttress)", approx_tris=None),
]
ASSET_IDX = {a["id"]: i for i, a in enumerate(ASSET_DEFS)}
RELAY_DEFAULT_TONE = {
    "iceland_assembly": "Cold", "iceland_plates": "Buff", "boulder_a": "Buff", "boulder_b": "Cold",
    "boulder_c": "Buff", "pebble_c": "Buff", "pebble_d": "Cold", "quarry_ridge": "Cold", "coastal_cliff": "Cold",
}

# ---------------------------------------------------------------------------
# Load real project data
# ---------------------------------------------------------------------------
WORLD = json.loads(WORLD_PATH.read_text(encoding="utf-8"))
import struct  # noqa: E402

COLS, ROWS = 513, 257
HEIGHTS = struct.unpack("<%df" % (COLS * ROWS), TERRAIN_PATH.read_bytes())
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
    if tx + tz <= 1.0:
        return h00 + (h10 - h00) * tx + (h01 - h00) * tz
    return h11 + (h01 - h11) * (1.0 - tx) + (h10 - h11) * (1.0 - tz)


def slope_at(x: float, z: float) -> float:
    e = 1.5
    return math.hypot((terrain_y(x + e, z) - terrain_y(x - e, z)) / (2 * e),
                      (terrain_y(x, z + e) - terrain_y(x, z - e)) / (2 * e))


def seg_dist(px: float, pz: float, ax: float, az: float, bx: float, bz: float) -> float:
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


GOLD_POINTS = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"]["gold"]["points"]]
ALL_ROUTE_POLYS = [[(float(p["x"]), float(p["z"])) for p in r["points"]]
                   for r in WORLD["routes"].values()]
NUMPREFIX = 4


def poly_dist(x: float, z: float, pts) -> float:
    return min(seg_dist(x, z, *pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def route_dist(x: float, z: float) -> float:
    return min(poly_dist(x, z, pts) for pts in ALL_ROUTE_POLYS)


def sample_gold(s: float):
    acc = 0.0
    for i in range(NUMPREFIX):
        ax, az = GOLD_POINTS[i]
        bx, bz = GOLD_POINTS[i + 1]
        dx, dz = bx - ax, bz - az
        L = math.hypot(dx, dz)
        if s <= acc + L or i == NUMPREFIX - 1:
            t = max(0.0, min(1.0, (s - acc) / L))
            return ax + dx * t, az + dz * t, dx / L, dz / L
        acc += L
    return GOLD_POINTS[0][0], GOLD_POINTS[0][1], 1.0, 0.0


PREFIX_LEN = sum(math.hypot(GOLD_POINTS[i + 1][0] - GOLD_POINTS[i][0], GOLD_POINTS[i + 1][1] - GOLD_POINTS[i][1])
                 for i in range(NUMPREFIX))
TRAIL_S0, TRAIL_S1 = 10.0, max(40.0, PREFIX_LEN - 12.0)


def nearest_gold(x: float, z: float):
    best = (1e18, 0.0, 0.0)
    acc = 0.0
    for i in range(NUMPREFIX):
        ax, az = GOLD_POINTS[i]
        bx, bz = GOLD_POINTS[i + 1]
        dx, dz = bx - ax, bz - az
        L = math.hypot(dx, dz)
        u = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / (L * L)))
        px, pz = ax + dx * u, az + dz * u
        ex, ez = x - px, z - pz
        d = math.hypot(ex, ez)
        if d < best[0]:
            best = (d, acc + L * u, ex * (-dz / L) + ez * (dx / L))
        acc += L
    return best


def trail_lat(s: float) -> float:
    return -2.74 + 0.12 * math.sin(s * 0.055 + 0.7) + 0.05 * math.sin(s * 0.17)


def trail_lat_follower(s: float) -> float:
    return -1.90 + 0.10 * math.sin(s * 0.066 + 2.1) + 0.045 * math.sin(s * 0.21 + 0.3)


def distance_to_trail(x: float, z: float) -> float:
    d, s, lat = nearest_gold(x, z)
    if s < TRAIL_S0 - 1.5 or s > TRAIL_S1 + 1.5:
        return 99.0
    return min(abs(lat - trail_lat(s)), abs(lat - trail_lat_follower(s)))


def lake_q(lake: dict, x: float, z: float) -> float:
    dx, dz = x - float(lake["x"]), z - float(lake["z"])
    c, s = math.cos(float(lake["rot"])), math.sin(float(lake["rot"]))
    u = (dx * c - dz * s) / float(lake["rx"])
    v = (dx * s + dz * c) / float(lake["rz"])
    a = math.atan2(v, u)
    r = math.hypot(u, v)
    wob = (1.0 + 0.085 * math.sin(3 * a + 0.7 + float(lake["x"]) * 0.01)
           + 0.045 * math.sin(5 * a + 1.9) + 0.028 * math.sin(2 * a - 0.6))
    return r / wob


def is_dry_land(x: float, z: float, margin: float) -> bool:
    h = terrain_y(x, z)
    for key in ("hot", "soak"):
        lk = WORLD["lakes"][key]
        if lake_q(lk, x, z) < margin and h < float(lk["y"]) + 0.35:
            return False
    return True


def build_cairns():
    out = []
    for route_idx, key in ((0, "gold"), (2, "altRidge"), (3, "altPatrol")):
        pts = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"][key]["points"]]
        end = min(24, len(pts)) if route_idx == 0 else len(pts)
        for j in range(1, end):
            px, pz = pts[j - 1]
            cx, cz = pts[j]
            nx, nz = pts[min(len(pts) - 1, j + 1)]
            tx, tz = nx - px, nz - pz
            tl = math.hypot(tx, tz)
            if tl < 0.01:
                continue
            tx, tz = tx / tl, tz / tl
            s = (1.0 if (j % 2) else -1.0) * 2.4
            x, z = cx - tz * s, cz + tx * s
            out.append((x, z, route_idx, j))
    return out


CAIRNS = build_cairns()
TREES = [(float(t["x"]), float(t["z"]), float(t["collideRadius"])) for t in WORLD["trees"]]
WOOD = [(float(t["x"]), float(t["z"])) for t in WORLD["woodPickups"]]
SCROLLS = [(float(t["x"]), float(t["z"])) for t in WORLD["scrollPickups"]]
FIRES = [(float(t["x"]), float(t["z"])) for t in WORLD["fires"]]
BOULDERS = [(float(b["x"]), float(b["z"]), float(b["radius"])) for b in WORLD["boulders"]]
SPAWNS = [(float(p[0]), float(p[1])) for p in WORLD["spawns"].values()]
FIGS = [("Wenwang", -692.0, 195.0), ("Follower", -686.0, 198.0)]
BURN_PIT = (-503.0, 86.0)
ROUTE_MARGIN = 1.65   # beyond visual route band (1.25 m) + margin
TRAIL_MARGIN = 0.62   # beyond decal band half-width 0.42 m + max footprint ink


def clearance_errors(x: float, z: float, r: float, is_pebble: bool) -> list[str]:
    errs = []
    if not (ORIGIN_X + 8 <= x <= 760 and ORIGIN_Z + 8 <= z <= 376):
        errs.append("world_bounds")
    if not is_dry_land(x, z, 1.06):
        errs.append("lake")
    rd = route_dist(x, z)
    route_clear = 1.55 if is_pebble else ROUTE_MARGIN
    if rd < r + route_clear:
        errs.append("route(%.2f<%.2f)" % (rd, r + route_clear))
    dt = distance_to_trail(x, z)
    if dt < r + TRAIL_MARGIN:
        errs.append("trail(%.2f<%.2f)" % (dt, r + TRAIL_MARGIN))
    # Spawns (all regions; strongest pad at A).
    for i, (sx, sz) in enumerate(SPAWNS):
        pad = (3.0 if is_pebble else 4.4) if i == 0 else (1.8 if is_pebble else 2.6)
        if math.hypot(x - sx, z - sz) < r + pad:
            errs.append("spawn%d" % i)
    for name, fx, fz in FIGS:
        pad = 1.15 if is_pebble else 2.0
        if math.hypot(x - fx, z - fz) < r + pad:
            errs.append("figure_" + name)
    for tx, tz, tr in TREES:
        pad = 0.45 if is_pebble else 0.9
        if math.hypot(x - tx, z - tz) < r + tr + pad:
            errs.append("tree")
    for px, pz in WOOD + SCROLLS:
        pad = 0.45 if is_pebble else 0.9
        if math.hypot(x - px, z - pz) < r + pad:
            errs.append("pickup")
    for fx, fz in FIRES:
        pad = 1.0 if is_pebble else 2.4
        if math.hypot(x - fx, z - fz) < r + pad:
            errs.append("fire")
    if math.hypot(x - BURN_PIT[0], z - BURN_PIT[1]) < r + (5.5 if is_pebble else 7.5):
        errs.append("burn_pit")
    for cx, cz, _, _ in CAIRNS:
        pad = 0.6 if is_pebble else 1.1
        if math.hypot(x - cx, z - cz) < r + pad:
            errs.append("cairn")
    for bx, bz, br in BOULDERS:
        pad = 0.25 if is_pebble else 0.65
        if math.hypot(x - bx, z - bz) < r + br * 1.08 + pad:
            errs.append("legacy_boulder")
    return errs


# ---------------------------------------------------------------------------
# Hero rock sites.  S/lat are along the gold prefix (lat + = right of travel).
# Wall-face sites use absolute (x,z) and are validated identically.
# Height = target top height above lowest footprint ground (C++ normalises by
# mesh Z extent), MaxRadius = hard horizontal bound from mesh bounds cap.
# ---------------------------------------------------------------------------
HERO_SITES = [
    # id, coord_kind, key1, key2, asset, height, radius, sink, tone, yaw, shadow, footprint_scale
    # --- A foreground / open slope, right of travel: small believable clusters, corridor clean ---
    ("fg_R_boulder", "SL", 17.5, 5.4, "boulder_a", 0.62, 0.72, 0.18, "Buff", 24, 1, 0.60),
    ("fg_R_assembly", "SL", 25.0, 7.3, "iceland_assembly", 1.15, 1.75, 0.26, "Cold", -38, 1, 0.62),
    ("fg_R_slab", "SL", 34.5, 5.7, "cracked_cliff", 0.42, 1.25, 0.24, "Buff", 108, 1, 0.58),
    ("fg_R_boulderB", "SL", 44.0, 6.5, "boulder_b", 0.78, 0.95, 0.24, "Cold", 188, 1, 0.60),
    # --- Left side starts after the box/Wenwang tableau, S >= 58 ---
    ("fg_L_plates", "SL", 60.0, -7.2, "iceland_plates", 0.95, 1.65, 0.26, "Buff", -22, 1, 0.60),
    ("fg_L_assembly", "SL", 76.0, -6.8, "iceland_assembly", 1.35, 2.0, 0.28, "Cold", 72, 1, 0.62),
    ("fg_L_boulderB", "SL", 89.0, -8.4, "boulder_b", 0.95, 1.12, 0.25, "Buff", 212, 1, 0.60),
    # --- Wall-foot right-side clusters (S 65-150) ---
    ("wf_R_boulderC", "SL", 70.0, 5.9, "boulder_c", 0.86, 1.05, 0.25, "Cold", 312, 1, 0.60),
    ("wf_R_plates", "SL", 82.0, 6.5, "iceland_plates", 1.55, 2.25, 0.30, "Buff", 42, 1, 0.62),
    ("wf_R_boulderA", "SL", 95.0, 7.1, "boulder_a", 1.42, 1.65, 0.26, "Cold", 125, 1, 0.58),
    # --- Visible wall face & upper wall banding: breaks the smooth bright slope ---
    ("wall_slab_low", "XY", -636.0, 169.0, "iceland_plates", 2.4, 2.6, 0.26, "Cold", 82, 0, 0.62),
    ("wall_coastal_mid", "XY", -632.0, 173.0, "coastal_cliff", 6.0, 5.5, 0.24, "Cold", 104, 0, 0.58),
    ("wall_buttress_mid", "XY", -642.0, 180.0, "quarry_cliff", 5.2, 5.2, 0.24, "Cold", 35, 0, 0.58),
    ("wall_assembly_mid", "XY", -636.0, 184.0, "iceland_assembly", 4.4, 5.2, 0.26, "Buff", 158, 0, 0.58),
    ("wall_plates_high", "XY", -646.0, 192.0, "iceland_plates", 4.8, 5.8, 0.25, "Cold", 14, 0, 0.58),
    ("wall_ridge_east", "XY", -628.0, 176.0, "quarry_ridge", 4.5, 4.0, 0.26, "Cold", 288, 0, 0.60),
    ("wall_slab_high", "XY", -651.0, 193.0, "cracked_cliff", 2.8, 3.8, 0.26, "Buff", 56, 0, 0.60),
    ("wall_dark_slit", "XY", -636.0, 162.0, "cracked_cliff", 2.2, 3.0, 0.26, "Dark", 142, 0, 0.62),
    ("wall_east_ridge", "XY", -634.0, 192.0, "quarry_ridge", 3.8, 4.4, 0.26, "Cold", 62, 0, 0.62),
    ("wall_east_assembly", "XY", -642.0, 200.0, "iceland_assembly", 3.6, 4.6, 0.28, "Buff", 310, 0, 0.62),
    ("wall_east_plates", "XY", -650.0, 208.0, "iceland_plates", 3.4, 4.4, 0.26, "Cold", 18, 0, 0.62),
    # --- Wall-foot right side (S 108-250), irregular rhythm, no even row ---
    ("wf_R_boulderB", "SL", 108.0, 5.9, "boulder_b", 1.20, 1.42, 0.25, "Buff", 208, 1, 0.58),
    ("wf_R_assembly", "SL", 122.5, 6.9, "iceland_assembly", 2.0, 2.85, 0.30, "Cold", 302, 1, 0.60),
    ("wf_R_slab", "SL", 138.0, 5.7, "cracked_cliff", 0.64, 1.85, 0.28, "Dark", 58, 1, 0.58),
    ("wf_R_boulderC", "SL", 150.5, 6.6, "boulder_c", 1.28, 1.5, 0.26, "Cold", 154, 1, 0.58),
    ("wf_R_plates", "SL", 165.0, 7.4, "iceland_plates", 1.62, 2.35, 0.30, "Buff", 246, 1, 0.60),
    ("wf_R_boulderA", "SL", 182.0, 5.9, "boulder_a", 1.0, 1.2, 0.25, "Cold", 18, 0, 0.58),
    ("wf_R_assembly", "SL", 198.0, 7.8, "iceland_assembly", 2.2, 3.0, 0.30, "Cold", 82, 0, 0.60),
    ("wf_R_slab", "SL", 214.0, 6.0, "cracked_cliff", 0.52, 1.72, 0.28, "Buff", 132, 0, 0.58),
    ("wf_R_boulderB", "SL", 232.0, 6.5, "boulder_b", 1.08, 1.36, 0.26, "Buff", 266, 0, 0.58),
    ("wf_R_plates", "SL", 248.0, 6.1, "iceland_plates", 1.45, 2.15, 0.30, "Cold", 334, 0, 0.60),
    # --- Left side canyon benches (S 108-248) ---
    ("wf_L_boulderA", "SL", 108.0, -7.0, "boulder_a", 1.10, 1.30, 0.26, "Cold", 62, 1, 0.58),
    ("wf_L_assembly", "SL", 126.0, -8.6, "iceland_assembly", 1.85, 2.6, 0.30, "Buff", 142, 1, 0.60),
    ("wf_L_slab", "SL", 146.0, -6.8, "cracked_cliff", 0.56, 1.8, 0.28, "Buff", 252, 1, 0.58),
    ("wf_L_plates", "SL", 166.0, -7.4, "iceland_plates", 1.5, 2.3, 0.30, "Cold", 32, 0, 0.60),
    ("wf_L_boulderB", "SL", 186.0, -6.5, "boulder_b", 0.92, 1.15, 0.25, "Buff", 298, 0, 0.58),
    ("wf_L_boulderC", "SL", 207.0, -8.0, "boulder_c", 1.22, 1.46, 0.26, "Cold", 102, 0, 0.58),
    ("wf_L_assembly", "SL", 223.0, -8.6, "iceland_assembly", 1.65, 2.4, 0.30, "Buff", 220, 0, 0.60),
    ("wf_L_slab", "SL", 246.0, -7.0, "cracked_cliff", 0.48, 1.7, 0.28, "Dark", 16, 0, 0.58),
]


def compute_trail_phase_plan():
    """Pick, per trail/segment, a texture phase so both decal end caps fall in blank mask gaps.

    The 16 m mask tile is periodic.  Texture-space distance from each end cap to the
    nearest inked mask row (alpha > 0.035) is maximised, so the straight decal caps at
    route vertices never slice a footprint and never need overlapping decals.
    """
    tile = 16.0
    rows = 2048
    seg_len, seg_start, acc = [], [], 0.0
    for i in range(NUMPREFIX):
        ax, az = GOLD_POINTS[i]
        bx, bz = GOLD_POINTS[i + 1]
        L = math.hypot(bx - ax, bz - az)
        seg_start.append(acc)
        seg_len.append(L)
        acc += L
    plan = {}
    for trail in ("Leader", "Follower"):
        png = STAGE / "Textures" / ("T_OpeningLand_Footprint_%s.png" % trail)
        if not png.exists():
            raise SystemExit("missing %s; run generate_footprint_masks.py before generate_layout.py" % png)
        arr = np.asarray(Image.open(png).convert("L"), dtype=np.float32) / 255.0
        if arr.shape != (rows, 512):
            raise SystemExit("unexpected footprint mask shape %s for %s" % (arr.shape, png))
        ink_rows = np.nonzero((arr > 0.035).any(axis=1))[0]
        ink_v = (ink_rows.astype(np.float64) + 0.5) / rows * tile

        def clearance(vm: float) -> float:
            d = np.abs(ink_v - (vm % tile))
            d = np.minimum(d, tile - d)
            return float(d.min())

        phases, clearances = [], []
        for seg in range(4):
            cut0 = max(10.0, seg_start[seg])
            cut1 = min(acc - 12.0, seg_start[seg] + seg_len[seg])
            if cut1 - cut0 < 0.5:
                continue
            span = cut1 - cut0
            best_score, best_phi = -1.0, 0.0
            for phi in np.arange(0.0, tile, 0.002):
                score = min(clearance(float(phi)), clearance(float(phi + span)))
                if score > best_score:
                    best_score, best_phi = score, float(phi)
            if best_score < 0.06:
                raise SystemExit("no clear decal phase for %s segment %d (best %.3f m)" % (trail, seg, best_score))
            phases.append(round(best_phi, 4))
            clearances.append(round(best_score, 4))
        plan[trail] = {"phase_m": phases, "endpoint_ink_clearance_m": clearances}
    return plan


def site_xy(kind: str, a: float, b: float):
    if kind == "SL":
        px, pz, tx, tz = sample_gold(a)
        nx, nz = -tz, tx
        return px + nx * b, pz + nz * b
    return a, b


def main() -> int:
    # ---- assets manifest ----
    manifest = {"schema": 1, "generator": "Scripts/generate_layout.py", "source_root": "Stage/Fab/DarkRuinsSample/Content",
                "license_note": "Dark Ruins Megascans Sample (Quixel, personal licence; subset already in project) + existing project Content/MS and 2K PBR; no engine/sample master materials copied.",
                "new_mesh_bytes": 0, "new_texture_assets": 0, "assets": []}
    for idx, ad in enumerate(ASSET_DEFS):
        if ad["existing"]:
            disk = ROOT / "Content" / ad["rel"]
            origin = SAMPLE / ad["rel"]
        else:
            disk = SAMPLE / ad["rel"]
            origin = SAMPLE / ad["rel"]
        if not disk.exists():
            raise SystemExit("missing mesh source: %s" % disk)
        b = disk.read_bytes()
        refs = b.count(ad["relay"].encode("ascii"))
        if not ad["existing"] and refs == 0:
            raise SystemExit("relay path not referenced by mesh package: %s" % ad["mesh"])
        item = {
            "idx": idx, "id": ad["id"], "existing_in_project": bool(ad["existing"]),
            "mesh": ad["mesh"], "relay_mi": ad["relay"], "role": ad["role"],
            "sample_origin": ad["rel"], "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(),
            "relay_default_tone": RELAY_DEFAULT_TONE.get(ad["id"]),
            "approx_tris_from_prior_audit": ad["approx_tris"],
            "destination": "Content/" + ad["rel"],
            "relay_mi_destination": "Content/" + ad["relay_rel"] if not ad["existing"] else "(already in project; untouched)",
            "relay_mi_asset": ("/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_%s" % RELAY_DEFAULT_TONE.get(ad["id"], "Buff")) if not ad["existing"] else None,
        }
        if not ad["existing"]:
            manifest["new_mesh_bytes"] += len(b)
        manifest["assets"].append(item)

    # ---- hero sites ----
    hero = []
    errors = []
    for (sid, kind, k1, k2, asset, h, rad, sink, tone, yaw, shadow, fp) in HERO_SITES:
        x, z = site_xy(kind, k1, k2)
        ce = clearance_errors(x, z, rad, False)
        if ce:
            errors.append("%s @(%.1f,%.1f) r=%.2f: %s" % (sid, x, z, rad, ",".join(ce)))
        g = terrain_y(x, z)
        r = rad * fp
        gs = []
        for k in range(8):
            a = 2 * math.pi * k / 8.0
            gs.append(terrain_y(x + math.cos(a) * r, z + math.sin(a) * r))
        gmin = min(min(gs), g)
        center_z = gmin + sink * h
        hero.append({
            "id": sid, "asset": asset, "asset_idx": ASSET_IDX[asset], "tone": tone, "tone_idx": TONE_INDEX[tone],
            "x": round(x, 3), "z": round(z, 3), "gold_s": round(nearest_gold(x, z)[1], 2) if kind == "SL" else None,
            "gold_lat": round(nearest_gold(x, z)[2], 2) if kind == "SL" else None,
            "route_dist_m": round(route_dist(x, z), 2), "terrain_y_m": round(g, 2), "slope": round(slope_at(x, z), 2),
            "yaw_deg": float(yaw), "height_m": h, "max_radius_m": rad, "sink_frac": sink,
            "footprint_scale": fp, "est_center_z_m": round(center_z, 2), "cast_shadow": bool(shadow),
            "screen_xy": None,
        })
    if errors:
        print("HERO SITE ERRORS:")
        for e in errors:
            print("  ", e)
        raise SystemExit(1)

    # ---- peek at existing pebble masks? no, layout only ----
    rng = random.Random(0x0BE71A4)
    pebbles = []
    pebble_assets = ["rock_a", "rock_b", "pebble_c", "pebble_d"]
    pebble_weights = [0.34, 0.30, 0.20, 0.16]
    tone_weights = [("Buff", 0.44), ("Cold", 0.40), ("Dark", 0.16)]

    def pick_weighted(items, weights):
        r = rng.random() * sum(weights)
        acc = 0.0
        for it, w in zip(items, weights):
            acc += w
            if r <= acc:
                return it
        return items[-1]

    def try_add_pebble(x, z, h, rad, sink, asset=None, tone=None):
        if asset is None:
            asset = pick_weighted(pebble_assets, pebble_weights)
        if tone is None:
            tr = rng.random()
            tone = "Buff" if tr < 0.44 else ("Cold" if tr < 0.84 else "Dark")
        ce = clearance_errors(x, z, rad, True)
        if ce:
            return False
        # Keep pebbles from stacking on each other.
        for p in pebbles:
            if math.hypot(x - p["x"], z - p["z"]) < 0.78 * (rad + p["max_radius_m"]):
                return False
        pebbles.append({
            "asset": asset, "asset_idx": ASSET_IDX[asset], "tone": tone, "tone_idx": TONE_INDEX[tone],
            "x": round(x, 3), "z": round(z, 3), "yaw_deg": round(rng.uniform(0.0, 360.0), 1),
            "height_m": round(h, 3), "max_radius_m": round(rad, 3), "sink_frac": round(sink, 3),
        })
        return True

    def add_apron(x, z, base_r, count, big_bias=False):
        # Wind-drift tail direction: downhill from local slope, deterministic fallback toward +Z.
        e = 1.2
        gx = (terrain_y(x + e, z) - terrain_y(x - e, z)) / (2 * e)
        gz = (terrain_y(x, z + e) - terrain_y(x, z - e)) / (2 * e)
        sl = math.hypot(gx, gz)
        if sl > 0.05:
            dx, dz = gx / sl, gz / sl
        else:
            a = rng.uniform(0.0, 2 * math.pi)
            dx, dz = math.cos(a), math.sin(a)
        px, pz = -dz, dx
        placed = 0
        for attempt in range(count * 5):
            if placed >= count:
                break
            u = rng.random()
            if u < 0.22:
                # one larger anchor cobble
                t = rng.uniform(-0.05, 0.15)
                lat = rng.uniform(-0.35, 0.35) * base_r
                h = min(0.30, rng.uniform(0.16, 0.30) * (1.12 if big_bias else 1.0))
                rad = min(0.36, max(0.20, h * 1.18))
            else:
                t = rng.uniform(-0.15, 0.95)
                lat = rng.uniform(-0.55, 0.55) * base_r * (0.45 + 0.55 * t)
                h = rng.uniform(0.055, 0.165)
                rad = max(0.065, h * 1.05)
            along = base_r * (0.72 + 1.25 * t)
            xx = x + dx * along + px * lat + rng.uniform(-0.10, 0.10)
            zz = z + dz * along + pz * lat + rng.uniform(-0.10, 0.10)
            sink = rng.uniform(0.32, 0.46)
            if try_add_pebble(xx, zz, h, rad, sink):
                placed += 1
        return placed

    # 1) pebble aprons at hero rocks (dense near A, reduced on huge wall faces)
    for hr in hero:
        if hr["max_radius_m"] > 4.5:
            cnt, big = 5, True
            base_r = min(hr["max_radius_m"] * 0.55, 2.6)
        elif hr["gold_s"] is not None and hr["gold_s"] < 55:
            cnt, big = 7, True
            base_r = max(0.75, hr["max_radius_m"] * 0.85)
        else:
            cnt, big = 5, False
            base_r = max(0.7, hr["max_radius_m"] * 0.85)
        hr["pebble_apron_requested"] = cnt
        hr["pebble_apron_placed"] = add_apron(hr["x"], hr["z"], base_r, cnt, big)

    # 2) deliberate small clusters along the corridor sides (non-uniform, alternating, some skipped by clearance)
    ROUTE_PEBBLE_CLUSTERS = [
        (12.5, 4.1), (20.5, 4.8), (29.0, 6.1), (39.0, -4.9), (47.5, 4.3), (57.0, 5.1),
        (66.0, -4.8), (74.0, 5.3), (84.0, -5.1), (91.0, 8.6), (100.0, -5.0), (111.0, 6.3),
        (121.0, 8.8), (132.0, -5.3), (143.0, 5.0), (155.0, 8.3), (168.0, -5.2), (179.0, 5.9),
        (191.0, 8.7), (204.0, -5.4), (216.0, 5.7), (229.0, 8.4), (241.0, -5.2), (252.0, 5.6),
    ]
    cluster_report = []
    for si, (S, lat) in enumerate(ROUTE_PEBBLE_CLUSTERS):
        px, pz, tx, tz = sample_gold(S)
        nx, nz = -tz, tx
        cx, cz = px + nx * lat, pz + nz * lat
        cnt = 4 + (si % 3) + (1 if si in (3, 9, 14, 20) else 0)
        base_r = 0.38 + 0.08 * (si % 3)
        placed = add_apron(cx, cz, base_r, cnt, big_bias=(si % 4 == 1))
        cluster_report.append({"kind": "route_side", "S": S, "lat": round(lat, 2), "requested": cnt, "placed": placed})

    # 3) wall-foot scree fans (bigger stones, slope tail)
    for si, (S, lat) in enumerate([(96.0, 8.9), (114.0, 9.4), (139.0, 8.5), (171.0, 9.6), (209.0, 8.8), (240.0, 8.7)]):
        px, pz, tx, tz = sample_gold(S)
        nx, nz = -tz, tx
        cx, cz = px + nx * lat, pz + nz * lat
        placed = add_apron(cx, cz, 0.85, 6 + (si % 2), big_bias=True)
        cluster_report.append({"kind": "wall_scree", "S": S, "lat": round(lat, 2), "requested": 6 + (si % 2), "placed": placed})

    # ---- per-segment decal texture phases (ends land in blank mask gaps) ----
    trail_phase = compute_trail_phase_plan()

    # ---- trip counts / budgets ----
    pebble_asset_counts = {a: sum(1 for p in pebbles if p["asset"] == a) for a in pebble_assets}
    hero_asset_counts = {a["id"]: sum(1 for h in hero if h["asset"] == a["id"]) for a in ASSET_DEFS}
    approx_tris_hero = 0
    for h in hero:
        t = next(a["approx_tris"] for a in ASSET_DEFS if a["id"] == h["asset"])
        if t:
            approx_tris_hero += t
    approx_tris_pebble = sum(460 for _ in pebbles)  # 446..490 tris per existing/copied pebble scan, plus unknown c/d ~<=1500
    stats = {
        "schema": 1,
        "prefix_len_m": round(PREFIX_LEN, 3),
        "trail_s0_m": TRAIL_S0, "trail_s1_m": round(TRAIL_S1, 3),
        "hero_rock_count": len(hero), "pebble_count": len(pebbles), "total_instances": len(hero) + len(pebbles),
        "new_mesh_files": sum(1 for a in ASSET_DEFS if not a["existing"]),
        "new_mesh_bytes": manifest["new_mesh_bytes"],
        "hero_asset_counts": hero_asset_counts, "pebble_asset_counts": pebble_asset_counts,
        "pebble_apron_placed": sum(h["pebble_apron_placed"] for h in hero),
        "pebble_clusters": cluster_report,
        "approx_lod0_tris_known_assets": approx_tris_hero + approx_tris_pebble,
        "approx_tris_note": "Only meshes with prior measured tri counts (quarry/cracked/rock_a/rock_b) are counted; new scans are <=2.6 MB N1 LOD packages and use HISM LODs.",
        "min_route_gap_hero_m": round(min(route_dist(h["x"], h["z"]) - h["max_radius_m"] for h in hero), 2),
        "min_route_gap_pebble_m": round(min(route_dist(p["x"], p["z"]) - p["max_radius_m"] for p in pebbles), 2),
        "min_trail_gap_hero_m": round(min(distance_to_trail(h["x"], h["z"]) - h["max_radius_m"] for h in hero), 2),
        "min_trail_gap_pebble_m": round(min(distance_to_trail(p["x"], p["z"]) - p["max_radius_m"] for p in pebbles), 2),
        "left_side_empty_until_s_m": 58.0,
        "footprint_decal": {"trails": 2, "segments": 4, "decals": 8, "band_width_m": 0.84, "tile_length_m": 16.0,
                            "phase_m": {k: v["phase_m"] for k, v in trail_phase.items()},
                            "endpoint_ink_clearance_m": {k: v["endpoint_ink_clearance_m"] for k, v in trail_phase.items()},
                            "stripes": ["Leader 0.842 m", "Follower 0.727 m"]},
    }

    def write_lf(path: pathlib.Path, text: str) -> None:
        path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

    # ---- write JSON ----
    write_lf(STAGE / "Data/assets_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    write_lf(STAGE / "Data/layout_stats.json", json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    write_lf(STAGE / "Data/layout_plan.json", json.dumps({
        "schema": 1, "generator": "Scripts/generate_layout.py",
        "terrain_bin": "Content/Data/chaoge-terrain.bin",
        "terrain_bin_sha256": hashlib.sha256(TERRAIN_PATH.read_bytes()).hexdigest(),
        "world_json_sha256": hashlib.sha256(WORLD_PATH.read_bytes()).hexdigest(),
        "prefix_len_m": round(PREFIX_LEN, 4), "trail_s0_m": TRAIL_S0, "trail_s1_m": round(TRAIL_S1, 4),
        "footprint_decal": {"tile_m": 16.0, "band_half_m": 0.42, "parts": 2, "segments": 4,
                            "phase_m": {k: v["phase_m"] for k, v in trail_phase.items()},
                            "endpoint_ink_clearance_m": {k: v["endpoint_ink_clearance_m"] for k, v in trail_phase.items()},
                            "note": "per-segment texture phase picked so both straight decal caps land in blank mask gaps; no overlap extension"},
        "camera_hint": {"location_m": [-709.54, 206.81, 14.44], "yaw_deg": -23.74, "pitch_deg": -9.79, "hfov_deg": 55.0,
                        "note": "fitted offline to the reference default-spawn screenshot for layout preview only; runtime scene camera/controls untouched"},
        "hero_rocks": hero, "pebbles": pebbles, "clusters": cluster_report,
    }, ensure_ascii=False, indent=2) + "\n")

    # ---- write C++ pure-data include ----
    def f(v: float, nd: int = 3) -> str:
        s = ("%." + str(nd) + "f") % v
        return s

    lines = []
    lines.append("// Generated by Stage/World/OpeningLand/Scripts/generate_layout.py. Do not hand-edit.")
    lines.append("// Pure data only: no UCLASS/USTRUCT/UPROPERTY/UObject/static mutable state.")
    lines.append("// Included once by Source/ThreeBody/ThreeBodyLandscape.cpp inside the anonymous namespace.")
    lines.append("namespace ThreeBodyOpeningLand")
    lines.append("{")
    lines.append("\tenum EOpeningRockAsset : int32")
    lines.append("\t{")
    for i, a in enumerate(ASSET_DEFS):
        lines.append("\t\tOA_%s = %d," % (a["id"], i))
    lines.append("\t\tOA_Count = %d" % len(ASSET_DEFS))
    lines.append("\t};")
    lines.append("")
    lines.append("\tenum EOpeningTone : int32 { OT_Buff = 0, OT_Cold = 1, OT_Dark = 2, OT_Count = 3 };")
    lines.append("")
    lines.append("\tstruct FOpeningRockSpec")
    lines.append("\t{")
    lines.append("\t\tuint8 Asset = 0;")
    lines.append("\t\tuint8 Tone = 0;")
    lines.append("\t\tuint8 bCastShadow = 0;")
    lines.append("\t\tuint8 Pad = 0;")
    lines.append("\t\tfloat X = 0.0f; // metres")
    lines.append("\t\tfloat Z = 0.0f; // metres")
    lines.append("\t\tfloat YawDeg = 0.0f;")
    lines.append("\t\tfloat HeightM = 0.0f;")
    lines.append("\t\tfloat MaxRadiusM = 0.0f;")
    lines.append("\t\tfloat SinkFrac = 0.0f; // fraction of HeightM below lowest footprint ground")
    lines.append("\t\tfloat FootprintScale = 0.6f; // fraction of MaxRadiusM sampled for min ground")
    lines.append("\t};")
    lines.append("")
    lines.append("\tstruct FOpeningPebbleSpec")
    lines.append("\t{")
    lines.append("\t\tuint8 Asset = 0;")
    lines.append("\t\tuint8 Tone = 0;")
    lines.append("\t\tfloat X = 0.0f;")
    lines.append("\t\tfloat Z = 0.0f;")
    lines.append("\t\tfloat YawDeg = 0.0f;")
    lines.append("\t\tfloat HeightM = 0.0f;")
    lines.append("\t\tfloat MaxRadiusM = 0.0f;")
    lines.append("\t\tfloat SinkFrac = 0.3f;")
    lines.append("\t};")
    lines.append("")
    lines.append("\tstatic const TCHAR* const GRockMeshPaths[OA_Count] =")
    lines.append("\t{")
    for a in ASSET_DEFS:
        leaf = a["mesh"].rsplit("/", 1)[-1]
        lines.append('\t\tTEXT("%s.%s"),' % (a["mesh"], leaf))
    lines.append("\t};")
    lines.append("\tstatic const TCHAR* const GRockRelayMIPaths[OA_Count] =")
    lines.append("\t{")
    for a in ASSET_DEFS:
        leaf = a["relay"].rsplit("/", 1)[-1]
        lines.append('\t\tTEXT("%s.%s"),' % (a["relay"], leaf))
    lines.append("\t};")
    lines.append('\tstatic const TCHAR* const GToneMIPaths[OT_Count] =')
    lines.append("\t{")
    for t in TONES:
        lines.append('\t\tTEXT("/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_%s.MI_OpeningLand_Rock_%s"),' % (t, t))
    lines.append("\t};")
    lines.append('\tstatic const TCHAR* const GFootprintMIPaths[2] =')
    lines.append("\t{")
    for t in ("Leader", "Follower"):
        lines.append('\t\tTEXT("/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Footprint_%s.MI_OpeningLand_Footprint_%s"),' % (t, t))
    lines.append("\t};")
    lines.append("")
    lines.append("\tinline constexpr int32 GTrailPhaseCount = 8;")
    lines.append("\tstatic const float GTrailPhaseM[2][4] =")
    lines.append("\t{")
    for trail in ("Leader", "Follower"):
        vals = ", ".join("%.4ff" % v for v in trail_phase[trail]["phase_m"])
        lines.append("\t\t{ %s }, // %s" % (vals, trail))
    lines.append("\t};")
    lines.append("")
    lines.append("\tinline constexpr int32 GNumRockSpecs = %d;" % len(hero))
    lines.append("\tstatic const FOpeningRockSpec GRockSpecs[GNumRockSpecs] =")
    lines.append("\t{")
    for h in sorted(hero, key=lambda r: (r["asset_idx"], r["tone_idx"], 0 if r["cast_shadow"] else 1)):
        lines.append("\t\t{ %d, %d, %d, 0, %sf, %sf, %sf, %sf, %sf, %sf, %sf }, // %s" % (
            h["asset_idx"], h["tone_idx"], 1 if h["cast_shadow"] else 0,
            f(h["x"], 2), f(h["z"], 2), f(h["yaw_deg"], 0), f(h["height_m"], 2), f(h["max_radius_m"], 2),
            f(h["sink_frac"], 3), f(h["footprint_scale"], 2), h["id"]))
    lines.append("\t};")
    lines.append("")
    lines.append("\tinline constexpr int32 GNumPebbleSpecs = %d;" % len(pebbles))
    lines.append("\tstatic const FOpeningPebbleSpec GPebbleSpecs[GNumPebbleSpecs] =")
    lines.append("\t{")
    for p in sorted(pebbles, key=lambda r: (r["asset_idx"], r["tone_idx"], r["x"])):
        lines.append("\t\t{ %d, %d, %sf, %sf, %sf, %sf, %sf, %sf }," % (
            p["asset_idx"], p["tone_idx"], f(p["x"], 2), f(p["z"], 2), f(p["yaw_deg"], 0),
            f(p["height_m"], 3), f(p["max_radius_m"], 3), f(p["sink_frac"], 3)))
    lines.append("\t};")
    lines.append("} // namespace ThreeBodyOpeningLand")
    lines.append("")
    write_lf(STAGE / "Source/OpeningLandRocks.inl", "\n".join(lines) + "\n")
    print(json.dumps({k: v for k, v in stats.items() if k != "pebble_clusters"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
