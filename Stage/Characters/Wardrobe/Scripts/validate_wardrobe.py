"""Numeric validation for exported runtime records and fit (run under Blender).

  - decodes Source/ChaogeBoWardrobeData.inl via the same base64 layout as the C++ file
  - reproduces 4-influence LBS: at bind pose -> identity, then synthetic bone rotations
  - approximate signed-distance penetration check of major garments vs the Bo-calibrated
    real MetaHuman body proxy surface (BVH nearest + normal side)
"""
from __future__ import annotations

import base64
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bo_export  # noqa: E402
import build_bo_wardrobe as bw  # noqa: E402


def decode_inl():
    txt = (ROOT / "Source" / "ChaogeBoWardrobeData.inl").read_text(encoding="utf-8")
    def block(name):
        seg = txt.split(name + "[] =", 1)[1].split(";", 1)[0]
        return base64.b64decode("".join(p.split('"')[1] for p in seg.splitlines() if '"' in p))
    return block("VertexDataB64"), block("IndexDataB64"), txt


def quat_rot(axis, deg):
    axis = np.asarray(axis, float); axis /= np.linalg.norm(axis)
    a = math.radians(deg) * 0.5
    s, c = math.sin(a), math.cos(a)
    x, y, z, w = axis[0] * s, axis[1] * s, axis[2] * s, c
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def lbs_eval(pos, nrm, joints, weights, slot_xform):
    out_p = np.zeros_like(pos); out_n = np.zeros_like(nrm)
    w = weights / 255.0
    for k in range(4):
        m = slot_xform[joints[:, k]]  # (N,3,4)
        R = m[:, :3, :3]; t = m[:, :3, 3]
        out_p += w[:, k:k + 1] * (np.einsum("nij,nj->ni", R, pos) + t)
        out_n += w[:, k:k + 1] * np.einsum("nij,nj->ni", R, nrm)
    ln = np.linalg.norm(out_n, axis=1, keepdims=True); ln[ln < 1e-9] = 1
    return out_p, out_n / ln


def main():
    t0 = time.time()
    vb, ib, txt = decode_inl()
    names = re.search(r"JointNames\[\] = \{(.*?)\};", txt, re.S).group(1)
    names = re.findall(r'TEXT\("([^"]+)"\)', names)
    matched = re.search(r"NumVerts = (\d+)", txt); nv = int(matched.group(1))
    matched = re.search(r"NumTris = (\d+)", txt); nt = int(matched.group(1))
    assert len(vb) == nv * 26 and len(ib) == nt * 6
    rec = [bo_export.decode_vertex_record(vb, i) for i in range(nv)]
    pos = np.array([r[0] for r in rec]); nrm = np.array([r[1] for r in rec]); uv = np.array([r[2] for r in rec])
    col = np.array([r[3] for r in rec]); joints = np.array([r[4] for r in rec], np.int32); weights = np.array([r[5] for r in rec], np.float32)
    tris = np.frombuffer(ib, dtype=">u2").reshape(-1, 3).astype(np.int32)
    # ---- LBS bind-pose identity test ----
    nslots = len(names)
    rng = np.random.default_rng(7)
    # synthetic component-space reference transforms
    ref_t = rng.normal(0, 25, (nslots, 3)); ref_R = np.stack([quat_rot(rng.normal(size=3), rng.uniform(-35, 35)) for _ in range(nslots)])
    # Pose = Ref -> skin matrix = identity
    slot_xform_bind = np.zeros((nslots, 3, 4)); slot_xform_bind[:, :3, :3] = np.eye(3); slot_xform_bind[:, :3, 3] = 0
    p_bind, n_bind = lbs_eval(pos, nrm, joints, weights, slot_xform_bind)
    max_pos_err = float(np.abs(p_bind - pos).max()); max_n_err = float(np.abs(n_bind - nrm).max())
    # pose with some bones rotating around their reference origin (component-space delta = R*T * R^-1)
    slot_xform_pose = np.zeros((nslots, 3, 4))
    for s in range(nslots):
        Rdelta = np.eye(3)
        if s in (4, 10, 11, 15, 20, 21, 25, 33):  # spine/clavicle/arms/thigh/calf slots-ish
            Rdelta = quat_rot(rng.normal(size=3), 22.0)
        M = np.eye(4); M[:3, :3] = ref_R[s]; M[:3, 3] = ref_t[s]
        D = np.eye(4); D[:3, :3] = Rdelta
        X = M @ D @ np.linalg.inv(M)
        slot_xform_pose[s, :3, :3] = X[:3, :3]; slot_xform_pose[s, :3, 3] = X[:3, 3]
    p_pose, n_pose = lbs_eval(pos, nrm, joints, weights, slot_xform_pose)
    finite_pose = bool(np.isfinite(p_pose).all() and np.isfinite(n_pose).all())
    moved = float(np.linalg.norm(p_pose - pos, axis=1).mean())
    wsum = weights.sum(1) / 255.0
    # ---- fit / penetration check against Bo-calibrated body ----
    B = bw.Builder()
    bw.build_all(B)
    bvh = B.bvh
    signed_by_piece = {}
    # combine vertices per piece
    voff = 0
    for p in B.pieces:
        mv = np.stack([-p.verts[:, 0] * 100.0, p.verts[:, 1] * 100.0, p.verts[:, 2] * 100.0], 1)  # UE cm
        # body BVH is in MODEL metres; convert back
        mm = p.verts
        ds = []
        for q in mm:
            loc, nn, idx, dist = bvh.find_nearest(Vector(q.tolist()), 0.35)
            if loc is None:
                continue
            # signed distance: positive outside (along body normal), negative inside
            ds.append(float((Vector(q.tolist()) - loc).dot(nn)))
        if ds:
            ds = np.array(ds)
            signed_by_piece[p.name] = {"min_cm": round(float(ds.min() * 100), 2), "p01_cm": round(float(np.percentile(ds, 1) * 100), 2),
                                       "p05_cm": round(float(np.percentile(ds, 5) * 100), 2), "median_cm": round(float(np.median(ds) * 100), 2),
                                       "inside_gt_5mm_pct": round(float(np.mean(ds < -0.005) * 100), 2)}
    major = ["Robe_Body", "Cloak_Body", "Cloak_Cowl", "Hide_Mantle", "Wrap_Forearm_l", "Wrap_Forearm_r",
             "Wrap_Shin_l", "Wrap_Shin_r", "Boot_l", "Boot_r", "Belt_Leather", "Sash_Fold_0", "Sash_Fold_2",
             "Pouch_Body", "Scabbard_Body", "Sword_Guard", "Sword_Grip", "Hide_Strap"]
    report = {
        "num_verts": nv, "num_tris": nt, "joint_slots": nslots,
        "lbs_bind_max_pos_err_cm": max_pos_err, "lbs_bind_max_normal_err": max_n_err,
        "lbs_pose_finite": finite_pose, "lbs_pose_mean_displacement_cm": moved,
        "weights_sum_min": float(wsum.min()), "weights_sum_max": float(wsum.max()),
        "uv_range": [float(uv.min()), float(uv.max())],
        "vertex_color_multiplier_range": [float(col.min()), float(col.max())],
        "fit_signed_distance_cm": {k: signed_by_piece[k] for k in major if k in signed_by_piece},
        "all_fit_worst": sorted([(k, v["inside_gt_5mm_pct"], v["min_cm"]) for k, v in signed_by_piece.items()], key=lambda x: -x[1])[:12],
        "check_seconds": round(time.time() - t0, 2),
    }
    out = ROOT / "Docs" / "validation_metrics.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("VALIDATION", json.dumps({k: report[k] for k in ("num_verts", "num_tris", "joint_slots", "lbs_bind_max_pos_err_cm", "lbs_bind_max_normal_err",
                                                               "lbs_pose_finite", "lbs_pose_mean_displacement_cm", "weights_sum_min", "weights_sum_max")}, ensure_ascii=False))
    print("FIT_MAJOR")
    for k in major:
        if k in signed_by_piece:
            print(" ", k, signed_by_piece[k])
    print("FIT_WORST", report["all_fit_worst"])


if __name__ == "__main__":
    main()

