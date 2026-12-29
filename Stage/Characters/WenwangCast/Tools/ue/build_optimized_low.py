# -*- coding: utf-8 -*-
"""Local UE Optimized/Low assembly of an ALREADY RIGGED+TEXTURED Wenwang candidate.

Resident UE session only, after explicit user scheduling. This script performs NO network calls,
NO login, NO Fab access and NO rigging/texture-source requests. It refuses to run unless the
candidate already reports:
  has_face_dna_blendshapes == True
  has_high_resolution_textures == True
  can_build_meta_human(candidate, False) == True
That state can only exist after a separately user-authorized official binding/texture-source step
(not implemented here; Bo's authorization does not cover Wenwang).

Outputs only:
  /Game/Chaoge/Cast/MH_Wenwang_Optimized/**  (new, clean directory; never Bo, never /Game/MetaHumans)
  Stage/Characters/WenwangCast/Docs/ue_build_low_report.json
"""
from __future__ import annotations

import json
import pathlib
import time
import traceback

import unreal

CANDIDATE = "/Game/Chaoge/Cast/MHC_Wenwang_Candidate"
BUILD_ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
NAME_OVERRIDE = "Wenwang_UE_Optimized_Low"
COMMON_FOLDER = BUILD_ROOT + "/Common"
FORBIDDEN_OVERLAPS = ("/Game/Chaoge/Cast/MH_Bo_Optimized", "/Game/MetaHumans")


def main():
    out = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "local_assembly_only": True, "success": False}
    project_root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    stage = project_root / "Stage" / "Characters" / "WenwangCast"
    report_path = stage / "Docs" / "ue_build_low_report.json"
    try:
        if not (project_root / "ThreeBody.uproject").is_file():
            raise RuntimeError("ThreeBody.uproject not found under project_dir")
        for bad in FORBIDDEN_OVERLAPS:
            if BUILD_ROOT.startswith(bad) or bad.startswith(BUILD_ROOT):
                raise RuntimeError("forbidden_build_root_overlap: " + bad)

        eal = unreal.EditorAssetLibrary
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        if eal.does_directory_exist(BUILD_ROOT) or ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=False):
            raise RuntimeError("refusing_to_overwrite_existing_build_root: " + BUILD_ROOT)
        disk_root = project_root / "Content" / "Chaoge" / "Cast" / "MH_Wenwang_Optimized"
        if disk_root.exists():
            raise RuntimeError("refusing_to_overwrite_existing_disk_dir: " + str(disk_root))

        asset = eal.load_asset(CANDIDATE)
        sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
        if not asset or not sub:
            raise RuntimeError("candidate_or_MetaHumanCharacterEditorSubsystem_unavailable")
        out["candidate"] = asset.get_path_name()
        out["candidate_class"] = asset.get_class().get_name()
        if "Bo" in str(asset.get_path_name()) or out["candidate_class"] != "MetaHumanCharacter":
            raise RuntimeError("candidate_is_not_independent_wenwang_metahuman: " + str(asset.get_path_name()))

        out["has_face_dna_blendshapes"] = bool(asset.get_editor_property("has_face_dna_blendshapes"))
        out["has_high_resolution_textures"] = bool(asset.get_editor_property("has_high_resolution_textures"))
        out["is_added_for_editing"] = bool(sub.is_object_added_for_editing(asset))
        out["can_build_before"] = bool(sub.can_build_meta_human(asset, True))
        if not (out["has_face_dna_blendshapes"] and out["has_high_resolution_textures"] and out["can_build_before"]):
            raise RuntimeError(
                "candidate_not_ready_for_local_build: local preset is unrigged or missing texture sources. "
                "This stage does not call cloud rigging/texture APIs; await explicit user authorization for that separate step.")

        params = unreal.MetaHumanCharacterEditorBuildParameters()
        params.set_editor_property("pipeline_type", unreal.MetaHumanDefaultPipelineType.OPTIMIZED)
        params.set_editor_property("pipeline_quality", unreal.MetaHumanQualityLevel.LOW)
        params.set_editor_property("animation_system_name", "AnimBP")
        params.set_editor_property("absolute_build_path", BUILD_ROOT)
        params.set_editor_property("name_override", NAME_OVERRIDE)
        params.set_editor_property("common_folder_path", COMMON_FOLDER)
        params.set_editor_property("enable_wardrobe_item_validation", True)
        out["build_params"] = {k: str(v) for k, v in params.to_dict().items()}
        out["build_started"] = time.strftime("%Y-%m-%d %H:%M:%S")
        t0 = time.time_ns()
        sub.build_meta_human(asset, params)
        out["build_returned"] = time.strftime("%Y-%m-%d %H:%M:%S")
        out["build_seconds"] = round((time.time_ns() - t0) / 1e9, 3)

        assets = ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=False)
        out["built_asset_count_in_memory"] = len(assets)
        out["built_assets_by_class"] = {}
        for a in assets:
            cls = str(a.asset_class_path.asset_name)
            out["built_assets_by_class"].setdefault(cls, []).append(str(a.package_name))
        out["built_assets_by_class"] = {k: sorted(v) for k, v in sorted(out["built_assets_by_class"].items())}
        if len(assets) == 0:
            raise RuntimeError("build_meta_human returned but produced zero assets")

        out["save_started"] = time.strftime("%Y-%m-%d %H:%M:%S")
        t1 = time.time_ns()
        out["save_directory_returned"] = bool(eal.save_directory(BUILD_ROOT, only_if_is_dirty=False, recursive=True))
        out["save_seconds"] = round((time.time_ns() - t1) / 1e9, 3)
        out["on_disk_asset_count"] = len(ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=True))
        if disk_root.exists():
            files = [f for f in disk_root.rglob("*") if f.is_file()]
            out["disk_file_count"] = len(files)
            out["disk_total_bytes"] = sum(f.stat().st_size for f in files)
        out["game_metahumans_dir_created"] = (project_root / "Content" / "MetaHumans").exists()
        out["bo_assets_untouched_by_this_script"] = True
        out["success"] = bool(out["save_directory_returned"] and out["on_disk_asset_count"] > 0)
        out["next_step"] = "run Tools/ue/verify_wenwang_asset.py read-only; then resident PIE validation and apply runtime patch"
    except Exception:
        out["error"] = traceback.format_exc()
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        unreal.log("[WenwangBuild] wrote " + str(report_path))
    except Exception as exc:
        unreal.log_warning("[WenwangBuild] report write failed: " + repr(exc))
    unreal.log("[WenwangBuild] success=%s assets=%s" % (out.get("success"), out.get("on_disk_asset_count")))


try:
    main()
except Exception:
    unreal.log_warning("[WenwangBuild] fatal: " + traceback.format_exc())
