#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PendulumArt baseline evidence generator (read-only over existing project files).

Writes Stage/World/PendulumArt/Governance/baseline_hashes.json with SHA-256 + size of
the existing files this staging task reads or prepares a patch against.
Never modifies any of those files.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[4]
STAGE = ROOT / "Stage" / "World" / "PendulumArt"

TARGETS = [
    "AGENTS.md",
    "Source/ThreeBody/ThreeBodyWorldDirector.cpp",
    "Source/ThreeBody/ThreeBodyWorldDirector.h",
    "Source/ThreeBody/ThreeBodyTypes.h",
    "Source/ThreeBody/Generated/ThreeBodyWorldData.cpp",
    "Source/ThreeBody/Generated/ThreeBodyWorldData.h",
    "Source/ThreeBody/ThreeBodyDarkRuinsPass01.inl",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Rock_D.uasset",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Rock_N.uasset",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Rock_R.uasset",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_D.uasset",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_N.uasset",
    "Content/Chaoge/Surface/Textures/T_Chaoge_Gravel_R.uasset",
    "Stage/World/OpeningArt/Scripts/extract_meshes.py",
    "Stage/World/OpeningArt/Scripts/extract_textures.py",
    "Stage/World/OpeningArt/Scripts/mesh_description.py",
    "Stage/World/OpeningArt/Scripts/uasset_lite.py",
    "Stage/World/OpeningArt/Scripts/uasset_payload.py",
    "Stage/World/OpeningArt/Scripts/inspect_sm.py",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs/SM_Beach_Boulder_ukopeijs_01_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs/T_Beach_Boulder_ukopeijs_D.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs/T_Beach_Boulder_ukopeijs_N.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs/T_BeachBoulder_ukopeijs_DpRF.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeess/SM_Beach_Boulder_ukopeess_01_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Worn_Wooden_Beam_tgmsdc0fa/SM_Worn_Wooden_Beam_tgmsdc0fa_01_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Worn_Wooden_Beam_tgmsdc0fa/T_Worn_Wooden_Beam_tgmsdc0fa_D.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Worn_Wooden_Beam_tgmsdc0fa/T_Worn_Wooden_Beam_tgmsdc0fa_N.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Worn_Wooden_Beam_tgmsdc0fa/T_WornWoodenBeam_tgmsdc0fa_DpR.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Old_Wooden_Pole_ueqfdi0ga/SM_Old_Wooden_Pole_ueqfdi0ga_01_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Rope_Coil_vcsoddfs/SM_Rope_Coil_vcsoddfs_00_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Tangled_Rope_vhnofbds/SM_Tangled_Rope_vhnofbds_00_N1.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Limestone_Slab_ubxbadpda/T_Limestone_Slab_ubxbadpda_D.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Limestone_Slab_ubxbadpda/T_Limestone_Slab_ubxbadpda_N.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Limestone_Slab_ubxbadpda/T_LimestoneSlab_ubxbadpda_DpR.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Modular_Ruins_Wall_vdcjbgo/T_Modular_Ruins_Wall_vdcjbgo_D.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Modular_Ruins_Wall_vdcjbgo/T_Modular_Ruins_Wall_vdcjbgo_N.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Stone_Structure_scnv2/T_Stone_Structure_scnv2_D.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Stone_Structure_scnv2/T_Stone_Structure_scnv2_N.uasset",
    "Stage/Fab/DarkRuinsSample/Content/MS/3D/Stone_Structure_scnv2/T_StoneStructure_scnv2_DpR.uasset",
]

ASSETMCP_EXTRA = [
    r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Color.jpg",
    r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_NormalDX.jpg",
    r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Roughness.jpg",
    r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Displacement.jpg",
]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    (STAGE / "Governance").mkdir(parents=True, exist_ok=True)
    files = []
    for rel in TARGETS:
        p = ROOT / rel
        if not p.is_file():
            files.append({"path": rel, "exists": False})
            continue
        st = p.stat()
        files.append({"path": rel, "exists": True, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": sha256(p)})
    for raw in ASSETMCP_EXTRA:
        p = pathlib.Path(raw)
        if not p.is_file():
            files.append({"path": raw, "exists": False})
            continue
        st = p.stat()
        files.append({"path": raw, "exists": True, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": sha256(p)})
    payload = {
        "schema": "pendulumart_baseline_v1",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": "Read-only SHA-256 baseline of pre-existing inputs; Stage/World/PendulumArt is the only write root.",
        "files": files,
    }
    out = STAGE / "Governance" / "baseline_hashes.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    owned = {
        "schema": "pendulumart_owned_root_v1",
        "root": "Stage/World/PendulumArt",
        "baseline_sha256": sha256(out),
        "created_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    (STAGE / "Governance" / "OWNED_ROOT.json").write_text(json.dumps(owned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("baseline files=%d missing=%d sha256=%s" % (
        sum(1 for f in files if f["exists"]), sum(1 for f in files if not f["exists"]), owned["baseline_sha256"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
