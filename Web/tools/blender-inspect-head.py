# Blender headless inspection + preview render for a GLB model.
# Usage: blender -b --factory-startup --python tools/blender-inspect-head.py -- <file.glb> <out_prefix>
import bpy, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
src, out_prefix = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
try:
    bpy.ops.import_scene.gltf(filepath=src)
except Exception as e:
    print('IMPORT_FAIL', e); sys.exit(1)

meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector((min(mn[i], w[i]) for i in range(3))); mx = Vector((max(mx[i], w[i]) for i in range(3)))
size = mx - mn; center = (mn + mx) / 2
print('OBJECTS', len(bpy.context.scene.objects), 'MESHES', len(meshes))
for o in meshes:
    me = o.data
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print('MESH', o.name, 'verts', len(me.vertices), 'tris', tris, 'mats', [m.name if m else None for m in me.materials], 'dims', [round(v, 3) for v in o.dimensions])
print('BBOX min', [round(v, 3) for v in mn], 'max', [round(v, 3) for v in mx], 'size', [round(v, 3) for v in size])
for m in bpy.data.materials:
    print('MAT', m.name, 'use_nodes', m.use_nodes)
for img in bpy.data.images:
    print('IMAGE', img.name, img.size[:], img.filepath)

# ---- preview renders: turntable of 4 views ----
scene = bpy.context.scene
for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE', 'BLENDER_WORKBENCH'):
    try:
        scene.render.engine = eng; break
    except Exception:
        continue
print('ENGINE', scene.render.engine)
try:
    scene.eevee.taa_render_samples = 16
except Exception:
    pass
world = bpy.data.worlds.new('W'); scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
if bg: bg.inputs[0].default_value = (0.22, 0.22, 0.24, 1); bg.inputs[1].default_value = 1.0
# key light
ld = bpy.data.lights.new('Key', 'SUN'); ld.energy = 3.5
lo = bpy.data.objects.new('Key', ld); scene.collection.objects.link(lo); lo.rotation_euler = (math.radians(55), 0, math.radians(25))
cam_d = bpy.data.cameras.new('Cam'); cam = bpy.data.objects.new('Cam', cam_d); scene.collection.objects.link(cam); scene.camera = cam
cam_d.lens = 70
scene.render.resolution_x = 480; scene.render.resolution_y = 480; scene.render.image_settings.file_format = 'JPEG'

def look(cam, pos, target):
    cam.location = pos
    d = (Vector(target) - Vector(pos)); cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

dist = max(size) * 2.6
for i, ang in enumerate((0, 45, 90, 180)):
    a = math.radians(ang)
    look(cam, (center.x + math.sin(a) * dist, center.y - math.cos(a) * dist, center.z + size.z * 0.15), center)
    scene.render.filepath = '%s-%d.jpg' % (out_prefix, ang)
    bpy.ops.render.render(write_still=True)
print('PREVIEWS_DONE');
