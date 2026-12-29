#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""02: Build the two load-bearing, battered ashlar tower variants
(SM_Pendulum_TowerA / SM_Pendulum_TowerB).

Nominal local frame (metres, S = H/20 = 1):
  base z=0 (buried 0.8 m below terrain), top z=20.9 (= lintel underside),
  plinth footprint up to 2.60 x 2.60 m, shaft tapering from 2.00 x 2.00 m at
  z=2.30 to 1.56 x 1.56 m at z=18.55, then a 4-course corbelled load-bearing
  capital flaring back to 2.24 x 2.24 m with iron tie bands that carry the
  lintel saddle cheeks (x = +/-5.6 m, 0.10 m above pivot).

Every block is real beveled/chipped ashlar geometry; scanned rock chunks from
the Quixel boulder scan brace the plinth foot. Stone PBR = ambientCG Rock061
(2K, CC0); iron bands = ambientCG Metal041B.
Material slots: 0=M_PendulumStone, 1=M_PendulumIron
"""
from __future__ import annotations

import json
import math
import pathlib
import random
import sys

import bpy
from mathutils import Euler, Matrix, Vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

RAW_BOB = C.WORK_DIR / "intermediate_glb" / "SM_OpeningArt_Bob.raw.glb"
MAT_STONE, MAT_IRON = 0, 1
TILE = 1.55


def make_rock_template():
    """Welded, decimated scanned boulder chunk (radius ~1) for plinth rocks."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(RAW_BOB))
    new = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"][0]
    bpy.context.view_layer.objects.active = new
    new.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=5e-4)
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")
    new.select_set(False)
    me = new.data
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    c = Vector(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, (min(zs) + max(zs)) * 0.5))
    r = max((v.co - c).length for v in me.vertices)
    me.transform(Matrix.Translation(-c))
    me.transform(Matrix.Scale(1.0 / r, 4))
    me.update()
    C.decimate_object(new, 0.09)
    bpy.context.view_layer.objects.active = new
    new.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")
    new.select_set(False)
    new.hide_render = True
    new.hide_set(True)
    return new


def append_rock(gb: C.GeoBuilder, rock_obj, center, rot_deg, scale_xyz, tile=TILE, seed=0):
    rng = random.Random(seed)
    rot = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix()
    cen = Vector(center)
    scale = Vector(scale_xyz)
    off = (rng.uniform(0, 4), rng.uniform(0, 4))
    me = rock_obj.data
    verts = []
    for v in me.vertices:
        p = rot @ Vector((v.co.x * scale.x, v.co.y * scale.y, v.co.z * scale.z)) + cen
        verts.append((p.x, p.y, p.z))
    faces, fuvs = [], []
    for poly in me.polygons:
        idx = list(poly.vertices)
        pts = [Vector(verts[i]) for i in idx]
        faces.append(idx)
        fuvs.append(C.box_uv(pts, tile=tile, offset=off))
    gb.add(verts, faces, fuvs, mat_id=0)


def build_tower(name: str, seed: int, variant: str, rock_template):
    rng = random.Random(seed)
    gb = C.GeoBuilder()
    b_seed = seed * 13 + 7

    def uvr():
        return (rng.uniform(0.0, 5.0), rng.uniform(0.0, 5.0))

    def add_block(center, size, bevel=0.036, rot=(0, 0, 0), chips=(), chip_depth=0.08,
                  noise_amp=0.008, taper=0.0, shear=(0.0, 0.0), mat_id=MAT_STONE):
        nonlocal b_seed
        b_seed += 1
        C.beveled_box_geo(gb, center, size, bevel=bevel, segments=2, rot_deg=rot,
                          uv_tile=TILE, uv_offset=uvr(), mat_id=mat_id, seed=b_seed,
                          chip_corners=chips, chip_depth=chip_depth, shear=shear, taper=taper,
                          noise_amp=noise_amp, noise_freq=1.9)

    def add_iron_box(center, size, rot=(0, 0, 0)):
        nonlocal b_seed
        b_seed += 1
        C.beveled_box_geo(gb, center, size, bevel=0.010, segments=2, rot_deg=rot,
                          uv_tile=0.50, uv_offset=(rng.uniform(0, 2), rng.uniform(0, 2)),
                          mat_id=MAT_IRON, seed=b_seed, noise_amp=0.002, noise_freq=6.0)

    # ---------------- stepped plinth (z 0 .. 2.30) ----------------
    plinth = [
        (0.00, 0.90, 1.30, 0.085, 0.12),
        (0.90, 0.75, 1.18, 0.072, 0.10),
        (1.65, 0.65, 1.07, 0.060, 0.085),
    ]
    gap = 0.026
    for z0, h, hw, bev, chip in plinth:
        zc = z0 + h * 0.5
        cw = 0.68
        for sx in (-1, 1):
            for sy in (-1, 1):
                prot = rng.uniform(0.008, 0.030)
                chips = (rng.choice([0, 1, 2, 3, 4, 5, 6, 7]),) if rng.random() < 0.60 else ()
                add_block((sx * (hw - cw * 0.5 + prot), sy * (hw - cw * 0.5 + prot), zc + rng.uniform(-0.010, 0.010)),
                          (cw + rng.uniform(-0.02, 0.05), cw + rng.uniform(-0.02, 0.05), h - gap),
                          bevel=bev, rot=(rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8), rng.uniform(-1.0, 1.0)),
                          chips=chips, chip_depth=chip, noise_amp=0.014, mat_id=MAT_STONE)
        free = 2.0 * (hw - cw)
        for side in range(4):
            prot = rng.uniform(0.0, 0.024)
            chips = (rng.randrange(8),) if rng.random() < 0.45 else ()
            bw = free - gap
            if side == 0:
                cen, size = (hw - 0.17 + prot, 0.0, zc), (0.34 + prot, bw, h - gap)
            elif side == 1:
                cen, size = (-hw + 0.17 - prot, 0.0, zc), (0.34 + prot, bw, h - gap)
            elif side == 2:
                cen, size = (0.0, hw - 0.17 + prot, zc), (bw, 0.34 + prot, h - gap)
            else:
                cen, size = (0.0, -hw + 0.17 - prot, zc), (bw, 0.34 + prot, h - gap)
            add_block(cen, size, bevel=bev, rot=(rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7)),
                      chips=chips, chip_depth=chip, noise_amp=0.014, mat_id=MAT_STONE)

    # ---------------- battered shaft (z 2.30 .. 18.55) ----------------
    z_bot, z_top = 2.30, 18.55
    hw_bot = 1.00 if variant == "A" else 1.02
    hw_top = 0.780 if variant == "A" else 0.755
    n_courses = 15
    raw_h = [rng.uniform(0.82, 1.05) for _ in range(n_courses)] if variant == "A" else [rng.uniform(0.92, 1.08) for _ in range(n_courses)]
    k = (z_top - z_bot) / sum(raw_h)
    course_h = [h * k for h in raw_h]
    z = z_bot
    for ci, h in enumerate(course_h):
        t = (z + h * 0.5 - z_bot) / (z_top - z_bot)
        hw = hw_bot + (hw_top - hw_bot) * t
        zc = z + h * 0.5
        ch = h - gap
        # corner quoin stones, alternating size
        for sx in (-1, 1):
            for sy in (-1, 1):
                cw = 0.63 + (0.09 if ((ci + (sx > 0) + (sy > 0)) % 2 == 0) else -0.08) + rng.uniform(-0.02, 0.02)
                prot = rng.uniform(0.002, 0.032)
                cen = (sx * (hw - cw * 0.5 + prot), sy * (hw - cw * 0.5 + prot), zc + rng.uniform(-0.012, 0.012))
                chips = (rng.choice([0, 1, 2, 3, 4, 5, 6, 7]),) if rng.random() < 0.28 else ()
                add_block(cen, (cw, cw, ch), bevel=0.038,
                          rot=(rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9), rng.uniform(-1.2, 1.2)),
                          chips=chips, chip_depth=rng.uniform(0.065, 0.115),
                          noise_amp=0.010, taper=rng.uniform(-0.03, 0.03), mat_id=MAT_STONE)
        # side ashlar between quoins (mostly one long stone, occasionally two split)
        corner_take = 0.60
        free = 2.0 * (hw - corner_take)
        if free > 0.30:
            split = (rng.random() < 0.30 and free > 0.58)
            if split:
                f = rng.uniform(0.40, 0.60)
                widths = [free * f, free * (1.0 - f)]
            else:
                widths = [free]
            if ci % 2 == 1:
                widths = list(reversed(widths))
            acc = -hw + corner_take
            for w in widths:
                bw = w - gap
                pos = acc + w * 0.5
                prot = rng.uniform(-0.014, 0.030)
                chips = (rng.randrange(8),) if rng.random() < 0.20 else ()
                rot = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6))
                taper = rng.uniform(-0.022, 0.022)
                depth = 0.42
                for side in range(4):
                    dz = rng.uniform(-0.011, 0.011)
                    if side == 0:
                        cen, size = (hw - depth * 0.5 + prot, pos, zc + dz), (depth, bw, ch)
                    elif side == 1:
                        cen, size = (-hw + depth * 0.5 - prot, pos, zc + dz), (depth, bw, ch)
                    elif side == 2:
                        cen, size = (pos, hw - depth * 0.5 + prot, zc + dz), (bw, depth, ch)
                    else:
                        cen, size = (pos, -hw + depth * 0.5 - prot, zc + dz), (bw, depth, ch)
                    add_block(cen, size, bevel=0.036, rot=rot, chips=chips,
                              chip_depth=rng.uniform(0.055, 0.105), noise_amp=0.010,
                              taper=taper, shear=(rng.uniform(-0.022, 0.022), rng.uniform(-0.022, 0.022)),
                              mat_id=MAT_STONE)
                acc += w
        z += h

    # ---------------- corbelled load-bearing capital (z 18.55 .. 20.90) ----------------
    caps = [
        (18.55, 0.62, 0.860, 0.045, 0.075, 0.022),   # impost step 1
        (19.17, 0.62, 0.955, 0.050, 0.080, 0.026),   # corbel step 2 (overhang)
        (19.79, 0.56, 1.050, 0.052, 0.070, 0.024),   # corbel step 3
        (20.35, 0.55, 1.125, 0.055, 0.060, 0.016),   # cap slab (two big capstones)
    ]
    for ci, (z0, h, hw, bev, chip, prot) in enumerate(caps):
        zc = z0 + h * 0.5
        ch = h - 0.022
        if ci == 3:
            # two massive capstones forming the seat for the lintel / saddle cheeks
            for sx in (-1, 1):
                chips = (2 if sx < 0 else 4, 3 if sx < 0 else 5)
                add_block((sx * hw * 0.5, 0.0, zc), (hw - 0.018, 2.0 * hw, ch), bevel=bev,
                          rot=(0.0, 0.0, rng.uniform(-0.25, 0.25)), chips=chips,
                          chip_depth=chip, noise_amp=0.010, mat_id=MAT_STONE)
        else:
            cw = 0.66
            for sx in (-1, 1):
                for sy in (-1, 1):
                    chips = (rng.randrange(8),) if rng.random() < 0.42 else ()
                    add_block((sx * (hw - cw * 0.5 + prot), sy * (hw - cw * 0.5 + prot), zc),
                              (cw, cw, ch), bevel=bev,
                              rot=(rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(-0.8, 0.8)),
                              chips=chips, chip_depth=chip, noise_amp=0.009, mat_id=MAT_STONE)
            free = 2.0 * (hw - cw)
            for side in range(4):
                for sign in (-1, 1):
                    pos = sign * (cw + free * 0.25)
                    bw = free * 0.5 - gap
                    if side == 0:
                        cen, size = (hw - 0.18 + prot, pos, zc), (0.36 + prot, bw, ch)
                    elif side == 1:
                        cen, size = (-hw + 0.18 - prot, pos, zc), (0.36 + prot, bw, ch)
                    elif side == 2:
                        cen, size = (pos, hw - 0.18 + prot, zc), (bw, 0.36 + prot, ch)
                    else:
                        cen, size = (pos, -hw + 0.18 - prot, zc), (bw, 0.36 + prot, ch)
                    add_block(cen, size, bevel=bev, rot=(0, 0, rng.uniform(-0.4, 0.4)),
                              chips=(rng.randrange(8),) if rng.random() < 0.25 else (),
                              chip_depth=chip, noise_amp=0.009, mat_id=MAT_STONE)

    # ---------------- forged iron tie bands around the capital ----------------
    # (visually straps the corbels to carry the lintel load)
    for z0, h, hw, bev, chip, prot in caps[:3]:
        zb = z0 + h - 0.16
        hb = hw + 0.030
        th = 0.040
        bh = 0.115
        # four flat bars around the square capital + rivets
        add_iron_box((0.0, hb - th * 0.5, zb), (2.0 * hb, th, bh))
        add_iron_box((0.0, -hb + th * 0.5, zb), (2.0 * hb, th, bh))
        add_iron_box((hb - th * 0.5, 0.0, zb), (th, 2.0 * hb, bh))
        add_iron_box((-hb + th * 0.5, 0.0, zb), (th, 2.0 * hb, bh))
        for s in (-0.62, -0.2, 0.2, 0.62):
            C.cylinder_geo(gb, (s, hb + 0.008, zb), 0.028, 0.026, axis="Y", segments=10,
                           mat_id=MAT_IRON, uv_tile=0.32, uv_offset=(s + 1.0, zb * 0.3))
            C.cylinder_geo(gb, (s, -hb - 0.008, zb), 0.028, 0.026, axis="Y", segments=10,
                           mat_id=MAT_IRON, uv_tile=0.32, uv_offset=(s + 1.3, zb * 0.3 + 0.2))
            C.cylinder_geo(gb, (hb + 0.008, s, zb), 0.028, 0.026, axis="X", segments=10,
                           mat_id=MAT_IRON, uv_tile=0.32, uv_offset=(s + 1.5, zb * 0.3 + 0.4))
            C.cylinder_geo(gb, (-hb - 0.008, s, zb), 0.028, 0.026, axis="X", segments=10,
                           mat_id=MAT_IRON, uv_tile=0.32, uv_offset=(s + 1.7, zb * 0.3 + 0.6))

    # ---------------- scanned rock chunks bracing the plinth foot ----------------
    rock_specs = [
        ((-1.18, 1.10, 0.36), (12, -8, 35), (0.78, 0.70, 0.60)),
        ((1.12, -1.16, 0.30), (-14, 10, 160), (0.70, 0.80, 0.58)),
        ((1.20, 1.06, 0.24), (8, 16, -70), (0.58, 0.64, 0.48)),
        ((-1.05, -1.16, 0.32), (-10, -12, 250), (0.62, 0.58, 0.52)),
    ]
    for ri, (cen, rot, sc) in enumerate(rock_specs):
        if variant == "B":
            cen = (-cen[0], cen[1] * 0.97, cen[2])
        append_rock(gb, rock_template, cen, rot, sc, tile=TILE, seed=seed + 100 + ri)

    obj = gb.build(name, [MATS["Stone"], MATS["Iron"]], smooth=True, sharp_angle_deg=55.0, recalc=True)
    C.apply_weighted_normals(obj, weight=55, keep_sharp=True)
    return obj


def main() -> int:
    C.reset_scene()
    C.ensure_dirs()
    global MATS
    MATS = C.build_materials()
    rock_template = make_rock_template()
    reports = []
    for name, seed, variant in (("SM_Pendulum_TowerA", 20261222, "A"), ("SM_Pendulum_TowerB", 73190411, "B")):
        obj = build_tower(name, seed, variant, rock_template)
        C.export_fbx([obj], C.FBX_DIR / f"{name}.fbx")
        st = C.mesh_stats(obj)
        st.update({
            "variant": variant,
            "nominal_frame": "base z=0 (buried 0.8m), top z=20.9 = lintel underside; plinth 2.60m, shaft 2.00 -> 1.56m, capital 2.25m; runtime uniform scale S=H/20",
            "material_slot_order": ["M_PendulumStone", "M_PendulumIron"],
            "dependencies": ["T_Pendulum_Stone_D/N/R (ambientCG Rock061 CC0)", "T_Pendulum_Iron_D/N/R/M (ambientCG Metal041B CC0)", "plinth rocks decimated from Beach_Boulder_ukopeijs"],
        })
        reports.append(st)
        C.save_blend(C.BLEND_DIR / f"02_{name}.blend")
        print("TOWER", name, st["tris"], st["verts"], st["size"], st["materials"], st["material_slots_used"])
        bpy.data.objects.remove(obj, do_unlink=True)
    (C.EVIDENCE_DIR / "asset_towers_report.json").write_text(json.dumps({"towers": reports}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
