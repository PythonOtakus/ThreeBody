# -*- coding: utf-8 -*-
"""Probe all meshes in the exported real Walter Body FBX: counts, raw bounds (world) and scales."""
import bpy
import json
import pathlib
import numpy as np

FBX = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx")
OUT = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\probe_meshes_report.json")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(FBX), use_anim=False)
out = []
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    me = o.data
    M = np.array(o.matrix_world, float)
    pts = np.array([M @ np.array([v.co.x, v.co.y, v.co.z, 1.0]) for v in me.vertices])
    out.append({
        "name": o.name, "verts": len(me.vertices), "polys": len(me.polygons),
        "matrix_world": [[round(float(x), 5) for x in r] for r in M],
        "bounds_min": [round(float(x), 4) for x in pts[:, :3].min(0)],
        "bounds_max": [round(float(x), 4) for x in pts[:, :3].max(0)],
        "modifiers": [[m.type, m.object.name if getattr(m, "object", None) else None] for m in o.modifiers],
        "parent": o.parent.name if o.parent else None,
        "parent_type": o.parent_type,
        "vgroups": len(o.vertex_groups),
    })
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", OUT)
print(json.dumps(out, ensure_ascii=False))
