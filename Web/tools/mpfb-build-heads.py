# -*- coding: utf-8 -*-
"""Build realistic game head GLBs with MPFB2 (MakeHuman Plugin for Blender) + Blender 5.2.

Usage:
    blender -b --python tools/mpfb-build-heads.py -- <config.json>

Prerequisites (one-time, on this machine):
    * Blender 5.2 + MPFB 2.0.18 extension enabled (extensions.blender.org add-on id "mpfb").
    * MakeHuman CC0 system assets unpacked into the MPFB user data dir (skins/eyes/eyebrows/eyelashes/hair).
    * Optional community hair packs from static.makehumancommunity.org/assets/assetpacks.html.

Each job:
    1. HumanService.create_human() with macro phenotype (gender/age/race/...).
    2. Load facial targets + bake them into the mesh.
    3. Apply skin material, then add eyes / eyebrows / eyelashes / hair mhclo assets.
    4. Crop the body: keep only head + neck above (eye_z - crop_below_eyes).
    5. Bake a dedicated head-only skin atlas (Cycles diffuse colour bake onto a fresh smart-projected UV).
    6. Rebuild clean single-texture Principled materials so the GLB has simple, parseable materials.
    7. Rotate to face Blender +Y (=> -Z in three.js / glTF), scale, put eye centre at (0, eye_y, -eye_z_three).
    8. Export GLB (one node per part: Skin, Eyes, Brows, Lashes, Hair, optional Beard...).
"""
import bpy, bmesh, sys, os, json, math, time, traceback
from mathutils import Vector, Matrix
from bl_ext.user_default.mpfb.services.humanservice import HumanService
from bl_ext.user_default.mpfb.services.targetservice import TargetService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
from bl_ext.user_default.mpfb.services.assetservice import AssetService

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
cfg = json.load(open(argv[0], encoding='utf-8-sig'))
OUT = cfg['outdir']
BAKE = cfg.get('bake_dir', os.path.join(OUT, 'bake'))
os.makedirs(OUT, exist_ok=True); os.makedirs(BAKE, exist_ok=True)

# ---- target index (name -> full path) --------------------------------------
TARGET_ROOT = LocationService.get_mpfb_data("targets")
TARGETS = {}
for root, _dirs, files in os.walk(TARGET_ROOT):
    for f in files:
        if f.endswith('.target.gz') or f.endswith('.target'):
            key = f[:-len('.target.gz')] if f.endswith('.target.gz') else f[:-len('.target')]
            TARGETS[key] = os.path.join(root, f)
print("TARGET_INDEX", len(TARGETS))


def asset(sub, name):
    for r in AssetService.get_asset_roots(sub):
        p = os.path.join(r, name)
        if os.path.exists(p):
            return p
    p = AssetService.find_asset_absolute_path(name, sub)
    if not p or not os.path.exists(p):
        raise IOError("asset not found: %s/%s" % (sub, name))
    return p


def first_image(obj):
    for slot in obj.material_slots:
        m = slot.material
        if m and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image:
                    return n.image
    return None


def make_material(name, img, rough, metallic=0.0, alpha=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metallic
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.35
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    if alpha:
        nt.links.new(tex.outputs['Alpha'], bsdf.inputs['Alpha'])
        try:
            m.surface_render_method = 'DITHERED'
        except Exception:
            pass
    return m


def restyle_image(img, out_path, mode='keep', strength=1.0, rgb=None):
    """Recolour hair/brow/lash card textures (keeps alpha) and save a new PNG."""
    if mode in (None, 'keep') and not out_path:
        return img
    import numpy as np
    w, h = img.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    a = arr.reshape(-1, 4).copy()
    if mode and mode != 'keep':
        col = a[:, :3]
        lum = col[:, 0] * 0.2126 + col[:, 1] * 0.7152 + col[:, 2] * 0.0722
        vis = a[:, 3] > 0.04
        if int(vis.sum()) > 20:
            lo, hi = np.percentile(lum[vis], [4, 96])
        else:
            lo, hi = float(lum.min()), float(lum.max())
        ln = np.clip((lum - lo) / max(float(hi - lo), 1e-4), 0.0, 1.0)
        if mode == 'white':
            g = (0.56 + 0.42 * np.power(ln, 0.8)) * strength
            a[:, 0] = g * 1.0; a[:, 1] = g * 0.982; a[:, 2] = g * 0.95
        elif mode == 'grey':
            g = (0.30 + 0.42 * np.power(ln, 0.9)) * strength
            a[:, 0] = g; a[:, 1] = g * 0.99; a[:, 2] = g * 0.97
        elif mode == 'black':
            g = (0.028 + 0.155 * np.power(ln, 1.15)) * strength
            a[:, 0] = g * 1.06; a[:, 1] = g * 0.975; a[:, 2] = g * 0.915
        elif mode == 'tint' and rgb is not None:
            a[:, 0] = ln * float(rgb[0]); a[:, 1] = ln * float(rgb[1]); a[:, 2] = ln * float(rgb[2])
        elif mode == 'eye':
            # darken & mute the saturated iris while leaving the pale sclera untouched
            sat = col.max(axis=1) - col.min(axis=1)
            m = np.clip((sat - 0.06) / 0.12, 0.0, 1.0)
            newc = (lum[:, None] + (col - lum[:, None]) * 0.55) * 0.62
            a[:, :3] = col * (1.0 - m[:, None]) + newc * m[:, None]
        a[:, :3] = np.clip(a[:, :3], 0.0, 1.0)
    out = bpy.data.images.new(os.path.basename(out_path), w, h, alpha=True)
    out.colorspace_settings.name = 'sRGB'
    out.pixels.foreach_set(a.reshape(-1))
    out.file_format = 'PNG'
    out.filepath_raw = out_path
    out.save()
    loaded = bpy.data.images.load(out_path, check_existing=False)
    loaded.colorspace_settings.name = 'sRGB'
    return loaded


def adjust_image(img, out_path, sat=1.0, gain=(1.0, 1.0, 1.0), bright=1.0, contrast=1.0):
    """Colour-grade an 8-bit sRGB image in place (saturation / channel gain / brightness / contrast)."""
    import numpy as np
    w, h = img.size
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    a = arr.reshape(-1, 4)
    rgb = a[:, :3].astype(np.float32)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    rgb = lum[:, None] + (rgb - lum[:, None]) * float(sat)
    rgb = rgb * np.array(gain, dtype=np.float32) * float(bright)
    if contrast != 1.0:
        rgb = (rgb - 0.5) * float(contrast) + 0.5
    a[:, :3] = np.clip(rgb, 0.0, 1.0)
    out = bpy.data.images.new(os.path.basename(out_path), w, h, alpha=False)
    out.colorspace_settings.name = 'sRGB'
    out.pixels.foreach_set(a.reshape(-1))
    out.file_format = 'PNG'; out.filepath_raw = out_path; out.save()
    loaded = bpy.data.images.load(out_path, check_existing=False)
    loaded.colorspace_settings.name = 'sRGB'
    return loaded


def strip_eye_shell(eyes):
    """High-poly MakeHuman eyes: outer cornea shell maps to a blue-dot placeholder in the eye atlas
    (u>0.85, v<0.15) and hides the iris when drawn opaque. Drop those faces and keep the iris balls."""
    me = eyes.data
    bm_eye = bmesh.new(); bm_eye.from_mesh(me)
    uvl = bm_eye.loops.layers.uv.active
    kill = []
    for f in bm_eye.faces:
        uvs = [l[uvl].uv for l in f.loops]
        cu = sum(u.x for u in uvs) / len(uvs); cv = sum(u.y for u in uvs) / len(uvs)
        if cu > 0.85 and cv < 0.15:
            kill.append(f)
    bmesh.ops.delete(bm_eye, geom=kill, context='FACES')
    loose = [v for v in bm_eye.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm_eye, geom=loose, context='VERTS')
    bm_eye.to_mesh(me); bm_eye.free(); me.update()
    print("EYE_SHELL_REMOVED", len(kill), "faces -> kept", len(me.polygons), "polys")


def assign_single(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.material_index = 0


def bake_head_skin(bm, skin_img, bake_png, size):
    """Smart-project the cropped head mesh into a fresh UV layer and bake its albedo."""
    me = bm.data
    src_name = me.uv_layers[0].name
    me.uv_layers[0].name = "SrcUV"
    head_uv = me.uv_layers.new(name="HeadUV")
    me.uv_layers.active = head_uv
    head_uv.active_render = True

    bpy.ops.object.select_all(action='DESELECT')
    bm.select_set(True)
    bpy.context.view_layer.objects.active = bm
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.010, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')

    img = bpy.data.images.new("bake_target", size, size, alpha=False)
    img.colorspace_settings.name = 'sRGB'
    mat = bpy.data.materials.new("BakeSkin")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Roughness'].default_value = 0.6
    tex_src = nt.nodes.new('ShaderNodeTexImage'); tex_src.image = skin_img
    uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = "SrcUV"
    nt.links.new(uvn.outputs['UV'], tex_src.inputs['Vector'])
    nt.links.new(tex_src.outputs['Color'], bsdf.inputs['Base Color'])
    tex_dst = nt.nodes.new('ShaderNodeTexImage'); tex_dst.image = img
    nt.nodes.active = tex_dst
    me.materials.clear()
    me.materials.append(mat)
    for p in me.polygons:
        p.material_index = 0

    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 1
    sc.render.bake.margin = 8
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, margin=8, use_clear=True)
    img.filepath_raw = bake_png
    img.file_format = 'PNG'
    img.save()
    baked = bpy.data.images.load(bake_png, check_existing=False)
    baked.colorspace_settings.name = 'sRGB'
    me.uv_layers.remove(me.uv_layers["SrcUV"])
    final = make_material("SkinMat", baked, 0.58)
    me.materials.clear(); me.materials.append(final)
    for p in me.polygons:
        p.material_index = 0
    return baked


TEX = cfg.get('tex_dir', os.path.join(OUT, 'tex'))


def _smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _make_beard_obj(name, bm_out, mat, smooth=True):
    bm_out.normal_update()
    mesh = bpy.data.meshes.new(name)
    bm_out.to_mesh(mesh); bm_out.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def add_beard(parts, skin_ob, job, name):
    """Create beard shell + hanging fall cards + moustache in final head-local Blender space
    (+Y forward, +Z up, eye centre at (0, -eye_z3, eye_y))."""
    bcfg = job.get('beard')
    if not bcfg:
        return
    import random
    rng = random.Random(int(bcfg.get('seed', 7)))
    color = bcfg.get('color', 'dark')
    eye_y = float(job.get('eye_y', 0.016)); k = float(job.get('scale', 1.06))
    mouth_z = eye_y - 0.0710 * k
    nose_base_z = eye_y - 0.0486 * k
    chin_z = eye_y - 0.1028 * k
    fill_png = os.path.join(TEX, 'beard_mask_%s.png' % color)
    fall_png = os.path.join(TEX, 'beard_fall_%s.png' % color)
    fill_img = bpy.data.images.load(fill_png, check_existing=True)
    fall_img = bpy.data.images.load(fall_png, check_existing=True)
    fill_mat = make_material(name + "_BeardFillMat", fill_img, 0.68, alpha=True)
    fall_mat = make_material(name + "_BeardFallMat", fall_img, 0.68, alpha=True)

    def ray_front(x, z):
        hit, loc, nrm, _ = skin_ob.ray_cast(Vector((x, 0.6, z)), Vector((0.0, -1.0, 0.0)))
        if hit:
            return loc.y, Vector(nrm)
        return 0.10, Vector((0.0, 1.0, 0.0))

    # ---------------- 1. shell hugging lower face; beard outline lives in the mask texture ----
    if bcfg.get('fill_layers', 2) > 0:
        me = skin_ob.data
        layers = int(bcfg.get('fill_layers', 2))
        offsets = [0.0024, 0.0048, 0.0070][:layers]
        bm_out = bmesh.new()
        uvl = bm_out.loops.layers.uv.new("UVMap")
        for li, off in enumerate(offsets):
            vmap = {}
            for poly in me.polygons:
                c = poly.center
                x, y, z = c.x, c.y, c.z
                if y < 0.025:
                    continue
                zz = (z - eye_y) / k
                if zz > 0.014 or zz < -0.146:
                    continue
                aa = abs(math.degrees(math.atan2(x, max(y - 0.020, 0.012))))
                if aa > 76.0:
                    continue
                vs = []
                for vi in poly.vertices:
                    key = (li, vi)
                    if key not in vmap:
                        co = me.vertices[vi].co
                        vn = me.vertices[vi].normal
                        vmap[key] = bm_out.verts.new(co + vn * off * (k / 1.06))
                    vs.append(vmap[key])
                try:
                    f = bm_out.faces.new(vs)
                except ValueError:
                    continue
                for lp in f.loops:
                    p = lp.vert.co
                    a_deg = math.degrees(math.atan2(p.x, max(p.y - 0.020, 0.012)))
                    pzz = (p.z - eye_y) / k
                    lp[uvl].uv = ((a_deg + 72.0) / 144.0, (pzz + 0.140) / 0.170)
        if len(bm_out.faces):
            parts['BeardFill'] = _make_beard_obj(name + "_BeardFill", bm_out, fill_mat)
        else:
            bm_out.free()
            print("BEARD_FILL_EMPTY", name)

    # ---------------- 2. hanging chin / jaw cards ---------------------------------------
    fall_n = int(bcfg.get('fall_count', 0))
    if fall_n > 0:
        L0 = float(bcfg.get('fall_length', 0.09)); W0 = float(bcfg.get('fall_width', 0.028))
        bend = float(bcfg.get('fall_bend', 0.010))
        bm_out = bmesh.new(); uvl = bm_out.loops.layers.uv.new("UVMap")
        rows, cols = 8, 2
        for i in range(fall_n):
            t = ((i + 0.5) / fall_n) * 2.0 - 1.0
            # two staggered ranks: front rank shorter, back rank longer -> layered volume
            rank = i % 2
            xk = t * 0.054 * (0.94 + 0.06 * rng.random())
            z_top = chin_z + (0.012 + 0.034 * abs(t) ** 1.6) * k
            ys, nrm = ray_front(xk, z_top)
            start = Vector((xk, ys, z_top)) + nrm * (0.0034 * (1 + 0.5 * rank))
            L = L0 * (1.0 - 0.42 * abs(t) ** 1.5) * (1.0 + 0.11 * rank) * rng.uniform(0.92, 1.07)
            dirv = Vector((t * 0.30, 0.12 + 0.10 * (1.0 - abs(t)), -1.0)).normalized()
            yaw = t * 0.55 + (0.12 if rank else 0.0)
            side = Vector((math.cos(yaw), math.sin(yaw), 0.0))
            width0 = W0 * (1.0 - 0.16 * abs(t)) * (1.0 + 0.08 * rank)
            grid = []
            for j in range(rows + 1):
                s = j / rows
                center = start + dirv * (L * s)
                center.y += (bend * 0.9 * math.sin(math.pi * s) + 0.30 * bend * s * s) * k
                width = width0 * (1.0 - 0.46 * s ** 1.5)
                row = []
                for ci in range(cols + 1):
                    u = ci / cols - 0.5
                    p = center + side * (u * width)
                    p.y -= 0.0065 * (2.0 * u) ** 2 * (1.0 - 0.35 * s)
                    row.append(bm_out.verts.new(p))
                grid.append(row)
            for j in range(rows):
                for ci in range(cols):
                    f = bm_out.faces.new((grid[j][ci], grid[j][ci + 1], grid[j + 1][ci + 1], grid[j + 1][ci]))
                    uvs = [(ci / cols, 1.0 - j / rows), ((ci + 1) / cols, 1.0 - j / rows),
                           ((ci + 1) / cols, 1.0 - (j + 1) / rows), (ci / cols, 1.0 - (j + 1) / rows)]
                    for lp, uvval in zip(f.loops, uvs):
                        lp[uvl].uv = uvval
        ob = _make_beard_obj(name + "_BeardFall", bm_out, fall_mat)
        parts['BeardFall'] = ob

    # ---------------- 3. drooping moustache tips at the mouth corners -------------------
    mdrop = float(bcfg.get('mustache_drop', 0.0)) * k
    if mdrop > 0.004:
        mw = float(bcfg.get('mustache_width', 0.012)) * k
        bm_out = bmesh.new(); uvl = bm_out.loops.layers.uv.new("UVMap")
        segs = 8
        for sign in (-1.0, 1.0):
            x0 = sign * 0.0245 * k
            z0 = mouth_z + 0.0080 * k
            ys, _nrm = ray_front(x0, z0)
            centers = []
            for j in range(segs + 1):
                t = j / segs
                x = sign * (0.0245 + 0.0150 * _smooth(0.0, 0.45, t)) * k
                z = z0 - mdrop * (t ** 1.25) + 0.0040 * k * math.sin(math.pi * min(1.0, t * 1.4)) * (1.0 - t)
                y = ys + (0.0042 + 0.0042 * t + 0.0018 * t * t) * k
                centers.append(Vector((x, y, z)))
            grid = []
            for j in range(segs + 1):
                t = j / segs
                c = centers[j]
                w = mw * (0.85 + 0.15 * math.sin(math.pi * min(1.0, t * 1.5))) * (1.0 - 0.50 * t ** 1.6)
                row = []
                for ci in range(3):
                    u = ci / 2.0 - 0.5
                    p = c + Vector((1.0, 0.0, 0.0)) * (u * w)
                    p.y += 0.0016 * k * (1.0 - (2.0 * u) ** 2)
                    row.append(bm_out.verts.new(p))
                grid.append(row)
            for j in range(segs):
                for ci in range(2):
                    f = bm_out.faces.new((grid[j][ci], grid[j][ci + 1], grid[j + 1][ci + 1], grid[j + 1][ci]))
                    uvs = [(ci / 2.0, 1.0 - j / segs), ((ci + 1) / 2.0, 1.0 - j / segs),
                           ((ci + 1) / 2.0, 1.0 - (j + 1) / segs), (ci / 2.0, 1.0 - (j + 1) / segs)]
                    for lp, uvval in zip(f.loops, uvs):
                        lp[uvl].uv = uvval
        parts['Mustache'] = _make_beard_obj(name + "_Mustache", bm_out, fall_mat)


def build(job):
    name = job['name']
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # ---- 1. base human ------------------------------------------------------
    macro = TargetService.get_default_macro_info_dict()
    macro.update(job.get('macro', {}))
    race = job.get('race', {"asian": 1.0, "caucasian": 0.0, "african": 0.0})
    macro["race"] = race
    bm = HumanService.create_human(scale=0.1, macro_detail_dict=macro)
    # ---- 2. face targets ----------------------------------------------------
    for tname, weight in job.get('targets', {}).items():
        path = TARGETS.get(tname)
        if not path:
            print("TARGET_MISSING", name, tname); continue
        TargetService.load_target(bm, path, weight=float(weight), name=tname)
    TargetService.bake_targets(bm)
    # ---- 3. skin + assets ---------------------------------------------------
    skin_path = asset("skins", job['skin'])
    HumanService.set_character_skin(skin_path, bm, skin_type="MAKESKIN")
    skin_img = first_image(bm)
    if skin_img is None:
        raise RuntimeError("no skin image on basemesh")

    parts = {}
    e_cfg = job.get('eyes', {})
    eyes = HumanService.add_mhclo_asset(asset("eyes", e_cfg.get('asset', 'high-poly.mhclo')), bm, asset_type="Eyes", subdiv_levels=1, material_type="MAKESKIN")
    strip_eye_shell(eyes)
    parts['Eyes'] = eyes
    brows = HumanService.add_mhclo_asset(asset("eyebrows", job.get('eyebrows', {}).get('asset', 'eyebrow001.mhclo')), bm, asset_type="Eyebrows", subdiv_levels=1, material_type="MAKESKIN")
    parts['Brows'] = brows
    lashes = HumanService.add_mhclo_asset(asset("eyelashes", job.get('eyelashes', {}).get('asset', 'eyelashes01.mhclo')), bm, asset_type="Eyelashes", subdiv_levels=1, material_type="MAKESKIN")
    parts['Lashes'] = lashes
    hair_cfg = job.get('hair')
    if hair_cfg:
        hair = HumanService.add_mhclo_asset(asset("hair", hair_cfg['asset']), bm, asset_type="Hair", subdiv_levels=hair_cfg.get('subdiv', 1), material_type="MAKESKIN")
        parts['Hair'] = hair

    # ---- eye reference ------------------------------------------------------
    ep = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    ec = Vector((sum(p.x for p in ep) / len(ep), sum(p.y for p in ep) / len(ep), sum(p.z for p in ep) / len(ep)))
    ex, ey, ez = ec.x, ec.y, ec.z
    print("EYE_CENTER_LOCAL", name, [round(v, 4) for v in ec])

    # ---- 4. crop body -> head + neck (clean plane cut) ----------------------
    zcut = ez - float(job.get('crop_below_eyes', 0.125))
    me = bm.data
    bmesh_data = bmesh.new(); bmesh_data.from_mesh(me)
    geom = list(bmesh_data.verts) + list(bmesh_data.edges) + list(bmesh_data.faces)
    bmesh.ops.bisect_plane(bmesh_data, geom=geom, dist=1e-6, plane_co=(0.0, 0.0, zcut), plane_no=(0.0, 0.0, 1.0), clear_inner=True, clear_outer=False)
    loose = [v for v in bmesh_data.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bmesh_data, geom=loose, context='VERTS')
    bmesh_data.to_mesh(me); bmesh_data.free(); me.update()
    print("CROP", name, "zcut %.3f remaining verts %d polys %d" % (zcut, len(me.vertices), len(me.polygons)))

    # ---- 5. bake head skin atlas -------------------------------------------
    bake_size = int(job.get('bake_size', 1024))
    bake_png = os.path.join(BAKE, name + "_skin.png")
    baked = bake_head_skin(bm, skin_img, bake_png, bake_size)
    adj = job.get('skin_adjust')
    if adj:
        baked = adjust_image(baked, os.path.join(BAKE, name + "_skin_adj.png"), sat=adj.get('sat', 1.0), gain=adj.get('gain', (1.0, 1.0, 1.0)),
                             bright=adj.get('bright', 1.0), contrast=adj.get('contrast', 1.0))
        fm = bm.data.materials[0]
        for n in fm.node_tree.nodes:
            if n.type == 'TEX_IMAGE':
                n.image = baked
    parts['Skin'] = bm

    # ---- 6. clean + recoloured materials for asset parts --------------------
    style = job.get('restyle', {})
    eye_tex = e_cfg.get('texture')
    if eye_tex:
        eye_img = bpy.data.images.load(asset("eyes", os.path.join("materials", eye_tex)), check_existing=True)
    else:
        eye_img = first_image(eyes)
    eye_img = restyle_image(eye_img, os.path.join(BAKE, name + "_eyes.png"), 'eye')
    assign_single(eyes, make_material("EyesMat", eye_img, 0.10, 0.0))

    def restyled(part, img, default_mode='keep'):
        rc = style.get(part, {})
        mode = rc.get('mode', default_mode)
        return restyle_image(img, os.path.join(BAKE, "%s_%s.png" % (name, part.lower())), mode, float(rc.get('strength', 1.0)), rc.get('rgb'))

    assign_single(brows, make_material("BrowsMat", restyled('Brows', first_image(brows)), 0.62, alpha=True))
    assign_single(lashes, make_material("LashesMat", restyled('Lashes', first_image(lashes)), 0.62, alpha=True))
    if 'Hair' in parts:
        assign_single(hair, make_material("HairMat", restyled('Hair', first_image(hair), hair_cfg.get('mode', 'keep')), 0.56, alpha=True))

    # ---- 7. normalise orientation/scale/position ----------------------------
    k = float(job.get('scale', 1.06))
    eye_y = float(job.get('eye_y', 0.016))
    eye_z3 = float(job.get('eye_z', -0.098))          # three.js z of eye centre
    R = Matrix.Rotation(math.pi, 4, 'Z')              # face +Y in Blender => -Z in glTF
    T = Matrix.Translation(Vector((0.0, -eye_z3, eye_y))) @ Matrix.Scale(k, 4) @ R @ Matrix.Translation(-Vector((ex, ey, ez)))
    for part_name, ob in parts.items():
        ob.data.transform(T)
        ob.matrix_world = Matrix.Identity(4)
        ob.name = "%s_%s" % (name, part_name)
        ob.data.name = ob.name
        ob.data.update()

    # optional beard (shell + hanging cards + moustache) built on the transformed head
    add_beard(parts, bm, job, name)

    # report bounding boxes (Blender coords after transform)
    for part_name, ob in parts.items():
        xs = [v.co.x for v in ob.data.vertices]; ys = [v.co.y for v in ob.data.vertices]; zs = [v.co.z for v in ob.data.vertices]
        print("PART %-6s %-10s verts %5d polys %5d  x[%.3f,%.3f] y[%.3f,%.3f] z[%.3f,%.3f]" % (
            name, part_name, len(ob.data.vertices), len(ob.data.polygons), min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))

    # ---- 8. export GLB ------------------------------------------------------
    bpy.ops.object.select_all(action='DESELECT')
    for ob in parts.values():
        ob.select_set(True)
    bpy.context.view_layer.objects.active = bm
    dst = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=dst, export_format='GLB', use_selection=True, export_animations=False,
                              export_skins=False, export_morph=False, export_yup=True, export_apply=True,
                              export_image_format='AUTO', export_materials='EXPORT')
    print("EXPORTED %s  %.2f MB  %.1fs" % (dst, os.path.getsize(dst) / 1048576.0, time.time() - t0))


for job in cfg['heads']:
    try:
        build(job)
    except Exception as e:
        print("BUILD_FAIL", job.get('name'), repr(e))
        traceback.print_exc()
print("ALL_DONE")
