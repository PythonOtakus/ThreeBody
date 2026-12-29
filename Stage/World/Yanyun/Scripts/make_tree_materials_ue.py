#!/usr/bin/env python3
"""Create Yanyun tree master materials under /Game/Chaoge/Yanyun/Materials.

Uses only textures already imported by the Megaplants packs. The original
Megaplants material instances depend on the experimental ProceduralVegetationEditor
plugin content and are left untouched. These two self-contained masters replace
them on the skeletal tree components at runtime.
"""
import unreal

DEST = "/Game/Chaoge/Yanyun/Materials"
BARK_NAME = "M_Yanyun_Bark"
FOLIAGE_NAME = "M_Yanyun_Foliage"

eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary


def ensure_material(name):
    path = "%s/%s" % (DEST, name)
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mat = at.create_asset(name, DEST, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        raise RuntimeError("create_asset failed: " + path)
    return mat


def make_bark():
    mat = ensure_material(BARK_NAME)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("used_with_skeletal_mesh", True)
    mat.set_editor_property("used_with_static_mesh", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mat.set_editor_property("used_with_nanite", True)

    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -520, -160)
    tex.set_editor_property("parameter_name", "BaseTex")
    tex.set_editor_property("texture", unreal.EditorAssetLibrary.load_asset("/Game/Megaplant_Library/Tree_Ginkgo/Textures/T_Ginkgo_Trunkmat_C"))

    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -520, 120)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 0.92, 0.82, 1.0))

    mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -260, -100)
    mel.connect_material_expressions(tex, "RGB", mul, "A")
    mel.connect_material_expressions(tint, "RGB", mul, "B")
    bright = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 220)
    bright.set_editor_property("parameter_name", "Brightness")
    bright.set_editor_property("default_value", 1.8)
    mul2 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, -80)
    mel.connect_material_expressions(mul, "", mul2, "A")
    mel.connect_material_expressions(bright, "", mul2, "B")
    mel.connect_material_property(mul2, "", unreal.MaterialProperty.MP_BASE_COLOR)

    rough = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 360)
    rough.set_editor_property("parameter_name", "Roughness")
    rough.set_editor_property("default_value", 0.86)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)

    spec = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 460)
    spec.set_editor_property("parameter_name", "Specular")
    spec.set_editor_property("default_value", 0.24)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    return mat


def make_foliage():
    mat = ensure_material(FOLIAGE_NAME)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("opacity_mask_clip_value", 0.33)
    mat.set_editor_property("used_with_skeletal_mesh", True)
    mat.set_editor_property("used_with_static_mesh", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    mat.set_editor_property("used_with_nanite", True)

    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -520, -160)
    tex.set_editor_property("parameter_name", "BaseTex")
    tex.set_editor_property("texture", unreal.EditorAssetLibrary.load_asset("/Game/Megaplant_Library/Tree_Ginkgo/Textures/T_Ginkgo_Foliage_01_CA"))

    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -520, 120)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))

    mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -260, -100)
    mel.connect_material_expressions(tex, "RGB", mul, "A")
    mel.connect_material_expressions(tint, "RGB", mul, "B")

    bright = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 220)
    bright.set_editor_property("parameter_name", "Brightness")
    bright.set_editor_property("default_value", 1.0)
    mul2 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, -80)
    mel.connect_material_expressions(mul, "", mul2, "A")
    mel.connect_material_expressions(bright, "", mul2, "B")
    mel.connect_material_property(mul2, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(tex, "A", unreal.MaterialProperty.MP_OPACITY_MASK)

    rough = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 360)
    rough.set_editor_property("parameter_name", "Roughness")
    rough.set_editor_property("default_value", 0.72)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)

    spec = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -520, 460)
    spec.set_editor_property("parameter_name", "Specular")
    spec.set_editor_property("default_value", 0.22)
    mel.connect_material_property(spec, "", unreal.MaterialProperty.MP_SPECULAR)

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    return mat


def main():
    if not eal.does_directory_exist(DEST):
        eal.make_directory(DEST)
    make_bark()
    make_foliage()
    unreal.log("[YanyunTreeMat] created %s/%s and %s/%s" % (DEST, BARK_NAME, DEST, FOLIAGE_NAME))


if __name__ == "__main__":
    main()
