# -*- coding: utf-8 -*-
"""Read-only verification of the assembled Bo MetaHuman (UE Optimized / Low).

Execute inside the resident editor via run_via_resident_mcp.py with the real PID.
It never submits rigging/texture/build requests, never saves, never changes any asset.
Writes its result JSON to Saved/ResidentReview/mhc_final_verify.json.
"""
import json
import pathlib
import time
import traceback
import unreal

ROOT = "/Game/Chaoge/Cast/MH_Bo_Optimized"
CHAR = ROOT + "/Bo_UE_Optimized_Low"
CANDIDATE = "/Game/Chaoge/Cast/MHC_Bo_Candidate"
PATHS = {
    "candidate": CANDIDATE,
    "blueprint": CHAR + "/BP_Bo_UE_Optimized_Low",
    "body_mesh": CHAR + "/Body/SKM_MHC_Bo_Candidate_BodyMesh",
    "face_mesh": CHAR + "/Face/SKM_MHC_Bo_Candidate_FaceMesh",
    "outfits_mesh": CHAR + "/Clothing/MHC_Bo_Candidate_Outfits",
    "body_dna": CHAR + "/Body/SKM_MHC_Bo_Candidate_BodyMesh_DNA",
    "face_dna": CHAR + "/Face/SKM_MHC_Bo_Candidate_FaceMesh_DNA",
    "body_skeleton": ROOT + "/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel",
    "face_skeleton": ROOT + "/Common/Face/Face_Archetype_Skeleton",
    "common_face_dna": ROOT + "/Common/Face/SKM_Face_DNA",
    "face_controlrig": ROOT + "/Common/Face/Face_ControlBoard_CtrlRig",
}
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CONTENT_ROOT = REPO_ROOT / "Content"
RESULT_PATH = REPO_ROOT / "Saved" / "ResidentReview" / "mhc_final_verify.json"

out = {"check_time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()), "read_only": True}
try:
    eal = unreal.EditorAssetLibrary
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    smes = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)

    out["built_asset_count_on_disk"] = len(ar.get_assets_by_path(ROOT, recursive=True, include_only_on_disk_assets=True))
    out["built_asset_count_in_memory"] = len(ar.get_assets_by_path(ROOT, recursive=True, include_only_on_disk_assets=False))
    out["cast_assets_on_disk"] = sorted(str(a.package_name) for a in ar.get_assets_by_path("/Game/Chaoge/Cast", recursive=True, include_only_on_disk_assets=True))
    out["metahumans_dir_exists"] = (CONTENT_ROOT / "MetaHumans").exists()

    paths = {}
    for k, pkg in PATHS.items():
        disk = CONTENT_ROOT / (pkg[len("/Game/"):] + ".uasset")
        paths[k] = {
            "package": pkg,
            "exists_registry": bool(eal.does_asset_exist(pkg)),
            "disk_exists": disk.is_file(),
            "disk_bytes": disk.stat().st_size if disk.is_file() else 0,
        }
    out["paths"] = paths

    cand = unreal.load_asset(CANDIDATE)
    out["candidate"] = {
        "loaded": bool(cand),
        "class": cand.get_class().get_name() if cand else None,
        "has_face_dna_blendshapes": bool(cand.get_editor_property("has_face_dna_blendshapes")) if cand else None,
        "has_high_resolution_textures": bool(cand.get_editor_property("has_high_resolution_textures")) if cand else None,
    }

    bp = unreal.load_asset(PATHS["blueprint"])
    bp_out = {"loaded": bool(bp)}
    if bp:
        bp_out["class"] = bp.get_class().get_name()
        bp_out["status"] = str(bp.get_editor_property("status"))
        bp_out["mh_export_quality"] = str(eal.get_metadata_tag(bp, "MHExportQuality"))
        cls = bp.generated_class()
        bp_out["generated_class"] = cls.get_path_name() if cls else None
        bp_out["cdo_valid"] = bool(unreal.get_default_object(cls)) if cls else False
        try:
            deps = ar.get_dependencies(PATHS["blueprint"], unreal.AssetRegistryDependencyOptions())
            bp_out["dependencies"] = sorted(str(d) for d in deps) if deps else []
        except Exception as exc:
            bp_out["dependencies_error"] = repr(exc)
    out["blueprint"] = bp_out

    meshes = {}
    for key in ["body_mesh", "face_mesh", "outfits_mesh"]:
        entry = {}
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
                entry["has_head_chain"] = all(n in lower for n in ["root", "pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05", "neck_01", "neck_02", "head"])
                entry["facial_prefix_bone_count"] = len([n for n in names if n.upper().startswith("FACIAL")])
                entry["facial_region_bone_count"] = len([n for n in lower if any(t in n for t in ["jaw", "tongue", "lip", "brow", "eye", "cheek", "nose", "mouth", "teeth"])])
                entry["morph_target_count"] = len(smes.list_morph_targets(m))
                entry["material_slot_count"] = len(smes.list_material_slots(m))
        except Exception:
            entry["error"] = traceback.format_exc()
        meshes[key] = entry
    out["meshes"] = meshes

    dna = {}
    for key in ["body_dna", "face_dna", "common_face_dna"]:
        entry = {}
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

    cr = unreal.load_asset(PATHS["face_controlrig"])
    out["face_controlrig"] = {
        "loaded": bool(cr),
        "class": cr.get_class().get_name() if cr else None,
        "status": str(cr.get_editor_property("status")) if cr else None,
    }

    try:
        out["dirty_content_packages"] = sorted(str(p.get_name()) for p in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages())
    except Exception as exc:
        out["dirty_content_packages_error"] = repr(exc)
    out["success"] = True
except Exception:
    out["success"] = False
    out["error"] = traceback.format_exc()

RESULT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
unreal.log("WROTE_FINAL_VERIFY " + str(RESULT_PATH))
