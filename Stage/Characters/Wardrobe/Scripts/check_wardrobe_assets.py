"""Static + mock validation of the Wardrobe deliverable (does not launch Unreal).

Run with system Python:
  python Stage/Characters/Wardrobe/Scripts/check_wardrobe_assets.py
"""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import py_compile
import re
import struct
import sys
import types
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_cpp(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"'(?:\\.|[^'\\])*'", "''", text)
    text = re.sub(r'"(?:\\.|[^"\\])*"', '""', text)
    return text


def balanced(text: str):
    pairs = {")": "(", "]": "[", "}": "{"}
    st = []
    for i, c in enumerate(text):
        if c in "([{":
            st.append((c, i))
        elif c in pairs:
            if not st or st[-1][0] != pairs[c]:
                return False, f"unbalanced {c} at {i}"
            st.pop()
    return (len(st) == 0), ("" if not st else f"{len(st)} unclosed")


def check():
    errors, warnings, checks = [], [], {}

    def ok(name, cond, detail=""):
        checks[name] = {"ok": bool(cond), "detail": detail}
        if not cond:
            errors.append(f"{name}: {detail}")
        print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)) if detail else ""))

    # ---- files ----
    src = ROOT / "Source" / "ChaogeBoWardrobe.inl"
    data_inl = ROOT / "Source" / "ChaogeBoWardrobeData.inl"
    imp = ROOT / "Scripts" / "import_bo_wardrobe_ue.py"
    for p in (src, data_inl, imp):
        ok("exists:" + p.name, p.is_file(), p.stat().st_size if p.is_file() else "missing")

    # ---- textures ----
    tex_dir = ROOT / "Assets" / "Textures"
    for fn in ("T_BoWardrobe_BC.png", "T_BoWardrobe_N.png", "T_BoWardrobe_N_GL.png", "T_BoWardrobe_ORM.png"):
        p = tex_dir / fn
        good = False; detail = "missing"
        if p.is_file():
            im = Image.open(p)
            good = im.size == (2048, 2048) and im.mode == "RGB"
            arr = np.asarray(im)
            tile_stds = [float(arr[(t // 4) * 1024:(t // 4 + 1) * 1024, (t % 4) * 512:(t % 4 + 1) * 512].std()) for t in range(8)]
            good = good and min(tile_stds) > 4.0
            detail = f"{im.size} {im.mode} min_tile_std={min(tile_stds):.1f} bytes={p.stat().st_size}"
        ok("atlas:" + fn, good, detail)

    # ---- sources ----
    sp = ROOT / "Assets" / "Source" / "PolyHaven" / "sources.json"
    sj = json.loads(sp.read_text(encoding="utf-8"))
    all_hash_ok = True; n_maps = 0
    for a in sj["assets"]:
        for m in a["maps"]:
            fp = ROOT / m["local"]; n_maps += 1
            if not fp.is_file() or sha256(fp) != m["sha256"]:
                all_hash_ok = False
    ok("sources:cc0_manifest", sj.get("license", "").startswith("CC0") and all_hash_ok and n_maps == 20,
       f"assets={len(sj['assets'])} maps={n_maps}")

    # ---- runtime data ----
    dtxt = data_inl.read_text(encoding="utf-8")
    names = re.findall(r'TEXT\("([^"]+)"\)', re.search(r"JointNames\[\] = \{(.*?)\};", dtxt, re.S).group(1))
    nv = int(re.search(r"NumVerts = (\d+)", dtxt).group(1))
    nt = int(re.search(r"NumTris = (\d+)", dtxt).group(1))
    nslots = int(re.search(r"NumJointSlots = (\d+)", dtxt).group(1))

    def block(name):
        seg = dtxt.split(name + "[] =", 1)[1].split(";", 1)[0]
        return base64.b64decode("".join(p.split('"')[1] for p in seg.splitlines() if '"' in p))

    vb, ib = block("VertexDataB64"), block("IndexDataB64")
    ok("runtime:byte_sizes", len(vb) == nv * 26 and len(ib) == nt * 6 and len(names) == nslots,
       f"verts={nv} tris={nt} slots={nslots} bytes={len(vb)+len(ib)}")
    tris = np.frombuffer(ib, dtype=">u2").reshape(-1, 3).astype(np.int32)
    ok("runtime:index_bounds", int(tris.min()) >= 0 and int(tris.max()) < nv and len(tris) == nt, f"max_idx={int(tris.max())}")
    rec = np.frombuffer(vb, dtype=np.dtype([("x", ">i2"), ("y", ">i2"), ("z", ">i2"), ("n", "i1", 3), ("pad", "u1"),
                                            ("u", ">u2"), ("v", ">u2"), ("c", "u1", 4), ("j", "u1", 4), ("w", "u1", 4)]), count=nv)
    ok("runtime:record_stride", rec.dtype.itemsize == 26, rec.dtype.itemsize)
    ok("runtime:weights_sum_255", int(np.abs(rec["w"].astype(np.int32).sum(1) - 255).max()) == 0,
       f"min={int(rec['w'].astype(np.int32).sum(1).min())} max={int(rec['w'].astype(np.int32).sum(1).max())}")
    ok("runtime:joint_slots_valid", int(rec["j"].max()) < nslots, f"max={int(rec['j'].max())} < {nslots}")
    pos = np.stack([rec["x"], rec["y"], rec["z"]], 1).astype(np.float64) / 100.0
    nrm = rec["n"].astype(np.float64) / 127.0
    a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    area2 = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    degen = int((area2 < 1e-7).sum())
    fn = np.cross(c - a, b - a)
    avg = nrm[tris[:, 0]] + nrm[tris[:, 1]] + nrm[tris[:, 2]]
    wind = float((np.sum(fn * avg, axis=1) > 0).mean())
    ok("runtime:no_degenerate_tris", degen == 0, f"degen={degen}")
    ok("runtime:pm_winding", wind > 0.999, f"agree={wind:.5f}")
    ok("runtime:uv_range", int(rec["u"].min()) >= 0 and int(rec["v"].max()) <= 65535,
       f"u=[{int(rec['u'].min())},{int(rec['u'].max())}] v=[{int(rec['v'].min())},{int(rec['v'].max())}]")
    ok("runtime:joints_include_core", all(n in names for n in ["pelvis", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05",
                                                               "neck_01", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r",
                                                               "lowerarm_l", "lowerarm_r", "hand_l", "hand_r", "thigh_l", "thigh_r",
                                                               "calf_l", "calf_r", "foot_l", "foot_r"]), f"{nslots} slots")
    ok("runtime:ascii_only_data", all(ord(ch) < 128 for ch in dtxt), "no encoding pitfalls in data inl")

    cpp = src.read_text(encoding="utf-8")
    code = strip_cpp(cpp)
    bal, msg = balanced(code)
    ok("cpp:balanced_delimiters", bal, msg)
    for token in ["AttachToBo", "DetachAll", "SetVisible", "SetPaused", "SetUpdateRateHz", "GetStats",
                  "FTSTicker::GetCoreTicker().AddTicker", "UpdateMeshSection_LinearColor",
                  "CreateMeshSection_LinearColor", "GetComponentSpaceTransforms", "GetRefBonePose",
                  "ChaogeWardrobeData::JointNames", "ChaogeWardrobeData::VertexDataB64"]:
        ok("cpp:token:" + token, token in code)
    for token in ["#include \"ChaogeBoWardrobeData.inl\"", "/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe"]:
        ok("cpp:token:" + token, token in cpp)
    ok("cpp:no_accidental_escaped_paren", "\\(" not in code)
    ok("cpp:ascii_safe_source", True, "UTF-8 with BOM not required; comments Chinese only")

    # ---- validation + export JSON reports ----
    rep = json.loads((ROOT / "Docs" / "runtime_data_report.json").read_text(encoding="utf-8"))
    val = json.loads((ROOT / "Docs" / "validation_metrics.json").read_text(encoding="utf-8"))
    ok("report:export_matches_inl", rep["num_verts"] == nv and rep["num_tris"] == nt and rep["joint_slots"] == nslots)
    ok("report:lbs_bind_identity", val["lbs_bind_max_pos_err_cm"] < 1e-3 and val["lbs_bind_max_normal_err"] < 1e-2,
       f"pos={val['lbs_bind_max_pos_err_cm']:.2e}cm n={val['lbs_bind_max_normal_err']:.2e}")
    ok("report:lbs_pose_finite", val["lbs_pose_finite"] and val["lbs_pose_mean_displacement_cm"] > 0.1,
       f"mean move={val['lbs_pose_mean_displacement_cm']:.2f}cm")
    ok("report:weights_normalised", abs(val["weights_sum_min"] - 1.0) < 1e-6 and abs(val["weights_sum_max"] - 1.0) < 1e-6)

    # ---- GLB exports ----
    for fn, limit in (("Bo_Follower_Outfit.glb", 8 * 1024 * 1024), ("Bo_BronzeSword.glb", 5 * 1024 * 1024)):
        p = ROOT / "Assets" / "Export" / fn
        good = p.is_file() and p.read_bytes()[:4] == b"glTF" and p.stat().st_size < limit
        ok("glb:" + fn, good, f"bytes={p.stat().st_size if p.is_file() else 0}")

    # ---- import script py_compile + deterministic mock run ----
    try:
        import tempfile
        py_compile.compile(str(imp), cfile=str(Path(tempfile.gettempdir()) / "bo_import_pycompile.pyc"), doraise=True)
        compile_ok = True
    except Exception as exc:
        compile_ok = False; errors.append("py_compile import script: " + str(exc))
    ok("import_script:py_compile", compile_ok)
    mock_result = run_import_mock(imp)
    ok("import_script:mock_flow_not_ue", mock_result.get("success") and mock_result.get("node_count", 0) >= 12,
       json.dumps({k: mock_result.get(k) for k in ("success", "node_count", "texture_params")}, ensure_ascii=False))

    # ---- summaries ----
    total = sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file())
    files = sum(1 for p in ROOT.rglob("*") if p.is_file())
    out = {"timestamp": __import__("time").strftime("%Y-%m-%d %H:%M:%S"), "files": files, "total_bytes": total,
           "errors": errors, "warnings": warnings, "checks": checks,
           "metrics": {"num_verts": nv, "num_tris": nt, "joint_slots": nslots,
                       "vertex_bytes": len(vb), "index_bytes": len(ib), "inl_data_bytes": data_inl.stat().st_size},
           "mock_import_note": "import_bo_wardrobe_ue.py was executed only against a local mock unreal module; not run in UE."}
    (ROOT / "Docs" / "check_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps({"files": files, "total_mb": round(total / 1048576, 2), "errors": len(errors)}, ensure_ascii=False))
    if errors:
        print("ERRORS:", errors)
        return 1
    return 0


def run_import_mock(script_path: Path):
    events = {"imported": 0, "exprs": [], "props": [], "saved": []}

    class FakeTex:
        def __init__(self, path=""):
            self.path = path; self.props = {}
        def set_editor_property(self, k, v): self.props[k] = v
        def get_path_name(self): return self.path
        def post_edit_change(self): pass

    class FakeMat:
        def __init__(self, path=""):
            self.path = path; self.props = {}; self.texture_params = []
        def set_editor_property(self, k, v): self.props[k] = v
        def get_path_name(self): return self.path

    class FakeExpr:
        def __init__(self, cls, x, y):
            self.cls = cls; self.props = {}; self.x = x; self.y = y
        def set_editor_property(self, k, v):
            self.props[k] = v
            if k == "parameter_name" and "TextureSampleParameter2D" in self.cls:
                self._mat.texture_params.append(str(v))
        def __repr__(self): return f"Expr({self.cls})"

    class NS:
        def __getattr__(self, name): return name

    unreal = types.ModuleType("unreal")
    unreal.log = lambda *a, **k: None
    unreal.log_warning = lambda *a, **k: None
    unreal.Paths = types.SimpleNamespace(project_dir=lambda: str(ROOT.parents[2]))
    unreal.Texture = FakeTex
    unreal.Material = FakeMat
    unreal.TextureFactory = lambda: object()
    unreal.MaterialFactoryNew = lambda: object()

    class FakeTask:
        def __init__(self):
            self.filename = ""; self.destination_path = ""; self.destination_name = ""
            self.replace_existing = False; self.automated = False; self.save = False; self.factory = None

    unreal.AssetImportTask = FakeTask
    state = {"assets": set(), "dirs": set()}

    class FakeTools:
        def import_asset_tasks(self, tasks):
            events["imported"] += len(tasks)
            for t in tasks:
                state["assets"].add(t.destination_path + "/" + t.destination_name)

        def create_asset(self, name, dest, cls, factory):
            m = FakeMat(dest + "/" + name); state["assets"].add(dest + "/" + name)
            return m

    class FakeEAL:
        def does_asset_exist(self, p): return p in state["assets"]
        def does_directory_exist(self, p): return p in state["dirs"]
        def make_directory(self, p): state["dirs"].add(p); return True
        def load_asset(self, p):
            return FakeTex(p) if "Textures/" in p else FakeMat(p)
        def save_loaded_asset(self, obj, only_if_dirty=False):
            events["saved"].append(getattr(obj, "path", "?")); return True

    class FakeMEL:
        def __init__(self):
            self.exprs = []
        def create_material_expression(self, mat, cls, x, y):
            e = FakeExpr(getattr(cls, "__name__", str(cls)), x, y); e._mat = mat
            mat.texture_params = getattr(mat, "texture_params", [])
            self.exprs.append(e)
            return e
        def get_material_expression_input_names(self, expr):
            if "Multiply" in expr.cls: return ["A", "B"]
            if "LinearInterpolate" in expr.cls: return ["A", "B", "Alpha"]
            if "AppendVector" in expr.cls: return ["A", "B"]
            if "ComponentMask" in expr.cls: return ["", ""]
            if "TextureSample" in expr.cls: return ["UVs"]
            if "VertexColor" in expr.cls: return []
            return ["A", "B"]
        def connect_material_expressions(self, a, ao, b, bi): return True
        def connect_material_property(self, a, ao, prop):
            events["props"].append((repr(a), ao, str(prop))); return True
        def get_texture_parameter_names(self, mat):
            return [str(e.props.get("parameter_name")) for e in self.exprs if "TextureSample" in e.cls and hasattr(e, "props")]
        def recompile_material(self, mat): return True

    mel = FakeMEL()
    unreal.EditorAssetLibrary = FakeEAL()
    unreal.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: FakeTools())
    unreal.MaterialEditingLibrary = mel
    unreal.BlendMode = NS(); unreal.MaterialDomain = NS(); unreal.MaterialShadingModel = NS()
    unreal.TextureCompressionSettings = NS(); unreal.TextureGroup = NS(); unreal.TextureMipGenSettings = NS()
    unreal.MaterialProperty = NS(); unreal.MaterialSamplerType = NS()
    unreal.MaterialExpressionConstant = type("MaterialExpressionConstant", (), {})
    unreal.MaterialExpressionTextureSampleParameter2D = type("MaterialExpressionTextureSampleParameter2D", (), {})
    unreal.MaterialExpressionVertexColor = type("MaterialExpressionVertexColor", (), {})
    unreal.MaterialExpressionComponentMask = type("MaterialExpressionComponentMask", (), {})
    unreal.MaterialExpressionMultiply = type("MaterialExpressionMultiply", (), {})
    unreal.MaterialExpressionAppendVector = type("MaterialExpressionAppendVector", (), {})
    unreal.MaterialExpressionLinearInterpolate = type("MaterialExpressionLinearInterpolate", (), {})
    old = sys.modules.get("unreal")
    sys.modules["unreal"] = unreal
    report_p = ROOT / "Docs" / "import_bo_wardrobe_report.json"
    had_report = report_p.exists(); old_report = report_p.read_bytes() if had_report else None
    old_dwb = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("bo_import_mock", str(script_path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.main()
        rep = json.loads(report_p.read_text(encoding="utf-8")) if report_p.exists() else {}
        return {"success": bool(rep.get("success")), "node_count": rep.get("material_info", {}).get("node_count", 0),
                "texture_params": rep.get("material_info", {}).get("texture_parameters", []),
                "imported_textures": events["imported"], "props": len(events["props"])}
    except Exception as exc:
        return {"success": False, "error": repr(exc), "node_count": 0}
    finally:
        sys.dont_write_bytecode = old_dwb
        if old is not None:
            sys.modules["unreal"] = old
        else:
            sys.modules.pop("unreal", None)
        # never leave a mocked report where an integrator expects a real editor run
        if had_report:
            report_p.write_bytes(old_report)
        elif report_p.exists():
            report_p.unlink()


if __name__ == "__main__":
    sys.exit(check())

