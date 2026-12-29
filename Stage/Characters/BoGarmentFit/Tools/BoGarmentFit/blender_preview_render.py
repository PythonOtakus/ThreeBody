"""Blender headless shaded previews (Cycles CPU) for offline before/after evidence.

Usage:
  blender -b --factory-startup --python blender_preview_render.py -- posed.npz out_prefix [front,side,back,3q]
Renders flat-material previews only (no textures; geometry/weights from real assets + reconstructed poses).
"""
import sys
import pathlib
import math
import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
npz_path = pathlib.Path(argv[0])
out_prefix = argv[1]
want = set((argv[2] if len(argv) > 2 else "front,side,back,3q").split(","))
d = np.load(npz_path, allow_pickle=False)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 10
scene.cycles.use_denoising = False
scene.render.resolution_x = 600
scene.render.resolution_y = 840
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.75, 0.78, 0.84, 1)
bg.inputs[1].default_value = 1.0


def srgb(c):
    c = np.clip(np.asarray(c, float), 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mat(name, rgb, rough=0.85):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb(rgb), 1)
    b.inputs["Roughness"].default_value = rough
    return m


M_SKIN = mat("skin", (0.86, 0.58, 0.42), 0.75)
MATS = [
    mat("robe", (0.62, 0.55, 0.43), 0.92),
    mat("tile1", (0.48, 0.44, 0.50), 0.92),
    mat("dark", (0.25, 0.22, 0.20), 0.85),
    mat("leather", (0.36, 0.27, 0.20), 0.85),
    mat("wrap", (0.68, 0.63, 0.55), 0.92),
    mat("sash", (0.50, 0.30, 0.22), 0.9),
]


def add_mesh(name, verts, tris, face_mats, mats):
    me = bpy.data.meshes.new(name)
    v = np.asarray(verts, float) * 0.01
    v = np.stack([v[:, 0], -v[:, 1], v[:, 2]], axis=1)
    me.from_pydata(v.tolist(), [], np.asarray(tris, int).tolist())
    me.update()
    for m in mats:
        me.materials.append(m)
    if len(mats) > 1:
        for poly, mi in zip(me.polygons, face_mats):
            poly.material_index = int(mi)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


add_mesh("body", d["body1_v"], d["body1_t"], np.zeros(len(d["body1_t"]), int), [M_SKIN])
wv = d["wd_v"]
wt = d["wd_t"]
tile = d["wd_tile"]
tt = tile[wt[:, 0]]
fmat = np.zeros(len(wt), int)
fmat[tt == 1] = 1
fmat[(tt == 3) | (tt == 6) | (tt == 7)] = 2
fmat[tt == 4] = 4
fmat[tt == 5] = 5
add_mesh("wardrobe", wv, wt, fmat, MATS)

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = "ORTHO"
cam_data.ortho_scale = 1.92
sun = bpy.data.lights.new("Sun", "SUN")
sun.energy = 3.0
so = bpy.data.objects.new("Sun", sun)
scene.collection.objects.link(so)
so.rotation_euler = (math.radians(55), 0, math.radians(25))
scene.render.image_settings.file_format = "PNG"
view_defs = {
    "front": ((0.0, -3.0, 0.90), (math.radians(90), 0, 0)),
    "side": ((-3.0, 0.0, 0.90), (math.radians(90), 0, math.radians(-90))),
    "back": ((0.0, 3.0, 0.90), (math.radians(90), 0, math.radians(180))),
    "3q": ((2.1, -2.1, 1.0), (math.radians(84), 0, math.radians(45))),
}
for vname in ("front", "side", "back", "3q"):
    if vname not in want:
        continue
    loc, rot = view_defs[vname]
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = f"{out_prefix}_{vname}.png"
    bpy.ops.render.render(write_still=True)
print("PREVIEW_DONE", out_prefix)
