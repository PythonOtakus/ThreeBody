# -*- coding: utf-8 -*-
"""READ-ONLY verification of the dedicated AssemblyBudget pipeline/settings copies.

Run inside the resident UE 5.9 editor via Stage/Characters/AssemblyBudget/run_resident_script.py.
Checks that the copied pipeline/baking settings exist and satisfy the budget invariants:
  - all outputs_virtual_texture == False
  - all outputs_material_with_virtual_textures == False
  - Body overrides T_Body_BC/T_Body_N/T_Body_SRMF <= 2K (RES2048), T_Body_Scatter <= 512
  - Head LOD5to7 baked overrides <= 1K (RES1024) / Scatter <= 256
  - MaxTextureResolutions.Face <= 2K
  - material_baking_options soft pointers point to the budget copies (not plugin originals)
  - candidate/Bo/Config/source untouched (hashes)
Never modifies or saves assets. Writes Saved/AssemblyBudget/verify_budget_pipeline.json.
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
OUT_PATH = OUT_DIR / "verify_budget_pipeline.json"
BUDGET_ROOT = "/Game/Chaoge/Cast/AssemblyBudget"
PIPELINE = BUDGET_ROOT + "/BP_Wenwang_BudgetLow2K"
BODY_SETTINGS = BUDGET_ROOT + "/Wenwang_BodyBaking_2K_NoVT"
FACE_SETTINGS = BUDGET_ROOT + "/Wenwang_FaceBaking_2K_NoVT"
CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset"
CANDIDATE_SHA = "b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09"
BO_CANDIDATE_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MHC_Bo_Candidate.uasset"
BO_CANDIDATE_SHA = "7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a"
BUILD_ROOT_DISK = PROJECT_ROOT / "Content/Chaoge/Cast/MH_Wenwang_Optimized"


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


def enum_value(v):
    try:
        return int(v.value)
    except Exception:
        pass
    try:
        return int(v)
    except Exception:
        return -1


def map_to_plain(m):
    out = {}
    try:
        for k, v in dict(m).items():
            out[str(k)] = enum_value(v) if hasattr(v, "value") else (
                obj_path(v) if hasattr(v, "get_path_name") else str(v)
            )
    except Exception as exc:
        return {"ERR": repr(exc)}
    return out


def get_pipeline_objects():
    eal = unreal.EditorAssetLibrary
    bp = eal.load_asset(PIPELINE)
    if not bp:
        raise RuntimeError("budget pipeline asset missing: " + PIPELINE)
    gen_cls = bp.generated_class()
    if not gen_cls:
        raise RuntimeError("budget pipeline has no generated_class: " + PIPELINE)
    cdo = unreal.get_default_object(gen_cls)
    if not cdo:
        raise RuntimeError("budget pipeline CDO missing")
    ep = cdo.get_editor_property("EditorPipeline")
    if not ep:
        raise RuntimeError("budget pipeline CDO editor_pipeline missing")
    return bp, gen_cls, cdo, ep


out = {
    "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
    "read_only": True,
    "success": False,
}
try:
    eal = unreal.EditorAssetLibrary
    out["asset_files_on_disk"] = {}
    budget_disk = PROJECT_ROOT / "Content/Chaoge/Cast/AssemblyBudget"
    if budget_disk.is_dir():
        out["asset_files_on_disk"] = {
            p.relative_to(budget_disk).as_posix(): {
                "bytes": p.stat().st_size,
                "sha256": sha256_file(p),
            }
            for p in sorted(budget_disk.rglob("*")) if p.is_file()
        }

    bp, gen_cls, cdo, ep = get_pipeline_objects()
    mbo = ep.get_editor_property("MaterialBakingOptions")
    face_opts = mbo.get_editor_property("FaceBakingOptions")
    body_opts = mbo.get_editor_property("BodyBakingOptions")
    face_bs = face_opts.get_editor_property("BakingSettings")
    body_bs = body_opts.get_editor_property("BakingSettings")
    face_ov = map_to_plain(face_opts.get_editor_property("TextureResolutionsOverrides"))
    body_ov = map_to_plain(body_opts.get_editor_property("TextureResolutionsOverrides"))
    face_src = map_to_plain(ep.get_editor_property("MaxTextureResolutions").get_editor_property("Face"))
    lod = ep.get_editor_property("LODProperties")

    out["pipeline"] = {
        "asset": PIPELINE,
        "generated_class": gen_cls.get_path_name(),
        "cdo_class": cdo.get_class().get_name(),
        "editor_pipeline_class": ep.get_class().get_name(),
        "bake_materials": safe_get(ep, "bBakeMaterials"),
        "face_baking_settings": obj_path(face_bs),
        "body_baking_settings": obj_path(body_bs),
        "face_texture_resolutions_overrides": face_ov,
        "body_texture_resolutions_overrides": body_ov,
        "max_texture_resolutions_face": face_src,
        "face_lods": safe_get(lod, "FaceLODs"),
        "body_lods": safe_get(lod, "BodyLODs"),
    }

    def summarize_settings(path, asset_obj):
        graphs = list(asset_obj.get_editor_property("TextureGraphs") or [])
        vt_true_outputs = []
        vt_true_materials = []
        null_non_vt_materials = []
        output_names = []
        for g in graphs:
            for o in list(safe_get(g, "OutputTextures") or []):
                name = str(safe_get(o, "OutputTextureName"))
                output_names.append(name)
                if safe_get(o, "bOutputsVirtualTexture") is True:
                    vt_true_outputs.append(name)
        for m in list(safe_get(asset_obj, "BakedMaterials") or []):
            slot = str(safe_get(m, "PrimaryMaterialSlotName"))
            if safe_get(m, "bOutputsMaterialWithVirtualTextures") is True:
                vt_true_materials.append(slot)
            if safe_get(m, "Material") is None:
                null_non_vt_materials.append(slot)
        return {
            "asset": path,
            "class": asset_obj.get_class().get_name(),
            "texture_graph_count": len(graphs),
            "output_texture_names": output_names,
            "vt_true_output_textures": vt_true_outputs,
            "vt_true_baked_materials": vt_true_materials,
            "null_non_vt_materials": null_non_vt_materials,
            "generate_texture_graph_instance_assets": safe_get(asset_obj, "bGenerateTextureGraphInstanceAssets"),
        }

    face_obj = eal.load_asset(FACE_SETTINGS)
    body_obj = eal.load_asset(BODY_SETTINGS)
    out["face_settings"] = summarize_settings(FACE_SETTINGS, face_obj) if face_obj else None
    out["body_settings"] = summarize_settings(BODY_SETTINGS, body_obj) if body_obj else None

    out["protected"] = {
        "candidate_disk_bytes": CANDIDATE_DISK.stat().st_size if CANDIDATE_DISK.is_file() else 0,
        "candidate_disk_sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
        "bo_candidate_disk_sha256": sha256_file(BO_CANDIDATE_DISK) if BO_CANDIDATE_DISK.is_file() else None,
        "build_root_absent": not BUILD_ROOT_DISK.exists(),
    }

    body_cap_ok = all(
        body_ov.get(k) == 2048 for k in ("T_Body_BC", "T_Body_N", "T_Body_SRMF")
    ) and isinstance(body_ov.get("T_Body_Scatter"), int) and body_ov["T_Body_Scatter"] <= 512
    head_cap_ok = all(face_ov.get(k, 99999) <= 1024 for k in (
        "T_Head_LOD5to7_BC", "T_Head_LOD5to7_N", "T_Head_LOD5to7_SRMF"
    )) and face_ov.get("T_Head_LOD5to7_Scatter", 99999) <= 256
    face_src_ok = bool(face_src) and all(int(v) <= 2048 for v in face_src.values() if isinstance(v, int)) and not any(isinstance(v, str) for v in face_src.values())
    settings_ok = bool(
        face_obj and body_obj
        and out["face_settings"]["vt_true_output_textures"] == []
        and out["face_settings"]["vt_true_baked_materials"] == []
        and out["body_settings"]["vt_true_output_textures"] == []
        and out["body_settings"]["vt_true_baked_materials"] == []
        and out["face_settings"]["null_non_vt_materials"] == []
        and out["body_settings"]["null_non_vt_materials"] == []
        and out["face_settings"]["generate_texture_graph_instance_assets"] is not True
        and out["body_settings"]["generate_texture_graph_instance_assets"] is not True
    )
    checks = {
        "pipeline_loaded": bool(bp is not None and ep),
        "bake_materials_true": out["pipeline"]["bake_materials"] is True,
        "body_settings_points_to_budget_copy": obj_path(body_bs) == BODY_SETTINGS + "." + BODY_SETTINGS.rsplit("/", 1)[-1],
        "face_settings_points_to_budget_copy": obj_path(face_bs) == FACE_SETTINGS + "." + FACE_SETTINGS.rsplit("/", 1)[-1],
        "settings_vt_flags_all_false": settings_ok,
        "body_overrides_capped": body_cap_ok,
        "head_overrides_capped": head_cap_ok,
        "max_texture_resolutions_face_capped": face_src_ok,
        "body_output_names_present": bool(body_obj and all(n in out["body_settings"]["output_texture_names"] for n in ("T_Body_BC", "T_Body_N", "T_Body_SRMF"))),
        "face_output_names_present": bool(face_obj and all(n in out["face_settings"]["output_texture_names"] for n in ("T_Head_LOD5to7_BC", "T_Head_LOD5to7_N", "T_Head_LOD5to7_SRMF"))),
        "candidate_unchanged": out["protected"]["candidate_disk_sha256"] == CANDIDATE_SHA,
        "bo_candidate_unchanged": out["protected"]["bo_candidate_disk_sha256"] == BO_CANDIDATE_SHA,
        "build_root_absent": out["protected"]["build_root_absent"],
    }
    out["checks"] = checks
    out["success"] = all(checks.values())
except Exception:
    out["error"] = traceback.format_exc()
out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_VERIFY_BUDGET_PIPELINE " + str(OUT_PATH))
print(json.dumps({"success": out.get("success"), "report": str(OUT_PATH), "checks": out.get("checks"),
                  "error": out.get("error")}, ensure_ascii=False, default=str))
