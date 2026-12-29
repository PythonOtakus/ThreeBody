#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export the hidden PROP_SWORD_BARE collection as standalone hand-held prop (FBX + GLB), no scene save."""
import json
import pathlib

import bpy

STAGE = pathlib.Path(__file__).resolve().parent.parent
BLEND = STAGE / "Assets" / "Blend" / "ElderGarments_Wenwang.blend"
OUT = STAGE / "Assets" / "Export"


def main():
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    coll = bpy.data.collections.get("PROP_SWORD_BARE")
    if coll is None:
        raise RuntimeError("PROP_SWORD_BARE collection missing")
    coll.hide_viewport = False
    coll.hide_render = False
    objs = [o for o in coll.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    dups = []
    for o in objs:
        d = o.copy(); d.data = o.data.copy()
        coll.objects.link(d)
        d.hide_set(False); d.select_set(True)
        dups.append(d)
    bpy.context.view_layer.objects.active = dups[0]
    bpy.ops.object.join()
    j = bpy.context.object
    j.name = "SK_Wenwang_BronzeSword_Bare"
    j.data.name = "SK_Wenwang_BronzeSword_Bare"
    OUT.mkdir(parents=True, exist_ok=True)
    fbx = OUT / "SK_Wenwang_BronzeSword_Bare.fbx"
    glb = OUT / "SK_Wenwang_BronzeSword_Bare.glb"
    bpy.ops.object.select_all(action="DESELECT")
    j.select_set(True)
    bpy.context.view_layer.objects.active = j
    bpy.ops.export_scene.fbx(filepath=str(fbx), use_selection=True, object_types={"MESH"},
                             axis_forward="-Y", axis_up="Z", apply_scale_options="FBX_SCALE_ALL",
                             bake_space_transform=False, mesh_smooth_type="FACE", add_leaf_bones=False,
                             bake_anim=False, colors_type="LINEAR", prioritize_active_color=True)
    try:
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", use_selection=True, export_apply=True)
    except Exception as exc:
        print("GLB export warning", exc)
    rep = {"object": j.name, "verts": len(j.data.vertices), "polys": len(j.data.polygons),
           "materials": [m.name for m in j.data.materials if m],
           "fbx": str(fbx), "fbx_bytes": fbx.stat().st_size if fbx.exists() else 0,
           "glb": str(glb), "glb_bytes": glb.stat().st_size if glb.exists() else 0}
    (STAGE / "Reports" / "bare_sword_export.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
