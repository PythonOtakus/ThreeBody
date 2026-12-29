#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""04: Build the taut fiber-rope swing harness + under-stone cradle sling
(SM_Pendulum_SwingRig) around the sculpted real-scan boulder.

Nominal frame = swing pivot at origin (S=1, H=20, bob centre z=-18.44, R=1.54):
  * top eye: 5 rope turns around the fixed lintel axle (Y axis)
  * whipping / serving lashing binding the gathered 8-rope hank
  * 8 tensioned 3-strand fiber ropes fanning from the eye to 8 lashing knots
    on two girth bands hugging the boulder
  * 4 under-stone cradle slings (U-shaped loops in vertical planes) that run
    from each pair of opposite lashing knots down around the stone underside,
    cradling the boulder from below + bottom lashing wraps binding the crossing
  * 2 girth wrap bands + 8 wrapped lashing knots + bridles
  * 2 chafe / friction wear rings conforming to the stone (M_PendulumStoneWear)
Boulder surface is sampled from Work/bob_verts.npy + bob_tris.npy (exact final
SM_Pendulum_Bob geometry, max radius 1.0 m) via BVH raycasts + nearest-surface
relaxation, so every rope follows the true sculpted silhouette with clearance.
Material slots: 0=M_PendulumRope, 1=M_PendulumStoneWear
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

R = C.BOB_R
CEN = Vector((0.0, 0.0, C.BOB_Z))
ROPE_R = 0.052
MAT_ROPE, MAT_WEAR = 0, 1
AXLE_R = 0.105
EYE_R = AXLE_R + ROPE_R + 0.006  # 0.163


def load_boulder_bvh():
    verts_np = np.load(C.WORK_DIR / "bob_verts.npy").astype(np.float64)
    tris_np = np.load(C.WORK_DIR / "bob_tris.npy").astype(np.int32)
    verts = [Vector(v) for v in verts_np]
    polys = [tuple(int(i) for i in t) for t in tris_np]
    bvh = BVHTree.FromPolygons(verts, polys)
    return bvh, verts_np, tris_np


def nearest_dist(bvh, p_world: Vector) -> float:
    local = (p_world - CEN) / R
    loc, nrm, idx, dist = bvh.find_nearest(local)
    if loc is None:
        return 1e9
    return (local - loc).length * R


def push_out_to_clearance(points, bvh, target_dist, max_iter=5):
    out = [p.copy() for p in points]
    for _ in range(max_iter):
        changed = False
        for i, p in enumerate(out):
            local = (p - CEN) / R
            loc, nrm, idx, dist = bvh.find_nearest(local)
            if loc is None:
                continue
            d_world = (local - loc).length * R
            if d_world < target_dist:
                push_dir = (local - loc)
                if push_dir.length < 1e-6:
                    push_dir = local
                push_dir.normalize()
                out[i] = p + push_dir * (target_dist - d_world + 0.0005)
                changed = True
        if not changed:
            break
    return out


def fill_missing_radii(vals):
    n = len(vals)
    valid = [i for i, v in enumerate(vals) if v is not None]
    if not valid:
        return [0.75] * n
    out = list(vals)
    for i in range(n):
        if out[i] is None:
            dmin, best = n, valid[0]
            for j in valid:
                d = min((j - i) % n, (i - j) % n)
                if d < dmin:
                    dmin, best = d, j
            out[i] = vals[best]
    return out


def plane_basis(n: Vector):
    n = n.normalized()
    a = Vector((1, 0, 0)) - n * n.x
    if a.length < 0.2:
        a = Vector((0, 1, 0)) - n * n.y
    a.normalize()
    b = n.cross(a).normalized()
    return n, a, b


def make_girth_band(bvh, n_dir: Vector, h_norm: float, n_samples: int = 96, rope_r: float = ROPE_R,
                    clearance: float = 0.0050, window: int = 4):
    n, a, b = plane_basis(n_dir)
    Pc = CEN + n * (h_norm * R)
    raw = []
    dirs = []
    for k in range(n_samples):
        th = 2.0 * math.pi * k / n_samples
        d = a * math.cos(th) + b * math.sin(th)
        dirs.append(d)
        loc, nrm, idx, dist = bvh.ray_cast((Pc - CEN) / R, d)
        raw.append(None if loc is None else dist * R)
    raw = fill_missing_radii(raw)
    env = [max(raw[(k + j) % n_samples] for j in range(-window, window + 1)) for k in range(n_samples)]
    pts = [Pc + dirs[k] * (env[k] + rope_r + clearance) for k in range(n_samples)]
    pts = push_out_to_clearance(pts, bvh, rope_r + clearance * 0.85)
    return pts, Pc, n, a, b


def wear_band_geo(gb: C.GeoBuilder, bvh, n_dir: Vector, h_norm: float, half_width_m: float = 0.078,
                  n_samples: int = 96, thickness: float = 0.0040, clearance: float = 0.0026):
    n, a, b = plane_basis(n_dir)
    width_norm = half_width_m / R
    hs = [h_norm - width_norm, h_norm, h_norm + width_norm]
    rows_out, rows_in = [], []
    for h in hs:
        Pc = CEN + n * (h * R)
        raw = []
        dirs = []
        for k in range(n_samples):
            th = 2.0 * math.pi * k / n_samples
            d = a * math.cos(th) + b * math.sin(th)
            dirs.append(d)
            loc, nrm, idx, dist = bvh.ray_cast((Pc - CEN) / R, d)
            raw.append(None if loc is None else dist * R)
        raw = fill_missing_radii(raw)
        env = [max(raw[(k + j) % n_samples] for j in range(-3, 4)) for k in range(n_samples)]
        outer = [Pc + dirs[k] * (env[k] + thickness + clearance) for k in range(n_samples)]
        outer = push_out_to_clearance(outer, bvh, thickness + clearance + 0.0008)
        inner = [Pc + dirs[k] * (env[k] + 0.0008) for k in range(n_samples)]
        inner = push_out_to_clearance(inner, bvh, 0.0012)
        rows_out.append(outer)
        rows_in.append(inner)
    R_rows, C_cols = len(hs), n_samples
    verts = []
    for layer in (rows_out, rows_in):
        for r in range(R_rows):
            for c in range(C_cols):
                p = layer[r][c]
                verts.append((p.x, p.y, p.z))

    def vid(layer, r, c):
        return (layer * R_rows + r) * C_cols + (c % C_cols)

    faces, fuvs = [], []

    def addf(idx, uvlist):
        faces.append(tuple(idx))
        fuvs.append(uvlist)

    for r in range(R_rows - 1):
        for c in range(C_cols):
            c2 = (c + 1) % C_cols
            idx = [vid(0, r, c), vid(0, r, c2), vid(0, r + 1, c2), vid(0, r + 1, c)]
            uv = [(c / C_cols * 7.0, r * 0.9), ((c + 1) / C_cols * 7.0, r * 0.9),
                  ((c + 1) / C_cols * 7.0, (r + 1) * 0.9), (c / C_cols * 7.0, (r + 1) * 0.9)]
            addf(idx, uv)
            idx = [vid(1, r, c), vid(1, r + 1, c), vid(1, r + 1, c2), vid(1, r, c2)]
            uv = [(c / C_cols * 7.0, r * 0.9), (c / C_cols * 7.0, (r + 1) * 0.9),
                  ((c + 1) / C_cols * 7.0, (r + 1) * 0.9), ((c + 1) / C_cols * 7.0, r * 0.9)]
            addf(idx, uv)
    for c in range(C_cols):
        c2 = (c + 1) % C_cols
        addf([vid(0, 0, c), vid(1, 0, c), vid(1, 0, c2), vid(0, 0, c2)], [(0, 0), (0, 0.1), (0.05, 0.1), (0.05, 0)])
        addf([vid(0, R_rows - 2, c), vid(0, R_rows - 2, c2), vid(1, R_rows - 2, c2), vid(1, R_rows - 2, c)],
             [(0, 0), (0.05, 0), (0.05, 0.1), (0, 0.1)])
    for r in range(R_rows - 1):
        addf([vid(0, r, 0), vid(0, r + 1, 0), vid(1, r + 1, 0), vid(1, r, 0)], [(0, 0), (0, 0.1), (0.05, 0.1), (0.05, 0)])
    gb.add(verts, faces, fuvs, mat_id=MAT_WEAR)


def make_cradle_sling(bvh, P_start: Vector, P_end: Vector, n_samples: int = 96,
                      rope_r: float = ROPE_R, clearance: float = 0.0050, window: int = 4):
    """U-shaped sling in the vertical plane through CEN, P_start, P_end that
    runs from P_start down around the boulder underside to P_end (hugging the
    scanned surface with clearance)."""
    hs = Vector((P_start.x - CEN.x, P_start.y - CEN.y, 0.0))
    hdir = hs.normalized()
    e1 = hdir
    e2 = Vector((0.0, 0.0, 1.0))
    # angles in vertical plane: 0=+horizontal, 90=up, 180=-horizontal, 270=down
    rel_s = P_start - CEN
    rel_e = P_end - CEN
    a_s = math.atan2(rel_s.z, rel_s.dot(e1))
    a_e = math.atan2(rel_e.z, rel_e.x * e1.x + rel_e.y * e1.y)
    # go the long way (through the bottom): decreasing angle from a_s to a_e - 2pi
    target = a_e - 2.0 * math.pi
    if target > a_s:
        target -= 2.0 * math.pi
    angles = [a_s + (target - a_s) * (i / (n_samples - 1)) for i in range(n_samples)]
    dirs = [e1 * math.cos(a) + e2 * math.sin(a) for a in angles]
    raw = []
    for d in dirs:
        loc, nrm, idx, dist = bvh.ray_cast(Vector((0, 0, 0)), d)
        raw.append(None if loc is None else dist * R)
    raw = fill_missing_radii(raw)
    # window max over an open arc: pad by mirrored ends
    n = len(raw)
    env = []
    for k in range(n):
        vals = []
        for j in range(-window, window + 1):
            kk = min(max(k + j, 0), n - 1)
            vals.append(raw[kk])
        env.append(max(vals))
    pts = [CEN + dirs[k] * (env[k] + rope_r + clearance) for k in range(n)]
    pts = push_out_to_clearance(pts, bvh, rope_r + clearance * 0.85)
    return pts, angles


def circle_loop(center: Vector, axis: Vector, radius: float, n: int = 48, wobble: float = 0.0, phase: float = 0.0):
    axis = axis.normalized()
    ref = Vector((1, 0, 0)) if abs(axis.x) < 0.9 else Vector((0, 1, 0))
    e1 = (ref - axis * ref.dot(axis)).normalized()
    e2 = axis.cross(e1).normalized()
    pts = []
    for k in range(n):
        th = 2.0 * math.pi * k / n
        r = radius + wobble * math.sin(3 * th + phase)
        pts.append(center + (e1 * math.cos(th) + e2 * math.sin(th)) * r)
    return pts


def bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return p0 * (u ** 3) + p1 * (3 * u * u * t) + p2 * (3 * u * t * t) + p3 * (t ** 3)


def main() -> int:
    C.reset_scene()
    C.ensure_dirs()
    mats = C.build_materials()
    bvh, bverts, btris = load_boulder_bvh()

    gb = C.GeoBuilder()
    report = {"nominal": {"H": C.NOMINAL_H, "bob_center_z": C.BOB_Z, "bob_radius": R, "rope_radius": ROPE_R}}

    # ---------------- 1. top eye: 5 turns around the fixed lintel axle (Y axis) ----------------
    eye_ys = [-0.292, -0.146, 0.0, 0.146, 0.292]
    for ti, yy in enumerate(eye_ys):
        pts = []
        n = 48
        for k in range(n):
            th = 2.0 * math.pi * k / n
            rr = EYE_R + 0.0015 * math.sin(2 * th + ti * 1.1)
            x = rr * math.sin(th) + 0.0012 * math.sin(3 * th + ti)
            z = -rr * math.cos(th) + 0.0010 * math.cos(2 * th + ti * 0.7)
            pts.append(Vector((x, yy + 0.0025 * math.sin(th + ti), z)))
        sub = C.rope_sweep(pts, ROPE_R, sides=8, closed=True, caps=False, twist_pitch=0.33,
                           lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=2.0,
                           twist_phase=ti * 1.13, plane_normal=(0.0, 1.0, 0.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    report["eye"] = {"turns": len(eye_ys), "center_radius_m": EYE_R, "y_positions_m": eye_ys, "axle_radius_m": AXLE_R,
                     "radial_clearance_m": round(EYE_R - AXLE_R - ROPE_R, 4)}

    # ---------------- 2. girth bands hugging the boulder ----------------
    n1 = Vector((0.085, 0.060, 0.994)).normalized()
    n2 = Vector((-0.055, 0.075, 0.995)).normalized()
    H1, H2 = 0.40, 0.16
    band1, _, nn1, _, _ = make_girth_band(bvh, n1, H1)
    band2, _, nn2, _, _ = make_girth_band(bvh, n2, H2)
    bands = [(band1, nn1, H1), (band2, nn2, H2)]
    band_clear = []
    for bi, (pts, nn, hn) in enumerate(bands):
        sub = C.rope_sweep(pts, ROPE_R, sides=8, closed=True, caps=False, twist_pitch=0.34,
                           lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=2.0,
                           twist_phase=bi * 1.7, plane_normal=nn, mat_id=MAT_ROPE)
        gb.add_mesh(sub)
        wear_band_geo(gb, bvh, nn, hn)
        mins = min(nearest_dist(bvh, p) for p in pts)
        band_clear.append(round(mins - ROPE_R, 4))
    report["girth_bands"] = {"count": 2, "h_norm": [H1, H2], "normals": [list(n1), list(n2)],
                             "min_surface_clearance_m": band_clear}

    # ---------------- 3. eight vertical tension ropes + lashing knots ----------------
    attach_defs = [(0, [18, 108, 198, 288]), (1, [63, 153, 243, 333])]
    attach = []  # (band_idx, sample_idx, P_world, u_out)
    for bi, angles in attach_defs:
        pts = bands[bi][0]
        n = len(pts)
        for ang in angles:
            idx = int(round(ang / 360.0 * n)) % n
            P = pts[idx]
            attach.append((bi, idx, P, (P - CEN).normalized()))

    order = sorted(range(len(attach)), key=lambda i: attach[i][2].y)
    starts = []
    for rank, ai in enumerate(order):
        t = (rank - 3.5) / 7.0
        sx = (0.060 if rank % 2 == 0 else -0.060) + 0.018 * math.sin(rank * 1.3)
        sy = t * 0.46
        starts.append((ai, Vector((sx, sy, -0.235))))

    knots = []
    vert_clear = []
    vert_stats = []
    for ai, S0 in starts:
        bi, idx, P_end, u_out = attach[ai]
        dvec = P_end - S0
        P1 = S0 + dvec * 0.055
        P2 = P_end - dvec * 0.055
        nseg = 176
        pts = [bezier(S0, P1, P2, P_end, k / nseg) for k in range(nseg + 1)]
        mind = min(nearest_dist(bvh, p) for p in pts)
        if mind < ROPE_R + 0.0015:
            pts = push_out_to_clearance(pts, bvh, ROPE_R + 0.0025)
            mind = min(nearest_dist(bvh, p) for p in pts)
        for p in (pts[0], pts[-1]):
            pass
        vert_clear.append(round(mind - ROPE_R, 4))
        sub = C.rope_sweep(pts, ROPE_R, sides=8, closed=False, caps=True, twist_pitch=0.42,
                           lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=1.55,
                           twist_phase=ai * 0.83, mat_id=MAT_ROPE)
        gb.add_mesh(sub)
        vert_stats.append({"attach": ai, "band": bi, "band_sample": idx, "start": [round(v, 4) for v in S0],
                           "end": [round(v, 4) for v in P_end], "length_m": round((P_end - S0).length, 3),
                           "min_clearance_m": round(mind - ROPE_R, 4)})
        knots.append((P_end, u_out, (P_end - S0).normalized(), ai))

    # ---------------- 4. under-stone cradle slings (4 U loops supporting from below) ----------------
    sling_pairs = [(0, 2), (1, 3), (4, 6), (5, 7)]  # opposite attachments on same band
    sling_clear = []
    sling_stats = []
    bottom_z_samples = []
    for pi, (ia, ib) in enumerate(sling_pairs):
        Pa = attach[ia][2]
        Pb = attach[ib][2]
        pts, angles = make_cradle_sling(bvh, Pa, Pb)
        mins = min(nearest_dist(bvh, p) for p in pts)
        sling_clear.append(round(mins - ROPE_R, 4))
        sling_stats.append({"pair": [ia, ib], "points": len(pts), "length_m": round(sum((pts[k + 1] - pts[k]).length for k in range(len(pts) - 1)), 3),
                            "lowest_z_m": round(min(p.z for p in pts), 3), "min_clearance_m": round(mins - ROPE_R, 4)})
        # low sample near bottom centre (for bottom lashing placement)
        bottom_z_samples.append(min(p.z for p in pts))
        sub = C.rope_sweep(C.polyline_resample(pts, 112), ROPE_R, sides=8, closed=False, caps=True,
                           twist_pitch=0.36, lobe_amp=0.085, uv_u_repeat=1.0, uv_v_per_m=1.9,
                           twist_phase=pi * 1.31, mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    z_cross = CEN.z - (R * 0.0)  # computed below from BVH down radius
    loc_down, _, _, dist_down = bvh.ray_cast(Vector((0, 0, 0)), Vector((0, 0, -1)))
    bottom_surface_z = CEN.z - (dist_down if loc_down is not None else 0.85) * R
    z_bottom_rope = bottom_surface_z - ROPE_R - 0.0050
    # bottom lashing wraps binding the 4 sling ropes at the underside crossing
    for wi, dz in enumerate((-0.032, 0.0, 0.032)):
        rr = 0.162 if wi != 1 else 0.150
        center = Vector((0.0, 0.0, z_bottom_rope - 0.015 + dz))
        ring = circle_loop(center, Vector((0, 0, 1)), rr, n=36, wobble=0.003, phase=wi * 1.1)
        ring = push_out_to_clearance(ring, bvh, 0.034)
        sub = C.rope_sweep(ring, 0.026, sides=7, closed=True, caps=False, twist_pitch=0.22,
                           lobe_amp=0.06, uv_u_repeat=1.0, uv_v_per_m=2.6,
                           twist_phase=wi * 1.7, plane_normal=(0.0, 0.0, 1.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    report["cradle_slings"] = {
        "count": len(sling_pairs), "pairs": sling_pairs, "min_surface_clearance_m": min(sling_clear),
        "bottom_surface_z_m": round(bottom_surface_z, 3), "bottom_rope_center_z_m": round(z_bottom_rope, 3),
        "bottom_lashing_turns": 3, "slings": sling_stats,
    }

    # ---------------- 5. lashing knots at the 8 attachment junctions ----------------
    for ki, (P_end, u_out, down_dir, ai) in enumerate(knots):
        for ti, off in enumerate((-0.062, -0.020, 0.022, 0.064)):
            center = P_end + u_out * 0.030 + down_dir * off
            pts = circle_loop(center, down_dir, 0.076, n=28, wobble=0.0015, phase=ki + ti)
            pts = push_out_to_clearance(pts, bvh, 0.030)
            sub = C.rope_sweep(pts, 0.023, sides=7, closed=True, caps=False, twist_pitch=0.20,
                               lobe_amp=0.06, uv_u_repeat=1.0, uv_v_per_m=2.8,
                               twist_phase=ki * 0.7 + ti, plane_normal=down_dir, mat_id=MAT_ROPE)
            gb.add_mesh(sub)
        center = P_end + u_out * 0.032
        axis_b = u_out.cross(down_dir).normalized()
        bridle = circle_loop(center, axis_b, 0.074, n=24, wobble=0.0)
        bridle = push_out_to_clearance(bridle, bvh, 0.030)
        sub = C.rope_sweep(bridle, 0.020, sides=7, closed=True, caps=False, twist_pitch=0.22,
                           lobe_amp=0.06, uv_u_repeat=1.0, uv_v_per_m=2.8,
                           twist_phase=ki * 1.9, plane_normal=axis_b, mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    report["vertical_ropes"] = {"count": len(vert_stats), "min_surface_clearance_m": min(vert_clear), "ropes": vert_stats}
    report["knots"] = {"count": len(knots), "turns_per_knot": 4, "bridle_loop_per_knot": 1, "binding_radius_m": 0.023}

    # ---------------- 6. whipping below eye to bind the hank ----------------
    for wi, zz in enumerate((-0.285, -0.318, -0.351, -0.384, -0.417, -0.450)):
        rx, ry = 0.118 + 0.002 * math.sin(wi), 0.300 + 0.003 * math.cos(wi * 0.8)
        pts = []
        n = 44
        for k in range(n):
            th = 2.0 * math.pi * k / n
            pts.append(Vector((rx * math.cos(th), ry * math.sin(th), zz + 0.003 * math.sin(2 * th + wi))))
        sub = C.rope_sweep(pts, 0.019, sides=7, closed=True, caps=False, twist_pitch=0.20,
                           lobe_amp=0.05, uv_u_repeat=1.0, uv_v_per_m=2.8,
                           twist_phase=wi * 0.9, plane_normal=(0.0, 0.0, 1.0), mat_id=MAT_ROPE)
        gb.add_mesh(sub)
    report["whipping"] = {"turns": 6, "z_range_m": [-0.450, -0.285], "ellipse_m": [0.118, 0.300]}

    mats_list = [mats["Rope"], mats["StoneWear"]]
    obj = gb.build("SM_Pendulum_SwingRig", mats_list, smooth=True, sharp_angle_deg=65.0, recalc=True)
    st = C.mesh_stats(obj)
    st.update({
        "nominal_frame": "origin = swing pivot; +Z up; bob centre (0,0,-18.44), R=1.54",
        "material_slot_order": ["M_PendulumRope", "M_PendulumStoneWear"],
        "dependencies": ["T_Pendulum_Rope_D/N/R (Rope003)", "T_Pendulum_Stone_D/N/R (Rock061)", "sculpted SM_Pendulum_Bob geometry via Work/bob_verts.npy"],
        "report": report,
        "design_note": "8 tension ropes + 2 girth bands + 4 under-stone cradle U-slings + 3 bottom lashing wraps + 8 wrapped knots + 2 conformal chafe rings",
    })
    C.export_fbx([obj], C.FBX_DIR / "SM_Pendulum_SwingRig.fbx")
    C.save_blend(C.BLEND_DIR / "04_SwingRig.blend")
    (C.EVIDENCE_DIR / "asset_swingrig_report.json").write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SWING", json.dumps({k: st[k] for k in ("tris", "verts", "size", "materials", "material_slots_used")}, ensure_ascii=False))
    print("SWING_CLEAR band=", band_clear, "vert_min=", min(vert_clear), "sling_min=", min(sling_clear), "eye=", report["eye"]["radial_clearance_m"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
