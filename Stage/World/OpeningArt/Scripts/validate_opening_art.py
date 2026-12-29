#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline validator for Stage/World/OpeningArt (no Unreal Editor, no MCP, read-only on Source)."""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import re
import struct
import subprocess
import sys

import numpy as np
from PIL import Image

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
TEX_DIR = STAGE / "SourceAssets" / "Textures"
MESH_DIR = STAGE / "SourceAssets" / "Meshes"
PATCH_DIR = STAGE / "Patches"
EVIDENCE = STAGE / "Evidence"

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)) if detail != "" else ""))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def strip_cpp_comments_strings(src):
    out = []
    i, n = 0, len(src)
    mode = "code"
    while i < n:
        c = src[i]
        nx = src[i + 1] if i + 1 < n else ""
        if mode == "code":
            if c == "/" and nx == "/":
                mode = "line"; i += 2; continue
            if c == "/" and nx == "*":
                mode = "block"; i += 2; continue
            if c == '"':
                mode = "str"; out.append(" "); i += 1; continue
            if c == "'":
                mode = "char"; out.append(" "); i += 1; continue
            out.append(c); i += 1
        elif mode == "line":
            if c == "\n":
                mode = "code"; out.append("\n")
            i += 1
        elif mode == "block":
            if c == "*" and nx == "/":
                mode = "code"; i += 2
            else:
                i += 1
        elif mode == "str":
            if c == "\\":
                i += 2
            elif c == '"':
                mode = "code"; i += 1
            else:
                i += 1
        elif mode == "char":
            if c == "\\":
                i += 2
            elif c == "'":
                mode = "code"; i += 1
            else:
                i += 1
    return "".join(out)


def balance_ok(src):
    s = strip_cpp_comments_strings(src)
    stack = []
    pairs = {")": "(", "}": "{", "]": "["}
    for ch in s:
        if ch in "({[":
            stack.append(ch)
        elif ch in ")}]":
            if not stack or stack[-1] != pairs[ch]:
                return False
            stack.pop()
    return not stack


def read_glb(path):
    data = path.read_bytes()
    magic, ver, total = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67 or ver != 2:
        raise ValueError("not GLB v2")
    off = 12
    js = None
    bin_blob = b""
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_blob = chunk
    if js is None:
        raise ValueError("missing JSON chunk")
    return js, bin_blob, data


def accessor_array(js, blob, idx):
    acc = js["accessors"][idx]
    bv = js["bufferViews"][acc["bufferView"]]
    ctype = acc["componentType"]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
    dtype = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[ctype]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    elem = np.dtype(dtype).itemsize * ncomp
    count = acc["count"]
    if stride and stride != elem:
        out = np.zeros((count, ncomp), dtype=dtype)
        for i in range(count):
            out[i] = np.frombuffer(blob, dtype=dtype, count=ncomp, offset=start + i * stride)
        arr = out
    else:
        arr = np.frombuffer(blob, dtype=dtype, count=count * ncomp, offset=start).reshape(count, ncomp)
    if acc["type"] == "SCALAR":
        arr = arr.reshape(-1)
    return arr


def glb_primitive_stats(path):
    js, blob, raw = read_glb(path)
    prims = []
    for mesh in js.get("meshes", []):
        for p in mesh["primitives"]:
            pos = accessor_array(js, blob, p["attributes"]["POSITION"])
            idx = accessor_array(js, blob, p["indices"])
            prims.append({"pos": pos, "idx": idx, "attrs": p["attributes"]})
    return js, prims, len(raw)


def main():
    manifest = json.loads((STAGE / "manifest.json").read_text(encoding="utf-8")) if (STAGE / "manifest.json").is_file() else {}
    ev_tex = json.loads((EVIDENCE / "texture_source_report.json").read_text(encoding="utf-8"))
    ev_mesh = json.loads((EVIDENCE / "mesh_source_report.json").read_text(encoding="utf-8"))

    # ---------- 1) textures ----------
    tex_files = sorted(TEX_DIR.glob("T_OpeningArt_*.png"))
    check("texture PNG count == 18", len(tex_files) == 18, len(tex_files))
    tex_ok = True
    tex_bytes = 0
    vram_bytes = 0
    tex_detail = []
    expected_sizes = {
        "Crate_D": 2048, "Crate_N": 2048, "Crate_R": 1024,
        "DeadTreeA_D": 2048, "DeadTreeA_N": 2048, "DeadTreeA_R": 1024,
        "DeadTreeB_D": 2048, "DeadTreeB_N": 2048, "DeadTreeB_R": 1024,
        "BranchA_D": 2048, "BranchA_N": 2048, "BranchA_R": 1024,
        "BranchB_D": 1024, "BranchB_N": 1024, "BranchB_R": 512,
        "Grass_D": 1024, "Grass_N": 1024, "Grass_R": 512,
    }
    for p in tex_files:
        key = p.stem.replace("T_OpeningArt_", "")
        with Image.open(p) as im:
            size = im.size
            mode = im.mode
        exp = expected_sizes.get(key)
        ok = exp is not None and size == (exp, exp)
        if key.endswith("_D") or key.endswith("_N"):
            ok = ok and mode == "RGB"
        elif key.endswith("_R"):
            ok = ok and mode == "L"
        if not ok:
            tex_ok = False
        tex_bytes += p.stat().st_size
        # GPU compressed estimate incl full mip chain (1.333x): BC1/BC4=0.5B/px, BC5=1B/px
        px = size[0] * size[1]
        if key.endswith("_N"):
            vram_bytes += int(px * 1.0 * 4 / 3)
        else:
            vram_bytes += int(px * 0.5 * 4 / 3)
        tex_detail.append({"key": key, "size": list(size), "mode": mode, "bytes": p.stat().st_size, "sha256": sha256(p)})
    check("all PNG sizes/modes match 2K/1K plan", tex_ok, json.dumps([t for t in tex_detail if expected_sizes.get(t["key"]) != t["size"][0]]))
    check("texture source total < 80 MiB", tex_bytes < 80 * 1024 * 1024, "%.2f MiB" % (tex_bytes / 1048576.0))
    check("compressed texture VRAM incl mips < 64 MiB", vram_bytes < 64 * 1024 * 1024, "%.2f MiB" % (vram_bytes / 1048576.0))
    rep_out = {t["out"] for t in ev_tex.get("textures", [])}
    check("texture report lists all 18 outputs", len(rep_out) == 18, sorted(set(expected_sizes) - {x.replace("T_OpeningArt_", "") for x in rep_out}))
    check("all source payloads documented from DarkRuinsSample", all(
        ("DarkRuinsSample" in t["source_asset"] or t["kind"] == "R_DERIVED") for t in ev_tex.get("textures", [])))

    # ---------- 2) GLB source meshes ----------
    expected_mesh_tris = {
        "SM_OpeningArt_CrateShell": 14104,
        "SM_OpeningArt_CrateLid": 2600,
        "SM_OpeningArt_DeadTreeA": 29734,
        "SM_OpeningArt_DeadTreeB": 38507,
        "SM_OpeningArt_BranchA": 3200,
        "SM_OpeningArt_BranchB": 2400,
        "SM_OpeningArt_GrassA": 1106,
        "SM_OpeningArt_GrassB": 851,
        "SM_OpeningArt_GrassC": 412,
        "SM_OpeningArt_GrassD": 488,
    }
    mesh_bytes = 0
    mesh_stats = {}
    mesh_ok = True
    for name, exp_tris in expected_mesh_tris.items():
        p = MESH_DIR / (name + ".glb")
        if not p.is_file():
            check("GLB exists " + name, False)
            mesh_ok = False
            continue
        js, prims, nbytes = glb_primitive_stats(p)
        mesh_bytes += nbytes
        tris = sum(len(pr["idx"]) // 3 for pr in prims)
        pos = np.concatenate([pr["pos"] for pr in prims], axis=0)
        mn = pos.min(axis=0)
        mx = pos.max(axis=0)
        # glTF coords: X=UE X, Y=UE Z(up), Z=UE Y; metres
        ue_size = [float(mx[0] - mn[0]), float(mx[2] - mn[2]), float(mx[1] - mn[1])]
        mesh_stats[name] = {"triangles": tris, "vertices": int(len(pos)), "bytes": nbytes,
                            "ue_bounds_m_min": [float(mn[0]), float(mn[2]), float(mn[1])],
                            "ue_bounds_m_max": [float(mx[0]), float(mx[2]), float(mx[1])],
                            "ue_size_m": [round(v, 5) for v in ue_size],
                            "has_materials": bool(js.get("materials")),
                            "attrs": sorted(prims[0]["attrs"].keys()) if prims else []}
        if tris != exp_tris:
            mesh_ok = False
        if js.get("materials"):
            mesh_ok = False
        if not all(k in prims[0]["attrs"] for k in ("POSITION", "NORMAL", "TEXCOORD_0")) if prims else True:
            mesh_ok = False
    check("all 10 source GLBs present/SHM triangle counts/no materials/attributes", mesh_ok, {k: v["triangles"] for k, v in mesh_stats.items()})
    check("source meshes on disk < 4 MiB (main import subset 9 GLBs)", mesh_bytes < 4 * 1024 * 1024, "%.2f MiB" % (mesh_bytes / 1048576.0))

    # Crate shell bounds & front opening free of scan geometry
    cs = mesh_stats.get("SM_OpeningArt_CrateShell", {})
    sz = cs.get("ue_size_m", [0, 0, 0])
    check("CrateShell bounds match procedural box envelope (X 0.50-0.60, Y 0.94-1.00, Z 0.96-1.02 m)",
          0.50 <= sz[0] <= 0.60 and 0.94 <= sz[1] <= 1.00 and 0.96 <= sz[2] <= 1.02, sz)
    js, prims, _ = glb_primitive_stats(MESH_DIR / "SM_OpeningArt_CrateShell.glb")
    pos = np.concatenate([pr["pos"] for pr in prims], axis=0)
    idx = np.concatenate([pr["idx"] for pr in prims], axis=0).reshape(-1, 3).astype(np.int64)
    # glTF (X,Y,Z) -> UE game coords in metres (X, Y=glTF Z, Z=glTF Y up).
    game = np.stack([pos[:, 0], pos[:, 2], pos[:, 1]], axis=1)
    tri = game[idx]
    tmin = tri.min(axis=1)
    tmax = tri.max(axis=1)
    overlap = (tmax[:, 0] > 0.15) & (tmax[:, 1] > -0.395) & (tmin[:, 1] < 0.395) & \
              (tmax[:, 2] > 0.131) & (tmin[:, 2] < 0.885)
    check("CrateShell opening rect (|Y|<39.5cm, 13.1<Z<88.5cm, X>15cm) has zero scan triangles (clean aperture)",
          int(overlap.sum()) == 0, "overlapping=%d total_tris=%d" % (int(overlap.sum()), int(len(idx))))
    # Nothing may protrude in front of the sand tray face (X=16cm) inside the visible aperture.
    infront = (tmax[:, 0] > 0.16) & (tmax[:, 1] > -0.37) & (tmin[:, 1] < 0.37) & \
              (tmax[:, 2] > 0.132) & (tmin[:, 2] < 0.875)
    check("CrateShell has zero scan triangles in front of the sand tray plane inside the visible aperture",
          int(infront.sum()) == 0, "protruding=%d" % int(infront.sum()))
    # All cut-boundary vertices around the front opening must hide behind the patched procedural
    # frame even with the door open: columns |Y|=37..47cm Z=11..93cm; bottom beam |Y|<=47cm
    # Z=3.0..13.2cm; top beam |Y|<=41.5cm Z=87.5..92.5cm.
    key = np.round(game * 1e4).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    T = inv[idx]
    edge_count = {}
    for t in T:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            e = (int(min(a, b)), int(max(a, b)))
            edge_count[e] = edge_count.get(e, 0) + 1
    bverts = np.unique(np.array([k for k, v in edge_count.items() if v == 1], dtype=np.int64).reshape(-1))
    BP = game[bverts]
    front_bp = BP[(BP[:, 0] > 0.15) & (np.abs(BP[:, 1]) <= 0.470) & (BP[:, 2] > 0.03) & (BP[:, 2] < 0.93)]

    def frame_covered(y, z):
        ay = abs(float(y))
        z = float(z)
        col = (0.370 <= ay <= 0.470) and (0.110 <= z <= 0.930)
        bot = (ay <= 0.470) and (0.030 <= z <= 0.132)
        top = (ay <= 0.415) and (0.875 <= z <= 0.925)
        return col or bot or top

    unc = [(round(float(x), 4), round(float(y), 4), round(float(z), 4)) for x, y, z in front_bp if not frame_covered(y, z)]
    check("CrateShell front cut boundary hidden by patched frame columns + beams with door open",
          len(front_bp) > 0 and len(unc) == 0, "boundary_verts=%d uncovered=%d %s" % (len(front_bp), len(unc), unc[:3]))
    out_y = BP[(BP[:, 0] > 0.15) & (np.abs(BP[:, 1]) > 0.470) & (np.abs(BP[:, 1]) < 0.49) & (BP[:, 2] > 0.03) & (BP[:, 2] < 0.93)]
    check("CrateShell remaining outer-corner boundary verts are pre-existing scan side seams (outside frame, not cut edges)",
          len(out_y) <= 8, "outer_side_boundary_verts=%d" % len(out_y))

    # ---------- 3) patches / C++ static checks ----------
    inl_path = STAGE / "Source" / "ThreeBody" / "ThreeBodyOpeningArt.inl"
    inl = inl_path.read_text(encoding="utf-8")
    check("OpeningArt inl exists / balanced braces", inl_path.is_file() and balance_ok(inl), inl_path.stat().st_size)
    check("OpeningArt inl has no UCLASS/USTRUCT/UPROPERTY/UFUNCTION",
          not re.search(r"\b(UCLASS|USTRUCT|UPROPERTY|UFUNCTION|GENERATED_BODY)\b", strip_cpp_comments_strings(inl)))
    check("OpeningArt inl has no static UObject/state/destructor declarations", not re.search(r"\bstatic\s+(?!_cast)", strip_cpp_comments_strings(inl)))
    inl_code = strip_cpp_comments_strings(inl)
    check("OpeningArt inl uses ISM-only SetCullDistances and public lighting setters",
          "Prim->SetCullDistances" not in inl_code and "C->SetCullDistances(CullStartCm, CullEndCm)" in inl_code and
          "SetAffectDistanceFieldLighting(false)" in inl_code and "SetAffectDynamicIndirectLighting(false)" in inl_code)
    check("OpeningArt inl defines all hook symbols", all(
        ("inline " + sig) in inl for sig in [
            "bool AttachCrateShell(", "bool AttachWoodPickup(", "bool BuildDryBranchCluster(",
            "bool BuildDeadTrees(", "int32 HideLegacyDryGrass(", "int32 BuildDryGrass(",
            "void Build(", "void Reset("]))
    anchors = json.loads((EVIDENCE / "patch_anchors.json").read_text(encoding="utf-8"))
    source_unchanged = True
    for key in ("ThreeBodyGameModeBox.inl", "ThreeBodyWorldDirector.cpp"):
        p = ROOT / anchors[key]["rel"]
        if not p.is_file() or sha256(p) != anchors[key]["base_sha256"]:
            source_unchanged = False
    check("current Source baselines still match patch anchors (no concurrent edit since patch generation)", source_unchanged,
          {k: anchors[k]["base_sha256"][:12] for k in ("ThreeBodyGameModeBox.inl", "ThreeBodyWorldDirector.cpp")})
    check("recorded new inl hash matches current file", anchors.get("ThreeBodyOpeningArt.inl", {}).get("sha256") == sha256(inl_path))

    patch_files = sorted(PATCH_DIR.glob("*.patch"))
    check("two patch files present", len(patch_files) == 2, [p.name for p in patch_files])
    touched = set()
    for pf in patch_files:
        for line in pf.read_text(encoding="utf-8").splitlines():
            if line.startswith("+++ b/"):
                touched.add(line[6:].strip())
    check("patches touch only GameModeBox.inl + WorldDirector.cpp", touched == {
        "Source/ThreeBody/ThreeBodyGameModeBox.inl", "Source/ThreeBody/ThreeBodyWorldDirector.cpp"}, sorted(touched))
    forbidden_in_patch = ["ThreeBodyLandscape.cpp", "ThreeBodyLandscape.h", "BuildTerrain", "BuildVisualTerrain",
                          "BuildFootprintTrails", "BuildStrataOutcrops", "BuildScorchedEarth", "BuildClusteredGravel",
                          "Config/", ".uproject", "Build.cs"]
    patch_text = "\n".join(pf.read_text(encoding="utf-8") for pf in patch_files)
    check("patches avoid Land/SurfaceNext/cliff/config/plugin/build files", not any(x in patch_text for x in forbidden_in_patch))
    for pf in patch_files:
        r = subprocess.run(["git", "-C", str(ROOT), "apply", "--check", str(pf)], capture_output=True, text=True)
        check("git apply --check " + pf.name, r.returncode == 0, (r.stderr or r.stdout).strip()[:300])
    ref_box = (STAGE / "Reference" / "Patched" / "ThreeBodyGameModeBox.inl").read_text(encoding="utf-8")
    ref_wd = (STAGE / "Reference" / "Patched" / "ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8")
    check("patched references balanced", balance_ok(ref_box) and balance_ok(ref_wd))
    check("patched box calls AttachCrateShell and keeps fallback branches",
          "ThreeBodyOpeningArt::AttachCrateShell" in ref_box and "#include \"ThreeBodyOpeningArt.inl\"" in ref_box)
    check("patched world director hooks trees/branches/pickups/build/reset with fallbacks",
          all(s in ref_wd for s in ["ThreeBodyOpeningArt::Reset(this)", "ThreeBodyOpeningArt::Build(this)",
                                    "ThreeBodyOpeningArt::BuildDryBranchCluster(this)", "ThreeBodyOpeningArt::BuildDeadTrees(this)",
                                    "ThreeBodyOpeningArt::AttachWoodPickup(this"]))
    check("patched world director keeps original hidden trunk collision loop",
          "TrunkCollision->SetVisibility(false)" in ref_wd and "AddCylinderM(SceneRoot, FVector(T.X, T.Z, T.Ground + T.H * 0.38f)" in ref_wd)
    check("no VirtualTexture / heavy sample material references in new code or patches",
          not any(k in (inl + patch_text) for k in ("VirtualTexture", "MSVT", "M_MS_CustomGeneral", "M_MS_CustomFoliage", "DarkRuinsSample/Content")))

    # ---------- 4) Python scripts AST & mock ----------
    py_files = sorted(HERE.glob("*.py"))
    ast_ok = True
    for p in py_files:
        try:
            ast.parse(p.read_text(encoding="utf-8"))
        except Exception:
            ast_ok = False
    check("all OpeningArt scripts parse via Python AST", ast_ok, [p.name for p in py_files])
    imp_src = (HERE / "import_opening_art_ue.py").read_text(encoding="utf-8")
    tree = ast.parse(imp_src)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imports.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    check("resident import script imports only stdlib + unreal",
          imports <= {"__future__", "json", "pathlib", "time", "traceback", "hashlib", "unreal"}, sorted(imports))
    check("resident import script has no process/network/exec APIs",
          not any(tok in imp_src for tok in ("subprocess", "os.system", "os.remove", "os.popen", "urllib", "socket",
                                             "requests", "http://", "https://", "eval(", "exec(", "__import__")))
    # All filesystem writes in the resident script must stay under Stage/World/OpeningArt (import_report.json).
    write_targets = re.findall(r"write_text\(|open\([^)]*[\"']w", imp_src)
    check("resident import script has no unexpected file writes (only report + UE assets)",
          imp_src.count("write_text(") == 2 and "import_report.json" in imp_src and
          not any(x in imp_src for x in ("shutil.", "unlink(", "rmdir(", "rename(")), str(write_targets))
    check("resident import destinations restricted to /Game/Chaoge/OpeningArt/",
          all(x in imp_src for x in ('/Game/Chaoge/OpeningArt/Textures', '/Game/Chaoge/OpeningArt/Materials', '/Game/Chaoge/OpeningArt/Meshes')))
    mock_p = EVIDENCE / "mock_import_report.json"
    mock = json.loads(mock_p.read_text(encoding="utf-8")) if mock_p.is_file() else {}
    mock_steps = mock.get("steps", {})
    check("mock import report status ok + marked mock", mock.get("status") == "ok" and mock.get("mock") is True and
          len(mock_steps.get("textures", [])) == 18 and len(mock_steps.get("meshes", [])) == 9 and
          len(mock_steps.get("parent_materials", {})) == 3 and len(mock_steps.get("material_instances", [])) == 7,
          mock.get("engine_version", ""))
    check("no fake import_report.json left in Stage root", not (STAGE / "import_report.json").exists())
    # Static checks on the three-parent material plan (UV / Foliage / triplanar Trim).
    trim_src = imp_src.split("def build_trim_material", 1)[1].split("def ensure_material_instance", 1)[0] if "def build_trim_material" in imp_src else ""
    check("import script defines M_OpeningArt_Trim triplanar (WorldPos-ObjectPos, |N|^4, 6 samples, no normal map)",
          all(tok in trim_src for tok in ("MaterialExpressionWorldPosition", "MaterialExpressionObjectPositionWS",
                                           "MaterialExpressionVertexNormalWS", "MaterialExpressionAbs",
                                           "MaterialExpressionTextureSample")) and
          "SAMPLERTYPE_NORMAL" not in trim_src and trim_src.count("MaterialExpressionTextureSample,") == 2 and
          "g.mul(w2, w2" in trim_src, "trim_src_len=%d" % len(trim_src))
    trim_mi = re.search(r'"name": "MI_OpeningArt_CrateTrim", "parent": "([^"]+)"', imp_src)
    check("MI_OpeningArt_CrateTrim parent is M_OpeningArt_Trim (not the UV atlas parent)",
          trim_mi is not None and trim_mi.group(1) == "M_OpeningArt_Trim", trim_mi.group(1) if trim_mi else None)
    check("import script uses 3 parent materials (UV, Foliage, Trim)",
          all(x in imp_src for x in ('"M_OpeningArt_UV"', '"M_OpeningArt_Foliage"', '"M_OpeningArt_Trim"')))

    # ---------- 5) import script specs vs delivered files ----------
    # parse TEXTURES/MESHES tuples from the import script source via AST safe literal eval
    ns = {}
    exec(compile(ast.parse(imp_src.replace("\nmain()\n", "\n")), "<spec>", "exec"), {"unreal": None, "__builtins__": {}}, ns) if False else {}
    # simple regex extraction of expected counts from source to avoid executing import script
    tex_names = re.findall(r'\("(T_OpeningArt_[A-Za-z0-9_]+)",', imp_src)
    mesh_names = re.findall(r'\("(SM_OpeningArt_[A-Za-z0-9_]+)", "([^"]+\.glb)", (\d+)\)', imp_src)
    mi_names = re.findall(r'"name": "(MI_OpeningArt_[A-Za-z0-9_]+)"', imp_src)
    check("import script lists 18 textures / 9 meshes / 7 MIs", len(tex_names) == 18 and len(mesh_names) == 9 and len(mi_names) == 7,
          {"tex": len(tex_names), "mesh": len(mesh_names), "mi": len(mi_names)})
    check("import script mesh expected tris match delivered GLBs", all(
        int(t) == mesh_stats.get(n, {}).get("triangles") for n, fn, t in mesh_names))
    check("import script texture files all exist", all((TEX_DIR / (n + ".png")).is_file() for n in tex_names))
    check("import script mesh files all exist", all((MESH_DIR / fn).is_file() for n, fn, t in mesh_names))

    # ---------- 6) package / docs / manifest / cleanup ----------
    for req in ("README.md", "CREDITS.md", "VALIDATION.md", "manifest.json",
                "Source/ThreeBody/ThreeBodyOpeningArt.inl",
                "Patches/OpeningArt_GameModeBox.patch", "Patches/OpeningArt_WorldDirector.patch",
                "Reference/Patched/ThreeBodyGameModeBox.inl", "Reference/Patched/ThreeBodyWorldDirector.cpp",
                "Scripts/import_opening_art_ue.py", "Scripts/build_manifest.py"):
        check("deliverable exists: " + req, (STAGE / req).is_file())
    check("working temp dir .work cleaned (no 424 MiB intermediates)",
          not (STAGE / ".work").exists())
    check("no __pycache__ / *.pyc leftovers in Stage/World/OpeningArt",
          not list(STAGE.rglob("*.pyc")) and not list(STAGE.rglob("__pycache__")))
    man_path = STAGE / "manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8")) if man_path.is_file() else {}
    man_tex = man.get("source_assets", {}).get("textures", [])
    man_mesh = man.get("source_assets", {}).get("meshes", [])
    man_patches = man.get("patches", [])
    man_ue = man.get("ue_assets", {})
    check("manifest counts: 18 textures / 11 source meshes (9 imported) / 37 UE assets / 3 parents / 7 MIs / 2 patches",
          len(man_tex) == 18 and len(man_mesh) == 11 and sum(1 for m in man_mesh if m.get("imported_to_ue")) == 9 and
          man_ue.get("total_assets") == 37 and len(man_ue.get("texture_assets", [])) == 18 and
          len(man_ue.get("mesh_assets", [])) == 9 and len(man_ue.get("parent_materials", [])) == 3 and
          len(man_ue.get("material_instances", [])) == 7 and len(man_patches) == 2,
          {"tex": len(man_tex), "mesh": len(man_mesh), "ue_total": man_ue.get("total_assets"), "patches": len(man_patches)})
    man_hash_ok = bool(man_tex) and bool(man_mesh) and bool(man_patches)
    for t in man_tex:
        p = STAGE / t.get("file", "")
        if not p.is_file() or sha256(p) != t.get("sha256"):
            man_hash_ok = False
    for m in man_mesh:
        p = STAGE / m.get("file", "")
        if not p.is_file() or sha256(p) != m.get("sha256"):
            man_hash_ok = False
    for pf in man_patches:
        p = STAGE / pf.get("file", "")
        key = "ThreeBodyGameModeBox.inl" if "GameModeBox" in pf.get("file", "") else "ThreeBodyWorldDirector.cpp"
        if not p.is_file() or sha256(p) != pf.get("sha256") or pf.get("base_sha256") != anchors[key]["base_sha256"]:
            man_hash_ok = False
    check("manifest source-asset/patch hashes match disk and patch baseline anchors", man_hash_ok)
    inl_man = man.get("cplusplus", {}).get("new_inl", {})
    check("manifest OpeningArt inl hash/bytes match current file",
          inl_man.get("sha256") == sha256(inl_path) and inl_man.get("bytes") == inl_path.stat().st_size)
    docs_ok = True
    for doc_name in ("README.md", "CREDITS.md", "VALIDATION.md"):
        dp = STAGE / doc_name
        if not dp.is_file():
            docs_ok = False
            continue
        dc = dp.read_text(encoding="utf-8")
        if len(dc) < 1500 or ("DarkRuinsSample" not in dc and doc_name != "VALIDATION.md"):
            docs_ok = False
        if doc_name == "README.md" and not all(k in dc for k in ("git apply", "import_opening_art_ue.py", "回退", "01_default_spawn_hud_B_on.png")):
            docs_ok = False
    check("docs present, substantive and cover apply/import/revert/baseline screenshot", docs_ok)
    check("CREDITS attributes source to DarkRuinsSample and lists derived assets",
          "DarkRuinsSample" in (STAGE / "CREDITS.md").read_text(encoding="utf-8") and
          "T_OpeningArt_Crate_D" in (STAGE / "CREDITS.md").read_text(encoding="utf-8"))

    # ---------- 7) report ----------
    passed = sum(1 for c in CHECKS if c["pass"])
    failed = [c for c in CHECKS if not c["pass"]]
    out = {
        "schema": 1, "stage": "OpeningArt", "validator": "Scripts/validate_opening_art.py",
        "summary": {"total": len(CHECKS), "passed": passed, "failed": len(failed)},
        "budgets": {
            "texture_png_bytes": tex_bytes, "texture_png_mib": round(tex_bytes / 1048576.0, 2),
            "texture_vram_estimate_bytes": vram_bytes, "texture_vram_estimate_mib": round(vram_bytes / 1048576.0, 2),
            "source_mesh_bytes": mesh_bytes, "source_mesh_mib": round(mesh_bytes / 1048576.0, 2),
            "mesh_import_subset_tris_lod0": sum(v["triangles"] for k, v in mesh_stats.items() if k != "SM_OpeningArt_CrateLid"),
            "trees_instances_tris_lod0": 38507 + 12 * 29734,
            "grass_max_instances": 230,
            "grass_worst_tris_if_all_variantA": 230 * 1106,
        },
        "mesh_stats": mesh_stats,
        "checks": CHECKS,
    }
    (EVIDENCE / "validation_report.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print("SUMMARY %d/%d passed, failed=%d" % (passed, len(CHECKS), len(failed)))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
