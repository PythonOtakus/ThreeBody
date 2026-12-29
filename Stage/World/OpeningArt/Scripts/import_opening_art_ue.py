# -*- coding: utf-8 -*-
"""OpeningArt UE 5.9 resident-editor import script (official Python API).

Run inside the ALREADY RUNNING resident UE 5.9 editor through official MCP
`execute_python` (or `Tools -> Execute Python Script...`). Never launches UE.

What it does (all destinations are NEW and owned by this pass):
  1. verifies Stage/World/OpeningArt/SourceAssets (18 PNG + 9 GLB) before writing;
  2. imports 18 scan-derived PNG textures (1K/2K, VirtualTextureStreaming OFF):
       /Game/Chaoge/OpeningArt/Textures/T_OpeningArt_*
     settings: D sRGB TC_DEFAULT WORLD; N TC_NORMALMAP WORLD_NORMAL_MAP (DX);
               R TC_MASKS linear WORLD;
  3. imports 9 source GLBs through Interchange (no materials, Nanite OFF, no collision):
       /Game/Chaoge/OpeningArt/Meshes/SM_OpeningArt_*
  4. creates three parent PBR materials (DefaultLit, Opaque, VT-free):
       M_OpeningArt_UV      (UV-mapped D/N/R, one-sided)
       M_OpeningArt_Foliage (UV-mapped D/N/R, two-sided, for dry grass)
       M_OpeningArt_Trim    (triplanar D/R, no normal, for procedural front frame/door/shelves)
     and updates/creates 7 material instances:
       MI_OpeningArt_CrateShell / CrateTrim / DeadTreeA / DeadTreeB /
       BranchA / BranchB / Grass
  5. writes Stage/World/OpeningArt/import_report.json and logs [OpeningArtUE] SUCCESS.

Idempotent: existing owned assets are reused/updated; never modifies assets outside
/Game/Chaoge/OpeningArt/. No Config/plugin/UCLASS changes.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import time
import traceback

import unreal

TEX_DIR = "/Game/Chaoge/OpeningArt/Textures"
MAT_DIR = "/Game/Chaoge/OpeningArt/Materials"
MESH_DIR = "/Game/Chaoge/OpeningArt/Meshes"
LOG_PREFIX = "[OpeningArtUE] "

REIMPORT_EXISTING_MESHES = False

# asset_name -> (source file, kind, expected size)
TEXTURES = [
    ("T_OpeningArt_Crate_D", "T_OpeningArt_Crate_D.png", "D", 2048),
    ("T_OpeningArt_Crate_N", "T_OpeningArt_Crate_N.png", "N", 2048),
    ("T_OpeningArt_Crate_R", "T_OpeningArt_Crate_R.png", "R", 1024),
    ("T_OpeningArt_DeadTreeA_D", "T_OpeningArt_DeadTreeA_D.png", "D", 2048),
    ("T_OpeningArt_DeadTreeA_N", "T_OpeningArt_DeadTreeA_N.png", "N", 2048),
    ("T_OpeningArt_DeadTreeA_R", "T_OpeningArt_DeadTreeA_R.png", "R", 1024),
    ("T_OpeningArt_DeadTreeB_D", "T_OpeningArt_DeadTreeB_D.png", "D", 2048),
    ("T_OpeningArt_DeadTreeB_N", "T_OpeningArt_DeadTreeB_N.png", "N", 2048),
    ("T_OpeningArt_DeadTreeB_R", "T_OpeningArt_DeadTreeB_R.png", "R", 1024),
    ("T_OpeningArt_BranchA_D", "T_OpeningArt_BranchA_D.png", "D", 2048),
    ("T_OpeningArt_BranchA_N", "T_OpeningArt_BranchA_N.png", "N", 2048),
    ("T_OpeningArt_BranchA_R", "T_OpeningArt_BranchA_R.png", "R", 1024),
    ("T_OpeningArt_BranchB_D", "T_OpeningArt_BranchB_D.png", "D", 1024),
    ("T_OpeningArt_BranchB_N", "T_OpeningArt_BranchB_N.png", "N", 1024),
    ("T_OpeningArt_BranchB_R", "T_OpeningArt_BranchB_R.png", "R", 512),
    ("T_OpeningArt_Grass_D", "T_OpeningArt_Grass_D.png", "D", 1024),
    ("T_OpeningArt_Grass_N", "T_OpeningArt_Grass_N.png", "N", 1024),
    ("T_OpeningArt_Grass_R", "T_OpeningArt_Grass_R.png", "R", 512),
]

# asset_name -> source GLB (source filenames equal target asset names)
MESHES = [
    ("SM_OpeningArt_CrateShell", "SM_OpeningArt_CrateShell.glb", 14104),
    ("SM_OpeningArt_DeadTreeA", "SM_OpeningArt_DeadTreeA.glb", 29734),
    ("SM_OpeningArt_DeadTreeB", "SM_OpeningArt_DeadTreeB.glb", 38507),
    ("SM_OpeningArt_BranchA", "SM_OpeningArt_BranchA.glb", 3200),
    ("SM_OpeningArt_BranchB", "SM_OpeningArt_BranchB.glb", 2400),
    ("SM_OpeningArt_GrassA", "SM_OpeningArt_GrassA.glb", 1106),
    ("SM_OpeningArt_GrassB", "SM_OpeningArt_GrassB.glb", 851),
    ("SM_OpeningArt_GrassC", "SM_OpeningArt_GrassC.glb", 412),
    ("SM_OpeningArt_GrassD", "SM_OpeningArt_GrassD.glb", 488),
]

# material instance specs: name, parent, textures (suffix keys), params
MI_SPECS = [
    {
        "name": "MI_OpeningArt_CrateShell", "parent": "M_OpeningArt_UV",
        "tex": {"D": "T_OpeningArt_Crate_D", "N": "T_OpeningArt_Crate_N", "R": "T_OpeningArt_Crate_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 1.05, "NormalStrength": 0.90, "RoughnessScale": 1.0, "Specular": 0.32},
        "vectors": {"Tint": (1.00, 0.98, 0.95)},
    },
    {
        # Triplanar D/R material (no normal): wood grain scales isotropically across the
        # procedural front frame, door panels and interior plank boards.
        "name": "MI_OpeningArt_CrateTrim", "parent": "M_OpeningArt_Trim",
        "tex": {},
        "scalars": {"UVScale": 1.0, "Brightness": 0.98, "RoughnessScale": 1.0, "Specular": 0.30},
        "vectors": {"Tint": (0.90, 0.86, 0.80)},
    },
    {
        "name": "MI_OpeningArt_DeadTreeA", "parent": "M_OpeningArt_UV",
        "tex": {"D": "T_OpeningArt_DeadTreeA_D", "N": "T_OpeningArt_DeadTreeA_N", "R": "T_OpeningArt_DeadTreeA_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 0.98, "NormalStrength": 0.90, "RoughnessScale": 1.0, "Specular": 0.28},
        "vectors": {"Tint": (1.0, 0.98, 0.95)},
    },
    {
        "name": "MI_OpeningArt_DeadTreeB", "parent": "M_OpeningArt_UV",
        "tex": {"D": "T_OpeningArt_DeadTreeB_D", "N": "T_OpeningArt_DeadTreeB_N", "R": "T_OpeningArt_DeadTreeB_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 1.00, "NormalStrength": 0.90, "RoughnessScale": 1.0, "Specular": 0.28},
        "vectors": {"Tint": (1.0, 0.98, 0.95)},
    },
    {
        "name": "MI_OpeningArt_BranchA", "parent": "M_OpeningArt_UV",
        "tex": {"D": "T_OpeningArt_BranchA_D", "N": "T_OpeningArt_BranchA_N", "R": "T_OpeningArt_BranchA_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 1.05, "NormalStrength": 0.90, "RoughnessScale": 1.0, "Specular": 0.28},
        "vectors": {"Tint": (1.0, 0.98, 0.95)},
    },
    {
        "name": "MI_OpeningArt_BranchB", "parent": "M_OpeningArt_UV",
        "tex": {"D": "T_OpeningArt_BranchB_D", "N": "T_OpeningArt_BranchB_N", "R": "T_OpeningArt_BranchB_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 1.05, "NormalStrength": 0.90, "RoughnessScale": 1.0, "Specular": 0.28},
        "vectors": {"Tint": (1.0, 0.97, 0.93)},
    },
    {
        "name": "MI_OpeningArt_Grass", "parent": "M_OpeningArt_Foliage",
        "tex": {"D": "T_OpeningArt_Grass_D", "N": "T_OpeningArt_Grass_N", "R": "T_OpeningArt_Grass_R"},
        "scalars": {"UVScale": 1.0, "Brightness": 0.86, "NormalStrength": 0.70, "RoughnessScale": 1.0, "Specular": 0.22},
        "vectors": {"Tint": (0.96, 0.91, 0.82)},
    },
]

_PARENT_MAT_DEFAULTS = {
    "UVScale": 1.0,
    "Brightness": 1.0,
    "NormalStrength": 0.90,
    "RoughnessScale": 1.0,
    "Specular": 0.32,
}


def log(msg):
    unreal.log(LOG_PREFIX + str(msg))


def log_warn(msg):
    unreal.log_warning(LOG_PREFIX + str(msg))


def _try_set(obj, names, value):
    if isinstance(names, str):
        names = [names]
    last = None
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True, n
        except Exception as exc:
            last = exc
    return False, str(last)


def _try_get(obj, names, default=None):
    if isinstance(names, str):
        names = [names]
    for n in names:
        try:
            return obj.get_editor_property(n)
        except Exception:
            pass
    return default


def find_stage_dir():
    proj = pathlib.Path(unreal.Paths.project_dir()).resolve()
    cand = proj / "Stage" / "World" / "OpeningArt"
    if (cand / "SourceAssets" / "Textures").is_dir() and (cand / "SourceAssets" / "Meshes").is_dir():
        return cand
    raise RuntimeError("Stage/World/OpeningArt/SourceAssets not found under project_dir=%s" % proj)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def preflight(stage):
    tex_dir = stage / "SourceAssets" / "Textures"
    mesh_dir = stage / "SourceAssets" / "Meshes"
    missing = []
    summary = []
    for asset_name, fn, kind, expected in TEXTURES:
        p = tex_dir / fn
        if not p.is_file():
            missing.append(str(p))
            continue
        size = p.stat().st_size
        if size < 4096:
            missing.append("%s (too small %d bytes)" % (p, size))
            continue
        summary.append({"asset": asset_name, "file": fn, "kind": kind, "expected": expected, "bytes": size,
                        "sha256": sha256_file(p)})
    mesh_summary = []
    for asset_name, fn, expected_tris in MESHES:
        p = mesh_dir / fn
        if not p.is_file():
            missing.append(str(p))
            continue
        magic = p.read_bytes()[:4]
        if magic != b"glTF":
            missing.append("%s (not a GLB file)" % p)
            continue
        mesh_summary.append({"asset": asset_name, "file": fn, "expected_tris": expected_tris,
                             "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    if missing:
        raise RuntimeError("preflight missing/invalid source assets:\n  " + "\n  ".join(missing))
    return summary, mesh_summary


def ensure_texture(asset_tools, eal, stage, filename, asset_name, kind, expected):
    asset_path = TEX_DIR + "/" + asset_name
    src = stage / "SourceAssets" / "Textures" / filename
    created = False
    if eal.does_asset_exist(asset_path):
        tex = eal.load_asset(asset_path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("owned texture path exists but is not a Texture: " + asset_path)
    else:
        if not eal.does_directory_exist(TEX_DIR):
            eal.make_directory(TEX_DIR)
        task = unreal.AssetImportTask()
        task.filename = str(src)
        task.destination_path = TEX_DIR
        task.destination_name = asset_name
        task.replace_existing = False
        _try_set(task, "replace_existing_settings", False)
        task.automated = True
        task.save = True
        task.factory = unreal.TextureFactory()
        asset_tools.import_asset_tasks([task])
        tex = eal.load_asset(asset_path)
        if tex is None or not isinstance(tex, unreal.Texture):
            raise RuntimeError("texture import failed: %s -> %s" % (filename, asset_path))
        created = True

    cs = unreal.TextureCompressionSettings
    grp = unreal.TextureGroup
    if kind == "D":
        _try_set(tex, "compression_settings", cs.TC_DEFAULT)
        _try_set(tex, "srgb", True)
        _try_set(tex, "lod_group", grp.TEXTUREGROUP_WORLD)
        _try_set(tex, "compression_no_alpha", True)
    elif kind == "N":
        _try_set(tex, "compression_settings", cs.TC_NORMALMAP)
        _try_set(tex, "srgb", False)
        _try_set(tex, "lod_group", grp.TEXTUREGROUP_WORLD_NORMAL_MAP)
        _try_set(tex, "flip_green_channel", False)  # Quixel scan normal is DirectX (green down)
        _try_set(tex, "normalize_normals", True)
        _try_set(tex, "compression_no_alpha", True)
    elif kind == "R":
        _try_set(tex, "compression_settings", cs.TC_MASKS)
        _try_set(tex, "srgb", False)
        _try_set(tex, "lod_group", grp.TEXTUREGROUP_WORLD)
        _try_set(tex, "compression_no_alpha", True)
    else:
        raise ValueError("unknown texture kind: " + str(kind))

    # Hard requirements for the 4 GB target: no virtual textures, stream from disk, built-in mips.
    _try_set(tex, ["virtual_texture_streaming"], False)
    _try_set(tex, ["never_stream"], False)
    _try_set(tex, "mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP)
    try:
        tex.post_edit_change()
    except Exception:
        pass
    if not eal.save_loaded_asset(tex, False):
        raise RuntimeError("failed to save texture " + asset_path)

    readback = {
        "srgb": bool(_try_get(tex, "srgb", False)),
        "compression_settings": str(_try_get(tex, "compression_settings", "")),
        "lod_group": str(_try_get(tex, "lod_group", "")),
        "virtual_texture_streaming": bool(_try_get(tex, "virtual_texture_streaming", False)),
        "flip_green_channel": bool(_try_get(tex, "flip_green_channel", False)),
    }
    if kind == "D" and not readback["srgb"]:
        raise RuntimeError("texture %s did not keep sRGB=True" % asset_path)
    if kind in ("N", "R") and readback["srgb"]:
        raise RuntimeError("linear texture %s unexpectedly has sRGB=True" % asset_path)
    if readback["virtual_texture_streaming"]:
        raise RuntimeError("texture %s still has VirtualTextureStreaming=True" % asset_path)
    log("texture %s created=%s kind=%s size=%d readback=%s" % (asset_path, created, kind, expected, readback))
    return tex, created, readback


def import_gltf_via_interchange(asset_tools, eal, src_path, asset_name):
    task = unreal.AssetImportTask()
    task.filename = str(src_path)
    task.destination_path = MESH_DIR
    task.destination_name = asset_name
    task.replace_existing = False
    _try_set(task, "replace_existing_settings", False)
    task.automated = True
    task.save = True
    _try_set(task, ["async_", "bAsync"], False)
    task.factory = None

    used_override = False
    if not eal.does_directory_exist(MESH_DIR):
        eal.make_directory(MESH_DIR)
    # Interchange override is mandatory for this pass: fail loudly if any critical option cannot
    # be set (silently falling back to project defaults would enable Nanite and auto-collision).
    pipeline = unreal.InterchangeGenericAssetsPipeline()
    ok, name = _try_set(pipeline, ["use_source_name_for_asset"], False)
    if not ok:
        raise RuntimeError("Interchange use_source_name_for_asset failed: " + name)
    ok, name = _try_set(pipeline, ["asset_name"], asset_name)
    if not ok:
        raise RuntimeError("Interchange asset_name failed: " + name)
    mesh_pipe = _try_get(pipeline, ["mesh_pipeline"])
    if mesh_pipe is None:
        raise RuntimeError("Interchange mesh_pipeline unavailable")
    for names, value, label in (
        (["import_static_meshes"], True, "import_static_meshes"),
        (["build_nanite"], False, "build_nanite"),
        (["collision", "bCollision", "import_collisions"], False, "collision"),
    ):
        ok, name = _try_set(mesh_pipe, names, value)
        if not ok:
            raise RuntimeError("Interchange mesh_pipeline.%s failed: %s" % (label, name))
    mat_pipe = _try_get(pipeline, ["material_pipeline"])
    if mat_pipe is None:
        raise RuntimeError("Interchange material_pipeline unavailable")
    ok, name = _try_set(mat_pipe, ["import_materials", "bImportMaterials"], False)
    if not ok:
        raise RuntimeError("Interchange material_pipeline.import_materials failed: " + name)
    _try_set(mat_pipe, ["create_new_materials"], False)  # irrelevant once import_materials=False
    override = unreal.InterchangePipelineStackOverride()
    add_fn = getattr(override, "add_pipeline", None) or getattr(override, "AddPipeline", None)
    if add_fn is None:
        raise RuntimeError("InterchangePipelineStackOverride.add_pipeline unavailable")
    add_fn(pipeline)
    task.options = override
    used_override = True

    asset_tools.import_asset_tasks([task])
    asset_path = MESH_DIR + "/" + asset_name
    if not eal.does_asset_exist(asset_path):
        # Fallback: locate the imported StaticMesh through the task and rename it to our owned path.
        candidates = []
        try:
            candidates.extend([str(p) for p in task.get_editor_property("imported_object_paths")])
        except Exception:
            pass
        try:
            for obj in (task.get_objects() or []):
                try:
                    candidates.append(obj.get_path_name())
                except Exception:
                    pass
        except Exception:
            pass
        for cand in candidates:
            src_obj_path = cand.split(".")[0]
            if not eal.does_asset_exist(src_obj_path):
                continue
            obj = eal.load_asset(src_obj_path)
            if isinstance(obj, unreal.StaticMesh):
                if src_obj_path != asset_path:
                    if not eal.rename_asset(src_obj_path, asset_path):
                        raise RuntimeError("failed to rename imported mesh %s -> %s" % (src_obj_path, asset_path))
                break
    if not eal.does_asset_exist(asset_path):
        raise RuntimeError("mesh import produced no StaticMesh at %s (source=%s candidates=%s)" % (
            asset_path, src_path, candidates))
    mesh = eal.load_asset(asset_path)
    if mesh is None or not isinstance(mesh, unreal.StaticMesh):
        raise RuntimeError("imported mesh missing or wrong class: " + asset_path)
    try:
        if task.get_objects():
            pass
    except Exception:
        pass
    if not eal.save_loaded_asset(mesh, False):
        raise RuntimeError("failed to save mesh " + asset_path)
    return mesh, used_override


def mesh_info(mesh):
    info = {}
    for key, fn in (("triangles_lod0", lambda: int(mesh.get_num_triangles(0))),
                    ("vertices_lod0", lambda: int(mesh.get_num_vertices(0)))):
        try:
            info[key] = fn()
        except Exception:
            pass
    try:
        b = mesh.get_bounds()
        ext = getattr(b, "box_extent", None) or getattr(b, "BoxExtent", None)
        orig = getattr(b, "origin", None) or getattr(b, "Origin", None)
        if ext is not None:
            info["box_extent_cm"] = [round(float(ext.x), 3), round(float(ext.y), 3), round(float(ext.z), 3)]
        if orig is not None:
            info["origin_cm"] = [round(float(orig.x), 3), round(float(orig.y), 3), round(float(orig.z), 3)]
    except Exception:
        pass
    return info


def ensure_mesh(asset_tools, eal, stage, filename, asset_name, expected_tris):
    asset_path = MESH_DIR + "/" + asset_name
    src = stage / "SourceAssets" / "Meshes" / filename
    created = False
    used_override = False
    if eal.does_asset_exist(asset_path) and not REIMPORT_EXISTING_MESHES:
        mesh = eal.load_asset(asset_path)
        if mesh is None or not isinstance(mesh, unreal.StaticMesh):
            raise RuntimeError("owned mesh path exists but is not a StaticMesh: " + asset_path)
    else:
        if eal.does_asset_exist(asset_path):
            # Only replace our own asset path (verified class first); never touch other folders.
            old = eal.load_asset(asset_path)
            if old is None or not isinstance(old, unreal.StaticMesh):
                raise RuntimeError("refusing to replace non-StaticMesh at " + asset_path)
        mesh, used_override = import_gltf_via_interchange(asset_tools, eal, src, asset_name)
        created = True
    info = mesh_info(mesh)
    tris = info.get("triangles_lod0")
    if tris is not None and abs(int(tris) - int(expected_tris)) > max(4, int(expected_tris) * 0.02):
        raise RuntimeError("mesh %s triangle count %s differs from expected %s" % (asset_path, tris, expected_tris))
    log("mesh %s created=%s override_pipeline=%s info=%s" % (asset_path, created, used_override, info))
    return mesh, created, info


class Graph:
    """Same MaterialEditingLibrary node helper pattern proven in project Stage scripts."""

    def __init__(self, mat):
        self.mel = unreal.MaterialEditingLibrary
        self.mat = mat
        self.row = 0

    def new(self, cls, col, **props):
        expr = self.mel.create_material_expression(self.mat, cls, -2600 + int(col) * 260, -900 + self.row * 140)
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
        last_exc = None
        for out in src_outputs:
            try:
                if self.mel.connect_material_expressions(src, out, dst, pin):
                    return True
            except Exception as exc:
                last_exc = exc
        raise RuntimeError("connect failed %s%s -> %s[%s] err=%s" % (type(src).__name__, src_outputs, type(dst).__name__, pin, last_exc))

    def prop(self, src, prop, src_outputs=("",)):
        last_exc = None
        for out in src_outputs:
            try:
                if self.mel.connect_material_property(src, out, prop):
                    return True
            except Exception as exc:
                last_exc = exc
        raise RuntimeError("property connect failed %s%s -> %s err=%s" % (type(src).__name__, src_outputs, prop, last_exc))

    def scalar(self, name, default, col=1):
        return self.new(unreal.MaterialExpressionScalarParameter, col, parameter_name=name,
                        default_value=float(default), group="OpeningArt")

    def vector(self, name, rgb, col=1):
        return self.new(unreal.MaterialExpressionVectorParameter, col, parameter_name=name,
                        default_value=unreal.LinearColor(float(rgb[0]), float(rgb[1]), float(rgb[2]), 1.0),
                        group="OpeningArt")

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

    def sub(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionSubtract, col)
        self.link(a, n, ("A",), out_a)
        self.link(b, n, ("B",), out_b)
        return n

    def div(self, a, b, col, out_a=("",), out_b=("",)):
        n = self.new(unreal.MaterialExpressionDivide, col)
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
        self.link(a, n, ("VectorInput", "V", ""), out_a)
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


def build_parent_material(asset_tools, eal, name, two_sided, default_textures):
    path = MAT_DIR + "/" + name
    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(path):
        mat = eal.load_asset(path)
        if mat is None or not isinstance(mat, unreal.Material):
            raise RuntimeError("owned material path exists but is not a Material: " + path)
        tex_params = sorted(str(n) for n in mel.get_texture_parameter_names(mat))
        scalar_params = sorted(str(n) for n in mel.get_scalar_parameter_names(mat))
        vector_params = sorted(str(n) for n in mel.get_vector_parameter_names(mat))
        missing = [p for p in ("Tex_D", "Tex_N", "Tex_R") if p not in tex_params]
        missing += [p for p in _PARENT_MAT_DEFAULTS if p not in scalar_params]
        missing += [p for p in ("Tint",) if p not in vector_params]
        if missing:
            raise RuntimeError("existing material %s missing params %s; delete only this owned asset and rerun" % (path, missing))
        log("reuse parent material %s tex_params=%s scalar=%s vector=%s" % (path, tex_params, scalar_params, vector_params))
        return mat, {"status": "reused_existing", "texture_params": tex_params,
                     "scalar_params": scalar_params, "vector_params": vector_params}

    if not eal.does_directory_exist(MAT_DIR):
        eal.make_directory(MAT_DIR)
    mat = asset_tools.create_asset(name, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset failed: " + path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", bool(two_sided))
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    _try_set(mat, "material_domain", unreal.MaterialDomain.MD_SURFACE)
    _try_set(mat, "used_with_instanced_static_meshes", True)

    g = Graph(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType
    tc = g.new(unreal.MaterialExpressionTextureCoordinate, 0, coordinate_index=0, u_tiling=1.0, v_tiling=1.0)
    uv_scale = g.scalar("UVScale", _PARENT_MAT_DEFAULTS["UVScale"], 1)
    uv = g.mul(tc, uv_scale, 2, out_a=("",), out_b=("",))

    sampler = {"D": CS.SAMPLERTYPE_COLOR, "N": CS.SAMPLERTYPE_NORMAL, "R": CS.SAMPLERTYPE_MASKS}
    tn = {}
    for i, key in enumerate(("D", "N", "R")):
        node = g.new(unreal.MaterialExpressionTextureSampleParameter2D, 3 + i,
                     parameter_name="Tex_" + key, texture=default_textures[key], sampler_type=sampler[key],
                     group="OpeningArt")
        g.link(uv, node, ("UVs", "UV", "Coordinates", ""))
        tn[key] = node

    # BaseColor = saturate(D.rgb * Tint * Brightness)
    tint = g.vector("Tint", (1.0, 1.0, 1.0), 5)
    tinted = g.mul(tn["D"], tint, 6, out_a=("RGB",), out_b=("RGB", ""))
    bright = g.scalar("Brightness", _PARENT_MAT_DEFAULTS["Brightness"], 6)
    lit = g.mul(tinted, bright, 7)
    base = g.saturate(lit, 8)
    g.prop(base, MP.MP_BASE_COLOR, ("", "RGB"))

    # Normal: normalize -> scale XY by NormalStrength -> append Z -> normalize
    n_unit = g.normalize(tn["N"], 9, out_a=("RGB",))
    n_xy = g.mask(n_unit, True, True, False, 10)
    n_z = g.mask(n_unit, False, False, True, 10)
    nstr = g.scalar("NormalStrength", _PARENT_MAT_DEFAULTS["NormalStrength"], 10)
    n_xy_s = g.mul(n_xy, nstr, 11)
    n_vec = g.append(n_xy_s, n_z, 12, out_a=("",), out_b=("",))
    n_final = g.normalize(n_vec, 13)
    g.prop(n_final, MP.MP_NORMAL, ("",))

    # Roughness = clamp(R.r * RoughnessScale, 0.28, 0.98), Specular scalar param
    r_raw = g.mask(tn["R"], True, False, False, 14, out_a=("R",))
    rscale = g.scalar("RoughnessScale", _PARENT_MAT_DEFAULTS["RoughnessScale"], 14)
    r_s = g.mul(r_raw, rscale, 15)
    r_lo = g.max(r_s, g.new(unreal.MaterialExpressionConstant, 15, r=0.28), 16)
    r_hi = g.min(r_lo, g.new(unreal.MaterialExpressionConstant, 16, r=0.98), 17)
    g.prop(r_hi, MP.MP_ROUGHNESS, ("",))
    spec = g.scalar("Specular", _PARENT_MAT_DEFAULTS["Specular"], 17)
    g.prop(spec, MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    if not eal.save_loaded_asset(mat, False):
        raise RuntimeError("save failed: " + path)
    tex_params = sorted(str(n) for n in mel.get_texture_parameter_names(mat))
    scalar_params = sorted(str(n) for n in mel.get_scalar_parameter_names(mat))
    vector_params = sorted(str(n) for n in mel.get_vector_parameter_names(mat))
    log("built parent material %s two_sided=%s nodes=%d tex=%s scalar=%s vector=%s" % (
        path, two_sided, g.row, tex_params, scalar_params, vector_params))
    return mat, {
        "status": "created", "two_sided": bool(two_sided), "nodes": g.row,
        "texture_params": tex_params, "scalar_params": scalar_params, "vector_params": vector_params,
    }


_TRIM_SCALAR_DEFAULTS = {"UVScale": 1.0, "Brightness": 1.0, "RoughnessScale": 1.0, "Specular": 0.30}


def build_trim_material(asset_tools, eal, default_textures):
    """Triplanar D/R wood material for procedural trim/door boxes (no normal map).

    Uses (WorldPosition - ObjectPositionWS) and |VertexNormalWS|^4 weights so the wood
    grain keeps isotropic world-scale texel density across the thin frame columns,
    door planks and shelves without atlas-stretching the whole crate photo per face.
    """
    path = MAT_DIR + "/M_OpeningArt_Trim"
    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(path):
        mat = eal.load_asset(path)
        if mat is None or not isinstance(mat, unreal.Material):
            raise RuntimeError("owned material path exists but is not a Material: " + path)
        sp = sorted(str(n) for n in mel.get_scalar_parameter_names(mat))
        vp = sorted(str(n) for n in mel.get_vector_parameter_names(mat))
        missing = [p for p in _TRIM_SCALAR_DEFAULTS if p not in sp] + [p for p in ("Tint",) if p not in vp]
        if missing:
            raise RuntimeError("existing material %s missing params %s; delete only this owned asset and rerun" % (path, missing))
        log("reuse trim material %s scalar=%s vector=%s" % (path, sp, vp))
        return mat, {"status": "reused_existing", "scalar_params": sp, "vector_params": vp}

    if not eal.does_directory_exist(MAT_DIR):
        eal.make_directory(MAT_DIR)
    mat = asset_tools.create_asset("M_OpeningArt_Trim", MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    if mat is None:
        raise RuntimeError("create_asset failed: " + path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    mat.set_editor_property("two_sided", False)
    mat.set_editor_property("tangent_space_normal", True)
    _try_set(mat, "shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    _try_set(mat, "material_domain", unreal.MaterialDomain.MD_SURFACE)
    _try_set(mat, "used_with_instanced_static_meshes", True)

    g = Graph(mat)
    MP = unreal.MaterialProperty
    CS = unreal.MaterialSamplerType

    wp = g.new(unreal.MaterialExpressionWorldPosition, 0)
    op = g.new(unreal.MaterialExpressionObjectPositionWS, 0)
    rel = g.sub(wp, op, 1)
    uv_scale = g.scalar("UVScale", _TRIM_SCALAR_DEFAULTS["UVScale"], 1)
    cm_to_m = g.new(unreal.MaterialExpressionConstant, 1, r=0.01)
    tiles_per_cm = g.mul(uv_scale, cm_to_m, 2)
    p = g.mul(rel, tiles_per_cm, 3)
    px = g.mask(p, True, False, False, 4)
    py = g.mask(p, False, True, False, 4)
    pz = g.mask(p, False, False, True, 4)
    uv_x = g.append(py, pz, 5)
    uv_y = g.append(px, pz, 5)
    uv_z = g.append(px, py, 5)

    tex_d = default_textures["D"]
    tex_r = default_textures["R"]
    d_s = {}
    r_s = {}
    for key, uv in (("x", uv_x), ("y", uv_y), ("z", uv_z)):
        dn = g.new(unreal.MaterialExpressionTextureSample, 6, texture=tex_d, sampler_type=CS.SAMPLERTYPE_COLOR)
        g.link(uv, dn, ("UVs", "UV", "Coordinates", ""))
        d_s[key] = dn
        rn = g.new(unreal.MaterialExpressionTextureSample, 7, texture=tex_r, sampler_type=CS.SAMPLERTYPE_MASKS)
        g.link(uv, rn, ("UVs", "UV", "Coordinates", ""))
        r_s[key] = rn

    vn = g.new(unreal.MaterialExpressionVertexNormalWS, 8)
    an = g.new(unreal.MaterialExpressionAbs, 8)
    g.link(vn, an, ("", "Input", "VectorInput"))
    w2 = g.mul(an, an, 9)
    w4 = g.mul(w2, w2, 10)
    wx = g.mask(w4, True, False, False, 11)
    wy = g.mask(w4, False, True, False, 11)
    wz = g.mask(w4, False, False, True, 11)
    wsum = g.add(g.add(wx, wy, 12), wz, 13)
    one = g.new(unreal.MaterialExpressionConstant, 13, r=1.0)
    inv = g.div(one, wsum, 14)
    nwx = g.mul(wx, inv, 15)
    nwy = g.mul(wy, inv, 15)
    nwz = g.mul(wz, inv, 15)

    dx, dy, dz = d_s["x"], d_s["y"], d_s["z"]
    d_blend = g.add(
        g.add(g.mul(dx, nwx, 16, out_a=("RGB",), out_b=("",)),
              g.mul(dy, nwy, 16, out_a=("RGB",), out_b=("",)), 17),
        g.mul(dz, nwz, 17, out_a=("RGB",), out_b=("",)), 18)
    tint = g.vector("Tint", (1.0, 1.0, 1.0), 19)
    bright = g.scalar("Brightness", _TRIM_SCALAR_DEFAULTS["Brightness"], 19)
    base = g.saturate(g.mul(g.mul(d_blend, tint, 20), bright, 21), 22)
    g.prop(base, MP.MP_BASE_COLOR, ("", "RGB"))

    rx, ry, rz = r_s["x"], r_s["y"], r_s["z"]
    r_blend = g.add(
        g.add(g.mul(rx, nwx, 23, out_a=("R",), out_b=("",)),
              g.mul(ry, nwy, 23, out_a=("R",), out_b=("",)), 24),
        g.mul(rz, nwz, 24, out_a=("R",), out_b=("",)), 25)
    rscale = g.scalar("RoughnessScale", _TRIM_SCALAR_DEFAULTS["RoughnessScale"], 25)
    r_s2 = g.mul(r_blend, rscale, 26)
    r_lo = g.max(r_s2, g.new(unreal.MaterialExpressionConstant, 26, r=0.28), 27)
    r_hi = g.min(r_lo, g.new(unreal.MaterialExpressionConstant, 27, r=0.98), 28)
    g.prop(r_hi, MP.MP_ROUGHNESS, ("",))
    spec = g.scalar("Specular", _TRIM_SCALAR_DEFAULTS["Specular"], 28)
    g.prop(spec, MP.MP_SPECULAR, ("",))

    mel.layout_material_expressions(mat)
    mel.recompile_material(mat)
    try:
        mat.post_edit_change()
    except Exception:
        pass
    if not eal.save_loaded_asset(mat, False):
        raise RuntimeError("save failed: " + path)
    scalar_params = sorted(str(n) for n in mel.get_scalar_parameter_names(mat))
    vector_params = sorted(str(n) for n in mel.get_vector_parameter_names(mat))
    log("built trim material %s nodes=%d scalar=%s vector=%s" % (path, g.row, scalar_params, vector_params))
    return mat, {"status": "created", "nodes": g.row, "scalar_params": scalar_params, "vector_params": vector_params}


def ensure_material_instance(asset_tools, eal, spec, parent, textures):
    mel = unreal.MaterialEditingLibrary
    path = MAT_DIR + "/" + spec["name"]
    pkg = MAT_DIR
    name = spec["name"]
    parent_path = parent.get_path_name().split(".")[0]
    updated = False
    if eal.does_asset_exist(path):
        mi = eal.load_asset(path)
        if mi is None or not isinstance(mi, unreal.MaterialInstanceConstant):
            raise RuntimeError("owned MI path exists but is not a MaterialInstanceConstant: " + path)
        cur_parent = _try_get(mi, "parent")
        cur_parent_path = cur_parent.get_path_name().split(".")[0] if cur_parent else ""
        if cur_parent_path != parent_path:
            # Owned OpeningArt MI path: reparent it to the expected OpeningArt parent (idempotent recovery).
            log_warn("MI %s parent %s -> %s (owned OpeningArt path, updating parent)" % (path, cur_parent_path, parent_path))
            mel.set_material_instance_parent(mi, parent)
        updated = True
    else:
        if not eal.does_directory_exist(pkg):
            eal.make_directory(pkg)
        mi = asset_tools.create_asset(name, pkg, unreal.MaterialInstanceConstant,
                                      unreal.MaterialInstanceConstantFactoryNew())
        if mi is None:
            raise RuntimeError("create_asset failed: " + path)
        mel.set_material_instance_parent(mi, parent)

    for key, tex in textures.items():
        if not mel.set_material_instance_texture_parameter_value(mi, FName("Tex_" + key), tex):
            raise RuntimeError("set texture param Tex_%s failed on %s" % (key, path))
    for k, v in spec["scalars"].items():
        if not mel.set_material_instance_scalar_parameter_value(mi, FName(k), float(v)):
            raise RuntimeError("set scalar param %s failed on %s" % (k, path))
    for k, v in spec["vectors"].items():
        if not mel.set_material_instance_vector_parameter_value(mi, FName(k), unreal.LinearColor(float(v[0]), float(v[1]), float(v[2]), 1.0)):
            raise RuntimeError("set vector param %s failed on %s" % (k, path))
    mel.update_material_instance(mi)
    if not eal.save_loaded_asset(mi, False):
        raise RuntimeError("save failed: " + path)
    log("MI %s updated=%s parent=%s" % (path, updated, parent_path))
    return mi, "updated_own_mi" if updated else "created"


def main():
    out = {"status": "failed", "start_time": time.strftime("%Y-%m-%d %H:%M:%S"), "steps": {}}
    stage = None
    try:
        stage = find_stage_dir()
        out["project_dir"] = str(pathlib.Path(unreal.Paths.project_dir()).resolve())
        out["stage_dir"] = str(stage)
        try:
            out["engine_version"] = str(unreal.SystemLibrary.get_engine_version())
        except Exception:
            out["engine_version"] = "unknown"

        tex_pre, mesh_pre = preflight(stage)
        out["preflight"] = {"textures": len(tex_pre), "meshes": len(mesh_pre),
                            "texture_bytes": sum(x["bytes"] for x in tex_pre),
                            "mesh_bytes": sum(x["bytes"] for x in mesh_pre)}
        log("preflight OK textures=%d meshes=%d" % (len(tex_pre), len(mesh_pre)))

        eal = unreal.EditorAssetLibrary
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

        tex_objs = {}
        tex_report = []
        for asset_name, fn, kind, expected in TEXTURES:
            tex, created, rb = ensure_texture(asset_tools, eal, stage, fn, asset_name, kind, expected)
            tex_objs[asset_name] = tex
            tex_report.append({"asset": TEX_DIR + "/" + asset_name, "created": created, "kind": kind,
                               "expected_size": expected, "readback": rb})
        out["steps"]["textures"] = tex_report

        mesh_objs = {}
        mesh_report = []
        for asset_name, fn, expected_tris in MESHES:
            mesh, created, info = ensure_mesh(asset_tools, eal, stage, fn, asset_name, expected_tris)
            mesh_objs[asset_name] = mesh
            mesh_report.append({"asset": MESH_DIR + "/" + asset_name, "created": created,
                                "expected_tris": expected_tris, "info": info})
        out["steps"]["meshes"] = mesh_report

        crate_d = tex_objs["T_OpeningArt_Crate_D"]
        crate_n = tex_objs["T_OpeningArt_Crate_N"]
        crate_r = tex_objs["T_OpeningArt_Crate_R"]
        uv_mat, uv_info = build_parent_material(asset_tools, eal, "M_OpeningArt_UV", False,
            {"D": crate_d, "N": crate_n, "R": crate_r})
        fol_mat, fol_info = build_parent_material(asset_tools, eal, "M_OpeningArt_Foliage", True,
            {"D": tex_objs["T_OpeningArt_Grass_D"], "N": tex_objs["T_OpeningArt_Grass_N"], "R": tex_objs["T_OpeningArt_Grass_R"]})
        trim_mat, trim_info = build_trim_material(asset_tools, eal, {"D": crate_d, "R": crate_r})
        out["steps"]["parent_materials"] = {
            "M_OpeningArt_UV": uv_info, "M_OpeningArt_Foliage": fol_info, "M_OpeningArt_Trim": trim_info,
        }

        parent_map = {
            "M_OpeningArt_UV": uv_mat,
            "M_OpeningArt_Foliage": fol_mat,
            "M_OpeningArt_Trim": trim_mat,
        }
        mi_report = []
        for spec in MI_SPECS:
            parent = parent_map[spec["parent"]]
            tex_map = {k: tex_objs[name] for k, name in spec["tex"].items()}
            mi, status = ensure_material_instance(asset_tools, eal, spec, parent, tex_map)
            mi_report.append({"asset": MAT_DIR + "/" + spec["name"], "status": status, "parent": spec["parent"]})
        out["steps"]["material_instances"] = mi_report

        out["status"] = "ok"
        out["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        (stage / "import_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
        log("SUCCESS textures=%d meshes=%d parents=3 mis=%d report=%s" % (
            len(tex_report), len(mesh_report), len(mi_report), str(stage / "import_report.json")))
    except Exception as exc:
        out["error"] = str(exc)
        out["traceback"] = traceback.format_exc()
        log_warn("FAILED %s\n%s" % (exc, out["traceback"]))
        if stage is not None:
            try:
                out["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                (stage / "import_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
            except Exception:
                pass


def FName(s):
    return unreal.Name(str(s)) if hasattr(unreal, "Name") else str(s)


main()
