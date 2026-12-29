"""Import Wenwang wardrobe PBR textures and create /Game/Chaoge/WenwangCast/Wardrobe/M_WenwangWardrobe.

Run INSIDE the resident UE 5.9 editor (E:/Projects/ThreeBody/ThreeBody.uproject), by the
resident session only, after explicit user scheduling:
    py "E:/Projects/ThreeBody/Stage/Characters/WenwangCast/Tools/ue/import_wenwang_wardrobe_ue.py"

Or through the project's verified resident MCP runner using the wrapper sibling:
    python Tools/Cast/run_via_resident_mcp.py --expected-pid <real_pid> \
        --script Stage/Characters/WenwangCast/Tools/ue/import_wenwang_wardrobe_via_mcp.py --timeout 180

Safety:
  * Offline, local-only import: no network, no login, no cloud binding, no Fab calls.
  * Only creates/reuses assets under /Game/Chaoge/WenwangCast/Wardrobe (new folder);
    never touches /Game/Chaoge/Cast, /Game/Chaoge/Wardrobe (Bo), Bo candidate, Source,
    Config, Build.cs, or any other editor process.
  * Idempotent: existing textures/material are reused and reported.
  * Runtime ThreeBodyWenwangWardrobe.inl loads exactly MAT_PATH below.
"""
from __future__ import annotations

import json
import pathlib
import time
import traceback

import unreal  # type: ignore

DEST_ROOT = "/Game/Chaoge/WenwangCast/Wardrobe"
TEX_DEST = DEST_ROOT + "/Textures"
MAT_NAME = "M_WenwangWardrobe"
MAT_DEST = DEST_ROOT
MAT_PATH = MAT_DEST + "/" + MAT_NAME

TEXTURES = [
    # (source filename, asset name, kind)
    ("T_WenwangWardrobe_BC.png", "T_WenwangWardrobe_BC", "D"),
    ("T_WenwangWardrobe_N.png", "T_WenwangWardrobe_N", "N"),
    ("T_WenwangWardrobe_ORM.png", "T_WenwangWardrobe_ORM", "R"),
]


def log(msg):
    unreal.log("[WenwangWardrobe] " + str(msg))


def log_warn(msg):
    try:
        unreal.log_warning("[WenwangWardrobe] " + str(msg))
    except Exception:
        unreal.log("[WenwangWardrobe][WARN] " + str(msg))


def _try_set(obj, prop, value):
    try:
        obj.set_editor_property(prop, value)
        return True
    except Exception as exc:
        log_warn("optional property %s not set on %s: %s" % (prop, type(obj).__name__, exc))
        return False


def _stage_dir():
    candidates = []
    try:
        p = pathlib.Path(__file__).resolve().parents[2]
        candidates.append(p)
    except Exception:
        pass
    try:
        proj = pathlib.Path(unreal.Paths.project_dir()).resolve()
        candidates.append(proj / "Stage" / "Characters" / "WenwangCast")
    except Exception:
        pass
    for p in candidates:
        if (p / "Assets" / "Textures").is_dir():
            return p.resolve()
    tried = "; ".join(str(p) for p in candidates) if candidates else "(none)"
    raise RuntimeError("Cannot locate Stage/Characters/WenwangCast/Assets/Textures next to this script or under project Stage/; tried: " + tried)


def _project_dir_text():
    try:
        return str(pathlib.Path(unreal.Paths.project_dir()).resolve())
    except Exception as exc:
        return "unknown:%s" % exc


def _assert_safe_namespace():
    if DEST_ROOT != "/Game/Chaoge/WenwangCast/Wardrobe":
        raise RuntimeError("Refusing: DEST_ROOT changed from the isolated Wenwang namespace: " + DEST_ROOT)
    if MAT_NAME != "M_WenwangWardrobe":
        raise RuntimeError("Refusing: MAT_NAME changed from M_WenwangWardrobe: " + MAT_NAME)
    for forbidden in ("/Game/Chaoge/Wardrobe", "/Game/Chaoge/Cast", "/MetaHumanCharacter", "/Game/MetaHumans"):
        if DEST_ROOT.startswith(forbidden):
            raise RuntimeError("Refusing: destination overlaps protected namespace: " + forbidden)


def preflight(stage):
    _assert_safe_namespace()
    try:
        proj = pathlib.Path(unreal.Paths.project_dir()).resolve()
        if not (proj / "ThreeBody.uproject").is_file():
            raise RuntimeError("ThreeBody.uproject not found under project_dir: %s" % proj)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("Cannot verify project_dir: %s" % exc)
    tex_dir = stage / "Assets" / "Textures"
    need = [tex_dir / fn for fn, _, _ in TEXTURES]
    missing = [str(p) for p in need if not p.is_file()]
    if missing:
        raise RuntimeError("Missing atlas files: " + "; ".join(missing))
    sizes = {p.name: p.stat().st_size for p in need}
    log("preflight OK: project=%s stage=%s textures=%s" % (_project_dir_text(), stage, json.dumps(sizes)))
    return tex_dir, sizes


def ensure_texture(asset_tools, eal, tex_dir, filename, asset_name, kind):
    asset_path = TEX_DEST + "/" + asset_name
    cs = unreal.TextureCompressionSettings
    grp = unreal.TextureGroup
    if eal.does_asset_exist(asset_path):
        tex = eal.load_asset(asset_path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("Existing asset is not a Texture: " + asset_path)
        log("reuse existing texture " + asset_path)
        return tex, False

    if not eal.does_directory_exist(TEX_DEST):
        eal.make_directory(TEX_DEST)
    task = unreal.AssetImportTask()
    task.filename = str(tex_dir / filename)
    task.destination_path = TEX_DEST
    task.destination_name = asset_name
    task.replace_existing = False
    _try_set(task, "replace_existing_settings", False)
    task.automated = True
    task.save = True
    task.factory = unreal.TextureFactory()
    asset_tools.import_asset_tasks([task])
    tex = eal.load_asset(asset_path)
    if tex is None or not isinstance(tex, unreal.Texture):
        raise RuntimeError("Texture import failed for %s -> %s" % (filename, asset_path))

    if kind == "D":
        tex.set_editor_property("compression_settings", cs.TC_DEFAULT)
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("lod_group", grp.TEXTUREGROUP_CHARACTER)
    elif kind == "N":
        tex.set_editor_property("compression_settings", cs.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("lod_group", grp.TEXTUREGROUP_CHARACTER_NORMAL_MAP)
        tex.set_editor_property("flip_green_channel", False)  # atlas is already DirectX (green-down)
        _try_set(tex, "normalize_normals", True)
    elif kind == "R":
        tex.set_editor_property("compression_settings", cs.TC_MASKS)
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("lod_group", grp.TEXTUREGROUP_CHARACTER)
    else:
        raise ValueError(kind)
    _try_set(tex, "compression_no_alpha", True)
    _try_set(tex, "mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP)
    try:
        tex.post_edit_change()
    except Exception:
        pass
    if not eal.save_loaded_asset(tex, False):
        raise RuntimeError("Failed to save texture " + asset_path)
    log("imported " + asset_path + " kind=" + kind)
    return tex, True


class GraphBuilder:
    """Small wrapper around MaterialEditingLibrary (same pattern as Stage/World/SurfaceNext)."""

    def __init__(self, mat):
        self.mat = mat
        self.mel = unreal.MaterialEditingLibrary
        self.row = 0
        self.nodes = []

    def new_expr(self, expr_cls, col=0, **props):
        expr = self.mel.create_material_expression(self.mat, expr_cls, -1900 + int(col) * 260, -900 + self.row * 150)
        if expr is None:
            raise RuntimeError("create_material_expression failed for %s" % expr_cls)
        self.row += 1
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
        raise RuntimeError("Cannot resolve input on %s: candidates=%s actual=%s" % (type(expr).__name__, candidates, names))

    def _resolve_output(self, expr, candidate):
        """按节点真实输出名解析。

        UE 5.9 中 ComponentMask / Multiply / LinearInterpolate 等单输出节点的输出名为 ""，
        只有 TextureSample / VertexColor 才有 RGB/R/G/B/A 等命名输出；把掩码节点的 "R"/"G"/"B"
        直接传给 connect_material_expressions/connect_material_property 会返回 False。
        """
        try:
            names = [str(n) for n in (self.mel.get_material_expression_output_names(expr) or [])]
        except Exception:
            names = []
        if not names:
            return candidate
        if candidate and candidate in names:
            return candidate
        if candidate == "":
            if "RGB" in names:
                return "RGB"
            return names[0]
        if len(names) == 1:
            return names[0]
        return candidate

    def link(self, src, dst, dst_inputs, src_outputs=("",)):
        input_name = self._resolve_input(dst, dst_inputs)
        last_exc = None
        for out_name in src_outputs:
            resolved_out = self._resolve_output(src, out_name)
            try:
                ok = self.mel.connect_material_expressions(src, resolved_out, dst, input_name)
            except Exception as exc:
                ok = False
                last_exc = exc
            if ok:
                return True
        raise RuntimeError("connect_material_expressions failed: %s%s -> %s[%s] err=%s" %
                           (type(src).__name__, list(src_outputs), type(dst).__name__, input_name, last_exc))

    def prop(self, src, material_property, src_outputs=("",)):
        last_exc = None
        for out_name in src_outputs:
            resolved_out = self._resolve_output(src, out_name)
            try:
                ok = self.mel.connect_material_property(src, resolved_out, material_property)
            except Exception as exc:
                ok = False
                last_exc = exc
            if ok:
                return True
        raise RuntimeError("connect_material_property failed: %s%s -> %s err=%s" %
                           (type(src).__name__, list(src_outputs), material_property, last_exc))

    def const(self, value, col=0, desc=None):
        return self.new_expr(unreal.MaterialExpressionConstant, col, r=float(value), desc=desc)

    def texture_param(self, name, texture, sampler_type, sort_priority, col=4, desc=None):
        node = self.new_expr(unreal.MaterialExpressionTextureSampleParameter2D, col,
                             parameter_name=name, texture=texture, group="WenwangWardrobe",
                             sort_priority=int(sort_priority), desc=desc)
        if sampler_type is not None:
            node.set_editor_property("sampler_type", sampler_type)
        return node

    def mask(self, src, r=False, g=False, b=False, a=False, col=2, out=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionComponentMask, col, r=r, g=g, b=b, a=a, desc=desc)
        self.link(src, node, ("",), out)
        return node

    def multiply(self, a, b, col=3, out_a=("",), out_b=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionMultiply, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        return node

    def append(self, a, b, col=3, out_a=("",), out_b=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionAppendVector, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        return node

    def lerp(self, a, b, alpha, col=3, out_a=("",), out_b=("",), out_alpha=("",), desc=None):
        node = self.new_expr(unreal.MaterialExpressionLinearInterpolate, col, desc=desc)
        self.link(a, node, ("A",), out_a)
        self.link(b, node, ("B",), out_b)
        self.link(alpha, node, ("Alpha", "Alpha (S)"), out_alpha)
        return node


def build_material(asset_tools, eal, textures):
    if eal.does_asset_exist(MAT_PATH):
        mat = eal.load_asset(MAT_PATH)
        if mat is None or not isinstance(mat, unreal.Material):
            raise RuntimeError("Existing asset is not a Material: " + MAT_PATH)
        mel = unreal.MaterialEditingLibrary
        params = sorted(str(n) for n in mel.get_texture_parameter_names(mat))
        log("reuse existing material %s (texture params=%s)" % (MAT_PATH, params))
        return mat, {"reused": True, "texture_parameters": params}

    if not eal.does_directory_exist(MAT_DEST):
        eal.make_directory(MAT_DEST)
    mat = asset_tools.create_asset(MAT_NAME, MAT_DEST, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset failed for " + MAT_PATH)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", True)          # open hems / tatters / cuffs visible from both sides
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "material_domain", unreal.MaterialDomain.MD_SURFACE)
    _try_set(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)

    g = GraphBuilder(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType
    t_bc = g.texture_param("BaseColorTex", textures["BC"], CS.SAMPLERTYPE_COLOR, 1, 0, "2K BC atlas (8 material tiles)")
    t_n = g.texture_param("NormalTex", textures["N"], CS.SAMPLERTYPE_NORMAL, 2, 1, "2K DX tangent normal atlas")
    t_orm = g.texture_param("OrmTex", textures["ORM"], CS.SAMPLERTYPE_MASKS, 3, 2, "R=AO G=Roughness B=Metallic")

    vc = g.new_expr(unreal.MaterialExpressionVertexColor, 0, desc="Linear grime/wear multiplier (bSRGBConversion=false)")
    vc_rgb = g.mask(vc, True, True, True, False, 1, desc="Vertex color RGB")
    base0 = g.multiply(t_bc, vc_rgb, 2, out_a=("RGB",), out_b=("",), desc="Atlas BC * worn vertex tint")

    ao = g.mask(t_orm, True, False, False, False, 1, out=("R", "R"), desc="ORM.R ambient occlusion / cavity")
    ao_use = g.lerp(g.const(0.62, 2, "AO floor"), g.const(1.0, 2, "AO full"), ao, 2,
                    out_alpha=("",), desc="AO modulation 0.62..1.0")
    ao2 = g.append(ao_use, ao_use, 3, desc="AO -> float2")
    ao3 = g.append(ao2, ao_use, 3, desc="AO -> float3")
    base_final = g.multiply(base0, ao3, 4, out_a=("",), out_b=("",), desc="Final base color")
    g.prop(base_final, MP.MP_BASE_COLOR, ("RGB", ""))

    rough = g.mask(t_orm, False, True, False, False, 1, out=("G", "G"), desc="ORM.G roughness")
    metal = g.mask(t_orm, False, False, True, False, 1, out=("B", "B"), desc="ORM.B metallic")
    g.prop(rough, MP.MP_ROUGHNESS, ("",))
    g.prop(metal, MP.MP_METALLIC, ("",))
    g.prop(t_n, MP.MP_NORMAL, ("RGB", ""))

    try:
        unreal.MaterialEditingLibrary.recompile_material(mat)
    except Exception as exc:
        log_warn("recompile_material raised (continuing to save): %s" % exc)
    if not eal.save_loaded_asset(mat, False):
        raise RuntimeError("save_loaded_asset failed for " + MAT_PATH)
    params = sorted(str(n) for n in unreal.MaterialEditingLibrary.get_texture_parameter_names(mat))
    log("created material %s texture_params=%s nodes=%d" % (MAT_PATH, params, len(g.nodes)))
    return mat, {"reused": False, "texture_parameters": params, "node_count": len(g.nodes)}


def main():
    out = {"start_time": time.strftime("%Y-%m-%d %H:%M:%S"), "success": False}
    report_path = None
    try:
        stage = _stage_dir()
        report_path = stage / "Docs" / "import_wenwang_wardrobe_report.json"
        tex_dir, sizes = preflight(stage)
        eal = unreal.EditorAssetLibrary
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
        textures = {}
        imported = {}
        for fn, asset_name, kind in TEXTURES:
            tex, created = ensure_texture(asset_tools, eal, tex_dir, fn, asset_name, kind)
            textures[{"D": "BC", "N": "N", "R": "ORM"}[kind]] = tex
            imported[asset_name] = created
        mat, mat_info = build_material(asset_tools, eal, textures)
        out.update({
            "project_dir": _project_dir_text(),
            "stage_dir": str(stage),
            "source_files": sizes,
            "imported": imported,
            "material_path": mat.get_path_name() if mat else MAT_PATH,
            "material_info": mat_info,
            "reader_material_path": MAT_PATH + "." + MAT_NAME,
            "success": True,
        })
        log("DONE " + json.dumps(out, ensure_ascii=False))
    except Exception:
        out["error"] = traceback.format_exc()
        log_warn("FAILED " + out["error"])
    out["end_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if report_path is not None:
        try:
            report_path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        except Exception:
            pass


if __name__ == "__main__":
    main()
