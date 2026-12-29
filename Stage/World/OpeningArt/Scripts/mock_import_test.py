#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline mock dry-run for import_opening_art_ue.py (NO Unreal Editor, NO MCP).

Replaces the `unreal` module with an in-memory fake and runs the real import
script top-level to verify paths, preflight checks, iteration order, material
graph helper calls and report writing. The produced report is moved to
Evidence/mock_import_report.json and clearly marked as a mock (not a UE run).
"""
from __future__ import annotations

import json
import pathlib
import runpy
import shutil
import sys
import types

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
PROJECT = STAGE.parents[2]
SCRIPT = HERE / "import_opening_art_ue.py"
EVIDENCE = STAGE / "Evidence"
REAL_REPORT = STAGE / "import_report.json"

MESH_TRIS = {
    "SM_OpeningArt_CrateShell": 14104,
    "SM_OpeningArt_DeadTreeA": 29734,
    "SM_OpeningArt_DeadTreeB": 38507,
    "SM_OpeningArt_BranchA": 3200,
    "SM_OpeningArt_BranchB": 2400,
    "SM_OpeningArt_GrassA": 1106,
    "SM_OpeningArt_GrassB": 851,
    "SM_OpeningArt_GrassC": 412,
    "SM_OpeningArt_GrassD": 488,
}


class AnyEnum:
    def __init__(self, name):
        self._name = name
        self._vals = {}

    def __getattr__(self, item):
        if item.startswith("__"):
            raise AttributeError(item)
        return self._vals.setdefault(item, "%s.%s" % (self._name, item))


class Vec:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)


class Bounds:
    def __init__(self, origin, extent):
        self.origin = Vec(*origin)
        self.box_extent = Vec(*extent)


class FakeObject:
    _path = ""

    def __init__(self, path=""):
        self._path = path
        self._props = {}

    def get_path_name(self):
        return self._path + "." + self._path.rsplit("/", 1)[-1]

    def get_editor_property(self, name):
        return self._props[name]

    def set_editor_property(self, name, value):
        self._props[name] = value

    def post_edit_change(self):
        pass


class FakeTexture(FakeObject):
    pass


class FakeStaticMesh(FakeObject):
    def __init__(self, path="", name=""):
        super().__init__(path)
        self._name = name or path.rsplit("/", 1)[-1]
        self._props = {"nanite_settings": object()}

    def get_num_triangles(self, lod=0):
        return MESH_TRIS.get(self._name, 0)

    def get_num_vertices(self, lod=0):
        return max(1, self.get_num_triangles(lod) // 2)

    def get_bounds(self):
        return Bounds((0, 0, 50), (28, 49, 50))


class FakeMaterial(FakeObject):
    def __init__(self, path=""):
        super().__init__(path)
        self._props = {}


class FakeMI(FakeObject):
    def __init__(self, path="", parent=None):
        super().__init__(path)
        self._props = {"parent": parent}


class FakeExpr:
    def __init__(self, cls, mat):
        self.cls = cls
        self.mat = mat
        self.props = {}

    def set_editor_property(self, name, value):
        self.props[name] = value

    def get_editor_property(self, name):
        return self.props.get(name)


class FakeFactory:
    pass


class FakeTask:
    def __init__(self):
        self.filename = ""
        self.destination_path = ""
        self.destination_name = ""
        self.replace_existing = False
        self.automated = False
        self.save = False
        self.factory = None
        self.options = None
        self._objects = []

    def get_objects(self):
        return list(self._objects)


ASSETS = {}


def _norm(path):
    return path.rstrip("/")


class FakeEAL:
    @staticmethod
    def does_asset_exist(path):
        return _norm(path) in ASSETS

    @staticmethod
    def load_asset(path):
        return ASSETS.get(_norm(path))

    @staticmethod
    def save_loaded_asset(obj, flag=False):
        return True

    @staticmethod
    def does_directory_exist(path):
        return True

    @staticmethod
    def make_directory(path):
        return True

    @staticmethod
    def rename_asset(src, dst):
        src = src.split(".")[0]
        if src in ASSETS:
            obj = ASSETS.pop(src)
            obj._path = dst
            ASSETS[_norm(dst)] = obj
            return True
        return False


class FakeAssetTools:
    def create_asset(self, name, pkg, cls, factory, *args, **kwargs):
        path = _norm(pkg + "/" + name)
        if cls is FakeMaterial or getattr(cls, "__name__", "") == "Material":
            obj = FakeMaterial(path)
        else:
            obj = FakeMI(path)
        ASSETS[path] = obj
        return obj

    def import_asset_tasks(self, tasks):
        for task in tasks:
            fn = task.filename.lower()
            path = _norm(task.destination_path + "/" + task.destination_name)
            if fn.endswith(".png"):
                obj = FakeTexture(path)
                ASSETS[path] = obj
                task._objects = [obj]
            elif fn.endswith(".glb"):
                obj = FakeStaticMesh(path, task.destination_name)
                ASSETS[path] = obj
                task._objects = [obj]


class FakeMEL:
    @staticmethod
    def create_material_expression(mat, cls, x, y):
        return FakeExpr(getattr(cls, "__name__", str(cls)), mat)

    @staticmethod
    def connect_material_expressions(a, out, b, inp):
        return True

    @staticmethod
    def connect_material_property(a, out, prop):
        return True

    @staticmethod
    def get_material_expression_input_names(expr):
        return ["A", "B", "Alpha", "UVs", "UV", "Coordinates", "VectorInput", "V"]

    @staticmethod
    def get_texture_parameter_names(mat):
        return ["Tex_D", "Tex_N", "Tex_R"]

    @staticmethod
    def get_scalar_parameter_names(mat):
        return ["UVScale", "Brightness", "NormalStrength", "RoughnessScale", "Specular"]

    @staticmethod
    def get_vector_parameter_names(mat):
        return ["Tint"]

    @staticmethod
    def layout_material_expressions(mat):
        pass

    @staticmethod
    def recompile_material(mat):
        pass

    @staticmethod
    def set_material_instance_parent(mi, parent):
        mi.set_editor_property("parent", parent)

    @staticmethod
    def set_material_instance_texture_parameter_value(mi, name, tex):
        return True

    @staticmethod
    def set_material_instance_scalar_parameter_value(mi, name, val):
        return True

    @staticmethod
    def set_material_instance_vector_parameter_value(mi, name, val):
        return True

    @staticmethod
    def update_material_instance(mi):
        pass


def install_fake_unreal():
    m = types.ModuleType("unreal")

    class Paths:
        @staticmethod
        def project_dir():
            return str(PROJECT)

    class SystemLibrary:
        @staticmethod
        def get_engine_version():
            return "MOCK-OFFLINE-NOT-UE (dry-run only)"

    m.log = lambda msg: None
    m.log_warning = lambda msg: None
    m.Paths = Paths
    m.SystemLibrary = SystemLibrary
    m.EditorAssetLibrary = FakeEAL
    m.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: FakeAssetTools())
    m.AssetImportTask = FakeTask
    m.TextureFactory = FakeFactory
    m.Texture = FakeTexture
    m.StaticMesh = FakeStaticMesh
    m.Material = FakeMaterial
    m.MaterialInstanceConstant = FakeMI
    m.MaterialInstanceConstantFactoryNew = FakeFactory
    m.MaterialFactoryNew = FakeFactory
    m.MaterialEditingLibrary = FakeMEL
    m.LinearColor = lambda r, g, b, a=1.0: (r, g, b, a)
    m.Name = lambda s: s
    for ename in ("TextureCompressionSettings", "TextureGroup", "TextureMipGenSettings", "BlendMode",
                  "MaterialShadingModel", "MaterialDomain", "MaterialProperty", "MaterialSamplerType",
                  "InterchangeCombineStaticMeshesBehavior"):
        setattr(m, ename, AnyEnum(ename))
    for node in ("MaterialExpressionScalarParameter", "MaterialExpressionVectorParameter",
                 "MaterialExpressionMultiply", "MaterialExpressionLinearInterpolate",
                 "MaterialExpressionComponentMask", "MaterialExpressionAppendVector",
                 "MaterialExpressionNormalize", "MaterialExpressionSaturate",
                 "MaterialExpressionMax", "MaterialExpressionMin", "MaterialExpressionConstant",
                 "MaterialExpressionTextureCoordinate", "MaterialExpressionTextureSampleParameter2D",
                 "MaterialExpressionConstant3Vector", "MaterialExpressionSubtract", "MaterialExpressionDivide",
                 "MaterialExpressionAdd", "MaterialExpressionAbs", "MaterialExpressionWorldPosition",
                 "MaterialExpressionObjectPositionWS", "MaterialExpressionVertexNormalWS",
                 "MaterialExpressionTextureSample"):
        setattr(m, node, type(node, (), {}))
    m.InterchangeGenericAssetsPipeline = type("InterchangeGenericAssetsPipeline", (), {
        "set_editor_property": lambda self, k, v: None,
        "get_editor_property": lambda self, k: types.SimpleNamespace(set_editor_property=lambda k2, v2: None),
    })
    m.InterchangePipelineStackOverride = type("InterchangePipelineStackOverride", (), {
        "add_pipeline": lambda self, p: None,
    })
    return m


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if REAL_REPORT.exists():
        REAL_REPORT.unlink()
    sys.modules["unreal"] = install_fake_unreal()
    runpy.run_path(str(SCRIPT), run_name="__main__")
    if not REAL_REPORT.is_file():
        raise SystemExit("mock import did not write import_report.json")
    rep = json.loads(REAL_REPORT.read_text(encoding="utf-8"))
    if rep.get("status") != "ok":
        raise SystemExit("mock import failed: %s" % rep.get("error"))
    rep["mock"] = True
    rep["note"] = "OFFLINE MOCK DRY-RUN ONLY (fake unreal module); NOT an Unreal Editor import."
    # sanity counts
    assert len(rep["steps"]["textures"]) == 18, len(rep["steps"]["textures"])
    assert len(rep["steps"]["meshes"]) == 9, len(rep["steps"]["meshes"])
    assert len(rep["steps"]["parent_materials"]) == 3, list(rep["steps"]["parent_materials"].keys())
    assert len(rep["steps"]["material_instances"]) == 7, len(rep["steps"]["material_instances"])
    assert len(ASSETS) == 18 + 9 + 3 + 7, len(ASSETS)
    trim_spec = [m for m in rep["steps"]["material_instances"] if m["asset"].endswith("MI_OpeningArt_CrateTrim")]
    assert trim_spec and trim_spec[0]["parent"] == "M_OpeningArt_Trim", trim_spec
    (EVIDENCE / "mock_import_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REAL_REPORT.unlink()
    print("MOCK_IMPORT_OK textures=18 meshes=9 parents=3 mis=7 assets=%d (report cleared, mock copy in Evidence/)" % len(ASSETS))


if __name__ == "__main__":
    main()
