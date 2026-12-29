# -*- coding: utf-8 -*-
"""Compare two UE-exported FBX rigs (Body vs Elder) apples-to-apples in Blender."""
import bpy
import json
import math
import pathlib
import numpy as np

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
BODY = STAGE / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
ELDER = STAGE / "Work/actual_walter/Elder_UE_roundtrip.fbx"
OUT = STAGE / "Work/actual_walter/compare_ue_exported_rigs.json"

def load(fbx):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx), use_anim=False)
    arm = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"][0]
    bones = {}
    for b in arm.data.bones:
        M = np.array(arm.matrix_world @ b.matrix_local, float)
        R = M[:3, :3].copy()
        scale = np.linalg.norm(R[:, 0])
        if scale > 1e-9:
            R = R / scale
        bones[b.name] = {"pos": M[:3, 3].copy(), "R": R, "parent": b.parent.name if b.parent else None, "len": b.length}
    return bones, arm.name

bb, body_arm = load(BODY)
eb, elder_arm = load(ELDER)
rep = {"body_arm": body_arm, "elder_arm": elder_arm, "body_bones": len(bb), "elder_bones": len(eb),
       "body_only": sorted(set(bb) - set(eb)), "elder_only": sorted(set(eb) - set(bb)), "deltas": {}}
key = ["root", "pelvis", "spine_01", "spine_03", "spine_05", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
       "thigh_l", "calf_l", "foot_l", "ball_l", "upperarm_r", "hand_r"]
if "pelvis" in bb and "pelvis" in eb:
    for k in key:
        if k in bb and k in eb:
            db = bb[k]["pos"] - bb["pelvis"]["pos"]
            de = eb[k]["pos"] - eb["pelvis"]["pos"]
            Rb = bb[k]["R"]; Re = eb[k]["R"]
            Q = Re @ Rb.T
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(Q) - 1.0) / 2.0))))
            rep["deltas"][k] = {
                "body_relpos": [round(float(x), 4) for x in db], "elder_relpos": [round(float(x), 4) for x in de],
                "dpos_m": [round(float(x), 4) for x in (de - db)], "dist_m": round(float(np.linalg.norm(de - db)), 4),
                "orient_angle_deg": round(float(ang), 2),
                "body_axes": [[round(float(x), 2) for x in Rb[:, i]] for i in range(3)],
                "elder_axes": [[round(float(x), 2) for x in Re[:, i]] for i in range(3)],
            }
OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", OUT)
for k, v in rep["deltas"].items():
    print(f"{k:12s} dist_m={v['dist_m']:.4f} orient_deg={v['orient_angle_deg']:.2f}")
