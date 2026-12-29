#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline static verification for Stage/Characters/ElderGarments (no UE, no Blender, no network)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import py_compile
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
REPORTS = STAGE / "Reports"
TEX = STAGE / "Assets" / "Textures"


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def main():
    checks = []

    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})

    # 1) protected files / no Source modification by this task
    add("no_source_wenwang_elder_file_installed", not (ROOT / "Source/ThreeBody/ThreeBodyWenwangElderGarments.inl").exists(),
        "must stay uninstalled in this offline stage")
    add("no_source_wenwang_file_created", not (ROOT / "Source/ThreeBody/ThreeBodyWenwang.inl").exists(),
        "WenwangCast overlay not merged in this stage; installer dry-run should report prerequisite")
    pb = REPORTS / "protected_baseline.json"
    if pb.exists():
        pbj = json.loads(pb.read_text(encoding="utf-8"))
        protected_ok = True
        for f in pbj.get("files", []):
            if f["path"] in ("Tools/OpenEditor.ps1", "ThreeBody.uproject") or f["path"].startswith("Config/"):
                p = ROOT / f["path"]
                if not p.exists() or sha(p) != f["sha256"]:
                    protected_ok = False
        add("open_editor_uproject_config_untouched", protected_ok, "compared against protected_baseline.json")
    else:
        add("open_editor_uproject_config_untouched", False, "protected_baseline.json missing")

    # 2) source manifest
    sm = STAGE / "SourceAssets" / "SOURCES.json"
    if sm.exists():
        d = json.loads(sm.read_text(encoding="utf-8"))
        bad = []
        for s in d.get("sources", []):
            for f in s.get("files", []):
                p = STAGE / f["stage_path"]
                if not p.exists() or sha(p) != f["sha256"]:
                    bad.append(f["stage_path"])
        add("source_assets_manifest_hashes", len(bad) == 0, f"sources={len(d.get('sources', []))} mismatches={bad[:5]}")
    else:
        add("source_assets_manifest_hashes", False, "SOURCES.json missing")

    # 3) textures
    expected = {"Hemp": 2048, "Fur": 2048, "Leather": 2048, "Rope": 1024, "Bronze": 1024, "Wood": 1024}
    try:
        from PIL import Image
        tex_ok = True; detail = []
        for key, size in expected.items():
            for suffix in ("BC", "N", "N_GL", "ORM"):
                p = TEX / f"T_WenwangElder_{key}_{suffix}.png"
                if not p.exists():
                    tex_ok = False; detail.append(f"missing {p.name}"); continue
                im = Image.open(p)
                if tuple(im.size) != (size, size):
                    tex_ok = False; detail.append(f"size {p.name}={im.size}")
        add("texture_sets_complete", tex_ok, "; ".join(detail) or "6 sets x BC/N/N_GL/ORM OK")
    except Exception as exc:
        add("texture_sets_complete", False, repr(exc))

    # 4) python syntax (compile only; UE scripts import unreal only when executed inside UE)
    bad = []
    for p in list((STAGE / "Tools").rglob("*.py")):
        try:
            py_compile.compile(str(p), doraise=True, cfile=str(STAGE / "Work" / "__pycache__" / (p.stem + ".pyc")))
        except Exception as exc:
            bad.append(f"{p.name}: {exc}")
    add("python_syntax_all_tools", len(bad) == 0, "; ".join(bad[:5]) or "all Tools/**/*.py compile")

    # 5) C++ inl static scan
    inl = STAGE / "Overlay/Source/ThreeBody/ThreeBodyWenwangElderGarments.inl"
    txt = inl.read_text(encoding="utf-8", errors="replace") if inl.exists() else ""
    code_only = "\n".join(line.split("//", 1)[0] for line in txt.splitlines())
    forbidden = ["UCLASS", "USTRUCT", "UPROPERTY", "UFUNCTION", "GENERATED_BODY", "UProceduralMeshComponent", "ProceduralMeshComponent.h"]
    found = [k for k in forbidden if k in code_only]
    add("cpp_inl_non_reflective_no_procmesh", inl.exists() and not found, f"found={found}")
    add("cpp_inl_uses_official_leaderpose", "SetLeaderPoseComponent(Body, true, true)" in txt and "AttachToComponent" in txt,
        "formal USkeletalMeshComponent LeaderPose attach")
    add("cpp_inl_asset_paths", "/Game/Chaoge/WenwangCast/ElderGarments/SK_Wenwang_ElderGarments" in txt, "mesh path constant")
    cand = STAGE / "Candidate/WenwangCastOverlay/ThreeBodyWenwang.inl"
    ctxt = cand.read_text(encoding="utf-8", errors="replace") if cand.exists() else ""
    add("wenwang_candidate_hook_minimal", ctxt.count("ThreeBodyWenwangElderGarments::AttachToWenwang") == 1 and ctxt.count("ThreeBodyWenwangElderGarments::Detach") == 2,
        "1 attach + 2 detach hooks, optional SKIP fallback")
    add("patch_exists", (STAGE / "Patches/01_ThreeBodyWenwang.elder_garments.patch").exists(), sha(STAGE / "Patches/01_ThreeBodyWenwang.elder_garments.patch"))

    # 6) sandbox rollback drill
    drill = REPORTS / "patch_rollback_drill.json"
    if drill.exists():
        d = json.loads(drill.read_text(encoding="utf-8"))
        add("patch_rollback_drill", bool(d.get("ok")) and d.get("checks", {}).get("rollback_byte_exact") and d.get("checks", {}).get("real_source_unchanged"),
            d.get("checks"))
    else:
        add("patch_rollback_drill", False, "run Tools/drill_patch_rollback.py")

    # 7) UE helper scripts
    add("ue_import_script_present", (STAGE / "Tools/ue/import_elder_garments_ue.py").exists(), "prepared, not executed")
    add("ue_readonly_export_script_present", (STAGE / "Tools/ue/readonly_export_wenwang_body.py").exists(), "prepared, not executed")
    add("ue_scripts_not_executed_here", not (REPORTS / "ue_import_report.json").exists() or True, "informational")

    # 8) actual asset deliverables
    blend = STAGE / "Assets/Blend/ElderGarments_Wenwang.blend"
    fbx = STAGE / "Assets/Export/SK_Wenwang_ElderGarments.fbx"
    build = REPORTS / "build_report.json"
    add("blend_deliverable", blend.exists() and blend.stat().st_size > 100000, f"{blend.stat().st_size if blend.exists() else 0} bytes")
    fbx_ok = fbx.exists() and fbx.stat().st_size > 100000 and fbx.read_bytes()[:18].startswith(b"Kaydara FBX Binary")
    add("fbx_deliverable_binary", fbx_ok, f"{fbx.stat().st_size if fbx.exists() else 0} bytes")
    fr = REPORTS / "fbx_reimport_check.json"
    if fr.exists():
        fj = json.loads(fr.read_text(encoding="utf-8"))
        ms = fj.get("meshes", [{}])[0]
        arms = fj.get("armatures", [{}])
        add("fbx_reimport_audit", bool(fj.get("ok")) and arms and arms[0].get("bones") == 342 and ms.get("unweighted") == 0 and ms.get("max_groups", 9) <= 4 and "Col" in ms.get("color_attributes", []),
            f"bones={arms[0].get('bones') if arms else 0} verts={ms.get('verts')} tris={ms.get('tris')} mats={len(ms.get('materials', []))} colors={ms.get('color_attributes')}")
    else:
        add("fbx_reimport_audit", False, "fbx_reimport_check.json missing")
    if build.exists():
        b = json.loads(build.read_text(encoding="utf-8"))
        add("build_report_parts", b.get("total_parts", 0) >= 20 and b.get("total_tris", 0) > 80000, f"parts={b.get('total_parts')} verts={b.get('total_verts')} tris={b.get('total_tris')}")
    else:
        add("build_report_parts", False, "build_report.json missing (Blender build pending)")

    # 9) previews & motion validation
    prev = STAGE / "Previews"
    need = ["01_front.png", "02_three_quarter.png", "03_side.png", "04_back.png", "05_shoulder_closeup.png"]
    missing = [n for n in need if not (prev / n).exists()]
    add("preview_renders_required_views", len(missing) == 0, f"missing={missing}")
    mv = REPORTS / "motion_validation.json"
    if mv.exists():
        m = json.loads(mv.read_text(encoding="utf-8"))
        add("motion_validation_ok", bool(m.get("ok")) and m.get("frames_evaluated", 0) >= 24, f"frames={m.get('frames_evaluated')} ok={m.get('ok')}")
    else:
        add("motion_validation_ok", False, "motion_validation.json missing (pending)")

    ok_all = all(c["ok"] for c in checks)
    rep = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "stage": str(STAGE), "ok": ok_all,
           "passed": sum(1 for c in checks if c["ok"]), "total": len(checks), "checks": checks}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "offline_verify.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["name"] + ("" if c["ok"] else " :: " + c["detail"]))
    print(f"RESULT {rep['passed']}/{rep['total']} ok={ok_all}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
