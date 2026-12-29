#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""05: Build the worker-station pulley rig, rope anchor and pull-rope segments.

Assets (nominal metres, S=1):
  * SM_Pendulum_PulleyStand : ground origin (0,0,0), sheave centre (0,0,1.12),
                              rope exits tangentially at top (0,0,1.343) toward +X.
                              Real scanned timber post/brace/sleeper + scanned rope coils,
                              lathe-turned grooved hardwood sheave, forged iron housing ironwork,
                              twisted fiber rope wrapped 3x in the groove.
  * SM_Pendulum_RopeAnchor  : ground stake + iron eye + rope hitch at z=1.02
  * SM_PullRope_Short       : 2.02 m straight twisted pull-rope segment (+Z, origin at bottom)
  * SM_PullRope_Long        : 2.71 m straight twisted pull-rope segment (+Z, origin at bottom)
Material slots:
  PulleyStand: 0=M_PendulumWood, 1=M_PendulumIron, 2=M_PendulumRope, 3=M_PendulumRopeCoil
  RopeAnchor : 0=M_PendulumWood, 1=M_PendulumIron, 2=M_PendulumRope
  PullRopes  : 0=M_PendulumRope
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import tessellate_polygon

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

RAW_DIR = C.WORK_DIR / "intermediate_glb"
MAT_WOOD, MAT_IRON, MAT_ROPE, MAT_COIL = 0, 1, 2, 3
ROPE_R = 0.033
SHEAVE_Z = 1.12
SHEAVE_R = 0.235
GROOVE_R = 0.190
SHEAVE_Y = 0.060


def import_raw_scan(filename: str, weld: bool = True, decimate: float | None = None, name: str = "scan"):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(RAW_DIR / filename))
    obj = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"][0]
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.select_set(False)
    if weld:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=2.5e-4)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    if decimate is not None:
        C.decimate_object(obj, decimate)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.delete_loose()
        bpy.ops.object.mode_set(mode="OBJECT")
        obj.select_set(False)
    obj.name = name
    print("SCAN_TEMPLATE", name, len(obj.data.vertices), len(obj.data.polygons), flush=True)
    return obj


def append_template(gb: C.GeoBuilder, tmpl, matrix: Matrix, tile: float, offset, mat_id: int,
                    box_project: bool = True):
    me = tmpl.data
    verts = []
    for v in me.vertices:
        p = matrix @ v.co
        verts.append((p.x, p.y, p.z))
    faces, fuvs = [], []
    uv_data = me.uv_layers.active.data if (not box_project and me.uv_layers.active) else None
    for poly in me.polygons:
        idx = list(poly.vertices)
        pts = [Vector(verts[i]) for i in idx]
        faces.append(idx)
        if box_project:
            fuvs.append(C.box_uv(pts, tile=tile, offset=offset))
        else:
            fuvs.append([tuple(uv_data[li].uv) for li in poly.loop_indices])
    gb.add(verts, faces, fuvs, mat_id=mat_id)


def lathe_y_geo(gb: C.GeoBuilder, center: Vector, profile_ry, segments: int, mat_id: int, tile: float = 0.45):
    """Lathe a closed (r,y) profile around the Y axis through center."""
    n = len(profile_ry)
    verts = []
    for s in range(segments):
        a = 2.0 * math.pi * s / segments
        ca, sa = math.cos(a), math.sin(a)
        for (r, y) in profile_ry:
            verts.append((center.x + r * ca, center.y + y, center.z + r * sa))
    faces, fuvs = [], []
    # cumulative profile length for v coordinate
    acc = [0.0]
    for i in range(n):
        r0, y0 = profile_ry[i]
        r1, y1 = profile_ry[(i + 1) % n]
        acc.append(acc[-1] + math.hypot(r1 - r0, y1 - y0))
    for s in range(segments):
        s2 = (s + 1) % segments
        u0 = s / segments * 3.0
        u1 = (s + 1) / segments * 3.0
        for i in range(n):
            i2 = (i + 1) % n
            a = s * n + i
            b = s2 * n + i
            c = s2 * n + i2
            d = s * n + i2
            faces.append((a, b, c, d))
            v0, v1 = acc[i] / tile, acc[i + 1] / tile
            fuvs.append([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
    gb.add(verts, faces, fuvs, mat_id=mat_id)


def extruded_polygon_y(gb: C.GeoBuilder, profile_xz, y0: float, y1: float, mat_id: int,
                       tile: float = 0.5, offset=(0.0, 0.0)):
    """Extrude a 2D XZ polygon between y0 and y1."""
    pts2 = [Vector((p[0], p[1], 0.0)) for p in profile_xz]
    tris = tessellate_polygon([pts2])
    n = len(profile_xz)
    verts = [(p[0], y0, p[1]) for p in profile_xz] + [(p[0], y1, p[1]) for p in profile_xz]
    faces, fuvs = [], []
    for t in tris:
        # front at y0 (normal -Y), back at y1 (normal +Y)
        f = (t[0], t[1], t[2])
        faces.append(f)
        fuvs.append(C.box_uv([Vector(verts[i]) for i in f], tile, offset))
        f2 = (n + t[0], n + t[2], n + t[1])
        faces.append(f2)
        fuvs.append(C.box_uv([Vector(verts[i]) for i in f2], tile, offset))
    for i in range(n):
        j = (i + 1) % n
        f = (i, j, n + j, n + i)
        faces.append(f)
        fuvs.append(C.box_uv([Vector(verts[k]) for k in f], tile, offset))
    gb.add(verts, faces, fuvs, mat_id=mat_id)


def basis_matrix(origin: Vector, z_axis: Vector, x_hint: Vector, sx: float, sy: float, sz: float) -> Matrix:
    z = z_axis.normalized()
    x = (x_hint - z * x_hint.dot(z))
    if x.length < 1e-5:
        x = Vector((1, 0, 0)) - z * z.x
    x.normalize()
    y = z.cross(x).normalized()
    m = Matrix.Identity(4)
    for r in range(3):
        m[r][0] = x[r] * sx
        m[r][1] = y[r] * sy
        m[r][2] = z[r] * sz
        m[r][3] = origin[r]
    return m


def build_pulley_stand(mats, pole_tmpl, beam_tmpl, coil_tmpl):
    gb = C.GeoBuilder()
    rng_seed = [3300]

    def wood_box(center, size, bevel=0.02, rot=(0, 0, 0), chips=(), chip_depth=0.02, noise=0.003):
        rng_seed[0] += 1
        C.beveled_box_geo(gb, center, size, bevel=bevel, segments=2, rot_deg=rot,
                          uv_tile=0.55, uv_offset=((rng_seed[0] * 0.37) % 2.3, (rng_seed[0] * 0.19) % 1.7),
                          mat_id=MAT_WOOD, seed=rng_seed[0], chip_corners=chips, chip_depth=chip_depth,
                          noise_amp=noise, noise_freq=5.0)

    def iron_box(center, size, bevel=0.008, rot=(0, 0, 0)):
        rng_seed[0] += 1
        C.beveled_box_geo(gb, center, size, bevel=bevel, segments=2, rot_deg=rot,
                          uv_tile=0.42, uv_offset=((rng_seed[0] * 0.21) % 1.4, (rng_seed[0] * 0.33) % 1.1),
                          mat_id=MAT_IRON, seed=rng_seed[0], noise_amp=0.0012, noise_freq=8.0)

    # ---------------- real scanned timber post (Old_Wooden_Pole) ----------------
    # raw pole lies along Blender +Y (4.728 m); rotate +90deg about X to stand upright
    Rx90 = Matrix.Rotation(math.radians(90.0), 4, "X")
    M_post = Matrix.Translation(Vector((-0.36, 0.0, 0.655))) @ Rx90 @ Matrix.Diagonal(Vector((0.95, 0.395, 1.15, 1.0)))
    append_template(gb, pole_tmpl, M_post, tile=0.58, offset=(0.3, 0.2), mat_id=MAT_WOOD, box_project=True)

    # ---------------- real scanned timber base sleeper + diagonal brace (Worn_Wooden_Beam) ----------------
    R_y90 = Matrix.Rotation(math.radians(90.0), 4, "Y")
    M_sleeper = Matrix.Translation(Vector((-0.76, 0.0, 0.070))) @ R_y90 @ Matrix.Diagonal(Vector((0.62, 0.86, 0.55, 1.0)))
    append_template(gb, beam_tmpl, M_sleeper, tile=0.52, offset=(0.7, 0.1), mat_id=MAT_WOOD, box_project=True)
    B = Vector((-0.80, 0.13, 0.10))
    P = Vector((-0.36, 0.13, 1.28))
    dvec = P - B
    M_brace = basis_matrix(B, dvec, Vector((0, 1, 0)), 0.56, 0.50, dvec.length / 2.47511)
    append_template(gb, beam_tmpl, M_brace, tile=0.52, offset=(0.2, 0.6), mat_id=MAT_WOOD, box_project=True)

    # ---------------- hewn head beam + twin cheek boards ----------------
    wood_box((-0.12, 0.0, 1.470), (0.86, 0.34, 0.175), bevel=0.022, chips=(2, 5), chip_depth=0.025, noise=0.004)
    profile = [(-0.505, 1.395), (-0.505, 1.10), (-0.39, 0.945), (-0.07, 0.935), (0.12, 1.02), (0.17, 1.20), (0.10, 1.395)]
    for sy in (-1, 1):
        y0, y1 = (0.108, 0.172) if sy > 0 else (-0.172, -0.108)
        extruded_polygon_y(gb, profile, y0, y1, mat_id=MAT_WOOD, tile=0.50, offset=(0.15 + sy * 0.2, 0.35))
        # cheek bolts with square washer plates
        for bx, bz in ((-0.43, 1.315), (-0.425, 1.10), (-0.07, 0.995), (0.075, 1.24), (0.02, 1.33)):
            C.cylinder_geo(gb, (bx, sy * 0.183, bz), 0.030, 0.022, axis="Y", segments=12,
                           mat_id=MAT_IRON, uv_tile=0.30, uv_offset=(bx * 2, bz * 2))
    # iron bands around head beam (two U-straps)
    for bxp in (-0.36, 0.04):
        iron_box((bxp, 0.0, 1.566), (0.052, 0.362, 0.022), bevel=0.005)
        for sy in (-1, 1):
            iron_box((bxp, sy * 0.176, 1.480), (0.052, 0.020, 0.190), bevel=0.005)
            C.cylinder_geo(gb, (bxp, sy * 0.192, 1.50), 0.022, 0.018, axis="Y", segments=10,
                           mat_id=MAT_IRON, uv_tile=0.25, uv_offset=(bxp * 3, 0.1))

    # ---------------- lathe-turned grooved hardwood sheave ----------------
    # (radius, y) closed profile around axle at z=1.12
    prof = [
        (0.048, -0.078), (0.085, -0.076), (0.090, -0.044), (0.170, -0.044),
        (0.180, -0.060), (0.232, -0.058), (0.236, -0.040), (0.196, -0.028),
        (0.196, 0.028), (0.236, 0.040), (0.232, 0.058), (0.180, 0.060),
        (0.170, 0.044), (0.090, 0.044), (0.085, 0.076), (0.048, 0.078),
    ]
    lathe_y_geo(gb, Vector((0.0, 0.0, SHEAVE_Z)), prof, 44, mat_id=MAT_WOOD, tile=0.42)
    # iron hub bushings / axle / caps
    for sy in (-1, 1):
        C.cylinder_geo(gb, (0.0, sy * 0.083, SHEAVE_Z), 0.070, 0.012, axis="Y", segments=28,
                       mat_id=MAT_IRON, uv_tile=0.30, uv_offset=(0.3, 0.2 + sy * 0.1))
        C.cylinder_geo(gb, (0.0, sy * 0.193, SHEAVE_Z), 0.086, 0.018, axis="Y", segments=28,
                       mat_id=MAT_IRON, uv_tile=0.30, uv_offset=(0.1, 0.5 + sy * 0.1))
        C.cylinder_geo(gb, (0.0, sy * 0.262, SHEAVE_Z), 0.062, 0.034, axis="Y", segments=20,
                       mat_id=MAT_IRON, uv_tile=0.28, uv_offset=(0.4, 0.15 + sy * 0.12))
    C.cylinder_geo(gb, (0.0, 0.0, SHEAVE_Z), 0.040, 0.54, axis="Y", segments=24,
                   mat_id=MAT_IRON, uv_tile=0.35, uv_offset=(0.2, 0.35))

    # ---------------- rope wrapped 3x in the sheave groove + horizontal top exit ----------------
    rope_loop_r = GROOVE_R + ROPE_R  # 0.223
    for ti, yy in enumerate((-0.034, 0.0, 0.034)):
        pts = []
        n = 52
        for k in range(n):
            th = 2.0 * math.pi * k / n
            rr = rope_loop_r + 0.0012 * math.sin(2 * th + ti)
            pts.append(Vector((rr * math.sin(th), yy + 0.0015 * math.sin(th + ti), SHEAVE_Z + rr * math.cos(th))))
        sub = C.rope_sweep(pts, ROPE_R, sides=8, closed=True, caps=False, twist_pitch=0.24,
                           lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=2.0,
                           twist_phase=ti * 1.3, plane_normal=(0.0, 1.0, 0.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    # top tangent exit strand toward +X (short 0.13 m stub that hands off into the
    # dynamic pull-rope segment starting at (0,0,SHEAVE_Z+rope_loop_r))
    exit_pts = [Vector((t * 0.13, 0.0, SHEAVE_Z + rope_loop_r - 0.006 * t * t)) for t in [i / 8.0 for i in range(9)]]
    sub = C.rope_sweep(exit_pts, ROPE_R, sides=8, closed=False, caps=True, twist_pitch=0.24,
                       lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=2.0, mat_id=MAT_ROPE)
    gb.add_mesh(sub)

    # ---------------- iron ground spikes through sleeper ----------------
    for sx in (-0.68, -0.12):
        C.cylinder_geo(gb, (sx, 0.085, 0.115), 0.022, 0.20, axis="Z", segments=10,
                       mat_id=MAT_IRON, uv_tile=0.25, uv_offset=(sx, 0.1))
        C.cylinder_geo(gb, (sx, 0.085, 0.222), 0.040, 0.030, axis="Z", segments=12,
                       mat_id=MAT_IRON, uv_tile=0.25, uv_offset=(sx, 0.5))

    # ---------------- real scanned Rope_Coil props (native UVs, RopeCoil material) ----------------
    M_coil1 = Matrix.Translation(Vector((0.30, 0.34, 0.0))) @ Matrix.Rotation(math.radians(24.0), 4, "Z") @ Matrix.Diagonal(Vector((1.22, 1.22, 1.22, 1.0)))
    append_template(gb, coil_tmpl, M_coil1, tile=0.2, offset=(0, 0), mat_id=MAT_COIL, box_project=False)
    M_coil2 = Matrix.Translation(Vector((-0.64, -0.33, 0.0))) @ Matrix.Rotation(math.radians(128.0), 4, "Z") @ Matrix.Diagonal(Vector((1.05, 1.05, 1.05, 1.0)))
    append_template(gb, coil_tmpl, M_coil2, tile=0.2, offset=(0, 0), mat_id=MAT_COIL, box_project=False)

    mats_list = [mats["Wood"], mats["Iron"], mats["Rope"], mats["RopeCoil"]]
    obj = gb.build("SM_Pendulum_PulleyStand", mats_list, smooth=True, sharp_angle_deg=52.0, recalc=True)
    return obj


def build_rope_anchor(mats, pole_tmpl):
    gb = C.GeoBuilder()
    # raw pole lies along Blender +Y; rotate +90deg about X to stand it upright,
    # bury 13 cm, and lean 3.5deg about Y.
    lean = math.radians(3.5)
    R_lean = Matrix.Rotation(lean, 4, "Y")
    Rx90 = Matrix.Rotation(math.radians(90.0), 4, "X")
    M = R_lean @ Matrix.Translation(Vector((0.0, 0.0, 0.54))) @ Rx90 @ Matrix.Diagonal(Vector((0.62, 0.285, 0.72, 1.0)))
    append_template(gb, pole_tmpl, M, tile=0.55, offset=(0.4, 0.3), mat_id=MAT_WOOD, box_project=True)
    # iron eye ring + staple on +X side at z=1.02 (follows 3.5deg lean)
    lean_shift = math.sin(lean) * (1.02 - 0.54)
    ring_c = Vector((lean_shift + 0.150, 0.0, 1.02))
    ring_pts = [ring_c + Vector((0.075 * math.cos(a), 0.0, 0.075 * math.sin(a))) for a in [2 * math.pi * k / 24 for k in range(24)]]
    sub = C.rope_sweep(ring_pts, 0.019, sides=7, closed=True, caps=False, twist_pitch=1.0, lobe_amp=0.0,
                       uv_u_repeat=1.0, uv_v_per_m=1.0, plane_normal=(0.0, 1.0, 0.0), mat_id=MAT_IRON)
    gb.add_mesh(sub)
    C.cylinder_geo(gb, (lean_shift + 0.105, 0.0, 1.02), 0.022, 0.10, axis="X", segments=10, mat_id=MAT_IRON, uv_tile=0.25)
    # rope hitch: 3 tight turns around the leaned stake at z=0.97..1.05 + a short tail toward the eye ring
    for ti, zz in enumerate((0.965, 1.000, 1.035)):
        cx = math.sin(lean) * (zz - 0.54)
        pts = [Vector((cx + 0.090 * math.cos(a), 0.078 * math.sin(a), zz + 0.002 * math.sin(2 * a + ti)))
               for a in [2 * math.pi * k / 32 for k in range(32)]]
        sub = C.rope_sweep(pts, 0.024, sides=8, closed=True, caps=False, twist_pitch=0.20, lobe_amp=0.08,
                           uv_u_repeat=1.0, uv_v_per_m=2.6, twist_phase=ti, plane_normal=(0.0, 0.0, 1.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    tail = [Vector((lean_shift + 0.115, 0.015, 1.015)), Vector((lean_shift + 0.155, 0.030, 1.022)),
            Vector((lean_shift + 0.195, 0.030, 1.050)), Vector((lean_shift + 0.225, 0.015, 1.065)),
            Vector((lean_shift + 0.245, 0.0, 1.050))]
    sub = C.rope_sweep(C.polyline_resample(tail, 16), 0.024, sides=8, closed=False, caps=True,
                       twist_pitch=0.20, lobe_amp=0.08, uv_u_repeat=1.0, uv_v_per_m=2.6, mat_id=MAT_ROPE)
    gb.add_mesh(sub)
    obj = gb.build("SM_Pendulum_RopeAnchor", [mats["Wood"], mats["Iron"], mats["Rope"]],
                   smooth=True, sharp_angle_deg=55.0, recalc=True)
    return obj


def build_pull_rope(mats, name: str, length: float, seed_phase: float, seizing_z):
    gb = C.GeoBuilder()
    n = max(40, int(length / 0.045))
    pts = [Vector((0.0, 0.0, length * k / (n - 1))) for k in range(n)]
    sub = C.rope_sweep(pts, 0.032, sides=8, closed=False, caps=True, twist_pitch=0.30, lobe_amp=0.085,
                       uv_u_repeat=1.0, uv_v_per_m=2.1, twist_phase=seed_phase, mat_id=MAT_ROPE)
    gb.add_mesh(sub)
    # seizing wraps only at the outer ends (internal hand-off at workers' hands stays seamless)
    for zz in seizing_z:
        ring = [Vector((0.041 * math.cos(a), 0.041 * math.sin(a), zz + 0.0015 * math.sin(2 * a)))
                for a in [2 * math.pi * k / 18 for k in range(18)]]
        sub = C.rope_sweep(ring, 0.011, sides=6, closed=True, caps=False, twist_pitch=0.10, lobe_amp=0.04,
                           uv_u_repeat=1.0, uv_v_per_m=3.5, plane_normal=(0.0, 0.0, 1.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    obj = gb.build(name, [mats["Rope"]], smooth=True, sharp_angle_deg=60.0, recalc=True)
    return obj


def main() -> int:
    C.reset_scene()
    C.ensure_dirs()
    mats = C.build_materials()
    t0 = time.time()
    beam_tmpl = import_raw_scan("SM_OpeningArt_WoodBeam.raw.glb", weld=True, decimate=0.010, name="WoodBeam_tmpl")
    pole_tmpl = import_raw_scan("SM_OpeningArt_WoodPole.raw.glb", weld=True, decimate=0.14, name="WoodPole_tmpl")
    coil_tmpl = import_raw_scan("SM_OpeningArt_RopeCoil.raw.glb", weld=True, decimate=0.006, name="RopeCoil_tmpl")
    for t in (beam_tmpl, pole_tmpl, coil_tmpl):
        t.hide_render = True
        t.hide_set(True)

    reports = []
    # ---- pulley stand ----
    stand = build_pulley_stand(mats, pole_tmpl, beam_tmpl, coil_tmpl)
    st = C.mesh_stats(stand)
    st.update({
        "nominal_frame": "origin = ground under pulley; sheave centre (0,0,1.12); rope exits top (0,0,1.343) toward +X",
        "material_slot_order": ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope", "M_PendulumRopeCoil"],
        "dependencies": ["T_Pendulum_Wood_D/N/R", "T_Pendulum_Iron_D/N/R/M", "T_Pendulum_Rope_D/N/R", "T_Pendulum_RopeCoil_D/N"],
        "scanned_parts": {
            "post": "Old_Wooden_Pole_ueqfdi0ga (decimated)",
            "sleeper_brace": "Worn_Wooden_Beam_tgmsdc0fa_01 (decimated)",
            "rope_coils": "Rope_Coil_vcsoddfs (decimated, native UV0)",
        },
        "rope_exit_top_local_m": [0.0, 0.0, round(SHEAVE_Z + GROOVE_R + ROPE_R, 4)],
    })
    C.export_fbx([stand], C.FBX_DIR / "SM_Pendulum_PulleyStand.fbx")
    C.save_blend(C.BLEND_DIR / "05_PulleyStand.blend")
    reports.append(st)
    print("STAND", st["tris"], st["verts"], st["size"], st["materials"], st["material_slots_used"], flush=True)
    bpy.data.objects.remove(stand, do_unlink=True)

    # ---- rope anchor ----
    anchor = build_rope_anchor(mats, pole_tmpl)
    st = C.mesh_stats(anchor)
    st.update({"nominal_frame": "origin = ground; stake to z~1.22; iron eye at z=1.02; rope hitch to +X",
               "material_slot_order": ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope"]})
    C.export_fbx([anchor], C.FBX_DIR / "SM_Pendulum_RopeAnchor.fbx")
    C.save_blend(C.BLEND_DIR / "06_RopeAnchor.blend")
    reports.append(st)
    print("ANCHOR", st["tris"], st["verts"], st["size"], flush=True)
    bpy.data.objects.remove(anchor, do_unlink=True)

    # ---- pull ropes ----
    for name, length, ph, sz, blend_name in (
            ("SM_PullRope_Short", 2.02, 0.4, [0.072, 0.100], "07_PullRopeShort.blend"),
            ("SM_PullRope_Long", 2.71, 1.9, [2.71 - 0.100, 2.71 - 0.072], "08_PullRopeLong.blend")):
        rope = build_pull_rope(mats, name, length, ph, sz)
        st = C.mesh_stats(rope)
        st.update({"nominal_frame": f"origin at start; +Z; nominal length {length} m; runtime stretch along Z <= ~8%",
                   "radius_m": 0.032, "material_slot_order": ["M_PendulumRope"]})
        C.export_fbx([rope], C.FBX_DIR / f"{name}.fbx")
        C.save_blend(C.BLEND_DIR / blend_name)
        reports.append(st)
        print(name, st["tris"], st["verts"], st["size"], flush=True)
        bpy.data.objects.remove(rope, do_unlink=True)
    (C.EVIDENCE_DIR / "asset_pulley_report.json").write_text(
        json.dumps({"assets": reports, "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
