#!/usr/bin/env python3
"""PalaceArt main builder (Blender 5.2 LTS, background/factory-startup).

Creates, entirely offline inside Stage/World/PalaceArt:
  - SM_Palace_BlackPyramid_LOD0/1/2/3
  - SM_Palace_GateTunnel_LOD0/1/2
  - SM_Palace_GateFlanks_LOD0/1/2  (real Poly Haven CC0 scans)
  - collision meshes
  - editable .blend at Blender/Chaoge_PalaceArt.blend

Local coordinate frame (metres, Blender numeric = intended UE local numeric):
  +X = inward (portal -> pyramid centre)
  +Y = lateral (right when facing inward; matches runtime LatX/LatZ)
  +Z = up
  origin = portal centre at runtime PyramidGround = 37.60 m
  runtime world = (661.5, -151.9, 37.6) + X*Inward + Y*Lateral + Z*Up
"""
from __future__ import annotations

import bpy
import bmesh
import math
import random
import json
import os
import sys
import time
import shutil
from pathlib import Path
from mathutils import Vector, Matrix, noise as mnoise

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Source"
TEX = ROOT / "Exports" / "Textures"
EXPORTS = ROOT / "Exports"
COLL = EXPORTS / "Collision"
BLEND_DIR = ROOT / "Blender"
BUILD = ROOT / "Build"
for d in (EXPORTS, COLL, BLEND_DIR, BUILD):
    d.mkdir(parents=True, exist_ok=True)

T0 = time.time()


def log(*a):
    print("[PALACE %7.1fs]" % (time.time() - T0), *a, flush=True)


# ---------------------------------------------------------------------------
# Alignment constants (runtime metres; verified against Generated/ThreeBodyWorldData)
# ---------------------------------------------------------------------------
PORTAL_X, PORTAL_Z = 661.5, -151.9
PYR_CX, PYR_CZ = 676.0, -208.0
PYR_GROUND = 37.6
D = math.hypot(PYR_CX - PORTAL_X, PYR_CZ - PORTAL_Z)  # 57.943594... corner radius at tier 1 base
INWARD = Vector(((PYR_CX - PORTAL_X) / D, (PYR_CZ - PORTAL_Z) / D, 0.0))
LATERAL = Vector((INWARD.y * -1.0 if False else (PYR_CZ - PORTAL_Z) / D * -1.0, (PYR_CX - PORTAL_X) / D, 0.0))
# Runtime LatX = OutZ, LatZ = -OutX, Out = -Inward
LATERAL = Vector(((-INWARD.y) * 1.0, INWARD.x * 1.0, 0.0))
if LATERAL.x < 0:
    LATERAL = -LATERAL  # runtime (0.9683, 0.25) is +X-dominant
UP = Vector((0.0, 0.0, 1.0))
YAW_RAD = math.atan2(INWARD.y, INWARD.x)
YAW_DEG = math.degrees(YAW_RAD)
PLINTH_R = 58.9866
# (r_bottom, z_bottom, r_top, z_top, r_ledge, z_ledge_top); z relative to 37.6 m
LEVELS = [
    (57.9436, 0.200, 51.0234, 13.663, 50.1212, 14.213),
    (50.1212, 14.213, 43.3551, 27.157, 42.5885, 27.707),
    (42.5885, 27.707, 35.9818, 40.132, 35.3456, 40.682),
    (35.3456, 40.682, 28.9034, 52.588, 28.3924, 53.138),
    (28.3924, 53.138, 22.1200, 64.525, 21.7288, 65.075),
    (21.7288, 65.075, 15.6315, 75.943, 15.3551, 76.493),
    (15.3551, 76.493, 9.4379, 86.842, 9.2710, 87.392),
    (9.2710, 87.392, 4.1291, 96.184, 4.0561, 96.734),
    (4.0561, 96.734, 0.0, 104.000, None, None),
]
APEX = Vector((D, 0.0, 104.0))

# Gate / tunnel dimensions
FLOOR_Z = 0.30
DOOR_HALF = 1.525
DOOR_CLEAR_H = 1.68
DOOR_TOP = FLOOR_Z + DOOR_CLEAR_H  # 1.98
TUN_CEIL_Z = 2.65
X_LINTEL_BACK = 1.34
TUN_START = 1.30
TUN_END = 45.60
FRAME_END = 46.30
TUN_LEN = 46.0
EXCL_CENTER = (-0.35, 4.45, -4.95, 4.95, -0.5, 6.85)  # xmin xmax ymin ymax zmin zmax for skipping pyramid block centres

# Template directory (in memory)
TPLS = {}
MAT_DEFS = {}
MATS = {}
# One real-world UV tile scale per material (metres per 2K texture repeat); all geometry uses these
GLOBAL_TILE = {"Basalt": 4.0, "Aged": 3.4, "Tunnel": 3.2, "Floor": 3.4, "Core": 4.0,
               "Bronze": 1.2, "PreviewGround": 12.0, "PreviewBlack": 1.0}


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def fbm(x, y, seed):
    return (
        0.58 * mnoise.noise(Vector((x + seed * 1.37, y + seed * 0.73, seed * 2.11)))
        + 0.30 * mnoise.noise(Vector((x * 2.13 + 11.3, y * 2.29 - 4.7, seed * 1.41)))
        + 0.12 * mnoise.noise(Vector((x * 4.61 - 3.1, y * 4.37 + 9.2, seed * 0.59)))
    )


def dist_point_seg(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    denom = vx * vx + vy * vy
    t = 0.0 if denom < 1e-12 else max(0.0, min(1.0, (wx * vx + wy * vy) / denom))
    qx, qy = ax + t * vx, ay + t * vy
    return math.hypot(px - qx, py - qy)


# ---------------------------------------------------------------------------
# Scene / materials
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0


def new_collection(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def load_image(path: Path, color: str = "sRGB"):
    img = bpy.data.images.load(str(path), check_existing=True)
    try:
        img.colorspace_settings.name = color
    except Exception:
        pass
    return img


def make_stone_material(name, bc_path, r_path, normal_gl_path, ao_path=None, normal_strength=1.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (160, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Specular IOR Level"].default_value = spec
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bc = nodes.new("ShaderNodeTexImage")
    bc.location = (-560, 260)
    bc.image = load_image(Path(bc_path), "sRGB")
    links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    rr = nodes.new("ShaderNodeTexImage")
    rr.location = (-560, -20)
    rr.image = load_image(Path(r_path), "Non-Color")
    links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])
    nn = nodes.new("ShaderNodeTexImage")
    nn.location = (-560, -320)
    nn.image = load_image(Path(normal_gl_path), "Non-Color")
    nm = nodes.new("ShaderNodeNormalMap")
    nm.location = (-200, -320)
    nm.inputs["Strength"].default_value = normal_strength
    links.new(nn.outputs["Color"], nm.inputs["Color"])
    links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if ao_path and Path(ao_path).exists():
        ao = nodes.new("ShaderNodeTexImage")
        ao.location = (-560, 540)
        ao.image = load_image(Path(ao_path), "Non-Color")
    return m


def make_bronze_material():
    """Oxidized cast-bronze PBR: texture maps carry verdigris, soot, brushed streaks, roughness & metallic."""
    m = bpy.data.materials.new("M_Palace_Bronze")
    m.use_nodes = True
    m.use_backface_culling = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    for n in list(nodes):
        nodes.remove(n)
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (520, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (160, 0)
    bsdf.inputs["Specular IOR Level"].default_value = 0.5
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bdir = TEX / "Bronze"
    bc = nodes.new("ShaderNodeTexImage"); bc.location = (-560, 300); bc.image = load_image(bdir / "T_Palace_Bronze_BC.png", "sRGB")
    links.new(bc.outputs["Color"], bsdf.inputs["Base Color"])
    rr = nodes.new("ShaderNodeTexImage"); rr.location = (-560, 20); rr.image = load_image(bdir / "T_Palace_Bronze_R.png", "Non-Color")
    links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])
    mm = nodes.new("ShaderNodeTexImage"); mm.location = (-560, -240); mm.image = load_image(bdir / "T_Palace_Bronze_M.png", "Non-Color")
    links.new(mm.outputs["Color"], bsdf.inputs["Metallic"])
    nn = nodes.new("ShaderNodeTexImage"); nn.location = (-560, -520); nn.image = load_image(bdir / "T_Palace_Bronze_N_GL.png", "Non-Color")
    nm = nodes.new("ShaderNodeNormalMap"); nm.location = (-200, -480); nm.inputs["Strength"].default_value = 1.0
    links.new(nn.outputs["Color"], nm.inputs["Color"]); links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def make_scan_material(sid):
    name = f"M_Scan_{sid}"
    m = make_stone_material(
        name,
        TEX / "Scans" / sid / f"T_Scan_{sid}_BC.jpg",
        TEX / "Scans" / sid / f"T_Scan_{sid}_R.jpg",
        TEX / "Scans" / sid / f"T_Scan_{sid}_N_GL.jpg",
        TEX / "Scans" / sid / f"T_Scan_{sid}_AO.jpg",
        normal_strength=1.0,
        spec=0.48,
    )
    return m


def setup_materials():
    STONE = TEX / "Stone"
    MATS["Basalt"] = make_stone_material(
        "M_Palace_Basalt",
        STONE / "T_Palace_Basalt_BC.png",
        STONE / "T_Palace_Basalt_R.png",
        STONE / "T_Palace_Basalt_N_GL.png",
        STONE / "T_Palace_Basalt_AO.png",
        normal_strength=1.0,
    )
    MATS["Tunnel"] = make_stone_material(
        "M_Palace_Tunnel",
        STONE / "T_Palace_Tunnel_BC.png",
        STONE / "T_Palace_Tunnel_R.png",
        STONE / "T_Palace_Tunnel_N_GL.png",
        STONE / "T_Palace_Tunnel_AO.png",
        normal_strength=1.0,
    )
    MATS["Aged"] = make_stone_material(
        "M_Palace_Aged",
        STONE / "T_Palace_Outcrop_BC.png",
        STONE / "T_Palace_Outcrop_R.png",
        STONE / "T_Palace_Outcrop_N_GL.png",
        STONE / "T_Palace_Outcrop_AO.png",
        normal_strength=1.0,
    )
    MATS["Floor"] = make_stone_material(
        "M_Palace_Floor",
        STONE / "T_Palace_Floor_BC.png",
        STONE / "T_Palace_Floor_R.png",
        STONE / "T_Palace_Floor_N_GL.png",
        STONE / "T_Palace_Floor_AO.png",
        normal_strength=1.0,
    )
    MATS["Core"] = make_stone_material(
        "M_Palace_Core",
        STONE / "T_Palace_Core_BC.png",
        STONE / "T_Palace_Basalt_R.png",
        STONE / "T_Palace_Basalt_N_GL.png",
        STONE / "T_Palace_Basalt_AO.png",
        normal_strength=0.85,
        spec=0.35,
    )
    MATS["Bronze"] = make_bronze_material()
    MATS["PreviewGround"] = make_stone_material(
        "M_Preview_Ground",
        STONE / "T_Palace_Outcrop_BC.png",
        STONE / "T_Palace_Outcrop_R.png",
        STONE / "T_Palace_Outcrop_N_GL.png",
        normal_strength=0.8,
    )
    MATS["PreviewBlack"] = bpy.data.materials.new("M_Preview_Black")
    MATS["PreviewBlack"].use_nodes = True
    b = MATS["PreviewBlack"].node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.002, 0.002, 0.0025, 1.0)
    b.inputs["Roughness"].default_value = 1.0
    b.inputs["Specular IOR Level"].default_value = 0.0
    for sid in SCAN_IDS:
        MATS[f"Scan_{sid}"] = make_scan_material(sid)


# ---------------------------------------------------------------------------
# Block template generation
# ---------------------------------------------------------------------------
def _beveled_cube_mesh(w, h, d, cuts, bevel, seg, taper):
    """Return (verts_local:list[Vector], faces:list[tuple]) for beveled/subdivided cube."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        x, y, z = v.co.x * w, v.co.y * h, v.co.z * d
        # slight hand-dressed trapezoid / skew before cutting corners
        if taper:
            fx = 1.0 + taper[0] * (1.0 if z > 0 else -1.0)
            fy = 1.0 + taper[1] * (1.0 if z > 0 else -1.0)
            x *= fx
            y = y * fy + taper[2] * z
        v.co = Vector((x, y, z))
    if cuts > 0:
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
    me = bpy.data.meshes.new("_tmp_block")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("_tmp_block", me)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = bevel
    mod.segments = seg
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(48.0)
    mod.use_clamp_overlap = True
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me2 = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=deps)
    verts = [v.co.copy() for v in me2.vertices]
    faces = [tuple(p.vertices) for p in me2.polygons]
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(me)
    bpy.data.meshes.remove(me2)
    return verts, faces


def make_template(name, dims, seed, cuts=0, bevel=0.05, seg=1, noise_amp=0.012, pits=1, cracks=0,
                  wear_bottom=0.0, front_flat=False, irregular=0.02, floor_flat=False, top_flat=False,
                  chips=0, chip_depth=(0.025, 0.065)):
    w, h, d = dims
    rng = random.Random(seed)
    taper = None if cuts > 0 else (rng.uniform(-irregular, irregular), rng.uniform(-irregular, irregular), rng.uniform(-irregular * 0.5, irregular * 0.5))
    if cuts > 0:
        taper = (rng.uniform(-0.008, 0.008), rng.uniform(-0.008, 0.008), rng.uniform(-0.006, 0.006))
    verts, faces = _beveled_cube_mesh(w, h, d, cuts, bevel, seg, taper)
    if cuts > 0 and not floor_flat and not front_flat:
        hd = d * 0.5
        inset_x = w * 0.5 - bevel
        inset_y = h * 0.5 - bevel
        # pits and cracks live inside the front face
        pit_specs = []
        for _ in range(pits):
            px = rng.uniform(-0.36, 0.36) * w
            py = rng.uniform(-0.32, 0.32) * h
            pr = rng.uniform(0.045, 0.11) * min(w, h)
            pd = rng.uniform(0.010, 0.026) * min(1.0, noise_amp / 0.022)
            pit_specs.append((px, py, pr, pd))
        crack_specs = []
        for _ in range(cracks):
            # diagonal-ish crack crossing part of the face
            side = rng.choice([-1, 1])
            ax = -side * rng.uniform(0.22, 0.44) * w
            ay = rng.uniform(-0.28, 0.05) * h
            bx = side * rng.uniform(0.15, 0.42) * w
            by = ay + rng.uniform(0.28, 0.58) * h * rng.choice([-1, 1])
            bx = max(-0.42 * w, min(0.42 * w, bx))
            by = max(-0.40 * h, min(0.40 * h, by))
            cw = rng.uniform(0.025, 0.05) * min(w, h) * 0.5
            cd = rng.uniform(0.028, 0.055) * (0.7 + 0.5 * min(1.0, noise_amp / 0.022))
            crack_specs.append((ax, ay, bx, by, max(0.018, cw), cd))
        for v in verts:
            if abs(v.z - hd) < 0.0035:
                margin = min(inset_x - abs(v.x), inset_y - abs(v.y))
                wt = smoothstep(0.0, max(bevel * 2.2, 0.035), margin)
                if wt <= 0.0:
                    continue
                nz = fbm(v.x * 7.3, v.y * 8.1, seed + 1.7)
                nz2 = fbm(v.x * 19.0, v.y * 17.0, seed + 5.3)
                dz = noise_amp * (0.72 * nz + 0.28 * nz2)
                # gentle chisel flutes on planar hero faces
                dz += 0.16 * noise_amp * math.sin(v.x * 23.0 + v.y * 5.0 + seed) * (0.5 + 0.5 * fbm(v.x * 3.1, v.y * 3.7, seed + 9.0))
                for (px, py, pr, pd) in pit_specs:
                    dd = ((v.x - px) ** 2 + (v.y - py) ** 2) / (2.0 * pr * pr)
                    dz -= pd * math.exp(-min(dd, 30.0))
                for (ax, ay, bx, by, cw, cd) in crack_specs:
                    ds = dist_point_seg(v.x, v.y, ax, ay, bx, by)
                    dz -= cd * math.exp(-0.5 * (ds / cw) ** 2)
                v.z += wt * dz
    if chips > 0:
        # geometric edge/corner spalling on the visible face (front +Z local); pushes material inward only
        hd = d * 0.5
        for _ in range(chips):
            if rng.random() < 0.5:
                sx = rng.choice((-1, 1)); sy = rng.choice((-1, 1))
                r = min(rng.uniform(0.11, 0.22) * max(1.0, min(w, h) / 1.15), 0.42 * min(w, h))
                depth = rng.uniform(*chip_depth)
                chipc = Vector((sx * w * 0.5, sy * h * 0.5, hd))
                inward = Vector((-sx * 0.72, -sy * 0.72, -0.40)).normalized()
            else:
                sy = rng.choice((-1, 1))
                cx = rng.uniform(-0.36 * w, 0.36 * w)
                r = min(rng.uniform(0.09, 0.18) * max(1.0, w / 2.0), 0.5 * w)
                depth = rng.uniform(*chip_depth)
                chipc = Vector((cx, sy * h * 0.5, hd))
                inward = Vector((0.0, -sy * 0.82, -0.42)).normalized()
            for v in verts:
                dist = (v - chipc).length
                if dist < r:
                    wt = (1.0 - dist / r) ** 1.6
                    v += inward * depth * wt
    if wear_bottom > 0.0:
        hb = -h * 0.5
        inset_x = w * 0.5 - bevel
        inset_z = d * 0.5 - bevel
        for v in verts:
            if abs(v.y - hb) < 0.0035:
                margin = min(inset_x - abs(v.x), inset_z - abs(v.z))
                wt = smoothstep(0.0, max(bevel * 2.2, 0.04), margin)
                if wt <= 0.0:
                    continue
                # load wear: more material lost near both bearing ends and where micro-spalls occur
                endw = smoothstep(0.12 * w, 0.5 * w, abs(v.x))
                n = 0.5 + 0.5 * fbm(v.x * 8.0, v.z * 10.0, seed + 21.3)
                v.y += wt * wear_bottom * (0.28 + 0.45 * endw + 0.27 * n)
    tris = sum(len(f) - 2 for f in faces)
    tpl = {"name": name, "dims": (w, h, d), "verts": verts, "faces": faces, "tris": tris}
    TPLS[name] = tpl
    return tpl


def build_template_pools():
    rng = random.Random(20261222)
    # normal ashlar (44 tris each, beveled and slightly trapezoid)
    for i in range(16):
        w = rng.uniform(1.75, 2.60)
        h = rng.uniform(0.88, 1.14)
        d = rng.uniform(0.46, 0.58)
        make_template(f"t_norm_{i:02d}", (w, h, d), 1000 + i, cuts=0, bevel=rng.uniform(0.045, 0.07), seg=1, irregular=0.035,
                      chips=1, chip_depth=(0.020, 0.050))
    # hero ashlar for the near-portal flank of the pyramid (double-segment bevel, 84 tris, chipped corners)
    for i in range(12):
        w = rng.uniform(1.16, 1.64)
        h = rng.uniform(0.80, 1.00)
        d = rng.uniform(0.44, 0.52)
        make_template(f"t_hero_{i:02d}", (w, h, d), 2000 + i, cuts=0, bevel=0.048, seg=2, irregular=0.032,
                      chips=2, chip_depth=(0.035, 0.078))
    # raw large-block templates (12 tris) for far/upper/back faces and LOD1/2
    for i in range(8):
        tpl = {"name": f"t_raw_{i}", "dims": (1.0, 1.0, 1.0),
               "verts": [Vector((x, y, z)) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)],
               "faces": [tuple(f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))],
               "tris": 12}
        TPLS[tpl["name"]] = tpl
    # shelf coping slabs (front = top face)
    for i in range(8):
        w = rng.uniform(1.55, 2.10)   # tangent length
        h = rng.uniform(0.86, 1.08)   # radial depth
        d = rng.uniform(0.23, 0.29)   # thickness
        make_template(f"t_shelf_{i}", (w, h, d), 3000 + i, cuts=0, bevel=0.04, seg=1, irregular=0.025,
                      chips=1, chip_depth=(0.022, 0.050))
    # vertical ledge risers
    for i in range(8):
        w = rng.uniform(1.65, 2.25)
        h = 0.55
        d = rng.uniform(0.46, 0.58)
        make_template(f"t_riser_{i}", (w, h, d), 3100 + i, cuts=0, bevel=0.04, seg=1, irregular=0.02,
                      chips=1, chip_depth=(0.022, 0.050))
    # plinth skirt blocks
    for i in range(8):
        w = rng.uniform(2.05, 2.75)
        h = 0.55
        d = rng.uniform(0.55, 0.68)
        make_template(f"t_plinth_{i}", (w, h, d), 3200 + i, cuts=0, bevel=0.05, seg=1, irregular=0.025,
                      chips=1, chip_depth=(0.028, 0.062))
    # tunnel wall / corbel / ceiling / floor pools
    for i in range(8):
        make_template(f"t_twall_lo_{i}", (1.60, 0.60, 0.50), 4000 + i, cuts=0, bevel=0.05, seg=1, irregular=0.028,
                      chips=1, chip_depth=(0.022, 0.050))
        make_template(f"t_twall_hi_{i}", (1.05, 0.60, 0.50), 4100 + i, cuts=2, bevel=0.036, seg=2, noise_amp=0.016, pits=2, cracks=0,
                      chips=2, chip_depth=(0.030, 0.065))
        make_template(f"t_corb1_{i}", (1.85, 0.26, 0.42), 4200 + i, cuts=0, bevel=0.034, seg=1, irregular=0.020,
                      chips=1, chip_depth=(0.018, 0.038))
        make_template(f"t_corb2_{i}", (1.85, 0.29, 0.52), 4300 + i, cuts=0, bevel=0.034, seg=1, irregular=0.020,
                      chips=1, chip_depth=(0.018, 0.038))
    for i in range(6):
        make_template(f"t_ceil_{i}", (3.46, 1.90, 0.33), 4400 + i, cuts=0, bevel=0.04, seg=1, irregular=0.022, front_flat=True,
                      chips=1, chip_depth=(0.018, 0.035))
        make_template(f"t_flr_c_{i}", (1.58, 1.22, 0.24), 4500 + i, cuts=0, bevel=0.03, seg=1, irregular=0.010, floor_flat=True,
                      chips=1, chip_depth=(0.012, 0.028))
        make_template(f"t_flr_s_{i}", (0.85, 1.22, 0.24), 4600 + i, cuts=0, bevel=0.03, seg=1, irregular=0.010, floor_flat=True,
                      chips=1, chip_depth=(0.012, 0.028))
    log("template pools built:", len(TPLS))


# ---------------------------------------------------------------------------
# Assembler
# ---------------------------------------------------------------------------
DIR_FRAMES = {
    "nx": (Vector((0, -1, 0)), Vector((0, 0, 1)), Vector((-1, 0, 0))),
    "px": (Vector((0, 1, 0)), Vector((0, 0, 1)), Vector((1, 0, 0))),
    "ny": (Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0))),
    "py": (Vector((-1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0))),
    "pz": (Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))),
    "nz": (Vector((0, 1, 0)), Vector((1, 0, 0)), Vector((0, 0, -1))),
}


def frame_matrix(u, v, n):
    # columns u, v, n
    return Matrix(((u.x, v.x, n.x), (u.y, v.y, n.y), (u.z, v.z, n.z)))


class Assembler:
    def __init__(self, name):
        self.name = name
        self.verts = []
        self.faces = []
        self.uvs = []
        self.mat_idx = []
        self.mats = []
        self.mat_map = {}
        self.tri_count = 0
        self.block_boxes = []  # AABBs for LOD0 clearance QA
        self.counter = 0

    def _mat(self, mat_key):
        if mat_key not in self.mat_map:
            self.mat_map[mat_key] = len(self.mats)
            self.mats.append(mat_key)
        return self.mat_map[mat_key]

    def add_template(self, tpl, center, frame, mat_key, tile=2.4, uv_off=None, scale=(1.0, 1.0, 1.0),
                     bounds=None, record_box=True):
        """tpl centered at origin; frame=(u,v,n); vertex -> center + R * (scale * p)."""
        u, v, n = frame
        R = frame_matrix(u, v, n)
        su, sv, sn = scale
        base = len(self.verts)
        local_scaled = [Vector((p.x * su, p.y * sv, p.z * sn)) for p in tpl["verts"]]
        world = [center + R @ p for p in local_scaled]
        self.verts.extend([(p.x, p.y, p.z) for p in world])
        rng = random.Random(self.counter * 7919 + len(self.faces) * 31 + 17)
        if uv_off is None:
            uv_off = (rng.random() * 13.0, rng.random() * 13.0)
        tile = GLOBAL_TILE.get(mat_key, tile)
        uv_rot = rng.randrange(4)
        mi = self._mat(mat_key)
        for f in tpl["faces"]:
            pts = [local_scaled[i] for i in f]
            # local face normal via Newell
            nx = ny = nz = 0.0
            for a in range(len(pts)):
                p0, p1 = pts[a], pts[(a + 1) % len(pts)]
                nx += (p0.y - p1.y) * (p0.z + p1.z)
                ny += (p0.z - p1.z) * (p0.x + p1.x)
                nz += (p0.x - p1.x) * (p0.y + p1.y)
            ax = max(range(3), key=lambda i: abs((nx, ny, nz)[i]))
            if ax == 2:
                iu, iv = 0, 1
            elif ax == 0:
                iu, iv = 1, 2
            else:
                iu, iv = 0, 2
            sgn = -1.0 if (nx, ny, nz)[ax] < 0 else 1.0
            fuv = []
            for p in pts:
                a = p[iu] * sgn
                b = p[iv]
                if uv_rot == 1:
                    a, b = -b, a
                elif uv_rot == 2:
                    a, b = -a, -b
                elif uv_rot == 3:
                    a, b = b, -a
                fuv.append((a / tile + uv_off[0], b / tile + uv_off[1]))
            self.faces.append(tuple(base + i for i in f))
            self.uvs.append(fuv)
            self.mat_idx.append(mi)
        self.tri_count += tpl["tris"]
        self.counter += 1
        if record_box:
            if bounds is not None:
                self.block_boxes.append(bounds)
            else:
                xs = [p.x for p in world]
                ys = [p.y for p in world]
                zs = [p.z for p in world]
                self.block_boxes.append((min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))

    def add_box(self, xr, yr, zr, mat_key, tile=3.0, record_box=True, uv_off=(0.0, 0.0)):
        tile = GLOBAL_TILE.get(mat_key, tile)
        x0, x1 = sorted(xr)
        y0, y1 = sorted(yr)
        z0, z1 = sorted(zr)
        base = len(self.verts)
        vs = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
              (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        self.verts.extend(vs)
        fs = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        mi = self._mat(mat_key)
        for f in fs:
            self.faces.append(tuple(base + i for i in f))
            # box projection
            pts = [Vector(vs[i]) for i in f]
            nx = ny = nz = 0.0
            for a in range(4):
                p0, p1 = pts[a], pts[(a + 1) % 4]
                nx += (p0.y - p1.y) * (p0.z + p1.z)
                ny += (p0.z - p1.z) * (p0.x + p1.x)
                nz += (p0.x - p1.x) * (p0.y + p1.y)
            ax = max(range(3), key=lambda i: abs((nx, ny, nz)[i]))
            iu, iv = ((0, 1) if ax == 2 else (1, 2) if ax == 0 else (0, 2))
            self.uvs.append([(p[iu] / tile + uv_off[0], p[iv] / tile + uv_off[1]) for p in pts])
            self.mat_idx.append(mi)
        self.tri_count += 12
        self.counter += 1
        if record_box:
            self.block_boxes.append((x0, x1, y0, y1, z0, z1))

    def add_raw_mesh(self, verts, faces, mat_key, tile=2.4, uv_off=(0.0, 0.0)):
        tile = GLOBAL_TILE.get(mat_key, tile)
        base = len(self.verts)
        self.verts.extend([(p[0], p[1], p[2]) for p in verts])
        mi = self._mat(mat_key)
        for f in faces:
            self.faces.append(tuple(base + i for i in f))
            pts = [Vector(verts[i]) for i in f]
            nx = ny = nz = 0.0
            for a in range(len(pts)):
                p0, p1 = pts[a], pts[(a + 1) % len(pts)]
                nx += (p0.y - p1.y) * (p0.z + p1.z)
                ny += (p0.z - p1.z) * (p0.x + p1.x)
                nz += (p0.x - p1.x) * (p0.y + p1.y)
            ax = max(range(3), key=lambda i: abs((nx, ny, nz)[i]))
            iu, iv = ((0, 1) if ax == 2 else (1, 2) if ax == 0 else (0, 2))
            self.uvs.append([(p[iu] / tile + uv_off[0], p[iv] / tile + uv_off[1]) for p in pts])
            self.mat_idx.append(mi)
        self.tri_count += sum(len(f) - 2 for f in faces)
        self.counter += 1

    def to_object(self, name, collection):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.verts, [], self.faces)
        me.update()
        uv = me.uv_layers.new(name="UVMap")
        li = 0
        # from_pydata preserves face and loop order
        for pidx, poly in enumerate(me.polygons):
            poly.material_index = self.mat_idx[pidx]
            poly.use_smooth = False
            fuv = self.uvs[pidx]
            for k, loop_idx in enumerate(poly.loop_indices):
                uv.data[loop_idx].uv = fuv[k]
        me.update()
        for mk in self.mats:
            me.materials.append(MATS[mk])
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        ob["palace_tris"] = self.tri_count
        ob["palace_blocks"] = self.counter
        log(f"object {name}: verts={len(me.vertices)} faces={len(me.polygons)} tris={self.tri_count} blocks={self.counter} mats={self.mats}")
        return ob


def scaled_pool_add(asm, pool_prefix, n, center, frame, target_dims, mat_key, tile, rng, bounds=None, record_box=True):
    """Pick pool template, non-uniformly scale to target_dims=(u,v,n) and add."""
    idx = rng.randrange(n)
    tpl = TPLS[f"{pool_prefix}{idx:02d}" if n >= 10 else f"{pool_prefix}{idx}"]
    W, H, Dd = tpl["dims"]
    tu, tv, tn = target_dims
    sc = (tu / W, tv / H, tn / Dd)
    asm.add_template(tpl, center, frame, mat_key, tile=tile, scale=sc, bounds=bounds, record_box=record_box)
    return tpl


def aabb_center_inside(b, s):
    cx = (b[0] + b[1]) * 0.5
    cy = (b[2] + b[3]) * 0.5
    cz = (b[4] + b[5]) * 0.5
    return s[0] <= cx <= s[1] and s[2] <= cy <= s[3] and s[4] <= cz <= s[5]


def aabb_overlap(b, s):
    return not (b[1] <= s[0] or b[0] >= s[1] or b[3] <= s[2] or b[2] >= s[3] or b[5] <= s[4] or b[4] >= s[5])


# ---------------------------------------------------------------------------
# Pyramid
# ---------------------------------------------------------------------------
def add_quad(asm, p0, p1, p2, p3, mat_key, tile=3.0, uv_off=(0.0, 0.0)):
    # explicit winding p0,p1,p2,p3; adds flat quad with box UV
    base = len(asm.verts)
    pts = [p0, p1, p2, p3]
    asm.verts.extend([(p.x, p.y, p.z) for p in pts])
    asm.faces.append((base, base + 1, base + 2, base + 3))
    nx = ny = nz = 0.0
    for a in range(4):
        a0, a1 = pts[a], pts[(a + 1) % 4]
        nx += (a0.y - a1.y) * (a0.z + a1.z)
        ny += (a0.z - a1.z) * (a0.x + a1.x)
        nz += (a0.x - a1.x) * (a0.y + a1.y)
    ax = max(range(3), key=lambda i: abs((nx, ny, nz)[i]))
    iu, iv = ((0, 1) if ax == 2 else (1, 2) if ax == 0 else (0, 2))
    asm.uvs.append([(p[iu] / tile + uv_off[0], p[iv] / tile + uv_off[1]) for p in pts])
    asm.mat_idx.append(asm._mat(mat_key))
    asm.tri_count += 2
    asm.counter += 1


DIRS = [(-1.0, 0.0), (0.0, -1.0), (1.0, 0.0), (0.0, 1.0)]


def tier_corners(r, z):
    return [Vector((D + dx * r, dy * r, z)) for dx, dy in DIRS]


def tier_side_geom(level_spec, side_idx):
    if isinstance(level_spec, (tuple, list)):
        rb, zb, rt, zt = level_spec[:4]
    else:
        rb, zb, rt, zt, rl, zl = LEVELS[level_spec]
    nk = (side_idx + 1) % 4
    A0 = Vector((D + DIRS[side_idx][0] * rb, DIRS[side_idx][1] * rb, zb))
    B0 = Vector((D + DIRS[nk][0] * rb, DIRS[nk][1] * rb, zb))
    A1 = Vector((D + DIRS[side_idx][0] * rt, DIRS[side_idx][1] * rt, zt))
    B1 = Vector((D + DIRS[nk][0] * rt, DIRS[nk][1] * rt, zt))
    Cb = (A0 + B0) * 0.5
    Ct = (A1 + B1) * 0.5
    vvec = Ct - Cb
    up_len = vvec.length
    vdir = vvec.normalized()
    uvec = (B0 - A0).normalized()
    ndir = uvec.cross(vdir).normalized()
    # ensure outward (away from centre axis at Cb)
    radial = Vector((Cb.x - D, Cb.y, 0.0))
    if ndir.dot(radial) < 0:
        ndir = -ndir
        uvec = -uvec
    L0 = (B0 - A0).length
    L1 = (B1 - A1).length

    def P(s, t):
        a0 = A0.lerp(B0, s)
        a1 = A1.lerp(B1, s)
        return a0.lerp(a1, t)

    return {"A0": A0, "B0": B0, "A1": A1, "B1": B1, "Cb": Cb, "Ct": Ct, "u": uvec, "v": vdir, "n": ndir,
            "up_len": up_len, "L0": L0, "L1": L1, "P": P, "frame": (uvec, vdir, ndir)}


def build_pyramid_core(asm, lod):
    """Continuous stepped core/quads, skipping cells covered by gatehouse."""
    inset = 0.24 if lod <= 1 else 0.10
    S = (-0.35, 4.45, -4.95, 4.95, -0.6, 6.85) if lod <= 2 else None
    cells_map = {0: {"u": 10, "v": 7}, 1: {"u": 7, "v": 5}, 2: {"u": 5, "v": 4}, 3: {"u": 3, "v": 2}}
    cells_u = cells_map.get(lod, {"u": 6, "v": 4})

    def add_side_grid(side_idx, rb, zb, rt, zt, inset_r, outward=True, nu=None, nv=None):
        g = tier_side_geom((rb, zb, rt, zt, None, None), side_idx)
        # rebuild with inset radii
        u, v, n = g["u"], g["v"], g["n"]
        A0 = Vector((D + DIRS[side_idx][0] * max(0.0, rb - inset_r), DIRS[side_idx][1] * max(0.0, rb - inset_r), zb))
        nk = (side_idx + 1) % 4
        B0 = Vector((D + DIRS[nk][0] * max(0.0, rb - inset_r), DIRS[nk][1] * max(0.0, rb - inset_r), zb))
        A1 = Vector((D + DIRS[side_idx][0] * max(0.0, rt - inset_r), DIRS[side_idx][1] * max(0.0, rt - inset_r), zt))
        B1 = Vector((D + DIRS[nk][0] * max(0.0, rt - inset_r), DIRS[nk][1] * max(0.0, rt - inset_r), zt))
        nu = nu or cells_u["u"]
        nv = nv or cells_u["v"]
        for iu in range(nu):
            for iv in range(nv):
                s0, s1 = iu / nu, (iu + 1) / nu
                t0, t1 = iv / nv, (iv + 1) / nv
                p00 = A0.lerp(B0, s0).lerp(A1.lerp(B1, s0), t0)
                p10 = A0.lerp(B0, s1).lerp(A1.lerp(B1, s1), t0)
                p11 = A0.lerp(B0, s1).lerp(A1.lerp(B1, s1), t1)
                p01 = A0.lerp(B0, s0).lerp(A1.lerp(B1, s0), t1)
                c = (p00 + p10 + p11 + p01) * 0.25
                if S and S[0] <= c.x <= S[1] and S[2] <= c.y <= S[3] and S[4] <= c.z <= S[5]:
                    continue
                # winding so normal points outward: with our frame u x v = n, grid s->u, t->v gives outward
                if outward:
                    add_quad(asm, p00, p10, p11, p01, "Core", tile=3.0)
                else:
                    add_quad(asm, p00, p01, p11, p10, "Core", tile=3.0)

    # plinth side (x from -0.35 to 0.20), core from plinth surface inset
    for k in range(4):
        add_side_grid(k, PLINTH_R, -0.35, PLINTH_R, 0.20, 0.18, nu=6, nv=1)
    # each tier slope + ledge shelf/riser
    for li, (rb, zb, rt, zt, rl, zl) in enumerate(LEVELS):
        for k in range(4):
            add_side_grid(k, rb, zb, rt, zt, inset)
            if rl is not None:
                # shelf at zt from rt-inset to rl-inset (horizontal, facing up)
                A0 = Vector((D + DIRS[k][0] * (rt - inset), DIRS[k][1] * (rt - inset), zt - 0.01))
                B0 = Vector((D + DIRS[(k + 1) % 4][0] * (rt - inset), DIRS[(k + 1) % 4][1] * (rt - inset), zt - 0.01))
                A1 = Vector((D + DIRS[k][0] * (rl - inset), DIRS[k][1] * (rl - inset), zt - 0.01))
                B1 = Vector((D + DIRS[(k + 1) % 4][0] * (rl - inset), DIRS[(k + 1) % 4][1] * (rl - inset), zt - 0.01))
                # ring sector: add two quads so skipped center logic applies
                cells = 8
                for iu in range(cells):
                    s0, s1 = iu / cells, (iu + 1) / cells
                    p00 = A0.lerp(B0, s0).lerp(A1.lerp(B1, s0), 0.0)
                    p10 = A0.lerp(B0, s1).lerp(A1.lerp(B1, s1), 0.0)
                    # inner at rl
                    q0 = A1.lerp(B1, s0)
                    q1 = A1.lerp(B1, s1)
                    c = (p00 + p10 + q1 + q0) * 0.25
                    if S and S[0] <= c.x <= S[1] and S[2] <= c.y <= S[3] and S[4] <= c.z <= S[5]:
                        continue
                    # horizontal quad, normal up: order tangent s then inward, check orientation
                    # p00->p10 is u tangent; p10->q1 is inward; u x inward = ? ensure +Z
                    nrm = (p10 - p00).cross(q1 - p10)
                    if nrm.z < 0:
                        add_quad(asm, p00, q0, q1, p10, "Core", tile=3.0)
                    else:
                        add_quad(asm, p00, p10, q1, q0, "Core", tile=3.0)
                # riser at rl from zt to zl (vertical, facing outward)
                for kk in range(2):
                    add_side_grid(k, rl, zt, rl, zl, inset, nu=8, nv=1)

    # bottom cap at plinth base (single full quad, visible only from below)
    bz = -0.35
    c0 = Vector((D - (PLINTH_R - inset), 0, bz))
    c1 = Vector((D, -(PLINTH_R - inset), bz))
    c2 = Vector((D + (PLINTH_R - inset), 0, bz))
    c3 = Vector((D, (PLINTH_R - inset), bz))
    add_quad(asm, c0, c3, c2, c1, "Core", tile=4.0)
    # top apex cap closing core
    rb, zb, rt, zt, rl, zl = LEVELS[-1]
    rr = rb - inset
    a0 = Vector((D - rr, 0, zb))
    a1 = Vector((D, -rr, zb))
    a2 = Vector((D + rr, 0, zb))
    a3 = Vector((D, rr, zb))
    apex = Vector((D, 0, zt))
    for i in range(4):
        # small upward cap (will be hidden by capstone); winding outward
        p = [a0, a1, a2, a3][i]
        q = [a0, a1, a2, a3][(i + 1) % 4]
        add_quad(asm, p, q, apex, apex, "Core", tile=3.0)


def build_pyramid_blocks(asm, lod):
    rng = random.Random(777000 + lod)
    tile_norm, tile_aged = 2.45, 2.15

    def choose_mat():
        # keep all pyramid face ashlars in the black basalt family (no random bright patches)
        return "Basalt", tile_norm

    def row_blocks(side_idx, g, tmax, s_start, s_end, course_h, width_range, pool, n_pool, depth,
                   tile_override=None, raw=False, gap=0.026, protrude_range=(0.035, 0.085)):
        L_at = lambda t: g["L0"] * (1.0 - t) + g["L1"] * t
        total_h = g["up_len"] * tmax
        n_courses = max(2, int(round(total_h / course_h)))
        cuts_t = [tmax * i / n_courses for i in range(n_courses + 1)]
        for i in range(1, n_courses):
            j = (cuts_t[i + 1] - cuts_t[i - 1]) * 0.06
            cuts_t[i] += rng.uniform(-j, j)
        for ci in range(n_courses):
            t0 = max(0.0, cuts_t[ci]); t1 = min(tmax, cuts_t[ci + 1])
            tm = (t0 + t1) * 0.5
            hgt = (t1 - t0) * g["up_len"] - gap
            if hgt < 0.24:
                continue
            Lm = L_at(tm)
            if Lm * (s_end - s_start) < 0.35:
                continue
            pos = s_start * Lm
            end = s_end * Lm
            cuts_s = [pos]
            while end - pos > width_range[1] * 1.45:
                w = rng.uniform(*width_range)
                pos += w
                if end - pos < width_range[0] * 0.65:
                    break
                cuts_s.append(pos)
            cuts_s.append(end)
            for bi in range(len(cuts_s) - 1):
                sm = (cuts_s[bi] + cuts_s[bi + 1]) * 0.5 / Lm
                wblk = (cuts_s[bi + 1] - cuts_s[bi]) - gap
                if wblk < 0.28:
                    continue
                c_face = g["P"](sm, tm)
                protr = rng.uniform(*protrude_range)
                center = c_face + g["n"] * (protr - depth * 0.5)
                if EXCL_CENTER[0] <= center.x <= EXCL_CENTER[1] and EXCL_CENTER[2] <= center.y <= EXCL_CENTER[3] and EXCL_CENTER[4] <= center.z <= EXCL_CENTER[5]:
                    continue
                mk, tile = choose_mat()
                if tile_override is not None:
                    tile = tile_override
                elif raw:
                    tile = tile * 1.12
                scaled_pool_add(asm, pool, n_pool, center, g["frame"], (wblk, hgt, depth), mk, tile, rng, record_box=False)

    def horizontal_frame(k):
        ca = Vector((D + DIRS[k][0], DIRS[k][1], 0.0))
        cb = Vector((D + DIRS[(k + 1) % 4][0], DIRS[(k + 1) % 4][1], 0.0))
        mid_dir = (((ca + cb) * 0.5 - Vector((D, 0, 0))).normalized())
        tdir = (cb - ca).normalized()
        nup = Vector((0, 0, 1))
        vdir = -mid_dir
        udir = nup.cross(vdir)
        return udir, vdir, nup, mid_dir, tdir

    if lod == 3:
        return

    for li in range(9):
        rb, zb, rt, zt, rl, zl = LEVELS[li]
        tmax = (0.74 if lod == 0 else 0.72 if lod == 1 else 0.68) if li == 8 else 1.0
        for k in range(4):
            g = tier_side_geom(li, k)
            if lod == 0:
                if li < 2 and k in (0, 3):
                    s_split = min(0.48, 6.5 / max(g["L0"], 1.0))
                    row_blocks(k, g, tmax, 0.0, s_split, 0.95, (1.15, 1.65), "t_hero_", 12, 0.47, tile_override=1.62)
                    row_blocks(k, g, tmax, s_split, 1.0, 1.50, (2.25, 2.80), "t_norm_", 16, 0.54, tile_override=2.40)
                elif li < 2:
                    row_blocks(k, g, tmax, 0.0, 1.0, 1.60, (2.60, 3.20), "t_raw_", 8, 0.56, raw=True)
                else:
                    row_blocks(k, g, tmax, 0.0, 1.0, 1.65, (2.75, 3.35), "t_raw_", 8, 0.56, raw=True)
            elif lod == 1:
                row_blocks(k, g, tmax, 0.0, 1.0, 2.15, (3.70, 4.50), "t_raw_", 8, 0.56, raw=True)
            elif lod == 2:
                row_blocks(k, g, tmax, 0.0, 1.0, 3.35, (6.00, 7.20), "t_raw_", 8, 0.56, raw=True)
        if rl is not None and lod <= 2:
            for k in range(4):
                udir, vdir, nup, mid_dir, tdir = horizontal_frame(k)
                fr = (udir, vdir, nup)
                depth = (rt - rl) + 0.24
                r_mid = (rt + rl) * 0.5 + 0.02
                center_base = Vector((D, 0, 0)) + mid_dir * (r_mid / math.sqrt(2.0)) + Vector((0, 0, zt + 0.018 - 0.13))
                side_len = r_mid * math.sqrt(2.0)
                if lod == 0:
                    use_bevel = li <= 1
                    wr = (2.25, 2.85) if use_bevel else (2.9, 3.6)
                    pool = "t_shelf_" if use_bevel else "t_raw_"
                    n_pool = 8
                elif lod == 1:
                    wr = (3.2, 4.0); pool = "t_raw_"; n_pool = 8
                else:
                    wr = (5.0, 6.2); pool = "t_raw_"; n_pool = 8
                cur = 0.0
                while cur < side_len - 0.25:
                    w = rng.uniform(*wr)
                    w = min(w, side_len - cur)
                    if side_len - (cur + w) < 0.55:
                        w = side_len - cur
                    wb = w - 0.026
                    c = center_base + tdir * ((cur + w * 0.5) - side_len * 0.5)
                    if not S_SKIP(EXCL_CENTER, c):
                        mk, tile = (("Aged", tile_aged) if rng.random() < 0.38 else ("Basalt", tile_norm))
                        scaled_pool_add(asm, pool, n_pool, c, fr, (wb, depth, 0.26), mk, tile, rng, record_box=False)
                    cur += w + 0.026
                g0 = tier_side_geom((rl, zt, rl, zl, None, None), k)
                side_len = rl * math.sqrt(2.0)
                if lod == 0:
                    use_bevel = li <= 1
                    wr = (2.1, 2.75) if use_bevel else (2.8, 3.4)
                    pool = "t_riser_" if use_bevel else "t_raw_"
                elif lod == 1:
                    wr = (3.0, 3.8); pool = "t_raw_"
                else:
                    wr = (4.8, 6.0); pool = "t_raw_"
                cur = 0.0
                while cur < side_len - 0.25:
                    w = rng.uniform(*wr)
                    w = min(w, side_len - cur)
                    if side_len - (cur + w) < 0.55:
                        w = side_len - cur
                    wb = w - 0.026
                    s_mid = (cur + w * 0.5) / side_len
                    c_face = g0["P"](s_mid, 0.5)
                    c = c_face + g0["n"] * (0.03 - 0.25)
                    if not S_SKIP(EXCL_CENTER, c):
                        mk, tile = (("Aged", tile_aged) if rng.random() < 0.38 else ("Basalt", tile_norm))
                        scaled_pool_add(asm, pool, 8, c, g0["frame"], (wb, zl - zt - 0.025, 0.50), mk, tile, rng, record_box=False)
                    cur += w + 0.026

    # plinth skirt
    for k in range(4):
        g = tier_side_geom((PLINTH_R, -0.35, PLINTH_R, 0.20, None, None), k)
        side_len = PLINTH_R * math.sqrt(2.0)
        if lod == 0:
            pool, wr = "t_plinth_", (2.35, 2.95)
        elif lod == 1:
            pool, wr = "t_raw_", (3.8, 4.8)
        else:
            pool, wr = "t_raw_", (9.0, 12.0)
        cur = 0.0
        while cur < side_len - 0.25:
            w = rng.uniform(*wr)
            w = min(w, side_len - cur)
            if side_len - (cur + w) < 0.65:
                w = side_len - cur
            wb = w - 0.028
            s_mid = (cur + w * 0.5) / side_len
            c_face = g["P"](s_mid, 0.5)
            c = c_face + g["n"] * (0.03 - 0.28)
            if not S_SKIP(EXCL_CENTER, c):
                mk = "Basalt" if rng.random() < 0.5 else "Aged"
                tile = (tile_norm if mk == "Basalt" else tile_aged) * (1.12 if pool == "t_raw_" else 1.0)
                scaled_pool_add(asm, pool, 8, c, g["frame"], (wb, 0.55, 0.56), mk, tile, rng, record_box=False)
            cur += w + 0.028
    if lod <= 2:
        add_apex_cap(asm, lod)


def S_SKIP(s, c, *args):
    x0, x1, y0, y1, z0, z1 = s
    return x0 <= c.x <= x1 and y0 <= c.y <= y1 and z0 <= c.z <= z1


def add_apex_cap(asm, lod):
    # tier-9 blocks stop around t=0.72; build a diamond-plan capstone from ring radius ~1.12 to apex 104.0
    rb, zb, rt, zt, rl, zl = LEVELS[-1]
    if lod == 0:
        t_base = 0.72
        r_cap = rb * (1.0 - t_base)
        z_cap = zb + (zt - zb) * t_base
        # make a beveled frustum with 8 sides approximating the square apex cap
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=(r_cap - 0.10) / math.cos(math.pi / 8) * 0.98,
                              radius2=0.16, depth=max(0.25, zt - z_cap + 0.02))
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(22.5), 3, "Z"), verts=list(bm.verts))
        # add a little noise to non-apex verts
        rngx = random.Random(5150)
        minz = min(v.co.z for v in bm.verts); maxz = max(v.co.z for v in bm.verts)
        for v in bm.verts:
            if v.co.z < maxz - 0.05:
                n = fbm(v.co.x * 3.1, v.co.y * 2.7, 8.3)
                v.co.x *= 1.0 + 0.035 * n
                v.co.y *= 1.0 + 0.035 * n
        me = bpy.data.meshes.new("_apex_tmp")
        bm.to_mesh(me); bm.free()
        # recentre vertically so top = zt exactly and position at (D,0, ...)
        zcenter = (zt - maxz + (zt - minz)) * 0.5 if False else (minz + maxz) * 0.5
        sz = (zt - maxz) - ((z_cap - 0.02) - minz)
        target_h = zt - (z_cap - 0.02)
        base_h = maxz - minz
        scz = target_h / base_h
        for v in me.vertices:
            v.co.x += D + 0.0
            v.co.y += 0.0
            v.co.z = (z_cap - 0.02) + (v.co.z - minz) * scz
        faces = [tuple(p.vertices) for p in me.polygons]
        verts = [(v.co.x, v.co.y, v.co.z) for v in me.vertices]
        bpy.data.meshes.remove(me)
        asm.add_raw_mesh(verts, faces, "Basalt", tile=1.8, uv_off=(0.31, 0.47))
    else:
        # simple 4-sided low capstone
        t_base = 0.68
        r_cap = rb * (1.0 - t_base)
        z_cap = zb + (zt - zb) * t_base
        ring = [Vector((D - r_cap, 0, z_cap)), Vector((D, -r_cap, z_cap)), Vector((D + r_cap, 0, z_cap)), Vector((D, r_cap, z_cap))]
        ap = Vector((D, 0, zt))
        for i in range(4):
            asm.add_raw_mesh([tuple(ring[i]), tuple(ring[(i + 1) % 4]), tuple(ap)], [(0, 1, 2)], "Aged" if lod < 2 else "Basalt", tile=2.4)


def build_pyramid_lod(lod, collection):
    asm = Assembler(f"SM_Palace_BlackPyramid_LOD{lod}")
    build_pyramid_core(asm, lod)
    build_pyramid_blocks(asm, lod)
    ob = asm.to_object(f"SM_Palace_BlackPyramid_LOD{lod}", collection)
    return ob, asm, {
        "lod": lod, "tris": asm.tri_count, "blocks": asm.counter, "verts": len(asm.verts),
        "materials": asm.mats, "bounds_local_m": [
            [min(v[0] for v in asm.verts), min(v[1] for v in asm.verts), min(v[2] for v in asm.verts)],
            [max(v[0] for v in asm.verts), max(v[1] for v in asm.verts), max(v[2] for v in asm.verts)],
        ],
    }


# ---------------------------------------------------------------------------
# Gatehouse + tunnel
# ---------------------------------------------------------------------------
def make_bespoke_pool(prefix, specs):
    """specs: list of (dims, cuts, bevel, seg, noise_amp, pits, cracks, wear_bottom, floor_flat, front_flat)"""
    for i, sp in enumerate(specs):
        dims, cuts, bevel, seg, namp, pits, cracks, wear, fflat, topflat = sp
        make_template(f"{prefix}{i:02d}", dims, 9000 + len(TPLS) * 7 + i, cuts=cuts, bevel=bevel, seg=seg, noise_amp=namp,
                      pits=pits, cracks=cracks, wear_bottom=wear, floor_flat=fflat, front_flat=topflat)


def add_facade_block(asm, pool_index, prefix, xr, yr, zr, front, mat_key="Basalt", tile=1.85, rng=None):
    """Place bespoke block by world-aligned bounds; the pool template has exact dims and front face = +n."""
    u, v, n = DIR_FRAMES[front]
    x0, x1 = sorted(xr); y0, y1 = sorted(yr); z0, z1 = sorted(zr)
    center = Vector(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    # extents along u,v,n from the box extents
    du = abs(u.x) * dx + abs(u.y) * dy + abs(u.z) * dz
    dv = abs(v.x) * dx + abs(v.y) * dy + abs(v.z) * dz
    dn = abs(n.x) * dx + abs(n.y) * dy + abs(n.z) * dz
    tpl = TPLS[f"{prefix}{pool_index:02d}"]
    W, H, Dd = tpl["dims"]
    asm.add_template(tpl, center, (u, v, n), mat_key, tile=tile, scale=(du / W, dv / H, dn / Dd),
                     bounds=(x0, x1, y0, y1, z0, z1), record_box=True)


def build_gate_tunnel_lod(lod, collection):
    rng = random.Random(424242 + lod)
    asm = Assembler(f"SM_Palace_GateTunnel_LOD{lod}")
    rec = lod == 0
    prefix = f"t_gate{lod}_"
    gate_idx = [0]

    def gblock(xr, yr, zr, front, mat_key="Basalt", tile=4.0, cuts=3, bevel=0.06, seg=2, namp=0.024, pits=2,
               cracks=0, wear=0.0, fflat=False, topflat=False, chips=2, chip_depth=(0.030, 0.072)):
        u, v, n = DIR_FRAMES[front]
        x0, x1 = sorted(xr); y0, y1 = sorted(yr); z0, z1 = sorted(zr)
        dx, dy, dz = abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)
        du = abs(u.x) * dx + abs(u.y) * dy + abs(u.z) * dz
        dv = abs(v.x) * dx + abs(v.y) * dy + abs(v.z) * dz
        dn = abs(n.x) * dx + abs(n.y) * dy + abs(n.z) * dz
        idx = gate_idx[0]; gate_idx[0] += 1
        name = f"{prefix}{idx:03d}"
        make_template(name, (du, dv, dn), 70000 + lod * 1000 + idx, cuts=cuts, bevel=bevel, seg=seg, noise_amp=namp,
                      pits=pits, cracks=cracks, wear_bottom=wear, front_flat=fflat, floor_flat=fflat,
                      chips=chips, chip_depth=chip_depth)
        center = Vector(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))
        asm.add_template(TPLS[name], center, (u, v, n), mat_key, tile=tile, bounds=(x0, x1, y0, y1, z0, z1), record_box=rec)

    def hbox(xr, yr, zr, mat_key="Core", tile=4.0):
        asm.add_box(xr, yr, zr, mat_key, tile=tile, record_box=rec, uv_off=(0.23, 0.61))

    if lod <= 1:
        # ---------------- landing / steps / forecourt (worn treads, chipped stone noses) ----------------
        cfloor = dict(cuts=(2 if lod == 0 else 0), bevel=0.038, seg=2, namp=(0.009 if lod == 0 else 0.0), pits=(1 if lod == 0 else 0),
                      chips=(3 if lod == 0 else 1), chip_depth=(0.022, 0.052), fflat=(lod != 0))
        # landing slabs (3 across Y), nominal top 0.300 with subtle tread wear
        for (ya, yb) in [(-2.78, -1.62), (-1.60, 1.60), (1.62, 2.78)]:
            gblock((-1.80, -0.018), (ya, yb), (-0.06, FLOOR_Z), "pz", "Floor", **cfloor)
        # step 1 nominal top 0.20
        for (ya, yb) in [(-2.98, -1.72), (-1.70, 1.70), (1.72, 2.98)]:
            gblock((-2.48, -1.815), (ya, yb), (-0.15, 0.20), "pz", "Floor", **cfloor)
        # step 2 nominal top 0.10
        for (ya, yb) in [(-3.28, -1.82), (-1.80, 1.80), (1.82, 3.28)]:
            gblock((-3.18, -2.505), (ya, yb), (-0.15, 0.10), "pz", "Floor", **cfloor)
        # forecourt apron slabs, top 0.025
        for xi, (xa, xb) in enumerate([(-4.85, -3.215), (-6.45, -4.875)]):
            for (ya, yb) in [(-3.75, -1.38), (-1.36, 1.36), (1.38, 3.75)]:
                gblock((xa + 0.005, xb - 0.005), (ya + (0.006 if xi else 0.0), yb - 0.006), (-0.075, 0.025), "pz",
                       "Floor" if rng.random() < 0.72 else "Aged", cuts=(1 if lod == 0 else 0), bevel=0.03, seg=2,
                       namp=(0.006 if lod == 0 else 0.0), pits=0, chips=(2 if lod == 0 else 1), chip_depth=(0.02, 0.045), fflat=(lod != 0))
        # threshold sill under the low portal (two worn stones; top kept <= 0.30, collision floor stays 0.30)
        for s in (-1, 1):
            ya, yb = sorted((s * 0.006, s * 1.525))
            gblock((-0.012, 0.415), (ya, yb), (0.04, 0.291), "pz", "Floor", cuts=(2 if lod == 0 else 0), bevel=0.04, seg=2,
                   namp=(0.008 if lod == 0 else 0.0), pits=(1 if lod == 0 else 0), chips=(3 if lod == 0 else 1),
                   chip_depth=(0.02, 0.05), fflat=(lod != 0))
        # ---------------- portal piers: 2 columns x 5 courses each side, individually chipped/settled ----------------
        course_z = [(-0.35, 1.33), (1.346, 2.37), (2.386, 3.40), (3.416, 4.60), (4.616, 5.80)]
        col_split = [3.26, 2.96, 3.31, 3.02, 3.24]
        fronts_in = [-0.70, -0.74, -0.71, -0.75, -0.72]
        fronts_out = [-0.63, -0.67, -0.64, -0.68, -0.65]
        backs_in = [1.12, 1.16, 1.13, 1.17, 1.14]
        backs_out = [1.02, 1.06, 1.03, 1.07, 1.04]
        for s in (-1, 1):
            for ci, (za, zb_) in enumerate(course_z):
                cuts_p = (4 if ci in (0, 1) else 3) if lod == 0 else 0
                cracks_p = 1 if (lod == 0 and s == 1 and ci in (1, 3)) or (lod == 0 and s == -1 and ci == 2) else 0
                namp_p = 0.026 if lod == 0 else 0.010
                chp = (3 if lod == 0 else 1)
                depth_p = (0.035, 0.085) if lod == 0 else (0.02, 0.045)
                # inner column next to opening (inner face exactly at |Y|=1.525, keeps clear envelope)
                ya, yb = sorted((s * DOOR_HALF, s * col_split[ci]))
                mat_in = "Basalt" if (ci + (0 if s > 0 else 1)) % 3 != 2 else "Aged"
                gblock((fronts_in[ci], backs_in[ci]), (ya, yb), (za, zb_), "nx", mat_in, cuts=cuts_p, bevel=0.06, seg=2,
                       namp=namp_p, pits=3, cracks=cracks_p, chips=chp, chip_depth=depth_p)
                # outer column
                ya2, yb2 = sorted((s * (col_split[ci] + 0.020), s * 5.0))
                mat_out = "Basalt" if (ci % 2 == 0) else "Aged"
                gblock((fronts_out[ci], backs_out[ci]), (ya2, yb2), (za, zb_), "nx", mat_out, cuts=cuts_p, bevel=0.062, seg=2,
                       namp=namp_p, pits=2, chips=chp, chip_depth=depth_p)
        # ---------------- low lintel: two unequal monoliths with a load crack, wear and bronze dog staples ----------------
        if lod == 0:
            gblock((-0.90, 1.32), (-DOOR_HALF, 0.371), (DOOR_TOP, 3.42), "nx", "Basalt", cuts=6, bevel=0.075, seg=2,
                   namp=0.026, pits=3, cracks=1, wear=0.075, chips=3, chip_depth=(0.042, 0.095))
            gblock((-0.885, 1.30), (0.389, DOOR_HALF), (DOOR_TOP, 3.42), "nx", "Basalt", cuts=6, bevel=0.075, seg=2,
                   namp=0.024, pits=2, cracks=1, wear=0.060, chips=3, chip_depth=(0.040, 0.090))
        else:
            gblock((-0.89, 1.31), (-DOOR_HALF, 0.371), (DOOR_TOP, 3.42), "nx", "Basalt", cuts=0, bevel=0.07, seg=1,
                   namp=0.0, pits=0, chips=1, chip_depth=(0.03, 0.06))
            gblock((-0.89, 1.31), (0.389, DOOR_HALF), (DOOR_TOP, 3.42), "nx", "Basalt", cuts=0, bevel=0.07, seg=1,
                   namp=0.0, pits=0, chips=1, chip_depth=(0.03, 0.06))
        # ---------------- upper panel above the low lintel (between piers) ----------------
        gblock((-0.63, 1.04), (-DOOR_HALF, DOOR_HALF), (3.436, 4.598), "nx", "Basalt", cuts=(3 if lod == 0 else 0), bevel=0.06, seg=2,
               namp=(0.024 if lod == 0 else 0.0), pits=2, chips=2, chip_depth=(0.03, 0.07))
        gblock((-0.67, 1.10), (-DOOR_HALF, DOOR_HALF), (4.614, 5.80), "nx", "Aged", cuts=(3 if lod == 0 else 0), bevel=0.06, seg=2,
               namp=(0.024 if lod == 0 else 0.0), pits=2, chips=2, chip_depth=(0.03, 0.07))
        # ---------------- cornice: 3 huge capstones ----------------
        corn_y = [(-5.36, -1.79), (-1.77, 1.77), (1.79, 5.36)]
        for i, (ya, yb) in enumerate(corn_y):
            gblock((-1.02, 4.55), (ya, yb), (5.80, 6.84), "nx", "Basalt", cuts=(3 if lod == 0 else 0), bevel=0.07, seg=2,
                   namp=(0.026 if lod == 0 else 0.0), pits=3, chips=2, chip_depth=(0.035, 0.08))
        # ---------------- stepped wing buttresses returning into the pyramid flank ----------------
        for s in (-1, 1):
            wc = (2 if lod == 0 else 0)
            gblock((1.45, 4.35), sorted((s * 4.98, s * 6.18)), (-0.35, 4.75), "nx", "Basalt",
                   cuts=wc, bevel=0.085, seg=2, namp=(0.030 if lod == 0 else 0.0), pits=3, chips=2, chip_depth=(0.04, 0.09))
            gblock((2.70, 5.15), sorted((s * 5.84, s * 6.95)), (-0.35, 3.45), "nx", "Basalt",
                   cuts=wc, bevel=0.085, seg=2, namp=(0.030 if lod == 0 else 0.0), pits=3, chips=2, chip_depth=(0.04, 0.09))
    else:
        # LOD2: very coarse portal silhouette, 12-tri boxes; low opening and tunnel kept open
        hbox((-1.80, -0.018), (-2.78, 2.78), (-0.06, FLOOR_Z), "Floor", 3.4)
        hbox((-2.48, -1.815), (-2.98, 2.98), (-0.15, 0.20), "Floor", 3.4)
        hbox((-3.18, -2.505), (-3.28, 3.28), (-0.15, 0.10), "Floor", 3.4)
        hbox((-6.45, -3.215), (-3.75, 3.75), (-0.075, 0.025), "Floor", 3.4)
        for s in (-1, 1):
            hbox((-0.70, 1.12), sorted((s * 1.525, s * 5.0)), (-0.35, 5.80), "Basalt", 4.0)
            hbox((1.45, 4.35), sorted((s * 4.98, s * 6.18)), (-0.35, 4.75), "Aged", 4.0)
            hbox((2.70, 5.15), sorted((s * 5.84, s * 6.95)), (-0.35, 3.45), "Basalt", 4.0)
        hbox((-0.90, 1.32), (-1.525, 0.371), (DOOR_TOP, 3.42), "Basalt", 4.0)
        hbox((-0.885, 1.30), (0.389, 1.525), (DOOR_TOP, 3.42), "Basalt", 4.0)
        hbox((-0.64, 1.06), (-1.525, 1.525), (3.42, 5.80), "Basalt", 4.0)
        hbox((-1.02, 4.55), (-5.36, 5.36), (5.80, 6.84), "Basalt", 4.0)

    # ---------------- backing core (all LODs, dark material filling joints and rear of facade) ----------------
    xbc0, xbc1 = -0.36, 4.55
    for s in (-1, 1):
        hbox((xbc0, xbc1), sorted((s * 1.545, s * 5.06)), (-0.35, 6.80), "Core", 4.0)
    hbox((xbc0, 1.34), (-1.545, 1.545), (DOOR_TOP + 0.012, 6.80), "Core", 4.0)
    hbox((1.34, xbc1), (-1.545, 1.545), (TUN_CEIL_Z + 0.012, 6.80), "Core", 4.0)
    if lod <= 1:
        hbox((-3.16, -0.03), (-2.72, 2.72), (-0.35, 0.080), "Core", 4.0)
    hbox((-1.80, 46.30), (-1.74, 1.74), (-0.10, FLOOR_Z - 0.032), "Core", 4.0)

    if lod <= 1:
        # ---------------- tunnel walls ----------------
        wall_courses = [(0.30, 0.895), (0.915, 1.495), (1.515, 2.10)] if lod == 0 else [(0.30, 1.18), (1.20, 2.10)]
        for s in (-1, 1):
            front = "ny" if s > 0 else "py"
            for (za, zb_) in wall_courses:
                x = TUN_START
                h = zb_ - za
                gapx = 0.022
                while x < TUN_END - 0.05:
                    near = (x < 7.4) and lod == 0
                    if lod == 0:
                        if near:
                            blen = rng.uniform(0.85, 1.25); pool, n_pool = "t_twall_hi_", 8; tile_w = 3.2
                        else:
                            blen = rng.uniform(1.25, 1.95); pool, n_pool = "t_twall_lo_", 8; tile_w = 3.2
                    else:
                        blen = rng.uniform(2.6, 3.6); pool, n_pool = "t_twall_lo_", 8; tile_w = 3.2
                    xe = min(TUN_END, x + blen)
                    if TUN_END - xe < 0.7:
                        xe = TUN_END
                    xa, xb = x + gapx * 0.5, xe - gapx * 0.5
                    if xb - xa < 0.35:
                        break
                    ya, yb = sorted((s * DOOR_HALF, s * (DOOR_HALF + 0.50)))
                    center = Vector(((xa + xb) * 0.5, (ya + yb) * 0.5, za + (zb_ - za) * 0.5))
                    mk = "Tunnel" if rng.random() < 0.88 else "Basalt"
                    scaled_pool_add(asm, pool, n_pool, center, DIR_FRAMES[front], (xb - xa, h, 0.50), mk, tile_w, rng,
                                    bounds=(xa, xb, ya, yb, za, zb_), record_box=False)
                    x = xe
        # corbel bands
        corb = [(2.10, 2.36, 1.425, 0.40, "t_corb1_", 0.26), (2.36, TUN_CEIL_Z, 1.325, 0.52, "t_corb2_", 0.29)]
        if lod == 1:
            corb = [(2.10, 2.40, 1.34, 0.55, "t_corb2_", 0.30)]
        for s in (-1, 1):
            front = "ny" if s > 0 else "py"
            for (za, zb_, inner_y, depth, pool, h_base) in corb:
                x = TUN_START
                while x < TUN_END - 0.05:
                    blen = rng.uniform(1.45, 2.05) if lod == 0 else rng.uniform(2.8, 3.8)
                    xe = min(TUN_END, x + blen)
                    if TUN_END - xe < 0.7:
                        xe = TUN_END
                    xa, xb = x + 0.012, xe - 0.012
                    if xb - xa < 0.35:
                        break
                    ya, yb = sorted((s * inner_y, s * (inner_y + depth)))
                    center = Vector(((xa + xb) * 0.5, (ya + yb) * 0.5, (za + zb_) * 0.5))
                    mk = "Tunnel" if rng.random() < 0.84 else "Aged"
                    scaled_pool_add(asm, pool, 8, center, DIR_FRAMES[front], (xb - xa, zb_ - za, depth), mk, 3.2, rng,
                                    bounds=(xa, xb, ya, yb, za, zb_), record_box=False)
                    x = xe
        # ceiling slabs (underside at TUN_CEIL_Z)
        x = TUN_START + 0.04
        for _ in range(100):
            if x >= TUN_END - 0.10:
                break
            blen = rng.uniform(1.50, 2.05) if lod == 0 else rng.uniform(2.7, 3.7)
            xe = min(TUN_END, x + blen)
            if TUN_END - xe < 0.7:
                xe = TUN_END
            xa, xb = x + 0.012, xe - 0.012
            if xb - xa < 0.35:
                break
            center = Vector(((xa + xb) * 0.5, 0.0, TUN_CEIL_Z + 0.165))
            mk = "Tunnel" if rng.random() < 0.9 else "Basalt"
            scaled_pool_add(asm, "t_ceil_", 6, center, DIR_FRAMES["nz"], (3.46, xb - xa, 0.33), mk, 3.2, rng,
                            bounds=(xa, xb, -1.73, 1.73, TUN_CEIL_Z, TUN_CEIL_Z + 0.33), record_box=False)
            x = xe
        # floor slabs (three lanes; start at 0.42 behind the worn threshold sill; top exactly 0.30)
        floor_start = 0.42 if lod <= 1 else 0.0
        lane_defs = [("t_flr_s_", -1.22, 0.85), ("t_flr_c_", 0.0, 1.56), ("t_flr_s_", 1.22, 0.85)]
        for (pool, yc, width_y) in lane_defs:
            x = floor_start
            stagger = rng.uniform(0.0, 0.45)
            first = True
            while x < FRAME_END - 0.08:
                blen = rng.uniform(0.95, 1.45) if lod == 0 else rng.uniform(1.9, 2.7)
                if first and stagger > 0.05:
                    blen = max(0.40, stagger)
                xe = min(FRAME_END, x + blen)
                if FRAME_END - xe < 0.55:
                    xe = FRAME_END
                xa, xb = x + 0.008, xe - 0.008
                if xb - xa < 0.22:
                    break
                center = Vector(((xa + xb) * 0.5, yc, FLOOR_Z - 0.12))
                mk = "Floor" if rng.random() < 0.94 else "Aged"
                scaled_pool_add(asm, pool, 6, center, DIR_FRAMES["pz"], (width_y, xb - xa, 0.24), mk, 3.4, rng,
                                bounds=(xa, xb, yc - width_y * 0.5, yc + width_y * 0.5, FLOOR_Z - 0.24, FLOOR_Z), record_box=False)
                x = xe
                first = False
        # ---------------- junction / end portal frame at X=45.60..46.30 (opening kept clear) ----------------
        if lod == 0:
            for s in (-1, 1):
                ya, yb = sorted((s * DOOR_HALF, s * 2.52))
                gblock((45.60, 46.30), (ya, yb), (0.30, 3.42), "nx", "Aged" if s > 0 else "Basalt", cuts=3, bevel=0.058, seg=2,
                       namp=0.024, pits=2, chips=2, chip_depth=(0.03, 0.065))
            gblock((45.60, 46.30), (-2.52, 2.52), (TUN_CEIL_Z, 3.42), "nx", "Basalt", cuts=3, bevel=0.06, seg=2,
                   namp=0.024, pits=2, chips=2, chip_depth=(0.03, 0.065))
        else:
            for s in (-1, 1):
                ya, yb = sorted((s * DOOR_HALF, s * 2.52))
                hbox((45.60, 46.30), (ya, yb), (0.30, 3.42), "Aged", 3.4)
            hbox((45.60, 46.30), (-2.52, 2.52), (TUN_CEIL_Z, 3.42), "Basalt", 3.4)
    else:
        # LOD2 tunnel: simple long boxes, opening preserved
        hbox((0.0, FRAME_END), (-1.64, 1.64), (FLOOR_Z - 0.24, FLOOR_Z), "Floor", 3.4)
        for s in (-1, 1):
            ya, yb = sorted((s * DOOR_HALF, s * (DOOR_HALF + 0.50)))
            hbox((TUN_START, TUN_END), (ya, yb), (0.30, 2.10), "Tunnel", 3.2)
            ya2, yb2 = sorted((s * 1.325, s * 1.72))
            hbox((TUN_START, TUN_END), (ya2, yb2), (2.10, TUN_CEIL_Z), "Tunnel", 3.2)
        hbox((TUN_START + 0.04, TUN_END), (-1.73, 1.73), (TUN_CEIL_Z, TUN_CEIL_Z + 0.33), "Tunnel", 3.2)
        for s in (-1, 1):
            ya, yb = sorted((s * DOOR_HALF, s * 2.52))
            hbox((45.60, 46.30), (ya, yb), (0.30, 3.42), "Aged", 3.4)
        hbox((45.60, 46.30), (-2.52, 2.52), (TUN_CEIL_Z, 3.42), "Basalt", 3.4)

    # ---------------- oxidized bronze structural hardware (attached/embedded, no floating plaques) ----------------
    if lod <= 1:
        for s in (-1, 1):
            # cast bearing shoe with a small corbel nose under each end of the low lintel (outside clear opening)
            ya, yb = sorted((s * 1.546, s * 2.15))
            if lod == 0:
                gblock((-0.945, 0.62), (ya, yb), (1.902, DOOR_TOP - 0.003), "nx", "Bronze", cuts=1, bevel=0.020, seg=1,
                       namp=0.0, pits=0, chips=1, chip_depth=(0.01, 0.024), fflat=True)
                # corbel nose under the shoe front, hugging the pier front
                gblock((-0.945, -0.70), (ya, yb), (1.765, 1.902), "nx", "Bronze", cuts=0, bevel=0.020, seg=1,
                       namp=0.0, pits=0, chips=1, chip_depth=(0.01, 0.022), fflat=True)
                for k in (0.27, 0.73):
                    ry = ya + (yb - ya) * k
                    add_rivet(asm, Vector((-0.945, ry, 1.941)), Vector((-1, 0, 0)), 0.036, 0.022, "Bronze")
            else:
                hbox((-0.94, 0.60), (ya, yb), (1.902, DOOR_TOP - 0.003), "Bronze", 1.2)
        if lod == 0:
            # bronze dog-staples bridging the lintel's vertical load crack at Y=+0.38
            for zc in (2.28, 3.02):
                gblock((-0.932, -0.892), (0.10, 0.66), (zc - 0.046, zc + 0.046), "nx", "Bronze", cuts=0, bevel=0.017, seg=1,
                       namp=0.0, pits=0, chips=0, fflat=True)
                for ry in (0.19, 0.57):
                    add_rivet(asm, Vector((-0.932, ry, zc)), Vector((-1, 0, 0)), 0.033, 0.020, "Bronze")
            # dovetail cramps across pier bed joints (functional anchor keys, set into/onto the stone)
            for s in (-1, 1):
                for (zc, ya_, yb_, x0_, x1_) in [(1.338, 2.62, 2.88, -0.782, -0.692), (4.608, 2.58, 2.84, -0.792, -0.706)]:
                    ya2, yb2 = sorted((s * ya_, s * yb_))
                    gblock((x0_, x1_), (ya2, yb2), (zc - 0.24, zc + 0.24), "nx", "Bronze", cuts=0, bevel=0.018, seg=1,
                           namp=0.0, pits=0, chips=1, chip_depth=(0.012, 0.03), fflat=True)
                    for dz in (-0.16, 0.16):
                        add_rivet(asm, Vector((x0_, (ya2 + yb2) * 0.5, zc + dz)), Vector((-1, 0, 0)), 0.036, 0.022, "Bronze")
                # narrow corner wear guard on the outer jamb edge (outside the clear opening)
                ya2, yb2 = sorted((s * 1.548, s * 1.672))
                gblock((-0.758, -0.70), (ya2, yb2), (0.36, 1.80), "nx", "Bronze", cuts=0, bevel=0.018, seg=1,
                       namp=0.0, pits=0, chips=2, chip_depth=(0.015, 0.035), fflat=True)
                for zc in (0.62, 1.08, 1.54):
                    add_rivet(asm, Vector((-0.758, s * 1.61, zc)), Vector((-1, 0, 0)), 0.032, 0.020, "Bronze")
    ob = asm.to_object(f"SM_Palace_GateTunnel_LOD{lod}", collection)
    return ob, asm, {
        "lod": lod, "tris": asm.tri_count, "blocks": asm.counter, "verts": len(asm.verts),
        "materials": asm.mats, "blocks_aabb": asm.block_boxes if lod == 0 else None,
        "bounds_local_m": [
            [min(v[0] for v in asm.verts), min(v[1] for v in asm.verts), min(v[2] for v in asm.verts)],
            [max(v[0] for v in asm.verts), max(v[1] for v in asm.verts), max(v[2] for v in asm.verts)],
        ],
    }


def add_rivet(asm, center, normal, radius, height, mat_key):
    """Small low-poly bevelled stud pointing along normal."""
    n = normal.normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    segs = 8
    rings = [(0.0, radius * 0.96), (height * 0.72, radius), (height, radius * 0.62), (height * 1.18, radius * 0.28)]
    verts = []
    for hh, rr in rings:
        for i in range(segs):
            a = 2 * math.pi * i / segs
            verts.append(tuple(center + n * hh + u * (math.cos(a) * rr) + v * (math.sin(a) * rr)))
    faces = []
    for r in range(len(rings) - 1):
        for i in range(segs):
            a = r * segs + i
            b = r * segs + (i + 1) % segs
            c = (r + 1) * segs + (i + 1) % segs
            d = (r + 1) * segs + i
            faces.append((a, b, c, d))
    # cap tip
    tip_idx = len(verts)
    verts.append(tuple(center + n * (height * 1.3)))
    base = (len(rings) - 1) * segs
    for i in range(segs):
        faces.append((base + i, base + (i + 1) % segs, tip_idx))
    asm.add_raw_mesh(verts, faces, mat_key, tile=1.0)


# ---------------------------------------------------------------------------
# Flank scans + rubble
# ---------------------------------------------------------------------------
SCAN_IDS = ["namaqualand_cliff_01", "rock_face_01", "rock_face_02", "namaqualand_boulder_04", "namaqualand_boulder_03", "rock_09", "rock_07", "boulder_01"]
SCAN_DATA = {}
SCAN_TMPL_COLL = None
SCAN_RATIOS = {
    "namaqualand_cliff_01": {"l0": 0.18, "l1": 0.075, "l2": 0.028},
    "rock_face_01": {"l0": 0.50, "l1": 0.22, "l2": 0.09},
    "rock_face_02": {"l0": 0.38, "l1": 0.16, "l2": 0.065},
    "namaqualand_boulder_04": {"l0": 0.21, "l1": 0.09, "l2": 0.035},
    "namaqualand_boulder_03": {"l0": 0.20, "l1": 0.085, "l2": 0.032},
    "rock_09": {"l0": 0.16, "l1": 0.11, "l2": 0.05},
    "rock_07": {"l0": 0.16, "l1": 0.11, "l2": 0.05},
    "boulder_01": {"l0": 0.22, "l1": 0.09, "l2": 0.035},
}


def import_scans():
    global SCAN_TMPL_COLL
    SCAN_TMPL_COLL = new_collection("_scan_import_tmp")
    tmp_scene_coll = new_collection("_scan_import_tmp2")
    for sid in SCAN_IDS:
        gltf = SRC / "PolyHaven" / sid / f"{sid}.gltf"
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(gltf))
        new_objs = [o for o in bpy.data.objects if o not in before]
        meshes = [o for o in new_objs if o.type == "MESH"]
        if not meshes:
            raise RuntimeError("no mesh imported for " + sid)
        # move to temp collection is not required for join; join into first
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        bpy.context.view_layer.update()
        # apply object matrix to mesh data
        mw = ob.matrix_world.copy()
        ob.data.transform(mw)
        ob.matrix_world = Matrix.Identity(4)
        # recenter XY and set min Z = 0
        import numpy as np
        vs = np.empty(len(ob.data.vertices) * 3, dtype=np.float32)
        ob.data.vertices.foreach_get("co", vs)
        vs = vs.reshape(-1, 3)
        mn, mx = vs.min(0), vs.max(0)
        vs[:, 0] -= (mn[0] + mx[0]) * 0.5
        vs[:, 1] -= (mn[1] + mx[1]) * 0.5
        vs[:, 2] -= mn[2]
        ob.data.vertices.foreach_set("co", vs.reshape(-1))
        ob.data.update()
        # remove other imported non-mesh objects (lights/cameras/empties)
        for o in new_objs:
            if o is not ob:
                bpy.data.objects.remove(o, do_unlink=True)
        # move object to temp collection (unlink from scene)
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        tmp_scene_coll.objects.link(ob)
        ob.hide_render = True
        ob.hide_viewport = True
        SCAN_DATA[sid] = {"obj": ob, "mesh0": ob.data, "dims": [float(mx[0] - mn[0]), float(mx[1] - mn[1]), float(mx[2] - mn[2])],
                          "tris": sum(len(p.vertices) - 2 for p in ob.data.polygons)}
        log("scan", sid, "tris", SCAN_DATA[sid]["tris"], "dims", [round(x, 3) for x in SCAN_DATA[sid]["dims"]])
    # make decimated variants with Blender modifier
    for sid in SCAN_IDS:
        src_ob = SCAN_DATA[sid]["obj"]
        SCAN_DATA[sid]["variants"] = {}
        for key in ("l0", "l1", "l2"):
            ratio = SCAN_RATIOS[sid][key]
            if ratio < 0.999:
                me = src_ob.data.copy()
                newob = bpy.data.objects.new("_dec_" + sid + "_" + key, me)
                tmp_scene_coll.objects.link(newob)
                mod = newob.modifiers.new("Dec", "DECIMATE")
                mod.ratio = ratio
                mod.use_collapse_triangulate = True
                bpy.context.view_layer.update()
                deps = bpy.context.evaluated_depsgraph_get()
                ev = newob.evaluated_get(deps)
                me2 = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=deps)
                # keep uv layer (new_from_object should preserve); rename
                if len(me2.uv_layers) == 0 and len(me.uv_layers) > 0:
                    pass
                SCAN_DATA[sid]["variants"][key] = me2
                bpy.data.objects.remove(newob, do_unlink=True)
                bpy.data.meshes.remove(me)
            else:
                SCAN_DATA[sid]["variants"][key] = src_ob.data
            mtri = sum(len(p.vertices) - 2 for p in SCAN_DATA[sid]["variants"][key].polygons)
            SCAN_DATA[sid].setdefault("variant_tris", {})[key] = mtri


def clear_scan_tmp():
    # leave original imported meshes in hidden '_scan_source' collection for editability
    for sid in SCAN_IDS:
        o = SCAN_DATA[sid]["obj"]
        for c in list(o.users_collection):
            c.objects.unlink(o)
        SCAN_SOURCE_COLL.objects.link(o)
        o.hide_render = True
        o.hide_viewport = True


SCAN_SOURCE_COLL = None


def build_flank_asset(lod, collection):
    key = f"l{lod}"
    asm = Assembler(f"SM_Palace_GateFlanks_LOD{lod}")
    # (asset id, x, y, z, rot_x_deg, rot_y_deg, rot_z_deg, scale)
    # All pieces are sunk (negative z) into the gate apron / talus so nothing floats.
    big = [
        ("namaqualand_cliff_01", 5.2, 14.6, -0.55, 0.0, 0.0, -112.0, (1.22, 1.18, 1.22)),
        ("rock_face_01", 4.6, -13.6, -0.50, 0.0, 0.0, 118.0, (1.58, 1.55, 1.58)),
        ("rock_face_02", 1.1, 10.6, -0.45, 0.0, 0.0, -60.0, (1.28, 1.20, 1.28)),
        ("namaqualand_boulder_04", -1.8, -8.6, -0.48, 0.0, 0.0, 132.0, (1.28, 1.28, 1.20)),
        ("rock_face_02", -0.9, -10.2, -0.48, 0.0, 0.0, 64.0, (1.20, 1.12, 1.20)),
        # huggers directly flanking the gatehouse / pyramid foot (sloped embankment masses)
        ("rock_face_02", 0.90, 7.30, -0.58, 0.0, 8.0, -78.0, (1.32, 1.15, 1.32)),
        ("namaqualand_boulder_04", 1.00, -7.25, -0.60, 0.0, -6.0, 88.0, (1.36, 1.30, 1.22)),
    ]
    rubble = [
        ("rock_09", -3.6, 5.1, -0.07, 0, 0, 35.0, 2.7), ("rock_09", -4.8, -4.7, -0.06, 0, 0, 140.0, 2.3),
        ("rock_09", -1.9, 6.0, -0.09, 0, 0, 250.0, 2.0), ("rock_09", -5.7, 3.0, -0.05, 0, 0, 80.0, 1.8),
        ("rock_09", 0.8, -5.5, -0.08, 0, 0, 300.0, 2.5), ("rock_07", -3.9, -5.8, -0.11, 0, 0, 190.0, 1.55),
        ("rock_07", -0.7, 5.8, -0.09, 0, 0, 25.0, 1.35), ("rock_07", -5.2, -3.9, -0.07, 0, 0, 110.0, 1.25),
        ("rock_09", 1.25, 4.78, -0.05, 0, 0, 15.0, 2.1), ("rock_09", 0.45, -4.86, -0.06, 0, 0, 205.0, 1.9),
        ("rock_07", 2.35, 5.35, -0.19, 0, 8, 330.0, 1.45), ("rock_07", 2.65, -5.55, -0.20, 0, -8, 70.0, 1.35),
    ]
    if lod == 0:
        placements = list(big) + rubble
    elif lod == 1:
        placements = list(big) + rubble[:4]
    else:
        placements = [big[0], big[1], big[2], big[3]]
    norm = []
    for (aid, x, y, z, rx, ry, rz, sc) in placements:
        if isinstance(sc, (int, float)):
            sc = (sc, sc, sc)
        norm.append((aid, x, y, z, rx, ry, rz, tuple(float(v) for v in sc)))
    placements = norm
    objs = []
    for pi, (aid, x, y, z, rx, ry, rz, sc) in enumerate(placements):
        me = SCAN_DATA[aid]["variants"][key]
        ob = bpy.data.objects.new(f"_p_{aid}_{pi}", me)
        collection.objects.link(ob)
        from mathutils import Euler
        rot = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ").to_matrix().to_4x4()
        ob.matrix_world = Matrix.Translation(Vector((x, y, z))) @ rot @ Matrix.Diagonal((sc[0], sc[1], sc[2], 1.0))
        mat = MATS[f"Scan_{aid}"]
        if len(ob.data.materials) == 0:
            ob.data.materials.append(mat)
        else:
            for i in range(len(ob.data.materials)):
                ob.data.materials[i] = mat
        objs.append(ob)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = f"SM_Palace_GateFlanks_LOD{lod}"
    joined.data.name = joined.name
    bpy.context.view_layer.update()
    joined.data.transform(joined.matrix_world)
    joined.matrix_world = Matrix.Identity(4)
    unique = []
    remap = []
    for m in joined.data.materials:
        if m not in unique:
            unique.append(m)
        remap.append(unique.index(m))
    for p in joined.data.polygons:
        p.material_index = remap[p.material_index]
        p.use_smooth = True
    joined.data.materials.clear()
    for m in unique:
        joined.data.materials.append(m)
    tris = sum(len(p.vertices) - 2 for p in joined.data.polygons)
    joined["palace_tris"] = tris
    log(f"object {joined.name}: tris={tris} mats={[m.name for m in joined.data.materials]}")
    import numpy as np
    vs = np.empty(len(joined.data.vertices) * 3, dtype=np.float32)
    joined.data.vertices.foreach_get("co", vs)
    vs = vs.reshape(-1, 3)
    bounds = [vs.min(0).tolist(), vs.max(0).tolist()]
    return joined, {
        "lod": lod, "tris": tris, "materials": [m.name for m in unique], "bounds_local_m": bounds,
        "placements": [{"asset": p[0], "pos": [p[1], p[2], p[3]], "rot_deg": [p[4], p[5], p[6]], "scale": list(p[7])} for p in placements],
    }


# ---------------------------------------------------------------------------
# Collision meshes
# ---------------------------------------------------------------------------
def build_collision_gate(collection):
    asm = Assembler("SM_Palace_GateTunnel_Col")
    # boxes as solid boundary volumes (touch exactly the clear-surface planes)
    boxes = []
    # landing / steps / walkable floor:
    boxes += [((-1.80, FRAME_END), (-1.74, 1.74), (-0.30, FLOOR_Z), "Floor")]  # full tunnel/landing floor slab
    boxes += [((-2.48, -1.80), (-2.98, 2.98), (-0.30, 0.20), "Floor")]
    boxes += [((-3.18, -2.48), (-3.28, 3.28), (-0.30, 0.10), "Floor")]
    # side wall blocks: outer piers thick, then tunnel walls
    for s in (-1, 1):
        y0, y1 = sorted((s * DOOR_HALF, s * 5.25))
        boxes.append(((-0.95, 1.34), (y0, y1), (-0.35, 5.90), "Stone"))
        y0, y1 = sorted((s * DOOR_HALF, s * 2.30))
        boxes.append(((1.34, FRAME_END), (y0, y1), (FLOOR_Z, 3.50), "Stone"))
        y0, y1 = sorted((s * DOOR_HALF, s * 2.60))
        boxes.append(((45.60, FRAME_END), (y0, y1), (FLOOR_Z, 3.50), "Stone"))
        # stepped wing buttresses returning into the pyramid foot (outside the walk/guard corridor)
        y0, y1 = sorted((s * 4.98, s * 6.18))
        boxes.append(((1.45, 4.35), (y0, y1), (-0.35, 4.75), "Stone"))
        y0, y1 = sorted((s * 5.84, s * 6.95))
        boxes.append(((2.70, 5.15), (y0, y1), (-0.35, 3.45), "Stone"))
    # lintel / portal wall over low opening
    boxes.append(((-0.95, 1.34), (-1.60, 1.60), (DOOR_TOP, 7.00), "Stone"))
    # inner ceiling / upper mass
    boxes.append(((1.34, 45.60), (-1.74, 1.74), (TUN_CEIL_Z, 3.60), "Stone"))
    boxes.append(((1.34, 46.30), (-2.60, 2.60), (3.50, 6.95), "Stone"))
    # end frame lintel
    boxes.append(((45.60, 46.30), (-2.60, 2.60), (TUN_CEIL_Z, 3.50), "Stone"))
    for (xr, yr, zr, mk) in boxes:
        asm.add_box(xr, yr, zr, "Floor" if mk == "Floor" else "Basalt", tile=3.0, record_box=False)
    ob = asm.to_object("SM_Palace_GateTunnel_Col", collection)
    ob.hide_render = True
    return ob, {"boxes": len(boxes), "tris": asm.tri_count}


def build_collision_pyramid(collection):
    # simplified closed stepped solid matching tier silhouette, then boolean-cut the tunnel corridor
    asm = Assembler("_pyr_col_base")
    # rings: plinth bottom/top, then tier tops + ledges
    rings = []
    rings.append((PLINTH_R, -0.35))
    rings.append((PLINTH_R, 0.20))
    for li, (rb, zb, rt, zt, rl, zl) in enumerate(LEVELS):
        if li == 0:
            pass
        rings.append((rt, zt))
        if rl is not None:
            rings.append((rl, zt))
            rings.append((rl, zl))
    # dedupe consecutive if same
    verts = []
    faces = []
    # ring vertices (4 corners each)
    def ring_pts(r, z):
        return [Vector((D + dx * r, dy * r, z)) for dx, dy in DIRS]
    for (r, z) in rings:
        verts.extend(ring_pts(r, z))
    n = len(rings)
    for i in range(n - 1):
        for k in range(4):
            a = i * 4 + k
            b = i * 4 + (k + 1) % 4
            c = (i + 1) * 4 + (k + 1) % 4
            d = (i + 1) * 4 + k
            faces.append((a, b, c, d))
    # top apex fan at last ring (last ring is r=0? last added is rl of tier8 at zl, then tier9 top rt=0 at zt not added separately? loops add rt for tier9 => r=0, z=104 => degenerate ring. Let's just add bottom cap and top apex)
    # Last ring has r=0 at z=104 (4 identical points) -> filter degenerate later.
    # bottom cap (reverse of ring0)
    faces.append((3, 2, 1, 0))
    me = bpy.data.meshes.new("_pyr_col_base")
    # clean degenerate faces: remove duplicate vertices via weld
    bm = bmesh.new()
    bv = [bm.verts.new(v) for v in verts]
    bm.verts.ensure_lookup_table()
    for f in faces:
        try:
            bm.faces.new([bv[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new("_pyr_col_base", me)
    collection.objects.link(obj)
    # cutter box for portal + tunnel corridor
    cme = bpy.data.meshes.new("_cutter")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = (v.co.x + 0.5) * (FRAME_END + 0.30 - (-1.20)) + (-1.20)
        v.co.y = v.co.y * 3.22
        v.co.z = (v.co.z + 0.5) * (3.30 - (-0.15)) + (-0.15)
    bm.to_mesh(cme); bm.free()
    cobj = bpy.data.objects.new("_cutter", cme)
    collection.objects.link(cobj)
    mod = obj.modifiers.new("CutTunnel", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cobj
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me2 = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=deps)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.objects.remove(cobj, do_unlink=True)
    bpy.data.meshes.remove(me)
    bpy.data.meshes.remove(cme)
    me2.name = "SM_Palace_BlackPyramid_Col"
    ob = bpy.data.objects.new("SM_Palace_BlackPyramid_Col", me2)
    collection.objects.link(ob)
    ob.hide_render = True
    me2.materials.clear(); me2.materials.append(MATS["Core"])
    # ensure flat normals and uv (not needed collision)
    ob["palace_tris"] = sum(len(p.vertices) - 2 for p in me2.polygons)
    log("collision pyramid tris", ob["palace_tris"])
    return ob, {"tris": ob["palace_tris"]}


# ---------------------------------------------------------------------------
# QA helpers
# ---------------------------------------------------------------------------
def clearance_check(gate_report):
    """Check LOD0 block AABBs against conservative walkable boxes."""
    blocks = gate_report["blocks_aabb"]
    # boxes are (x0,x1,y0,y1,z0,z1) exact AABBs used while placing (some are exact manifest bounds)
    portal_open = (0.02, 1.28, -1.50, 1.50, 0.305, 1.975)      # crouch zone
    tunnel_low = (1.40, 45.85, -1.48, 1.48, 0.305, 2.08)       # full width standing zone
    tunnel_high = (1.40, 45.85, -1.28, 1.28, 2.08, 2.60)       # corbelled centre zone
    junctions = (45.90, 46.20, -1.50, 1.50, 0.305, 2.62)
    def hits(b, o):
        return not (b[1] <= o[0] or b[0] >= o[1] or b[3] <= o[2] or b[2] >= o[3] or b[5] <= o[4] or b[4] >= o[5])
    bad = []
    for i, b in enumerate(blocks):
        for nm, o in [("portal", portal_open), ("tunnel_low", tunnel_low), ("tunnel_high", tunnel_high), ("end_junction", junctions)]:
            if hits(b, o):
                bad.append({"block_index": i, "zone": nm, "aabb": [round(x, 3) for x in b]})
    return {"pass": len(bad) == 0, "violations": bad[:20], "violation_count": len(bad),
            "boxes": {"portal_clear_zone": portal_open, "tunnel_low_zone": tunnel_low, "tunnel_high_zone": tunnel_high, "end_junction_zone": junctions},
            "definition": "AABBs of placed tunnel/gate blocks vs conservative walkable boxes; floor top z=0.300, portal clear 3.05 m x 1.68 m, tunnel inner clear >= 2.96 m wide to z=2.08 and 2.56 m wide above"}


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
def export_fbx(obj, path: Path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_set(False)
    obj.hide_viewport = False
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(path), use_selection=True, object_types={"MESH"},
        global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
        axis_forward="-Y", axis_up="Z", use_space_transform=False, bake_space_transform=False,
        mesh_smooth_type="FACE", use_mesh_modifiers=False, add_leaf_bones=False, bake_anim=False,
        path_mode="STRIP", embed_textures=False, use_tspace=False,
    )
    return path.stat().st_size


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    log("start")
    clear_scene()
    # add cycles/collection order
    c_lod0 = new_collection("01_LOD0_Hero")
    c_lod1 = new_collection("02_LOD1_Mid")
    c_lod2 = new_collection("03_LOD2_Far")
    c_lod3 = new_collection("04_LOD3_Silhouette")
    c_col = new_collection("05_Collision_Hidden")
    c_render = new_collection("90_RenderOnly_HiddenInExport")
    global SCAN_SOURCE_COLL
    SCAN_SOURCE_COLL = new_collection("99_SourceScans_Hidden")

    import_scans()
    setup_materials()
    build_template_pools()

    reports = {"schema": "palaceart_build_report_v1", "coordinate_frame": {
        "origin_runtime_m": [PORTAL_X, PORTAL_Z, PYR_GROUND], "inward": [INWARD.x, INWARD.y, 0.0],
        "lateral": [LATERAL.x, LATERAL.y, 0.0], "up": [0, 0, 1], "yaw_deg": YAW_DEG,
        "blender_numeric_equals_ue_local_numeric": True}, "assets": {}, "collision": {}}

    # Pyramid LODs
    for lod, coll in [(0, c_lod0), (1, c_lod1), (2, c_lod2), (3, c_lod3)]:
        ob, asm, rep = build_pyramid_lod(lod, coll)
        reports["assets"][ob.name] = rep
    # Gate + tunnel LODs
    gate_rep0 = None
    for lod, coll in [(0, c_lod0), (1, c_lod1), (2, c_lod2)]:
        ob, asm, rep = build_gate_tunnel_lod(lod, coll)
        rep2 = {k: v for k, v in rep.items() if k != "blocks_aabb"}
        reports["assets"][ob.name] = rep2
        if lod == 0:
            gate_rep0 = rep
    # Flanks LODs
    for lod, coll in [(0, c_lod0), (1, c_lod1), (2, c_lod2)]:
        ob, rep = build_flank_asset(lod, coll)
        reports["assets"][ob.name] = rep
    # Collision
    colg, repg = build_collision_gate(c_col)
    colp, repp = build_collision_pyramid(c_col)
    reports["collision"]["SM_Palace_GateTunnel_Col"] = repg
    reports["collision"]["SM_Palace_BlackPyramid_Col"] = repp

    clr = clearance_check(gate_rep0)
    reports["clearance_check"] = clr
    log("clearance pass:", clr["pass"], "violations", clr["violation_count"])
    if not clr["pass"]:
        for v in clr["violations"][:5]:
            log("  clearance violation:", v)

    # move hidden source scans into hidden collection
    clear_scan_tmp()
    # remove empty temp collections
    for c in list(bpy.data.collections):
        if c.name.startswith("_scan_import_tmp") or c.name.startswith("_scan_import"):
            try:
                bpy.data.collections.remove(c)
            except Exception:
                pass
    # export BEFORE hiding helper collections (selected-object export still needs visible collections)
    # ----- export FBX files -----
    exports = {}
    names = [ob.name for ob in c_lod0.objects] + [ob.name for ob in c_lod1.objects] + [ob.name for ob in c_lod2.objects] + [ob.name for ob in c_lod3.objects]
    for name in names:
        ob = bpy.data.objects[name]
        dest = EXPORTS / f"{name}.fbx"
        sz = export_fbx(ob, dest)
        exports[name] = {"path": str(dest.relative_to(ROOT)).replace("\\", "/"), "bytes": sz}
        log("export", dest.name, sz)
    for name, ob in [("SM_Palace_GateTunnel_Col", colg), ("SM_Palace_BlackPyramid_Col", colp)]:
        dest = COLL / f"{name}.fbx"
        sz = export_fbx(ob, dest)
        exports[name] = {"path": str(dest.relative_to(ROOT)).replace("\\", "/"), "bytes": sz}
        log("export", dest.name, sz)
    reports["exports"] = exports
    # toggle hide/render states for main scene (LOD0 visible; helpers hidden)
    for c in (c_lod1, c_lod2, c_lod3, c_col, SCAN_SOURCE_COLL):
        c.hide_render = True
        c.hide_viewport = True

    # ----- preview ground + tunnel blocker (render-only, not exported) -----
    build_preview_helpers(c_render)

    # ----- save blend -----
    for c in (c_lod0, c_render):
        c.hide_render = False
        c.hide_viewport = False
    blend_path = BLEND_DIR / "Chaoge_PalaceArt.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), check_existing=False)
    try:
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_mainfile(check_existing=False)
    except Exception as e:
        log("make_paths_relative failed (non-fatal):", repr(e))
    log("saved blend", blend_path, blend_path.stat().st_size)

    (BUILD / "build_report.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    # compact per-LOD summary
    for n, r in reports["assets"].items():
        log("SUMMARY", n, "tris", r.get("tris"), "bounds", [[round(x, 2) for x in b] for b in r.get("bounds_local_m", [])])
    log("DONE")


def build_preview_helpers(c_render):
    # large dark ground plane 500 x 500 centered around pyramid; preview only (not exported)
    size = 2400.0
    cx, cy = 55.0, 0.0
    nx, ny = 108, 108
    asm = Assembler("Preview_Ground")
    verts = []
    faces = []
    for iy in range(ny + 1):
        for ix in range(nx + 1):
            x = cx + (ix / nx - 0.5) * size
            y = cy + (iy / ny - 0.5) * size
            # flat at gate/corridor; subtle undulation near; distant ridgelines for horizon
            r = math.hypot(x - 5.0, y)
            amp = smoothstep(14.0, 60.0, r) * 0.9
            far = smoothstep(150.0, 720.0, r) * (7.0 + 16.0 * max(0.0, fbm(x * 0.0075, y * 0.0075, 3.1) + 0.20)
                                                + 8.0 * max(0.0, fbm(x * 0.024, y * 0.024, 7.3) + 0.10))
            z = -0.045 + amp * (0.55 * fbm(x * 0.045, y * 0.05, 12.3) + 0.25 * fbm(x * 0.11, y * 0.12, 5.7)) - (1 - smoothstep(4.0, 14.0, r)) * 0.03 + far
            verts.append((x, y, z))
    for iy in range(ny):
        for ix in range(nx):
            a = iy * (nx + 1) + ix
            b = a + 1
            c = a + nx + 1
            d = c + 1
            faces.append((a, b, d, c))
    asm.verts = verts
    # box uv for ground scaled 9 m per tile
    mi = asm._mat("PreviewGround")
    asm.faces = faces
    for f in faces:
        asm.uvs.append([(verts[i][0] / 12.0, verts[i][1] / 12.0) for i in f])
        asm.mat_idx.append(mi)
    asm.tri_count = len(faces) * 2
    asm.mats = ["PreviewGround"]
    ground = asm.to_object("Preview_Ground", c_render)
    ground.hide_set(False)
    # tunnel far end black plane (render only)
    asm2 = Assembler("Preview_TunnelEnd_Black")
    asm2.add_box((46.24, 46.26), (-1.56, 1.56), (FLOOR_Z - 0.02, TUN_CEIL_Z - 0.01), "PreviewBlack", tile=4.0, record_box=False)
    # reverse material list mapping issue: add_box registered index 0 pointing PreviewBlack
    end = asm2.to_object("Preview_TunnelEnd_Black", c_render)
    end.hide_set(False)
    # cameras + lights
    add_preview_cameras_and_lights(c_render)


def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def add_light(c_render, name, kind, loc, energy, color, **kwargs):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = color
    if kind == "POINT":
        ld.shadow_soft_size = kwargs.get("radius", 0.2)
    elif kind == "SUN":
        ld.angle = kwargs.get("angle", 0.015)
    elif kind == "AREA":
        ld.shape = "DISK"
        ld.size = kwargs.get("size", 8.0)
    ob = bpy.data.objects.new(name, ld)
    c_render.objects.link(ob)
    ob.location = Vector(loc)
    if "target" in kwargs:
        look_at(ob, kwargs["target"])
    return ob


def add_preview_cameras_and_lights(c_render):
    # Cameras
    cams = {
        "CAM_Day_Side": ((-96.0, 26.0, 34.0), (40.0, 0.0, 47.5), 23.0),
        "CAM_Night_Side": ((-90.0, 40.0, 26.0), (38.0, 0.0, 47.5), 23.0),
        "CAM_Portal_Close": ((-12.0, 3.6, 1.90), (0.5, 0.05, 2.95), 24.5),
        "CAM_Tunnel_Interior": ((2.25, 0.12, 1.92), (32.0, -0.05, 1.50), 20.0),
    }
    for name, (loc, tgt, lens) in cams.items():
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.sensor_width = 36.0
        cd.clip_start = 0.05
        cd.clip_end = 3000.0
        ob = bpy.data.objects.new(name, cd)
        c_render.objects.link(ob)
        ob.location = Vector(loc)
        look_at(ob, tgt)
    # Day sun + soft sky key
    add_light(c_render, "LIGHT_Day_Sun", "SUN", (-80, -60, 90), 3.6, (1.0, 0.86, 0.70), target=(52, 0, 20), angle=0.018)
    add_light(c_render, "LIGHT_Day_Fill", "AREA", (-45, 40, 30), 6000.0, (0.58, 0.72, 1.0), size=28.0, target=(25, 0, 20))
    # Night moon key + cool rim
    add_light(c_render, "LIGHT_Night_Moon", "SUN", (-90, 70, 70), 0.85, (0.52, 0.66, 1.0), target=(45, 0, 25), angle=0.02)
    add_light(c_render, "LIGHT_Night_Fill", "AREA", (-40, 55, 35), 2200.0, (0.28, 0.42, 0.8), size=40.0, target=(30, 0, 30))
    add_light(c_render, "LIGHT_Night_WarmBounce", "AREA", (-18, 0, 4.5), 900.0, (1.0, 0.52, 0.24), size=7.0, target=(0, 0, 2.2))
    # Torches: 2 outside + 5 inside (matches sockets.json)
    torch_pos = [(-1.45, 3.65, 1.80), (-1.45, -3.65, 1.80), (8.0, 1.35, 1.60), (16.0, -1.35, 1.72), (24.0, 1.35, 1.72), (32.0, -1.35, 1.72), (40.0, 1.35, 1.72)]
    for i, p in enumerate(torch_pos):
        add_light(c_render, f"LIGHT_Torch_{i+1:02d}", "POINT", p, 210.0 if i < 2 else 120.0, (1.0, 0.43, 0.16), radius=0.14)
    # Dusk closeup key (cool-blue soft, mimics blue hour)
    add_light(c_render, "LIGHT_Close_DuskKey", "AREA", (-10.0, 4.5, 8.0), 1300.0, (0.48, 0.63, 1.0), size=12.0, target=(1.0, 0.0, 2.5))
    # save as hidden? keep in collection


if __name__ == "__main__":
    main()
