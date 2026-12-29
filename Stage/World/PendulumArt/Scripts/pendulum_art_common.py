#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared Blender helpers for Stage/World/PendulumArt asset production (headless, CPU).

No external add-ons required; only Blender built-in bpy/bmesh/mathutils.
All outputs stay under Stage/World/PendulumArt.
"""
from __future__ import annotations

import json
import math
import pathlib
import random
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import bpy
import bmesh
from mathutils import Euler, Matrix, Quaternion, Vector, noise as mnoise

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
TEX_DIR = STAGE / "Assets" / "Textures"
FBX_DIR = STAGE / "Assets" / "FBX"
BLEND_DIR = STAGE / "Assets" / "Blend"
PREVIEW_DIR = STAGE / "Previews"
EVIDENCE_DIR = STAGE / "Evidence"
WORK_DIR = STAGE / "Work"

# Nominal pendulum dimensions (H = 20 m -> uniform scale S = H/20 = 1.0)
NOMINAL_H = 20.0
TOWER_H = 20.9
TOWER_W = 1.8
TOWER_X = 5.6          # tower centres at +/-0.28*H
TOWER_BASE_Z = -20.8   # relative to pivot (Gy-0.8 vs pivot Gy+H=Gy+20)
TOWER_TOP_Z = 0.10     # relative to pivot
BOB_Z = -18.44         # -0.922*H (matches P.BobLocalY at H=20)
BOB_R = 1.54           # 0.077*H  (matches P.BobRadius at H=20)
LINTEL_BOTTOM = 0.10
LINTEL_TOP = 1.70
LINTEL_HALF_LEN = 7.2
LINTEL_HALF_DEPTH = 0.90


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def ensure_dirs():
    for d in (TEX_DIR, FBX_DIR, BLEND_DIR, PREVIEW_DIR, EVIDENCE_DIR, WORK_DIR):
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def _img(name: str, path: pathlib.Path, colorspace: str):
    img = bpy.data.images.load(str(path), check_existing=True)
    img.name = name
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


def make_pbr_material(
    name: str,
    color_file: str,
    normal_file: Optional[str] = None,
    rough_file: Optional[str] = None,
    metal_file: Optional[str] = None,
    tint: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    normal_strength: float = 1.0,
    rough_scale: float = 1.0,
    rough_add: float = 0.0,
    metallic_const: Optional[float] = None,
    metal_tint: float = 1.0,
    normal_is_dx: bool = True,
    saturation: float = 1.0,
    color_value: float = 1.0,
    roughness_channels: str = "RGB",
):
    """Principled material fed by real texture maps (only scalar/int/vector
    constants are procedural here). DX normal maps are flipped in green for
    Blender preview while the stored image remains the UE-native DX map."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1.0)

    tex = nodes.new("ShaderNodeTexImage")
    tex.name = "BaseColorTex"
    tex.image = _img(name + "_D", TEX_DIR / color_file, "sRGB")
    tex.location = (-960, 320)
    col_out = tex.outputs["Color"]
    if abs(saturation - 1.0) > 1e-4 or abs(color_value - 1.0) > 1e-4:
        hs = nodes.new("ShaderNodeHueSaturation")
        hs.name = "Grade"
        hs.inputs["Saturation"].default_value = saturation
        hs.inputs["Value"].default_value = color_value
        hs.location = (-740, 320)
        links.new(col_out, hs.inputs["Color"])
        col_out = hs.outputs["Color"]
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    mix.inputs["Color2"].default_value = (tint[0], tint[1], tint[2], 1.0)
    mix.location = (-460, 320)
    links.new(col_out, mix.inputs["Color1"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])

    if rough_file:
        rtex = nodes.new("ShaderNodeTexImage")
        rtex.name = "RoughnessTex"
        rtex.image = _img(name + "_R", TEX_DIR / rough_file, "Non-Color")
        rtex.location = (-760, 20)
        mathn = nodes.new("ShaderNodeMath")
        mathn.operation = "MULTIPLY_ADD" if rough_add else "MULTIPLY"
        mathn.inputs[1].default_value = rough_scale
        if rough_add:
            mathn.inputs[2].default_value = rough_add
        mathn.use_clamp = True
        mathn.location = (-460, 20)
        links.new(rtex.outputs["Color"], mathn.inputs[0])
        links.new(mathn.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.85

    if metal_file:
        mtex = nodes.new("ShaderNodeTexImage")
        mtex.name = "MetallicTex"
        mtex.image = _img(name + "_M", TEX_DIR / metal_file, "Non-Color")
        mtex.location = (-760, -240)
        if abs(metal_tint - 1.0) > 1e-4:
            mm = nodes.new("ShaderNodeMath")
            mm.operation = "MULTIPLY"
            mm.inputs[1].default_value = metal_tint
            mm.use_clamp = True
            links.new(mtex.outputs["Color"], mm.inputs[0])
            links.new(mm.outputs["Value"], bsdf.inputs["Metallic"])
        else:
            links.new(mtex.outputs["Color"], bsdf.inputs["Metallic"])
    elif metallic_const is not None:
        bsdf.inputs["Metallic"].default_value = metallic_const

    if normal_file:
        ntex = nodes.new("ShaderNodeTexImage")
        ntex.name = "NormalTex"
        ntex.image = _img(name + "_N", TEX_DIR / normal_file, "Non-Color")
        ntex.location = (-760, -500)
        ncol = ntex.outputs["Color"]
        if normal_is_dx:
            sep = nodes.new("ShaderNodeSeparateColor")
            sep.location = (-560, -500)
            inv = nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            inv.location = (-380, -560)
            comb = nodes.new("ShaderNodeCombineColor")
            comb.location = (-200, -500)
            links.new(ncol, sep.inputs["Color"])
            links.new(sep.outputs["Red"], comb.inputs["Red"])
            links.new(sep.outputs["Green"], inv.inputs[1])
            links.new(inv.outputs["Value"], comb.inputs["Green"])
            links.new(sep.outputs["Blue"], comb.inputs["Blue"])
            ncol = comb.outputs["Color"]
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        nmap.location = (-40, -500)
        links.new(ncol, nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    mat.diffuse_color = (tint[0] * 0.5, tint[1] * 0.5, tint[2] * 0.5, 1.0)
    return mat


def build_materials() -> Dict[str, bpy.types.Material]:
    # parameters mirror Config/threebody-pendulum-art.json (same values used by UE import tool)
    mats = {}
    mats["Stone"] = make_pbr_material(
        "M_PendulumStone", "T_Pendulum_Stone_D.jpg", "T_Pendulum_Stone_N.jpg", "T_Pendulum_Stone_R.jpg",
        tint=(0.80, 0.84, 0.92), normal_strength=1.45, rough_scale=0.95, rough_add=0.03, saturation=0.72)
    mats["StoneWear"] = make_pbr_material(
        "M_PendulumStoneWear", "T_Pendulum_Stone_D.jpg", "T_Pendulum_Stone_N.jpg", "T_Pendulum_Stone_R.jpg",
        tint=(0.52, 0.50, 0.50), normal_strength=1.10, rough_scale=0.95, rough_add=0.03, saturation=0.60)
    mats["Bob"] = make_pbr_material(
        "M_PendulumBob", "T_Pendulum_Bob_D.png", "T_Pendulum_Bob_N.png", "T_Pendulum_Bob_R.png",
        tint=(1.06, 1.02, 0.97), normal_strength=1.30, rough_scale=0.92, rough_add=0.02, saturation=0.88)
    mats["Rope"] = make_pbr_material(
        "M_PendulumRope", "T_Pendulum_Rope_D.jpg", "T_Pendulum_Rope_N.jpg", "T_Pendulum_Rope_R.jpg",
        tint=(1.45, 1.28, 1.06), normal_strength=1.50, rough_scale=0.88, rough_add=0.04, saturation=0.92)
    mats["Wood"] = make_pbr_material(
        "M_PendulumWood", "T_Pendulum_Wood_D.jpg", "T_Pendulum_Wood_N.jpg", "T_Pendulum_Wood_R.jpg",
        tint=(1.62, 1.44, 1.26), normal_strength=1.25, rough_scale=0.92, rough_add=0.02, saturation=0.95)
    mats["Iron"] = make_pbr_material(
        "M_PendulumIron", "T_Pendulum_Iron_D.jpg", "T_Pendulum_Iron_N.jpg", "T_Pendulum_Iron_R.jpg",
        "T_Pendulum_Iron_M.jpg", tint=(0.46, 0.43, 0.41), normal_strength=1.18, rough_scale=0.85, rough_add=0.05,
        metal_tint=0.80, saturation=0.70)
    mats["RopeCoil"] = make_pbr_material(
        "M_PendulumRopeCoil", "T_Pendulum_RopeCoil_D.png", "T_Pendulum_RopeCoil_N.png", None,
        tint=(1.16, 1.10, 1.00), normal_strength=1.30, metallic_const=0.0, saturation=0.95)
    return mats


# ---------------------------------------------------------------------------
# Geometry builder
# ---------------------------------------------------------------------------

def box_uv(pts: Sequence[Vector], tile: float = 1.4, offset: Tuple[float, float] = (0.0, 0.0)):
    p0, p1, p2 = pts[0], pts[1], pts[2]
    n = (p1 - p0).cross(p2 - p0)
    ax = max(range(3), key=lambda i: abs(n[i]))
    out = []
    for p in pts:
        if ax == 0:
            u, v = p.y, p.z
        elif ax == 1:
            u, v = p.x, p.z
        else:
            u, v = p.x, p.y
        out.append((u / tile + offset[0], v / tile + offset[1]))
    return out


class GeoBuilder:
    def __init__(self):
        self.verts: List[Tuple[float, float, float]] = []
        self.faces: List[Tuple[int, ...]] = []
        self.uvs: List[List[Tuple[float, float]]] = []
        self.mat_ids: List[int] = []

    def add(self, verts: Sequence[Sequence[float]], faces: Sequence[Sequence[int]],
            uvs: Optional[Sequence[Sequence[Tuple[float, float]]]] = None,
            mat_id: int = 0):
        off = len(self.verts)
        self.verts.extend((float(v[0]), float(v[1]), float(v[2])) for v in verts)
        for fi, f in enumerate(faces):
            self.faces.append(tuple(off + int(i) for i in f))
            self.uvs.append(list(uvs[fi]) if uvs is not None else [(0.0, 0.0)] * len(f))
            self.mat_ids.append(mat_id)

    def add_mesh(self, other: "GeoBuilder"):
        off = len(self.verts)
        self.verts.extend(other.verts)
        for f, uv, mi in zip(other.faces, other.uvs, other.mat_ids):
            self.faces.append(tuple(off + i for i in f))
            self.uvs.append(uv)
            self.mat_ids.append(mi)

    def build(self, name: str, materials: Sequence[bpy.types.Material], smooth: bool = True,
              sharp_angle_deg: Optional[float] = None, recalc: bool = True):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        for poly, fuv in zip(mesh.polygons, self.uvs):
            for li, uvv in zip(poly.loop_indices, fuv):
                uv.data[li].uv = (float(uvv[0]), float(uvv[1]))
        for m in materials:
            mesh.materials.append(m)
        if any(self.mat_ids):
            for poly, mi in zip(mesh.polygons, self.mat_ids):
                poly.material_index = mi
        if recalc or sharp_angle_deg is not None:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            if recalc:
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            if sharp_angle_deg is not None:
                thr = math.radians(sharp_angle_deg)
                for f in bm.faces:
                    f.smooth = smooth
                for e in bm.edges:
                    if len(e.link_faces) == 2:
                        try:
                            ang = e.calc_face_angle(0.0)
                        except Exception:
                            ang = 0.0
                        e.smooth = not (ang > thr)
                    else:
                        e.smooth = False
            else:
                for f in bm.faces:
                    f.smooth = smooth
            bm.to_mesh(mesh)
            bm.free()
        mesh.update()
        mesh.validate(verbose=False)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def apply_weighted_normals(obj, weight: int = 60, keep_sharp: bool = True):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    mod = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    mod.mode = "FACE_AREA"
    mod.weight = weight
    mod.keep_sharp = keep_sharp
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as exc:  # pragma: no cover
        print("WARN weighted normal apply failed", obj.name, exc)
        obj.modifiers.remove(mod)
    obj.select_set(False)


def beveled_box_geo(gb: GeoBuilder,
                    center: Sequence[float], size: Sequence[float],
                    bevel: float = 0.03, segments: int = 2,
                    rot_deg: Sequence[float] = (0.0, 0.0, 0.0),
                    uv_tile: float = 1.4, uv_offset: Sequence[float] = (0.0, 0.0),
                    mat_id: int = 0,
                    seed: int = 0, chip_corners: Sequence[int] = (),
                    chip_depth: float = 0.05, shear: Tuple[float, float] = (0.0, 0.0),
                    taper: float = 0.0, noise_amp: float = 0.0, noise_freq: float = 1.7,
                    noise_on_outer_only: bool = False):
    """Create one beveled, optionally chipped/sheared ashlar block in world space."""
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        # local unit cube [-0.5, 0.5]; taper top/bottom
        t = (v.co.z + 0.5)
        k = 1.0 + taper * (t - 0.5)
        v.co.x *= sx * k
        v.co.y *= sy * k
        v.co.z *= sz
    if bevel > 1e-5:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, profile=0.68,
                        affect="EDGES", clamp_overlap=True)
    bm.verts.ensure_lookup_table()
    # corner chips: local cube corner coordinates (+/-sx/2, +/-sy/2, +/-sz/2)
    corners = []
    for ix in (-1, 1):
        for iy in (-1, 1):
            for iz in (-1, 1):
                corners.append(Vector((ix * sx * 0.5, iy * sy * 0.5, iz * sz * 0.5)))
    for ci in chip_corners:
        c = corners[ci % 8]
        depth = chip_depth * rng.uniform(0.75, 1.25)
        for v in bm.verts:
            d = (v.co - c).length
            reach = max(0.06, depth * 3.2)
            if d < reach:
                w = (1.0 - d / reach) ** 1.5
                inward = -c.normalized()
                v.co += inward * depth * w
                v.co += Vector((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3))).normalized() * depth * 0.25 * w
    raw_seed = Vector((seed * 0.137 % 13.7, seed * 0.291 % 7.3, seed * 0.413 % 5.1))
    for v in bm.verts:
        # shear
        v.co.x += shear[0] * v.co.z
        v.co.y += shear[1] * v.co.z
        if noise_amp > 0.0:
            w = 1.0
            if noise_on_outer_only:
                w = max(0.0, abs(v.co.z) / max(sz * 0.5, 1e-4))
            nv = mnoise.noise_vector(v.co * noise_freq + raw_seed)
            v.co += Vector((nv.x, nv.y, nv.z)) * noise_amp * w
    rot = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix()
    cen = Vector(center)
    verts = [tuple(rot @ v.co + cen) for v in bm.verts]
    bm.faces.ensure_lookup_table()
    faces = []
    fuvs = []
    for f in bm.faces:
        pts = [rot @ v.co + cen for v in f.verts]
        # skip fully internal tiny back faces? keep all (closed solid)
        idx = [v.index for v in f.verts]
        faces.append(idx)
        fuvs.append(box_uv(pts, tile=uv_tile, offset=(uv_offset[0], uv_offset[1])))
    bm.free()
    gb.add(verts, faces, fuvs, mat_id=mat_id)


def align_vert(BM_or_verts):
    pass


# ---------------------------------------------------------------------------
# Rope sweep
# ---------------------------------------------------------------------------

def rope_sweep(points: Sequence[Sequence[float]], radius: float, *,
               sides: int = 8, closed: bool = False, caps: bool = True,
               twist_pitch: float = 0.34, lobe_amp: float = 0.085,
               uv_u_repeat: float = 1.0, uv_v_per_m: float = 1.9,
               twist_phase: float = 0.0, plane_normal: Optional[Sequence[float]] = None,
               radius_profile=None, mat_id: int = 0) -> GeoBuilder:
    """Sweep a twisted 3-strand style rope cross-section along a polyline."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    gb = GeoBuilder()
    if n < 2:
        return gb
    tangents: List[Vector] = []
    for i in range(n):
        if closed:
            t = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-9:
            t = Vector((0, 0, -1))
        tangents.append(t.normalized())
    # arc length
    s = [0.0] * n
    for i in range(1, n):
        s[i] = s[i - 1] + (pts[i] - pts[i - 1]).length
    total_len = s[-1] + ((pts[0] - pts[-1]).length if closed else 0.0)
    if closed and total_len > 1e-6:
        k_turns = max(1, int(round(total_len / max(twist_pitch, 1e-4))))
        pitch_eff = total_len / k_turns
    else:
        pitch_eff = twist_pitch
    # frames
    normals: List[Vector] = []
    binormals: List[Vector] = []
    if plane_normal is not None:
        pn = Vector(plane_normal).normalized()
        for i in range(n):
            t = tangents[i]
            nn = pn - t * pn.dot(t)
            if nn.length < 1e-6:
                nn = Vector((1, 0, 0)) - t * t.x
            nn.normalize()
            normals.append(nn)
            binormals.append(t.cross(nn).normalized())
    else:
        t0 = tangents[0]
        ref = Vector((0, 0, 1)) if abs(t0.z) < 0.9 else Vector((1, 0, 0))
        nn = (ref - t0 * ref.dot(t0)).normalized()
        normals.append(nn)
        binormals.append(t0.cross(nn).normalized())
        for i in range(1, n):
            q = tangents[i - 1].rotation_difference(tangents[i])
            nn = (q @ normals[-1])
            nn = (nn - tangents[i] * nn.dot(tangents[i])).normalized()
            normals.append(nn)
            binormals.append(tangents[i].cross(nn).normalized())
    ring_n = sides + 1  # seam duplicate for UVs
    verts: List[Tuple[float, float, float]] = []
    uvs_grid: List[List[Tuple[float, float]]] = []
    for i in range(n):
        c = pts[i]
        t = tangents[i]
        nn = normals[i]
        bb = binormals[i]
        for k in range(ring_n):
            th = 2.0 * math.pi * (k % sides) / sides
            rad = radius
            if radius_profile is not None:
                rad = radius * radius_profile(i / max(1, n - 1), th)
            rr = rad * (1.0 + lobe_amp * math.cos(3.0 * th + 2.0 * math.pi * s[i] / pitch_eff + twist_phase))
            p = c + nn * (math.cos(th) * rr) + bb * (math.sin(th) * rr)
            verts.append((p.x, p.y, p.z))
    faces = []
    fuvs = []
    rings = n if closed else n - 1
    for i in range(rings):
        j = (i + 1) % n
        s0 = s[i]
        s1 = s[j] if j > i else total_len
        for k in range(sides):
            a = i * ring_n + k
            b = i * ring_n + k + 1
            c2 = j * ring_n + k + 1
            d = j * ring_n + k
            faces.append((a, b, c2, d))
            u0 = (k / sides) * uv_u_repeat
            u1 = ((k + 1) / sides) * uv_u_repeat
            fuvs.append([(u0, s0 * uv_v_per_m), (u1, s0 * uv_v_per_m),
                         (u1, s1 * uv_v_per_m), (u0, s1 * uv_v_per_m)])
    if caps and not closed:
        c0 = pts[0] - tangents[0] * (radius * 0.35)
        c1 = pts[-1] + tangents[-1] * (radius * 0.35)
        i0 = len(verts)
        verts.append((c0.x, c0.y, c0.z))
        i1 = len(verts)
        verts.append((c1.x, c1.y, c1.z))
        for k in range(sides):
            a = k
            b = k + 1
            faces.append((i0, b, a))
            fuvs.append([(0.5, 0.0), (0.5, 0.05), (0.5, 0.05)])
            a2 = (n - 1) * ring_n + k
            b2 = (n - 1) * ring_n + k + 1
            faces.append((i1, a2, b2))
            fuvs.append([(0.5, s[-1]), (0.5, s[-1] + 0.05), (0.5, s[-1] + 0.05)])
    gb.add(verts, faces, fuvs, mat_id=mat_id)
    return gb


def polyline_resample(points: Sequence[Sequence[float]], count: int, closed: bool = False) -> List[Vector]:
    """Catmull-Rom-ish re-sample (centripetal chordal linear interpolation with smoothing)."""
    pts = [Vector(p) for p in points]
    if len(pts) < 2:
        return pts
    if closed:
        ext = [pts[-1]] + pts + [pts[0], pts[1]]
        segs = len(pts)
    else:
        ext = [pts[0] * 2 - pts[1]] + pts + [pts[-1] * 2 - pts[-2]]
        segs = len(pts) - 1
    out: List[Vector] = []
    total_samples = count if closed else count - 1
    for idx in range(total_samples + (0 if closed else 1)):
        u = (idx / total_samples) * segs
        seg = min(int(u), segs - 1)
        t = u - seg
        p0, p1, p2, p3 = ext[seg], ext[seg + 1], ext[seg + 2], ext[seg + 3]
        t2, t3 = t * t, t * t * t
        p = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
        out.append(p)
    return out


def cylinder_geo(gb: GeoBuilder, center: Sequence[float], radius: float, length: float,
                 axis: str = "Z", segments: int = 24, mat_id: int = 0,
                 uv_tile: float = 0.8, uv_offset: Sequence[float] = (0.0, 0.0)) -> None:
    """Closed cylinder/capped disk built with bmesh, appended to GeoBuilder."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments,
                          radius1=radius, radius2=radius, depth=length)
    if axis == "X":
        rot = Euler((0.0, math.radians(90.0), 0.0), "XYZ").to_matrix()
    elif axis == "Y":
        rot = Euler((math.radians(90.0), 0.0, 0.0), "XYZ").to_matrix()
    else:
        rot = Matrix.Identity(3)
    cen = Vector(center)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    verts = [tuple(rot @ v.co + cen) for v in bm.verts]
    faces, fuvs = [], []
    for f in bm.faces:
        idx = [v.index for v in f.verts]
        pts = [rot @ v.co + cen for v in f.verts]
        faces.append(idx)
        fuvs.append(box_uv(pts, tile=uv_tile, offset=uv_offset))
    bm.free()
    gb.add(verts, faces, fuvs, mat_id=mat_id)


def resample_closed_polyline(points: Sequence[Sequence[float]], n: int) -> List[Vector]:
    """Uniform arc-length resample of a closed 3D polyline (n points, no duplicate end)."""
    pts = [Vector(p) for p in points]
    m = len(pts)
    seg_len = [(pts[(i + 1) % m] - pts[i]).length for i in range(m)]
    total = sum(seg_len)
    out: List[Vector] = []
    for k in range(n):
        s = total * k / n
        acc = 0.0
        for i in range(m):
            if acc + seg_len[i] >= s - 1e-12:
                t = 0.0 if seg_len[i] < 1e-12 else (s - acc) / seg_len[i]
                out.append(pts[i].lerp(pts[(i + 1) % m], min(1.0, max(0.0, t))))
                break
            acc += seg_len[i]
    return out


def rounded_rect_outline(cy: float, cz: float, hy: float, hz: float, r: float, arc_steps: int = 10) -> List[Tuple[float, float]]:
    """Dense CCW outline of a rounded rectangle in the (Y,Z) plane."""
    r = min(r, hy - 1e-4, hz - 1e-4)
    pts: List[Tuple[float, float]] = []
    corners = [
        (cy + hy - r, cz + hz - r, 0.0),
        (cy - hy + r, cz + hz - r, 90.0),
        (cy - hy + r, cz - hz + r, 180.0),
        (cy + hy - r, cz - hz + r, 270.0),
    ]
    for (ox, oz, a0) in corners:
        for k in range(arc_steps + 1):
            a = math.radians(a0 + 90.0 * k / arc_steps)
            pts.append((ox + r * math.cos(a), oz + r * math.sin(a)))
    return pts


# ---------------------------------------------------------------------------
# Object utilities
# ---------------------------------------------------------------------------

def decimate_object(obj, ratio: float):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    mod = obj.modifiers.new("Decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)
    return obj


def mesh_stats(obj) -> Dict[str, Any]:
    me = obj.data
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    mn = [min(xs), min(ys), min(zs)]
    mx = [max(xs), max(ys), max(zs)]
    tris = sum(max(1, len(p.vertices) - 2) for p in me.polygons)
    return {
        "name": obj.name,
        "verts": len(me.vertices), "polys": len(me.polygons), "tris": tris,
        "bounds_min": [round(v, 4) for v in mn], "bounds_max": [round(v, 4) for v in mx],
        "size": [round(mx[i] - mn[i], 4) for i in range(3)],
        "uv_layers": list(me.uv_layers.keys()),
        "materials": [m.name if m else None for m in me.materials],
        "material_slots_used": sorted(set(p.material_index for p in me.polygons)),
    }


def export_fbx(objs: Sequence[bpy.types.Object], path: pathlib.Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(
        filepath=str(path),
        use_selection=True,
        use_visible=False,
        object_types={"MESH"},
        apply_scale_options="FBX_SCALE_ALL",
        apply_unit_scale=True,
        global_scale=1.0,
        axis_forward="-Y",
        axis_up="Z",
        bake_space_transform=False,
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        use_tspace=False,
        use_custom_props=False,
        add_leaf_bones=False,
        bake_anim=False,
        path_mode="AUTO",
        embed_textures=False,
    )
    bpy.ops.object.select_all(action="DESELECT")


def save_blend(path: pathlib.Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    # relink textures relative to Assets/Blend -> ../Textures/<basename>
    for img in bpy.data.images:
        if img.source != "FILE":
            continue
        base = pathlib.Path(img.filepath).name
        if (TEX_DIR / base).is_file():
            img.filepath = "//../Textures/" + base
    bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, compress=True)


# ---------------------------------------------------------------------------
# Preview rendering helpers (Cycles CPU, low samples, no GPU)
# ---------------------------------------------------------------------------

def setup_cycles_preview(scene, res=(1280, 720), samples=40, exposure=0.35, sun_energy=4.2, sky_strength=0.45):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 6
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = exposure
    # world: dusky gradient dome (deep blue zenith, dusty warm horizon)
    # Generated Z runs roughly [-1,1] in world shaders; map [-0.06,0.55] -> [0,1].
    if scene.world is None:
        scene.world = bpy.data.worlds.new("PendulumWorld")
    w = scene.world
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = -0.06
    mr.inputs["From Max"].default_value = 0.55
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    e0 = ramp.color_ramp.elements[0]
    e0.position = 0.0
    e0.color = (0.64, 0.41, 0.25, 1.0)     # low horizon warm dust
    e1 = ramp.color_ramp.elements[1]
    e1.position = 0.75
    e1.color = (0.012, 0.025, 0.070, 1.0)  # zenith deep blue
    e2 = ramp.color_ramp.elements.new(0.11)
    e2.color = (0.34, 0.25, 0.19, 1.0)
    e3 = ramp.color_ramp.elements.new(0.30)
    e3.color = (0.07, 0.10, 0.19, 1.0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = sky_strength
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    # key low sun (warm slanted beam from camera-left front)
    if "PreviewSun" not in bpy.data.objects:
        sd = bpy.data.lights.new("PreviewSun", "SUN")
        sd.energy = sun_energy
        sd.color = (1.0, 0.72, 0.48)
        sd.angle = math.radians(1.2)
        so = bpy.data.objects.new("PreviewSun", sd)
        scene.collection.objects.link(so)
        so.rotation_euler = Euler((math.radians(76.0), 0.0, math.radians(-44.0)), "XYZ")
    else:
        bpy.data.lights["PreviewSun"].energy = sun_energy
    # cool sky fill
    if "PreviewFill" not in bpy.data.objects:
        ld = bpy.data.lights.new("PreviewFill", "AREA")
        ld.energy = 3200.0
        ld.size = 18.0
        ld.color = (0.42, 0.58, 1.0)
        lo = bpy.data.objects.new("PreviewFill", ld)
        scene.collection.objects.link(lo)
        lo.location = (-18.0, -22.0, 6.0)
        lo.rotation_euler = Euler((math.radians(70.0), 0.0, math.radians(-38.0)), "XYZ")
    # warm rim from behind-right to separate silhouettes & reveal rope volume
    if "PreviewRim" not in bpy.data.objects:
        rd = bpy.data.lights.new("PreviewRim", "AREA")
        rd.energy = 4800.0
        rd.size = 11.0
        rd.color = (1.0, 0.56, 0.30)
        ro = bpy.data.objects.new("PreviewRim", rd)
        scene.collection.objects.link(ro)
        ro.location = (16.0, 20.0, 8.0)
        ro.rotation_euler = Euler((math.radians(70.0), 0.0, math.radians(145.0)), "XYZ")


def render_camera(scene, name: str, loc: Sequence[float], target: Sequence[float], lens: float = 35.0,
                  ortho_scale: Optional[float] = None, out_path: Optional[pathlib.Path] = None,
                  res: Optional[Tuple[int, int]] = None, samples: Optional[int] = None):
    cam_data = bpy.data.cameras.new("Cam_" + name)
    cam_data.lens = lens
    if ortho_scale:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho_scale
    cam_data.clip_start = 0.03
    cam_data.clip_end = 1500.0
    cam = bpy.data.objects.new("Cam_" + name, cam_data)
    scene.collection.objects.link(cam)
    cam.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    if res:
        scene.render.resolution_x, scene.render.resolution_y = res
    if samples:
        scene.cycles.samples = samples
    scene.render.filepath = str(out_path if out_path else PREVIEW_DIR / (name + ".png"))
    bpy.ops.render.render(write_still=True)
    return scene.render.filepath
