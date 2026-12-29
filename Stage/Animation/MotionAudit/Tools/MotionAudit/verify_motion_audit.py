#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline verifier for Stage/Animation/MotionAudit (no UE, no compiler, no main writes).

Checks:
  1. Stage baseline/candidate hashes and main-project pre-merge/installed state
  2. C++ static safety: BOM/balance/no reflected types/no manual pose path/no static caches
  3. Compatibility with previous HeroNext verifier text expectations (fallback path kept)
  4. New motion driver wiring, GC anchoring and cleanup
  5. UE 5.9 engine header API tokens used by the candidate exist in local engine source
  6. Motion JSON config validity + real uasset dependency checks via audit_motion
  7. Real git apply replay in a Stage-only sandbox (byte-exact, main files untouched)
  8. Synthetic metric formula self-test report + audit report presence
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).resolve()
PROJECT = next(p for p in HERE.parents if (p / "ThreeBody.uproject").exists())
STAGE = HERE.parents[2] if (HERE.parents[2] / "Candidate").exists() else (PROJECT / "Stage" / "Animation" / "MotionAudit")
ENGINE_ROOT = pathlib.Path("E:/DevTools/UE_5.9")
sys.path.insert(0, str(HERE.parent))


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: pathlib.Path) -> str:
    return sha256_bytes(p.read_bytes())


def strip_cpp_comments_strings(text: str) -> str:
    out: List[str] = []
    i = 0
    n = len(text)
    state = "code"
    while i < n:
        c = text[i]
        d = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if c == "/" and d == "/":
                state = "line"; i += 2; continue
            if c == "/" and d == "*":
                state = "block"; i += 2; continue
            if c == '"':
                state = "str"; out.append(" "); i += 1; continue
            if c == "'":
                state = "char"; out.append(" "); i += 1; continue
            out.append(c); i += 1
        elif state == "line":
            if c == "\n":
                state = "code"; out.append("\n")
            i += 1
        elif state == "block":
            if c == "*" and d == "/":
                state = "code"; i += 2
            else:
                i += 1
        elif state == "str":
            if c == "\\":
                i += 2
            elif c == '"':
                state = "code"; i += 1
            else:
                i += 1
        elif state == "char":
            if c == "\\":
                i += 2
            elif c == "'":
                state = "code"; i += 1
            else:
                i += 1
    return "".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verifier MotionAudit")
    ap.add_argument("--report", default=str(STAGE / "docs/OFFLINE_REPORT.json"))
    args = ap.parse_args()
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = "") -> bool:
        checks.append({"name": name, "pass": bool(ok), "detail": detail})
        print(("[PASS] " if ok else "[FAIL] ") + name + ((" | " + str(detail)) if (detail != "" and not ok) else ""))
        return bool(ok)

    inl_rel = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
    cfg_rel = "Content/Data/threebody-hero-motion.json"
    hero_json_rel = "Content/Data/threebody-hero-next.json"
    base_inl = STAGE / "Baseline" / inl_rel
    base_hero_json = STAGE / "Baseline" / hero_json_rel
    cand_inl = STAGE / "Candidate" / inl_rel
    cand_cfg = STAGE / "Candidate" / cfg_rel
    proj_inl = PROJECT / inl_rel
    proj_hero_json = PROJECT / hero_json_rel
    proj_motion_json = PROJECT / cfg_rel
    for p, label in ((base_inl, "baseline inl"), (base_hero_json, "baseline hero json"), (cand_inl, "candidate inl"), (cand_cfg, "candidate motion json")):
        check(f"{label} exists", p.exists(), str(p))
    if not all(p.exists() for p in (base_inl, base_hero_json, cand_inl, cand_cfg)):
        return 1

    main_inl_sha = sha256_file(proj_inl)
    main_hero_sha = sha256_file(proj_hero_json)
    main_motion_sha = sha256_file(proj_motion_json) if proj_motion_json.exists() else None
    base_inl_sha = sha256_file(base_inl)
    base_hero_sha = sha256_file(base_hero_json)
    cand_inl_sha = sha256_file(cand_inl)
    cand_cfg_sha = sha256_file(cand_cfg)
    state = "premerge"
    if main_inl_sha == cand_inl_sha and main_motion_sha == cand_cfg_sha:
        state = "installed"
    elif main_inl_sha == cand_inl_sha and main_motion_sha is None:
        state = "partial_inl_only"
    checks.append({"name": "project merge state", "pass": main_inl_sha in (base_inl_sha, cand_inl_sha) and main_hero_sha == base_hero_sha and main_motion_sha in (None, cand_cfg_sha), "detail": {"state": state, "main_inl": main_inl_sha[:16], "main_motion": (main_motion_sha or "None")[:16]}})
    print(f"[{'PASS' if checks[-1]['pass'] else 'FAIL'}] project merge state: {state} (main inl {main_inl_sha[:16]}, motion json {str(main_motion_sha)[:16]})")
    check("main hero appearance json untouched (finished-material HeroArmFix baseline)", main_hero_sha == base_hero_sha, main_hero_sha[:16])

    inl_text = cand_inl.read_text(encoding="utf-8-sig")
    inl_code = strip_cpp_comments_strings(inl_text)
    raw_inl = cand_inl.read_bytes()
    check("candidate inl UTF-8 BOM preserved", raw_inl.startswith(b"\xef\xbb\xbf"))
    balanced = (inl_code.count("{") == inl_code.count("}") and inl_code.count("(") == inl_code.count(")")
                and inl_code.count("[") == inl_code.count("]"))
    check("candidate inl brace/paren/bracket balance", balanced,
          {"{}": [inl_code.count("{"), inl_code.count("}")], "()": [inl_code.count("("), inl_code.count(")")], "[]": [inl_code.count("["), inl_code.count("]")]})
    for bad in ("TODO", "FIXME", "PLACEHOLDER"):
        check(f"candidate inl avoids {bad}", bad not in inl_text)
    check("no reflected type/property/function/GENERATED_BODY added",
          not re.search(r"^\s*(UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION|GENERATED_BODY)\s*\(", inl_code, re.M))
    check("legacy guard dependency/BP_Guard/ABP_Unarmed literal absent from executable code",
          "ThreeBodyGuardPass01" not in inl_code and "ABP_Unarmed" not in inl_code
          and not re.search(r"(?<![A-Za-z0-9_])BP_Guard(?![A-Za-z0-9_])", inl_code))
    check("log prefix ThreeBodyHeroNext retained", "ThreeBodyHeroNext:" in inl_text)

    manual_pose_tokens = (
        "FAnimationPoseData", "FCompactPose", "FBlendedCurve", "FStackAttributeContainer",
        "GetAnimationPose", "BlendTwoPosesTogether", "CopyPoseLocal", "EvalSeqLocal",
        "BlendPosesLocal", "PoseToComponentSpace", "WriteSourcePose", "FMemMark",
        "SetComponentSpaceTransformsDoubleBuffering", "GetEditableComponentSpaceTransforms",
        "ApplyProceduralOverlay", "SolveLegIKCS", "RotateSubtreeCS",
    )
    for tok in manual_pose_tokens:
        check(f"forbidden manual-pose token absent: {tok}", tok not in inl_code)
    check("no same-input BlendTwoPosesTogether alias pattern",
          not re.search(r"BlendTwoPosesTogether\s*\([^;]*?,\s*([A-Za-z_]\w*)\s*,\s*\1\s*,", inl_code))

    # no file-scope static variables
    depth = 0
    file_static: List[str] = []
    for ln in inl_code.splitlines():
        if depth == 0 and re.match(r"^\s*static\s+", ln) and "(" not in ln:
            file_static.append(ln.strip())
        depth += ln.count("{") - ln.count("}")
    check("no file-scope static variables / global caches", not file_static, file_static)
    check("no FWorldDelegates/static delegate caches",
          "FWorldDelegates" not in inl_code and "static FDelegateHandle" not in inl_code and "static TMap" not in inl_code)

    # Previous HeroNext verifier text expectations (must stay intact for fallback path/tools)
    legacy_required = [
        "SetAnimationMode(EAnimationMode::AnimationSingleNode)",
        "Source->PlayAnimation(Seq, bLoop)",
        "Source->SetPlayRate(Rate)",
        "ApplyNativeAnimation",
        "HERO_ANIM",
        "HERO_CALIB",
        "mode=fallback_native",
        "bool bAirborne",
        "SetLeaderPoseComponent(Body, true, true)",
        "SetMorphTarget",
        "HERO_EXPR_SETUP",
        "HERO_EXPR_BLINK",
        "bDisableClothSimulation",
        "bAllowClothActors",
        "bOverrideSettings",
        "bEnableSimulation",
        "ShowMaterialSection",
        "SetTextureParameterValue",
        "GetTextureParameterValue",
        "FCanvasTileItem",
        "RTF_RGBA8_SRGB",
        "TrySetScalar",
        "TrySetVector",
        "HairMID",
    ]
    for tok in legacy_required:
        check(f"legacy/material compatibility token retained: {tok}", tok in inl_text)
    check("log compaction style no legacy name leakage", "ThreeBodyGuardPass01:" not in inl_text)
    for key in ("jump", "fall", "land", "walk", "jog", "idle"):
        check(f"legacy animation key used: {key}", f'TEXT("{key}")' in inl_text)
    check("task action state switch preserved", all(f"case {i}:" in inl_code for i in (1, 2, 3, 4)) and "ActionKindName" in inl_code)
    check("async load weak pointer retained",
          "RequestAsyncLoad" in inl_code and "FStreamableManager" in inl_code and "TWeakObjectPtr<UThreeBodyHeroAppearance>" in inl_code)
    req_start = inl_code.find("void RequestLoad(UThreeBodyHeroAppearance* App)")
    req_end = inl_code.find("void OnAsyncLoadComplete(", req_start) if req_start >= 0 else -1
    req_code = inl_code[req_start:req_end] if req_start >= 0 and req_end > req_start else ""
    check("no synchronous skeletal mesh load inside RequestLoad",
          bool(req_code) and not any(t in req_code for t in ("LoadAsset<", "LoadObject<", "LoadClass<")),
          {"found_len": len(req_code)})
    check("FGCObject/AddReferencedObjects/GCObjects.Reset retained",
          "FGCObject" in inl_code and "AddReferencedObjects" in inl_code and "GCObjects.Reset()" in inl_code)
    check("shutdown cancels/releases streamable handle",
          "CancelHandle" in inl_code and "ReleaseHandle" in inl_code and "LoadHandle.Reset()" in inl_code)

    # New motion driver static checks
    new_required = [
        "LoadMotionConfig",
        "EMotionDriver::Legacy",
        "EMotionDriver::SingleBlendSpace",
        "EMotionDriver::NativeAbp",
        "MotionDriverName",
        "UpdateMotionInputs",
        "PlayBlendSpaceAsset",
        "PushBlendSpaceInput",
        "ComputeOverdriveRate",
        "SelectActionRuntime",
        "TriggerActionAnim",
        "StopActionAnim",
        "SetAnimInstanceClass(Assets.MotionAbpClass)",
        "SetBlendSpacePosition",
        "GetSingleNodeInstance",
        "SetPosition(Phase, false)",
        "CreateSlotAnimationAsDynamicMontage",
        "Montage_IsPlaying",
        "Montage_Stop",
        "Montage_Play",
        "GlobalAnimRateScale",
        "GCObjects.AddUnique(static_cast<UObject*>(Montage))",
        "GCObjects.AddUnique(static_cast<UObject*>(Assets.MotionAbpClass))",
        "GCObjects.AddUnique(static_cast<UObject*>(Assets.MotionControlRigClass))",
    ]
    for tok in new_required:
        check(f"motion driver token present: {tok}", tok in inl_code)
    for tok in ("threebody-hero-motion.json", "HERO_MOTION_CFG", "HERO_MOTION_CALIB", "HERO_MOTION driver=", "HERO_ACTION_ANIM", "HERO_ACTION_ANIM_FAIL"):
        check(f"motion log/config literal present: {tok}", tok in inl_text)
    update_start = inl_code.find("void Update(UThreeBodyHeroAppearance* App")
    update_end = inl_code.find("void UpdateExpression(", update_start)
    update_code = inl_code[update_start:update_end] if update_start >= 0 and update_end > update_start else ""
    check("Update body has no per-frame asset loading/object creation",
          bool(update_code) and not any(t in update_code for t in ("LoadAsset<", "LoadObject<", "RequestAsyncLoad", "NewObject<", "UMaterialInstanceDynamic::Create")))
    check("motion cleanup clears montage/driver state in Shutdown",
          all(t in inl_code for t in ("ActiveActionMontage = nullptr;", "ActiveDriver = EMotionDriver::Legacy;", "PendingDriver = EMotionDriver::Legacy;")))
    check("action repeat/rapid logging and montage stop-before-play present",
          "bRepeatTrigger" in inl_code and "repeat=%d rapid=%d" in inl_text and "Montage_Stop" in inl_code)
    check("BS axis configurable clamp present",
          "DirectionAxis" in inl_code and "SpeedAxis" in inl_code and "BlendInput[Config.Motion.BlendSpace.DirectionAxis]" in inl_code)
    check("sprint overdrive only when speed exceeds BS SpeedMax", "if (MotionBlendSpeed > Config.Motion.BlendSpace.SpeedMax" in inl_code)
    check("ResetState clears motion phase/cursors and stops montage",
          "StopActionAnim(0.05f);" in inl_code and "for (int32 I = 0; I < 5; ++I) ActionCursor[I] = 0;" in inl_code)
    check("single-node fallback still uses native single node playback only (no pose DIY)",
          "PlayBlendSpaceAsset" in inl_code and "Source->PlayAnimation(Assets.MotionBlendSpace, true)" in inl_code)
    check("candidate inl did not modify cpp/header/config via includes",
          "ThreeBodyHeroAppearance.generated.h" not in inl_text and '#include "ThreeBodyCharacter.h"' in inl_text)

    # Engine 5.9 local header API compatibility (read-only)
    eng = ENGINE_ROOT
    api_specs = [
        ("UAnimSingleNodeInstance::SetBlendSpacePosition", "Engine/Source/Runtime/Engine/Classes/Animation/AnimSingleNodeInstance.h", "SetBlendSpacePosition"),
        ("UAnimSingleNodeInstance::GetCurrentTime", "Engine/Source/Runtime/Engine/Classes/Animation/AnimSingleNodeInstance.h", "GetCurrentTime"),
        ("UAnimSingleNodeInstance::GetPlayRate", "Engine/Source/Runtime/Engine/Classes/Animation/AnimSingleNodeInstance.h", "GetPlayRate"),
        ("UAnimSingleNodeInstance::SetPlayRate", "Engine/Source/Runtime/Engine/Classes/Animation/AnimSingleNodeInstance.h", "SetPlayRate"),
        ("USkeletalMeshComponent::GetSingleNodeInstance", "Engine/Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h", "GetSingleNodeInstance"),
        ("USkeletalMeshComponent::PlayAnimation(UAnimationAsset*)", "Engine/Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h", "PlayAnimation(class UAnimationAsset* NewAnimToPlay"),
        ("USkeletalMeshComponent::SetAnimInstanceClass", "Engine/Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h", "SetAnimInstanceClass"),
        ("USkeletalMeshComponent::GlobalAnimRateScale public", "Engine/Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h", "float GlobalAnimRateScale;"),
        ("UAnimMontage::CreateSlotAnimationAsDynamicMontage", "Engine/Source/Runtime/Engine/Classes/Animation/AnimMontage.h", "CreateSlotAnimationAsDynamicMontage("),
        ("UAnimInstance::Montage_Play", "Engine/Source/Runtime/Engine/Classes/Animation/AnimInstance.h", "Montage_Play(UAnimMontage* MontageToPlay"),
        ("UAnimInstance::Montage_Stop", "Engine/Source/Runtime/Engine/Classes/Animation/AnimInstance.h", "Montage_Stop(float InBlendOutTime"),
        ("UAnimInstance::Montage_IsPlaying", "Engine/Source/Runtime/Engine/Classes/Animation/AnimInstance.h", "Montage_IsPlaying(const UAnimMontage*"),
        ("UAnimationAsset::GetPlayLength", "Engine/Source/Runtime/Engine/Classes/Animation/AnimationAsset.h", "GetPlayLength()"),
    ]
    for label, relp, token in api_specs:
        p = eng / relp
        ok = p.exists() and token in p.read_text(encoding="utf-8", errors="replace")
        check(f"UE 5.9 engine API: {label}", ok, str(p))
    plugin_p = eng / "Engine/Plugins/Animation/ControlRig/ControlRig.uplugin"
    if plugin_p.exists():
        d = json.loads(plugin_p.read_text(encoding="utf-8"))
        check("ControlRig plugin EnabledByDefault", bool(d.get("EnabledByDefault")))
    else:
        check("ControlRig plugin file exists", False, str(plugin_p))

    # Motion config / audit / metrics report checks
    sys.path.insert(0, str(HERE.parent))
    try:
        import audit_motion
        cfg_audit = audit_motion.audit_motion_config()
        check("motion config audit valid (all /Game/Guard refs exist, BS axes match, slots match)", cfg_audit["valid"], cfg_audit["errors"])
        check("motion config warnings empty", not cfg_audit["warnings"], cfg_audit["warnings"])
        check("motion config keeps hero appearance config untouched", cfg_audit["config_file"].endswith("threebody-hero-motion.json"))
        bs = audit_motion.audit_blendspace()
        check("BS 27 samples / 17 unique animations / axes Direction,Speed",
              bs["sample_count"] == 27 and bs["unique_animations"] == 17 and bs["axis_order"] == ["Direction", "Speed"]
              and bs["direction_axis_range_deg"] == [-180.0, 180.0] and bs["speed_axis_max_cm_s"] == 600.0,
              {"samples": bs["sample_count"], "unique": bs["unique_animations"], "axes": bs["axis_order"]})
        check("BS all referenced animation files exist", bs["imports_all_exist"], bs["missing_animation_files"])
        abp_audit = audit_motion.audit_abp()
        check("ABP_Unarmed CDO DefaultSlot evidence", abp_audit["cdo_contains_default_slot"] is True)
        check("ABP_Unarmed package refs all exist", not abp_audit["package_refs"]["missing"], abp_audit["package_refs"]["missing"])
        check("CR_Mannequin_FootIK package refs all exist", not abp_audit["control_rig"]["package_refs"]["missing"], abp_audit["control_rig"]["package_refs"]["missing"])
    except Exception as exc:
        check("audit_motion import/run", False, str(exc))

    try:
        import build_motion_config
        check("motion config equals deterministic builder output",
              build_motion_config.dump_config() == cand_cfg.read_text(encoding="utf-8"))
    except Exception as exc:
        check("motion config builder check", False, str(exc))

    metrics_report_p = STAGE / "docs/METRICS_SELF_TEST.json"
    if metrics_report_p.exists():
        mr = json.loads(metrics_report_p.read_text(encoding="utf-8"))
        check("synthetic metric formula self-test PASS (not real-device data)",
              mr.get("synthetic_only") is True and mr.get("result") == "PASS" and mr.get("failed") == 0,
              {"passed": mr.get("passed"), "failed": mr.get("failed")})
    else:
        check("synthetic metric self-test report exists", False, str(metrics_report_p))

    # Patch replay in Stage-only sandbox
    patches = [STAGE / "Patches/01_ThreeBodyHeroGuardPass.inl.patch", STAGE / "Patches/02_threebody-hero-motion.json.patch", STAGE / "Patches/MotionAudit_combined.patch"]
    for p in patches:
        check(f"patch exists: {p.name}", p.exists())
    if all(p.exists() for p in patches[:2]):
        box = STAGE / ".verify_sandbox_v"
        try:
            if box.exists():
                shutil.rmtree(box)
            (box / "Source/ThreeBody").mkdir(parents=True)
            (box / "Content/Data").mkdir(parents=True)
            shutil.copy2(base_inl, box / inl_rel)
            shutil.copy2(base_hero_json, box / hero_json_rel)
            env = dict(os.environ)
            env["GIT_CEILING_DIRECTORIES"] = str(box.parent)
            git_base = ["git", "-c", "core.autocrlf=false", "apply"]
            ok = True
            for p in patches[:2]:
                r = subprocess.run(git_base + ["--check", str(p)], cwd=str(box), capture_output=True, text=True, env=env)
                if r.returncode != 0:
                    ok = False
                    break
            if ok:
                for p in patches[:2]:
                    r = subprocess.run(git_base + [str(p)], cwd=str(box), capture_output=True, text=True, env=env)
                    if r.returncode != 0:
                        ok = False
                        break
            check("real git apply --check/apply in Stage sandbox succeeded", ok)
            check("sandbox applied inl byte-exact candidate", (box / inl_rel).exists() and sha256_file(box / inl_rel) == cand_inl_sha)
            check("sandbox applied motion json byte-exact candidate", (box / cfg_rel).exists() and sha256_file(box / cfg_rel) == cand_cfg_sha)
            check("sandbox hero appearance json untouched", sha256_file(box / hero_json_rel) == base_hero_sha)
        finally:
            if box.exists():
                shutil.rmtree(box)
        check("main project inl unchanged after sandbox patch replay", sha256_file(proj_inl) == main_inl_sha)
        check("main project motion json state unchanged after sandbox replay", (sha256_file(proj_motion_json) if proj_motion_json.exists() else None) == main_motion_sha)

    # Stage scripts compile in-memory (no pycache writes)
    tool_dir = HERE.parent
    py_errors: List[str] = []
    for py in sorted(tool_dir.glob("*.py")):
        try:
            compile(py.read_text(encoding="utf-8"), str(py), "exec")
        except Exception as exc:
            py_errors.append(f"{py.name}: {exc}")
    check("all MotionAudit Python tools compile (in-memory compile())", not py_errors, py_errors)

    measure_txt = (tool_dir / "measure_motion.py").read_text(encoding="utf-8") if (tool_dir / "measure_motion.py").exists() else ""
    measure_code = strip_cpp_comments_strings(measure_txt)
    for tok in ("register_slate_post_tick_callback", "ResidentMcpClient", "is_pie_running", "apply_input", "get_pie_world",
                "offline-analyze", "metrics_motion", "evaluate_scenario", "expect_triggers"):
        check(f"measure_motion token present: {tok}", tok in measure_txt)
    metrics_txt = (tool_dir / "metrics_motion.py").read_text(encoding="utf-8") if (tool_dir / "metrics_motion.py").exists() else ""
    for tok in ("foot_slip_cm_s_p95", "foot_slip_pct_p95", "pose_step_spikes", "yaw_snap", "action_logs_consistent", "frame_gaps"):
        check(f"metrics_motion token present: {tok}", tok in metrics_txt)
    for bad in ("UnrealEditor.exe", "UnrealEditor-Cmd", "start_pie.py", "stop_pie.py", "subprocess", "os.system", "Popen", "taskkill"):
        check(f"measure_motion does not launch/stop processes: {bad} absent", bad not in measure_code)
    install_txt = (tool_dir / "install_motion.py").read_text(encoding="utf-8") if (tool_dir / "install_motion.py").exists() else ""
    check("install_motion defaults to dry-run and supports restore-backup",
          "--dry-run" in install_txt and "--restore-backup" in install_txt and "if not args.apply:" in install_txt and "DRY-RUN: no files written" in install_txt)
    check("docs/README deliverables exist",
          (STAGE / "README.md").exists() and (STAGE / "docs/IMPLEMENTATION_NOTES.md").exists() and (STAGE / "docs/MEASUREMENT_PLAN.md").exists())

    audit_report_p = STAGE / "docs/AUDIT_REPORT.json"
    if audit_report_p.exists():
        ar = json.loads(audit_report_p.read_text(encoding="utf-8"))
        check("AUDIT_REPORT.json real offline facts present",
              ar.get("meta", {}).get("offline_only") is True and ar.get("project_animations", {}).get("count", 0) >= 20
              and ar.get("blendspace", {}).get("sample_count") == 27 and ar.get("motion_config", {}).get("valid") is True)
        check("AUDIT_REPORT flags GuardPass01 equal-value assertion",
              any("retargeted pose differs" in (x.get("name") or "") for x in ar.get("historical_real_device", {}).get("guard_pass01_20261222_025554", {}).get("invalid_or_weak_assertions", [])))
    else:
        check("AUDIT_REPORT.json exists", False, str(audit_report_p))

    failed = [c for c in checks if not c["pass"]]
    report = {
        "timestamp": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "offline_only": True,
        "not_executed": ["UE editor/game launch", "UE MCP", "UBT/UAT/Live Coding", "PIE", "real-device measurement"],
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "total": len(checks),
        "result": "PASS" if not failed else "FAIL",
        "project_state": state,
        "hashes": {
            "baseline_inl": base_inl_sha, "candidate_inl": cand_inl_sha, "project_inl": main_inl_sha,
            "baseline_hero_json": base_hero_sha, "project_hero_json": main_hero_sha,
            "candidate_motion_json": cand_cfg_sha, "project_motion_json": main_motion_sha,
        },
        "checks": checks,
        "failed_checks": [c["name"] for c in failed],
    }
    out = pathlib.Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT: {report['result']} passed={report['passed']} failed={report['failed']} total={report['total']} state={state}")
    print("report:", out)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
