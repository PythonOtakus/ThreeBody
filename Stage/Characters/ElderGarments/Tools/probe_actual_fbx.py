# -*- coding: utf-8 -*-
"""Read-only Blender probe: import exported real Walter Body FBX and compare rest skeleton with proxy npz."""
import bpy
import json
import pathlib
import sys
import numpy as np

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
FBX = STAGE / "Work" / "actual_walter" / "SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
NPZ = STAGE / "Work" / "body_proxy" / "body_proxy_m_tal_nrw.npz"
OUT = STAGE / "Work" / "actual_walter" / "probe_report.json"

rep = {"fbx": str(FBX), "exists": FBX.is_file()}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(FBX), use_anim=False)
objs = []
for o in bpy.context.scene.objects:
    objs.append({"name": o.name, "type": o.type, "loc": list(o.location), "rot": list(o.rotation_euler),
                 "scale": list(o.scale), "dims": list(o.dimensions) if hasattr(o, "dimensions") else None})
rep["objects"] = objs
arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if arms:
    arm = arms[0]
    rep["armature"] = {"name": arm.name, "bones": len(arm.data.bones),
                       "matrix_world": [list(r) for r in arm.matrix_world],
                       "bone_names": [b.name for b in arm.data.bones]}
    # world-space rest matrix for each bone = arm.matrix_world @ bone.matrix_local
    bw = {}
    for b in arm.data.bones:
        M = arm.matrix_world @ b.matrix_local
        bw[b.name] = {"pos": [float(M.translation.x), float(M.translation.y), float(M.translation.z)],
                      "parent": b.parent.name if b.parent else None,
                      "rot": [list(r) for r in M.to_3x3()]}
    rep["bone_world_sample"] = {k: bw[k] for k in ("root", "pelvis", "spine_01", "spine_03", "neck_01", "head", "thigh_l", "calf_l", "foot_l", "hand_r") if k in bw}
else:
    rep["armature"] = None
if meshes:
    me = meshes[0]
    rep["mesh"] = {"name": me.name, "verts": len(me.data.vertices), "polys": len(me.data.polygons),
                   "tris": sum(len(p.vertices) - 2 for p in me.data.polygons),
                   "uv_layers": [u.name for u in me.data.uv_layers],
                   "vgroups": len(me.vertex_groups),
                   "vgroups_sample": [g.name for g in me.vertex_groups[:12]],
                   "world": [list(r) for r in me.matrix_world]}
    xs = [float((me.matrix_world @ v.co).x) for v in me.data.vertices]
    ys = [float((me.matrix_world @ v.co).y) for v in me.data.vertices]
    zs = [float((me.matrix_world @ v.co).z) for v in me.data.vertices]
    rep["mesh"]["bounds_min"] = [min(xs), min(ys), min(zs)]
    rep["mesh"]["bounds_max"] = [max(xs), max(ys), max(zs)]
    if arms:
        # test if vertex groups match bone names
        bnames = set(b.name for b in arms[0].data.bones)
        vgn = set(g.name for g in me.vertex_groups)
        rep["mesh"]["vgroups_in_bones"] = len(vgn & bnames)
        rep["mesh"]["vgroups_not_in_bones_sample"] = sorted(list(vgn - bnames))[:20]

try:
    d = np.load(NPZ, allow_pickle=True)
    names = [str(x) for x in d["joint_names"]]
    mats = d["joint_mats"]
    rep["proxy"] = {"joint_count": len(names), "vertex_count": int(len(d["positions"])),
                    "bones_sample": {k: [float(x) for x in mats[names.index(k), :3, 3]] for k in ("root", "pelvis", "spine_01", "spine_03", "neck_01", "head", "thigh_l", "calf_l", "foot_l", "hand_r") if k in names}}
    if arms:
        # compare proxy vs actual world rest positions for shared key bones (raw, same Blender units)
        deltas = {}
        for k in rep["proxy"]["bones_sample"]:
            if k in bw:
                p = np.array(rep["proxy"]["bones_sample"][k], float)
                a = np.array(bw[k]["pos"], float)
                deltas[k] = {"proxy": [round(float(x), 4) for x in p], "actual": [round(float(x), 4) for x in a],
                             "delta_m": [round(float(x), 4) for x in (a - p)], "dist_m": round(float(np.linalg.norm(a - p)), 4)}
        rep["delta_bones"] = deltas
except Exception as exc:
    rep["proxy_error"] = repr(exc)

OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
print("PROBE_WROTE", OUT)
print(json.dumps({k: rep.get(k) for k in ("armature", "mesh", "proxy", "delta_bones")}, ensure_ascii=False)[:4000])
