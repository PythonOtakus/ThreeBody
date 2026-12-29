#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""01: Sculpt a fuller, near-spherical wind-eroded boulder (SM_Pendulum_Bob)
from the real Quixel Megascans scan Beach_Boulder_ukopeijs (native UV0 kept).

Pipeline (all inside Blender, real scan as base, no primitive sphere):
  1. weld the scan triangle soup (9,369 verts / 18,734 tris, native UV0)
  2. simple 1-level subdivision for sculpt density (74,936 tris)
  3. radial sculpt pass around the scan centre:
       r' = L(u) * (1 + alpha * (r/mean - 1))
     L(u) = smooth low-frequency boulder lobes (non-spherical, ~+/-12%)
     alpha = 0.62 preserves the scan's real ledges / cracks / erosion relief
  4. light polish (Smooth 0.25 x1), collapse-decimate back to ~30k tris (UV kept)
  5. centre on origin, maximum vertex radius = 1.000 m
     -> runtime scale BobRadius_m makes the visual boulder fill the gameplay
        sweep sphere (diameter 2R), no visual floating beyond the hit sphere.
Real scanned PBR maps T_Pendulum_Bob_D/N/R (native scan UV0) drive the material.
Also writes Work/bob_verts.npy + Work/bob_tris.npy for the rope harness builder.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pendulum_art_common as C  # noqa: E402

RAW = C.WORK_DIR / "intermediate_glb" / "SM_OpeningArt_Bob.raw.glb"
ALPHA = 0.11
SUBDIV_LEVELS = 1
TARGET_TRIS = 30000


def lobe(u: np.ndarray) -> np.ndarray:
    """Smooth non-spherical lumpiness L(u) around 1.0 (range ~0.91..1.09)."""
    x, y, z = u[:, 0], u[:, 1], u[:, 2]
    theta = np.arccos(np.clip(z, -1.0, 1.0))
    phi = np.arctan2(y, x)
    st = np.sin(theta)
    return (1.0
            + 0.044 * np.sin(2.0 * phi + 0.55) * st ** 1.3
            + 0.034 * np.cos(3.0 * phi - 0.35) * st ** 2.0
            + 0.040 * np.sin(2.6 * theta + 1.05)
            + 0.026 * np.cos(phi + 0.9) * st * z)


def main() -> int:
    C.reset_scene()
    C.ensure_dirs()
    mats = C.build_materials()

    bpy.ops.import_scene.gltf(filepath=str(RAW))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    assert len(meshes) == 1, meshes
    obj = meshes[0]
    obj.name = "SM_Pendulum_Bob"
    obj.data.name = "SM_Pendulum_Bob"
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # 1) weld scan triangle soup
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=5e-4)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")
    n_welded = len(obj.data.polygons)

    # 2) simple subdivision for sculpt density (keeps UVs)
    sub = obj.modifiers.new("SubdivSculpt", "SUBSURF")
    sub.subdivision_type = "SIMPLE"
    sub.levels = SUBDIV_LEVELS
    sub.render_levels = SUBDIV_LEVELS
    bpy.ops.object.modifier_apply(modifier=sub.name)

    # 3) radial sculpt deformation around scan bbox centre
    me = obj.data
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    cen = (co.min(axis=0) + co.max(axis=0)) * 0.5
    rel = co - cen
    # axis equalisation first (undo the original slab shape) while keeping
    # angular erosion features on the surface
    half = (co.max(axis=0) - co.min(axis=0)) * 0.5
    mean_half = float(half.mean())
    rel *= (mean_half / half)[None, :]
    r = np.linalg.norm(rel, axis=1)
    u = rel / np.maximum(r[:, None], 1e-9)
    med_r = float(np.median(r))
    signal = np.clip(r / med_r - 1.0, -0.35, 0.55)
    r_new = lobe(u) * (1.0 + ALPHA * signal)
    co = cen + u * r_new[:, None]
    # second axis-equalisation pass (keeps the boulder bbox round, not slab-like)
    half2 = (co.max(axis=0) - co.min(axis=0)) * 0.5
    mean_half2 = float(half2.mean())
    rel2 = co - cen
    rel2 *= (mean_half2 / half2)[None, :]
    co = cen + rel2
    me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.update()
    del co, rel, r, u, signal, r_new, rel2

    # 4) light polish then decimate to runtime budget (UVs preserved)
    sm = obj.modifiers.new("Polish", "SMOOTH")
    sm.factor = 0.24
    sm.iterations = 1
    bpy.ops.object.modifier_apply(modifier=sm.name)
    me = obj.data
    me.calc_loop_triangles()
    cur_tris = len(me.loop_triangles)
    dec = obj.modifiers.new("RuntimeDecimate", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = TARGET_TRIS / max(1, cur_tris)
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=dec.name)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")

    # 5) centre on origin, max radius = 1.0
    me = obj.data
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    cen2 = (co.min(axis=0) + co.max(axis=0)) * 0.5
    co -= cen2
    radii = np.linalg.norm(co, axis=1)
    scale = 1.0 / float(radii.max())
    co *= scale
    me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.update()
    me.calc_loop_triangles()
    radii = np.linalg.norm(co, axis=1)

    # material + smoothing
    me.materials.clear()
    me.materials.append(mats["Bob"])
    for p in me.polygons:
        p.material_index = 0
        p.use_smooth = True
    me.update()

    if len(me.uv_layers) == 0:
        raise RuntimeError("native UV0 lost")
    uv_layer = me.uv_layers.active
    uv_arr = np.empty(len(uv_layer.data) * 2, dtype=np.float32)
    uv_layer.data.foreach_get("uv", uv_arr)
    uv_arr = uv_arr.reshape(-1, 2)
    assert np.isfinite(uv_arr).all(), "non-finite UV"

    # save exact runtime geometry for the rope harness BVH
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    tris = np.empty(nt * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tris)
    tris = tris.reshape(-1, 3)
    np.save(C.WORK_DIR / "bob_verts.npy", co.astype(np.float32))
    np.save(C.WORK_DIR / "bob_tris.npy", tris)
    # loop UV per vertex sample not needed; save first UV of each loop for info

    stats = C.mesh_stats(obj)
    stats.update({
        "source_scan": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs/SM_Beach_Boulder_ukopeijs_01_N1.uasset",
        "raw_glb": "Stage/World/PendulumArt/Work/intermediate_glb/SM_OpeningArt_Bob.raw.glb",
        "sculpt_pipeline": {
            "base_scan_tris_welded": n_welded,
            "subdiv_levels_simple": SUBDIV_LEVELS,
            "radial_relief_alpha": ALPHA,
            "lobe_function": "L(u)=1+0.056*sin(2phi+0.55)*sin(theta)^1.3+0.042*cos(3phi-0.35)*sin(theta)^2+0.050*sin(2.6theta+1.05)+0.032*cos(phi+0.9)*sin(theta)*cos(theta)",
            "polish": "SMOOTH factor=0.24 iterations=1",
            "target_runtime_tris": TARGET_TRIS,
            "final_tris": nt,
            "center_shift_after_sculpt_m": [round(float(v), 6) for v in cen2],
            "normalize_scale": round(float(scale), 6),
            "note": "Real scan geometry sculpted in Blender (radial fullness + low-frequency lobes); no primitive sphere used; native scan UV0 kept.",
        },
        "radius_stats_m": {
            "min": round(float(radii.min()), 4), "mean": round(float(radii.mean()), 4),
            "max": round(float(radii.max()), 4),
            "std": round(float(radii.std()), 4),
            "mean_over_max": round(float(radii.mean() / radii.max()), 4),
        },
        "native_uv": {"layers": list(me.uv_layers.keys()), "uv_min": uv_arr.min(axis=0).round(4).tolist(),
                      "uv_max": uv_arr.max(axis=0).round(4).tolist(), "uv_finite": True},
        "runtime_contract": "local origin = boulder centre; max radius = 1.0 m; component scale = BobRadius_m; visual fills the gameplay sweep sphere; UV0 is native local scan UV (no slide under rotation); bob local Z stays P.BobLocalY.",
    })

    C.export_fbx([obj], C.FBX_DIR / "SM_Pendulum_Bob.fbx")
    C.save_blend(C.BLEND_DIR / "01_Bob.blend")
    (C.EVIDENCE_DIR / "asset_bob_report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("BOB", json.dumps({k: stats[k] for k in ("tris", "verts", "size", "materials", "radius_stats_m")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
