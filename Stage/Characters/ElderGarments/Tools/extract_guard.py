#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract Chinese Ancient Guard LOD0 sections to Work/guard_extract (offline)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
sys.path.insert(0, str(HERE))
import guard_uasset

OUT = STAGE / "Work" / "guard_extract"
OUT.mkdir(parents=True, exist_ok=True)

MAT_NAMES = ["MI_Guard_Clo", "MI_Guard_Misc", "MI_Guard_Pants", "MI_Guard_Skirt", "MI_Guard_Weapon", "M_Transparent"]


def main() -> int:
    g = guard_uasset.load_guard(ROOT)
    arrays = {}
    report = {"source": g["source"], "source_bytes": g["source_bytes"],
              "source_sha256": hashlib.sha256(pathlib.Path(g["source"]).read_bytes()).hexdigest(),
              "package_ue5": g["package_ue5"], "index_buffer_offset": g["index_buffer_offset"],
              "total_vertices": g["total_vertices"], "total_indices": g["total_indices"],
              "sections": []}
    for sec in g["sections"]:
        nm = MAT_NAMES[sec.material_index]
        arrays[f"mat{sec.material_index}_pos"] = sec.positions.astype(np.float32)
        arrays[f"mat{sec.material_index}_nrm"] = sec.normals.astype(np.float32)
        arrays[f"mat{sec.material_index}_uv"] = sec.uvs.astype(np.float32)
        arrays[f"mat{sec.material_index}_col"] = sec.colors.astype(np.uint8)
        arrays[f"mat{sec.material_index}_tri"] = sec.triangles.astype(np.int32)
        report["sections"].append({
            "material_index": sec.material_index, "material": nm,
            "num_vertices": sec.num_vertices, "num_triangles": sec.num_triangles,
            "base_index": sec.base_index, "base_vertex": sec.base_vertex,
            "bounds_min_cm": [round(float(x), 3) for x in sec.positions.min(0)],
            "bounds_max_cm": [round(float(x), 3) for x in sec.positions.max(0)],
        })
    np.savez_compressed(OUT / "SK_Guard_LOD0.npz", **arrays)
    skel = g["skeleton"] or g["embedded_skeleton"]
    (OUT / "SK_Guard_skeleton.json").write_text(json.dumps({
        "bone_count": len(skel),
        "bones": [{"index": b["index"], "name": b["name"], "parent": b["parent"],
                   "parent_name": skel[b["parent"]]["name"] if b["parent"] >= 0 else None,
                   "local_t": b["local_t"], "comp_t": b["comp_t"]} for b in skel],
    }, indent=2), encoding="utf-8")
    report["skeleton_bones"] = len(skel)
    (OUT / "extract_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
