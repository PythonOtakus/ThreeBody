#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline extraction of original scan StaticMesh geometry as intermediate GLB.

Reads the original Megascans uasset mesh descriptions (read-only), extracts the
chosen original LOD (LOD0 for crate/branches/trees, original LOD1 for grass),
and writes an intermediate binary glTF (metres, Y-up, standard glTF axis) into
Stage/World/OpeningArt/.work/intermediate_glb. Blender headless then optionally welds
vertices, applies a quadric decimation LOD to the dense 1M-tri scans, and
exports the final source GLB to SourceAssets/Meshes.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import struct
import sys
import time
import zlib
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import uasset_lite as ul
import uasset_payload as up
import mesh_description as md

ROOT = HERE.parents[3]
MS3D = ROOT / "Stage" / "Fab" / "DarkRuinsSample" / "Content" / "MS" / "3D"
WORK_DIR = HERE.parent / ".work"
INTER_DIR = WORK_DIR / "intermediate_glb"
REPORT_PATH = HERE.parent / "Evidence" / "mesh_source_report.json"

# kind: crate / branch / tree / grass
ITEMS: List[Dict[str, Any]] = [
    {"id": "Crate", "kind": "crate", "dir": "Old_Wooden_Crate_vkgrchzga", "file": "SM_Old_Wooden_Crate_vkgrchzga_01_N1.uasset", "payload": 0},
    {"id": "CrateLid", "kind": "crate", "dir": "Old_Wooden_Crate_vkgrchzga", "file": "SM_Old_Wooden_Crate_vkgrchzga_02_N1.uasset", "payload": 0},
    {"id": "BranchA", "kind": "branch", "dir": "Tree_Branch_pcsvQ", "file": "SM_Tree_Branch_pcsvQ_00_N1.uasset", "payload": 0},
    {"id": "BranchB", "kind": "branch", "dir": "Tree_Branch_pbbau", "file": "SM_Tree_Branch_pbbau_00_N1.uasset", "payload": 0},
    {"id": "DeadTreeA", "kind": "tree", "dir": "Dead_Tree_qlEtl", "file": "SM_Dead_Tree_qlEtl_01_N1.uasset", "payload": 0},
    {"id": "DeadTreeB", "kind": "tree", "dir": "Dead_Tree_rlthg", "file": "SM_Dead_Tree_rlthg_01_N1.uasset", "payload": 0},
    {"id": "GrassA", "kind": "grass", "dir": "Dry_Grass_tbbqejqr", "file": "SM_Dry_Grass_tbbqejqr_01_N1.uasset", "payload": 1},
    {"id": "GrassB", "kind": "grass", "dir": "Dry_Grass_tbbqejqr", "file": "SM_Dry_Grass_tbbqejqr_02_N1.uasset", "payload": 1},
    {"id": "GrassC", "kind": "grass", "dir": "Dry_Grass_tbbqejqr", "file": "SM_Dry_Grass_tbbqejqr_03_N1.uasset", "payload": 1},
    {"id": "GrassD", "kind": "grass", "dir": "Dry_Grass_tbbqejqr", "file": "SM_Dry_Grass_tbbqejqr_04_N1.uasset", "payload": 1},
]


def _channel_attr(mesh, container, attr):
    c = mesh["containers"].get(container)
    if not c or not c["channels"]:
        return None
    return c["channels"][0]["attrs"].get(attr)


def extract_arrays(mesh: Dict[str, Any]) -> Dict[str, Any]:
    # Positions (vertices)
    v_pos_attr = _channel_attr(mesh, "Vertices", "Position ") or _channel_attr(mesh, "Vertices", "Position")
    if v_pos_attr is None:
        raise RuntimeError("Position attribute missing")
    pos_list = v_pos_attr["channels"][0]["values"]
    positions = np.asarray(pos_list, dtype=np.float32)  # (num_vertices, 3) in UE cm

    # Vertex instances
    vi_vertex_idx = _channel_attr(mesh, "VertexInstances", "VertexIndex")
    if vi_vertex_idx is None:
        raise RuntimeError("VertexInstances.VertexIndex missing")
    vi_to_vertex = np.asarray(vi_vertex_idx["channels"][0]["values"], dtype=np.int32)
    uv_attr = _channel_attr(mesh, "VertexInstances", "TextureCoordinate")
    if uv_attr is None:
        uv_attr = _channel_attr(mesh, "VertexInstances", "UVCoordinate")
    if uv_attr is None:
        # fall back to UV container + optional per-vertex-instance UVIndex
        uv_container = _channel_attr(mesh, "UVs", "UVCoordinate")
        vi_uv_idx = _channel_attr(mesh, "VertexInstances", "UVIndex") or _channel_attr(mesh, "VertexInstances", "UVs")
        if uv_container is None:
            uv = np.zeros((len(vi_to_vertex), 2), dtype=np.float32)
        elif vi_uv_idx is not None:
            idx = np.asarray(vi_uv_idx["channels"][0]["values"], dtype=np.int32)
            uvs = np.asarray(uv_container["channels"][0]["values"], dtype=np.float32)
            uv = uvs[np.clip(idx, 0, len(uvs) - 1)]
        else:
            uv = np.zeros((len(vi_to_vertex), 2), dtype=np.float32)
    else:
        uv = np.asarray(uv_attr["channels"][0]["values"], dtype=np.float32)
        if len(uv) != len(vi_to_vertex):
            raise RuntimeError("UV count %d != vertex instance count %d" % (len(uv), len(vi_to_vertex)))
    norm_attr = _channel_attr(mesh, "VertexInstances", "Normal")
    if norm_attr is not None:
        normals = np.asarray(norm_attr["channels"][0]["values"], dtype=np.float32)
    else:
        normals = np.zeros((len(vi_to_vertex), 3), dtype=np.float32)

    # Triangles
    tri_attr = _channel_attr(mesh, "Triangles", "VertexInstanceIndex")
    if tri_attr is None:
        raise RuntimeError("Triangles.VertexInstanceIndex missing")
    tri_flat = np.asarray(tri_attr["channels"][0]["values"], dtype=np.int32)
    if tri_flat.size % 3 != 0:
        raise RuntimeError("triangle index array not divisible by 3")
    tris = tri_flat.reshape(-1, 3)
    pg_attr = _channel_attr(mesh, "Triangles", "PolygonGroupIndex")
    if pg_attr is not None:
        tri_groups = np.asarray(pg_attr["channels"][0]["values"], dtype=np.int32).reshape(-1)
    else:
        tri_groups = np.zeros((len(tris),), dtype=np.int32)

    # Render vertices: one per vertex instance referenced by triangles. Since all
    # VIs in these scans are densely allocated and referenced, use VI ids directly.
    used = np.unique(tris.reshape(-1))
    vi_remap = np.full((len(vi_to_vertex),), -1, dtype=np.int32)
    vi_remap[used] = np.arange(len(used), dtype=np.int32)
    r_pos = positions[vi_to_vertex[used]]
    r_uv = uv[used]
    r_normal = normals[used]
    r_tris = vi_remap[tris]
    return {
        "positions": r_pos,  # UE cm
        "uvs": r_uv,
        "normals": r_normal,
        "triangles": r_tris,
        "groups": tri_groups,
        "raw_vertex_count": int(len(positions)),
        "raw_vertex_instance_count": int(len(vi_to_vertex)),
        "render_vertex_count": int(len(used)),
        "triangle_count": int(len(r_tris)),
    }


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1.0e-12)


def compute_pivot_and_transform(arr: Dict[str, Any], kind: str) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Return (shift_cm_xyz, scale_xyz, meta). Local transform: p' = (p - shift) * scale."""
    pos = arr["positions"]
    mn = pos.min(axis=0)
    mx = pos.max(axis=0)
    meta: Dict[str, Any] = {"raw_min": [round(float(v), 4) for v in mn], "raw_max": [round(float(v), 4) for v in mx],
                            "raw_size": [round(float(v), 4) for v in (mx - mn)]}
    if kind == "tree":
        height = float(mx[2] - mn[2])
        slice_h = max(8.0, min(28.0, height * 0.025))
        sel = pos[pos[:, 2] <= mn[2] + slice_h]
        base_xy = sel[:, :2].mean(axis=0)
        meta["base_slice_height_cm"] = slice_h
        meta["base_slice_vertices"] = int(len(sel))
        meta["base_xy_raw"] = [round(float(base_xy[0]), 4), round(float(base_xy[1]), 4)]
        shift = np.array([base_xy[0], base_xy[1], mn[2]], dtype=np.float32)
        meta["base_height_cm"] = round(height, 4)
    else:
        # center on bounding box XY, base at min Z
        cx = (mn[0] + mx[0]) * 0.5
        cy = (mn[1] + mx[1]) * 0.5
        shift = np.array([cx, cy, mn[2]], dtype=np.float32)
        meta["base_height_cm"] = round(float(mx[2] - mn[2]), 4)
    scale = np.array([1.0, 1.0, 1.0], dtype=np.float32)
    return shift, scale, meta


def write_glb(out_path: pathlib.Path, name: str, positions_gltf: np.ndarray, normals_gltf: np.ndarray,
              uvs: np.ndarray, triangles: np.ndarray, material_name: str = "OpeningArt_Source") -> Dict[str, Any]:
    """Write minimal binary glTF 2.0 with POSITION/NORMAL/TEXCOORD_0/indices."""
    positions = np.ascontiguousarray(positions_gltf, dtype="<f4")
    normals = np.ascontiguousarray(normals_gltf, dtype="<f4")
    uvs = np.ascontiguousarray(uvs, dtype="<f4")
    # glTF indices uint32 (safe for any vertex count)
    idx = np.ascontiguousarray(triangles.reshape(-1), dtype="<u4")
    buffers = []
    views = []
    accessors = []
    offset = 0

    def add_view(data: bytes, target: int, stride: Optional[int] = None):
        nonlocal offset
        pad = (-offset) % 4
        if pad:
            buffers.append(b"\x00" * pad)
            offset += pad
        start = offset
        buffers.append(data)
        offset += len(data)
        v = {"buffer": 0, "byteOffset": start, "byteLength": len(data)}
        if target:
            v["target"] = target
        if stride:
            v["byteStride"] = stride
        views.append(v)
        return len(views) - 1

    pos_view = add_view(positions.tobytes(), 34962)
    nrm_view = add_view(normals.tobytes(), 34962)
    uv_view = add_view(uvs.tobytes(), 34962)
    idx_view = add_view(idx.tobytes(), 34963)

    accessors.append({
        "bufferView": pos_view, "componentType": 5126, "count": int(len(positions)), "type": "VEC3",
        "min": [float(v) for v in positions.min(axis=0)], "max": [float(v) for v in positions.max(axis=0)],
    })
    accessors.append({"bufferView": nrm_view, "componentType": 5126, "count": int(len(normals)), "type": "VEC3"})
    accessors.append({"bufferView": uv_view, "componentType": 5126, "count": int(len(uvs)), "type": "VEC2"})
    accessors.append({"bufferView": idx_view, "componentType": 5125, "count": int(len(idx)), "type": "SCALAR"})

    gltf = {
        "asset": {"version": "2.0", "generator": "OpeningArt offline extractor (UE5.9 FMeshDescription -> glTF)"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": name}],
        "meshes": [{"name": name, "primitives": [{
            "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
            "indices": 3,
            "material": 0,
            "mode": 4,
        }]}],
        "materials": [{"name": material_name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.9}}],
        "buffers": [{"byteLength": 0}],
        "bufferViews": views,
        "accessors": accessors,
    }
    bin_blob = b"".join(buffers)
    pad = (-len(bin_blob)) % 4
    if pad:
        bin_blob += b"\x00" * pad
    gltf["buffers"][0]["byteLength"] = len(bin_blob)
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    pad_j = (-len(json_bytes)) % 4
    if pad_j:
        json_bytes += b" " * pad_j
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_blob)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        fh.write(json_bytes)
        fh.write(struct.pack("<II", len(bin_blob), 0x004E4942))
        fh.write(bin_blob)
    return {"bytes": total, "vertices": int(len(positions)), "indices": int(len(idx)), "triangles": int(len(idx) // 3)}


def process_item(item: Dict[str, Any], out_dir: pathlib.Path, only_payload: bool = True) -> Dict[str, Any]:
    t0 = time.time()
    src_path = MS3D / item["dir"] / item["file"]
    data = src_path.read_bytes()
    trailer = up.parse_package_trailer(data)
    if item["payload"] >= len(trailer["entries"]):
        raise RuntimeError("payload index %d out of range for %s" % (item["payload"], src_path))
    t1 = time.time()
    raw, binfo = up.decompress_buffer(data, trailer["entries"][item["payload"]]["data_offset"])
    t2 = time.time()
    mesh = md.parse_mesh_description(raw, False)
    t3 = time.time()
    arr = extract_arrays(mesh)
    t4 = time.time()
    shift, scale, meta = compute_pivot_and_transform(arr, item["kind"])

    # UE cm Z-up -> glTF metres Y-up: (X/100, Z/100, Y/100) (standard glTF axes).
    pos_ue = (arr["positions"] - shift) * scale
    # Winding/orientation validation in glTF space: derive geometric normal for
    # CCW triangles and compare with mapped vertex normals.
    nrm_gltf_raw = arr["normals"][:, [0, 2, 1]]
    pos_g = (pos_ue * 0.01).astype(np.float32)
    pos_g[:, :] = pos_g[:, [0, 2, 1]]
    nrm_g = _unit(nrm_gltf_raw.astype(np.float32))
    p0 = pos_g[arr["triangles"][:, 0]]
    p1 = pos_g[arr["triangles"][:, 1]]
    p2 = pos_g[arr["triangles"][:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    fn_len = np.linalg.norm(fn, axis=1, keepdims=True)
    fn = fn / np.maximum(fn_len, 1.0e-12)
    avg_vn = _unit(nrm_g[arr["triangles"][:, 0]] + nrm_g[arr["triangles"][:, 1]] + nrm_g[arr["triangles"][:, 2]])
    dot = (fn * avg_vn).sum(axis=1)
    positive = int((dot > 0).sum())
    negative = int((dot < 0).sum())
    if negative > positive:
        # flip faces so CCW front faces agree with original scan normals
        arr["triangles"] = arr["triangles"][:, [0, 2, 1]].copy()
        meta["winding_flipped"] = True
        positive, negative = negative, positive
    else:
        meta["winding_flipped"] = False
    meta["normal_agreement"] = {"positive": positive, "negative": negative,
                                "ratio": round(positive / max(1, positive + negative), 4)}

    out_path = out_dir / ("SM_OpeningArt_%s.raw.glb" % item["id"])
    glb_info = write_glb(out_path, "SM_OpeningArt_%s" % item["id"], pos_g, nrm_g, arr["uvs"], arr["triangles"],
                         "OpeningArt_%s_Source" % item["id"])
    data_out = out_path.read_bytes()
    meta.update({
        "pivot_shift_cm": [round(float(v), 4) for v in shift],
        "normalized_bounds_m": {
            "min": [round(float(v), 5) for v in pos_g.min(axis=0)],
            "max": [round(float(v), 5) for v in pos_g.max(axis=0)],
            "size": [round(float(v), 5) for v in (pos_g.max(axis=0) - pos_g.min(axis=0))],
        },
        "normalized_height_cm": round(float((pos_ue[:, 2].max() - pos_ue[:, 2].min())), 4),
    })
    return {
        "id": item["id"],
        "kind": item["kind"],
        "source_asset": "Stage/Fab/DarkRuinsSample/Content/MS/3D/%s/%s" % (item["dir"], item["file"]),
        "payload_index": item["payload"],
        "payload_method": binfo["method"],
        "payload_raw_bytes": len(raw),
        "intermediate": str(out_path.relative_to(HERE.parent)).replace("\\", "/"),
        "intermediate_bytes": len(data_out),
        "intermediate_sha256": hashlib.sha256(data_out).hexdigest(),
        "raw_triangles": arr["triangle_count"],
        "raw_vertices": arr["raw_vertex_count"],
        "raw_vertex_instances": arr["raw_vertex_instance_count"],
        "render_vertices": arr["render_vertex_count"],
        "glb": glb_info,
        "transform": meta,
        "timings": {"load": round(t0 - t0, 2), "decompress": round(t2 - t1, 2), "parse": round(t3 - t2, 2),
                    "arrays": round(t4 - t3, 2), "total": round(time.time() - t0, 2)},
    }


def main() -> int:
    INTER_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    prev = {}
    if REPORT_PATH.is_file():
        try:
            old = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
            for it in old.get("meshes", []):
                prev[it["id"]] = it
        except Exception:
            prev = {}
    for item in ITEMS:
        if only and item["id"] not in only:
            continue
        print("[mesh]", item["id"], item["file"], "payload", item["payload"], "...", flush=True)
        r = process_item(item, INTER_DIR)
        prev[item["id"]] = r
        t = r["transform"]
        print("   raw tris=%d -> render verts=%d tris=%d, bounds_m=%s, agreement=%s, %.1fs" % (
            r["raw_triangles"], r["render_vertices"], r["glb"]["triangles"], t["normalized_bounds_m"],
            t["normal_agreement"], r["timings"]["total"]), flush=True)
    order = [i["id"] for i in ITEMS]
    merged = [prev[k] for k in order if k in prev]
    payload = {"schema": 1, "stage": "OpeningArt", "generator": "Scripts/extract_meshes.py",
               "note": "Extracted from original scan FMeshDescription payloads; no geometry generated.",
               "meshes": merged}
    REPORT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
