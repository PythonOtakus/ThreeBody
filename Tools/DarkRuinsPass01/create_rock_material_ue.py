#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create the lightweight Dark Ruins rock material + relay material instances.

Runs inside the resident UE editor through the official MCP Python scripting
tool (non-PIE only). Uses only existing project 2K textures
(/Game/Chaoge/Surface/Textures/T_Chaoge_Rock_{D,N,R}); creates no textures, no
virtual textures, no config/plugin changes.

Created assets (all new, idempotent; existing assets are never overwritten):
  /Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock   (UV0 PBR material)
  /Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart
  /Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa
  /Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw
  /Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw
"""
from __future__ import annotations

import json
import traceback

MAT_DIR = "/Game/Chaoge/DarkRuins/Materials"
MAT_NAME = "M_ChaogeDarkRuinsRock"
MAT_PATH = MAT_DIR + "/" + MAT_NAME
TEX_DIR = "/Game/Chaoge/Surface/Textures"
TEXTURES = {"D": "T_Chaoge_Rock_D", "N": "T_Chaoge_Rock_N", "R": "T_Chaoge_Rock_R"}

# relay MI object path -> (material parent path, params)
# Relay MI parameter values (tuned after PIE visual review: sharper cliff UV tiling, darker albedo
# for figure-ground separation against lit guards, stronger normal detail).
UPDATE_RELAY_PARAMS = True
MI_SPECS = [
    {
        "path": "/Game/MS/3D/Quarry_Cliff_ubhubhyda/Smart/MI_ubhubhyda_Smart",
        "params": {"UVScale": 1.6, "TintStrength": 0.50, "Brightness": 0.80, "NormalStrength": 1.0,
                   "RoughnessScale": 1.0, "ZoneTint": [0.78, 0.62, 0.48]},
    },
    {
        "path": "/Game/MS/3D/Cracked_Nordic_Beach_Cliff_ulypfbkqa/MI_Cracked_Nordic_Beach_Cliff_ulypfbkqa",
        "params": {"UVScale": 1.2, "TintStrength": 0.42, "Brightness": 0.90, "NormalStrength": 1.0,
                   "RoughnessScale": 1.0, "ZoneTint": [0.62, 0.66, 0.73]},
    },
    {
        "path": "/Game/MS/3D/Nordic_Beach_Rock_vgjjbfvmw/MI_Nordic_Beach_Rock_vgjjbfvmw",
        "params": {"UVScale": 1.0, "TintStrength": 0.38, "Brightness": 1.0, "NormalStrength": 0.9,
                   "RoughnessScale": 1.0, "ZoneTint": [0.78, 0.70, 0.60]},
    },
    {
        "path": "/Game/MS/3D/Nordic_Beach_Rock_vgjicivmw/MI_Nordic_Beach_Rock_vgjicivmw",
        "params": {"UVScale": 1.0, "TintStrength": 0.36, "Brightness": 1.0, "NormalStrength": 0.9,
                   "RoughnessScale": 1.0, "ZoneTint": [0.64, 0.66, 0.70]},
    },
]

SCALAR_DEFAULTS = {
    "UVScale": 1.0, "TintStrength": 0.35, "Brightness": 1.0, "NormalStrength": 0.9, "RoughnessScale": 1.0,
}
VEC_DEFAULTS = {"ZoneTint": (0.80, 0.65, 0.52)}


def log(msg):
    unreal.log("[ChaogeDarkRuins] " + str(msg))


class Graph:
    def __init__(self, mat):
        self.mel = unreal.MaterialEditingLibrary
        self.mat = mat
        self.row = 0

    def new(self, cls, col, **props):
        expr = self.mel.create_material_expression(self.mat, cls, -2800 + int(col) * 320, -1200 + self.row * 130)
        self.row += 1
        if expr is None:
            raise RuntimeError("create_material_expression failed: %s" % cls)
        for k, v in props.items():
            if v is None:
                continue
            try:
                expr.set_editor_property(k, v)
            except Exception as exc:
                raise RuntimeError("set_editor_property(%s) failed on %s: %s" % (k, cls, exc))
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
                        default_value=float(default), group="DarkRuinsRock")

    def vector(self, name, rgb, col=1):
        return self.new(unreal.MaterialExpressionVectorParameter, col, parameter_name=name,
                        default_value=unreal.LinearColor(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0),
                        group="DarkRuinsRock")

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

    def lerp(self, a, b, alpha, col, out_a=("",), out_b=("",), out_alpha=("",)):
        n = self.new(unreal.MaterialExpressionLinearInterpolate, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        self.link(alpha, n, ("Alpha", ""), out_alpha)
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


def build_material(asset_tools, eal, textures):
    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(MAT_PATH):
        mat = eal.load_asset(MAT_PATH)
        if not isinstance(mat, unreal.Material):
            raise RuntimeError("existing %s is not a Material; refusing to touch" % MAT_PATH)
        log("reuse existing material %s (no rebuild)" % MAT_PATH)
        return mat, {"status": "reused_existing", "expressions": int(mel.get_num_material_expressions(mat))}

    if not eal.does_directory_exist(MAT_DIR):
        eal.make_directory(MAT_DIR)
    mat = asset_tools.create_asset(MAT_NAME, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset failed: " + MAT_PATH)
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
    tc = g.new(unreal.MaterialExpressionTextureCoordinate, 0, coordinate_index=0, u_tiling=1.0, v_tiling=1.0)
    uv_scale = g.scalar("UVScale", SCALAR_DEFAULTS["UVScale"], 1)
    uv = g.mul(tc, uv_scale, 2, out_a=("",), out_b=("",))

    sampler = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS}
    tn = {}
    for i, key in enumerate(("D", "N", "R")):
        node = g.new(unreal.MaterialExpressionTextureSampleParameter2D, 3 + i,
                     parameter_name="Tex_" + key, texture=textures[key], sampler_type=sampler[key],
                     group="DarkRuinsRock")
        g.link(uv, node, ("UVs", "UV", "Coordinates", ""))
        tn[key] = node

    # Albedo: D.rgb * lerp(white, ZoneTint, TintStrength) * Brightness, saturated.
    white = g.new(unreal.MaterialExpressionConstant3Vector, 5,
                  constant=unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    zone = g.vector("ZoneTint", VEC_DEFAULTS["ZoneTint"], 5)
    tstr = g.scalar("TintStrength", SCALAR_DEFAULTS["TintStrength"], 5)
    tint = g.lerp(white, zone, tstr, 6, out_a=("",), out_b=("RGB",))
    bright = g.scalar("Brightness", SCALAR_DEFAULTS["Brightness"], 6)
    tinted = g.mul(tn["D"], tint, 7, out_a=("RGB",), out_b=("",))
    lit = g.mul(tinted, bright, 8)
    base = g.saturate(lit, 9)
    g.prop(base, MP.MP_BASE_COLOR, ("", "RGB"))

    # Normal: sampler already decoded; scale XY by NormalStrength, recombine and normalize.
    n_unit = g.normalize(tn["N"], 10, out_a=("RGB",))
    n_xy = g.mask(n_unit, True, True, False, 11)
    n_z = g.mask(n_unit, False, False, True, 11)
    nstr = g.scalar("NormalStrength", SCALAR_DEFAULTS["NormalStrength"], 11)
    n_xy_s = g.mul(n_xy, nstr, 12)
    n_vec = g.append(n_xy_s, n_z, 13, out_a=("",), out_b=("",))
    n_final = g.normalize(n_vec, 14)
    g.prop(n_final, MP.MP_NORMAL, ("",))

    # Roughness: R.r * RoughnessScale clamped to [0.35, 0.98].
    r_raw = g.mask(tn["R"], True, False, False, 15, out_a=("R",))
    rscale = g.scalar("RoughnessScale", SCALAR_DEFAULTS["RoughnessScale"], 15)
    r_s = g.mul(r_raw, rscale, 16)
    r_lo = g.max(r_s, g.new(unreal.MaterialExpressionConstant, 16, r=0.35), 17)
    r_hi = g.min(r_lo, g.new(unreal.MaterialExpressionConstant, 17, r=0.98), 18)
    g.prop(r_hi, MP.MP_ROUGHNESS, ("",))
    g.prop(g.new(unreal.MaterialExpressionConstant, 18, r=0.32), MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    ok = eal.save_loaded_asset(mat, False)
    if ok is False:
        raise RuntimeError("save_loaded_asset failed: " + MAT_PATH)
    log("built %s expressions=%d" % (MAT_PATH, int(mel.get_num_material_expressions(mat))))
    return mat, {"status": "created", "expressions": int(mel.get_num_material_expressions(mat))}


def build_mis(asset_tools, eal, mat):
    mel = unreal.MaterialEditingLibrary
    results = []
    for spec in MI_SPECS:
        path = spec["path"]
        pkg, name = path.rsplit("/", 1)
        if eal.does_asset_exist(path):
            if not UPDATE_RELAY_PARAMS:
                results.append({"path": path, "status": "exists_untouched"})
                continue
            # Only our own relay MI at this exact path: verify parent is our lightweight material.
            mi = eal.load_asset(path)
            if not isinstance(mi, unreal.MaterialInstanceConstant):
                raise RuntimeError("existing asset at relay path is not a MaterialInstanceConstant: " + path)
            parent = mi.get_editor_property("parent")
            if parent is None or parent.get_path_name().split(".")[0] != MAT_PATH:
                raise RuntimeError("relay MI parent is not %s; refusing to modify %s" % (MAT_PATH, path))
            for k, v in spec["params"].items():
                if k == "ZoneTint":
                    mel.set_material_instance_vector_parameter_value(
                        mi, k, unreal.LinearColor(float(v[0]), float(v[1]), float(v[2]), 1.0))
                else:
                    mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
            mel.update_material_instance(mi)
            ok = eal.save_loaded_asset(mi, False)
            if ok is False:
                raise RuntimeError("save MI failed: " + path)
            results.append({"path": path, "status": "updated_own_relay_mi", "params": spec["params"]})
            log("updated relay MI %s" % path)
            continue
        if not eal.does_directory_exist(pkg):
            eal.make_directory(pkg)
        mi = asset_tools.create_asset(name, pkg, unreal.MaterialInstanceConstant,
                                      unreal.MaterialInstanceConstantFactoryNew())
        if mi is None:
            raise RuntimeError("create MI failed: " + path)
        mel.set_material_instance_parent(mi, mat)
        for k, v in spec["params"].items():
            if k == "ZoneTint":
                mel.set_material_instance_vector_parameter_value(
                    mi, k, unreal.LinearColor(float(v[0]), float(v[1]), float(v[2]), 1.0))
            else:
                mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
        mel.update_material_instance(mi)
        ok = eal.save_loaded_asset(mi, False)
        if ok is False:
            raise RuntimeError("save MI failed: " + path)
        results.append({"path": path, "status": "created", "params": spec["params"]})
        log("built MI %s" % path)
    return results


def main():
    try:
        eal = unreal.EditorAssetLibrary
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
        textures = {}
        for key, name in TEXTURES.items():
            tp = TEX_DIR + "/" + name
            tex = eal.load_asset(tp)
            if tex is None or not isinstance(tex, unreal.Texture):
                raise RuntimeError("missing project texture " + tp)
            textures[key] = tex
        mat, mat_info = build_material(asset_tools, eal, textures)
        mis = build_mis(asset_tools, eal, mat)
        return json.dumps({"ok": True, "material": dict(mat_info, path=MAT_PATH), "mis": mis})
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc), "trace": traceback.format_exc()[-1500:]})


main()
