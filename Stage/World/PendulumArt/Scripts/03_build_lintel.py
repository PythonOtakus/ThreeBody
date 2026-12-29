#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""03: Build the stone lintel / rope saddle assembly (SM_Pendulum_Lintel).

Nominal local frame = swing pivot at origin (H=20, S=1):
  * 3-block weathered stone lintel x in [-7.2, 7.2], z in [0.10, 1.55], y in [-0.90, 0.90]
    resting on both tower tops (z=+0.10); two carved saddle collars at x=+/-0.66
  * 9-turn fixed rope coil seated between the collars around the lintel
  * 2 binding loops around the coil
  * forged iron twin cheek hangers + axle pin at z=0 (the pendulum's physical pivot)
  * hardwood bearing wedges and iron reinforcement straps with rivets
Material slots: 0=M_PendulumStone, 1=M_PendulumRope, 2=M_PendulumIron, 3=M_PendulumWood
"""
from __future__ import annotations

import json
import math
import pathlib
import random
import sys

import bpy
from mathutils import Vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

MAT_STONE, MAT_ROPE, MAT_IRON, MAT_WOOD = 0, 1, 2, 3

# beam envelope
X_HALF = C.LINTEL_HALF_LEN      # 7.2
Y_HALF = C.LINTEL_HALF_DEPTH    # 0.90
Z0 = C.LINTEL_BOTTOM            # 0.10
Z1 = C.LINTEL_TOP               # 1.55
ZC = (Z0 + Z1) * 0.5            # 0.825
ZH = (Z1 - Z0) * 0.5            # 0.725
COLLAR_X = 0.655
COLLAR_W = 0.24
COIL_R = 0.052
COIL_N = 9
COIL_SPAN = 0.88                # turn centres from -0.44 .. +0.44


def rounded_rect_loop_3d(x: float, cy: float, cz: float, hy: float, hz: float, r: float, n: int = 72,
                         wobble: float = 0.0, phase: float = 0.0, radial_add: float = 0.0):
    outline = C.rounded_rect_outline(cy, cz, hy + radial_add, hz + radial_add, r + radial_add, arc_steps=10)
    dense = [(x, oy, oz) for (oy, oz) in outline]
    pts = C.resample_closed_polyline(dense, n)
    out = []
    for i, p in enumerate(pts):
        a = 2.0 * math.pi * i / n
        w = wobble * math.sin(2.0 * a + phase) + 0.5 * wobble * math.sin(5.0 * a + phase * 1.7)
        out.append(Vector((p.x + 0.0, p.y + w, p.z + w * 0.7)))
    return out


def build_lintel(mats):
    gb = C.GeoBuilder()
    rng = random.Random(0x51A7E)

    def add_stone(center, size, bevel=0.045, segments=3, chips=(), chip_depth=0.09, rot=(0, 0, 0),
                  noise_amp=0.010, taper=0.0, shear=(0.0, 0.0)):
        nonlocal_seed[0] += 1
        C.beveled_box_geo(gb, center, size, bevel=bevel, segments=segments, rot_deg=rot,
                          uv_tile=1.9, uv_offset=(rng.uniform(0, 3), rng.uniform(0, 3)),
                          mat_id=MAT_STONE, seed=nonlocal_seed[0], chip_corners=chips,
                          chip_depth=chip_depth, noise_amp=noise_amp, noise_freq=0.9,
                          taper=taper, shear=shear)

    nonlocal_seed = [9000]
    beam_h = Z1 - Z0
    joint_half = 0.78
    # left / right beam blocks
    left_w = (X_HALF - joint_half)
    add_stone((-joint_half - left_w * 0.5, 0.0, ZC), (left_w, Y_HALF * 2.0, beam_h),
              bevel=0.055, segments=3, chips=(0, 1, 2, 3), chip_depth=0.11,
              rot=(0.0, 0.0, 0.25), noise_amp=0.012, shear=(0.0, 0.004))
    add_stone((joint_half + left_w * 0.5, 0.0, ZC), (left_w, Y_HALF * 2.0, beam_h),
              bevel=0.055, segments=3, chips=(4, 5, 6, 7), chip_depth=0.10,
              rot=(0.0, 0.0, -0.22), noise_amp=0.012, shear=(0.0, -0.004))
    # centre saddle block
    add_stone((0.0, 0.0, ZC), (joint_half * 2.0, Y_HALF * 2.0 - 0.012, beam_h - 0.008),
              bevel=0.050, segments=3, chips=(2, 5), chip_depth=0.055,
              rot=(0.0, 0.0, 0.0), noise_amp=0.008)
    # saddle collars (retaining flanges around coil seat)
    col_z0 = 0.092
    col_z1 = Z1 + 0.118
    for sx in (-1, 1):
        add_stone((sx * COLLAR_X, 0.0, (col_z0 + col_z1) * 0.5), (COLLAR_W, 1.90, col_z1 - col_z0),
                  bevel=0.042, segments=3, chips=((0 if sx < 0 else 4), (1 if sx < 0 else 5)),
                  chip_depth=0.065, rot=(0.0, 0.0, rng.uniform(-0.4, 0.4)), noise_amp=0.009,
                  taper=0.012, shear=(0.0, rng.uniform(-0.004, 0.004)))
    # load-bearing saddle cheeks clasping the lintel at both tower capitals (x=+/-5.6)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_stone((sx * C.TOWER_X, sy * (Y_HALF + 0.095), 0.385), (1.36, 0.19, 0.57),
                      bevel=0.036, segments=3, chips=((0, 3) if sy < 0 else (1, 2)),
                      chip_depth=0.055, rot=(0.0, 0.0, rng.uniform(-0.25, 0.25)),
                      noise_amp=0.008, taper=0.010)
            # forged through-pin heads + washer plates clamping cheek to beam
            for dx in (-0.40, 0.40):
                py = sy * (Y_HALF + 0.190)
                C.cylinder_geo(gb, (sx * C.TOWER_X + dx, py + sy * 0.012, 0.385), 0.058, 0.024,
                               axis="Y", segments=16, mat_id=MAT_IRON, uv_tile=0.30,
                               uv_offset=(dx + sx, 0.2 + sy * 0.1))
                C.cylinder_geo(gb, (sx * C.TOWER_X + dx, py + sy * 0.038, 0.385), 0.038, 0.034,
                               axis="Y", segments=12, mat_id=MAT_IRON, uv_tile=0.26,
                               uv_offset=(dx + sx, 0.5 + sy * 0.1))

    # ---------------- fixed rope coil (9 turns seated between collars) ----------------
    hy_path = Y_HALF + COIL_R + 0.0045
    hz_path = ZH + COIL_R + 0.0045
    for i in range(COIL_N):
        t = i / (COIL_N - 1)
        x = -COIL_SPAN * 0.5 + COIL_SPAN * t + rng.uniform(-0.004, 0.004)
        # each turn slightly nests outside the previous layer near the middle
        add_rad = 0.0 if i in (0, COIL_N - 1) else rng.uniform(-0.002, 0.004)
        pts = rounded_rect_loop_3d(x, 0.0, ZC, hy_path, hz_path, 0.140, n=72,
                                   wobble=rng.uniform(0.0015, 0.0045), phase=rng.uniform(0, 6.28),
                                   radial_add=add_rad)
        sub = C.rope_sweep(pts, COIL_R, sides=8, closed=True, caps=False,
                           twist_pitch=0.31, lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=2.0,
                           twist_phase=rng.uniform(0, 6.28), plane_normal=(1.0, 0.0, 0.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    # binding loops around the coil bundle
    for xb in (-0.315, 0.315):
        pts = rounded_rect_loop_3d(xb, 0.0, ZC, hy_path + COIL_R + 0.040, hz_path + COIL_R + 0.040,
                                   0.180, n=72, wobble=0.0025, phase=xb * 9.0)
        sub = C.rope_sweep(pts, 0.036, sides=8, closed=True, caps=False, twist_pitch=0.27,
                           lobe_amp=0.08, uv_u_repeat=1.0, uv_v_per_m=2.2, plane_normal=(1.0, 0.0, 0.0),
                           mat_id=MAT_ROPE)
        gb.add_mesh(sub)

    # ---------------- iron hanger cheeks + axle pin (physical pivot at origin) ----------------
    for sy in (-1, 1):
        cy = sy * 0.470
        # cheek body
        C.beveled_box_geo(gb, (0.0, cy, -0.020), (0.44, 0.060, 0.260), bevel=0.014, segments=2,
                          uv_tile=0.55, uv_offset=(0.1 + sy * 0.2, 0.3), mat_id=MAT_IRON, seed=4400 + sy,
                          noise_amp=0.0018, noise_freq=8.0)
        # rounded bottom boss around axle
        C.cylinder_geo(gb, (0.0, cy, 0.0), 0.165, 0.060, axis="Y", segments=28, mat_id=MAT_IRON,
                       uv_tile=0.55, uv_offset=(0.2, 0.1 + sy * 0.15))
        # top mounting plate tucked against lintel underside
        C.beveled_box_geo(gb, (0.0, cy, 0.086), (0.58, 0.060, 0.040), bevel=0.010, segments=2,
                          uv_tile=0.55, uv_offset=(0.4 + sy * 0.1, 0.2), mat_id=MAT_IRON, seed=4500 + sy,
                          noise_amp=0.0015)
        # rivets / bolt heads on outer cheek face
        for rx, rz in ((-0.165, 0.035), (0.165, 0.035), (-0.165, -0.070), (0.165, -0.070),
                       (-0.225, 0.086), (0.225, 0.086)):
            C.cylinder_geo(gb, (rx, cy + sy * 0.034, rz), 0.026, 0.024, axis="Y", segments=12,
                           mat_id=MAT_IRON, uv_tile=0.35, uv_offset=(rx * 3, rz * 3))
    # axle pin along Y between the cheeks
    C.cylinder_geo(gb, (0.0, 0.0, 0.0), 0.105, 1.16, axis="Y", segments=32, mat_id=MAT_IRON,
                   uv_tile=0.70, uv_offset=(0.15, 0.25))
    for sy in (-1, 1):
        # forged axle heads
        C.cylinder_geo(gb, (0.0, sy * 0.540, 0.0), 0.158, 0.070, axis="Y", segments=28,
                       mat_id=MAT_IRON, uv_tile=0.60, uv_offset=(0.3 + sy * 0.1, 0.4))
        C.cylinder_geo(gb, (0.0, sy * 0.578, 0.0), 0.075, 0.020, axis="Y", segments=20,
                       mat_id=MAT_IRON, uv_tile=0.40, uv_offset=(0.5, 0.1 + sy * 0.2))
        # reinforcement strap plates on both saddle collars
        for sx in (-1, 1):
            px = sx * COLLAR_X
            C.beveled_box_geo(gb, (px, sy * 0.968, 0.820), (0.250, 0.034, 1.420), bevel=0.010, segments=2,
                              uv_tile=0.62, uv_offset=(px + sy, 0.15), mat_id=MAT_IRON,
                              seed=4700 + sx * 3 + sy, noise_amp=0.0018, noise_freq=7.0)
            for rz in (0.165, 0.49, 0.82, 1.15, 1.475):
                C.cylinder_geo(gb, (px, sy * 0.988, rz), 0.028, 0.022, axis="Y", segments=12,
                               mat_id=MAT_IRON, uv_tile=0.35, uv_offset=(px * 2.0, rz * 2.0))

    # ---------------- hardwood bearing wedges beside the eye span ----------------
    for sx in (-1, 1):
        C.beveled_box_geo(gb, (sx * 0.395, 0.0, 0.050), (0.120, 0.860, 0.100), bevel=0.016, segments=2,
                          rot_deg=(0.0, sx * 2.5, 0.0), uv_tile=0.55, uv_offset=(0.2 + sx * 0.3, 0.4),
                          mat_id=MAT_WOOD, seed=4800 + sx, chip_corners=(3, 4), chip_depth=0.018,
                          noise_amp=0.002, noise_freq=9.0)

    mats_list = [mats["Stone"], mats["Rope"], mats["Iron"], mats["Wood"]]
    obj = gb.build("SM_Pendulum_Lintel", mats_list, smooth=True, sharp_angle_deg=58.0, recalc=True)
    # only stone blocks want weighted normals; rope tubes should stay plain smooth
    # (weighted normals are applied per material index by splitting: here apply to whole
    # mesh only if it does not disturb rope; keep rope smooth by applying weighted normals
    # before? Simpler: keep plain smooth with sharp edges for this multi-material mesh.)
    return obj, gb


def main() -> int:
    C.reset_scene()
    C.ensure_dirs()
    mats = C.build_materials()
    obj, gb = build_lintel(mats)
    st = C.mesh_stats(obj)
    st.update({
        "nominal_frame": "origin = pendulum pivot (lintel geometric centre); +X along lintel; +Y depth; +Z up",
        "beam_bounds": {"x": [-X_HALF, X_HALF], "y": [-Y_HALF, Y_HALF], "z": [Z0, Z1]},
        "coil": {"turns": COIL_N, "rope_radius_m": COIL_R, "x_span_m": COIL_SPAN, "seat_clearance_m": 0.0045},
        "pivot_axle": {"axis": "Y", "radius_m": 0.105, "cheek_inner_y_m": 0.44, "eye_clearance_x_m": 0.212},
        "material_slot_order": ["M_PendulumStone", "M_PendulumRope", "M_PendulumIron", "M_PendulumWood"],
        "dependencies": ["T_Pendulum_Stone_D/N/R (Rock061)", "T_Pendulum_Rope_D/N/R (Rope003)", "T_Pendulum_Iron_D/N/R/M (Metal041B)", "T_Pendulum_Wood_D/N/R (Wood051)"],
        "bearing_cheeks": {"tower_x": [C.TOWER_X, -C.TOWER_X], "z_range": [0.10, 0.67], "depth_y": [0.90, 1.185], "note": "cheeks rest on the 2.25m tower cap top (z=+0.10) and clasp the beam from front/back, pinned by forged iron through-bolts"},
    })
    C.export_fbx([obj], C.FBX_DIR / "SM_Pendulum_Lintel.fbx")
    C.save_blend(C.BLEND_DIR / "03_Lintel.blend")
    (C.EVIDENCE_DIR / "asset_lintel_report.json").write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("LINTEL", json.dumps({k: st[k] for k in ("tris", "verts", "size", "materials", "material_slots_used")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
