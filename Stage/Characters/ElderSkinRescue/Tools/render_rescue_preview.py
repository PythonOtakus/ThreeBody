# -*- coding: utf-8 -*-
"""Offline CPU preview: Rescue FBX garment on real Body FBX mannequin (rest pose, front/back).
Run: E:/Blender/blender.exe -b --factory-startup -t 2 --python render_rescue_preview.py
"""
import bpy
import math
import pathlib
from mathutils import Vector

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderSkinRescue")
EG = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
PREV = STAGE / "Previews"
PREV.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
# body first
bpy.ops.import_scene.fbx(filepath=str(EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"), use_anim=False)
body_meshes = [o for o in scene.objects if o.type == "MESH"]
body = max(body_meshes, key=lambda o: len(o.data.vertices))
for o in body_meshes:
    if o is not body:
        o.hide_render = True
mat_body = bpy.data.materials.new("M_Body_Mannequin"); mat_body.use_nodes = True
bsdf = mat_body.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.30, 0.26, 0.23, 1.0); bsdf.inputs["Roughness"].default_value = 0.75
body.data.materials.clear(); body.data.materials.append(mat_body)

# rescue garments
before = set(scene.objects)
bpy.ops.import_scene.fbx(filepath=str(STAGE / "Deliver/SK_Wenwang_ElderGarments_Rescue.fbx"), use_anim=False)
new_objs = [o for o in scene.objects if o not in before]
garment = next(o for o in new_objs if o.type == "MESH")
for o in new_objs:
    if o.type == "ARMATURE":
        o.hide_render = True
palette = {
    "M_Elder_Hemp": ((0.42, 0.31, 0.18, 1), 0.9, 0.0),
    "M_Elder_Leather": ((0.17, 0.10, 0.06, 1), 0.65, 0.0),
    "M_Elder_Rope": ((0.52, 0.40, 0.24, 1), 0.95, 0.0),
    "M_Elder_Bronze": ((0.38, 0.30, 0.13, 1), 0.4, 0.85),
    "M_Elder_FurPelt": ((0.30, 0.27, 0.24, 1), 1.0, 0.0),
    "M_Elder_Wood": ((0.20, 0.12, 0.06, 1), 0.7, 0.0),
}
for i, m in enumerate(garment.data.materials):
    if not m:
        continue
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    col, rough, metal = palette.get(m.name, ((0.4, 0.35, 0.3, 1), 0.8, 0.0))
    b.inputs["Base Color"].default_value = col; b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal

# ground
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, -0.002))
ground = bpy.context.object; gm = bpy.data.materials.new("M_Ground"); gm.use_nodes = True
gb = gm.node_tree.nodes.get("Principled BSDF"); gb.inputs["Base Color"].default_value = (0.55, 0.52, 0.48, 1); gb.inputs["Roughness"].default_value = 0.9
ground.data.materials.append(gm)

# world + lights
world = bpy.data.worlds.new("W"); scene.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.62, 0.70, 1); world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
sun_data = bpy.data.lights.new("Key", "SUN"); sun_data.energy = 3.2; sun_data.angle = math.radians(8)
sun = bpy.data.objects.new("Key", sun_data); scene.collection.objects.link(sun); sun.rotation_euler = (math.radians(55), 0, math.radians(35))
fill_data = bpy.data.lights.new("Fill", "AREA"); fill_data.energy = 120; fill_data.size = 4
fill = bpy.data.objects.new("Fill", fill_data); scene.collection.objects.link(fill); fill.location = (-2.5, -2.5, 2.2); fill.rotation_euler = (math.radians(55), 0, math.radians(-45))

cam_data = bpy.data.cameras.new("Cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = 2.0
cam = bpy.data.objects.new("Cam", cam_data); scene.collection.objects.link(cam); scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"; scene.cycles.samples = 12; scene.cycles.use_denoising = False
scene.render.resolution_x = 640; scene.render.resolution_y = 820; scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"

def look(cam_loc, target):
    cam.location = Vector(cam_loc)
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

for nm, loc in (("rescue_rest_front.png", (0.0, -4.2, 0.86)), ("rescue_rest_back.png", (0.0, 4.2, 0.86))):
    look(loc, (0.0, 0.0, 0.80))
    if nm.endswith("back.png"):
        sun.rotation_euler = (math.radians(55), 0, math.radians(180 - 35))
        fill.location = (2.5, 2.5, 2.2); fill.rotation_euler = (math.radians(55), 0, math.radians(135))
    scene.render.filepath = str(PREV / nm)
    bpy.ops.render.render(write_still=True)
    print("RENDERED", PREV / nm)
