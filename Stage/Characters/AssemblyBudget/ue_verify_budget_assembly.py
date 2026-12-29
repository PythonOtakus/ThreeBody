# -*- coding: utf-8 -*-
"""READ-ONLY verification of the Wenwang budget assembly output (2K non-VT).

Run inside the resident UE 5.9 editor via Stage/Characters/AssemblyBudget/run_resident_script.py.
Loads assets read-only (does not open previews/windows, does not save/modify anything).
Verifies:
  - blueprint/key assets exist; Blueprint status/up-to-date and MHExportQuality=Low
  - body/face/outfit meshes, bones, facial bones, DNA flags, ControlRig/grooms
  - baked body/head skins are non-VT (no *_VT output textures; VirtualTextureStreaming false)
    and dimensions are capped (body BC/N/SRMF <= 2K, Scatter <=512, head <=2K with LOD5to7 <=1K)
  - budget pipeline/settings copies intact; candidate & Bo hashes unchanged; Config hashes unchanged
  - Low pipeline lookup restored to default (not budget class); build dir exists; /Game/MetaHumans absent
Writes Saved/AssemblyBudget/verify_budget_assembly.json.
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
OUT_PATH = OUT_DIR / "verify_budget_assembly.json"
CONTENT = PROJECT_ROOT / "Content"
CANDIDATE = "/Game/Chaoge/Cast/MHC_Wenwang_Candidate"
BUILD_ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
CHAR = BUILD_ROOT + "/Wenwang_UE_Optimized_Low"
BUDGET_ROOT = "/Game/Chaoge/Cast/AssemblyBudget"
PIPELINE = BUDGET_ROOT + "/BP_Wenwang_BudgetLow2K"
BODY_SETTINGS = BUDGET_ROOT + "/Wenwang_BodyBaking_2K_NoVT"
FACE_SETTINGS = BUDGET_ROOT + "/Wenwang_FaceBaking_2K_NoVT"
PATHS = {
    "candidate": CANDIDATE,
    "blueprint": CHAR + "/BP_Wenwang_UE_Optimized_Low",
    "body_mesh": CHAR + "/Body/SKM_MHC_Wenwang_Candidate_BodyMesh",
    "face_mesh": CHAR + "/Face/SKM_MHC_Wenwang_Candidate_FaceMesh",
    "outfits_mesh": CHAR + "/Clothing/MHC_Wenwang_Candidate_Outfits",
    "body_dna": CHAR + "/Body/SKM_MHC_Wenwang_Candidate_BodyMesh_DNA",
    "face_dna": CHAR + "/Face/SKM_MHC_Wenwang_Candidate_FaceMesh_DNA",
    "body_skeleton": BUILD_ROOT + "/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel",
    "face_skeleton": BUILD_ROOT + "/Common/Face/Face_Archetype_Skeleton",
    "common_face_dna": BUILD_ROOT + "/Common/Face/SKM_Face_DNA",
    "face_controlrig": BUILD_ROOT + "/Common/Face/Face_ControlBoard_CtrlRig",
}
CANDIDATE_DISK = CONTENT / "Chaoge/Cast/MHC_Wenwang_Candidate.uasset"
BO_CANDIDATE_DISK = CONTENT / "Chaoge/Cast/MHC_Bo_Candidate.uasset"
BUILD_DISK = CONTENT / "Chaoge/Cast/MH_Wenwang_Optimized"
CANDIDATE_SHA = "b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09"
CANDIDATE_BYTES = 146662465
BO_CANDIDATE_SHA = "7b0078923378b8a19287b48d71cb36ed9af7f374a9e2d6f560283013e6963e5a"


def sha256_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_get(o, prop, default=None):
    try:
        return o.get_editor_property(prop)
    except Exception as exc:
        return "ERR:" + repr(exc)


def obj_path(o):
    if o is None:
        return None
    try:
        return o.get_path_name()
    except Exception:
        return str(o)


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


def config_hashes():
    out = {}
    cfg = PROJECT_ROOT / "Config"
    if cfg.is_dir():
        for p in sorted(cfg.rglob("*")):
            if p.is_file():
                out[p.relative_to(PROJECT_ROOT).as_posix()] = {
                    "bytes": p.stat().st_size, "sha256": sha256_file(p)
                }
    return out


def texture_size(tex):
    sx = sy = None
    for name in ("blueprint_get_size_x", "get_size_x"):
        try:
            sx = int(getattr(tex, name)())
            break
        except Exception:
            pass
    for name in ("blueprint_get_size_y", "get_size_y"):
        try:
            sy = int(getattr(tex, name)())
            break
        except Exception:
            pass
    return sx, sy


def verify_budget_settings_objects():
    eal = unreal.EditorAssetLibrary
    body_obj = eal.load_asset(BODY_SETTINGS)
    face_obj = eal.load_asset(FACE_SETTINGS)
    result = {"body_loaded": bool(body_obj), "face_loaded": bool(face_obj)}
    for label, obj in (("body", body_obj), ("face", face_obj)):
        if not obj:
            continue
        vt_out = []
        vt_mat = []
        for g in list(obj.get_editor_property("TextureGraphs") or []):
            for o in list(safe_get(g, "OutputTextures") or []):
                if safe_get(o, "bOutputsVirtualTexture") is True:
                    vt_out.append(str(safe_get(o, "OutputTextureName")))
        for m in list(safe_get(obj, "BakedMaterials") or []):
            if safe_get(m, "bOutputsMaterialWithVirtualTextures") is True:
                vt_mat.append(str(safe_get(m, "PrimaryMaterialSlotName")))
        result[label + "_vt_true_outputs"] = vt_out
        result[label + "_vt_true_materials"] = vt_mat
    return result


out = {
    "check_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
    "read_only": True,
    "success": False,
}
try:
    eal = unreal.EditorAssetLibrary
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    smes = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)

    out["built_asset_count_on_disk"] = len(ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=True))
    out["built_asset_count_in_memory"] = len(ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=False))
    out["metahumans_dir_exists"] = (CONTENT / "MetaHumans").exists()
    out["build_root_exists_disk"] = BUILD_DISK.is_dir()

    # protected hashes / config
    out["protected"] = {
        "candidate_bytes": CANDIDATE_DISK.stat().st_size if CANDIDATE_DISK.is_file() else 0,
        "candidate_sha256": sha256_file(CANDIDATE_DISK) if CANDIDATE_DISK.is_file() else None,
        "bo_candidate_sha256": sha256_file(BO_CANDIDATE_DISK) if BO_CANDIDATE_DISK.is_file() else None,
        "config_hashes": config_hashes(),
    }
    out["protected"]["candidate_unchanged"] = (
        out["protected"]["candidate_sha256"] == CANDIDATE_SHA
        and out["protected"]["candidate_bytes"] == CANDIDATE_BYTES
    )
    out["protected"]["bo_candidate_unchanged"] = out["protected"]["bo_candidate_sha256"] == BO_CANDIDATE_SHA
    backup_matches = []
    if OUT_DIR.is_dir():
        for bp in sorted(OUT_DIR.glob("backup_manifest_pre_prepare_*.json")):
            try:
                b = json.loads(bp.read_text(encoding="utf-8"))
                ok = (
                    b.get("candidate", {}).get("sha256") == out["protected"]["candidate_sha256"]
                    and b.get("bo_candidate", {}).get("sha256") == out["protected"]["bo_candidate_sha256"]
                    and b.get("config_files") == out["protected"]["config_hashes"]
                )
                backup_matches.append({"manifest": str(bp), "matches": ok})
            except Exception as exc:
                backup_matches.append({"manifest": str(bp), "error": repr(exc)})
    out["protected"]["backup_manifest_matches"] = backup_matches
    out["protected"]["config_matches_backup"] = bool(backup_matches and all(x.get("matches") for x in backup_matches))

    # paths
    paths_info = {}
    for k, pkg in PATHS.items():
        disk = CONTENT / (pkg[len("/Game/"):] + ".uasset")
        paths_info[k] = {
            "package": pkg,
            "exists_registry": bool(eal.does_asset_exist(pkg)),
            "disk_exists": disk.is_file(),
            "disk_bytes": disk.stat().st_size if disk.is_file() else 0,
            "disk_sha256": sha256_file(disk) if disk.is_file() else None,
        }
    out["paths"] = paths_info

    # candidate flags
    cand = unreal.load_asset(CANDIDATE)
    out["candidate"] = {
        "loaded": bool(cand),
        "class": cand.get_class().get_name() if cand else None,
        "has_face_dna_blendshapes": bool(safe_get(cand, "has_face_dna_blendshapes")) if cand else None,
        "has_high_resolution_textures": bool(safe_get(cand, "has_high_resolution_textures")) if cand else None,
    }

    # pipeline/settings copies intact + project settings lookup restored
    out["budget_settings"] = verify_budget_settings_objects()
    try:
        bp_budget = eal.load_asset(PIPELINE)
        b_gen = bp_budget.generated_class() if bp_budget else None
        b_cdo = unreal.get_default_object(b_gen) if b_gen else None
        b_ep = b_cdo.get_editor_property("EditorPipeline") if b_cdo else None
        b_mbo = b_ep.get_editor_property("MaterialBakingOptions") if b_ep else None
        out["budget_pipeline"] = {
            "loaded": bool(bp_budget and b_ep),
            "bake_materials": safe_get(b_ep, "bBakeMaterials") if b_ep else None,
            "body_overrides": map_plain(b_mbo.get_editor_property("BodyBakingOptions").get_editor_property("TextureResolutionsOverrides")) if b_mbo else None,
            "face_overrides": map_plain(b_mbo.get_editor_property("FaceBakingOptions").get_editor_property("TextureResolutionsOverrides")) if b_mbo else None,
        }
    except Exception as exc:
        out["budget_pipeline"] = {"error": repr(exc)}
    try:
        ps = None
        ps_cls = getattr(unreal, "MetaHumanCharacterPaletteProjectSettings", None)
        if ps_cls is not None:
            try:
                ps = unreal.get_default_object(ps_cls)
            except Exception:
                ps = None
        if ps is None:
            try:
                cls2 = unreal.load_class(None, "/Script/MetaHumanCharacterPalette.MetaHumanCharacterPaletteProjectSettings")
                if cls2:
                    ps = unreal.get_default_object(cls2)
            except Exception:
                ps = None
        if ps is None:
            for fname in ("find_object", "load_object"):
                try:
                    cls_obj = getattr(unreal, fname)(None, "/Script/MetaHumanCharacterPalette.MetaHumanCharacterPaletteProjectSettings")
                    if cls_obj:
                        ps = unreal.get_default_object(cls_obj)
                        if ps:
                            break
                except Exception:
                    continue
        if ps is None:
            for fname in ("find_object", "load_object"):
                try:
                    ps = getattr(unreal, fname)(None, "/Script/MetaHumanCharacterPalette.Default__MetaHumanCharacterPaletteProjectSettings")
                    if ps:
                        break
                except Exception:
                    continue
        if ps is None:
            raise RuntimeError("cannot access palette project settings CDO")
        pmap = None
        for prop_name in ("DefaultCharacterLegacyPipelines", "default_character_legacy_pipelines"):
            try:
                pmap = ps.get_editor_property(prop_name)
                if pmap is not None:
                    break
            except Exception:
                continue
        low_val = None
        for k, v in dict(pmap).items():
            if "LOW" in str(k).upper():
                low_val = v
                break
        low_path = low_val.get_path_name() if hasattr(low_val, "get_path_name") else str(low_val)
        out["project_settings_low_pipeline_now"] = low_path
        out["project_settings_low_restored_to_default"] = "BP_DefaultLegacyPipeline_Low" in low_path
    except Exception as exc:
        out["project_settings_low_pipeline_now"] = "ERR:" + repr(exc)
        out["project_settings_low_restored_to_default"] = False

    # blueprint
    bp_out = {}
    try:
        bp = unreal.load_asset(PATHS["blueprint"])
        bp_out["loaded"] = bool(bp)
        if bp:
            bp_out["class"] = bp.get_class().get_name()
            bp_out["status"] = str(bp.get_editor_property("status"))
            bp_out["mh_export_quality"] = str(eal.get_metadata_tag(bp, "MHExportQuality"))
            try:
                cls = bp.generated_class()
                bp_out["generated_class"] = cls.get_path_name() if cls else None
                bp_out["cdo_valid"] = bool(unreal.get_default_object(cls)) if cls else False
            except Exception as exc:
                bp_out["generated_class_error"] = repr(exc)
            try:
                deps = ar.get_dependencies(PATHS["blueprint"], unreal.AssetRegistryDependencyOptions())
                deps = sorted(str(d) for d in deps) if deps else []
                bp_out["dependency_count"] = len(deps)
                bp_out["dependencies"] = deps
                bp_out["dependencies_include_bo"] = any(("MH_Bo_Optimized" in d or "MHC_Bo_Candidate" in d) for d in deps)
                bp_out["dependencies_include_plugin_metahuman_content"] = any(d.startswith("/MetaHumanCharacter/") for d in deps)
            except Exception as exc:
                bp_out["dependencies_error"] = repr(exc)
    except Exception as exc:
        bp_out["error"] = repr(exc)
    out["blueprint"] = bp_out

    # meshes
    meshes = {}
    for key in ("body_mesh", "face_mesh", "outfits_mesh"):
        entry = {"package": PATHS[key]}
        try:
            m = unreal.load_asset(PATHS[key])
            entry["loaded"] = bool(m)
            if m and smes:
                entry["class"] = m.get_class().get_name()
                skel = m.get_editor_property("skeleton")
                entry["skeleton"] = skel.get_path_name() if skel else None
                entry["lod_count"] = int(smes.get_lod_count(m))
                bones = smes.list_bones(m)
                names = [str(b.get_editor_property("name")) for b in bones]
                lower = [n.lower() for n in names]
                entry["bone_count"] = len(names)
                entry["root_bone"] = names[0] if names else None
                entry["has_head_chain"] = all(n in lower for n in [
                    "root", "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05",
                    "neck_01", "neck_02", "head"
                ])
                entry["facial_prefix_bone_count"] = len([n for n in names if n.upper().startswith("FACIAL")])
                entry["morph_target_count"] = len(smes.list_morph_targets(m))
                entry["material_slot_count"] = len(smes.list_material_slots(m))
                entry["material_slots"] = [str(x.get_editor_property("name")) for x in smes.list_material_slots(m)]
        except Exception:
            entry["error"] = traceback.format_exc()
        meshes[key] = entry
    out["meshes"] = meshes

    # DNA
    dna = {}
    for key in ("body_dna", "face_dna", "common_face_dna"):
        entry = {"package": PATHS[key]}
        try:
            d = unreal.load_asset(PATHS[key])
            entry["loaded"] = bool(d)
            if d:
                entry["class"] = d.get_class().get_name()
                cfg = str(d.get_editor_property("rig_logic_configuration"))
                entry["load_joints"] = "load_joints: True" in cfg
                entry["load_blend_shapes"] = "load_blend_shapes: True" in cfg
                entry["load_animated_maps"] = "load_animated_maps: True" in cfg
        except Exception as exc:
            entry["error"] = repr(exc)
        dna[key] = entry
    out["dna"] = dna

    try:
        cr = unreal.load_asset(PATHS["face_controlrig"])
        out["face_controlrig"] = {
            "loaded": bool(cr),
            "class": cr.get_class().get_name() if cr else None,
            "status": str(cr.get_editor_property("status")) if cr else None,
        }
    except Exception as exc:
        out["face_controlrig"] = {"error": repr(exc)}

    # textures under build root: dimensions + VT flags
    all_assets = ar.get_assets_by_path(BUILD_ROOT, recursive=True, include_only_on_disk_assets=True)
    out["groom_asset_count"] = len([
        a for a in all_assets
        if "Groom" in str(a.asset_class_path.asset_name) or "/Grooms/" in str(a.package_name)
    ])
    tex_entries = {}
    other_texture_count = 0
    for a in all_assets:
        cls = str(a.asset_class_path.asset_name)
        pkg = str(a.package_name)
        name = pkg.rsplit("/", 1)[-1]
        if not (name.startswith(("T_Body_", "T_Head_")) or name.endswith("_VT")):
            if cls in ("Texture2D", "VirtualTexture2D"):
                other_texture_count += 1
            continue
        if cls not in ("Texture2D", "VirtualTexture2D") and not name.startswith(("T_Body_", "T_Head_")):
            continue
        entry = {"package": pkg, "class": cls}
        try:
            tex = unreal.load_asset(pkg)
            if tex:
                sx, sy = texture_size(tex)
                entry["size_x"] = sx
                entry["size_y"] = sy
                vs = safe_get(tex, "VirtualTextureStreaming")
                entry["virtual_texture_streaming"] = vs if isinstance(vs, bool) else str(vs)
                if hasattr(tex, "is_currently_virtual_textured"):
                    try:
                        entry["is_currently_virtual_textured"] = bool(tex.is_currently_virtual_textured())
                    except Exception:
                        pass
        except Exception as exc:
            entry["error"] = repr(exc)
        tex_entries[name] = entry
    out["textures"] = tex_entries
    out["other_texture_count_not_loaded"] = other_texture_count

    def dim(entry):
        try:
            return max(int(entry.get("size_x") or 0), int(entry.get("size_y") or 0))
        except Exception:
            return 0

    body_main = {k: tex_entries.get(k) for k in ("T_Body_BC", "T_Body_N", "T_Body_SRMF")}
    head_main = {k: tex_entries.get(k) for k in ("T_Head_LOD5to7_BC", "T_Head_LOD5to7_N", "T_Head_LOD5to7_SRMF")}
    vt_texture_names = [k for k, v in tex_entries.items() if k.endswith("_VT")]
    official_placeholder_prefix = BUILD_ROOT + "/Common/Lookdev_UHM/Common/Textures/Placeholders/"
    official_placeholder_vt = [
        k for k, v in tex_entries.items()
        if k.endswith("_VT") and str(v.get("package", "")).startswith(official_placeholder_prefix)
    ]
    vt_output_texture_names = [k for k in vt_texture_names if k not in official_placeholder_vt]
    def is_false_flag(v):
        return v is False or v == 0

    body_ok = (
        all(v for v in body_main.values())
        and all(dim(v) > 0 and dim(v) <= 2048 for v in body_main.values())
        and all(is_false_flag(v.get("virtual_texture_streaming")) for v in body_main.values())
    )
    head_ok = (
        all(v for v in head_main.values())
        and all(dim(v) > 0 and dim(v) <= 1024 for v in head_main.values())
        and all(is_false_flag(v.get("virtual_texture_streaming")) for v in head_main.values())
    )
    scatter = tex_entries.get("T_Body_Scatter")
    scatter_ok = bool(scatter and dim(scatter) > 0 and dim(scatter) <= 512 and is_false_flag(scatter.get("virtual_texture_streaming")))
    head_scatter = tex_entries.get("T_Head_LOD5to7_Scatter")
    head_scatter_ok = bool(head_scatter and dim(head_scatter) > 0 and dim(head_scatter) <= 256 and is_false_flag(head_scatter.get("virtual_texture_streaming")))
    all_tex_capped = all(dim(v) > 0 and dim(v) <= 2048 for v in tex_entries.values())
    out["other_texture_count_not_loaded"] = other_texture_count
    out["texture_checks"] = {
        "body_main": body_main,
        "head_main": head_main,
        "body_scatter": scatter,
        "head_scatter": head_scatter,
        "vt_texture_names_in_build_root": vt_texture_names,
        "vt_texture_names_in_outputs": vt_output_texture_names,
        "official_placeholder_vt_textures": official_placeholder_vt,
        "official_placeholder_prefix": official_placeholder_prefix,
        "body_2k_non_vt_ok": body_ok,
        "head_1k_non_vt_ok": head_ok,
        "body_scatter_ok": scatter_ok,
        "head_scatter_ok": head_scatter_ok,
        "all_output_texture_dimensions_le_2k": all_tex_capped,
    }

    checks = {
        "build_root_exists": out["build_root_exists_disk"],
        "built_assets_present": out["built_asset_count_on_disk"] > 100 and out["built_asset_count_in_memory"] > 0,
        "key_paths_present": all(v["disk_exists"] and v["exists_registry"] for v in paths_info.values()),
        "blueprint_loaded": bool(bp_out.get("loaded")),
        "blueprint_low": bp_out.get("mh_export_quality") == "Low",
        "blueprint_up_to_date": "BS_UP_TO_DATE" in str(bp_out.get("status")),
        "blueprint_no_bo_dependencies": not bp_out.get("dependencies_include_bo", False),
        "body_mesh_ok": bool((meshes["body_mesh"].get("bone_count") or 0) >= 100 and meshes["body_mesh"].get("has_head_chain")),
        "face_mesh_ok": bool((meshes["face_mesh"].get("bone_count") or 0) >= 100 and (meshes["face_mesh"].get("facial_prefix_bone_count") or 0) >= 100),
        "dna_flags_ok": all(dna[k].get(f) is True for k in ("body_dna", "face_dna", "common_face_dna")
                            for f in ("load_joints", "load_blend_shapes", "load_animated_maps")),
        "grooms_present": out["groom_asset_count"] >= 2,
        "face_controlrig_up_to_date": "BS_UP_TO_DATE" in str(out["face_controlrig"].get("status")),
        "candidate_flags": out["candidate"].get("has_face_dna_blendshapes") is True
                           and out["candidate"].get("has_high_resolution_textures") is True,
        "candidate_unchanged": out["protected"]["candidate_unchanged"],
        "bo_candidate_unchanged": out["protected"]["bo_candidate_unchanged"],
        "config_unchanged": out["protected"]["config_matches_backup"],
        "budget_settings_intact": bool(
            out["budget_settings"].get("body_loaded") and out["budget_settings"].get("face_loaded")
            and not out["budget_settings"].get("body_vt_true_outputs")
            and not out["budget_settings"].get("body_vt_true_materials")
            and not out["budget_settings"].get("face_vt_true_outputs")
            and not out["budget_settings"].get("face_vt_true_materials")
        ),
        "budget_pipeline_intact": bool(out.get("budget_pipeline", {}).get("loaded")),
        "project_settings_low_restored": out.get("project_settings_low_restored_to_default") is True,
        "body_2k_non_vt_ok": body_ok,
        "head_1k_non_vt_ok": head_ok,
        "body_scatter_ok": scatter_ok,
        "head_scatter_ok": head_scatter_ok,
        "no_vt_textures_in_build_root": not vt_output_texture_names,
        "vt_only_official_common_placeholders": len(official_placeholder_vt) == len(vt_texture_names),
        "all_output_texture_dimensions_le_2k": all_tex_capped,
        "no_game_metahumans_dir": not out["metahumans_dir_exists"],
    }
    out["checks"] = checks
    out["success"] = all(checks.values())
except Exception:
    out["success"] = False
    out["error"] = traceback.format_exc()
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_VERIFY_BUDGET_ASSEMBLY " + str(OUT_PATH))
print(json.dumps({
    "success": out.get("success"),
    "report": str(OUT_PATH),
    "checks": out.get("checks"),
    "error": out.get("error"),
}, ensure_ascii=False, default=str))
