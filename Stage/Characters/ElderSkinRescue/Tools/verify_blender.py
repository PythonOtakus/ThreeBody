# -*- coding: utf-8 -*-
"""Blender-side verification of Deliver/SK_Wenwang_ElderGarments_Rescue.fbx:
  - import rescue FBX, real Body FBX, current Elder FBX
  - compare skeleton/rest pose against Body (no extra bone, matching hierarchy/rest transforms)
  - compare mesh world coordinates / topology / vertex groups / evaluated rest mesh against source Elder mesh
  - optional CPU render preview of Rescue FBX + Body template? (kept separate)
Run: E:/Blender/blender.exe -b --factory-startup -t 2 --python verify_blender.py
"""
import bpy
import json
import pathlib
import numpy as np

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderSkinRescue")
EG = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
RESCUE = STAGE / "Deliver/SK_Wenwang_ElderGarments_Rescue.fbx"
BODY = EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
ELDER = EG / "Assets/Export/SK_Wenwang_ElderGarments.fbx"
OUT = STAGE / "Reports/rescue_blender_verify.json"


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=False)
    bpy.context.view_layer.update()


def np4(M):
    return np.array([[float(M[r][c]) for c in range(4)] for r in range(4)], float)


def collect_mesh_info(o):
    me = o.data
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    em = ev.to_mesh()
    M = np4(o.matrix_world)
    V = np.array([[v.co.x, v.co.y, v.co.z, 1.0] for v in me.vertices], float)
    W = (M @ V.T).T[:, :3]
    EV = np.array([[v.co.x, v.co.y, v.co.z, 1.0] for v in em.vertices], float)
    EM = np4(ev.matrix_world)
    EW = (EM @ EV.T).T[:, :3]
    ev.to_mesh_clear()
    vg = {g.index: g.name for g in o.vertex_groups}
    zero = 0; mx = 0; sums = []
    used = {}
    for v in me.vertices:
        n = 0; s = 0.0
        for g in v.groups:
            if g.weight > 0:
                n += 1; s += g.weight
                used[vg.get(g.group)] = used.get(vg.get(g.group), 0) + 1
        if n == 0: zero += 1
        mx = max(mx, n); sums.append(s)
    uvl = {}
    for uv in me.uv_layers:
        arr = np.array([[d.uv.x, d.uv.y] for d in uv.data], float)
        uvl[uv.name] = {"loops": len(arr), "min": np.round(arr.min(0), 4).tolist() if len(arr) else None, "max": np.round(arr.max(0), 4).tolist() if len(arr) else None}
    cols = {}
    for ca in me.color_attributes:
        cols[ca.name] = {"domain": ca.domain, "type": ca.data_type, "len": len(ca.data)}
    polys = [[int(x) for x in p.vertices] for p in me.polygons]
    info = {
        "name": o.name, "verts": len(me.vertices), "polys": len(me.polygons), "loops": len(me.loops),
        "modifiers": [[m.type, getattr(m, "object", None).name if getattr(m, "object", None) else None] for m in o.modifiers],
        "parent": o.parent.name if o.parent else None,
        "materials": [m.name if m else None for m in me.materials],
        "vgroups": len(o.vertex_groups), "zero_weight_verts": zero, "max_influences": mx,
        "weight_sum_min": round(min(sums), 6), "weight_sum_mean": round(sum(sums) / len(sums), 6), "weight_sum_max": round(max(sums), 6),
        "bounds_raw_world_min": np.round(W.min(0), 4).tolist(), "bounds_raw_world_max": np.round(W.max(0), 4).tolist(),
        "bounds_eval_world_min": np.round(EW.min(0), 4).tolist(), "bounds_eval_world_max": np.round(EW.max(0), 4).tolist(),
        "raw_vs_eval_max_delta": round(float(np.linalg.norm(W - EW, axis=1).max()), 8) if len(W) == len(EW) else None,
        "uv_layers": uvl, "color_attributes": cols,
        "used_vgroups": len(used), "used_vgroups_top": sorted(used.items(), key=lambda kv: -kv[1])[:8],
    }
    return info, W, polys, M


def armature_info(o):
    arm = o.data
    bones = {}
    for b in arm.bones:
        M = np4(o.matrix_world @ b.matrix_local)
        R = M[:3, :3].copy()
        for i in range(3):
            n = np.linalg.norm(R[:, i])
            if n > 1e-12: R[:, i] /= n
        bones[b.name] = {"parent": b.parent.name if b.parent else None, "pos": M[:3, 3].copy(), "R": R}
    return {"name": o.name, "obj_matrix_world": np4(o.matrix_world).tolist(), "bone_count": len(bones), "roots": [b.name for b in arm.bones if b.parent is None], "bones": bones}


rep = {}
# ---------------- rescue import
load(RESCUE)
arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
rep["rescue"] = {"objects": [(o.name, o.type) for o in bpy.context.scene.objects], "armature": {k: v for k, v in armature_info(arms[0]).items() if k != "bones"}, "meshes": []}
assert len(arms) == 1 and len(meshes) == 1
rescue_arm = armature_info(arms[0])
rescue_mesh, RW, Rpolys, RM = collect_mesh_info(meshes[0])
rep["rescue"]["meshes"].append(rescue_mesh)
# mesh local vertex coordinates too (before object transform)
me = meshes[0].data
rep["rescue"]["mesh_local_bounds"] = [np.round(np.array([v.co.x for v in me.vertices]), 4).min(), np.round(np.array([v.co.y for v in me.vertices]), 4).min(), np.round(np.array([v.co.z for v in me.vertices]), 4).min()], \
    [np.round(np.array([v.co.x for v in me.vertices]), 4).max(), np.round(np.array([v.co.y for v in me.vertices]), 4).max(), np.round(np.array([v.co.z for v in me.vertices]), 4).max()]
# ---------------- source elder import
load(ELDER)
earms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
emeshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
src_mesh, EW, Epolys, EM = collect_mesh_info(emeshes[0])
rep["elder_current"] = {"armature": {k: v for k, v in armature_info(earms[0]).items() if k != "bones"}, "mesh": src_mesh}
# compare mesh world coords & topology (vertex order)
if len(RW) == len(EW):
    rep["rescue_vs_elder_source"] = {
        "vertex_count_equal": True, "polys_equal": len(Rpolys) == len(Epolys),
        "topology_equal": Rpolys == Epolys, "world_bounds_match": bool(np.allclose(RW.min(0), EW.min(0), atol=2e-3) and np.allclose(RW.max(0), EW.max(0), atol=2e-3)),
        "world_vertex_max_delta": round(float(np.linalg.norm(RW - EW, axis=1).max()), 6),
        "bounds_rescue": [np.round(RW.min(0), 4).tolist(), np.round(RW.max(0), 4).tolist()],
        "bounds_elder": [np.round(EW.min(0), 4).tolist(), np.round(EW.max(0), 4).tolist()],
    }
else:
    rep["rescue_vs_elder_source"] = {"vertex_count_equal": False, "rescue": len(RW), "elder": len(EW)}
# ---------------- body import
load(BODY)
barms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
bbody = armature_info(barms[0])
rep["body"] = {"armature": {k: v for k, v in bbody.items() if k != "bones"}}
# compare skeleton rescue vs body
rb = rescue_arm["bones"]; bb = bbody["bones"]
only_r = sorted(set(rb) - set(bb)); only_b = sorted(set(bb) - set(rb))
common = sorted(set(rb) & set(bb))
hier = [k for k in common if rb[k]["parent"] != bb[k]["parent"]]
pos_d = []; rot_d = []
for k in common:
    pos_d.append(float(np.linalg.norm(rb[k]["pos"] - bb[k]["pos"])))
    Q = rb[k]["R"].T @ bb[k]["R"]
    ang = np.degrees(np.arccos(np.clip((np.trace(Q) - 1) / 2, -1, 1)))
    rot_d.append(float(ang))
rep["rescue_vs_body_skeleton"] = {
    "rescue_bones": len(rb), "body_bones": len(bb), "common": len(common), "rescue_only": only_r, "body_only": only_b[:10],
    "hierarchy_mismatches": hier[:10], "max_world_pos_delta_m": round(max(pos_d), 6), "mean_world_pos_delta_m": round(sum(pos_d) / len(pos_d), 8),
    "max_world_rot_delta_deg": round(max(rot_d), 5), "mean_world_rot_delta_deg": round(sum(rot_d) / len(rot_d), 6),
}
rep["ok"] = bool(not only_r and not only_b and not hier and max(pos_d) < 1e-4 and max(rot_d) < 0.05 and rescue_mesh["zero_weight_verts"] == 0 and rescue_mesh["max_influences"] <= 4
                 and rescue_mesh["raw_vs_eval_max_delta"] is not None and rescue_mesh["raw_vs_eval_max_delta"] < 1e-5
                 and rep["rescue_vs_elder_source"].get("topology_equal") and rep["rescue_vs_elder_source"].get("world_vertex_max_delta", 1e9) < 2e-3)
OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
print("BLENDER_VERIFY", "OK" if rep["ok"] else "FAIL")
print("rescue arm", rep["rescue"]["armature"], "mesh", {k: rescue_mesh[k] for k in ("verts", "polys", "vgroups", "zero_weight_verts", "max_influences", "raw_vs_eval_max_delta", "materials", "bounds_raw_world_min", "bounds_raw_world_max")})
print("vs body skeleton", rep["rescue_vs_body_skeleton"])
print("vs elder source", rep["rescue_vs_elder_source"])
print("WROTE", OUT)
if not rep["ok"]:
    raise SystemExit(1)
