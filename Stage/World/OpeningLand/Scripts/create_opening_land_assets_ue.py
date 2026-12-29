#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpeningLand in-editor asset builder for UE 5.9 (idempotent, additive only).

Run inside the resident UE 5.9 editor (Tools > Execute Python Script...) AFTER
the new scan meshes were copied to Content/MS/3D (install_opening_land.py).
It never opens/restarts the editor, never compiles C++, never touches Config,
and never rewrites an existing unrelated asset.

Creates / reuses (all inside /Game/Chaoge/OpeningLand):
  Textures/T_OpeningLand_Footprint_Leader    (imported 512x2048 linear mask, wrapping)
  Textures/T_OpeningLand_Footprint_Follower
  Materials/M_OpeningLand_Terrain            (15x PBR samples: existing Gravel/Rock 2K scans + existing 1K snow scan)
  Materials/M_OpeningLand_Footprint_Decal    (DBuffer deferred decal, scanned gravel detail)
  Materials/MI_OpeningLand_Rock_{Buff,Cold,Dark}   (parent: existing M_ChaogeDarkRuinsRock)
  Materials/MI_OpeningLand_Footprint_{Leader,Follower}
  Materials/MI_OpeningLand_Rock_* relay MIs  (only new, empty paths under /Game/MS/3D/<new scan>/)

Re-running skips existing assets after read-only parameter validation.  No
textures are duplicated for rocks/terrain; only 2 tiny footprint strip masks
are imported.  The report is written to Stage/World/OpeningLand/import_report.json.
"""
from __future__ import annotations

import json
import math
import os
import traceback
from pathlib import Path

try:
    import unreal  # type: ignore
except Exception as exc:  # pragma: no cover - inside UE only
    raise SystemExit("create_opening_land_assets_ue.py must run inside the UE 5.9 editor: %s" % exc)

PREFIX = "[ThreeBodyOpeningLand]"
REBUILD_OWN_MATERIALS = False  # existing OpeningLand master materials are never rebuilt by default

OWN_ROOT = "/Game/Chaoge/OpeningLand"
TEX_DEST = OWN_ROOT + "/Textures"
MAT_DEST = OWN_ROOT + "/Materials"
TERRAIN_MAT_NAME = "M_OpeningLand_Terrain"
TERRAIN_MAT_PATH = MAT_DEST + "/" + TERRAIN_MAT_NAME
DECAL_MAT_NAME = "M_OpeningLand_Footprint_Decal"
DECAL_MAT_PATH = MAT_DEST + "/" + DECAL_MAT_NAME

EXISTING_TEX_DIR = "/Game/Chaoge/Surface/Textures"
EXISTING_TEXTURES = {
    ("Gravel", "D"): "T_Chaoge_Gravel_D",
    ("Gravel", "N"): "T_Chaoge_Gravel_N",
    ("Gravel", "R"): "T_Chaoge_Gravel_R",
    ("Rock", "D"): "T_Chaoge_Rock_D",
    ("Rock", "N"): "T_Chaoge_Rock_N",
    ("Rock", "R"): "T_Chaoge_Rock_R",
}
SNOW_TEX_DIR = "/Game/Iceland_Environment/Textures/Snow"
SNOW_TEXTURES = {"D": "T_snow_02_diff_1k", "N": "T_snow_02_nor_1k", "R": "T_snow_02_rough_1k"}
ROCK_PARENT_PATH = "/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock"
ROCK_PARENT_OBJECT = ROCK_PARENT_PATH + ".M_ChaogeDarkRuinsRock"
LUMA = (0.2126, 0.7152, 0.0722)

TERRAIN_SCALARS = {
    "NormalStrength": 0.92, "RoughnessScale": 1.0, "MaxAlbedoLuma": 0.46,
    "SnowCoverage": 0.55, "AlbedoScale": 0.92, "MicroContrast": 1.35,
}
TERRAIN_UV = {
    "Gravel": {"near_scale": 0.00220, "near_rot": 24.0, "far_scale": 0.00068, "far_rot": -38.0, "far_off": (0.31, 0.57)},
    "Rock": {"near_scale": 0.00340, "near_rot": 67.0, "far_scale": 0.00095, "far_rot": -21.0, "far_off": (0.17, 0.43)},
}
TERRAIN_TEX_PARAMS = [
    ("T_Gravel_D_Near", "Gravel", "D", "near"), ("T_Gravel_D_Far", "Gravel", "D", "far"),
    ("T_Gravel_N_Near", "Gravel", "N", "near"), ("T_Gravel_N_Far", "Gravel", "N", "far"),
    ("T_Gravel_R_Near", "Gravel", "R", "near"), ("T_Gravel_R_Far", "Gravel", "R", "far"),
    ("T_Rock_D_Near", "Rock", "D", "near"), ("T_Rock_D_Far", "Rock", "D", "far"),
    ("T_Rock_N_Near", "Rock", "N", "near"), ("T_Rock_N_Far", "Rock", "N", "far"),
    ("T_Rock_R_Near", "Rock", "R", "near"), ("T_Rock_R_Far", "Rock", "R", "far"),
    ("T_Snow_D", "Snow", "D", "single"), ("T_Snow_N", "Snow", "N", "single"), ("T_Snow_R", "Snow", "R", "single"),
]
SNOW_UV = {"scale": 0.0036, "rot": 12.0, "offset": (0.23, 0.61)}
NOISE_SPECS = {
    "macro": (0.00026, "NOISEFUNCTION_GRADIENT_ALU"),
    "mid": (0.00145, "NOISEFUNCTION_GRADIENT_ALU"),
    "fine": (0.01050, "NOISEFUNCTION_VALUE_ALU"),
}

# World-space layered frozen ground: real 2K Gravel/Rock PBR detail, cool/warm soil,
# patchy frost crust (not a full white blanket), exposed dark rock on steep slopes,
# scorched earth kept legible, capped albedo for the fixed-exposure opening light.
TERRAIN_HLSL = r"""
float3 gd = max(GravelD, 0.0);
float3 rd = max(RockD, 0.0);
float3 gn = normalize(GravelN);
float3 rn = normalize(RockN);
float gl = dot(gd, float3(0.2126, 0.7152, 0.0722));
float rl = dot(rd, float3(0.2126, 0.7152, 0.0722));

float c = saturate(Cold + (NMacro - 0.5) * 0.16 + (NMid - 0.5) * 0.12 + (NFine - 0.5) * 0.05);
float rk = saturate(RockW + (NMid - 0.5) * 0.22 + (NMacro - 0.5) * 0.14);
float rockMask = smoothstep(0.22, 0.66, rk);
float burnBase = saturate(Burn);
float burnMask = smoothstep(0.18, 0.72, burnBase + (NMid - 0.5) * 0.32 * burnBase + (NFine - 0.5) * 0.20 * burnBase);
burnMask = saturate(burnMask * (0.35 + 0.65 * saturate(burnBase * 3.0)));

float3 grayscale = float3(gl, gl, gl);
float3 soil = lerp(grayscale, gd, 0.57);
float3 soilCold = soil * float3(0.78, 0.88, 1.01) * 0.88;
float3 soilWarm = soil * float3(0.98, 0.90, 0.81) * 0.92;
float warmBlend = smoothstep(0.10, 0.80, c);
float3 colSoil = lerp(soilWarm, soilCold, warmBlend);
float scoured = smoothstep(0.44, 0.72, NMid) * (0.35 + 0.65 * smoothstep(0.25, 0.75, NMacro));
colSoil *= lerp(1.04, 0.86, scoured);
float microTone = clamp(0.5 + (gl - 0.19) * 3.6 * MicroContrast, 0.0, 1.0);
colSoil *= lerp(0.86, 1.10, microTone);

float3 rock = lerp(float3(rl, rl, rl), rd, 0.58);
rock *= float3(0.52, 0.56, 0.62);
rock *= lerp(0.70, 1.05, saturate(Tone));
rock *= lerp(0.86, 1.10, smoothstep(0.22, 0.62, rl));
float strata = smoothstep(0.25, 0.75, NMacro + (Tone - 0.5) * 0.5);
rock = lerp(rock * 0.82, rock, strata);

float3 burn = lerp(grayscale, gd, 0.32) * float3(0.20, 0.185, 0.17) * lerp(0.65, 1.15, saturate(Tone));
burn += float3(0.010, 0.009, 0.008);

float driftWave = NMacro * 0.62 + NMid * 0.38;
float snowField = c * 0.62 + SnowCoverage * 0.34 + driftWave * 0.42 - 0.38 - rockMask * 0.22;
float snowMask = smoothstep(0.46, 0.80, snowField);
snowMask *= saturate(1.0 - rockMask * 0.92);
snowMask *= saturate(1.0 - burnMask);
snowMask *= lerp(0.80, 1.0, smoothstep(0.24, 0.68, NFine + (NMid - 0.5) * 0.50));
snowMask = saturate(snowMask);

float3 sd = max(SnowD, 0.0);
float snowLum = dot(sd, float3(0.2126, 0.7152, 0.0722));
float3 frost = sd * float3(0.46, 0.50, 0.55);
frost *= lerp(0.86, 1.04, smoothstep(0.20, 0.62, snowLum));
frost *= lerp(0.92, 1.05, smoothstep(0.28, 0.72, NMid));

float3 col = lerp(colSoil, rock, rockMask);
col = lerp(col, burn, burnMask);
col = lerp(col, frost, snowMask * 0.92);
col *= AlbedoScale * lerp(0.94, 1.06, smoothstep(0.2, 0.8, NMacro));
float lum = max(dot(col, float3(0.2126, 0.7152, 0.0722)), 0.0001);
float cap = max(MaxAlbedoLuma, 0.04);
col *= min(1.0, cap / lum);

float rkBlend = smoothstep(0.30, 0.70, rk);
float3 nBase = normalize(lerp(gn, rn, rkBlend));
float3 sn = normalize(SnowN);
float snowNw = saturate(snowMask * 0.85);
float3 n = normalize(lerp(nBase, sn, snowNw));
float nStr = NormalStrength * lerp(1.06, 0.92, snowNw);
n.xy *= nStr * lerp(0.92, 1.08, saturate(NMid + (NFine - 0.5) * 0.25));
NormalOut = normalize(n);

float rough = lerp(GravelR, RockR, rockMask);
rough = lerp(rough, clamp(SnowR, 0.0, 1.0), snowMask * 0.82);
rough = clamp(rough * RoughnessScale + 0.025 + 0.025 * snowMask + 0.035 * burnMask, 0.32, 0.96);
RoughnessOut = rough;
return saturate(col);
""".strip()

DECAL_SCALARS = {
    "TrailVOffset": 0.0, "TrailVScale": 1.0, "DetailUVScale": 8.0,
    "MudOpacity": 0.46, "MudRoughness": 0.90,
}
DECAL_MUD_DEFAULT = (0.074, 0.060, 0.049)
DECAL_TEX_PARAMS = ["FootprintStrip", "DetailGravelD"]

ROCK_TONES = {
    "Buff": {"UVScale": 1.35, "TintStrength": 0.46, "Brightness": 0.92, "NormalStrength": 1.0, "RoughnessScale": 1.0, "ZoneTint": (0.84, 0.76, 0.64)},
    "Cold": {"UVScale": 1.25, "TintStrength": 0.44, "Brightness": 0.88, "NormalStrength": 1.0, "RoughnessScale": 1.0, "ZoneTint": (0.65, 0.73, 0.83)},
    "Dark": {"UVScale": 1.15, "TintStrength": 0.52, "Brightness": 0.72, "NormalStrength": 1.0, "RoughnessScale": 1.0, "ZoneTint": (0.40, 0.41, 0.44)},
}
NEW_RELAY_MIS = [
    ("/Game/MS/3D/Icelandic_Rock_Assembly_tdbmcflda/MI_Icelandic_Rock_Assembly_tdbmcflda", "Cold"),
    ("/Game/MS/3D/Icelandic_Rock_Plates_skxfS/MI_Icelandic_Rock_Plates_skxfS", "Buff"),
    ("/Game/MS/3D/Beach_Boulder_ukopeijs/MI_Beach_Boulder_ukopeijs", "Buff"),
    ("/Game/MS/3D/Beach_Boulder_ukopeess/MI_Beach_Boulder_ukopeess", "Cold"),
    ("/Game/MS/3D/Beach_Boulder_uisjbbis/MI_Beach_Boulder_uisjbbis", "Buff"),
    ("/Game/MS/3D/Beach_Rock_wenobjws/MI_Beach_Rock_wenobjws", "Buff"),
    ("/Game/MS/3D/Nordic_Beach_Rock_uknnfet/MI_Nordic_Beach_Rock_uknnfet_01", "Cold"),
    ("/Game/MS/3D/Quarry_Cliff_ubjuddqda/Smart/MI_ubjuddqda_Smart", "Cold"),
    ("/Game/MS/3D/Huge_Nordic_Coastal_Cliff_venrdcgga/MI_Huge_Nordic_Coastal_Cliff_venrdcgga_01", "Cold"),
]
FOOTPRINT_TEX_SRC = {
    "Leader": "T_OpeningLand_Footprint_Leader.png",
    "Follower": "T_OpeningLand_Footprint_Follower.png",
}
FOOTPRINT_MI_SPECS = {
    "Leader": {"MudOpacity": 0.44, "MudRoughness": 0.90, "MudColor": (0.074, 0.060, 0.049)},
    "Follower": {"MudOpacity": 0.38, "MudRoughness": 0.92, "MudColor": (0.070, 0.066, 0.060)},
}


def log(msg):
    unreal.log(PREFIX + " " + str(msg))


def log_warn(msg):
    unreal.log_warning(PREFIX + " " + str(msg))


def _try_set(obj, prop, value):
    try:
        obj.set_editor_property(prop, value)
        return True
    except Exception as first:
        try:
            setattr(obj, prop, value)
            return True
        except Exception:
            log_warn("optional property not set: %s=%r (%s)" % (prop, value, first))
            return False


def _enum_member(enum_cls, names):
    members = {}
    try:
        for n in dir(enum_cls):
            if not n.startswith("_"):
                members[n] = getattr(enum_cls, n)
    except Exception:
        pass
    for n in names:
        if n in members:
            return members[n]
    for n, v in members.items():
        for want in names:
            if want.lower() in n.lower():
                return v
    return None


def stage_dir() -> Path:
    here = Path(__file__).resolve()
    cand = here.parents[1]
    if (cand / "Scripts").is_dir():
        return cand
    try:
        proj = Path(unreal.Paths.project_dir()).resolve()
        cand = proj / "Stage" / "World" / "OpeningLand"
        if cand.is_dir():
            return cand
    except Exception:
        pass
    return here.parents[1]


# ----------------------------------------------------------------------------
# Graph helpers (same pin-resolution approach as the working SurfaceNext graph)
# ----------------------------------------------------------------------------
class GraphBuilder:
    def __init__(self, mat):
        self.mat = mat
        self.mel = unreal.MaterialEditingLibrary
        self.row = 0
        self.fallback_pins = 0

    def new_expr(self, expr_cls, col=0, **props):
        x = -3200 + int(col) * 320
        y = -2600 + self.row * 130
        self.row += 1
        expr = self.mel.create_material_expression(self.mat, expr_cls, x, y)
        if expr is None:
            raise RuntimeError("create_material_expression failed: %s" % expr_cls)
        for k, v in props.items():
            if v is None:
                continue
            try:
                expr.set_editor_property(k, v)
            except Exception as exc:
                raise RuntimeError("set_editor_property(%s) failed on %s: %s" % (k, expr_cls, exc))
        return expr

    @staticmethod
    def _key(name):
        return str(name).strip().lower().replace(" ", "")

    def _resolve_input(self, expr, candidates):
        try:
            names = [str(n) for n in self.mel.get_material_expression_input_names(expr)]
        except Exception:
            names = []
        if not names:
            self.fallback_pins += 1
            return candidates[0]
        norm = {}
        for name in names:
            k = self._key(name)
            norm.setdefault(k, name)
            norm.setdefault(k.split("(")[0], name)
        for cand in candidates:
            if cand == "":
                return names[0]
            ck = self._key(cand)
            if ck in norm:
                return norm[ck]
        raise RuntimeError("Cannot resolve input pin on %s: candidates=%s actual=%s" %
                           (type(expr).__name__, list(candidates), names))

    def link(self, src, dst, dst_inputs, src_outputs=("",)):
        input_name = self._resolve_input(dst, dst_inputs)
        for out in src_outputs:
            try:
                ok = self.mel.connect_material_expressions(src, out, dst, input_name)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError("connect_material_expressions failed: %s%s -> %s[%s]" %
                           (type(src).__name__, list(src_outputs), type(dst).__name__, input_name))

    def prop(self, src, material_property, src_outputs=("",)):
        for out in src_outputs:
            try:
                ok = self.mel.connect_material_property(src, out, material_property)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError("connect_material_property failed: %s%s -> %s" %
                           (type(src).__name__, list(src_outputs), material_property))

    def const(self, value, col=1):
        return self.new_expr(unreal.MaterialExpressionConstant, col, r=float(value))

    def const3(self, x, y, z, col=1):
        return self.new_expr(unreal.MaterialExpressionConstant3Vector, col,
                             constant=unreal.LinearColor(float(x), float(y), float(z), 1.0))

    def scalar(self, name, default, col=1, group="OpeningLand"):
        return self.new_expr(unreal.MaterialExpressionScalarParameter, col, parameter_name=name,
                             default_value=float(default), group=group, sort_priority=0)

    def vector(self, name, rgb, col=1, group="OpeningLand"):
        return self.new_expr(unreal.MaterialExpressionVectorParameter, col, parameter_name=name,
                             default_value=unreal.LinearColor(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0),
                             group=group, sort_priority=0)

    def tex_param(self, name, texture, uv_node, sampler_type, sort_priority, col=4, group="OpeningLandTextures"):
        node = self.new_expr(unreal.MaterialExpressionTextureSampleParameter2D, col,
                             parameter_name=name, texture=texture, group=group, sort_priority=int(sort_priority))
        if sampler_type is not None:
            try:
                node.set_editor_property("sampler_type", sampler_type)
            except Exception as exc:
                log_warn("sampler_type not set on %s: %s" % (name, exc))
        self.link(uv_node, node, ("UVs", "UV", "Coordinates", ""), ("",))
        return node

    def _binary(self, cls, a, b, col, out_a=("",), out_b=("",)):
        n = self.new_expr(cls, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def mul(self, a, b, col, out_a=("",), out_b=("",)):
        return self._binary(unreal.MaterialExpressionMultiply, a, b, col, out_a, out_b)

    def add(self, a, b, col, out_a=("",), out_b=("",)):
        return self._binary(unreal.MaterialExpressionAdd, a, b, col, out_a, out_b)

    def sub(self, a, b, col, out_a=("",), out_b=("",)):
        return self._binary(unreal.MaterialExpressionSubtract, a, b, col, out_a, out_b)

    def max(self, a, b, col, out_a=("",), out_b=("",)):
        return self._binary(unreal.MaterialExpressionMax, a, b, col, out_a, out_b)

    def dot(self, a, b, col, out_a=("",), out_b=("",)):
        return self._binary(unreal.MaterialExpressionDotProduct, a, b, col, out_a, out_b)

    def append(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new_expr(unreal.MaterialExpressionAppendVector, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def lerp(self, a, b, alpha, col, out_a=("",), out_b=("",), out_alpha=("",)):
        n = self.new_expr(unreal.MaterialExpressionLinearInterpolate, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        self.link(alpha, n, ("Alpha", "Alpha (S)"), out_alpha)
        return n

    def saturate(self, a, col, out_a=("",)):
        n = self.new_expr(unreal.MaterialExpressionSaturate, col)
        self.link(a, n, ("",), out_a)
        return n

    def mask(self, a, r, g, b, al, col, out_a=("",)):
        n = self.new_expr(unreal.MaterialExpressionComponentMask, col, r=bool(r), g=bool(g), b=bool(b), a=bool(al))
        self.link(a, n, ("",), out_a)
        return n

    def noise(self, pos, scale, func_name, col):
        fn = _enum_member(unreal.NoiseFunction, [func_name, func_name.replace("NOISEFUNCTION_", "")])
        node = self.new_expr(unreal.MaterialExpressionNoise, col, scale=float(scale), quality=1,
                            noise_function=fn, levels=1, output_min=0.0, output_max=1.0, turbulence=False)
        self.link(pos, node, ("World Position", "Position", "Coordinates", ""))
        return node


def _check_material_props(mat, mel, expected_tex, expected_scalar, expected_vector):
    actual_tex = set(str(n) for n in mel.get_texture_parameter_names(mat))
    actual_scalar = set(str(n) for n in mel.get_scalar_parameter_names(mat))
    try:
        actual_vector = set(str(n) for n in mel.get_vector_parameter_names(mat))
    except Exception:
        actual_vector = set()
    missing = []
    if expected_tex - actual_tex:
        missing.append("textures=%s" % sorted(expected_tex - actual_tex))
    if expected_scalar - actual_scalar:
        missing.append("scalars=%s" % sorted(expected_scalar - actual_scalar))
    if expected_vector - actual_vector:
        missing.append("vectors=%s" % sorted(expected_vector - actual_vector))
    if missing:
        raise RuntimeError("material parameter validation failed: " + ", ".join(missing))
    return {"textures": sorted(actual_tex), "scalars": sorted(actual_scalar), "vectors": sorted(actual_vector)}


# ----------------------------------------------------------------------------
# Existing textures (read-only) + two footprint mask imports
# ----------------------------------------------------------------------------
def load_existing_textures(eal):
    textures = {}
    for (set_key, map_key), name in EXISTING_TEXTURES.items():
        path = EXISTING_TEX_DIR + "/" + name
        tex = eal.load_asset(path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("required existing project texture missing: " + path)
        textures[(set_key, map_key)] = tex
        expected_srgb = map_key == "D"
        try:
            srgb_now = bool(tex.get_editor_property("srgb"))
            if srgb_now != expected_srgb:
                log_warn("%s srgb=%s (expected %s); left untouched" % (path, srgb_now, expected_srgb))
        except Exception:
            pass
    for map_key, name in SNOW_TEXTURES.items():
        path = SNOW_TEX_DIR + "/" + name
        tex = eal.load_asset(path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("required existing project snow texture missing: " + path)
        textures[("Snow", map_key)] = tex
    log("read-only loaded %d existing project textures (6x2K Gravel/Rock + 3x1K Snow; no duplicates, no edits)" % len(textures))
    return textures


def sampler_type_for_texture(tex):
    """Pick a sampler matching the existing texture's own compression (never edits the texture)."""
    cs = unreal.MaterialSamplerType
    try:
        comp = str(tex.get_editor_property("compression_settings"))
        srgb = bool(tex.get_editor_property("srgb"))
    except Exception:
        return cs.SAMPLERTYPE_COLOR
    if "TC_NORMALMAP" in comp:
        return cs.SAMPLERTYPE_NORMAL
    if "TC_MASKS" in comp:
        return cs.SAMPLERTYPE_MASKS
    if "TC_GRAYSCALE" in comp:
        return getattr(cs, "SAMPLERTYPE_GRAYSCALE", cs.SAMPLERTYPE_LINEAR_COLOR)
    if "TC_ALPHA" in comp:
        return getattr(cs, "SAMPLERTYPE_ALPHA", cs.SAMPLERTYPE_LINEAR_COLOR)
    return cs.SAMPLERTYPE_COLOR if srgb else cs.SAMPLERTYPE_LINEAR_COLOR


def ensure_footprint_texture(asset_tools, eal, stage: Path, key: str) -> tuple:
    dest_name = "T_OpeningLand_Footprint_" + key
    asset_path = TEX_DEST + "/" + dest_name
    src = stage / "Textures" / FOOTPRINT_TEX_SRC[key]
    info = {"asset_path": asset_path, "source_png": str(src)}
    if eal.does_asset_exist(asset_path):
        tex = eal.load_asset(asset_path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("existing %s is not a Texture; refusing to overwrite" % asset_path)
        info["status"] = "reused_existing"
    else:
        if not src.exists():
            raise RuntimeError("footprint mask PNG missing: %s (run Scripts/generate_footprint_masks.py)" % src)
        if not eal.does_directory_exist(TEX_DEST):
            eal.make_directory(TEX_DEST)
        task = unreal.AssetImportTask()
        task.filename = str(src)
        task.destination_path = TEX_DEST
        task.destination_name = dest_name
        task.replace_existing = False
        _try_set(task, "replace_existing_settings", False)
        task.automated = True
        task.save = True
        task.factory = unreal.TextureFactory()
        asset_tools.import_asset_tasks([task])
        tex = eal.load_asset(asset_path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("footprint texture import failed: " + asset_path)
        cs = _enum_member(unreal.TextureCompressionSettings, ["TC_MASKS"])
        grp = _enum_member(unreal.TextureGroup, ["TEXTUREGROUP_WORLD"])
        addr = _enum_member(unreal.TextureAddress, ["TA_WRAP"])
        tex.set_editor_property("srgb", False)
        if cs is not None:
            tex.set_editor_property("compression_settings", cs)
        if grp is not None:
            _try_set(tex, "lod_group", grp)
        if addr is not None:
            _try_set(tex, "address_x", addr)
            _try_set(tex, "address_y", addr)
        _try_set(tex, "compression_no_alpha", True)
        _try_set(tex, "never_stream", False)
        mip = _enum_member(unreal.TextureMipGenSettings, ["TMGS_FROM_TEXTURE_GROUP"])
        if mip is not None:
            _try_set(tex, "mip_gen_settings", mip)
        try:
            tex.post_edit_change()
        except Exception:
            pass
        saved = eal.save_loaded_asset(tex, False)
        if saved is False:
            raise RuntimeError("failed to save imported texture " + asset_path)
        info["status"] = "imported"
    # Validate settings (read-only); never silently modify a pre-existing asset.
    try:
        srgb_now = bool(tex.get_editor_property("srgb"))
        comp_now = str(tex.get_editor_property("compression_settings"))
        if srgb_now:
            raise RuntimeError("%s must be linear (srgb=False)" % asset_path)
        if "TC_MASKS" not in comp_now:
            raise RuntimeError("%s compression=%s (expected TC_MASKS)" % (asset_path, comp_now))
        info["compression"] = comp_now
    except RuntimeError:
        raise
    except Exception as exc:
        info["readback_warning"] = str(exc)
    info["bytes_png"] = int(src.stat().st_size) if src.exists() else None
    return tex, info


# ----------------------------------------------------------------------------
# Terrain master material
# ----------------------------------------------------------------------------
def make_uv(g, xy, swap_xy, scale, angle_deg, offset, col, label):
    theta = math.radians(angle_deg)
    cs = g.const(scale * math.cos(theta), col)
    ss = g.const(scale * math.sin(theta), col)
    part_x = g.mul(xy, cs, col + 1)
    part_sw = g.mul(swap_xy, ss, col + 1)
    uv = g.add(part_x, part_sw, col + 2)
    if offset is not None:
        off = g.new_expr(unreal.MaterialExpressionConstant2Vector, col + 2, r=float(offset[0]), g=float(offset[1]))
        uv = g.add(uv, off, col + 3)
    return uv


def build_terrain_material(asset_tools, eal, textures):
    mel = unreal.MaterialEditingLibrary
    info = {"asset_path": TERRAIN_MAT_PATH, "object_path": TERRAIN_MAT_PATH + "." + TERRAIN_MAT_NAME}
    if eal.does_asset_exist(TERRAIN_MAT_PATH):
        mat = eal.load_asset(TERRAIN_MAT_PATH)
        if not isinstance(mat, unreal.Material):
            raise RuntimeError("existing %s is not a Material; refusing to overwrite" % TERRAIN_MAT_PATH)
        if not REBUILD_OWN_MATERIALS:
            params = _check_material_props(mat, mel, set(p[0] for p in TERRAIN_TEX_PARAMS),
                                           set(TERRAIN_SCALARS), set())
            info.update(status="reused_existing", expression_count=int(mel.get_num_material_expressions(mat)), parameters=params)
            log("reused existing terrain material (no rebuild): %s" % TERRAIN_MAT_PATH)
            return mat, info
        mel.delete_all_material_expressions(mat)
    else:
        if not eal.does_directory_exist(MAT_DEST):
            eal.make_directory(MAT_DEST)
        mat = asset_tools.create_asset(TERRAIN_MAT_NAME, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
        if mat is None:
            raise RuntimeError("create_asset failed: " + TERRAIN_MAT_PATH)

    mat.set_editor_property("blend_mode", _enum_member(unreal.BlendMode, ["BLEND_OPAQUE"]))
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "material_domain", _enum_member(unreal.MaterialDomain, ["MD_SURFACE"]))
    _try_set(mat, "shading_model", _enum_member(unreal.MaterialShadingModel, ["MSM_DEFAULT_LIT"]))

    g = GraphBuilder(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType
    CMOT = unreal.CustomMaterialOutputType

    wp = g.new_expr(unreal.MaterialExpressionWorldPosition, 0)
    xy = g.mask(wp, True, True, False, False, 1)
    x_axis = g.mask(xy, True, False, False, False, 1)
    y_axis = g.mask(xy, False, True, False, False, 1)
    neg_y = g.mul(y_axis, g.const(-1.0, 2), 2)
    swap_xy = g.append(neg_y, x_axis, 3)

    uv_nodes = {}
    for set_key in ("Gravel", "Rock"):
        s = TERRAIN_UV[set_key]
        uv_nodes[set_key] = {
            "near": make_uv(g, xy, swap_xy, s["near_scale"], s["near_rot"], None, 4, set_key + " near"),
            "far": make_uv(g, xy, swap_xy, s["far_scale"], s["far_rot"], s["far_off"], 5, set_key + " far"),
        }

    sampler_for = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS}
    meas = {}
    for idx, (pname, set_key, map_key, which) in enumerate(TERRAIN_TEX_PARAMS):
        if set_key == "Snow":
            continue
        node = g.tex_param(pname, textures[(set_key, map_key)], uv_nodes[set_key][which], sampler_for[map_key], idx, col=5)
        meas[(set_key, map_key, which)] = node
    snow_uv = make_uv(g, xy, swap_xy, SNOW_UV["scale"], SNOW_UV["rot"], SNOW_UV["offset"], 6, "Snow")
    for idx, mk in enumerate(("D", "N", "R")):
        tex = textures[("Snow", mk)]
        meas[("Snow", mk, "single")] = g.tex_param(
            "T_Snow_" + mk, tex, snow_uv, sampler_type_for_texture(tex), 20 + idx, col=6)

    vc = g.new_expr(unreal.MaterialExpressionVertexColor, 1)
    cold = g.mask(vc, True, False, False, False, 2)
    rock_w = g.mask(vc, False, True, False, False, 2)
    burn = g.mask(vc, False, False, True, False, 2)
    tone = g.mask(vc, False, False, False, True, 2)

    noise = {k: g.noise(wp, v[0], v[1], 3) for k, v in NOISE_SPECS.items()}

    def rval(key, which):
        # Sampler type MASKS: read the scalar R pin directly (no RGB-component ambiguity).
        return meas[(key, "R", which)]

    def rlerp(a, b, c, col):
        return g.lerp(a, b, c, col, out_a=("R",), out_b=("R",))

    # Blend the near/far pairs in the graph (far weight 0.38), then feed one value per pin.
    far_w = g.const(0.38, 6)
    gd = g.lerp(meas[("Gravel", "D", "near")], meas[("Gravel", "D", "far")], far_w, 7, out_a=("RGB",), out_b=("RGB",))
    rd = g.lerp(meas[("Rock", "D", "near")], meas[("Rock", "D", "far")], far_w, 7, out_a=("RGB",), out_b=("RGB",))
    gn = g.lerp(meas[("Gravel", "N", "near")], meas[("Gravel", "N", "far")], far_w, 7, out_a=("RGB",), out_b=("RGB",))
    rn = g.lerp(meas[("Rock", "N", "near")], meas[("Rock", "N", "far")], far_w, 7, out_a=("RGB",), out_b=("RGB",))
    gr = rlerp(rval("Gravel", "near"), rval("Gravel", "far"), far_w, 7)
    rr = rlerp(rval("Rock", "near"), rval("Rock", "far"), far_w, 7)
    inputs = [("GravelD", gd, ("",)), ("RockD", rd, ("",)), ("GravelN", gn, ("",)), ("RockN", rn, ("",)),
              ("GravelR", gr, ("",)), ("RockR", rr, ("",)),
              ("Cold", cold, ("",)), ("RockW", rock_w, ("",)), ("Burn", burn, ("",)), ("Tone", tone, ("",)),
              ("NMacro", noise["macro"], ("",)), ("NMid", noise["mid"], ("",)), ("NFine", noise["fine"], ("",))]
    inputs += [("SnowD", meas[("Snow", "D", "single")], ("RGB",)),
               ("SnowN", meas[("Snow", "N", "single")], ("RGB",)),
               ("SnowR", meas[("Snow", "R", "single")], ("R",))]
    for sname, sdef in TERRAIN_SCALARS.items():
        inputs.append((sname, g.scalar(sname, sdef, 9, group="OpeningLandTerrain"), ("",)))

    node = g.new_expr(unreal.MaterialExpressionCustom, 8, code=TERRAIN_HLSL,
                      output_type=CMOT.CMOT_FLOAT3, desc="OpeningLand layered frozen ground")
    for name, _src, _out in inputs:
        mel.add_custom_input(node, name)
    mel.add_custom_output(node, "NormalOut", CMOT.CMOT_FLOAT3)
    mel.add_custom_output(node, "RoughnessOut", CMOT.CMOT_FLOAT1)
    for name, src, out in inputs:
        g.link(src, node, (name,), out)
    g.prop(node, MP.MP_BASE_COLOR, ("RGB", ""))
    g.prop(node, MP.MP_NORMAL, ("NormalOut",))
    g.prop(node, MP.MP_ROUGHNESS, ("RoughnessOut",))
    g.prop(g.const(0.30, 12), MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    params = _check_material_props(mat, mel, set(p[0] for p in TERRAIN_TEX_PARAMS), set(TERRAIN_SCALARS), set())
    if eal.save_loaded_asset(mat, False) is False:
        raise RuntimeError("save_loaded_asset failed: " + TERRAIN_MAT_PATH)
    info.update(status="created", expression_count=int(mel.get_num_material_expressions(mat)),
                pin_resolution_fallbacks=g.fallback_pins, parameters=params,
                uv_specs=TERRAIN_UV, scalar_defaults=TERRAIN_SCALARS, far_weight=0.38,
                texture_sources="6 existing project 2K Gravel/Rock textures (12 samples) + 3 existing 1K Snow textures (3 samples); no new terrain textures")
    log("created terrain material %s: %d expressions, fallback_pins=%d" %
        (TERRAIN_MAT_PATH, info["expression_count"], g.fallback_pins))
    return mat, info


# ----------------------------------------------------------------------------
# Footprint deferred decal material
# ----------------------------------------------------------------------------
def build_decal_material(asset_tools, eal, strip_tex, detail_tex):
    mel = unreal.MaterialEditingLibrary
    info = {"asset_path": DECAL_MAT_PATH, "object_path": DECAL_MAT_PATH + "." + DECAL_MAT_NAME}
    if eal.does_asset_exist(DECAL_MAT_PATH):
        mat = eal.load_asset(DECAL_MAT_PATH)
        if not isinstance(mat, unreal.Material):
            raise RuntimeError("existing %s is not a Material; refusing to overwrite" % DECAL_MAT_PATH)
        if not REBUILD_OWN_MATERIALS:
            params = _check_material_props(mat, mel, set(DECAL_TEX_PARAMS), set(DECAL_SCALARS), {"MudColor"})
            info.update(status="reused_existing", expression_count=int(mel.get_num_material_expressions(mat)), parameters=params)
            log("reused existing decal material (no rebuild): %s" % DECAL_MAT_PATH)
            return mat, info
        mel.delete_all_material_expressions(mat)
    else:
        if not eal.does_directory_exist(MAT_DEST):
            eal.make_directory(MAT_DEST)
        mat = asset_tools.create_asset(DECAL_MAT_NAME, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
        if mat is None:
            raise RuntimeError("create_asset failed: " + DECAL_MAT_PATH)

    domain = _enum_member(unreal.MaterialDomain, ["MD_DEFERRED_DECAL"])
    blend = _enum_member(unreal.BlendMode, ["BLEND_TRANSLUCENT"])
    mat.set_editor_property("material_domain", domain)
    mat.set_editor_property("blend_mode", blend)
    mat.set_editor_property("two_sided", False)
    _try_set(mat, "tangent_space_normal", False)
    # UE 5.9 derives DBuffer Color/Roughness from the connected BaseColor/Roughness
    # outputs + BLEND_Translucent (the old EDecalBlendMode property is deprecated).

    g = GraphBuilder(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType

    tc = g.new_expr(unreal.MaterialExpressionTextureCoordinate, 0, coordinate_index=0, u_tiling=1.0, v_tiling=1.0)
    # DeferredDecal.usf: DecalUV = (local Z, local Y) -> TexCoord.x along strip, .y across band.
    along = g.mask(tc, True, False, False, False, 1)
    across = g.mask(tc, False, True, False, False, 1)
    v_scale = g.scalar("TrailVScale", DECAL_SCALARS["TrailVScale"], 2, group="OpeningLandDecal")
    v_off = g.scalar("TrailVOffset", DECAL_SCALARS["TrailVOffset"], 2, group="OpeningLandDecal")
    v_along = g.add(g.mul(along, v_scale, 3), v_off, 4)
    strip_uv = g.append(across, v_along, 5)

    strip = g.tex_param("FootprintStrip", strip_tex, strip_uv, CS.SAMPLERTYPE_MASKS, 0, col=5, group="OpeningLandDecal")

    dscale = g.scalar("DetailUVScale", DECAL_SCALARS["DetailUVScale"], 6, group="OpeningLandDecal")
    duv = g.mul(tc, dscale, 7)
    detail = g.tex_param("DetailGravelD", detail_tex, duv, CS.SAMPLERTYPE_COLOR, 1, col=7, group="OpeningLandDecal")
    luma = g.dot(detail, g.const3(LUMA[0], LUMA[1], LUMA[2], 8), 8, out_a=("RGB",))
    detail_mul = g.add(g.mul(luma, g.const(0.68, 9), 9), g.const(0.66, 9), 10)
    mud_color = g.vector("MudColor", DECAL_MUD_DEFAULT, 9, group="OpeningLandDecal")
    col_node = g.saturate(g.mul(mud_color, detail_mul, 11), 12)
    g.prop(col_node, MP.MP_BASE_COLOR, ("", "RGB"))

    opacity = g.scalar("MudOpacity", DECAL_SCALARS["MudOpacity"], 12, group="OpeningLandDecal")
    op = g.saturate(g.mul(strip, opacity, 13, out_a=("R",)), 14)
    g.prop(op, MP.MP_OPACITY, ("",))

    rough = g.scalar("MudRoughness", DECAL_SCALARS["MudRoughness"], 14, group="OpeningLandDecal")
    g.prop(rough, MP.MP_ROUGHNESS, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    params = _check_material_props(mat, mel, set(DECAL_TEX_PARAMS), set(DECAL_SCALARS), {"MudColor"})
    if eal.save_loaded_asset(mat, False) is False:
        raise RuntimeError("save_loaded_asset failed: " + DECAL_MAT_PATH)
    info.update(status="created", expression_count=int(mel.get_num_material_expressions(mat)),
                pin_resolution_fallbacks=g.fallback_pins, parameters=params,
                scalar_defaults=DECAL_SCALARS, uv_convention="TexCoord.x=along path (scaled/offset), TexCoord.y=across 0.84m band",
                blend_mode="BLEND_Translucent + MD_DeferredDecal + BaseColor/Roughness outputs (UE 5.9 auto DBuffer Color/Roughness before base pass)", alpha_source="FootprintStrip.R * MudOpacity")
    log("created footprint decal material %s: %d expressions" % (DECAL_MAT_PATH, info["expression_count"]))
    return mat, info


# ----------------------------------------------------------------------------
# Material instances (own folder + relay MIs for new scan paths only)
# ----------------------------------------------------------------------------
def upsert_mi(asset_tools, eal, mel, path, parent, scalars=None, vectors=None, textures=None):
    pkg, name = path.rsplit("/", 1)
    parent_only = parent.get_path_name().split(".")[0]
    scalars = scalars or {}
    vectors = vectors or {}
    textures = textures or {}
    if eal.does_asset_exist(path):
        mi = eal.load_asset(path)
        if not isinstance(mi, unreal.MaterialInstanceConstant):
            raise RuntimeError("existing asset at %s is not a MaterialInstanceConstant; refusing" % path)
        cur_parent = mi.get_editor_property("parent")
        if cur_parent is None or cur_parent.get_path_name().split(".")[0] != parent_only:
            raise RuntimeError("existing MI %s parent mismatch (expected %s); refusing to modify" % (path, parent_only))
        status = "updated_own_mi"
    else:
        if not eal.does_directory_exist(pkg):
            eal.make_directory(pkg)
        mi = asset_tools.create_asset(name, pkg, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        if mi is None:
            raise RuntimeError("create MI failed: " + path)
        mel.set_material_instance_parent(mi, parent)
        status = "created_mi"
    for k, v in scalars.items():
        mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
    for k, v in vectors.items():
        mel.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(float(v[0]), float(v[1]), float(v[2]), 1.0))
    for k, v in textures.items():
        mel.set_material_instance_texture_parameter_value(mi, k, v)
    mel.update_material_instance(mi)
    if eal.save_loaded_asset(mi, False) is False:
        raise RuntimeError("save MI failed: " + path)
    return {"path": path, "status": status, "parent": parent_only,
            "scalars": scalars, "vectors": vectors, "textures": [t.get_path_name() for t in textures.values()]}


def main():
    stage = stage_dir()
    eal = unreal.EditorAssetLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    mel = unreal.MaterialEditingLibrary
    report = {"schema": 1, "generator": "Stage/World/OpeningLand/Scripts/create_opening_land_assets_ue.py",
              "status": "running", "own_root": OWN_ROOT, "textures": {}, "materials": {}, "material_instances": []}

    textures = load_existing_textures(eal)
    strip_textures = {}
    for key in ("Leader", "Follower"):
        tex, info = ensure_footprint_texture(asset_tools, eal, stage, key)
        strip_textures[key] = tex
        report["textures"]["T_OpeningLand_Footprint_" + key] = info

    terrain_mat, terrain_info = build_terrain_material(asset_tools, eal, textures)
    report["materials"]["terrain"] = terrain_info
    decal_mat, decal_info = build_decal_material(asset_tools, eal, strip_textures["Leader"], textures[("Gravel", "D")])
    report["materials"]["footprint_decal"] = decal_info

    rock_parent = eal.load_asset(ROCK_PARENT_PATH)
    if rock_parent is None or not isinstance(rock_parent, unreal.MaterialInterface):
        raise RuntimeError("required existing rock parent material missing: " + ROCK_PARENT_PATH)
    tone_parents = {}
    for tone, params in ROCK_TONES.items():
        path = MAT_DEST + "/MI_OpeningLand_Rock_" + tone
        sc = {k: v for k, v in params.items() if k != "ZoneTint"}
        vec = {"ZoneTint": params["ZoneTint"]}
        info = upsert_mi(asset_tools, eal, mel, path, rock_parent, scalars=sc, vectors=vec)
        tone_parents[tone] = eal.load_asset(path)
        report["material_instances"].append(info)

    for rel_path, tone in NEW_RELAY_MIS:
        parent = tone_parents.get(tone) or rock_parent
        report["material_instances"].append(
            upsert_mi(asset_tools, eal, mel, rel_path, parent, scalars={}, vectors={}))

    for key in ("Leader", "Follower"):
        spec = FOOTPRINT_MI_SPECS[key]
        path = MAT_DEST + "/MI_OpeningLand_Footprint_" + key
        info = upsert_mi(asset_tools, eal, mel, path, decal_mat,
                         scalars={"MudOpacity": spec["MudOpacity"], "MudRoughness": spec["MudRoughness"]},
                         vectors={"MudColor": spec["MudColor"]},
                         textures={"FootprintStrip": strip_textures[key]})
        report["material_instances"].append(info)

    report["status"] = "ok"
    log("SUCCESS: terrain + decal materials, %d material instances, 2 footprint masks ready" % len(report["material_instances"]))
    return report


# Run unconditionally (UE Execute Python Script does not guarantee __name__ == "__main__").
_OUT = None
try:
    _OUT = main()
except Exception as _exc:
    _OUT = {"schema": 1, "status": "failed", "error": str(_exc), "trace": traceback.format_exc()[-2500:]}
    try:
        unreal.log_error(PREFIX + " FAILED: " + str(_exc))
    except Exception:
        pass
try:
    _path = Path(os.environ.get("OPENING_LAND_REPORT_PATH") or (stage_dir() / "import_report.json"))
    _path.parent.mkdir(parents=True, exist_ok=True)
    _path.write_text(json.dumps(_OUT, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
except Exception as _write_exc:
    try:
        unreal.log_warning(PREFIX + " could not write import_report.json: %s" % _write_exc)
    except Exception:
        pass
try:
    unreal.log(PREFIX + " RESULT " + json.dumps(_OUT, ensure_ascii=False)[:6000])
except Exception:
    pass
if _OUT.get("status") != "ok":
    raise RuntimeError(PREFIX + " asset build failed: " + str(_OUT.get("error")))
