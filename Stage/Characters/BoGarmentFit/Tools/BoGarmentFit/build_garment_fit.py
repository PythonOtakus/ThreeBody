#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline builder for Stage/Characters/BoGarmentFit (never launches/operates UE; reads project read-only).

Pipeline:
  1. Snapshot/verify baselines (hash only; writes inside Stage/Characters/BoGarmentFit/Baseline).
  2. Read real on-disk assets: Bo body mesh embedded RefSkeleton + body LOD1 leg-tube skin weights,
     existing wardrobe runtime data, real captured Bo poses, piece manifest.
  3. Run Blender headless (E:/Blender/blender.exe) DataTransfer modifier:
        real Bo body LOD1 leg-tube vertex groups -> existing Robe_Body grid (POLYINTERP_NEAREST).
  4. Post-process deterministically (2x grid smoothing, z 84..100cm waist blend to original,
     surface-interpolated binding for hem frays/patches/stitches, top-4 / 255 quantization).
     ONLY joint-slot / weight bytes of existing robe pieces change; geometry/UV/colors/triangles/
     joint count / other clothes are untouched.
  5. Emit dedicated weight-override data file + minimal loader C++ patch + candidates + reports.
"""
from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import math
import pathlib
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

ROOT = R.find_project_root(HERE)
TARGET_REL = "Source/ThreeBody/ThreeBodyBoWardrobe.inl"
DATA_REL = "Source/ThreeBody/ThreeBodyBoWardrobeData.inl"
CONTENT_REL = "Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin"
BIN_NAME = "bo_garment_weights_v1.bin"
BLENDER_EXE = pathlib.Path(r"E:\Blender\blender.exe")

# ---- algorithm parameters (documented in Docs/BO_GARMENT_FIT.md) ----
SOURCE_BONES = ["thigh_l", "thigh_r", "calf_l", "calf_r", "pelvis"]
ROBE_ROWS, ROBE_COLS = 29, 72
SMOOTH_ITERS = 2
SMOOTH_ALPHA = 0.4
WAIST_Z_LO_CM = 84.0
WAIST_Z_HI_CM = 100.0
ROBE_PIECES_EXACT = {"Robe_Body", "Robe_Patch_L", "Robe_Patch_L_Stitch", "Robe_Patch_Back", "Robe_Patch_Back_Stitch"}
ROBE_PIECE_PREFIX = ("Robe_Fray_",)
MAGIC = b"BOGFIT01"
HEADER_FMT = "<8sIIIIIQI"
HEADER_BYTES = struct.calcsize(HEADER_FMT)
RECORD_FMT = "<I4B4B"
RECORD_BYTES = struct.calcsize(RECORD_FMT)
WEIGHT_OVERRIDE_VERSION = 1

CONTROL_FILES = [
    "Source/ThreeBody/ThreeBodyBoWardrobe.inl",
    "Source/ThreeBody/ThreeBodyBoWardrobeData.inl",
    "Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl",
    "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
    "Source/ThreeBody/ThreeBodyWorldDirector.h",
    "Source/ThreeBody/ThreeBodyGameMode.cpp",
    "Source/ThreeBody/ThreeBody.Build.cs",
    "ThreeBody.uproject",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh_DNA.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset",
    "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Clothing/MHC_Bo_Candidate_Outfits.uasset",
    "Content/Chaoge/Wardrobe/M_BoWardrobe.uasset",
    "Stage/Characters/Wardrobe/Docs/runtime_data_report.json",
    "Stage/Animation/CompanionFlow/Baseline/Source/ThreeBody/ThreeBodyBoWardrobe.inl",
    "Stage/Animation/CompanionFlow/Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl",
    "Stage/Animation/CompanionFlow/Patches/02_ThreeBodyBoWardrobe.sameframe.patch",
    "Stage/Animation/CompanionFlow/Patches/CompanionFlow_combined.patch",
    "Saved/ResidentReview/bo_fit_20261222/final_run2_reentry_summary.json",
    "Saved/ResidentReview/bo_fit_20261222/final_run1_summary.json",
]


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fnv1a64(data: bytes) -> int:
    h = 1469598103934665603
    for b in data:
        h ^= b
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def smoothstep(x: float) -> float:
    t = min(1.0, max(0.0, x))
    return t * t * (3.0 - 2.0 * t)


def load_piece_ranges(root: pathlib.Path, wd: R.WardrobeData) -> Dict[str, Tuple[int, int]]:
    rep_path = root / "Stage/Characters/Wardrobe/Docs/runtime_data_report.json"
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    ranges: Dict[str, Tuple[int, int]] = {}
    off = 0
    for p in rep["pieces"]:
        ranges[p["name"]] = (off, off + int(p["verts"]))
        off += int(p["verts"])
    if off != wd.n:
        raise ValueError(f"piece manifest total {off} != wardrobe verts {wd.n}")
    return ranges


def target_vertex_selection(wd: R.WardrobeData, ranges: Dict[str, Tuple[int, int]]):
    robe_body = list(range(*ranges["Robe_Body"]))
    if len(robe_body) != ROBE_ROWS * ROBE_COLS:
        raise ValueError("Robe_Body vertex count mismatch")
    acc_ids: List[int] = []
    acc_names: List[str] = []
    for nm, (a, b) in ranges.items():
        if nm in ROBE_PIECES_EXACT or any(nm.startswith(px) for px in ROBE_PIECE_PREFIX):
            if nm == "Robe_Body":
                continue
            acc_ids.extend(range(a, b))
            acc_names.append(nm)
    # accessories are all skirt pieces; guard against unexpected sleeve/collar overlap
    for i in acc_ids:
        if wd.pos[i, 2] > 103.0:
            raise ValueError(f"accessory target vertex {i} z={wd.pos[i, 2]} exceeds robe skirt range")
    return np.array(robe_body, np.int32), np.array(sorted(set(acc_ids)), np.int32), acc_names


# --------------------------------------------------------------------------- nearest triangle helpers
def closest_point_on_tris(p: np.ndarray, A: np.ndarray, B: np.ndarray, C: np.ndarray):
    """Vectorized Ericson closest point on triangles. Returns (closest (T,3), bary (T,3))."""
    ab = B - A; ac = C - A; ap = p[None, :] - A
    d1 = np.einsum("ij,ij->i", ab, ap); d2 = np.einsum("ij,ij->i", ac, ap)
    bp = p[None, :] - B; d3 = np.einsum("ij,ij->i", ab, bp); d4 = np.einsum("ij,ij->i", ac, bp)
    cp = p[None, :] - C; d5 = np.einsum("ij,ij->i", ab, cp); d6 = np.einsum("ij,ij->i", ac, cp)
    vc = d1 * d4 - d3 * d2; vb = d5 * d2 - d1 * d6; va = d3 * d6 - d5 * d4
    denom = va + vb + vc
    denom = np.where(np.abs(denom) < 1e-20, 1e-20, denom)
    v_ = vb / denom; w_ = vc / denom; u_ = 1.0 - v_ - w_
    mA = (d1 <= 0) & (d2 <= 0); mB = (d3 >= 0) & (d4 <= d3); mC = (d6 >= 0) & (d5 <= d6)
    mAB = (vc <= 0) & (d1 >= 0) & (d3 <= 0); tAB = d1 / np.maximum(1e-20, d1 - d3)
    mAC = (vb <= 0) & (d2 >= 0) & (d6 <= 0); tAC = d2 / np.maximum(1e-20, d2 - d6)
    mBC = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0); tBC = (d4 - d3) / np.maximum(1e-20, (d4 - d3) + (d5 - d6))
    u = u_.copy(); vv = v_.copy(); ww = w_.copy()
    u[mC] = 0; vv[mC] = 0; ww[mC] = 1
    u[mB] = 0; vv[mB] = 1; ww[mB] = 0
    u[mA] = 1; vv[mA] = 0; ww[mA] = 0
    u[mBC] = 0; vv[mBC] = 1 - tBC[mBC]; ww[mBC] = tBC[mBC]
    u[mAC] = 1 - tAC[mAC]; vv[mAC] = 0; ww[mAC] = tAC[mAC]
    u[mAB] = 1 - tAB[mAB]; vv[mAB] = tAB[mAB]; ww[mAB] = 0
    q = A * u[:, None] + B * vv[:, None] + C * ww[:, None]
    return q, np.stack([u, vv, ww], axis=1)


def interp_surface_weights(points: np.ndarray, verts: np.ndarray, tris: np.ndarray, dense: np.ndarray) -> np.ndarray:
    """Interpolate per-vertex dense weights at nearest point on surface (barycentric)."""
    A, B, C = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    out = np.zeros((len(points), dense.shape[1]), np.float64)
    for i, p in enumerate(points):
        q, bary = closest_point_on_tris(p, A, B, C)
        d2 = np.einsum("ij,ij->i", q - p[None, :], q - p[None, :])
        k = int(np.argmin(d2))
        b = bary[k]; b = b / max(1e-12, b.sum())
        t = tris[k]
        out[i] = b[0] * dense[t[0]] + b[1] * dense[t[1]] + b[2] * dense[t[2]]
    return out


def orig_dense_for(wd: R.WardrobeData, ids: np.ndarray, nslots: int) -> np.ndarray:
    W = np.zeros((len(ids), nslots), np.float64)
    for row, gi in enumerate(ids):
        for k in range(4):
            w = wd.weights[gi, k] / 255.0
            if w > 0:
                W[row, int(wd.joints[gi, k])] += w
    s = W.sum(axis=1, keepdims=True)
    return W / np.where(s > 1e-9, s, 1.0)


def quantize_top4(W: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    n, ns = W.shape
    js = np.zeros((n, 4), np.uint8)
    ws = np.zeros((n, 4), np.uint8)
    for i in range(n):
        row = W[i]
        # deterministic: sort by descending weight, then ascending slot id
        order = sorted(range(ns), key=lambda k: (-float(row[k]), k))[:4]
        ww = np.array([max(0.0, float(row[k])) for k in order], np.float64)
        s = ww.sum()
        if s <= 1e-12:
            order = [0, 0, 0, 0]
            ww = np.array([1.0, 0, 0, 0]); s = 1.0
        q = np.rint(ww / s * 255.0).astype(int)
        # dump rounding residual onto the largest weight so total is exactly 255 and non-negative
        k = int(np.argmax(q))
        q[k] += 255 - int(q.sum())
        if q[k] < 0:
            # degrade gracefully (should not happen for normalized non-negative rows)
            diff = -q[k]
            q[k] = 0
            for kk in sorted(range(4), key=lambda x: -q[x]):
                d = min(diff, int(q[kk])); q[kk] -= d; diff -= d
                if diff == 0:
                    break
        js[i] = np.array(order, np.uint8)
        ws[i] = np.clip(q, 0, 255).astype(np.uint8)
    return js, ws


# --------------------------------------------------------------------------- C++ loader patch
LOADER_INCLUDES = '#include "ThreeBody.h"\n'
LOADER_INCLUDES_NEW = '#include "ThreeBody.h"\n#include "Misc/FileHelper.h"\n#include "Misc/Paths.h"\n'
LOADER_ANCHOR_CONST = "\t\tstatic const int32 MaxMissingJointSlots = 16;\n"
LOADER_CONST_NEW = LOADER_ANCHOR_CONST + r'''
		// ---- 可选外部专属权重覆写（Stage/Characters/BoGarmentFit，数据驱动，不改几何/UV/三角/关节布局）----
		static const TCHAR* const WeightOverrideRelativePath = TEXT("Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin");
		static const uint32 WeightOverrideVersion = 1;
		static const int32 WeightOverrideHeaderBytes = 40;
		static const int32 WeightOverrideRecordBytes = 12;

		inline uint32 ReadU32LE(const uint8* P)
		{
			return static_cast<uint32>(P[0]) | (static_cast<uint32>(P[1]) << 8) | (static_cast<uint32>(P[2]) << 16) | (static_cast<uint32>(P[3]) << 24);
		}

		inline uint64 ReadU64LE(const uint8* P)
		{
			return static_cast<uint64>(ReadU32LE(P)) | (static_cast<uint64>(ReadU32LE(P + 4)) << 32);
		}

		inline uint64 Fnv1a64(const uint8* Data, int32 Num)
		{
			uint64 Hash = 1469598103934665603ULL;
			for (int32 I = 0; I < Num; ++I)
			{
				Hash ^= static_cast<uint64>(Data[I]);
				Hash *= 1099511628211ULL;
			}
			return Hash;
		}

		/** 读取专属权重覆写文件并原子替换 Verts[].J/W（仅关节槽/权重字节）。
		 *  文件：Content/Chaoge/Wardrobe/BoGarmentFit/bo_garment_weights_v1.bin；头部 40B：
		 *  "BOGFIT01" + u32 版本/顶点数/关节槽数/记录数/记录字节(12) + u64 载荷 FNV-1a + u32 保留；
		 *  记录 12B：u32 顶点索引（严格递增）+ u8 关节槽[4] + u8 权重[4]（权重和=255）。
		 *  先全量校验（头/长度/FNV/索引/槽/权重和）再写入；缺失或非法时不改动内嵌基线权重。
		 *  bOutFilePresent: 文件是否存在；返回 true 表示已成功应用覆写。 */
		inline bool TryApplyWeightOverride(TArray<FBoVertex>& Verts, int32 ExpectedVerts, int32 ExpectedSlots, bool& bOutFilePresent, FString& OutDetail)
		{
			bOutFilePresent = false;
			const FString Path = FPaths::ProjectContentDir() / WeightOverrideRelativePath;
			TArray<uint8> Bytes;
			if (!FFileHelper::LoadFileToArray(Bytes, *Path))
			{
				OutDetail = FString::Printf(TEXT("absent path=%s"), *Path);
				return false;
			}
			bOutFilePresent = true;
			if (Bytes.Num() < WeightOverrideHeaderBytes || FMemory::Memcmp(Bytes.GetData(), "BOGFIT01", 8) != 0)
			{
				OutDetail = FString::Printf(TEXT("invalid_header path=%s bytes=%d"), *Path, Bytes.Num());
				return false;
			}
			const uint8* H = Bytes.GetData();
			const uint32 FileVersion = ReadU32LE(H + 8);
			const uint32 FileNumVerts = ReadU32LE(H + 12);
			const uint32 FileNumSlots = ReadU32LE(H + 16);
			const uint32 FileNumRecords = ReadU32LE(H + 20);
			const uint32 FileRecordSize = ReadU32LE(H + 24);
			const uint64 FilePayloadHash = ReadU64LE(H + 28);
			const int64 FileExpectedBytes = static_cast<int64>(WeightOverrideHeaderBytes) + static_cast<int64>(FileNumRecords) * static_cast<int64>(WeightOverrideRecordBytes);
			if (FileVersion != WeightOverrideVersion
				|| FileNumVerts != static_cast<uint32>(ExpectedVerts)
				|| FileNumSlots != static_cast<uint32>(ExpectedSlots)
				|| FileRecordSize != static_cast<uint32>(WeightOverrideRecordBytes)
				|| FileNumRecords > static_cast<uint32>(ExpectedVerts)
				|| FileExpectedBytes != static_cast<int64>(Bytes.Num()))
			{
				OutDetail = FString::Printf(TEXT("header_mismatch version=%u verts=%u slots=%u records=%u recBytes=%u fileBytes=%d"), FileVersion, FileNumVerts, FileNumSlots, FileNumRecords, FileRecordSize, Bytes.Num());
				return false;
			}
			const int32 PayloadBytes = Bytes.Num() - WeightOverrideHeaderBytes;
			if (Fnv1a64(H + WeightOverrideHeaderBytes, PayloadBytes) != FilePayloadHash)
			{
				OutDetail = FString::Printf(TEXT("hash_mismatch path=%s"), *Path);
				return false;
			}
			int32 PrevIndex = -1;
			for (uint32 R = 0; R < FileNumRecords; ++R)
			{
				const uint8* P = H + WeightOverrideHeaderBytes + static_cast<int32>(R) * WeightOverrideRecordBytes;
				const uint32 VertexIndex = ReadU32LE(P);
				if (VertexIndex >= static_cast<uint32>(ExpectedVerts) || static_cast<int32>(VertexIndex) <= PrevIndex)
				{
					OutDetail = FString::Printf(TEXT("bad_vertex_order record=%u vertex=%u"), R, VertexIndex);
					return false;
				}
				PrevIndex = static_cast<int32>(VertexIndex);
				int32 WeightSum = 0;
				for (int32 K = 0; K < 4; ++K)
				{
					const uint8 Slot = P[4 + K];
					const uint8 Weight = P[8 + K];
					if (Weight > 0 && static_cast<int32>(Slot) >= ExpectedSlots)
					{
						OutDetail = FString::Printf(TEXT("bad_slot record=%u slot=%u"), R, static_cast<uint32>(Slot));
						return false;
					}
					WeightSum += static_cast<int32>(Weight);
				}
				if (WeightSum != 255)
				{
					OutDetail = FString::Printf(TEXT("bad_weight_sum record=%u sum=%d"), R, WeightSum);
					return false;
				}
			}
			for (uint32 R = 0; R < FileNumRecords; ++R)
			{
				const uint8* P = H + WeightOverrideHeaderBytes + static_cast<int32>(R) * WeightOverrideRecordBytes;
				FBoVertex& V = Verts[static_cast<int32>(ReadU32LE(P))];
				for (int32 K = 0; K < 4; ++K)
				{
					V.J[K] = P[4 + K];
					V.W[K] = P[8 + K];
				}
			}
			OutDetail = FString::Printf(TEXT("records=%u path=%s"), FileNumRecords, *Path);
			return true;
		}
'''
LOADER_CALL_ANCHOR = """				if (MissingSlots.Num() > MaxMissingJointSlots)
				{
					Error = FString::Printf(TEXT("leader skeleton missing too many wardrobe joint slots missing=%d max=%d (expected official Bo skeleton)"),
						MissingSlots.Num(), MaxMissingJointSlots);
					return false;
				}
"""
LOADER_CALL_NEW = LOADER_CALL_ANCHOR + r'''				// 可选专属权重覆写：只替换部分顶点关节槽/权重字节（数据文件见 Stage/Characters/BoGarmentFit）。
				{
					bool bWeightOverrideFile = false;
					FString WeightOverrideDetail;
					const bool bWeightOverrideApplied = TryApplyWeightOverride(Verts, N, ThreeBodyWardrobeData::NumJointSlots, bWeightOverrideFile, WeightOverrideDetail);
					if (bWeightOverrideApplied)
					{
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE applied %s"), *WeightOverrideDetail);
					}
					else if (bWeightOverrideFile)
					{
						UE_LOG(LogThreeBody, Warning, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE rejected %s; keeping embedded baseline weights"), *WeightOverrideDetail);
					}
					else
					{
						UE_LOG(LogThreeBody, Log, TEXT("ThreeBodyWardrobe: WEIGHT_OVERRIDE %s; keeping embedded baseline weights"), *WeightOverrideDetail);
					}
				}
'''


def apply_loader_edits(text: str) -> str:
    if "TryApplyWeightOverride" in text:
        raise ValueError("source already contains weight override loader")
    for anchor, repl, name in ((LOADER_INCLUDES, LOADER_INCLUDES_NEW, "includes"),
                               (LOADER_ANCHOR_CONST, LOADER_CONST_NEW, "constants"),
                               (LOADER_CALL_ANCHOR, LOADER_CALL_NEW, "call")):
        if text.count(anchor) != 1:
            raise ValueError(f"loader edit anchor '{name}' count={text.count(anchor)} != 1")
        text = text.replace(anchor, repl)
    return text


def make_patch(a_text: str, b_text: str, rel: str) -> str:
    a = a_text.splitlines(keepends=True)
    b = b_text.splitlines(keepends=True)
    diff = "".join(difflib.unified_diff(a, b, fromfile="a/" + rel, tofile="b/" + rel, n=3))
    if diff and not diff.endswith("\n"):
        diff += "\n"
    return diff


# --------------------------------------------------------------------------- weight override binary
def build_override_bytes(wd: R.WardrobeData, new_j: np.ndarray, new_w: np.ndarray) -> Tuple[bytes, List[int]]:
    changed = [int(i) for i in range(wd.n) if (new_j[i] != wd.joints[i]).any() or (new_w[i] != wd.weights[i]).any()]
    recs = bytearray()
    for i in changed:
        recs += struct.pack(RECORD_FMT, i, *[int(x) for x in new_j[i]], *[int(x) for x in new_w[i]])
    payload = bytes(recs)
    header = struct.pack(HEADER_FMT, MAGIC, WEIGHT_OVERRIDE_VERSION, wd.n, len(wd.joint_names), len(changed), RECORD_BYTES, fnv1a64(payload), 0)
    assert len(header) == HEADER_BYTES == 40 and len(payload) == len(changed) * RECORD_BYTES
    return header + payload, changed


# --------------------------------------------------------------------------- main build
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender", default=str(BLENDER_EXE))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    t_start = time.time()
    blender_exe = pathlib.Path(args.blender)
    if not blender_exe.exists():
        raise SystemExit(f"Blender not found: {blender_exe}")

    for d in ("Baseline/Source/ThreeBody", "Candidate/Source/ThreeBody", "Candidate/WithCompanionFlowSameframe/Source/ThreeBody",
              "Content/Chaoge/Wardrobe/BoGarmentFit", "Patches", "Reports", "Docs", "Backups"):
        (STAGE / d).mkdir(parents=True, exist_ok=True)

    # ---- 1. baseline snapshot (never overwrite existing baseline silently) ----
    baseline_src = STAGE / "Baseline" / TARGET_REL
    cur_src = ROOT / TARGET_REL
    cur_bytes = cur_src.read_bytes()
    if baseline_src.exists():
        base_bytes = baseline_src.read_bytes()
        if base_bytes != cur_bytes:
            raise SystemExit("Baseline snapshot differs from current Source/ThreeBody/ThreeBodyBoWardrobe.inl; refusing to rebuild baseline (another session may have changed it).")
    else:
        baseline_src.write_bytes(cur_bytes)
        base_bytes = cur_bytes
    baseline_data_path = STAGE / "Baseline" / DATA_REL
    if not baseline_data_path.exists():
        baseline_data_path.write_bytes((ROOT / DATA_REL).read_bytes())
    base_text = baseline_src.read_text(encoding="utf-8")
    if "SkinM[S] = InvRefM[B] * Pose[B].ToMatrixWithScale();" not in base_text:
        raise SystemExit("baseline missing BO_FIT_FINAL matrix order")

    control_hashes = {}
    for rel in CONTROL_FILES:
        p = ROOT / rel
        control_hashes[rel] = {"exists": p.exists(), "bytes": p.stat().st_size if p.exists() else 0,
                               "sha256": sha256_file(p) if p.exists() else None}
    baseline_meta = {
        "tool": "BoGarmentFit/build_garment_fit.py",
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "projectRoot": str(ROOT),
        "blender": {"exe": str(blender_exe), "version": subprocess.run([str(blender_exe), "--version"], capture_output=True, text=True).stdout.splitlines()[0]},
        "baselineTarget": {"rel": TARGET_REL, "bytes": len(base_bytes), "sha256": hashlib.sha256(base_bytes).hexdigest()},
        "controlsAtSnapshot": control_hashes,
        "weightDataRel": DATA_REL, "weightDataSha256": sha256_file(ROOT / DATA_REL),
    }
    (STAGE / "Baseline/baseline_hashes.json").write_text(json.dumps(baseline_meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 2. read real assets ----
    body = R.read_bo_body_mesh(ROOT)
    bind = body["bind_skeleton"]
    lod1 = body["lods"][1]
    wd = R.read_wardrobe_data(ROOT)
    poses = R.load_captured_bo_poses(ROOT)
    ranges = load_piece_ranges(ROOT, wd)
    slot_of = {n: i for i, n in enumerate(wd.joint_names)}
    for bn in SOURCE_BONES:
        if bn not in slot_of:
            raise SystemExit(f"source bone {bn} missing from wardrobe slots")
    robe_ids, acc_ids, acc_names = target_vertex_selection(wd, ranges)
    nb = len(robe_ids)
    nslots = len(wd.joint_names)

    # ---- 3. Blender DataTransfer: Bo leg-tube skin weights -> Robe_Body grid ----
    v = lod1.vertices.astype(np.float64)
    tris = lod1.triangles
    tri_v = v[tris]
    # Real Bo body LOD1 leg TUBES (thigh+knee+calf; separate foot/toe shells deliberately excluded so
    # the robe hem never binds to toe/foot roll bones).
    legmask = (tri_v[:, :, 2].min(axis=1) > 8.0) & (tri_v[:, :, 2].max(axis=1) < 85.0) & (np.abs(tri_v[:, :, 0]).max(axis=1) < 32.0)
    leg_tris = tris[legmask]
    used = np.unique(leg_tris)
    remap = {int(g): i for i, g in enumerate(used)}
    src_v = v[used]
    src_t = np.vectorize(remap.get)(leg_tris).astype(np.int32)
    src_w = np.zeros((len(used), len(SOURCE_BONES)), np.float64)
    dropped_max = 0.0
    allowed = set(SOURCE_BONES)
    for i, g in enumerate(used):
        kept = 0.0
        for b, w in lod1.influences[int(g)]:
            bn = bind.names[b]
            if bn in allowed:
                src_w[i, SOURCE_BONES.index(bn)] += float(w)
                kept += float(w)
        dropped_max = max(dropped_max, max(0.0, 1.0 - kept))
        if kept < 1e-9:
            src_w[i, SOURCE_BONES.index("pelvis")] = 1.0
    src_w /= np.maximum(src_w.sum(axis=1, keepdims=True), 1e-12)
    robe_tris = wd.tris[(wd.tris < nb).all(axis=1)]
    work_dir = pathlib.Path(tempfile.mkdtemp(prefix="work_", dir=str(STAGE / "Reports")))
    body_in = work_dir / "body_in.npz"
    robe_in = work_dir / "robe_in.npz"
    raw_out = work_dir / "raw_out.npz"
    np.savez(body_in, verts=src_v, tris=src_t, bone_names=np.array(SOURCE_BONES), weights=src_w.astype(np.float32))
    np.savez(robe_in, verts=wd.pos[:nb], tris=robe_tris, slot_names=np.array(wd.joint_names))
    cmd = [str(blender_exe), "-b", "--factory-startup", "--python", str(HERE / "blender_transfer.py"), "--",
           str(body_in), str(robe_in), str(raw_out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not raw_out.exists():
        raise SystemExit(f"Blender transfer failed rc={proc.returncode}\nSTDOUT:\n{proc.stdout[-2000:]}\nSTDERR:\n{proc.stderr[-2000:]}")
    raw_npz = np.load(raw_out, allow_pickle=False)
    raw5 = raw_npz["raw"].astype(np.float64)
    raw_names = [str(x) for x in raw_npz["bone_names"]]
    if raw5.shape != (nb, len(SOURCE_BONES)) or raw_names != SOURCE_BONES or int(raw_npz["unassigned"]) != 0:
        raise SystemExit("Blender transfer output invalid")
    transfer_elapsed = float(raw_npz["elapsed_s"])

    # ---- 4. deterministic post-process ----
    raw_dense = np.zeros((nb, nslots), np.float64)
    for k, nm in enumerate(SOURCE_BONES):
        raw_dense[:, slot_of[nm]] = raw5[:, k]
    raw_dense /= np.maximum(raw_dense.sum(axis=1, keepdims=True), 1e-12)
    # 4a. grid smoothing (29x72, cyclic theta, clamped rows)
    grid = raw_dense.reshape(ROBE_ROWS, ROBE_COLS, nslots).copy()
    for _ in range(SMOOTH_ITERS):
        nb_avg = 0.25 * (np.roll(grid, 1, axis=1) + np.roll(grid, -1, axis=1) +
                         np.concatenate([grid[:1], grid[:-1]], axis=0) +
                         np.concatenate([grid[1:], grid[-1:]], axis=0))
        grid = (1.0 - SMOOTH_ALPHA) * grid + SMOOTH_ALPHA * nb_avg
        grid /= np.maximum(grid.sum(axis=2, keepdims=True), 1e-12)
    smooth_dense = grid.reshape(nb, nslots)
    # 4b. waist blend back to original embedded weights (full transfer z<=84, original z>=100)
    orig_robe = orig_dense_for(wd, robe_ids, nslots)
    zr = wd.pos[robe_ids, 2]
    t_blend = np.array([smoothstep((z - WAIST_Z_LO_CM) / (WAIST_Z_HI_CM - WAIST_Z_LO_CM)) for z in zr], np.float64)
    grid_final = (1.0 - t_blend[:, None]) * smooth_dense + t_blend[:, None] * orig_robe
    grid_final /= np.maximum(grid_final.sum(axis=1, keepdims=True), 1e-12)
    # 4c. accessories (hem frays, skirt patches + stitches) follow nearest point on the deformed robe grid
    acc_dense = np.zeros((len(acc_ids), nslots), np.float64)
    if len(acc_ids):
        acc_interp = interp_surface_weights(wd.pos[acc_ids], wd.pos[:nb], robe_tris, grid_final)
        orig_acc = orig_dense_for(wd, acc_ids, nslots)
        za = wd.pos[acc_ids, 2]
        ta = np.array([smoothstep((z - WAIST_Z_LO_CM) / (WAIST_Z_HI_CM - WAIST_Z_LO_CM)) for z in za], np.float64)
        acc_dense = (1.0 - ta[:, None]) * acc_interp + ta[:, None] * orig_acc
        acc_dense /= np.maximum(acc_dense.sum(axis=1, keepdims=True), 1e-12)
    # 4d. quantize top-4 / 255; keep original bytes untouched above z>=100 (t==1)
    new_j = wd.joints.copy()
    new_w = wd.weights.copy()
    for ids, dense in ((robe_ids, grid_final), (acc_ids, acc_dense)):
        if len(ids) == 0:
            continue
        qj, qw = quantize_top4(dense)
        for row, gi in enumerate(ids):
            z = float(wd.pos[gi, 2])
            if z >= WAIST_Z_HI_CM - 1e-9:
                continue  # keep original bytes exactly
            if (qj[row] != wd.joints[gi]).any() or (qw[row] != wd.weights[gi]).any():
                new_j[gi] = qj[row]
                new_w[gi] = qw[row]
    changed_mask = (new_j != wd.joints).any(axis=1) | (new_w != wd.weights).any(axis=1)
    changed = np.where(changed_mask)[0]
    allowed_change = np.zeros(wd.n, bool)
    allowed_change[robe_ids] = True
    allowed_change[acc_ids] = True
    if not allowed_change[changed].all():
        raise SystemExit("internal error: changed vertex outside robe target pieces")
    if wd.pos[changed, 2].max() >= WAIST_Z_HI_CM:
        raise SystemExit("internal error: changed vertex above waist blend bound")
    if (new_w.astype(np.int32).sum(axis=1) != 255).any():
        raise SystemExit("internal error: weight sum != 255 after override")
    if (new_w[:, 0] == 0).any():
        raise SystemExit("internal error: zero primary weight")

    # ---- 5. emit data file + stats ----
    data_bytes, changed_list = build_override_bytes(wd, new_j, new_w)
    data_path = STAGE / "Content/Chaoge/Wardrobe/BoGarmentFit" / BIN_NAME
    data_path.write_bytes(data_bytes)
    manifest = {
        "format": "BOGFIT01", "headerBytes": HEADER_BYTES, "recordBytes": RECORD_BYTES,
        "version": WEIGHT_OVERRIDE_VERSION, "numVerts": wd.n, "numTris": wd.nt, "numJointSlots": nslots,
        "numRecords": len(changed_list), "reserved": 0,
        "recordLayout": "u32 vertexIndex LE; u8 joints[4]; u8 weights[4] (sum=255); records sorted ascending",
        "payloadFnv1a64": fnv1a64(data_bytes[HEADER_BYTES:]),
        "fileBytes": len(data_bytes), "fileSha256": hashlib.sha256(data_bytes).hexdigest(),
        "changedVertexCount": len(changed_list), "changedVertexMin": min(changed_list), "changedVertexMax": max(changed_list),
        "changedMaxZcm": float(wd.pos[changed, 2].max()),
        "sourceVertexDataSha256": hashlib.sha256(wd.raw_vertex_bytes).hexdigest(),
        "sourceIndexDataSha256": hashlib.sha256(wd.raw_index_bytes).hexdigest(),
    }
    (STAGE / "Reports/weight_override_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # weight statistics before/after
    names = wd.joint_names
    def usage(arr_j, arr_w, mask):
        c: Dict[str, float] = {}
        ids = np.where(mask)[0]
        for k in range(4):
            for s in np.unique(arr_j[ids, k]):
                c[names[int(s)]] = c.get(names[int(s)], 0.0) + float(arr_w[ids][arr_j[ids, k] == s, k].sum())
        tot = sum(c.values()) or 1.0
        return {k: round(v / tot * 100.0, 2) for k, v in sorted(c.items(), key=lambda kv: -kv[1])[:12]}
    stats = {}
    for label, js, ws in (("baseline", wd.joints, wd.weights), ("fixed", new_j, new_w)):
        st = {}
        for z0, z1, nm in ((0, 40, "hem_z_lt_40"), (40, 60, "knee_zone_40_60"), (60, 84, "thigh_zone_60_84"), (84, 100, "waist_zone_84_100")):
            m = np.zeros(wd.n, bool); m[robe_ids] = (wd.pos[robe_ids, 2] >= z0) & (wd.pos[robe_ids, 2] < z1)
            st[nm] = {"verts": int(m.sum()), "joint_usage_pct": usage(js, ws, m)}
        # same-side follow rate for left/right leg zones (z<84): weight on *_l for x>0 / *_r for x<0
        m = np.zeros(wd.n, bool); m[robe_ids] = wd.pos[robe_ids, 2] < 84.0
        ids = np.where(m)[0]
        right = wd.pos[ids, 0] > 8.0; left = wd.pos[ids, 0] < -8.0
        def leg_share(js_, ws_, side_ids, suffixes):
            if len(side_ids) == 0:
                return 0.0
            tot = 0.0; leg = 0.0
            for gi in side_ids:
                for k in range(4):
                    w = ws_[gi, k] / 255.0
                    tot += w
                    if names[int(js_[gi, k])].endswith(suffixes):
                        leg += w
            return leg / tot if tot > 0 else 0.0
        st["side_follow_left_leg_share_x_gt_8"] = round(leg_share(js, ws, ids[right], "_l"), 4)
        st["side_follow_right_leg_share_x_lt_-8"] = round(leg_share(js, ws, ids[left], "_r"), 4)
        st["center_verts_abs_x_le_8"] = int((np.abs(wd.pos[ids, 0]) <= 8.0).sum())
        stats[label] = st

    # ---- 6. candidates + patches ----
    cand_standalone = apply_loader_edits(base_text)
    (STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl").write_text(cand_standalone, encoding="utf-8", newline="\n")
    patch01 = make_patch(base_text, cand_standalone, TARGET_REL)
    (STAGE / "Patches/01_ThreeBodyBoWardrobe.weight_override.patch").write_text(patch01, encoding="utf-8", newline="\n")

    cf_cand_path = ROOT / "Stage/Animation/CompanionFlow/Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"
    cf_text = cf_cand_path.read_text(encoding="utf-8")
    cand_merged = apply_loader_edits(cf_text)
    (STAGE / "Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl").write_text(cand_merged, encoding="utf-8", newline="\n")
    patch02 = make_patch(cf_text, cand_merged, TARGET_REL)
    (STAGE / "Patches/02_ThreeBodyBoWardrobe.weight_override_on_CompanionFlow_sameframe.patch").write_text(patch02, encoding="utf-8", newline="\n")
    (STAGE / "Patches/README.txt").write_text(
        "01_...weight_override.patch: applies to baseline Source/ThreeBody/ThreeBodyBoWardrobe.inl (BO_FIT_FINAL state).\n"
        "02_...on_CompanionFlow_sameframe.patch: applies on top of Stage/Animation/CompanionFlow's 02_ThreeBodyBoWardrobe.sameframe.patch candidate\n"
        "  (CompanionFlow must be installed first, or let install_bo_garmentfit.py auto-detect the current file hash).\n"
        "installer supports both states and installs the matching candidate byte-for-byte.\n", encoding="utf-8")

    build_report = {
        "tool": "BoGarmentFit/build_garment_fit.py", "builtAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsedSeconds": round(time.time() - t_start, 2),
        "projectRoot": str(ROOT),
        "baseline": baseline_meta["baselineTarget"],
        "assets": {
            "bodyMesh": body["path"], "bodyLOD0Verts": len(body["lods"][0].vertices), "bodyLOD0Tris": len(body["lods"][0].triangles),
            "bodyLOD1Verts": len(body["lods"][1].vertices), "bodyLOD1Tris": len(body["lods"][1].triangles),
            "bindPelvis": bind.comp_t[bind.name_to_idx["pelvis"]].round(4).tolist(),
            "bindHeadZ": float(bind.comp_t[bind.name_to_idx["head"]][2]),
            "wardrobeVerts": wd.n, "wardrobeTris": wd.nt, "jointSlots": nslots,
            "bodyAssetSha256": sha256_file(pathlib.Path(body["path"])),
        },
        "blenderTransfer": {
            "exe": str(blender_exe), "sourceBones": SOURCE_BONES, "sourceVerts": len(used), "sourceTris": len(leg_tris),
            "sourceDroppedWeightMax": round(dropped_max, 6),
            "targetVerts": nb, "targetTris": len(robe_tris), "vertMapping": str(raw_npz["vert_mapping"]),
            "unassigned": int(raw_npz["unassigned"]), "elapsedSeconds": transfer_elapsed,
            "blenderVersion": baseline_meta["blender"]["version"],
        },
        "postprocess": {
            "smoothIters": SMOOTH_ITERS, "smoothAlpha": SMOOTH_ALPHA, "waistZLoCm": WAIST_Z_LO_CM, "waistZHiCm": WAIST_Z_HI_CM,
            "robePieces": ["Robe_Body"] + acc_names, "changedVertices": len(changed_list),
            "changedRobeBody": int(sum(1 for i in changed_list if i < nb)),
            "changedAccessories": int(sum(1 for i in changed_list if i >= nb)),
            "changedMaxZcm": manifest["changedMaxZcm"], "maxTop4WeightsPerVertex": 4,
        },
        "weightStats": stats,
        "overrideFile": {"stageRel": str(data_path.relative_to(STAGE)).replace("\\", "/"), "targetRel": CONTENT_REL, **manifest},
        "candidates": {
            "standaloneSha256": sha256_file(STAGE / "Candidate/Source/ThreeBody/ThreeBodyBoWardrobe.inl"),
            "withCompanionFlowSha256": sha256_file(STAGE / "Candidate/WithCompanionFlowSameframe/Source/ThreeBody/ThreeBodyBoWardrobe.inl"),
            "patch01Sha256": sha256_file(STAGE / "Patches/01_ThreeBodyBoWardrobe.weight_override.patch"),
            "patch02Sha256": sha256_file(STAGE / "Patches/02_ThreeBodyBoWardrobe.weight_override_on_CompanionFlow_sameframe.patch"),
        },
    }
    (STAGE / "Reports/build_report.json").write_text(json.dumps(build_report, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(work_dir, ignore_errors=True)
    if not args.quiet:
        print("BUILD_OK changedVerts=%d (robeBody=%d, accessories=%d) maxZ=%.1f overrideBytes=%d records=%d" % (
            len(changed_list), build_report["postprocess"]["changedRobeBody"], build_report["postprocess"]["changedAccessories"],
            manifest["changedMaxZcm"], len(data_bytes), len(changed_list)))
        print("weightStats fixed:", json.dumps(stats["fixed"], ensure_ascii=False))
        print("weightStats baseline:", json.dumps(stats["baseline"], ensure_ascii=False))
        print("override:", data_path)
        print("patch01:", STAGE / "Patches/01_ThreeBodyBoWardrobe.weight_override.patch", "bytes", len(patch01))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
