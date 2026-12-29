# -*- coding: utf-8 -*-
"""Dump full-precision world-space rest matrices of every bone from the real UE Body FBX (read-only).
Run: E:/Blender/blender.exe -b --factory-startup -t 2 --python dump_body_bones.py
"""
import bpy
import json
import pathlib
import numpy as np

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderSkinRescue")
EG = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
BODY = EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
OUT = STAGE / "Work/body_bone_world.json"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(BODY), use_anim=False)
bpy.context.view_layer.update()
arm = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"][0]
MW = np.array([[float(arm.matrix_world[r][c]) for c in range(4)] for r in range(4)])
out = {"fbx": str(BODY), "armature": arm.name, "armature_matrix_world": MW.tolist(), "bones": {}}
for b in arm.data.bones:
    M = np.array(arm.matrix_world @ b.matrix_local, float)
    R = M[:3, :3].copy()
    for i in range(3):
        n = np.linalg.norm(R[:, i])
        if n > 1e-12:
            R[:, i] /= n
    T = M[:3, 3].copy()
    out["bones"][b.name] = {"parent": b.parent.name if b.parent else None, "R_world": R.tolist(), "t_world_m": T.tolist()}
OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
print("WROTE", OUT, "bones", len(out["bones"]), "arm_mw_diag", [round(MW[i, i], 6) for i in range(4)], "arm_mw_t", [round(x, 6) for x in MW[:3, 3]])
for k in ("pelvis", "spine_03", "neck_01", "head", "hand_r", "thigh_l", "foot_l"):
    if k in out["bones"]:
        b = out["bones"][k]
        print(k, "t_m", [round(x, 5) for x in b["t_world_m"]])
