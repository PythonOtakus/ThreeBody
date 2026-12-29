#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Copy the exact CC0 PBR inputs used by ElderGarments into SourceAssets and record hashes/provenance."""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
OUT = STAGE / "SourceAssets"
OUT.mkdir(parents=True, exist_ok=True)


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


SOURCES = [
    # id, category, license, source page, author, files (src relative to ROOT or absolute), dest subdir
    ("ambientCG Fabric028", "PBR fabric", "CC0 1.0", "https://ambientcg.com/a/Fabric028", "ambientCG",
     [r"E:\Projects\ASSETMCP\assets\realistic-materials-fabric028\Fabric028_1K-JPG_Color.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-fabric028\Fabric028_1K-JPG_NormalGL.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-fabric028\Fabric028_1K-JPG_NormalDX.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-fabric028\Fabric028_1K-JPG_Roughness.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-fabric028\Fabric028_1K-JPG_Displacement.jpg"], "PBR/Fabric028"),
    ("ambientCG Wood051", "PBR wood", "CC0 1.0", "https://ambientcg.com/a/Wood051", "ambientCG",
     [r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Color.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_NormalGL.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_NormalDX.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Roughness.jpg",
      r"E:\Projects\ASSETMCP\assets\realistic-materials-wood051\Wood051_1K-JPG_Displacement.jpg"], "PBR/Wood051"),
    ("Poly Haven hessian_230", "PBR fabric", "CC0 1.0", "https://polyhaven.com/a/hessian_230",
     "colormass (Photography), Rico Cilliers (Processing)",
     [r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\hessian_230\hessian_230_diff_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\hessian_230\hessian_230_nor_gl_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\hessian_230\hessian_230_arm_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\hessian_230\hessian_230_disp_1k.jpg"], "PBR/hessian_230"),
    ("Poly Haven rough_linen", "PBR fabric", "CC0 1.0", "https://polyhaven.com/a/rough_linen",
     "colormass (Photography), Rico Cilliers (Processing)",
     [r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\rough_linen\rough_linen_diff_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\rough_linen\rough_linen_nor_gl_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\rough_linen\rough_linen_arm_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\rough_linen\rough_linen_disp_1k.jpg"], "PBR/rough_linen"),
    ("Poly Haven brown_leather", "PBR leather", "CC0 1.0", "https://polyhaven.com/a/brown_leather", "Rob Tuytel",
     [r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\brown_leather\brown_leather_diff_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\brown_leather\brown_leather_nor_gl_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\brown_leather\brown_leather_arm_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\brown_leather\brown_leather_disp_1k.jpg"], "PBR/brown_leather"),
    ("Poly Haven curly_teddy_natural", "PBR fur/wool", "CC0 1.0", "https://polyhaven.com/a/curly_teddy_natural",
     "colormass (Photography), Rico Cilliers (Processing)",
     [r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\curly_teddy_natural\curly_teddy_natural_diff_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\curly_teddy_natural\curly_teddy_natural_nor_gl_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\curly_teddy_natural\curly_teddy_natural_arm_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\curly_teddy_natural\curly_teddy_natural_disp_1k.jpg"], "PBR/curly_teddy_natural"),
    ("Poly Haven green_metal_rust", "PBR patinated metal", "CC0 1.0", "https://polyhaven.com/a/green_metal_rust", "Rob Tuytel",
     [r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\green_metal_rust\green_metal_rust_diff_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\green_metal_rust\green_metal_rust_nor_gl_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\green_metal_rust\green_metal_rust_arm_1k.jpg",
      r"Stage\Characters\Wardrobe\Assets\Source\PolyHaven\green_metal_rust\green_metal_rust_disp_1k.jpg"], "PBR/green_metal_rust"),
    ("ambientCG Rope001", "PBR rope", "CC0 1.0", "https://ambientcg.com/a/Rope001", "ambientCG",
     [r"Stage\World\PendulumArt\SourceAssets\ambientCG\Rope001\Rope001_2K-JPG_Color.jpg",
      r"Stage\World\PendulumArt\SourceAssets\ambientCG\Rope001\Rope001_2K-JPG_NormalGL.jpg",
      r"Stage\World\PendulumArt\SourceAssets\ambientCG\Rope001\Rope001_2K-JPG_NormalDX.jpg",
      r"Stage\World\PendulumArt\SourceAssets\ambientCG\Rope001\Rope001_2K-JPG_Roughness.jpg",
      r"Stage\World\PendulumArt\SourceAssets\ambientCG\Rope001\Rope001_2K-JPG_Displacement.jpg"], "PBR/Rope001"),
    ("Chinese Ancient Guard (owned Fab asset)", "base clothing meshes + skeleton reference", "Project-owned Fab personal licence asset in /Game/Guard; used internally as base, not redistributed standalone",
     "https://www.fab.com/listings/5afb5897-282e-4e4f-97fc-bba3f14c2392", "ankagamestudio",
     [r"Content\Guard\Characters\Guard\SK_Guard.uasset", r"Content\Guard\Characters\Guard\SKEL_Guard.uasset"], "Base/Guard"),
    ("Stage/Characters/Wardrobe Bo_BronzeSword.glb (owned project asset)", "base short bronze sword mesh (heavily reworked/re-materialed)", "Owned project asset (Stage/Characters/Wardrobe); no external download",
     "local:Stage/Characters/Wardrobe/Assets/Export/Bo_BronzeSword.glb", "Project Stage/Characters/Wardrobe",
     [r"Stage\Characters\Wardrobe\Assets\Export\Bo_BronzeSword.glb"], "Base/Wardrobe"),
    ("Epic official MetaHuman DNA m_tal_nrw (proxy)", "official 342-bone male MetaHuman skeleton + body proxy", "Engine-installed Epic content; used internally for offline proxy/preview",
     "local:Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Body/FixedCompatibility/m_tal_nrw.dna", "Epic Games",
     [r"E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional\Body\FixedCompatibility\m_tal_nrw.dna"], "Base/MetaHuman"),
]


def main():
    out = {"schema": 1, "note": "All inputs copied read-only from local disk; no external upload/download performed. CC0 sources are public-domain; project-owned base assets are used only inside the project deliverable.", "sources": []}
    for sid, cat, lic, page, author, files, dest in SOURCES:
        d = OUT / dest
        d.mkdir(parents=True, exist_ok=True)
        rec = {"id": sid, "category": cat, "license": lic, "source_page": page, "author": author, "files": []}
        for f in files:
            src = pathlib.Path(f) if pathlib.Path(f).is_absolute() else ROOT / f
            if not src.exists():
                raise FileNotFoundError(src)
            dst = d / src.name
            shutil.copy2(src, dst)
            rec["files"].append({"name": src.name, "source_path": str(src), "stage_path": str(dst.relative_to(STAGE)),
                                 "bytes": dst.stat().st_size, "sha256": sha(dst)})
        out["sources"].append(rec)
    (OUT / "SOURCES.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("copied", sum(len(s["files"]) for s in out["sources"]), "files")
    for s in out["sources"]:
        print(s["id"], len(s["files"]), s["license"][:40])


if __name__ == "__main__":
    main()
