# -*- coding: utf-8 -*-
"""Probe UE-roundtripped Elder FBX: weights, groups, armature, bounds."""
import bpy
import json
import pathlib
import sys
import numpy as np

fbx = pathlib.Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\Elder_UE_roundtrip.fbx")
OUT = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments\Work\actual_walter\probe_ue_roundtrip_elder.json")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(fbx), use_anim=False)
out = {"objects": [(o.name, o.type, len(o.data.vertices) if o.type == "MESH" else None, len(o.data.bones) if o.type == "ARMATURE" else None) for o in bpy.context.scene.objects]}
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and len(o.data.vertices) > 100]
arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
if meshes:
    o = max(meshes, key=lambda m: len(m.data.vertices))
    me = o.data
    vgn = {g.index: g.name for g in o.vertex_groups}
    zero = 0
    sums = []
    maxinf = 0
    top_names = {}
    for v in me.vertices:
        s = 0.0; n = 0
        for g in v.groups:
            if g.weight > 0:
                s += g.weight; n += 1
                nm = vgn.get(g.group, "?")
                top_names[nm] = top_names.get(nm, 0.0) + g.weight
        sums.append(s); maxinf = max(maxinf, n)
        if n == 0:
            zero += 1
    sums = np.array(sums)
    M = np.array(o.matrix_world, float)
    pts = np.array([M @ np.array([v.co.x, v.co.y, v.co.z, 1.0]) for v in me.vertices])
    out["mesh"] = {
        "name": o.name, "verts": len(me.vertices), "polys": len(me.polygons),
        "vgroups": len(o.vertex_groups),
        "zero_weight_verts": zero,
        "weight_sum_min": float(sums.min()), "weight_sum_mean": float(sums.mean()), "weight_sum_max": float(sums.max()),
        "max_influences": int(maxinf),
        "bounds_min": [round(float(x), 3) for x in pts[:, :3].min(0)],
        "bounds_max": [round(float(x), 3) for x in pts[:, :3].max(0)],
        "top_groups": sorted([(k, round(float(v), 1)) for k, v in top_names.items()], key=lambda x: -x[1])[:12],
        "vgroups_not_in_arm": None,
    }
    if arms:
        bn = set(b.name for b in arms[0].data.bones)
        out["mesh"]["vgroups_not_in_arm"] = sorted([g for g in vgn.values() if g not in bn])[:20]
out_path = OUT
out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", out_path)
print(json.dumps(out, ensure_ascii=False)[:3500])
