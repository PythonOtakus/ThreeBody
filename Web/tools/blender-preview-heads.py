# -*- coding: utf-8 -*-
"""Studio preview for head GLBs facing three.js -Z (Blender +Y after glTF import).
Usage: blender -b --factory-startup --python tools/blender-preview-heads.py -- <glb> <out_prefix> [size_px]
Renders <out_prefix>-front.jpg, -q.jpg (3/4), -side.jpg, -back.jpg.
"""
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
glb, prefix = argv[0], argv[1]
px = int(argv[2]) if len(argv) > 2 else 640

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
bpy.context.view_layer.update()

mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
for o in bpy.context.scene.objects:
    if o.type != 'MESH':
        continue
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        mn = Vector(min(mn[i], w[i]) for i in range(3)); mx = Vector(max(mx[i], w[i]) for i in range(3))
center = (mn + mx) * 0.5
size = mx - mn
print('PREVIEW bbox', [round(v, 3) for v in mn], [round(v, 3) for v in mx], 'size', [round(v, 3) for v in size])

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
try:
    scene.eevee.taa_render_samples = 32
except Exception:
    pass
scene.render.resolution_x = px; scene.render.resolution_y = px
scene.render.image_settings.file_format = 'JPEG'; scene.render.image_settings.quality = 92
try:
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass
scene.view_settings.exposure = 0.0

world = bpy.data.worlds.new('W'); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.11, 0.12, 0.145, 1); bg.inputs[1].default_value = 0.85

target = Vector((center.x, center.y, center.z + size.z * 0.02))
dist = max(size.x, size.y, size.z) * 2.05 + 0.22

def polar(az_deg, radius, dz):
    a = math.radians(az_deg)
    # az 0 = front of character = Blender +Y
    return Vector((target.x + math.sin(a) * radius, target.y + math.cos(a) * radius, target.z + dz))

lights = []
for nm, az, rad, dz, energy, sz, col in [
    ('Key', -32, dist * 1.05, 0.28, 24.0, 0.75, (1.0, 0.94, 0.86)),
    ('Fill', 42, dist * 1.05, 0.05, 9.0, 1.1, (0.78, 0.86, 1.0)),
    ('Rim', 155, dist * 0.95, 0.34, 30.0, 0.55, (1.0, 0.9, 0.78)),
    ('Eye', 0, dist * 1.2, -0.05, 3.5, 0.4, (1.0, 1.0, 1.0)),
]:
    ld = bpy.data.lights.new(nm, 'AREA'); ld.energy = energy; ld.size = sz; ld.color = col
    lo = bpy.data.objects.new(nm, ld); scene.collection.objects.link(lo); lights.append((lo, az, rad, dz))

cam_d = bpy.data.cameras.new('Cam'); cam_d.lens = 90
cam = bpy.data.objects.new('Cam', cam_d); scene.collection.objects.link(cam); scene.camera = cam

for tag, az in [('front', 0), ('q', -34), ('side', -88), ('back', 155)]:
    cpos = polar(az, dist, size.z * 0.03)
    cam.location = cpos
    cam.rotation_euler = (target - cpos).to_track_quat('-Z', 'Y').to_euler()
    for lo, laz, rad, dz in lights:
        lo.location = polar(laz + az, rad, dz)
        lo.rotation_euler = (target - Vector(lo.location)).to_track_quat('-Z', 'Y').to_euler()
    scene.render.filepath = '%s-%s.jpg' % (prefix, tag)
    bpy.ops.render.render(write_still=True)
print('PREVIEW_DONE')
