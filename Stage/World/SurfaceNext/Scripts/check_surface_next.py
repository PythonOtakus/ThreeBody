#!/usr/bin/env python3
"""Offline checks for Stage/World/SurfaceNext (no UE, no network, no build, no process launch).

Validates:
  * import_surface_next_ue.py compiles as Python and has no texture import path.
  * Dry-runs the material script against a mock UE 5.9 `unreal` module in temp sandboxes:
      - 6 existing texture uassets are loaded read-only (no import, no setter, no save);
      - OLD material M_ChaogeTerrain_PBR is never rebuilt/touched;
      - ONE NEW material M_ChaogeTerrain_Blend is created with 12 samples (6 textures x near/far),
        3 continuous world Noise nodes, 1 Custom palette node, 3 scalar params, 4 outputs;
      - normal samplers are SAMPLERTYPE_NORMAL and no *2-1 Subtract exists in the normal chain;
      - second run reuses the new material without rebuilding / clearing / saving anything.
  * Static-checks the C++ copy and patch when present (anchors, stale identifiers, braces, BOM).
"""
from __future__ import annotations

import importlib.util
import json
import runpy
import shutil
import sys
import tempfile
import types
from pathlib import Path

STAGE = Path(__file__).resolve().parents[1]
SCRIPT = STAGE / "Scripts" / "import_surface_next_ue.py"
CPP_COPY = STAGE / "Source" / "ChaogeUE5" / "ChaogeLandscape.cpp"
PATCH = STAGE / "Patches" / "ChaogeLandscape_SurfaceNext.patch"
SOURCE = STAGE.parents[2] / "Source" / "ChaogeUE5" / "ChaogeLandscape.cpp"

RESULTS = []


def check(cond, label, detail=""):
    RESULTS.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + label + ((" :: " + str(detail)) if detail else ""))
    return bool(cond)


class FakeExpr:
    inputs = []
    outputs = [""]
    allowed = {"desc"}

    def __init__(self, type_name):
        self.type_name = type_name
        self.props = {}
        self.input_names = list(self.inputs)
        self.output_names = list(self.outputs)
        self.links = {}
        self.custom_inputs = []
        self.custom_outputs = []

    def set_editor_property(self, key, value):
        if key not in self.allowed:
            raise KeyError("%s has no property %s" % (self.type_name, key))
        self.props[key] = value

    def get_editor_property(self, key):
        return self.props[key]


class FakeTexture:
    def __init__(self, name, kind):
        self.name = name
        self.kind = kind
        self.props = {
            "srgb": kind == "D",
            "compression_settings": {"D": "TC_DEFAULT", "N": "TC_NORMALMAP", "R": "TC_MASKS"}[kind],
            "flip_green_channel": False,
            "lod_group": "TEXTUREGROUP_WORLD",
        }
        self.setter_calls = 0

    def set_editor_property(self, key, value):
        self.setter_calls += 1
        self.props[key] = value

    def get_editor_property(self, key):
        return self.props[key]


class FakeMaterial:
    def __init__(self, name):
        self.name = name
        self.props = {}
        self.expressions = []
        self.prop_links = {}
        self.deleted = 0
        self.setter_calls = 0

    def set_editor_property(self, key, value):
        self.setter_calls += 1
        self.props[key] = value

    def get_editor_property(self, key):
        return self.props.get(key)

    def post_edit_change(self):
        pass


class FakeEnv:
    def __init__(self):
        self.assets = {}
        self.saved = []
        self.created = []
        self.deleted_expressions = []
        self.textures = {}
        self.old_material = None
        self.active_material = None
        self.created_dirs = set()

    def install(self):
        u = types.ModuleType("unreal")
        env = self

        class MaterialProperty:
            MP_BASE_COLOR = "MP_BASE_COLOR"
            MP_NORMAL = "MP_NORMAL"
            MP_ROUGHNESS = "MP_ROUGHNESS"
            MP_SPECULAR = "MP_SPECULAR"

        class MaterialSamplerType:
            SAMPLERTYPE_COLOR = "SAMPLERTYPE_COLOR"
            SAMPLERTYPE_NORMAL = "SAMPLERTYPE_NORMAL"
            SAMPLERTYPE_MASKS = "SAMPLERTYPE_MASKS"

        class CustomMaterialOutputType:
            CMOT_FLOAT1 = "CMOT_FLOAT1"
            CMOT_FLOAT3 = "CMOT_FLOAT3"

        class NoiseFunction:
            NOISEFUNCTION_GRADIENT_ALU = "NOISEFUNCTION_GRADIENT_ALU"
            NOISEFUNCTION_VALUE_ALU = "NOISEFUNCTION_VALUE_ALU"

        class BlendMode:
            BLEND_OPAQUE = "BLEND_OPAQUE"

        class MaterialDomain:
            MD_SURFACE = "MD_SURFACE"

        class MaterialShadingModel:
            MSM_DEFAULT_LIT = "MSM_DEFAULT_LIT"

        class LinearColor:
            def __init__(self, r=0.0, g=0.0, b=0.0, a=1.0):
                self.r, self.g, self.b, self.a = r, g, b, a

        def make_expr_class(name, inputs, outputs, allowed):
            cls = type(name, (FakeExpr,), {"inputs": inputs, "outputs": outputs, "allowed": allowed})
            setattr(u, name, cls)
            return cls

        make_expr_class("MaterialExpressionWorldPosition", [], [""], {"desc"})
        make_expr_class("MaterialExpressionVertexColor", [], ["RGB", "R", "G", "B", "A"], {"desc"})
        make_expr_class("MaterialExpressionConstant", [], [""], {"r", "desc"})
        make_expr_class("MaterialExpressionConstant2Vector", [], [""], {"r", "g", "desc"})
        make_expr_class("MaterialExpressionConstant3Vector", [], ["RGB", ""], {"constant", "desc"})
        make_expr_class("MaterialExpressionScalarParameter", [], [""],
                        {"parameter_name", "default_value", "group", "sort_priority", "desc"})
        make_expr_class("MaterialExpressionTextureSampleParameter2D", ["UVs"], ["RGB", "R", "G", "B", "A", "RGBA"],
                        {"parameter_name", "texture", "group", "sort_priority", "sampler_type", "desc"})
        make_expr_class("MaterialExpressionComponentMask", [""], [""], {"r", "g", "b", "a", "desc"})
        make_expr_class("MaterialExpressionLinearInterpolate", ["A", "B", "Alpha"], [""], {"desc"})
        make_expr_class("MaterialExpressionNormalize", ["VectorInput"], [""], {"desc"})
        make_expr_class("MaterialExpressionSaturate", [""], [""], {"desc"})
        make_expr_class("MaterialExpressionAppendVector", ["A", "B"], [""], {"desc"})
        make_expr_class("MaterialExpressionNoise", ["World Position", "Filter Width"], [""],
                        {"scale", "quality", "noise_function", "levels", "output_min", "output_max",
                         "turbulence", "desc"})
        CustomCls = make_expr_class("MaterialExpressionCustom", [""], ["return", ""],
                                    {"code", "output_type", "desc"})
        for binary in ("Multiply", "Add", "Subtract", "Divide", "Max", "Min", "DotProduct"):
            make_expr_class("MaterialExpression" + binary, ["A", "B"], [""], {"desc"})

        def valid_output(src, out_name):
            if out_name == "":
                return True
            if isinstance(src, CustomCls):
                return out_name == "return" or out_name in src.custom_outputs
            return out_name in src.output_names

        class MEL:
            @staticmethod
            def create_material_expression(mat, cls, x, y):
                expr = cls(cls.__name__)
                mat.expressions.append(expr)
                env.active_material = mat
                return expr

            @staticmethod
            def get_material_expression_input_names(expr):
                return list(expr.input_names)

            @staticmethod
            def connect_material_expressions(src, out_name, dst, in_name):
                if not valid_output(src, out_name) or in_name not in dst.input_names:
                    return False
                dst.links[in_name] = (src, out_name)
                return True

            @staticmethod
            def connect_material_property(src, out_name, prop):
                if not valid_output(src, out_name):
                    return False
                if env.active_material is not None:
                    env.active_material.prop_links[prop] = (src, out_name)
                return True

            @staticmethod
            def add_custom_input(node, name):
                if not name or not name.replace("_", "").isalnum():
                    raise ValueError("bad custom input name: %r" % name)
                if name.lower() in [n.lower() for n in node.custom_inputs]:
                    raise ValueError("duplicate custom input %r" % name)
                node.custom_inputs.append(name)
                node.input_names.append(name)
                return len(node.custom_inputs)

            @staticmethod
            def add_custom_output(node, name, out_type):
                if not name or not name.replace("_", "").isalnum():
                    raise ValueError("bad custom output name: %r" % name)
                if name in node.custom_outputs:
                    raise ValueError("duplicate custom output %r" % name)
                node.custom_outputs.append(name)
                node.output_names.append(name)
                return len(node.custom_outputs) - 1

            @staticmethod
            def get_texture_parameter_names(mat):
                return [e.props["parameter_name"] for e in mat.expressions
                        if e.type_name == "MaterialExpressionTextureSampleParameter2D"]

            @staticmethod
            def get_scalar_parameter_names(mat):
                return [e.props["parameter_name"] for e in mat.expressions
                        if e.type_name == "MaterialExpressionScalarParameter"]

            @staticmethod
            def get_vector_parameter_names(mat):
                return []

            @staticmethod
            def get_num_material_expressions(mat):
                return len(mat.expressions)

            @staticmethod
            def layout_material_expressions(mat):
                pass

            @staticmethod
            def recompile_material(mat):
                mat.recompiled = True

            @staticmethod
            def delete_all_material_expressions(mat):
                env.deleted_expressions.append(mat.name)
                mat.expressions = []
                mat.deleted += 1

        class EAL:
            @staticmethod
            def does_asset_exist(path):
                return path in env.assets

            @staticmethod
            def load_asset(path):
                return env.assets.get(path)

            @staticmethod
            def make_directory(path):
                env.created_dirs.add(path)

            @staticmethod
            def does_directory_exist(path):
                return path in env.created_dirs

            @staticmethod
            def save_loaded_asset(asset, only_if_is_dirty=False):
                if isinstance(asset, FakeTexture):
                    raise AssertionError("texture save attempted: " + asset.name)
                env.saved.append(("MATERIAL", asset.name))
                return True

        class AssetTools:
            @staticmethod
            def create_asset(asset_name, package_path, asset_class, factory):
                full = package_path + "/" + asset_name
                if full in env.assets:
                    return None
                obj = FakeMaterial(asset_name)
                env.assets[full] = obj
                env.created.append(full)
                env.active_material = obj
                return obj

        class AssetToolsHelpers:
            @staticmethod
            def get_asset_tools():
                return AssetTools()

        class SystemLibrary:
            @staticmethod
            def get_engine_version():
                return "5.9.0-mock (offline dry-run)"

        class Paths:
            @staticmethod
            def project_dir():
                return str(STAGE.parents[2])

        u.Texture = FakeTexture
        u.Material = FakeMaterial
        u.MaterialProperty = MaterialProperty
        u.MaterialSamplerType = MaterialSamplerType
        u.CustomMaterialOutputType = CustomMaterialOutputType
        u.NoiseFunction = NoiseFunction
        u.BlendMode = BlendMode
        u.MaterialDomain = MaterialDomain
        u.MaterialShadingModel = MaterialShadingModel
        u.LinearColor = LinearColor
        u.MaterialFactoryNew = type("MaterialFactoryNew", (), {})
        u.MaterialEditingLibrary = MEL
        u.EditorAssetLibrary = EAL
        u.AssetToolsHelpers = AssetToolsHelpers
        u.SystemLibrary = SystemLibrary
        u.Paths = Paths
        u.log = lambda s: None
        u.log_warning = lambda s: None
        u.log_error = lambda s: None
        return u


def setup_session(env):
    u = env.install()
    for name in ("T_Chaoge_Gravel_D", "T_Chaoge_Gravel_N", "T_Chaoge_Gravel_R",
                 "T_Chaoge_Rock_D", "T_Chaoge_Rock_N", "T_Chaoge_Rock_R"):
        kind = name.rsplit("_", 1)[1]
        tex = FakeTexture(name, kind)
        path = "/Game/Chaoge/Surface/Textures/" + name
        env.assets[path] = tex
        env.textures[path] = tex
    old = FakeMaterial("M_ChaogeTerrain_PBR")
    env.assets["/Game/Chaoge/Surface/Materials/M_ChaogeTerrain_PBR"] = old
    env.old_material = old
    return u


def run_in_sandbox(sandbox: Path):
    script_copy = sandbox / "Scripts" / "import_surface_next_ue.py"
    script_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SCRIPT, script_copy)
    runpy.run_path(str(script_copy), run_name="__main__")
    return json.loads((sandbox / "import_report.json").read_text(encoding="utf-8"))


def strip_cpp(text: str) -> str:
    out = []
    i, n = 0, len(text)
    in_str = in_char = in_line = in_block = False
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_line:
            if c == "\n":
                in_line = False
            i += 1
            continue
        if in_block:
            if c == "*" and nxt == "/":
                in_block = False
                i += 2
                continue
            i += 1
            continue
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if in_char:
            if c == "\\":
                i += 2
                continue
            if c == "'":
                in_char = False
            i += 1
            continue
        if c == "/" and nxt == "/":
            in_line = True
            i += 2
            continue
        if c == "/" and nxt == "*":
            in_block = True
            i += 2
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "'":
            in_char = True
            i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def main() -> int:
    src = SCRIPT.read_text(encoding="utf-8")
    try:
        compile(src, str(SCRIPT), "exec")
        check(True, "import_surface_next_ue.py compiles (Python syntax)")
    except SyntaxError as exc:
        check(False, "import_surface_next_ue.py compiles (Python syntax)", exc)
        return 1

    for needle in ("/Game/Chaoge/SurfaceNext/Materials", "M_ChaogeTerrain_Blend",
                   "/Game/Chaoge/Surface/Textures", "MaxAlbedoLuma", "bSRGBConversion=false"):
        check(needle in src, "material script documents/uses " + needle)
    check("TextureFactory" not in src and "import_asset_tasks" not in src,
          "material script has no texture import path")

    env = FakeEnv()
    u = setup_session(env)
    sys.modules["unreal"] = u
    old_expr_before = len(env.old_material.expressions)
    tex_setter_before = {p: t.setter_calls for p, t in env.textures.items()}
    new_key = "/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend"

    # ---- Session 1: create new material ----
    with tempfile.TemporaryDirectory(prefix="surface_next_dry1_") as td:
        try:
            report1 = run_in_sandbox(Path(td))
        except BaseException as exc:
            check(False, "dry-run session 1 completed", repr(exc))
            return 1
    new_mat = env.assets.get(new_key)
    check(report1.get("status") == "ok", "session 1 report status ok", report1.get("error", ""))
    check(report1.get("material", {}).get("status") == "created", "session 1 created independent new material")
    check(report1.get("material", {}).get("rebuilt") is False, "session 1 rebuilt=False")
    check(isinstance(new_mat, FakeMaterial), "new material asset exists in SurfaceNext folder")
    check(env.created == [new_key], "only one new asset created (no textures/old material)", env.created)
    check(env.old_material.deleted == 0 and len(env.old_material.expressions) == old_expr_before,
          "old M_ChaogeTerrain_PBR untouched")
    check(env.deleted_expressions == [], "no material graph cleared", env.deleted_expressions)
    check(all(t.setter_calls == tex_setter_before[p] for p, t in env.textures.items()),
          "6 existing textures never modified")
    check([s for s in env.saved if s[1] == "M_ChaogeTerrain_Blend"] == [("MATERIAL", "M_ChaogeTerrain_Blend")],
          "only the new material was saved (never textures/old material)", env.saved)
    check(report1.get("existing_old_material_touched") is False, "report confirms old material untouched")

    if isinstance(new_mat, FakeMaterial):
        exprs = new_mat.expressions
        tex_samples = [e for e in exprs if e.type_name == "MaterialExpressionTextureSampleParameter2D"]
        noises = [e for e in exprs if e.type_name == "MaterialExpressionNoise"]
        customs = [e for e in exprs if e.type_name == "MaterialExpressionCustom"]
        scalars = [e for e in exprs if e.type_name == "MaterialExpressionScalarParameter"]
        vcs = [e for e in exprs if e.type_name == "MaterialExpressionVertexColor"]
        check(len(tex_samples) == 12, "exactly 12 texture samples (2 sets x D/N/R x near/far)", len(tex_samples))
        used = {}
        for t in tex_samples:
            tex = t.props.get("texture")
            check(tex in env.textures.values(), "sample %s uses existing texture uasset" % t.props["parameter_name"])
            used.setdefault(id(tex), []).append(t.props["parameter_name"])
        check(len(used) == 6 and all(len(v) == 2 for v in used.values()),
              "each of 6 existing textures used once near + once far", sorted(len(v) for v in used.values()))
        check(len(noises) == 3, "3 continuous world-space Noise nodes", len(noises))
        check(all(n.props.get("levels") == 1 and n.props.get("quality") == 1 for n in noises),
              "noise nodes are single-octave low cost")
        check(all(("World Position" in n.links) or ("Position" in n.links) for n in noises),
              "every Noise node wired to WorldPosition")
        scales = sorted(round(n.props["scale"], 6) for n in noises)
        check(scales == [0.00026, 0.00145, 0.0105], "large/mid/fine world noise scales present", scales)
        check(len(customs) == 1, "one compact Custom palette node", len(customs))
        if customs:
            c = customs[0]
            check(c.props.get("output_type") == "CMOT_FLOAT3", "Custom palette returns float3 linear palette")
            check(c.custom_inputs == ["ColdIn", "RockIn", "BurnIn", "ToneIn", "NMacro", "NMid", "NFine"],
                  "Custom inputs wired", c.custom_inputs)
            check(c.custom_outputs == ["RockMask", "BurnMask", "ColdMask", "PaletteMix"],
                  "Custom extra outputs present", c.custom_outputs)
            check(all(name in c.links for name in c.custom_inputs), "all Custom inputs connected")
            code = c.props.get("code", "")
            for tok in ("smoothstep", "burnMask", "rockMask", "PaletteMix", "soil", "rock", "burn"):
                check(tok in code, "Custom HLSL contains " + tok)
            check("0.4678" in code and "0.5395" in code, "muted snow linear colour in ramp")
        check(len(vcs) == 1, "one VertexColor node reads continuous linear masks", len(vcs))
        scalar_names = sorted(s.props["parameter_name"] for s in scalars)
        check(scalar_names == ["MaxAlbedoLuma", "NormalStrength", "RoughnessScale"],
              "3 scalar parameters", scalar_names)
        check(set(new_mat.prop_links.keys()) == {"MP_BASE_COLOR", "MP_NORMAL", "MP_ROUGHNESS", "MP_SPECULAR"},
              "4 outputs wired: BaseColor/Normal/Roughness/Specular", sorted(new_mat.prop_links.keys()))
        normal_samples = [t for t in tex_samples if t.props.get("sampler_type") == "SAMPLERTYPE_NORMAL"]
        check(len(normal_samples) == 4, "4 normal samplers use SAMPLERTYPE_NORMAL", len(normal_samples))
        if "MP_NORMAL" in new_mat.prop_links:
            sample_ids = {id(t) for t in normal_samples}
            seen = set()
            reached = set()
            double_decode = []
            stack = [new_mat.prop_links["MP_NORMAL"][0]]
            while stack:
                node = stack.pop()
                if id(node) in seen:
                    continue
                seen.add(id(node))
                if id(node) in sample_ids:
                    reached.add(id(node))
                    continue

                def depends_on_normal(n, memo=None):
                    if memo is None:
                        memo = set()
                    if id(n) in sample_ids:
                        return True
                    if n.type_name == "MaterialExpressionConstant":
                        return False
                    if id(n) in memo:
                        return False
                    memo.add(id(n))
                    return any(depends_on_normal(src, memo) for src, _out in n.links.values())

                if node.type_name == "MaterialExpressionSubtract":
                    if any(depends_on_normal(src) for src, _out in node.links.values()):
                        double_decode.append("Subtract on normal sample")
                if node.type_name == "MaterialExpressionConstant" and abs(node.props.get("r", 0.0) - 2.0) < 1e-6:
                    # Constant 2.0 in the N chain is only meaningful for a legacy *2-1 decode here.
                    double_decode.append("Constant 2.0 in normal chain")
                for _pin, (src, _out) in node.links.items():
                    stack.append(src)
            check(len(reached) == 4, "normal output reaches all 4 real N samples", len(reached))
            check(not double_decode, "normal maps not double-decoded (no *2-1 Subtract in N chain)", double_decode)
        normal_param = next((s for s in scalars if s.props["parameter_name"] == "NormalStrength"), None)
        check(normal_param is not None and abs(normal_param.props["default_value"] - 0.80) < 1e-6,
              "NormalStrength default 0.80")
        cap_param = next((s for s in scalars if s.props["parameter_name"] == "MaxAlbedoLuma"), None)
        check(cap_param is not None and abs(cap_param.props["default_value"] - 0.44) < 1e-6,
              "MaxAlbedoLuma default 0.44")

    # ---- Session 2 in the SAME env/module: must reuse without rebuilding ----
    created_before = list(env.created)
    saved_before = list(env.saved)
    expr_count_before = len(env.assets[new_key].expressions) if isinstance(new_mat, FakeMaterial) else -1
    prop_links_before = dict(new_mat.prop_links) if isinstance(new_mat, FakeMaterial) else {}
    with tempfile.TemporaryDirectory(prefix="surface_next_dry2_") as td2:
        try:
            report2 = run_in_sandbox(Path(td2))
        except BaseException as exc:
            check(False, "dry-run session 2 completed", repr(exc))
            return 1
    check(report2.get("status") == "ok", "session 2 report status ok", report2.get("error", ""))
    check(report2.get("material", {}).get("status") == "reused_existing",
          "session 2 reused existing new material", report2.get("material", {}).get("status"))
    check(report2.get("material", {}).get("rebuilt") is False, "session 2 rebuilt=False")
    check(env.deleted_expressions == [], "session 2 cleared no material graph", env.deleted_expressions)
    check(env.created == created_before and env.saved == saved_before,
          "session 2 created/saved nothing", (env.created, env.saved))
    if isinstance(new_mat, FakeMaterial):
        check(len(new_mat.expressions) == expr_count_before and new_mat.prop_links == prop_links_before,
              "session 2 left new material graph unchanged")

    # ---- C++ copy / patch static checks ----
    if CPP_COPY.is_file():
        cpp = CPP_COPY.read_text(encoding="utf-8-sig")
        for needle in ("M_ChaogeTerrain_Blend", "CreateTerrainBlendInstance", "MakeTerrainMaskColor",
                       "MakeFootprintMaskColor", "bSRGBConversion=false", "CreateMeshSection_LinearColor(0",
                       "CharISM", "FineRenderedHeightM(X, Z)", "TerrainBlendMaterialPath"):
            check(needle in cpp, "C++ copy contains " + needle)
        for bad in ("PickTerrainTone", "TotalToneCount", "ToneMIDs", "DiscISM", "AddDisc(", "TerrainTonePreset"):
            check(bad not in cpp, "C++ copy removed stale " + bad)
        check("BuildStrataOutcrops" in cpp and "BuildClusteredGravel" in cpp and "BuildDryGrass" in cpp,
              "parallel rock/gravel/grass builders preserved")
        check("LoadObject<UMaterialInterface>(nullptr, LegacyTerrainMaterialPath)" in cpp,
              "fallback chain keeps old material when new material missing")
        code = strip_cpp(cpp)
        check(code.count("{") == code.count("}"), "C++ copy braces balanced",
              "%d vs %d" % (code.count("{"), code.count("}")))
        check(code.count("(") == code.count(")"), "C++ copy parens balanced",
              "%d vs %d" % (code.count("("), code.count(")")))
        check(cpp.count("CreateMeshSection_LinearColor(0, Buf.Verts") == 1,
              "terrain coarse+fine share one-section builder")
        check(cpp.count("CreateMeshSection_LinearColor(0, Trail.Verts") == 1, "footprints single section")
        scorched = cpp[cpp.find("void AChaogeWorldDirector::BuildScorchedEarth()"):]
        check("CylinderMesh" not in scorched and "AddDisc" not in scorched,
              "BuildScorchedEarth no longer references CylinderMesh/AddDisc")
        check(CPP_COPY.read_bytes().startswith(b"\xef\xbb\xbf"), "C++ copy retains UTF-8 BOM")
    if PATCH.is_file():
        patch = PATCH.read_text(encoding="utf-8-sig")
        touched = [l for l in patch.splitlines() if l.startswith("diff --git ")]
        check(len(touched) == 1 and "ChaogeUE5/Source/ChaogeUE5/ChaogeLandscape.cpp" in touched[0],
              "patch targets only Source/ChaogeUE5/ChaogeLandscape.cpp", touched)

    failed = sum(1 for r in RESULTS if not r)
    print("\nSUMMARY: %d checks, %d failed" % (len(RESULTS), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
