#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-import the exported FBX into an empty Blender scene and audit skeleton/mesh/weights/colors (no render)."""
import json
import pathlib

import bpy
import numpy as np

STAGE = pathlib.Path(__file__).resolve().parent.parent
FBX = STAGE / "Assets" / "Export" / "SK_Wenwang_ElderGarments.fbx"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(FBX))
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    rep = {"fbx": str(FBX), "armatures": [{"name": a.name, "bones": len(a.data.bones)} for a in arms], "meshes": []}
    ok = len(arms) >= 1 and len(meshes) >= 1 and len(arms[0].data.bones) == 342
    for o in meshes:
        me = o.data
        me.calc_loop_triangles()
        pos = np.array([o.matrix_world @ v.co for v in me.vertices])
        # weight audit
        unweighted = 0; bad = 0; maxg = 0
        for v in me.vertices:
            ws = [g.weight for g in v.groups if g.weight > 1e-6]
            if not ws:
                unweighted += 1; continue
            if abs(sum(ws) - 1.0) > 0.02:
                bad += 1
            maxg = max(maxg, len(ws))
        cols = [c.name for c in me.color_attributes]
        mods = [(m.type, getattr(m, "object", None).name if getattr(m, "object", None) else None) for m in o.modifiers]
        rec = {"name": o.name, "verts": len(me.vertices), "tris": len(me.loop_triangles), "materials": [m.name if m else None for m in me.materials],
               "color_attributes": cols, "modifiers": mods, "unweighted": unweighted, "bad_weight_sum": bad, "max_groups": maxg,
               "bounds_min": [round(float(x), 4) for x in pos.min(0)], "bounds_max": [round(float(x), 4) for x in pos.max(0)]}
        rep["meshes"].append(rec)
        ok = ok and unweighted == 0 and bad == 0 and maxg <= 4 and len(cols) >= 1 and len(me.materials) >= 6
    rep["ok"] = bool(ok)
    out = STAGE / "Reports" / "fbx_reimport_check.json"
    out.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
