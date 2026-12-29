# -*- coding: utf-8 -*-
"""Assemble Wenwang with the official UE Optimized/Low pipeline copy capped to 2K non-VT.

Same candidate, same official Low pipeline graph/structure, same output paths/name:
  candidate: /Game/Chaoge/Cast/MHC_Wenwang_Candidate (never modified/saved)
  build root: /Game/Chaoge/Cast/MH_Wenwang_Optimized
  name: Wenwang_UE_Optimized_Low
  common: .../Common

Memory-restricted execution (all temporary, process-local, restored immediately):
  1) official copied pipeline BP_Wenwang_BudgetLow2K is selected for the single
     build_meta_human call by temporarily replacing Low in the in-memory CDO map
     UMetaHumanCharacterPaletteProjectSettings.DefaultCharacterLegacyPipelines
     (Python cannot write bare-UPROPERTY FMetaHumanCharacterEditorBuildParameters::PipelineOverride;
      config files are NEVER saved and hashes are checked before/after).
  2) official cvars during the call:
       mh.Assembly.EnableGCOnTextureBaking 1
       Editor.AsyncTextureCompilationMaxConcurrency 1
       Editor.AsyncAssetCompilationMaxConcurrency 1
       Editor.AsyncAssetCompilationMaxMemoryUsage 2   (GB)
  3) copied baking settings disable VT output; body overrides cap BC/N/SRMF at 2K and Scatter at 512;
     face Low overrides cap head LOD5to7 at 1K / Scatter 256.

After build_meta_human returns/raises (non-fatal ControlRig message tolerated as with Bo),
restores project-settings map and cvars, verifies restoration + unchanged protected hashes,
saves the new build root via EditorAssetLibrary.save_directory, and writes hash manifests/reports
under Saved/AssemblyBudget/. Never launches/closes processes or opens windows/previews.
Does NOT repeat any cloud request (candidate is already rigged+textured on disk).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import traceback

import unreal

PROJECT_ROOT = pathlib.Path(unreal.Paths.project_dir()).resolve()
OUT_DIR = PROJECT_ROOT / "Saved" / "AssemblyBudget"
STAMP = time.strftime("%Y%m%d_%H%M%S", time.localtime())
REPORT_PATH = OUT_DIR / "build_budget_low_latest.json"
MANIFEST_PATH = OUT_DIR / ("built_files_manifest_budget_%s.json" % STAMP)

CANDIDATE = "/Game/Chaoge/Cast/MHC_Wenwang_Candidate"
BUILD_ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
NAME_OVERRIDE = "Wenwang_UE_Optimized_Low"
COMMON_FOLDER = BUILD_ROOT + "/Common"
BUDGET_ROOT = "/Game/Chaoge/Cast/AssemblyBudget"
PIPELINE_ASSET = BUDGET_ROOT + "/BP_Wenwang_BudgetLow2K"
BODY_SETTINGS = BUDGET_ROOT + "/Wenwang_BodyBaking_2K_NoVT"
FACE_SETTINGS = BUDGET_ROOT + "/Wenwang_FaceBaking_2K_NoVT"
BUDGET_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/AssemblyBudget"
BUILD_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MH_Wenwang_Optimized"
CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset"
CANDIDATE_SHA = "b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09"
CANDIDATE_BYTES = 146662465
BO_CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset"
BO_CANDIDATE_SHA = "7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a"

CVAR_TARGETS = {
    "mh.Assembly.EnableGCOnTextureBaking": 1,
    "Editor.AsyncTextureCompilationMaxConcurrency": 1,
    "Editor.AsyncAssetCompilationMaxConcurrency": 1,
    "Editor.AsyncAssetCompilationMaxMemoryUsage": 2,  # GB
}
PALETTE_SETTINGS_CLASS_PATH = "/Script/MetaHumanCharacterPalette.MetaHumanCharacterPaletteProjectSettings"
PALETTE_SETTINGS_CDO_PATH = "/Script/MetaHumanCharacterPalette.Default__MetaHumanCharacterPaletteProjectSettings"


def sha256_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def obj_path(o):
    if o is None:
        return None
    try:
        return o.get_path_name()
    except Exception:
        return str(o)


def safe_get(o, prop, default=None):
    try:
        return o.get_editor_property(prop)
    except Exception as exc:
        return "ERR:" + repr(exc)


def soft_matches(v, package_path):
    if v is None:
        return False
    try:
        p = v.get_path_name()
        if p and (p == package_path or p.startswith(package_path + ".")):
            return True
    except Exception:
        pass
    return package_path in str(v)


def enum_num(v):
    try:
        return int(v.value)
    except Exception:
        pass
    try:
        return int(v)
    except Exception:
        return None


def map_plain(m):
    out = {}
    try:
        for k, v in dict(m).items():
            n = enum_num(v)
            out[str(k)] = n if n is not None else str(v)
    except Exception as exc:
        return {"ERR": repr(exc)}
    return out


def get_console_int(name):
    try:
        return int(unreal.SystemLibrary.get_console_variable_int_value(name))
    except Exception as exc:
        return "ERR:" + repr(exc)


def set_console_int(name, value):
    unreal.SystemLibrary.execute_console_command(None, "%s %d" % (name, int(value)))
    return get_console_int(name)


def config_hashes():
    out = {}
    cfg = PROJECT_ROOT / "Config"
    if cfg.is_dir():
        for p in sorted(cfg.rglob("*")):
            if p.is_file():
                out[p.relative_to(PROJECT_ROOT).as_posix()] = {
                    "bytes": p.stat().st_size,
                    "sha256": sha256_file(p),
                }
    return out


def get_palette_settings_cdo():
    """Load the UMetaHumanCharacterPaletteProjectSettings CDO using official Python object lookup.

    The class has no BlueprintType/PythonType metadata, so unreal.MetaHumanCharacterPaletteProjectSettings
    is not exposed as a module attribute (confirmed by Saved/ResidentReview/mhc_api_docs.json);
    load_class/find_object/load_object return a wrapper around the CDO whose reflected properties can
    still be accessed by their raw C++ property name via get_editor_property/set_editor_property.
    """
    cls = getattr(unreal, "MetaHumanCharacterPaletteProjectSettings", None)
    if cls is not None:
        try:
            return unreal.get_default_object(cls), "unreal.MetaHumanCharacterPaletteProjectSettings"
        except Exception:
            pass
    tried = []
    try:
        cls2 = unreal.load_class(None, PALETTE_SETTINGS_CLASS_PATH)
        if cls2:
            return unreal.get_default_object(cls2), "load_class"
        tried.append("load_class returned None")
    except Exception as exc:
        tried.append("load_class:" + repr(exc))
    for fname in ("find_object", "load_object"):
        try:
            cls_obj = getattr(unreal, fname)(None, PALETTE_SETTINGS_CLASS_PATH)
            if cls_obj:
                return unreal.get_default_object(cls_obj), fname + "(class)+get_default_object"
            tried.append(fname + "(class) returned None")
        except Exception as exc:
            tried.append(fname + "(class):" + repr(exc))
    for fname in ("find_object", "load_object"):
        try:
            obj = getattr(unreal, fname)(None, PALETTE_SETTINGS_CDO_PATH)
            if obj:
                return obj, fname
            tried.append(fname + " returned None")
        except Exception as exc:
            tried.append(fname + ":" + repr(exc))
    raise RuntimeError("cannot access UMetaHumanCharacterPaletteProjectSettings CDO: " + "; ".join(tried))


def read_cdo_pipeline_map(cdo):
    last = None
    for prop_name in ("DefaultCharacterLegacyPipelines", "default_character_legacy_pipelines"):
        try:
            m = cdo.get_editor_property(prop_name)
            if m is not None:
                return m, prop_name
        except Exception as exc:
            last = exc
    raise RuntimeError("cannot read DefaultCharacterLegacyPipelines from palette CDO: %r" % (last,))


def write_cdo_pipeline_map(cdo, prop_name, value):
    try:
        cdo.set_editor_property(prop_name, value, unreal.PropertyAccessChangeNotifyMode.NEVER)
    except TypeError:
        cdo.set_editor_property(prop_name, value)


def verify_budget_assets():
    """Verify the copied pipeline + settings invariants before any build starts."""
    eal = unreal.EditorAssetLibrary
    bp = eal.load_asset(PIPELINE_ASSET)
    body_obj = eal.load_asset(BODY_SETTINGS)
    face_obj = eal.load_asset(FACE_SETTINGS)
    if not bp or not body_obj or not face_obj:
        raise RuntimeError("budget pipeline/settings asset missing; run ue_prepare_budget_pipeline.py first")
    gen_cls = bp.generated_class()
    if not gen_cls:
        raise RuntimeError("budget pipeline has no generated class")
    cdo = unreal.get_default_object(gen_cls)
    ep = cdo.get_editor_property("EditorPipeline")
    if not ep:
        raise RuntimeError("budget pipeline has no editor pipeline")
    if safe_get(ep, "bBakeMaterials") is not True:
        raise RuntimeError("budget pipeline bake_materials is not true")
    mbo = ep.get_editor_property("MaterialBakingOptions")
    face_opts = mbo.get_editor_property("FaceBakingOptions")
    body_opts = mbo.get_editor_property("BodyBakingOptions")
    if not soft_matches(face_opts.get_editor_property("BakingSettings"), FACE_SETTINGS):
        raise RuntimeError("face baking settings is not the budget copy")
    if not soft_matches(body_opts.get_editor_property("BakingSettings"), BODY_SETTINGS):
        raise RuntimeError("body baking settings is not the budget copy")
    body_ov = map_plain(body_opts.get_editor_property("TextureResolutionsOverrides"))
    face_ov = map_plain(face_opts.get_editor_property("TextureResolutionsOverrides"))
    for k in ("T_Body_BC", "T_Body_N", "T_Body_SRMF"):
        if body_ov.get(k) != 2048:
            raise RuntimeError("body override %s expected 2048 got %r" % (k, body_ov.get(k)))
    if not isinstance(body_ov.get("T_Body_Scatter"), int) or body_ov["T_Body_Scatter"] > 512:
        raise RuntimeError("T_Body_Scatter override must be <=512, got %r" % body_ov.get("T_Body_Scatter"))
    for k in ("T_Head_LOD5to7_BC", "T_Head_LOD5to7_N", "T_Head_LOD5to7_SRMF"):
        if not isinstance(face_ov.get(k), int) or face_ov[k] > 1024:
            raise RuntimeError("head override %s must be <=1024, got %r" % (k, face_ov.get(k)))
    for label, obj in (("body", body_obj), ("face", face_obj)):
        graphs = list(obj.get_editor_property("TextureGraphs") or [])
        for g in graphs:
            for o in list(safe_get(g, "OutputTextures") or []):
                if safe_get(o, "bOutputsVirtualTexture") is not False:
                    raise RuntimeError("%s output %s VT flag is not false" % (label, safe_get(o, "OutputTextureName")))
        for m in list(safe_get(obj, "BakedMaterials") or []):
            if safe_get(m, "bOutputsMaterialWithVirtualTextures") is not False:
                raise RuntimeError("%s baked material %s VT flag is not false" % (label, safe_get(m, "PrimaryMaterialSlotName")))
            if safe_get(m, "Material") is None:
                raise RuntimeError("%s baked material %s non-VT source is null" % (label, safe_get(m, "PrimaryMaterialSlotName")))
    return {
        "pipeline": PIPELINE_ASSET,
        "generated_class": gen_cls.get_path_name(),
        "body_overrides": body_ov,
        "face_overrides": face_ov,
        "max_texture_resolutions_face": map_plain(
            ep.get_editor_property("MaxTextureResolutions").get_editor_property("Face")),
    }


out = {
    "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
    "success": False,
}


def main():
    global out
    out = {
        "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "project_root": str(PROJECT_ROOT),
        "report_path": str(REPORT_PATH),
        "manifest_path": str(MANIFEST_PATH),
        "steps": [],
        "success": False,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # --- preflight guards ---
    if not (PROJECT_ROOT / "docs/UE5/IDLE_RESCUE_RESULT.md").is_file():
        out["handoff_doc_note"] = "docs/UE5/IDLE_RESCUE_RESULT.md not present; continuing because operator explicitly ran this budget script"
    if not CANDIDATE_DISK.is_file() or CANDIDATE_DISK.stat().st_size != CANDIDATE_BYTES or sha256_file(CANDIDATE_DISK) != CANDIDATE_SHA:
        raise RuntimeError("candidate disk hash/bytes mismatch before build")
    if not BO_CANDIDATE_DISK.is_file() or sha256_file(BO_CANDIDATE_DISK) != BO_CANDIDATE_SHA:
        raise RuntimeError("Bo candidate disk hash mismatch before build")
    out["config_hashes_before"] = config_hashes()
    out["prechange"] = {
        "candidate_bytes": CANDIDATE_DISK.stat().st_size,
        "candidate_sha256": sha256_file(CANDIDATE_DISK),
        "bo_candidate_sha256": sha256_file(BO_CANDIDATE_DISK),
        "configuration_files": out["config_hashes_before"],
        "budget_assets": {
            p.relative_to(BUDGET_DISK).as_posix(): {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
            for p in sorted(BUDGET_DISK.rglob("*")) if p.is_file()
        } if BUDGET_DISK.is_dir() else {},
    }
    eal = unreal.EditorAssetLibrary
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    if eal.does_directory_exist(BUILD_ROOT) or ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=False):
        raise RuntimeError("refusing to overwrite existing build root registry: " + BUILD_ROOT)
    if BUILD_DISK.exists():
        raise RuntimeError("refusing to overwrite existing build root disk: " + str(BUILD_DISK))
    out["budget_asset_verify"] = verify_budget_assets()
    out["steps"].append({"step": "preflight_and_budget_verify_ok", "time": time.strftime("%H:%M:%S")})

    asset = eal.load_asset(CANDIDATE)
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    if not asset or not sub:
        raise RuntimeError("candidate or MetaHumanCharacterEditorSubsystem unavailable")
    out["asset"] = asset.get_path_name()
    out["asset_class"] = asset.get_class().get_name()
    out["has_face_dna_blendshapes"] = bool(safe_get(asset, "has_face_dna_blendshapes"))
    out["has_high_resolution_textures"] = bool(safe_get(asset, "has_high_resolution_textures"))
    out["is_object_added_for_editing"] = bool(sub.is_object_added_for_editing(asset))
    if not out["is_object_added_for_editing"]:
        added = bool(sub.try_add_object_to_edit(asset))
        out["try_add_object_to_edit"] = added
        out["is_object_added_for_editing"] = bool(sub.is_object_added_for_editing(asset))
    out["can_build_before"] = bool(sub.can_build_meta_human(asset, True))
    if not (
        out["has_face_dna_blendshapes"] is True
        and out["has_high_resolution_textures"] is True
        and out["can_build_before"]
        and out["is_object_added_for_editing"]
    ):
        raise RuntimeError("candidate not ready for budget assembly (rig/texture state/flags failed)")

    params = unreal.MetaHumanCharacterEditorBuildParameters()
    params.set_editor_property("pipeline_type", unreal.MetaHumanDefaultPipelineType.OPTIMIZED)
    params.set_editor_property("pipeline_quality", unreal.MetaHumanQualityLevel.LOW)
    params.set_editor_property("animation_system_name", "AnimBP")
    params.set_editor_property("absolute_build_path", BUILD_ROOT)
    params.set_editor_property("name_override", NAME_OVERRIDE)
    params.set_editor_property("common_folder_path", COMMON_FOLDER)
    params.set_editor_property("enable_wardrobe_item_validation", True)
    out["build_params"] = {k: str(v) for k, v in params.to_dict().items()}

    # --- temporary process-local setup ---
    ps, ps_access = get_palette_settings_cdo()
    out["project_settings_access"] = ps_access
    out["project_settings_cdo"] = obj_path(ps)
    orig_map, ps_prop_name = read_cdo_pipeline_map(ps)
    out["project_settings_property_name_used"] = ps_prop_name
    orig_items = [(k, v) for k, v in dict(orig_map).items()]
    low_key = None
    for k, _v in orig_items:
        try:
            if k == unreal.MetaHumanQualityLevel.LOW:
                low_key = k
                break
        except Exception:
            pass
        if "LOW" in str(k).upper():
            low_key = k
            break
    if low_key is None:
        raise RuntimeError("LOW key not found in DefaultCharacterLegacyPipelines: %r" % [str(k) for k, _ in orig_items])
    orig_low = dict(orig_items)[low_key]
    orig_low_path = orig_low.get_path_name() if hasattr(orig_low, "get_path_name") else str(orig_low)
    out["project_settings_pipeline_original_low"] = orig_low_path
    if "BP_DefaultLegacyPipeline_Low" not in orig_low_path:
        raise RuntimeError("unexpected original Low pipeline class (refusing in-memory swap): " + orig_low_path)

    bp = eal.load_asset(PIPELINE_ASSET)
    pipeline_cls = bp.generated_class() if bp else None
    if not pipeline_cls:
        raise RuntimeError("cannot load budget pipeline generated class")
    budget_cls_path = pipeline_cls.get_path_name()
    if "BP_Wenwang_BudgetLow2K" not in budget_cls_path:
        raise RuntimeError("unexpected budget pipeline class path: " + budget_cls_path)
    out["project_settings_pipeline_budget_class"] = budget_cls_path

    orig_cvars = {}
    set_cvars = {}
    swap_applied = False
    build_exception = None
    try:
        # swap Low entry in memory only; NEVER save config
        low_index = None
        for i, (k, v) in enumerate(orig_items):
            if k == low_key or str(k) == str(low_key):
                low_index = i
                break
        new_map = {}
        for k, v in orig_items:
            new_map[k] = pipeline_cls if (k == low_key or str(k) == str(low_key)) else v
        if not any(str(k) == str(low_key) for k in new_map.keys()):
            new_map[str(low_key)] = pipeline_cls
        write_cdo_pipeline_map(ps, ps_prop_name, new_map)
        swap_applied = True
        rb_map = ps.get_editor_property(ps_prop_name)
        rb_low = None
        for k, v in dict(rb_map).items():
            if str(k) == str(low_key):
                rb_low = v
                break
        rb_low_path = rb_low.get_path_name() if hasattr(rb_low, "get_path_name") else str(rb_low)
        out["pipeline_swap_readback"] = rb_low_path
        if "BP_Wenwang_BudgetLow2K" not in rb_low_path:
            raise RuntimeError("in-memory Low pipeline swap readback failed: " + rb_low_path)
        out["steps"].append({"step": "pipeline_swap_applied_in_memory", "time": time.strftime("%H:%M:%S")})

        for name, target in CVAR_TARGETS.items():
            orig_cvars[name] = get_console_int(name)
            if not isinstance(orig_cvars[name], int):
                set_cvars[name] = {"target": target, "readback": orig_cvars[name], "skipped": "original unavailable"}
                continue
            got = set_console_int(name, target)
            set_cvars[name] = {"target": target, "readback": got}
            if got != target:
                raise RuntimeError("cvar %s failed to set %s -> %r" % (name, target, got))
        # ensure GC during texture baking if cvar was ERR/missing; already target 1
        out["cvars_before"] = orig_cvars
        out["cvars_during"] = set_cvars
        out["steps"].append({"step": "memory_cvars_set", "time": time.strftime("%H:%M:%S")})

        out["start_time"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        out["start_time_ns"] = time.time_ns()
        out["steps"].append({"step": "build_call_start", "time": time.strftime("%H:%M:%S")})
        try:
            sub.build_meta_human(asset, params)
        except Exception:
            build_exception = traceback.format_exc()
            out["build_exception"] = build_exception
        out["end_time"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        out["end_time_ns"] = time.time_ns()
        out["duration_seconds"] = round((out["end_time_ns"] - out["start_time_ns"]) / 1e9, 3)
        out["steps"].append({"step": "build_call_returned_or_raised", "time": time.strftime("%H:%M:%S")})
    finally:
        # restore cvars first
        restore_errors = []
        for name, orig in orig_cvars.items():
            try:
                got = set_console_int(name, orig if isinstance(orig, int) else 0)
                if isinstance(orig, int) and got != orig:
                    restore_errors.append("%s restore %s -> %r" % (name, orig, got))
            except Exception as exc:
                restore_errors.append("%s restore exception %r" % (name, exc))
        # restore project settings map exactly as snapshot
        try:
            restore_map = {k: v for k, v in orig_items}
            write_cdo_pipeline_map(ps, ps_prop_name, restore_map)
            rb = ps.get_editor_property(ps_prop_name)
            rb_low_path = None
            for k, v in dict(rb).items():
                if str(k) == str(low_key):
                    rb_low_path = v.get_path_name() if hasattr(v, "get_path_name") else str(v)
                    break
            out["project_settings_pipeline_restore_readback"] = rb_low_path
            out["project_settings_pipeline_restored"] = bool(rb_low_path == orig_low_path)
            if not out["project_settings_pipeline_restored"]:
                restore_errors.append("pipeline map restore mismatch: %r != %r" % (rb_low_path, orig_low_path))
        except Exception as exc:
            restore_errors.append("pipeline map restore exception %r" % (exc,))
        out["cvars_after"] = {n: get_console_int(n) for n in CVAR_TARGETS}
        out["cvar_restore_ok"] = all(
            (not isinstance(orig_cvars.get(n), int)) or out["cvars_after"].get(n) == orig_cvars.get(n)
            for n in CVAR_TARGETS
        )
        out["restore_errors"] = restore_errors
        out["temporary_state_restored"] = bool(
            out.get("project_settings_pipeline_restored") and out["cvar_restore_ok"] and not restore_errors
        )
        out["steps"].append({"step": "temporary_state_restored", "time": time.strftime("%H:%M:%S")})

    # --- inspect produced assets / save ---
    assets = ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=False)
    out["built_asset_count_in_memory"] = len(assets)
    by_class = {}
    for a in assets:
        cls = str(a.asset_class_path.asset_name)
        by_class.setdefault(cls, []).append(str(a.package_name))
    out["built_assets_by_class"] = {k: sorted(v) for k, v in sorted(by_class.items())}
    out["built_package_names"] = sorted(str(a.package_name) for a in assets)
    if len(assets) == 0:
        raise RuntimeError("build produced zero assets in memory; build_exception=%r" % (out.get("build_exception"),))

    out["save_directory_start"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    t_save = time.time_ns()
    out["save_directory_returned"] = bool(eal.save_directory(BUILD_ROOT, only_if_is_dirty=False, recursive=True))
    out["save_seconds"] = round((time.time_ns() - t_save) / 1e9, 3)
    out["steps"].append({"step": "save_directory_done", "time": time.strftime("%H:%M:%S")})
    out["on_disk_asset_count"] = len(ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=True))
    out["metahumans_dir_exists"] = (PROJECT_ROOT / "Content/MetaHumans").exists()

    file_hashes = {}
    all_files = []
    if BUILD_DISK.is_dir():
        for p in sorted(BUILD_DISK.rglob("*")):
            if p.is_file():
                rel = p.relative_to(BUILD_DISK).as_posix()
                item = {
                    "bytes": p.stat().st_size,
                    "sha256": sha256_file(p),
                    "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime)),
                }
                file_hashes[rel] = item
                all_files.append({"path": rel, "bytes": p.stat().st_size})
    out["disk_file_count"] = len(all_files)
    out["disk_total_bytes"] = sum(x["bytes"] for x in all_files)
    out["disk_largest_files"] = sorted(all_files, key=lambda x: x["bytes"], reverse=True)[:20]
    MANIFEST_PATH.write_text(json.dumps({
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        "root": str(BUILD_DISK),
        "file_count": len(file_hashes),
        "files": file_hashes,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # protected checks after build
    out["protected_after"] = {
        "candidate_bytes": CANDIDATE_DISK.stat().st_size if CANDIDATE_DISK.is_file() else 0,
        "candidate_sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
        "bo_candidate_sha256": sha256_file(BO_CANDIDATE_DISK) if BO_CANDIDATE_DISK.is_file() else None,
        "config_hashes": config_hashes(),
    }
    out["candidate_intact"] = bool(
        out["protected_after"]["candidate_sha256"] == CANDIDATE_SHA
        and out["protected_after"]["candidate_bytes"] == CANDIDATE_BYTES
    )
    out["bo_intact"] = out["protected_after"]["bo_candidate_sha256"] == BO_CANDIDATE_SHA
    out["config_unchanged"] = out["protected_after"]["config_hashes"] == out["config_hashes_before"]
    out["success"] = bool(
        out["temporary_state_restored"]
        and out["candidate_intact"]
        and out["bo_intact"]
        and out["config_unchanged"]
        and out["save_directory_returned"]
        and out["on_disk_asset_count"] > 0
        and out["disk_file_count"] > 0
        and not out["metahumans_dir_exists"]
    )
    out["next_step"] = "run Stage/Characters/AssemblyBudget/ue_verify_budget_assembly.py read-only; then release editing with Saved/WenwangMHC/ue_step8_release_editing.py"


try:
    main()
except Exception:
    out["success"] = False
    out["error"] = traceback.format_exc()
out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
OUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_BUILD_BUDGET_LOW " + str(REPORT_PATH))
print(json.dumps({
    "success": out.get("success"),
    "report": str(REPORT_PATH),
    "manifest": str(MANIFEST_PATH),
    "elapsed_s": out.get("duration_seconds"),
    "built_in_memory": out.get("built_asset_count_in_memory"),
    "on_disk": out.get("on_disk_asset_count"),
    "temporary_state_restored": out.get("temporary_state_restored"),
    "candidate_intact": out.get("candidate_intact"),
    "config_unchanged": out.get("config_unchanged"),
    "error": out.get("error"),
}, ensure_ascii=False, default=str))
