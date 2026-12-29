#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verification for Stage/Characters/WenwangCast (no UE process, no network, no git writes).

Uses real local data: live-source baseline hashes, git apply --check (read-only), engine preset
bytes/hashes/groom strings, engine animation uasset presence + existing offline scan metadata,
actual wardrobe atlas pixels, AST parsing of all tools, and sandboxed guard-behaviour mocks.
Writes only Stage/Characters/WenwangCast/Docs/OFFLINE_REPORT.json (plus a temporary sandbox under the stage
that is removed before exit).
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import pathlib
import re
import runpy
import shutil
import subprocess
import sys
import types
from typing import Any

from PIL import Image
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
REPO = STAGE.parents[2]
ENGINE = pathlib.Path(r"E:\DevTools\UE_5.9")
ENGINE_PLUGIN = ENGINE / "Engine" / "Plugins" / "MetaHuman" / "MetaHumanCharacter" / "Content" / "Optional"
PRESET_DIR = ENGINE_PLUGIN / "Presets"
SCAN_JSON = REPO / "Saved" / "MotionExtra" / "Backups" / "20261222-164825_motion_extra" / "scan_motionsample.json"
TOOLS = STAGE / "Tools"
UE_TOOLS = TOOLS / "ue"
OVERLAY = STAGE / "Overlay" / "Source" / "ThreeBody"
BASELINE = STAGE / "Baseline" / "Source" / "ThreeBody"
DOCS = STAGE / "Docs"
PATCH = STAGE / "Patches" / "01_real_wenwang_runtime.patch"

CHECKS: list[dict[str, Any]] = []


def add(group: str, name: str, ok: bool, detail: Any = "") -> bool:
    CHECKS.append({"group": group, "name": name, "ok": bool(ok), "detail": detail})
    return bool(ok)


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], cwd: pathlib.Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def strip_cpp(text: str) -> str:
    t = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    t = re.sub(r"//[^\n]*", "", t)
    t = re.sub(r'"(\\.|[^"\\])*"', '""', t)
    t = re.sub(r"'(\\.|[^'\\])*'", "''", t)
    return t


def balanced(text: str) -> tuple[bool, dict[str, int]]:
    bal = {"{": 0, "(": 0, "[": 0}
    pairs = {"}": "{", ")": "(", "]": "["}
    t = strip_cpp(text)
    for ch in t:
        if ch in bal:
            bal[ch] += 1
        elif ch in pairs:
            bal[pairs[ch]] -= 1
            if bal[pairs[ch]] < 0:
                return False, bal
    return all(v == 0 for v in bal.values()), bal


def extract_ue_asset_strings(cpp: str) -> list[str]:
    return sorted(set(re.findall(r'TEXT\("(/MetaHumanCharacter/[^"]+)"\)', cpp)))


def ue_object_path_to_optional_uasset(obj_path: str) -> pathlib.Path:
    no_obj = obj_path.split(".")[0]
    rel = no_obj[len("/MetaHumanCharacter/Optional/"):]
    return ENGINE_PLUGIN / (rel + ".uasset")


def group_a_baseline_patch() -> None:
    live_cpp = REPO / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp"
    base_cpp = BASELINE / "ThreeBodyWorldDirector.cpp"
    over_cpp = OVERLAY / "ThreeBodyWorldDirector.cpp"
    add("baseline", "live_cpp_hash_equals_baseline", live_cpp.is_file() and base_cpp.is_file() and sha256(live_cpp) == sha256(base_cpp),
        {"live_sha256": sha256(live_cpp) if live_cpp.is_file() else None, "baseline_sha256": sha256(base_cpp) if base_cpp.is_file() else None})
    add("patch", "patch_exists", PATCH.is_file(), {"bytes": PATCH.stat().st_size if PATCH.is_file() else 0, "sha256": sha256(PATCH) if PATCH.is_file() else None})
    maker = TOOLS / "make_runtime_patch.py"
    rr = run([sys.executable, str(maker.relative_to(REPO)), "--check"], REPO)
    add("patch", "patch_matches_current_overlay", rr.returncode == 0 and "PATCH_CURRENT" in rr.stdout.decode("utf-8", errors="replace"),
        rr.stdout.decode("utf-8", errors="replace").strip()[:200] + rr.stderr.decode("utf-8", errors="replace").strip()[:200])
    if PATCH.is_file():
        r = run(["git", "apply", "--check", str(PATCH.relative_to(REPO))], REPO)
        add("patch", "git_apply_check_passes_readonly", r.returncode == 0, r.stderr.decode("utf-8", errors="replace")[:500])
        ptxt = PATCH.read_text(encoding="utf-8")
        headers = re.findall(r"^diff --git a/(\S+) b/(\S+)$", ptxt, flags=re.M)
        expected = [
            ("Source/ThreeBody/ThreeBodyWorldDirector.cpp", "Source/ThreeBody/ThreeBodyWorldDirector.cpp"),
            ("Source/ThreeBody/ThreeBodyWenwang.inl", "Source/ThreeBody/ThreeBodyWenwang.inl"),
            ("Source/ThreeBody/ThreeBodyWenwangWardrobe.inl", "Source/ThreeBody/ThreeBodyWenwangWardrobe.inl"),
        ]
        add("patch", "patch_touches_only_three_expected_source_paths", headers == expected, headers)
        header_lines = [l for l in ptxt.splitlines() if l.startswith(("--- ", "+++ ", "diff --git"))]
        add("patch", "patch_headers_have_no_stage_paths_or_backslashes", all("Stage/Characters/WenwangCast" not in l and "\\" not in l for l in header_lines), header_lines)
        # Diff line delta for existing cpp only (expected: 15 added / 1 replaced line; all inside 5 hooks).
        d = run(["git", "diff", "--no-index", "--numstat", "--", str(base_cpp), str(over_cpp)], REPO).stdout.decode("utf-8", errors="replace").strip()
        add("patch", "existing_cpp_minimal_diff", d.startswith("15\t1\t"), d)
        otxt = over_cpp.read_text(encoding="utf-8")
        ordered = otxt.find('#include "ThreeBodyWorldDirectorFollower.inl"') < otxt.find('#include "ThreeBodyWenwang.inl"') < otxt.find('#include "ThreeBodyFabPass01.inl"')
        add("patch", "overlay_include_order_after_follower", ordered, "")
        for needle in ["ThreeBodyWenwang::ResetWenwang(this);", "ThreeBodyWenwang::BuildRealWenwang(this, Root, FailureReason)",
                       "if (!bBuiltRealWenwang && !bBuiltRealFollower)", "ThreeBodyWenwang::UpdateWenwang(this, Time, DeltaTime);",
                       "legacy_geometry_wenwang=on (softlock guard only)"]:
            add("patch", "overlay_contains:" + needle[:46], needle in otxt)
    for name in ("ThreeBodyWenwang.inl", "ThreeBodyWenwangWardrobe.inl"):
        add("patch", f"new_file_absent_from_live_source:{name}", not (REPO / "Source" / "ThreeBody" / name).exists())
        add("patch", f"overlay_file_exists:{name}", (OVERLAY / name).is_file())


def group_b_cpp_structure() -> None:
    runtime_p = OVERLAY / "ThreeBodyWenwang.inl"
    wardrobe_p = OVERLAY / "ThreeBodyWenwangWardrobe.inl"
    over_cpp = OVERLAY / "ThreeBodyWorldDirector.cpp"
    runtime = runtime_p.read_text(encoding="utf-8")
    wardrobe = wardrobe_p.read_text(encoding="utf-8")
    for p in (runtime_p, wardrobe_p, over_cpp):
        ok, bal = balanced(p.read_text(encoding="utf-8"))
        add("cpp", "balanced:" + p.name, ok, bal)
        add("cpp", "no_nul:" + p.name, "\x00" not in p.read_text(encoding="utf-8"))
    rt_code = strip_cpp(runtime)
    wd_code = strip_cpp(wardrobe)
    refl = re.findall(r"\b(UCLASS|USTRUCT|UPROPERTY|UFUNCTION|GENERATED_BODY)\b", rt_code + "\n" + wd_code)
    add("cpp", "no_reflection_macros_in_new_inl", not refl, refl)
    add("cpp", "no_placeholder_tokens", not any(x in runtime + wardrobe for x in ("DummyNeverUsed", "box_dummy_removed", "placeholder removed", "TODO")), "")
    add("cpp", "runtime_includes_wardrobe", '#include "ThreeBodyWenwangWardrobe.inl"' in runtime)
    add("cpp", "runtime_state_uses_weak_objects", "TWeakObjectPtr<AActor> Actor;" in runtime and "TWeakObjectPtr<USkeletalMeshComponent> Body;" in runtime)
    add("cpp", "runtime_has_world_cleanup", "FWorldDelegates::OnWorldCleanup.AddLambda" in runtime and "StateMap().CreateIterator()" in runtime)
    add("cpp", "runtime_bo_asset_guard", "shared_bo_asset_rejected" in runtime and "MH_Bo_Optimized" in runtime and "MHC_Bo_Candidate" in runtime)
    add("cpp", "runtime_atomic_failure_cleanup", "FailAndCleanup" in runtime and "wenwang_wardrobe_material_missing" in runtime and "wenwang_hourglass_box_build_failed" in runtime)
    add("cpp", "runtime_uses_only_legacy_box_sections", "BuildWenwang(Build);" in runtime and "Build.Box.Secs" in runtime and "CommitBuilder(" not in rt_code and "Build.Lower" not in rt_code and "Build.Chest" not in rt_code and "Build.Head" not in rt_code)
    add("cpp", "runtime_calls_follower_animation_helpers", "ThreeBodyFollower::ApplySingleNodePose" in runtime and "ThreeBodyFollower::LoadUsableAnim" in runtime)
    add("cpp", "runtime_expression_default_cvar_zero", 'RegisterConsoleVariable(ExprCVarName(), 0,' in runtime)
    add("cpp", "runtime_wardrobe_namespace_isolated", "namespace ThreeBodyWenwangWardrobe" in wardrobe and "namespace ThreeBodyWardrobe\n" not in wardrobe)
    add("cpp", "runtime_wardrobe_material_path", "/Game/Chaoge/WenwangCast/Wardrobe/M_WenwangWardrobe.M_WenwangWardrobe" in runtime and "/Game/Chaoge/WenwangCast/Wardrobe/M_WenwangWardrobe.M_WenwangWardrobe" in wardrobe)
    add("cpp", "wardrobe_does_not_reinclude_unprotected_data", '#include "ThreeBodyBoWardrobeData.inl"' not in wd_code, "")
    leftover = [x for x in ("AttachToBo(", "BoBodyMesh", "ThreeBodyBoWardrobeData::") if x in wd_code]
    add("cpp", "wardrobe_no_bo_attach_symbols", not leftover, leftover)
    add("cpp", "wardrobe_keeps_proven_ticker_cleanup", "FTSTicker::GetCoreTicker().AddTicker(TEXT(\"ThreeBodyWenwangWardrobe\")" in wardrobe and "RemoveTicker(Old->TickerHandle)" in wardrobe)
    add("cpp", "runtime_no_direct_cloud_or_fab_tokens", not any(x in runtime for x in ("request_auto_rigging", "request_texture_sources", "FabSignIn", "InstallFabListing")), "")


def group_c_engine_assets() -> None:
    cfg_path = STAGE / "Selection" / "build_choice.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    add("selection", "unarmed_by_default", cfg.get("preset", None) == "" and cfg.get("operator_confirmed") is False, {"preset": cfg.get("preset"), "operator_confirmed": cfg.get("operator_confirmed")})
    add("selection", "cloud_binding_not_authorized", cfg.get("cloud_binding", {}).get("authorized_in_this_stage") is False)
    reg = cfg.get("preset_registry", {})
    add("selection", "preset_registry_exactly_walter_aoi", sorted(reg.keys()) == ["aoi", "walter"], sorted(reg.keys()))
    for key in ("walter", "aoi"):
        entry = reg[key]
        p = ENGINE / entry["engine_rel_file"]
        ok = p.is_file() and p.stat().st_size == int(entry["expected_bytes"]) and sha256(p) == entry["expected_sha256"]
        add("engine_presets", f"preset_file_bytes_sha_match:{key}", ok, {"path": str(p), "bytes": p.stat().st_size if p.is_file() else None})
        add("engine_presets", f"expected_grooms_in_preset:{key}", all(g.encode("ascii") in p.read_bytes() for g in entry["expected_source_grooms"]), entry["expected_source_grooms"])
    add("engine_presets", "local_preset_count_is_29", len(list(PRESET_DIR.glob("*.uasset"))) == 29, len(list(PRESET_DIR.glob("*.uasset"))))
    # Confirm Bo is present but never referenced as Wenwang source.
    add("engine_presets", "bo_preset_exists_but_not_selected", (PRESET_DIR / "Bo.uasset").is_file() and "bo" not in reg, "")
    # Engine optional grooms used by Walter/Aoi and expression clips must exist.
    for g in ("WI_Goatee_L_Wavy", "WI_Mustache_L_Wavy", "WI_Hair_S_BobLayered", "WI_Beard_L_Full", "WI_Mustache_L_Full", "WI_Hair_S_UpdoBuns"):
        hits = list((ENGINE_PLUGIN / "Grooms" / "Bindings").rglob(g + ".uasset"))
        add("engine_assets", f"groom_binding_exists:{g}", bool(hits), str(hits[0]) if hits else "")
    # Scan metadata map (real offline scan of engine template animations).
    scan = json.loads(SCAN_JSON.read_text(encoding="utf-8")) if SCAN_JSON.is_file() else {}
    clip_by_suffix: dict[str, dict] = {}
    for c in scan.get("clips", []):
        rel = str(c.get("rel", ""))
        if rel:
            clip_by_suffix[rel] = c
    runtime = (OVERLAY / "ThreeBodyWenwang.inl").read_text(encoding="utf-8")
    paths = extract_ue_asset_strings(runtime)
    add("engine_animations", "exactly_9_ue_asset_paths_in_runtime_validated", len(paths) == 9, len(paths))
    for obj in paths:
        f = ue_object_path_to_optional_uasset(obj)
        ok = f.is_file()
        suffix = str(f.relative_to(ENGINE / "Engine" / "Plugins" / "MetaHuman" / "MetaHumanCharacter" / "Content")).replace("\\", "/")
        scan_entry = clip_by_suffix.get(suffix) or clip_by_suffix.get("Optional/Animation/" + suffix.split("Optional/Animation/")[-1] if "Optional/Animation/" in suffix else suffix)
        detail = {"file": str(f), "bytes": f.stat().st_size if ok else 0}
        if scan_entry:
            detail.update({"length_sec": scan_entry.get("length_sec"), "frames": scan_entry.get("frames"), "skeleton_imports": scan_entry.get("skeleton_imports"), "root_motion": scan_entry.get("root_motion")})
            if "Expression_Loops" in obj:
                ok = ok and "Face_Archetype_Skeleton" in scan_entry.get("skeleton_imports", []) and scan_entry.get("root_motion") is False
            else:
                ok = ok and "metahuman_base_skel" in scan_entry.get("skeleton_imports", [])
        add("engine_animations", "runtime_asset_valid:" + f.stem[:52], ok, detail)
    # Evidence thumbs.
    for fn in ("all_presets_headshots.jpg", "all_presets_face_BC_sheet.jpg", "candidates_full.jpg", "shortlist_walter_aoi_sookja.jpg"):
        p = DOCS / "PresetThumbs" / fn
        add("evidence", "preset_evidence_image:" + fn, p.is_file() and p.stat().st_size > 10000, p.stat().st_size if p.is_file() else 0)


def group_d_textures() -> None:
    bo_dir = REPO / "Stage" / "Characters" / "Wardrobe" / "Assets" / "Textures"
    out_dir = STAGE / "Assets" / "Textures"
    bc_src = np.asarray(Image.open(bo_dir / "T_BoWardrobe_BC.png").convert("RGB"), dtype=np.int16)
    bc_out = np.asarray(Image.open(out_dir / "T_WenwangWardrobe_BC.png").convert("RGB"), dtype=np.int16)
    orm_src = np.asarray(Image.open(bo_dir / "T_BoWardrobe_ORM.png").convert("RGB"), dtype=np.int16)
    orm_out = np.asarray(Image.open(out_dir / "T_WenwangWardrobe_ORM.png").convert("RGB"), dtype=np.int16)
    n_src = out_dir / "T_WenwangWardrobe_N.png"
    add("wardrobe_tex", "atlas_dims_2048x2048", bc_out.shape == (2048, 2048, 3) and orm_out.shape == (2048, 2048, 3), [int(bc_out.shape[1]), int(bc_out.shape[0])])
    add("wardrobe_tex", "normal_byte_identical_to_bo_source", n_src.read_bytes() == (bo_dir / "T_BoWardrobe_N.png").read_bytes())
    H, W = 2048, 2048
    tw, th = W // 4, H // 2
    tiles = {(r, c): (slice(r * th, (r + 1) * th), slice(c * tw, (c + 1) * tw)) for r in range(2) for c in range(4)}
    names = {(0, 0): "Robe", (0, 1): "Cloak", (0, 2): "Hide", (0, 3): "Leather", (1, 0): "Wraps", (1, 1): "Sash", (1, 2): "Bronze", (1, 3): "Dark"}
    means = {}
    for k, sl in tiles.items():
        s = bc_src[sl].astype(np.float32)
        o = bc_out[sl].astype(np.float32)
        means[names[k]] = {"src_mean_rgb": [round(float(x), 1) for x in s.mean((0, 1))], "out_mean_rgb": [round(float(x), 1) for x in o.mean((0, 1))]}
        if k in ((0, 3), (1, 2), (1, 3)):
            add("wardrobe_tex", "kept_tile_byte_identical:" + names[k], np.array_equal(bc_src[sl], bc_out[sl]))
        if k == (1, 1):
            out_r, out_g, out_b = o.mean((0, 1))
            src_r, src_g, src_b = s.mean((0, 1))
            add("wardrobe_tex", "sash_shifted_from_rust_to_umber", out_b < src_b + 2 and out_r < src_r and out_g < src_g, means[names[k]])
        if k == (0, 1):
            s_r, s_g, s_b = s.mean((0, 1))
            o_r, o_g, o_b = o.mean((0, 1))
            # Source purple has B > R; target umber must have B < R and much lower B.
            add("wardrobe_tex", "cloak_purple_removed_to_umber", s_b > s_r and o_r > o_b and (s_b - o_b) > 30.0, means[names[k]])
        if k == (0, 0):
            o_r, o_g, o_b = o.mean((0, 1))
            add("wardrobe_tex", "robe_is_earth_brown_darker", o_r > o_g > o_b and o.mean() < s.mean(), means[names[k]])
        if k == (1, 0):
            o_r, o_g, o_b = o.mean((0, 1))
            add("wardrobe_tex", "wraps_dirtier_darker_warm", o_r > o_g > o_b and o.mean() < s.mean() - 15, means[names[k]])
        # ORM roughness deltas
        gs = float(orm_src[sl][:, :, 1].mean())
        go = float(orm_out[sl][:, :, 1].mean())
        if k in ((0, 0), (0, 1), (1, 0), (1, 1)):
            add("wardrobe_tex", "cloth_roughness_increased:" + names[k], go > gs + 3.0, {"src_G_mean": round(gs, 2), "out_G_mean": round(go, 2)})
        if k in ((1, 2), (1, 3)):
            add("wardrobe_tex", "hardware_orm_roughness_unchanged:" + names[k], abs(go - gs) < 0.01, {"src_G_mean": round(gs, 2), "out_G_mean": round(go, 2)})
    add("wardrobe_tex", "bronze_metal_channel_unchanged", np.array_equal(orm_src[tiles[(1, 2)]][:, :, :], orm_out[tiles[(1, 2)]][:, :, :]))
    rep_p = DOCS / "wardrobe_texture_report.json"
    rep = json.loads(rep_p.read_text(encoding="utf-8")) if rep_p.is_file() else {}
    for name in ("T_WenwangWardrobe_BC.png", "T_WenwangWardrobe_N.png", "T_WenwangWardrobe_ORM.png"):
        p = out_dir / name
        ok = p.is_file() and rep.get("outputs", {}).get(name, {}).get("sha256") == sha256(p)
        add("wardrobe_tex", "report_hash_matches:" + name, ok, sha256(p) if p.is_file() else None)


def group_e_tools() -> None:
    py_files = sorted(TOOLS.rglob("*.py"))
    for p in py_files:
        try:
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
            ok = True
            err = ""
        except Exception as exc:
            ok = False
            err = repr(exc)
        add("tools", "python_ast_parse:" + p.relative_to(TOOLS).as_posix(), ok, err)
    forbidden_call_re = re.compile(r"\b(request_auto_rigging|request_texture_sources|FabSignIn|InstallFabListing)\s*\(")
    cloud_tokens = ["request_auto_rigging", "request_texture_sources", "FabSignIn", "InstallFabListing", "urllib", "import requests", "http://", "https://", "socket"]
    for p in sorted(UE_TOOLS.glob("*.py")):
        txt = p.read_text(encoding="utf-8")
        bad_tokens = [t for t in cloud_tokens if t in txt]
        bad_calls = forbidden_call_re.findall(txt)
        add("tools", "ue_tool_no_cloud_or_network:" + p.name, not bad_tokens and not bad_calls, {"tokens": bad_tokens, "calls": bad_calls})
    imp = (UE_TOOLS / "import_wenwang_wardrobe_ue.py").read_text(encoding="utf-8")
    add("tools", "wardrobe_import_target_isolated", 'DEST_ROOT = "/Game/Chaoge/WenwangCast/Wardrobe"' in imp and 'MAT_NAME = "M_WenwangWardrobe"' in imp and "_assert_safe_namespace" in imp, "")
    add("tools", "wardrobe_import_preserves_proven_graph_builder", all(x in imp for x in ("class GraphBuilder", "def build_material", "TC_NORMALMAP", "flip_green_channel", "MaterialExpressionVertexColor")))
    imp_wrapper = (UE_TOOLS / "import_wenwang_wardrobe_via_mcp.py").read_text(encoding="utf-8")
    add("tools", "wardrobe_import_wrapper_uses_threebody_uproject", "ThreeBody.uproject" in imp_wrapper and "Stage/Characters/WenwangCast" in imp_wrapper and "ChaogeUE5" not in imp_wrapper)
    pre = (UE_TOOLS / "preflight_wenwang.py").read_text(encoding="utf-8")
    dup = (UE_TOOLS / "duplicate_preset_local.py").read_text(encoding="utf-8")
    bld = (UE_TOOLS / "build_optimized_low.py").read_text(encoding="utf-8")
    ver = (UE_TOOLS / "verify_wenwang_asset.py").read_text(encoding="utf-8")
    add("tools", "preflight_is_read_only_no_build_call", "sub.build_meta_human(" not in pre and "save_asset" not in pre and "duplicate_asset" not in pre and "can_build_meta_human(cand, False)" in pre)
    add("tools", "duplicate_requires_operator_confirmed_and_walter_aoi", "operator_confirmed" in dup and '("walter", "aoi")' in dup and "refusing_to_overwrite_existing_candidate" in dup)
    add("tools", "build_requires_rigged_textured_candidate", all(x in bld for x in ("has_face_dna_blendshapes", "has_high_resolution_textures", "can_build_meta_human", "candidate_not_ready_for_local_build")))
    add("tools", "build_uses_independent_output_names", all(x in bld for x in ("MH_Wenwang_Optimized", "Wenwang_UE_Optimized_Low", "MHC_Wenwang_Candidate")) and "MH_Bo_Optimized" not in bld.replace('"/Game/Chaoge/Cast/MH_Bo_Optimized"', ''))
    add("tools", "verify_is_read_only", "build_meta_human" not in ver and "save_asset" not in ver and "duplicate_asset" not in ver and "SKM_MHC_Wenwang_Candidate_BodyMesh" in ver)
    # Sandbox guard tests with fake unreal module.
    sandbox = STAGE / "_offline_sandbox"
    if sandbox.exists():
        shutil.rmtree(sandbox)
    try:
        (sandbox / "Stage" / "Characters" / "WenwangCast" / "Docs").mkdir(parents=True, exist_ok=True)
        (sandbox / "Stage" / "Characters" / "WenwangCast" / "Selection").mkdir(parents=True, exist_ok=True)
        (sandbox / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
        shutil.copy2(STAGE / "Selection" / "build_choice.json", sandbox / "Stage" / "Characters" / "WenwangCast" / "Selection" / "build_choice.json")

        class _Paths:
            @staticmethod
            def project_dir():
                return str(sandbox)

            @staticmethod
            def engine_dir():
                return str(ENGINE)

        class _EAL:
            @staticmethod
            def does_asset_exist(_p):
                return False

            @staticmethod
            def does_directory_exist(_p):
                return False

            @staticmethod
            def load_asset(_p):
                return None

        class _AR:
            @staticmethod
            def get_assets_by_path(*_a, **_k):
                return []

        class _ARH:
            @staticmethod
            def get_asset_registry():
                return _AR()

        fake = types.ModuleType("unreal")
        fake.Paths = _Paths
        fake.EditorAssetLibrary = _EAL
        fake.AssetRegistryHelpers = _ARH
        fake.MetaHumanCharacterEditorSubsystem = object
        fake.SkeletalMeshEditorSubsystem = object
        fake.AssetRegistryDependencyOptions = lambda: object()
        fake.log = lambda *_a, **_k: None
        fake.log_warning = lambda *_a, **_k: None
        fake.get_editor_subsystem = lambda *_a, **_k: None
        old = sys.modules.get("unreal")
        sys.modules["unreal"] = fake
        try:
            for script in ("preflight_wenwang.py", "duplicate_preset_local.py", "build_optimized_low.py", "verify_wenwang_asset.py"):
                try:
                    runpy.run_path(str(UE_TOOLS / script), run_name="__not_main__")
                    ran = True
                    err = ""
                except Exception as exc:
                    ran = False
                    err = repr(exc)
                add("tools", "sandbox_guard_script_runs_without_exception:" + script, ran, err)
            sdocs = sandbox / "Stage" / "Characters" / "WenwangCast" / "Docs"
            pf = json.loads((sdocs / "ue_preflight_report.json").read_text(encoding="utf-8"))
            add("tools", "sandbox_preflight_unarmed_ready_flags_false", pf.get("success") is True and pf.get("ready_for_local_duplicate") is False and pf.get("candidate_ready_for_local_build") is False and pf.get("upload_or_cloud_apis_called") == [], {"success": pf.get("success"), "ready_dup": pf.get("ready_for_local_duplicate"), "ready_build": pf.get("candidate_ready_for_local_build"), "next": pf.get("next_step")})
            df = json.loads((sdocs / "ue_duplicate_preset_report.json").read_text(encoding="utf-8"))
            add("tools", "sandbox_duplicate_refuses_unarmed", df.get("success") is False and "selection_not_armed" in str(df.get("error", "")), str(df.get("error", ""))[:160])
            bf = json.loads((sdocs / "ue_build_low_report.json").read_text(encoding="utf-8"))
            add("tools", "sandbox_build_refuses_without_candidate", bf.get("success") is False and "candidate_or_MetaHumanCharacterEditorSubsystem_unavailable" in str(bf.get("error", "")), str(bf.get("error", ""))[:160])
            vf = json.loads((sdocs / "ue_verify_asset_report.json").read_text(encoding="utf-8"))
            add("tools", "sandbox_verify_refuses_without_built_assets", vf.get("success") is False and "built body/face assets missing" in str(vf.get("error", "")), str(vf.get("error", ""))[:160])
        finally:
            if old is None:
                sys.modules.pop("unreal", None)
            else:
                sys.modules["unreal"] = old
    finally:
        if sandbox.exists():
            shutil.rmtree(sandbox, ignore_errors=True)


def main() -> int:
    group_a_baseline_patch()
    group_b_cpp_structure()
    group_c_engine_assets()
    group_d_textures()
    group_e_tools()
    failed = [c for c in CHECKS if not c["ok"]]
    report = {
        "generated_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "stage": str(STAGE),
        "offline_only": True,
        "ue_started": False,
        "ue_code_compiled": False,
        "pie_run": False,
        "network_used": False,
        "git_writes_or_commits": False,
        "note": "Offline checks use real local bytes/pixels/scan data and sandbox guard mocks. C++ was NOT compiled in UE; resident UE compile/PIE validation remains required.",
        "total": len(CHECKS),
        "passed": len(CHECKS) - len(failed),
        "failed": len(failed),
        "ok": not failed,
        "failed_checks": failed,
        "checks": CHECKS,
    }
    DOCS.mkdir(parents=True, exist_ok=True)
    out = DOCS / "OFFLINE_REPORT.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "passed": report["passed"], "failed": report["failed"], "total": report["total"],
                      "failed_checks": [(c["group"], c["name"], c["detail"]) for c in failed], "report": str(out)}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
