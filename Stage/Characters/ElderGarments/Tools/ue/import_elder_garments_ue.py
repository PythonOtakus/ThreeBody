# -*- coding: utf-8 -*-
"""Run INSIDE Unreal Editor (official MCP/Python, later authorized session) to import ElderGarments.

Imports ONLY into /Game/Chaoge/WenwangCast/ElderGarments/:
  * 6 tiling texture sets (BC/N/ORM) from Stage/Characters/ElderGarments/Assets/Textures
  * master material M_WenwangElderGarments + 6 material instances
  * SK_Wenwang_ElderGarments skeletal mesh from Assets/Export/SK_Wenwang_ElderGarments.fbx
Does NOT modify Source/, Config/, existing /Game/Guard, Bo or Wenwang assets.
Run outside PIE, after confirming the resident editor is idle and recovered.
"""
from __future__ import annotations

import json
import pathlib
import traceback

import unreal

DEST = "/Game/Chaoge/WenwangCast/ElderGarments"
MAT_KEYS = ["Hemp", "FurPelt", "Leather", "Rope", "Bronze", "Wood"]
TEX_KEY_TO_STEM = {
    "Hemp": "Hemp", "FurPelt": "Fur", "Leather": "Leather",
    "Rope": "Rope", "Bronze": "Bronze", "Wood": "Wood",
}
SLOT_TO_KEY = {
    "M_Elder_Hemp": "Hemp", "M_Elder_FurPelt": "FurPelt", "M_Elder_Leather": "Leather",
    "M_Elder_Rope": "Rope", "M_Elder_Bronze": "Bronze", "M_Elder_Wood": "Wood",
}


def log(msg):
    unreal.log("[ElderGarmentsImport] " + str(msg))


def project_root():
    return pathlib.Path(unreal.Paths.project_dir()).resolve()


def save_asset(path):
    try:
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
    except Exception as exc:
        log("save_asset warning %s: %s" % (path, exc))


def import_file(filename, destination_path, destination_name):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", str(filename))
    task.set_editor_property("destination_path", destination_path)
    task.set_editor_property("destination_name", destination_name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("replace_existing_settings", True)
    task.set_editor_property("save", True)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    tools.import_asset_tasks([task])
    objs = []
    try:
        objs = list(task.get_editor_property("imported_object_paths"))
    except Exception:
        pass
    return objs


def import_texture(src, name, kind):
    dest = DEST + "/Textures"
    import_file(src, dest, name)
    tex = unreal.load_asset(dest + "/" + name)
    if not tex:
        raise RuntimeError("texture import failed: " + name)
    try:
        if kind == "BC":
            tex.set_editor_property("srgb", True)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
            tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
            tex.set_editor_property("compression_no_alpha", True)
        elif kind == "N":
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER_NORMAL_MAP)
            tex.set_editor_property("flip_green_channel", False)  # file is DirectX (green down)
            tex.set_editor_property("compression_no_alpha", True)
        else:
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
            tex.set_editor_property("compression_no_alpha", True)
        tex.set_editor_property("never_stream", True)
    except Exception as exc:
        log("texture setting warning %s: %s" % (name, exc))
    save_asset(dest + "/" + name)
    return tex


def make_master_material():
    path = DEST + "/M_WenwangElderGarments"
    mat = unreal.load_asset(path)
    if mat:
        return mat
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset("M_WenwangElderGarments", DEST, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    tex_bc = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1200, 250)
    tex_bc.set_editor_property("parameter_name", "BaseColor")
    tex_bc.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    tex_n = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1200, -350)
    tex_n.set_editor_property("parameter_name", "Normal")
    tex_n.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    tex_orm = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1200, -50)
    tex_orm.set_editor_property("parameter_name", "ORM")
    tex_orm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    vc = mel.create_material_expression(mat, unreal.MaterialExpressionVertexColor, -1200, 520)
    mul1 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -850, 360)
    mel.connect_material_expressions(tex_bc, "RGB", mul1, "A")
    mel.connect_material_expressions(vc, "RGB", mul1, "B")
    ao_mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -900, -40)
    c028 = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -1100, -180)
    c028.set_editor_property("r", 0.28)
    mel.connect_material_expressions(tex_orm, "R", ao_mul, "A")
    mel.connect_material_expressions(c028, "", ao_mul, "B")
    c072 = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -1100, -120)
    c072.set_editor_property("r", 0.72)
    ao_add = mel.create_material_expression(mat, unreal.MaterialExpressionAdd, -680, -80)
    mel.connect_material_expressions(ao_mul, "", ao_add, "A")
    mel.connect_material_expressions(c072, "", ao_add, "B")
    mul2 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -450, 260)
    mel.connect_material_expressions(mul1, "", mul2, "A")
    mel.connect_material_expressions(ao_add, "", mul2, "B")
    mel.connect_material_property(mul2, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(tex_n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(tex_orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(tex_orm, "B", unreal.MaterialProperty.MP_METALLIC)
    try:
        mel.recompile_material(mat)
    except Exception as exc:
        log("recompile warning: %s" % exc)
    save_asset(path)
    return mat


def make_material_instance(master, key, tex):
    name = "MI_WenwangElder_" + key
    path = DEST + "/" + name
    mi = unreal.load_asset(path)
    if not mi:
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        mi = tools.create_asset(name, DEST, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel = unreal.MaterialEditingLibrary
    mel.set_material_instance_parent(mi, master)
    mel.set_material_instance_texture_parameter_value(mi, "BaseColor", tex[key]["BC"])
    mel.set_material_instance_texture_parameter_value(mi, "Normal", tex[key]["N"])
    mel.set_material_instance_texture_parameter_value(mi, "ORM", tex[key]["ORM"])
    save_asset(path)
    return mi


def import_skeletal_mesh(fbx, tex, master):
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
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", str(fbx))
    task.set_editor_property("destination_path", DEST)
    task.set_editor_property("destination_name", "SK_Wenwang_ElderGarments")
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("replace_existing_settings", True)
    task.set_editor_property("save", True)
    task.set_editor_property("options", ui)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    tools.import_asset_tasks([task])
    mesh = unreal.load_asset(DEST + "/SK_Wenwang_ElderGarments")
    if not mesh:
        raise RuntimeError("skeletal mesh import failed")
    # Material instances per slot
    mi = {k: make_material_instance(master, k, tex) for k in MAT_KEYS}
    try:
        mats = list(mesh.get_editor_property("materials"))
        changed = []
        for i, smat in enumerate(mats):
            slot = str(smat.get_editor_property("material_slot_name"))
            key = SLOT_TO_KEY.get(slot)
            if key is None:
                for prefix, k in SLOT_TO_KEY.items():
                    if slot.startswith(prefix):
                        key = k
                        break
            if key:
                try:
                    smat.set_editor_property("material_interface", mi[key])
                except Exception:
                    pass
            changed.append({"index": i, "slot": slot, "material": key})
        mesh.set_editor_property("materials", mats)
        for i, smat in enumerate(mats):
            key = SLOT_TO_KEY.get(str(smat.get_editor_property("material_slot_name")))
            if key:
                try:
                    mesh.set_material(i, mi[key])
                except Exception:
                    pass
    except Exception as exc:
        log("material assign warning: %s" % exc)
        changed = []
    save_asset(DEST + "/SK_Wenwang_ElderGarments")
    return mesh, changed


def main():
    root = project_root()
    stage = root / "Stage" / "Characters" / "ElderGarments"
    report = {"stage": "ue_import_elder_garments", "project": str(root), "dest": DEST, "success": False, "warnings": []}
    try:
        # Refuse to import during PIE if API available.
        try:
            if unreal.EditorLevelLibrary.get_game_world() is not None:
                raise RuntimeError("refusing import while PIE/game world is active")
        except AttributeError:
            pass
        tex = {}
        for key in MAT_KEYS:
            stem = TEX_KEY_TO_STEM[key]
            tdir = stage / "Assets" / "Textures"
            bc = import_texture(tdir / ("T_WenwangElder_%s_BC.png" % stem), "T_WenwangElder_%s_BC" % stem, "BC")
            nn = import_texture(tdir / ("T_WenwangElder_%s_N.png" % stem), "T_WenwangElder_%s_N" % stem, "N")
            orm = import_texture(tdir / ("T_WenwangElder_%s_ORM.png" % stem), "T_WenwangElder_%s_ORM" % stem, "ORM")
            tex[key] = {"BC": bc, "N": nn, "ORM": orm}
        master = make_master_material()
        mesh, slot_info = import_skeletal_mesh(stage / "Assets" / "Export" / "SK_Wenwang_ElderGarments.fbx", tex, master)
        report.update({
            "success": True, "mesh": mesh.get_path_name() if mesh else None,
            "master_material": master.get_path_name() if master else None,
            "slots": slot_info,
            "texture_keys": MAT_KEYS,
        })
    except Exception as exc:
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        log("ERROR " + str(exc))
    out = stage / "Reports" / "ue_import_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
