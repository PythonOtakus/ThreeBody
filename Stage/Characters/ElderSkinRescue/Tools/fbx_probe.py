# -*- coding: utf-8 -*-
"""Probe FBX files: GlobalSettings, nodes, bind pose vs cluster matrices. Read-only."""
import json
import pathlib
import sys
import numpy as np
from fbx_lib import parse, prop70, global_settings, serialize

STAGE = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderSkinRescue")
EG = pathlib.Path(r"E:\Projects\ThreeBody\Stage\Characters\ElderGarments")
OUT = STAGE / "Reports" / "fbx_probe.json"
FILES = {
    "body_ue": EG / "Work/actual_walter/SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx",
    "elder_old_bak": EG / "Backups/rebind_walter_20261222/SK_Wenwang_ElderGarments.fbx.bak",
    "elder_current": EG / "Assets/Export/SK_Wenwang_ElderGarments.fbx",
    "elder_roundtrip": EG / "Work/actual_walter/Elder_UE_roundtrip.fbx",
}

def nm(v):
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace")
    return v

def prop_id(v):
    return v if isinstance(v, int) else None

def mdiff(A, B):
    A = np.asarray(A, float); B = np.asarray(B, float)
    return float(np.abs(A - B).max())

def parse_matrix(props):
    # Geometry/Model Transform properties are 'd' arrays of 16
    if not props:
        return None
    t, v = props[0]
    if t == "d" and len(v) == 16:
        return np.array(v, float).reshape(4, 4).T  # FBX stores column-major? check; keep raw too
    return None

def parse_matrix_colmajor(props):
    if not props:
        return None
    t, v = props[0]
    if t in ("d", "f") and len(v) == 16:
        # FBX arrays are row-major lists in file; matrix layout in FBX Transform is column-major order? 
        # Blender io_scene_fbx reads np.array(...).reshape(4,4).T
        return np.array(v, float).reshape(4, 4).T
    return None

def main():
    report = {}
    for tag, path in FILES.items():
        data = path.read_bytes()
        root = parse(data)
        # roundtrip sanity: compare semantic structure after reparse
        blob = serialize(root, data)
        try:
            root2 = parse(blob)
            rt_ok = len(root2.children) == len(root.children)
        except Exception as e:
            rt_ok = f"parse_fail:{e!r}"
        gs = global_settings(root)
        objects = root.find("Objects")
        connections = root.find("Connections")
        conn_by_child = {}
        conn_by_parent = {}
        for c in connections.children:
            if c.name != "C":
                continue
            kind = c.p(0); child = c.p(1); parent = c.p(2)
            if kind == "OO":
                conn_by_child[child] = parent
                conn_by_parent.setdefault(parent, []).append(child)
        models = {}
        poses = {}
        geometry = []
        deformers = {}
        for o in objects.children:
            oid = o.p(0); name = nm(o.p(1)); typ = nm(o.p(2)) if len(o.props) > 2 else None
            if o.name == "Model":
                ntyp = nm(o.p(2))
                models[oid] = {"id": oid, "name": name, "type": ntyp, "parent": conn_by_child.get(oid)}
            elif o.name == "Pose":
                poses[oid] = {"id": oid, "name": name, "type": nm(o.p(2)), "node": o}
            elif o.name == "Geometry":
                geometry.append({"id": oid, "name": name, "node": o})
            elif o.name == "Deformer":
                deformers[oid] = {"id": oid, "name": name, "type": nm(o.p(2)), "node": o}
        # hierarchy names for models
        for mid, m in models.items():
            par = m["parent"]
            if par in models:
                m["parent_name"] = models[par]["name"]
                m["parent_type"] = models[par]["type"]
            else:
                m["parent_name"] = None
        # Pose (BindPose) matrices
        pose_info = []
        for pid, p in poses.items():
            node = p["node"]
            npose = node.p(3) if len(node.props) > 3 else None
            entries = []
            for pn in node.find_all("PoseNode"):
                nn = pn.find("Node")
                mat = pn.find("Matrix")
                nid = nn.p(0) if nn and nn.props else None
                vals = mat.props[0][1] if mat and mat.props else None
                entries.append({"node_id": nid, "node_name": models.get(nid, {}).get("name"), "matrix_col": np.array(vals, float).reshape(4, 4).T if vals is not None and len(vals) == 16 else None})
            pose_info.append({"id": pid, "name": p["name"], "type": p["type"], "nb": npose, "entries": entries})
        # Clusters
        clusters = []
        skins = []
        for did, d in deformers.items():
            node = d["node"]
            if d["type"] == "Skin":
                skins.append({"id": did, "name": d["name"], "parent": conn_by_child.get(did), "left": [nm(models[x]["name"]) if x in models else x for x in conn_by_parent.get(did, [])][:8]})
            elif d["type"] == "Cluster":
                tn = node.find("Transform"); tln = node.find("TransformLink")
                tr = parse_matrix_colmajor(tn.props if tn else None)
                tl = parse_matrix_colmajor(tln.props if tln else None)
                # source bone: Connections C "OO", bone_id, cluster_id
                bone_id = None
                for c in connections.children:
                    if c.name == "C" and c.p(0) == "OO" and c.p(2) == did and (c.p(1) in models):
                        # could be bone -> cluster OR skin -> cluster; choose models
                        if models[c.p(1)]["type"] == "LimbNode":
                            bone_id = c.p(1)
                clusters.append({"id": did, "name": d["name"], "bone_id": bone_id, "bone": models.get(bone_id, {}).get("name") if bone_id else None,
                                 "transform": tr, "transform_link": tl, "node": node})
        # Build bind pose lookup by node id/name
        pose_by_id = {}
        for pi in pose_info:
            for e in pi["entries"]:
                pose_by_id[e["node_id"]] = e
        # Compare cluster.TransformLink vs BindPose Matrix
        cmps = []
        worst = {"max_abs": 0.0, "bone": None}
        mism_gt_1e4 = []
        for cl in clusters:
            tl = cl["transform_link"]
            pe = pose_by_id.get(cl["bone_id"])
            pm = pe["matrix_col"] if pe else None
            if tl is not None and pm is not None:
                mx = mdiff(tl, pm)
                cmps.append({"bone": cl["bone"], "max_abs": mx})
                if mx > worst["max_abs"]:
                    worst = {"max_abs": mx, "bone": cl["bone"], "tl": tl.tolist(), "pose": pm.tolist()}
                if mx > 1e-3:
                    mism_gt_1e4.append({"bone": cl["bone"], "max_abs": mx})
        # Compare model counts, types
        model_types = {}
        for m in models.values():
            model_types[m["type"]] = model_types.get(m["type"], 0) + 1
        # Geometry details
        geoms = []
        for g in geometry:
            node = g["node"]
            verts = node.find("Vertices")
            pvi = node.find("PolygonVertexIndex")
            nv = len(verts.props[0][1]) // 3 if verts and verts.props else 0
            npoly = int(np.sum(verts is not None and pvi is not None and (np.asarray(pvi.props[0][1]) < 0) == True)) if pvi and pvi.props else 0
            mats = [nm(c.p(0)) for c in node.find_all("LayerElementMaterial") for c in c.find_all("Materials") if c.props] if node.find("LayerElementMaterial") else []
            geoms.append({"id": g["id"], "name": g["name"], "verts": nv, "polys": npoly, "materials": [m for m in mats]})
        # Model detail for roots & a few key nodes
        def glbv(m):
            # simple T*R*S not computing full; report Lcl props
            node = next(o for o in objects.children if o.name == "Model" and o.p(0) == m["id"])
            out = {}
            pr = node.find("Properties70")
            if pr:
                for p in pr.children:
                    if p.name == "P":
                        k = nm(p.props[0][1])
                        if k in ("Lcl Translation", "Lcl Rotation", "Lcl Scaling", "PreRotation", "PostRotation", "RotationActive", "RotationOrder", "RotationOffset", "RotationPivot", "ScalingOffset", "ScalingPivot", "InheritType"):
                            out[k] = [x[1] for x in p.props[4:]] if len(p.props) > 5 else p.props[4][1]
            return out
        model_roots = [m["name"] for m in models.values() if m["parent_name"] is None]
        model_summary = {"count": len(models), "types": model_types, "roots": model_roots[:10],
                         "samples": {name: {"type": models[id_]["type"], "parent": models[id_]["parent_name"], "props": glbv(models[id_])}
                                     for id_, name in [(m["id"], m["name"]) for m in models.values()][:0]}}
        for want in ("root", "pelvis", "Wenwang_MetaHuman_Rig", "SK_Wenwang_ElderGarments", "SKM_MHC_Wenwang_Candidate_BodyMesh_LOD0"):
            for m in models.values():
                if m["name"] == want:
                    model_summary["samples"][want] = {"type": m["type"], "parent": m["parent_name"], "props": glbv(m)}
        # count bones = LimbNode models
        limbs = [m for m in models.values() if m["type"] == "LimbNode"]
        report[tag] = {
            "path": str(path), "bytes": len(data), "fbx_version": root.version, "roundtrip_parse_ok": rt_ok,
            "global_settings": gs,
            "models": model_summary, "limb_count": len(limbs),
            "pose_count": len(pose_info),
            "poses": [{"name": p["name"], "type": p["type"], "nb": p["nb"], "entries": len(p["entries"]),
                       "entry0": p["entries"][0]["node_name"] if p["entries"] else None,
                       "entry0_is_bone": bool(p["entries"] and p["entries"][0]["node_name"] in [m["name"] for m in limbs])} for p in pose_info],
            "pose_entry_nodes_sample": [e["node_name"] for e in (pose_info[0]["entries"][:6] if pose_info else [])],
            "skins": skins, "cluster_count": len(clusters), "cluster_bones_sample": [c["bone"] for c in clusters[:8]],
            "cluster_vs_pose": {"compared": len(cmps), "mismatch_gt_1e-3": len(mism_gt_1e4), "worst": {"bone": worst.get("bone"), "max_abs": worst.get("max_abs")},
                                "mismatch_sample": sorted(mism_gt_1e4, key=lambda x: -x["max_abs"])[:12]},
            "geometries": geoms,
            "connections_count": len(connections.children),
        }
        print(f"=== {tag}: v{root.version} roundtrip={rt_ok} models={len(models)} types={model_types} limbs={len(limbs)}")
        print("  GS:", {k: gs.get(k) for k in ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis", "CoordAxisSign", "UnitScaleFactor", "OriginalUnitScaleFactor") if k in gs})
        print("  roots:", model_roots[:6], " poses:", [(p["name"], p["type"], p["nb"]) for p in report[tag]["poses"]])
        print("  pose entry0:", report[tag]["pose_entry_nodes_sample"], " entry0_is_bone:", report[tag]["poses"][0]["entry0_is_bone"] if report[tag]["poses"] else None)
        print("  skins:", [(s["name"], s["parent"], s["left"][:4]) for s in skins])
        print("  clusters:", len(clusters), "compared:", len(cmps), "mismatch>1e-3:", len(mism_gt_1e4), "worst:", worst.get("bone"), worst.get("max_abs"))
        print("  mismatches:", [(x["bone"], round(x["max_abs"], 4)) for x in sorted(mism_gt_1e4, key=lambda x: -x["max_abs"])[:8]])
        print("  geometries:", geoms)
        for k, v in model_summary["samples"].items():
            print("  model", k, v["type"], "parent=", v["parent"], {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v["props"].items() if kk in ("Lcl Translation", "Lcl Rotation", "Lcl Scaling", "PreRotation", "RotationActive", "RotationOrder")})
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("WROTE", OUT)

if __name__ == "__main__":
    main()
