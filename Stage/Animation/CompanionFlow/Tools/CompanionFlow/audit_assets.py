#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CompanionFlow offline asset & engine-API audit (read-only, standard library only).

Reads:
  * Engine MetaHumanCharacter plugin UEFNAnimPreset locomotion assets (real uasset tables)
  * Bo formal assets in Content/Chaoge/Cast/MH_Bo_Optimized and wardrobe material
  * Engine 5.9 headers/sources for every API used by the candidate patch
  * Candidate Follower.inl asset paths and constants

Writes only Stage/Animation/CompanionFlow/Reports/asset_audit.json (unless --quiet).
Never starts/operates Unreal Editor or MCP.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import uasset_motion as um  # noqa: E402


def find_project_root(start: pathlib.Path) -> pathlib.Path:
    for p in [start] + list(start.parents):
        if (p / "ThreeBody.uproject").exists() and (p / "Source").exists():
            return p
    raise RuntimeError("project root with ThreeBody.uproject not found")


ROOT = find_project_root(HERE)
ENGINE = pathlib.Path(r"E:\DevTools\UE_5.9\Engine")
MH_CONTENT = ENGINE / "Plugins" / "MetaHuman" / "MetaHumanCharacter" / "Content"
LOCO_REL = "Optional/Animation/UEFNAnimPreset/Locomotion"
SELECTED = [
    ("Idle", "AS_MH_Neutral_Stand_Idle_Loop", (0.0, 0.0)),
    ("WalkF", "AS_MH_Neutral_Walk_Loop_F", (170.0, 0.0)),
    ("WalkB", "AS_MH_Neutral_Walk_Loop_B", (-170.0, 0.0)),
    ("WalkL", "AS_MH_Neutral_Walk_Loop_LR", (0.0, -170.0)),
    ("WalkR", "AS_MH_Neutral_Walk_Loop_RL", (0.0, 170.0)),
    ("RunF", "AS_MH_Neutral_Run_Loop_F", (420.0, 0.0)),
    ("RunB", "AS_MH_Neutral_Run_Loop_B", (-420.0, 0.0)),
    ("RunL", "AS_MH_Neutral_Run_Loop_LR", (0.0, -420.0)),
    ("RunR", "AS_MH_Neutral_Run_Loop_RL", (0.0, 420.0)),
]


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(p: pathlib.Path) -> str:
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return str(p)


def audit_locmotion_assets():
    loco_dir = MH_CONTENT / LOCO_REL
    all_assets = []
    for p in sorted(loco_dir.glob("*.uasset")):
        try:
            a = um.read_anim_sequence(p)
        except Exception as exc:
            all_assets.append({"name": p.stem, "error": f"{type(exc).__name__}: {exc}"})
            continue
        tags = a.get("tags") or {}
        marker_list = tags.get("AnimSyncMarkerList", "")
        markers = [m for m in marker_list.split(";") if m]
        all_assets.append({
            "name": p.stem,
            "file": str(p),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
            "package": a.get("package"),
            "length_s": a.get("length"),
            "skeleton_import": a.get("skeleton_import"),
            "skeleton_tag": tags.get("Skeleton"),
            "frames": tags.get("Number of Frames"),
            "fps": tags.get("ImportFileFramerate"),
            "enable_root_motion": tags.get("bEnableRootMotion"),
            "additive": tags.get("AdditiveAnimType"),
            "sync_markers": markers,
        })
    by_name = {a["name"]: a for a in all_assets if "name" in a}
    selected = []
    problems = []
    for role, name, coord in SELECTED:
        a = by_name.get(name)
        entry = {"role": role, "name": name, "blendspace_coord_cm_s": list(coord)}
        if not a:
            problems.append(f"missing selected asset {name}")
            entry["ok"] = False
            selected.append(entry)
            continue
        entry.update({
            "file": a["file"], "length_s": a["length_s"], "frames": a["frames"], "fps": a["fps"],
            "skeleton_import": a["skeleton_import"], "enable_root_motion": a["enable_root_motion"],
            "sync_markers": a["sync_markers"], "sha256": a["sha256"],
        })
        ok = True
        if str(a.get("enable_root_motion")) != "False":
            ok = False; problems.append(f"{name}: bEnableRootMotion != False ({a.get('enable_root_motion')})")
        if a.get("additive") != "AAT_None":
            ok = False; problems.append(f"{name}: not additive-none ({a.get('additive')})")
        if a.get("skeleton_import") != "metahuman_base_skel":
            ok = False; problems.append(f"{name}: unexpected skeleton {a.get('skeleton_import')}")
        if float(a.get("fps") or 0) < 29.9:
            ok = False; problems.append(f"{name}: unexpected fps {a.get('fps')}")
        if role != "Idle":
            if sorted(a["sync_markers"]) != ["L", "R"]:
                ok = False; problems.append(f"{name}: sync markers {a['sync_markers']} != L/R")
        entry["ok"] = ok
        selected.append(entry)
    # marker pattern check used by UBlendSpace::ValidateSampleData_Internal
    loop_patterns = {}
    for role, name, _ in SELECTED:
        a = by_name.get(name)
        if a and a["sync_markers"]:
            loop_patterns[name] = a["sync_markers"]
    # cyclic pattern equivalence check (L,R rotated matches R,L)
    def cyclic_equal(a, b):
        if len(a) != len(b) or not a:
            return False
        return any(a[i:] + a[:i] == b for i in range(len(a)))
    base = next(iter(loop_patterns.values())) if loop_patterns else []
    pattern_ok = bool(base) and all(cyclic_equal(base, pat) for pat in loop_patterns.values())
    if not pattern_ok:
        problems.append("loop sync-marker patterns are not cyclic-compatible for BlendSpace marker sync")

    # engine-blendspace availability of asset categories (not used by patch, documented)
    extras = sorted(p.stem for p in loco_dir.glob("*.uasset") if p.stem not in [s[1] for s in SELECTED])
    return {
        "loco_dir": str(loco_dir),
        "loco_dir_exists": loco_dir.exists(),
        "total_assets": len(all_assets),
        "all_assets": all_assets,
        "selected": selected,
        "selected_count": len(selected),
        "selected_all_ok": all(e.get("ok") for e in selected) and not problems,
        "loop_marker_patterns_cyclic_ok": pattern_ok,
        "unused_preset_assets": extras,
        "problems": problems,
    }


def audit_bo_assets(candidate_text: str):
    checks = {}
    bp = ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.uasset"
    body = ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Body/SKM_MHC_Bo_Candidate_BodyMesh.uasset"
    face = ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Face/SKM_MHC_Bo_Candidate_FaceMesh.uasset"
    outfit = ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/Clothing/MHC_Bo_Candidate_Outfits.uasset"
    mat = ROOT / "Content/Chaoge/Wardrobe/M_BoWardrobe.uasset"
    skel = ROOT / "Content/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel.uasset"
    for key, p in [("blueprint", bp), ("body_mesh", body), ("face_mesh", face), ("outfits_mesh", outfit),
                   ("wardrobe_material", mat), ("bo_skeleton", skel)]:
        checks[key] = {"path": str(p), "exists": p.exists(),
                       "bytes": p.stat().st_size if p.exists() else 0,
                       "sha256": sha256_file(p) if p.exists() else None}
    # Extract /MetaHumanCharacter/... path strings from candidate and map to real engine files
    engine_paths = sorted(set(re.findall(r'"(/MetaHumanCharacter/[^"]+)"', candidate_text)))
    mapped = []
    for ep in engine_paths:
        pkg = ep.split(".")[0]
        rel_disk = pkg[len("/MetaHumanCharacter/"):] + ".uasset"
        disk = MH_CONTENT / rel_disk
        mapped.append({"asset_path": ep, "disk_file": str(disk), "exists": disk.exists()})
    bo_refs = sorted(set(re.findall(r'"(/Game/[^"]+)"', candidate_text)))
    bo_mapped = []
    for gp in bo_refs:
        pkg = gp.split(".")[0]
        disk = ROOT / "Content" / (pkg[len("/Game/"):] + ".uasset")
        bo_mapped.append({"asset_path": gp, "disk_file": str(disk), "exists": disk.exists()})
    return {"checks": checks, "candidate_engine_asset_paths": mapped,
            "candidate_game_asset_paths": bo_mapped,
            "all_paths_exist": all(m["exists"] for m in mapped) and all(m["exists"] for m in bo_mapped)}


def audit_engine_apis():
    files = {
        "BlendSpace.h": ENGINE / "Source/Runtime/Engine/Classes/Animation/BlendSpace.h",
        "BlendSpace.cpp": ENGINE / "Source/Runtime/Engine/Private/Animation/BlendSpace.cpp",
        "AnimationAsset.h": ENGINE / "Source/Runtime/Engine/Classes/Animation/AnimationAsset.h",
        "AnimSingleNodeInstance.h": ENGINE / "Source/Runtime/Engine/Classes/Animation/AnimSingleNodeInstance.h",
        "AnimSingleNodeInstanceProxy.cpp": ENGINE / "Source/Runtime/Engine/Private/Animation/AnimSingleNodeInstanceProxy.cpp",
        "SkeletalMeshComponent.h": ENGINE / "Source/Runtime/Engine/Classes/Components/SkeletalMeshComponent.h",
        "SkeletalMeshComponent.cpp": ENGINE / "Source/Runtime/Engine/Private/Components/SkeletalMeshComponent.cpp",
        "SkinnedMeshComponent.h": ENGINE / "Source/Runtime/Engine/Classes/Components/SkinnedMeshComponent.h",
        "SkeletalMeshComponentPhysics.cpp": ENGINE / "Source/Runtime/Engine/Private/PhysicsEngine/PhysAnim.cpp",
        "LaunchEngineLoop.cpp": ENGINE / "Source/Runtime/Launch/Private/LaunchEngineLoop.cpp",
        "AnimSequenceBase.h": ENGINE / "Source/Runtime/Engine/Classes/Animation/AnimSequenceBase.h",
        "AnimSequence.h": ENGINE / "Source/Runtime/Engine/Classes/Animation/AnimSequence.h",
    }
    text = {k: (p.read_text(encoding="utf-8", errors="ignore") if p.exists() else "") for k, p in files.items()}
    spec = [
        ("UBlendSpace::SetSkeleton", "AnimationAsset.h", r"void SetSkeleton\(USkeleton\* NewSkeleton\)"),
        ("UBlendSpace::AddSample(sequence, coord)", "BlendSpace.h", r"AddSample\(const UAnimSequence\* AnimationSequence, const FVector& SampleValue\)"),
        ("UBlendSpace::ResampleData", "BlendSpace.h", r"void ResampleData\(\)"),
        ("UBlendSpace::IsRuntimeDataValidForSampleCount", "BlendSpace.h", r"bool IsRuntimeDataValidForSampleCount\(\) const"),
        ("UBlendSpace::GetNumberOfBlendSamples", "BlendSpace.h", r"int32 GetNumberOfBlendSamples\(\)\s*const"),
        ("UBlendSpace::GetSampleIndexWithMarkers", "BlendSpace.h", r"int32 GetSampleIndexWithMarkers\(\) const"),
        ("UBlendSpace::TargetWeightInterpolationSpeedPerSec", "BlendSpace.h", r"float TargetWeightInterpolationSpeedPerSec = 0\.0f"),
        ("UBlendSpace::bTargetWeightInterpolationEaseInOut", "BlendSpace.h", r"bool bTargetWeightInterpolationEaseInOut = true"),
        ("UBlendSpace::BlendParameters UPROPERTY", "BlendSpace.h", r"struct FBlendParameter BlendParameters\[3\]"),
        ("UBlendSpace::AddSample requires WITH_EDITOR", "BlendSpace.h", r"#if WITH_EDITOR\s+/\*\* Validates sample data.*?AddSample\(const UAnimSequence"),
        ("UAnimSingleNodeInstance::SetBlendSpacePosition", "AnimSingleNodeInstance.h", r"void SetBlendSpacePosition\(const FVector& InPosition\)"),
        ("UAnimSingleNodeInstance::CurrentAsset UPROPERTY(Transient)", "AnimSingleNodeInstance.h", r"UPROPERTY\(Transient\)\s+TObjectPtr<class UAnimationAsset> CurrentAsset"),
        ("SingleNode evaluates BlendSpace -> GetAnimationPose", "AnimSingleNodeInstanceProxy.cpp", r"if \(UBlendSpace\* BlendSpace = Cast<UBlendSpace>\(Proxy->CurrentAsset\)\)"),
        ("USkeletalMeshComponent::GetSingleNodeInstance", "SkeletalMeshComponent.h", r"UAnimSingleNodeInstance \* GetSingleNodeInstance\(\) const"),
        ("USkeletalMeshComponent::PlayAnimation(UAnimationAsset*,bool)", "SkeletalMeshComponent.h", r"void PlayAnimation\(class UAnimationAsset\* NewAnimToPlay, bool bLooping\)"),
        ("USkeletalMeshComponent::SetPlayRate", "SkeletalMeshComponent.h", r"void SetPlayRate\(float Rate\)"),
        ("RegisterOnBoneTransformsFinalizedDelegate", "SkeletalMeshComponent.h", r"RegisterOnBoneTransformsFinalizedDelegate\(const FOnBoneTransformsFinalizedMultiCast::FDelegate& Delegate\)"),
        ("UnregisterOnBoneTransformsFinalizedDelegate", "SkeletalMeshComponent.h", r"UnregisterOnBoneTransformsFinalizedDelegate\(const FDelegateHandle& DelegateHandle\)"),
        ("OnBoneTransformsFinalizedMC.Broadcast in FinalizeBoneTransform", "SkeletalMeshComponent.cpp", r"void USkeletalMeshComponent::FinalizeBoneTransform\(\).*?OnBoneTransformsFinalizedMC\.Broadcast\(\)"),
        ("FinalizeAnimationUpdate calls FinalizeBoneTransform", "SkeletalMeshComponentPhysics.cpp", r"void USkeletalMeshComponent::FinalizeAnimationUpdate\(\).*?FinalizeBoneTransform\(\)"),
        ("CoreTicker::Tick runs at end-of-frame in LaunchEngineLoop", "LaunchEngineLoop.cpp", r"FFrameEndSync::Sync\(FFrameEndSync::EFlushMode::EndFrame\).*?FTSTicker::GetCoreTicker\(\)\.Tick"),
        ("UAnimSequenceBase::HasRootMotion", "AnimSequenceBase.h", r"virtual bool HasRootMotion\(\) const"),
        ("UAnimSequence::HasRootMotion override", "AnimSequence.h", r"virtual bool HasRootMotion\(\) const override"),
    ]
    results = []
    for name, key, pattern in spec:
        m = re.search(pattern, text.get(key, ""), re.S)
        results.append({"api": name, "file": str(files[key]), "found": bool(m),
                        "line": (text[key].count("\n", 0, m.start()) + 1) if m else None})
    # verify BlendParameters access section is protected/reflected, fields public after UCLASS
    bs = text["BlendSpace.h"]
    access = []
    m_public = re.search(r"class UBlendSpace\b.*?\npublic:\s*\n", bs, re.S)
    access.append(("UBlendSpace class declaration export", bool(re.search(r"UCLASS\([^\n]*MinimalAPI[^\n]*\)\s*class UBlendSpace", bs))))
    access.append(("TargetWeightInterpolationSpeedPerSec in public section",
                   bool(re.search(r"class UBlendSpace\b.*?\npublic:\s*\n(?:(?!\nprotected:|\nprivate:).)*TargetWeightInterpolationSpeedPerSec", bs, re.S))))
    access.append(("BlendParameters in protected section",
                   bool(re.search(r"\nprotected:\s*\n(?:(?!\npublic:|\nprivate:).)*struct FBlendParameter BlendParameters\[3\]", bs, re.S))))
    # Register delegate public check
    skh = text["SkinnedMeshComponent.h"]
    access.append(("OnBoneTransformsFinalized delegate type declared",
                   bool(re.search(r"DECLARE_MULTICAST_DELEGATE\(FOnBoneTransformsFinalizedMultiCast\)", skh))))
    return {"files": {k: str(v) for k, v in files.items()},
            "apis": results, "access_checks": [{"check": n, "pass": bool(v)} for n, v in access],
            "all_found": all(r["found"] for r in results) and all(v for _, v in access)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    candidate = STAGE / "Candidate/Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl"
    text = candidate.read_text(encoding="utf-8")
    report = {
        "tool": "CompanionFlow/audit_assets.py",
        "projectRoot": str(ROOT),
        "engineRoot": str(ENGINE),
        "candidateFollower": {"path": str(candidate), "sha256": sha256_file(candidate), "bytes": candidate.stat().st_size},
        "locomotionPreset": audit_locmotion_assets(),
        "boAssets": audit_bo_assets(text),
        "engineApis": audit_engine_apis(),
    }
    out = STAGE / "Reports/asset_audit.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.quiet:
        lp = report["locomotionPreset"]
        print(f"locomotion assets total={lp['total_assets']} selected_ok={lp['selected_all_ok']} markers_cyclic={lp['loop_marker_patterns_cyclic_ok']}")
        for e in lp["selected"]:
            print(f"  {e['role']:5s} {e['name']} len={e.get('length_s')} frames={e.get('frames')} fps={e.get('fps')} root={e.get('enable_root_motion')} markers={e.get('sync_markers')} coord={e['blendspace_coord_cm_s']}")
        print(f"engine APIs found={report['engineApis']['all_found']} ({sum(1 for a in report['engineApis']['apis'] if a['found'])}/{len(report['engineApis']['apis'])})")
        print(f"bo asset paths all exist={report['boAssets']['all_paths_exist']}")
        print(f"report: {out}")
    ok = report["locomotionPreset"]["selected_all_ok"] and report["boAssets"]["all_paths_exist"] and report["engineApis"]["all_found"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
