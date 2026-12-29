#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prototype: warp Guard clothing sections onto official MetaHuman m_tal_nrw proxy skeleton and inspect fit."""
import math
import pathlib
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
GUARD_NPZ = STAGE / "Work" / "guard_extract" / "SK_Guard_LOD0.npz"
GUARD_SK = STAGE / "Work" / "guard_extract" / "SK_Guard_skeleton.json"
BODY_NPZ = STAGE / "Work" / "body_proxy" / "body_proxy_m_tal_nrw.npz"
OUT = STAGE / "Work" / "proto"
OUT.mkdir(parents=True, exist_ok=True)


def rbf_fit(src, dst, sigma=0.16, reg=1e-5):
    src = np.asarray(src, float); dst = np.asarray(dst, float)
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
        x = np.atleast_2d(x)
        dd = ((x[:, None, :] - src[None, :, :]) ** 2).sum(-1)
        ph = np.exp(-dd / (2 * sigma * sigma))
        return x + ph @ c + a[0] + x @ a[1:]
    return ev


def guard_to_model(p_ue_cm):
    return np.stack([-p_ue_cm[:, 0], p_ue_cm[:, 1], p_ue_cm[:, 2]], axis=1) * 0.01


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    body = np.load(BODY_NPZ, allow_pickle=True)
    jnames = [str(x) for x in body["joint_names"]]
    jmats = body["joint_mats"]
    body_pos = body["positions"].astype(np.float64)
    body_tris = body["tris"].astype(np.int32)

    gsk = __import__("json").loads(GUARD_SK.read_text(encoding="utf-8"))
    gbones = {b["name"]: np.array([-b["comp_t"][0], b["comp_t"][1], b["comp_t"][2]], float) * 0.01 for b in gsk["bones"]}
    lms = ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head",
           "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
           "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"]
    src, dst = [], []
    for n in lms:
        if n in gbones and n in jnames:
            src.append(gbones[n]); dst.append(jmats[jnames.index(n)][:3, 3])
    src = np.array(src); dst = np.array(dst)
    print("landmarks", len(src), "max src->dst", np.abs(src - dst).max())
    warp = rbf_fit(src, dst, sigma=0.17, reg=2e-5)
    print("warp residual", np.round(np.linalg.norm(warp(src) - dst, axis=1), 4))

    # Body proxy preview
    me = bpy.data.meshes.new("BodyProxy")
    me.from_pydata(body_pos.tolist(), [], body_tris.tolist())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new("BodyProxy", me)
    scene.collection.objects.link(ob)
    mat = bpy.data.materials.new("BodyProxyMat"); mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (0.42, 0.38, 0.34, 1); b.inputs["Roughness"].default_value = 0.75
    me.materials.append(mat)

    d = np.load(GUARD_NPZ)
    cols = {0: (0.65, 0.25, 0.16, 1), 1: (0.85, 0.65, 0.2, 1), 2: (0.2, 0.35, 0.65, 1), 3: (0.25, 0.55, 0.32, 1), 4: (0.55, 0.3, 0.65, 1), 5: (0.35, 0.65, 0.68, 1)}
    for m in range(6):
        pos = guard_to_model(d[f"mat{m}_pos"].astype(np.float64))
        tri = d[f"mat{m}_tri"].astype(np.int32)[:, [0, 2, 1]]
        wpos = warp(pos)
        if m == 3:
            # drop hand components
            n = len(pos); par = np.arange(n)
            def find(x):
                while par[x] != x:
                    par[x] = par[par[x]]; x = par[x]
                return x
            for a, bb, c in tri:
                ra, rb, rc = find(a), find(bb), find(c)
                if rb != ra: par[rb] = ra
                if rc != ra: par[find(rc)] = find(a)
            roots = np.array([find(i) for i in range(n)])
            tcomp = roots[tri[:, 0]]
            keep = np.ones(len(tri), bool)
            for r in np.unique(tcomp):
                mask = roots == r
                p = wpos[mask]
                if p[:, 0].max() < -0.43 or p[:, 0].min() > 0.43:
                    if p[:, 2].max() < 1.18 and p[:, 2].min() > 0.90:
                        keep &= ~(tcomp == r)
                        print("drop hand comp", int(mask.sum()), "tris", int((tcomp == r).sum()), "x", p[:, 0].min(), p[:, 0].max())
            tri = tri[keep]
        me = bpy.data.meshes.new(f"G{m}"); me.from_pydata(wpos.tolist(), [], tri.tolist()); me.update()
        for p in me.polygons: p.use_smooth = True
        o = bpy.data.objects.new(f"G{m}", me); scene.collection.objects.link(o)
        mt = bpy.data.materials.new(f"M{m}"); mt.use_nodes = True
        bs = mt.node_tree.nodes["Principled BSDF"]; bs.inputs["Base Color"].default_value = cols[m]; bs.inputs["Roughness"].default_value = 0.7
        me.materials.append(mt)

    # Render setup
    scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 12; scene.cycles.use_denoising = True
    scene.render.threads_mode = "FIXED"; scene.render.threads = 4
    scene.render.resolution_x = 600; scene.render.resolution_y = 800
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("W"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.17, 0.17, 0.18, 1); bg.inputs[1].default_value = 0.7
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0, 0, -0.002))
    gm = bpy.data.materials.new("G"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.1, 0.1, 0.1, 1); bpy.context.object.data.materials.append(gm)
    def light(name, loc, energy, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
        lo = bpy.data.objects.new(name, ld); lo.location = loc; scene.collection.objects.link(lo)
        lo.rotation_euler = (Vector((0, 0, 1.0)) - lo.location).to_track_quat("-Z", "Y").to_euler()
    light("Key", (2.0, 3.0, 3.2), 500, 2.0, (1.0, 0.93, 0.85))
    light("Fill", (-2.5, 1.5, 2.2), 250, 2.5, (0.8, 0.88, 1.0))
    light("Rim", (0.5, -3.0, 2.8), 350, 1.5, (1.0, 0.9, 0.8))
    cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 60; cam = bpy.data.objects.new("Cam", cam_d); scene.collection.objects.link(cam); scene.camera = cam
    target = Vector((0, 0, 0.93))
    for name, loc in {"front": (0, 3.6, 1.05), "side": (3.6, 0.05, 1.05), "back": (0, -3.6, 1.05), "threeq": (2.3, 2.8, 1.2)}.items():
        cam.location = Vector(loc); cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(OUT / f"proto_{name}.png"); bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
