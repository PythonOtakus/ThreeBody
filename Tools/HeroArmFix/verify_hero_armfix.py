#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for ThreeBody HeroArmFix (data-only hero arms/darkness fix).

Runs without Unreal Editor / MCP / git mutation / compiling / launching anything.
Works in two modes:
  * stage     : python Stage\\Characters\\HeroArmFix\\Tools\\HeroArmFix\\verify_hero_armfix.py
                (candidate = Stage/Characters/HeroArmFix/**, project may still be pre-merge baseline)
  * installed : python Tools\\HeroArmFix\\verify_hero_armfix.py
                (candidate = project files; must equal Stage/Characters/HeroArmFix staged files)

Validated items (offline only):
  1. baseline files/hashes & applicability (never touches unrelated controls)
  2. config minimal-diff contract (only appearance.materials override lists + truth changed;
     animation/expression/performance/assets/skeleton untouched) + deterministic builder replay
  3. simulated material-setup call counts (0 body/head/hair MIDs, 0 hidden slots, 0 body RTs;
     accessories keep 1.5 MiB RT instead of 17.5 MiB)
  4. C++ control invariants (ThreeBodyHeroGuardPass.inl / cpp / headers byte-unchanged,
     crash-path pose tokens absent, native AnimationSingleNode path intact)
  5. read-only uasset evidence: SK_Guard material slot order + empty LODMaterialMap,
     MI_Guard_Head / MI_Guard_Hair / MI_Guard_Face_Eyelashes finished overrides,
     MF_skin_globalAdjustmentsPostBake parameter defaults (Saturation default 0.0)
  6. saved PIE review evidence (if present): old hero Body/Head/Grooms MID + hidden slot index 4,
     guard Body/Head default materials contrast
  7. unified patches replay byte-exactly via git apply in temp repo (no Source patch)
  8. installer sandbox: dry-run/apply/idempotent/conflict refuse/force+backup/restore/docs
  9. staged Python syntax compile + legacy updated verify_hero_next.py run in a temp report
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import time
from typing import Any, Dict, List, Tuple

SCRIPT = pathlib.Path(__file__).resolve()
PROJECT_ROOT = next(p for p in SCRIPT.parents if (p / "ThreeBody.uproject").exists())
IN_STAGE = (SCRIPT.parents[1].name == "Tools" and len(SCRIPT.parents) > 2
            and SCRIPT.parents[2].name == "HeroArmFix" and SCRIPT.parents[3].name == "Stage")
STAGE_ROOT = SCRIPT.parents[2] if IN_STAGE else (PROJECT_ROOT / "Stage" / "Characters" / "HeroArmFix")
MODE = "stage" if IN_STAGE else "installed"
CAND_ROOT = STAGE_ROOT if IN_STAGE else PROJECT_ROOT
BASELINE = STAGE_ROOT / "Baseline"
PATCHES = STAGE_ROOT / "Patches"

OVERLAY_MODIFIED = [
    "Content/Data/threebody-hero-next.json",
    "Tools/HeroNext/build_hero_next.py",
    "Tools/HeroNext/verify_hero_next.py",
    "Tools/HeroNext/review_hero_next.py",
]
NEW_TOOLS = [
    "Tools/HeroArmFix/uasset_evidence.py",
    "Tools/HeroArmFix/install_hero_armfix.py",
    "Tools/HeroArmFix/verify_hero_armfix.py",
]
CONTROL_SOURCE_FILES = [
    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl",
    "Source/ThreeBody/ThreeBodyHeroAppearance.cpp",
    "Source/ThreeBody/ThreeBodyHeroAppearance.h",
    "Source/ThreeBody/ThreeBodyCharacter.cpp",
    "Source/ThreeBody/ThreeBodyCharacter.h",
]
PATCH_FILES = [
    "01_threebody-hero-next.json.patch",
    "02_build_hero_next.py.patch",
    "03_verify_hero_next.py.patch",
    "04_review_hero_next.py.patch",
    "05_hero_armfix_tools.patch",
]

sys.path.insert(0, str(SCRIPT.parent))
import uasset_evidence  # noqa: E402

passed = 0
failed = 0
skipped = 0
failures: List[str] = []
skips: List[str] = []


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


def skip(name: str, detail: str = "") -> None:
    global skipped
    skipped += 1
    skips.append(f"{name} :: {detail}")
    print(f"[SKIP] {name} {detail}")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def strip_cpp_comments_strings(text: str) -> str:
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        if c in ('"', "'"):
            q = c
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == q:
                    i += 1
                    break
                i += 1
            out.append('""')
            continue
        out.append(c)
        i += 1
    return "".join(out)


def cand_path(rel: str) -> pathlib.Path:
    p = CAND_ROOT / rel
    if p.exists():
        return p
    return PROJECT_ROOT / rel


def baseline_path(rel: str) -> pathlib.Path:
    return BASELINE / rel


def json_diff_paths(a: Any, b: Any, path: str = "") -> List[str]:
    out: List[str] = []
    if type(a) is not type(b):
        return [path]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            p = path + "/" + str(k)
            if k not in a or k not in b:
                out.append(p)
            else:
                out.extend(json_diff_paths(a[k], b[k], p))
    elif isinstance(a, list):
        if a != b:
            out.append(path)
    elif a != b:
        out.append(path)
    return out


def load_module(path: pathlib.Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verifier for ThreeBody HeroArmFix")
    ap.add_argument("--report", default="")
    ap.add_argument("--skip-sandbox", action="store_true")
    ap.add_argument("--skip-legacy-tool", action="store_true")
    args = ap.parse_args()
    print(f"mode={MODE} project={PROJECT_ROOT} stage={STAGE_ROOT} candidate={CAND_ROOT}")

    # ------------------------------------------------------------------ 1. baseline & applicability
    base_hashes_path = BASELINE / "baseline_hashes.json"
    check(base_hashes_path.exists(), "Baseline/baseline_hashes.json present")
    base_hashes = load_json(base_hashes_path) if base_hashes_path.exists() else {"files": {}, "controls": {}}
    for rel, meta in base_hashes.get("files", {}).items():
        p = baseline_path(rel)
        check(p.exists() and sha256_file(p) == meta["sha256"], f"baseline copy intact {rel}")
    for rel, meta in base_hashes.get("controls", {}).items():
        p = PROJECT_ROOT / rel
        check(p.exists() and sha256_file(p) == meta["sha256"], f"control asset unchanged {rel}")

    for rel in OVERLAY_MODIFIED:
        src = STAGE_ROOT / rel
        check(src.exists(), f"staged candidate present {rel}")
    if MODE == "installed":
        check((PROJECT_ROOT / "ThreeBody.uproject").exists(), "project root valid")
        for rel in OVERLAY_MODIFIED + NEW_TOOLS:
            check(sha256_file(PROJECT_ROOT / rel) == sha256_file(STAGE_ROOT / rel),
                  f"installed file matches staged candidate {rel}")

    proj_cfg = PROJECT_ROOT / "Content/Data/threebody-hero-next.json"
    base_cfg = baseline_path("Content/Data/threebody-hero-next.json")
    cand_cfg_path = CAND_ROOT / "Content/Data/threebody-hero-next.json"
    cand_cfg = load_json(cand_cfg_path)
    base_cfg_data = load_json(base_cfg)
    check(proj_cfg.exists(), "project config present")

    for rel in OVERLAY_MODIFIED:
        base_rel = baseline_path(rel)
        if not base_rel.exists():
            continue
        b_hash = sha256_file(base_rel)
        c_hash = sha256_file(STAGE_ROOT / rel)
        p = PROJECT_ROOT / rel
        if rel == "Content/Data/threebody-hero-next.json":
            if MODE == "installed":
                check(p.exists() and sha256_file(p) == c_hash,
                      "project config is installed candidate", sha256_file(p)[:16] if p.exists() else "missing")
            else:
                check(p.exists() and sha256_file(p) in (b_hash, c_hash),
                      "project config is baseline (pre-merge) or candidate (already installed)",
                      f"proj={sha256_file(p)[:16] if p.exists() else 'missing'} base={b_hash[:16]} cand={c_hash[:16]}")
        else:
            if MODE == "installed":
                check(p.exists() and sha256_file(p) == c_hash, f"project tool installed candidate {rel}")
            else:
                check(p.exists() and sha256_file(p) in (b_hash, c_hash),
                      f"project tool is baseline or candidate {rel}",
                      f"proj={sha256_file(p)[:16] if p.exists() else 'missing'} base={b_hash[:16]} cand={c_hash[:16]}")

    # control source invariants (HeroArmFix never edits Source)
    cand_inl_path = PROJECT_ROOT / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    cand_cpp_path = PROJECT_ROOT / "Source/ThreeBody/ThreeBodyHeroAppearance.cpp"
    for rel in CONTROL_SOURCE_FILES:
        p = PROJECT_ROOT / rel
        b = baseline_path(rel)
        check(p.exists() and b.exists() and sha256_file(p) == sha256_file(b),
              f"control source byte-unchanged {rel}",
              f"proj={sha256_file(p)[:16] if p.exists() else 'missing'} base={sha256_file(b)[:16] if b.exists() else 'missing'}")

    # ------------------------------------------------------------------ 2. config contract
    check(cand_cfg.get("schema") == 1 and cand_cfg.get("pass") == "HERO_NEXT" and cand_cfg.get("naming") == "ThreeBody",
          "config schema/pass/naming preserved")
    check(cand_cfg.get("generated_by") == "Tools/HeroNext/build_hero_next.py", "config generated_by preserved")
    mat = cand_cfg["appearance"]["materials"]
    base_mat = base_cfg_data["appearance"]["materials"]
    check(mat.get("mode") == "finished_guard_defaults", "finished_guard_defaults mode marker")
    check(mat.get("body_slots") == [], "body_slots empty -> SetupBodyMaterials creates no Body MID")
    check(mat.get("hidden_body_slots") == [], "hidden_body_slots empty -> ShowMaterialSection never called")
    check(mat.get("head_slots") == [], "head_slots empty -> Head keeps real MI_Guard_Head / Face_Eyelashes")
    hair = mat.get("hair_groom") or {}
    check(hair.get("base", "") == "" and not hair.get("scalars") and not hair.get("vectors"),
          "hair_groom base empty -> Groom keeps finished MI_Guard_Hair")
    check(mat.get("tint_enabled") is True, "tint_enabled preserved for procedural accessories only")
    check(mat.get("accessories") == base_mat.get("accessories"), "accessory material specs unchanged")
    check(cand_cfg["assets"] == base_cfg_data["assets"], "assets list unchanged (same 22 /Game/Guard refs)")
    check(cand_cfg["assets"]["material_bases"] == base_cfg_data["assets"]["material_bases"],
          "material_bases keys/paths unchanged (7 entries)")
    for section in ("animation", "expression", "performance", "review"):
        check(cand_cfg[section] == base_cfg_data[section], f"{section} section identical to baseline (untouched)")
    check(cand_cfg["appearance"]["scale"] == base_cfg_data["appearance"]["scale"]
          and cand_cfg["appearance"]["source_mesh_yaw_offset_deg"] == base_cfg_data["appearance"]["source_mesh_yaw_offset_deg"]
          and cand_cfg["appearance"]["accessories"] == base_cfg_data["appearance"]["accessories"]
          and cand_cfg["appearance"]["component_prefix"] == base_cfg_data["appearance"]["component_prefix"],
          "appearance non-material fields identical to baseline")
    changed = json_diff_paths(base_cfg_data, cand_cfg)
    allowed_prefixes = (
        "/truth/",
        "/appearance/materials/mode",
        "/appearance/materials/body_slots",
        "/appearance/materials/hidden_body_slots",
        "/appearance/materials/head_slots",
        "/appearance/materials/hair_groom",
    )
    bad_changes = [p for p in changed if not any(p == a or p.startswith(a) for a in allowed_prefixes)]
    check(not bad_changes, "config diff touches only truth + material override lists (minimal diff)", bad_changes)
    check(any("/arm_fix_reason" in p for p in changed) and any("/material_fix_reason" in p for p in changed),
          "truth records arm_fix_reason + material_fix_reason")
    check(cand_cfg["truth"].get("variant", "").find("不再隐藏") >= 0 or "finished" in cand_cfg["truth"].get("variant", "").lower()
          or "沿用" in cand_cfg["truth"].get("variant", ""),
          "truth.variant describes finished-material mode")

    # deterministic builder replay
    builder_path = CAND_ROOT / "Tools/HeroNext/build_hero_next.py"
    try:
        builder = load_module(builder_path, "hero_armfix_build_hero_next")
        built = builder.build_config()
        check(built == cand_cfg, "build_hero_next.build_config() reproduces candidate JSON exactly (dict)")
        built_bytes = (json.dumps(built, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        check(built_bytes == cand_cfg_path.read_bytes(), "build_hero_next rendered bytes match candidate JSON exactly")
    except Exception as exc:
        check(False, "build_hero_next import/replay", str(exc))

    # ------------------------------------------------------------------ 3. simulated material setup
    body_specs = mat.get("body_slots") or []
    hidden_specs = mat.get("hidden_body_slots") or []
    head_specs = mat.get("head_slots") or []
    hair_base = (mat.get("hair_groom") or {}).get("base", "")
    sim = {
        "body_mid_overrides": len(body_specs),
        "hidden_slots_showMaterialSection_calls": len(hidden_specs),
        "head_mid_overrides": len(head_specs),
        "hair_mid_overrides": 1 if hair_base else 0,
    }
    check(all(v == 0 for v in sim.values()), "simulated SetupBodyMaterials/SetupHeadAndHairMaterials: 0 overrides/hides", sim)
    acc = mat["accessories"]
    acc_rt_bytes = sum(int(acc[k]["tint_resolution"]) ** 2 * 4 for k in ("cowl", "scroll_wrap", "scroll_strap"))
    base_rt_bytes = sum(int(s["tint_resolution"]) ** 2 * 4 for s in base_mat.get("body_slots", [])) \
        + sum(int(base_mat["accessories"][k]["tint_resolution"]) ** 2 * 4 for k in ("cowl", "scroll_wrap", "scroll_strap"))
    check(acc_rt_bytes == 1572864 and acc_rt_bytes <= 32 * 1024 * 1024,
          "candidate runtime RT memory = 1.5 MiB (accessories only)", acc_rt_bytes)
    check(base_rt_bytes - acc_rt_bytes == 16777216, "removed body/head RT memory = 16.0 MiB vs baseline",
          f"base={base_rt_bytes} cand={acc_rt_bytes}")
    check(cand_cfg["appearance"]["materials"].get("tint_resolution_default") == 1024
          and cand_cfg["performance"]["max_tint_resolution"] == 1024,
          "tint resolution caps retained (no new texture pressure)")

    # ------------------------------------------------------------------ 4. static C++ invariants
    inl_text = read_text(cand_inl_path)
    cpp_text = read_text(cand_cpp_path)
    inl_code = strip_cpp_comments_strings(inl_text)
    cpp_code = strip_cpp_comments_strings(cpp_text)
    code_all = cpp_code + "\n" + inl_code
    check(inl_path_hash := (sha256_file(cand_inl_path) == base_hashes["files"]["Source/ThreeBody/ThreeBodyHeroGuardPass.inl"]["sha256"]),
          "ThreeBodyHeroGuardPass.inl byte-identical to baseline (no C++ change, no Live Coding needed)")
    check(not any(tok in code_all for tok in ("UCLASS(", "USTRUCT(", "UENUM(", "UPROPERTY(", "UFUNCTION(", "GENERATED_BODY(")),
          "no new reflected types/UPROPERTY/UFUNCTION in HeroAppearance code")
    manual_tokens = (
        "FAnimationPoseData", "FCompactPose", "FBlendedCurve", "FStackAttributeContainer",
        "GetAnimationPose", "BlendTwoPosesTogether", "CopyPoseLocal", "EvalSeqLocal",
        "BlendPosesLocal", "PoseToComponentSpace", "WriteSourcePose", "FMemMark",
        "SetComponentSpaceTransformsDoubleBuffering", "GetEditableComponentSpaceTransforms",
        "ApplyProceduralOverlay", "SolveLegIKCS", "RotateSubtreeCS",
    )
    present = [t for t in manual_tokens if t in inl_code]
    check(not present, "crash-path regression: all manual pose/blend/IK tokens absent", present)
    for tok in ("SetAnimationMode(EAnimationMode::AnimationSingleNode)", "Source->PlayAnimation(Seq, bLoop)",
                "Source->SetPlayRate(Rate)", "AlwaysTickPoseAndRefreshBones", "ApplyNativeAnimation",
                "HERO_ANIM", "HERO_CALIB", "mode=fallback_native"):
        check(tok in inl_code or tok in inl_text, f"native single-node path intact ({tok})")
    check("Out.MaterialBases.Add(FString(*Pair.Key), P)" in inl_code, "UE 5.9 FSharedString MaterialBases conversion intact")
    check("bool bAirborne" in inl_code, "Update bAirborne parameter intact")
    for key in ("idle", "walk", "jog", "jump", "fall", "land"):
        check(f'TEXT("{key}")' in inl_text, f"animation key {key} still present")
    check("for (const FBodySlotSpec& Spec : Config.BodySlots)" in inl_code
          and "for (const FHiddenSlotSpec& Hide : Config.HiddenBodySlots)" in inl_code
          and "if (!Config.HairMat.Base.IsEmpty())" in inl_code,
          "SetupBodyMaterials/Head/Hair skip conditions confirmed (empty data -> zero calls)")
    check("ShowMaterialSection" in inl_code and "HIDDEN_SLOT" in inl_text,
          "hidden-slot capability retained but inactive via empty hidden_body_slots")
    check("SavePackage" not in code_all and "RequestExit" not in code_all and "AllowStandalone" not in code_all,
          "no save/exit/standalone hooks in hero code")
    for p, text, label in ((cand_inl_path, inl_text, "inl"), (cand_cpp_path, cpp_text, "cpp")):
        s = strip_cpp_comments_strings(text)
        check(s.count("{") == s.count("}") and s.count("(") == s.count(")") and s.count("[") == s.count("]"),
              f"{label} brace/paren/bracket balance")

    # compile all staged tools (no pycache written)
    for rel in ("Tools/HeroNext/build_hero_next.py", "Tools/HeroNext/verify_hero_next.py",
                "Tools/HeroNext/review_hero_next.py", "Tools/HeroArmFix/uasset_evidence.py",
                "Tools/HeroArmFix/install_hero_armfix.py", "Tools/HeroArmFix/verify_hero_armfix.py"):
        p = STAGE_ROOT / rel
        try:
            compile(read_text(p), str(p), "exec")
            check(True, f"python syntax ok {rel}")
        except Exception as exc:
            check(False, f"python syntax ok {rel}", str(exc))

    # ------------------------------------------------------------------ 5. asset evidence
    try:
        ev = uasset_evidence.collect_evidence(str(PROJECT_ROOT))
        sk = ev["sk_guard"]
        expected_slots = [
            (0, "MI_Guard_Skirt", "M_skirt8"), (1, "M_Transparent", "M_skirt_004"),
            (2, "MI_Guard_Pants", "M_pants10"), (3, "MI_Guard_Clo", "M_clo10"),
            (4, "MI_Guard_Weapon", "M_weapon10"), (5, "MI_Guard_Misc", "M_misc10"),
        ]
        got_slots = [(m["index"], m["material"], m["slot_name"]) for m in sk["materials"]]
        check(got_slots == expected_slots, "SK_Guard material slot order/MI/slot names match evidence", got_slots)
        check(sk["lod_material_map"] == [], "SK_Guard LODInfo[0].LODMaterialMap is empty (ShowMaterialSection hides whole material index 4)")
        check(sk["materials"][4]["material"] == "MI_Guard_Weapon" and sk["materials"][4]["slot_name"] == "M_weapon10",
              "slot index 4 = MI_Guard_Weapon / M_weapon10 (weapon + forearm bracer slot)")
        head = ev["mi_guard_head"]
        check(head["parent"] == "M_skin_Base", "MI_Guard_Head parent = M_skin_Base")
        check(head["textures"].get("Basecolor Baked") == "T_Guard_Head_B"
              and head["textures"].get("Normal Baked") == "T_Guard_Head_N"
              and head["textures"].get("SRMF Baked") == "T_Guard_Head_SRMF"
              and head["textures"].get("Scatter Baked") == "T_Guard_Head_Scatter",
              "MI_Guard_Head uses real baked skin textures", head["textures"])
        check("Basecolor Global Saturation Post-Bake" not in head["scalars"]
              and "Basecolor Global Value Post-Bake" not in head["scalars"],
              "finished MI_Guard_Head does NOT override Basecolor Global Saturation/Value")
        skin = ev["skin_global_adjustments"]
        sat = skin.get("Basecolor Global Saturation Post-Bake", {})
        val = skin.get("Basecolor Global Value Post-Bake", {})
        hue = skin.get("Basecolor Global Hue Post-Bake", {})
        sw = skin.get("Use Global Adjustments Post-Bake", {})
        check(sat.get("default_value_present") is False, "Basecolor Global Saturation Post-Bake default omitted => 0.0 (offset semantics)")
        check(hue.get("default_value_present") is False, "Basecolor Global Hue Post-Bake default omitted => 0.0")
        check(val.get("default_value_present") is True and val.get("default_value") == 1.0,
              "Basecolor Global Value Post-Bake default 1.0")
        check(sw.get("default_value") is True, "Use Global Adjustments Post-Bake enabled (True)")
        old_head = next(s for s in base_mat["head_slots"] if s["label"] == "Head")
        old_sat = float(old_head["scalars"]["Basecolor Global Saturation Post-Bake"])
        check(abs(old_sat - 0.0) > 0.9,
              "old config set Saturation Post-Bake=0.95 while material default is 0.0 (+0.95 offset -> extreme red/black skin)",
              old_sat)
        check(old_head["scalars"].get("Basecolor Global Value Post-Bake") == 1.03,
              "old config Value Post-Bake=1.03 vs material default 1.0 (minor)")
        hair_ev = ev["mi_guard_hair"]
        check(hair_ev["parent"] == "HairDefaultMaterial", "MI_Guard_Hair parent = HairDefaultMaterial")
        check(hair_ev["vectors"].get("Color") == [0.012286, 0.006995, 0.004025, 1.0],
              "MI_Guard_Hair finished Color is dark (0.012286,0.006995,0.004025,1)", hair_ev["vectors"])
        check(hair_ev["scalars"].get("colorn") == 0.01 and hair_ev["scalars"].get("RoughnessN") == 0.541,
              "MI_Guard_Hair finished colorn=0.01 RoughnessN=0.541", hair_ev["scalars"])
        old_hair = base_mat["hair_groom"]
        old_color = old_hair["vectors"]["Color"]
        ratios = [round(old_color[i] / hair_ev["vectors"]["Color"][i], 3) for i in range(3)]
        check(all(r > 3.0 for r in ratios),
              "old Hair MID Color is 4.0-6.7x brighter/warmer than finished MI_Guard_Hair -> yellow hair", ratios)
        check(old_hair["scalars"].get("RoughnessN") == 0.38, "old Hair MID RoughnessN=0.38 vs finished 0.541")
        lash = ev["mi_guard_eyelashes"]
        check(lash["scalars"].get("HairMelanin") == 0.3 and lash["textures"].get("Texture") == "T_Guard_Eyelash",
              "MI_Guard_Face_Eyelashes finished HairMelanin=0.3 / T_Guard_Eyelash", lash)
        old_lash = next(s for s in base_mat["head_slots"] if s["label"] == "Eyelashes")
        check(old_lash["scalars"].get("HairMelanin") == 0.9,
              "old eyelash MID HairMelanin=0.9 vs finished 0.3 (lighter/yellow lashes)")
        for k in ("mi_guard_misc", "mi_guard_pants", "mi_guard_skirt"):
            tx = ev[k]["textures"]
            check(set(tx.keys()) == {"B", "N", "ARM"}, f"{k} finished B/N/ARM textures intact", tx)
        check(ev["mi_guard_clo"]["parent"] == "M_Guard_Base" and ev["mi_guard_clo"]["textures"] == {},
              "MI_Guard_Clo finished parent/default M_Guard_Base textures (no per-slot overrides)")
        evidence = {
            "sk_guard_slots": got_slots, "sk_guard_lod_material_map": sk["lod_material_map"],
            "mi_guard_head_textures": head["textures"], "mi_guard_head_scalars": head["scalars"],
            "mi_guard_hair": {"Color": hair_ev["vectors"].get("Color"), "scalars": hair_ev["scalars"]},
            "mi_guard_eyelashes": {"scalars": lash["scalars"], "textures": lash["textures"]},
            "skin_global_adjustments": {
                "Basecolor Global Hue Post-Bake": hue,
                "Basecolor Global Saturation Post-Bake": sat,
                "Basecolor Global Value Post-Bake": val,
                "Use Global Adjustments Post-Bake": sw,
            },
            "old_config_vs_asset": {"head_saturation": old_sat, "hair_color_ratios": ratios,
                                     "hair_roughness_old": 0.38, "hair_roughness_asset": hair_ev["scalars"].get("RoughnessN"),
                                     "eyelash_melanin_old": 0.9, "eyelash_melanin_asset": lash["scalars"].get("HairMelanin")},
        }
    except Exception as exc:
        check(False, "uasset evidence extraction", str(exc))
        evidence = {"error": str(exc)}

    # ------------------------------------------------------------------ 6. saved PIE review evidence (optional)
    hero_review = PROJECT_ROOT / "Saved/ResidentReview/hero_next_20261222_061640/summary.json"
    guard_review = PROJECT_ROOT / "Saved/ResidentReview/guard_pass01_20261222_025554/summary.json"
    if hero_review.exists():
        try:
            hr = load_json(hero_review)
            hub = hr["phases"]["initial"]["hub"]
            body = hub["Body"]
            head = hub["Head"]
            g0 = hub["Groom0"]
            bm = body.get("materials") or []
            bc = body.get("material_classes") or []
            check(len(bm) == 6 and "MI_Guard_Weapon" in bm[4] and "M_Transparent" in bm[1]
                  and sum(1 for c in bc if c == "MaterialInstanceDynamic") == 4,
                  "old PIE Body had 4 MIDs + default M_Transparent at slot 1 + MI_Guard_Weapon at slot 4",
                  {"materials": bm, "classes": bc})
            hm = head.get("materials") or []
            hc = head.get("material_classes") or []
            check(any("MID_MI_Guard_Head" in m for m in hm) and any("MID_MI_Guard_Face_Eyelashes" in m for m in hm)
                  and sum(1 for c in hc if c == "MaterialInstanceDynamic") == 2,
                  "old PIE Head used MID overrides for Head + Eyelashes", {"materials": hm, "classes": hc})
            check(any("MID_MI_Guard_Hair" in m for m in (g0.get("materials") or [])),
                  "old PIE Grooms used MID_MI_Guard_Hair override", g0.get("materials"))
            logs = "\n".join(hr.get("phases", {}).get("hero_log_lines", []))
            full_log_path = PROJECT_ROOT / "Saved/ResidentReview/overnight_validation/hero_log_full.txt"
            if full_log_path.exists():
                raw_log = full_log_path.read_bytes()
                if raw_log[:2] in (b"\xff\xfe", b"\xfe\xff"):
                    logs = raw_log.decode("utf-16", errors="replace")
                else:
                    logs = raw_log.decode("utf-8-sig", errors="replace")
            check("HERO_HIDDEN_SLOT target=Body label=Weapon index=4 hidden=1" in logs,
                  "old PIE log confirms ShowMaterialSection hidden slot index 4")
            check("HERO_MAT target=Head slot=Guard_Head" in logs and "scalars=2/4" in logs,
                  "old PIE log confirms Head MID scalar overrides applied 2/4")
            check("HERO_MAT target=Hair" in logs and "vectors=1/2" in logs,
                  "old PIE log confirms Hair MID vector override applied 1/2")
            checks = {c["name"]: c for c in hr.get("checks", [])}
            check(checks.get("Natural standing pose (not T-pose, arms lowered, full height)", {}).get("pass") is True,
                  "old PIE skeleton/pose checks passed (arms missing is not skeletal/retarget failure)")
            review_evidence = {
                "summary": str(hero_review.relative_to(PROJECT_ROOT)),
                "body_materials": bm, "body_classes": bc, "head_materials": hm, "groom0_materials": g0.get("materials"),
                "result": hr.get("result"), "passed": hr.get("passed"), "failed": hr.get("failed"),
                "failed_checks": [c["name"] for c in hr.get("checks", []) if not c.get("pass")],
                "armCheck": hr["phases"]["initial"].get("armCheck"),
            }
        except Exception as exc:
            check(False, "saved hero review evidence parse", str(exc))
            review_evidence = {"error": str(exc)}
    else:
        skip("saved hero review evidence", "summary.json not present")
        review_evidence = {}
    if guard_review.exists():
        try:
            gr = load_json(guard_review)
            gb = gr["phases"]["preview_idle"]["guards"]["GuardGateL"]["components"]["Body"]
            gh = gr["phases"]["preview_idle"]["guards"]["GuardGateL"]["components"]["Head"]
            check(all(any(x in m for m in gb["materials"]) for x in
                      ("MI_Guard_Skirt", "M_Transparent", "MI_Guard_Pants", "MI_Guard_Clo", "MI_Guard_Weapon", "MI_Guard_Misc"))
                  and all(c != "MaterialInstanceDynamic" for c in gb.get("material_classes", [])),
                  "verified GuardPass01 Body used all 6 finished materials with 0 MIDs (complete guard reference)")
            check(all(any(x in m for m in gh["materials"]) for x in
                      ("MI_Guard_Head", "MI_Guard_Face_Eyelashes", "MI_Guard_Teeth", "MI_Guard_EyeR_Baked",
                       "MI_eye_lacrimal_fluid_unified", "MI_eye_occlusion_unified"))
                  and all(c != "MaterialInstanceDynamic" for c in gh.get("material_classes", [])),
                  "verified GuardPass01 Head used 6 finished materials with 0 MIDs")
        except Exception as exc:
            check(False, "saved guard review evidence parse", str(exc))
    else:
        skip("saved guard review evidence", "summary.json not present")

    # ------------------------------------------------------------------ 7. patches replay
    if not args.skip_sandbox:
        patch_dir = PATCHES
        missing_patches = [n for n in PATCH_FILES if not (patch_dir / n).exists()]
        check(not missing_patches, "all HeroArmFix unified patches present", missing_patches)
        allowed_patch_targets = set(OVERLAY_MODIFIED) | set(NEW_TOOLS) | {"docs/UE5/HERO_ARMFIX.md"}
        bad_patch_lines = []
        for n in PATCH_FILES:
            p = patch_dir / n
            if not p.exists():
                continue
            for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
                if ln.startswith("+++ b/"):
                    rel = ln[6:].strip()
                    if rel not in allowed_patch_targets:
                        bad_patch_lines.append(f"{n}:{rel}")
        check(not bad_patch_lines, "patches only touch HeroArmFix overlay targets (never Source/Config/Content assets)", bad_patch_lines)
        git_exe = shutil.which("git")
        check(git_exe is not None, "git available for patch replay check")
        if git_exe and not missing_patches:
            with tempfile.TemporaryDirectory() as td:
                groot = pathlib.Path(td)
                try:
                    subprocess.run([git_exe, "init", "-q"], cwd=groot, check=True, capture_output=True)
                    for rel in OVERLAY_MODIFIED:
                        dst = groot / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(baseline_path(rel), dst)
                    ok = True
                    detail = ""
                    for n in PATCH_FILES:
                        pp = patch_dir / n
                        r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", "--check", str(pp)],
                                           cwd=groot, capture_output=True, text=True, timeout=60)
                        if r.returncode != 0:
                            ok = False; detail = f"{n} check: {r.stderr[:200]}"; break
                        r = subprocess.run([git_exe, "-c", "core.autocrlf=false", "apply", str(pp)],
                                           cwd=groot, capture_output=True, text=True, timeout=60)
                        if r.returncode != 0:
                            ok = False; detail = f"{n} apply: {r.stderr[:200]}"; break
                    if ok:
                        for rel in OVERLAY_MODIFIED + NEW_TOOLS:
                            if (groot / rel).read_bytes() != (STAGE_ROOT / rel).read_bytes():
                                ok = False; detail = f"mismatch after replay {rel}"; break
                    check(ok, "all 5 unified patches replay onto baseline byte-exactly via git apply", detail)
                except Exception as exc:
                    check(False, "patches git apply replay", str(exc))

        # ------------------------------------------------------------------ 8. installer sandbox
        inst = STAGE_ROOT / "Tools/HeroArmFix/install_hero_armfix.py"
        check(inst.exists(), "staged install_hero_armfix.py present")
        if inst.exists():
            with tempfile.TemporaryDirectory() as td:
                tbase = pathlib.Path(td)
                troot = tbase / "project"
                tbackup = tbase / "backup"
                troot.mkdir(parents=True, exist_ok=True)
                (troot / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
                for rel in OVERLAY_MODIFIED:
                    dst = troot / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(baseline_path(rel), dst)
                # control/unrelated markers that must never be touched
                markers = {
                    "Source/ThreeBody/ThreeBodyHeroGuardPass.inl": baseline_path("Source/ThreeBody/ThreeBodyHeroGuardPass.inl"),
                    "Source/ThreeBody/ThreeBodyCharacter.cpp": baseline_path("Source/ThreeBody/ThreeBodyCharacter.cpp"),
                    "Content/Guard/Marker.txt": None,
                    "Config/DefaultEngine.ini": None,
                    "Stage/Characters/HeroNext/README.md": None,
                    "Tools/OpenEditor.ps1": None,
                    "docs/UE5/HERO_NEXT.md": None,
                }
                for rel, src in markers.items():
                    dst = troot / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if src is not None:
                        shutil.copyfile(src, dst)
                    else:
                        dst.write_text("unrelated-marker:" + rel + "\n", encoding="utf-8")
                (troot / "Tools/OpenEditor.ps1").write_bytes(b"# frozen open editor script marker\n")
                snapshot_before = {p.relative_to(troot).as_posix(): sha256_file(p) for p in troot.rglob("*") if p.is_file()}
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

                def run_inst(extra: List[str], script: pathlib.Path = inst) -> subprocess.CompletedProcess:
                    cmd = [sys.executable, str(script), "--stage-root", str(STAGE_ROOT), "--project-root", str(troot)] + extra
                    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=90, env=env)

                r0 = run_inst(["--backup-dir", str(tbackup), "--dry-run"])
                snapshot_dry = {p.relative_to(troot).as_posix(): sha256_file(p) for p in troot.rglob("*") if p.is_file()}
                check(r0.returncode == 0 and snapshot_dry == snapshot_before and not tbackup.exists(),
                      "installer dry-run writes nothing / no backup dir", r0.stderr[-200:])

                r1 = run_inst(["--backup-dir", str(tbackup), "--apply"])
                ok_apply = r1.returncode == 0
                for rel in OVERLAY_MODIFIED + NEW_TOOLS:
                    target = troot / rel
                    if not target.exists() or target.read_bytes() != (STAGE_ROOT / rel).read_bytes():
                        ok_apply = False
                check(ok_apply, "installer apply writes candidate files byte-exactly", r1.stderr[-300:])
                check(all((troot / rel).exists() and sha256_file(troot / rel) == snapshot_before[rel]
                          for rel in markers if rel in snapshot_before),
                      "installer leaves Source/Config/Guard/Stage/Tools/OpenEditor/docs unrelated files untouched")
                bdirs = sorted([p for p in tbackup.iterdir() if p.is_dir()]) if tbackup.exists() else []
                backup_ok = len(bdirs) == 1
                if backup_ok:
                    bd = bdirs[0]
                    manifest_p = bd / "install_manifest.json"
                    backup_ok = manifest_p.exists()
                    if backup_ok:
                        man = load_json(manifest_p)
                        for item in man.get("actions", []):
                            if item.get("backupFile"):
                                bf = bd / item["backupFile"]
                                if not bf.exists() or sha256_file(bf) != item.get("beforeSha256"):
                                    backup_ok = False
                check(backup_ok, "installer created timestamped backup with verified baseline copies + manifest")

                r2 = run_inst(["--backup-dir", str(tbackup), "--apply"])
                check(r2.returncode == 0 and "already installed" in (r2.stdout + r2.stderr).lower(),
                      "installer idempotent on installed target", r2.stderr[-200:])

                # restore via installed copy path (as the coordinator would after merge)
                installed_script = troot / "Tools/HeroArmFix/install_hero_armfix.py"
                r3 = run_inst(["--restore-backup", str(bdirs[0])], script=installed_script) if bdirs else None
                restored_ok = bool(r3 and r3.returncode == 0)
                if restored_ok:
                    for rel in OVERLAY_MODIFIED:
                        restored_ok = restored_ok and (troot / rel).read_bytes() == baseline_path(rel).read_bytes()
                    for rel in NEW_TOOLS:
                        restored_ok = restored_ok and not (troot / rel).exists()
                    restored_ok = restored_ok and not (troot / "Tools/HeroArmFix").exists()
                    restored_ok = restored_ok and all(sha256_file(troot / rel) == snapshot_before[rel] for rel in markers)
                check(restored_ok, "installer restore-backup restores baseline bytes, removes new tools, preserves unrelated files",
                      (r3.stderr[-200:] if r3 else "no backup dir"))

                # conflict refusal
                conflict_rel = "Content/Data/threebody-hero-next.json"
                (troot / conflict_rel).write_text('{"user":"modified"}\n', encoding="utf-8")
                before_conflict = (troot / conflict_rel).read_bytes()
                backup_dirs_before = len(list(tbackup.glob("*")))
                r4 = run_inst(["--backup-dir", str(tbackup), "--apply"])
                check(r4.returncode == 3 and (troot / conflict_rel).read_bytes() == before_conflict
                      and len(list(tbackup.glob("*"))) == backup_dirs_before,
                      "installer refuses divergent target (exit 3), writes nothing", f"rc={r4.returncode}")

                # --force overwrites with backup of divergent content, then restores it
                r5 = run_inst(["--backup-dir", str(tbackup), "--apply", "--force"])
                forced_ok = r5.returncode == 0 and (troot / conflict_rel).read_bytes() == (STAGE_ROOT / conflict_rel).read_bytes()
                bdirs2 = sorted([p for p in tbackup.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime) if tbackup.exists() else []
                if forced_ok and bdirs2:
                    man2 = load_json(bdirs2[-1] / "install_manifest.json")
                    item = next((a for a in man2.get("actions", []) if a["path"] == conflict_rel), {})
                    forced_ok = item.get("action") == "forced-overwrite" and item.get("beforeSha256") == sha256_bytes(before_conflict)
                    r6 = run_inst(["--restore-backup", str(bdirs2[-1])])
                    forced_ok = forced_ok and r6.returncode == 0 and (troot / conflict_rel).read_bytes() == before_conflict
                check(forced_ok, "installer --force backs up divergent content and restore returns it byte-exactly", r5.stderr[-200:])

            # docs option sandbox
            with tempfile.TemporaryDirectory() as td:
                tbase = pathlib.Path(td)
                troot = tbase / "project"
                tbackup = tbase / "backup"
                troot.mkdir(parents=True, exist_ok=True)
                (troot / "ThreeBody.uproject").write_text("{}", encoding="utf-8")
                for rel in OVERLAY_MODIFIED:
                    dst = troot / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(baseline_path(rel), dst)
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
                r = subprocess.run([sys.executable, str(inst), "--stage-root", str(STAGE_ROOT), "--project-root", str(troot),
                                    "--backup-dir", str(tbackup), "--apply", "--with-docs"],
                                   capture_output=True, text=True, encoding="utf-8", timeout=90, env=env)
                doc_ok = r.returncode == 0 and (troot / "docs/UE5/HERO_ARMFIX.md").exists() \
                    and (troot / "docs/UE5/HERO_ARMFIX.md").read_bytes() == (STAGE_ROOT / "Docs/HERO_ARMFIX.md").read_bytes()
                bdirs = sorted([p for p in tbackup.iterdir() if p.is_dir()]) if tbackup.exists() else []
                if doc_ok and bdirs:
                    rr = subprocess.run([sys.executable, str(troot / "Tools/HeroArmFix/install_hero_armfix.py"),
                                         "--restore-backup", str(bdirs[0])],
                                        capture_output=True, text=True, encoding="utf-8", timeout=90, env=env)
                    doc_ok = rr.returncode == 0 and not (troot / "docs/UE5/HERO_ARMFIX.md").exists() \
                        and not (troot / "docs/UE5").exists()
                check(doc_ok, "installer --with-docs installs/removes docs/UE5/HERO_ARMFIX.md cleanly", r.stderr[-200:])

    # ------------------------------------------------------------------ 9. legacy updated verifier
    if not args.skip_legacy_tool and not args.skip_sandbox:
        legacy = CAND_ROOT / "Tools/HeroNext/verify_hero_next.py"
        with tempfile.TemporaryDirectory() as td:
            rep = pathlib.Path(td) / "legacy_verify_report.json"
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            try:
                r = subprocess.run([sys.executable, str(legacy), "--report", str(rep)],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=240, env=env)
                tail = (r.stdout or "")[-300:] + (r.stderr or "")[-200:]
                ok = r.returncode == 0 and rep.exists()
                if ok:
                    lr = load_json(rep)
                    ok = lr.get("failed") == 0 and lr.get("passed", 0) > 100
                check(ok, "updated Tools/HeroNext/verify_hero_next.py passes (all checks, installed/stage compatible)", tail)
            except Exception as exc:
                check(False, "updated Tools/HeroNext/verify_hero_next.py passes", str(exc))

    report = {
        "schema": 1,
        "pass": "HERO_ARMFIX_OFFLINE",
        "mode": MODE,
        "projectRoot": str(PROJECT_ROOT),
        "stageRoot": str(STAGE_ROOT),
        "candidateRoot": str(CAND_ROOT),
        "generatedAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "failures": failures,
        "skips": skips,
        "candidateHashes": {
            rel: sha256_file(STAGE_ROOT / rel) for rel in OVERLAY_MODIFIED + NEW_TOOLS
        },
        "baselineHashes": {rel: base_hashes["files"][rel]["sha256"] for rel in OVERLAY_MODIFIED},
        "sourceControlHashes": {rel: base_hashes["files"][rel]["sha256"] for rel in CONTROL_SOURCE_FILES},
        "assetEvidence": evidence,
        "savedReviewEvidence": review_evidence,
        "simulatedSetup": sim,
        "runtimeRtBytes": {"baseline": base_rt_bytes, "candidate": acc_rt_bytes, "saved": base_rt_bytes - acc_rt_bytes},
        "notExecutedInThisPhase": [
            "UE editor / Live Coding / PIE / screenshot capture",
            "UBT/UAT compilation (no C++/header/.uproject change)",
            "git commit/clean or UE process operations",
        ],
    }
    out = pathlib.Path(args.report) if args.report else (STAGE_ROOT / "Docs" / "OFFLINE_REPORT.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"RESULT: {'PASS' if failed == 0 else 'FAIL'} passed={passed} failed={failed} skipped={skipped}")
    print(f"report: {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
