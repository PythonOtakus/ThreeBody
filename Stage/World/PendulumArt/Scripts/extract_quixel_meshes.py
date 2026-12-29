#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract real Quixel Megascans scanned geometry (FMeshDescription -> GLB)
from Stage/Fab/DarkRuinsSample (read-only) into Stage/World/PendulumArt/Work/intermediate_glb.

Reuses the proven offline parser/importer from Stage/World/OpeningArt/Scripts read-only.
Items extracted:
  * BOB    : Beach_Boulder_ukopeijs_01_N1 (18.7k tri scanned wind-eroded boulder, native UV0)
  * WOODB  : Worn_Wooden_Beam_tgmsdc0fa_01_N1 (300k tri scanned worn timber beam)
  * POLE   : Old_Wooden_Pole_ueqfdi0ga_01_N1 (27k tri scanned ancient wooden pole)
  * ROCOIL : Rope_Coil_vcsoddfs_00_N1 (1.0M tri scanned rope coil; decimated later in Blender)
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "Stage" / "World" / "OpeningArt" / "Scripts"))
import extract_meshes as ex  # noqa: E402

MS3D = ROOT / "Stage" / "Fab" / "DarkRuinsSample" / "Content" / "MS" / "3D"
OUT_DIR = STAGE / "Work" / "intermediate_glb"
REPORT = STAGE / "Evidence" / "quixel_mesh_report.json"
ex.HERE = HERE  # makes ex.process_item store stage-relative intermediate paths

ITEMS = [
    {"id": "Bob", "kind": "boulder", "dir": "Beach_Boulder_ukopeijs", "file": "SM_Beach_Boulder_ukopeijs_01_N1.uasset", "payload": 0},
    {"id": "WoodBeam", "kind": "beam", "dir": "Worn_Wooden_Beam_tgmsdc0fa", "file": "SM_Worn_Wooden_Beam_tgmsdc0fa_01_N1.uasset", "payload": 0},
    {"id": "WoodPole", "kind": "pole", "dir": "Old_Wooden_Pole_ueqfdi0ga", "file": "SM_Old_Wooden_Pole_ueqfdi0ga_01_N1.uasset", "payload": 0},
    {"id": "RopeCoil", "kind": "coil", "dir": "Rope_Coil_vcsoddfs", "file": "SM_Rope_Coil_vcsoddfs_00_N1.uasset", "payload": 0},
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    merged = {}
    if REPORT.is_file():
        try:
            for it in json.loads(REPORT.read_text(encoding="utf-8")).get("meshes", []):
                merged[it["id"]] = it
        except Exception:
            merged = {}
    for item in ITEMS:
        if only and item["id"] not in only:
            continue
        glb = OUT_DIR / ("SM_OpeningArt_%s.raw.glb" % item["id"])
        if glb.is_file() and glb.stat().st_size > 1000 and item["id"] in merged:
            print("[skip existing]", item["id"], glb.stat().st_size)
            continue
        print("[mesh]", item["id"], item["dir"], item["file"], "...", flush=True)
        t0 = time.time()
        r = ex.process_item(item, OUT_DIR)
        merged[item["id"]] = r
        print("   raw_tris=%d render_verts=%d tris=%d bounds_m=%s agree=%s %.1fs" % (
            r["raw_triangles"], r["render_vertices"], r["glb"]["triangles"],
            r["transform"]["normalized_bounds_m"], r["transform"]["normal_agreement"], time.time() - t0), flush=True)
        del r
    order = [i["id"] for i in ITEMS]
    payload = {
        "schema": "pendulumart_quixel_mesh_report_v1",
        "stage": "PendulumArt",
        "generator": "Scripts/extract_quixel_meshes.py",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": "Real Quixel Megascans FMeshDescription payloads extracted read-only from Stage/Fab/DarkRuinsSample; no generated geometry.",
        "meshes": [merged[k] for k in order if k in merged],
    }
    REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("done meshes=%d" % len(payload["meshes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
