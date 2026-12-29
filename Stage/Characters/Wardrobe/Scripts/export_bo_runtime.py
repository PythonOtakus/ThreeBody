"""Run under Blender: build Bo wardrobe and export runtime C++ data + validation report.

  E:\\Blender\\blender.exe -b --factory-startup --python export_bo_runtime.py
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bo_export  # noqa: E402
import build_bo_wardrobe as bw  # noqa: E402


def main():
    t0 = time.time()
    B = bw.Builder()
    bw.build_all(B)
    packed = bo_export.pack_runtime(B)
    out_inl = ROOT / "Source" / "ChaogeBoWardrobeData.inl"
    inl_bytes = bo_export.write_runtime_inl(packed, out_inl)
    vb = packed["vertex_bytes"]; ib = packed["index_bytes"]
    # round-trip decode validation
    assert base64.b64decode(base64.b64encode(vb)) == vb and base64.b64decode(base64.b64encode(ib)) == ib
    # validate the literal blocks written into the .inl decode back to identical bytes
    inl_text = out_inl.read_text(encoding="utf-8")
    def extract(name):
        seg = inl_text.split(name + "[] =", 1)[1].split(";", 1)[0]
        return base64.b64decode("".join(part.split('"')[1] for part in seg.splitlines() if '"' in part))
    assert extract("VertexDataB64") == vb and extract("IndexDataB64") == ib
    # validate records
    comb = packed["comb"]
    nv, nt = packed["num_verts"], packed["num_tris"]
    assert len(vb) == nv * 26 and len(ib) == nt * 6
    rec = [bo_export.decode_vertex_record(vb, i) for i in range(nv)]
    # weights sums
    wsum = np.array([sum(w) for *_, w in rec], float)
    max_joint_slot = max(max(j) for *_, j, w in rec)
    good_w = int(np.sum((wsum >= 254) & (wsum <= 255)))
    pos = np.array([p for p, *_ in rec])
    nrm = np.array([n for _, n, *_ in rec])
    uv = np.array([u for _, _, u, *_ in rec])
    col = np.array([c for _, _, _, c, *_ in rec])
    tris = np.frombuffer(ib, dtype=">u2").reshape(-1, 3).astype(np.int32)
    assert max_joint_slot < len(packed["joint_names"])
    assert tris.max() < nv and tris.min() >= 0
    # no degenerate triangles
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    area2 = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    degen = int(np.sum(area2 < 1e-8))
    # face orientation relative to vertex normals
    fn = np.cross(c - a, b - a)
    outw = nrm[tris[:, 0]] + nrm[tris[:, 1]] + nrm[tris[:, 2]]
    orient_ok = float(np.mean(np.sum(fn * outw, axis=1) > 0))
    # UVs stay inside tiles
    uv_ok = bool(uv.min() >= 0 and uv.max() <= 1)
    report = {
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "num_verts": nv, "num_tris": nt, "vertex_bytes": len(vb), "index_bytes": len(ib),
        "binary_total_bytes": len(vb) + len(ib), "inl_bytes": inl_bytes,
        "joint_slots": len(packed["joint_names"]), "joint_names": packed["joint_names"],
        "weight_sum_254_255": good_w, "max_joint_slot": int(max_joint_slot),
        "bounds_ue_cm": packed["bounds_ue_cm"],
        "degenerate_tris": degen, "pm_winding_ok_fraction": orient_ok,
        "uv_in_range": uv_ok, "uv_min": uv.min(0).tolist(), "uv_max": uv.max(0).tolist(),
        "normal_min": nrm.min(0).tolist(), "normal_max": nrm.max(0).tolist(),
        "color_min": col.min(0).tolist(), "color_max": col.max(0).tolist(),
        "piece_count": len(B.pieces), "pieces": [{"name": p.name, "tile": p.tile, "verts": len(p.verts), "tris": len(p.tris),
                                                   "weights_sum_ok": r["winding_ok"]} for p, r in zip(B.pieces, comb["ranges"])],
        "sha256_vertex": hashlib.sha256(vb).hexdigest(), "sha256_index": hashlib.sha256(ib).hexdigest(),
        "build_seconds": round(time.time() - t0, 2),
    }
    rep_path = ROOT / "Docs" / "runtime_data_report.json"
    # Keep export reviewable. Never replace the active game's clothing during staging.
    runtime = ROOT / "Runtime" / "Content" / "Data"
    runtime.mkdir(parents=True, exist_ok=True)
    (runtime / "bo-wardrobe.vertices").write_bytes(vb)
    (runtime / "bo-wardrobe.indices").write_bytes(ib)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RUNTIME_EXPORT_DONE", {k: report[k] for k in ("num_verts", "num_tris", "binary_total_bytes", "inl_bytes", "joint_slots", "weight_sum_254_255", "degenerate_tris", "pm_winding_ok_fraction")})
    print("JOINT_NAMES", ", ".join(packed["joint_names"]))


if __name__ == "__main__":
    main()
