"""Build final Bo wardrobe scene, render previews, and export GLB files.

Run under Blender:
  E:\\Blender\\blender.exe -b --factory-startup --python render_bo_wardrobe.py -- [--quick] [--no-glb]
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bo_dna  # noqa: E402
import bo_export  # noqa: E402
import build_bo_wardrobe as bw  # noqa: E402


def make_atlas_material(name="M_BoWardrobePreview"):
    tex_dir = ROOT / "Assets" / "Textures"
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")

    def tex(path, non_color=False, label=None):
        n = nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(path), check_existing=True)
        if non_color:
            n.image.colorspace_settings.name = 'Non-Color'
        n.label = label or n.image.name
        n.interpolation = 'Linear'
        return n

    t_bc = tex(tex_dir / "T_BoWardrobe_BC.png", False, "BC")
    t_n = tex(tex_dir / "T_BoWardrobe_N_GL.png", True, "Normal GL")
    t_orm = tex(tex_dir / "T_BoWardrobe_ORM.png", True, "ORM")
    col_attr = nodes.new("ShaderNodeVertexColor"); col_attr.layer_name = "Col"
    # base = BC * vertex color * (0.62 + 0.38 * AO)
    sep = nodes.new("ShaderNodeSeparateColor"); links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    ao_f = nodes.new("ShaderNodeMath"); ao_f.operation = 'MULTIPLY_ADD'
    links.new(sep.outputs["Red"], ao_f.inputs[0]); ao_f.inputs[1].default_value = 0.38; ao_f.inputs[2].default_value = 0.62
    mix1 = nodes.new("ShaderNodeMixRGB"); mix1.blend_type = 'MULTIPLY'; mix1.inputs[0].default_value = 1.0
    links.new(t_bc.outputs["Color"], mix1.inputs[1]); links.new(col_attr.outputs["Color"], mix1.inputs[2])
    mix2 = nodes.new("ShaderNodeMixRGB"); mix2.blend_type = 'MULTIPLY'; mix2.inputs[0].default_value = 1.0
    links.new(mix1.outputs["Color"], mix2.inputs[1]); links.new(ao_f.outputs[0], mix2.inputs[2])
    links.new(mix2.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nrm = nodes.new("ShaderNodeNormalMap"); nrm.inputs["Strength"].default_value = 0.85
    links.new(t_n.outputs["Color"], nrm.inputs["Color"]); links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])
    m.use_backface_culling = False
    return m


def create_blender_mesh(name, comb, mat, use_atlas=True):
    V = comb["V"].copy(); V[:, 0] *= -0.01; V[:, 1] *= 0.01; V[:, 2] *= 0.01  # UE cm -> model metres
    T = comb["T"]
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], T.tolist())
    me.update()
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    loops = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", loops)
    uv_layer = me.uv_layers.new(name="UVMap")
    U = comb["UV"][loops].astype(np.float32).copy()
    U[:, 1] = 1.0 - U[:, 1]  # UE v(top=0) -> Blender GL v(bottom=0)
    uv_layer.data.foreach_set("uv", U.ravel())
    col_attr = me.color_attributes.new(name="Col", type='FLOAT_COLOR', domain='CORNER')
    col_attr.data.foreach_set("color", comb["C"][loops].astype(np.float32).ravel())
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def make_body_object(B, name="Bo_Proxy_Body_Preview"):
    me = bpy.data.meshes.new(name)
    me.from_pydata(B.body_pos.tolist(), [], B.body_tris.tolist()); me.update()
    for p in me.polygons: p.use_smooth = True
    mat = bpy.data.materials.new("BoProxySkinPreview"); mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (0.40, 0.30, 0.24, 1.0)
    bs.inputs["Roughness"].default_value = 0.68
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    return ob


def setup_scene(quick=False):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 24 if quick else 56
    sc.cycles.use_denoising = False
    sc.render.resolution_x = 760 if quick else 920
    sc.render.resolution_y = 1000 if quick else 1200
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.film_transparent = False
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        sc.view_settings.view_transform = 'Standard'
    sc.view_settings.exposure = -0.05
    w = bpy.data.worlds.new("WardrobeWorld"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.020, 0.023, 0.030, 1.0)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.55

    def add_area(name, loc, energy, size, color=(1, 1, 1), target=(0, 0, 1.0)):
        d = bpy.data.lights.new(name, 'AREA'); d.energy = energy; d.size = size; d.color = color
        o = bpy.data.objects.new(name, d); bpy.context.collection.objects.link(o); o.location = loc
        o.rotation_euler = (Vector(target) - o.location).to_track_quat('-Z', 'Y').to_euler()
        return o
    add_area("Key_Warm", (2.0, 2.4, 2.7), 135, 2.0, (1.0, 0.88, 0.72))
    add_area("Fill_Cool", (-2.6, 2.0, 1.5), 42, 2.6, (0.68, 0.80, 1.0))
    add_area("Rim_Cool", (0.6, -2.6, 2.5), 130, 1.8, (0.72, 0.84, 1.0))
    add_area("Back_Fill", (-2.2, -2.0, 1.7), 40, 2.4, (1.0, 0.80, 0.62))
    cam_d = bpy.data.cameras.new("PreviewCam"); cam_d.lens = 72
    cam = bpy.data.objects.new("PreviewCam", cam_d); bpy.context.collection.objects.link(cam)
    sc.camera = cam
    return cam


def add_floor():
    gm = bpy.data.meshes.new("StudioFloor")
    gm.from_pydata([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)], [], [(0, 1, 2), (0, 2, 3)]); gm.update()
    go = bpy.data.objects.new("StudioFloor", gm); bpy.context.collection.objects.link(go)
    fm = bpy.data.materials.new("StudioFloorMat"); fm.use_nodes = True
    fb = fm.node_tree.nodes.get("Principled BSDF"); fb.inputs["Base Color"].default_value = (0.045, 0.042, 0.040, 1); fb.inputs["Roughness"].default_value = 0.93
    gm.materials.append(fm)
    return go


def look(cam, loc, tgt, lens=72):
    cam.data.lens = lens
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()


def render_view(sc, cam, path, loc, tgt, lens=72):
    look(cam, loc, tgt, lens)
    sc.render.filepath = str(path)
    t = time.time(); bpy.ops.render.render(write_still=True); print("RENDER", path.name, round(time.time() - t, 1), "s", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    quick = "--quick" in argv
    do_glb = "--no-glb" not in argv
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t0 = time.time()
    B = bw.Builder(); bw.build_all(B)
    print("BUILD_DONE", round(time.time() - t0, 1), "s verts", sum(len(p.verts) for p in B.pieces),
          "tris", sum(len(p.tris) for p in B.pieces), flush=True)
    comb = bo_export.combine_pieces(B)
    mat = make_atlas_material()
    outfit = create_blender_mesh("Bo_Follower_Wardrobe", comb, mat)
    body = make_body_object(B)
    add_floor()
    cam = setup_scene(quick)
    out = ROOT / "Docs" / "preview"; out.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    views = [
        ("01_front.png", (0.0, 4.15, 1.12), (0, 0, 0.94), 72),
        ("02_three_quarter.png", (1.65, 3.65, 1.20), (0, 0, 0.93), 72),
        ("03_back.png", (0.0, -4.15, 1.15), (0, 0, 0.94), 72),
        ("04_back_three_quarter.png", (-1.55, -3.70, 1.22), (0, 0, 0.93), 72),
        ("05_upper_closeup.png", (0.55, 2.35, 1.42), (0.00, 0.0, 1.27), 82),
        ("06_lower_closeup.png", (0.70, 2.30, 0.72), (0.02, 0.0, 0.60), 82),
    ]
    if quick:
        views = views[:3]
    for fn, loc, tgt, lens in views:
        render_view(sc, cam, out / fn, loc, tgt, lens)

    if do_glb:
        exp = ROOT / "Assets" / "Export"; exp.mkdir(parents=True, exist_ok=True)
        # hide helpers, export outfit only
        for o in list(bpy.data.objects):
            o.select_set(False)
        body.hide_render = True; body.hide_viewport = True
        outfit.select_set(True); bpy.context.view_layer.objects.active = outfit
        try:
            bpy.ops.export_scene.gltf(filepath=str(exp / "Bo_Follower_Outfit.glb"), export_format='GLB',
                                      use_selection=True, export_apply=True, export_image_format='JPEG',
                                      export_jpeg_quality=86, export_texcoords=True, export_normals=True,
                                      export_vertex_color='ACTIVE' if hasattr(bpy.ops.export_scene, 'x') else 'MATERIAL',
                                      export_materials='EXPORT')
        except TypeError:
            bpy.ops.export_scene.gltf(filepath=str(exp / "Bo_Follower_Outfit.glb"), export_format='GLB',
                                      use_selection=True, export_apply=True, export_image_format='JPEG',
                                      export_jpeg_quality=86, export_texcoords=True, export_normals=True,
                                      export_materials='EXPORT')
        print("EXPORTED outfit glb", (exp / "Bo_Follower_Outfit.glb").stat().st_size, flush=True)
        # standalone canonical bronze short sword prop
        outfit.select_set(False); outfit.hide_render = True; outfit.hide_viewport = True
        canon = B.extra_exports.get("Bo_BronzeSword", [])
        if canon:
            ccomb = bo_export.combine_pieces(B, canon)
            sword = create_blender_mesh("Bo_BronzeSword", ccomb, mat)
            sword.location = (0.62, 0.0, 1.0)  # keep in bounds for a tiny prop preview render if desired
            sword.select_set(True); bpy.context.view_layer.objects.active = sword
            try:
                bpy.ops.export_scene.gltf(filepath=str(exp / "Bo_BronzeSword.glb"), export_format='GLB',
                                          use_selection=True, export_apply=True, export_image_format='JPEG',
                                          export_jpeg_quality=86, export_materials='EXPORT')
            except TypeError:
                bpy.ops.export_scene.gltf(filepath=str(exp / "Bo_BronzeSword.glb"), export_format='GLB',
                                          use_selection=True, export_apply=True, export_image_format='JPEG',
                                          export_jpeg_quality=86, export_materials='EXPORT')
            print("EXPORTED sword glb", (exp / "Bo_BronzeSword.glb").stat().st_size, flush=True)
    print("ALL_DONE", round(time.time() - t0, 1), "s", flush=True)


if __name__ == "__main__":
    main()
