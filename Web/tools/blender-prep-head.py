# Blender headless cleanup for generated head GLBs (Seed3D or other).
# Usage: blender -b --factory-startup --python tools/blender-prep-head.py -- <config.json>
# config.json: {"jobs":[{ "src": "...", "dst": "...", "front_axis": "-Y"|"+X"|"+Y"|"-X",
#   "crop_below": 0.0..0.95 (fraction of bbox height cut off the bottom), "scale_height": 0.235 (metres),
#   "pivot_up": 0.115 (top of hair above head origin), "target_tris": 8000,
#   "rot_x": 0, "rot_y": 0, "rot_z": 0, "shift_x": 0, "shift_y": 0, "shift_z": 0 }]}
import bpy, sys, json, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
cfg = json.load(open(argv[0], encoding='utf-8-sig'))


def bbox(objs):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector(min(mn[i], w[i]) for i in range(3)); mx = Vector(max(mx[i], w[i]) for i in range(3))
    return mn, mx


for job in cfg['jobs']:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=job['src'])
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    mn, mx = bbox(meshes); size = mx - mn; H = size.z
    frac = job.get('crop_below', 0.0)
    if frac > 0:
        zc = mn.z + H * frac
        verts = [(mn.x - 2, mn.y - 2, mn.z - 2), (mx.x + 2, mn.y - 2, mn.z - 2), (mx.x + 2, mx.y + 2, mn.z - 2), (mn.x - 2, mx.y + 2, mn.z - 2),
                 (mn.x - 2, mn.y - 2, zc), (mx.x + 2, mn.y - 2, zc), (mx.x + 2, mx.y + 2, zc), (mn.x - 2, mx.y + 2, zc)]
        faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        for o in meshes:
            cm = bpy.data.meshes.new('cutter'); cm.from_pydata(verts, [], faces); cm.update()
            cutter = bpy.data.objects.new('cutter', cm); bpy.context.scene.collection.objects.link(cutter)
            mod = o.modifiers.new('cut', 'BOOLEAN'); mod.operation = 'INTERSECT'; mod.object = cutter
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(cutter, do_unlink=True)
    # join into a single mesh
    bpy.ops.object.select_all(action='DESELECT')
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active; ob.name = 'Head'
    # orient: rotate about Z so the face looks toward +Y in Blender (=> -Z in glTF/three.js)
    fa = job.get('front_axis', '-Y')
    if fa != 'auto':
        cur = {'-Y': 0.0, '+X': -90.0, '+Y': 180.0, '-X': 90.0}[fa]
        ob.rotation_euler[2] += math.radians(180.0 - cur)
    ob.rotation_euler[0] += math.radians(job.get('rot_x', 0))
    ob.rotation_euler[1] += math.radians(job.get('rot_y', 0))
    ob.rotation_euler[2] += math.radians(job.get('rot_z', 0))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    mn, mx = bbox([ob]); size = mx - mn
    k = job.get('scale_height', 0.235) / max(size.z, 1e-6)
    ob.scale = (k, k, k); bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mn, mx = bbox([ob])
    ob.location = Vector((-(mn.x + mx.x) * 0.5 + job.get('shift_x', 0), -(mn.y + mx.y) * 0.5 + job.get('shift_y', 0), job.get('pivot_up', 0.115) - mx.z + job.get('shift_z', 0)))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    mn, mx = bbox([ob]); print('PREP', os.path.basename(job['dst']), 'bbox', [round(v, 3) for v in mn], [round(v, 3) for v in mx])
    tt = job.get('target_tris', 8000)
    cur_t = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if tt and cur_t > tt * 1.1:
        m = ob.modifiers.new('dec', 'DECIMATE'); m.ratio = max(0.02, tt / cur_t); m.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier=m.name)
    # consolidate to a single material (prefer one that carries an image texture) for the JS packer
    mats = list(ob.data.materials)
    best = None
    for i, m in enumerate(mats):
        if m and m.use_nodes and any(n.type == 'TEX_IMAGE' and n.image for n in m.node_tree.nodes): best = i; break
    if best is None and mats: best = 0
    if best is not None:
        keep = mats[best]
        ob.data.materials.clear(); ob.data.materials.append(keep)
        for p in ob.data.polygons: p.material_index = 0
    # smooth shading
    for p in ob.data.polygons: p.use_smooth = True
    print('FINAL', os.path.basename(job['dst']), 'verts', len(ob.data.vertices), 'tris', sum(len(p.vertices) - 2 for p in ob.data.polygons), 'mats', len(ob.data.materials))
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=job['dst'], export_format='GLB', use_selection=True, export_animations=False, export_skins=False, export_morph=False,
                              export_yup=True, export_apply=True, export_image_format='AUTO', export_materials='EXPORT')
    print('EXPORTED', job['dst'])

