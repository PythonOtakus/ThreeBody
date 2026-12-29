# -*- coding: utf-8 -*-
"""Headless Blender helper for OpeningArt source meshes.

Run with:
  blender -b --factory-startup --python blender_lod_export.py -- Config/blender_lod_plan.json

For each item:
  * import intermediate GLB (extracted from original scan FMeshDescription)
  * apply transforms and Weld modifier (merge duplicate scan triangle corners)
  * optional Decimate modifier (COLLAPSE) to a lightweight LOD target
  * smooth shading with sharp edges by angle
  * export compact source GLB (no material import; geometry + UV + normals only)

No geometry is generated; only the original scan surface is welded/decimated.
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import struct
import sys
import time

import bpy
import bmesh

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
STAGE = SCRIPT_DIR.parent


def log(msg):
    print("[OpeningArtBlender] " + str(msg), flush=True)


def tri_count(obj):
    me = obj.data
    return sum(max(0, len(p.vertices) - 2) for p in me.polygons)


def glb_stats(path: pathlib.Path):
    data = path.read_bytes()
    magic, ver, total = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise RuntimeError("not GLB")
    jlen, jtype = struct.unpack_from("<II", data, 12)
    g = json.loads(data[20:20 + jlen].decode("utf-8"))
    prims = g["meshes"][0]["primitives"]
    attrs = prims[0]["attributes"]
    acc = g["accessors"]
    pos = acc[attrs["POSITION"]]
    idx = acc[prims[0]["indices"]]
    tris = idx["count"] // 3
    return {
        "bytes": len(data),
        "gltf_version": g["asset"]["version"],
        "generator": g["asset"].get("generator", ""),
        "vertices": int(pos["count"]),
        "triangles": int(tris),
        "min": pos.get("min"),
        "max": pos.get("max"),
        "attributes": sorted(attrs.keys()),
        "has_materials": bool(g.get("materials")),
        "materials": [m.get("name") for m in g.get("materials", [])],
    }


def process_item(item, weld_m):
    t0 = time.time()
    src = STAGE / item["src"]
    out = STAGE / item["out"]
    if not src.is_file():
        raise RuntimeError("missing intermediate: %s" % src)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if len(meshes) != 1:
        raise RuntimeError("expected 1 mesh object, got %d" % len(meshes))
    obj = meshes[0]
    bpy.context.view_layer.objects.active = obj
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Remove any imported materials/dummy slots; final materials are assigned in UE.
    obj.data.materials.clear()
    for p in obj.data.polygons:
        p.material_index = 0

    pre_tris = tri_count(obj)
    pre_verts = len(obj.data.vertices)
    pre_bounds = [[round(float(v), 5) for v in obj.bound_box[0]], [round(float(v), 5) for v in obj.bound_box[6]]]

    # Weld duplicated scan triangle corners (keeps UV loops).
    if weld_m > 0:
        mod = obj.modifiers.new("OpeningArtWeld", "WELD")
        mod.merge_threshold = float(weld_m)
        mod.mode = "ALL"
        bpy.ops.object.modifier_apply(modifier=mod.name)
    welded_tris = tri_count(obj)
    welded_verts = len(obj.data.vertices)

    target = item.get("target_tris")
    used_decimate = False
    if target is not None and welded_tris > int(target):
        ratio = float(target) / float(welded_tris)
        mod = obj.modifiers.new("OpeningArtLOD", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        try:
            mod.use_symmetry = False
        except Exception:
            pass
        bpy.ops.object.modifier_apply(modifier=mod.name)
        used_decimate = True

    # Triangulate (in case decimate produced any non-triangles).
    me = obj.data
    if any(len(p.vertices) != 3 for p in me.polygons):
        mod = obj.modifiers.new("OpeningArtTri", "TRIANGULATE")
        mod.quad_method = "BEAUTY"
        mod.ngon_method = "BEAUTY"
        bpy.ops.object.modifier_apply(modifier=mod.name)
    final_tris = tri_count(obj)
    final_verts = len(obj.data.vertices)

    # Smooth shading with sharp edges by angle.
    sharp_deg = float(item.get("sharp_angle_deg", 60.0))
    me = obj.data
    for p in me.polygons:
        p.use_smooth = True
    if sharp_deg < 179.0:
        bm = bmesh.new()
        bm.from_mesh(me)
        thresh = math.radians(sharp_deg)
        for e in bm.edges:
            if len(e.link_faces) == 2:
                try:
                    ang = e.calc_face_angle(0.0)
                except Exception:
                    ang = 0.0
                e.smooth = ang < thresh
            else:
                e.smooth = True
        bm.to_mesh(me)
        bm.free()
        me.update()

    out.parent.mkdir(parents=True, exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_apply=False,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="NONE",
        export_animations=False,
        export_skins=False,
        export_morph=False,
        export_cameras=False,
        export_lights=False,
    )
    stats = glb_stats(out)
    stats.update({
        "id": item["id"],
        "out": item["out"],
        "pre_tris": pre_tris,
        "pre_verts": pre_verts,
        "welded_tris": welded_tris,
        "welded_verts": welded_verts,
        "final_tris": final_tris,
        "final_verts": final_verts,
        "decimated": used_decimate,
        "target_tris": target,
        "sharp_angle_deg": sharp_deg,
        "elapsed_s": round(time.time() - t0, 2),
        "pre_bounds": pre_bounds,
    })
    log("%s: pre=%d tris/%d verts -> welded=%d/%d -> final=%d tris/%d verts, bytes=%d, %.1fs" % (
        item["id"], pre_tris, pre_verts, welded_tris, welded_verts, final_tris, final_verts,
        stats["bytes"], stats["elapsed_s"]))
    return stats


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    plan_path = pathlib.Path(args[0]) if args else (STAGE / "Config" / "blender_lod_plan.json")
    if not plan_path.is_absolute():
        plan_path = STAGE / plan_path
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    weld_m = float(plan.get("weld_m", 0.0001))
    only = set(args[1:])
    report_path = STAGE / ".work" / "blender_export_report.json"
    prev = {}
    if report_path.is_file():
        try:
            old = json.loads(report_path.read_text(encoding="utf-8"))
            for it in old.get("items", []):
                prev[it["id"]] = it
        except Exception:
            prev = {}
    for item in plan["items"]:
        if only and item["id"] not in only:
            continue
        r = process_item(item, weld_m)
        prev[item["id"]] = r
    order = [i["id"] for i in plan["items"]]
    merged = [prev[k] for k in order if k in prev]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps({"schema": 1, "stage": "OpeningArt", "blender_version": bpy.app.version_string,
                                       "plan": str(plan_path.name), "items": merged}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    log("DONE items=%d report=%s" % (len(merged), report_path))


if __name__ == "__main__":
    main()
