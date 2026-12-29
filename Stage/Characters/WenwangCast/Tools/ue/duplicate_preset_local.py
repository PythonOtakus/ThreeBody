# -*- coding: utf-8 -*-
"""Copy the explicitly chosen LOCAL official MetaHuman preset to a new Wenwang candidate.

Resident UE session only. Fully local (no network/login/Fab/cloud rigging/texture APIs).
Requires Stage/Characters/WenwangCast/Selection/build_choice.json to be armed by the operator:
  preset = "walter" or "aoi"; operator_confirmed = true.
Refuses to overwrite an existing candidate or touch Bo assets. Writes only:
  /Game/Chaoge/Cast/MHC_Wenwang_Candidate.uasset
  Stage/Characters/WenwangCast/Docs/ue_duplicate_preset_report.json
"""
from __future__ import annotations

import json
import pathlib
import time
import traceback

import unreal

DEST_DIR = "/Game/Chaoge/Cast"
DEST_NAME = "MHC_Wenwang_Candidate"
DEST_PATH = DEST_DIR + "/" + DEST_NAME
FORBIDDEN_SOURCES = ("/Presets/Bo", "/Presets/Bruce", "/Presets/Cameron", "/Presets/Isaiah", "/Presets/Omari")


def main():
    out = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "local_only": True, "success": False}
    project_root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    stage = project_root / "Stage" / "Characters" / "WenwangCast"
    report_path = stage / "Docs" / "ue_duplicate_preset_report.json"
    try:
        if not (project_root / "ThreeBody.uproject").is_file():
            raise RuntimeError("ThreeBody.uproject not found under project_dir")
        cfg = json.loads((stage / "Selection" / "build_choice.json").read_text(encoding="utf-8"))
        selected = str(cfg.get("preset", "") or "").strip().lower()
        confirmed = bool(cfg.get("operator_confirmed", False))
        registry = cfg.get("preset_registry", {})
        if not confirmed:
            raise RuntimeError("selection_not_armed: set operator_confirmed=true only after explicit user choice")
        if selected not in ("walter", "aoi") or selected not in registry:
            raise RuntimeError("invalid_preset: must be explicitly 'walter' or 'aoi'")
        src_path = str(registry[selected]["ue_preset"])
        if any(src_path.endswith(x) for x in FORBIDDEN_SOURCES) or "/Bo" in src_path:
            raise RuntimeError("forbidden_preset: " + src_path)
        out.update({"preset_key": selected, "source_path": src_path, "destination_path": DEST_PATH})

        eal = unreal.EditorAssetLibrary
        if eal.does_asset_exist(DEST_PATH):
            raise RuntimeError("refusing_to_overwrite_existing_candidate: " + DEST_PATH)
        src = eal.load_asset(src_path)
        if not src:
            raise RuntimeError("source_preset_failed_to_load: " + src_path)
        out["source_class"] = src.get_class().get_name()
        out["source_object_path"] = src.get_path_name()
        if out["source_class"] != "MetaHumanCharacter":
            raise RuntimeError("unexpected_source_class: " + str(out["source_class"]))
        if "Bo" in out["source_object_path"]:
            raise RuntimeError("forbidden_bo_source: " + out["source_object_path"])

        if not eal.does_directory_exist(DEST_DIR):
            eal.make_directory(DEST_DIR)
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
        duplicated = asset_tools.duplicate_asset(DEST_NAME, DEST_DIR, src)
        if not duplicated:
            raise RuntimeError("duplicate_asset returned None")
        out["duplicate_class"] = duplicated.get_class().get_name()
        out["duplicate_object_path"] = duplicated.get_path_name()
        out["distinct_from_source"] = bool(duplicated != src)
        if out["duplicate_class"] != "MetaHumanCharacter" or not out["distinct_from_source"]:
            raise RuntimeError("duplicated_asset_validation_failed")
        if not str(duplicated.get_path_name()).startswith(DEST_PATH + "."):
            raise RuntimeError("destination_path_mismatch: " + str(duplicated.get_path_name()))

        save_ok = bool(eal.save_asset(DEST_PATH, only_if_is_dirty=False))
        save_loaded_ok = bool(eal.save_loaded_asset(duplicated, only_if_is_dirty=False))
        out["save_asset"] = save_ok
        out["save_loaded_asset"] = save_loaded_ok

        disk_path = project_root / "Content" / "Chaoge" / "Cast" / (DEST_NAME + ".uasset")
        out["disk_path"] = str(disk_path)
        out["disk_exists"] = disk_path.is_file()
        out["disk_bytes"] = disk_path.stat().st_size if disk_path.is_file() else 0

        loaded = eal.load_asset(DEST_PATH)
        out["reload_ok"] = bool(loaded)
        if loaded:
            for prop in ("has_face_dna_blendshapes", "has_high_resolution_textures"):
                try:
                    out[prop] = bool(loaded.get_editor_property(prop))
                except Exception as exc:
                    out[prop] = "ERR:" + repr(exc)
        out["success"] = bool(out["reload_ok"] and out["disk_exists"] and out["distinct_from_source"])
        out["next_step"] = (
            "candidate_created_locally_as_unrigged_preset; do_not_submit_cloud_requests_from_this_stage; "
            "await explicit user authorization for official binding/texture-source step, then run build_optimized_low.py"
        )
    except Exception:
        out["error"] = traceback.format_exc()
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        unreal.log("[WenwangPreset] wrote " + str(report_path))
    except Exception as exc:
        unreal.log_warning("[WenwangPreset] report write failed: " + repr(exc))
    unreal.log("[WenwangPreset] success=%s preset=%s" % (out.get("success"), out.get("preset_key")))


try:
    main()
except Exception:
    unreal.log_warning("[WenwangPreset] fatal: " + traceback.format_exc())
