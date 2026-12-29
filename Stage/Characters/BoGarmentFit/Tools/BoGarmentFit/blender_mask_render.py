"""Blender headless flat-ID render + visible leg-skin pixel metrics (offline evidence only).

Usage:
  blender -b --factory-startup --python blender_mask_render.py -- posed.npz metrics.json [png_prefix]

posed.npz keys: body1_v, body1_t, body1_tri_is_leg, wd_v, wd_t, wd_tile
Materials (emission, 1 sample, box filter): leg skin = red, arm/hand skin = magenta, robe(tile0) = green,
wraps(tile4) = cyan, everything else (cloak/hide/leather/sash/bronze/dark) = blue. Background black.
ROIs are in pixels for 480x640 ortho 1.9m centered at z=0.90m, |x|<=0.30m:
  skirt zone: z 0.35..0.80 m   (robe/knee/thigh coverage region)
  feet zone : z 0.00..0.35 m   (ankles/boots; informational)
No UE execution; Cycles CPU only.
"""
import sys
import pathlib
import json
import math
import numpy as np
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
npz_path = pathlib.Path(argv[0])
out_json = pathlib.Path(argv[1])
png_prefix = argv[2] if len(argv) > 2 else None
d = np.load(npz_path, allow_pickle=False)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 1
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 0
scene.cycles.pixel_filter_type = "BOX"
scene.cycles.filter_width = 0.01
W, H = 480, 640
scene.render.resolution_x = W
scene.render.resolution_y = H
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0
scene.view_settings.gamma = 1.0
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.0


def emat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*rgb, 1)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


M_LEGSKIN = emat("legskin", (1.0, 0.0, 0.0))
M_ARMSKIN = emat("armskin", (1.0, 0.0, 1.0))
M_ROBE = emat("robe", (0.0, 1.0, 0.0))
M_WRAP = emat("wrap", (0.0, 1.0, 1.0))
M_OTHER = emat("other", (0.0, 0.0, 1.0))


def add_mesh(name, verts, tris, face_mat, mats):
    me = bpy.data.meshes.new(name)
    v = np.asarray(verts, float) * 0.01
    v = np.stack([v[:, 0], -v[:, 1], v[:, 2]], axis=1)  # UE (x,y,z) cm -> Blender (x,-y,z) m, character front = -Y
    me.from_pydata(v.tolist(), [], np.asarray(tris, int).tolist())
    me.update()
    for m in mats:
        me.materials.append(m)
    for poly, mi in zip(me.polygons, face_mat):
        poly.material_index = int(mi)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


bv = d["body1_v"]
bt = d["body1_t"]
is_leg = d["body1_tri_is_leg"] if "body1_tri_is_leg" in d.files else np.ones(len(bt), bool)
add_mesh("body", bv, bt, np.where(is_leg, 0, 1), [M_LEGSKIN, M_ARMSKIN])
wv = d["wd_v"]
wt = d["wd_t"]
tile = d["wd_tile"]
tt = tile[wt[:, 0]]
fmat = np.full(len(wt), 4)
fmat[tt == 0] = 2
fmat[tt == 4] = 3
add_mesh("wardrobe", wv, wt, fmat, [M_OTHER, M_OTHER, M_ROBE, M_WRAP, M_OTHER])

cam_data = bpy.data.cameras.new("Cam")
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = "ORTHO"
cam_data.ortho_scale = 1.9
views = {
    "front": ((0.0, -3.0, 0.9), (math.radians(90), 0, 0)),
    "back": ((0.0, 3.0, 0.9), (math.radians(90), 0, math.radians(180))),
    "side_l": ((3.0, 0.0, 0.9), (math.radians(90), 0, math.radians(90))),
    "side_r": ((-3.0, 0.0, 0.9), (math.radians(90), 0, math.radians(-90))),
    "3q_fl": ((2.1, -2.1, 0.95), (math.radians(88), 0, math.radians(45))),
    "3q_fr": ((-2.1, -2.1, 0.95), (math.radians(88), 0, math.radians(-45))),
    "3q_bl": ((2.1, 2.1, 0.95), (math.radians(88), 0, math.radians(135))),
    "3q_br": ((-2.1, 2.1, 0.95), (math.radians(88), 0, math.radians(-135))),
}


def row_of_z(z):
    return int(round(H / 2 + (0.90 - z) / 1.9 * H))


row_belt = row_of_z(0.80)
row_low = row_of_z(0.35)
px_per_m = W / (1.9 * W / H)
x_roi = int(round(0.30 * px_per_m))
res = {"npz": str(npz_path), "resolution": [W, H], "rows": {"z080": row_belt, "z035": row_low}, "views": {}}
tmp_png = out_json.with_suffix(".tmp.png")
for vname, (loc, rot) in views.items():
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = str(tmp_png)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(tmp_png))
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)[::-1]  # top row first
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    legs = (r > 0.75) & (g < 0.25) & (b < 0.25)
    x0 = max(0, W // 2 - x_roi)
    x1 = min(W, W // 2 + x_roi)
    skirt = legs[row_belt:row_low, x0:x1]
    feet = legs[row_low:, x0:x1]
    res["views"][vname] = {
        "leg_skin_px_skirt": int(skirt.sum()),
        "leg_skin_px_feet": int(feet.sum()),
        "leg_skin_px_roi": int(legs[row_belt:, x0:x1].sum()),
        "leg_skin_px_total": int(legs.sum()),
    }
    if png_prefix:
        scene.render.filepath = f"{png_prefix}_{vname}.png"
        bpy.ops.render.render(write_still=True)
    bpy.data.images.remove(img)
    try:
        tmp_png.unlink()
    except Exception:
        pass
out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print("MASK_RESULT", json.dumps({k: [v["leg_skin_px_skirt"], v["leg_skin_px_feet"]] for k, v in res["views"].items()}))
