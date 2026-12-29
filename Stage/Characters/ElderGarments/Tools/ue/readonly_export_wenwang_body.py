# -*- coding: utf-8 -*-
"""READ-ONLY UE-side exporter for the real assembled Wenwang MetaHuman body (run later, authorized session only).

Purpose
-------
The independent Walter assembly (MH_Wenwang_Optimized) was not persisted because the
host ran out of memory during build.  This script is prepared for the moment when a
recovered/assembled body mesh exists: it exports the real Body SkeletalMesh FBX and
writes a small JSON report so the offline pipeline can re-fit/re-bind ElderGarments
to the exact Walter skeleton instead of the m_tal_nrw proxy.

Guarantees
----------
* Never saves or modifies any .uasset; only calls AssetExportTask on an already loaded asset.
* Writes only under Stage/Characters/ElderGarments/Work/actual_walter/.
* Refuses to run if the expected Wenwang body asset cannot be found; never falls back to Bo assets.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import traceback

import unreal

CANDIDATES = [
    "/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/Body/SKM_MHC_Wenwang_Candidate_BodyMesh",
    "/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/Body/SKM_MHC_Wenwang_Candidate_BodyMesh",
]


def log(msg):
    unreal.log("[ElderGarmentsReadonlyExport] " + str(msg))


def main():
    root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    stage = root / "Stage" / "Characters" / "ElderGarments"
    out_dir = stage / "Work" / "actual_walter"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"stage": "readonly_export_wenwang_body", "project": str(root), "success": False, "wrote_assets": 0}
    try:
        mesh_path = None
        for cand in CANDIDATES:
            asset = unreal.load_asset(cand)
            if asset and isinstance(asset, unreal.SkeletalMesh):
                mesh_path = cand
                mesh = asset
                break
        if mesh_path is None:
            # Registry lookup without loading unrelated assets
            reg = unreal.AssetRegistryHelpers.get_asset_registry()
            filt = unreal.ARFilter(package_paths=["/Game/Chaoge/Cast/MH_Wenwang_Optimized"], recursive_paths=True,
                                   class_paths=[unreal.TopLevelAssetPath("/Script/Engine", "SkeletalMesh")])
            found = []
            for ad in reg.get_assets(filt):
                n = str(ad.asset_name)
                if "Wenwang" in n and "BodyMesh" in n and "Outfit" not in n:
                    found.append(str(ad.package_name))
            if found:
                mesh_path = sorted(found)[0]
                mesh = unreal.load_asset(mesh_path)
        if mesh_path is None or not mesh:
            report["error"] = "Wenwang assembled body SkeletalMesh not found (expected under /Game/Chaoge/Cast/MH_Wenwang_Optimized)"
            (out_dir / "export_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            log(report["error"])
            return

        fbx = out_dir / "SKM_MHC_Wenwang_Candidate_BodyMesh_READONLY.fbx"
        task = unreal.AssetExportTask()
        task.set_editor_property("object", mesh)
        task.set_editor_property("exporter", unreal.SkeletalMeshExporterFBX())
        task.set_editor_property("filename", str(fbx))
        task.set_editor_property("automated", True)
        task.set_editor_property("prompt", False)
        task.set_editor_property("replace_identical", True)
        ok = unreal.Exporter.run_asset_export_task(task)
        skeleton = None
        try:
            skel = mesh.get_editor_property("skeleton")
            skeleton = skel.get_path_name() if skel else None
        except Exception:
            pass
        report.update({
            "success": bool(fbx.exists() and fbx.stat().st_size > 1000),
            "mesh": mesh_path,
            "skeleton": skeleton,
            "fbx": str(fbx),
            "fbx_bytes": fbx.stat().st_size if fbx.exists() else 0,
            "fbx_sha256": hashlib.sha256(fbx.read_bytes()).hexdigest() if fbx.exists() else None,
            "export_return": bool(ok) if ok is not None else None,
            "wrote_assets": 0,
            "note": "Read-only export: no .uasset was saved or modified.",
        })
    except Exception as exc:
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
    (out_dir / "export_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
