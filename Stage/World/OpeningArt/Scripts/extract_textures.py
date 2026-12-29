#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline extraction of original Megascans source textures for OpeningArt.

Reads the original scan .uasset files in Stage/Fab/DarkRuinsSample (read-only),
decodes the embedded FEditorBulkData source image (RGBA16F / BGRA8 / JPEG),
downsamples by integer box filtering and writes 8-bit PNG source textures into
Stage/World/OpeningArt/SourceAssets/Textures.

No procedural texture is generated: every output pixel comes from the original
scan imagery. Details:
  * linear RGBA16F albedo -> linear box filter -> sRGB PNG (8-bit)
  * RGBA16F normal (encoded tangent normal) -> decode vector -> vector box
    filter -> normalize -> re-encode -> linear PNG
  * JPEG DpR -> G channel (roughness, DpR = Displacement(R) + Roughness(G))
  * BGRA8 (TSCF_UEDELTA container but raw payload is plain BGRA8) -> RGB PNG
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import struct
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import uasset_lite as ul
import uasset_payload as up

ROOT = HERE.parents[3]  # E:\Projects\ThreeBody
MS3D = ROOT / "Stage" / "Fab" / "DarkRuinsSample" / "Content" / "MS" / "3D"
OUT_DIR = HERE.parent / "SourceAssets" / "Textures"
REPORT_PATH = HERE.parent / "Evidence" / "texture_source_report.json"


def _fname_value(pkg: Dict[str, Any], prop: Dict[str, Any]) -> str:
    v = prop["value"]
    if len(v) < 4:
        return ""
    idx = struct.unpack_from("<i", v, 0)[0]
    if 0 <= idx < len(pkg["names"]):
        return pkg["names"][idx]
    return "<idx:%d>" % idx


def read_texture_asset(path: pathlib.Path) -> Dict[str, Any]:
    data = path.read_bytes()
    pkg = ul.parse_package(path)
    tex_exp = None
    for e in pkg["exports"]:
        if ul.export_class(pkg, e) == "Texture2D":
            tex_exp = e
            break
    if tex_exp is None:
        raise RuntimeError("no Texture2D export in %s" % path)
    props, _ = ul.read_export_props(pkg, tex_exp)
    pd = {p["name"]: p for p in props}
    src_prop = pd.get("Source")
    if src_prop is None:
        raise RuntimeError("no Source property in %s" % path)
    src_props, _ = ul.read_props(src_prop["value"], pkg["names"], 0, len(src_prop["value"]), pkg["ue5"])
    sp = {p["name"]: p for p in src_props}

    def si(name: str) -> int:
        return struct.unpack_from("<i", sp[name]["value"], 0)[0]

    source = {
        "size_x": si("SizeX"),
        "size_y": si("SizeY"),
        "num_slices": si("NumSlices") if "NumSlices" in sp else 1,
        "format": _fname_value(pkg, sp["Format"]),
        "compression_format": _fname_value(pkg, sp["CompressionFormat"]) if "CompressionFormat" in sp else "TSCF_None",
        "source_id": sp["Id"]["value"].hex(),
    }
    trailer = up.parse_package_trailer(data)
    if len(trailer["entries"]) != 1:
        raise RuntimeError("expected one texture payload in %s, found %d" % (path, len(trailer["entries"])))
    ent = trailer["entries"][0]
    raw, binfo = up.decompress_buffer(data, ent["data_offset"])
    adjustments = {}
    for k in ("AdjustBrightness", "AdjustBrightnessCurve", "AdjustSaturation", "MaxTextureSize", "VirtualTextureStreaming"):
        if k in pd:
            val = ul.decode_simple_value(pd[k])
            adjustments[k] = val
    return {
        "path": str(path),
        "source": source,
        "raw": raw,
        "payload_method": binfo["method"],
        "payload_raw": binfo["total_raw_size"],
        "payload_compressed": binfo["total_compressed_size"],
        "adjustments": adjustments,
    }


def _srgb_encode(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1.0 / 2.4) - 0.055)


def _box_down(x: np.ndarray, dst_w: int, dst_h: int) -> np.ndarray:
    """Area/box downsample a float32 (H,W[,C]) array, or PIL bicubic if non-integer."""
    h, w = x.shape[:2]
    if (w, h) == (dst_w, dst_h):
        return x
    if w % dst_w == 0 and h % dst_h == 0:
        fx, fy = w // dst_w, h // dst_h
        if x.ndim == 2:
            return x.reshape(dst_h, fy, dst_w, fx).mean(axis=(1, 3), dtype=np.float32)
        return x.reshape(dst_h, fy, dst_w, fx, x.shape[2]).mean(axis=(1, 3), dtype=np.float32)
    # fallback: per-channel float resize with Lanczos
    channels = [x] if x.ndim == 2 else [x[..., c] for c in range(x.shape[2])]
    outs = []
    for ch in channels:
        im = Image.fromarray(np.asarray(ch, dtype=np.float32), mode="F")
        im = im.resize((dst_w, dst_h), Image.Resampling.LANCZOS)
        outs.append(np.asarray(im, dtype=np.float32))
    return outs[0] if x.ndim == 2 else np.stack(outs, axis=-1)


def _half_rgba(raw: bytes, w: int, h: int) -> np.ndarray:
    a = np.frombuffer(raw, dtype="<f2").astype(np.float32)
    if a.size != w * h * 4:
        raise RuntimeError("RGBA16F size mismatch: %d vs %d" % (a.size, w * h * 4))
    a = a.reshape(h, w, 4)
    a[~np.isfinite(a)] = 0.0
    return a


def decode_diffuse(asset: Dict[str, Any], dst_size: int) -> Tuple[np.ndarray, Dict[str, Any]]:
    src = asset["source"]
    w, h = src["size_x"], src["size_y"]
    raw = asset["raw"]
    meta: Dict[str, Any] = {"mode": "unknown"}
    if src["compression_format"] == "TSCF_JPEG":
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im = im.resize((dst_size, dst_size), Image.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.uint8)
        meta = {"mode": "jpeg_srgb", "stats_mean": arr.mean(axis=(0, 1)).round(2).tolist()}
        return arr, meta
    if src["format"] == "TSF_RGBA16F":
        a = _half_rgba(raw, w, h)[..., :3]
        a = np.clip(a, 0.0, 1.0)
        a = _box_down(a, dst_size, dst_size) if dst_size != w else a
        srgb = _srgb_encode(a)
        arr = np.clip(srgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
        meta = {"mode": "rgba16f_linear_to_srgb_box", "linear_mean": a.mean(axis=(0, 1)).round(4).tolist(),
                "stats_mean": arr.mean(axis=(0, 1)).round(2).tolist()}
        return arr, meta
    if src["format"] == "TSF_BGRA8":
        a = np.frombuffer(raw, dtype=np.uint8)
        if a.size != w * h * 4:
            raise RuntimeError("BGRA8 size mismatch")
        a = a.reshape(h, w, 4)
        rgb = a[..., [2, 1, 0]].astype(np.float32) / 255.0  # BGR(A) -> linear light? raw is sRGB 8-bit
        rgb = _box_down(rgb, dst_size, dst_size) if dst_size != w else rgb
        arr = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
        meta = {"mode": "bgra8_to_rgb_box", "stats_mean": arr.mean(axis=(0, 1)).round(2).tolist()}
        return arr, meta
    raise RuntimeError("unsupported diffuse format %s / %s" % (src["format"], src["compression_format"]))


def decode_normal(asset: Dict[str, Any], dst_size: int) -> Tuple[np.ndarray, Dict[str, Any]]:
    src = asset["source"]
    w, h = src["size_x"], src["size_y"]
    raw = asset["raw"]
    if src["format"] != "TSF_RGBA16F":
        # JPEG/BGRA8 normal fallback (not used by current selection)
        im = Image.open(io.BytesIO(raw)).convert("RGB").resize((dst_size, dst_size), Image.Resampling.LANCZOS)
        return np.asarray(im, dtype=np.uint8), {"mode": "srgb8_normal_lanczos"}
    a = _half_rgba(raw, w, h)[..., :3]
    vec = np.clip(a * 2.0 - 1.0, -1.2, 1.2)
    if dst_size != w:
        vec = _box_down(vec, dst_size, dst_size)
    length = np.sqrt(np.maximum(1.0e-12, (vec * vec).sum(axis=-1, keepdims=True)))
    vec = vec / length
    enc = np.clip(vec * 0.5 + 0.5, 0.0, 1.0)
    arr = np.clip(enc * 255.0 + 0.5, 0, 255).astype(np.uint8)
    meta = {
        "mode": "rgba16f_normal_vector_box_normalize",
        "vector_mean": vec.mean(axis=(0, 1)).round(4).tolist(),
        "z_mean": round(float(vec[..., 2].mean()), 4),
        "stats_mean": arr.mean(axis=(0, 1)).round(2).tolist(),
    }
    return arr, meta


def decode_roughness_from_jpeg_dpr(asset: Dict[str, Any], dst_size: int) -> Tuple[np.ndarray, Dict[str, Any]]:
    raw = asset["raw"]
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.size != (dst_size, dst_size):
        im = im.resize((dst_size, dst_size), Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.uint8)
    g = arr[..., 1]  # G = roughness
    meta = {"mode": "dpr_jpeg_G_channel", "g_min": int(g.min()), "g_max": int(g.max()),
            "g_mean": round(float(g.mean()), 2)}
    return g, meta


def decode_art_roughness(asset: Dict[str, Any], dst_size: int) -> Tuple[np.ndarray, Dict[str, Any]]:
    src = asset["source"]
    w, h = src["size_x"], src["size_y"]
    if src["format"] != "TSF_RGBA16F":
        raise RuntimeError("unexpected ART format")
    a = _half_rgba(asset["raw"], w, h)[..., :3]
    # G channel is the continuous roughness-like channel (0.27..1.19); R is sparse mask (mean 0.05)
    g = np.clip(a[..., 1], 0.0, 1.0)
    del a
    g = _box_down(g, dst_size, dst_size) if dst_size != w else g
    arr = np.clip(g * 255.0 + 0.5, 0, 255).astype(np.uint8)
    meta = {"mode": "art_rgba16f_G_channel", "stats_mean": round(float(arr.mean()), 2)}
    return arr, meta


SPECS: List[Dict[str, Any]] = [
    {"out": "T_OpeningArt_Crate_D", "dir": "Old_Wooden_Crate_vkgrchzga", "file": "T_Old_Wooden_Crate_vkgrchzga_D.uasset", "kind": "D", "size": 2048},
    {"out": "T_OpeningArt_Crate_N", "dir": "Old_Wooden_Crate_vkgrchzga", "file": "T_Old_Wooden_Crate_vkgrchzga_N.uasset", "kind": "N", "size": 2048},
    {"out": "T_OpeningArt_DeadTreeA_D", "dir": "Dead_Tree_qlEtl", "file": "T_Dead_Tree_qlEtl_D.uasset", "kind": "D", "size": 2048},
    {"out": "T_OpeningArt_DeadTreeA_N", "dir": "Dead_Tree_qlEtl", "file": "T_Dead_Tree_qlEtl_N.uasset", "kind": "N", "size": 2048},
    {"out": "T_OpeningArt_DeadTreeA_R", "dir": "Dead_Tree_qlEtl", "file": "T_DeadTree_qlEtl_DpR.uasset", "kind": "R_DPR", "size": 1024},
    {"out": "T_OpeningArt_DeadTreeB_D", "dir": "Dead_Tree_rlthg", "file": "T_Dead_Tree_rlthg_D.uasset", "kind": "D", "size": 2048},
    {"out": "T_OpeningArt_DeadTreeB_N", "dir": "Dead_Tree_rlthg", "file": "T_Dead_Tree_rlthg_N.uasset", "kind": "N", "size": 2048},
    {"out": "T_OpeningArt_DeadTreeB_R", "dir": "Dead_Tree_rlthg", "file": "T_DeadTree_rlthg_DpR.uasset", "kind": "R_DPR", "size": 1024},
    {"out": "T_OpeningArt_BranchA_D", "dir": "Tree_Branch_pcsvQ", "file": "T_Tree_Branch_pcsvQ_D.uasset", "kind": "D", "size": 2048},
    {"out": "T_OpeningArt_BranchA_N", "dir": "Tree_Branch_pcsvQ", "file": "T_Tree_Branch_pcsvQ_N.uasset", "kind": "N", "size": 2048},
    {"out": "T_OpeningArt_BranchA_R", "dir": "Tree_Branch_pcsvQ", "file": "T_TreeBranch_pcsvQ_DpR.uasset", "kind": "R_DPR", "size": 1024},
    {"out": "T_OpeningArt_BranchB_D", "dir": "Tree_Branch_pbbau", "file": "T_Tree_Branch_pbbau_D.uasset", "kind": "D", "size": 1024},
    {"out": "T_OpeningArt_BranchB_N", "dir": "Tree_Branch_pbbau", "file": "T_Tree_Branch_pbbau_N.uasset", "kind": "N", "size": 1024},
    {"out": "T_OpeningArt_BranchB_R", "dir": "Tree_Branch_pbbau", "file": "T_TreeBranch_pbbau_DpR.uasset", "kind": "R_DPR", "size": 512},
    {"out": "T_OpeningArt_Grass_D", "dir": "Dry_Grass_tbbqejqr", "file": "T_Dry_Grass_tbbqejqr_D.uasset", "kind": "D", "size": 1024},
    {"out": "T_OpeningArt_Grass_N", "dir": "Dry_Grass_tbbqejqr", "file": "T_Dry_Grass_tbbqejqr_N.uasset", "kind": "N", "size": 1024},
    {"out": "T_OpeningArt_Grass_R", "dir": "Dry_Grass_tbbqejqr", "file": "T_DryGrass_tbbqejqr_ART.uasset", "kind": "R_ART", "size": 512},
]


def process(spec: Dict[str, Any], out_dir: pathlib.Path) -> Dict[str, Any]:
    t0 = time.time()
    src_path = MS3D / spec["dir"] / spec["file"]
    asset = read_texture_asset(src_path)
    kind = spec["kind"]
    size = int(spec["size"])
    if kind == "D":
        arr, meta = decode_diffuse(asset, size)
        mode = "RGB"
    elif kind == "N":
        arr, meta = decode_normal(asset, size)
        mode = "RGB"
    elif kind == "R_DPR":
        arr, meta = decode_roughness_from_jpeg_dpr(asset, size)
        mode = "L"
    elif kind == "R_ART":
        arr, meta = decode_art_roughness(asset, size)
        mode = "L"
    else:
        raise ValueError(kind)
    out_path = out_dir / (spec["out"] + ".png")
    Image.fromarray(arr, mode=mode).save(out_path, format="PNG", optimize=False, compress_level=6)
    data = out_path.read_bytes()
    src = asset["source"]
    return {
        "out": spec["out"],
        "file": "SourceAssets/Textures/" + out_path.name,
        "kind": kind,
        "source_asset": "Stage/Fab/DarkRuinsSample/Content/MS/3D/%s/%s" % (spec["dir"], spec["file"]),
        "source_size": [src["size_x"], src["size_y"]],
        "source_format": src["format"],
        "source_compression": src["compression_format"],
        "source_payload_method": asset["payload_method"],
        "source_payload_raw": asset["payload_raw"],
        "source_payload_compressed": asset["payload_compressed"],
        "output_size": [size, size],
        "output_mode": mode,
        "decode": meta,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "elapsed_s": round(time.time() - t0, 2),
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    report = []
    total = 0
    for spec in SPECS:
        if only and spec["out"] not in only:
            continue
        print("[extract]", spec["out"], "...", flush=True)
        r = process(spec, OUT_DIR)
        report.append(r)
        total += r["bytes"]
        print("   ->", r["output_size"], r["output_mode"], "%.2f MiB" % (r["bytes"] / 1048576.0),
              r["decode"].get("mode"), "%.1fs" % r["elapsed_s"], flush=True)
        del r  # release before next large texture
    # Derived roughness for the crate (source material derives roughness from albedo):
    # 1K grayscale PNG from the downsampled 2K Crate_D luminance.
    crate_d = OUT_DIR / "T_OpeningArt_Crate_D.png"
    if crate_d.is_file():
        im = Image.open(crate_d).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
        luma = np.asarray(im, dtype=np.float32) / 255.0
        luma = luma[..., 0] * 0.2126 + luma[..., 1] * 0.7152 + luma[..., 2] * 0.0722
        rough = np.clip(0.95 - 0.20 * luma, 0.70, 0.97)
        arr = np.clip(rough * 255.0 + 0.5, 0, 255).astype(np.uint8)
        out_path = OUT_DIR / "T_OpeningArt_Crate_R.png"
        Image.fromarray(arr, mode="L").save(out_path, format="PNG", optimize=False, compress_level=6)
        data = out_path.read_bytes()
        r = {
            "out": "T_OpeningArt_Crate_R",
            "file": "SourceAssets/Textures/" + out_path.name,
            "kind": "R_DERIVED",
            "source_asset": "derived from T_OpeningArt_Crate_D.png luminance (original scan albedo)",
            "source_size": [2048, 2048],
            "source_format": "sRGB albedo luminance",
            "source_compression": "n/a",
            "source_payload_method": "n/a",
            "source_payload_raw": 0,
            "source_payload_compressed": 0,
            "output_size": [1024, 1024],
            "output_mode": "L",
            "decode": {"mode": "albedo_luma_derived_roughness", "formula": "clamp(0.95 - 0.20*luma, 0.70, 0.97)",
                       "stats_mean": round(float(arr.mean()), 2)},
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "elapsed_s": 0.0,
            "derived_from": "T_OpeningArt_Crate_D.png",
        }
        report.append(r)
        print("   [derived] T_OpeningArt_Crate_R 1024 L %.2f MiB" % (len(data) / 1048576.0), flush=True)

    # merge with previous report for partial runs
    prev = {}
    if REPORT_PATH.is_file():
        try:
            old = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
            for it in old.get("textures", []):
                prev[it["out"]] = it
        except Exception:
            prev = {}
    for r in report:
        prev[r["out"]] = r
    order = [s["out"] for s in SPECS] + ["T_OpeningArt_Crate_R"]
    merged = [prev[k] for k in order if k in prev and (OUT_DIR / (k + ".png")).is_file()]
    payload = {
        "schema": 1,
        "stage": "OpeningArt",
        "generator": "Scripts/extract_textures.py",
        "note": "Outputs are downsampled from original scan source payloads; no procedural texture or geometry.",
        "textures": merged,
        "total_bytes": sum(t["bytes"] for t in merged),
    }
    REPORT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("done: %d textures, %.2f MiB" % (len(merged), payload["total_bytes"] / 1048576.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
