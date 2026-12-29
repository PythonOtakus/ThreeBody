# -*- coding: utf-8 -*-
"""Read-only diagnostic: compare real UE Body FBX, old Elder FBX backup, current Elder FBX, UE roundtrip FBX and the source .blend.
Writes JSON/log only under Stage/Characters/ElderSkinRescue. Run in Blender background:
  E:/Blender/blender.exe -b --factory-startup -t 2 --python diag_rigs.py
"""
import bpy
import json
import math
import pathlib
import sys
import numpy as np
from mathutils import Matrix, Vector

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderSkinRescue")
EG = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
OUT = STAGE / "Reports" / "diag_rigs.json"
LOG = STAGE / "Logs" / "diag_rigs.log"

FILES = {
    "body_ue": EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx",
    "elder_old_bak": EG / "Backups/rebind_walter_20261222/SK_Wenwang_ElderGarments.fbx.bak",
    "elder_current": EG / "Assets/Export/SK_Wenwang_ElderGarments.fbx",
    "elder_roundtrip": EG / "Work/actual_walter/Elder_UE_roundtrip.fbx",
    "blend_current": EG / "Assets/Blend/ElderGarments_Wenwang.blend",
    "blend_old_bak": EG / "Backups/rebind_walter_20261222/ElderGarments_Wenwang.blend.bak",
}

lines = []
def log(*a):
    s = " ".join(str(x) for x in a)
    lines.append(s)
    print(s)

def rnd(x, n=5):
    return round(float(x), n)

def npmat(M):
    return np.array([[float(M[r][c]) for c in range(4)] for r in range(4)], dtype=float)

def matlist(M):
    return [[rnd(v, 6) for v in row] for row in M]

def normalize_rot(M3):
    R = np.array(M3, float)
    for i in range(3):
        n = np.linalg.norm(R[:, i])
        if n > 1e-12:
            R[:, i] /= n
    return R

def angle_between_rots(Ra, Rb):
    Q = Ra.T @ Rb
    tr = float(np.trace(Q))
    c = max(-1.0, min(1.0, (tr - 1.0) / 2.0))
    return math.degrees(math.acos(c))

def inspect_scene(tag):
    rec = {"objects": [], "armatures": {}, "meshes": []}
    for o in bpy.context.scene.objects:
        mw = o.matrix_world
        rec["objects"].append({
            "name": o.name, "type": o.type, "parent": o.parent.name if o.parent else None,
            "parent_type": o.parent_type, "parent_bone": o.parent_bone,
            "loc": [rnd(v) for v in o.location], "rot_euler": [rnd(math.degrees(v), 3) for v in o.rotation_euler],
            "scale": [rnd(v) for v in o.scale],
            "matrix_world": matlist(mw),
        })
        if o.type == "ARMATURE":
            arm = o.data
            bones = {}
            for b in arm.bones:
                M = npmat(o.matrix_world @ b.matrix_local)
                bones[b.name] = {
                    "parent": b.parent.name if b.parent else None,
                    "pos_world": [rnd(v) for v in M[:3, 3]],
                    "R_world_cols": [[rnd(v) for v in normalize_rot(M[:3, :3])[:, i]] for i in range(3)],
                    "length": rnd(b.length),
                    "deform": bool(b.use_deform),
                }
            rec["armatures"][o.name] = {
                "bone_count": len(bones),
                "roots": [b.name for b in arm.bones if b.parent is None],
                "billboard": bones,
            }
        if o.type == "MESH":
            me = o.data
            m = npmat(o.matrix_world)
            co = np.zeros((len(me.vertices), 4), float)
            for v in me.vertices:
                co[v.index] = [v.co.x, v.co.y, v.co.z, 1.0]
            pw = (m @ co.T).T[:, :3]
            vgroups = {g.index: g.name for g in o.vertex_groups}
            zero = 0
            mx = 0
            wsum = []
            for v in me.vertices:
                s = 0.0; n = 0
                for g in v.groups:
                    if g.weight > 0:
                        s += g.weight; n += 1
                if n == 0: zero += 1
                mx = max(mx, n); wsum.append(s)
            # evaluated mesh at current pose
            dg = bpy.context.evaluated_depsgraph_get()
            ev = o.evaluated_get(dg)
            em = ev.to_mesh()
            eco = np.zeros((len(em.vertices), 4), float)
            for v in em.vertices:
                eco[v.index] = [v.co.x, v.co.y, v.co.z, 1.0]
            emw = npmat(ev.matrix_world)
            ep = (emw @ eco.T).T[:, :3]
            ev.to_mesh_clear()
            rec["meshes"].append({
                "name": o.name, "verts": len(me.vertices), "polys": len(me.polygons),
                "parent": o.parent.name if o.parent else None, "parent_type": o.parent_type,
                "modifiers": [[mod.type, mod.object.name if getattr(mod, "object", None) else None] for mod in o.modifiers],
                "materials": [mm.name if mm else None for mm in me.materials],
                "vgroups": len(o.vertex_groups),
                "zero_weight_verts": zero, "max_influences": mx,
                "weight_sum_min": rnd(min(wsum)) if wsum else None,
                "weight_sum_mean": rnd(sum(wsum) / len(wsum)) if wsum else None,
                "weight_sum_max": rnd(max(wsum)) if wsum else None,
                "raw_bounds_min": [rnd(v, 4) for v in pw.min(0)], "raw_bounds_max": [rnd(v, 4) for v in pw.max(0)],
                "eval_bounds_min": [rnd(v, 4) for v in ep.min(0)], "eval_bounds_max": [rnd(v, 4) for v in ep.max(0)],
                "raw_vs_eval_max_delta": rnd(float(np.linalg.norm(pw - ep, axis=1).max())) if len(pw) == len(ep) else None,
            })
    return rec

def import_fbx(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(path), use_anim=False)
    bpy.context.view_layer.update()

def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=str(path))
    bpy.context.view_layer.update()

allrec = {}
for tag in ("body_ue", "elder_old_bak", "elder_current", "elder_roundtrip"):
    import_fbx(FILES[tag])
    allrec[tag] = inspect_scene(tag)
    log(f"=== {tag}: {FILES[tag].name}")
    for an, a in allrec[tag]["armatures"].items():
        log(f"  armature {an}: bones={a['bone_count']} roots={a['roots']}")
    for m in allrec[tag]["meshes"]:
        log(f"  mesh {m['name']}: verts={m['verts']} polys={m['polys']} vgroups={m['vgroups']} mods={m['modifiers']} parent={m['parent']}/{m['parent_type']}")
        log(f"    raw bounds {m['raw_bounds_min']} .. {m['raw_bounds_max']}  eval {m['eval_bounds_min']} .. {m['eval_bounds_max']} raw_vs_eval={m['raw_vs_eval_max_delta']} zero_w={m['zero_weight_verts']} max_inf={m['max_influences']}")
    for o in allrec[tag]["objects"]:
        if o["type"] == "ARMATURE" or (o["type"] == "MESH" and int(o.get("scale", [1])[0]) == 1):
            log(f"  obj {o['name']} ({o['type']}) parent={o['parent']} loc={o['loc']} rot={o['rot_euler']} scale={o['scale']}")

for tag in ("blend_current", "blend_old_bak"):
    try:
        open_blend(FILES[tag])
        allrec[tag] = inspect_scene(tag)
        log(f"=== {tag}: {FILES[tag].name}")
        arms = allrec[tag]["armatures"]
        for an, a in arms.items():
            log(f"  armature {an}: bones={a['bone_count']} roots={a['roots']}")
        big = [m for m in allrec[tag]["meshes"] if m["verts"] > 100]
        log(f"  meshes total={len(allrec[tag]['meshes'])} big={len(big)}")
        # summarize garment parts by modifiers/parent
        from collections import Counter
        c = Counter((m["parent"], tuple(tuple(x) for x in m["modifiers"])) for m in big)
        for k, v in c.most_common(5):
            log(f"    part-group count={v} parent={k[0]} mods={k[1]}")
        for m in big[:2]:
            log(f"  sample mesh {m['name']}: verts={m['verts']} parent={m['parent']} raw={m['raw_bounds_min']}..{m['raw_bounds_max']} eval={m['eval_bounds_min']}..{m['eval_bounds_max']}")
        for o in allrec[tag]["objects"]:
            if o["type"] == "ARMATURE":
                log(f"  rig obj {o['name']} loc={o['loc']} rot={o['rot_euler']} scale={o['scale']} parent={o['parent']}")
    except Exception as exc:
        log(f"=== {tag} OPEN FAILED: {exc!r}")

# ---- comparisons: align by comparing world bone rest positions/orientations
def get_arm(rec):
    an = next(iter(rec["armatures"]))
    return an, rec["armatures"][an]

def compare_rigs(a_tag, b_tag, label):
    _, A = get_arm(allrec[a_tag]); _, B = get_arm(allrec[b_tag])
    ba = A["billboard"]; bb = B["billboard"]
    common = sorted(set(ba) & set(bb))
    key = [k for k in ("root", "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head",
                       "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
                       "thigh_l", "calf_l", "foot_l", "ball_l", "thigh_r", "calf_r", "foot_r", "ball_r") if k in common]
    rep = {"label": label, "a": a_tag, "b": b_tag, "a_arm": next(iter(allrec[a_tag]["armatures"])), "b_arm": next(iter(allrec[b_tag]["armatures"])),
           "a_count": len(ba), "b_count": len(bb), "b_only": sorted(set(bb) - set(ba)), "a_only": sorted(set(ba) - set(bb)),
           "hierarchy_diffs": [], "bones": {}}
    for k in common:
        pa = ba[k]["parent"]; pb = bb[k]["parent"]
        if pa != pb:
            rep["hierarchy_diffs"].append([k, pa, pb])
    # pelvis-anchored relative positions (raw world)
    pa_ref = np.array(ba["pelvis"]["pos_world"]) if "pelvis" in ba else np.zeros(3)
    pb_ref = np.array(bb["pelvis"]["pos_world"]) if "pelvis" in bb else np.zeros(3)
    for k in key:
        P = np.array(ba[k]["pos_world"]) - pa_ref
        Q = np.array(bb[k]["pos_world"]) - pb_ref
        Ra = np.array(ba[k]["R_world_cols"])
        Rb = np.array(bb[k]["R_world_cols"])
        ang = angle_between_rots(Ra, Rb)
        # left-multiplied global rotation delta Rb @ Ra^T
        Qg = Rb @ Ra.T
        gang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(Qg) - 1.0) / 2.0))))
        rep["bones"][k] = {
            "a_relpos": [rnd(v, 4) for v in P], "b_relpos": [rnd(v, 4) for v in Q],
            "relpos_delta": [rnd(v, 4) for v in (Q - P)], "relpos_dist_m": rnd(float(np.linalg.norm(Q - P)), 4),
            "local_rot_angle_deg": rnd(ang, 2), "global_rot_delta_deg": rnd(gang, 2),
        }
    return rep

allrec["_compare"] = {}
for a, b, lbl in (("body_ue", "elder_current", "body_vs_elder_current"),
                  ("body_ue", "elder_old_bak", "body_vs_elder_old_bak"),
                  ("body_ue", "elder_roundtrip", "body_vs_elder_roundtrip"),
                  ("body_ue", "blend_current", "body_vs_blend_current"),
                  ("body_ue", "blend_old_bak", "body_vs_blend_old_bak")):
    if a in allrec and b in allrec and "armatures" in allrec[a] and "armatures" in allrec[b]:
        try:
            cr = compare_rigs(a, b, lbl)
            allrec["_compare"][lbl] = cr
            log(f"--- {lbl}: a={cr['a_count']} b={cr['b_count']} b_only={cr['b_only'][:8]} a_only={cr['a_only'][:8]} hierarchy_diffs={len(cr['hierarchy_diffs'])}")
            for k in ("pelvis", "spine_01", "spine_03", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l", "thigh_l", "foot_l", "hand_r"):
                if k in cr["bones"]:
                    v = cr["bones"][k]
                    log(f"    {k:12s} relpos_dist={v['relpos_dist_m']:.4f} local_rot={v['local_rot_angle_deg']:.2f} global_rot={v['global_rot_delta_deg']:.2f}")
        except Exception as exc:
            log(f"compare {lbl} failed: {exc!r}")

OUT.write_text(json.dumps(allrec, ensure_ascii=False, indent=1), encoding="utf-8")
LOG.write_text("\n".join(lines), encoding="utf-8")
log("WROTE", OUT, LOG)
