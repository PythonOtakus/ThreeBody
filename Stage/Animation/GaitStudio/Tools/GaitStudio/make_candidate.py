#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the minimal candidate diff for Source/ThreeBody/ThreeBodyHeroGuardPass.inl.

Reads the byte-exact baseline copy in Stage/Animation/GaitStudio/Baseline (identical to the live
Source/ThreeBody/ThreeBodyHeroGuardPass.inl at preparation time), applies anchored hooks for
the non-reflected GaitStudio driver, and writes Candidate + unified patches + combined patch.

Writes ONLY inside Stage/Animation/GaitStudio. Does not touch the live Source tree.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import sys

STAGE = pathlib.Path(__file__).resolve().parents[2]
BASELINE_REL = "Source/ThreeBody/ThreeBodyHeroGuardPass.inl"
BASE_FILE = STAGE / "Baseline" / BASELINE_REL
CAND_FILE = STAGE / "Candidate" / BASELINE_REL
NEW_INL_REL = "Source/ThreeBody/ThreeBodyHeroGait.inl"
NEW_INL_FILE = STAGE / "Candidate" / NEW_INL_REL
PATCH_DIR = STAGE / "Patches"
REPORTS = STAGE / "Reports"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"anchor {label}: expected 1 occurrence, found {n}")
    return text.replace(old, new, 1)


def build_candidate(base_text: str) -> str:
    t = base_text

    t = replace_once(
        t,
        '#include "Animation/AnimTypes.h"\n#include "AnimationRuntime.h"\n',
        '#include "Animation/AnimTypes.h"\n#include "Animation/AnimMontage.h"\n#include "Misc/PackageName.h"\n#include "AnimationRuntime.h"\n',
        "top includes",
    )

    t = replace_once(
        t,
        "\t// ------------------------------------------------------------------ 配置结构\n",
        "\t// GaitStudio 原生运动驱动（非反射，同一编译单元内包含；不新增反射类型/头文件布局）。\n"
        "#include \"ThreeBodyHeroGait.inl\"\n\n"
        "\t// ------------------------------------------------------------------ 配置结构\n",
        "include gait inl",
    )

    t = replace_once(
        t,
        "\t\tFConfig Config;\n\t\tFLoadedAssets Assets;\n\t\tTArray<TObjectPtr<UObject>> GCObjects;\n",
        "\t\tFConfig Config;\n\t\tFLoadedAssets Assets;\n\t\tFGaitRuntime Gait;\n\t\tTArray<TObjectPtr<UObject>> GCObjects;\n",
        "FHeroImpl member",
    )

    t = replace_once(
        t,
        "\t\t\t\tUE_LOG(LogThreeBody, Error, TEXT(\"ThreeBodyHeroNext: INIT_FAILED config_invalid\"));\n"
        "\t\t\t\treturn false;\n"
        "\t\t\t}\n"
        "\t\t\tbInitialized = true;\n",
        "\t\t\t\tUE_LOG(LogThreeBody, Error, TEXT(\"ThreeBodyHeroNext: INIT_FAILED config_invalid\"));\n"
        "\t\t\t\treturn false;\n"
        "\t\t\t}\n"
        "\t\t\tGait.LoadTuning();\n"
        "\t\t\tbInitialized = true;\n",
        "Initialize LoadTuning",
    )

    t = replace_once(
        t,
        "\t\t\tfor (const auto& Pair : Config.MaterialBases)\n"
        "\t\t\t{\n"
        "\t\t\t\tAddPath(Pair.Value);\n"
        "\t\t\t}\n"
        "\t\t\tLoadStartSeconds = Start;\n",
        "\t\t\tfor (const auto& Pair : Config.MaterialBases)\n"
        "\t\t\t{\n"
        "\t\t\t\tAddPath(Pair.Value);\n"
        "\t\t\t}\n"
        "\t\t\tGait.AppendLoadPaths(Paths);\n"
        "\t\t\tLoadStartSeconds = Start;\n",
        "RequestLoad gait paths",
    )

    t = replace_once(
        t,
        "\t\t\tconst bool bBodyOk = Assets.BodyMesh && Assets.BodyMesh->GetRefSkeleton().GetRawBoneNum() >= 50\n",
        "\t\t\t// GaitStudio：仅从同一异步加载批次解析可选 ABP/蹲伏蒙太奇资产；缺失或失败不影响现有外观就绪。\n"
        "\t\t\tGait.ResolveAssets(Assets.SourceMesh, GCObjects, [this](const FString& Path, bool bClass) -> UObject*\n"
        "\t\t\t{\n"
        "\t\t\t\tif (bClass)\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tUClass* Cls = LoadClass<UAnimInstance>(nullptr, *NormalizeObjectPath(Path));\n"
        "\t\t\t\t\tif (Cls) GCObjects.AddUnique(static_cast<UObject*>(Cls));\n"
        "\t\t\t\t\treturn Cls;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tUAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, *NormalizeObjectPath(Path));\n"
        "\t\t\t\tif (Seq) GCObjects.AddUnique(static_cast<UObject*>(Seq));\n"
        "\t\t\t\treturn Seq;\n"
        "\t\t\t});\n\n"
        "\t\t\tconst bool bBodyOk = Assets.BodyMesh && Assets.BodyMesh->GetRefSkeleton().GetRawBoneNum() >= 50\n",
        "OnAsyncLoadComplete resolve gait assets",
    )

    t = replace_once(
        t,
        "\t\t\t// 复用 GuardPass01 已验证的原生单节点路径：初始待机由源网格自身 tick 求值，ABP_Guard 重定向。\n"
        "\t\t\tCurrentAnimKey.Reset();\n"
        "\t\t\tCurrentAnimRate = 1.0f;\n"
        "\t\t\tApplyNativeAnimation(TEXT(\"idle\"), 1.0f, true);\n"
        "\t\t\tApplyVisibility(App);\n",
        "\t\t\t// GaitStudio：优先挂载原生派生 AnimBlueprint（ABP_Unarmed 状态机/BlendSpace/DefaultSlot/FootIK）；\n"
        "\t\t\t// 资产缺失或实例初始化失败时回退到 GuardPass01 已验证的原生单节点路径。\n"
        "\t\t\tCurrentAnimKey.Reset();\n"
        "\t\t\tCurrentAnimRate = 1.0f;\n"
        "\t\t\tif (Gait.TryActivateAbpDriver(Source))\n"
        "\t\t\t{\n"
        "\t\t\t\tCurrentAnimKey = TEXT(\"idle\");\n"
        "\t\t\t\tCurrentAnimRate = 1.0f;\n"
        "\t\t\t}\n"
        "\t\t\telse\n"
        "\t\t\t{\n"
        "\t\t\t\tApplyNativeAnimation(TEXT(\"idle\"), 1.0f, true);\n"
        "\t\t\t}\n"
        "\t\t\tApplyVisibility(App);\n",
        "TryBuildVisuals activation",
    )

    t = replace_once(
        t,
        "\t\t\tif (VisualRoot) VisualRoot->SetVisibility(bShown, true);\n\t\t\tif (Source)\n",
        "\t\t\tif (VisualRoot) VisualRoot->SetVisibility(bShown, true);\n"
        "\t\t\tif (!bShown && Gait.bActive)\n"
        "\t\t\t{\n"
        "\t\t\t\tGait.ResetRuntime(Source);\n"
        "\t\t\t}\n"
        "\t\t\tif (Source)\n",
        "ApplyVisibility hide reset",
    )

    t = replace_once(
        t,
        "\t\tvoid ResetState()\n\t\t{\n\t\t\tJumpTime = 0.0f; FallTime = 0.0f; LandTime = 0.0f;\n",
        "\t\tvoid ResetState()\n\t\t{\n\t\t\tGait.ResetRuntime(Source);\n\t\t\tJumpTime = 0.0f; FallTime = 0.0f; LandTime = 0.0f;\n",
        "ResetState gait reset",
    )

    t = replace_once(
        t,
        "\t\t\tApplyNativeAnimation(Key, PlayRate, false);\n\n\t\t\t// 状态日志（供离线/实机探针验证动作切换）\n",
        "\t\t\tif (Gait.bActive)\n"
        "\t\t\t{\n"
        "\t\t\t\tif (!Gait.UpdateAbp(Source, Owner, Dt, Speed, Vel.Z, bAirborne, bCrouched, TimeSeconds))\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\t// AnimInstance 意外丢失：停用并回退原单节点路径，避免空引用/白模。\n"
        "\t\t\t\t\tUE_LOG(LogThreeBody, Warning, TEXT(\"ThreeBodyHeroNext: HERO_GAIT_FALLBACK reason=instance_lost path=legacy\"));\n"
        "\t\t\t\t\tGait.Deactivate(Source);\n"
        "\t\t\t\t\tCurrentAnimKey.Reset();\n"
        "\t\t\t\t\tApplyNativeAnimation(Key, PlayRate, false);\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t\telse\n"
        "\t\t\t{\n"
        "\t\t\t\tApplyNativeAnimation(Key, PlayRate, false);\n"
        "\t\t\t}\n\n"
        "\t\t\t// 状态日志（供离线/实机探针验证动作切换）\n",
        "Update gait drive branch",
    )

    t = replace_once(
        t,
        "\t\t\tGCObjects.Reset();\n\t\t\tAssets = FLoadedAssets();\n",
        "\t\t\tGait.Shutdown();\n\t\t\tGCObjects.Reset();\n\t\t\tAssets = FLoadedAssets();\n",
        "Shutdown gait",
    )

    return t


def unified(old_text: str, new_text: str, fromfile: str, tofile: str, context: int = 3) -> str:
    diff = difflib.unified_diff(
        old_text.splitlines(keepends=True),
        new_text.splitlines(keepends=True),
        fromfile=fromfile,
        tofile=tofile,
        n=context,
    )
    return "".join(diff)


def main() -> int:
    if not BASE_FILE.exists():
        raise SystemExit(f"baseline copy missing: {BASE_FILE}")
    base_bytes = BASE_FILE.read_bytes()
    base_text = base_bytes.decode("utf-8-sig")
    cand_text = build_candidate(base_text)
    cand_bytes = ("\ufeff" + cand_text).encode("utf-8")
    CAND_FILE.parent.mkdir(parents=True, exist_ok=True)
    CAND_FILE.write_bytes(cand_bytes)

    if not NEW_INL_FILE.exists():
        raise SystemExit(f"new inl missing: {NEW_INL_FILE}")
    new_inl_bytes = NEW_INL_FILE.read_bytes()
    try:
        new_inl_text = new_inl_bytes.decode("utf-8-sig")
    except Exception as e:
        raise SystemExit(f"new inl decode failed: {e}")
    # Preserve UTF-8 BOM on the new file (matches parent inl; MSVC-friendly for Chinese comments).
    new_inl_patch_text = ("\ufeff" if new_inl_bytes.startswith(b"\xef\xbb\xbf") else "") + new_inl_text

    p1 = unified(base_text, cand_text, "a/" + BASELINE_REL, "b/" + BASELINE_REL)
    p2 = unified("", new_inl_patch_text, "/dev/null", "b/" + NEW_INL_REL)
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    (PATCH_DIR / "01_ThreeBodyHeroGuardPass.inl.patch").write_text(p1, encoding="utf-8", newline="\n")
    (PATCH_DIR / "02_ThreeBodyHeroGait.inl.patch").write_text(p2, encoding="utf-8", newline="\n")
    (PATCH_DIR / "GaitStudio_combined.patch").write_text(p1 + p2, encoding="utf-8", newline="\n")

    report = {
        "ok": True,
        "baseline": {"rel": BASELINE_REL, "bytes": len(base_bytes), "sha256": sha(base_bytes)},
        "candidate_inl": {"rel": BASELINE_REL, "bytes": len(cand_bytes), "sha256": sha(cand_bytes)},
        "candidate_new_inl": {"rel": NEW_INL_REL, "bytes": len(new_inl_bytes), "sha256": sha(new_inl_bytes)},
        "patches": {
            "inl": {"path": "Patches/01_ThreeBodyHeroGuardPass.inl.patch", "bytes": (PATCH_DIR / "01_ThreeBodyHeroGuardPass.inl.patch").stat().st_size},
            "new_inl": {"path": "Patches/02_ThreeBodyHeroGait.inl.patch", "bytes": (PATCH_DIR / "02_ThreeBodyHeroGait.inl.patch").stat().st_size},
            "combined": {"path": "Patches/GaitStudio_combined.patch", "bytes": (PATCH_DIR / "GaitStudio_combined.patch").stat().st_size},
        },
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "candidate_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
