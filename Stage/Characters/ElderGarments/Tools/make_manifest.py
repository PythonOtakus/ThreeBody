#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Docs/ASSET_MANIFEST.json + Docs/ASSET_SOURCES.md from actual Stage/Characters/ElderGarments files."""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
DOCS = STAGE / "Docs"
DOCS.mkdir(exist_ok=True)


def sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(rel: str) -> str:
    if rel.startswith("Assets/Blend/"): return "editable_blend"
    if rel.startswith("Assets/Export/"): return "rigged_export"
    if rel.startswith("Assets/Textures/"): return "pbr_texture"
    if rel.startswith("Previews/"): return "preview"
    if rel.startswith("Patches/") or rel.startswith("Overlay/") or rel.startswith("Candidate/"): return "integration_patch_copy"
    if rel.startswith("Tools/"): return "tool_script"
    if rel.startswith("Reports/"): return "verification_report"
    if rel.startswith("Docs/"): return "documentation"
    if rel.startswith("SourceAssets/"): return "source_asset_copy"
    if rel.startswith("Work/"): return "work_intermediate_or_reference"
    if rel.startswith("Baseline/"): return "baseline_copy"
    if rel.startswith("Sandbox/"): return "sandbox_drill"
    if rel.startswith("Backups/"): return "backup"
    return "other"


def main():
    files = []
    for p in sorted(STAGE.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(STAGE).as_posix()
        if rel.startswith("Work/__pycache__") or "/__pycache__/" in rel or rel == "Docs/ASSET_MANIFEST.json":
            continue
        files.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p), "role": classify(rel)})
    manifest = {"schema": 1, "generated": time.strftime("%Y-%m-%d %H:%M:%S"), "stage": "Stage/Characters/ElderGarments",
                "note": "Only Stage/Characters/ElderGarments is written by this task. All hashes are SHA-256 of on-disk bytes.",
                "file_count": len(files), "total_bytes": sum(f["bytes"] for f in files), "files": files}
    (DOCS / "ASSET_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    # human-readable sources
    src = json.loads((STAGE / "SourceAssets" / "SOURCES.json").read_text(encoding="utf-8"))
    lines = ["# ElderGarments 素材来源、权属与实际用途", "",
             "> 所有源文件均从本机只读复制到 `Stage/Characters/ElderGarments/SourceAssets/`，未上传项目原文/隐私/截图/小说，未下载付费或来源不明素材。", ""]
    usage = {
        "ambientCG Fabric028": "旧麻布/粗织 PBR：Hemp 法线/粗糙度/高度混入（长袍、袍摆、裹布、内领共用材质）",
        "ambientCG Wood051": "旧木柄 PBR：Bo 短剑握柄重制材质（Wood）",
        "Poly Haven hessian_230": "粗麻平纹 PBR：Hemp 主织纹/法线/ARM（旧袍、裙片、裹缠、内领）",
        "Poly Haven rough_linen": "粗亚麻 PBR：Hemp 法线细节补充（内领/补缝）",
        "Poly Haven brown_leather": "旧皮革 PBR：靴、皮带、背箱肩带、护腕、剑挂带（Leather）",
        "Poly Haven curly_teddy_natural": "卷毛/兽皮底 PBR：Fur 基础起伏与法线，叠加定向毛流为破毛兽皮外披",
        "Poly Haven green_metal_rust": "铜绿/锈蚀金属 PBR：旧青铜短剑、带扣、背箱挂环（Bronze）",
        "ambientCG Rope001": "粗麻绳 PBR：腰间双圈绳带、左前粗结、垂绳与毛边（Rope）",
        "Chinese Ancient Guard (owned Fab asset)": "已入库 Fab 古风守卫 SK_Guard：离线提取 LOD0 布袍上身、袖口、裙片、裤、靴、腰带作基础网格；剔除手/甲胄/原兵器；经 RBF 体型重定向、撕裂/加长/加褶/重做材质，未直接使用其原贴图/原色",
        "Stage/Characters/Wardrobe Bo_BronzeSword.glb (owned project asset)": "项目已有青铜短剑网格作基础：拆分刃/格/握柄/首，加宽刃、重展 UV、重做青铜/木/皮材质并重新挂左侧腰后",
        "Epic official MetaHuman DNA m_tal_nrw (proxy)": "官方 342 骨男性 MetaHuman 骨架 + 体表代理：离线贴合、蒙皮权重传递、连续动作验证与预览用；最终 Walter 组装体落盘后应只读导出并重绑（工具已备）",
    }
    lines += ["## 1. 源素材清单", "", "| 素材 | 类别 | 权属/许可 | 来源页 | 文件数 | 实际用途 |", "|---|---|---|---|---:|---|"]
    for s in src.get("sources", []):
        lines.append(f"| {s['id']} | {s['category']} | {s['license']} | {s['source_page']} | {len(s['files'])} | {usage.get(s['id'], '')} |")
    lines += ["", "## 2. 输出素材（由上述源素材加工，不单独再分发源文件）", "",
              "| 输出 | 来源 | 权属/说明 | 路径 | 用途 |", "|---|---|---|---|---|",
              "| T_WenwangElder_{Hemp,Fur,Leather,Rope,Bronze,Wood}_{BC,N,N_GL,ORM}.png | 上表 CC0 PBR 经本地混合、调色、定向毛流/铜绿/污渍处理 | 本地派生，CC0 源 + 原创加工 | `Assets/Textures/` | 2K（袍/毛皮/皮）与 1K（绳/青铜/木）可平铺 PBR；BC sRGB、N 为 UE DirectX、N_GL 为 Blender、ORM=R AO/G Rough/B Metal |",
              "| ElderGarments_Wenwang.blend | Guard 基础网格 + CC0 PBR + 本地 Blender 建模 | 项目内部资产；含可编辑分件、材质、342 骨骨架、代理体、预览灯光相机 | `Assets/Blend/` | 可编辑源场景 |",
              "| SK_Wenwang_ElderGarments.fbx | 上列分件合并蒙皮 | 项目内部资产；不单独对外分发 Guard/Bo 源件 | `Assets/Export/` | 正式 UE SkeletalMesh 导入源（LeaderPose） |",
              "| SK_Wenwang_BronzeSword_Bare.fbx / .glb | Bo_BronzeSword ??????????? | ?????? | `Assets/Export/` | ????/??/???????????? FBX ?? |",
              "| Patches/01_ThreeBodyWenwang.elder_garments.patch + Overlay/ | 本任务原创 C++ 接入层 | 项目内部代码 | `Patches/`, `Overlay/` | 最小非反射 LeaderPose 接入（需先应用 Stage/Characters/WenwangCast 补丁 01） |", ""]
    (DOCS / "ASSET_SOURCES.md").write_text("\n".join(lines), encoding="utf-8")
    print("manifest files", len(files), "bytes", manifest["total_bytes"])


if __name__ == "__main__":
    main()
