#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UE 5.9 editor-side import tool for 朝歌巨摆阵 PendulumArt (run manually in the
resident editor Python / official MCP Python scripting tool; never run headless).

Idempotent, small-batch, no Config/.uproject/plugin changes, no virtual textures,
no Nanite, no paid/license actions, no network. All outputs go under:
  /Game/Chaoge/PendulumArt/Textures   (18 x 2K class PBR maps)
  /Game/Chaoge/PendulumArt/Materials  (7 materials built with MaterialEditingLibrary)
  /Game/Chaoge/PendulumArt/Meshes     (9 FBX static meshes, no collision)

Order (run in separate calls if memory is tight; each batch is small):
  batch 1 "textures"  : import + configure textures (2K, BC normal/masks/default)
  batch 2 "materials" : create the 7 materials (same Graph API as Tools/DarkRuinsPass01)
  batch 3 "meshes"    : import 9 FBX, assign material slots, lightmap 64, no collision
  batch 4 "validate"  : verify slots/materials/LOD counts & print summary

Usage inside UE Python:
  import importlib.util, json
  spec = importlib.util.spec_from_file_location("pa_import", r"E:\\Projects\\ThreeBody\\Stage\\World\\PendulumArt\\Tools\\import_pendulum_art_ue.py")
  mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
  print(mod.run_batch("textures"))  # then "materials", "meshes", "validate"
"""
from __future__ import annotations

import json
import os
import traceback

import unreal

STAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEX_SRC = os.path.join(STAGE_DIR, "Assets", "Textures")
FBX_SRC = os.path.join(STAGE_DIR, "Assets", "FBX")
CFG_FILE = os.path.join(STAGE_DIR, "Config", "threebody-pendulum-art.json")

ROOT = "/Game/Chaoge/PendulumArt"
TEX_DIR = ROOT + "/Textures"
MAT_DIR = ROOT + "/Materials"
MESH_DIR = ROOT + "/Meshes"

# expected FBX -> material slot order (must match Blender exports / SKILL manifest)
MESH_SLOTS = {
    "SM_Pendulum_TowerA": ["M_PendulumStone", "M_PendulumIron"],
    "SM_Pendulum_TowerB": ["M_PendulumStone", "M_PendulumIron"],
    "SM_Pendulum_Bob": ["M_PendulumBob"],
    "SM_Pendulum_Lintel": ["M_PendulumStone", "M_PendulumRope", "M_PendulumIron", "M_PendulumWood"],
    "SM_Pendulum_SwingRig": ["M_PendulumRope", "M_PendulumStoneWear"],
    "SM_Pendulum_PulleyStand": ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope", "M_PendulumRopeCoil"],
    "SM_Pendulum_RopeAnchor": ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope"],
    "SM_PullRope_Short": ["M_PendulumRope"],
    "SM_PullRope_Long": ["M_PendulumRope"],
}

MATERIAL_SPECS = {
    "M_PendulumStone": {"D": "T_Pendulum_Stone_D", "N": "T_Pendulum_Stone_N", "R": "T_Pendulum_Stone_R",
                        "saturation": 0.72, "tint": [0.80, 0.84, 0.92], "normal_strength": 1.45, "rough_scale": 0.95, "rough_add": 0.03},
    "M_PendulumStoneWear": {"D": "T_Pendulum_Stone_D", "N": "T_Pendulum_Stone_N", "R": "T_Pendulum_Stone_R",
                            "saturation": 0.60, "tint": [0.52, 0.50, 0.50], "normal_strength": 1.10, "rough_scale": 0.95, "rough_add": 0.03},
    "M_PendulumBob": {"D": "T_Pendulum_Bob_D", "N": "T_Pendulum_Bob_N", "R": "T_Pendulum_Bob_R",
                      "saturation": 0.88, "tint": [1.06, 1.02, 0.97], "normal_strength": 1.30, "rough_scale": 0.92, "rough_add": 0.02},
    "M_PendulumRope": {"D": "T_Pendulum_Rope_D", "N": "T_Pendulum_Rope_N", "R": "T_Pendulum_Rope_R",
                       "saturation": 0.92, "tint": [1.45, 1.28, 1.06], "normal_strength": 1.50, "rough_scale": 0.88, "rough_add": 0.04},
    "M_PendulumWood": {"D": "T_Pendulum_Wood_D", "N": "T_Pendulum_Wood_N", "R": "T_Pendulum_Wood_R",
                       "saturation": 0.95, "tint": [1.62, 1.44, 1.26], "normal_strength": 1.25, "rough_scale": 0.92, "rough_add": 0.02},
    "M_PendulumIron": {"D": "T_Pendulum_Iron_D", "N": "T_Pendulum_Iron_N", "R": "T_Pendulum_Iron_R", "M": "T_Pendulum_Iron_M",
                       "saturation": 0.70, "tint": [0.46, 0.43, 0.41], "normal_strength": 1.18, "rough_scale": 0.85, "rough_add": 0.05, "metal_tint": 0.80},
    "M_PendulumRopeCoil": {"D": "T_Pendulum_RopeCoil_D", "N": "T_Pendulum_RopeCoil_N",
                           "saturation": 0.95, "tint": [1.16, 1.10, 1.00], "normal_strength": 1.30, "rough_const": 0.85},
}


def log(msg):
    unreal.log("[PendulumArt] " + str(msg))


class Graph:
    """Material graph helper copied in API usage from Tools/DarkRuinsPass01/create_rock_material_ue.py."""
    def __init__(self, mat):
        self.mel = unreal.MaterialEditingLibrary
        self.mat = mat
        self.row = 0

    def new(self, cls, col, **props):
        expr = self.mel.create_material_expression(self.mat, cls, -2800 + int(col) * 280, -1200 + self.row * 120)
        self.row += 1
        if expr is None:
            raise RuntimeError("create_material_expression failed: %s" % cls)
        for k, v in props.items():
            if v is None:
                continue
            expr.set_editor_property(k, v)
        return expr

    def _input_name(self, expr, cands):
        names = [str(n) for n in self.mel.get_material_expression_input_names(expr)]
        norm = {}
        for n in names:
            k = n.strip().lower().replace(" ", "")
            norm.setdefault(k, n)
            norm.setdefault(k.split("(")[0], n)
        for c in cands:
            if c == "" and names:
                return names[0]
            ck = c.strip().lower().replace(" ", "")
            if ck in norm:
                return norm[ck]
        raise RuntimeError("pin not found on %s: %s vs %s" % (type(expr).__name__, cands, names))

    def link(self, src, dst, dst_cands, src_outputs=("",)):
        pin = self._input_name(dst, dst_cands)
        for out in src_outputs:
            try:
                if self.mel.connect_material_expressions(src, out, dst, pin):
                    return True
            except Exception:
                pass
        raise RuntimeError("connect failed %s%s -> %s[%s]" % (type(src).__name__, src_outputs, type(dst).__name__, pin))

    def prop(self, src, prop, src_outputs=("",)):
        for out in src_outputs:
            try:
                if self.mel.connect_material_property(src, out, prop):
                    return True
            except Exception:
                pass
        raise RuntimeError("property connect failed %s%s -> %s" % (type(src).__name__, src_outputs, prop))

    def scalar(self, name, default, col=1):
        return self.new(unreal.MaterialExpressionScalarParameter, col, parameter_name=name,
                        default_value=float(default), group="PendulumArt")

    def vector(self, name, rgb, col=1):
        return self.new(unreal.MaterialExpressionVectorParameter, col, parameter_name=name,
                        default_value=unreal.LinearColor(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0),
                        group="PendulumArt")

    def const(self, v, col=1):
        return self.new(unreal.MaterialExpressionConstant, col, r=float(v))

    def mul(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionMultiply, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def add(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionAdd, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def mask(self, a, r, g, b, col, out_a=("",)):
        n = self.new(unreal.MaterialExpressionComponentMask, col)
        try:
            n.set_editor_property("r", bool(r))
            n.set_editor_property("g", bool(g))
            n.set_editor_property("b", bool(b))
            n.set_editor_property("a", False)
        except Exception:
            pass
        self.link(a, n, ("",), out_a)
        return n

    def append(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionAppendVector, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def normalize(self, a, col, out_a=("",)):
        n = self.new(unreal.MaterialExpressionNormalize, col)
        self.link(a, n, ("VectorInput", "V"), out_a)
        return n

    def saturate(self, a, col, out_a=("",)):
        n = self.new(unreal.MaterialExpressionSaturate, col)
        self.link(a, n, ("",), out_a)
        return n

    def max(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionMax, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def min(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionMin, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def desaturate(self, a, fraction, col, out_a=("",), out_f=("",)):
        n = self.new(unreal.MaterialExpressionDesaturation, col)
        self.link(a, n, ("Input", ""), out_a)
        self.link(fraction, n, ("Fraction",), out_f)
        return n


def _import_files(tasks):
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    for i in range(0, len(tasks), 4):
        tools.import_asset_tasks(tasks[i:i + 4])


def batch_textures():
    eal = unreal.EditorAssetLibrary
    if not eal.does_directory_exist(TEX_DIR):
        eal.make_directory(TEX_DIR)
    tasks, report = [], []
    for fn in sorted(os.listdir(TEX_SRC)):
        ext = os.path.splitext(fn)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg"):
            continue
        name = os.path.splitext(fn)[0]
        asset_path = TEX_DIR + "/" + name
        if eal.does_asset_exist(asset_path):
            report.append({"name": name, "status": "exists_untouched"})
            continue
        t = unreal.AssetImportTask()
        t.filename = os.path.join(TEX_SRC, fn)
        t.destination_path = TEX_DIR
        t.destination_name = name
        t.replace_existing = False
        t.automated = True
        t.save = True
        tasks.append(t)
        report.append({"name": name, "status": "queued"})
    _import_files(tasks)
    # post-configure imported textures (linear masks/normal maps, no VT, 2K cap)
    out = []
    for r in report:
        if r["status"] != "queued":
            out.append(r)
            continue
        name = r["name"]
        tex = eal.load_asset(TEX_DIR + "/" + name)
        if tex is None:
            out.append({"name": name, "status": "FAILED_IMPORT"})
            continue
        try:
            if name.endswith("_N"):
                tex.set_editor_property("srgb", False)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP)
            elif name.endswith("_R") or name.endswith("_M") or name.endswith("_AO"):
                tex.set_editor_property("srgb", False)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
                tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
            else:
                tex.set_editor_property("srgb", True)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
                tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
            for prop, val in (("virtual_texture_streaming", False), ("max_texture_size", 2048), ("never_stream", False)):
                try:
                    tex.set_editor_property(prop, val)
                except Exception:
                    pass
            eal.save_loaded_asset(tex, False)
            out.append({"name": name, "status": "imported", "size": [tex.blueprint_get_size_x(), tex.blueprint_get_size_y()]})
        except Exception as exc:
            out.append({"name": name, "status": "CONFIG_ERROR", "error": str(exc)})
    return out


def _create_material(eal, asset_tools, name, spec, textures):
    mel = unreal.MaterialEditingLibrary
    path = MAT_DIR + "/" + name
    mat = asset_tools.create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset failed: " + path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("tangent_space_normal", True)
    try:
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    except Exception:
        pass
    g = Graph(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType
    sampler = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS, "M": CS.SAMPLERTYPE_MASKS}
    tn = {}
    for i, key in enumerate(("D", "N", "R", "M")):
        tname = spec.get(key)
        if not tname:
            continue
        tex = textures.get(tname)
        if tex is None:
            raise RuntimeError("missing texture asset %s for %s" % (tname, name))
        node = g.new(unreal.MaterialExpressionTextureSampleParameter2D, 1 + i,
                     parameter_name="Tex_" + key, texture=tex, sampler_type=sampler[key], group="PendulumArt")
        tn[key] = node

    # BaseColor: Desaturate(D, 1-saturation) * Tint
    sat = float(spec.get("saturation", 1.0))
    desat = g.desaturate(tn["D"], g.const(1.0 - sat, 2), 2, out_a=("RGB", "Color", ""))
    tint = g.vector("Tint", spec.get("tint", [1.0, 1.0, 1.0]), 2)
    base = g.saturate(g.mul(desat, tint, 3, out_a=("", "RGB"), out_b=("",)), 4)
    g.prop(base, MP.MP_BASE_COLOR, ("", "RGB"))

    # Normal: normalize(N); XY *= NormalStrength; append Z; normalize
    n_unit = g.normalize(tn["N"], 10, out_a=("RGB",))
    n_xy = g.mask(n_unit, True, True, False, 11)
    n_z = g.mask(n_unit, False, False, True, 11)
    nstr = g.scalar("NormalStrength", spec.get("normal_strength", 1.0), 11)
    n_vec = g.append(g.mul(n_xy, nstr, 12), n_z, 13)
    g.prop(g.normalize(n_vec, 14), MP.MP_NORMAL, ("",))

    # Roughness
    if "rough_const" in spec:
        g.prop(g.const(float(spec["rough_const"]), 15), MP.MP_ROUGHNESS, ("",))
    else:
        r_raw = g.mask(tn["R"], True, False, False, 15, out_a=("R", "RGB"))
        r_s = g.mul(r_raw, g.scalar("RoughnessScale", spec.get("rough_scale", 1.0), 15), 16)
        r_a = g.add(r_s, g.const(spec.get("rough_add", 0.0), 16), 17)
        r_lo = g.max(r_a, g.const(0.05, 17), 18)
        r_hi = g.min(r_lo, g.const(0.995, 18), 19)
        g.prop(g.saturate(r_hi, 19), MP.MP_ROUGHNESS, ("",))

    # Metallic
    if "M" in tn:
        m_raw = g.mask(tn["M"], True, False, False, 20, out_a=("R", "RGB"))
        m_val = g.mul(m_raw, g.scalar("MetalTint", spec.get("metal_tint", 1.0), 20), 21)
        g.prop(g.saturate(m_val, 21), MP.MP_METALLIC, ("",))
    else:
        g.prop(g.const(0.0, 21), MP.MP_METALLIC, ("",))
    g.prop(g.const(0.32, 22), MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    if eal.save_loaded_asset(mat, False) is False:
        raise RuntimeError("save_loaded_asset failed: " + path)
    return int(mel.get_num_material_expressions(mat))


def batch_materials():
    eal = unreal.EditorAssetLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    if not eal.does_directory_exist(MAT_DIR):
        eal.make_directory(MAT_DIR)
    textures = {}
    for spec in MATERIAL_SPECS.values():
        for key in ("D", "N", "R", "M"):
            if key in spec:
                if spec[key] not in textures:
                    tex = eal.load_asset(TEX_DIR + "/" + spec[key])
                    if tex is None:
                        raise RuntimeError("texture missing, run batch_textures first: " + spec[key])
                    textures[spec[key]] = tex
    results = []
    for name, spec in MATERIAL_SPECS.items():
        path = MAT_DIR + "/" + name
        if eal.does_asset_exist(path):
            existing = eal.load_asset(path)
            results.append({"name": name, "status": "exists_untouched", "is_material": bool(isinstance(existing, unreal.Material))})
            continue
        try:
            n_expr = _create_material(eal, asset_tools, name, spec, textures)
            results.append({"name": name, "status": "created", "expressions": n_expr})
        except Exception as exc:
            results.append({"name": name, "status": "FAILED", "error": str(exc), "trace": traceback.format_exc()[-600:]})
    return results


def _assign_mesh_materials(mesh, mat_names, mats):
    for i, nm in enumerate(mat_names):
        mat = mats.get(nm)
        if mat is None:
            raise RuntimeError("material asset missing: " + nm)
        ok = False
        if hasattr(mesh, "set_material"):
            try:
                mesh.set_material(i, mat)
                ok = True
            except Exception:
                ok = False
        if not ok:
            arr = list(mesh.get_editor_property("static_materials"))
            while len(arr) <= i:
                arr.append(unreal.StaticMaterial())
            arr[i].set_editor_property("material_interface", mat)
            arr[i].set_editor_property("material_slot_name", unreal.Name(nm))
            mesh.set_editor_property("static_materials", arr)


def batch_meshes():
    eal = unreal.EditorAssetLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    if not eal.does_directory_exist(MESH_DIR):
        eal.make_directory(MESH_DIR)
    mats = {nm: eal.load_asset(MAT_DIR + "/" + nm) for nm in MATERIAL_SPECS}
    tasks, queued = [], []
    for mesh_name in MESH_SLOTS:
        asset_path = MESH_DIR + "/" + mesh_name
        if eal.does_asset_exist(asset_path):
            queued.append((mesh_name, "exists_untouched"))
            continue
        fbx = os.path.join(FBX_SRC, mesh_name + ".fbx")
        if not os.path.isfile(fbx):
            queued.append((mesh_name, "MISSING_FBX"))
            continue
        t = unreal.AssetImportTask()
        t.filename = fbx
        t.destination_path = MESH_DIR
        t.destination_name = mesh_name
        t.replace_existing = False
        t.automated = True
        t.save = True
        try:
            opts = unreal.FbxImportUI()
            opts.import_mesh = True
            opts.import_as_skeletal = False
            opts.import_animations = False
            opts.import_materials = False
            opts.import_textures = False
            opts.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
            sm = opts.static_mesh_import_data
            for prop, val in (("combine_meshes", True), ("auto_generate_collision", False),
                              ("generate_lightmap_u_vs", True), ("remove_degenerates", False),
                              ("build_nanite", False), ("auto_compute_lod_distances", True)):
                try:
                    sm.set_editor_property(prop, val)
                except Exception:
                    pass
            t.options = opts
        except Exception as exc:
            log("FBX options fallback for %s: %s" % (mesh_name, exc))
        tasks.append(t)
        queued.append((mesh_name, "queued"))
    _import_files(tasks)

    out = []
    for mesh_name, st in queued:
        if st == "exists_untouched":
            out.append({"mesh": mesh_name, "status": st})
            continue
        if st != "queued":
            out.append({"mesh": mesh_name, "status": st})
            continue
        mesh = eal.load_asset(MESH_DIR + "/" + mesh_name)
        if mesh is None or not isinstance(mesh, unreal.StaticMesh):
            out.append({"mesh": mesh_name, "status": "FAILED_IMPORT"})
            continue
        try:
            _assign_mesh_materials(mesh, MESH_SLOTS[mesh_name], mats)
            for prop, val in (("light_map_resolution", 64), ("light_map_coordinate_index", 0)):
                try:
                    mesh.set_editor_property(prop, val)
                except Exception:
                    pass
            try:
                ns = mesh.get_editor_property("nanite_settings")
                ns.set_editor_property("enabled", False)
                mesh.set_editor_property("nanite_settings", ns)
            except Exception:
                pass
            # optional auto-LOD generation (best effort; safe no-op when API differs)
            try:
                smes = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
                if smes and hasattr(smes, "set_lod_count") and smes.get_lod_count(mesh) == 1:
                    smes.set_lod_count(mesh, 3)
            except Exception as exc:
                log("auto LOD skipped for %s: %s" % (mesh_name, exc))
            eal.save_loaded_asset(mesh, False)
            out.append({"mesh": mesh_name, "status": "imported", "slots": MESH_SLOTS[mesh_name]})
        except Exception as exc:
            out.append({"mesh": mesh_name, "status": "POST_ERROR", "error": str(exc), "trace": traceback.format_exc()[-600:]})
    return out


def batch_validate():
    eal = unreal.EditorAssetLibrary
    rep = {"textures": [], "materials": [], "meshes": [], "ok": True}
    for name in sorted(MATERIAL_SPECS):
        for key in ("D", "N", "R", "M"):
            tname = MATERIAL_SPECS[name].get(key)
            if tname and tname not in rep["textures"]:
                tex = eal.load_asset(TEX_DIR + "/" + tname)
                rep["textures"].append({"name": tname, "exists": tex is not None})
                if tex is None:
                    rep["ok"] = False
    for name in sorted(MATERIAL_SPECS):
        mat = eal.load_asset(MAT_DIR + "/" + name)
        rep["materials"].append({"name": name, "exists": mat is not None,
                                 "expressions": int(unreal.MaterialEditingLibrary.get_num_material_expressions(mat)) if mat else 0})
        if mat is None:
            rep["ok"] = False
    for name, slots in MESH_SLOTS.items():
        mesh = eal.load_asset(MESH_DIR + "/" + name)
        if mesh is None:
            rep["meshes"].append({"name": name, "exists": False})
            rep["ok"] = False
            continue
        entry = {"name": name, "exists": True, "lods": int(mesh.get_num_lods()),
                 "tris_lod0": int(mesh.get_num_triangles(0)) if hasattr(mesh, "get_num_triangles") else -1,
                 "slots": []}
        try:
            arr = mesh.get_editor_property("static_materials")
            for i in range(len(arr)):
                mi = arr[i].get_editor_property("material_interface")
                entry["slots"].append(mi.get_path_name() if mi else None)
        except Exception as exc:
            entry["slots_error"] = str(exc)
        rep["meshes"].append(entry)
    return rep


def run_batch(which):
    if which == "textures":
        return json.dumps({"batch": "textures", "items": batch_textures()}, ensure_ascii=False)
    if which == "materials":
        return json.dumps({"batch": "materials", "items": batch_materials()}, ensure_ascii=False)
    if which == "meshes":
        return json.dumps({"batch": "meshes", "items": batch_meshes()}, ensure_ascii=False)
    if which == "validate":
        return json.dumps({"batch": "validate", "report": batch_validate()}, ensure_ascii=False)
    return json.dumps({"error": "unknown batch " + str(which)})


def run_all():
    """Convenience for a single manual editor-Python call; recommended: run_batch per batch."""
    out = {"textures": json.loads(run_batch("textures")),
           "materials": json.loads(run_batch("materials")),
           "meshes": json.loads(run_batch("meshes")),
           "validate": json.loads(run_batch("validate"))}
    return json.dumps(out, ensure_ascii=False)
