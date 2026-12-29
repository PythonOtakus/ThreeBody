"""Finalize, validate and export Bo wardrobe geometry (pure Python + numpy)."""
from __future__ import annotations

import base64
import hashlib
import json
import math
import struct
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TILE_COLS, TILE_ROWS = 4, 2


def final_uv(p) -> np.ndarray:
    """Return final 0..1 atlas UV in UE convention (v=0 at top)."""
    col, row = p.tile % TILE_COLS, p.tile // TILE_COLS
    x0, y0, w, h = p.uv_rect
    u = p.uv_local[:, 0].copy()
    v = p.uv_local[:, 1].copy()
    if p.uv_flip_v:
        v = 1.0 - v
    ut = np.clip(x0 + u * w, 0.002, 0.998)
    vt = np.clip(y0 + v * h, 0.002, 0.998)
    U = np.clip((col + ut) / TILE_COLS, 0.0, 1.0)
    V = np.clip((row + vt) / TILE_ROWS, 0.0, 1.0)
    return np.stack([U, V], axis=1)


def final_colors(B, p) -> np.ndarray:
    """Return linear RGBA multipliers in [0,1]."""
    if p.colors is not None:
        col = np.asarray(p.colors, float).copy()
        if col.shape[1] == 3:
            col = np.hstack([col, np.ones((len(col), 1))])
        # subtle breakup, keep explicit tint
        n = B.default_colors(type("P", (), {"verts": p.verts, "colors": None, "grime": 0.25, "hem_dirt": p.hem_dirt,
                                             "noise_seed": p.noise_seed})())[:, :3]
        return np.clip(np.hstack([col[:, :3] * (0.86 + 0.14 * n), col[:, 3:4]]), 0, 1)
    col = B.default_colors(p)
    return np.clip(col, 0.0, 1.0)


def combine_pieces(B, pieces=None):
    """Combine pieces into final arrays in UE bind space (centimetres)."""
    pieces = list(B.pieces if pieces is None else pieces)
    all_v, all_n, all_t, all_uv, all_c = [], [], [], [], []
    piece_ranges = []
    voff = 0
    for p in pieces:
        if p.normals is None:
            p.compute_normals()
        V_ue = np.stack([-p.verts[:, 0] * 100.0, p.verts[:, 1] * 100.0, p.verts[:, 2] * 100.0], axis=1)
        N_ue = np.stack([-p.normals[:, 0], p.normals[:, 1], p.normals[:, 2]], axis=1)
        N_ue /= np.maximum(1e-9, np.linalg.norm(N_ue, axis=1, keepdims=True))
        tris = np.asarray(p.tris, dtype=np.int32).copy()
        if len(tris):
            # Drop zero-area / repeated-index triangles and make every face agree
            # with its smooth vertex normals for ProceduralMesh winding
            # (Cross(C-A, B-A) is the engine's front-face convention).
            a, b, c = V_ue[tris[:, 0]], V_ue[tris[:, 1]], V_ue[tris[:, 2]]
            area2 = np.linalg.norm(np.cross(b - a, c - a), axis=1)
            distinct = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
            keep = (area2 > 2.0e-3) & distinct
            tris = tris[keep]
            if len(tris):
                a, b, c = V_ue[tris[:, 0]], V_ue[tris[:, 1]], V_ue[tris[:, 2]]
                fn = np.cross(c - a, b - a)
                avg = N_ue[tris[:, 0]] + N_ue[tris[:, 1]] + N_ue[tris[:, 2]]
                flip = np.sum(fn * avg, axis=1) < 0.0
                tris[flip] = tris[flip][:, [0, 2, 1]]
        if len(tris):
            a, b, c = V_ue[tris[:, 0]], V_ue[tris[:, 1]], V_ue[tris[:, 2]]
            fn = np.cross(c - a, b - a)
            avg = N_ue[tris[:, 0]] + N_ue[tris[:, 1]] + N_ue[tris[:, 2]]
            agree = float(np.mean(np.sum(fn * avg, axis=1) > 0))
        else:
            agree = 1.0
        piece_ranges.append({"name": p.name, "tile": p.tile, "v0": voff, "nv": len(p.verts),
                             "t0": len(all_t), "winding_ok": agree})
        all_v.append(V_ue); all_n.append(N_ue); all_t.append(tris + voff)
        all_uv.append(final_uv(p)); all_c.append(final_colors(B, p))
        voff += len(p.verts)
    V = np.vstack(all_v); N = np.vstack(all_n); T = np.vstack(all_t).astype(np.int32)
    UV = np.vstack(all_uv); C = np.vstack(all_c)
    return {"V": V, "N": N, "T": T, "UV": UV, "C": C, "pieces": pieces, "ranges": piece_ranges}


def _encode_weights(B, pieces):
    used = sorted({j for p in pieces for w in _piece_weights(B, p) for j in w.keys()})
    # Guarantee pelvis is present.
    pid = B.name_to_idx["pelvis"]
    if pid not in used:
        used = sorted(used + [pid])
    slot = {j: i for i, j in enumerate(used)}
    if len(used) > 255:
        raise ValueError("too many joints for u8 slots")
    names = [B.body.joint_names[j] for j in used]
    vals = []
    for p in pieces:
        for wd in _piece_weights(B, p):
            items = sorted(((slot[j], float(w)) for j, w in wd.items() if w > 1e-7), key=lambda kv: -kv[1])[:4]
            if not items:
                items = [(slot[pid], 1.0)]
            s = sum(v for _, v in items) or 1.0
            ws = [max(0, min(255, int(round(v / s * 255.0)))) for _, v in items]
            # fix rounding so the weights sum to exactly 255
            diff = 255 - sum(ws)
            if diff != 0:
                k = int(np.argmax(ws)) if diff < 0 else 0
                ws[k] = max(0, min(255, ws[k] + diff))
            js = [j for j, _ in items]
            while len(js) < 4:
                js.append(js[0] if js else slot[pid]); ws.append(0)
            vals.append((js[:4], ws[:4]))
    return used, names, vals


def _piece_weights(B, p):
    if p.weights is not None:
        return p.weights
    # nearest-surface transfer (only if a builder did not supply weights)
    out = []
    for v in p.verts:
        wd = B.w_from_bvh(v)
        s = sum(wd.values()) or 1.0
        out.append({k: w / s for k, w in wd.items()})
    p.weights = out
    return out


def pack_runtime(B) -> Dict[str, object]:
    comb = combine_pieces(B)
    pieces = comb["pieces"]
    V, N, T, UV, C = comb["V"], comb["N"], comb["T"], comb["UV"], comb["C"]
    used, names, wdata = _encode_weights(B, pieces)
    nv = len(V)
    if nv >= 65535:
        raise ValueError(f"vertex count {nv} exceeds u16 index range")
    pos_q = np.round(V * 100.0).astype(np.int64)  # cm * 100 = 0.1 mm
    if np.abs(pos_q).max() > 32767:
        raise ValueError("position exceeds int16 quantisation range")
    pos_i16 = pos_q.astype(">i2")
    n_i8 = np.clip(np.round(N * 127.0), -127, 127).astype(np.int8)
    uv16 = np.clip(np.round(UV * 65535.0), 0, 65535).astype(">u2")
    c8 = np.clip(np.round(C * 255.0), 0, 255).astype(np.uint8)
    j8 = np.array([w[0] for w in wdata], np.uint8)
    w8 = np.array([w[1] for w in wdata], np.uint8)
    # 26-byte records
    buf = bytearray()
    for i in range(nv):
        buf += pos_i16[i].tobytes()
        nx, ny, nz = [max(-127, min(127, int(x))) for x in n_i8[i]]
        buf += bytes((nx & 0xFF, ny & 0xFF, nz & 0xFF, 0))
        buf += uv16[i].tobytes()
        buf += c8[i].tobytes()
        buf += j8[i].tobytes()
        buf += w8[i].tobytes()
    assert len(buf) == nv * 26
    idx = T.astype(">u2").tobytes()
    return {
        "num_verts": nv, "num_tris": len(T), "joint_names": names, "vertex_bytes": bytes(buf),
        "index_bytes": idx, "used_joint_dna_indices": used, "ranges": comb["ranges"],
        "winding_ok_fraction": float(np.mean([r["winding_ok"] for r in comb["ranges"]])),
        "bounds_ue_cm": [V.min(0).tolist(), V.max(0).tolist()],
        "comb": comb,
    }


def _b64_multiline(data: bytes, width: int = 160) -> List[str]:
    s = base64.b64encode(data).decode("ascii")
    return [s[i:i + width] for i in range(0, len(s), width)]


def write_runtime_inl(packed: Dict[str, object], out_path: Path):
    lines = []
    lines.append("// Generated by ChaogeUE5/Stage/Characters/Wardrobe/Scripts/export_bo_runtime.py")
    lines.append("// Private hot-update data for ChaogeBoWardrobe.inl. Do not edit by hand.")
    lines.append("// Vertex record (26 bytes): int16 pos[3] (UE cm*100), int8 normal[3] + pad,")
    lines.append("// uint16 uv[2] (u16 normalized, v=0 top), uint8 rgba[4], uint8 joint[4], uint8 weight[4].")
    lines.append("// Index records: uint16 tri[3], with ProceduralMesh winding Cross(C-A,B-A) facing out.")
    lines.append("namespace ChaogeWardrobeData")
    lines.append("{")
    lines.append(f"\tstatic const int32 NumVerts = {packed['num_verts']};")
    lines.append(f"\tstatic const int32 NumTris = {packed['num_tris']};")
    lines.append(f"\tstatic const int32 NumJointSlots = {len(packed['joint_names'])};")
    lines.append(f"\tstatic const int32 VertexStride = 26;")
    lines.append("\tstatic const TCHAR* const JointNames[] = {")
    lines.append("\t\t" + ", ".join(f'TEXT("{n}")' for n in packed["joint_names"]))
    lines.append("\t};")
    lines.append("\tstatic const char VertexDataB64[] =")
    vlines = _b64_multiline(packed["vertex_bytes"])
    for i, ln in enumerate(vlines):
        lines.append(f'\t\t"{ln}"' + (";" if i == len(vlines) - 1 else ""))
    lines.append("\tstatic const char IndexDataB64[] =")
    ilines = _b64_multiline(packed["index_bytes"])
    for i, ln in enumerate(ilines):
        lines.append(f'\t\t"{ln}"' + (";" if i == len(ilines) - 1 else ""))
    lines.append("}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path.stat().st_size


def decode_vertex_record(buf: bytes, i: int):
    o = i * 26
    x, y, z = struct.unpack_from(">hhh", buf, o)
    nx, ny, nz, pad = struct.unpack_from(">bbbb", buf, o + 6)
    u, v = struct.unpack_from(">HH", buf, o + 10)
    r, g, b, a = buf[o + 14:o + 18]
    j = list(buf[o + 18:o + 22]); w = list(buf[o + 22:o + 26])
    return (x / 100.0, y / 100.0, z / 100.0), (nx / 127.0, ny / 127.0, nz / 127.0), (u / 65535.0, v / 65535.0), (r / 255.0, g / 255.0, b / 255.0, a / 255.0), j, w
