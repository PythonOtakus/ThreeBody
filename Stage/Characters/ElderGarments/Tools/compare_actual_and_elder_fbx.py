# -*- coding: utf-8 -*-
"""Compare rest skeletons of actual Walter Body FBX and rebuilt ElderGarments FBX in Blender."""
import bpy
import json
import math
import pathlib
import numpy as np

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
BODY_FBX = STAGE / "Work" / "actual_walter" / "SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
ELDER_FBX = STAGE / "Assets" / "Export" / "SK_Wenwang_ElderGarments.fbx"
OUT = STAGE / "Work" / "actual_walter" / "compare_elder_body_rig.json"

def load_and_get(fbx):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx), use_anim=False)
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arm = arms[0]
    bones = {}
    for b in arm.data.bones:
        M = np.array(arm.matrix_world @ b.matrix_local, float)
        bones[b.name] = {"pos": M[:3, 3].copy(), "R": M[:3, :3].copy(), "parent": b.parent.name if b.parent else None}
    mesh_info = []
    for o in meshes:
        if len(o.data.vertices) < 100:
            continue
        M = np.array(o.matrix_world, float)
        pts = np.array([M @ np.array([v.co.x, v.co.y, v.co.z, 1.0]) for v in o.data.vertices])
        mesh_info.append({"name": o.name, "verts": len(o.data.vertices),
                          "bounds_min": [round(float(x), 3) for x in pts[:, :3].min(0)],
                          "bounds_max": [round(float(x), 3) for x in pts[:, :3].max(0)]})
    return arm.name, bones, mesh_info

body_arm, body_bones, body_meshes = load_and_get(BODY_FBX)
elder_arm, elder_bones, elder_meshes = load_and_get(ELDER_FBX)
key = ["root", "pelvis", "spine_01", "spine_03", "spine_05", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
       "thigh_l", "calf_l", "foot_l", "ball_l", "upperarm_r", "hand_r", "thigh_r", "foot_r"]
rep = {"body_armature": body_arm, "elder_armature": elder_arm,
       "body_bones": len(body_bones), "elder_bones": len(elder_bones),
       "body_meshes": body_meshes, "elder_meshes": elder_meshes,
       "elder_materials": [], "deltas": {}}
# material slots from FBX import
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(ELDER_FBX), use_anim=False)
for o in bpy.context.scene.objects:
    if o.type == "MESH" and len(o.data.vertices) > 100:
        rep["elder_materials"].append([m.name if m else None for m in o.data.materials])
        # vertex groups coverage
        vg = [g.name for g in o.vertex_groups]
        rep["elder_vgroups"] = len(vg)
        rep["elder_vgroups_missing_in_arm"] = sorted([g for g in vg if g not in elder_bones])[:20]

# Compare Elder bones vs Body bones in each imported frame. If both FBX import the same way, rest should match.
# Normalize global orientation by comparing relative positions from pelvis; also report per-bone rotation difference angles.
if "pelvis" in body_bones and "pelvis" in elder_bones:
    # find global rotation between skeletons from pelvis/head/spine
    def rel_pos(bones, name):
        return bones[name]["pos"] - bones["pelvis"]["pos"]
    for k in key:
        if k in body_bones and k in elder_bones:
            dpos = rel_pos(elder_bones, k) - rel_pos(body_bones, k)
            Rb = body_bones[k]["R"]; Re = elder_bones[k]["R"]
            Rd = Rb.T @ Re
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(Rd) - 1.0) / 2.0))))
            rep["deltas"][k] = {
                "body_relpos": [round(float(x), 4) for x in rel_pos(body_bones, k)],
                "elder_relpos": [round(float(x), 4) for x in rel_pos(elder_bones, k)],
                "rel_pos_delta_m": [round(float(x), 4) for x in dpos],
                "rel_pos_dist_m": round(float(np.linalg.norm(dpos)), 4),
                "rot_angle_deg": round(float(ang), 2),
                "body_R_cols": [[round(float(x), 3) for x in Rb[:, i]] for i in range(3)],
                "elder_R_cols": [[round(float(x), 3) for x in Re[:, i]] for i in range(3)],
            }
OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", OUT)
print(json.dumps({k: rep.get(k) for k in ("body_bones", "elder_bones", "body_meshes", "elder_meshes", "elder_materials", "elder_vgroups_missing_in_arm")}, ensure_ascii=False)[:1500])
for k in key:
    if k in rep["deltas"]:
        d = rep["deltas"][k]
        print(k, "dpos_m=%.3f" % d["rel_pos_dist_m"], "drot_deg=%.1f" % d["rot_angle_deg"])
