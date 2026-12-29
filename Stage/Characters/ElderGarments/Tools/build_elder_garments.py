#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build ElderGarments (Zhou Wenwang) from owned Guard meshes + CC0 PBR + official MetaHuman proxy.

Run:  E:\\Blender\\blender.exe -b --factory-startup -t 4 --python build_elder_garments.py -- [--quick]
Outputs: Assets/Blend/ElderGarments_Wenwang.blend, Assets/Export/SK_Wenwang_ElderGarments.fbx,
         Work/build_summary.json (preview/validation are separate scripts).
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector, kdtree
from mathutils.bvhtree import BVHTree

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
sys.path.insert(0, str(HERE))
import eg_geom as G

ROOT = STAGE.parents[2]
GUARD_NPZ = STAGE / "Work" / "guard_extract" / "SK_Guard_LOD0.npz"
GUARD_SK = STAGE / "Work" / "guard_extract" / "SK_Guard_skeleton.json"
BODY_NPZ = STAGE / "Work" / "body_proxy" / "body_proxy_m_tal_nrw.npz"
if "--body-npz" in sys.argv:
    BODY_NPZ = pathlib.Path(sys.argv[sys.argv.index("--body-npz") + 1]).resolve()
SWORD_GLB = STAGE / "SourceAssets" / "Base" / "Wardrobe" / "Bo_BronzeSword.glb"
BLEND_OUT = STAGE / "Assets" / "Blend" / "ElderGarments_Wenwang.blend"
FBX_OUT = STAGE / "Assets" / "Export" / "SK_Wenwang_ElderGarments.fbx"
REPORT_OUT = STAGE / "Reports" / "build_report.json"
QUICK = "--quick" in sys.argv


# ============================================================================ data loading
def load_data():
    body = np.load(BODY_NPZ, allow_pickle=True)
    jnames = [str(x) for x in body["joint_names"]]
    jmats = body["joint_mats"]
    jparent = [int(x) for x in body["joint_parent"]]
    jpos = {n: jmats[i][:3, 3].copy() for i, n in enumerate(jnames)}
    gsk = json.loads(GUARD_SK.read_text(encoding="utf-8"))
    gbones = {b["name"]: np.array([-b["comp_t"][0], b["comp_t"][1], b["comp_t"][2]], float) * 0.01 for b in gsk["bones"]}
    lms = ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head",
           "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
           "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"]
    src = np.array([gbones[n] for n in lms if n in gbones and n in jpos])
    dst = np.array([jpos[n] for n in lms if n in gbones and n in jpos])
    warp = G.rbf_fit(src, dst, sigma=0.17, reg=2e-5)
    guard = {}
    gd = np.load(GUARD_NPZ)
    for m in range(6):
        pos = np.stack([-gd[f"mat{m}_pos"][:, 0], gd[f"mat{m}_pos"][:, 1], gd[f"mat{m}_pos"][:, 2]], axis=1).astype(np.float64) * 0.01
        guard[m] = {"pos": warp(pos), "tri": gd[f"mat{m}_tri"].astype(np.int32)[:, [0, 2, 1]].copy(),
                    "uv": gd[f"mat{m}_uv"].astype(np.float64)}
    return body, jnames, jmats, jparent, jpos, guard


# ============================================================================ armature
def build_armature(jnames, jmats, jparent, collection):
    arm = bpy.data.armatures.new("Wenwang_MetaHuman_Rig")
    rig = bpy.data.objects.new("Wenwang_MetaHuman_Rig", arm)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = []
    for i, name in enumerate(jnames):
        eb = arm.edit_bones.new(name)
        p = jmats[i][:3, 3]
        R = jmats[i][:3, :3]
        y = R[:, 1]
        if np.linalg.norm(y) < 1e-6:
            y = np.array([0, 0, 1.0])
        y = y / np.linalg.norm(y)
        eb.head = Vector(p)
        eb.tail = Vector(p + y * 0.06)
        z = R[:, 2]
        if np.linalg.norm(z) < 1e-6:
            z = np.array([0, 1.0, 0])
        eb.align_roll(Vector(z / np.linalg.norm(z)))
        eb.use_deform = True
        ebs.append(eb)
    for i, eb in enumerate(ebs):
        par = jparent[i]
        if 0 <= par < len(ebs) and par != i:
            eb.parent = ebs[par]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    # verify rest matrices
    errs = []
    for i, name in enumerate(jnames):
        b = arm.bones[name]
        M = np.array(b.matrix_local)
        errs.append(float(np.abs(M[:3, :3] - jmats[i][:3, :3]).max()))
    print("ARMATURE rest rotation max err", max(errs), "bones", len(arm.bones))
    return rig


# ============================================================================ mesh utilities
def submesh(d, keep_tri):
    tri = d["tri"][keep_tri]
    used = np.unique(tri)
    remap = -np.ones(len(d["pos"]), np.int64)
    remap[used] = np.arange(len(used))
    return {"pos": d["pos"][used].copy(), "tri": remap[tri].astype(np.int32), "uv": d["uv"][used].copy()}


def comps_of(d):
    roots = G.triangle_components(d["tri"], len(d["pos"]))
    tcomp = roots[d["tri"][:, 0]]
    return roots, tcomp


def drop_hand_comps(d):
    roots, tcomp = comps_of(d)
    keep = np.ones(len(d["tri"]), bool)
    dropped = 0
    for r in np.unique(tcomp):
        m = roots == r
        p = d["pos"][m]
        if (p[:, 0].max() < -0.43 or p[:, 0].min() > 0.43) and p[:, 2].max() < 1.18 and p[:, 2].min() > 0.90:
            keep &= ~(tcomp == r)
            dropped += 1
    print("drop hand comps", dropped)
    return submesh(d, keep)


def split_components_by(d, pred):
    roots, tcomp = comps_of(d)
    keep = np.zeros(len(d["tri"]), bool)
    for r in np.unique(tcomp):
        m = roots == r
        p = d["pos"][m]
        if pred(p):
            keep |= (tcomp == r)
    return submesh(d, keep), submesh(d, ~keep)


def pelt_halves(d):
    """Return left/right large ragged back panels from sec0 as fur-pelt bases."""
    roots, tcomp = comps_of(d)
    out = []
    for r in np.unique(tcomp):
        m = roots == r
        p = d["pos"][m]
        if m.sum() > 700 and (p[:, 2].max() - p[:, 2].min()) > 0.55 and p[:, 1].min() < -0.08 and abs(p[:, 0]).max() > 0.28:
            keep = tcomp == r
            out.append((p[:, 0].mean(), submesh(d, keep)))
    out.sort(key=lambda t: t[0])
    print("pelt halves found", len(out), [(round(c, 2), len(s["pos"])) for c, s in out])
    return [s for _, s in out]


# ============================================================================ builders
def build_body(body, rig, coll, jnames):
    pos = body["positions"].astype(np.float64); tris = body["tris"].astype(np.int32)
    # body proxy material: matte tailor's mannequin, no clothing
    mat = bpy.data.materials.new("M_Preview_Mannequin"); mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.028, 0.025, 0.024, 1); b.inputs["Roughness"].default_value = 0.82
    ob = G.make_object("PREVIEW_Wenwang_ProxyBody_m_tal_nrw", pos, tris, mat, uvs=body["uvs"].astype(np.float64),
                       colors=np.ones((len(pos), 4), np.float32), collection=coll, smooth=True)
    wj = body["weights_j"][:, :4].astype(np.int32); ww = body["weights_w"][:, :4].astype(np.float64)
    wj, ww = G.normalize_weights(wj, ww)
    G.apply_weights(ob, rig, wj, ww, jnames)
    return ob


_BODY_BVH_CACHE = {}


def body_bvh(body):
    key = id(body)
    if key not in _BODY_BVH_CACHE:
        bp = body["positions"].astype(np.float64)
        bt = body["tris"].astype(np.int32)
        _BODY_BVH_CACHE[key] = (bp, BVHTree.FromPolygons([tuple(x) for x in bp], [tuple(int(i) for i in t) for t in bt], all_triangles=True))
    return _BODY_BVH_CACHE[key]


def push_out_of_body(p, body, clearance=0.008, max_dist=0.14):
    """Push rest-pose vertices outside the proxy body by at least clearance (BVH signed distance)."""
    if body is None:
        return p
    _, bvh = body_bvh(body)
    out = np.asarray(p, dtype=np.float64).copy()
    moved = 0
    for i in range(len(out)):
        pt = Vector(out[i].tolist())
        loc, nrm, idx, dist = bvh.find_nearest(pt, max_dist)
        if loc is None:
            continue
        signed = (pt - loc).dot(nrm)
        if signed < clearance:
            out[i] = out[i] + np.array(nrm[:]) * (clearance - signed)
            moved += 1
    print("push_out_of_body moved", moved, "of", len(out), "clearance", clearance)
    return out


def vc_fill(n, base, var=0.0, seed=0, extra=None):
    base = np.asarray(base, float)
    col = np.tile(np.r_[base, 1.0], (n, 1)).astype(np.float32)
    if extra is not None:
        col = extra.astype(np.float32).copy()
    return col


def build_robe_upper(d, mat, coll, jnames, body=None):
    d2 = drop_hand_comps(d)
    # UV tiling
    uv = d2["uv"] * 2.25 + np.array([0.13, 0.37])
    p = d2["pos"].copy()
    # Guard's tall neck cowl: compress into a low rolled collar so proxy/Walter neck & jaw stay visible.
    high = p[:, 2] > 1.535
    if high.any():
        excess = p[high, 2] - 1.535
        p[high, 2] = 1.535 + excess * 0.10
        c2 = np.array([0.0, -0.006])
        rad = p[high, :2] - c2
        rad /= np.maximum(1e-6, np.linalg.norm(rad, axis=1, keepdims=True))
        p[high, :2] += rad * (0.016 + excess[:, None] * 0.25)
    p = push_out_of_body(p, body, clearance=0.014)
    d2["pos"] = p
    n = len(p)
    # outer ochre-brown hemp with dust/wear variation
    noise = G.wave_noise(p, 4.5, 0.3) * 0.5 + 0.5
    zf = np.clip((p[:, 2] - 1.05) / 0.55, 0, 1)
    base = np.array([0.305, 0.225, 0.152])
    mult = (0.78 + 0.22 * zf + 0.13 * noise)
    col = np.ones((n, 4), np.float32)
    col[:, :3] = np.clip(base[None, :] * mult[:, None], 0, 1)
    ob = G.make_object("EG_Robe_Upper", p, d2["tri"], mat, uvs=uv, colors=col, collection=coll, smooth=True)
    return ob, d2


def body_surface_patch(body, region_fn, offset, mat, coll, name, uv_scale=2.2, color=(0.5, 0.4, 0.3), subdiv_noise=0.0, push_clearance=None):
    """Create a cloth panel from official body proxy triangles (used only to guarantee back/inner coverage)."""
    pos = body["positions"].astype(np.float64); tris = body["tris"].astype(np.int32)
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    cen = (a + b + c) / 3.0
    nrm = G.norm(np.cross(b - a, c - a))
    keep = region_fn(cen, nrm)
    tri = tris[keep]
    used = np.unique(tri)
    remap = -np.ones(len(pos), np.int64); remap[used] = np.arange(len(used))
    p = pos[used].copy(); t = remap[tri].astype(np.int32)
    vn = G.vertex_normals(p, t)
    off = offset
    if callable(offset):
        off = offset(p)
    off = np.asarray(off, float)
    if off.ndim == 1:
        off = np.repeat(off[:, None], 3, axis=1)
    disp = 0.0
    if subdiv_noise > 0:
        disp = subdiv_noise * G.wave_noise(p, 6.0, 1.1)
        off = off + disp[:, None] * vn
    p2 = p + vn * off
    if push_clearance:
        p2 = push_out_of_body(p2, body, clearance=push_clearance)
    uv = body["uvs"][used].astype(np.float64) * uv_scale + np.array([0.07, 0.21])
    noise = G.wave_noise(p2, 5.0, 0.7) * 0.5 + 0.5
    col = np.ones((len(p2), 4), np.float32)
    col[:, :3] = np.clip(np.array(color)[None, :] * (0.86 + 0.22 * noise[:, None]), 0, 1)
    return G.make_object(name, p2, t, mat, uvs=uv, colors=col, collection=coll, smooth=True)


def build_inner_collar_and_chest(body, mat, coll, jpos):
    # inner chest V insert (light grey-beige under-robe) from body proxy front chest surface
    def reg_chest(cen, nrm):
        return (np.abs(cen[:, 0]) < 0.095) & (cen[:, 2] > 1.27) & (cen[:, 2] < 1.50) & (cen[:, 1] > 0.03) & (nrm[:, 1] > 0.25)
    chest = body_surface_patch(body, reg_chest, 0.020, mat, coll, "EG_InnerChest", uv_scale=2.6, color=(0.70, 0.65, 0.56), subdiv_noise=0.002, push_clearance=0.012)
    # inner neck collar band (standing wrap)
    c = np.array([0.0, 0.005, 1.505])
    nseg = 56
    pts, nrm = [], []
    for i in range(nseg):
        a = 2 * math.pi * i / nseg
        x = 0.074 * math.cos(a)
        y = 0.004 + 0.068 * math.sin(a)
        z = 1.512 + 0.012 * math.sin(a) - 0.006 * math.cos(2 * a)
        pts.append([x, y, z]); nrm.append([math.cos(a), math.sin(a), 0.0])
    pts = np.array(pts); nrm = np.array(nrm)
    v, f, uv = G.strap_mesh(pts, nrm, 0.021, 0.0035, sides=8, closed=True, v_scale=5.0)
    col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.70, 0.65, 0.56])[None, :] * (0.9 + 0.1 * G.wave_noise(v, 12.0, 0.4)[:, None] * 0.5 + 0.05)
    collar = G.make_object("EG_InnerCollar", v, f, mat, uvs=uv, colors=col, collection=coll, smooth=True)
    return chest, collar


def build_backfill(body, mat, coll):
    def reg_back(cen, nrm):
        return (cen[:, 1] < 0.035) & (cen[:, 2] > 0.985) & (cen[:, 2] < 1.545) & (np.abs(cen[:, 0]) < 0.235) & (nrm[:, 1] < 0.15)
    ob = body_surface_patch(body, reg_back, 0.022, mat, coll, "EG_Robe_BackFill", uv_scale=2.25,
                            color=(0.32, 0.245, 0.174), subdiv_noise=0.005, push_clearance=0.014)
    return ob


def build_foot_covers(body, mat_leather, coll):
    def reg_foot(cen, nrm):
        return (cen[:, 2] < 0.132) & (np.abs(cen[:, 0]) > 0.03)
    return body_surface_patch(body, reg_foot, 0.007, mat_leather, coll, "EG_FootCovers", uv_scale=1.8,
                              color=(0.80, 0.76, 0.70), subdiv_noise=0.0, push_clearance=0.009)


def build_sleeve_extensions(robe_d, mat, coll, jpos, jnames, body=None):
    """Extrude the robe's wide elbow cuff loops down the forearm to a ragged wrist cuff."""
    p = robe_d["pos"]; tri = robe_d["tri"]
    loops = G.boundary_loops(tri, len(p))
    chosen = {}
    for side, sign in (("R", 1.0), ("L", -1.0)):
        cands = []
        for lp in loops:
            q = p[lp]
            c = q.mean(0)
            if sign * c[0] > 0.22 and 1.12 < c[2] < 1.38 and (q[:, 2].max() - q[:, 2].min()) < 0.22 and len(lp) >= 30:
                cands.append(lp)
        cands.sort(key=len, reverse=True)
        if not cands:
            raise RuntimeError(f"no cuff loop for side {side}")
        chosen[side] = cands[0]
        print("sleeve cuff", side, "loop", len(cands[0]), "ctr", np.round(p[cands[0]].mean(0), 3), "cands", [len(c) for c in cands])
    out = {}
    rag_parts = {}
    for side, sign in (("R", 1.0), ("L", -1.0)):
        lp = chosen[side]
        V0 = p[lp].copy()
        C0 = V0.mean(0)
        W = jpos["hand_" + side.lower()].copy()
        E = jpos["lowerarm_" + side.lower()].copy()
        axis = W - C0; L = float(np.linalg.norm(axis)); axis /= L
        # local basis perpendicular to arm axis
        u = np.cross(axis, np.array([0, 0, 1.0])); u = u / np.linalg.norm(u)
        v = np.cross(axis, u); v = v / np.linalg.norm(v)
        rel = V0 - C0
        th = np.arctan2(rel @ v, rel @ u)
        r0 = np.sqrt((rel @ u) ** 2 + (rel @ v) ** 2)
        n_rings = 7
        new_v = [V0]
        new_uv = [np.stack([(th / (2 * math.pi)) % 1.0 * 2.2, np.full(len(lp), 0.3)], axis=1)]
        rng = np.random.default_rng(31 + int(sign))
        end_jit = rng.normal(0, 0.10, len(lp))
        for k in range(1, n_rings + 1):
            t = k / n_rings
            tt = t + (np.clip(end_jit, -0.10, 0.20) * (t ** 3))
            wgt = G.smoothstep(0.0, 0.45, tt)
            line = E[None, :] + (W - E)[None, :] * tt[:, None]
            center = (1.0 - wgt)[:, None] * C0[None, :] + wgt[:, None] * line + np.array([0.0, 0.0, -0.016])[None, :] * (tt[:, None] ** 2)
            # target radius around forearm: tight near wrist, wide at elbow
            r_target = 0.048 + 0.006 * np.sin(3 * th + t * 4.0 + sign)
            r_target += 0.0045 * np.sin(5 * th - t * 7.0 + 1.3 * sign) + 0.003 * np.sin(9 * th + t * 11.0)
            blend = float(G.smoothstep(0.0, 0.9, t))
            r = r0 * (1 - blend) + r_target * blend
            r *= (1.0 + 0.06 * t * np.sin(2 * th + 0.7 * sign + t * 3.0))
            # add slight downward cloth sag at bottom of cuff
            ring = center + (np.cos(th)[:, None] * u[None, :] + np.sin(th)[:, None] * v[None, :]) * r[:, None]
            ring[:, 2] -= 0.012 * t * np.maximum(0.0, -np.cos(th + 0.6)) ** 2
            new_v.append(ring)
            new_uv.append(np.stack([(th / (2 * math.pi)) % 1.0 * 2.2 + 0.4, np.full(len(lp), 0.3 + t * 0.55)], axis=1))
        verts = np.vstack(new_v); uvs = np.vstack(new_uv)
        verts = push_out_of_body(verts, body, clearance=0.008)
        faces = []
        m = len(lp)
        for k in range(n_rings):
            for j in range(m):
                j2 = (j + 1) % m
                faces.append((k * m + j, k * m + j2, (k + 1) * m + j2, (k + 1) * m + j))
        n = len(verts)
        col = np.ones((n, 4), np.float32)
        z = verts[:, 2]
        shade = 0.86 + 0.10 * G.wave_noise(verts, 7.0, 0.4 + sign)
        col[:, :3] = np.clip(np.array([0.30, 0.225, 0.152])[None, :] * shade[:, None], 0, 1)
        ob = G.make_object(f"EG_Sleeve_{side}_Ext", verts, faces, mat, uvs=uvs, colors=col, collection=coll, smooth=True)
        out[side] = (ob, lp, V0, C0, axis, L, u, v)
        # ragged cuff tendrils: from last ring, hanging further along arm axis
        tend = []
        mlast = (n_rings) * m
        for j in range(0, m, max(1, m // 16)):
            p0 = verts[mlast + j]
            tang = axis + 0.25 * np.array([0.3 * math.cos(th[j]), 0.2 * math.sin(th[j]), -0.2])
            tang /= np.linalg.norm(tang)
            ln = 0.042 + 0.045 * abs(float(rng.normal(0, 1)))
            side_ax = np.cross(tang, np.array([0.0, 1.0, 0.0])); side_ax /= max(1e-6, np.linalg.norm(side_ax))
            pts = [p0, p0 + tang * ln * 0.5 + side_ax * 0.004, p0 + tang * ln + np.array([0, 0, -0.012])]
            rv, rf, ruv = [], [], []
            for si, pp in enumerate(pts):
                wdt = 0.006 * (1 - si / 2.6)
                rv.append(pp - side_ax * wdt); rv.append(pp + side_ax * wdt)
                ruv += [[0.0, si * 0.15], [1.0, si * 0.15]]
            rf = [(0, 2, 3, 1), (2, 4, 5, 3)]
            tend.append((np.array(rv), rf, np.array(ruv), np.tile([0.30, 0.23, 0.165, 1.0], (len(rv), 1))))
        rag_parts[side] = tend
    return out, rag_parts


def helical_wrap(centerline_fn, radius_fn, t0, t1, turns, phase, half_w, half_t, mat, name, coll, color, sides=8, v_scale=6.0, offset_n=0.0, body=None, clearance=0.0):
    m = int(max(36, turns * 22))
    pts, nr = [], []
    for i in range(m):
        s = i / (m - 1)
        t = t0 + (t1 - t0) * s
        C, u, v, axis = centerline_fn(t)
        phi = 2 * math.pi * turns * s + phase
        rad = radius_fn(s, phi)
        rdir = np.cos(phi) * u + np.sin(phi) * v
        pts.append(C + rdir * rad)
        nr.append(rdir)
    pts = np.array(pts); nr = G.norm(np.array(nr))
    v, f, uv = G.strap_mesh(pts, nr, half_w, half_t, sides=sides, closed=False, v_scale=v_scale)
    if body is not None and clearance > 0:
        v = push_out_of_body(v, body, clearance=clearance)
    col = np.ones((len(v), 4), np.float32)
    col[:, :3] = np.clip(np.array(color)[None, :] * (0.86 + 0.20 * (G.wave_noise(v, 9.0, 0.8) * 0.5 + 0.5))[:, None], 0, 1)
    return G.make_object(name, v, f, mat, uvs=uv, colors=col, collection=coll, smooth=True)


def build_arm_wraps(sleeve_info, mat_hemp, mat_leather, coll, jpos, body=None):
    obs = []
    for side in ("R", "L"):
        ob, lp, V0, C0, axis_s, L_s, u_s, v_s = sleeve_info[side]
        E = jpos["lowerarm_" + side.lower()].copy(); W = jpos["hand_" + side.lower()].copy()
        axis = W - E; L = float(np.linalg.norm(axis)); axis /= L
        u = np.cross(axis, np.array([0.0, 0.0, 1.0])); u /= max(1e-9, np.linalg.norm(u))
        v = np.cross(axis, u); v /= max(1e-9, np.linalg.norm(v))

        def cl(t, E=E, W=W, u=u, v=v, axis=axis):
            C = E + (W - E) * t + np.array([0.0, 0.0, -0.012]) * (t * t)
            return C, u, v, axis

        # two overlapping dirty hemp wraps (outside the extended sleeve)
        for k, (phase, turns, t0, t1, c) in enumerate([(0.0, 3.2, 0.14, 0.94, (0.46, 0.42, 0.35)),
                                                       (2.2, 2.7, 0.26, 0.99, (0.40, 0.36, 0.30))]):
            w = helical_wrap(cl, lambda s, phi: 0.068 - 0.018 * s + 0.0035 * math.sin(3 * phi + 1.2 * s), t0, t1, turns, phase,
                             0.0185, 0.0026, mat_hemp, f"EG_ArmWrap_{side}_{k}", coll, c, sides=8, v_scale=9.0, body=body, clearance=0.007)
            obs.append(w)
        # worn leather wrist cuff
        w = helical_wrap(cl, lambda s, phi: 0.056 + 0.002 * math.sin(2 * phi), 0.86, 1.05, 1.15, 0.4, 0.027, 0.0042,
                         mat_leather, f"EG_WristCuff_{side}", coll, (0.82, 0.78, 0.72), sides=8, v_scale=7.0, body=body, clearance=0.008)
        obs.append(w)
    return obs


def modify_skirt(d, seed=0, lengthen=0.058, flare=0.10):
    p = d["pos"].copy()
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    l = G.smoothstep(0.99, 0.42, z)
    th = np.arctan2(x, y - 0.02)
    # asymmetric lengthen + jagged torn hem
    z2 = z - lengthen * l - 0.022 * l * np.sin(3 * th + seed) - 0.018 * l * np.maximum(0.0, G.wave_noise(p, 8.0, seed))
    z2 += 0.012 * l * np.maximum(0.0, G.wave_noise(p, 12.0, seed + 1.0))
    p[:, 2] = z2
    f = 1.0 + flare * l + 0.025 * l * np.sin(4 * th + 0.7 * seed)
    p[:, 0] = x * f
    p[:, 1] = 0.02 + (y - 0.02) * f + 0.010 * l
    # subtle lumpy cloth folds
    p += 0.004 * G.wave_noise(p, 10.0, seed)[:, None] * np.stack([np.sin(th), np.cos(th), np.zeros_like(th)], axis=1) * l[:, None]
    return p


def tear_skirt(d, p, tears):
    """Remove triangles in small V-shaped hem tears: tears=[(angle, half_width, height)]."""
    tri = d["tri"]
    cen = p[tri].mean(1)
    th = np.arctan2(cen[:, 0], cen[:, 1] - 0.02)
    keep = np.ones(len(tri), bool)
    for a0, hw, hgt in tears:
        dth = np.abs(np.arctan2(np.sin(th - a0), np.cos(th - a0)))
        depth = np.clip((cen[:, 2] - (0.30)) / hgt, 0, 1)
        keep &= ~((dth < hw * (1 - depth)) & (cen[:, 2] < 0.30 + hgt))
    return keep


def build_skirt(d, p, mat, coll, name, jnames, seed, tears=(), lengthen=0.058, flare=0.10, color=(0.45, 0.34, 0.24)):
    tri = d["tri"]
    if tears:
        keep = tear_skirt(d, p, tears)
        used = np.unique(tri[keep])
        remap = -np.ones(len(p), np.int64); remap[used] = np.arange(len(used))
        p2 = p[used]; tri2 = remap[tri[keep]].astype(np.int32); uv2 = (d["uv"][used] * 2.35 + np.array([0.21 + 0.1 * seed, 0.33]))
    else:
        p2, tri2, uv2 = p, tri, d["uv"] * 2.35 + np.array([0.21 + 0.1 * seed, 0.33])
    n = len(p2)
    z = p2[:, 2]
    dirt = G.smoothstep(0.62, 0.30, z)  # more dirt near hem
    noise = G.wave_noise(p2, 6.0, 0.5 + seed) * 0.5 + 0.5
    mult = (0.94 + 0.16 * noise - 0.30 * dirt)
    col = np.ones((n, 4), np.float32)
    col[:, :3] = np.clip(np.array(color)[None, :] * mult[:, None], 0, 1)
    return G.make_object(name, p2, tri2, mat, uvs=uv2, colors=col, collection=coll, smooth=True), p2, tri2


def build_pants_boots(d, body, mat_hemp, mat_leather, coll, jnames):
    p = d["pos"]; tri = d["tri"]
    # split boots / trousers by component max z
    boots_d, pants_d = split_components_by(d, lambda q: q[:, 2].max() < 0.395)
    # fit boots to proxy feet
    bp = boots_d["pos"].copy()
    body_pos = body["positions"].astype(np.float64)
    for sign in (-1.0, 1.0):
        foot = body_pos[(body_pos[:, 2] < 0.15) & (np.sign(body_pos[:, 0]) == sign)]
        bm = (bp[:, 2] < 0.19) & (np.sign(bp[:, 0]) == sign)
        if bm.sum() == 0:
            continue
        boot = bp[bm]
        # target bbox with margin
        tx0, tx1 = foot[:, 0].min() - 0.008, foot[:, 0].max() + 0.008
        ty0, ty1 = foot[:, 1].min() - 0.008, foot[:, 1].max() + 0.008
        sx0, sx1 = boot[:, 0].min(), boot[:, 0].max()
        sy0, sy1 = boot[:, 1].min(), boot[:, 1].max()
        # blend factor grows toward sole so shaft blends smoothly
        blend = np.clip((0.19 - boot[:, 2]) / 0.10, 0.0, 1.0)
        cx_boot, cx_foot = (sx0 + sx1) / 2, (tx0 + tx1) / 2
        nx = cx_boot + (boot[:, 0] - cx_boot) * ((tx1 - tx0) / max(1e-4, sx1 - sx0))
        ny = sy0 + (boot[:, 1] - sy0) * ((ty1 - ty0) / max(1e-4, sy1 - sy0))
        nb = np.stack([boot[:, 0] * (1 - blend) + nx * blend, boot[:, 1] * (1 - blend) + ny * blend, boot[:, 2]], axis=1)
        # clamp bottom to ground
        nb[:, 2] = np.maximum(nb[:, 2], -0.002)
        bp[bm] = nb
    bp = push_out_of_body(bp, body, clearance=0.006)
    boots_d["pos"] = bp
    # colors
    n = len(bp)
    colb = np.ones((n, 4), np.float32)
    colb[:, :3] = np.clip(np.array([0.82, 0.78, 0.72])[None, :] * (0.78 + 0.25 * (G.wave_noise(bp, 8.0, 0.4) * 0.5 + 0.5))[:, None], 0, 1)
    colb[bp[:, 2] < 0.035, :3] *= 0.52
    boots = G.make_object("EG_Boots", bp, boots_d["tri"], mat_leather, uvs=boots_d["uv"] * 1.6 + np.array([0.31, 0.17]), colors=colb, collection=coll, smooth=True)
    pp = push_out_of_body(pants_d["pos"], body, clearance=0.008)
    colp = np.ones((len(pp), 4), np.float32)
    colp[:, :3] = np.clip(np.array([0.30, 0.26, 0.205])[None, :] * (0.82 + 0.28 * (G.wave_noise(pp, 5.5, 0.7) * 0.5 + 0.5))[:, None], 0, 1)
    pants = G.make_object("EG_Trousers", pp, pants_d["tri"], mat_hemp, uvs=pants_d["uv"] * 2.4 + np.array([0.07, 0.43]), colors=colp, collection=coll, smooth=True)
    return pants, boots


def build_leg_wraps(jpos, mat_hemp, mat_leather, coll, body=None):
    obs = []
    for side in ("R", "L"):
        K = jpos["calf_" + side.lower()].copy(); A = jpos["foot_" + side.lower()].copy()
        top = np.array([K[0] * 0.9 + A[0] * 0.1, K[1] * 0.8 + A[1] * 0.2, 0.445])
        bot = np.array([A[0], A[1] + 0.006, 0.115])
        axis = bot - top; L = float(np.linalg.norm(axis)); axis /= L
        u = np.array([1.0, 0.0, 0.0]); v = np.cross(axis, u); v = v / np.linalg.norm(v); u = np.cross(v, axis)

        def cl(t, top=top, axis=axis, L=L, u=u, v=v):
            return top + axis * (L * t), u, v, axis

        for k, (phase, turns, t0, t1, c) in enumerate([(0.0, 3.4, 0.02, 0.94, (0.46, 0.42, 0.35)),
                                                       (2.4, 3.0, 0.10, 0.99, (0.40, 0.36, 0.30))]):
            w = helical_wrap(cl, lambda s, phi: 0.080 - 0.016 * s + 0.004 * math.sin(3 * phi + 1.0 * s), t0, t1, turns, phase,
                             0.023, 0.0030, mat_hemp, f"EG_LegWrap_{side}_{k}", coll, c, sides=8, v_scale=8.0, body=body, clearance=0.007)
            obs.append(w)
        # leather ties at ankle and upper calf
        for k, (tc, turns, hw) in enumerate([(0.82, 1.05, 0.009), (0.16, 1.05, 0.010)]):
            w = helical_wrap(lambda t, tc=tc, cl=cl: cl(tc + 0.04 * (t - 0.5)), lambda s, phi, tc=tc: 0.087 - 0.016 * tc + 0.004,
                            0.0, 1.0, turns, 0.3 + k, hw, 0.0032, mat_leather, f"EG_LegTie_{side}_{k}", coll,
                            (0.80, 0.75, 0.68), sides=6, v_scale=10.0, body=body, clearance=0.009)
            obs.append(w)
    return obs


def build_sash(d, mat, coll, body=None):
    p = d["pos"]; tri = d["tri"]
    roots, tcomp = comps_of(d)
    keep = np.zeros(len(tri), bool)
    for r in np.unique(tcomp):
        m = roots == r
        q = p[m]
        if q[:, 2].max() < 1.215 and q[:, 2].min() > 0.70 and q[:, 2].max() - q[:, 2].min() > 0.01:
            keep |= (tcomp == r)
    s = submesh(d, keep)
    q = push_out_of_body(s["pos"], body, clearance=0.008)
    n = len(q)
    noise = G.wave_noise(q, 7.0, 0.3) * 0.5 + 0.5
    col = np.ones((n, 4), np.float32)
    base = np.array([0.35, 0.255, 0.18])
    col[:, :3] = np.clip(base[None, :] * (0.84 + 0.24 * noise[:, None]), 0, 1)
    return G.make_object("EG_Sash", q, s["tri"], mat, uvs=s["uv"] * 2.4 + np.array([0.57, 0.13]), colors=col, collection=coll, smooth=True)


def build_rope_belt(mat, coll, jpos):
    parts = []
    rx, ry, cy = 0.220, 0.176, 0.024
    # two overlapping wraps
    for k, (phase, turns, z0, slope, rad) in enumerate([(0.0, 2.1, 1.040, 0.016, 0.0150), (1.9, 1.9, 1.060, -0.014, 0.0142)]):
        m = 130
        pts = []
        for i in range(m):
            s = i / (m - 1)
            a = phase + 2 * math.pi * turns * s
            zz = z0 + slope * s + 0.009 * math.sin(2 * a + 0.6 * k) + 0.006 * math.sin(3 * a)
            pts.append([rx * math.cos(a) * (1 + 0.015 * math.sin(3 * a + k)), cy + ry * math.sin(a) * (1 + 0.015 * math.cos(2 * a + k)), zz])
        pts = np.array(pts)
        v, f, uv = G.tube_mesh(pts, rad, sides=9, closed=False, cap=True, v_scale=18.0, twist=2.0)
        col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.78, 0.72, 0.62])[None, :] * (0.80 + 0.26 * (G.wave_noise(v, 16.0, 0.5 + k) * 0.5 + 0.5))[:, None]
        parts.append((v, f, uv, col))
    # knot at left-front (character left = -X)
    a = 2.30
    K = np.array([rx * math.cos(a) - 0.022, cy + ry * math.sin(a) + 0.032, 1.050])
    # compact double overhand knot: two interlocked loops + cinch band
    for li, (rr, sx, sy, sz, tube_r, turns, ph, zoff) in enumerate([
        (0.024, 0.95, 0.018, 0.90, 0.0158, 1.05, 0.0, 0.010),
        (0.022, 0.92, 0.020, 0.95, 0.0152, 1.10, 0.7, -0.002),
        (0.019, 0.30, 0.95, 0.95, 0.0145, 1.05, 1.8, -0.006),
    ]):
        m = 60
        pts = []
        for i in range(m):
            s = i / (m - 1)
            ang = 2 * math.pi * turns * s + ph
            r = rr + 0.005 * math.sin(ang * 2 + 0.5 + li)
            if li != 2:
                off = np.array([r * math.cos(ang) * sx, sy * math.sin(ang * 2 + 0.4 + li), r * math.sin(ang) * sz + zoff])
            else:
                off = np.array([0.018 * math.sin(ang * 2 + 0.2), r * math.cos(ang) * sy, r * math.sin(ang) * sz + zoff])
            pts.append(K + off)
        v, f, uv = G.tube_mesh(np.array(pts), tube_r, sides=9, closed=False, cap=True, v_scale=18.0, twist=2.0)
        col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.76, 0.70, 0.60])[None, :] * (0.80 + 0.24 * (G.wave_noise(v, 16.0, 1.3 + li) * 0.5 + 0.5))[:, None]
        parts.append((v, f, uv, col))
    # cinch band around knot core
    m = 40
    pts = []
    for i in range(m):
        ang = 2 * math.pi * i / (m - 1)
        pts.append(K + np.array([0.029 * math.cos(ang), 0.020 + 0.020 * math.sin(ang), 0.002 + 0.030 * math.sin(ang) * 0.9]))
    v, f, uv = G.tube_mesh(np.array(pts), 0.015, sides=9, closed=False, cap=True, v_scale=18.0, twist=2.0)
    col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.74, 0.68, 0.58])[None, :]
    parts.append((v, f, uv, col))
    # hanging tails
    for k, (dx, length, sway) in enumerate([(-0.042, 0.250, 0.034), (-0.088, 0.190, -0.026)]):
        m = 38
        pts = []
        for i in range(m):
            s = i / (m - 1)
            pts.append(K + np.array([dx * (0.25 + 0.75 * s) + sway * math.sin(s * 3.1 + k), 0.034 + 0.020 * s + 0.012 * math.sin(s * 4.0 + k), -0.018 - length * s]))
        pts = np.array(pts)
        rad = np.linspace(0.0145, 0.0105, m)
        v, f, uv = G.tube_mesh(pts, rad, sides=9, closed=False, cap=True, v_scale=18.0, twist=2.0)
        col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.76, 0.70, 0.60])[None, :] * (0.82 + 0.22 * (G.wave_noise(v, 16.0, 2.0 + k) * 0.5 + 0.5))[:, None]
        parts.append((v, f, uv, col))
        # frayed tip fibers
        tip = pts[-1]
        for j in range(5):
            ang = j * 1.25 + k
            p0 = tip + np.array([0.008 * math.cos(ang), 0.008 * math.sin(ang), 0.0])
            p1 = p0 + np.array([0.016 * math.cos(ang), 0.014 * math.sin(ang), -0.040 - 0.010 * j])
            v2, f2, uv2 = G.tube_mesh(np.array([p0, p1]), np.array([0.0050, 0.0026]), sides=5, closed=False, cap=True, v_scale=16.0)
            col2 = np.ones((len(v2), 4), np.float32); col2[:, :3] = np.array([0.72, 0.66, 0.56])[None, :]
            parts.append((v2, f2, uv2, col2))
    v, f, uv, col = G.merge_meshes(parts)
    return G.make_object("EG_RopeBelt", v, f, mat, uvs=uv, colors=col, collection=coll, smooth=True)


def build_leather_belt_and_buckle(mat_leather, mat_bronze, coll, jpos):
    obs = []
    rx, ry, cy, z = 0.204, 0.160, 0.024, 1.093
    m = 96
    pts, nr = [], []
    for i in range(m):
        a = 2 * math.pi * i / m
        pts.append([rx * math.cos(a), cy + ry * math.sin(a), z + 0.006 * math.sin(2 * a + 0.5)])
        nr.append([math.cos(a), math.sin(a), 0.0])
    v, f, uv = G.strap_mesh(np.array(pts), np.array(nr), 0.029, 0.0065, sides=8, closed=True, v_scale=5.0)
    col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.80, 0.75, 0.68])[None, :] * (0.80 + 0.26 * (G.wave_noise(v, 12.0, 0.6) * 0.5 + 0.5))[:, None]
    obs.append(G.make_object("EG_LeatherBelt", v, f, mat_leather, uvs=uv, colors=col, collection=coll, smooth=True))
    # modest bronze buckle at front-left
    a = 1.95
    K = np.array([rx * math.cos(a) * 0.98, cy + ry * math.sin(a) + 0.016, z + 0.002])
    # tangent & radial frame for buckle plane
    tang = np.array([-rx * math.sin(a), ry * math.cos(a), 0.0]); tang /= np.linalg.norm(tang)
    outn = np.array([math.cos(a) * 0.85, math.sin(a) * 0.85, 0.0]); outn /= np.linalg.norm(outn)
    upv = np.array([0.0, 0.0, 1.0])
    parts = []
    for (w, h, rad) in [(0.036, 0.028, 0.0058)]:
        lp = []
        for i in range(40):
            ang = 2 * math.pi * i / 40
            # rounded rectangle
            cx = math.copysign(abs(math.cos(ang)) ** 0.55, math.cos(ang)) * w
            cz = math.copysign(abs(math.sin(ang)) ** 0.55, math.sin(ang)) * h
            lp.append(K + tang * cx + upv * cz + outn * 0.010)
        v2, f2, uv2 = G.tube_mesh(np.array(lp), rad, sides=8, closed=True, cap=False, v_scale=9.0)
        c2 = np.ones((len(v2), 4), np.float32); c2[:, :3] = np.array([0.78, 0.72, 0.62])[None, :] * (0.72 + 0.30 * (G.wave_noise(v2, 20.0, 0.2) * 0.5 + 0.5))[:, None]
        parts.append((v2, f2, uv2, c2))
    # prong
    pr0 = K - tang * 0.028 + outn * 0.014; pr1 = K + tang * 0.032 + outn * 0.016
    v2, f2, uv2 = G.tube_mesh(np.array([pr0, (pr0 + pr1) / 2 + outn * 0.004, pr1]), np.array([0.0048, 0.0045, 0.0035]), sides=7, closed=False, cap=True, v_scale=9.0)
    c2 = np.ones((len(v2), 4), np.float32); c2[:, :3] = np.array([0.74, 0.68, 0.58])[None, :]
    parts.append((v2, f2, uv2, c2))
    v, f, uv, col = G.merge_meshes(parts)
    obs.append(G.make_object("EG_BeltBuckle_Bronze", v, f, mat_bronze, uvs=uv, colors=col, collection=coll, smooth=True))
    return obs


def build_box_harness(mat_leather, mat_bronze, coll, jpos):
    obs = []
    rings = []
    for sign, side in ((1.0, "R"), (-1.0, "L")):
        ctrl = np.array([
            [sign * 0.095, 0.200, 1.105],
            [sign * 0.105, 0.186, 1.215],
            [sign * 0.112, 0.170, 1.340],
            [sign * 0.118, 0.105, 1.455],
            [sign * 0.118, -0.010, 1.540],
            [sign * 0.118, -0.145, 1.480],
            [sign * 0.118, -0.205, 1.360],
            [sign * 0.112, -0.195, 1.230],
            [sign * 0.100, -0.165, 1.105],
        ])
        # Catmull-Rom resample
        def cr(P, n=90):
            P = np.asarray(P, float)
            Pe = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
            out = []
            segs = len(P) - 1
            for i in range(n):
                u = i / (n - 1) * segs
                k = min(int(u), segs - 1); t = u - k
                p0, p1, p2, p3 = Pe[k], Pe[k + 1], Pe[k + 2], Pe[k + 3]
                out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            return np.array(out)
        pts = cr(ctrl, 96)
        tang = np.gradient(pts, axis=0); tang = G.norm(tang)
        X = np.array([1.0, 0.0, 0.0])
        nr = G.norm(np.cross(tang, X[None, :]))
        # slight twist: add a little radial component at shoulders
        v, f, uv = G.strap_mesh(pts, nr, 0.022, 0.0062, sides=8, closed=False, v_scale=4.5)
        col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.76, 0.71, 0.64])[None, :] * (0.78 + 0.28 * (G.wave_noise(v, 11.0, 0.3 + sign) * 0.5 + 0.5))[:, None]
        obs.append(G.make_object(f"EG_BoxStrap_{side}", v, f, mat_leather, uvs=uv, colors=col, collection=coll, smooth=True))
        # back D-rings / attachment loops at two heights
        for k, zt in enumerate((1.345, 1.135)):
            idx = int(np.argmin(np.abs(pts[:, 2] - zt) + 1000 * (pts[:, 1] > -0.05)))
            C = pts[idx] + np.array([sign * 0.004, -0.024, 0.0])
            # D ring in roughly XZ plane, slightly tilted to follow back
            lp = []
            for i in range(36):
                ang = 2 * math.pi * i / 36
                dx = 0.028 * math.cos(ang)
                dz = 0.032 * math.sin(ang) + 0.010 * (1 - abs(math.sin(ang)))
                lp.append(C + np.array([dx + sign * 0.004 * math.sin(ang), 0.006 * math.sin(2 * ang), dz]))
            v2, f2, uv2 = G.tube_mesh(np.array(lp), 0.0058, sides=8, closed=True, cap=False, v_scale=8.0)
            c2 = np.ones((len(v2), 4), np.float32); c2[:, :3] = np.array([0.74, 0.68, 0.58])[None, :] * (0.70 + 0.32 * (G.wave_noise(v2, 18.0, 0.4 + k) * 0.5 + 0.5))[:, None]
            rings.append((v2, f2, uv2, c2))
            # leather tab holding ring
            ptab = np.array([C + np.array([0, 0.010, 0.040]), C + np.array([0, -0.008, 0.018]), C + np.array([0, -0.010, -0.005])])
            tn = np.tile([0.0, -1.0, 0.0], (3, 1))
            v3, f3, uv3 = G.strap_mesh(ptab, tn, 0.012, 0.0035, sides=6, closed=False, v_scale=8.0)
            c3 = np.ones((len(v3), 4), np.float32); c3[:, :3] = np.array([0.72, 0.67, 0.60])[None, :]
            obs.append(G.make_object(f"EG_BoxTab_{side}_{k}", v3, f3, mat_leather, uvs=uv3, colors=c3, collection=coll, smooth=True))
    if rings:
        v, f, uv, col = G.merge_meshes(rings)
        obs.append(G.make_object("EG_BoxMountRings_Bronze", v, f, mat_bronze, uvs=uv, colors=col, collection=coll, smooth=True))
    return obs


def build_fur_mantle(pelt_base, mat_fur, coll, jpos, body=None):
    halves = pelt_halves(pelt_base)
    if len(halves) < 2:
        raise RuntimeError("pelt halves not found")
    pelt_obs = []
    info = []
    for hi, (side_sign, d) in enumerate([(-1.0, halves[0]), (1.0, halves[1])]):
        p = d["pos"].copy()
        zmin, zmax = p[:, 2].min(), p[:, 2].max()
        # map skirt back half (waist -> hem) to mantle (shoulder -> lower back side drape)
        z_new = 1.055 + (p[:, 2] - zmin) / max(1e-6, zmax - zmin) * (1.515 - 1.055)
        x_abs = np.abs(p[:, 0])
        x_new = side_sign * (0.158 + x_abs * 0.70)
        y_new = p[:, 1] * 0.90 - 0.018
        q = np.stack([x_new, y_new, z_new], axis=1)
        # Shorten the outer drape above the elbow zone; keep long ragged drape at the back (box channel flanks).
        sidef = G.smoothstep(0.225, 0.30, np.abs(q[:, 0]))
        q[:, 2] = q[:, 2] + sidef * np.maximum(0.0, 1.315 - q[:, 2]) * 0.90
        # lumpy fur mass displacement along normals
        vn = G.vertex_normals(q, d["tri"])
        lump = 0.012 * G.wave_noise(q, 5.0, 0.4 + hi) + 0.006 * G.wave_noise(q, 11.0, 1.2 + hi) + 0.010
        q = q + vn * lump[:, None]
        q = push_out_of_body(q, body, clearance=0.030)
        uv = d["uv"] * 2.2 + np.array([0.17 + 0.31 * hi, 0.41])
        n = len(q)
        col = np.ones((n, 4), np.float32)
        noise = G.wave_noise(q, 6.0, 0.6 + hi) * 0.5 + 0.5
        dirt = np.clip(0.5 + 0.5 * G.wave_noise(q, 3.0, 2.0 + hi), 0, 1)
        base = np.array([0.62, 0.60, 0.56])
        col[:, :3] = np.clip(base[None, :] * (0.68 + 0.30 * noise[:, None]) * (0.74 + 0.24 * dirt[:, None]), 0, 1)
        ob = G.make_object(f"EG_Fur_Mantle_{'L' if side_sign < 0 else 'R'}", q, d["tri"], mat_fur, uvs=uv, colors=col, collection=coll, smooth=True)
        pelt_obs.append(ob)
        info.append((ob, q, d["tri"]))
    # fur collar roll around neck/shoulder base
    nseg = 84
    pts, nrm, rad = [], [], []
    for i in range(nseg):
        a = 2 * math.pi * i / nseg
        x = 0.158 * math.cos(a)
        y = -0.004 + 0.126 * math.sin(a)
        z = 1.498 + 0.016 * math.sin(a) - 0.010 * math.cos(2 * a)
        pts.append([x, y, z]); nrm.append([math.cos(a), math.sin(a), 0.0])
        rad.append(0.036 + 0.008 * math.sin(3 * a + 0.4) + 0.005 * math.sin(5 * a + 1.1))
    pts = np.array(pts); nrm = np.array(nrm); rad = np.array(rad)
    v, f, uv = G.tube_mesh(pts, rad, sides=12, closed=True, cap=False, v_scale=1.6)
    v = v + 0.005 * G.wave_noise(v, 9.0, 0.9)[:, None] * G.norm(v - np.array([0, 0, 1.50]))
    v = push_out_of_body(v, body, clearance=0.014)
    col = np.ones((len(v), 4), np.float32)
    col[:, :3] = np.clip(np.array([0.60, 0.58, 0.54])[None, :] * (0.66 + 0.30 * (G.wave_noise(v, 7.0, 1.7) * 0.5 + 0.5))[:, None], 0, 1)
    collar = G.make_object("EG_Fur_Collar", v, f, mat_fur, uvs=uv * np.array([1.2, 1.0]), colors=col, collection=coll, smooth=True)
    return pelt_obs, collar, info


def _tuft_clump(p0, n0, rng, L, W, d, colors, segs=4, curl=0.10):
    """3-column folded fur clump strip (ridge raised along n0) -> real shaggy silhouette + shaded depth."""
    side = np.cross(d, n0)
    if np.linalg.norm(side) < 1e-4:
        side = np.cross(d, np.array([1.0, 0.0, 0.0]))
    side = side / max(1e-9, np.linalg.norm(side))
    ridge = np.cross(side, d); ridge /= max(1e-9, np.linalg.norm(ridge))
    if np.dot(ridge, n0) < 0:
        ridge = -ridge
    c0, c1, c2 = [np.asarray(c, float) for c in colors]
    verts, uvs, cols = [], [], []
    phase = rng.uniform(0.0, 1.6)
    for k in range(segs + 1):
        s = k / segs
        center = p0 + d * (L * s) + np.array([0.0, 0.0, -0.22 * L * s * s]) + side * (curl * L * math.sin(2.2 * s + phase))
        hw = W * (1.0 - s) ** 0.85 + 0.0012
        l = center - side * hw
        r = center + side * hw
        m = center + ridge * (0.42 * hw * (1.0 - 0.45 * s))
        verts += [l, m, r]
        if s < 0.45:
            cc = c0 * (1 - s / 0.45) + c1 * (s / 0.45)
        else:
            cc = c1 * (1 - (s - 0.45) / 0.55) + c2 * ((s - 0.45) / 0.55)
        cc = cc * rng.uniform(0.90, 1.06)
        u0 = rng.uniform(0.0, 0.65)
        uvs += [[u0, s * 0.10], [u0 + 0.12, s * 0.10], [u0 + 0.24, s * 0.10]]
        cols += [np.r_[np.clip(cc * 0.92, 0, 1), 1.0], np.r_[np.clip(cc * 1.10, 0, 1), 1.0], np.r_[np.clip(cc * 0.92, 0, 1), 1.0]]
    faces = []
    for k in range(segs):
        a = k * 3; b = (k + 1) * 3
        faces.append((a, a + 1, b + 1, b))
        faces.append((a + 1, a + 2, b + 2, b + 1))
    return np.array(verts), faces, np.array(uvs), np.array(cols, np.float32)


TUFT_COLORS = ((0.22, 0.18, 0.14), (0.46, 0.39, 0.31), (0.82, 0.74, 0.62))


def build_fur_tufts(info, collar, mat_fur, coll):
    obs = []
    for hi, (ob, q, tri) in enumerate(info):
        pts, fn, _ = G.sample_surface(q, tri, 900, 900 + hi)
        outv = G.norm(pts - np.array([0.0, 0.0, 1.28]))
        flip = np.where(np.sum(fn * outv, axis=1, keepdims=True) >= 0, 1.0, -1.0)
        fn = fn * flip
        keep = (pts[:, 1] < 0.12) | (np.abs(pts[:, 0]) > 0.24)
        rng = np.random.default_rng(910 + hi)
        pts = pts[keep]; fn = fn[keep]
        if len(pts) > 480:
            sel = rng.choice(len(pts), 480, replace=False); pts = pts[sel]; fn = fn[sel]
        parts = []
        for i in range(len(pts)):
            p0 = pts[i] + fn[i] * 0.003
            L = rng.uniform(0.050, 0.105)
            W = rng.uniform(0.008, 0.016)
            d = G.norm(np.array([0.0, 0.0, -1.0]) + fn[i] * 0.32 + rng.normal(0, 0.26, 3))
            parts.append(_tuft_clump(p0, fn[i], rng, L, W, d, TUFT_COLORS, segs=4))
        # edge tufts along boundary loops (ragged bottom/front edges and torn holes)
        center = q.mean(0)
        loops = G.boundary_loops(tri, len(q))
        for lp in loops:
            qlp = q[lp]
            if len(lp) < 16 or qlp[:, 2].mean() > 1.45:
                continue
            cnt = min(64, len(lp))
            idxs = np.linspace(0, len(lp) - 1, cnt).astype(int)
            sgn = float(np.sign(qlp[:, 0].mean()))
            for idx in idxs:
                p0 = qlp[idx].copy()
                nr = p0 - center; nr /= max(1e-9, np.linalg.norm(nr))
                bias = np.array([0.15 * sgn, -0.12, -1.0])
                d = G.norm(bias * 0.75 + nr * 0.45 + rng.normal(0, 0.25, 3))
                L = rng.uniform(0.065, 0.125); W = rng.uniform(0.008, 0.015)
                parts.append(_tuft_clump(p0 + nr * 0.003, nr, rng, L, W, d, TUFT_COLORS, segs=4))
        v, f, uv, col = G.merge_meshes(parts)
        obs.append(G.make_object(f"EG_Fur_Tufts_{'L' if hi == 0 else 'R'}", v, f, mat_fur, uvs=uv, colors=col, collection=coll, smooth=True))
    # collar tufts
    cme = collar.data
    cverts = np.array([v.co[:] for v in cme.vertices], float)
    rng = np.random.default_rng(950)
    sel = rng.choice(len(cverts), 240, replace=False)
    pts = cverts[sel]; nr = G.norm(pts - np.array([0, 0.0, 1.50]))
    parts = []
    for i in range(len(pts)):
        p0 = pts[i] + nr[i] * 0.003
        L = rng.uniform(0.050, 0.095); W = rng.uniform(0.007, 0.014)
        d = G.norm(np.array([0.0, 0.0, -1.0]) + nr[i] * 0.45 + rng.normal(0, 0.25, 3))
        parts.append(_tuft_clump(p0, nr[i], rng, L, W, d, TUFT_COLORS, segs=4))
    v, f, uv, col = G.merge_meshes(parts)
    obs.append(G.make_object("EG_Fur_Tufts_Collar", v, f, mat_fur, uvs=uv, colors=col, collection=coll, smooth=True))
    return obs


def build_trims_and_rags(robe_d, skirt_objs, sleeve_info, mat_hemp, coll):
    """Overlock-style hem cords, collar trim, repair stitches and ragged thread strips."""
    trim_parts = []
    rag_parts = []
    # 1) outer robe collar/neck boundary trim + lapel edge trim
    p = robe_d["pos"]; tri = robe_d["tri"]
    loops = G.boundary_loops(tri, len(p))
    loops_sorted = sorted(loops, key=len, reverse=True)
    used = 0
    for lp in loops_sorted:
        q = p[lp]
        c = q.mean(0)
        # neck/collar loops: high z near neck
        if c[2] > 1.50 and abs(c[0]) < 0.13 and len(lp) >= 24 and used < 2:
            pts = q.copy()
            # offset slightly up/out from centroid
            ctr = q.mean(0)
            pts += 0.004 * G.norm(pts - ctr)
            v, f, uv = G.tube_mesh(pts, 0.0038, sides=6, closed=True, cap=False, v_scale=14.0)
            col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.76, 0.70, 0.60])[None, :] * (0.85 + 0.18 * (G.wave_noise(v, 22.0, 0.3) * 0.5 + 0.5))[:, None]
            trim_parts.append((v, f, uv, col)); used += 1
    # 2) skirt hem cords & rag tendrils
    for si, (ob, p, tri) in enumerate(skirt_objs):
        loops = G.boundary_loops(tri, len(p))
        for lp in sorted(loops, key=len, reverse=True)[:4]:
            q = p[lp]
            if q[:, 2].mean() > 0.62 or len(lp) < 16:
                continue
            ctr = q.mean(0)
            # hem cord just inside/above the torn edge
            pts = q + np.array([0, 0, 0.018]) + 0.006 * G.norm(np.stack([q[:, 0] - ctr[0], q[:, 1] - ctr[1], np.zeros(len(q))], axis=1))
            v, f, uv = G.tube_mesh(pts, 0.0030, sides=5, closed=True, cap=False, v_scale=15.0)
            col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.62, 0.53, 0.42])[None, :] * (0.82 + 0.20 * (G.wave_noise(v, 21.0, 0.5 + si) * 0.5 + 0.5))[:, None]
            trim_parts.append((v, f, uv, col))
            # rag tendrils hanging from bottom boundary
            rng = np.random.default_rng(700 + si * 17 + len(lp))
            step = max(1, len(lp) // 26)
            for j in range(0, len(lp), step):
                if rng.random() < 0.22:
                    continue
                p0 = q[j].copy()
                ln = rng.uniform(0.025, 0.085)
                w = rng.uniform(0.003, 0.007)
                d = np.array([rng.normal(0, 0.18), rng.normal(0, 0.18), -1.0]); d /= np.linalg.norm(d)
                side = np.array([1.0, 0.0, 0.0]) if abs(d[0]) < 0.7 else np.array([0.0, 1.0, 0.0])
                side = np.cross(d, side); side /= max(1e-6, np.linalg.norm(side))
                rv, ruv, rc = [], [], []
                for k in range(4):
                    s = k / 3.0
                    pp = p0 + d * ln * s + np.array([0, 0.012 * math.sin(s * 2.0 + j), -0.008 * s * s])
                    ww = w * (1 - s * 0.85)
                    rv.append(pp - side * ww); rv.append(pp + side * ww)
                    ruv += [[0.0, s * 0.2], [1.0, s * 0.2]]
                    cc = np.array([0.34, 0.26, 0.185]) * (0.85 + 0.25 * s) * rng.uniform(0.85, 1.1)
                    rc += [np.r_[cc, 1.0], np.r_[cc, 1.0]]
                rf = [(0, 1, 3, 2), (2, 3, 5, 4), (4, 5, 7, 6)]
                rag_parts.append((np.array(rv), rf, np.array(ruv), np.array(rc, np.float32)))
    # 3) decorative repair stitches on front tab (sec0)
    # simple short slanted cords near z~0.62, y front
    rng = np.random.default_rng(811)
    for k in range(7):
        x0 = -0.012 + 0.004 * k
        z0 = 0.585 + 0.004 * k
        pts = np.array([[x0, 0.188 + 0.002 * math.sin(k), z0], [x0 + 0.030, 0.190, z0 + 0.018]])
        v, f, uv = G.tube_mesh(pts, 0.0024, sides=5, closed=False, cap=True, v_scale=15.0)
        col = np.ones((len(v), 4), np.float32); col[:, :3] = np.array([0.78, 0.72, 0.60])[None, :]
        trim_parts.append((v, f, uv, col))
    if trim_parts:
        v, f, uv, col = G.merge_meshes(trim_parts)
        trim = G.make_object("EG_Trim_Cords", v, f, mat_hemp, uvs=uv, colors=col, collection=coll, smooth=True)
    else:
        trim = None
    if rag_parts:
        v, f, uv, col = G.merge_meshes(rag_parts)
        rag = G.make_object("EG_RagTendrils", v, f, mat_hemp, uvs=uv, colors=col, collection=coll, smooth=True)
    else:
        rag = None
    return trim, rag


def import_sword(mat_bronze, mat_wood, mat_leather, coll, jpos):
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(SWORD_GLB))
    imp_obs = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"]
    if not imp_obs:
        raise RuntimeError("Bo_BronzeSword.glb import produced no mesh")
    obs = imp_obs[0]
    me = obs.data
    mw = obs.matrix_world.copy()
    V = np.array([(mw @ v.co)[:] for v in me.vertices], float)
    # normalize to origin: x center 0.62, z min 0.824
    V[:, 0] -= 0.62; V[:, 2] -= 0.824
    tris = []
    for p in me.polygons:
        vs = list(p.vertices)
        if len(vs) == 3:
            tris.append(vs)
        elif len(vs) == 4:
            tris.extend([(vs[0], vs[1], vs[2]), (vs[0], vs[2], vs[3])])
    tris = np.array(tris, np.int32)
    # delete imported object(s)
    for o in imp_obs:
        bpy.data.objects.remove(o, do_unlink=True)
    roots = G.triangle_components(tris, len(V))
    tcomp = roots[tris[:, 0]]
    comps = []
    for r in np.unique(tcomp):
        m = roots == r
        p = V[m]
        comps.append({"root": int(r), "n": int(m.sum()), "zmin": float(p[:, 2].min()), "zmax": float(p[:, 2].max()), "xmin": float(p[:, 0].min()), "xmax": float(p[:, 0].max())})
    print("sword comps", [(c["n"], round(c["zmin"], 3), round(c["zmax"], 3)) for c in sorted(comps, key=lambda c: -c["n"])[:10]])
    blade_mask = np.zeros(len(tris), bool); guard_mask = np.zeros(len(tris), bool); grip_mask = np.zeros(len(tris), bool); pommel_mask = np.zeros(len(tris), bool)
    for c in comps:
        m = roots == c["root"]
        tm = (tcomp == c["root"])
        if c["zmax"] > 0.46 and c["zmax"] - c["zmin"] > 0.25:
            blade_mask |= tm
        elif c["zmin"] > 0.13 and c["zmax"] < 0.22 and c["n"] > 100:
            guard_mask |= tm
        elif c["zmin"] > 0.03 and c["zmax"] < 0.17 and c["n"] > 80:
            grip_mask |= tm
        else:
            pommel_mask |= tm
    def mk(name, mask, mat, widen=1.0, thick=1.0):
        tri = tris[mask]
        used = np.unique(tri); remap = -np.ones(len(V), np.int64); remap[used] = np.arange(len(used))
        q = V[used].copy(); q[:, 0] *= widen; q[:, 1] *= thick
        t = remap[tri].astype(np.int32)
        # UVs: per-vertex cylindrical/planar
        if name == "Grip":
            ang = np.arctan2(q[:, 1], q[:, 0]) / (2 * math.pi) + 0.5
            uv = np.stack([ang * 1.2, q[:, 2] * 9.0], axis=1)
        else:
            uv = np.stack([q[:, 0] * 7.0 + 0.5, q[:, 2] * 5.0 + q[:, 1] * 3.0], axis=1)
        col = np.ones((len(q), 4), np.float32); col[:, :3] = np.array([1.0, 0.96, 0.90])[None, :]
        if mat is mat_wood:
            col[:, :3] = np.array([0.86, 0.82, 0.76])[None, :]
        return q, t, uv, col
    q_blade, t_blade, uv_blade, c_blade = mk("Blade", blade_mask, mat_bronze, widen=1.30, thick=1.15)
    q_guard, t_guard, uv_guard, c_guard = mk("Guard", guard_mask, mat_bronze)
    q_grip, t_grip, uv_grip, c_grip = mk("Grip", grip_mask, mat_wood)
    q_pom, t_pom, uv_pom, c_pom = mk("Pommel", pommel_mask, mat_bronze)
    # merge bronze parts
    qb, fb, uvb, cb = G.merge_meshes([(q_blade, t_blade.tolist(), uv_blade, c_blade), (q_guard, t_guard.tolist(), uv_guard, c_guard), (q_pom, t_pom.tolist(), uv_pom, c_pom)])
    # --- pose transform: left hip / back-left, blade pointing down-back, hilt up-front ---
    P_hilt = np.array([-0.415, 0.095, 1.085])
    d = np.array([-0.02, -0.58, -0.815]); d = d / np.linalg.norm(d)
    Yax = np.array([-1.0, 0.0, 0.0])  # blade flat faces outward left
    Zax = d
    Xax = np.cross(Yax, Zax); Xax /= np.linalg.norm(Xax)
    Yax = np.cross(Zax, Xax)
    R = np.stack([Xax, Yax, Zax], axis=1)

    def pose(v):
        return P_hilt[None, :] + (v @ R.T)

    bare_coll = bpy.data.collections.get("PROP_SWORD_BARE")
    if bare_coll is None:
        bare_coll = bpy.data.collections.new("PROP_SWORD_BARE")
        bpy.context.scene.collection.children.link(bare_coll)
    # bare prop copies (local sword coords)
    G.make_object("PROP_Wenwang_BronzeSword_Bare_Bronze", qb, fb, mat_bronze, uvs=uvb, colors=cb, collection=bare_coll, smooth=True)
    G.make_object("PROP_Wenwang_BronzeSword_Bare_Grip", q_grip, t_grip, mat_wood, uvs=uv_grip, colors=c_grip, collection=bare_coll, smooth=True)
    # grip cord helix in local coords
    m = 90
    pts = []
    for i in range(m):
        s = i / (m - 1)
        ang = 2 * math.pi * 6.5 * s
        pts.append([0.0205 * math.cos(ang), 0.0175 * math.sin(ang), 0.050 + 0.106 * s])
    v_c, f_c, uv_c = G.tube_mesh(np.array(pts), 0.0034, sides=6, closed=False, cap=True, v_scale=14.0)
    col_c = np.ones((len(v_c), 4), np.float32); col_c[:, :3] = np.array([0.78, 0.74, 0.68])[None, :]
    G.make_object("PROP_Wenwang_BronzeSword_Bare_Wrap", v_c, f_c, mat_leather, uvs=uv_c, colors=col_c, collection=bare_coll, smooth=True)
    bare_coll.hide_render = True
    bare_coll.hide_viewport = True

    # posed garment-attached parts
    ob_b = G.make_object("EG_Sword_Bronze", pose(qb), fb, mat_bronze, uvs=uvb, colors=cb, collection=coll, smooth=True)
    ob_g = G.make_object("EG_Sword_Grip", pose(q_grip), t_grip, mat_wood, uvs=uv_grip, colors=c_grip, collection=coll, smooth=True)
    ob_w = G.make_object("EG_Sword_Wrap", pose(v_c), f_c, mat_leather, uvs=uv_c, colors=col_c, collection=coll, smooth=True)
    # suspension loops + hanger straps
    parts = []
    for k, zc in enumerate((0.245, 0.385)):
        lp = []
        for i in range(28):
            ang = 2 * math.pi * i / 28
            # ellipse around blade cross-section at zc (blade x half ~0.041, y half ~0.011)
            lp.append([0.050 * math.cos(ang), 0.016 * math.sin(ang), zc])
        lp = np.array(lp)
        v, f, uv = G.tube_mesh(lp, 0.0055, sides=7, closed=True, cap=False, v_scale=9.0)
        cc = np.ones((len(v), 4), np.float32); cc[:, :3] = np.array([0.74, 0.69, 0.62])[None, :]
        parts.append((pose(v), f, uv, cc))
        # hanger strap from loop top to belt point (world)
        p0 = pose(np.array([[0.0, -0.018, zc]]))[0]
        p1 = np.array([-0.300, 0.02 - 0.09 * k, 1.090])
        mid = (p0 + p1) / 2 + np.array([-0.015, 0.0, 0.0])
        pts = np.array([p0, mid, p1])
        # resample 8 pts
        tt = np.linspace(0, 1, 9)[:, None]
        pts = (1 - tt) ** 2 * p0 + 2 * (1 - tt) * tt * mid + tt ** 2 * p1
        nr = np.tile(np.array([-1.0, 0.0, 0.0]), (len(pts), 1))
        v, f, uv = G.strap_mesh(pts, nr, 0.014, 0.0035, sides=6, closed=False, v_scale=8.0)
        cc = np.ones((len(v), 4), np.float32); cc[:, :3] = np.array([0.76, 0.71, 0.64])[None, :]
        parts.append((v, f, uv, cc))
    v, f, uv, cc = G.merge_meshes(parts)
    ob_l = G.make_object("EG_Sword_Hangers", v, f, mat_leather, uvs=uv, colors=cc, collection=coll, smooth=True)
    return [ob_b, ob_g, ob_w, ob_l]


# ============================================================================ weights
def weight_specs(jnames):
    idx = {n: i for i, n in enumerate(jnames)}

    def dense_to_wj(d):
        items = sorted([(idx[k], v) for k, v in d.items() if v > 1e-6], key=lambda kv: -kv[1])[:4]
        s = sum(v for _, v in items) or 1.0
        wj = np.zeros(4, np.int32); ww = np.zeros(4, float)
        for t, (j, w) in enumerate(items):
            wj[t] = j; ww[t] = w / s
        return wj, ww

    def fn_skirt(verts, base_wj, base_ww):
        n = len(verts); wj = np.zeros((n, 4), np.int32); ww = np.zeros((n, 4), float)
        for i, (x, y, z) in enumerate(verts):
            t = float(G.smoothstep(1.0, 0.42, z))
            t2 = float(G.smoothstep(0.62, 0.30, z))
            side = float(np.clip(0.5 + x / 0.14, 0.0, 1.0))
            w_p = 1.0 - 0.64 * t
            w_th = 0.64 * t - 0.16 * t2
            w_ca = 0.16 * t2
            d = {"pelvis": w_p, "thigh_r": w_th * side, "thigh_l": w_th * (1 - side),
                 "calf_r": w_ca * side, "calf_l": w_ca * (1 - side)}
            cj, cw = dense_to_wj(d)
            # blend 82% custom + 18% body transfer
            acc = {}
            for j, w in zip(cj, cw):
                acc[int(j)] = acc.get(int(j), 0.0) + 0.82 * w
            for j, w in zip(base_wj[i], base_ww[i]):
                if w > 1e-5:
                    acc[int(j)] = acc.get(int(j), 0.0) + 0.18 * float(w)
            items = sorted(acc.items(), key=lambda kv: -kv[1])[:4]; s = sum(v for _, v in items) or 1.0
            for k, (j, w) in enumerate(items):
                wj[i, k] = j; ww[i, k] = w / s
        return wj, ww

    def fn_fur(verts, base_wj, base_ww):
        n = len(verts); wj = np.zeros((n, 4), np.int32); ww = np.zeros((n, 4), float)
        for i, (x, y, z) in enumerate(verts):
            side = "r" if x >= 0 else "l"
            # piecewise weights over z knots
            zk = [1.04, 1.20, 1.34, 1.46, 1.54]
            keys = ["spine_02", "spine_03", "spine_04", "spine_05", f"clavicle_{side}", f"upperarm_{side}"]
            table = {
                "spine_02": [0.30, 0.12, 0.0, 0.0, 0.0],
                "spine_03": [0.45, 0.38, 0.16, 0.0, 0.0],
                "spine_04": [0.25, 0.42, 0.48, 0.30, 0.14],
                "spine_05": [0.0, 0.08, 0.24, 0.44, 0.44],
                f"clavicle_{side}": [0.0, 0.0, 0.08, 0.18, 0.24],
                f"upperarm_{side}": [0.0, 0.0, 0.04, 0.08, 0.18],
            }
            d = {k: float(np.interp(z, zk, table[k])) for k in keys}
            cj, cw = dense_to_wj(d)
            for k in range(4):
                wj[i, k] = cj[k]; ww[i, k] = cw[k]
        return wj, ww

    def fn_collar(verts, base_wj, base_ww):
        n = len(verts); wj = np.zeros((n, 4), np.int32); ww = np.zeros((n, 4), float)
        for i, (x, y, z) in enumerate(verts):
            side = "r" if x >= 0 else "l"
            d = {"spine_05": 0.46, "neck_01": 0.20, f"clavicle_{side}": 0.22, f"upperarm_{side}": 0.12}
            cj, cw = dense_to_wj(d)
            wj[i] = cj; ww[i] = cw
        return wj, ww

    def fn_belt(verts, base_wj, base_ww):
        n = len(verts); wj = np.zeros((n, 4), np.int32); ww = np.zeros((n, 4), float)
        for i, (x, y, z) in enumerate(verts):
            t = float(G.smoothstep(1.02, 0.80, z))  # 0 at belt, 1 at tail bottom
            d = {"pelvis": 0.25 + 0.35 * t, "spine_01": 0.45 - 0.10 * t, "spine_02": 0.30 - 0.25 * t}
            cj, cw = dense_to_wj(d)
            wj[i] = cj; ww[i] = cw
        return wj, ww

    def fn_sword(verts, base_wj, base_ww):
        n = len(verts); wj = np.zeros((n, 4), np.int32); ww = np.zeros((n, 4), float)
        d = {"pelvis": 0.65, "spine_01": 0.35}
        cj, cw = dense_to_wj(d)
        wj[:] = cj; ww[:] = cw
        return wj, ww

    return fn_skirt, fn_fur, fn_collar, fn_belt, fn_sword


# ============================================================================ export
def export_fbx(garment_objs, rig, coll):
    bpy.ops.object.select_all(action="DESELECT")
    # join export copy
    dups = []
    for o in garment_objs:
        d = o.copy(); d.data = o.data.copy()
        coll.objects.link(d)
        d.select_set(True)
        dups.append(d)
    bpy.context.view_layer.objects.active = dups[0]
    bpy.ops.object.join()
    joined = bpy.context.object
    joined.name = "SK_Wenwang_ElderGarments"
    joined.data.name = "SK_Wenwang_ElderGarments"
    # ensure armature modifier present (from active dup)
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True); rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    # Blender build uses the DNA/proxy model convention (-X left, +Y front); the real UE MetaHuman
    # Body skeleton is rotated 180 deg around Z relative to that convention. Rotate rig + garment
    # children together for FBX export so the imported UE skeleton rest pose matches the Body skeleton
    # (otherwise LeaderPose/animations twist and collapse the garment).
    rig_prev_world = rig.matrix_world.copy()
    rig.matrix_world = Matrix.Rotation(math.pi, 4, "Z") @ rig.matrix_world
    bpy.context.view_layer.update()
    FBX_OUT.parent.mkdir(parents=True, exist_ok=True)
    kwargs = dict(filepath=str(FBX_OUT), use_selection=True, object_types={"ARMATURE", "MESH"},
                  use_armature_deform_only=True, add_leaf_bones=False, bake_anim=False,
                  mesh_smooth_type="FACE", use_mesh_modifiers=False, path_mode="RELATIVE",
                  embed_textures=False, use_custom_props=True,
                  axis_forward="-Y", axis_up="Z", apply_scale_options="FBX_SCALE_ALL",
                  apply_unit_scale=True, bake_space_transform=False, use_space_transform=True)
    # Blender 5.x FBX operator: colours option
    try:
        bpy.ops.export_scene.fbx(**kwargs, colors_type="LINEAR", prioritize_active_color=True)
    except TypeError:
        try:
            bpy.ops.export_scene.fbx(**kwargs, colors_type="LINEAR")
        except TypeError:
            bpy.ops.export_scene.fbx(**kwargs)
    info = {"joined_vertices": len(joined.data.vertices), "joined_polygons": len(joined.data.polygons),
            "materials": [m.name if m else None for m in joined.data.materials],
            "export_rotated_z_180_for_ue_body_alignment": True}
    rig.matrix_world = rig_prev_world
    bpy.context.view_layer.update()
    bpy.data.objects.remove(joined, do_unlink=True)
    return info


# ============================================================================ main
def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    def new_coll(name):
        c = bpy.data.collections.new(name); scene.collection.children.link(c); return c
    C_GAR = new_coll("GARMENT"); C_PREV = new_coll("PREVIEW_BODY"); C_RIG = new_coll("RIG"); C_ENV = new_coll("PREVIEW_ENV")
    body, jnames, jmats, jparent, jpos, guard = load_data()
    rig = build_armature(jnames, jmats, jparent, C_RIG)
    body_ob = build_body(body, rig, C_PREV, jnames)

    mat_hemp = G.make_material("M_Elder_Hemp", "Hemp", 1.15)
    mat_fur = G.make_material("M_Elder_FurPelt", "Fur", 1.35)
    mat_leather = G.make_material("M_Elder_Leather", "Leather", 1.2)
    mat_rope = G.make_material("M_Elder_Rope", "Rope", 1.15)
    mat_bronze = G.make_material("M_Elder_Bronze", "Bronze", 1.0)
    mat_wood = G.make_material("M_Elder_Wood", "Wood", 1.0)

    parts = {}  # name -> {"ob":obj, "wmode":..., "parent":..., "extra":...}

    def add(ob, wmode="body", parent=None, fn=None):
        if ob is None or len(ob.data.vertices) == 0:
            if ob is not None:
                print("skip empty object", ob.name)
                bpy.data.objects.remove(ob, do_unlink=True)
            return None
        parts[ob.name] = {"ob": ob, "wmode": wmode, "parent": parent, "fn": fn}
        return ob

    # ---------------- upper robe, inner layers, backfill
    robe_ob, robe_d = build_robe_upper(guard[3], mat_hemp, C_GAR, jnames, body=body)
    add(robe_ob, "body")
    chest, collar = build_inner_collar_and_chest(body, mat_hemp, C_GAR, jpos)
    add(chest, "body"); add(collar, "body")
    backfill = build_backfill(body, mat_hemp, C_GAR)
    add(backfill, "body")

    # ---------------- sleeves + wraps
    sleeve_info, cuff_rags = build_sleeve_extensions(robe_d, mat_hemp, C_GAR, jpos, jnames, body=body)
    for side in ("R", "L"):
        ob, lp, V0, C0, axis, L, u, v = sleeve_info[side]
        add(ob, "body")
        if cuff_rags.get(side):
            vv, ff, uu, cc = G.merge_meshes(cuff_rags[side])
            rag_ob = G.make_object(f"EG_Rag_Cuff_{side}", vv, ff, mat_hemp, uvs=uu, colors=cc, collection=C_GAR, smooth=True)
            add(rag_ob, "nearest", parent=f"EG_Sleeve_{side}_Ext")
    for w in build_arm_wraps(sleeve_info, mat_hemp, mat_leather, C_GAR, jpos, body=body):
        add(w, "body")

    # ---------------- skirts
    p0 = modify_skirt(guard[0], seed=0.7, lengthen=0.060, flare=0.14)
    p0 = push_out_of_body(p0, body, clearance=0.012)
    sk0, sk0_p, sk0_t = build_skirt(guard[0], p0, mat_hemp, C_GAR, "EG_Skirt_Outer", jnames, seed=1,
                                    tears=[(1.25, 0.10, 0.085), (4.25, 0.08, 0.06), (2.85, 0.07, 0.05)], color=(0.292, 0.217, 0.148))
    add(sk0, "skirt")
    p1 = modify_skirt(guard[1], seed=2.1, lengthen=0.050, flare=0.15)
    p1 = push_out_of_body(p1, body, clearance=0.012)
    sk1, sk1_p, sk1_t = build_skirt(guard[1], p1, mat_hemp, C_GAR, "EG_Skirt_SidePanels", jnames, seed=2,
                                    tears=[(0.65, 0.08, 0.065), (3.55, 0.09, 0.075)], color=(0.34, 0.26, 0.183))
    add(sk1, "skirt")

    # ---------------- trousers + boots + leg wraps
    pants, boots = build_pants_boots(guard[2], body, mat_hemp, mat_leather, C_GAR, jnames)
    add(pants, "body"); add(boots, "body")
    footcov = build_foot_covers(body, mat_leather, C_GAR)
    add(footcov, "body")
    for w in build_leg_wraps(jpos, mat_hemp, mat_leather, C_GAR, body=body):
        add(w, "body")

    # ---------------- sash, rope belt, leather belt, harness
    sash = build_sash(guard[5], mat_hemp, C_GAR, body=body); add(sash, "sash")
    rope = build_rope_belt(mat_rope, C_GAR, jpos); add(rope, "belt")
    for o in build_leather_belt_and_buckle(mat_leather, mat_bronze, C_GAR, jpos):
        add(o, "belt")
    for o in build_box_harness(mat_leather, mat_bronze, C_GAR, jpos):
        add(o, "body")

    # ---------------- fur mantle + tufts
    pelt_obs, fur_collar, pelt_info = build_fur_mantle(guard[0], mat_fur, C_GAR, jpos, body=body)
    for i, ob in enumerate(pelt_obs):
        add(ob, "fur")
    add(fur_collar, "collar")
    tufts = build_fur_tufts(pelt_info, fur_collar, mat_fur, C_GAR)
    for i, ob in enumerate(tufts):
        if "Collar" in ob.name:
            add(ob, "nearest", parent="EG_Fur_Collar")
        else:
            add(ob, "nearest", parent=ob.name.replace("Tufts", "Mantle"))

    # ---------------- trims & rags
    trim, rag = build_trims_and_rags(robe_d, [(sk0, sk0_p, sk0_t), (sk1, sk1_p, sk1_t)], sleeve_info, mat_hemp, C_GAR)
    if trim is not None:
        add(trim, "nearest", parent="EG_Robe_Upper")
    if rag is not None:
        add(rag, "nearest", parent="EG_Skirt_Outer")

    # ---------------- sword
    for ob in import_sword(mat_bronze, mat_wood, mat_leather, C_GAR, jpos):
        add(ob, "sword" if "Sword" in ob.name and "Hangers" not in ob.name else "belt")

    # ---------------- compute weights in dependency order
    fn_skirt, fn_fur, fn_collar, fn_belt, fn_sword = weight_specs(jnames)
    bpos = body["positions"].astype(np.float64)
    bwj = body["weights_j"][:, :4].astype(np.int32); bww = body["weights_w"][:, :4].astype(np.float64)
    bwj, bww = G.normalize_weights(bwj, bww)
    weights = {}
    pending = dict(parts)
    passes = 0
    while pending:
        passes += 1
        if passes > 8:
            raise RuntimeError("weight dependency cycle: " + ",".join(pending.keys()))
        progress = False
        for name in list(pending.keys()):
            rec = pending[name]; ob = rec["ob"]
            n = len(ob.data.vertices)
            verts = np.array([v.co[:] for v in ob.data.vertices], float)
            mode = rec["wmode"]
            if mode == "body":
                wj, ww = G.body_transfer_weights(verts, bpos, bwj, bww, k=4)
            elif mode == "sash":
                wj0, ww0 = G.body_transfer_weights(verts, bpos, bwj, bww, k=4)
                wj1, ww1 = fn_belt(verts, wj0, ww0)
                wj, ww = G.blend_weights(wj0, ww0, wj1, ww1, 0.55)
            elif mode == "skirt":
                wj0, ww0 = G.body_transfer_weights(verts, bpos, bwj, bww, k=4)
                wj, ww = fn_skirt(verts, wj0, ww0)
            elif mode == "fur":
                wj, ww = fn_fur(verts, None, None)
            elif mode == "collar":
                wj, ww = fn_collar(verts, None, None)
            elif mode == "belt":
                wj, ww = fn_belt(verts, None, None)
            elif mode == "sword":
                wj, ww = fn_sword(verts, None, None)
            elif mode == "nearest":
                par = rec["parent"]
                if par not in weights:
                    continue
                pwj, pww, pverts = weights[par]
                wj, ww = G.nearest_parent_weights(verts, pverts, pwj, pww, k=2)
            else:
                raise RuntimeError("unknown weight mode " + mode)
            wj, ww = G.normalize_weights(wj, ww)
            G.apply_weights(ob, rig, wj, ww, jnames)
            weights[name] = (wj, ww, verts)
            del pending[name]
            progress = True
        if not progress:
            raise RuntimeError("cannot resolve weights: " + ",".join(pending.keys()))

    # ---------------- preview environment (ground, lights, camera)
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 24; scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"; scene.render.threads = 4
    scene.render.resolution_x = 720; scene.render.resolution_y = 960
    scene.view_settings.view_transform = "AgX"; scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("EG_World"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.032, 0.036, 0.045, 1); bg.inputs[1].default_value = 0.32
    scene.view_settings.exposure = -0.15
    # ground plane
    gm = bpy.data.materials.new("M_Preview_Ground"); gm.use_nodes = True
    gb = gm.node_tree.nodes["Principled BSDF"]; gb.inputs["Base Color"].default_value = (0.045, 0.042, 0.038, 1); gb.inputs["Roughness"].default_value = 0.92
    me = bpy.data.meshes.new("PREVIEW_Ground"); me.from_pydata([(-4, -4, -0.003), (4, -4, -0.003), (4, 4, -0.003), (-4, 4, -0.003)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new("PREVIEW_Ground", me); C_ENV.objects.link(ground); me.materials.append(gm)

    def add_light(name, loc, energy, size, color, target=(0, 0, 1.0)):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
        lo = bpy.data.objects.new(name, ld); C_ENV.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector(target) - lo.location).to_track_quat("-Z", "Y").to_euler()
        return lo
    add_light("PREVIEW_Key", (2.4, 3.2, 3.0), 290, 2.2, (1.0, 0.90, 0.78))
    add_light("PREVIEW_Fill", (-2.8, 2.0, 2.1), 90, 2.8, (0.72, 0.82, 1.0))
    add_light("PREVIEW_Rim", (0.8, -3.0, 2.8), 240, 1.6, (1.0, 0.82, 0.62))
    cam_d = bpy.data.cameras.new("PREVIEW_Cam"); cam_d.lens = 62
    cam = bpy.data.objects.new("PREVIEW_Cam", cam_d); C_ENV.objects.link(cam); scene.camera = cam
    cam.location = Vector((0.0, 4.2, 1.05)); cam.rotation_euler = (Vector((0, 0, 0.95)) - cam.location).to_track_quat("-Z", "Y").to_euler()

    # ---------------- save blend
    BLEND_OUT.parent.mkdir(parents=True, exist_ok=True)
    # make image paths relative to the blend
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT), relative_remap=True)
    print("SAVED BLEND", BLEND_OUT)

    # ---------------- export FBX
    garment_objs = [parts[n]["ob"] for n in parts]
    export_info = export_fbx(garment_objs, rig, C_GAR)
    print("EXPORTED FBX", FBX_OUT, export_info)

    # ---------------- report
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "elapsed_s": round(time.time() - t0, 1),
           "body_proxy": "m_tal_nrw.dna (official MetaHuman male tall normal-weight, 342 bones)",
           "parts": [], "fbx": export_info, "fbx_bytes": FBX_OUT.stat().st_size if FBX_OUT.exists() else 0}
    total_v = total_t = 0
    for name, rec in parts.items():
        ob = rec["ob"]; me = ob.data
        me.calc_loop_triangles()
        nt = len(me.loop_triangles); nv = len(me.vertices)
        total_v += nv; total_t += nt
        rep["parts"].append({"name": name, "verts": nv, "tris": nt, "materials": [m.name if m else None for m in me.materials]})
    rep["total_parts"] = len(parts); rep["total_verts"] = total_v; rep["total_tris"] = total_t
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print("DONE total parts", len(parts), "verts", total_v, "tris", total_t, "elapsed", rep["elapsed_s"])


if __name__ == "__main__":
    main()
