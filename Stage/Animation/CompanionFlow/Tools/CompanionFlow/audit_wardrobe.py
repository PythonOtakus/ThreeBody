#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline audit of Bo wardrobe runtime data + candidate wardrobe patch (read-only)."""
from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import json
import math
import pathlib
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root not found")


ROOT = find_project_root(HERE)


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_wardrobe_data(path: pathlib.Path):
    txt = path.read_text(encoding="utf-8", errors="replace")

    def get_int(name, default=None):
        m = re.search(name + r"\s*=\s*(\d+)", txt)
        return int(m.group(1)) if m else default

    def find_b64(name):
        i = txt.find(name)
        if i < 0:
            return ""
        j = txt.find(";", i)
        seg = txt[i:j]
        return "".join(re.findall(r'"([^"]*)"', seg))

    def get_joints():
        m = re.search(r"JointNames\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}", txt, re.S)
        return re.findall(r'"([^"]+)"', m.group(1)) if m else []

    n = get_int("NumVerts")
    nt = get_int("NumTris")
    nslots = get_int("NumJointSlots")
    stride = get_int("VertexStride")
    vb = base64.b64decode(find_b64("VertexDataB64"))
    ib = base64.b64decode(find_b64("IndexDataB64"))
    joints = get_joints()
    if len(vb) != n * stride or len(ib) != nt * 6 or nslots != len(joints):
        raise RuntimeError(f"decoded size mismatch verts={len(vb)} tris={len(ib)} slots={len(joints)}")
    verts = []
    for i in range(n):
        o = i * stride
        x, y, z = struct.unpack_from(">hhh", vb, o)
        nx, ny, nz = struct.unpack_from(">bbb", vb, o + 6)
        u, v = struct.unpack_from(">HH", vb, o + 10)
        r, g, b, a = vb[o + 14:o + 18]
        js = list(vb[o + 18:o + 22])
        ws = list(vb[o + 22:o + 26])
        verts.append({
            "pos": (x / 100.0, y / 100.0, z / 100.0),
            "normal": (nx / 127.0, ny / 127.0, nz / 127.0),
            "uv": (u / 65535.0, v / 65535.0),
            "js": js, "ws": ws,
        })
    # validate index & weight sums
    weight_bad = 0
    slot_oob = 0
    for vt in verts:
        if sum(vt["ws"]) != 255:
            weight_bad += 1
        for j in vt["js"]:
            if j >= nslots:
                slot_oob += 1
    idx_oob = 0
    for k in range(nt * 3):
        idx = struct.unpack_from(">H", ib, k * 2)[0]
        if idx >= n:
            idx_oob += 1
    return {"n": n, "nt": nt, "nslots": nslots, "joints": joints, "verts": verts,
            "weight_sum_bad": weight_bad, "slot_oob": slot_oob, "idx_oob": idx_oob}


def tile_of(vt):
    u, v = vt["uv"]
    tc = max(0, min(3, int(math.floor(u * 4.0))))
    tr = max(0, min(1, int(math.floor(v * 2.0))))
    return tr * 4 + tc


TILE_NAMES = {0: "Robe", 1: "Cloak", 2: "Hide", 3: "Leather", 4: "Wrap", 5: "Sash", 6: "Bronze", 7: "Dark"}


def analyze(data):
    joints, verts = data["joints"], data["verts"]
    tiles = collections.defaultdict(list)
    for i, vt in enumerate(verts):
        tiles[tile_of(vt)].append(i)
    leg_keys = ("thigh", "calf", "foot", "leg", "toe", "ankle", "ball")
    leg_bones = {j for j in joints if any(k in j for k in leg_keys)}

    def tile_stats(tile):
        idxs = tiles[tile]
        xs = [verts[i]["pos"][0] for i in idxs]
        ys = [verts[i]["pos"][1] for i in idxs]
        zs = [verts[i]["pos"][2] for i in idxs]
        c = collections.Counter()
        for i in idxs:
            for j, w in zip(verts[i]["js"], verts[i]["ws"]):
                if w:
                    c[joints[j]] += w
        tot = sum(c.values()) or 1
        return {"tile": tile, "name": TILE_NAMES[tile], "verts": len(idxs),
                "bbox_cm": {"x": [min(xs), max(xs)], "y": [min(ys), max(ys)], "z": [min(zs), max(zs)]},
                "top_weights_pct": [[k, round(v / tot * 100.0, 2)] for k, v in c.most_common(10)]}

    def leg_weight(vt):
        return sum(w for j, w in zip(vt["js"], vt["ws"]) if joints[j] in leg_bones) / 255.0

    robe = tiles[0]
    robe_slices = {}
    for zt in (100, 80, 60, 40, 30, 20):
        sel = [i for i in robe if verts[i]["pos"][2] < zt]
        if not sel:
            continue
        lw = [leg_weight(verts[i]) for i in sel]
        # weighted thigh vs pelvis share
        c = collections.Counter()
        for i in sel:
            for j, w in zip(verts[i]["js"], verts[i]["ws"]):
                if w:
                    c[joints[j]] += w
        tot = sum(c.values()) or 1
        robe_slices[f"z_lt_{zt}cm"] = {
            "verts": len(sel),
            "mean_leg_weight": round(sum(lw) / len(lw), 4),
            "max_leg_weight": round(max(lw), 4),
            "verts_with_leg_weight": sum(1 for x in lw if x > 0.01),
            "pelvis_pct": round(c.get("pelvis", 0) / tot * 100.0, 2),
            "thigh_l_pct": round(c.get("thigh_l", 0) / tot * 100.0, 2),
            "thigh_r_pct": round(c.get("thigh_r", 0) / tot * 100.0, 2),
            "calf_foot_pct": round((c.get("calf_l", 0) + c.get("calf_r", 0) + c.get("foot_l", 0) + c.get("foot_r", 0)) / tot * 100.0, 3),
        }
    # Side/centre dependency: how much each robe hem vertex blends opposite thighs + pelvis
    dom = collections.Counter()
    for i in [i for i in robe if verts[i]["pos"][2] < 60]:
        vt = verts[i]
        best = max(range(4), key=lambda k: vt["ws"][k])
        dom[joints[vt["js"][best]]] += 1
    return {
        "tile_stats": [tile_stats(t) for t in sorted(tiles)],
        "robe_hem_weights": robe_slices,
        "robe_below_60_dominant_joint": dict(dom),
        "notes": "LBS uses up to 4 influences per vertex on 77 official skeleton joint slots; no cloth/Chaos simulation and no per-frame collision; secondary 'sway' is absolute-time sinusoid in UpdateCloth.",
    }


def audit_patch(candidate_path: pathlib.Path):
    base = STAGE / "Baseline/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    a = base.read_text(encoding="utf-8").splitlines()
    b = candidate_path.read_text(encoding="utf-8").splitlines()
    import difflib
    diff = list(difflib.unified_diff(a, b, n=0, lineterm=""))
    added = [l for l in diff if l.startswith("+") and not l.startswith("+++")]
    removed = [l for l in diff if l.startswith("-") and not l.startswith("---")]
    txt = candidate_path.read_text(encoding="utf-8")
    return {
        "candidate_sha256": sha256_file(candidate_path),
        "candidate_bytes": candidate_path.stat().st_size,
        "diff_added_lines": len(added),
        "diff_removed_lines": len(removed),
        "keeps_bo_fit_matrix_order": bool(re.search(r"SkinM\[S\] = InvRefM\[B\] \* Pose\[B\]\.ToMatrixWithScale\(\);", txt)),
        "registers_bone_finalized_delegate": "RegisterOnBoneTransformsFinalizedDelegate" in txt,
        "unregisters_delegate": "UnregisterOnBoneTransformsFinalizedDelegate" in txt,
        "delegate_refreshes_cloth": bool(re.search(r"OnBoneTransformsFinalized\(\).*?UpdateCloth\(AnimTime\);", txt, re.S)),
        "ticker_skips_when_delegate_active": bool(re.search(r"if \(BoneFinalizedHandle\.IsValid\(\)\)\s*\{[^}]*return true;", txt, re.S)),
        "no_geometry_or_weight_edits": ("VertexDataB64" not in "\n".join(added)) and ("JointNames" not in "\n".join(added)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    data_path = ROOT / "Source/ThreeBody/ThreeBodyBoWardrobeData.inl"
    data = parse_wardrobe_data(data_path)
    analysis = analyze(data)
    cand = STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    report = {
        "tool": "CompanionFlow/audit_wardrobe.py",
        "dataFile": {"path": str(data_path), "sha256": sha256_file(data_path), "bytes": data_path.stat().st_size},
        "counts": {"verts": data["n"], "tris": data["nt"], "jointSlots": data["nslots"], "weightSumBad": data["weight_sum_bad"],
                   "slotOob": data["slot_oob"], "idxOob": data["idx_oob"]},
        "analysis": analysis,
        "wardrobePatch": audit_patch(cand),
    }
    out = STAGE / "Reports/wardrobe_audit.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.quiet:
        print("data counts:", report["counts"])
        for ts in analysis["tile_stats"]:
            if ts["tile"] in (0, 1, 5):
                print(" tile", ts["tile"], ts["name"], "verts", ts["verts"], "bbox_z", ts["bbox_cm"]["z"], "weights", ts["top_weights_pct"][:6])
        for k, v in analysis["robe_hem_weights"].items():
            print(" ", k, v)
        print("patch:", report["wardrobePatch"])
        print("report:", out)
    ok = (data["weight_sum_bad"] == 0 and data["slot_oob"] == 0 and data["idx_oob"] == 0
          and report["wardrobePatch"]["keeps_bo_fit_matrix_order"]
          and report["wardrobePatch"]["registers_bone_finalized_delegate"]
          and report["wardrobePatch"]["unregisters_delegate"]
          and report["wardrobePatch"]["no_geometry_or_weight_edits"])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
