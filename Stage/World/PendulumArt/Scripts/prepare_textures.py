#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Collect final deliverable textures into Stage/World/PendulumArt/Assets/Textures and
write Evidence/texture_manifest.json (names, dims, sha256, source, license, use).

All sources are CC0 (ambientCG / ASSETMCP local ambientCG mirror) or Quixel
Megascans textures extracted read-only from the already-ingested
Stage/Fab/DarkRuinsSample scan payloads. No generated imagery.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import shutil

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
SRC_Q = STAGE / "SourceAssets" / "Quixel" / "Textures"
SRC_A = STAGE / "SourceAssets" / "ambientCG"
OUT = STAGE / "Assets" / "Textures"
REPORT = STAGE / "Evidence" / "texture_manifest.json"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


MAPS = [
    # dst, src, provider, asset, license, role, srgb, normal_convention, source_page
    ("T_Pendulum_Stone_D.jpg", SRC_A / "Rock061" / "Rock061_2K-JPG_Color.jpg", "ambientCG", "Rock061", "CC0 1.0", "BaseColor", True, "-", "https://ambientcg.com/a/Rock061"),
    ("T_Pendulum_Stone_N.jpg", SRC_A / "Rock061" / "Rock061_2K-JPG_NormalDX.jpg", "ambientCG", "Rock061", "CC0 1.0", "Normal", False, "DX", "https://ambientcg.com/a/Rock061"),
    ("T_Pendulum_Stone_R.jpg", SRC_A / "Rock061" / "Rock061_2K-JPG_Roughness.jpg", "ambientCG", "Rock061", "CC0 1.0", "Roughness", False, "-", "https://ambientcg.com/a/Rock061"),
    ("T_Pendulum_Bob_D.png", SRC_Q / "T_Pendulum_Bob_D.png", "Quixel Megascans (DarkRuinsSample)", "Beach_Boulder_ukopeijs", "Fab/Quixel Megascans EULA (pre-ingested)", "BaseColor", True, "-", "https://www.fab.com/sellers/Quixel%20Megascans"),
    ("T_Pendulum_Bob_N.png", SRC_Q / "T_Pendulum_Bob_N.png", "Quixel Megascans (DarkRuinsSample)", "Beach_Boulder_ukopeijs", "Fab/Quixel Megascans EULA (pre-ingested)", "Normal", False, "DX", "https://www.fab.com/sellers/Quixel%20Megascans"),
    ("T_Pendulum_Bob_R.png", SRC_Q / "T_Pendulum_Bob_R.png", "Quixel Megascans (DarkRuinsSample)", "Beach_Boulder_ukopeijs", "Fab/Quixel Megascans EULA (pre-ingested)", "Roughness", False, "-", "https://www.fab.com/sellers/Quixel%20Megascans"),
    ("T_Pendulum_RopeCoil_D.png", SRC_Q / "T_Pendulum_RopeCoil_D.png", "Quixel Megascans (DarkRuinsSample)", "Rope_Coil_vcsoddfs", "Fab/Quixel Megascans EULA (pre-ingested); Fab listing 8ec7aab4-8be8-442e-95ab-840a8fa32932 free", "BaseColor", True, "-", "https://www.fab.com/listings/8ec7aab4-8be8-442e-95ab-840a8fa32932"),
    ("T_Pendulum_RopeCoil_N.png", SRC_Q / "T_Pendulum_RopeCoil_N.png", "Quixel Megascans (DarkRuinsSample)", "Rope_Coil_vcsoddfs", "Fab/Quixel Megascans EULA (pre-ingested); Fab listing 8ec7aab4-8be8-442e-95ab-840a8fa32932 free", "Normal", False, "DX", "https://www.fab.com/listings/8ec7aab4-8be8-442e-95ab-840a8fa32932"),
    ("T_Pendulum_Rope_D.jpg", SRC_A / "Rope003" / "Rope003_2K-JPG_Color.jpg", "ambientCG", "Rope003", "CC0 1.0", "BaseColor", True, "-", "https://ambientcg.com/a/Rope003"),
    ("T_Pendulum_Rope_N.jpg", SRC_A / "Rope003" / "Rope003_2K-JPG_NormalDX.jpg", "ambientCG", "Rope003", "CC0 1.0", "Normal", False, "DX", "https://ambientcg.com/a/Rope003"),
    ("T_Pendulum_Rope_R.jpg", SRC_A / "Rope003" / "Rope003_2K-JPG_Roughness.jpg", "ambientCG", "Rope003", "CC0 1.0", "Roughness", False, "-", "https://ambientcg.com/a/Rope003"),
    ("T_Pendulum_Wood_D.jpg", SRC_A / "Wood051" / "Wood051_2K-JPG_Color.jpg", "ambientCG (mirrored in ASSETMCP library at 1K)", "Wood051", "CC0 1.0", "BaseColor", True, "-", "https://ambientcg.com/a/Wood051"),
    ("T_Pendulum_Wood_N.jpg", SRC_A / "Wood051" / "Wood051_2K-JPG_NormalDX.jpg", "ambientCG (mirrored in ASSETMCP library at 1K)", "Wood051", "CC0 1.0", "Normal", False, "DX", "https://ambientcg.com/a/Wood051"),
    ("T_Pendulum_Wood_R.jpg", SRC_A / "Wood051" / "Wood051_2K-JPG_Roughness.jpg", "ambientCG (mirrored in ASSETMCP library at 1K)", "Wood051", "CC0 1.0", "Roughness", False, "-", "https://ambientcg.com/a/Wood051"),
    ("T_Pendulum_Iron_D.jpg", SRC_A / "Metal041B" / "Metal041B_2K-JPG_Color.jpg", "ambientCG", "Metal041B", "CC0 1.0", "BaseColor", True, "-", "https://ambientcg.com/a/Metal041B"),
    ("T_Pendulum_Iron_N.jpg", SRC_A / "Metal041B" / "Metal041B_2K-JPG_NormalDX.jpg", "ambientCG", "Metal041B", "CC0 1.0", "Normal", False, "DX", "https://ambientcg.com/a/Metal041B"),
    ("T_Pendulum_Iron_R.jpg", SRC_A / "Metal041B" / "Metal041B_2K-JPG_Roughness.jpg", "ambientCG", "Metal041B", "CC0 1.0", "Roughness", False, "-", "https://ambientcg.com/a/Metal041B"),
    ("T_Pendulum_Iron_M.jpg", SRC_A / "Metal041B" / "Metal041B_2K-JPG_Metalness.jpg", "ambientCG", "Metal041B", "CC0 1.0", "Metallic", False, "-", "https://ambientcg.com/a/Metal041B"),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    out_list = []
    for dst, src, provider, asset, lic, role, srgb, nconv, page in MAPS:
        if not src.is_file():
            raise FileNotFoundError(src)
        dpath = OUT / dst
        if (not dpath.is_file()) or dpath.stat().st_size != src.stat().st_size or sha256(dpath) != sha256(src):
            shutil.copy2(src, dpath)
        with Image.open(dpath) as im:
            dims = [im.width, im.height]
            mode = im.mode
            fmt = im.format
        out_list.append({
            "name": dst, "path": f"Stage/World/PendulumArt/Assets/Textures/{dst}", "bytes": dpath.stat().st_size, "sha256": sha256(dpath),
            "dimensions": dims, "mode": mode, "format": fmt, "role": role, "srgb": srgb, "normal_convention": nconv,
            "provider": provider, "source_asset": asset, "license": lic, "source_page": page,
            "source_relative": str(src.relative_to(STAGE)).replace("\\", "/"),
        })
    payload = {
        "schema": "pendulumart_texture_manifest_v1",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": "Final textures copied from CC0 ambientCG downloads and Quixel scan-derived maps; no procedural pixels. DX normal maps are UE-native; Blender materials flip green for preview correctness.",
        "textures": out_list,
        "total_bytes": sum(t["bytes"] for t in out_list),
    }
    REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("textures=%d bytes=%.1f MiB" % (len(out_list), payload["total_bytes"] / 1048576.0))
    for t in out_list:
        print(" ", t["name"], t["dimensions"], t["mode"], "%.2fMiB" % (t["bytes"] / 1048576.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
