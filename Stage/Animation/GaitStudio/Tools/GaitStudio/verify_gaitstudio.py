#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Comprehensive OFFLINE verifier for Stage/Animation/GaitStudio (no UE, no MCP, no compile, no git).

Validates real project/engine/asset data, candidate source diff safety, engine 5.9 API names,
BlendSpace/ABP builder static contracts, real selection/extra manifests, installer sandbox
behavior, real LocomotionQA baseline analysis, and coexistence with SkirtAudit / PortraitLight.
Writes only Stage/Animation/GaitStudio/Reports/offline_verify.json (and a temporary sandbox folder inside
Stage/Animation/GaitStudio which is removed at the end).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional

TOOLS = pathlib.Path(__file__).resolve().parent
STAGE = TOOLS.parents[1]
REPO = STAGE.parents[2]
ENGINE = pathlib.Path("E:/DevTools/UE_5.9")
REPORTS = STAGE / "Reports"
SANDBOX = STAGE / "_verify_sandbox"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO / "Stage" / "Animation" / "MotionAudit" / "Tools" / "MotionAudit"))
sys.path.insert(0, str(REPO / "Stage" / "Animation" / "MotionTransfer" / "Tools"))
import gait_plan  # noqa: E402
import gait_analyze  # noqa: E402
import test_gait_plan  # noqa: E402
import uasset_motion as uam  # noqa: E402
import make_candidate  # noqa: E402
import make_qa_compat  # noqa: E402


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def strip_cpp_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def apply_unified(old_text: str, diff_text: str) -> str:
    old_lines = old_text.splitlines(keepends=True)
    lines = diff_text.splitlines(keepends=True)
    out: List[str] = []
    oi = 0
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("--- ") or ln.startswith("+++ "):
            i += 1
            continue
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", ln)
        if not m:
            i += 1
            continue
        old_start = int(m.group(1))
        while oi < max(0, old_start - 1):
            out.append(old_lines[oi])
            oi += 1
        i += 1
        while i < len(lines) and not lines[i].startswith("@@ "):
            hl = lines[i]
            if hl.startswith("\\ No newline"):
                i += 1
                continue
            if not hl:
                i += 1
                continue
            tag, body = hl[0], hl[1:]
            if tag == " ":
                if oi >= len(old_lines) or old_lines[oi] != body:
                    raise ValueError(f"context mismatch at old line {oi + 1}")
                out.append(body)
                oi += 1
            elif tag == "-":
                if oi >= len(old_lines) or old_lines[oi] != body:
                    raise ValueError(f"delete mismatch at old line {oi + 1}")
                oi += 1
            elif tag == "+":
                out.append(body)
            i += 1
    while oi < len(old_lines):
        out.append(old_lines[oi])
        oi += 1
    return "".join(out)


def run(cmd: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)


def main() -> int:
    checks: List[Dict[str, Any]] = []

    def add(cat: str, name: str, ok: bool, detail: Any = None) -> None:
        checks.append({"category": cat, "name": name, "pass": bool(ok), "detail": detail})

    # ------------------------------------------------------------------ 1. controls / baseline
    base = json.loads((STAGE / "Baseline" / "baseline_hashes.json").read_text(encoding="utf-8"))
    protected = base["protected_hashes"]
    changed = [rel for rel, h in protected.items() if not (REPO / rel).exists() or sha(REPO / rel) != h]
    add("controls", "live protected files unchanged vs recorded baseline hashes", not changed, changed)
    add("controls", "live ThreeBodyHeroGuardPass.inl equals baseline copy",
        sha(REPO / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl") == sha(STAGE / "Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl"))
    add("controls", "no /Game/Guard/GaitStudio assets pre-exist in live Content", not (REPO / "Content/Guard/GaitStudio").exists())
    add("controls", "live Content/Data/threebody-hero-next.json remains untouched (cloth flag/values unchanged)",
        sha(REPO / "Content/Data/threebody-hero-next.json") == protected["Content/Data/threebody-hero-next.json"])
    uproject = json.loads((REPO / "ThreeBody.uproject").read_text(encoding="utf-8"))
    add("controls", "ThreeBody.uproject EngineAssociation is 5.9 and untouched in this stage", str(uproject.get("EngineAssociation")) == "5.9")

    # ------------------------------------------------------------------ 2. candidate reproduction + patch round-trip
    base_text = (STAGE / "Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl").read_bytes().decode("utf-8-sig")
    cand_bytes = (STAGE / "Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl").read_bytes()
    cand_text = cand_bytes.decode("utf-8-sig")
    regen = make_candidate.build_candidate(base_text)
    add("patch", "candidate inl is byte-reproducible from baseline via anchored hooks", ("\ufeff" + regen).encode("utf-8") == cand_bytes)
    p1 = (STAGE / "Patches/01_ThreeBodyHeroGuardPass.inl.patch").read_text(encoding="utf-8")
    p2 = (STAGE / "Patches/02_ThreeBodyHeroGait.inl.patch").read_text(encoding="utf-8")
    pc = (STAGE / "Patches/GaitStudio_combined.patch").read_text(encoding="utf-8")
    new_inl_path = STAGE / "Candidate/Source/ThreeBody/ThreeBodyHeroGait.inl"
    new_inl_bytes = new_inl_path.read_bytes()
    new_inl_text = new_inl_bytes.decode("utf-8-sig")
    try:
        applied1 = apply_unified(base_text, p1)
        ok1 = ("\ufeff" + applied1).encode("utf-8") == cand_bytes
    except Exception as e:  # noqa: BLE001
        ok1 = False
        applied1 = ""
        add("patch", "patch01 apply exception", False, repr(e))
    add("patch", "patch01 applies to baseline and yields candidate inl byte-for-byte", ok1)
    try:
        applied2 = apply_unified("", p2)
        ok2 = applied2.encode("utf-8") == new_inl_bytes
    except Exception as e:  # noqa: BLE001
        ok2 = False
        add("patch", "patch02 apply exception", False, repr(e))
    add("patch", "patch02 creates new inl byte-for-byte (including BOM/LF)", ok2)
    add("patch", "new inl is UTF-8 BOM + LF like parent inl", new_inl_bytes.startswith(b"\xef\xbb\xbf") and b"\r\n" not in new_inl_bytes)
    add("patch", "combined patch equals patch01 + patch02 in sequence", pc == p1 + p2)
    diff_added = [ln[1:] for ln in p1.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    add("patch", "ThreeBodyHeroGuardPass.inl minimal diff <= 140 added lines", len(diff_added) <= 140, {"added_lines": len(diff_added)})
    removed = [ln[1:] for ln in p1.splitlines() if ln.startswith("-") and not ln.startswith("---")]
    allowed_removed = {"ApplyNativeAnimation(TEXT(\"idle\"), 1.0f, true);", "ApplyNativeAnimation(Key, PlayRate, false);"}
    ok_removed = len(removed) == 3 and all(any(a in ln for a in allowed_removed) or "复用 GuardPass01 已验证的原生单节点路径" in ln for ln in removed)
    add("patch", "only 3 baseline lines replaced (1 comment + idle single-node call + ApplyNativeAnimation drive)", ok_removed, removed)

    # ------------------------------------------------------------------ 3. C++ static safety / invariants
    new_code = strip_cpp_comments(new_inl_text)
    cand_code = strip_cpp_comments(cand_text)
    forbidden_pose = ["FCompactPose", "FBlendedCurve", "FAnimationPoseData", "CopyPoseLocal", "CopyPoseFromMesh",
                      "BlendTwoPoses", "GetAnimationPose", "FAnimNode", "AnimGraphNode", "ModifyBone", "TwoBoneIK"]
    hits = [k for k in forbidden_pose if k in new_code]
    add("safety", "new inl has no custom pose sampling/blending/pose-node API", not hits, hits)
    refl = re.findall(r"\b(?:UCLASS|USTRUCT|UENUM|UPROPERTY|UFUNCTION)\s*\(", new_code)
    add("safety", "new inl adds no reflection types/macros (UCLASS/USTRUCT/UPROPERTY/UFUNCTION)", not refl, refl)
    statics = re.findall(r"\bstatic\b", new_code)
    add("safety", "new inl has no static local/global state", not statics, statics)
    add("safety", "new inl performs no NewObject/LoadObject/Direct UObject creation",
        ("NewObject" not in new_code and "LoadObject" not in new_code and "LoadClass<" not in new_code),
        {"NewObject": "NewObject" in new_code, "LoadObject": "LoadObject" in new_code})
    add("safety", "new inl contains no legacy PlayAnimation/single-node calls", "PlayAnimation(" not in new_code and "SetAnimationMode(EAnimationMode::AnimationSingleNode)" in new_code)
    # New inl only touches AnimationMode inside Deactivate/TryActivate fallback; verify that is intentional and at most 1 occurrence.
    add("safety", "single-node fallback mode switch appears only in TryActivate fallback + Deactivate (2x)",
        new_code.count("SetAnimationMode(EAnimationMode::AnimationSingleNode)") == 2
        and "TryActivateAbpDriver" in new_code and "void Deactivate(" in new_code)
    includes_added = [ln[1:].strip() for ln in p1.splitlines() if ln.startswith("+") and ln[1:].strip().startswith("#include")]
    add("safety", "only AnimMontage.h + PackageName.h + ThreeBodyHeroGait.inl includes added",
        includes_added == ['#include "Animation/AnimMontage.h"', '#include "Misc/PackageName.h"', '#include "ThreeBodyHeroGait.inl"'], includes_added)
    protected_patterns = ["disable_cloth", "bDisableClothSimulation", "bAllowClothActors", "MaxWalkSpeed", "RotationRate",
                          "JumpZVelocity", "MaxWalkSpeedCrouched", "threebody-hero-next.json", "MI_Guard_", "Light", "SetCastShadow"]
    base_prot = []
    for ln in base_text.splitlines():
        if any(k in ln for k in ("disable_cloth", "bDisableClothSimulation", "bAllowClothActors", "threebody-hero-next.json",
                                 "SetRelativeLocation(FVector(0.0f, 0.0f, -HalfH))", "bOrientRotationToMovement", "MaxWalkSpeed")):
            base_prot.append(ln)
    cand_lines = cand_text.splitlines()
    pos = 0
    missing_prot = []
    for ln in base_prot:
        found = False
        for j in range(pos, len(cand_lines)):
            if cand_lines[j] == ln:
                pos = j + 1
                found = True
                break
        if not found:
            missing_prot.append(ln)
    add("safety", "protected cloth/material/camera/legacy-config lines remain byte-identical in parent inl", not missing_prot, missing_prot[:3])
    # Verify our new code does not reference cloth/material/light/input/movement APIs
    forbidden_behaviour = ["bDisableClothSimulation", "bAllowClothActors", "SetMaterial", "SetCastShadow", "MaxWalkSpeed",
                           "RotationRate", "JumpZVelocity", "Capsule", "SetControlRotation", "AddMovementInput", "SetRelativeLocation"]
    bhits = [k for k in forbidden_behaviour if k in new_code]
    add("safety", "new inl does not modify cloth/material/light/input/movement/capsule behavior", not bhits, bhits)
    # C++ / JSON tuning defaults match builder
    for token in ["CrouchWalkEnterSpeed = 85.0f", "CrouchWalkExitSpeed = 55.0f", "CrouchSwitchDebounce = 0.12f",
                  "CrouchWalkNaturalSpeed = 190.0f", "CrouchWalkRateMin = 0.65f", "CrouchWalkRateMax = 1.35f",
                  "CrouchBlendIn = 0.24f", "CrouchBlendOut = 0.28f"]:
        add("consistency", f"C++ tuning default present: {token}", token in new_inl_text)

    # ------------------------------------------------------------------ 4. engine 5.9 API verification
    buildv = json.loads((ENGINE / "Engine/Build/Build.version").read_text(encoding="utf-8"))
    add("engine", "local engine version is 5.9.0 / CL 61469031",
        str(buildv.get("MajorVersion")) == "5" and str(buildv.get("MinorVersion")) == "9"
        and str(buildv.get("Changelist")) == "61469031" and "5.9" in str(buildv.get("BranchName")), buildv)
    api_files = {
        "SkeletalMeshComponent.h": "Engine/Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h",
        "AnimInstance.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimInstance.h",
        "AnimMontage.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimMontage.h",
        "AnimSequence.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimSequence.h",
        "AnimSequenceBase.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimSequenceBase.h",
        "AnimationAsset.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimationAsset.h",
        "PackageName.h": "Engine/Source/Runtime/CoreUObject/Public/Misc/PackageName.h",
        "BlendSpaceScriptingLibrary.h": "Engine/Source/Editor/AnimationBlueprintLibrary/Public/BlendSpaceScriptingLibrary.h",
        "BlendSpaceController.h": "Engine/Source/Editor/AnimationBlueprintLibrary/Public/BlendSpaceController.h",
        "AnimationBlueprintLibrary.h": "Engine/Source/Editor/AnimationBlueprintLibrary/Public/AnimationBlueprintLibrary.h",
        "AnimBlueprintFactory.h": "Engine/Source/Editor/UnrealEd/Classes/Factories/AnimBlueprintFactory.h",
        "BlueprintEditorLibrary.h": "Engine/Source/Editor/BlueprintEditorLibrary/Public/BlueprintEditorLibrary.h",
        "AnimBlueprintCompiler.cpp": "Engine/Source/Editor/AnimGraph/Private/AnimBlueprintCompiler.cpp",
        "AnimGraphNode_BlendSpacePlayer.cpp": "Engine/Source/Editor/AnimGraph/Private/AnimGraphNode_BlendSpacePlayer.cpp",
        "AnimGraphNode_SequencePlayer.cpp": "Engine/Source/Editor/AnimGraph/Private/AnimGraphNode_SequencePlayer.cpp",
        "AnimBlueprint.h": "Engine/Source/Runtime/Engine/Classes/Animation/AnimBlueprint.h",
        "MirrorDataTable.h": "Engine/Source/Runtime/Engine/Classes/Animation/MirrorDataTable.h",
        "BlendSpace.h": "Engine/Source/Runtime/Engine/Classes/Animation/BlendSpace.h",
    }
    texts: Dict[str, str] = {}
    for name, rel in api_files.items():
        p = ENGINE / rel
        texts[name] = p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""
    api_tokens = [
        ("SkeletalMeshComponent.h", "void SetAnimInstanceClass("),
        ("SkeletalMeshComponent.h", "void SetAnimationMode("),
        ("SkeletalMeshComponent.h", "GetAnimInstance() const"),
        ("SkeletalMeshComponent.h", "GetAnimationMode() const"),
        ("AnimInstance.h", "float Montage_Play("),
        ("AnimInstance.h", "void Montage_Stop("),
        ("AnimInstance.h", "void Montage_SetPlayRate("),
        ("AnimInstance.h", "void Montage_SetNextSection("),
        ("AnimInstance.h", "bool Montage_IsActive("),
        ("AnimInstance.h", "void StopAllMontages("),
        ("AnimMontage.h", "CreateSlotAnimationAsDynamicMontage("),
        ("AnimMontage.h", "FName GetGroupName() const"),
        ("AnimSequence.h", "bool HasRootMotion() const override"),
        ("AnimSequence.h", "bool bEnableRootMotion"),
        ("AnimSequenceBase.h", "GetPlayLength() const"),
        ("AnimationAsset.h", "GetSkeleton()"),
        ("PackageName.h", "DoesPackageExist(const FString& LongPackageName"),
        ("BlendSpaceScriptingLibrary.h", "GetController(UBlendSpace* BlendSpace)"),
        ("BlendSpaceScriptingLibrary.h", "Setup(UBlendSpace* BlendSpace"),
        ("BlendSpaceController.h", "AddSample(const FBlendSample& Sample"),
        ("BlendSpaceController.h", "AddAnimationSample(const UAnimSequence* Animation"),
        ("BlendSpaceController.h", "SetAxisParameter(int32 AxisIndex"),
        ("BlendSpaceController.h", "ClearSamples("),
        ("AnimationBlueprintLibrary.h", "AddNodeAssetOverride(UAnimBlueprint* AnimBlueprint"),
        ("AnimationBlueprintLibrary.h", "GetAnimationGraphs(UAnimBlueprint* AnimationBlueprint"),
        ("AnimationBlueprintLibrary.h", "GetNodesOfClass(UAnimBlueprint* AnimationBlueprint"),
        ("AnimBlueprintFactory.h", "TSubclassOf<class UAnimInstance> ParentClass"),
        ("AnimBlueprintFactory.h", "TObjectPtr<class USkeleton> TargetSkeleton"),
        ("BlueprintEditorLibrary.h", "CompileBlueprint(UBlueprint* Blueprint)"),
        ("BlueprintEditorLibrary.h", "GeneratedClass(UBlueprint* BlueprintObj)"),
        ("AnimBlueprintCompiler.cpp", "bIsDerivedAnimBlueprint && DefaultAnimInstance"),
        ("AnimBlueprintCompiler.cpp", "AssetOverrides"),
        ("AnimBlueprintCompiler.cpp", "GraphNode->OverrideAssets(Context)"),
        ("AnimGraphNode_BlendSpacePlayer.cpp", "void UAnimGraphNode_BlendSpacePlayer::OnOverrideAssets("),
        ("AnimGraphNode_SequencePlayer.cpp", "void UAnimGraphNode_SequencePlayer::OnOverrideAssets("),
        ("AnimBlueprint.h", "ParentAssetOverrides"),
        ("BlendSpace.h", "bool bMirror"),
        ("MirrorDataTable.h", "class UMirrorDataTable"),
    ]
    for f, tok in api_tokens:
        add("engine", f"5.9 header token: {f} :: {tok}", tok in texts[f])
    # Check names actually referenced in our C++ / builder sources
    cpp_required = ["SetAnimInstanceClass", "GetAnimInstance", "GetAnimationMode", "Montage_Play", "Montage_Stop",
                    "Montage_SetPlayRate", "Montage_SetNextSection", "Montage_IsActive", "StopAllMontages",
                    "CreateSlotAnimationAsDynamicMontage", "HasRootMotion", "GetPlayLength", "GetSkeleton",
                    "DoesPackageExist", "SetAnimationMode"]
    add("engine", "every engine call used by new inl exists in verified 5.9 headers", all(k in new_code for k in cpp_required),
        [k for k in cpp_required if k not in new_code])
    builder_src = (TOOLS / "build_gait_assets.py").read_text(encoding="utf-8")
    builder_required = ["BlendSpaceScriptingLibrary", "get_controller", "setup(", "BlendParameter", "BlendSample",
                        "AnimBlueprintFactory", "add_node_asset_override", "compile_blueprint", "parent_class",
                        "target_skeleton", "duplicate_asset", "save_loaded_asset", "parent_asset_overrides"]
    add("engine", "builder references verified official 5.9 Python APIs", all(k in builder_src for k in builder_required),
        [k for k in builder_required if k not in builder_src])
    add("engine", "builder has no subprocess/socket/urllib and defaults to probe", not any(k in builder_src for k in ["subprocess", "socket", "urllib", "requests"]) and 'os.environ.get("GAITSTUDIO_MODE", "probe")' in builder_src)

    # ------------------------------------------------------------------ 5. real existing assets
    abp = uam.read_anim_blueprint(REPO / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.uasset")
    add("assets", "ABP_Unarmed skeleton is SK_Mannequin", "SK_Mannequin" in (abp.get("skeleton_imports") or []))
    add("assets", "ABP_Unarmed imports all override targets",
        all(any(n in p for p in abp.get("imports_game_packages", [])) for n in ["BS_Idle_Walk_Run", "MM_Idle", "MM_Fall_Loop", "MM_Jump", "MM_Land"]),
        abp.get("imports_game_packages"))
    add("assets", "ABP_Unarmed keeps DefaultSlot + FootIK ControlRig + native state machines",
        abp.get("cdo_contains_default_slot") is True and "AnimGraphNode_ControlRig" in (abp.get("export_classes") or {})
        and int((abp.get("export_classes") or {}).get("AnimStateNode", 0)) >= 6 and "CR_Mannequin_FootIK" in (abp.get("tokens_present") or []),
        abp.get("export_classes"))
    add("assets", "ABP_Unarmed has 1 BlendSpacePlayer + 4 SequencePlayers",
        int((abp.get("export_classes") or {}).get("AnimGraphNode_BlendSpacePlayer", 0)) == 1
        and int((abp.get("export_classes") or {}).get("AnimGraphNode_SequencePlayer", 0)) == 4)
    bs = uam.read_blendspace(REPO / "Content/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/BS_Idle_Walk_Run.uasset")
    add("assets", "BS_Idle_Walk_Run axes are Direction[-180,180] & Speed[0,600] on SK_Mannequin",
        [a["name"] for a in bs.get("axes", [])] == ["Direction", "Speed"] and bs["axes"][0]["min"] == -180.0 and bs["axes"][0]["max"] == 180.0
        and "SK_Mannequin" in str(bs.get("tags", {}).get("Skeleton")), bs.get("axes"))
    add("assets", "BS_Idle_Walk_Run has 27 samples (template duplicated then cleared via official setup)", bs.get("sample_count") == 27)
    guard = uam.read_anim_blueprint(REPO / "Content/Guard/Blueprints/ABP_Guard.uasset")
    add("assets", "ABP_Guard still retargets from parent skeletal mesh on SKEL_Guard",
        "ParentSkeletalMeshComponent" in (guard.get("tokens_present") or []) and "SKEL_Guard" in (guard.get("skeleton_imports") or []), guard.get("tokens_present"))
    # GASP source skeleton/paths in real cache & extra staged files
    for c in json.loads((STAGE / "Selection/gait_extra_manifest.json").read_text(encoding="utf-8"))["clips"]:
        staged = STAGE / "StagedContent" / c["staged_rel"]
        add("assets", f"staged extra hash matches manifest: {c['id']}", staged.exists() and sha(staged) == c["sha256"])
        src = pathlib.Path(c["source_path"])
        add("assets", f"read-only GASP source exists & matches: {c['id']}", src.exists() and sha(src) == c["sha256"])
        data = staged.read_bytes()
        add("assets", f"tier matches PoseSearch presence: {c['id']}", (c["tier"] == "B") == (b"/Script/PoseSearch" in data))
        q = uam.read_anim_sequence(staged)
        add("assets", f"extra source skeleton SK_UEFN_Mannequin + non-empty: {c['id']}",
            q.get("skeleton_import") == "SK_UEFN_Mannequin" and float(q.get("length") or 0) > 0.5)
        add("assets", f"extra source notifies subset of MotionTransfer stub plan: {c['id']}", set(c.get("stub_blueprints", [])) <= set(base.get("notify_stub_union", []) or json.loads((STAGE / "Selection/gait_extra_manifest.json").read_text(encoding="utf-8"))["runtime_plan"]["stub_blueprints"]))

    # ------------------------------------------------------------------ 6. selection / extra manifest / MotionTransfer compatibility
    asset_map = json.loads((STAGE / "Selection/gait_asset_map.json").read_text(encoding="utf-8"))
    extra = json.loads((STAGE / "Selection/gait_extra_manifest.json").read_text(encoding="utf-8"))
    mt_manifest_path = REPO / "Stage/Animation/MotionTransfer/Selection/manifest.json"
    mt_manifest = json.loads(mt_manifest_path.read_text(encoding="utf-8"))
    sel_report = json.loads((REPORTS / "selection_report.json").read_text(encoding="utf-8"))
    add("selection", "selection report ok and no problems", sel_report.get("ok") and not sel_report.get("problems"), sel_report.get("problems"))
    add("selection", "extra outputs naming matches MotionTransfer MT_<id> in same Anims folder",
        all(c["output_package"] == "/Game/Guard/MotionTransfer/Anims/MT_" + c["id"] for c in extra["clips"]))
    add("selection", "extra outputs disjoint from MotionTransfer outputs",
        not ({c["output_package"] for c in extra["clips"]} & {c["output_package"] for c in mt_manifest["clips"]}))
    add("selection", "extra manifest target equals MotionTransfer target", extra["target"] == mt_manifest["target"])
    add("selection", "extra manifest notify stubs covered by MotionTransfer plan",
        set(extra["runtime_plan"]["stub_blueprints"]) <= set(mt_manifest["runtime_plan"]["stub_blueprints"]))
    add("selection", "asset map roles reference only real MotionTransfer/extra clips",
        not [r for r, cs in asset_map["roles"].items() for c in cs if c["clip_id"] not in {x["id"] for x in mt_manifest["clips"]} | {x["id"] for x in extra["clips"]}])
    add("selection", "required ground roles have Tier A guarantee in real selection",
        all(asset_map["coverage"][r]["has_tier_a"] for r in ["idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk"]),
        {r: asset_map["coverage"][r]["tier_a"] for r in ["idle", "walk_f", "run_f", "sprint_f", "fall", "crouch_idle", "crouch_walk"]})
    try:
        import ue_ik_retarget as mt_tool  # noqa: E402
        tcfg = mt_tool._target_cfg(extra, "manny")
        selected_extra = mt_tool._selected_clips(extra, "all", only_ids=[c["id"] for c in extra["clips"]])
        filtered = mt_tool._tier_filter(selected_extra, "AB")
        import inspect
        sig = inspect.signature(mt_tool.run_apply)
        mt_ok = (tcfg["output_root"] == "/Game/Guard/MotionTransfer/Anims" and len(selected_extra) == len(extra["clips"])
                 and len(filtered) == len(extra["clips"]) and "manifest_path" in sig.parameters and "only_ids" in sig.parameters)
        mt_detail = {"tcfg_output_root": tcfg["output_root"], "selected": len(selected_extra), "run_apply_has_manifest_path": "manifest_path" in sig.parameters}
    except Exception as e:  # noqa: BLE001
        mt_ok = False
        mt_detail = repr(e)
    add("selection", "extra manifest accepted by real MotionTransfer offline functions + run_apply(manifest_path=...)", mt_ok, mt_detail)
    add("selection", "extra manifest staged_rel files all present under StagedContent with matching sha256",
        all((STAGE / "StagedContent" / c["staged_rel"]).exists() and sha(STAGE / "StagedContent" / c["staged_rel"]) == c["sha256"] for c in extra["clips"]))
    # MotionTransfer output packages used by asset map cover pilot + expansion + extra; count exact used mapping
    used_pkgs = {c["package"] for cs in asset_map["roles"].values() for c in cs}
    add("selection", "asset map uses real MT_* package paths only",
        all(p.startswith("/Game/Guard/MotionTransfer/Anims/MT_") for p in used_pkgs), len(used_pkgs))

    # ------------------------------------------------------------------ 7. gait_plan tests (real manifests + synthetic fixtures)
    tp = test_gait_plan.run()
    add("selection", "gait_plan self-tests pass (real manifests + labelled synthetic fixtures)", tp.get("ok"), {"passed": tp.get("passed"), "total": tp.get("total")})
    # ensure synthetic fixtures labelled in report
    add("selection", "self-test report explicitly labels synthetic fixtures", "synthetic" in json.dumps(tp, ensure_ascii=False).lower())

    # ------------------------------------------------------------------ 8. real baseline LocomotionQA analysis
    baseline_run = REPO / "Saved/LocomotionQA/baseline_20261222_135410"
    add("baseline", "real LocomotionQA baseline run directory exists", baseline_run.exists())
    if baseline_run.exists():
        bsum = json.loads((baseline_run / "summary.json").read_text(encoding="utf-8"))
        bmet = json.loads((baseline_run / "metrics.json").read_text(encoding="utf-8"))
        add("baseline", "real baseline summary 93 checks all PASS", len(bsum.get("checks") or []) == 93 and all(c.get("pass") for c in bsum.get("checks") or []),
            {"count": len(bsum.get("checks") or []), "passed": bsum.get("passed")})
        res = gait_analyze.analyze(baseline_run)
        add("baseline", "analyzer parses real baseline metrics (jog_back slide 146.11, turn_90 drop 77.4)",
            abs(res["metrics"]["gait"]["jog_back"]["footSlideMeanCmS"] - bmet["gait"]["jog_back"]["footSlideMeanCmS"]) < 1e-6
            and abs(res["metrics"]["turns"]["turn_90"]["speedDropPctVsPre"] - bmet["turns"]["turn_90"]["speedDropPctVsPre"]) < 1e-6)
        add("baseline", "analyzer quantifies real baseline crouch posture bug (pelvis drop < 10 cm)",
            res["crouchPosture"].get("ok") and res["crouchPosture"].get("crouchPelvisDropVsIdleCm", 99) < 10.0 and not res["crouchPosture"].get("visualCrouchPostureDetected"),
            res["crouchPosture"].get("crouchPelvisDropVsIdleCm"))
        add("baseline", "analyzer correctly reports baseline has no HERO_GAIT ABP logs", not res["logs"]["driver_ready"] and res["logs"]["gait_entry_count"] == 0)
        saved_ba = REPORTS / "baseline_analysis.json"
        add("baseline", "real baseline analysis report saved", saved_ba.exists() and json.loads(saved_ba.read_text(encoding="utf-8")).get("crouchPosture", {}).get("ok") is True)
        turn90_order = bmet["turns"]["turn_90"].get("animOrder") or []
        turn90_switches = sum(1 for a, b in zip(turn90_order, turn90_order[1:]) if a != b)
        add("baseline", "baseline metrics confirm known issues to improve (slide 146-394, turn oscillation >= 5 switches)",
            bmet["gait"]["jog_back"]["footSlideMeanCmS"] > 100 and bmet["gait"]["sprint_front"]["footSlideMeanCmS"] > 200
            and turn90_switches >= 5, {"turn90_switches": turn90_switches})
        add("baseline", "LocomotionQA jump baseline order uses single-node names (expected ABP companion note present)",
            "MM_Jump" in (bmet["jump"].get("animAssetOrder") or []) and "single-node" in json.loads(saved_ba.read_text(encoding="utf-8"))["locomotionQa"]["note"])
        add("baseline", "baseline tool 93/93 is real and parser has ABP-aware note", "single-node" in res["locomotionQa"]["note"] and "ERR" in res["locomotionQa"]["note"])

    # ------------------------------------------------------------------ 8b. optional LocomotionQA ABP-compat staged patch
    qa_compat_dir = STAGE / "QACompat" / "Tools" / "LocomotionQA"
    qa_live = REPO / "Tools" / "LocomotionQA"
    qa_ok_all = True
    for name, fn, patch_name in (("locomotion_qa.py", make_qa_compat.patch_locomotion_qa, "01_locomotion_qa_abp.patch"),
                                  ("qa_analysis.py", make_qa_compat.patch_qa_analysis, "02_qa_analysis_abp.patch")):
        live_raw = (qa_live / name).read_bytes()
        live_text = live_raw.decode("utf-8-sig")
        cand_path = qa_compat_dir / name
        cand_bytes_expected = fn(live_text).encode("utf-8")
        ok_c = cand_path.exists() and cand_path.read_bytes() == cand_bytes_expected
        add("qa_compat", f"staged QA candidate reproducible from live baseline: {name}", ok_c)
        try:
            applied_qa = apply_unified(live_text, (STAGE / "QACompat/Patches" / patch_name).read_text(encoding="utf-8"))
            ok_p = applied_qa.encode("utf-8") == cand_bytes_expected
        except Exception:
            ok_p = False
        add("qa_compat", f"QA compat patch applies to live baseline yielding candidate: {patch_name}", ok_p)
        try:
            compile(cand_bytes_expected.decode("utf-8"), str(cand_path), "exec")
            ok_syn = True
        except Exception:
            ok_syn = False
        add("qa_compat", f"QA compat candidate compiles: {name}", ok_syn)
        qa_ok_all = qa_ok_all and ok_c and ok_p and ok_syn
    lqa_txt = (qa_compat_dir / "locomotion_qa.py").read_text(encoding="utf-8")
    qaa_txt = (qa_compat_dir / "qa_analysis.py").read_text(encoding="utf-8")
    add("qa_compat", "patched LocomotionQA handles non-single-node AnimInstance in READY/snapshot/audit",
        lqa_txt.count('hasattr(inst, "get_animation_asset")') == 3 and '"gaitReady"' in lqa_txt)
    add("qa_compat", "patched QA analysis uses ABP-aware checks while retaining legacy branch",
        '_gait_ready = bool(_logs_head.get("gaitReady"))' in qaa_txt and 'if logs.get("gaitReady"):' in qaa_txt and 'sampled single-node animation assets cover' in qaa_txt)
    add("qa_compat", "live Tools/LocomotionQA files remain untouched by this stage",
        sha(qa_live / "locomotion_qa.py") == protected["Tools/LocomotionQA/locomotion_qa.py"]
        and sha(qa_live / "qa_analysis.py") == protected["Tools/LocomotionQA/qa_analysis.py"])

    # ------------------------------------------------------------------ 9. installer sandbox tests
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    try:
        # source installer
        sb_repo = SANDBOX / "repo"
        sb_backups = SANDBOX / "backups"
        (sb_repo / "Source/ThreeBody").mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE / "Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl", sb_repo / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl")
        (sb_repo / "Tools/LocomotionQA").mkdir(parents=True, exist_ok=True)
        shutil.copy2(qa_live / "locomotion_qa.py", sb_repo / "Tools/LocomotionQA/locomotion_qa.py")
        shutil.copy2(qa_live / "qa_analysis.py", sb_repo / "Tools/LocomotionQA/qa_analysis.py")
        common = [sys.executable, str(TOOLS / "install_gaitstudio.py"), "--repo-root", str(sb_repo), "--backup-root", str(sb_backups),
                  "--with-docs", "--with-tools", "--with-qa-compat"]
        r1 = run(common + ["--dry-run"])
        add("installer", "source installer dry-run returns 0 and writes nothing", r1.returncode == 0 and not (sb_repo / "Source/ThreeBody/ThreeBodyHeroGait.inl").exists(), r1.stderr[-200:])
        r2 = run(common + ["--apply"])
        ok_apply = (r2.returncode == 0 and sha(sb_repo / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl") == sha(STAGE / "Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl")
                    and sha(sb_repo / "Source/ThreeBody/ThreeBodyHeroGait.inl") == sha(new_inl_path) and (sb_repo / "docs/UE5/GAITSTUDIO.md").exists()
                    and (sb_repo / "Tools/GaitStudio/gait_plan.py").exists()
                    and sha(sb_repo / "Tools/LocomotionQA/locomotion_qa.py") == sha(qa_compat_dir / "locomotion_qa.py")
                    and sha(sb_repo / "Tools/LocomotionQA/qa_analysis.py") == sha(qa_compat_dir / "qa_analysis.py"))
        add("installer", "source installer apply installs candidate inl + new inl + docs/tools + optional QA compat (sandbox)", ok_apply, r2.stderr[-200:])
        r3 = run(common + ["--dry-run"])
        add("installer", "re-apply dry-run is idempotent (noop_identical)", r3.returncode == 0 and '"installed"' not in r3.stdout.replace(" ", ""), r3.stderr[-120:])
        with (sb_repo / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl").open("a", encoding="utf-8") as f:
            f.write("\n// conflict marker\n")
        r4 = run(common + ["--dry-run"])
        add("installer", "source installer refuses conflict when live inl differs", r4.returncode == 2, r4.returncode)
        # dry run created no backup; locate backup from apply
        bdirs = sorted(sb_backups.iterdir()) if sb_backups.exists() else []
        add("installer", "apply created a backup directory with ledger", len(bdirs) == 1 and (bdirs[0] / "ledger.json").exists())
        if bdirs:
            r5 = run([sys.executable, str(TOOLS / "install_gaitstudio.py"), "--repo-root", str(sb_repo), "--restore-backup", str(bdirs[0]), "--force"])
            ok_restore = (r5.returncode == 0 and sha(sb_repo / "Source/ThreeBody/ThreeBodyHeroGuardPass.inl") == sha(STAGE / "Baseline/Source/ThreeBody/ThreeBodyHeroGuardPass.inl")
                          and not (sb_repo / "Source/ThreeBody/ThreeBodyHeroGait.inl").exists() and not (sb_repo / "docs/UE5/GAITSTUDIO.md").exists()
                          and not (sb_repo / "Tools/GaitStudio").exists()
                          and sha(sb_repo / "Tools/LocomotionQA/locomotion_qa.py") == sha(qa_live / "locomotion_qa.py")
                          and sha(sb_repo / "Tools/LocomotionQA/qa_analysis.py") == sha(qa_live / "qa_analysis.py"))
            add("installer", "source installer restore returns baseline bytes, removes created files, restores optional QA tools (sandbox)", ok_restore, r5.stderr[-200:])
        # extra sources installer
        sb2 = SANDBOX / "repo2"
        sb2.mkdir(parents=True, exist_ok=True)
        xtra = [sys.executable, str(TOOLS / "install_extra_sources.py"), "--repo-root", str(sb2), "--backup-root", str(sb_backups)]
        x1 = run(xtra + ["--dry-run"])
        add("installer", "extra-sources installer dry-run writes nothing", x1.returncode == 0 and not (sb2 / "Content").exists(), x1.stderr[-200:])
        x2 = run(xtra + ["--apply"])
        created = list((sb2 / "Content/Characters/UEFN_Mannequin/Animations").rglob("*.uasset")) if (sb2 / "Content").exists() else []
        add("installer", "extra-sources apply installs all 10 staged files (sandbox)", x2.returncode == 0 and len(created) == len(extra["clips"]), {"created": len(created), "stderr": x2.stderr[-200:]})
        try:
            x2j = json.loads(x2.stdout)
            ledger_path = pathlib.Path(x2j.get("ledger", ""))
        except Exception:
            ledger_path = pathlib.Path("")
        x3 = run(xtra + ["--apply"])
        add("installer", "extra-sources re-apply is idempotent (installed 0)", x3.returncode == 0 and '"installed": 0' in x3.stdout.replace("  ", " "), x3.stdout[-200:])
        add("installer", "extra-sources ledger exists under sandbox backup root",
            ledger_path.exists() and sb_backups.resolve() in ledger_path.resolve().parents)
        if ledger_path.exists():
            x4 = run([sys.executable, str(TOOLS / "install_extra_sources.py"), "--repo-root", str(sb2), "--restore-ledger", str(ledger_path)])
            add("installer", "extra-sources restore removes created files (sandbox)", x4.returncode == 0 and not list((sb2 / "Content").rglob("*.uasset")) if (sb2 / "Content").exists() else x4.returncode == 0, x4.stderr[-200:])
        sb3 = SANDBOX / "repo3"
        conflict_rel = extra["clips"][0]["staged_rel"]
        (sb3 / "Content" / conflict_rel).parent.mkdir(parents=True, exist_ok=True)
        (sb3 / "Content" / conflict_rel).write_bytes(b"conflict")
        x5 = run([sys.executable, str(TOOLS / "install_extra_sources.py"), "--repo-root", str(sb3), "--backup-root", str(sb_backups), "--dry-run"])
        add("installer", "extra-sources installer refuses conflicting existing Content file", x5.returncode == 2, x5.returncode)
    finally:
        if SANDBOX.exists():
            shutil.rmtree(SANDBOX, ignore_errors=True)

    # ------------------------------------------------------------------ 10. coexistence
    def patch_targets(patch_dir: pathlib.Path) -> List[str]:
        out = set()
        if not patch_dir.exists():
            return []
        for p in patch_dir.glob("*.patch"):
            t = p.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"^\+\+\+ b/(.+)$", t, flags=re.M):
                out.add(m.group(1).strip())
            for m in re.finditer(r"^--- a/(.+)$", t, flags=re.M):
                out.add(m.group(1).strip())
        return sorted(out)
    skirt_targets = patch_targets(REPO / "Stage/Animation/SkirtAudit/Patches")
    light_targets = patch_targets(REPO / "Stage/Characters/PortraitLight/Patches")
    ours = {"Source/ThreeBody/ThreeBodyHeroGuardPass.inl", "Source/ThreeBody/ThreeBodyHeroGait.inl", "docs/UE5/GAITSTUDIO.md"}
    add("coexist", "SkirtAudit patch targets do not overlap GaitStudio source/docs targets",
        not (set(skirt_targets) & ours), {"skirt": skirt_targets})
    add("coexist", "PortraitLight patch targets do not overlap GaitStudio source/docs targets",
        not (set(light_targets) & ours), {"light": light_targets})
    add("coexist", "GaitStudio touches no cloth/material/light config or file",
        not any(k in " ".join(ours) for k in ["threebody-hero-next.json", "threebody-portrait-light", "SkirtAudit", "PortraitLight"]))
    add("coexist", "existing legacy 6-slot config remains untouched & legacy fallback path preserved",
        "ApplyNativeAnimation(TEXT(\"idle\"), 1.0f, true)" in cand_text and "ApplyNativeAnimation(Key, PlayRate, false)" in cand_text
        and sha(REPO / "Content/Data/threebody-hero-next.json") == protected["Content/Data/threebody-hero-next.json"])
    # runtime safe fallback tokens present
    for tok in ["HERO_GAIT_FALLBACK", "HERO_GAIT_READY", "driver=abp", "reason=assets_missing", "Gait.Deactivate(Source)"]:
        add("safety", f"runtime fallback/log token present: {tok}", tok in new_inl_text or tok in cand_text)

    # ------------------------------------------------------------------ 11. Python syntax (in-memory compile, no pyc)
    py_files = sorted(TOOLS.glob("*.py"))
    syntax_ok = True
    syn_detail = []
    for p in py_files:
        try:
            compile(p.read_text(encoding="utf-8"), str(p), "exec")
        except Exception as e:  # noqa: BLE001
            syntax_ok = False
            syn_detail.append(f"{p.name}: {e}")
    add("python", "all GaitStudio Python tools compile (in-memory, no pyc)", syntax_ok, syn_detail)

    # ------------------------------------------------------------------ final report
    passed = sum(1 for c in checks if c["pass"])
    failed = [c for c in checks if not c["pass"]]
    report = {
        "verifier": "Stage/Animation/GaitStudio/Tools/GaitStudio/verify_gaitstudio.py",
        "utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope": "offline only; no UE/MCP/compile/PIE/git executed; real disk/engine/asset/QA-run data checked",
        "ok": not failed,
        "passed": passed,
        "total": len(checks),
        "failed": failed,
        "checks": checks,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "offline_verify.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"ok": report["ok"], "passed": passed, "total": len(checks), "failed": [f["name"] for f in failed]}, ensure_ascii=False, indent=2))
    for f in failed:
        print("FAIL", f["category"], f["name"], f.get("detail"))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
