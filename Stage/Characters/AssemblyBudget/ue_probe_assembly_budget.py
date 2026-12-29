# -*- coding: utf-8 -*-
"""READ-ONLY probe of the official Low pipeline and candidate before any budget change.

Run inside the resident UE 5.9 editor via Stage/Characters/AssemblyBudget/run_resident_script.py.
Never saves, creates, modifies or deletes assets; never opens windows/previews; never
leaves the editor. Writes only Saved/AssemblyBudget/probe_latest.json and returns a summary.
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
OUT_PATH = OUT_DIR / "probe_latest.json"
CANDIDATE = "/Game/Chaoge/Cast/MHC_Wenwang_Candidate"
CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset"
DEFAULT_LOW_PIPELINE = "/MetaHumanCharacter/BuildPipeline/BP_DefaultLegacyPipeline_Low"
DEFAULT_BODY_SETTINGS = "/MetaHumanCharacter/TextureGraphs/BodyDefaultMaterialBakingSettings_sRGB"
DEFAULT_FACE_SETTINGS = "/MetaHumanCharacter/TextureGraphs/FaceDefaultMaterialBakingSettings_sRGB"
BUDGET_ROOT = "/Game/Chaoge/Cast/AssemblyBudget"
BUILD_ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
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


def enum_info(v):
    out = {"str": str(v)}
    try:
        out["name"] = str(v.name)
    except Exception:
        pass
    try:
        out["value"] = int(v.value)
    except Exception:
        pass
    return out


def map_summary(m):
    out = {}
    try:
        for k, v in dict(m).items():
            if hasattr(v, "value"):
                out[str(k)] = enum_info(v)
            else:
                out[str(k)] = obj_path(v) if hasattr(v, "get_path_name") else str(v)
    except Exception as exc:
        return {"ERR": repr(exc)}
    return out


def summarize_baking_options(o):
    bs = safe_get(o, "BakingSettings")
    overrides = safe_get(o, "TextureResolutionsOverrides")
    return {
        "baking_settings": obj_path(bs) if bs is not None else None,
        "texture_resolutions_overrides": map_summary(overrides),
    }


def summarize_editor_pipeline(ep):
    mbo = safe_get(ep, "MaterialBakingOptions")
    face_opts = safe_get(mbo, "FaceBakingOptions") if mbo is not None else None
    body_opts = safe_get(mbo, "BodyBakingOptions") if mbo is not None else None
    mtr = safe_get(ep, "MaxTextureResolutions")
    face_mtr = safe_get(mtr, "Face") if mtr is not None else None
    lod = safe_get(ep, "LODProperties")
    return {
        "editor_pipeline_class": ep.get_class().get_name() if ep else None,
        "editor_pipeline_path": obj_path(ep),
        "bake_materials": safe_get(ep, "bBakeMaterials"),
        "material_baking_options": {
            "face": summarize_baking_options(face_opts) if face_opts is not None else None,
            "body": summarize_baking_options(body_opts) if body_opts is not None else None,
        },
        "max_texture_resolutions_face": map_summary(face_mtr) if face_mtr is not None else None,
        "lod_properties": {
            "face_lods": safe_get(lod, "FaceLODs") if lod is not None else None,
            "body_lods": safe_get(lod, "BodyLODs") if lod is not None else None,
            "b_override_face": safe_get(lod, "bOverrideFaceLODSettings") if lod is not None else None,
            "b_override_body": safe_get(lod, "bOverrideBodyLODSettings") if lod is not None else None,
        } if lod is not None else None,
        "sample_other_props": {
            "b_scalable_normals": safe_get(ep, "bScalableNormals"),
            "scalable_normals_type": str(safe_get(ep, "ScalableNormalsType")),
        },
    }


def summarize_baking_settings(asset):
    graphs = list(asset.get_editor_property("TextureGraphs") or [])
    outputs = []
    baked = []
    for gi, g in enumerate(graphs):
        tgi = safe_get(g, "TextureGraphInstance")
        for oi, o in enumerate(list(safe_get(g, "OutputTextures") or [])):
            outputs.append({
                "graph_index": gi,
                "output_index": oi,
                "texture_graph_instance": obj_path(tgi),
                "output_texture_name": str(safe_get(o, "OutputTextureName")),
                "output_virtual_texture_name": str(safe_get(o, "OutputVirtualTextureName")),
                "output_texture_folder": str(safe_get(o, "OutputTextureFolder")),
                "output_texture_name_in_graph": str(safe_get(o, "OutputTextureNameInGraph")),
                "outputs_virtual_texture": safe_get(o, "bOutputsVirtualTexture"),
                "output_material_slot_names": [str(x) for x in (safe_get(o, "OutputMaterialSlotNames") or [])],
                "output_material_parameter_name": str(safe_get(o, "OutputMaterialParameterName")),
                "output_material_parameter_name_vt": str(safe_get(o, "OutputMaterialParameterNameVT")),
            })
    for mi, m in enumerate(list(safe_get(asset, "BakedMaterials") or [])):
        mat = safe_get(m, "Material")
        mat_vt = safe_get(m, "MaterialVT")
        baked.append({
            "graph_index": -1,
            "material_index": mi,
            "primary_material_slot_name": str(safe_get(m, "PrimaryMaterialSlotName")),
            "output_material_name": str(safe_get(m, "OutputMaterialName")),
            "output_material_name_vt": str(safe_get(m, "OutputMaterialNameVT")),
            "output_material_folder": str(safe_get(m, "OutputMaterialFolder")),
            "outputs_material_with_virtual_textures": safe_get(m, "bOutputsMaterialWithVirtualTextures"),
            "material": obj_path(mat) if not isinstance(mat, str) else mat,
            "material_vt": obj_path(mat_vt) if not isinstance(mat_vt, str) else mat_vt,
        })
    return {
        "asset_path": obj_path(asset),
        "class": asset.get_class().get_name() if asset else None,
        "generate_texture_graph_instance_assets": safe_get(asset, "bGenerateTextureGraphInstanceAssets"),
        "texture_graph_count": len(graphs),
        "output_texture_count": len(outputs),
        "output_textures": outputs,
        "baked_material_count": len(baked),
        "baked_materials": baked,
    }


def summarize_pipeline_asset(asset_path):
    eal = unreal.EditorAssetLibrary
    out = {"asset_path": asset_path, "exists": bool(eal.does_asset_exist(asset_path))}
    if not out["exists"]:
        return out
    bp = eal.load_asset(asset_path)
    out["asset_class"] = bp.get_class().get_name() if bp else None
    if not bp:
        return out
    gen_cls = None
    try:
        gen_cls = bp.generated_class()
    except Exception as exc:
        out["generated_class_error"] = repr(exc)
    out["generated_class"] = gen_cls.get_path_name() if gen_cls else None
    cdo = unreal.get_default_object(gen_cls) if gen_cls else None
    out["cdo_class"] = cdo.get_class().get_name() if cdo else None
    ep = safe_get(cdo, "EditorPipeline") if cdo else None
    out["editor_pipeline"] = summarize_editor_pipeline(ep) if ep and not isinstance(ep, str) else ep
    return out


def cvars():
    names = [
        "mh.Assembly.EnableGCOnTextureBaking",
        "Editor.AsyncAssetCompilationMaxMemoryUsage",
        "Editor.AsyncAssetCompilationMaxConcurrency",
        "Editor.AsyncTextureCompilationMaxConcurrency",
        "Editor.AsyncTextureCompilation",
    ]
    out = {}
    for n in names:
        try:
            out[n] = int(unreal.SystemLibrary.get_console_variable_int_value(n))
        except Exception as exc:
            out[n] = "ERR:" + repr(exc)
    return out


def get_palette_settings_cdo():
    """Official object lookup for UMetaHumanCharacterPaletteProjectSettings CDO.

    Its UCLASS lacks BlueprintType/PythonType so unreal.MetaHumanCharacterPaletteProjectSettings
    is not a module attribute; load_class/find_object/load_object return an Object wrapper whose
    get_editor_property/set_editor_property still work with the reflected raw property name.
    """
    cls = getattr(unreal, "MetaHumanCharacterPaletteProjectSettings", None)
    if cls is not None:
        try:
            return unreal.get_default_object(cls), "unreal.MetaHumanCharacterPaletteProjectSettings + get_default_object"
        except Exception:
            pass
    try:
        cls2 = unreal.load_class(None, PALETTE_SETTINGS_CLASS_PATH)
        if cls2:
            return unreal.get_default_object(cls2), "load_class + get_default_object"
    except Exception:
        pass
    for fname in ("find_object", "load_object"):
        try:
            cls_obj = getattr(unreal, fname)(None, PALETTE_SETTINGS_CLASS_PATH)
            if cls_obj:
                return unreal.get_default_object(cls_obj), fname + "(class) + get_default_object"
        except Exception:
            pass
    for fname in ("find_object", "load_object"):
        try:
            obj = getattr(unreal, fname)(None, PALETTE_SETTINGS_CDO_PATH)
            if obj:
                return obj, fname + "(" + PALETTE_SETTINGS_CDO_PATH + ")"
        except Exception:
            continue
    return None, "unavailable"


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


out = {
    "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
    "read_only": True,
    "project_root": str(PROJECT_ROOT),
    "no_asset_modified": True,
}
try:
    eal = unreal.EditorAssetLibrary
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)

    out["candidate"] = {
        "path": CANDIDATE,
        "disk_exists": CANDIDATE_DISK.is_file(),
        "disk_bytes": CANDIDATE_DISK.stat().st_size if CANDIDATE_DISK.is_file() else 0,
        "disk_sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
    }
    cand = eal.load_asset(CANDIDATE)
    out["candidate"]["loaded"] = bool(cand)
    if cand:
        out["candidate"]["class"] = cand.get_class().get_name()
        out["candidate"]["has_face_dna_blendshapes"] = bool(safe_get(cand, "has_face_dna_blendshapes"))
        out["candidate"]["has_high_resolution_textures"] = bool(safe_get(cand, "has_high_resolution_textures"))
        try:
            out["candidate"]["is_object_added_for_editing"] = bool(sub.is_object_added_for_editing(cand))
        except Exception as exc:
            out["candidate"]["is_object_added_for_editing"] = "ERR:" + repr(exc)
        try:
            out["candidate"]["can_build_meta_human"] = bool(sub.can_build_meta_human(cand, False))
        except Exception as exc:
            out["candidate"]["can_build_meta_human"] = "ERR:" + repr(exc)

    out["paths"] = {
        "budget_root_exists_ue": bool(eal.does_directory_exist(BUDGET_ROOT)),
        "budget_root_exists_disk": (PROJECT_ROOT / "Content/Chaoge/Cast/AssemblyBudget").exists(),
        "build_root_exists_ue": bool(eal.does_directory_exist(BUILD_ROOT)),
        "build_root_exists_disk": (PROJECT_ROOT / "Content/Chaoge/Cast/MH_Wenwang_Optimized").exists(),
        "cast_assets_on_disk": sorted(
            str(a.package_name)
            for a in ar.get_assets_by_path("/Game/Chaoge/Cast", recursive=True, include_only_on_disk_assets=True)
        ),
    }
    out["default_low_pipeline"] = summarize_pipeline_asset(DEFAULT_LOW_PIPELINE)
    out["budget_low_pipeline"] = summarize_pipeline_asset(BUDGET_ROOT + "/BP_Wenwang_BudgetLow2K")

    for key, path in (
        ("default_body_baking_settings", DEFAULT_BODY_SETTINGS),
        ("default_face_baking_settings", DEFAULT_FACE_SETTINGS),
    ):
        exists = bool(eal.does_asset_exist(path))
        out[key] = {"asset_path": path, "exists": exists}
        if exists:
            a = eal.load_asset(path)
            try:
                out[key]["summary"] = summarize_baking_settings(a)
            except Exception:
                out[key]["error"] = traceback.format_exc()

    out["cvars"] = cvars()
    out["build_params_exposed_props"] = sorted(
        str(k) for k in unreal.MetaHumanCharacterEditorBuildParameters().to_dict().keys()
    )
    try:
        cdo, how = get_palette_settings_cdo()
        pinfo = {"cdo_found": bool(cdo), "how": how, "cdo_path": obj_path(cdo)}
        if cdo:
            pmap, prop_name = read_cdo_pipeline_map(cdo)
            pinfo["property_name_used"] = prop_name
            pinfo["default_character_legacy_pipelines"] = {
                str(k): obj_path(v) if hasattr(v, "get_path_name") else str(v)
                for k, v in dict(pmap).items()
            }
        out["palette_settings_access"] = pinfo
    except Exception:
        out["palette_settings_access"] = {"cdo_found": False, "error": traceback.format_exc()}
    out["success"] = True
except Exception:
    out["success"] = False
    out["error"] = traceback.format_exc()
out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_ASSEMBLY_BUDGET_PROBE " + str(OUT_PATH))
print(json.dumps({
    "success": out.get("success"),
    "report": str(OUT_PATH),
    "candidate_ready": out.get("candidate", {}).get("can_build_meta_human"),
    "default_low_exists": out.get("default_low_pipeline", {}).get("exists"),
    "budget_root_exists": out.get("paths", {}).get("budget_root_exists_ue"),
    "build_root_exists": out.get("paths", {}).get("build_root_exists_ue"),
    "cvars": out.get("cvars"),
}, ensure_ascii=False, default=str))
