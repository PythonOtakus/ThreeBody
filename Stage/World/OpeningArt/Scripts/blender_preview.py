# -*- coding: utf-8 -*-
"""Offline Blender Cycles CPU preview renderer for OpeningArt source assets.

Usage:
  blender -b --factory-startup --python blender_preview.py -- Config/preview_plan.json

These are offline source-asset previews (NOT UE screenshots) used to validate
decimation quality, UV orientation and crate front/side identification.
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import bpy
from mathutils import Vector

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
STAGE = SCRIPT_DIR.parent


def look_at(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def load_img(path, non_color=False):
    img = bpy.data.images.load(str(path), check_existing=False)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def make_material(name, d_tex, n_tex=None, r_tex=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = load_img(d_tex, False)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if n_tex and pathlib.Path(n_tex).is_file():
        nimg = nt.nodes.new("ShaderNodeTexImage")
        nimg.image = load_img(n_tex, True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.8
        nt.links.new(nimg.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if r_tex and pathlib.Path(r_tex).is_file():
        rimg = nt.nodes.new("ShaderNodeTexImage")
        rimg.image = load_img(r_tex, True)
        nt.links.new(rimg.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.86
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.35
    except Exception:
        pass
    return mat


def build_scene(d_tex, n_tex, r_tex, bg=(0.055, 0.06, 0.068)):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.render.resolution_x = 480
    sc.render.resolution_y = 480
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("PreviewWorld")
    world.use_nodes = True
    bgnode = world.node_tree.nodes.get("Background")
    bgnode.inputs["Color"].default_value = (bg[0], bg[1], bg[2], 1.0)
    bgnode.inputs["Strength"].default_value = 0.75
    sc.world = world
    # Sun key light
    sun_data = bpy.data.lights.new("SunKey", "SUN")
    sun_data.energy = 3.2
    sun_data.angle = math.radians(8.0)
    sun = bpy.data.objects.new("SunKey", sun_data)
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), math.radians(8), math.radians(38))
    # Soft fill area
    fill_data = bpy.data.lights.new("Fill", "AREA")
    fill_data.energy = 120.0
    fill_data.size = 4.0
    fill = bpy.data.objects.new("Fill", fill_data)
    sc.collection.objects.link(fill)
    fill.location = (-2.5, -2.5, 2.4)
    look_at(fill, (0, 0, 0.4))
    # Ground plane
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.001))
    ground = bpy.context.object
    gm = bpy.data.materials.new("PreviewGround")
    gm.use_nodes = True
    gb = gm.node_tree.nodes.get("Principled BSDF")
    gb.inputs["Base Color"].default_value = (0.16, 0.155, 0.15, 1.0)
    gb.inputs["Roughness"].default_value = 0.95
    ground.data.materials.append(gm)
    return sc


def render_view(sc, out_path, azim_deg, elev_deg, radius, center, fov_deg=36.0):
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens_unit = "FOV"
    cam_data.angle = math.radians(fov_deg)
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    sc.collection.objects.link(cam)
    a = math.radians(azim_deg)
    e = math.radians(elev_deg)
    r = radius / math.tan(math.radians(fov_deg * 0.5)) * 1.18
    cam.location = Vector(center) + Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * r
    look_at(cam, center)
    sc.camera = cam
    sc.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    plan_path = pathlib.Path(args[0]) if args else (STAGE / "Config" / "preview_plan.json")
    if not plan_path.is_absolute():
        plan_path = STAGE / plan_path
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    only = set(args[1:])
    out_dir = STAGE / ".work" / "preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for item in plan["items"]:
        if only and item["id"] not in only:
            continue
        t0 = time.time()
        tex = STAGE / "SourceAssets" / "Textures"
        sc = build_scene(tex / item["d"], tex / item["n"], tex / item["r"] if item.get("r") else None)
        bpy.ops.import_scene.gltf(filepath=str(STAGE / item["mesh"]))
        meshes = [o for o in sc.objects if o.type == "MESH" and o.name != "Plane"]
        obj = meshes[0]
        mat = make_material("Preview_" + item["id"], tex / item["d"], tex / item["n"], tex / item["r"] if item.get("r") else None)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        # bounding box center/radius in world
        coords = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        mn = Vector((min(v.x for v in coords), min(v.y for v in coords), min(v.z for v in coords)))
        mx = Vector((max(v.x for v in coords), max(v.y for v in coords), max(v.z for v in coords)))
        center = (mn + mx) * 0.5
        if item.get("center_z_base", False):
            center.z = (mx.z - mn.z) * 0.42
        radius = max((mx - mn).length * 0.5, 0.05)
        views = item.get("views", [{"suffix": "", "azim": 35, "elev": 18}])
        for v in views:
            out = out_dir / ("%s%s.png" % (item["id"], v.get("suffix", "")))
            render_view(sc, out, float(v.get("azim", 35)), float(v.get("elev", 18)), radius, center,
                        float(item.get("fov", 36.0)))
            results.append({"id": item["id"], "view": v.get("suffix", ""), "file": str(out.relative_to(STAGE)).replace("\\", "/")})
            print("[OpeningArtPreview] rendered", item["id"], v.get("suffix", ""), "->", out, flush=True)
        print("[OpeningArtPreview] item %s done %.1fs" % (item["id"], time.time() - t0), flush=True)
    (STAGE / ".work" / "preview_report.json").write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
