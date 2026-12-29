# -*- coding: utf-8 -*-
"""Read-only verification of the assembled Wenwang MetaHuman (UE Optimized / Low).

Resident UE session only. Never saves, never builds, never calls rigging/texture/cloud APIs.
Writes only Stage/Characters/WenwangCast/Docs/ue_verify_asset_report.json.
"""
from __future__ import annotations

import json
import pathlib
import time
import traceback

import unreal

ROOT = "/Game/Chaoge/Cast/MH_Wenwang_Optimized"
CHAR = ROOT + "/Wenwang_UE_Optimized_Low"
BP = CHAR + "/BP_Wenwang_UE_Optimized_Low"
BODY = CHAR + "/Body/SKM_MHC_Wenwang_Candidate_BodyMesh"
FACE = CHAR + "/Face/SKM_MHC_Wenwang_Candidate_FaceMesh"
OUTFITS = CHAR + "/Clothing/MHC_Wenwang_Candidate_Outfits"
BODY_DNA = CHAR + "/Body/SKM_MHC_Wenwang_Candidate_BodyMesh_DNA"
FACE_DNA = CHAR + "/Face/SKM_MHC_Wenwang_Candidate_FaceMesh_DNA"
WARDROBE_ROOT = "/Game/Chaoge/WenwangCast/Wardrobe"
EXPECTED_WARDROBE_ASSETS = [
    WARDROBE_ROOT + "/M_WenwangWardrobe",
    WARDROBE_ROOT + "/Textures/T_WenwangWardrobe_BC",
    WARDROBE_ROOT + "/Textures/T_WenwangWardrobe_N",
    WARDROBE_ROOT + "/Textures/T_WenwangWardrobe_ORM",
]


def main():
    out = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "read_only": True, "success": False}
    project_root = pathlib.Path(unreal.Paths.project_dir()).resolve()
    stage = project_root / "Stage" / "Characters" / "WenwangCast"
    report_path = stage / "Docs" / "ue_verify_asset_report.json"
    try:
        eal = unreal.EditorAssetLibrary
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        smes = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
        overrides = unreal.AssetRegistryDependencyOptions()

        out["paths"] = {}
        for key, pkg in (("blueprint", BP), ("body", BODY), ("face", FACE), ("outfits", OUTFITS), ("body_dna", BODY_DNA), ("face_dna", FACE_DNA)):
            disk = project_root / "Content" / (pkg[len("/Game/"):] + ".uasset")
            out["paths"][key] = {"ue_path": pkg, "exists_registry": bool(eal.does_asset_exist(pkg)), "disk_exists": disk.is_file(),
                                 "disk_bytes": disk.stat().st_size if disk.is_file() else 0}
        if not (out["paths"]["body"]["exists_registry"] and out["paths"]["face"]["exists_registry"]):
            raise RuntimeError("built body/face assets missing; run build_optimized_low.py only after candidate is rigged+textured")

        bp = eal.load_asset(BP)
        bp_out = {"loaded": bool(bp)}
        if bp:
            bp_out["class"] = bp.get_class().get_name()
            for prop in ("status",):
                try:
                    bp_out[prop] = str(bp.get_editor_property(prop))
                except Exception as exc:
                    bp_out[prop] = "ERR:" + repr(exc)
            try:
                bp_out["mh_export_quality"] = str(eal.get_metadata_tag(bp, "MHExportQuality"))
            except Exception as exc:
                bp_out["mh_export_quality"] = "ERR:" + repr(exc)
            try:
                cls = bp.generated_class()
                bp_out["generated_class"] = cls.get_path_name() if cls else None
            except Exception as exc:
                bp_out["generated_class"] = "ERR:" + repr(exc)
            try:
                deps = ar.get_dependencies(BP, overrides)
                deps = sorted(str(d) for d in deps) if deps else []
                bp_out["dependencies"] = deps
                bp_out["dependencies_include_bo"] = any("MH_Bo_Optimized" in d or "MHC_Bo_Candidate" in d for d in deps)
                bp_out["dependencies_include_plugin_metahuman_content"] = any(d.startswith("/MetaHumanCharacter/") for d in deps)
            except Exception as exc:
                bp_out["dependencies_error"] = repr(exc)
        out["blueprint"] = bp_out

        meshes = {}
        for key, pkg in (("body", BODY), ("face", FACE), ("outfits", OUTFITS)):
            e = {"path": pkg}
            m = eal.load_asset(pkg) if eal.does_asset_exist(pkg) else None
            e["loaded"] = bool(m)
            if m:
                e["class"] = m.get_class().get_name()
                try:
                    skel = m.get_editor_property("skeleton")
                    e["skeleton"] = skel.get_path_name() if skel else None
                except Exception as exc:
                    e["skeleton"] = "ERR:" + repr(exc)
                try:
                    e["lod_count"] = int(smes.get_lod_count(m)) if smes else None
                    bones = smes.list_bones(m) if smes else []
                    names = [str(b.get_editor_property("name")) for b in bones]
                    e["bone_count"] = len(names)
                    e["facial_prefix_bone_count"] = len([n for n in names if n.upper().startswith("FACIAL")])
                    e["has_head_bone"] = "head" in [n.lower() for n in names]
                    e["morph_target_count"] = len(smes.list_morph_targets(m)) if smes else None
                    e["material_slot_count"] = len(smes.list_material_slots(m)) if smes else None
                except Exception as exc:
                    e["mesh_inspect_error"] = repr(exc)
            meshes[key] = e
        out["meshes"] = meshes
        out["is_independent_from_bo"] = all("Wenwang" in str(v.get("path", "")) or v.get("loaded") is False for v in meshes.values()) \
            and not any("Bo" in str(v.get("skeleton") or "") for v in meshes.values())

        dna = {}
        for key in ("body_dna", "face_dna"):
            pkg = BODY_DNA if key == "body_dna" else FACE_DNA
            e = {"path": pkg}
            d = eal.load_asset(pkg) if eal.does_asset_exist(pkg) else None
            e["loaded"] = bool(d)
            if d:
                e["class"] = d.get_class().get_name()
                try:
                    cfg = str(d.get_editor_property("rig_logic_configuration"))
                    e["load_joints"] = "load_joints: True" in cfg
                    e["load_blend_shapes"] = "load_blend_shapes: True" in cfg
                    e["load_animated_maps"] = "load_animated_maps: True" in cfg
                except Exception as exc:
                    e["rig_logic_error"] = repr(exc)
            dna[key] = e
        out["dna"] = dna

        all_assets = ar.get_assets_by_path(ROOT, recursive=True, include_only_on_disk_assets=True)
        out["asset_count_on_disk"] = len(all_assets)
        out["groom_assets"] = sorted(str(a.package_name) for a in all_assets if "Groom" in str(a.asset_class_path.asset_name) or "/Grooms/" in str(a.package_name))
        out["groom_asset_count"] = len(out["groom_assets"])
        out["wardrobe"] = {p: bool(eal.does_asset_exist(p)) for p in EXPECTED_WARDROBE_ASSETS}
        out["wardrobe_ready"] = all(out["wardrobe"].values())
        out["no_bo_dependencies"] = not bp_out.get("dependencies_include_bo", False)

        checks = {
            "blueprint_loaded": bool(bp),
            "blueprint_low": bp_out.get("mh_export_quality") == "Low",
            "body_real_skeleton": (meshes["body"].get("bone_count") or 0) >= 100 and bool(meshes["body"].get("has_head_bone")),
            "face_real_blendshapes": (meshes["face"].get("bone_count") or 0) >= 100 and (meshes["face"].get("facial_prefix_bone_count") or 0) >= 100,
            "dna_flags": all(dna[k].get(f) is True for k in ("body_dna", "face_dna") for f in ("load_joints", "load_blend_shapes")),
            "independent_from_bo": bool(out["is_independent_from_bo"] and out["no_bo_dependencies"]),
            "grooms_present": out["groom_asset_count"] >= 2,
            "wardrobe_ready": out["wardrobe_ready"],
        }
        out["checks"] = checks
        out["success"] = all(checks.values())
        out["next_step"] = "apply runtime patch + run resident PIE visual/perf/interaction validation; do not claim PIE verified from this read-only report"
    except Exception:
        out["error"] = traceback.format_exc()
    out["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        unreal.log("[WenwangVerify] wrote " + str(report_path))
    except Exception as exc:
        unreal.log_warning("[WenwangVerify] report write failed: " + repr(exc))
    unreal.log("[WenwangVerify] success=%s checks=%s" % (out.get("success"), out.get("checks")))


try:
    main()
except Exception:
    unreal.log_warning("[WenwangVerify] fatal: " + traceback.format_exc())
