#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared geometry / material / weighting helpers for ElderGarments (Blender 5.2, headless)."""
from __future__ import annotations

import math
import pathlib
from typing import Callable, List, Optional, Sequence, Tuple

import bpy
import numpy as np
from mathutils import Vector, kdtree

STAGE = pathlib.Path(__file__).resolve().parent.parent
TEX = STAGE / "Assets" / "Textures"


# ----------------------------------------------------------------------------- math helpers
def smoothstep(a: float, b: float, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def norm(v, axis=-1):
    v = np.asarray(v, dtype=np.float64)
    return v / np.maximum(1e-12, np.linalg.norm(v, axis=axis, keepdims=True))


_WAVES = [
    (2.1, 1.3, 0.7, 0.3), (-1.2, 2.7, 0.9, 1.7), (0.6, -2.2, 2.8, 4.1),
    (3.7, 0.4, -1.9, 2.6), (-2.9, -1.8, 1.1, 5.2), (1.7, 3.3, -2.4, 0.9),
]


def wave_noise(p, freq: float = 1.0, phase: float = 0.0) -> np.ndarray:
    """Smooth deterministic pseudo-noise in roughly [-1,1]."""
    p = np.asarray(p, dtype=np.float64)
    out = np.zeros(len(p), dtype=np.float64)
    for kx, ky, kz, ph in _WAVES:
        out += np.sin(freq * (p[:, 0] * kx + p[:, 1] * ky + p[:, 2] * kz) + ph + phase)
    return out / len(_WAVES) * 1.8


def rbf_fit(src, dst, sigma: float = 0.17, reg: float = 2e-5):
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    d2 = ((src[:, None, :] - src[None, :, :]) ** 2).sum(-1)
    phi = np.exp(-d2 / (2 * sigma * sigma))
    pmat = np.hstack([np.ones((len(src), 1)), src])
    amat = np.zeros((len(src) + 4, len(src) + 4))
    amat[:len(src), :len(src)] = phi + reg * np.eye(len(src))
    amat[:len(src), len(src):] = pmat
    amat[len(src):, :len(src)] = pmat.T
    disp = dst - src
    bmat = np.vstack([disp, np.zeros((4, 3))])
    sol = np.linalg.solve(amat, bmat)
    c, a = sol[:len(src)], sol[len(src):]

    def ev(x):
        x = np.atleast_2d(np.asarray(x, float))
        dd = ((x[:, None, :] - src[None, :, :]) ** 2).sum(-1)
        ph = np.exp(-dd / (2 * sigma * sigma))
        return x + ph @ c + a[0] + x @ a[1:]
    return ev


# ----------------------------------------------------------------------------- materials
def _img_node(nodes, path: pathlib.Path, colorspace: str, loc):
    n = nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    n.image = img
    n.interpolation = "Linear"
    n.location = loc
    return n


def make_material(name: str, mat_key: str, normal_strength: float = 1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.location = (200, 0)
    stem = f"T_WenwangElder_{mat_key}"
    bc = _img_node(nodes, TEX / f"{stem}_BC.png", "sRGB", (-900, 300))
    nrm = _img_node(nodes, TEX / f"{stem}_N_GL.png", "Non-Color", (-900, -300))
    orm = _img_node(nodes, TEX / f"{stem}_ORM.png", "Non-Color", (-900, 0))
    # vertex colour multiplier (linear)
    attr = nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "Col"
    attr.location = (-900, 520)
    mul1 = nodes.new("ShaderNodeMixRGB")
    mul1.blend_type = "MULTIPLY"
    mul1.inputs["Fac"].default_value = 1.0
    mul1.location = (-560, 350)
    links.new(bc.outputs["Color"], mul1.inputs["Color1"])
    links.new(attr.outputs["Color"], mul1.inputs["Color2"])
    # ORM split
    sep = nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    sep.location = (-560, 0)
    links.new(orm.outputs["Color"], sep.inputs["Color"])
    # AO into base colour: factor = 0.72 + 0.28*AO
    ao_map = nodes.new("ShaderNodeMath")
    ao_map.operation = "MULTIPLY_ADD"
    ao_map.inputs[1].default_value = 0.28
    ao_map.inputs[2].default_value = 0.72
    ao_map.location = (-320, 120)
    links.new(sep.outputs["Red"], ao_map.inputs[0])
    mul2 = nodes.new("ShaderNodeMixRGB")
    mul2.blend_type = "MULTIPLY"
    mul2.inputs["Fac"].default_value = 1.0
    mul2.location = (-120, 320)
    links.new(mul1.outputs["Color"], mul2.inputs["Color1"])
    links.new(ao_map.outputs[0], mul2.inputs["Color2"])
    links.new(mul2.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nmap = nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nmap.location = (-420, -300)
    links.new(nrm.outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    # Blender 4.x principled input names are stable
    return mat


# ----------------------------------------------------------------------------- mesh helpers
def make_object(name, verts, faces, mat, uvs=None, colors=None, collection=None, smooth=True):
    verts = np.asarray(verts, dtype=np.float64)
    faces = [tuple(int(i) for i in f) for f in faces]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces)
    me.update(calc_edges=True)
    if uvs is not None:
        uvs = np.asarray(uvs, dtype=np.float64)
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                uvl.data[li].uv = (float(uvs[vi, 0]), float(uvs[vi, 1]))
    if colors is None:
        colors = np.ones((len(verts), 4), np.float32)
    colors = np.asarray(colors, dtype=np.float32)
    if colors.shape[1] == 3:
        colors = np.hstack([colors, np.ones((len(colors), 1), np.float32)])
    col_attr = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    loop_vi = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", loop_vi)
    loop_colors = colors[loop_vi]
    col_attr.data.foreach_set("color", loop_colors.reshape(-1))
    try:
        me.color_attributes.active_color = col_attr
        me.color_attributes.render_color_index = 0
    except Exception:
        pass
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def vertex_normals(verts, tris):
    verts = np.asarray(verts, float)
    tris = np.asarray(tris, int)
    n = np.zeros_like(verts)
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    return norm(n)


def boundary_loops(tris, nverts):
    """Return ordered boundary loops (list of vertex-index lists)."""
    tris = np.asarray(tris, int)
    edges = {}
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            e = (u, v) if u < v else (v, u)
            edges[e] = edges.get(e, 0) + 1
    badj = {}
    for (u, v), cnt in edges.items():
        if cnt == 1:
            badj.setdefault(u, []).append(v)
            badj.setdefault(v, []).append(u)
    seen = set()
    loops = []
    # open chains first (start at degree-1 endpoints)
    starts = [v for v, nb in badj.items() if len(nb) == 1] + list(badj.keys())
    for s in starts:
        if s in seen:
            continue
        loop = [s]
        seen.add(s)
        cur, prev = s, None
        while True:
            nxt = [x for x in badj[cur] if x != prev and x not in seen]
            if not nxt:
                # closed loop returning to start
                if len(badj[cur]) == 2 and s in badj[cur] and len(loop) > 2:
                    break
                break
            prev, cur = cur, nxt[0]
            loop.append(cur)
            seen.add(cur)
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def triangle_components(tris, nverts):
    par = np.arange(nverts)

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x

    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        if rb != ra:
            par[rb] = ra
        if rc != ra:
            par[find(rc)] = find(a)
    return np.array([find(i) for i in range(nverts)])


def tube_mesh(points, radii, sides=8, closed=False, cap=True, up_hint=(0, 0, 1), v_scale=1.0, twist=0.0, u_scale=1.0):
    """Sweep a round tube along a polyline. Returns verts, quads, uvs."""
    pts = np.asarray(points, float)
    m = len(pts)
    rad = np.asarray(radii, float)
    if rad.ndim == 0:
        rad = np.full(m, float(rad))
    tang = np.zeros_like(pts)
    for i in range(m):
        if closed:
            tang[i] = pts[(i + 1) % m] - pts[(i - 1) % m]
        elif i == 0:
            tang[i] = pts[1] - pts[0]
        elif i == m - 1:
            tang[i] = pts[-1] - pts[-2]
        else:
            tang[i] = pts[i + 1] - pts[i - 1]
    tang = norm(tang)
    up = np.asarray(up_hint, float)
    n0 = np.cross(tang[0], up)
    if np.linalg.norm(n0) < 1e-5:
        n0 = np.cross(tang[0], np.array([1.0, 0, 0]))
    n0 = norm(n0)
    frames_n = [n0]
    for i in range(1, m):
        prev = frames_n[-1]
        t = tang[i]
        proj = prev - np.dot(prev, t) * t
        if np.linalg.norm(proj) < 1e-6:
            proj = np.cross(t, up)
        frames_n.append(norm(proj))
    frames_n = np.asarray(frames_n)
    frames_b = norm(np.cross(tang, frames_n))
    seglen = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    vcoord = np.concatenate([[0.0], np.cumsum(seglen)])
    if closed:
        vcoord = np.concatenate([vcoord, [vcoord[-1] + np.linalg.norm(pts[0] - pts[-1])]])
    verts = []
    uvs = []
    for i in range(m):
        for j in range(sides):
            a = 2 * math.pi * j / sides
            off = rad[i] * (math.cos(a) * frames_n[i] + math.sin(a) * frames_b[i])
            verts.append(pts[i] + off)
            uvs.append([(j / sides) * u_scale, vcoord[i] * v_scale + twist * (j / sides)])
    verts = np.asarray(verts)
    uvs = np.asarray(uvs)
    faces = []
    rings = m if closed else m - 1
    for i in range(rings):
        i2 = (i + 1) % m
        for j in range(sides):
            j2 = (j + 1) % sides
            a = i * sides + j
            b = i2 * sides + j
            c = i2 * sides + j2
            d = i * sides + j2
            faces.append((a, b, c, d))
    if not closed and cap:
        c0 = len(verts)
        c1 = c0 + 1
        verts = np.vstack([verts, pts[0], pts[-1]])
        uvs = np.vstack([uvs, [0.5 * u_scale, -0.01 * v_scale], [0.5 * u_scale, (vcoord[-1] + 0.01) * v_scale]])
        for j in range(sides):
            j2 = (j + 1) % sides
            faces.append((c0, j2, j))
            faces.append((c1, (m - 1) * sides + j, (m - 1) * sides + j2))
    return verts, faces, uvs


def strap_mesh(points, normals, half_width, half_thick, sides=8, closed=False, v_scale=1.0, width_axis_hint=None, u_scale=1.0):
    """Sweep a flat rounded strap/tube. normals = outward surface normals."""
    pts = np.asarray(points, float)
    nr = norm(np.asarray(normals, float))
    m = len(pts)
    hw = np.asarray(half_width, float)
    if hw.ndim == 0:
        hw = np.full(m, float(hw))
    ht = np.asarray(half_thick, float)
    if ht.ndim == 0:
        ht = np.full(m, float(ht))
    tang = np.zeros_like(pts)
    for i in range(m):
        if closed:
            tang[i] = pts[(i + 1) % m] - pts[(i - 1) % m]
        elif i == 0:
            tang[i] = pts[1] - pts[0]
        elif i == m - 1:
            tang[i] = pts[-1] - pts[-2]
        else:
            tang[i] = pts[i + 1] - pts[i - 1]
    tang = norm(tang)
    w_axis = np.cross(nr, tang)
    if width_axis_hint is not None:
        hint = np.asarray(width_axis_hint, float)
        w_axis = hint - tang * np.sum(hint * tang, axis=1, keepdims=True)
    w_axis = norm(w_axis)
    n_axis = norm(np.cross(tang, w_axis))
    # make n_axis agree with provided normals
    flip = np.sign(np.sum(n_axis * nr, axis=1, keepdims=True))
    flip[flip == 0] = 1.0
    n_axis = n_axis * flip
    seglen = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    vcoord = np.concatenate([[0.0], np.cumsum(seglen)])
    verts, uvs = [], []
    for i in range(m):
        for j in range(sides):
            a = 2 * math.pi * j / sides
            verts.append(pts[i] + math.cos(a) * hw[i] * w_axis[i] + math.sin(a) * ht[i] * n_axis[i])
            uvs.append([(j / sides) * u_scale, vcoord[i] * v_scale])
    verts = np.asarray(verts)
    uvs = np.asarray(uvs)
    faces = []
    rings = m if closed else m - 1
    for i in range(rings):
        i2 = (i + 1) % m
        for j in range(sides):
            j2 = (j + 1) % sides
            faces.append((i * sides + j, i2 * sides + j, i2 * sides + j2, i * sides + j2))
    if not closed:
        c0 = len(verts); c1 = c0 + 1
        verts = np.vstack([verts, pts[0], pts[-1]])
        uvs = np.vstack([uvs, [0.5 * u_scale, -0.01 * v_scale], [0.5 * u_scale, (vcoord[-1] + 0.01) * v_scale]])
        for j in range(sides):
            j2 = (j + 1) % sides
            faces.append((c0, j2, j))
            faces.append((c1, (m - 1) * sides + j, (m - 1) * sides + j2))
    return verts, faces, uvs


def sample_surface(verts, tris, count, seed=0, mask_fn=None):
    """Area-weighted random points on a triangle mesh. Returns points, normals, tri_indices."""
    verts = np.asarray(verts, float)
    tris = np.asarray(tris, int)
    if mask_fn is not None:
        tris = tris[mask_fn(verts, tris)]
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    p = areas / max(1e-12, areas.sum())
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(tris), size=count, p=p)
    r1 = np.sqrt(rng.random(count))
    r2 = rng.random(count)
    u = 1 - r1
    v = r1 * (1 - r2)
    w = r1 * r2
    tri = tris[idx]
    pts = verts[tri[:, 0]] * u[:, None] + verts[tri[:, 1]] * v[:, None] + verts[tri[:, 2]] * w[:, None]
    fn = norm(np.cross(verts[tri[:, 1]] - verts[tri[:, 0]], verts[tri[:, 2]] - verts[tri[:, 0]]))
    return pts, fn, tri


def merge_meshes(parts):
    """Merge list of (verts, faces, uvs, colors) -> arrays. faces may be tris/quads."""
    all_v, all_f, all_uv, all_c = [], [], [], []
    off = 0
    for v, f, uv, c in parts:
        v = np.asarray(v, float); uv = np.asarray(uv, float); c = np.asarray(c, float)
        all_v.append(v); all_uv.append(uv); all_c.append(c)
        all_f.extend([tuple(int(i) + off for i in face) for face in f])
        off += len(v)
    return np.vstack(all_v), all_f, np.vstack(all_uv), np.vstack(all_c)


def triangulate_faces(faces):
    tris = []
    for f in faces:
        if len(f) == 3:
            tris.append(f)
        elif len(f) == 4:
            tris.append((f[0], f[1], f[2])); tris.append((f[0], f[2], f[3]))
        else:
            for k in range(1, len(f) - 1):
                tris.append((f[0], f[k], f[k + 1]))
    return np.asarray(tris, dtype=np.int32)


# ----------------------------------------------------------------------------- weights
def body_transfer_weights(verts, body_verts, body_wj, body_ww, k=4):
    verts = np.asarray(verts, float)
    tree = kdtree.KDTree(len(body_verts))
    for i, p in enumerate(body_verts):
        tree.insert((float(p[0]), float(p[1]), float(p[2])), i)
    tree.balance()
    n = len(verts)
    out_j = np.zeros((n, 4), np.int32)
    out_w = np.zeros((n, 4), np.float64)
    for i, p in enumerate(verts):
        res = tree.find_n((float(p[0]), float(p[1]), float(p[2])), k)
        acc = {}
        for co, idx, dist in res:
            wt = 1.0 / ((dist + 0.015) ** 2)
            for j, w in zip(body_wj[idx], body_ww[idx]):
                if w > 1e-5:
                    acc[int(j)] = acc.get(int(j), 0.0) + wt * float(w)
        items = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(v for _, v in items) or 1.0
        for t, (j, w) in enumerate(items):
            out_j[i, t] = j; out_w[i, t] = w / s
    return out_j, out_w


def nearest_parent_weights(verts, parent_verts, parent_wj, parent_ww, k=2):
    verts = np.asarray(verts, float)
    tree = kdtree.KDTree(len(parent_verts))
    for i, p in enumerate(parent_verts):
        tree.insert((float(p[0]), float(p[1]), float(p[2])), i)
    tree.balance()
    n = len(verts)
    out_j = np.zeros((n, 4), np.int32); out_w = np.zeros((n, 4), np.float64)
    for i, p in enumerate(verts):
        res = tree.find_n((float(p[0]), float(p[1]), float(p[2])), k)
        acc = {}
        for co, idx, dist in res:
            wt = 1.0 / (dist + 0.02)
            for j, w in zip(parent_wj[idx], parent_ww[idx]):
                if w > 1e-5:
                    acc[int(j)] = acc.get(int(j), 0.0) + wt * float(w)
        items = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(v for _, v in items) or 1.0
        for t, (j, w) in enumerate(items):
            out_j[i, t] = j; out_w[i, t] = w / s
    return out_j, out_w


def normalize_weights(wj, ww):
    wj = np.asarray(wj, np.int32).copy(); ww = np.asarray(ww, np.float64).copy()
    ww = np.clip(ww, 0, None)
    s = ww.sum(axis=1, keepdims=True)
    bad = s[:, 0] <= 1e-9
    ww = ww / np.maximum(s, 1e-9)
    if bad.any():
        wj[bad, 0] = 0; ww[bad, 0] = 1.0
    return wj, ww


def blend_weights(wj_a, ww_a, wj_b, ww_b, alpha_b):
    """Per-vertex blend of two weight sets (dense dict accumulation). alpha_b scalar or (N,)."""
    n = len(wj_a)
    alpha_b = np.broadcast_to(np.asarray(alpha_b, float), (n,))
    out_j = np.zeros((n, 4), np.int32); out_w = np.zeros((n, 4), np.float64)
    for i in range(n):
        acc = {}
        for j, w in zip(wj_a[i], ww_a[i]):
            if w > 1e-6:
                acc[int(j)] = acc.get(int(j), 0.0) + (1 - alpha_b[i]) * float(w)
        for j, w in zip(wj_b[i], ww_b[i]):
            if w > 1e-6:
                acc[int(j)] = acc.get(int(j), 0.0) + alpha_b[i] * float(w)
        items = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
        s = sum(v for _, v in items) or 1.0
        for t, (j, w) in enumerate(items):
            out_j[i, t] = j; out_w[i, t] = w / s
    return out_j, out_w


def apply_weights(obj, rig_obj, wj, ww, joint_names):
    wj, ww = normalize_weights(wj, ww)
    for vg in list(obj.vertex_groups):
        obj.vertex_groups.remove(vg)
    # quantize and batch by (joint, weight byte) for speed
    buckets = {}
    for i in range(len(wj)):
        for t in range(4):
            w = float(ww[i, t])
            if w <= 1e-5:
                continue
            q = max(1, min(255, int(round(w * 255.0))))
            buckets.setdefault((int(wj[i, t]), q), []).append(i)
    groups = {}
    for (j, q), idxs in buckets.items():
        jn = str(joint_names[j])
        vg = groups.get(jn)
        if vg is None:
            vg = obj.vertex_groups.get(jn) or obj.vertex_groups.new(name=jn)
            groups[jn] = vg
        vg.add(idxs, q / 255.0, "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = rig_obj
    mod.use_vertex_groups = True
    obj.parent = rig_obj
    obj.matrix_parent_inverse = rig_obj.matrix_world.inverted()
