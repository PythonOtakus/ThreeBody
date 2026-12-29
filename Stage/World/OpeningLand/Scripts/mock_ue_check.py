#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline mock of the UE 5.9 Python APIs used by create_opening_land_assets_ue.py.

NOT Unreal Engine.  It validates graph wiring, parameter names/types, parent
relationships and idempotent re-runs of the material-creation script without
launching or touching any UE process.  A successful mock run is NOT a claim of
real shader compilation or in-engine rendering.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
SCRIPT = HERE / "create_opening_land_assets_ue.py"
MOCK_REPORT = STAGE / "Reports/mock_import_report.json"


class LinearColor:
    def __init__(self, r=0.0, g=0.0, b=0.0, a=1.0):
        self.r, self.g, self.b, self.a = float(r), float(g), float(b), float(a)


def _enum(name, members):
    return type(name, (), {m: "%s.%s" % (name, m) for m in members})


class _Base:
    class_name = "Object"

    def __init__(self):
        self.props = {}
        self.path = ""

    def set_editor_property(self, k, v):
        if k.startswith("_") or k in ("post_edit_change",):
            raise RuntimeError("bad property %s on %s" % (k, type(self).__name__))
        self.props[k] = v

    def get_editor_property(self, k):
        if k in self.props:
            return self.props[k]
        raise RuntimeError("property not found: %s on %s" % (k, type(self).__name__))

    def get_path_name(self):
        return self.path

    def post_edit_change(self):
        pass


class Texture(_Base):
    class_name = "Texture"


class MaterialInterface(_Base):
    class_name = "MaterialInterface"


class Material(MaterialInterface):
    class_name = "Material"

    def __init__(self):
        super().__init__()
        self.exprs = []
        self.links = {}
        self.properties = {}
        self.input_names_ok = True

    def new_expr(self, cls):
        e = Expr(cls, self)
        self.exprs.append(e)
        return e


class MaterialInstanceConstant(MaterialInterface):
    class_name = "MaterialInstanceConstant"

    def __init__(self):
        super().__init__()
        self.parent = None
        self.scalars = {}
        self.vectors = {}
        self.textures = {}
        self.props["parent"] = None


class Expr:
    def __init__(self, cls, mat):
        self.cls = cls
        self.mat = mat
        self.props = {}
        self.inputs = {}
        self.input_names = []
        self.outputs = set(["", "RGB", "R", "G", "B", "A", "RGBA"])
        self.custom_inputs = []
        self.custom_outputs = []

    def set_editor_property(self, k, v):
        self.props[k] = v

    def get_editor_property(self, k):
        return self.props.get(k)


class AssetImportTask:
    def __init__(self):
        self.filename = ""
        self.destination_path = ""
        self.destination_name = ""
        self.replace_existing = False
        self.automated = True
        self.save = True
        self.factory = None


class TextureFactory:
    pass


class MaterialFactoryNew:
    pass


class MaterialInstanceConstantFactoryNew:
    pass


class MockUE:
    def __init__(self):
        self.assets = {}
        self.dirs = set(["/Game", "/Engine"])
        self.imported = []
        self.create_calls = []
        self.expression_class_names = {}

    def install(self):
        u = types.ModuleType("unreal")
        self.u = u
        self.logs = []
        u.log = lambda m: self.logs.append(("log", str(m)))
        u.log_warning = lambda m: self.logs.append(("warning", str(m)))
        u.log_error = lambda m: self.logs.append(("error", str(m)))
        u.LinearColor = LinearColor
        u.Texture = Texture
        u.Material = Material
        u.MaterialInterface = MaterialInterface
        u.MaterialInstanceConstant = MaterialInstanceConstant
        u.AssetImportTask = AssetImportTask
        u.TextureFactory = TextureFactory
        u.MaterialFactoryNew = MaterialFactoryNew
        u.MaterialInstanceConstantFactoryNew = MaterialInstanceConstantFactoryNew
        u.EditorAssetLibrary = self._eal()
        u.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: self._asset_tools())
        u.MaterialEditingLibrary = self._mel()
        u.Paths = types.SimpleNamespace(project_dir=lambda: str(STAGE.parents[2]))
        u.NoiseFunction = _enum("NoiseFunction", ["NOISEFUNCTION_GRADIENT_ALU", "NOISEFUNCTION_VALUE_ALU", "NOISEFUNCTION_SIMPLEX_ALU"])
        u.MaterialProperty = _enum("MaterialProperty", ["MP_BASE_COLOR", "MP_NORMAL", "MP_ROUGHNESS", "MP_SPECULAR", "MP_OPACITY",
                                                        "MP_OPACITY_MASK", "MP_EMISSIVE_COLOR", "MP_METALLIC", "MP_AMBIENT_OCCLUSION"])
        u.MaterialSamplerType = _enum("MaterialSamplerType", ["SAMPLERTYPE_COLOR", "SAMPLERTYPE_NORMAL", "SAMPLERTYPE_MASKS",
                                                               "SAMPLERTYPE_LINEAR_COLOR", "SAMPLERTYPE_ALPHA"])
        u.CustomMaterialOutputType = _enum("CustomMaterialOutputType", ["CMOT_FLOAT1", "CMOT_FLOAT2", "CMOT_FLOAT3", "CMOT_FLOAT4"])
        u.MaterialDomain = _enum("MaterialDomain", ["MD_SURFACE", "MD_DEFERRED_DECAL", "MD_UI", "MD_POST_PROCESS"])
        u.BlendMode = _enum("BlendMode", ["BLEND_OPAQUE", "BLEND_MASKED", "BLEND_TRANSLUCENT", "BLEND_ADDITIVE"])
        u.DecalBlendMode = _enum("DecalBlendMode", ["DBM_TRANSLUCENT", "DBM_STAIN", "DBM_DBUFFER_COLOR_ROUGHNESS",
                                                    "DBM_DBUFFER_COLOR", "DBM_DBUFFER_COLOR_NORMAL_ROUGHNESS"])
        u.MaterialShadingModel = _enum("MaterialShadingModel", ["MSM_DEFAULT_LIT", "MSM_UNLIT"])
        u.TextureCompressionSettings = _enum("TextureCompressionSettings", ["TC_DEFAULT", "TC_NORMALMAP", "TC_MASKS"])
        u.TextureGroup = _enum("TextureGroup", ["TEXTUREGROUP_WORLD", "TEXTUREGROUP_UI"])
        u.TextureAddress = _enum("TextureAddress", ["TA_WRAP", "TA_CLAMP"])
        u.TextureMipGenSettings = _enum("TextureMipGenSettings", ["TMGS_FROM_TEXTURE_GROUP"])

        expr_classes = {
            "WorldPosition": [], "VertexColor": [], "TextureCoordinate": [],
            "Constant": [], "Constant2Vector": [], "Constant3Vector": [],
            "ScalarParameter": [], "VectorParameter": [],
            "TextureSampleParameter2D": ["UVs"],
            "ComponentMask": [""], "Saturate": [""], "Normalize": ["VectorInput"],
            "Multiply": ["A", "B"], "Add": ["A", "B"], "Subtract": ["A", "B"], "Divide": ["A", "B"],
            "Max": ["A", "B"], "Min": ["A", "B"], "DotProduct": ["A", "B"],
            "AppendVector": ["A", "B"], "LinearInterpolate": ["A", "B", "Alpha"],
            "Noise": ["World Position"], "Custom": [],
        }
        for ename, inputs in expr_classes.items():
            cls = type("MaterialExpression" + ename, (Expr,), {"_mock_inputs": inputs})
            setattr(u, "MaterialExpression" + ename, cls)
            self.expression_class_names["MaterialExpression" + ename] = inputs

        # Seed existing project assets required by the script.
        for name in ("T_Chaoge_Gravel_D", "T_Chaoge_Gravel_N", "T_Chaoge_Gravel_R",
                     "T_Chaoge_Rock_D", "T_Chaoge_Rock_N", "T_Chaoge_Rock_R"):
            t = Texture()
            t.path = "/Game/Chaoge/Surface/Textures/%s.%s" % (name, name)
            t.props.update({"srgb": name.endswith("_D"), "compression_settings": "TC_NORMALMAP" if name.endswith("_N") else ("TC_MASKS" if name.endswith("_R") else "TC_DEFAULT")})
            self.assets["/Game/Chaoge/Surface/Textures/" + name] = t
        for name, comp, is_srgb in (("T_snow_02_diff_1k", "TC_DEFAULT", True), ("T_snow_02_nor_1k", "TC_NORMALMAP", False),
                                    ("T_snow_02_rough_1k", "TC_MASKS", False)):
            t = Texture()
            t.path = "/Game/Iceland_Environment/Textures/Snow/%s.%s" % (name, name)
            t.props.update({"srgb": is_srgb, "compression_settings": comp})
            self.assets["/Game/Iceland_Environment/Textures/Snow/" + name] = t
        for d in ("/Game/Chaoge/Surface/Textures", "/Game/Chaoge/Surface", "/Game/Chaoge", "/Game/Chaoge/DarkRuins/Materials",
                  "/Game/Iceland_Environment/Textures/Snow", "/Game/Iceland_Environment/Textures", "/Game/Iceland_Environment"):
            self.dirs.add(d)
        rock_parent = Material()
        rock_parent.path = "/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock.M_ChaogeDarkRuinsRock"
        rock_parent.props["_params"] = {
            "scalars": {"UVScale", "TintStrength", "Brightness", "NormalStrength", "RoughnessScale"},
            "vectors": {"ZoneTint"}, "textures": set(),
        }
        self.assets["/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock"] = rock_parent
        sys.modules["unreal"] = u
        return u

    # ---- EditorAssetLibrary ----
    def _eal(self):
        me = self

        class EAL:
            @staticmethod
            def does_asset_exist(path):
                return path in me.assets

            @staticmethod
            def load_asset(path):
                if path not in me.assets:
                    return None
                obj = me.assets[path]
                return obj() if callable(obj) and getattr(obj, "_is_expr_cls", False) else obj

            @staticmethod
            def does_directory_exist(path):
                return path in me.dirs

            @staticmethod
            def make_directory(path):
                me.dirs.add(path)
                return True

            @staticmethod
            def save_loaded_asset(obj, only_if_is_dirty=False):
                # Validate before "saving".
                if isinstance(obj, Material):
                    me.validate_material(obj)
                if isinstance(obj, MaterialInstanceConstant):
                    me.validate_mi(obj)
                return True
        return EAL

    def _asset_tools(self):
        me = self

        class AssetTools:
            @staticmethod
            def create_asset(name, pkg, cls, factory):
                full = pkg.rstrip("/") + "/" + name
                if full in me.assets:
                    return None
                me.dirs.add(pkg)
                if cls is Material:
                    obj = Material()
                elif cls is MaterialInstanceConstant:
                    obj = MaterialInstanceConstant()
                else:
                    raise RuntimeError("unexpected asset class %s" % cls)
                obj.path = "%s.%s" % (full, name)
                me.assets[full] = obj
                me.create_calls.append(full)
                return obj

            @staticmethod
            def import_asset_tasks(tasks):
                for t in tasks:
                    src = pathlib.Path(t.filename)
                    if not src.exists():
                        raise RuntimeError("mock import: missing source %s" % src)
                    full = t.destination_path.rstrip("/") + "/" + t.destination_name
                    if full in me.assets and not t.replace_existing:
                        raise RuntimeError("mock import: exists %s" % full)
                    tex = Texture()
                    tex.path = "%s.%s" % (full, t.destination_name)
                    tex.props.update({"srgb": True, "compression_settings": "TC_DEFAULT"})
                    me.assets[full] = tex
                    me.imported.append(full)
        return AssetTools()

    # ---- MaterialEditingLibrary ----
    def _mel(self):
        me = self

        class MEL:
            @staticmethod
            def create_material_expression(mat, cls, x, y):
                e = Expr(cls, mat)
                inputs = list(getattr(cls, "_mock_inputs", []))
                if cls.__name__ == "MaterialExpressionCustom":
                    inputs = []
                    e.outputs = set(["", "RGB"])
                e.input_names = inputs
                mat.exprs.append(e)
                return e

            @staticmethod
            def get_material_expression_input_names(expr):
                return list(expr.input_names)

            @staticmethod
            def connect_material_expressions(src, out, dst, pin):
                if pin not in dst.input_names:
                    return False
                if out not in src.outputs and out != "":
                    raise RuntimeError("mock: source %s has no output %r (outputs=%s)" % (type(src).__name__, out, sorted(src.outputs)))
                dst.inputs[pin] = (src, out)
                return True

            @staticmethod
            def connect_material_property(src, out, prop):
                if out not in src.outputs and out != "":
                    raise RuntimeError("mock: property source %s missing output %r" % (type(src).__name__, out))
                src.mat.properties[prop] = (src, out)
                return True

            @staticmethod
            def add_custom_input(node, name):
                node.custom_inputs.append(name)
                node.input_names.append(name)

            @staticmethod
            def add_custom_output(node, name, typ):
                node.custom_outputs.append((name, typ))
                node.outputs.add(name)

            @staticmethod
            def _params(mat):
                tex, sc, vec = set(), set(), set()
                for e in mat.exprs:
                    n = e.cls.__name__
                    if n == "MaterialExpressionTextureSampleParameter2D":
                        tex.add(e.props.get("parameter_name"))
                    elif n == "MaterialExpressionScalarParameter":
                        sc.add(e.props.get("parameter_name"))
                    elif n == "MaterialExpressionVectorParameter":
                        vec.add(e.props.get("parameter_name"))
                return tex, sc, vec

            @staticmethod
            def get_texture_parameter_names(mat):
                return list(me._mel()._params(mat)[0])

            @staticmethod
            def get_scalar_parameter_names(mat):
                return list(me._mel()._params(mat)[1])

            @staticmethod
            def get_vector_parameter_names(mat):
                return list(me._mel()._params(mat)[2])

            @staticmethod
            def get_num_material_expressions(mat):
                return len(mat.exprs)

            @staticmethod
            def delete_all_material_expressions(mat):
                mat.exprs, mat.links, mat.properties = [], {}, {}

            @staticmethod
            def layout_material_expressions(mat):
                pass

            @staticmethod
            def recompile_material(mat):
                me.validate_material(mat)

            @staticmethod
            def set_material_instance_parent(mi, parent):
                mi.parent = parent
                mi.props["parent"] = parent

            @staticmethod
            def set_material_instance_scalar_parameter_value(mi, k, v):
                mi.scalars[k] = float(v)

            @staticmethod
            def set_material_instance_vector_parameter_value(mi, k, v):
                mi.vectors[k] = v

            @staticmethod
            def set_material_instance_texture_parameter_value(mi, k, v):
                mi.textures[k] = v

            @staticmethod
            def update_material_instance(mi):
                me.validate_mi(mi)
        return MEL()

    def root_material(self, obj):
        cur = obj
        seen = set()
        while isinstance(cur, MaterialInstanceConstant):
            if id(cur) in seen:
                raise RuntimeError("MI parent cycle")
            seen.add(id(cur))
            cur = cur.parent
        return cur

    def validate_mi(self, mi):
        if mi.parent is None:
            raise RuntimeError("MI without parent: %s" % getattr(mi, "path", "?"))
        root = self.root_material(mi)
        params = root.props.get("_params")
        if params is None:
            tex, sc, vec = self._mel()._params(root)
            params = {"textures": tex, "scalars": sc, "vectors": vec}
            root.props["_params"] = params
        for k in mi.scalars:
            if k not in params["scalars"]:
                raise RuntimeError("MI %s sets unknown scalar parameter %s (root %s)" % (mi.path, k, root.path))
        for k in mi.vectors:
            if k not in params["vectors"]:
                raise RuntimeError("MI %s sets unknown vector parameter %s (root %s)" % (mi.path, k, root.path))
        for k in mi.textures:
            if k not in params["textures"]:
                raise RuntimeError("MI %s sets unknown texture parameter %s (root %s)" % (mi.path, k, root.path))

    def validate_material(self, mat):
        cls = type(mat).__name__
        # Material-domain specific rules.
        if cls == "Material":
            domain = mat.props.get("material_domain", "MaterialDomain.MD_SURFACE")
            if domain == "MaterialDomain.MD_DEFERRED_DECAL":
                blend = mat.props.get("blend_mode", "")
                if blend != "BlendMode.BLEND_TRANSLUCENT":
                    raise RuntimeError("decal material must use BLEND_TRANSLUCENT")
                for p in ("MaterialProperty.MP_BASE_COLOR", "MaterialProperty.MP_OPACITY", "MaterialProperty.MP_ROUGHNESS"):
                    if p not in mat.properties:
                        raise RuntimeError("decal material missing property %s" % p)
            else:
                for p in ("MaterialProperty.MP_BASE_COLOR", "MaterialProperty.MP_NORMAL", "MaterialProperty.MP_ROUGHNESS"):
                    if p not in mat.properties:
                        raise RuntimeError("surface material missing property %s" % p)
        # Every expression with inputs must have all required inputs connected.
        for e in mat.exprs:
            ekind = e.cls.__name__
            for pin in e.input_names:
                if pin not in e.inputs:
                    raise RuntimeError("unconnected input %r on %s" % (pin, ekind))
            if ekind == "MaterialExpressionTextureSampleParameter2D":
                if e.props.get("texture") is None:
                    raise RuntimeError("texture sample %s has no texture" % e.props.get("parameter_name"))
            if ekind == "MaterialExpressionCustom":
                code = e.props.get("code", "")
                if code.count("{") != code.count("}") or code.count("(") != code.count(")"):
                    raise RuntimeError("Custom HLSL brace/paren imbalance")
                if "return " not in code:
                    raise RuntimeError("Custom HLSL missing return")
                for pin in e.custom_inputs:
                    if pin not in e.inputs:
                        raise RuntimeError("custom input %s not connected" % pin)
                for nm, _ in e.custom_outputs:
                    if nm not in code:
                        raise RuntimeError("custom output %s not assigned in HLSL" % nm)
                # material properties referencing this custom node must point at existing outputs
                for prop, (src, out) in mat.properties.items():
                    if src is e:
                        if nm_ok(out, e):
                            continue
                        raise RuntimeError("property %s references unknown custom output %r" % (prop, out))
        # Persist root params for MI validation
        tex, sc, vec = self._mel()._params(mat)
        mat.props["_params"] = {"textures": tex, "scalars": sc, "vectors": vec}


def nm_ok(out, e):
    return out == "" or out == "RGB" or out in [n for n, _ in e.custom_outputs]


def run_once(mock: MockUE, report_path: pathlib.Path):
    os.environ["OPENING_LAND_REPORT_PATH"] = str(report_path)
    spec = importlib.util.spec_from_file_location("opening_land_assets_ue_%d" % len(mock.imported), SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except RuntimeError as exc:
        # Script intentionally raises after writing a failed report.
        if "asset build failed" not in str(exc):
            raise
    return json.loads(report_path.read_text(encoding="utf-8"))


def main() -> int:
    mock = MockUE()
    mock.install()
    MOCK_REPORT.parent.mkdir(parents=True, exist_ok=True)
    r1 = run_once(mock, MOCK_REPORT)
    if r1.get("status") != "ok":
        print("mock run 1 FAILED:", r1.get("error"), r1.get("trace", ""))
        return 1
    # Snapshot own assets, then rerun to confirm idempotent reuse/update.
    owned_before = sorted(k for k, v in mock.assets.items() if isinstance(v, (Material, MaterialInstanceConstant)) or k.startswith("/Game/Chaoge/OpeningLand"))
    r2 = run_once(mock, MOCK_REPORT)
    if r2.get("status") != "ok":
        print("mock run 2 FAILED:", r2.get("error"), r2.get("trace", ""))
        return 1
    owned_after = sorted(k for k, v in mock.assets.items() if isinstance(v, (Material, MaterialInstanceConstant)) or k.startswith("/Game/Chaoge/OpeningLand"))
    checks = {
        "run1_terrain_created": r1["materials"]["terrain"]["status"] == "created",
        "run1_decal_created": r1["materials"]["footprint_decal"]["status"] == "created",
        "run2_idempotent": owned_before == owned_after and r2["materials"]["terrain"]["status"] == "reused_existing"
                           and r2["materials"]["footprint_decal"]["status"] == "reused_existing",
        "two_footprint_imports": len(mock.imported) == 2,
        "tb0_terrain_exprs": r1["materials"]["terrain"]["expression_count"],
        "decal_exprs": r1["materials"]["footprint_decal"]["expression_count"],
        "mi_count": len(r1["material_instances"]),
        "run2_mi_statuses": sorted(set(x["status"] for x in r2["material_instances"])),
        "assets_after_run1": len(owned_before),
        "assets_after_run2": len(owned_after),
    }
    # The mock report is saved separately; never mistaken for a real UE import report.
    MOCK_REPORT.write_text(json.dumps({"mock": True, "note": "offline mock of UE Python API; NOT a real UE run; no shader compilation",
                                       "run1": r1, "run2": r2, "checks": checks}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    ok = checks["run1_terrain_created"] and checks["run1_decal_created"] and checks["run2_idempotent"] and checks["two_footprint_imports"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
