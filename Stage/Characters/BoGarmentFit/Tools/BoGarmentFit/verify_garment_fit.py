#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Stage/Characters/BoGarmentFit.

Runs read-only checks against real project assets, stage artifacts and a stage-local sandbox;
calls only headless Blender (Cycles CPU) for ID-mask metrics / shaded evidence previews.
NEVER launches or operates UE, never writes outside Stage/Characters/BoGarmentFit/Reports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent
sys.path.insert(0, str(HERE))
import bo_asset_reader as R  # noqa: E402
import build_garment_fit as B  # noqa: E402

ROOT = R.find_project_root(HERE)
REPORTS = STAGE / "Reports"
EVIDENCE = REPORTS / "Evidence"
BLENDER_EXE = pathlib.Path(r"E:\Blender\blender.exe")
ENGINE_ROOT = pathlib.Path(r"E:\DevTools\UE_5.9\Engine")

REAL_POSES = ["spawn", "before_talk", "following_run_a", "following_run_b", "after_walk_moving"]
BLEND_DEFS = [("following_run_a", 0.25), ("following_run_a", 0.5), ("following_run_a", 0.75),
              ("following_run_b", 0.25), ("following_run_b", 0.5), ("following_run_b", 0.75)]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


# --------------------------------------------------------------------------- override data validation (mirror of C++ loader)
def parse_and_validate_override(data: bytes, wd: R.WardrobeData, do_apply: bool = True):
    """Validate exactly like TryApplyWeightOverride (C++): header 40B, FNV-1a, strictly increasing
    vertex index, weight sum 255, slot<NumSlots for W>0. Returns (ok, reason, effective_j, effective_w)."""
    H = B.HEADER_BYTES
    if len(data) < H:
        return False, "too_short", None, None
    if data[:8] != B.MAGIC:
        return False, "bad_magic", None, None
    _magic, version, nverts, nslots, nrec, recsize, payload_hash, reserved = struct.unpack_from(B.HEADER_FMT, data, 0)
    if version != B.WEIGHT_OVERRIDE_VERSION:
        return False, f"bad_version:{version}", None, None
    if nverts != wd.n or nslots != len(wd.joint_names) or recsize != B.RECORD_BYTES or nrec > wd.n:
        return False, "header_mismatch", None, None
    if H + nrec * B.RECORD_BYTES != len(data):
        return False, "size_mismatch", None, None
    payload = data[H:]
    if B.fnv1a64(payload) != payload_hash:
        return False, "hash_mismatch", None, None
    prev = -1
    recs = []
    for r in range(nrec):
        o = H + r * B.RECORD_BYTES
        vi = struct.unpack_from("<I", data, o)[0]
        if vi >= wd.n or vi <= prev:
            return False, f"bad_vertex_order:record={r}", None, None
        prev = vi
        js = list(data[o + 4:o + 8])
        ws = list(data[o + 8:o + 12])
        if sum(ws) != 255:
            return False, f"bad_weight_sum:record={r}", None, None
        if any(w > 0 and s >= nslots for s, w in zip(js, ws)):
            return False, f"bad_slot:record={r}", None, None
        recs.append((vi, js, ws))
    if not do_apply:
        return True, "ok", None, None
    nj = wd.joints.copy()
    nw = wd.weights.copy()
    for vi, js, ws in recs:
        nj[vi] = js
        nw[vi] = ws
    return True, "ok", nj, nw


# --------------------------------------------------------------------------- Blender helpers
def run_blender(script_name: str, args: Sequence[str], timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = [str(BLENDER_EXE), "-b", "--factory-startup", "--python", str(HERE / script_name), "--", *[str(a) for a in args]]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"Blender failed rc={proc.returncode} script={script_name}\n{proc.stdout[-1200:]}\n{proc.stderr[-1200:]}")
    return proc


# --------------------------------------------------------------------------- pose helpers
def captured_to_pose(bind: R.RefSkeleton, cap: Dict[str, Any]) -> np.ndarray:
    return R.build_pose_component_matrices(bind, cap)


def blend_captured(cap_a: Dict[str, Any], cap_b: Dict[str, Any], t: float) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for bn in sorted(set(cap_a) & set(cap_b)):
        a = cap_a[bn]; b = cap_b[bn]
        qa = np.array(a["rotXYZW"], float); qb = np.array(b["rotXYZW"], float)
        qa /= np.linalg.norm(qa); qb /= np.linalg.norm(qb)
        d = float(qa @ qb)
        if d < 0:
            qb = -qb; d = -d
        if d > 0.9995:
            q = qa + t * (qb - qa); q /= np.linalg.norm(q)
        else:
            th = math.acos(max(-1.0, min(1.0, d)))
            q = (math.sin((1 - t) * th) * qa + math.sin(t * th) * qb) / math.sin(th)
        la = np.array(a["loc"], float); lb = np.array(b["loc"], float)
        out[bn] = {"loc": (la + t * (lb - la)).tolist(), "rotXYZW": q.tolist()}
    return out


def body_arrays(lod: R.BodyLOD):
    n = len(lod.vertices); K = max(len(x) for x in lod.influences)
    bids = np.zeros((n, K), np.int32); bws = np.zeros((n, K))
    for i, pairs in enumerate(lod.influences):
        for k, (b, w) in enumerate(pairs):
            bids[i, k] = b; bws[i, k] = w
    return bids, bws


def deform_wardrobe(wd: R.WardrobeData, js: np.ndarray, ws: np.ndarray, slot_bone: np.ndarray, inv_ref: np.ndarray, pose: np.ndarray):
    return R.deform_points(wd.pos, slot_bone[js], ws.astype(np.float64) / 255.0, inv_ref, pose)


def tri_normals_outward(verts: np.ndarray, tris: np.ndarray) -> np.ndarray:
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    fn = np.cross(c - a, b - a)  # ProceduralMesh winding convention: Cross(C-A, B-A) outward
    vn = np.zeros_like(verts)
    for k in range(3):
        np.add.at(vn, tris[:, k], fn)
    ln = np.linalg.norm(vn, axis=1, keepdims=True); ln[ln < 1e-9] = 1.0
    return vn / ln


def seg_tri_hits(P0, P1, A, B, C, eps=1e-7):
    d = P1 - P0; e1 = B - A; e2 = C - A
    h = np.cross(d, e2)
    a = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(a) > 1e-12
    f = np.where(ok, 1.0 / np.where(ok, a, 1.0), 0.0)
    s = P0 - A
    u = f * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = f * np.einsum("ij,ij->i", d, q)
    t = f * np.einsum("ij,ij->i", e2, q)
    return ok & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps) & (t >= -eps) & (t <= 1 + eps)


def count_tri_tri(Va, Ta, Vb, Tb) -> int:
    A = Va[Ta]; Bb = Vb[Tb]
    a_min = A.min(1); a_max = A.max(1); b_min = Bb.min(1); b_max = Bb.max(1)
    edges = ((0, 1), (1, 2), (2, 0))
    total = 0
    for i in range(len(Ta)):
        ov = np.all((a_min[i] <= b_max + 1e-6) & (a_max[i] >= b_min - 1e-6), axis=1)
        js = np.where(ov)[0]
        if len(js) == 0:
            continue
        At = A[i]; Bts = Bb[js]
        hit = np.zeros(len(js), bool)
        for p, q in edges:
            P0 = np.broadcast_to(At[p], (len(js), 3)); P1 = np.broadcast_to(At[q], (len(js), 3))
            hit |= seg_tri_hits(P0, P1, Bts[:, 0], Bts[:, 1], Bts[:, 2])
        Atri = np.broadcast_to(At, (len(js), 3, 3))
        for p, q in edges:
            hit |= seg_tri_hits(Bts[:, p], Bts[:, q], Atri[:, 0], Atri[:, 1], Atri[:, 2])
        total += int(hit.sum())
    return total


# --------------------------------------------------------------------------- checks
class Checker:
    def __init__(self):
        self.items: List[Dict[str, Any]] = []

    def add(self, name: str, ok: bool, detail: Any = "") -> bool:
        self.items.append({"name": name, "ok": bool(ok), "detail": detail if isinstance(detail, (str, int, float, bool, type(None))) else json.loads(json.dumps(detail, default=str))})
        print(("PASS " if ok else "FAIL ") + name + (": " + str(detail) if detail != "" and not isinstance(detail, (dict, list)) else ""))
        return bool(ok)

    @property
    def all_ok(self) -> bool:
        return all(x["ok"] for x in self.items)


def git_apply(sandbox: pathlib.Path, patch: pathlib.Path, check_only: bool = False) -> subprocess.CompletedProcess:
    git = shutil.which("git") or "git"
    args = [git, "apply", "--whitespace=nowarn"] + (["--check"] if check_only else []) + [str(patch)]
    return subprocess.run(args, cwd=str(sandbox), capture_output=True, text=True)


def cross_platform_copy(src: pathlib.Path, dst: pathlib.Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-renders", action="store_true")
    ap.add_argument("--skip-previews", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    ck = Checker()

    # ================= A. baselines / controls =================
    baseline_meta = json.loads((STAGE / "Baseline/baseline_hashes.json").read_text(encoding="utf-8"))
    baseline_src = STAGE / "Baseline" / B.TARGET_REL
    baseline_text = baseline_src.read_text(encoding="utf-8")
    ck.add("baseline target hash matches recorded snapshot", sha256_file(baseline_src) == baseline_meta["baselineTarget"]["sha256"], baseline_meta["baselineTarget"]["sha256"])
    ctrl_ok = True; ctrl_changed = []
    for rel, rec in baseline_meta["controlsAtSnapshot"].items():
        p = ROOT / rel
        cur = sha256_file(p) if p.exists() else None
        if rel == B.TARGET_REL:
            continue  # mutable target
        if cur != rec["sha256"]:
            ctrl_ok = False; ctrl_changed.append(rel)
    ck.add("all read-only control assets/docs unchanged vs baseline snapshot", ctrl_ok, "changed=" + ",".join(ctrl_changed) if ctrl_changed else "ok")
    cur_target_sha = sha256_file(ROOT / B.TARGET_REL)
    ck.add("project source currently baseline/installed-state (not modified by verifier)", cur_target_sha == baseline_meta["baselineTarget"]["sha256"], cur_target_sha[:16])

    # ================= B. data file validation =================
    manifest = json.loads((STAGE / "Reports/weight_override_manifest.json").read_text(encoding="utf-8"))
    data_stage = STAGE / "Content/Chaoge/Wardrobe/BoGarmentFit" / B.BIN_NAME
    data_bytes = data_stage.read_bytes()
    ck.add("override file bytes/sha match manifest", len(data_bytes) == manifest["fileBytes"] and sha256_bytes(data_bytes) == manifest["fileSha256"], f"{len(data_bytes)}B sha={manifest['fileSha256'][:16]}")
    wd = R.read_wardrobe_data(ROOT)
    ok, reason, eff_j, eff_w = parse_and_validate_override(data_bytes, wd)
    ck.add("override file passes C++-mirror validation (header/FNV/order/slot/sum)", ok, reason)
    if not ok:
        eff_j, eff_w = wd.joints.copy(), wd.weights.copy()
    changed = np.where((eff_j != wd.joints).any(axis=1) | (eff_w != wd.weights).any(axis=1))[0]
    ck.add("override record count matches changed vertices", len(changed) == manifest["numRecords"], f"{len(changed)} records")
    ck.add("all weight sums == 255 after override", bool((eff_w.astype(np.int32).sum(axis=1) == 255).all()), "ok")
    slots_ok = True
    for k in range(4):
        m = eff_w[:, k] > 0
        if (eff_j[m, k] >= len(wd.joint_names)).any():
            slots_ok = False
    ck.add("all weighted joint slots within existing 77 slots (no new bones/slots)", slots_ok, "77 slots unchanged")
    ranges = B.load_piece_ranges(ROOT, wd)
    allowed = set()
    for nm, (a, b) in ranges.items():
        if nm in B.ROBE_PIECES_EXACT or any(nm.startswith(px) for px in B.ROBE_PIECE_PREFIX):
            allowed.update(range(a, b))
    ck.add("all changed vertices restricted to existing robe skirt pieces", all(int(i) in allowed for i in changed), {nm: [a, b] for nm, (a, b) in ranges.items() if nm in ("Robe_Body", "Robe_Fray_0", "Robe_Fray_15", "Robe_Patch_L", "Robe_Patch_Back")})
    ck.add("changed vertices below waist bound (<100cm)", float(wd.pos[changed, 2].max()) < B.WAIST_Z_HI_CM, f"maxZ={wd.pos[changed,2].max():.2f}cm")
    # geometry / UV / color / tris / slots untouched at source level
    ck.add("embedded ThreeBodyBoWardrobeData.inl untouched (geometry/triangles/joint layout source unchanged)", sha256_file(ROOT / B.DATA_REL) == baseline_meta["weightDataSha256"], baseline_meta["weightDataSha256"][:16])
    # weights stats
    def usage(js, ws, z0, z1):
        ids = [i for i in range(29 * 72) if z0 <= wd.pos[i, 2] < z1]
        c: Dict[str, float] = {}
        for k in range(4):
            for s in np.unique(js[ids, k]):
                nm = wd.joint_names[int(s)]
                c[nm] = c.get(nm, 0.0) + float(ws[ids][js[ids, k] == s, k].sum())
        tot = sum(c.values()) or 1.0
        return {k: round(v / tot * 100.0, 1) for k, v in sorted(c.items(), key=lambda kv: -kv[1]) if v > 0}
    base_hem = usage(wd.joints, wd.weights, 0, 40); fix_hem = usage(eff_j, eff_w, 0, 40)
    base_knee = usage(wd.joints, wd.weights, 40, 60); fix_knee = usage(eff_j, eff_w, 40, 60)
    base_thigh = usage(wd.joints, wd.weights, 60, 84); fix_thigh = usage(eff_j, eff_w, 60, 84)
    base_waist = usage(wd.joints, wd.weights, 84, 100); fix_waist = usage(eff_j, eff_w, 84, 100)
    leg_names = {"thigh_l", "thigh_r", "calf_l", "calf_r"}
    hem_leg = sum(v for k, v in fix_hem.items() if k in leg_names); base_hem_leg = sum(v for k, v in base_hem.items() if k in leg_names)
    ck.add("hem zone (z<40cm) leg-bone weight share >= 95% (baseline ~42%)", hem_leg >= 95.0 and base_hem_leg < 60.0, f"baseline={base_hem_leg:.1f}% fixed={hem_leg:.1f}% fixed_usage={fix_hem}")
    ck.add("knee zone (40-60cm) uses thigh+calf leg bones >= 95%", sum(v for k, v in fix_knee.items() if k in leg_names) >= 95.0, fix_knee)
    ck.add("thigh zone (60-84cm) uses thigh bones dominant", (fix_thigh.get("thigh_l", 0) + fix_thigh.get("thigh_r", 0)) >= 85.0, fix_thigh)
    ck.add("waist zone (84-100cm) keeps pelvis/spine transition", (fix_waist.get("pelvis", 0) + fix_waist.get("spine_01", 0)) >= 50.0, fix_waist)
    def side_follow(js, ws, xmask, suffix):
        ids = [i for i in range(29 * 72) if wd.pos[i, 2] < 84.0 and xmask(wd.pos[i, 0])]
        tot = 0.0; leg = 0.0
        for i in ids:
            for k in range(4):
                w = ws[i, k] / 255.0; tot += w
                if wd.joint_names[int(js[i, k])].endswith(suffix):
                    leg += w
        return leg / tot if tot else 0.0
    b_l = side_follow(wd.joints, wd.weights, lambda x: x > 8.0, "_l"); f_l = side_follow(eff_j, eff_w, lambda x: x > 8.0, "_l")
    b_r = side_follow(wd.joints, wd.weights, lambda x: x < -8.0, "_r"); f_r = side_follow(eff_j, eff_w, lambda x: x < -8.0, "_r")
    ck.add("same-side leg follow share (|x|>8cm, z<84cm) >= 0.98 both sides", f_l >= 0.98 and f_r >= 0.98, {"left": [round(b_l, 4), round(f_l, 4)], "right": [round(b_r, 4), round(f_r, 4)]})
    # malformed file rejection tests (mirror C++ atomic fallback)
    bad_cases = {
        "truncated": data_bytes[:-5],
        "bad_magic": b"BADMAGIC" + data_bytes[8:],
        "bad_hash": data_bytes[:28] + bytes([data_bytes[28] ^ 0xFF]) + data_bytes[29:],
        "bad_size": data_bytes + b"\x00",
    }
    hdr = list(struct.unpack_from(B.HEADER_FMT, data_bytes, 8))
    # record with weight sum != 255
    rec0 = bytearray(data_bytes[B.HEADER_BYTES:B.HEADER_BYTES + B.RECORD_BYTES]); rec0[11] = (rec0[11] + 1) & 0xFF
    pay = rec0 + data_bytes[B.HEADER_BYTES + B.RECORD_BYTES:]
    bad_sum = data_bytes[:B.HEADER_BYTES] + bytes(pay)
    h2 = list(struct.unpack_from(B.HEADER_FMT, bad_sum, 0)); h2[6] = B.fnv1a64(bytes(pay))
    bad_sum = struct.pack(B.HEADER_FMT, *h2) + bytes(pay)
    # unsorted indices
    pay = bytearray(data_bytes[B.HEADER_BYTES:]); pay[0:4] = struct.pack("<I", 99999)
    h3 = list(struct.unpack_from(B.HEADER_FMT, data_bytes, 0)); h3[6] = B.fnv1a64(bytes(pay))
    bad_order = struct.pack(B.HEADER_FMT, *h3) + bytes(pay)
    bad_cases["bad_weight_sum"] = bad_sum
    bad_cases["bad_order"] = bad_order
    rejects = {}
    for nm, blob in bad_cases.items():
        okx, rx, _, _ = parse_and_validate_override(blob, wd)
        rejects[nm] = (not okx, rx)
    ck.add("malformed override files are rejected atomically (fallback to embedded baseline)", all(v[0] for v in rejects.values()), rejects)

    # ================= C. candidate / patch static checks =================
    cand_standalone = STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    cand_merged = STAGE / "Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    patch01 = STAGE / "Patches/01_ThreeBodyBoWardrobe.weight_override.patch"
    patch02 = STAGE / "Patches/02_ThreeBodyBoWardrobe.weight_override_on_CompanionFlow_sameframe.patch"
    st_text = cand_standalone.read_text(encoding="utf-8")
    mg_text = cand_merged.read_text(encoding="utf-8")
    ck.add("standalone candidate = baseline + loader edits; matrix order preserved",
           st_text.count("SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();") == 1 and "TryApplyWeightOverride" in st_text,
           sha256_file(cand_standalone)[:16])
    ck.add("patch01 is pure insertion (no baseline line removed)", all(not l.startswith("-") for l in patch01.read_text(encoding="utf-8").splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))), "added=" + str(sum(1 for l in patch01.read_text(encoding='utf-8').splitlines() if l.startswith('+') and not l.startswith('+++'))))
    added_lines = [l[1:] for l in patch01.read_text(encoding="utf-8").splitlines() if l.startswith("+") and not l.startswith("+++")]
    added_src = "\n".join(added_lines)
    forbidden = ["UCLASS", "USTRUCT", "UPROPERTY", "UFUNCTION", "GENERATED_BODY", "new ", "delete ", "static TMap", "static TArray", "FBoWardrobeRuntime", "SkinM[", "UpdateCloth(", "RegisterOnBoneTransformsFinalizedDelegate"]
    hits = [f for f in forbidden if f in added_src]
    ck.add("patch01 added lines introduce no reflection/static state/layout/LBS/timing changes", not hits, {"forbidden_hits": hits})
    # inserted loader constants/path match binary + verified engine headers exist
    ck.add("loader constants/path/magic match binary format", all(tok in added_src for tok in ["BOGFIT01", "WeightOverrideHeaderBytes = 40", "WeightOverrideRecordBytes = 12", "WeightOverrideVersion = 1", "Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin"]), "ok")
    hdr1 = ENGINE_ROOT / "Source/Runtime/Core/Public/Misc/FileHelper.h"
    hdr2 = ENGINE_ROOT / "Source/Runtime/Core/Public/Misc/Paths.h"
    api_ok = hdr1.exists() and hdr2.exists() and "LoadFileToArray" in hdr1.read_text(encoding="utf-8", errors="replace") and "ProjectContentDir" in hdr2.read_text(encoding="utf-8", errors="replace")
    ck.add("UE 5.9 headers provide FFileHelper::LoadFileToArray and FPaths::ProjectContentDir", api_ok, f"{hdr1.name}/{hdr2.name}")
    # brace balance ignoring strings/comments (coarse)
    def strip_cpp(s: str) -> str:
        s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
        s = re.sub(r"//[^\n]*", "", s)
        s = re.sub(r'"(?:\\.|[^"\\])*"', '""', s)
        return s
    def balanced(s: str):
        t = strip_cpp(s); b = 0; p = 0
        for ch in t:
            if ch == "{": b += 1
            elif ch == "}": b -= 1
            elif ch == "(": p += 1
            elif ch == ")": p -= 1
            if b < 0 or p < 0: return False
        return b == 0 and p == 0
    ck.add("candidate/merged candidates are bracket-balanced after stripping comments/strings", balanced(st_text) and balanced(mg_text), "ok")
    ck.add("merged candidate retains CompanionFlow sameframe delegate + same-frame UpdateCloth", all(t in mg_text for t in ["RegisterOnBoneTransformsFinalizedDelegate", "OnBoneTransformsFinalized", "UpdateCloth(AnimTime)", "SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();", "TryApplyWeightOverride"]), sha256_file(cand_merged)[:16])
    ck.add("BO_FIT_FINAL matrix order remains exactly once in merged candidate and loader block does not modify it", mg_text.count("SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();") == 1, "ok")

    # ================= D. patch replay in sandbox =================
    sandbox_root = REPORTS / "sandbox_verify"
    if sandbox_root.exists():
        shutil.rmtree(sandbox_root)
    sandbox_root.mkdir(parents=True)
    cf_base = ROOT / "Stage/Animation/CompanionFlow/Baseline/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    cf_cand = ROOT / "Stage/Animation/CompanionFlow/Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    cf_patch02 = ROOT / "Stage/Animation/CompanionFlow/Patches/02_ThreeBodyBoWardrobe.sameframe.patch"
    cf_combined = ROOT / "Stage/Animation/CompanionFlow/Patches/CompanionFlow_combined.patch"
    replays = {}

    def fresh_sandbox(name: str) -> pathlib.Path:
        sb = sandbox_root / name
        if sb.exists():
            shutil.rmtree(sb)
        sb.mkdir(parents=True)
        return sb

    # D1 standalone patch01
    sb = fresh_sandbox("d1_standalone"); cross_platform_copy(baseline_src, sb / B.TARGET_REL)
    chk = git_apply(sb, patch01, True); ap = git_apply(sb, patch01, False) if chk.returncode == 0 else chk
    replays["d1_standalone_patch01"] = {"check_rc": chk.returncode, "apply_rc": ap.returncode, "matches_candidate": (sb / B.TARGET_REL).read_bytes() == cand_standalone.read_bytes(), "stderr": (chk.stderr + ap.stderr).strip()}
    # D2 CompanionFlow 02 then patch01
    sb = fresh_sandbox("d2_cf_then_ours"); cross_platform_copy(baseline_src, sb / B.TARGET_REL)
    p_cf = git_apply(sb, cf_patch02, False)
    matches_cf = (sb / B.TARGET_REL).read_bytes() == cf_cand.read_bytes()
    p_ours = git_apply(sb, patch01, False)
    replays["d2_cf02_then_ours01"] = {"cf_rc": p_cf.returncode, "matches_cf_candidate": matches_cf, "ours_rc": p_ours.returncode, "matches_merged_candidate": (sb / B.TARGET_REL).read_bytes() == cand_merged.read_bytes(), "stderr": (p_cf.stderr + p_ours.stderr).strip()}
    # D3 ours then CompanionFlow 02
    sb = fresh_sandbox("d3_ours_then_cf"); cross_platform_copy(baseline_src, sb / B.TARGET_REL)
    p_ours = git_apply(sb, patch01, False); p_cf = git_apply(sb, cf_patch02, False)
    replays["d3_ours01_then_cf02"] = {"ours_rc": p_ours.returncode, "cf_rc": p_cf.returncode, "matches_merged_candidate": (sb / B.TARGET_REL).read_bytes() == cand_merged.read_bytes(), "stderr": (p_ours.stderr + p_cf.stderr).strip()}
    # D4 CompanionFlow combined (follower + wardrobe) then patch01
    sb = fresh_sandbox("d4_cf_combined_then_ours"); cross_platform_copy(baseline_src, sb / B.TARGET_REL)
    follower_rel = "Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl"
    cross_platform_copy(ROOT / "Stage/Animation/CompanionFlow/Baseline" / follower_rel, sb / follower_rel)
    p_cc = git_apply(sb, cf_combined, False); p_ours = git_apply(sb, patch01, False)
    replays["d4_cf_combined_then_ours01"] = {"combined_rc": p_cc.returncode, "ours_rc": p_ours.returncode, "matches_merged_candidate": (sb / B.TARGET_REL).read_bytes() == cand_merged.read_bytes(), "follower_matches_cf_candidate": (sb / follower_rel).read_bytes() == (ROOT / "Stage/Animation/CompanionFlow/Candidate" / follower_rel).read_bytes(), "stderr": (p_cc.stderr + p_ours.stderr).strip()}
    # D5 patch02 on CompanionFlow candidate
    sb = fresh_sandbox("d5_patch02_on_cf"); cross_platform_copy(cf_cand, sb / B.TARGET_REL)
    p2 = git_apply(sb, patch02, False)
    replays["d5_patch02_on_cf_candidate"] = {"apply_rc": p2.returncode, "matches_merged_candidate": (sb / B.TARGET_REL).read_bytes() == cand_merged.read_bytes(), "stderr": p2.stderr.strip()}
    ck.add("git apply replay: standalone, CompanionFlow02+ours (both orders), CompanionFlow combined+ours, patch02 all byte-exact",
           all([replays["d1_standalone_patch01"]["matches_candidate"], replays["d2_cf02_then_ours01"]["matches_cf_candidate"], replays["d2_cf02_then_ours01"]["matches_merged_candidate"], replays["d3_ours01_then_cf02"]["matches_merged_candidate"], replays["d4_cf_combined_then_ours01"]["matches_merged_candidate"], replays["d4_cf_combined_then_ours01"]["follower_matches_cf_candidate"], replays["d5_patch02_on_cf_candidate"]["matches_merged_candidate"]]),
           {k: {kk: vv for kk, vv in v.items() if kk != 'stderr'} for k, v in replays.items()})
    (REPORTS / "patch_replay.json").write_text(json.dumps({"tool": "BoGarmentFit/verify_garment_fit.py", "replays": replays}, ensure_ascii=False, indent=2), encoding="utf-8")

    # ================= E. installer sandbox =================
    installer = HERE / "install_bo_garmentfit.py"
    inst_root = sandbox_root / "installer"
    if inst_root.exists():
        shutil.rmtree(inst_root)
    proj = inst_root / "project"
    cross_platform_copy(ROOT / "ThreeBody.uproject", proj / "ThreeBody.uproject")
    cross_platform_copy(ROOT / B.DATA_REL, proj / B.DATA_REL)
    cross_platform_copy(baseline_src, proj / B.TARGET_REL)
    cross_platform_copy(cf_cand, proj / "Stage/Animation/CompanionFlow/Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl")
    backup_root = inst_root / "backups"

    def run_inst(extra: Sequence[str]) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(installer), "--project-root", str(proj), "--backup-root", str(backup_root), "--json", *extra], capture_output=True, text=True)

    inst: Dict[str, Any] = {}
    r = run_inst(["--dry-run"]); inst["dryrun"] = {"rc": r.returncode, "source_unchanged": (proj / B.TARGET_REL).read_bytes() == baseline_src.read_bytes(), "data_absent": not (proj / B.CONTENT_REL).exists()}
    r = run_inst(["--apply"]); j = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    inst["apply_baseline"] = {"rc": r.returncode, "ok": j.get("ok"), "source_matches_standalone": (proj / B.TARGET_REL).read_bytes() == cand_standalone.read_bytes(), "data_matches_stage": (proj / B.CONTENT_REL).exists() and (proj / B.CONTENT_REL).read_bytes() == data_stage.read_bytes(), "backup_dir": j.get("backupDir"), "backup_files_exist": bool(j.get("backupDir")) and (pathlib.Path(j["backupDir"]) / "manifest.json").exists() and (pathlib.Path(j["backupDir"]) / "files" / B.TARGET_REL).exists()}
    bk1 = j.get("backupDir")
    n_backups_before = len(list(backup_root.glob("*"))) if backup_root.exists() else 0
    r = run_inst(["--apply"]); j2 = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    inst["apply_again_idempotent"] = {"rc": r.returncode, "alreadyInstalled": j2.get("alreadyInstalled"), "no_new_backup": (len(list(backup_root.glob("*"))) if backup_root.exists() else 0) == n_backups_before}
    r = run_inst(["--restore-backup", bk1]); jr = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    inst["restore"] = {"rc": r.returncode, "source_back_to_baseline": (proj / B.TARGET_REL).read_bytes() == baseline_src.read_bytes(), "data_removed": not (proj / B.CONTENT_REL).exists(), "entries": len(jr.get("entries", []))}
    # CompanionFlow state install
    cross_platform_copy(cf_cand, proj / B.TARGET_REL)
    r = run_inst(["--apply"]); j = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    inst["apply_on_companionflow"] = {"rc": r.returncode, "ok": j.get("ok"), "source_matches_merged": (proj / B.TARGET_REL).read_bytes() == cand_merged.read_bytes(), "data_matches_stage": (proj / B.CONTENT_REL).exists() and (proj / B.CONTENT_REL).read_bytes() == data_stage.read_bytes()}
    bk2 = j.get("backupDir")
    r = run_inst(["--restore-backup", bk2]); jr = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    inst["restore_companionflow"] = {"rc": r.returncode, "source_back_to_cf": (proj / B.TARGET_REL).read_bytes() == cf_cand.read_bytes(), "data_removed": not (proj / B.CONTENT_REL).exists()}
    # conflict refusal
    junk = b"// intentionally modified\n" + baseline_src.read_bytes()
    (proj / B.TARGET_REL).write_bytes(junk)
    nb = len(list(backup_root.glob("*")))
    r = run_inst(["--apply"])
    inst["conflict_refusal"] = {"rc": r.returncode, "unchanged": (proj / B.TARGET_REL).read_bytes() == junk, "no_new_backup": len(list(backup_root.glob("*"))) == nb, "data_not_written": not (proj / B.CONTENT_REL).exists()}
    inst_ok = (inst["dryrun"]["rc"] == 0 and inst["dryrun"]["source_unchanged"] and inst["dryrun"]["data_absent"]
               and inst["apply_baseline"]["rc"] == 0 and inst["apply_baseline"]["source_matches_standalone"] and inst["apply_baseline"]["data_matches_stage"] and inst["apply_baseline"]["backup_files_exist"]
               and inst["apply_again_idempotent"]["rc"] == 0 and inst["apply_again_idempotent"]["alreadyInstalled"] and inst["apply_again_idempotent"]["no_new_backup"]
               and inst["restore"]["rc"] == 0 and inst["restore"]["source_back_to_baseline"] and inst["restore"]["data_removed"]
               and inst["apply_on_companionflow"]["rc"] == 0 and inst["apply_on_companionflow"]["source_matches_merged"] and inst["apply_on_companionflow"]["data_matches_stage"]
               and inst["restore_companionflow"]["source_back_to_cf"] and inst["restore_companionflow"]["data_removed"]
               and inst["conflict_refusal"]["rc"] == 3 and inst["conflict_refusal"]["unchanged"] and inst["conflict_refusal"]["no_new_backup"] and inst["conflict_refusal"]["data_not_written"])
    ck.add("installer sandbox: dry-run, apply, idempotent, restore, CompanionFlow state, conflict refusal", inst_ok, inst)
    (REPORTS / "installer_sandbox.json").write_text(json.dumps({"tool": "BoGarmentFit/verify_garment_fit.py", "result": inst, "allOk": inst_ok}, ensure_ascii=False, indent=2), encoding="utf-8")

    # ================= F. LBS / pose / render validation =================
    body = R.read_bo_body_mesh(ROOT); bind = body["bind_skeleton"]; lod1 = body["lods"][1]
    poses_cap = R.load_captured_bo_poses(ROOT)
    Mrest = R.compute_rest_comp_matrices(bind); inv_ref = np.linalg.inv(Mrest)
    slot_bone = np.array([bind.name_to_idx[n] for n in wd.joint_names], np.int32)
    bids, bws = body_arrays(lod1)
    vb = lod1.vertices.astype(np.float64); tris_b = lod1.triangles
    tri_zb = vb[tris_b][:, :, 2]; tri_xb = np.abs(vb[tris_b][:, :, 0])
    leg_tri_mask = (tri_zb.max(axis=1) < 85.0) & (tri_xb.max(axis=1) < 32.0)
    leg_tris = tris_b[leg_tri_mask]
    NB = 29 * 72
    robe_tris = wd.tris[(wd.tris < NB).all(axis=1)]
    tile = np.floor(wd.uv[:, 0] * 4).astype(int) + np.floor(wd.uv[:, 1] * 2).astype(int) * 4

    # rest identity
    err_wd_old = float(np.abs(deform_wardrobe(wd, wd.joints, wd.weights, slot_bone, inv_ref, Mrest) - wd.pos).max())
    err_wd_new = float(np.abs(deform_wardrobe(wd, eff_j, eff_w, slot_bone, inv_ref, Mrest) - wd.pos).max())
    err_body = float(np.abs(R.deform_points(vb, bids, bws, inv_ref, Mrest) - vb).max())
    ck.add("rest-pose LBS identity: body LOD1 + wardrobe baseline + wardrobe fixed < 1e-5 cm", max(err_wd_old, err_wd_new, err_body) < 1e-5, {"body": err_body, "wdBase": err_wd_old, "wdFixed": err_wd_new})

    pose_defs: List[Tuple[str, Dict[str, Any], str]] = []
    for pn in REAL_POSES:
        pose_defs.append((pn, poses_cap[pn]["captured"], "real_captured"))
    for base, t in BLEND_DEFS:
        pose_defs.append((f"blend_{base.replace('following_', '')}_{int(t * 100)}", blend_captured(poses_cap["spawn"]["captured"], poses_cap[base]["captured"], t), "blend_of_real_captures"))

    metrics: Dict[str, Any] = {"tool": "BoGarmentFit/verify_garment_fit.py", "note": "Offline LBS replay on real Bo body LOD1 + existing wardrobe data; poses are real captured probe poses (22 main bones) and SLERP/LERP blends between them; not UE PIE.", "poses": {}, "aggregate": {}}
    work = pathlib.Path(tempfile.mkdtemp(prefix="work_", dir=str(REPORTS)))
    try:
        for pn, cap, kind in pose_defs:
            pose = captured_to_pose(bind, cap)
            bpose = R.deform_points(vb, bids, bws, inv_ref, pose)
            w_old = deform_wardrobe(wd, wd.joints, wd.weights, slot_bone, inv_ref, pose)
            w_new = deform_wardrobe(wd, eff_j, eff_w, slot_bone, inv_ref, pose)
            rec = {"kind": kind, "views": {}, "tri_tri_intersections": {}}
            rec["tri_tri_intersections"]["baseline"] = count_tri_tri(bpose, leg_tris, w_old, robe_tris)
            rec["tri_tri_intersections"]["fixed"] = count_tri_tri(bpose, leg_tris, w_new, robe_tris)
            for label, wp in (("baseline", w_old), ("fixed", w_new)):
                npz = work / f"posed_{pn}_{label}.npz"
                np.savez(npz, body1_v=bpose, body1_t=tris_b, body1_tri_is_leg=leg_tri_mask, wd_v=wp, wd_t=wd.tris, wd_tile=tile)
                if not args.skip_renders:
                    outj = work / f"mask_{pn}_{label}.json"
                    proc = run_blender("blender_mask_render.py", [npz, outj], timeout=180)
                    m = json.loads(outj.read_text(encoding="utf-8"))
                    rec["views"][label] = {v: {"skirt": d["leg_skin_px_skirt"], "feet": d["leg_skin_px_feet"]} for v, d in m["views"].items()}
            # keep npz paths for previews
            rec["_npz"] = {"baseline": str(work / f"posed_{pn}_baseline.npz"), "fixed": str(work / f"posed_{pn}_fixed.npz")}
            metrics["poses"][pn] = rec
            if not args.skip_renders:
                bo = rec["views"]["baseline"]; fn = rec["views"]["fixed"]
                sum_o = sum(v["skirt"] for v in bo.values()); sum_n = sum(v["skirt"] for v in fn.values())
                print(f"POSE {pn:32s} front_skirt base={bo['front']['skirt']:5d} fixed={fn['front']['skirt']:4d} | 8view_skirt base={sum_o:5d} fixed={sum_n:4d} | triX base={rec['tri_tri_intersections']['baseline']:3d} fixed={rec['tri_tri_intersections']['fixed']:3d}")
            else:
                print(f"POSE {pn:32s} triX base={rec['tri_tri_intersections']['baseline']:3d} fixed={rec['tri_tri_intersections']['fixed']:3d}")

        if not args.skip_renders:
            # assertions on ID-mask metrics
            real_front_ok = True; totals_ok = True; details = {}
            for pn, rec in metrics["poses"].items():
                bo = rec["views"]["baseline"]; fn = rec["views"]["fixed"]
                so = sum(v["skirt"] for v in bo.values()); sn = sum(v["skirt"] for v in fn.values())
                fo = bo["front"]["skirt"]; ffn = fn["front"]["skirt"]
                details[pn] = {"front_base": fo, "front_fixed": ffn, "skirt8_base": so, "skirt8_fixed": sn}
                if ffn > 500 or (fo > 500 and ffn > 0.15 * fo):
                    real_front_ok = False
                if so > 100 and sn > 0.5 * so:
                    totals_ok = False
            ck.add("ID-mask: front-view skirt-zone leg skin <=500px and <=15% of baseline for run/walk/blends", real_front_ok, {k: v for k, v in details.items() if v["front_base"] > 500 or "run" in k or "walk" in k or k == "spawn"})
            ck.add("ID-mask: 8-view skirt-zone leg-skin total reduced >50% in every captured/blended pose", totals_ok, details)
            rb = metrics["poses"]["following_run_b"]
            ck.add("ID-mask: screenshot-matched run_b front bare thigh eliminated (baseline -> fixed)",
                   rb["views"]["baseline"]["front"]["skirt"] > 3000 and rb["views"]["fixed"]["front"]["skirt"] < 50,
                   {"baseline_px": rb["views"]["baseline"]["front"]["skirt"], "fixed_px": rb["views"]["fixed"]["front"]["skirt"]})
            ck.add("ID-mask: idle/spawn front no longer exposes cloth-covered thigh (>=1000px -> 0)",
                   metrics["poses"]["spawn"]["views"]["baseline"]["front"]["skirt"] > 1000 and metrics["poses"]["spawn"]["views"]["fixed"]["front"]["skirt"] == 0,
                   {"baseline_px": metrics["poses"]["spawn"]["views"]["baseline"]["front"]["skirt"], "fixed_px": metrics["poses"]["spawn"]["views"]["fixed"]["front"]["skirt"]})
            metrics["aggregate"] = {"front_base_total": sum(v["front_base"] for v in details.values()), "front_fixed_total": sum(v["front_fixed"] for v in details.values()),
                                    "skirt8_base_total": sum(v["skirt8_base"] for v in details.values()), "skirt8_fixed_total": sum(v["skirt8_fixed"] for v in details.values())}
            print("AGGREGATE", metrics["aggregate"])

        # previews (shaded) + side-by-side comparison sheets
        if not args.skip_renders and not args.skip_previews:
            preview_plan = [("spawn", "baseline"), ("spawn", "fixed"), ("following_run_a", "baseline"), ("following_run_a", "fixed"),
                            ("following_run_b", "baseline"), ("following_run_b", "fixed"), ("after_walk_moving", "fixed")]
            made = {}
            for pn, label in preview_plan:
                npz = metrics["poses"][pn]["_npz"][label]
                prefix = EVIDENCE / f"{label}_{pn}"
                run_blender("blender_preview_render.py", [npz, prefix, "front,side,back,3q"], timeout=240)
                made[(pn, label)] = prefix
            try:
                from PIL import Image
                for pn in ["spawn", "following_run_a", "following_run_b"]:
                    for view in ["front", "side", "back", "3q"]:
                        p_o = EVIDENCE / f"baseline_{pn}_{view}.png"; p_n = EVIDENCE / f"fixed_{pn}_{view}.png"
                        if p_o.exists() and p_n.exists():
                            a = Image.open(p_o).convert("RGB"); b = Image.open(p_n).convert("RGB")
                            sheet = Image.new("RGB", (a.width + b.width, max(a.height, b.height)), (245, 245, 245))
                            sheet.paste(a, (0, 0)); sheet.paste(b, (a.width, 0))
                            sheet.save(EVIDENCE / f"compare_{pn}_{view}.png")
                metrics["previewSheets"] = sorted(p.name for p in EVIDENCE.glob("compare_*.png"))
            except Exception as ex:
                metrics["previewSheetError"] = str(ex)
            if metrics["poses"]["following_run_b"]["_npz"]:
                pass
        # clean internal _npz fields
        for rec in metrics["poses"].values():
            rec.pop("_npz", None)
        (REPORTS / "garment_fit_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(sandbox_root, ignore_errors=True)

    # ================= G. final report =================
    offline = {
        "tool": "BoGarmentFit/verify_garment_fit.py", "verifiedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "elapsedSeconds": round(time.time() - t0, 2),
        "result": "PASS" if ck.all_ok else "FAIL", "passed": sum(1 for x in ck.items if x["ok"]), "failed": sum(1 for x in ck.items if not x["ok"]),
        "scope": "Offline only; no UE launch/compile/PIE/MCP; real on-disk assets + headless Blender Cycles CPU; not a real-machine pass.",
        "checks": ck.items,
        "weights": {"hem_baseline": base_hem, "hem_fixed": fix_hem, "knee_baseline": base_knee, "knee_fixed": fix_knee, "thigh_baseline": base_thigh, "thigh_fixed": fix_thigh, "waist_baseline": base_waist, "waist_fixed": fix_waist, "sameSideFollow": {"baseline": [round(b_l, 4), round(b_r, 4)], "fixed": [round(f_l, 4), round(f_r, 4)]}},
        "artifacts": {
            "dataFile": {"stage": str(data_stage.relative_to(STAGE)).replace("\\", "/"), "target": B.CONTENT_REL, "bytes": len(data_bytes), "sha256": sha256_bytes(data_bytes), "records": manifest["numRecords"]},
            "candidates": {"standaloneSha256": sha256_file(cand_standalone), "withCompanionFlowSha256": sha256_file(cand_merged)},
            "patches": {"patch01Sha256": sha256_file(patch01), "patch02Sha256": sha256_file(patch02)},
        },
        "reports": ["build_report.json", "weight_override_manifest.json", "patch_replay.json", "installer_sandbox.json", "garment_fit_metrics.json"],
    }
    (REPORTS / "offline_report.json").write_text(json.dumps(offline, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"VERIFY_{offline['result']} passed={offline['passed']} failed={offline['failed']} elapsed={offline['elapsedSeconds']}s")
    return 0 if ck.all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
