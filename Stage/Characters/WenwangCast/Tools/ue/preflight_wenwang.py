# -*- coding: utf-8 -*-
"""Read-only preflight for the Wenwang real-MetaHuman integration (resident UE session only).

This script NEVER creates/saves/deletes assets, NEVER logs in, NEVER calls Fab/cloud APIs,
and NEVER calls rigging/texture/build functions. It only reads local files and the asset registry,
then writes Stage/Characters/WenwangCast/Docs/ue_preflight_report.json.

Run later inside the resident editor via the project's verified resident MCP runner or `py`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import traceback

import unreal

CANDIDATE = "/Game/Chaoge/Cast/MHC_Wenwang_Candidate"
BUILT_ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
WARDROBE_ROOT = "/Game/Chaoge/WenwangCast/Wardrobe"
WARDROBE_MATERIAL = WARDROBE_ROOT + "/M_WenwangWardrobe"
BO_PROTECTED = [
    "/Game/Chaoge/Cast/MHC_Bo_Candidate",
    "/Game/Chaoge/Cast/MH_Bo_Optimized",
    "/Game/Chaoge/Wardrobe/M_BoWardrobe",
]
REQUIRED_ENGINE_REL = [
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Stand_Idle_Loop.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Run_Loop_F.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/TemplateAnimations/Expression_Loops/AngerB/mhc_mh002_fmn_f_facialloop_angry_m_s001.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/TemplateAnimations/Expression_Loops/FearB/mhc_mh002_fmn_f_facialloop_fear_m_s001.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/TemplateAnimations/Expression_Loops/HappyB/ue_mh002_fmn_f_facialloop_happy_m_s001.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/TemplateAnimations/Expression_Loops/SadB/mhc_mh002_fmn_f_facialloop_sad_m_s001.uasset",
    "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Animation/TemplateAnimations/Expression_Loops/SurpriseB/mhc_mh002_fmn_f_facialloop_surprise_m_s001.uasset",
]


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    out = {"started": started, "read_only": True, "upload_or_cloud_apis_called": [], "success": False}
    project_root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    stage = project_root / "Stage" / "Characters" / "WenwangCast"
    report_path = stage / "Docs" / "ue_preflight_report.json"
    try:
        out["project_dir"] = str(project_root)
        out["uproject_exists"] = (project_root / "ThreeBody.uproject").is_file()
        if not out["uproject_exists"]:
            raise RuntimeError("ThreeBody.uproject not found under project_dir")
        engine_root = pathlib.Path(unreal.Paths.engine_dir()).resolve()
        out["engine_dir"] = str(engine_root)
        cfg = json.loads((stage / "Selection" / "build_choice.json").read_text(encoding="utf-8"))
        registry = cfg.get("preset_registry", {})
        selected = str(cfg.get("preset", "") or "").strip().lower()
        confirmed = bool(cfg.get("operator_confirmed", False))
        out["selection"] = {"preset": selected or None, "operator_confirmed": confirmed}

        presets = {}
        for key, entry in sorted(registry.items()):
            p = engine_root / entry["engine_rel_file"]
            actual = {"ue_preset": entry.get("ue_preset"), "file_exists": p.is_file()}
            if p.is_file():
                actual["bytes"] = p.stat().st_size
                actual["bytes_match"] = actual["bytes"] == int(entry.get("expected_bytes", -1))
                actual["sha256"] = sha256(p)
                actual["sha256_match"] = actual["sha256"] == entry.get("expected_sha256")
            presets[key] = actual
        out["presets"] = presets
        out["selected_preset_valid"] = selected in registry and bool(presets.get(selected, {}).get("file_exists"))
        if selected == "bo":
            raise RuntimeError("Bo preset is forbidden for Wenwang")

        engine_files = {}
        for rel in REQUIRED_ENGINE_REL:
            p = engine_root / rel
            engine_files[rel] = {"exists": p.is_file(), "bytes": p.stat().st_size if p.is_file() else 0}
        if out["selected_preset_valid"]:
            for g in registry[selected].get("expected_source_grooms", []):
                base = engine_root / "Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Grooms/Bindings"
                hits = list(base.rglob(g + ".uasset")) if base.is_dir() else []
                engine_files["groom:" + g] = {"exists": bool(hits), "bytes": hits[0].stat().st_size if hits else 0}
        out["engine_files"] = engine_files
        out["engine_files_all_present"] = all(v["exists"] for v in engine_files.values())

        eal = unreal.EditorAssetLibrary
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        out["wardrobe"] = {
            "material_exists": bool(eal.does_asset_exist(WARDROBE_MATERIAL)),
            "textures_exist": {n: bool(eal.does_asset_exist(WARDROBE_ROOT + "/Textures/" + n))
                               for n in ("T_WenwangWardrobe_BC", "T_WenwangWardrobe_N", "T_WenwangWardrobe_ORM")},
        }
        out["stage_assets_present"] = {
            "textures_png": {n: (stage / "Assets" / "Textures" / n).is_file()
                             for n in ("T_WenwangWardrobe_BC.png", "T_WenwangWardrobe_N.png", "T_WenwangWardrobe_ORM.png")},
        }
        out["protected_bo_assets_exist"] = {p: bool(eal.does_asset_exist(p)) for p in BO_PROTECTED}
        out["built_asset_count"] = len(ar.get_assets_by_path(BUILT_ROOT, recursive=True, include_only_on_disk_assets=True)) if eal.does_directory_exist(BUILT_ROOT) else 0
        out["built_root_exists"] = bool(eal.does_directory_exist(BUILT_ROOT))

        cand_exists = bool(eal.does_asset_exist(CANDIDATE))
        out["candidate"] = {"path": CANDIDATE, "exists": cand_exists}
        if cand_exists:
            cand = eal.load_asset(CANDIDATE)
            out["candidate"]["class"] = cand.get_class().get_name() if cand else None
            if cand:
                for prop in ("has_face_dna_blendshapes", "has_high_resolution_textures"):
                    try:
                        out["candidate"][prop] = bool(cand.get_editor_property(prop))
                    except Exception as exc:
                        out["candidate"][prop] = "ERR:" + repr(exc)
                try:
                    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
                    out["candidate"]["can_build_meta_human"] = bool(sub.can_build_meta_human(cand, False)) if sub else None
                except Exception as exc:
                    out["candidate"]["can_build_meta_human"] = "ERR:" + repr(exc)
        out["ready_for_local_duplicate"] = bool(
            out["selected_preset_valid"] and confirmed and not cand_exists
            and presets.get(selected, {}).get("bytes_match") and presets.get(selected, {}).get("sha256_match"))
        out["candidate_ready_for_local_build"] = bool(
            cand_exists and out["candidate"].get("has_face_dna_blendshapes") is True
            and out["candidate"].get("has_high_resolution_textures") is True
            and out["candidate"].get("can_build_meta_human") is True and not out["built_root_exists"])
        if out["built_root_exists"]:
            out["next_step"] = "built_assets_already_exist_run_verify_wenwang_asset_and_resident_PIE_validation"
        elif not selected or not confirmed:
            out["next_step"] = "user_must_choose_preset_and_operator_must_arm_Selection/build_choice.json_then_run_duplicate_preset_local"
        elif not cand_exists:
            out["next_step"] = "run_duplicate_preset_local_after_confirming_import_wenwang_wardrobe_ue"
        elif not out["candidate_ready_for_local_build"]:
            out["next_step"] = "candidate_is_local_unrigged_preset_wait_for_explicit_user_authorization_for_official_binding_and_texture_source_step_outside_this_stage"
        else:
            out["next_step"] = "run_build_optimized_low_then_verify_wenwang_asset"
        out["success"] = True
    except Exception:
        out["error"] = traceback.format_exc()
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        unreal.log("[WenwangPreflight] wrote " + str(report_path))
    except Exception as exc:
        unreal.log_warning("[WenwangPreflight] report write failed: " + repr(exc))
    unreal.log("[WenwangPreflight] success=%s ready_dup=%s ready_build=%s" % (
        out.get("success"), out.get("ready_for_local_duplicate"), out.get("candidate_ready_for_local_build")))


try:
    main()
except Exception:
    unreal.log_warning("[WenwangPreflight] fatal: " + traceback.format_exc())
