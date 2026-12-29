#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract real Quixel Megascans PBR maps (already ingested in DarkRuinsSample)
into Stage/World/PendulumArt/SourceAssets/Quixel/Textures as downsampled 2K PNG.

Uses the proven read-only decoders from Stage/World/OpeningArt/Scripts/extract_textures.py
(not modified; imported read-only). Only writes inside Stage/World/PendulumArt.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "Stage" / "World" / "OpeningArt" / "Scripts"))
import extract_textures as et  # noqa: E402

OUT_DIR = STAGE / "SourceAssets" / "Quixel" / "Textures"
REPORT = STAGE / "Evidence" / "quixel_texture_report.json"
et.MS3D = ROOT / "Stage" / "Fab" / "DarkRuinsSample" / "Content" / "MS" / "3D"

SPECS = [
    # ---- Real scanned weathered stone (Limestone_Slab_ubxbadpda): towers, lintel, plinths ----
    {"out": "T_Pendulum_Stone_D", "dir": "Limestone_Slab_ubxbadpda", "file": "T_Limestone_Slab_ubxbadpda_D.uasset", "kind": "D", "size": 2048, "material": "M_PendulumStone", "usage": "BaseColor (sRGB)"},
    {"out": "T_Pendulum_Stone_N", "dir": "Limestone_Slab_ubxbadpda", "file": "T_Limestone_Slab_ubxbadpda_N.uasset", "kind": "N", "size": 2048, "material": "M_PendulumStone", "usage": "Normal (Tangent, DirectX/Y- = UE)"},
    {"out": "T_Pendulum_Stone_R", "dir": "Limestone_Slab_ubxbadpda", "file": "T_LimestoneSlab_ubxbadpda_DpR.uasset", "kind": "R_DPR", "size": 2048, "material": "M_PendulumStone", "usage": "Roughness (linear G channel of DpR)"},
    # ---- Real scanned wind-eroded boulder (Beach_Boulder_ukopeijs): pendulum bob ----
    {"out": "T_Pendulum_Bob_D", "dir": "Beach_Boulder_ukopeijs", "file": "T_Beach_Boulder_ukopeijs_D.uasset", "kind": "D", "size": 2048, "material": "M_PendulumBob", "usage": "BaseColor (sRGB), native boulder UV0"},
    {"out": "T_Pendulum_Bob_N", "dir": "Beach_Boulder_ukopeijs", "file": "T_Beach_Boulder_ukopeijs_N.uasset", "kind": "N", "size": 2048, "material": "M_PendulumBob", "usage": "Normal (Tangent, DirectX/Y- = UE), native boulder UV0"},
    {"out": "T_Pendulum_Bob_R", "dir": "Beach_Boulder_ukopeijs", "file": "T_BeachBoulder_ukopeijs_DpRF.uasset", "kind": "R_DPR", "size": 2048, "material": "M_PendulumBob", "usage": "Roughness (linear G channel of DpRF)"},
    # ---- Real scanned rope coil set-dressing (Rope_Coil_vcsoddfs): native UV0 atlas for coil prop ----
    {"out": "T_Pendulum_RopeCoil_D", "dir": "Rope_Coil_vcsoddfs", "file": "T_Rope_Coil_vcsoddfs_D.uasset", "kind": "D", "size": 2048, "material": "M_PendulumRopeCoil", "usage": "BaseColor (sRGB), native coil UV0"},
    {"out": "T_Pendulum_RopeCoil_N", "dir": "Rope_Coil_vcsoddfs", "file": "T_Rope_Coil_vcsoddfs_N.uasset", "kind": "N", "size": 2048, "material": "M_PendulumRopeCoil", "usage": "Normal (Tangent DX), native coil UV0"},
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    merged = {}
    if REPORT.is_file():
        try:
            for it in json.loads(REPORT.read_text(encoding="utf-8")).get("textures", []):
                merged[it["out"]] = it
        except Exception:
            merged = {}
    for spec in SPECS:
        out_path = OUT_DIR / (spec["out"] + ".png")
        if out_path.is_file() and out_path.stat().st_size > 1000:
            print("[skip existing]", spec["out"], out_path.stat().st_size)
            if spec["out"] not in merged:
                merged[spec["out"]] = {"out": spec["out"], "bytes": out_path.stat().st_size}
            continue
        s = {k: v for k, v in spec.items() if k in ("out", "dir", "file", "kind", "size")}
        print("[extract]", s["out"], s["dir"], s["file"], "...", flush=True)
        r = et.process(s, OUT_DIR)
        r.update({"material": spec["material"], "usage": spec["usage"]})
        merged[r["out"]] = r
        print("   ->", r["output_size"], r["output_mode"], "%.2f MiB" % (r["bytes"] / 1048576.0), r["decode"].get("mode"), "%.1fs" % r["elapsed_s"], flush=True)
        del r
    order = [s["out"] for s in SPECS]
    payload = {
        "schema": "pendulumart_quixel_texture_report_v1",
        "stage": "PendulumArt",
        "generator": "Scripts/extract_quixel_textures.py",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": "Downsampled from original Quixel Megascans source payloads already ingested in Stage/Fab/DarkRuinsSample; no procedural texture generated.",
        "textures": [merged[k] for k in order if k in merged],
        "total_bytes": sum(merged[k].get("bytes", 0) for k in order if k in merged),
    }
    REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("done %d textures %.2f MiB" % (len(payload["textures"]), payload["total_bytes"] / 1048576.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
