#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate minimal OpeningArt patches against the current Source files (read-only on Source).

Writes:
  Patches/OpeningArt_GameModeBox.patch
  Patches/OpeningArt_WorldDirector.patch
  Evidence/patch_anchors.json
  Reference/Patched/ThreeBodyGameModeBox.inl
  Reference/Patched/ThreeBodyWorldDirector.cpp
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
SRC = ROOT / "Source" / "ThreeBody"
PATCH_DIR = STAGE / "Patches"
REF_DIR = STAGE / "Reference" / "Patched"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    n = text.count(old)
    if n != 1:
        raise RuntimeError("anchor %s matched %d times (expected 1)" % (label, n))
    return text.replace(old, new, 1)


def make_patch(rel_path: str, old_text: str, new_text: str) -> str:
    old_lines = old_text.splitlines(keepends=True)
    new_lines = new_text.splitlines(keepends=True)
    diff = list(difflib.unified_diff(old_lines, new_lines,
                                     fromfile="a/" + rel_path, tofile="b/" + rel_path,
                                     n=3, lineterm="\n"))
    if not diff:
        raise RuntimeError("empty diff for " + rel_path)
    # difflib keeps original line endings in lines; ensure header lines newline-terminated
    out = []
    for i, line in enumerate(diff):
        if i < 2 and not line.endswith("\n"):
            line += "\n"
        out.append(line)
    return "".join(out)


def main() -> int:
    PATCH_DIR.mkdir(parents=True, exist_ok=True)
    REF_DIR.mkdir(parents=True, exist_ok=True)
    anchors = {}

    # ---------------- GameModeBox.inl ----------------
    box_rel = "Source/ThreeBody/ThreeBodyGameModeBox.inl"
    box_path = SRC / "ThreeBodyGameModeBox.inl"
    box_old = box_path.read_text(encoding="utf-8")
    box = box_old

    box = replace_once(box,
        '#include "ThreeBodyAdventureNext.inl"\n',
        '#include "ThreeBodyAdventureNext.inl"\n#include "ThreeBodyOpeningArt.inl"\n',
        "box.include")

    box = replace_once(box,
        '\t\t// BoxBody 初始略微抬起、倾斜，卸肩带后分两步落稳。\n'
        '\t\tUSceneComponent* Body = AddScene(Host, Root, FVector(0.0f, 0.0f, 6.0f), FRotator(-2.0f, 0.0f, 3.5f));\n'
        '\t\tS->BodyRoot = Body;\n',
        '\t\t// BoxBody 初始略微抬起、倾斜，卸肩带后分两步落稳。\n'
        '\t\tUSceneComponent* Body = AddScene(Host, Root, FVector(0.0f, 0.0f, 6.0f), FRotator(-2.0f, 0.0f, 3.5f));\n'
        '\t\tS->BodyRoot = Body;\n'
        '\n'
        '\t\t// OpeningArt：扫描木箱外壳（_01 箱体×2 + _02 箱盖，裁正面门洞）；缺失时自动回退原程序外观。\n'
        '\t\tUMaterialInterface* OpeningArtTrim = nullptr;\n'
        '\t\tconst bool bOpeningArtShell = ThreeBodyOpeningArt::AttachCrateShell(Host, Body, OpeningArtTrim);\n'
        '\t\tif (bOpeningArtShell && OpeningArtTrim)\n'
        '\t\t{\n'
        '\t\t\tif (UMaterialInstanceDynamic* TrimMID = UMaterialInstanceDynamic::Create(OpeningArtTrim, Host))\n'
        '\t\t\t{\n'
        '\t\t\t\tA.WoodLight = TrimMID;\n'
        '\t\t\t\tA.WoodMid = TrimMID;\n'
        '\t\t\t\tA.WoodDark = TrimMID;\n'
        '\t\t\t\tA.WoodEdge = TrimMID;\n'
        '\t\t\t}\n'
        '\t\t}\n',
        "box.body_shell")

    box = replace_once(box,
        '\t\tAddBox(A, Host, Body, FVector(0.0f, 0.0f, 93.5f), FVector(58.0f, 98.0f, 5.0f), A.WoodDark, true);\n'
        '\n'
        '\t\t// 顶板包带与黄铜角钉\n'
        '\t\tfor (int32 Sy = -1; Sy <= 1; Sy += 2)\n'
        '\t\t{\n'
        '\t\t\tAddBox(A, Host, Body, FVector(0.0f, static_cast<float>(Sy) * 24.0f, 96.6f), FVector(57.0f, 6.5f, 2.2f), A.WoodEdge, false);\n'
        '\t\t\tAddBox(A, Host, Body, FVector(24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);\n'
        '\t\t\tAddBox(A, Host, Body, FVector(-24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);\n'
        '\t\t}\n',
        '\t\t// 顶板与顶沿包带：扫描木箱外壳启用时由原扫描箱盖替代，避免与箱盖穿插。\n'
        '\t\tif (!bOpeningArtShell)\n'
        '\t\t{\n'
        '\t\t\tAddBox(A, Host, Body, FVector(0.0f, 0.0f, 93.5f), FVector(58.0f, 98.0f, 5.0f), A.WoodDark, true);\n'
        '\n'
        '\t\t\t// 顶板包带与黄铜角钉\n'
        '\t\t\tfor (int32 Sy = -1; Sy <= 1; Sy += 2)\n'
        '\t\t\t{\n'
        '\t\t\t\tAddBox(A, Host, Body, FVector(0.0f, static_cast<float>(Sy) * 24.0f, 96.6f), FVector(57.0f, 6.5f, 2.2f), A.WoodEdge, false);\n'
        '\t\t\t\tAddBox(A, Host, Body, FVector(24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);\n'
        '\t\t\t\tAddBox(A, Host, Body, FVector(-24.0f, static_cast<float>(Sy) * 43.0f, 96.8f), FVector(3.2f, 3.2f, 1.4f), A.Brass, false);\n'
        '\t\t\t}\n'
        '\t\t}\n',
        "box.top_lid")

    box = replace_once(box,
        '\t\tAddBox(A, Host, Body, FVector(24.5f, 41.5f, 52.0f), FVector(5.0f, 9.0f, 82.0f), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, -41.5f, 52.0f), FVector(5.0f, 9.0f, 82.0f), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, 0.0f, 9.5f), FVector(5.0f, 83.0f, 5.0f), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, 0.0f, 90.0f), FVector(5.0f, 83.0f, 5.0f), A.WoodLight, false);\n',
        '\t\t// 前框柱/下横梁：扫描外壳启用时略加宽/加高，盖住正面门洞裁切边（门净空与位置不变）。\n'
        '\t\tconst float OpeningFrameColY = bOpeningArtShell ? 42.0f : 41.5f;\n'
        '\t\tconst float OpeningFrameColW = bOpeningArtShell ? 10.0f : 9.0f;\n'
        '\t\tconst float OpeningFrameBottomZ = bOpeningArtShell ? 8.1f : 9.5f;\n'
        '\t\tconst float OpeningFrameBottomH = bOpeningArtShell ? 10.2f : 5.0f;\n'
        '\t\tconst float OpeningFrameBottomW = bOpeningArtShell ? 94.0f : 83.0f;\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, OpeningFrameColY, 52.0f), FVector(5.0f, OpeningFrameColW, 82.0f), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, -OpeningFrameColY, 52.0f), FVector(5.0f, OpeningFrameColW, 82.0f), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, 0.0f, OpeningFrameBottomZ), FVector(5.0f, OpeningFrameBottomW, OpeningFrameBottomH), A.WoodLight, false);\n'
        '\t\tAddBox(A, Host, Body, FVector(24.5f, 0.0f, 90.0f), FVector(5.0f, 83.0f, 5.0f), A.WoodLight, false);\n',
        "box.front_frame")

    box = replace_once(box,
        '\t\t\tUStaticMeshComponent* Mark = AddBox(A, Host, Root, FVector(20.0f, -32.0f, 96.75f), FVector(14.0f, 2.8f, 1.3f), A.MarkGlow, false);\n',
        '\t\t\t// 扫描箱盖顶面约 99.6cm；启用扫描外壳时把方位刻痕抬到箱盖顶面，其余情况保持原 96.75cm。\n'
        '\t\t\tconst float OpeningMarkZ = bOpeningArtShell ? 100.1f : 96.75f;\n'
        '\t\t\tUStaticMeshComponent* Mark = AddBox(A, Host, Root, FVector(20.0f, -32.0f, OpeningMarkZ), FVector(14.0f, 2.8f, 1.3f), A.MarkGlow, false);\n',
        "box.mark")

    box_patch = make_patch(box_rel, box_old, box)
    (PATCH_DIR / "OpeningArt_GameModeBox.patch").write_text(box_patch, encoding="utf-8", newline="\n")
    (REF_DIR / "ThreeBodyGameModeBox.inl").write_text(box, encoding="utf-8", newline="\n")
    anchors["ThreeBodyGameModeBox.inl"] = {
        "rel": box_rel,
        "base_sha256": sha256_text(box_old),
        "patched_sha256": sha256_text(box),
        "base_bytes": len(box_old.encode("utf-8")),
        "base_mtime_ns": box_path.stat().st_mtime_ns,
        "replacements": ["include OpeningArt inl", "AttachCrateShell + trim MID override",
                         "skip procedural top lid/straps when shell active", "frame columns/beam cover cut edge",
                         "orientation mark z on scan lid"],
    }

    # ---------------- WorldDirector.cpp ----------------
    wd_rel = "Source/ThreeBody/ThreeBodyWorldDirector.cpp"
    wd_path = SRC / "ThreeBodyWorldDirector.cpp"
    wd_old = wd_path.read_text(encoding="utf-8")
    wd = wd_old

    wd = replace_once(wd,
        '#include "ThreeBodyPortraitLight.inl"\n',
        '#include "ThreeBodyPortraitLight.inl"\n#include "ThreeBodyOpeningArt.inl"\n',
        "wd.include")

    wd = replace_once(wd,
        '\tThreeBodyFollower::ResetFollower(this);\n'
        '\tThreeBodyPortraitLight::ResetDirector(this);\n'
        '\tSetActorLocation(FVector::ZeroVector);\n',
        '\tThreeBodyFollower::ResetFollower(this);\n'
        '\tThreeBodyPortraitLight::ResetDirector(this);\n'
        '\tThreeBodyOpeningArt::Reset(this);\n'
        '\tSetActorLocation(FVector::ZeroVector);\n',
        "wd.reset")

    wd = replace_once(wd,
        '\tThreeBodyDarkRuinsPass01::Build(this);\n'
        '\tThreeBodyPortraitLight::Build(this);\n'
        '\tApplySky(EThreeBodySky::Dusk);\n',
        '\tThreeBodyDarkRuinsPass01::Build(this);\n'
        '\tThreeBodyPortraitLight::Build(this);\n'
        '\tThreeBodyOpeningArt::Build(this);\n'
        '\tApplySky(EThreeBodySky::Dusk);\n',
        "wd.build")

    wd = replace_once(wd,
        '\t// ---- 6.2 B 枯树火场：弯曲分叉枯枝堆（沿地表贴地半埋，不再使用直圆柱“原木”）----\n'
        '\t{\n'
        '\t\tThreeBodyDirectorPrivate::FBuilder BranchMesh;\n'
        '\t\tThreeBodyDirectorPrivate::BuildDryBranchCluster(BranchMesh, -491.0f, 82.0f, 2.35f, 1.0f, 0x0B2F1E);\n'
        '\t\tauto GetBranchMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };\n'
        '\t\tauto RegisterBranchMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };\n'
        '\t\tThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, BranchMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetBranchMat, RegisterBranchMesh);\n'
        '\t}\n',
        '\t// ---- 6.2 B 枯树火场：扫描枯枝簇（资产缺失时回退原程序化弯曲枯枝堆）----\n'
        '\tif (!ThreeBodyOpeningArt::BuildDryBranchCluster(this))\n'
        '\t{\n'
        '\t\tThreeBodyDirectorPrivate::FBuilder BranchMesh;\n'
        '\t\tThreeBodyDirectorPrivate::BuildDryBranchCluster(BranchMesh, -491.0f, 82.0f, 2.35f, 1.0f, 0x0B2F1E);\n'
        '\t\tauto GetBranchMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };\n'
        '\t\tauto RegisterBranchMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };\n'
        '\t\tThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, BranchMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetBranchMat, RegisterBranchMesh);\n'
        '\t}\n',
        "wd.branch_cluster")

    wd = replace_once(wd,
        '\t// ---- 6.8 枯树（B 10.5 m 主树及荒原零星）：弯干、根盘与多级分叉合并为一个程序网格 ----\n'
        '\t{\n'
        '\t\tThreeBodyDirectorPrivate::FBuilder TreeMesh;\n'
        '\t\tfor (int32 I = 0; I < NumTrees; ++I)\n'
        '\t\t{\n'
        '\t\t\tconst FTreeDef& T = Trees[I];\n'
        '\t\t\tconst float R = T.TrunkRadius;\n'
        '\t\t\t// 保留原有主干碰撞体（位置、半径、高度与通道完全不变，仅隐藏其圆柱渲染）\n'
        '\t\t\tif (UStaticMeshComponent* TrunkCollision = AddCylinderM(SceneRoot, FVector(T.X, T.Z, T.Ground + T.H * 0.38f), R, T.H * 0.76f, ColBark, true))\n'
        '\t\t\t{\n'
        '\t\t\t\tTrunkCollision->SetVisibility(false);\n'
        '\t\t\t\tTrunkCollision->SetCastShadow(false);\n'
        '\t\t\t}\n'
        '\t\t\tThreeBodyDirectorPrivate::BuildDeadTree(TreeMesh, I, FVector(T.X, T.Z, T.Ground), T.H, R, T.X * 0.013f + T.Z * 0.017f);\n'
        '\t\t}\n'
        '\t\tauto GetTreeMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };\n'
        '\t\tauto RegisterTreeMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };\n'
        '\t\tThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, TreeMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetTreeMat, RegisterTreeMesh);\n'
        '\t}\n',
        '\t// ---- 6.8 枯树：扫描枯树替换可见树形；原隐藏主干碰撞体（位置/半径/高度/通道）完全不变 ----\n'
        '\t{\n'
        '\t\tfor (int32 I = 0; I < NumTrees; ++I)\n'
        '\t\t{\n'
        '\t\t\tconst FTreeDef& T = Trees[I];\n'
        '\t\t\tconst float R = T.TrunkRadius;\n'
        '\t\t\t// 保留原有主干碰撞体（位置、半径、高度与通道完全不变，仅隐藏其圆柱渲染）\n'
        '\t\t\tif (UStaticMeshComponent* TrunkCollision = AddCylinderM(SceneRoot, FVector(T.X, T.Z, T.Ground + T.H * 0.38f), R, T.H * 0.76f, ColBark, true))\n'
        '\t\t\t{\n'
        '\t\t\t\tTrunkCollision->SetVisibility(false);\n'
        '\t\t\t\tTrunkCollision->SetCastShadow(false);\n'
        '\t\t\t}\n'
        '\t\t}\n'
        '\t\tif (!ThreeBodyOpeningArt::BuildDeadTrees(this))\n'
        '\t\t{\n'
        '\t\t\tThreeBodyDirectorPrivate::FBuilder TreeMesh;\n'
        '\t\t\tfor (int32 I = 0; I < NumTrees; ++I)\n'
        '\t\t\t{\n'
        '\t\t\t\tconst FTreeDef& T = Trees[I];\n'
        '\t\t\t\tconst float R = T.TrunkRadius;\n'
        '\t\t\t\tThreeBodyDirectorPrivate::BuildDeadTree(TreeMesh, I, FVector(T.X, T.Z, T.Ground), T.H, R, T.X * 0.013f + T.Z * 0.017f);\n'
        '\t\t\t}\n'
        '\t\t\tauto GetTreeMat = [this](uint32 Hex) -> UMaterialInstanceDynamic* { return GetMaterialHex(Hex); };\n'
        '\t\t\tauto RegisterTreeMesh = [this](UProceduralMeshComponent* P) { if (P) MeshRoots.Add(P); };\n'
        '\t\t\tThreeBodyDirectorPrivate::CommitBuilder(this, SceneRoot, TreeMesh, FVector::ZeroVector, FVector::ZeroVector, FRotator::ZeroRotator, true, GetTreeMat, RegisterTreeMesh);\n'
        '\t\t}\n'
        '\t}\n',
        "wd.trees")

    wd = replace_once(wd,
        '\telse\n'
        '\t{\n'
        '\t\tconst float S = FMath::Max(0.6f, Scale);\n'
        '\t\tAddCylinderM(Root, FVector(0.0f, -0.11f, ExtraLiftM + 0.13f), 0.10f * S, 1.05f * S, 0x6F5137, false, FRotator(90.0f, 0.0f, 0.0f), true);\n'
        '\t\tAddCylinderM(Root, FVector(0.0f, 0.11f, ExtraLiftM + 0.13f), 0.095f * S, 1.02f * S, 0x5A3F2B, false, FRotator(90.0f, 0.0f, 0.0f), true);\n'
        '\t\tAddCylinderM(Root, FVector(0.24f * S, 0.0f, ExtraLiftM + 0.30f), 0.08f * S, 0.95f * S, 0x7B5A3D, false, FRotator(90.0f, 9.0f, 0.0f), true);\n'
        '\t}\n',
        '\telse if (!ThreeBodyOpeningArt::AttachWoodPickup(this, Root, ExtraLiftM, Scale))\n'
        '\t{\n'
        '\t\tconst float S = FMath::Max(0.6f, Scale);\n'
        '\t\tAddCylinderM(Root, FVector(0.0f, -0.11f, ExtraLiftM + 0.13f), 0.10f * S, 1.05f * S, 0x6F5137, false, FRotator(90.0f, 0.0f, 0.0f), true);\n'
        '\t\tAddCylinderM(Root, FVector(0.0f, 0.11f, ExtraLiftM + 0.13f), 0.095f * S, 1.02f * S, 0x5A3F2B, false, FRotator(90.0f, 0.0f, 0.0f), true);\n'
        '\t\tAddCylinderM(Root, FVector(0.24f * S, 0.0f, ExtraLiftM + 0.30f), 0.08f * S, 0.95f * S, 0x7B5A3D, false, FRotator(90.0f, 9.0f, 0.0f), true);\n'
        '\t}\n',
        "wd.wood_pickup")

    wd_patch = make_patch(wd_rel, wd_old, wd)
    (PATCH_DIR / "OpeningArt_WorldDirector.patch").write_text(wd_patch, encoding="utf-8", newline="\n")
    (REF_DIR / "ThreeBodyWorldDirector.cpp").write_text(wd, encoding="utf-8", newline="\n")
    anchors["ThreeBodyWorldDirector.cpp"] = {
        "rel": wd_rel,
        "base_sha256": sha256_text(wd_old),
        "patched_sha256": sha256_text(wd),
        "base_bytes": len(wd_old.encode("utf-8")),
        "base_mtime_ns": wd_path.stat().st_mtime_ns,
        "replacements": ["include OpeningArt inl", "Reset in BuildWorld", "Build scan grass at end",
                         "scanned dry branch cluster hook (fallback preserved)",
                         "scanned trees hook with original collision loop preserved",
                         "scanned wood pickup hook in CreateBundleRoot (scroll untouched)"],
    }

    new_inl = STAGE / "Source" / "ThreeBody" / "ThreeBodyOpeningArt.inl"
    anchors["ThreeBodyOpeningArt.inl"] = {
        "rel": "Source/ThreeBody/ThreeBodyOpeningArt.inl",
        "sha256": hashlib.sha256(new_inl.read_bytes()).hexdigest() if new_inl.is_file() else None,
        "bytes": new_inl.stat().st_size if new_inl.is_file() else 0,
        "note": "new standalone private inl (no UCLASS/UPROPERTY/static UObject)",
    }
    ev = STAGE / "Evidence"
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "patch_anchors.json").write_text(json.dumps(anchors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote patches:")
    for p in sorted(PATCH_DIR.glob("*.patch")):
        print(" ", p.name, p.stat().st_size, "bytes")
    for k, v in anchors.items():
        print(" ", k, "base_sha256", v.get("base_sha256", v.get("sha256")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
