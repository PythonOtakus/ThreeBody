# -*- coding: utf-8 -*-
"""Pure-Python structural verification of Deliver/SK_Wenwang_ElderGarments_Rescue.fbx against the Body template."""
import hashlib
import json
import pathlib
import sys
from collections import Counter, defaultdict
import numpy as np

TOOLS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from fbx_lib import parse  # noqa: E402

STAGE = TOOLS.parent
EG = STAGE.parent / "ElderGarments"
TPL = EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
SRC = EG / "Assets/Export/SK_Wenwang_ElderGarments.fbx"
OUT = STAGE / "Deliver/SK_Wenwang_ElderGarments_Rescue.fbx"
REP = STAGE / "Reports/rescue_verify.json"


def s(v):
    return v.split(b"\x00")[0].decode("utf-8", "replace") if isinstance(v, (bytes, bytearray)) else v


def main():
    data = OUT.read_bytes()
    root = parse(data)
    tpl = parse(TPL.read_bytes())
    src = parse(SRC.read_bytes())
    objs = root.find("Objects")
    conns = root.find("Connections").children
    models = {o.p(0): o for o in objs.children if o.name == "Model"}
    mname = {k: s(o.p(1)) for k, o in models.items()}
    mtype = {k: s(o.p(2)) for k, o in models.items()}
    geos = [o for o in objs.children if o.name == "Geometry"]
    poses = [o for o in objs.children if o.name == "Pose"]
    skins = [o for o in objs.children if o.name == "Deformer" and s(o.p(2)) == "Skin"]
    clusters = {o.p(0): o for o in objs.children if o.name == "Deformer" and s(o.p(2)) == "Cluster"}
    mats = {o.p(0): o for o in objs.children if o.name == "Material"}
    rep = {"file": str(OUT), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    # parent map (only model->model skeleton edges; bone also connects to Cluster, which must not override)
    par = {}
    for c in conns:
        if s(c.p(0)) == "OO" and c.p(2) in models and c.p(1) in models:
            par[c.p(1)] = c.p(2)
    rep["object_counts"] = dict(Counter(k.name if k.name != "Deformer" else "Deformer:" + s(k.p(2)) for k in objs.children))
    rep["model_types"] = dict(Counter(mtype.values()))
    rep["global_settings"] = {s(p.p(0)): p.p(4) for p in root.find("GlobalSettings").find("Properties70").children
                              if p.name == "P" and len(p.props) >= 5 and s(p.p(0)) in
                              ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis", "CoordAxisSign", "UnitScaleFactor", "OriginalUnitScaleFactor")}
    # 1) skeleton identical to body template (names, types, hierarchy, Lcl/PreRotation properties)
    t_objs = tpl.find("Objects")
    t_models = {o.p(0): o for o in t_objs.children if o.name == "Model"}
    t_mname = {k: s(o.p(1)) for k, o in t_models.items()}
    t_mtype = {k: s(o.p(2)) for k, o in t_models.items()}
    t_par = {}
    t_models_all = {o.p(0): o for o in tpl.find("Objects").children if o.name == "Model"}
    for c in tpl.find("Connections").children:
        if s(c.p(0)) == "OO" and c.p(2) in t_models_all and c.p(1) in t_models_all:
            t_par[c.p(1)] = c.p(2)

    def skel_key(node, name_map, type_map, par_map):
        pid = par_map.get(node.p(0))
        return (name_map[node.p(0)], type_map[node.p(0)], name_map.get(pid) if pid in name_map else pid)

    t_lookup = {}
    for k, o in t_models.items():
        if t_mtype[k] == "LimbNode":
            t_lookup[skel_key(o, t_mname, t_mtype, t_par)] = o
    mism = []; missing = []
    limb_out = [o for k, o in models.items() if mtype[k] == "LimbNode"]
    for o in limb_out:
        key = skel_key(o, mname, mtype, par)
        if key not in t_lookup:
            mism.append(key[0] + ":missing_in_template")
            continue
        to = t_lookup[key]
        p1 = {s(q.p(0)): [float(x[1]) for x in q.props[4:] if x[0] in ("D", "F", "I", "L")] for q in o.find("Properties70").children if q.name == "P"}
        p2 = {s(q.p(0)): [float(x[1]) for x in q.props[4:] if x[0] in ("D", "F", "I", "L")] for q in to.find("Properties70").children if q.name == "P"}
        for kk in ("Lcl Translation", "Lcl Rotation", "Lcl Scaling", "PreRotation", "PostRotation"):
            if kk in p1 or kk in p2:
                a = np.array(p1.get(kk, []), float); b = np.array(p2.get(kk, []), float)
                if a.shape != b.shape or np.abs(a - b).max() > 1e-9:
                    mism.append(key[0] + ":" + kk)
    rep["skeleton_vs_template"] = {"limb_count": len(limb_out), "template_limb_count": sum(1 for k in t_models if t_mtype[k] == "LimbNode"),
                                   "mismatches": mism[:20], "mismatch_count": len(mism)}
    # 2) materials & connections
    mat_children = {s(m.p(1)): m.p(0) for m in mats.values()}
    rep["materials"] = {"names": [s(m.p(1)) for m in mats.values()], "connected_to_mesh_model": {}}
    for nm, mid in mat_children.items():
        p = next((c.p(2) for c in conns if c.p(1) == mid and c.p(2) in models), None)
        rep["materials"]["connected_to_mesh_model"][nm] = mname.get(p)
    # 3) cluster / pose consistency
    pose_nodes = {}
    for po in poses:
        for pn in po.find_all("PoseNode"):
            pose_nodes[pn.find("Node").p(0)] = np.asarray(pn.find("Matrix").p(0), float)
    skin_ids = {o.p(0) for o in skins}
    cl2skin = {}; cl2bone = {}
    for c in conns:
        if s(c.p(0)) != "OO":
            continue
        a, b = c.p(1), c.p(2)
        if a in clusters and b in skin_ids:
            cl2skin[a] = b
        if a in models and b in clusters:
            cl2bone[b] = a
    nv = len(geos[0].find("Vertices").p(0)) // 3
    ws = np.zeros(nv); inf = np.zeros(nv, dtype=int)
    tl_eq = 0; tr_ok = 0; tl_err = 0.0
    zero_w = 0; root_w = 0
    for cid, cl in clusters.items():
        tl = np.asarray(cl.find("TransformLink").p(0), float)
        tr = np.asarray(cl.find("Transform").p(0), float)
        pm = pose_nodes.get(cl2bone.get(cid))
        if pm is not None:
            e = float(np.abs(tl - pm).max()); tl_err = max(tl_err, e)
            if e < 1e-12: tl_eq += 1
        if np.abs(tr.reshape(4, 4).T @ tl.reshape(4, 4).T - np.eye(4)).max() < 1e-9:
            tr_ok += 1
        bn = mname.get(cl2bone.get(cid))
        if bn == "root": root_w += 1
        ix = cl.find("Indexes"); wn = cl.find("Weights")
        if ix is not None and wn is not None and len(ix.p(0)):
            idx = np.asarray(ix.p(0), int); w = np.asarray(wn.p(0), float)
            np.add.at(ws, idx, w); np.add.at(inf, idx, 1)
    rep["clusters"] = {"count": len(clusters), "all_linked_skin": len(cl2skin) == len(clusters), "all_linked_bone": len(cl2bone) == len(clusters),
                       "pose_nodes": len(pose_nodes), "tl_equals_pose_exact": tl_eq, "max_tl_pose_err": tl_err,
                       "transform_is_inv_tl": tr_ok, "unweighted_verts": int((inf == 0).sum()), "max_influences": int(inf.max()),
                       "weight_sum_min": float(ws.min()), "weight_sum_max": float(ws.max()), "root_weight_present": root_w > 0,
                       "cluster_in_skin": len(cl2skin), "bone_names_sample": [mname.get(cl2bone.get(c)) for c in list(clusters)[:8]]}
    # 4) geometry checks
    g = geos[0]
    v = np.asarray(g.find("Vertices").p(0), float).reshape(-1, 3)
    pvi = np.asarray(g.find("PolygonVertexIndex").p(0), int)
    polys = int((pvi < 0).sum())
    layers = {}
    for le in g.children:
        if le.name.startswith("LayerElement") and le.find("MappingInformationType") is not None:
            d = {"map": s(le.find("MappingInformationType").p(0)), "ref": s(le.find("ReferenceInformationType").p(0))}
            for ch in le.children:
                if ch.name in ("Normals", "NormalsIndex", "UV", "UVIndex", "Colors", "ColorIndex", "Materials"):
                    d[ch.name] = int(len(ch.p(0)))
            layers[le.name] = d
    rep["geometry"] = {"verts": len(v), "polys": polys, "loops": len(pvi), "bounds_min": np.round(v.min(0), 4).tolist(), "bounds_max": np.round(v.max(0), 4).tolist(), "layers": layers}
    # 5b) geometry payload roundtrip vs source Elder FBX (vertex Rz180 & m->cm; others exact)
    sg = [o for o in src.find("Objects").children if o.name == "Geometry"]
    sg = max(sg, key=lambda g: len(g.find("Vertices").p(0)))
    sv = np.asarray(sg.find("Vertices").p(0), float).reshape(-1, 3); sv[:, 0] *= -1; sv[:, 1] *= -1; sv *= 100.0
    def lay(g, nm):
        return next(le for le in g.children if le.name == nm)
    def arr(le, nm, dt=float):
        return np.asarray(le.find(nm).p(0), dt)
    payload = {
        "vertices_equal": bool(np.abs(v - sv).max() < 1e-9),
        "pvi_equal": bool(np.array_equal(pvi, arr(lay(sg, "LayerElementMaterial"), "Materials", int)) is False and np.array_equal(pvi, np.asarray(sg.find("PolygonVertexIndex").p(0), int))),
        "uv_equal": bool(np.array_equal(arr(lay(g, "LayerElementUV"), "UV"), arr(lay(sg, "LayerElementUV"), "UV")) and np.array_equal(arr(lay(g, "LayerElementUV"), "UVIndex", int), arr(lay(sg, "LayerElementUV"), "UVIndex", int))),
        "colors_equal": bool(np.array_equal(arr(lay(g, "LayerElementColor"), "Colors"), arr(lay(sg, "LayerElementColor"), "Colors")) and np.array_equal(arr(lay(g, "LayerElementColor"), "ColorIndex", int), arr(lay(sg, "LayerElementColor"), "ColorIndex", int))),
        "materials_equal": bool(np.array_equal(arr(lay(g, "LayerElementMaterial"), "Materials", int), arr(lay(sg, "LayerElementMaterial"), "Materials", int))),
        "normals_transformed_ok": False,
    }
    sn = arr(lay(sg, "LayerElementNormal"), "Normals").reshape(-1, 3).copy(); sn[:, 0] *= -1; sn[:, 1] *= -1
    on = arr(lay(g, "LayerElementNormal"), "Normals").reshape(-1, 3)
    loop_vi = np.where(pvi >= 0, pvi, -pvi - 1)
    ni = arr(lay(g, "LayerElementNormal"), "NormalsIndex", int)
    payload["normals_transformed_ok"] = bool(np.abs(on[ni] - sn[loop_vi]).max() < 1e-9)
    payload["ok"] = all(v_ for k, v_ in payload.items() if k != "ok")
    rep["geometry_payload_vs_elder_source"] = payload
    # 5) leftover removed references
    all_ids = {o.p(0) for o in objs.children}
    dangling = [c for c in conns if (c.p(1) != 0 and c.p(1) not in all_ids) or (c.p(2) != 0 and c.p(2) not in all_ids)]
    rep["dangling_connections"] = len(dangling)
    rep["bad_markers"] = {"has_Wenwang_MetaHuman_Rig": any("Wenwang_MetaHuman_Rig" in s(o.p(1)) for o in objs.children if len(o.props) > 1),
                          "has_LOD1": any("_LOD1" in s(o.p(1)) for o in objs.children if len(o.props) > 1),
                          "has_root_limb_extra": any(s(o.p(1)) == "root" and s(o.p(2)) == "LimbNode" for o in objs.children if o.name == "Model")}
    # 6) definitions counts vs actual
    defs = root.find("Definitions")
    dc = {}
    for ot in defs.find_all("ObjectType"):
        nm = s(ot.p(0)) if ot.props else ""
        cn = ot.find("Count")
        if cn is not None:
            actual = sum(1 for o in objs.children if o.name == nm) if nm != "GlobalSettings" else (1 if root.find("GlobalSettings") is not None else 0)
            dc[nm] = [int(cn.p(0)), actual]
    rep["definitions_counts_match"] = all(a == b for a, b in dc.values())
    rep["definitions"] = dc
    rep["ok"] = (len(mism) == 0 and tl_err < 1e-9 and tl_eq == len(clusters) and tr_ok == len(clusters) and int((inf == 0).sum()) == 0
                 and len(clusters) == 103 and len(limb_out) == 341 and len(dangling) == 0 and rep["definitions_counts_match"]
                 and payload["ok"] and not any(rep["bad_markers"].values())
                 and all(rep["materials"]["connected_to_mesh_model"].get("M_Elder_" + k) == "SK_Wenwang_ElderGarments_LOD0" for k in ("Hemp", "Leather", "Rope", "Bronze", "FurPelt", "Wood")))
    REP.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("OK" if rep["ok"] else "FAIL", OUT.name, len(data), "sha", rep["sha256"][:16])
    print("counts", rep["model_types"], "materials", rep["materials"]["names"])
    print("clusters", rep["clusters"]["count"], "tl==pose exact", tl_eq, "max tl err", tl_err, "tr ok", tr_ok, "unweighted", rep["clusters"]["unweighted_verts"], "max inf", rep["clusters"]["max_influences"])
    print("geometry", rep["geometry"]["verts"], rep["geometry"]["polys"], rep["geometry"]["bounds_min"], rep["geometry"]["bounds_max"])
    print("skeleton mismatches", len(mism), mism[:3], "dangling", len(dangling), "bad", rep["bad_markers"], "defs ok", rep["definitions_counts_match"])
    if not rep["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
