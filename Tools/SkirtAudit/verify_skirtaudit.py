#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for ThreeBody SkirtAudit (traveler outer-skirt cloth fix).

Checks (no UE Editor / MCP / compilation / network / project writes outside Stage):
  * baseline + control hashes (Source inl/cpp/h/Character, Guard assets, uproject, tools)
  * candidates are minimal: JSON differs from baseline only in performance.disable_cloth
    (true -> false) and truth.cloth_fix_reason; generator reproduces candidate byte-exactly
  * C++ source stays byte-identical (existing native switch maps disable_cloth to
    bAllowClothActors / bDisableClothSimulation before RegisterComponent)
  * real SK_Guard / Wuxia_Clothing / ChaosClothConfig / ChaosClothSharedSimConfig / PHYS_Guard
    evidence parsed read-only from the project assets (sections, cloth binding, 2352-vertex
    physical mesh, MaxDistance 0..100, thigh/calf capsule colliders, rest clearance)
  * updated HeroNext tools compile / checks updated to cloth-enabled; gait_probe self-test
    validates CPU skinning against asset rest geometry, synthetic walk penetration metrics,
    cloth-particle ingest metrics and contiguous run accounting
  * unified patches replay byte-exactly in an isolated git sandbox (real git apply)
  * incremental installer dry-run / apply / idempotent / conflict refusal / force+backup / restore
    in an isolated sandbox project

Writes Docs/OFFLINE_EVIDENCE.json and Docs/OFFLINE_REPORT.json inside Stage/Animation/SkirtAudit when
running in stage mode (or when Stage/Animation/SkirtAudit exists in installed mode).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT_ROOT = next(p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists())
STAGE_ROOT = None
if (len(SCRIPT.parents) > 4 and SCRIPT.parents[0].name == "SkirtAudit" and SCRIPT.parents[1].name == "Tools"
        and SCRIPT.parents[2].name == "SkirtAudit" and SCRIPT.parents[3].name == "Stage"):
    STAGE_ROOT = SCRIPT.parents[2]
MODE = "stage" if STAGE_ROOT is not None else "installed"
CAND_ROOT = STAGE_ROOT if STAGE_ROOT is not None else PROJECT_ROOT
DOCS_DIR = (STAGE_ROOT or (PROJECT_ROOT / "Stage" / "Animation" / "SkirtAudit")) / "Docs"

OVERLAY_FILES = [
    "Content/Data/threebody-hero-next.json",
    "Tools/HeroNext/build_hero_next.py",
    "Tools/HeroNext/verify_hero_next.py",
    "Tools/HeroNext/review_hero_next.py",
]
NEW_TOOL_FILES = [
    "Tools/SkirtAudit/uasset_cloth.py",
    "Tools/SkirtAudit/gait_probe.py",
    "Tools/SkirtAudit/install_skirtaudit.py",
    "Tools/SkirtAudit/verify_skirtaudit.py",
]
PATCH_NAMES = [
    "01_threebody-hero-next.json.patch",
    "02_build_hero_next.py.patch",
    "03_verify_hero_next.py.patch",
    "04_review_hero_next.py.patch",
    "05_skirtaudit_tools.patch",
]

passed = 0
failed = 0
failures: List[str] = []


def check(cond: bool, name: str, detail: Any = "") -> bool:
    global passed, failed
    if cond:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        failures.append(f"{name} :: {detail}")
        print(f"[FAIL] {name} {detail}")
    return bool(cond)


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_module(path: pathlib.Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def deep_diff(a: Any, b: Any, prefix: str = "") -> List[Tuple[str, Any, Any]]:
    out: List[Tuple[str, Any, Any]] = []
    if type(a) is not type(b):
        return [(prefix, a, b)]
    if isinstance(a, dict):
        for k in sorted(set(a.keys()) | set(b.keys())):
            p = f"{prefix}.{k}" if prefix else str(k)
            if k not in a:
                out.append((p, "<missing>", b[k]))
            elif k not in b:
                out.append((p, a[k], "<missing>"))
            else:
                out.extend(deep_diff(a[k], b[k], p))
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append((prefix, a, b))
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                out.extend(deep_diff(x, y, f"{prefix}[{i}]"))
    elif a != b:
        out.append((prefix, a, b))
    return out


def git_apply_replay(project_root: pathlib.Path, stage_root: pathlib.Path, git_exe: str) -> Tuple[bool, str]:
    base_dir = stage_root / "Baseline"
    patches_dir = stage_root / "Patches"
    with tempfile.TemporaryDirectory() as td:
        groot = pathlib.Path(td)
        try:
            subprocess.run([git_exe, "init", "-q"], cwd=groot, check=True, capture_output=True)
            # all baseline modified files at repo paths
            for rel in OVERLAY_FILES:
                src = base_dir / rel
                if not src.exists():
                    return False, f"missing baseline file {rel}"
                dst = groot / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            for pname in PATCH_NAMES:
                patch = patches_dir / pname
                if not patch.exists():
                    return False, f"missing patch {pname}"
                r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", "--check", "--whitespace=nowarn", str(patch)],
                                   cwd=groot, capture_output=True, timeout=60)
                if r.returncode != 0:
                    return False, f"git apply --check failed for {pname}: {r.stderr.decode('utf-8', 'replace')[:300]}"
                r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(patch)],
                                   cwd=groot, capture_output=True, timeout=60)
                if r.returncode != 0:
                    return False, f"git apply failed for {pname}: {r.stderr.decode('utf-8', 'replace')[:300]}"
            for rel in OVERLAY_FILES:
                staged = stage_root / rel
                got = groot / rel
                if got.read_bytes() != staged.read_bytes():
                    return False, f"patched file differs byte-exactly: {rel}"
            for rel in NEW_TOOL_FILES:
                staged = stage_root / rel
                got = groot / rel
                if not got.exists():
                    return False, f"new tool file missing after patch: {rel}"
                if got.read_bytes() != staged.read_bytes():
                    return False, f"new tool file differs byte-exactly: {rel}"
            # no Source file must have been created/modified by patches
            for p in groot.rglob("*"):
                if p.is_file() and p.parts[-4:] and "Source" in p.parts:
                    return False, f"patch unexpectedly wrote Source path {p}"
            return True, "byte-exact replay of 5 patches (4 overlay files + 4 new tools)"
        except Exception as exc:
            return False, f"git apply sandbox exception: {exc}"


def installer_sandbox(stage_root: pathlib.Path) -> Tuple[bool, str]:
    inst = stage_root / "Tools" / "SkirtAudit" / "install_skirtaudit.py"
    if not inst.exists():
        return False, f"installer missing: {inst}"
    base_dir = stage_root / "Baseline"
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td) / "project"
        backup = pathlib.Path(td) / "backup"
        root.mkdir(parents=True, exist_ok=True)
        (root / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
        for rel in OVERLAY_FILES:
            src = base_dir / rel
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        # dry run must not write
        r0 = subprocess.run([sys.executable, str(inst), "--project-root", str(root), "--stage-root", str(stage_root),
                             "--dry-run"], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r0.returncode != 0:
            return False, f"dry-run failed rc={r0.returncode}: {r0.stderr[-300:]}"
        if any((root / rel).exists() for rel in NEW_TOOL_FILES) or (root / "docs/UE5/SKIRTAUDIT.md").exists():
            return False, "dry-run wrote files"
        # apply with docs
        r1 = subprocess.run([sys.executable, str(inst), "--project-root", str(root), "--stage-root", str(stage_root),
                             "--backup-dir", str(backup), "--apply", "--with-docs"],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r1.returncode != 0:
            return False, f"apply failed rc={r1.returncode}: {r1.stderr[-300:]}"
        for rel in OVERLAY_FILES + NEW_TOOL_FILES:
            if sha256(root / rel) != sha256(stage_root / rel):
                return False, f"installed file mismatch: {rel}"
        if (root / "docs/UE5/SKIRTAUDIT.md").exists():
            if sha256(root / "docs/UE5/SKIRTAUDIT.md") != sha256(stage_root / "Docs/SKIRTAUDIT.md"):
                return False, "installed docs mismatch"
        else:
            return False, "docs not installed with --with-docs"
        bdirs = sorted(backup.glob("*"))
        if not bdirs or not (bdirs[0] / "install_manifest.json").exists():
            return False, "backup manifest missing"
        # idempotent
        r2 = subprocess.run([sys.executable, str(inst), "--project-root", str(root), "--stage-root", str(stage_root),
                             "--backup-dir", str(backup), "--apply", "--with-docs"],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r2.returncode != 0 or "already installed" not in (r2.stdout + r2.stderr).lower():
            return False, f"idempotent apply failed: {r2.stdout[-200:]} {r2.stderr[-200:]}"
        # conflict refusal on divergent modified file
        cfg = root / "Content/Data/threebody-hero-next.json"
        cfg.write_text("// user modified\n", encoding="utf-8")
        r3 = subprocess.run([sys.executable, str(inst), "--project-root", str(root), "--stage-root", str(stage_root),
                             "--apply"], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r3.returncode == 0:
            return False, "installer did not refuse divergent target"
        # restore first backup should restore baseline byte-exact and remove new files/docs
        r4 = subprocess.run([sys.executable, str(inst), "--project-root", str(root), "--restore-backup",
                             str(bdirs[0])], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r4.returncode != 0:
            return False, f"restore failed: {r4.stderr[-300:]}"
        for rel in OVERLAY_FILES:
            if not (root / rel).exists() or sha256(root / rel) != sha256(base_dir / rel):
                return False, f"restored file differs from baseline: {rel}"
        for rel in NEW_TOOL_FILES:
            if (root / rel).exists():
                return False, f"restored project still has new file: {rel}"
        if (root / "docs/UE5/SKIRTAUDIT.md").exists():
            return False, "restored project still has installed docs"
        # force overwrite path + restore (fresh sandbox)
        root2 = pathlib.Path(td) / "project2"
        backup2 = pathlib.Path(td) / "backup2"
        shutil.copytree(root, root2)
        (root2 / "Content/Data/threebody-hero-next.json").write_text("// divergent\n", encoding="utf-8")
        before_div = (root2 / "Content/Data/threebody-hero-next.json").read_bytes()
        r5 = subprocess.run([sys.executable, str(inst), "--project-root", str(root2), "--stage-root", str(stage_root),
                             "--backup-dir", str(backup2), "--apply", "--force"],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r5.returncode != 0:
            return False, f"force apply failed: {r5.stderr[-300:]}"
        b2 = sorted(backup2.glob("*"))
        if not b2:
            return False, "force backup missing"
        r6 = subprocess.run([sys.executable, str(inst), "--project-root", str(root2), "--restore-backup",
                             str(b2[0])], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r6.returncode != 0 or (root2 / "Content/Data/threebody-hero-next.json").read_bytes() != before_div:
            return False, "force backup restore did not restore divergent file byte-exact"
    return True, "dry-run/apply+docs/idempotent/conflict refusal/restore/force+restore all pass"


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verifier for ThreeBody SkirtAudit")
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    print(f"mode={MODE} project={PROJECT_ROOT} candidate_root={CAND_ROOT}")
    base_dir = (STAGE_ROOT or (PROJECT_ROOT / "Stage/Animation/SkirtAudit")) / "Baseline"
    bh_path = base_dir / "baseline_hashes.json"
    check(bh_path.exists(), "baseline_hashes.json present", str(bh_path))
    if not bh_path.exists():
        return 1
    bh = json.loads(bh_path.read_text(encoding="utf-8"))
    files_meta = bh.get("files", {})
    controls_meta = bh.get("controls", {})

    # ------------------------------------------------------------------ baseline / control hashes
    for rel, meta in files_meta.items():
        p = base_dir / rel
        check(p.exists(), f"baseline snapshot present {rel}", str(p))
        if p.exists():
            check(sha256(p) == meta["sha256"], f"baseline snapshot hash matches manifest {rel}", sha256(p)[:16])
    for rel, meta in controls_meta.items():
        p = PROJECT_ROOT / rel
        if meta.get("missing"):
            continue
        ok = p.exists() and sha256(p) == meta["sha256"]
        check(ok, f"control file unchanged {rel}", {"exists": p.exists(), "sha": sha256(p)[:16] if p.exists() else None})

    # candidate files exist
    for rel in OVERLAY_FILES:
        check((CAND_ROOT / rel).exists(), f"candidate overlay file present {rel}", str(CAND_ROOT / rel))
    # installed mode target equality; stage mode project is baseline or candidate
    for rel in OVERLAY_FILES:
        cand_p = CAND_ROOT / rel
        proj_p = PROJECT_ROOT / rel
        if not cand_p.exists() or not proj_p.exists():
            continue
        if MODE == "installed":
            check(sha256(proj_p) == sha256(cand_p), f"installed target equals candidate {rel}")
        else:
            check(sha256(proj_p) in (sha256(base_dir / rel), sha256(cand_p)),
                  f"project file is baseline or candidate {rel}", sha256(proj_p)[:16])

    # ------------------------------------------------------------------ minimal config diff + generator
    base_cfg_p = base_dir / "Content/Data/threebody-hero-next.json"
    cand_cfg_p = CAND_ROOT / "Content/Data/threebody-hero-next.json"
    base_cfg = json.loads(base_cfg_p.read_text(encoding="utf-8"))
    cand_cfg = json.loads(cand_cfg_p.read_text(encoding="utf-8"))
    diff = deep_diff(base_cfg, cand_cfg)
    diff_paths = sorted(p for p, _, _ in diff)
    check(diff_paths == ["performance.disable_cloth", "truth.cloth_fix_reason"],
          "config differs from baseline only in performance.disable_cloth + truth.cloth_fix_reason", diff_paths)
    check(base_cfg.get("performance", {}).get("disable_cloth") is True
          and cand_cfg.get("performance", {}).get("disable_cloth") is False,
          "performance.disable_cloth switches true -> false")
    check(isinstance(cand_cfg.get("truth", {}).get("cloth_fix_reason"), str)
          and "disable_cloth" in cand_cfg["truth"]["cloth_fix_reason"],
          "truth.cloth_fix_reason documents the cloth fix + rollback")
    build_p = CAND_ROOT / "Tools/HeroNext/build_hero_next.py"
    build_mod = load_module(build_p, "skirtaudit_build_hero_next")
    gen_cfg = build_mod.build_config()
    check(gen_cfg == cand_cfg, "config reproducible from candidate build_hero_next.py")
    check((json.dumps(gen_cfg, ensure_ascii=False, indent=2) + "\n").encode("utf-8") == cand_cfg_p.read_bytes(),
          "build_hero_next.py serializes candidate JSON byte-exactly")
    check(build_mod.build_config()["performance"]["disable_cloth"] is False,
          "build_hero_next.py default disable_cloth is False")
    # baseline build had True (sanity)
    if (base_dir / "Tools/HeroNext/build_hero_next.py").exists():
        base_build = load_module(base_dir / "Tools/HeroNext/build_hero_next.py", "skirtaudit_base_build_hero_next")
        check(base_build.build_config()["performance"]["disable_cloth"] is True,
              "baseline build_hero_next.py had disable_cloth=True (diff context confirmed)")

    # ------------------------------------------------------------------ C++ controls / native switch
    inl_p = PROJECT_ROOT / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    inl_text = inl_p.read_text(encoding="utf-8-sig")
    check(sha256(inl_p) == files_meta["Source/ThreeBody/ThreeBodyHeroGuardPass.inl"]["sha256"],
          "ThreeBodyHeroGuardPass.inl byte-identical (no C++ change / no compile needed)")
    a = inl_text.find("Body->bAllowClothActors = !Config.Perf.bDisableCloth;")
    b = inl_text.find("Body->bDisableClothSimulation = Config.Perf.bDisableCloth;")
    reg = inl_text.find("Body->RegisterComponent();", max(0, a))
    check(a >= 0 and b > a and reg > b, "C++ native cloth switch assigned from Perf.bDisableCloth before RegisterComponent")
    check('ReadBool(*PerfObj, TEXT("disable_cloth"), Out.Perf.bDisableCloth);' in inl_text,
          "C++ reads performance.disable_cloth")
    check('cloth_disabled=%d' in inl_text, "HERO_BUILD logs cloth_disabled flag")
    # candidate only lives under Stage: no Source copies in stage root
    stage_carry_root = STAGE_ROOT if STAGE_ROOT is not None else (PROJECT_ROOT / "Stage/Animation/SkirtAudit")
    check(not (stage_carry_root / "Source").exists(), "stage overlay carries no Source files")

    # ------------------------------------------------------------------ updated HeroNext tools
    verify_txt = (CAND_ROOT / "Tools/HeroNext/verify_hero_next.py").read_text(encoding="utf-8")
    review_txt = (CAND_ROOT / "Tools/HeroNext/review_hero_next.py").read_text(encoding="utf-8")
    for p, txt, label in ((CAND_ROOT / "Tools/HeroNext/verify_hero_next.py", verify_txt, "verify_hero_next.py"),
                          (CAND_ROOT / "Tools/HeroNext/review_hero_next.py", review_txt, "review_hero_next.py"),
                          (CAND_ROOT / "Tools/HeroNext/build_hero_next.py", build_p.read_text(encoding="utf-8"), "build_hero_next.py")):
        try:
            compile(txt, str(p), "exec")
            check(True, f"{label} compiles offline")
        except Exception as exc:
            check(False, f"{label} compiles offline", str(exc))
    check('perf["disable_cloth"] is False' in verify_txt and "uasset_cloth.py" in verify_txt
          and "collect_evidence" in verify_txt and "SkirtAudit" in verify_txt,
          "verify_hero_next.py updated to cloth-enabled + real asset evidence")
    check("Body cloth simulation enabled" in review_txt and "get_clothing_simulation_interactor" in review_txt
          and "cloth_disabled=0" in review_txt and "Wuxia_Clothing" in review_txt,
          "review_hero_next.py checks active cloth interactor + HERO_BUILD cloth_disabled=0")
    check("StopPIE" not in review_txt and "StartPIE" not in review_txt and "CompileLiveCoding" not in review_txt
          and "subprocess" not in review_txt and "os.system" not in review_txt,
          "review_hero_next.py never stops/starts PIE, compiles or launches processes")

    # run updated verify_hero_next.py in stage mode (skip legacy sandbox for speed but keep its real checks)
    try:
        proc = subprocess.run([sys.executable, str(CAND_ROOT / "Tools/HeroNext/verify_hero_next.py"),
                               "--skip-sandbox", "--report", str(pathlib.Path(tempfile.gettempdir()) / "skirtaudit_verify_hero_next.json")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        ok = proc.returncode == 0 and "RESULT: PASS" in proc.stdout
        check(ok, "updated verify_hero_next.py passes in stage mode", (proc.stdout + proc.stderr)[-500:])
    except Exception as exc:
        check(False, "updated verify_hero_next.py passes in stage mode", str(exc))

    # ------------------------------------------------------------------ real asset evidence
    uc_p = CAND_ROOT / "Tools/SkirtAudit/uasset_cloth.py"
    gp_p = CAND_ROOT / "Tools/SkirtAudit/gait_probe.py"
    check(uc_p.exists() and gp_p.exists(), "SkirtAudit parser + gait probe present in candidate tools")
    ucmod = load_module(uc_p, "skirtaudit_uasset_cloth")
    ev = ucmod.collect_evidence(PROJECT_ROOT)
    skv = ev["sk_guard"]
    cav = skv["cloth_asset"]
    pmv = cav["physical_mesh"]
    phv = ev["phys_guard"]
    rc = ev["rest_clearance"]
    check([m["material"] for m in skv["material_slots"]]
          == ["MI_Guard_Skirt", "M_Transparent", "MI_Guard_Pants", "MI_Guard_Clo", "MI_Guard_Weapon", "MI_Guard_Misc"],
          "SK_Guard 6 finished material slots (MI_Guard_Skirt first)", [m["material"] for m in skv["material_slots"]])
    s0 = skv["sections"][0]
    check(skv["totals"]["section_count"] == 6 and skv["totals"]["vertices"] == 77632
          and skv["totals"]["triangles"] == 125362 and skv["totals"]["index_buffer_count"] == 376086
          and skv["totals"]["active_bone_indices_count"] == 143,
          "SK_Guard LOD0 6 sections/77632 verts/125362 tris/376086 indices", skv["totals"])
    check(s0["material"] == "MI_Guard_Skirt" and s0["num_vertices"] == 11218 and s0["num_triangles"] == 18966
          and s0["cloth_mapping_lods"] == [56090] and s0["correspond_cloth_asset_index"] == 0
          and s0["clothing_asset_guid"] == cav["asset_guid"] and s0["clothing_asset_lod_index"] == 0
          and s0["bone_map_length"] == 78 and s0["max_bone_influences"] == 12,
          "SK_Guard section 0 cloth-driven outer skirt (11218 verts, 5x cloth mappings, Wuxia GUID/LOD0)",
          {k: s0[k] for k in ("num_vertices", "num_triangles", "cloth_mapping_lods", "correspond_cloth_asset_index", "clothing_asset_guid")})
    check(cav["asset_guid"] == "3327ce3a5f3f7845ac0df51ae3f6d182" and cav["physics_asset"] == "PHYS_Guard"
          and cav["reference_bone_index"] == 1 and cav["reference_bone_name"] == "pelvis"
          and cav["used_bone_count"] == 78 and cav["used_bone_indices_match_skeleton_names"] is True
          and cav["lod_map"] == [0] and cav["lod_data_count"] == 1,
          "Wuxia_Clothing metadata: GUID/PHYS_Guard/pelvis refbone/78 used bones/LodMap[0]")
    check(pmv["vertices"] == 2352 and pmv["normals"] == 2352 and pmv["indices"] == 13200
          and pmv["triangles"] == 4400 and pmv["max_bone_weights"] == 12 and pmv["num_fixed_verts"] == 0
          and pmv["bone_data_vertices"] == 2352 and pmv["bone_data_weight_errors"] == 0
          and pmv["bone_data_max_nonzero_influences"] == 12,
          "Wuxia_Clothing physical mesh 2352 verts/4400 tris/clean 12-influence weights", pmv.get("bounds"))
    wm1 = pmv["weight_maps"]["1"]
    check(set(pmv["weight_maps"].keys()) == {"1", "2", "3", "4"} and wm1["num_values"] == 2352
          and wm1["min"] == 0.0 and wm1["max"] == 100.0 and wm1["zeros"] == 273 and wm1["positive"] == 2079
          and abs(wm1["mean"] - 65.9369) < 0.05
          and all(pmv["weight_maps"][k]["num_values"] == 0 for k in ("2", "3", "4")),
          "MaxDistance weight map: 2352 values, 0..100, 273 kinematic / 2079 dynamic; other maps empty", wm1)
    pw = pmv["point_weight_maps"]
    check(len(pw) == 1 and pw[0]["target"] == "MaxDistance" and pw[0]["enabled"] is True
          and pw[0]["num_values"] == 2352 and pw[0]["values_equal_weightmap_1"] is True
          and pmv["point_weight_maps_equal_weightmap_1"] is True,
          "editable PointWeightMaps has 1 enabled MaxDistance map equal to runtime map")
    lf = pmv["lod_flags"]
    check(lf["bUseMultipleInfluences"] is True and abs(lf["SkinningKernelRadius"] - 100.0) < 1e-6
          and lf["bSmoothTransition"] is True
          and pmv["tethers"]["GeodesicTethers"]["tethers"] == 1871
          and pmv["tethers"]["EuclideanTethers"]["tethers"] == 0,
          "Wuxia_Clothing LOD0: multiple influences/kernel 100/smooth transition/geodesic tethers 1871",
          {"flags": lf, "tethers": pmv["tethers"]})
    ws = pmv["cloth_weight_sums_by_group"]
    check(abs(ws.get("skirt", 0) - 1473.22) < 0.5 and abs(ws.get("front", 0) - 307.28) < 0.5
          and abs(ws.get("pelvis", 0) - 303.93) < 0.5 and abs(ws.get("thigh", 0) - 160.46) < 0.5
          and abs(ws.get("spine", 0) - 107.11) < 0.5 and ws.get("calf", 0) < 0.2,
          "cloth physical weights concentrated on skirt/front/pelvis/thigh/spine", ws)
    cc = skv["cloth_configs"]["ChaosClothConfig"]
    sc = skv["cloth_configs"]["ChaosClothSharedSimConfig"]
    cov = cc["overrides"]
    ceff = cc["effective"]
    sov = sc["overrides"]
    seff = sc["effective"]
    check(set(cov.keys()) == {"bUseBendingElements", "CollisionThickness", "FrictionCoefficient", "bUseCCD",
                              "DampingCoefficient", "AnimDriveStiffness"}
          and cov["bUseBendingElements"] is True and abs(cov["CollisionThickness"] - 3.0) < 1e-6
          and abs(cov["FrictionCoefficient"] - 0.0) < 1e-6 and cov["bUseCCD"] is True
          and abs(cov["DampingCoefficient"] - 0.05) < 1e-6 and cov["AnimDriveStiffness"] == {"Low": 0.4}
          and ceff["AnimDriveStiffness"] == {"Low": 0.4, "High": 1.0},
          "ChaosClothConfig overrides match parsed asset (thickness 3, CCD, friction 0, damping .05, anim drive .4..1)", cov)
    check(ceff["bUseLegacyBackstop"] is False and ceff["bUseSelfCollisions"] is False
          and ceff["bUseSelfCollisionSpheres"] is False and abs(ceff["Density"] - 0.35) < 1e-6
          and ceff["bUseGeodesicDistance"] is True
          and ceff["EdgeStiffnessWeighted"] == {"Low": 1.0, "High": 1.0},
          "ChaosClothConfig effective defaults: density .35/geodesic/no self-collision", ceff["Density"])
    check(sov == {"IterationCount": 2} and seff["MaxIterationCount"] == 10 and seff["SubdivisionCount"] == 1
          and seff["bUseLocalSpaceSimulation"] is True and seff["bUseXPBDConstraints"] is False,
          "ChaosClothSharedSimConfig: 2 iterations/max 10/1 substep/local-space simulation", {"overrides": sov})
    check(phv["body_count"] == 22 and phv["shape_count"] == 23 and phv["bones_without_requested_colliders"] == []
          and len(phv["leg_capsules"]) == 4 and len(phv["pelvis_capsules"]) == 2
          and [c["bone"] for c in phv["leg_capsules"]] == ["thigh_l", "calf_l", "thigh_r", "calf_r"]
          and abs(phv["leg_capsules"][0]["radius"] - 9.75) < 1e-3
          and abs(phv["leg_capsules"][1]["radius"] - 10.0) < 1e-3
          and abs(phv["leg_capsules"][2]["radius"] - 9.75) < 1e-3
          and abs(phv["leg_capsules"][3]["radius"] - 10.5) < 1e-3,
          "PHYS_Guard 22 bodies/23 shapes with thigh+calf Sphyl colliders (radii 9.75/10/9.75/10.5)", phv["body_count"])
    check(rc["cloth_physical_mesh"]["penetrating_gt_0cm"] == 0
          and abs(rc["cloth_physical_mesh"]["min_cm"] - 1.904) < 0.05
          and rc["cloth_physical_mesh"]["near_within_3cm"] == 65
          and rc["render_section0_MI_Guard_Skirt"]["penetrating_gt_0cm"] == 0
          and abs(rc["render_section0_MI_Guard_Skirt"]["min_cm"] - 0.978) < 0.05
          and rc["render_section0_MI_Guard_Skirt"]["near_within_3cm"] == 405
          and rc["render_section1_M_Transparent"]["near_within_3cm"] == 65,
          "rest-pose clearance clean: cloth min 1.90cm, section0 min 0.98cm, 0 inside leg capsules",
          {"cloth": rc["cloth_physical_mesh"], "section0": rc["render_section0_MI_Guard_Skirt"]})

    # ------------------------------------------------------------------ gait_probe self-test
    try:
        proc = subprocess.run([sys.executable, str(gp_p), "--project-root", str(PROJECT_ROOT), "--self-test"],
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        st = json.loads(proc.stdout)
        ok = proc.returncode == 0 and st.get("ok") is True and st.get("failed") == 0
        check(ok, f"gait_probe.py self-test passes ({st.get('passed')}/{st.get('passed', 0) + st.get('failed', 0)})",
              [c["name"] for c in st.get("checks", []) if not c["pass"]])
    except Exception as exc:
        check(False, "gait_probe.py self-test passes", str(exc))
    gp_txt = gp_p.read_text(encoding="utf-8")
    check("StartPIE" not in gp_txt and "StopPIE" not in gp_txt and "CompileLiveCoding" not in gp_txt
          and "AllowStandalone" not in gp_txt and "subprocess" not in gp_txt,
          "gait_probe.py never starts/stops PIE, compiles, launches processes or requests standalone")
    check("register_slate_post_tick_callback" in gp_txt and "execute_python" in gp_txt and "apply_input" in gp_txt
          and "ResidentReview" in gp_txt,
          "gait_probe.py uses official MCP Python/Input + Slate post-tick callback only")
    check("get_clothing_simulation_interactor" in gp_txt and "get_num_dynamic_particles" in gp_txt
          and "get_simulation_time" in gp_txt and "cloth_positions_world" in gp_txt,
          "gait_probe.py samples interactor telemetry + supports true cloth particle ingest")

    # ------------------------------------------------------------------ docs / patches / installer
    for rel in NEW_TOOL_FILES[2:]:
        check((CAND_ROOT / rel).exists(), f"candidate new tool exists {rel}")
    for rel in NEW_TOOL_FILES:
        p = CAND_ROOT / rel
        if p.exists():
            try:
                compile(p.read_text(encoding="utf-8"), str(p), "exec")
                check(True, f"{rel} compiles offline")
            except Exception as exc:
                check(False, f"{rel} compiles offline", str(exc))
    if MODE == "stage":
        docs_ok = (CAND_ROOT / "Docs/SKIRTAUDIT.md").exists() and (CAND_ROOT / "README.md").exists()
        draft_ok = (CAND_ROOT / "Docs/CLOTH_DIAG_DRAFT.md").exists()
    else:
        docs_ok = (PROJECT_ROOT / "docs/UE5/SKIRTAUDIT.md").exists() and (PROJECT_ROOT / "Stage/Animation/SkirtAudit/README.md").exists()
        draft_ok = (PROJECT_ROOT / "Stage/Animation/SkirtAudit/Docs/CLOTH_DIAG_DRAFT.md").exists()
    check(docs_ok, "SkirtAudit docs + README present")
    check(draft_ok, "optional cloth particle diagnostic draft present")

    git_exe = shutil.which("git")
    check(bool(git_exe), "git executable available for patch replay")
    if git_exe and STAGE_ROOT is not None:
        ok, detail = git_apply_replay(PROJECT_ROOT, STAGE_ROOT, git_exe)
        check(ok, "5 unified patches replay byte-exactly via real git apply", detail)
    elif git_exe:
        # installed mode: replay patches against project baseline stage if present
        st = PROJECT_ROOT / "Stage/Animation/SkirtAudit"
        if st.exists():
            ok, detail = git_apply_replay(PROJECT_ROOT, st, git_exe)
            check(ok, "5 unified patches replay byte-exactly via real git apply", detail)
    stage_for_inst = STAGE_ROOT if STAGE_ROOT is not None else PROJECT_ROOT / "Stage/Animation/SkirtAudit"
    if stage_for_inst.exists():
        ok, detail = installer_sandbox(stage_for_inst)
        check(ok, "installer sandbox (dry-run/apply+docs/idempotent/conflict/force/restore) passes", detail)

    # write refreshed evidence + offline report inside Stage/Animation/SkirtAudit only
    try:
        if STAGE_ROOT is not None or (PROJECT_ROOT / "Stage/Animation/SkirtAudit").exists():
            DOCS_DIR.mkdir(parents=True, exist_ok=True)
            if STAGE_ROOT is not None:
                (DOCS_DIR / "OFFLINE_EVIDENCE.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        check(False, "write OFFLINE_EVIDENCE.json under Stage/Animation/SkirtAudit", str(exc))

    report = {
        "schema": 1,
        "pass": "SKIRT_AUDIT",
        "mode": MODE,
        "projectRoot": str(PROJECT_ROOT),
        "candidateRoot": str(CAND_ROOT),
        "completedAt": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "passed": passed,
        "failed": failed,
        "failures": failures,
        "hashes": {
            "baseline": {rel: meta.get("sha256") for rel, meta in files_meta.items()},
            "candidate": {rel: sha256(CAND_ROOT / rel) for rel in OVERLAY_FILES + NEW_TOOL_FILES if (CAND_ROOT / rel).exists()},
            "controls": {rel: meta.get("sha256") for rel, meta in controls_meta.items()},
        },
        "evidenceSummary": {
            "sk_guard_sections": skv["totals"]["section_count"],
            "sk_guard_vertices": skv["totals"]["vertices"],
            "sk_guard_triangles": skv["totals"]["triangles"],
            "section0_vertices": s0["num_vertices"],
            "section0_cloth_mappings": s0["cloth_mapping_lods"],
            "cloth_asset_guid": cav["asset_guid"],
            "cloth_physical_vertices": pmv["vertices"],
            "cloth_physical_triangles": pmv["triangles"],
            "cloth_max_distance": {"min": wm1["min"], "max": wm1["max"], "zeros": wm1["zeros"], "positive": wm1["positive"], "mean": wm1["mean"]},
            "chaos_cloth_overrides": cov,
            "chaos_shared_overrides": sov,
            "phys_guard_bodies": phv["body_count"],
            "phys_guard_shapes": phv["shape_count"],
            "leg_capsules": phv["leg_capsules"],
            "rest_clearance": {k: v for k, v in rc.items() if k not in ("definition", "leg_capsules")},
        },
        "notes": [
            "Offline only: no UE/MCP/PIE/Live Coding/compile executed.",
            "Core merge fix is the JSON switch performance.disable_cloth=false; C++/assets/animation/lighting untouched.",
            "Real in-PIE cloth activation and visual clearance must be verified later via review_hero_next.py + gait_probe.py.",
        ],
    }
    out = pathlib.Path(args.report) if args.report else (DOCS_DIR / "OFFLINE_REPORT.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} passed={passed} failed={failed}")
    print(f"report: {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
