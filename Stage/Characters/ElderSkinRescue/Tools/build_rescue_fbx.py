# -*- coding: utf-8 -*-
"""Build rescue ElderGarments FBX by transplanting garment payload onto the real UE Body FBX skeleton template.

Why: UE Interchange rejected the Blender-exported FBX skeleton/bind pose ("invalid bind poses; re-bound using zero pose"
and an extra 'Wenwang_MetaHuman_Rig' bone), and the skeleton frame differed from the real MetaHuman body skeleton.
The UE-exported Body FBX (SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx) is the ground truth skeleton template:
same GlobalSettings/units/axis, same root + 341 LimbNodes, same BindPose/Cluster conventions.

This script:
  * reads Body template FBX + current Elder FBX + full-precision Body bone rest matrices (Blender dump) read-only
  * keeps Body skeleton Models/NodeAttributes/Pose/Connections untouched (except removing LOD1, renaming, adding neck_01 PoseNode)
  * replaces LOD0 Geometry with Elder geometry transformed into the Body raw frame: Rz(180) + metres->cm
  * rebuilds 1 Skin + 103 Clusters with TransformLink = Body global rest matrix (== Pose matrix) and Transform = inverse(TL)
  * creates 6 materials (Hemp, Leather, Rope, Bronze, FurPelt, Wood) and deletes LOD1 branch
  * writes Deliver/SK_Wenwang_ElderGarments_Rescue.fbx + Reports/rescue_build_report.json under Stage/Characters/ElderSkinRescue
"""
import copy
import hashlib
import json
import pathlib
import sys
import time
import numpy as np

TOOLS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from fbx_lib import parse, serialize, FNode  # noqa: E402

STAGE = TOOLS.parent
EG = STAGE.parent / "ElderGarments"
TPL_PATH = EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
ELDER_PATH = EG / "Assets/Export/SK_Wenwang_ElderGarments.fbx"
BONE_JSON = STAGE / "Work/body_bone_world.json"
OUT_DIR = STAGE / "Deliver"
OUT_FBX = OUT_DIR / "SK_Wenwang_ElderGarments_Rescue.fbx"
OUT_REPORT = STAGE / "Reports/rescue_build_report.json"

MAT_ORDER = ["Hemp", "Leather", "Rope", "Bronze", "FurPelt", "Wood"]


def s(v):
    if isinstance(v, (bytes, bytearray)):
        return v.split(b"\x00")[0].decode("utf-8", "replace")
    return v


def name_base_suffix(v):
    if isinstance(v, (bytes, bytearray)):
        i = v.find(b"\x00")
        return (bytes(v[:i]), bytes(v[i:])) if i >= 0 else (bytes(v), b"")
    sv = str(v).encode("utf-8")
    return sv, b""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def conn_endpoints(c):
    return c.p(1), c.p(2)


def rtype(v):
    return v if isinstance(v, (bytes, bytearray)) else str(v)


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    tpl_data = TPL_PATH.read_bytes()
    elder_data = ELDER_PATH.read_bytes()
    tpl = parse(tpl_data)
    elder = parse(elder_data)
    bones_world = json.loads(BONE_JSON.read_text(encoding="utf-8"))["bones"]
    report = {
        "stage": "elder_skin_rescue_build",
        "template_fbx": str(TPL_PATH), "template_sha256": sha256(tpl_data), "template_bytes": len(tpl_data),
        "elder_source_fbx": str(ELDER_PATH), "elder_source_sha256": sha256(elder_data), "elder_source_bytes": len(elder_data),
        "body_bone_world_json": str(BONE_JSON),
    }

    # ------------------------------------------------------------------ parse template
    t_objs = tpl.find("Objects")
    t_conns = tpl.find("Connections")
    t_models = {o.p(0): o for o in t_objs.children if o.name == "Model"}
    t_model_names = {k: s(o.p(1)) for k, o in t_models.items()}
    t_model_types = {k: s(o.p(2)) for k, o in t_models.items()}
    t_geoms = {o.p(0): o for o in t_objs.children if o.name == "Geometry"}
    t_poses = {o.p(0): o for o in t_objs.children if o.name == "Pose"}
    t_skins = {o.p(0): o for o in t_objs.children if o.name == "Deformer" and s(o.p(2)) == "Skin"}
    t_clusters = {o.p(0): o for o in t_objs.children if o.name == "Deformer" and s(o.p(2)) == "Cluster"}
    t_mats = {o.p(0): o for o in t_objs.children if o.name == "Material"}
    t_attrs = {o.p(0): o for o in t_objs.children if o.name == "NodeAttribute"}

    # locate LOD0 / LOD1 template nodes
    lod0_model_id = next(k for k, n in t_model_names.items() if n.endswith("_LOD0") and t_model_types[k] == "Mesh")
    lod1_model_id = next(k for k, n in t_model_names.items() if n.endswith("_LOD1") and t_model_types[k] == "Mesh")
    lodgroup_id = next(k for k, t in t_model_types.items() if t == "LodGroup")
    null_id = next(k for k, t in t_model_types.items() if t == "Null")
    root_id = next(k for k, n in t_model_names.items() if n == "root" and t_model_types[k] == "Root")

    def geo_parent_of(model_id):
        for c in t_conns.children:
            if s(c.p(0)) == "OO" and c.p(2) == model_id and c.p(1) in t_geoms:
                return c.p(1)
        return None
    lod0_geo_id = geo_parent_of(lod0_model_id)
    lod1_geo_id = geo_parent_of(lod1_model_id)
    # pose for LOD0/LOD1: pose whose name ends with _LOD0 / _LOD1
    lod0_pose_id = next(k for k, o in t_poses.items() if s(o.p(1)).endswith("_LOD0"))
    lod1_pose_id = next(k for k, o in t_poses.items() if s(o.p(1)).endswith("_LOD1"))
    # skins by connection: child=skin -> parent=geometry
    def skin_of_geo(geo_id):
        for c in t_conns.children:
            if s(c.p(0)) == "OO" and c.p(2) == geo_id and c.p(1) in t_skins:
                return c.p(1)
        return None
    lod0_skin_id = skin_of_geo(lod0_geo_id)
    lod1_skin_id = skin_of_geo(lod1_geo_id)
    t_skin_clusters = {}
    for c in t_conns.children:
        if s(c.p(0)) == "OO" and c.p(1) in t_clusters and c.p(2) in t_skins:
            t_skin_clusters.setdefault(c.p(2), []).append(c.p(1))
    report["template_layout"] = {
        "null_id": null_id, "root_id": root_id, "lodgroup_id": lodgroup_id,
        "lod0_model_id": lod0_model_id, "lod0_geo_id": lod0_geo_id, "lod0_pose_id": lod0_pose_id,
        "lod0_skin_id": lod0_skin_id, "lod0_clusters": len(t_skin_clusters.get(lod0_skin_id, [])),
        "lod1_model_id": lod1_model_id, "lod1_geo_id": lod1_geo_id, "lod1_pose_id": lod1_pose_id,
        "lod1_skin_id": lod1_skin_id, "lod1_clusters": len(t_skin_clusters.get(lod1_skin_id, [])),
    }
    assert lod0_geo_id and lod1_geo_id and lod0_pose_id and lod1_pose_id and lod0_skin_id and lod1_skin_id
    assert len(t_skin_clusters[lod0_skin_id]) == 92 and len(t_skin_clusters[lod1_skin_id]) == 32, "unexpected template skin layout"
    # rename top containers / lod0 mesh / geometry / pose
    def rename_obj(node, new_base):
        base, suffix = name_base_suffix(node.props[1][1])
        node.props[1] = ("S", new_base.encode("utf-8") + suffix)
    rename_obj(t_models[null_id], "SK_Wenwang_ElderGarments")
    rename_obj(t_models[lodgroup_id], "SK_Wenwang_ElderGarments_LodGroup")
    rename_obj(t_models[lod0_model_id], "SK_Wenwang_ElderGarments_LOD0")
    rename_obj(t_geoms[lod0_geo_id], "SK_Wenwang_ElderGarments_LOD0")
    rename_obj(t_poses[lod0_pose_id], "SK_Wenwang_ElderGarments_LOD0")
    report["renamed"] = {"null": s(t_models[null_id].p(1)), "lodgroup": s(t_models[lodgroup_id].p(1)),
                         "lod0_model": s(t_models[lod0_model_id].p(1)), "lod0_geo": s(t_geoms[lod0_geo_id].p(1)),
                         "lod0_pose": s(t_poses[lod0_pose_id].p(1))}

    # ------------------------------------------------------------------ elder payload
    e_objs = elder.find("Objects")
    e_conns = elder.find("Connections")
    e_models = {o.p(0): o for o in e_objs.children if o.name == "Model"}
    e_model_names = {k: s(o.p(1)) for k, o in e_models.items()}
    e_geoms = [o for o in e_objs.children if o.name == "Geometry"]
    e_geoms.sort(key=lambda g: -len(g.find("Vertices").p(0)))
    eg = e_geoms[0]
    e_clusters = {o.p(0): o for o in e_objs.children if o.name == "Deformer" and s(o.p(2)) == "Cluster"}
    # bone (child) -> cluster (parent)
    cl_bone = {}
    for c in e_conns.children:
        if s(c.p(0)) == "OO" and c.p(2) in e_clusters and c.p(1) in e_models:
            cl_bone[c.p(2)] = e_model_names.get(c.p(1))
    # geometry arrays
    Vraw = np.asarray(eg.find("Vertices").p(0), dtype=np.float64).reshape(-1, 3)
    nv = len(Vraw)
    Vout = Vraw.copy()
    Vout[:, 0] *= -1.0
    Vout[:, 1] *= -1.0
    Vout *= 100.0  # metres -> template raw cm, Rz(180) matches Body raw frame
    e_pvi = np.asarray(eg.find("PolygonVertexIndex").p(0), dtype=np.int32)
    loop_vi = np.where(e_pvi >= 0, e_pvi, -e_pvi - 1).astype(np.int32)
    npoly = int((e_pvi < 0).sum())
    # layers
    def layer(node, lname):
        for le in node.children:
            if le.name == lname:
                return le
        raise KeyError(lname)

    le_n = layer(eg, "LayerElementNormal")
    n_map = s(le_n.find("MappingInformationType").p(0))
    n_ref = s(le_n.find("ReferenceInformationType").p(0))
    n_vals = np.asarray(le_n.find("Normals").p(0), dtype=np.float64)
    n_idx = np.asarray(le_n.find("NormalsIndex").p(0), dtype=np.int64) if le_n.find("NormalsIndex") is not None else None
    if n_map == "ByVertice":
        per_v_n = n_vals.reshape(-1, 3)
        if n_idx is not None:
            per_v_n = per_v_n[n_idx]
    elif n_map == "ByPolygonVertex":
        per_v_n = None
    else:
        raise RuntimeError("unsupported elder normal mapping " + n_map)
    if per_v_n is not None:
        assert len(per_v_n) == nv, (len(per_v_n), nv)
        per_v_n = per_v_n.copy()
        per_v_n[:, 0] *= -1.0
        per_v_n[:, 1] *= -1.0
        normals_arr = per_v_n.reshape(-1).astype(np.float64)
        normals_index = loop_vi.copy()
    else:
        pv_n = n_vals.reshape(-1, 3).copy()
        pv_n[:, 0] *= -1.0
        pv_n[:, 1] *= -1.0
        normals_arr = pv_n.reshape(-1).astype(np.float64)
        normals_index = (n_idx if n_idx is not None else np.arange(len(e_pvi), dtype=np.int32)).astype(np.int32)

    le_uv = layer(eg, "LayerElementUV")
    uv_map = s(le_uv.find("MappingInformationType").p(0))
    uv_ref = s(le_uv.find("ReferenceInformationType").p(0))
    e_uv = np.asarray(le_uv.find("UV").p(0), dtype=np.float64)
    e_uvi = np.asarray(le_uv.find("UVIndex").p(0), dtype=np.int32) if le_uv.find("UVIndex") is not None else None
    if uv_map == "ByPolygonVertex" and uv_ref == "IndexToDirect":
        uv_out = e_uv.copy(); uvi_out = e_uvi.copy()
        assert len(uvi_out) == len(e_pvi)
    elif uv_map == "ByControlPoint" or uv_map == "ByVertice":
        uv_out = e_uv.copy(); uvi_out = loop_vi.copy()
        assert len(uv_out) == nv * 2
    else:
        raise RuntimeError("unsupported elder uv mapping %s/%s" % (uv_map, uv_ref))

    le_c = layer(eg, "LayerElementColor")
    col_map = s(le_c.find("MappingInformationType").p(0))
    col_ref = s(le_c.find("ReferenceInformationType").p(0))
    e_col = np.asarray(le_c.find("Colors").p(0), dtype=np.float64)
    e_coli = np.asarray(le_c.find("ColorIndex").p(0), dtype=np.int32) if le_c.find("ColorIndex") is not None else None
    assert col_map == "ByPolygonVertex" and col_ref == "IndexToDirect", (col_map, col_ref)
    col_out = e_col.copy(); coli_out = e_coli.copy()
    assert len(coli_out) == len(e_pvi)

    le_m = layer(eg, "LayerElementMaterial")
    e_mats = np.asarray(le_m.find("Materials").p(0), dtype=np.int32)
    assert len(e_mats) == npoly
    # check material slot usage
    mat_usage = np.bincount(e_mats, minlength=6).tolist()
    report["elder_geometry"] = {"verts": nv, "polys": npoly, "loops": int(len(e_pvi)), "normals": [n_map, n_ref],
                                "uv": [uv_map, uv_ref], "color": [col_map, col_ref], "material_usage": mat_usage,
                                "raw_bounds_min": [round(float(x), 4) for x in Vraw.min(0)],
                                "raw_bounds_max": [round(float(x), 4) for x in Vraw.max(0)],
                                "body_raw_bounds_min": [round(float(x), 4) for x in Vout.min(0)],
                                "body_raw_bounds_max": [round(float(x), 4) for x in Vout.max(0)]}

    # ------------------------------------------------------------------ patch template LOD0 geometry
    tg = t_geoms[lod0_geo_id]

    def set_child_arr(node, child_name, arr):
        ch = node.find(child_name)
        if ch is None:
            raise KeyError(child_name)
        arr = np.ascontiguousarray(arr)
        typ = "d" if arr.dtype == np.float64 else ("i" if arr.dtype == np.int32 else None)
        assert typ, arr.dtype
        ch.props = [(typ, arr)]

    tg.find("Vertices").props = [("d", np.ascontiguousarray(Vout.reshape(-1)))]
    tg.find("PolygonVertexIndex").props = [("i", np.ascontiguousarray(e_pvi.astype(np.int32)))]
    tlen = layer(tg, "LayerElementNormal")
    assert s(tlen.find("MappingInformationType").p(0)) == "ByPolygonVertex"
    assert s(tlen.find("ReferenceInformationType").p(0)) == "IndexToDirect"
    set_child_arr(tlen, "Normals", normals_arr)
    set_child_arr(tlen, "NormalsIndex", normals_index.astype(np.int32))
    tluv = layer(tg, "LayerElementUV")
    assert s(tluv.find("MappingInformationType").p(0)) == "ByPolygonVertex"
    assert s(tluv.find("ReferenceInformationType").p(0)) == "IndexToDirect"
    set_child_arr(tluv, "UV", uv_out.astype(np.float64))
    set_child_arr(tluv, "UVIndex", uvi_out.astype(np.int32))
    tlc = layer(tg, "LayerElementColor")
    assert s(tlc.find("MappingInformationType").p(0)) == "ByPolygonVertex"
    assert s(tlc.find("ReferenceInformationType").p(0)) == "IndexToDirect"
    set_child_arr(tlc, "Colors", col_out.astype(np.float64))
    set_child_arr(tlc, "ColorIndex", coli_out.astype(np.int32))
    tlm = layer(tg, "LayerElementMaterial")
    assert s(tlm.find("MappingInformationType").p(0)) == "ByPolygon"
    assert s(tlm.find("ReferenceInformationType").p(0)) == "IndexToDirect"
    set_child_arr(tlm, "Materials", e_mats.astype(np.int32))

    # ------------------------------------------------------------------ elder weights -> per-vertex top4 normalize
    vw = [dict() for _ in range(nv)]
    weight_src_bones = set()
    for cid, cl in e_clusters.items():
        bn = cl_bone.get(cid)
        if bn is None:
            continue
        ixn = cl.find("Indexes"); wn = cl.find("Weights")
        if ixn is None or wn is None or len(ixn.p(0)) == 0:
            continue
        idx = np.asarray(ixn.p(0), dtype=np.int64); w = np.asarray(wn.p(0), dtype=np.float64)
        assert len(idx) == len(w)
        weight_src_bones.add(bn)
        for vi, wi in zip(idx.tolist(), w.tolist()):
            assert 0 <= vi < nv
            vw[vi][bn] = vw[vi].get(bn, 0.0) + wi
    bone_weights = {}
    dropped = 0
    for vi, d in enumerate(vw):
        if not d:
            raise RuntimeError("vertex %d has no weights" % vi)
        items = sorted(d.items(), key=lambda kv: -kv[1])
        if len(items) > 4:
            dropped += len(items) - 4
            items = items[:4]
        tot = sum(w for _, w in items)
        if tot <= 0:
            raise RuntimeError("vertex %d zero weight sum" % vi)
        for bn, w in items:
            bone_weights.setdefault(bn, [[], []])
            bone_weights[bn][0].append(vi)
            bone_weights[bn][1].append(w / tot)
    report["elder_weights"] = {
        "source_clusters": len(e_clusters), "source_weighted_bones": len(weight_src_bones),
        "used_bones": len(bone_weights), "weighted_vertices": len(vw), "max_influences_after": max(len(d) for d in vw),
        "dropped_extra_influences": dropped,
        "top_bones": sorted([(b, len(v[0])) for b, v in bone_weights.items()], key=lambda x: -x[1])[:10],
        "root_weight_present": "root" in bone_weights,
    }

    # ------------------------------------------------------------------ bone matrices from Body world dump
    def bone_pose_matrix(bn):
        rec = bones_world[bn]
        R = np.asarray(rec["R_world"], dtype=np.float64)
        t = np.asarray(rec["t_world_m"], dtype=np.float64) * 100.0
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = R
        M[:3, 3] = t
        return M

    # scope validation: compare computed matrices to template cluster TL for all 124 template clusters
    cl_bone_tpl = {}
    for c in t_conns.children:
        if s(c.p(0)) == "OO" and c.p(2) in t_clusters and c.p(1) in t_models:
            cl_bone_tpl[c.p(2)] = t_model_names.get(c.p(1))
    scope_errs = []
    for cid, bn in cl_bone_tpl.items():
        tl = np.asarray(t_clusters[cid].find("TransformLink").p(0), dtype=np.float64).reshape(4, 4).T
        M = bone_pose_matrix(bn)
        scope_errs.append((float(np.abs(M - tl).max()), bn))
    scope_errs.sort(reverse=True)
    report["skeleton_scope_check"] = {"compared": len(scope_errs), "worst": [(n, round(e, 5)) for e, n in scope_errs[:6]],
                                      "mean_cm": round(float(np.mean([e for e, _ in scope_errs])), 6)}

    # template skeleton LimbNode name -> id
    t_limb_by_name = {t_model_names[k]: k for k in t_models if t_model_types[k] == "LimbNode"}
    missing_bones = sorted(set(bone_weights) - set(t_limb_by_name))
    assert not missing_bones, "elder weighted bones missing in Body template: %s" % missing_bones

    # ------------------------------------------------------------------ pose LOD0: add missing PoseNodes
    pose0 = t_poses[lod0_pose_id]
    pose_nodes = {pn.find("Node").p(0): pn for pn in pose0.find_all("PoseNode")}
    pose_added = []
    for bn in sorted(bone_weights):
        bid = t_limb_by_name[bn]
        if bid not in pose_nodes:
            M = bone_pose_matrix(bn)
            pn = FNode("PoseNode")
            pn.children = [FNode("Node", [("L", bid)]), FNode("Matrix", [("d", np.ascontiguousarray(M.flatten(order="F"), dtype=np.float64))])]
            # insert before first non-PoseNode? Pose children: Type, Version, NbPoseNodes, PoseNode... -> append at end is fine
            pose0.children.append(pn)
            pose_nodes[bid] = pn
            pose_added.append(bn)
    nb = pose0.find("NbPoseNodes")
    nb.props = [("I", len(pose_nodes))]
    report["pose_lod0"] = {"entries_before": len(pose_nodes) - len(pose_added), "entries_after": len(pose_nodes), "added_bones": pose_added}

    # ------------------------------------------------------------------ build skin + clusters, replace materials, drop LOD1
    # IDs to remove: all Deformer + Material + LOD1 model/geo/pose
    remove_ids = set()
    for o in t_objs.children:
        if o.name in ("Deformer", "Material"):
            remove_ids.add(o.p(0))
    remove_ids.update({lod1_model_id, lod1_geo_id, lod1_pose_id})
    # verify nothing else references removed ids except geometry/skeleton etc.
    # keep nodes: remove from Objects
    t_objs.children = [o for o in t_objs.children if o.p(0) not in remove_ids]
    # filter connections
    t_conns.children = [c for c in t_conns.children if not (c.p(1) in remove_ids or c.p(2) in remove_ids)]

    new_ids = [max([o.p(0) for o in tpl.find("Objects").children] + [2043000000000]) + 1000 + i for i in range(200)]

    def mk_conn(kind, child, parent):
        return FNode("C", [("S", kind.encode("ascii")), ("L", int(child)), ("L", int(parent))])

    # --- Skin clone (template skin proto captured before removal)
    # we need original skin/cluster protos: re-parse template for clean protos
    tpl2 = parse(tpl_data)
    objs2 = tpl2.find("Objects")
    skins2 = {o.p(0): o for o in objs2.children if o.name == "Deformer" and s(o.p(2)) == "Skin"}
    clusters2 = {o.p(0): o for o in objs2.children if o.name == "Deformer" and s(o.p(2)) == "Cluster"}
    conns2 = tpl2.find("Connections").children
    skin_cls2 = {}
    for c in conns2:
        if s(c.p(0)) == "OO" and c.p(1) in clusters2 and c.p(2) in skins2:
            skin_cls2.setdefault(c.p(2), []).append(c.p(1))
    skin_proto = copy.deepcopy(skins2[lod0_skin_id])
    # choose a cluster with Indexes/Weights as proto
    proto_cid = next(c for c in skin_cls2[lod0_skin_id] if clusters2[c].find("Indexes") is not None)
    cluster_proto = copy.deepcopy(clusters2[proto_cid])
    mat_proto = copy.deepcopy(next(o for o in objs2.children if o.name == "Material"))

    id_iter = iter(new_ids)
    skin_new = copy.deepcopy(skin_proto)
    skin_new_id = next(id_iter)
    skin_new.props[0] = ("L", skin_new_id)
    skin_new.props[1] = ("S", b"DefaultSkin")
    t_objs.children.append(skin_new)
    t_conns.children.append(mk_conn("OO", skin_new_id, lod0_geo_id))
    report["skin"] = {"id": skin_new_id, "name": "DefaultSkin"}

    cluster_info = []
    added_conns = []
    max_tl_err = 0.0
    for bn in sorted(bone_weights):
        idxs, ws = bone_weights[bn]
        idx_arr = np.asarray(idxs, dtype=np.int32)
        w_arr = np.asarray(ws, dtype=np.float64)
        # sort by index for determinism
        order = np.argsort(idx_arr, kind="stable")
        idx_arr = idx_arr[order]; w_arr = w_arr[order]
        M = bone_pose_matrix(bn)
        # if bone in template pose, assert computed matches template matrix closely
        bid = t_limb_by_name[bn]
        tpn = pose_nodes[bid]
        tpl_mat = np.asarray(tpn.find("Matrix").p(0), dtype=np.float64).reshape(4, 4).T
        err = float(np.abs(M - tpl_mat).max())
        max_tl_err = max(max_tl_err, err)
        # use exact template pose matrix when available so TL == Pose bit-for-bit
        M_use = tpl_mat.copy() if bn not in pose_added else M
        cl = copy.deepcopy(cluster_proto)
        cid = next(id_iter)
        cl.props[0] = ("L", cid)
        cl.props[1] = ("S", ("DefaultSkin_" + bn).encode("utf-8"))
        cl.find("Indexes").props = [("i", np.ascontiguousarray(idx_arr))]
        cl.find("Weights").props = [("d", np.ascontiguousarray(w_arr))]
        cl.find("Transform").props = [("d", np.ascontiguousarray(np.linalg.inv(M_use).flatten(order="F"), dtype=np.float64))]
        cl.find("TransformLink").props = [("d", np.ascontiguousarray(M_use.flatten(order="F"), dtype=np.float64))]
        t_objs.children.append(cl)
        added_conns.append(mk_conn("OO", cid, skin_new_id))      # cluster -> skin
        added_conns.append(mk_conn("OO", bid, cid))              # bone -> cluster
        cluster_info.append({"bone": bn, "verts": int(len(idx_arr)), "weight_sum": round(float(w_arr.sum()), 4),
                             "tl_pose_err_cm": round(err, 6), "pose_added": bn in pose_added})
    t_conns.children.extend(added_conns)
    report["clusters"] = {"count": len(cluster_info), "max_tl_vs_pose_err_cm": round(max_tl_err, 6),
                          "bones": [c["bone"] for c in cluster_info]}
    report["cluster_samples"] = cluster_info[:5]

    # --- materials
    mat_suffix = name_base_suffix(mat_proto.p(1))[1] or b"\x00\x01Material"
    mat_ids = []
    for key in MAT_ORDER:
        m = copy.deepcopy(mat_proto)
        mid = next(id_iter)
        m.props[0] = ("L", mid)
        m.props[1] = ("S", ("M_Elder_" + key).encode("utf-8") + mat_suffix)
        t_objs.children.append(m)
        t_conns.children.append(mk_conn("OO", mid, lod0_model_id))
        mat_ids.append(mid)
    report["materials"] = [{"slot": i, "name": "M_Elder_" + k, "id": mat_ids[i]} for i, k in enumerate(MAT_ORDER)]

    # --- update Definitions counts
    defs = tpl.find("Definitions")
    counts = {}
    for o in t_objs.children:
        key = o.name
        counts[key] = counts.get(key, 0) + 1
    def_updates = []
    for ot in defs.find_all("ObjectType"):
        nm = s(ot.p(0)) if len(ot.props) > 0 else ""
        cn = ot.find("Count")
        if cn is not None and nm in counts:
            old = cn.p(0)
            cn.props = [("I", counts[nm])]
            def_updates.append([nm, old, counts[nm]])
    report["definitions_count_updates"] = def_updates

    # update header scene info? leave. update Creator/Application? leave template authoring metadata (do not fake).
    # ------------------------------------------------------------------ verify structural invariants before write
    # 1) Cluster TL == Pose matrix bit-for-bit for every cluster bone
    out_objs_by_id = {o.p(0): o for o in t_objs.children}
    pose_by_node = {pn.find("Node").p(0): np.asarray(pn.find("Matrix").p(0), dtype=np.float64) for pn in pose0.find_all("PoseNode")}
    verify = {"cluster_pose_mismatch": [], "cluster_inv_mismatch": 0, "skeleton_limb_count": 0}
    for cid in [c.p(1) for c in t_conns.children if c.p(2) == skin_new_id]:
        cl = out_objs_by_id[cid]
        bid = next(c.p(1) for c in t_conns.children if s(c.p(0)) == "OO" and c.p(2) == cid and c.p(1) in out_objs_by_id and out_objs_by_id[c.p(1)].name == "Model")
        tl_raw = np.asarray(cl.find("TransformLink").p(0), dtype=np.float64)
        tr_raw = np.asarray(cl.find("Transform").p(0), dtype=np.float64)
        pm = pose_by_node.get(bid)
        if pm is None or np.abs(tl_raw - pm).max() > 1e-9:
            verify["cluster_pose_mismatch"].append(s(cl.p(1)))
        if np.abs(tr_raw.reshape(4, 4).T @ tl_raw.reshape(4, 4).T - np.eye(4)).max() > 1e-9:
            verify["cluster_inv_mismatch"] += 1
    verify["skeleton_limb_count"] = sum(1 for o in t_objs.children if o.name == "Model" and s(o.p(2)) == "LimbNode")
    verify["model_type_counts"] = {}
    for o in t_objs.children:
        if o.name == "Model":
            k = s(o.p(2)); verify["model_type_counts"][k] = verify["model_type_counts"].get(k, 0) + 1
    verify["lod1_absent"] = not any(o.p(0) in {lod1_model_id, lod1_geo_id, lod1_pose_id} for o in t_objs.children)
    verify["objects_count"] = len(t_objs.children)
    verify["connections_count"] = len(t_conns.children)
    report["pre_write_verify"] = verify
    assert not verify["cluster_pose_mismatch"], verify["cluster_pose_mismatch"]
    assert verify["cluster_inv_mismatch"] == 0

    # ------------------------------------------------------------------ serialize, reparse & self-check
    blob = serialize(tpl, tpl_data)
    OUT_FBX.write_bytes(blob)
    chk = parse(blob)
    c_objs = chk.find("Objects")
    c_models = [o for o in c_objs.children if o.name == "Model"]
    c_geos = [o for o in c_objs.children if o.name == "Geometry"]
    c_poses = [o for o in c_objs.children if o.name == "Pose"]
    c_defs = [o for o in c_objs.children if o.name == "Deformer"]
    c_mats = [o for o in c_objs.children if o.name == "Material"]
    g0 = c_geos[0]
    report["output"] = {
        "path": str(OUT_FBX), "bytes": len(blob), "sha256": sha256(blob),
        "reparse_ok": True, "objects": len(c_objs.children), "models": len(c_models),
        "limb_nodes": sum(1 for o in c_models if s(o.p(2)) == "LimbNode"),
        "root_models": sum(1 for o in c_models if s(o.p(2)) == "Root"),
        "geometries": len(c_geos), "poses": len(c_poses), "deformers": len(c_defs), "materials": len(c_mats),
        "geometry": {"verts": len(g0.find("Vertices").p(0)) // 3, "loops": len(g0.find("PolygonVertexIndex").p(0)),
                     "polys": int((np.asarray(g0.find("PolygonVertexIndex").p(0)) < 0).sum())},
        "material_names": [s(m.p(1)) for m in c_mats],
        "pose_names": [s(p.p(1)) for p in c_poses],
        "global_settings": {s(p.p(0)) if isinstance(p.p(0), (bytes, bytearray)) else p.p(0): p.p(4)
                            for p in chk.find("GlobalSettings").find("Properties70").children
                            if p.name == "P" and len(p.props) >= 5 and s(p.p(0) if isinstance(p.p(0), (bytes, bytearray)) else str(p.p(0))) in
                            ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis", "CoordAxisSign", "UnitScaleFactor", "OriginalUnitScaleFactor")},
    }
    report["elapsed_s"] = round(time.time() - t0, 2)
    OUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", OUT_FBX, len(blob), "bytes sha", report["output"]["sha256"][:16])
    print("clusters", len(cluster_info), "limbs", report["output"]["limb_nodes"], "materials", report["output"]["material_names"])
    print("scope worst cm", report["skeleton_scope_check"]["worst"][:3], "max pose err", report["clusters"]["max_tl_vs_pose_err_cm"])
    print("WROTE", OUT_REPORT)


if __name__ == "__main__":
    main()
