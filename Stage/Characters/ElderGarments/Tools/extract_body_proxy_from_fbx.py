# -*- coding: utf-8 -*-
"""Extract a body proxy NPZ (same schema as body_proxy_m_tal_nrw.npz) from the real Walter Body FBX.

Run in Blender:
  E:/Blender/blender.exe -b --factory-startup -t 4 --python extract_body_proxy_from_fbx.py -- <input.fbx> <output.npz> <report.json>

Coordinate convention is normalised to the existing proxy convention:
  -X = character left, +X = right, +Y = front, +Z = up, metres.
(UE-exported FBX imports rotated 180 deg around Z relative to the DNA-derived proxy; a Z-180 rotation
matrix is applied consistently to mesh vertices and rest bone world matrices.)
"""
import bpy
import json
import math
import pathlib
import sys
import numpy as np

argv = sys.argv
args = argv[argv.index("--") + 1:] if "--" in argv else []
FBX = pathlib.Path(args[0]) if len(args) > 0 else pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx")
OUT_NPZ = pathlib.Path(args[1]) if len(args) > 1 else pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\body_proxy\body_proxy_walter_actual.npz")
OUT_REPORT = pathlib.Path(args[2]) if len(args) > 2 else pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\body_proxy_walter_report.json")

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(FBX), use_anim=False)
arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
rep = {"fbx": str(FBX), "objects": [(o.name, o.type) for o in bpy.context.scene.objects],
       "mesh_objects": [(o.name, len(o.data.vertices), len(o.data.polygons)) for o in meshes]}
if not arms or not meshes:
    raise RuntimeError("no armature/mesh imported from " + str(FBX))
arm = arms[0]

# Pick LOD0 mesh (name ends with _LOD0) else the mesh with the most vertices.
lod0 = [o for o in meshes if o.name.endswith("_LOD0")]
mesh = lod0[0] if lod0 else max(meshes, key=lambda o: len(o.data.vertices))
rep["chosen_mesh"] = mesh.name

R3 = np.array([[-1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]], float)
R4 = np.eye(4)
R4[:3, :3] = R3

# ---- armature: synthetic root bone (index 0) + all imported bones in parent-before-child order ----
bones = list(arm.data.bones)
# order by walking hierarchy from roots
ordered = []
def _walk(b):
    ordered.append(b)
    for c in b.children:
        _walk(c)
for b in bones:
    if b.parent is None:
        _walk(b)
name_to_idx = {"root": 0}
for i, b in enumerate(ordered):
    name_to_idx[b.name] = i + 1
names = ["root"] + [b.name for b in ordered]
parent = [0] + [name_to_idx[b.parent.name] if b.parent is not None else 0 for b in ordered]
mats = np.tile(np.eye(4), (len(names), 1, 1))
for b in ordered:
    Mw = R4 @ np.array(arm.matrix_world @ b.matrix_local, float)
    mats[name_to_idx[b.name]] = Mw

# ---- mesh: transformed to the same normalised world convention ----
me = mesh.data
Mmesh = R4 @ np.array(mesh.matrix_world, float)
nv = len(me.vertices)
pos = np.zeros((nv, 3), float)
for v in me.vertices:
    p = Mmesh @ np.array([v.co.x, v.co.y, v.co.z, 1.0], float)
    pos[v.index] = p[:3]

me.calc_loop_triangles()
tris = []
for lt in me.loop_triangles:
    if len(lt.vertices) == 3:
        tris.append((int(lt.vertices[0]), int(lt.vertices[1]), int(lt.vertices[2])))
tris = np.asarray(tris, dtype=np.int32)

uvs = np.zeros((nv, 2), float)
if me.uv_layers:
    uv_layer = me.uv_layers.active or me.uv_layers[0]
    seen = np.zeros(nv, dtype=bool)
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            if not seen[vi]:
                uv = uv_layer.data[li].uv
                uvs[vi] = (float(uv.x), float(uv.y))
                seen[vi] = True
rep["uv_filled"] = int(np.sum(np.any(uvs != 0, axis=1)))
if me.uv_layers:
    valid_rows = np.where(np.any(uvs != 0, axis=1))[0]
    v0 = uvs[valid_rows[0]] if len(valid_rows) else None
    rep["uv_sample"] = [round(float(x), 4) for x in v0] if v0 is not None else None
    rep["uv_v_minmax"] = [round(float(uvs[:, 1].min()), 3), round(float(uvs[:, 1].max()), 3)]

# weights: top 8 normalised
vgnames = {g.index: g.name for g in mesh.vertex_groups}
missing_groups = sorted(set(g.name for g in mesh.vertex_groups) - set(names))
rep["vertex_groups"] = len(mesh.vertex_groups)
rep["vertex_groups_missing_in_bones"] = missing_groups[:30]
wj = np.zeros((nv, 8), np.int16)
ww = np.zeros((nv, 8), np.float32)
max_inf = 0
for v in me.vertices:
    pairs = []
    for g in v.groups:
        gn = vgnames.get(g.group)
        if gn in name_to_idx and g.weight > 0.0:
            pairs.append((name_to_idx[gn], float(g.weight)))
    max_inf = max(max_inf, len(pairs))
    pairs.sort(key=lambda x: -x[1])
    pairs = pairs[:8]
    s = sum(x[1] for x in pairs) or 1.0
    for k, (ji, w) in enumerate(pairs):
        wj[v.index, k] = ji
        ww[v.index, k] = w / s

np.savez_compressed(OUT_NPZ, positions=pos.astype(np.float32), tris=tris, uvs=uvs.astype(np.float32),
                    weights_j=wj, weights_w=ww, joint_mats=mats.astype(np.float64),
                    joint_names=np.asarray(names), joint_parent=np.asarray(parent, dtype=np.int32))

key = {k: [round(float(x), 4) for x in mats[name_to_idx[k], :3, 3]] for k in
       ("root", "pelvis", "spine_01", "spine_03", "neck_01", "head", "thigh_l", "calf_l", "foot_l", "hand_r") if k in name_to_idx}
rep.update({
    "success": True,
    "npz": str(OUT_NPZ),
    "joint_count": len(names),
    "joint_names_first8": names[:8],
    "vertex_count": nv,
    "triangle_count": int(len(tris)),
    "max_influences": int(max_inf),
    "bounds_min_m": [round(float(x), 4) for x in pos.min(0)],
    "bounds_max_m": [round(float(x), 4) for x in pos.max(0)],
    "key_joint_rest_positions": key,
    "slices": {},
})
z = pos[:, 2]
for zz in (0.5, 0.8, 0.95, 1.05, 1.15, 1.25, 1.35, 1.45, 1.52, 1.60, 1.70):
    msk = np.abs(z - zz) < 0.025
    if msk.any():
        p = pos[msk]
        rep["slices"][f"z{zz:.2f}"] = {"x": [round(float(p[:, 0].min()), 3), round(float(p[:, 0].max()), 3)],
                                        "y": [round(float(p[:, 1].min()), 3), round(float(p[:, 1].max()), 3)]}
OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
OUT_REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE_PROXY", OUT_NPZ, OUT_REPORT)
print(json.dumps({k: rep.get(k) for k in ("chosen_mesh", "joint_count", "vertex_count", "triangle_count", "bounds_min_m", "bounds_max_m", "key_joint_rest_positions", "vertex_groups_missing_in_bones")}, ensure_ascii=False))
