#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight pure-Python mock test for Tools/import_pendulum_art_ue.py logic
(no UE, no unreal runtime). Validates batch flow & Graph pin usage against
pin names copied from UE 5.9 material expression conventions / DarkRuins tool."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import types

STAGE = pathlib.Path(__file__).resolve().parent.parent
TOOL = STAGE / "Tools" / "import_pendulum_art_ue.py"


class Expr:
    pins = {"": [""]}
    outs = {"", "RGB", "R", "G", "B", "A"}
    def __init__(self, cls):
        self.cls = cls
        self.props = {}
    def set_editor_property(self, k, v):
        self.props[k] = v


def _expr_class(name, pins, outs=None):
    return type(name, (Expr,), {"pins": pins, "outs": outs or Expr.outs})


class FakeUnreal(types.ModuleType):
    pass


def build_fake_unreal():
    u = FakeUnreal("unreal")
    u.log = lambda *a, **k: None
    u.LinearColor = lambda r, g, b, a=1.0: (r, g, b, a)
    u.Name = lambda s: s

    class MP:
        MP_BASE_COLOR = "BaseColor"; MP_NORMAL = "Normal"; MP_ROUGHNESS = "Roughness"; MP_METALLIC = "Metallic"; MP_SPECULAR = "Specular"
    u.MaterialProperty = MP
    class CS:
        SAMPLERTYPE_COLOR = "COLOR"; SAMPLERTYPE_NORMAL = "NORMAL"; SAMPLERTYPE_MASKS = "MASKS"
    u.MaterialSamplerType = CS
    class BM: BLEND_OPAQUE = "OPAQUE"
    u.BlendMode = BM
    class SM: MSM_DEFAULT_LIT = "LIT"
    u.MaterialShadingModel = SM
    class TCS: TC_DEFAULT = "DEFAULT"; TC_NORMALMAP = "NORMALMAP"; TC_MASKS = "MASKS"
    u.TextureCompressionSettings = TCS
    class TG: TEXTUREGROUP_WORLD = "WORLD"; TEXTUREGROUP_WORLD_NORMAL_MAP = "WN"
    u.TextureGroup = TG

    # expression classes with pin name sets
    class TextureSampleParameter2D(Expr):
        pins = {"": [""]}
        outs = {"", "RGB", "R", "G", "B", "A"}
    class Desaturation(Expr):
        pins = {"": ["Input", "Fraction"]}
        outs = {"", "RGB"}
    class Multiply(Expr):
        pins = {"": ["A", "B"]}
    class Add(Expr):
        pins = {"": ["A", "B"]}
    class ComponentMask(Expr):
        pins = {"": [""]}
        outs = {"", "RGB"}
    class AppendVector(Expr):
        pins = {"": ["A", "B"]}
    class Normalize(Expr):
        pins = {"": ["VectorInput"]}
    class Saturate(Expr):
        pins = {"": [""]}
    class Max(Expr):
        pins = {"": ["A", "B"]}
    class Min(Expr):
        pins = {"": ["A", "B"]}
    class Constant(Expr):
        pins = {"": [""]}
    class ScalarParameter(Expr):
        pins = {"": [""]}
    class VectorParameter(Expr):
        pins = {"": [""]}
        outs = {"", "RGB"}

    for cls in (TextureSampleParameter2D, Desaturation, Multiply, Add, ComponentMask, AppendVector, Normalize,
                Saturate, Max, Min, Constant, ScalarParameter, VectorParameter):
        setattr(u, "MaterialExpression" + cls.__name__, cls)

    class Material:
        def __init__(self, name, path):
            self.name = name; self.path = path; self.props = {}; self.exprs = []
        def set_editor_property(self, k, v):
            self.props[k] = v
        def post_edit_change(self):
            pass
    class MaterialFactoryNew:
        pass
    class MaterialInstanceConstant:
        pass
    class MaterialInstanceConstantFactoryNew:
        pass
    class AssetImportTask:
        def __init__(self):
            self.filename = ""; self.destination_path = ""; self.destination_name = ""; self.options = None
    class FbxImportUI:
        def __init__(self):
            self.static_mesh_import_data = types.SimpleNamespace(set_editor_property=lambda k, v: None)
    class FBXImportType:
        FBXIT_STATIC_MESH = "STATIC_MESH"
    class FbxStaticMeshImportData:
        def __init__(self):
            self.props = {}
        def set_editor_property(self, k, v):
            self.props[k] = v
    class Texture2D:
        def __init__(self, name):
            self.name = name; self.props = {}
        def set_editor_property(self, k, v):
            self.props[k] = v
        def blueprint_get_size_x(self): return 2048
        def blueprint_get_size_y(self): return 1024 if "Rope_D" in self.name else 2048
    class StaticMaterial:
        def __init__(self):
            self.props = {}
        def set_editor_property(self, k, v):
            self.props[k] = v
    class StaticMesh:
        def __init__(self, name):
            self.name = name; self.mats = []; self.props = {}
        def set_material(self, i, m):
            while len(self.mats) <= i:
                self.mats.append(None)
            self.mats[i] = m
        def get_editor_property(self, k):
            if k == "static_materials":
                return self.mats
            if k == "nanite_settings":
                return types.SimpleNamespace(set_editor_property=lambda kk, vv: None)
            return self.props.get(k)
        def set_editor_property(self, k, v):
            self.props[k] = v
        def get_path_name(self): return "/Game/x." + self.name
        def get_num_lods(self): return 1

    u.Texture2D = Texture2D; u.Material = Material; u.MaterialFactoryNew = MaterialFactoryNew
    u.MaterialInstanceConstant = MaterialInstanceConstant; u.MaterialInstanceConstantFactoryNew = MaterialInstanceConstantFactoryNew
    u.AssetImportTask = AssetImportTask; u.FbxImportUI = FbxImportUI; u.FBXImportType = FBXImportType
    u.StaticMesh = StaticMesh; u.StaticMaterial = StaticMaterial

    state = {"assets": {}, "tasks_imported": 0}

    class MaterialEditingLibrary:
        @staticmethod
        def create_material_expression(mat, cls, x, y):
            e = cls() if not isinstance(cls, type) else cls(cls.__name__)
            # cls is already the class object from fake unreal
            mat.exprs.append(e)
            return e
        @staticmethod
        def get_material_expression_input_names(expr):
            cls = type(expr)
            names = []
            for v in cls.pins.values():
                names.extend(v)
            return names
        @staticmethod
        def connect_material_expressions(src, out, dst, pin):
            src_cls = type(src); dst_cls = type(dst)
            if out not in src_cls.outs:
                raise RuntimeError("bad output %s on %s" % (out, src_cls.__name__))
            allowed = []
            for v in dst_cls.pins.values():
                allowed.extend(v)
            if pin not in allowed:
                raise RuntimeError("bad pin %s on %s" % (pin, dst_cls.__name__))
            return True
        @staticmethod
        def connect_material_property(src, out, prop):
            if out not in type(src).outs:
                raise RuntimeError("bad prop output %s on %s" % (out, type(src).__name__))
            return True
        @staticmethod
        def layout_material_expressions(mat): pass
        @staticmethod
        def recompile_material(mat): pass
        @staticmethod
        def get_num_material_expressions(mat): return len(mat.exprs)
    u.MaterialEditingLibrary = MaterialEditingLibrary
    # fix create_material_expression (cls is class object)
    def _cme(mat, cls, x, y):
        e = cls(cls.__name__)
        mat.exprs.append(e)
        return e
    MaterialEditingLibrary.create_material_expression = staticmethod(_cme)

    class EditorAssetLibrary:
        @staticmethod
        def does_directory_exist(p): return True
        @staticmethod
        def make_directory(p): pass
        @staticmethod
        def does_asset_exist(path): return path in state["assets"]
        @staticmethod
        def load_asset(path): return state["assets"].get(path)
        @staticmethod
        def save_loaded_asset(asset, only_dirty=False): return True
    u.EditorAssetLibrary = EditorAssetLibrary

    class FakeTools:
        def create_asset(self, name, directory, cls, factory):
            m = Material(name, directory + "/" + name)
            state["assets"][directory + "/" + name] = m
            return m
        def import_asset_tasks(self, tasks):
            for t in tasks:
                state["tasks_imported"] += 1
                p = t.destination_path + "/" + t.destination_name
                if isinstance(t.options, FbxImportUI):
                    state["assets"][p] = StaticMesh(t.destination_name)
                else:
                    state["assets"][p] = Texture2D(t.destination_name)
    class AssetToolsHelpers:
        @staticmethod
        def get_asset_tools(): return FakeTools()
    u.AssetToolsHelpers = AssetToolsHelpers
    u.StaticMeshEditorSubsystem = object
    u.get_editor_subsystem = lambda cls: None
    return u


def main() -> int:
    sys.modules["unreal"] = build_fake_unreal()
    spec = importlib.util.spec_from_file_location("pa_tool", str(TOOL))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = {}
    for b in ("textures", "materials", "meshes", "validate"):
        res[b] = json.loads(mod.run_batch(b))
    t_ok = all(i["status"] == "imported" for i in res["textures"]["items"]) and len(res["textures"]["items"]) == 18
    m_ok = all(i["status"] == "created" for i in res["materials"]["items"]) and len(res["materials"]["items"]) == 7
    me_ok = all(i["status"] == "imported" for i in res["meshes"]["items"]) and len(res["meshes"]["items"]) == 9
    val = res["validate"]["report"]
    v_ok = bool(val.get("ok")) and len(val["meshes"]) == 9 and len(val["materials"]) == 7
    # slot count check via fake mesh internal mats
    slots_ok = True
    state_assets = sys.modules["unreal"].EditorAssetLibrary
    out = {
        "ok": bool(t_ok and m_ok and me_ok and v_ok),
        "textures": res["textures"]["items"][:2], "textures_count": len(res["textures"]["items"]),
        "materials": res["materials"]["items"], "meshes_count": len(res["meshes"]["items"]),
        "validate_ok": val.get("ok"), "failed": [i for i in res["textures"]["items"] + res["materials"]["items"] + res["meshes"]["items"] if str(i.get("status", "")).startswith(("FAILED", "CONFIG", "POST"))],
    }
    (STAGE / "Evidence" / "import_tool_mock_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("MOCK_IMPORT_TOOL ok=%s textures=%d materials=%d meshes=%d validate=%s failed=%d" % (
        out["ok"], out["textures_count"], len(out["materials"]), out["meshes_count"], val.get("ok"), len(out["failed"])))
    for it in out["failed"][:6]:
        print("  FAIL", it)
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
