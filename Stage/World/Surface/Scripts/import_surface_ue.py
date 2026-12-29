#!/usr/bin/env python3
"""ChaogeUE5 Surface PBR importer for Unreal Engine 5.9 Editor Python.

Run INSIDE the UE 5.9 Editor (Tools > Execute Python Script, or unattended
`UnrealEditor-Cmd.exe <project>.uproject -run=pythonscript -script="<this file>"`).

What it does, idempotently:
  1. Verifies the six CC0 Poly Haven JPG files against Stage/World/Surface/manifest.json.
  2. Imports them to /Game/Chaoge/Surface/Textures as T_Chaoge_{Gravel|Rock}_{D|N|R}
     with PBR-correct settings (sRGB off for N/R, normal DX = FlipGreenChannel off,
     world texture groups, masks roughness).
  3. Builds /Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR:
       - absolute world XY UVs (terrain lies in the world XY plane, units = cm)
       - true dual-scale sampling (near + far, independently rotated + offset) for
         D / N / R of BOTH sets to break the source gravel's horizontal banding
       - luma-normalised palette re-tint (ZoneTint, TintStrength) so the existing
         22-colour terrain zoning survives on real photo detail
       - gravel <-> rock blend (RockAmount), moderate normal strength
         (NormalStrength, XY-scaled then renormalised), roughness clamp 0.30..0.96
  4. Recompiles, validates parameter names and saves all assets + import_report.json.

No API key, no network access, no engine C++ or project config is modified here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import struct
import traceback
from pathlib import Path

try:
    import unreal  # type: ignore
except Exception as exc:  # pragma: no cover - only runs inside UE
    raise SystemExit(
        "import_surface_ue.py must be executed by Unreal Engine 5.9 Editor Python "
        "(unreal module not available in this interpreter)."
    ) from exc


MAT_DEST = "/Game/Chaoge/Surface/Materials"
TEX_DEST = "/Game/Chaoge/Surface/Textures"
MAT_NAME = "M_ChaogeTerrain_PBR"
MAT_OBJECT_PATH = MAT_DEST + "/" + MAT_NAME + "." + MAT_NAME

# Calibrated from manifest.json statistics (mean linear Rec.709 luma of each diffuse).
GRAVEL_REF_LUMA = 0.198
ROCK_REF_LUMA = 0.345
LUMA_WEIGHTS = (0.2126, 0.7152, 0.0722)
MACRO_MIX = 0.38  # far-scale weight for dual-scale anti-tiling
SAND_LINEAR = (0.5457, 0.3231, 0.1413, 1.0)  # linearised #C39A69 (P_Sand), sensible preview default

# UV scale is per centimetre: UV = Rot(theta) * WorldXY_cm * scale + offset. Wrap is automatic.
# near/far repeats: Gravel 3.125 m / 11.76 m, Rock 3.70 m / 15.87 m.
# The near/far rotations differ because sandy_gravel_02's diffuse has strong horizontal
# sedimentary bands; aligning both scales on the world X/Y axes makes that repeat obvious.
UV_SPECS = {
    "Gravel": {"near_scale": 0.0032, "near_rotation_deg": 28.0,
               "far_scale": 0.00085, "far_rotation_deg": -34.0, "far_offset": (0.37, 0.61)},
    "Rock": {"near_scale": 0.0027, "near_rotation_deg": 17.0,
             "far_scale": 0.00063, "far_rotation_deg": -46.0, "far_offset": (0.19, 0.43)},
}

# (material parameter name, manifest set key, map key, near/far)
TEX_PARAMS = [
    ("T_Gravel_D_Near", "Gravel", "D", "near"),
    ("T_Gravel_D_Far", "Gravel", "D", "far"),
    ("T_Gravel_N_Near", "Gravel", "N", "near"),
    ("T_Gravel_N_Far", "Gravel", "N", "far"),
    ("T_Gravel_R_Near", "Gravel", "R", "near"),
    ("T_Gravel_R_Far", "Gravel", "R", "far"),
    ("T_Rock_D_Near", "Rock", "D", "near"),
    ("T_Rock_D_Far", "Rock", "D", "far"),
    ("T_Rock_N_Near", "Rock", "N", "near"),
    ("T_Rock_N_Far", "Rock", "N", "far"),
    ("T_Rock_R_Near", "Rock", "R", "near"),
    ("T_Rock_R_Far", "Rock", "R", "far"),
]
SCALAR_PARAMS = {
    "TintStrength": 0.62,
    "RockAmount": 0.0,
    "NormalStrength": 0.78,
    "RoughnessScale": 1.0,
}
VECTOR_PARAMS = {"ZoneTint": SAND_LINEAR}
UE_TEXTURE_NAMES = {
    "Gravel": {"D": "T_Chaoge_Gravel_D", "N": "T_Chaoge_Gravel_N", "R": "T_Chaoge_Gravel_R"},
    "Rock": {"D": "T_Chaoge_Rock_D", "N": "T_Chaoge_Rock_N", "R": "T_Chaoge_Rock_R"},
}


# ----------------------------------------------------------------------------
# Logging / small helpers
# ----------------------------------------------------------------------------
def log(msg):
    unreal.log("[ChaogeSurface] " + str(msg))


def log_warn(msg):
    try:
        unreal.log_warning("[ChaogeSurface] " + str(msg))
    except Exception:
        unreal.log("[ChaogeSurface][WARN] " + str(msg))


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def jpeg_size(path: Path):
    with open(path, "rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            raise ValueError("%s is not a JPEG (missing SOI)" % path.name)
        while True:
            byte = fh.read(1)
            if not byte:
                raise ValueError("%s: no SOF marker" % path.name)
            if byte != b"\xff":
                continue
            marker = fh.read(1)
            while marker == b"\xff":
                marker = fh.read(1)
            if not marker:
                raise ValueError("%s: truncated JPEG marker" % path.name)
            code = marker[0]
            if code in (0xD8, 0xD9) or 0xD0 <= code <= 0xD7:
                continue
            raw = fh.read(2)
            if len(raw) != 2:
                raise ValueError("%s: truncated JPEG segment" % path.name)
            seg_len = struct.unpack(">H", raw)[0]
            if code in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                precision, height, width = struct.unpack(">BHH", fh.read(5))
                if precision != 8:
                    raise ValueError("%s: unexpected JPEG precision %d" % (path.name, precision))
                return width, height
            fh.seek(seg_len - 2, 1)


def _try_set(obj, prop, value):
    try:
        obj.set_editor_property(prop, value)
        return True
    except Exception as first_exc:
        try:
            setattr(obj, prop, value)
            return True
        except Exception:
            pass
        try:
            oname = obj.get_name()
        except Exception:
            oname = type(obj).__name__
        log_warn("optional property %s not set on %s: %s" % (prop, oname, first_exc))
        return False


def _surface_dir() -> Path:
    here = Path(__file__).resolve()
    cand = here.parents[1]
    if (cand / "manifest.json").is_file() and (cand / "Textures").is_dir():
        return cand
    try:
        proj = Path(unreal.Paths.project_dir()).resolve()
    except Exception:
        proj = None
    if proj is not None:
        cand = proj / "Stage" / "World" / "Surface"
        if (cand / "manifest.json").is_file():
            return cand
    raise RuntimeError(
        "Cannot locate Stage/World/Surface/manifest.json next to this script or under the UE project directory."
    )


def preflight(surface_dir: Path, manifest: dict) -> dict:
    """Fail fast before importing if any source file is missing, empty, wrong size or corrupted."""
    errors = []
    total = 0
    checked = {}
    for aset in manifest.get("sets", []):
        for key in ("D", "N", "R"):
            entry = aset["maps"][key]
            path = surface_dir / entry["file"]
            if not path.is_file():
                errors.append("missing %s" % entry["file"])
                continue
            size = path.stat().st_size
            total += size
            if size <= 0:
                errors.append("empty %s" % entry["file"])
            if size != entry["bytes"]:
                errors.append("%s size %d != manifest %d" % (entry["file"], size, entry["bytes"]))
            md5 = md5_of(path)
            if md5 != entry["md5"] or (entry.get("api_md5") and md5 != entry["api_md5"]):
                errors.append("%s MD5 mismatch (got %s)" % (entry["file"], md5))
            if sha256_of(path) != entry["sha256"]:
                errors.append("%s SHA-256 mismatch" % entry["file"])
            w, h = jpeg_size(path)
            if (w, h) != (entry["width"], entry["height"]) or (w, h) != (2048, 2048):
                errors.append("%s dimensions %dx%d unexpected" % (entry["file"], w, h))
            checked["%s_%s" % (aset["key"], key)] = {
                "file": entry["file"],
                "ue_asset": entry["ue_asset"],
                "bytes": size,
                "md5": md5,
                "width": w,
                "height": h,
                "source_url": entry["source_url"],
                "license": aset.get("license", "CC0"),
            }
    limit = int(manifest.get("budget", {}).get("limit_bytes", 40 * 1024 * 1024))
    if total >= limit:
        errors.append("texture budget exceeded: %d bytes >= %d bytes" % (total, limit))
    if errors:
        raise RuntimeError("Source texture preflight failed: " + "; ".join(errors))
    log("preflight OK: 6 files / %d bytes / 2048x2048 / MD5+SHA256 verified" % total)
    return {"files": checked, "total_bytes": total, "limit_bytes": limit}


# ----------------------------------------------------------------------------
# Texture import
# ----------------------------------------------------------------------------
def import_texture(asset_tools, src_path: Path, dest_name: str, kind: str, entry: dict):
    task = unreal.AssetImportTask()
    task.filename = str(src_path)
    task.destination_path = TEX_DEST
    task.destination_name = dest_name
    task.replace_existing = True
    _try_set(task, "replace_existing_settings", True)
    task.automated = True
    task.save = True
    task.factory = unreal.TextureFactory()
    asset_tools.import_asset_tasks([task])

    asset_path = TEX_DEST + "/" + dest_name
    tex = unreal.EditorAssetLibrary.load_asset(asset_path)
    if tex is None:
        # Fallback: locate the imported object reported by the task and rename it if needed.
        candidates = []
        try:
            candidates.extend([str(p) for p in task.get_editor_property("imported_object_paths")])
        except Exception:
            pass
        try:
            for obj in task.get_objects():
                try:
                    candidates.append(obj.get_path_name().split(".")[0])
                except Exception:
                    pass
        except Exception:
            pass
        for cand in candidates:
            obj = unreal.EditorAssetLibrary.load_asset(cand)
            if obj is not None and isinstance(obj, unreal.Texture):
                if cand.split("/")[-1] != dest_name:
                    unreal.EditorAssetLibrary.rename_asset(cand, asset_path)
                    obj = unreal.EditorAssetLibrary.load_asset(asset_path)
                tex = obj
                break
    if tex is None or not isinstance(tex, unreal.Texture):
        raise RuntimeError("Texture import failed for %s -> %s (imported=%s)" % (src_path, asset_path, candidates))

    cs_enum = unreal.TextureCompressionSettings
    group_enum = unreal.TextureGroup
    if kind == "D":
        tex.set_editor_property("compression_settings", cs_enum.TC_DEFAULT)
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("lod_group", group_enum.TEXTUREGROUP_WORLD)
    elif kind == "N":
        tex.set_editor_property("compression_settings", cs_enum.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("lod_group", group_enum.TEXTUREGROUP_WORLD_NORMAL_MAP)
        tex.set_editor_property("flip_green_channel", False)  # Poly Haven nor_dx = DirectX green-down
        _try_set(tex, "normalize_normals", True)
    elif kind == "R":
        tex.set_editor_property("compression_settings", cs_enum.TC_MASKS)
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("lod_group", group_enum.TEXTUREGROUP_WORLD)
    else:
        raise ValueError("unknown texture kind %r" % kind)

    _try_set(tex, "compression_no_alpha", True)
    _try_set(tex, "never_stream", False)
    _try_set(tex, "mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP)
    try:
        tex.post_edit_change()
    except Exception:
        pass

    saved = unreal.EditorAssetLibrary.save_loaded_asset(tex, False)
    if saved is False:
        raise RuntimeError("Failed to save imported texture %s" % asset_path)

    # Read back the editor properties we rely on.
    srgb_now = bool(tex.get_editor_property("srgb"))
    comp_now = str(tex.get_editor_property("compression_settings"))
    expected_srgb = kind == "D"
    expected_token = {"D": "TC_DEFAULT", "N": "TC_NORMALMAP", "R": "TC_MASKS"}[kind]
    if srgb_now != expected_srgb or expected_token not in comp_now:
        raise RuntimeError(
            "%s settings readback mismatch: srgb=%s compression=%s (expected %s/%s)"
            % (asset_path, srgb_now, comp_now, expected_srgb, expected_token)
        )
    flip_now = bool(tex.get_editor_property("flip_green_channel"))
    if kind == "N" and flip_now:
        raise RuntimeError("%s: FlipGreenChannel must be False for DX normal maps" % asset_path)

    size_x = size_y = None
    try:
        fx = getattr(tex, "blueprint_get_size_x")
        fy = getattr(tex, "blueprint_get_size_y")
        size_x = int(fx() if callable(fx) else fx)
        size_y = int(fy() if callable(fy) else fy)
    except Exception:
        size_x = size_y = None
    if size_x is not None and (size_x, size_y) != (2048, 2048):
        raise RuntimeError("%s imported size %sx%s != 2048x2048" % (asset_path, size_x, size_y))
    log("imported %s <- %s (srgb=%s, %s, flipG=%s, size=%sx%s)"
        % (asset_path, src_path.name, srgb_now, comp_now, flip_now, size_x, size_y))
    return tex, {
        "asset_path": asset_path,
        "object_path": asset_path + "." + dest_name,
        "source_file": entry["file"],
        "source_url": entry["source_url"],
        "srgb": srgb_now,
        "compression_settings": comp_now,
        "lod_group": str(tex.get_editor_property("lod_group")),
        "flip_green_channel": flip_now,
        "size_after_import": [size_x, size_y],
    }


# ----------------------------------------------------------------------------
# Material graph builder
# ----------------------------------------------------------------------------
class GraphBuilder:
    """Small wrapper around MaterialEditingLibrary with runtime pin-name resolution."""

    def __init__(self, mat):
        self.mat = mat
        self.mel = unreal.MaterialEditingLibrary
        self.row = 0
        self.fallback_pins = 0
        self.nodes = []

    def new_expr(self, expr_cls, col=0, **props):
        x = -3200 + int(col) * 380
        y = -2600 + self.row * 150
        self.row += 1
        expr = self.mel.create_material_expression(self.mat, expr_cls, x, y)
        if expr is None:
            raise RuntimeError("create_material_expression failed for %s" % expr_cls)
        for key, value in props.items():
            if value is None:
                continue
            try:
                expr.set_editor_property(key, value)
            except Exception as exc:
                raise RuntimeError("set_editor_property(%s) failed on %s: %s" % (key, expr_cls, exc))
        self.nodes.append(expr)
        return expr

    @staticmethod
    def _key(name):
        return str(name).strip().lower().replace(" ", "")

    def _input_names(self, expr):
        try:
            return [str(n) for n in self.mel.get_material_expression_input_names(expr)]
        except Exception:
            return []

    def _resolve_input(self, expr, candidates):
        names = self._input_names(expr)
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
        raise RuntimeError(
            "Cannot resolve input pin on %s: candidates=%s, actual=%s"
            % (type(expr).__name__, list(candidates), names)
        )

    def link(self, src, dst, dst_inputs, src_outputs=("",)):
        input_name = self._resolve_input(dst, dst_inputs)
        for out_name in src_outputs:
            try:
                ok = self.mel.connect_material_expressions(src, out_name, dst, input_name)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError(
            "connect_material_expressions failed: %s%s -> %s[%s]"
            % (type(src).__name__, list(src_outputs), type(dst).__name__, input_name)
        )

    def prop(self, src, material_property, src_outputs=("",)):
        for out_name in src_outputs:
            try:
                ok = self.mel.connect_material_property(src, out_name, material_property)
            except Exception:
                ok = False
            if ok:
                return True
        raise RuntimeError(
            "connect_material_property failed: %s%s -> %s"
            % (type(src).__name__, list(src_outputs), material_property)
        )

    # ---- typed node helpers ----
    def const(self, value, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant, col, r=float(value), desc=desc)

    def const2(self, x, y, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant2Vector, col, r=float(x), g=float(y), desc=desc)

    def const3(self, x, y, z, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant3Vector, col,
                             constant=unreal.LinearColor(float(x), float(y), float(z), 1.0), desc=desc)

    def scalar_param(self, name, default, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionScalarParameter, col,
                             parameter_name=name, default_value=float(default), group="ChaogeTerrain", desc=desc)

    def vector_param(self, name, default_rgba, col=1, desc=None):
        return self.new_expr(unreal.MaterialExpressionVectorParameter, col,
                             parameter_name=name,
                             default_value=unreal.LinearColor(*[float(v) for v in default_rgba]),
                             group="ChaogeTerrain", desc=desc)

    def texture_param(self, name, texture, uv_node, sampler_type, sort_priority, col=5, desc=None):
        node = self.new_expr(unreal.MaterialExpressionTextureSampleParameter2D, col,
                             parameter_name=name, texture=texture, group="ChaogeTerrainTextures",
                             sort_priority=int(sort_priority), desc=desc)
        if sampler_type is not None:
            try:
                node.set_editor_property("sampler_type", sampler_type)
            except Exception as exc:
                log_warn("could not set sampler_type on %s: %s" % (name, exc))
        self.link(uv_node, node, ("UVs", "UV", "Coordinates", ""), ("",))
        return node

    def _binary(self, expr_cls, a, b, col, out_a=("",), out_b=("",), desc=None):
        node = self.new_expr(expr_cls, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        return node

    def multiply(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMultiply, a, b, col, out_a, out_b, desc)

    def add(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionAdd, a, b, col, out_a, out_b, desc)

    def subtract(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionSubtract, a, b, col, out_a, out_b, desc)

    def max(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMax, a, b, col, out_a, out_b, desc)

    def min(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionMin, a, b, col, out_a, out_b, desc)

    def dot(self, a, b, col, out_a=("",), out_b=("",), desc=None):
        return self._binary(unreal.MaterialExpressionDotProduct, a, b, col, out_a, out_b, desc)

    def append(self, a, b, col, desc=None):
        node = self.new_expr(unreal.MaterialExpressionAppendVector, col, desc=desc)
        self.link(a, node, ("A",), ("",))
        self.link(b, node, ("B",), ("",))
        return node

    def lerp(self, a, b, alpha, col, out_a=("",), out_b=("",), out_alpha=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionLinearInterpolate, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        self.link(alpha, node, ("Alpha", "Alpha (S)"), out_alpha)
        return node

    def normalize(self, a, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionNormalize, col, desc=desc)
        self.link(a, node, ("", "VectorInput", "Vector"), out_a)
        return node

    def saturate(self, a, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionSaturate, col, desc=desc)
        self.link(a, node, ("",), out_a)
        return node

    def mask(self, a, r, g, b, alpha, col, out_a=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionComponentMask, col, r=bool(r), g=bool(g), b=bool(b), a=bool(alpha), desc=desc)
        self.link(a, node, ("",), out_a)
        return node


def _set_material_properties(mat):
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "material_domain", unreal.MaterialDomain.MD_SURFACE)
    _try_set(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)


def build_material(asset_tools, textures):
    eal = unreal.EditorAssetLibrary
    mel = unreal.MaterialEditingLibrary
    mat_path_only = MAT_DEST + "/" + MAT_NAME
    mat = None
    if eal.does_asset_exist(mat_path_only):
        mat = eal.load_asset(mat_path_only)
        if mat is None or not isinstance(mat, unreal.Material):
            raise RuntimeError("Existing asset %s is not a Material; refusing to overwrite" % mat_path_only)
        mel.delete_all_material_expressions(mat)
        log("reusing existing Material asset, cleared old graph: %s" % mat_path_only)
    else:
        mat = asset_tools.create_asset(MAT_NAME, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
        if mat is None:
            raise RuntimeError("create_asset failed for %s" % mat_path_only)
    _set_material_properties(mat)

    g = GraphBuilder(mat)
    CS = unreal.MaterialSamplerType
    MP = unreal.MaterialProperty
    sampler_for = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS}

    # --- 1. Absolute world XY UVs (cm), four rotated + scaled (+ offset for far) UV sets ---
    # Rotation identity: Rot(theta) * (x, y) * scale = xy * (scale*cos) + (-y, x) * (scale*sin)
    wp = g.new_expr(unreal.MaterialExpressionWorldPosition, 0, desc="Absolute world position (cm); terrain is in the world XY plane")
    xy = g.mask(wp, True, True, False, False, 1, desc="World XY in cm (first output of WorldPosition)")
    x_axis = g.mask(xy, True, False, False, False, 1, desc="World X (cm) for UV rotation")
    y_axis = g.mask(xy, False, True, False, False, 1, desc="World Y (cm) for UV rotation")
    neg_y = g.multiply(y_axis, g.const(-1.0, 2, desc="UV rotation helper: -1"), 2, desc="World -Y")
    swap_xy = g.append(neg_y, x_axis, 3, desc="Rotated basis vector (-Y, X)")

    def make_uv(scale, angle_deg, offset, label):
        theta = math.radians(angle_deg)
        cos_scale = scale * math.cos(theta)
        sin_scale = scale * math.sin(theta)
        c_const = g.const(cos_scale, 2, desc="%s scale*cos(%g deg)" % (label, angle_deg))
        s_const = g.const(sin_scale, 2, desc="%s scale*sin(%g deg)" % (label, angle_deg))
        part_x = g.multiply(xy, c_const, 3, desc="%s: WorldXY * scale*cos" % label)
        part_sw = g.multiply(swap_xy, s_const, 3, desc="%s: (-Y,X) * scale*sin" % label)
        uv = g.add(part_x, part_sw, 4, desc="%s: rot(%g deg) * WorldXY * scale" % (label, angle_deg))
        if offset is not None:
            uv = g.add(uv, g.const2(offset[0], offset[1], 2, desc="%s phase offset" % label), 5,
                       desc="%s + phase offset" % label)
        return uv

    uv_nodes = {}
    for set_key in ("Gravel", "Rock"):
        spec = UV_SPECS[set_key]
        uv_nodes[set_key] = {
            "near": make_uv(spec["near_scale"], spec["near_rotation_deg"], None, "%s near" % set_key),
            "far": make_uv(spec["far_scale"], spec["far_rotation_deg"], spec["far_offset"], "%s far" % set_key),
        }

    # --- 2. Texture parameter nodes (12 samples = 2 sets x 3 maps x near/far) ---
    tex_nodes = {}
    for idx, (pname, set_key, map_key, which) in enumerate(TEX_PARAMS):
        tex = textures["%s_%s" % (set_key, map_key)]
        node = g.texture_param(
            pname, tex, uv_nodes[set_key][which], sampler_for[map_key], idx, col=5,
            desc="%s %s %s scale sample" % (set_key, map_key, which),
        )
        tex_nodes[(set_key, map_key, which)] = node

    mix_c = g.const(MACRO_MIX, 8, desc="Dual-scale far weight (0.38)")

    # --- 3. Albedo: dual-scale D + luma-normalised palette re-tint ---
    g_d = g.lerp(tex_nodes[("Gravel", "D", "near")], tex_nodes[("Gravel", "D", "far")], mix_c, 7,
                 out_a=("RGB",), out_b=("RGB",), out_alpha=("",), desc="Gravel D dual-scale blend")
    r_d = g.lerp(tex_nodes[("Rock", "D", "near")], tex_nodes[("Rock", "D", "far")], mix_c, 7,
                 out_a=("RGB",), out_b=("RGB",), out_alpha=("",), desc="Rock D dual-scale blend")
    rock = g.scalar_param("RockAmount", SCALAR_PARAMS["RockAmount"], 7, desc="0 = gravel set, 1 = rock set (per palette MID)")
    d_raw = g.lerp(g_d, r_d, rock, 9, desc="Blend gravel/rock photo albedo")

    luma_w = g.const3(LUMA_WEIGHTS[0], LUMA_WEIGHTS[1], LUMA_WEIGHTS[2], 8, desc="Rec.709 luma weights")
    g_luma = g.dot(g_d, luma_w, 9, out_a=("",), out_b=("", "RGB"), desc="Gravel D luma")
    g_luma_n = g.multiply(g_luma, g.const(1.0 / GRAVEL_REF_LUMA, 8, desc="1 / gravel mean linear luma (0.198)"), 10,
                          desc="Gravel luma normalised to ~1.0")
    r_luma = g.dot(r_d, luma_w, 9, out_a=("",), out_b=("", "RGB"), desc="Rock D luma")
    r_luma_n = g.multiply(r_luma, g.const(1.0 / ROCK_REF_LUMA, 8, desc="1 / rock mean linear luma (0.345)"), 10,
                          desc="Rock luma normalised to ~1.0")
    detail_n = g.lerp(g_luma_n, r_luma_n, rock, 11, desc="Blended normalised detail luma (~0.7..1.3)")
    zone = g.vector_param("ZoneTint", SAND_LINEAR, 7, desc="Linear palette colour, set per palette MID from ChaogeLand::PaletteHex")
    tinted = g.multiply(zone, detail_n, 12, out_a=("", "RGB"), out_b=("",), desc="Palette colour * photographic luma detail")
    tint_strength = g.scalar_param("TintStrength", SCALAR_PARAMS["TintStrength"], 7,
                                   desc="0 = raw photo colour, 1 = full palette hue at photo detail")
    base_mix = g.lerp(d_raw, tinted, tint_strength, 13, desc="Photo detail + palette zone tint")
    base_final = g.saturate(base_mix, 14, desc="Final BaseColor")
    g.prop(base_final, MP.MP_BASE_COLOR, ("", "RGB"))

    # --- 4. Normal: decode each DX normal, blend near/far + sets, scale XY, renormalise ---
    two_c = g.const(2.0, 8, desc="Encoded normal -> tangent: 2*N - 1")
    one3_c = g.const3(1.0, 1.0, 1.0, 8, desc="Encoded normal -> tangent: -1")

    def decode_normal(tex_node, label):
        scaled = g.multiply(tex_node, two_c, 8, out_a=("RGB",), out_b=("",), desc=label + " * 2")
        shifted = g.subtract(scaled, one3_c, 9, out_a=("",), out_b=("", "RGB"), desc=label + " * 2 - 1")
        return g.normalize(shifted, 10, desc=label + " tangent normal")

    g_nt_near = decode_normal(tex_nodes[("Gravel", "N", "near")], "Gravel near N")
    g_nt_far = decode_normal(tex_nodes[("Gravel", "N", "far")], "Gravel far N")
    r_nt_near = decode_normal(tex_nodes[("Rock", "N", "near")], "Rock near N")
    r_nt_far = decode_normal(tex_nodes[("Rock", "N", "far")], "Rock far N")
    g_nt = g.normalize(g.lerp(g_nt_near, g_nt_far, mix_c, 11, desc="Gravel N dual-scale"), 12, desc="Gravel N normalised")
    r_nt = g.normalize(g.lerp(r_nt_near, r_nt_far, mix_c, 11, desc="Rock N dual-scale"), 12, desc="Rock N normalised")
    n_blend = g.normalize(g.lerp(g_nt, r_nt, rock, 13, desc="Blend gravel/rock normals"), 14, desc="Blended tangent normal")
    n_strength = g.scalar_param("NormalStrength", SCALAR_PARAMS["NormalStrength"], 7,
                                desc="Tangent XY scale before renormalisation (0.65-0.90 moderate)")
    n_xy = g.mask(n_blend, True, True, False, False, 14, desc="Tangent XY")
    n_z = g.mask(n_blend, False, False, True, False, 14, desc="Tangent Z")
    n_xy_s = g.multiply(n_xy, n_strength, 15, desc="Scaled tangent XY")
    n_vec = g.append(n_xy_s, n_z, 16, desc="Append scaled XY with original Z")
    n_final = g.normalize(n_vec, 17, desc="Final tangent normal (global normal strength applied)")
    g.prop(n_final, MP.MP_NORMAL, ("",))

    # --- 5. Roughness: dual-scale blend, set blend, scale, clamp 0.30..0.96 ---
    g_r = g.lerp(tex_nodes[("Gravel", "R", "near")], tex_nodes[("Gravel", "R", "far")], mix_c, 7,
                 out_a=("R",), out_b=("R",), out_alpha=("",), desc="Gravel R dual-scale")
    r_r = g.lerp(tex_nodes[("Rock", "R", "near")], tex_nodes[("Rock", "R", "far")], mix_c, 7,
                 out_a=("R",), out_b=("R",), out_alpha=("",), desc="Rock R dual-scale")
    rough_raw = g.lerp(g_r, r_r, rock, 9, desc="Blend gravel/rock roughness")
    rough_scale = g.scalar_param("RoughnessScale", SCALAR_PARAMS["RoughnessScale"], 7, desc="Roughness multiplier (per palette MID)")
    rough_s = g.multiply(rough_raw, rough_scale, 10, desc="Scaled roughness")
    rough_lo = g.max(rough_s, g.const(0.30, 9, desc="Roughness lower clamp"), 11, desc="Roughness >= 0.30")
    rough_final = g.min(rough_lo, g.const(0.96, 9, desc="Roughness upper clamp"), 12, desc="Final roughness <= 0.96")
    g.prop(rough_final, MP.MP_ROUGHNESS, ("",))

    # --- 6. Dry, low-sheen dielectric specular ---
    spec = g.const(0.35, 10, desc="Dry ground/rock dielectric specular (0.35)")
    g.prop(spec, MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass

    # --- 7. Validate parameter lists and save ---
    actual_tex = set(str(n) for n in mel.get_texture_parameter_names(mat))
    actual_scalar = set(str(n) for n in mel.get_scalar_parameter_names(mat))
    actual_vector = set(str(n) for n in mel.get_vector_parameter_names(mat))
    expected_tex = set(p[0] for p in TEX_PARAMS)
    expected_scalar = set(SCALAR_PARAMS.keys())
    expected_vector = set(VECTOR_PARAMS.keys())
    missing = []
    if expected_tex - actual_tex:
        missing.append("textures=%s" % sorted(expected_tex - actual_tex))
    if expected_scalar - actual_scalar:
        missing.append("scalars=%s" % sorted(expected_scalar - actual_scalar))
    if expected_vector - actual_vector:
        missing.append("vectors=%s" % sorted(expected_vector - actual_vector))
    if missing:
        raise RuntimeError("Material parameter validation failed: " + ", ".join(missing))

    saved = eal.save_loaded_asset(mat, False)
    if saved is False:
        raise RuntimeError("save_loaded_asset failed for %s" % mat_path_only)
    num_expr = int(mel.get_num_material_expressions(mat))
    log("material built: %s (%d expressions, 12 texture samples, pin fallbacks=%d)"
        % (mat_path_only, num_expr, g.fallback_pins))
    log("material params: textures=%d scalars=%s vectors=%s"
        % (len(actual_tex), sorted(actual_scalar), sorted(actual_vector)))
    return mat, {
        "asset_path": mat_path_only,
        "object_path": MAT_OBJECT_PATH,
        "expression_count": num_expr,
        "texture_samples": 12,
        "pin_resolution_fallbacks": g.fallback_pins,
        "texture_parameters": sorted(actual_tex),
        "scalar_parameters": sorted(actual_scalar),
        "vector_parameters": sorted(actual_vector),
        "scalar_defaults": dict(SCALAR_PARAMS),
        "vector_defaults": {"ZoneTint": list(SAND_LINEAR)},
        "uv_specs": UV_SPECS,
        "macro_far_weight": MACRO_MIX,
        "roughness_clamp": [0.30, 0.96],
        "luma_reference": {"Gravel": GRAVEL_REF_LUMA, "Rock": ROCK_REF_LUMA},
    }


# ----------------------------------------------------------------------------
# Entry
# ----------------------------------------------------------------------------
def run(report):
    surface_dir = _surface_dir()
    manifest = json.loads((surface_dir / "manifest.json").read_text(encoding="utf-8"))
    report["surface_dir"] = str(surface_dir)
    report["manifest_generated_at_utc"] = manifest.get("generated_at_utc")
    report["preflight"] = preflight(surface_dir, manifest)

    try:
        report["engine_version"] = unreal.SystemLibrary.get_engine_version()
    except Exception:
        report["engine_version"] = "unknown"

    eal = unreal.EditorAssetLibrary
    for path in (MAT_DEST, TEX_DEST):
        if not eal.does_directory_exist(path):
            eal.make_directory(path)

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    textures = {}
    tex_report = {}
    keys = ("D", "N", "R")
    for idx, aset in enumerate(manifest["sets"]):
        set_key = aset["key"]
        if set_key not in UE_TEXTURE_NAMES:
            raise RuntimeError("Unexpected texture set key in manifest: %r" % set_key)
        for map_idx, map_key in enumerate(keys):
            entry = aset["maps"][map_key]
            expected_ue = UE_TEXTURE_NAMES[set_key][map_key]
            if entry["ue_asset"] != expected_ue:
                raise RuntimeError("Manifest ue_asset %r != expected %r" % (entry["ue_asset"], expected_ue))
            src = surface_dir / entry["file"]
            tex, info = import_texture(asset_tools, src, expected_ue, map_key, entry)
            textures["%s_%s" % (set_key, map_key)] = tex
            tex_report[entry["ue_asset"]] = info
    report["textures"] = tex_report

    mat, mat_report = build_material(asset_tools, textures)
    # Final existence check after save.
    loaded = eal.load_asset(MAT_DEST + "/" + MAT_NAME)
    if loaded is None:
        raise RuntimeError("Material asset vanished after save: %s" % MAT_DEST + "/" + MAT_NAME)
    report["material"] = mat_report
    log("SUCCESS: 6 textures + %s are saved and ready for the C++ landscape patch" % MAT_OBJECT_PATH)


def main():
    report = {
        "schema": 1,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "script": "Scripts/import_surface_ue.py",
        "status": "running",
    }
    try:
        run(report)
        report["status"] = "ok"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        report["traceback"] = traceback.format_exc()
        try:
            unreal.log_error("[ChaogeSurface] FAILED: " + str(exc))
            unreal.log_error(report["traceback"])
        except Exception:
            pass
        raise
    finally:
        try:
            surface_dir = Path(report.get("surface_dir") or _surface_dir())
            (surface_dir / "import_report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception as write_exc:
            try:
                unreal.log_warning("[ChaogeSurface] could not write import_report.json: %s" % write_exc)
            except Exception:
                pass


if __name__ == "__main__":
    main()
