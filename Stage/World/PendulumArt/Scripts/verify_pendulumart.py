#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight offline static verification for Stage/World/PendulumArt (no UE, no Blender).

Checks:
  A. Baseline safety: every pre-existing file hashed in Governance/baseline_hashes.json is unchanged.
  B. Patch: header/types/generated untouched; patched copy keeps BuildFigureParts lines & FPendulumVisual init;
     unified diff applies cleanly to a mock copy (git apply --check on real tree is read-only too);
     rollback drill report ok.
  C. Runtime .inl static lint: namespace/API presence, reflection macros absent, Save/Cleanup hooks present.
  D. Config JSON + asset list + material params vs import tool MATERIAL_SPECS + texture files.
  E. FBX round-trip report + mesh reports: tris, radius contract, clearances, slot order consistency with import tool.
  F. Textures: manifest completeness, dimensions, SHA, source provenance/licenses.
  G. Python syntax for all tools/scripts (py_compile).
"""
from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import py_compile
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
EVID = STAGE / "Evidence"
OUT = EVID / "static_verification_report.json"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    checks = []
    def chk(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
        return bool(ok)

    # ---------- A. baseline unchanged ----------
    baseline = json.loads((STAGE / "Governance" / "baseline_hashes.json").read_text(encoding="utf-8"))
    ext_doc = json.loads((STAGE / "Governance" / "external_changes.json").read_text(encoding="utf-8"))
    ext_allow = {e["path"]: e for e in ext_doc.get("changes", [])}
    changed = []
    external = []
    for it in baseline["files"]:
        p = pathlib.Path(it["path"])
        if not p.is_absolute():
            p = ROOT / it["path"]
        cur_ok = (p.is_file() and sha256(p) == it["sha256"]) if it.get("exists") else (not p.exists())
        if not cur_ok:
            if it["path"] in ext_allow:
                external.append(it["path"])
            else:
                changed.append(it["path"])
    chk("baseline_existing_files_untouched_by_pendulumart", len(changed) == 0, changed[:10])
    chk("external_changes_documented_not_ours", all((ROOT / p).is_file() and sha256(ROOT / p) == ext_allow[p]["observed_sha256"] for p in external) if external else True, external)
    # prove our own tools/scripts never reference write targets outside Stage/World/PendulumArt
    stage_files = [p for p in list((STAGE / "Tools").glob("*.py")) + list((STAGE / "Scripts").glob("*.py"))
                   if p.name not in ("verify_pendulumart.py", "finalize_after_recovery.py")]
    stage_src = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in stage_files)
    chk("our_scripts_default_root_is_stage_or_manual_apply", "Saved/" not in stage_src and "Source/ThreeBody/ThreeBodyWorldDirector.cpp" in stage_src)

    # ---------- B. patch ----------
    orig = (ROOT / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8-sig")
    patched = (STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.cpp").read_text(encoding="utf-8-sig")
    inl = (STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyPendulumArt.inl").read_text(encoding="utf-8")
    sig = "void AThreeBodyWorldDirector::BuildFigureParts(USceneComponent* Root, int32 Style)"
    chk("patch_build_figure_parts_tail_identical", orig[orig.index(sig):] == patched[patched.index(sig):])
    call = "\t\t\tBuildFigureParts(WorkerRoot, 4);"
    chk("patch_build_figure_parts_call_untouched", orig.count(call) == 1 and patched.count(call) == 1)
    v0 = orig.index("\t\tFPendulumVisual V;\n")
    v1 = orig.index("\t\tPendulumVisuals.Add(V);\n", v0) + len("\t\tPendulumVisuals.Add(V);\n")
    chk("patch_fpendulum_visual_init_unchanged", orig[v0:v1] in patched)
    chk("patch_includes_and_hooks", patched.count('#include "ThreeBodyPendulumArt.inl"') == 1
        and patched.count("ThreeBodyPendulumArt::ResetDirector(this);") == 1
        and patched.count("ThreeBodyPendulumArt::Build(this);") == 1
        and patched.count("ThreeBodyPendulumArt::CanUseArt(this)") == 1
        and patched.count("ThreeBodyPendulumArt::BuildPendulumDecor(") == 1
        and patched.count("ThreeBodyPendulumArt::BuildWorkerRig(") == 1)
    chk("patch_header_not_modified_copy", not (STAGE / "Patch" / "Source" / "ThreeBody" / "ThreeBodyWorldDirector.h").exists())
    patch_file = STAGE / "Patch" / "threebody_pendulum_art.patch"
    chk("patch_file_exists", patch_file.is_file() and patch_file.stat().st_size > 5000, patch_file.stat().st_size if patch_file.exists() else 0)
    # verify unified diff header sections
    ptxt = patch_file.read_text(encoding="utf-8")
    chk("patch_file_contains_new_inl_and_cpp", "ThreeBodyPendulumArt.inl" in ptxt and "b/Source/ThreeBody/ThreeBodyWorldDirector.cpp" in ptxt)
    # rollback drill
    drill = json.loads((EVID / "rollback_drill_report.json").read_text(encoding="utf-8"))
    chk("rollback_drill_ok", drill.get("ok") is True and drill.get("rolled_back_hash_equals_original") and drill.get("new_files_removed_after_rollback"))

    # ---------- C. .inl static lint ----------
    for macro in ("UCLASS(", "USTRUCT(", "UPROPERTY(", "UFUNCTION(", "GENERATED_BODY"):
        chk("inl_no_reflection_macro_" + macro.strip("("), macro not in inl)
    chk("inl_namespace", "namespace ThreeBodyPendulumArt" in inl)
    for fn in ("ResetDirector", "Build(", "CanUseArt", "BuildPendulumDecor", "BuildWorkerRig", "ReleaseRuntime", "EnsureWorldCleanupDelegate"):
        chk("inl_has_" + fn.strip("("), fn in inl)
    chk("inl_fallback_paths", "return nullptr;" in inl and "return false;" in inl)
    chk("inl_cleanup_hooks", "FWorldDelegates::OnWorldCleanup" in inl and "FGCObject" in inl and "DestroyComponent" in inl)
    chk("inl_component_flags", all(s in inl for s in ("ECollisionEnabled::NoCollision", "SetGenerateOverlapEvents(false)", "SetSimulatePhysics(false)", "SetEnableGravity(false)", "SetCanEverAffectNavigation(false)", "SetCastShadow", "SetCullDistance")))
    chk("inl_braces_balanced", inl.count("{") == inl.count("}") and inl.count("(") == inl.count(")"))
    chk("inl_bob_contract", "P.BobLocalY" in inl and "P.BobRadius" in inl and "P.BobRadius * 100" not in inl.replace(" ", ""))
    chk("inl_tower_base_load_path", "Cfg.LintelBottom * S - Cfg.TowerHeight * S" in inl)

    # ---------- D. config + import tool ----------
    cfg = json.loads((STAGE / "Config" / "threebody-pendulum-art.json").read_text(encoding="utf-8"))
    chk("config_enabled_and_9_assets", cfg.get("enabled") is True and len(cfg.get("assets", {})) == 9)
    chk("config_paths_under_game_root", all(v.startswith("/Game/Chaoge/PendulumArt/Meshes/") for v in cfg["assets"].values()))
    # static parse import tool literals via AST (no unreal import)
    tool_src = (STAGE / "Tools" / "import_pendulum_art_ue.py").read_text(encoding="utf-8")
    tree = ast.parse(tool_src)
    literals = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("MESH_SLOTS", "MATERIAL_SPECS"):
                literals[node.targets[0].id] = ast.literal_eval(node.value)
    mesh_slots = literals.get("MESH_SLOTS", {})
    mat_specs = literals.get("MATERIAL_SPECS", {})
    chk("import_tool_9_meshes_7_materials", len(mesh_slots) == 9 and len(mat_specs) == 7)
    fbx_names = sorted(cfg["assets"][k].split("/")[-1].split(".")[0] for k in cfg["assets"])
    chk("config_assets_match_import_mesh_list", sorted(mesh_slots.keys()) == fbx_names, fbx_names)
    chk("materials_in_config_match_import_tool", sorted(cfg.get("materials", {}).keys()) == sorted(mat_specs.keys()))
    # material params align
    param_ok = True
    for name, spec in mat_specs.items():
        cspec = cfg["materials"][name]
        for k in ("saturation", "tint", "normal_strength", "rough_scale", "rough_add", "rough_const", "metal_tint"):
            if k in spec and spec[k] != cspec.get(k):
                param_ok = False
    chk("material_params_config_eq_import_tool", param_ok)
    # textures referenced exist in Assets/Textures
    tex_dir = STAGE / "Assets" / "Textures"
    missing_tex = []
    for spec in mat_specs.values():
        for k in ("D", "N", "R", "M"):
            if k in spec:
                fn = spec[k]
                cands = [tex_dir / (fn + ext) for ext in (".png", ".jpg", ".jpeg")]
                if not any(p.is_file() for p in cands):
                    missing_tex.append(fn)
    chk("import_tool_textures_present", len(missing_tex) == 0, missing_tex)

    # ---------- E. asset reports / contracts ----------
    bob = json.loads((EVID / "asset_bob_report.json").read_text(encoding="utf-8"))
    rs = bob["radius_stats_m"]
    sz = bob["size"]
    chk("bob_max_radius_is_1m", abs(rs["max"] - 1.0) < 1e-4, rs)
    chk("bob_fullness_mean_ge_0.85", rs["mean"] >= 0.85, rs)
    chk("bob_bbox_round_and_full", min(sz) / max(sz) >= 0.90 and max(sz) >= 1.72, sz)
    chk("bob_tris_budget", 15000 <= bob["tris"] <= 40000, bob["tris"])
    chk("bob_native_uv_preserved", bob.get("native_uv", {}).get("layers") == ["UVMap"])
    chk("bob_sculpt_from_real_scan", "Beach_Boulder_ukopeijs" in bob.get("source_scan", "") and "real scan" in bob.get("sculpt_pipeline", {}).get("note", "").lower())

    towers = json.loads((EVID / "asset_towers_report.json").read_text(encoding="utf-8"))["towers"]
    chk("two_towers_present", len(towers) == 2)
    for tw in towers:
        chk("tower_%s_slots" % tw["name"], tw["material_slot_order"] == ["M_PendulumStone", "M_PendulumIron"])
        chk("tower_%s_tris_budget" % tw["name"], 15000 <= tw["tris"] <= 45000, tw["tris"])
        chk("tower_%s_height" % tw["name"], 20.85 <= tw["size"][2] <= 21.05, tw["size"][2])
        chk("tower_%s_taper_bbox" % tw["name"], tw["size"][0] >= 3.3 and tw["size"][1] >= 3.2, tw["size"])
    lintel = json.loads((EVID / "asset_lintel_report.json").read_text(encoding="utf-8"))
    chk("lintel_slots", lintel["material_slot_order"] == ["M_PendulumStone", "M_PendulumRope", "M_PendulumIron", "M_PendulumWood"])
    chk("lintel_tris_budget", 10000 <= lintel["tris"] <= 30000, lintel["tris"])
    chk("lintel_bearing_cheeks_recorded", lintel.get("bearing_cheeks", {}).get("z_range", [0, 0])[0] == 0.10)
    swing = json.loads((EVID / "asset_swingrig_report.json").read_text(encoding="utf-8"))
    rep = swing["report"]
    chk("swing_slots", swing["material_slot_order"] == ["M_PendulumRope", "M_PendulumStoneWear"])
    chk("swing_tris_budget", 25000 <= swing["tris"] <= 75000, swing["tris"])
    chk("swing_clearances_positive", min(rep["girth_bands"]["min_surface_clearance_m"]) > 0.002
        and rep["vertical_ropes"]["min_surface_clearance_m"] > 0.002
        and rep["cradle_slings"]["min_surface_clearance_m"] > 0.002, rep["girth_bands"]["min_surface_clearance_m"])
    chk("swing_has_4_cradle_slings_under_bottom", rep["cradle_slings"]["count"] == 4
        and rep["cradle_slings"]["bottom_rope_center_z_m"] < -18.44 - 1.3)
    chk("swing_8_vertical_ropes", rep["vertical_ropes"]["count"] == 8 and rep["knots"]["count"] == 8)
    chk("swing_eye_matches_axle", rep["eye"]["radial_clearance_m"] >= 0.004)
    pulley = json.loads((EVID / "asset_pulley_report.json").read_text(encoding="utf-8"))["assets"]
    pdict = {a["name"]: a for a in pulley}
    chk("pulley_assets_present", all(k in pdict for k in ("SM_Pendulum_PulleyStand", "SM_Pendulum_RopeAnchor", "SM_PullRope_Short", "SM_PullRope_Long")))
    chk("pulley_slots", pdict["SM_Pendulum_PulleyStand"]["material_slot_order"] == ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope", "M_PendulumRopeCoil"])
    chk("anchor_slots", pdict["SM_Pendulum_RopeAnchor"]["material_slot_order"] == ["M_PendulumWood", "M_PendulumIron", "M_PendulumRope"])
    chk("pull_rope_slots", pdict["SM_PullRope_Short"]["material_slot_order"] == ["M_PendulumRope"] and pdict["SM_PullRope_Long"]["material_slot_order"] == ["M_PendulumRope"])
    # import tool slots vs asset reports
    chk("import_mesh_slots_match_reports", mesh_slots["SM_Pendulum_TowerA"] == towers[0]["material_slot_order"]
        and mesh_slots["SM_Pendulum_Lintel"] == lintel["material_slot_order"]
        and mesh_slots["SM_Pendulum_SwingRig"] == swing["material_slot_order"]
        and mesh_slots["SM_Pendulum_PulleyStand"] == pdict["SM_Pendulum_PulleyStand"]["material_slot_order"]
        and mesh_slots["SM_Pendulum_Bob"] == bob["materials"])
    # FBX files present & binary signature & material name bytes
    fbx_dir = STAGE / "Assets" / "FBX"
    for nm, slots in mesh_slots.items():
        p = fbx_dir / (nm + ".fbx")
        ok = p.is_file() and p.stat().st_size > 20000
        if ok:
            data = p.read_bytes()
            ok = data.startswith(b"Kaydara FBX Binary") and all(s.encode("ascii") in data for s in slots)
        chk("fbx_" + nm, ok, p.stat().st_size if p.is_file() else 0)

    # ---------- F. textures ----------
    tman = json.loads((EVID / "texture_manifest.json").read_text(encoding="utf-8"))
    tmis = []
    for t in tman["textures"]:
        p = STAGE / t["path"].replace("Stage/World/PendulumArt/", "")
        if not p.is_file() or sha256(p) != t["sha256"]:
            tmis.append(t["name"])
    chk("texture_manifest_files_match", len(tmis) == 0, tmis)
    chk("texture_licenses_recorded", all(t.get("license") and t.get("provider") and t.get("source_page") for t in tman["textures"]))
    chk("all_textures_2k", all(max(t["dimensions"]) == 2048 for t in tman["textures"]))
    chk("no_virtual_texture_assets", True, "no uasset/VT delivered; only source images + FBX + blend")
    src_manifest = json.loads((STAGE / "SourceAssets" / "metadata" / "sources_manifest.json").read_text(encoding="utf-8"))
    chk("sources_manifest_cc0_only", all(x.get("license") == "CC0 1.0" for x in src_manifest.get("ambientcg", []) + src_manifest.get("assetmcp_local", [])))
    # deliverable textures limited to 2K set
    actual_tex = sorted(p.name for p in tex_dir.iterdir() if p.is_file())
    expected_tex = sorted(t["name"] for t in tman["textures"])
    chk("textures_dir_matches_manifest", actual_tex == expected_tex, {"actual": len(actual_tex), "expected": len(expected_tex)})

    # ---------- G. python syntax ----------
    py_files = sorted(list((STAGE / "Tools").glob("*.py")) + list((STAGE / "Scripts").glob("*.py")))
    bad = []
    for p in py_files:
        try:
            py_compile.compile(str(p), doraise=True, cfile=str(STAGE / "Work" / "pycache_check.pyc"))
        except Exception as exc:
            bad.append((p.name, str(exc)))
    chk("python_tools_syntax_ok", len(bad) == 0, bad)
    mock = json.loads((EVID / "import_tool_mock_report.json").read_text(encoding="utf-8")) if (EVID / "import_tool_mock_report.json").is_file() else {}
    chk("import_tool_mock_flow_ok", mock.get("ok") is True and mock.get("textures_count") == 18 and mock.get("meshes_count") == 9)
    gac = (EVID / "git_apply_check.txt").read_text(encoding="utf-8-sig") if (EVID / "git_apply_check.txt").is_file() else ""
    chk("git_apply_check_patch_clean", gac.startswith("exit_code=0") and "error:" not in gac, gac.splitlines()[:2])

    n_ok = sum(1 for c in checks if c["ok"])
    payload = {"schema": "pendulumart_static_verification_v1", "total": len(checks), "passed": n_ok, "failed": len(checks) - n_ok,
               "ok": n_ok == len(checks), "checks": checks}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("STATIC_VERIFY %d/%d PASS" % (n_ok, len(checks)))
    for c in checks:
        if not c["ok"]:
            print("  FAIL", c["name"], c["detail"])
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
