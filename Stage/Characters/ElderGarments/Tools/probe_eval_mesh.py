# -*- coding: utf-8 -*-
"""Probe evaluated (armature-deformed at rest pose) bounds of exported Body FBX meshes."""
import bpy
import json
import pathlib
import numpy as np

FBX = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx")
OUT = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\probe_eval_meshes_report.json")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(FBX), use_anim=False)
deps = bpy.context.evaluated_depsgraph_get()
out = []
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    oe = o.evaluated_get(deps)
    me = oe.to_mesh()
    M = np.array(oe.matrix_world, float)
    n = len(me.vertices)
    pts = np.empty((n, 3), float)
    for i, v in enumerate(me.vertices):
        p = M @ np.array([v.co.x, v.co.y, v.co.z, 1.0])
        pts[i] = p[:3]
    out.append({
        "name": o.name, "evaluated_verts": n, "polys": len(me.polygons),
        "bounds_min": [round(float(x), 4) for x in pts.min(0)],
        "bounds_max": [round(float(x), 4) for x in pts.max(0)],
        "dims": [round(float(x), 4) for x in (pts.max(0) - pts.min(0))],
    })
    oe.to_mesh_clear()
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", OUT)
print(json.dumps(out, ensure_ascii=False))
