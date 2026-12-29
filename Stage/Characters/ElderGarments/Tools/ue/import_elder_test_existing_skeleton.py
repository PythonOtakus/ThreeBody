# -*- coding: utf-8 -*-
"""Test: import rebuilt ElderGarments FBX bound to the existing real Walter Body Skeleton asset."""
import json
import pathlib
import traceback

import unreal

ROOT = pathlib.Path(unreal.Paths.project_dir()).resolve()
STAGE = ROOT / "Stage/Characters/ElderGarments"
FBX = STAGE / "Assets/Export/SK_Wenwang_ElderGarments.fbx"
DEST = "/Game/Chaoge/WenwangCast/ElderGarments"
NAME = "SK_Wenwang_ElderGarments_TestSkel"
SKEL_PATH = "/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel"
REPORT = STAGE / "Work/actual_walter/test_existing_skeleton_import.json"
OUT = {"success": False, "fbx": str(FBX), "skeleton_path": SKEL_PATH, "dest": DEST + "/" + NAME}
try:
    skel = unreal.load_asset(SKEL_PATH)
    OUT["skeleton_loaded"] = bool(skel)
    OUT["skeleton_class"] = skel.get_class().get_name() if skel else None
    OUT["skeleton_asset_path"] = skel.get_path_name() if skel else None
    if not skel:
        raise RuntimeError("skeleton asset not found: " + SKEL_PATH)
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
    try:
        ui.set_editor_property("skeleton", skel)
        OUT["ui_skeleton_set"] = True
    except Exception as exc:
        OUT["ui_skeleton_set_err"] = repr(exc)
        raise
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
    # remove any previous test asset
    if unreal.EditorAssetLibrary.does_asset_exist(DEST + "/" + NAME):
        unreal.EditorAssetLibrary.delete_asset(DEST + "/" + NAME)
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
    mesh = unreal.load_asset(DEST + "/" + NAME)
    OUT["mesh_loaded"] = bool(mesh)
    OUT["mesh_class"] = mesh.get_class().get_name() if mesh else None
    if not mesh:
        raise RuntimeError("import failed; mesh asset not found")
    try:
        sk = mesh.get_editor_property("skeleton")
        OUT["mesh_skeleton"] = sk.get_path_name() if sk else None
    except Exception as exc:
        OUT["mesh_skeleton_err"] = repr(exc)
    # assign existing material instances by slot name
    slot_map = {
        "M_Elder_Hemp": "MI_WenwangElder_Hemp", "M_Elder_Leather": "MI_WenwangElder_Leather",
        "M_Elder_Rope": "MI_WenwangElder_Rope", "M_Elder_Bronze": "MI_WenwangElder_Bronze",
        "M_Elder_FurPelt": "MI_WenwangElder_FurPelt", "M_Elder_Wood": "MI_WenwangElder_Wood",
    }
    mats = list(mesh.get_editor_property("materials"))
    assigned = []
    for i, smat in enumerate(mats):
        slot = str(smat.get_editor_property("material_slot_name"))
        key = slot_map.get(slot)
        if key is None:
            for p, k in slot_map.items():
                if slot.startswith(p):
                    key = k
                    break
        if key:
            mi = unreal.load_asset(DEST + "/" + key)
            if mi:
                smat.set_editor_property("material_interface", mi)
                assigned.append([i, slot, key])
    mesh.set_editor_property("materials", mats)
    for i, slot, key in assigned:
        try:
            mesh.set_material(i, unreal.load_asset(DEST + "/" + key))
        except Exception:
            pass
    try:
        unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)
        OUT["saved"] = True
    except Exception as exc:
        OUT["save_err"] = repr(exc)
    OUT["materials_assigned"] = assigned
    OUT["success"] = True
except Exception:
    OUT["error"] = traceback.format_exc()
REPORT.parent.mkdir(parents=True, exist_ok=True)
REPORT.write_text(json.dumps(OUT, ensure_ascii=False, indent=2), encoding="utf-8")
unreal.log("ELDER_TEST_SKEL_IMPORT " + json.dumps(OUT, ensure_ascii=False)[:1200])
