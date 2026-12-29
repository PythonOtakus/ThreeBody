#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract the official MetaHuman male body proxy (m_tal_nrw.dna) to Work/body_proxy.npz.

Used only as offline proxy because the Walter assembly (MH_Wenwang_Optimized)
was not persisted (host OOM during the independent session's build).  The 342-bone
MetaHuman skeleton names/hierarchy are shared across MetaHuman bodies; garment
FBX uses this skeleton rest pose and is designed for LeaderPose on the final
Walter body.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
sys.path.insert(0, str(ROOT / "Stage/Characters/Wardrobe/Scripts"))
import dna_v25  # read-only reference reader

DNA_DIR = pathlib.Path(r"E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional\Body\FixedCompatibility")
OUT = STAGE / "Work" / "body_proxy"
OUT.mkdir(parents=True, exist_ok=True)


def euler_xyz_matrix(rot):
    x, y, z = np.radians(rot)
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], float)
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], float)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], float)
    return rz @ ry @ rx


# DNA (x=left, y=up, z=front) -> Blender model (x=-left, y=front, z=up) metres
A = np.array([[-1.0, 0.0, 0.0],
              [0.0, 0.0, 1.0],
              [0.0, 1.0, 0.0]], float)


def dna_to_model(p):
    p = np.asarray(p, float)
    return (p @ A.T) * 0.01


def main():
    name = "m_tal_nrw"
    path = DNA_DIR / (name + ".dna")
    dna = dna_v25.load_dna(path)
    d = dna.definition
    names = list(d["joint_names"])
    parent = np.asarray(d["joint_hierarchy"], dtype=np.int32)
    lt = np.asarray(d["neutral_joint_translations"], float)
    lr = np.asarray(d["neutral_joint_rotations"], float)
    nj = len(names)
    wpos = np.zeros((nj, 3))
    wrot = np.zeros((nj, 3, 3))
    for i in range(nj):
        par = int(parent[i])
        r = euler_xyz_matrix(lr[i])
        if par == i or par >= i:
            wpos[i] = lt[i]
            wrot[i] = r
        else:
            wpos[i] = wpos[par] + wrot[par] @ lt[i]
            wrot[i] = wrot[par] @ r
    # Blender-space world matrices for joints
    world_pos_b = dna_to_model(wpos)
    world_rot_b = np.einsum("ij,njk,lk->nil", A, wrot, A)  # A R A^T
    mats = np.tile(np.eye(4), (nj, 1, 1))
    mats[:, :3, :3] = world_rot_b
    mats[:, :3, 3] = world_pos_b

    m = dna.meshes[0]
    pos_dna = np.asarray(m.positions, float)
    pos = dna_to_model(pos_dna)
    uvs = np.asarray(m.uvs, float)
    layout = np.asarray(m.layouts[0], dtype=np.int64)
    tris = []
    for f in m.faces:
        f = np.asarray(f, dtype=np.int64)
        if layout.size and int(f.max()) < len(layout):
            f = layout[f]
        if len(f) == 4:
            tris.append((f[0], f[1], f[2]))
            tris.append((f[0], f[2], f[3]))
        elif len(f) == 3:
            tris.append((f[0], f[1], f[2]))
        else:
            for k in range(1, len(f) - 1):
                tris.append((f[0], f[k], f[k + 1]))
    tris = np.asarray(tris, dtype=np.int32)
    # DNA (left,up,front) -> Blender (-left,front,up) is a proper rotation (det=+1), so winding is preserved.
    # Skin weights: top 8 per vertex
    nv = len(pos)
    max_inf = max(len(w) for w in m.weights)
    wj = np.zeros((nv, 8), np.int16)
    ww = np.zeros((nv, 8), np.float32)
    for v in range(nv):
        j = np.asarray(m.joint_indices[v], dtype=np.int64)
        w = np.asarray(m.weights[v], dtype=np.float64)
        n = min(len(j), len(w))
        j, w = j[:n], w[:n]
        order = np.argsort(-w)[:8]
        j, w = j[order], w[order]
        s = float(w.sum()) or 1.0
        wj[v, :len(j)] = j
        ww[v, :len(j)] = w / s
    # UV flip v for Blender (v=0 bottom) -- DNA likely v=0 top; flip for preview consistency
    uv_b = np.stack([uvs[:, 0], 1.0 - uvs[:, 1]], axis=1)

    np.savez_compressed(
        OUT / "body_proxy_m_tal_nrw.npz",
        positions=pos.astype(np.float32), tris=tris, uvs=uv_b.astype(np.float32),
        weights_j=wj, weights_w=ww, joint_mats=mats.astype(np.float64),
        joint_names=np.asarray(names), joint_parent=parent,
    )
    # Stats
    z = pos[:, 2]
    stats = {
        "dna": str(path), "dna_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "dna_version": list(dna.version), "joint_count": nj, "vertex_count": nv,
        "triangle_count": int(len(tris)), "max_influences": int(max_inf),
        "bounds_min_m": [round(float(v), 4) for v in pos.min(0)],
        "bounds_max_m": [round(float(v), 4) for v in pos.max(0)],
        "slices": {},
    }
    for zz in (0.5, 0.8, 0.95, 1.05, 1.15, 1.25, 1.35, 1.45, 1.52, 1.60, 1.70):
        msk = np.abs(z - zz) < 0.025
        if msk.any():
            p = pos[msk]
            stats["slices"][f"z{zz:.2f}"] = {
                "x": [round(float(p[:, 0].min()), 3), round(float(p[:, 0].max()), 3)],
                "y": [round(float(p[:, 1].min()), 3), round(float(p[:, 1].max()), 3)],
            }
    (OUT / "body_proxy_report.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
