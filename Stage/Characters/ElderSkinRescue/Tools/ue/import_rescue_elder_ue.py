# -*- coding: utf-8 -*-
"""Import the corrected ElderGarments rescue FBX into the resident UE editor (to be run by the live UE operator via MCP execute_python, NOT during PIE).

What it does (only under authorized live session):
  1. refuses to run while a PIE/game world is active;
  2. verifies Stage/Characters/ElderSkinRescue/Deliver/SK_Wenwang_ElderGarments_Rescue.fbx sha256;
  3. backs up the existing /Game/Chaoge/WenwangCast/ElderGarments/SK_Wenwang_ElderGarments.uasset bytes into Stage/Characters/ElderSkinRescue/Backups/;
  4. imports the rescue FBX to the original asset path/name (replace) bound to the existing real target skeleton
     /Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel
     (set USE_EXISTING_SKELETON=False to import with the FBX's own identical skeleton instead);
  5. re-assigns existing MI_WenwangElder_* material instances to the 6 named slots and saves ONLY the mesh asset;
  6. writes Stage/Characters/ElderSkinRescue/Reports/ue_import_rescue_report.json.

No Source/Config/uproject/Skeleton asset is modified. No textures/materials are created or edited.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import time
import traceback

import unreal

ROOT = pathlib.Path(unreal.Paths.project_dir()).resolve()
STAGE = ROOT / "Stage/Characters/ElderSkinRescue"
FBX = STAGE / "Deliver/SK_Wenwang_ElderGarments_Rescue.fbx"
EXPECTED_FBX_SHA256 = "a21cec8db8753187de9c814554f971d15985d1dd39862ba989458467a41ae1f4"
DEST = "/Game/Chaoge/WenwangCast/ElderGarments"
NAME = "SK_Wenwang_ElderGarments"
SKEL_PATH = "/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel"
USE_EXISTING_SKELETON = True
REPORT = STAGE / "Reports/ue_import_rescue_report.json"
SLOT_TO_MI = {
    "M_Elder_Hemp": "MI_WenwangElder_Hemp",
    "M_Elder_Leather": "MI_WenwangElder_Leather",
    "M_Elder_Rope": "MI_WenwangElder_Rope",
    "M_Elder_Bronze": "MI_WenwangElder_Bronze",
    "M_Elder_FurPelt": "MI_WenwangElder_FurPelt",
    "M_Elder_Wood": "MI_WenwangElder_Wood",
}


def log(msg):
    unreal.log("[ElderSkinRescueImport] " + str(msg))


def main():
    out = {"stage": "ue_import_rescue_elder", "project": str(ROOT), "fbx": str(FBX), "dest": DEST, "name": NAME,
           "use_existing_skeleton": bool(USE_EXISTING_SKELETON), "success": False, "warnings": []}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    try:
        if not FBX.is_file():
            raise RuntimeError("rescue fbx missing: " + str(FBX))
        data = FBX.read_bytes()
        out["fbx_bytes"] = len(data)
        out["fbx_sha256"] = hashlib.sha256(data).hexdigest()
        if out["fbx_sha256"] != EXPECTED_FBX_SHA256:
            raise RuntimeError("rescue fbx hash mismatch: " + out["fbx_sha256"])
        # refuse during PIE / active game world
        gw = None
        try:
            gw = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
        except Exception:
            try:
                gw = unreal.EditorLevelLibrary.get_game_world()
            except Exception:
                gw = None
        if gw is not None:
            raise RuntimeError("refusing import while PIE/game world is active; stop PIE first")
        asset_path = DEST + "/" + NAME
        # backup existing uasset bytes into this stage only
        old_file = ROOT / "Content" / asset_path.replace("/Game/", "").lstrip("/")
        old_file = old_file.with_suffix(".uasset")
        out["old_uasset"] = str(old_file)
        if old_file.is_file():
            bdir = STAGE / "Backups"
            bdir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            bkp = bdir / ("SK_Wenwang_ElderGarments.pre_rescue_%s.uasset" % stamp)
            shutil.copy2(old_file, bkp)
            old_bytes = old_file.read_bytes()
            out["backup_uasset"] = str(bkp)
            out["backup_sha256"] = hashlib.sha256(old_bytes).hexdigest()
            out["backup_bytes"] = len(old_bytes)
            (bdir / ("SK_Wenwang_ElderGarments.pre_rescue_%s.json" % stamp)).write_text(
                json.dumps({"source": str(old_file), "backup": str(bkp), "sha256": out["backup_sha256"], "bytes": out["backup_bytes"]}, indent=2),
                encoding="utf-8")
        # target skeleton
        skel = None
        if USE_EXISTING_SKELETON:
            skel = unreal.load_asset(SKEL_PATH)
            out["skeleton_requested"] = SKEL_PATH
            out["skeleton_loaded"] = bool(skel)
            out["skeleton_asset_path"] = skel.get_path_name() if skel else None
            if not skel:
                raise RuntimeError("target skeleton asset not found: " + SKEL_PATH)
        # import options (same tested configuration as previous on-target import)
        ui = unreal.FbxImportUI()
        ui.set_editor_property("import_mesh", True)
        ui.set_editor_property("import_as_skeletal", True)
        ui.set_editor_property("import_animations", False)
        ui.set_editor_property("import_materials", False)
        ui.set_editor_property("import_textures", False)
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
        ui.set_editor_property("automated_import_should_detect_type", False)
        try:
            ui.set_editor_property("create_physics_asset", False)
        except Exception:
            pass
        if skel is not None:
            ui.set_editor_property("skeleton", skel)
        sm = ui.get_editor_property("skeletal_mesh_import_data")
        for prop, val in (
            ("import_morph_targets", False),
            ("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS),
            ("use_t0_as_ref_pose", False),
            ("preserve_smoothing_groups", True),
            ("remove_degenerates", True),
            ("import_meshes_in_bone_hierarchy", True),
            ("convert_scene", True),
        ):
            try:
                sm.set_editor_property(prop, val)
            except Exception:
                pass
        # replace broken asset
        if unreal.EditorAssetLibrary.does_asset_exist(asset_path):
            unreal.EditorAssetLibrary.delete_asset(asset_path)
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", str(FBX))
        task.set_editor_property("destination_path", DEST)
        task.set_editor_property("destination_name", NAME)
        task.set_editor_property("automated", True)
        task.set_editor_property("replace_existing", True)
        task.set_editor_property("replace_existing_settings", True)
        task.set_editor_property("save", True)
        task.set_editor_property("options", ui)
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        tools.import_asset_tasks([task])
        mesh = unreal.load_asset(asset_path)
        out["mesh_loaded"] = bool(mesh)
        out["mesh_class"] = mesh.get_class().get_name() if mesh else None
        out["mesh_path"] = mesh.get_path_name() if mesh else None
        if not mesh:
            raise RuntimeError("import failed: asset not found at " + asset_path)
        try:
            sk = mesh.get_editor_property("skeleton")
            out["mesh_skeleton"] = sk.get_path_name() if sk else None
        except Exception as exc:
            out["mesh_skeleton_err"] = repr(exc)
        if USE_EXISTING_SKELETON and out.get("mesh_skeleton") != out.get("skeleton_asset_path"):
            out["warnings"].append("mesh_skeleton differs from requested skeleton: %s" % out.get("mesh_skeleton"))
        # assign existing material instances by slot name
        mats = list(mesh.get_editor_property("materials"))
        assigned = []
        for i, smat in enumerate(mats):
            slot = str(smat.get_editor_property("material_slot_name"))
            key = SLOT_TO_MI.get(slot)
            if key is None:
                for pfx, k in SLOT_TO_MI.items():
                    if slot.startswith(pfx):
                        key = k
                        break
            if key:
                mi = unreal.load_asset(DEST + "/" + key)
                if mi:
                    try:
                        smat.set_editor_property("material_interface", mi)
                    except Exception as exc:
                        out["warnings"].append("slot material_interface set warning %d: %r" % (i, exc))
                    assigned.append({"index": i, "slot": slot, "material": key, "loaded": True})
                else:
                    assigned.append({"index": i, "slot": slot, "material": key, "loaded": False})
            else:
                assigned.append({"index": i, "slot": slot, "material": None, "loaded": False})
        mesh.set_editor_property("materials", mats)
        for a in assigned:
            if a["material"]:
                try:
                    mesh.set_material(a["index"], unreal.load_asset(DEST + "/" + a["material"]))
                except Exception as exc:
                    out["warnings"].append("set_material warning %d: %r" % (a["index"], exc))
        out["materials_assigned"] = assigned
        # save ONLY the mesh asset (never save/modify skeleton)
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)
            out["saved_mesh"] = True
        except Exception as exc:
            out["saved_mesh"] = False
            out["warnings"].append("save_loaded_asset(mesh) failed: %r" % exc)
        out["success"] = bool(mesh and out.get("saved_mesh"))
    except Exception:
        out["error"] = traceback.format_exc()
    REPORT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log("ELDER_RESCUE_IMPORT " + json.dumps({k: out.get(k) for k in ("success", "mesh_path", "mesh_skeleton", "saved_mesh", "error")}, ensure_ascii=False))
    return out


if __name__ == "__main__":
    main()
