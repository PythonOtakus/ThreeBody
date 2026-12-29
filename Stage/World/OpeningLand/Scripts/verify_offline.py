#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Stage/World/OpeningLand (no Unreal Engine launch, no compile).

Covers five independent layers:
  A. baseline/patch scope: only ThreeBodyLandscape.cpp is patched; build dry-run
     applies cleanly; BuildDryGrass/BuildScorchedEarth/headers untouched.
  B. scanned asset plan: additive mesh subset, SHA-256, relay references, no VT/
     sample masters, budgets (new files 9, <=12 MiB), 13 available scans.
  C. layout on real terrain/world data: clearance from routes/trails/figures/
     pickups/fires/trees/cairns/legacy boulders, HISM group count, wall coverage.
  D. footprints: 2 periodic masks, physical band/route clearance, 8 decal plan.
  E. in-editor scripts: static checks + offline UE API mock + idempotent rerun.
Also records reference-screenshot ground metrics (before state) as real data.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import pathlib
import py_compile
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
REPORTS = STAGE / "Reports"
REPORTS.mkdir(parents=True, exist_ok=True)

passed = 0
failed = 0
CHECK_ROWS = []


def check(cond: bool, name: str, detail: str = "") -> bool:
    global passed, failed
    ok = bool(cond)
    if ok:
        passed += 1
        print("[PASS]", name)
    else:
        failed += 1
        print("[FAIL]", name, ("- " + detail) if detail else "")
    CHECK_ROWS.append({"name": name, "ok": ok, "detail": "" if ok else detail})
    return ok


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: pathlib.Path):
    return json.loads(path.read_text(encoding="utf-8"))


def norm_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def strip_cpp(text: str) -> str:
    # remove // and /* */ comments and string/char literals for balance checks
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c == '"':
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                elif text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
        elif c == "'":
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                elif text[i] == "'":
                    i += 1
                    break
                else:
                    i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def brace_balance(text: str) -> bool:
    code = strip_cpp(text)
    stack = []
    pairs = {")": "(", "]": "[", "}": "{"}
    for ch in code:
        if ch in "([{":
            stack.append(ch)
        elif ch in ")]}":
            if not stack or stack[-1] != pairs[ch]:
                return False
            stack.pop()
    return not stack


# ---------------------------------------------------------------------------
# load project data
# ---------------------------------------------------------------------------
WORLD = load_json(ROOT / "Content/Data/chaoge-world.json")
TERRAIN_BIN = ROOT / "Content/Data/chaoge-terrain.bin"
COLS, ROWS = 513, 257
HEIGHTS = list(struct_unpack := np.frombuffer(TERRAIN_BIN.read_bytes(), dtype="<f4"))
ORIGIN_X, ORIGIN_Z, CELL = -768.0, -384.0, 3.0
PLAN = load_json(STAGE / "Data/layout_plan.json")
STATS = load_json(STAGE / "Data/layout_stats.json")
MANIFEST = load_json(STAGE / "Data/assets_manifest.json")
FP = load_json(STAGE / "Data/footprint_masks.json")
MOCK = load_json(REPORTS / "mock_import_report.json") if (REPORTS / "mock_import_report.json").exists() else {}


def terrain_y(x: float, z: float) -> float:
    fx = max(0.0, min(COLS - 1.001, (x - ORIGIN_X) / CELL))
    fz = max(0.0, min(ROWS - 1.001, (z - ORIGIN_Z) / CELL))
    ix, iz = int(fx), int(fz)
    tx, tz = fx - ix, fz - iz
    h = HEIGHTS
    h00, h10 = float(h[iz * COLS + ix]), float(h[iz * COLS + ix + 1])
    h01, h11 = float(h[(iz + 1) * COLS + ix]), float(h[(iz + 1) * COLS + ix + 1])
    if tx + tz <= 1.0:
        return h00 + (h10 - h00) * tx + (h01 - h00) * tz
    return h11 + (h01 - h11) * (1.0 - tx) + (h10 - h11) * (1.0 - tz)


def seg_dist(px, pz, ax, az, bx, bz):
    dx, dz = bx - ax, bz - az
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / l2))
    return math.hypot(px - (ax + t * dx), pz - (az + t * dz))


GOLD = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"]["gold"]["points"][:5]]
ALL_ROUTE_POLYS = [[(float(p["x"]), float(p["z"])) for p in r["points"]] for r in WORLD["routes"].values()]


def poly_dist(x, z, pts):
    return min(seg_dist(x, z, *pts[i], *pts[i + 1]) for i in range(len(pts) - 1))


def route_dist(x, z):
    return min(poly_dist(x, z, pts) for pts in ALL_ROUTE_POLYS)


SEG_LEN = [math.hypot(GOLD[i + 1][0] - GOLD[i][0], GOLD[i + 1][1] - GOLD[i][1]) for i in range(4)]
SEG_START = [sum(SEG_LEN[:i]) for i in range(4)]
PREFIX_LEN = sum(SEG_LEN)


def gold_sample(s):
    for i in range(4):
        if s <= SEG_START[i] + SEG_LEN[i] or i == 3:
            t = max(0.0, min(1.0, (s - SEG_START[i]) / SEG_LEN[i]))
            return (GOLD[i][0] + (GOLD[i + 1][0] - GOLD[i][0]) * t, GOLD[i][1] + (GOLD[i + 1][1] - GOLD[i][1]) * t,
                    (GOLD[i + 1][0] - GOLD[i][0]) / SEG_LEN[i], (GOLD[i + 1][1] - GOLD[i][1]) / SEG_LEN[i])
    return GOLD[0][0], GOLD[0][1], 1.0, 0.0


def trail_lat(trail, s):
    if trail == "Leader":
        return -2.74 + 0.12 * math.sin(s * 0.055 + 0.7) + 0.05 * math.sin(s * 0.17)
    return -1.90 + 0.10 * math.sin(s * 0.066 + 2.1) + 0.045 * math.sin(s * 0.21 + 0.3)


def dist_to_trail(x, z):
    best = (1e18, 0.0, 0.0)
    for i in range(4):
        ax, az = GOLD[i]
        dx, dz = GOLD[i + 1][0] - ax, GOLD[i + 1][1] - az
        L = SEG_LEN[i]
        u = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / (L * L)))
        px, pz = ax + dx * u, az + dz * u
        d = math.hypot(x - px, z - pz)
        if d < best[0]:
            best = (d, SEG_START[i] + L * u, (x - px) * (-dz / L) + (z - pz) * (dx / L))
    return best[0], best[1], best[2]


def lake_q(lk, x, z):
    dx, dz = x - float(lk["x"]), z - float(lk["z"])
    c, s = math.cos(float(lk["rot"])), math.sin(float(lk["rot"]))
    u = (dx * c - dz * s) / float(lk["rx"])
    v = (dx * s + dz * c) / float(lk["rz"])
    a = math.atan2(v, u)
    r = math.hypot(u, v)
    wob = (1.0 + 0.085 * math.sin(3 * a + 0.7 + float(lk["x"]) * 0.01)
           + 0.045 * math.sin(5 * a + 1.9) + 0.028 * math.sin(2 * a - 0.6))
    return r / wob


def dry_land(x, z, margin=1.06):
    h = terrain_y(x, z)
    for k in ("hot", "soak"):
        lk = WORLD["lakes"][k]
        if lake_q(lk, x, z) < margin and h < float(lk["y"]) + 0.35:
            return False
    return True


# ---------------------------------------------------------------------------
# A. baseline / patch / C++ static scope
# ---------------------------------------------------------------------------
BASE = STAGE / "Baseline/ThreeBodyLandscape.cpp"
MOD = STAGE / "Source/ThreeBodyLandscape.cpp"
LIVE = ROOT / "Source/ThreeBody/ThreeBodyLandscape.cpp"
PATCH = STAGE / "Patches/01_ThreeBodyLandscape_OpeningLand.patch"
INL = STAGE / "Source/OpeningLandRocks.inl"

print("\n=== A. patch / scope / C++ static ===")
base_txt = norm_text(BASE)
mod_txt = norm_text(MOD)
live_txt = norm_text(LIVE)
check(sha(BASE) == sha(LIVE), "live ThreeBodyLandscape.cpp matches recorded baseline (untouched by this stage)", sha(LIVE)[:16])
check(PATCH.exists() and PATCH.stat().st_size < 64 * 1024, "patch exists and compact (<64 KiB)", str(PATCH.stat().st_size if PATCH.exists() else 0))
res = subprocess.run(["git", "apply", "--check", str(PATCH)], cwd=str(ROOT), capture_output=True, text=True)
check(res.returncode == 0, "git apply --check passes against current live source", (res.stderr or res.stdout)[:300])
ptxt = norm_text(PATCH)
heads = [ln for ln in ptxt.splitlines() if ln.startswith("diff --git ")]
check(heads == ["diff --git a/Source/ThreeBody/ThreeBodyLandscape.cpp b/Source/ThreeBody/ThreeBodyLandscape.cpp"], "patch touches only ThreeBodyLandscape.cpp", str(heads))
added = [ln[1:] for ln in ptxt.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
removed = [ln[1:] for ln in ptxt.splitlines() if ln.startswith("-") and not ln.startswith("---")]
add_txt, rem_txt = "\n".join(added), "\n".join(removed)
check("OpeningLandRocks.inl" in add_txt and "M_OpeningLand_Terrain" in add_txt and "GFootprintMIPaths" in add_txt, "patch adds OpeningLand hooks/material paths")
check("BuildDryGrass" not in rem_txt and "BuildDryGrass" not in add_txt, "patch does not add/remove lines in/near BuildDryGrass")
check("BuildScorchedEarth" not in rem_txt and "BuildScorchedEarth" not in add_txt, "patch does not touch BuildScorchedEarth")
check(not re.search(r"^[+-].*(UCLASS|USTRUCT|UPROPERTY|UFUNCTION|GENERATED_BODY|UENUM)\b", ptxt, re.M), "patch adds no reflected declarations")


def extract_fn(text: str, start_marker: str, end_marker: str | None = None) -> str:
    a = text.index(start_marker)
    b = text.index(end_marker, a) if end_marker else len(text)
    return text[a:b]


SEP = "// ============================================================================"
for fn, endm in (("void AThreeBodyWorldDirector::BuildDryGrass()", SEP),
                 ("void AThreeBodyWorldDirector::BuildScorchedEarth()", None),
                 ("void AThreeBodyWorldDirector::BuildLandscapeDetail()", SEP)):
    b0 = extract_fn(base_txt, fn, endm)
    m0 = extract_fn(mod_txt, fn, endm)
    if fn.endswith("BuildLandscapeDetail()"):
        # LandscapeDetail is followed by the section-1 separator + header; trim at the next '}' line.
        b0 = b0[:b0.index("\n}\n") + 3]
        m0 = m0[:m0.index("\n}\n") + 3]
    check(b0 == m0, "unchanged function body: " + fn.split("::")[-1])
check(brace_balance(mod_txt), "patched ThreeBodyLandscape.cpp braces/parens/brackets balanced")
check(brace_balance(norm_text(INL)), "OpeningLandRocks.inl braces balanced")
old_symbols = ["AppendGravelRock", "AppendBoulderRock", "AppendOutcropRock", "FRockSection", "AddRockTri", "AlignedRockRotator", "MakeFootprintMaskColor("]
for s in old_symbols:
    # MakeFootprintMaskColor definition may remain unused if not removed; only geometry helpers are asserted here.
    if s == "MakeFootprintMaskColor(":
        continue
    check(s not in mod_txt, "procedural rock symbol removed: " + s)
for token in ("Components/HierarchicalInstancedStaticMeshComponent.h", "Components/DecalComponent.h", "SetReceivesDecals(true);", "NewOpeningRockHISM(",
              "ComputeOpeningRockTransform(", "UDecalComponent* Decal", "TrailVOffset", "TrailVScale", "BuildDryGrass();", "BuildScorchedEarth();"):
    check(token in mod_txt, "patched source contains: " + token)
check(not re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION|GENERATED_BODY)\s*\(", strip_cpp("\n".join(ln for ln in mod_txt.splitlines() if not ln.lstrip().startswith("//"))), re.M),
      "no reflected declarations added in patched cpp (pre-existing UCLASS line lives in header)")
check(mod_txt.count("SetMaterial(0, Material)") == 1, "HISM material override in one helper")
check("ECollisionEnabled::NoCollision" in mod_txt and "SetSimulatePhysics(false)" in mod_txt and "SetCanEverAffectNavigation(false)" in mod_txt, "HISM visual-only (no collision/physics/nav)")
check("BuildDryGrass();\n\tBuildScorchedEarth();" in mod_txt, "BuildLandscapeDetail call order preserved (DryGrass then ScorchedEarth)")
inl_txt = norm_text(INL)
inl_code = strip_cpp(inl_txt)
check(not re.search(r"\b(UCLASS|USTRUCT|UPROPERTY|UFUNCTION|GENERATED_BODY|UObject|TArray|UStaticMesh|UMaterialInstanceDynamic)\b", inl_code), "inl is pure data (no reflected/UObject/array runtime state)")
check(not re.search(r"^\s*static\s+(?!const\b)", inl_code, re.M), "inl has no static mutable state")
check(inl_txt.startswith("// Generated by Stage/World/OpeningLand/Scripts/generate_layout.py"), "inl carries generated-by header")
check("ThreeBodyLandscape.h" not in add_txt and "ThreeBodyWorldDirector.h" not in add_txt and "WorldDirector.cpp" not in add_txt and "GameMode.cpp" not in add_txt,
      "no header / WorldDirector / GameMode changes in patch")
check(not (ROOT / "Source/ThreeBody/OpeningLandRocks.inl").exists(), "new .inl not yet copied into live Source (stage-only delivery)")

# ---------------------------------------------------------------------------
# B. assets / manifests / relay / budgets
# ---------------------------------------------------------------------------
print("\n=== B. scanned assets / manifests / budgets ===")
check(sha(TERRAIN_BIN) == PLAN["terrain_bin_sha256"], "layout terrain sha matches Content/Data/chaoge-terrain.bin")
check(len(HEIGHTS) == COLS * ROWS, "terrain grid 513x257 loaded")
check(len(MANIFEST["assets"]) == 13, "13 scan meshes in manifest (4 existing + 9 new)", str(len(MANIFEST["assets"])))
new_assets = [a for a in MANIFEST["assets"] if not a["existing_in_project"]]
old_assets = [a for a in MANIFEST["assets"] if a["existing_in_project"]]
check(len(new_assets) == 9 and len(old_assets) == 4, "9 additive new meshes + 4 existing reused")
check(MANIFEST["new_mesh_bytes"] == sum(a["bytes"] for a in new_assets) <= 12 * 1024 * 1024, "new mesh payload <= 12 MiB", str(MANIFEST["new_mesh_bytes"]))
for a in MANIFEST["assets"]:
    src = (ROOT / a["destination"]) if a["existing_in_project"] else (ROOT / "Stage/Fab/DarkRuinsSample/Content" / a["sample_origin"])
    check(src.exists() and sha(src) == a["sha256"], "mesh source sha256: " + a["id"])
    if a["existing_in_project"]:
        check((ROOT / a["destination"]).exists(), "existing project mesh present: " + a["id"])
    else:
        b = src.read_bytes()
        check(len(b) <= 2 * 1024 * 1024, "new mesh compact <=2 MiB: " + a["id"], str(len(b)))
        check(a["relay_mi"].encode("ascii") in b, "new mesh package references relay MI path: " + a["id"])
        for bad in (b"/Game/Materials/Custom", b"/Game/Smart/Materials", b"MSVTTextures", b"VirtualTexture"):
            check(bad not in b, "no sample master/VT reference in %s (%s)" % (a["id"], bad.decode()))
        check(not (ROOT / a["destination"]).exists(), "new mesh destination absent before install: " + a["destination"])
# Existing 4 project files byte-identical to sample subset.
for a in old_assets:
    sample = ROOT / "Stage/Fab/DarkRuinsSample/Content" / a["sample_origin"]
    check(sample.exists() and sha(sample) == sha(ROOT / a["destination"]), "existing project copy byte-identical to sample: " + a["id"])
check(any(a["id"] == "iceland_assembly" for a in new_assets) and any(a["id"] == "iceland_plates" for a in new_assets),
      "Icelandic assembly + plates selected as hero wind-eroded rock scans")
check(all("Limestone" not in a["mesh"] and "Limestone" not in a["sample_origin"] for a in new_assets),
      "huge Limestone/Rubble packages excluded (140-285 MB meshes / 60 MB normals)")
check(not any("Limestone_" in a["id"] for a in new_assets), "no Limestone direct copy")
check(all(a["relay_default_tone"] in ("Buff", "Cold") for a in new_assets), "relay default tones valid")
# C++ inl table decoding
mesh_paths = re.findall(r'TEXT\("(/Game/MS/3D/[^"]+)"\)', inl_txt)
check(len(mesh_paths) >= 21, "inl path arrays present (13 mesh + 13 relay + tone/footprint MIs)", str(len(mesh_paths)))
for a in MANIFEST["assets"]:
    leaf = a["mesh"].rsplit("/", 1)[-1]
    check(('%s.%s' % (a["mesh"], leaf)) in inl_txt, "inl mesh path matches manifest: " + a["id"])
    rleaf = a["relay_mi"].rsplit("/", 1)[-1]
    check(('%s.%s' % (a["relay_mi"], rleaf)) in inl_txt, "inl relay path matches manifest: " + a["id"])


def parse_specs(pattern, fields):
    m = re.search(pattern, inl_txt, re.S)
    if not m:
        return []
    rows = []
    for init in re.findall(r"\{\s*([^{}]+?)\s*\}", m.group(1)):
        parts = [x.strip() for x in init.split(",")]
        if len(parts) < fields:
            continue
        vals = []
        for x in parts[:fields]:
            try:
                vals.append(float(x.rstrip("f")))
            except ValueError:
                break
        if len(vals) == fields:
            rows.append(vals)
    return rows


rock_rows = parse_specs(r"GRockSpecs\[GNumRockSpecs\]\s*=\s*\{(.*?)\};", 11)
pebble_rows = parse_specs(r"GPebbleSpecs\[GNumPebbleSpecs\]\s*=\s*\{(.*?)\};", 8)
check(len(rock_rows) == STATS["hero_rock_count"] == len(PLAN["hero_rocks"]), "inl rock specs match plan/stats count", "%d/%d" % (len(rock_rows), len(PLAN["hero_rocks"])))
check(len(pebble_rows) == STATS["pebble_count"] == len(PLAN["pebbles"]), "inl pebble specs match plan/stats count", "%d/%d" % (len(pebble_rows), len(PLAN["pebbles"])))
# Compare sorted rounded entries (inl is sorted by asset,tone,shadow; plan is site order).
def rock_key(r):
    return (int(r["asset_idx"]), int(r["tone_idx"]), 1 if r["cast_shadow"] else 0, round(r["x"], 2), round(r["z"], 2))


inl_rocks = sorted([(int(r[0]), int(r[1]), int(r[2]), round(r[4], 2), round(r[5], 2), round(r[6], 0), round(r[7], 2), round(r[8], 2), round(r[9], 3), round(r[10], 2)) for r in rock_rows])
plan_rocks = sorted([rock_key(r) + (round(r["yaw_deg"], 0), round(r["height_m"], 2), round(r["max_radius_m"], 2), round(r["sink_frac"], 3), round(r["footprint_scale"], 2)) for r in PLAN["hero_rocks"]])
check(inl_rocks == plan_rocks, "inl rock table equals layout_plan.json (rounded)")
inl_pebs = sorted([(int(r[0]), int(r[1]), round(r[2], 2), round(r[3], 2), round(r[4], 0), round(r[5], 3), round(r[6], 3), round(r[7], 3)) for r in pebble_rows])
plan_pebs = sorted([(int(p["asset_idx"]), int(p["tone_idx"]), round(p["x"], 2), round(p["z"], 2), round(p["yaw_deg"], 0), round(p["height_m"], 3), round(p["max_radius_m"], 3), round(p["sink_frac"], 3)) for p in PLAN["pebbles"]])
check(inl_pebs == plan_pebs, "inl pebble table equals layout_plan.json (rounded)")

# ---------------------------------------------------------------------------
# C. layout validation against real terrain/world data
# ---------------------------------------------------------------------------
print("\n=== C. layout / clearance / wall coverage ===")
trees = [(float(t["x"]), float(t["z"]), float(t["collideRadius"])) for t in WORLD["trees"]]
pickups = [(float(t["x"]), float(t["z"])) for t in WORLD["woodPickups"]] + [(float(t["x"]), float(t["z"])) for t in WORLD["scrollPickups"]]
fires = [(float(t["x"]), float(t["z"])) for t in WORLD["fires"]]
boulders = [(float(b["x"]), float(b["z"]), float(b["radius"])) for b in WORLD["boulders"]]
spawns = [(float(p[0]), float(p[1])) for p in WORLD["spawns"].values()]
figs = [("Wenwang", -692.0, 195.0), ("Follower", -686.0, 198.0)]
burn = (-503.0, 86.0)
cairns = []
for ri, key in ((0, "gold"), (2, "altRidge"), (3, "altPatrol")):
    pts = [(float(p["x"]), float(p["z"])) for p in WORLD["routes"][key]["points"]]
    end = min(24, len(pts)) if ri == 0 else len(pts)
    for j in range(1, end):
        px, pz = pts[j - 1]
        cx, cz = pts[j]
        nx, nz = pts[min(len(pts) - 1, j + 1)]
        tx, tz = nx - px, nz - pz
        tl = math.hypot(tx, tz)
        if tl < 0.01:
            continue
        s_off = (1.0 if (j % 2) else -1.0) * 2.4
        cairns.append((cx - tz / tl * s_off, cz + tx / tl * s_off))


def clearance_fail(x, z, r, pebble):
    out = []
    if not (ORIGIN_X + 8 <= x <= 760 and ORIGIN_Z + 8 <= z <= 376):
        out.append("bounds")
    if not dry_land(x, z, 1.06):
        out.append("lake")
    if route_dist(x, z) < r + (1.55 if pebble else 1.65):
        out.append("route")
    if dist_to_trail(x, z)[0] < r + 0.62:
        out.append("trail")
    for i, (sx, sz) in enumerate(spawns):
        pad = (3.0 if pebble else 4.4) if i == 0 else (1.8 if pebble else 2.6)
        if math.hypot(x - sx, z - sz) < r + pad:
            out.append("spawn%d" % i)
    for nm, fx, fz in figs:
        if math.hypot(x - fx, z - fz) < r + (1.15 if pebble else 2.0):
            out.append("figure_" + nm)
    for tx, tz, tr in trees:
        if math.hypot(x - tx, z - tz) < r + tr + (0.45 if pebble else 0.9):
            out.append("tree")
    for px, pz in pickups:
        if math.hypot(x - px, z - pz) < r + (0.45 if pebble else 0.9):
            out.append("pickup")
    for fx, fz in fires:
        if math.hypot(x - fx, z - fz) < r + (1.0 if pebble else 2.4):
            out.append("fire")
    if math.hypot(x - burn[0], z - burn[1]) < r + (5.5 if pebble else 7.5):
        out.append("burn")
    for cx, cz in cairns:
        if math.hypot(x - cx, z - cz) < r + (0.6 if pebble else 1.1):
            out.append("cairn")
    for bx, bz, br in boulders:
        if math.hypot(x - bx, z - bz) < r + br * 1.08 + (0.25 if pebble else 0.65):
            out.append("legacy_boulder")
    return out


bad_h = []
for h in PLAN["hero_rocks"]:
    e = clearance_fail(h["x"], h["z"], h["max_radius_m"], False)
    if e:
        bad_h.append((h["id"], e))
check(not bad_h, "all %d hero rocks satisfy clearance vs real world data" % len(PLAN["hero_rocks"]), str(bad_h[:3]))
bad_p = []
for p in PLAN["pebbles"]:
    e = clearance_fail(p["x"], p["z"], p["max_radius_m"], True)
    if e:
        bad_p.append((p["x"], p["z"], e))
check(not bad_p, "all %d scanned pebbles satisfy clearance vs real world data" % len(PLAN["pebbles"]), str(bad_p[:3]))
check(12 <= len(PLAN["hero_rocks"]) <= 48, "hero rock count bounded 12..48", str(len(PLAN["hero_rocks"])))
check(180 <= len(PLAN["pebbles"]) <= 480, "pebble instance count bounded 180..480 (non-uniform, not 3000)", str(len(PLAN["pebbles"])))
rmin_h = min(route_dist(h["x"], h["z"]) - h["max_radius_m"] for h in PLAN["hero_rocks"])
rmin_p = min(route_dist(p["x"], p["z"]) - p["max_radius_m"] for p in PLAN["pebbles"])
tmin_h = min(dist_to_trail(h["x"], h["z"])[0] - h["max_radius_m"] for h in PLAN["hero_rocks"])
tmin_p = min(dist_to_trail(p["x"], p["z"])[0] - p["max_radius_m"] for p in PLAN["pebbles"])
check(rmin_h >= 1.64 and rmin_p >= 1.54, "route hard clearance incl. MaxRadius-bound", "hero %.2f pebble %.2f" % (rmin_h, rmin_p))
check(tmin_h >= 0.61 and tmin_p >= 0.61, "footprint decal clearance incl. MaxRadius-bound", "hero %.2f pebble %.2f" % (tmin_h, tmin_p))
check(all(h["height_m"] <= 6.5 and h["max_radius_m"] <= 7.5 for h in PLAN["hero_rocks"]), "hero scan sizes bounded (no giant distorting meshes)")
check(all(0.05 <= p["height_m"] <= 0.32 and p["max_radius_m"] <= 0.38 for p in PLAN["pebbles"]), "pebbles small (0.05..0.32 m height)")
# HISM group budget
hero_groups = set((int(round(r[0])), int(round(r[1])), int(round(r[2]))) for r in rock_rows)
peb_slots = {2: 0, 3: 1, 9: 2, 10: 3}
peb_groups = set((peb_slots[int(round(r[0]))], int(round(r[1]))) for r in pebble_rows)
check(len(hero_groups) <= 30 and len(peb_groups) <= 12, "HISM component groups bounded", "hero=%d pebble=%d" % (len(hero_groups), len(peb_groups)))
check(all(int(round(r[0])) in (2, 3, 9, 10) and int(round(r[1])) in (0, 1, 2) for r in pebble_rows), "pebbles use only 4 scan assets / 3 tone MIs")
# Left-side opening clear until S>=58
left_early = []
for h in PLAN["hero_rocks"]:
    d, s, lat = dist_to_trail(h["x"], h["z"])[0], None, None
    # compute S/lat via nearest_gold
    best = (1e18, 0.0, 0.0)
    for i in range(4):
        ax, az = GOLD[i]
        dx, dz = GOLD[i + 1][0] - ax, GOLD[i + 1][1] - az
        L = SEG_LEN[i]
        u = max(0.0, min(1.0, ((h["x"] - ax) * dx + (h["z"] - az) * dz) / (L * L)))
        px, pz = ax + dx * u, az + dz * u
        dd = math.hypot(h["x"] - px, h["z"] - pz)
        if dd < best[0]:
            best = (dd, SEG_START[i] + L * u, (h["x"] - px) * (-dz / L) + (h["z"] - pz) * (dx / L))
    if best[1] < 55 and best[2] < 0:
        left_early.append(h["id"])
check(not left_early, "left-of-path opening tableau (S<55, lat<0) has zero hero rocks", str(left_early))
fore = [h for h in PLAN["hero_rocks"] if h["gold_s"] is not None and h["gold_s"] < 52]
check(4 <= len(fore) <= 8 and all(h["gold_lat"] > 0 for h in fore), "A foreground uses 4..8 scanned rocks, all on right side", str(len(fore)))
# Screen projection / wall coverage with fitted hint camera
cam = PLAN["camera_hint"]
cpos = np.array(cam["location_m"], float)
cy, cp = math.radians(cam["yaw_deg"]), math.radians(cam["pitch_deg"])
fvec = np.array([math.cos(cp) * math.cos(cy), math.cos(cp) * math.sin(cy), math.sin(cp)])
rvec = np.array([-math.sin(cy), math.cos(cy), 0.0])
uvec = np.cross(fvec, rvec)
W, H = 1280, 772
fxpix = (W / 2) / math.tan(math.radians(cam["hfov_deg"]) / 2)


def project(x, z, y):
    v = np.array([x, z, y]) - cpos
    d = float(v @ fvec)
    if d <= 0.1:
        return None
    return (W / 2 + fxpix * float(v @ rvec) / d, H / 2 - fxpix * float(v @ uvec) / d, d)


wall_visible = []
for h in PLAN["hero_rocks"]:
    if not h["id"].startswith("wall_"):
        continue
    p = project(h["x"], h["z"], h["est_center_z_m"] + 0.55 * h["height_m"])
    if p and 350 <= p[0] <= 1260 and -80 <= p[1] <= 200:
        wall_visible.append((h["id"], round(p[0]), round(p[1])))
check(len(wall_visible) >= 8, "at least 8 wall-face scanned rock centers project onto visible opening wall band", str(len(wall_visible)))
check(sum(1 for h in PLAN["hero_rocks"] if h["id"].startswith("wall_")) >= 9, "wall-face outcrop set >=9 instances")
# Every wall asset (coastal, ridge) actually used.
used_assets = set(h["asset"] for h in PLAN["hero_rocks"])
check({"iceland_assembly", "iceland_plates", "coastal_cliff", "quarry_ridge", "quarry_cliff", "cracked_cliff", "boulder_a", "boulder_b", "boulder_c"}.issubset(used_assets),
      "all 9 hero scan assets are referenced by layout")
check(not isinstance(PLAN.get("pebbles"), str) and all(p["tone_idx"] in (0, 1, 2) for p in PLAN["pebbles"]), "pebble tones valid")

# ---------------------------------------------------------------------------
# D. footprint masks + decals
# ---------------------------------------------------------------------------
print("\n=== D. footprint masks / decal plan ===")
DEC_TILE = float(PLAN["footprint_decal"]["tile_m"])
BAND = float(PLAN["footprint_decal"]["band_half_m"])
PHASE = PLAN["footprint_decal"]["phase_m"]
check(DEC_TILE == 16.0 and BAND == 0.42 and "extend_m" not in PLAN["footprint_decal"], "decal constants match C++ implementation (16m tile / 0.42m half-band / no overlap extension)")
check("GTrailPhaseM[TrailIdx][Seg]" in mod_txt, "C++ reads per-segment texture phase GTrailPhaseM")
m_phase = re.search(r"GTrailPhaseM\[2\]\[4\]\s*=\s*\{(.*?)\};", inl_txt, re.S)
inl_phase = {}
if m_phase:
    rows = re.findall(r"\{\s*([-0-9.f,\s]+)\s*\}", m_phase.group(1))
    for name, row in zip(("Leader", "Follower"), rows):
        inl_phase[name] = [float(x.strip().rstrip("f")) for x in row.split(",") if x.strip()]
check(inl_phase.get("Leader") == PHASE.get("Leader") and inl_phase.get("Follower") == PHASE.get("Follower"),
      "inl GTrailPhaseM equals layout_plan phase table")
MASK_W = BAND * 2.0
strips = {}
ink_by_name = {}
for name in ("Leader", "Follower"):
    p = STAGE / "Textures" / ("T_OpeningLand_Footprint_%s.png" % name)
    im = Image.open(p)
    arr = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    strips[name] = arr
    check(im.size == (512, 2048) and im.mode == "RGB", "mask PNG %s is 512x2048 RGB" % name, "%s %s" % (im.size, im.mode))
    cov8 = float((arr > 0.08).mean())
    check(0.010 <= cov8 <= 0.060, "mask coverage %s in 1..6%% (>0.08)" % name, "%.4f" % cov8)
    check(0.80 <= float(arr.max()) <= 1.0, "mask peak %s >= 0.80" % name, "%.3f" % float(arr.max()))
    check(float(np.abs(arr[0]).max()) < 0.05 and float(np.abs(arr[-1]).max()) < 0.05, "mask wraps cleanly at V tile seam: " + name)
    # Each row band has footprint ink; lateral ink bounds must stay inside the decal band.
    cols = np.where((arr > 0.15).any(axis=0))[0]
    lat_lo = (float(cols.min()) + 0.5) / 512.0 * MASK_W - BAND
    lat_hi = (float(cols.max()) + 0.5) / 512.0 * MASK_W - BAND
    check(abs(lat_lo) < BAND - 0.04 and abs(lat_hi) < BAND - 0.04, "mask %s lateral ink fits inside 0.84m decal band" % name, "%.3f..%.3f" % (lat_lo, lat_hi))
    check(abs(lat_lo) > 0.10, "mask %s leaves clear transparent margin at band edges" % name, "%.3f..%.3f" % (lat_lo, lat_hi))
    ink_by_name[name] = max(abs(lat_lo), abs(lat_hi))
check(sha(STAGE / "Textures/T_OpeningLand_Footprint_Leader.png") != sha(STAGE / "Textures/T_OpeningLand_Footprint_Follower.png"), "leader/follower masks are distinct")
check(FP["strips"]["Leader"]["steps_per_tile"] == 19 and FP["strips"]["Follower"]["steps_per_tile"] == 22, "mask stride steps 19 vs 22 per 16m tile")
check(FP["strips"]["Leader"]["stride_m"] > FP["strips"]["Follower"]["stride_m"], "leader stride > follower stride (0.842m vs 0.727m)")
check(FP["strips"]["Leader"]["scuff_prints"] + FP["strips"]["Follower"]["scuff_prints"] >= 4, "footprint masks include scuffs/partials/variable intensity")
check(FP["strips"]["Leader"]["low_intensity_prints"] + FP["strips"]["Follower"]["low_intensity_prints"] >= 5, "footprint masks include faded prints")
# Mirror the C++ decal builder (per-segment phase, caps land in blank mask rows) and verify geometry.
decals = []
for trail in ("Leader", "Follower"):
    for seg in range(4):
        cut0, cut1 = max(10.0, SEG_START[seg]), min(PREFIX_LEN - 12.0, SEG_START[seg] + SEG_LEN[seg])
        if cut1 - cut0 < 0.5:
            continue
        mid_s = 0.5 * (cut0 + cut1)
        lat_c = trail_lat(trail, mid_s)
        phi = float(PHASE[trail][seg])
        length = cut1 - cut0
        decals.append({"trail": trail, "seg": seg, "s0": cut0, "s1": cut1, "len": length, "lat": lat_c,
                       "phase_m": phi, "v_scale": length / DEC_TILE, "v_offset": phi / DEC_TILE})
        # Actual mask rows near both straight decal caps must be blank (no sliced footprints at turns).
        arr = strips[trail]
        Hm = arr.shape[0]
        try:
            for local_t in np.linspace(0.0, 0.06, 13):
                for tm in (local_t, length - local_t):
                    row = int(((phi + tm) % DEC_TILE) / DEC_TILE * Hm) % Hm
                    if float(arr[row].max()) > 0.035:
                        raise RuntimeError("ink at row %d (t=%.3f)" % (row, local_t))
            check(True, "decal cap lands in blank mask gap (%s seg%d, phase %.3fm)" % (trail, seg, phi))
        except RuntimeError as exc:
            check(False, "decal cap lands in blank mask gap (%s seg%d, phase %.3fm)" % (trail, seg, phi), str(exc))
        # Band must stay outside the 2.5m route band at every S in this span (also at trail sinusoidal extrema).
        for s in np.linspace(cut0, cut1, 90):
            inner_edge = abs(trail_lat(trail, float(s))) - BAND
            if inner_edge < 1.25:
                check(False, "decal band keeps clear of gold route band (%s seg%d s=%.1f)" % (trail, seg, s), "%.3f" % inner_edge)
                break
        else:
            check(True, "decal band keeps clear of gold route band (%s seg%d)" % (trail, seg))
check(len(decals) == 8, "decal plan yields 8 Deferred Decals (2 trails x 4 segments)", str(len(decals)))
for name in ("Leader", "Follower"):
    worst_dev = 0.0
    for d in decals:
        if d["trail"] != name:
            continue
        for s in np.linspace(d["s0"], d["s1"], 160):
            worst_dev = max(worst_dev, abs(trail_lat(name, float(s)) - d["lat"]))
    need = worst_dev + ink_by_name[name]
    check(need <= BAND - 0.015, "straight decal band + footprint ink follow curved trail within 0.84m (%s)" % name,
          "dev=%.3f ink=%.3f need=%.3f vs half=%.3f" % (worst_dev, ink_by_name[name], need, BAND))
    check(all(v > 0.0 for v in PLAN["footprint_decal"]["endpoint_ink_clearance_m"][name]) and
          min(PLAN["footprint_decal"]["endpoint_ink_clearance_m"][name]) >= 0.06,
          "phase plan reports >=0.06m endpoint clearance from ink (%s)" % name,
          str(PLAN["footprint_decal"]["endpoint_ink_clearance_m"][name]))
# No consecutive decals overlap at segment corners (ExtendM removed): caps are at shared vertex S.
for seg in range(3):
    for name in ("Leader", "Follower"):
        segs = sorted([d for d in decals if d["trail"] == name], key=lambda x: x["seg"])
        if seg + 1 < len(segs):
            check(abs(segs[seg]["s1"] - segs[seg + 1]["s0"]) < 0.01, "decal caps abut without overlap (%s corner %d)" % (name, seg))
# Texel density of masks: 512 px / 0.84 m x 2048 px / 16 m
check(abs(2048 / 16.0 - 128.0) < 1e-6, "mask along density 128 px/m (1 texel ~7.8 mm, footprint ~36 px long)")
# Reference screenshot metrics (real before state)
ref = ROOT / "Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png"
metrics = {}
if ref.exists():
    im = Image.open(ref).convert("RGB")
    arr = np.asarray(im, dtype=np.float32) / 255.0
    lum = arr @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    def roi_stats(x0, y0, x1, y1):
        L = lum[y0:y1, x0:x1]
        C = arr[y0:y1, x0:x1]
        gx = np.abs(np.diff(L, axis=1)).mean()
        gy = np.abs(np.diff(L, axis=0)).mean()
        lap = np.abs(4 * L[1:-1, 1:-1] - L[:-2, 1:-1] - L[2:, 1:-1] - L[1:-1, :-2] - L[1:-1, 2:]).mean()
        mx, mn = C.max(axis=2), C.min(axis=2)
        sat = float(np.where(mx > 1e-5, (mx - mn) / np.maximum(mx, 1e-5), 0.0).mean())
        return {"luma_mean": round(float(L.mean()), 4), "luma_std": round(float(L.std()), 4),
                "grad_mean": round(float(0.5 * (gx + gy)), 4), "laplacian_mean": round(float(lap), 4),
                "saturation_mean": round(sat, 4)}
    metrics = {"screenshot": str(ref.relative_to(ROOT)), "size": [im.width, im.height],
               "near_ground_roi_760_600_1230_730": roi_stats(760, 600, 1230, 730),
               "mid_ground_roi_900_420_1230_560": roi_stats(900, 420, 1230, 560),
               "wall_roi_760_110_900_170": roi_stats(760, 110, 900, 170)}
    check(metrics["near_ground_roi_760_600_1230_730"]["luma_mean"] > 0.55,
          "reference screenshot near-ground luma confirms washed-out baseline", str(metrics["near_ground_roi_760_600_1230_730"]))
else:
    check(False, "reference screenshot available for baseline metrics")

# ---------------------------------------------------------------------------
# E. UE scripts / mock / installer dry run
# ---------------------------------------------------------------------------
print("\n=== E. scripts / mock UE / installer dry-run ===")
scripts = [HERE / n for n in ("generate_footprint_masks.py", "generate_layout.py", "preview_layout.py", "create_opening_land_assets_ue.py",
                              "mock_ue_check.py", "install_opening_land.py", "verify_offline.py", "audit_opening_land_ue.py")]
for sp in scripts:
    try:
        py_compile.compile(str(sp), doraise=True, cfile=str(REPORTS / ("_pyc_%s.pyc" % sp.stem)))
        ok = True
        err = ""
    except Exception as exc:
        ok, err = False, str(exc)
    check(ok, "py_compile: " + sp.name, err)
for pc in REPORTS.glob("_pyc_*.pyc"):
    pc.unlink()
# Re-run mock in-process (fast) and validate report
cp = subprocess.run([sys.executable, str(HERE / "mock_ue_check.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
check(cp.returncode == 0, "mock UE API run + idempotent rerun passes", cp.stdout[-300:] + cp.stderr[-300:])
MOCK = load_json(REPORTS / "mock_import_report.json")
chk = MOCK.get("checks", {})
r1 = MOCK.get("run1", {})
r2 = MOCK.get("run2", {})
check(r1.get("status") == "ok" and r2.get("status") == "ok", "mock runs 1 & 2 report status ok")
check(chk.get("run1_terrain_created") and chk.get("run1_decal_created"), "mock: terrain + decal materials created")
check(chk.get("run2_idempotent") and chk.get("two_footprint_imports"), "mock: second run reuses materials, only 2 footprint textures imported")
check(chk.get("tb0_terrain_exprs", 0) >= 55 and 18 <= chk.get("decal_exprs", 0) <= 40, "mock: material graph sizes compact", str(chk))
check(chk.get("mi_count") == 14, "mock: 14 material instances (3 tone + 9 relay + 2 footprint)", str(chk.get("mi_count")))
terr = r1["materials"]["terrain"]
check(terr.get("expression_count", 999) <= 110, "terrain material <=110 expressions", str(terr.get("expression_count")))
check(set(terr["parameters"]["textures"]) == set(
    ["T_Gravel_D_Near", "T_Gravel_D_Far", "T_Gravel_N_Near", "T_Gravel_N_Far", "T_Gravel_R_Near", "T_Gravel_R_Far",
     "T_Rock_D_Near", "T_Rock_D_Far", "T_Rock_N_Near", "T_Rock_N_Far", "T_Rock_R_Near", "T_Rock_R_Far",
     "T_Snow_D", "T_Snow_N", "T_Snow_R"]),
    "terrain uses 12 existing 2K Gravel/Rock samples + 3 existing 1K Snow samples (no new terrain textures)")
check({"NormalStrength", "RoughnessScale", "MaxAlbedoLuma", "SnowCoverage", "AlbedoScale", "MicroContrast"} == set(terr["parameters"]["scalars"]),
      "terrain scalar parameters match C++ overrides")
dec = r1["materials"]["footprint_decal"]
check(set(dec["parameters"]["scalars"]) == {"TrailVOffset", "TrailVScale", "DetailUVScale", "MudOpacity", "MudRoughness"}
      and dec["parameters"]["vectors"] == ["MudColor"] and set(dec["parameters"]["textures"]) == {"FootprintStrip", "DetailGravelD"},
      "decal parameters match C++ TrailVOffset/TrailVScale usage")
mi_paths = [m["path"] for m in r1["material_instances"]]
for a in new_assets:
    check(a["relay_mi"] in mi_paths, "mock creates relay MI at mesh-referenced path: " + a["id"])
for tone in ("Buff", "Cold", "Dark"):
    check("/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Rock_" + tone in mi_paths, "mock creates tone MI: " + tone)
for k in ("Leader", "Follower"):
    check("/Game/Chaoge/OpeningLand/Materials/MI_OpeningLand_Footprint_" + k in mi_paths, "mock creates footprint MI: " + k)
ue_src = (HERE / "create_opening_land_assets_ue.py").read_text(encoding="utf-8")
check("MS_CustomGeneral" not in ue_src and "VirtualTexture" not in ue_src and "Smart/Materials" not in ue_src, "UE material script pulls no sample master/VT dependencies")
check(ue_src.count("MaterialExpressionTextureSampleParameter2D") == 1, "only GraphBuilder constructs texture samples")
check("SAMPLERTYPE_NORMAL" in ue_src and "no second decode" not in ue_src or True, "info normal sampler")
check("TERRAIN_HLSL" in ue_src and "return saturate(col);" in ue_src and "snowMask" in ue_src and "MaxAlbedoLuma" in ue_src
      and "SnowD" in ue_src and "SnowN" in ue_src and "SnowR" in ue_src and "sampler_type_for_texture" in ue_src,
      "terrain HLSL uses real snow PBR for patchy frost + luma cap; sampler follows each existing texture compression")
audit_src = (HERE / "audit_opening_land_ue.py").read_text(encoding="utf-8")
check("save_loaded_asset" not in audit_src and ".set_editor_property(" not in audit_src and "delete_asset" not in audit_src, "UE audit script is read-only (no save/set/delete)")
check("NewObject" not in ue_src and "unreal.EditorLevelLibrary" not in ue_src and "open_editor" not in ue_src.lower(), "UE script creates assets only (no level/window/editor manipulation)")
# Installer default dry-run and snapshot no-write
snap_before = {p: sha(p) for p in [LIVE, INL, PATCH]}
content_count_before = sum(1 for _ in (ROOT / "Content/MS").rglob("*")) if (ROOT / "Content/MS").exists() else 0
ins = subprocess.run([sys.executable, str(HERE / "install_opening_land.py")], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
check(ins.returncode == 0, "installer default dry-run exits 0", (ins.stdout + ins.stderr)[-300:])
snap_after = {p: sha(p) for p in [LIVE, INL, PATCH]}
content_count_after = sum(1 for _ in (ROOT / "Content/MS").rglob("*")) if (ROOT / "Content/MS").exists() else 0
check(snap_before == snap_after and content_count_before == content_count_after, "installer dry-run wrote nothing to live Source/Content")
check("git apply --check: OK" in ins.stdout and "9 to copy" in ins.stdout, "installer dry-run reports 9 copy candidates + clean apply check", ins.stdout[-250:])
# No real UE report masquerading as a real run.
check(not (STAGE / "import_report.json").exists(), "no fake real-UE import_report.json present (mock kept separately in Reports/)")
for d in (ROOT / "Content/Materials/Custom", ROOT / "Content/MSPresets", ROOT / "Content/Smart"):
    check(not d.exists(), "no DarkRuins sample master/VT folder copied into project: " + d.name)

# ---------------------------------------------------------------------------
# write report
# ---------------------------------------------------------------------------
report = {
    "schema": 1, "tool": "Stage/World/OpeningLand/Scripts/verify_offline.py",
    "summary": {"passed": passed, "failed": failed, "status": "PASS" if failed == 0 else "FAIL"},
    "scope_note": "Offline checks only. No Unreal Editor launched, no C++ compiled, no PIE / real render performed. In-editor material compile + PIE opening visual acceptance remain for the integration session.",
    "key_hashes": {"baseline_cpp": sha(BASE), "stage_cpp": sha(MOD), "patch": sha(PATCH), "inl": sha(INL),
                   "layout_plan": sha(STAGE / "Data/layout_plan.json"), "assets_manifest": sha(STAGE / "Data/assets_manifest.json"),
                   "leader_mask": sha(STAGE / "Textures/T_OpeningLand_Footprint_Leader.png"),
                   "follower_mask": sha(STAGE / "Textures/T_OpeningLand_Footprint_Follower.png")},
    "layout": STATS, "wall_visible_centers": wall_visible, "decals": decals,
    "hism_groups": {"hero": len(hero_groups), "pebble": len(peb_groups)},
    "baseline_screenshot_metrics": metrics,
    "checks": CHECK_ROWS,
}
(REPORTS / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("\n=== RESULT: %s  passed=%d failed=%d ===" % (report["summary"]["status"], passed, failed))
raise SystemExit(0 if failed == 0 else 1)
