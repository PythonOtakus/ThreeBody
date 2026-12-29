#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Evidence/delivery_manifest.json for Stage/World/PendulumArt (re-runnable, light)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parents[2]
EVID = STAGE / "Evidence"
OUT = EVID / "delivery_manifest.json"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def load_json(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> int:
    bob = load_json(EVID / "asset_bob_report.json")
    towers = load_json(EVID / "asset_towers_report.json").get("towers", [])
    lintel = load_json(EVID / "asset_lintel_report.json")
    swing = load_json(EVID / "asset_swingrig_report.json")
    pulley = load_json(EVID / "asset_pulley_report.json").get("assets", [])
    tman = load_json(EVID / "texture_manifest.json").get("textures", [])
    stat = load_json(EVID / "static_verification_report.json")
    rt = load_json(EVID / "fbx_roundtrip_report.json").get("assets", {})
    drill = load_json(EVID / "rollback_drill_report.json")

    asset_rows = []
    def add_asset(name, kind, blend, fbx, tris, verts, slots, deps, usage, source):
        asset_rows.append({
            "id": name, "kind": kind,
            "blend": f"Stage/World/PendulumArt/Assets/Blend/{blend}" if blend else None,
            "fbx": f"Stage/World/PendulumArt/Assets/FBX/{fbx}" if fbx else None,
            "tris": tris, "verts": verts, "material_slots": slots,
            "dependencies": deps, "actual_use": usage, "source": source,
            "fbx_roundtrip": ({"tris": rt.get(name, {}).get("tris"), "uv_layers": rt.get(name, {}).get("uv_layers")} if rt else None),
        })

    add_asset("SM_Pendulum_Bob", "sculpted real-scan boulder", "01_Bob.blend", "SM_Pendulum_Bob.fbx",
              bob.get("tris"), bob.get("verts"), bob.get("materials"),
              ["T_Pendulum_Bob_D/N/R.png (Quixel Beach_Boulder_ukopeijs)"],
              "摆锤可见石体：真实扫描 Beach_Boulder_ukopeijs 在 Blender 径向雕塑成饱满近球巨石；本地原点/最大半径=1m；运行时按 BobRadius(m) 缩放、置于 SwingRoot 下 (0,0,BobLocalY*100cm)，原生 UV0 随刚体旋转无滑动；视觉完全落在游戏扫掠球内。",
              "Quixel Megascans Beach_Boulder_ukopeijs（已入库 Stage/Fab/DarkRuinsSample）")
    for tw in towers:
        add_asset(tw["name"], "load-bearing ashlar tower (battered)", f"02_{tw['name']}.blend", f"{tw['name']}.fbx",
                  tw.get("tris"), tw.get("verts"), tw.get("material_slot_order"),
                  ["T_Pendulum_Stone_D/N/R.jpg (ambientCG Rock061 CC0)", "T_Pendulum_Iron_D/N/R/M.jpg (ambientCG Metal041B CC0)", "底座碎石=Beach_Boulder 扫描减速网格"],
                  "左右石塔：下宽上窄叠涩收分+柱头承托横梁；底宽约2.6m、身高20.9m、顶面=横梁底面；运行时均匀缩放 S=H/20，位置 x=±0.28H，塔顶与横梁底精确相接；原塔碰撞盒保留但隐藏渲染。",
                  "ambientCG Rock061 / Metal041B (CC0) + Blender 砌块建模 + Quixel 底座岩块")
    add_asset("SM_Pendulum_Lintel", "stone lintel + rope coil + iron hanger", "03_Lintel.blend", "SM_Pendulum_Lintel.fbx",
              lintel.get("tris"), lintel.get("verts"), lintel.get("material_slot_order"),
              ["T_Pendulum_Stone_*", "T_Pendulum_Rope_*", "T_Pendulum_Iron_*", "T_Pendulum_Wood_*"],
              "顶部横梁（三块叠石+鞍座石箍+塔顶抱箍石+穿销）、9圈固定绳卷与2道捆扎、锻铁吊耳/轴销（物理枢轴位于原点）、木楔。横梁底面与两侧抱箍压在塔顶柱头上；运行时绕枢轴均匀缩放 S=H/20。",
              "ambientCG Rock061/Rope003/Metal041B/Wood051 (CC0) + Blender 建模")
    add_asset("SM_Pendulum_SwingRig", "rope bundle + under-stone cradle sling", "04_SwingRig.blend", "SM_Pendulum_SwingRig.fbx",
              swing.get("tris"), swing.get("verts"), swing.get("material_slot_order"),
              ["T_Pendulum_Rope_*", "T_Pendulum_Stone_*"],
              "吊索总成：顶部绕轴绳眼5圈、8根张紧三股纤维绳、2道环石腰箍与8处缠结、4道由对侧结点绕过石底托住巨石的U形吊兜、石底3圈捆扎、2道贴合石面的受力磨痕环；全部随 SwingRoot 同步摆动；贴合由扫描几何 BVH 射线+最小距离外推保证净空。",
              "ambientCG Rope003 (CC0) + Blender 建模；石面磨痕复用 Rock061；贴合对象=SM_Pendulum_Bob 扫描雕塑网格")
    for a in pulley:
        usage = {
            "SM_Pendulum_PulleyStand": "拉绳队滑轮架：真实扫描木柱/底枕/斜撑+车削带槽木滑轮+铁轴销/夹板/铁箍+3圈槽内绳与出绳段+2个真实扫描绳卷道具；站地原点，滑轮中心 z=1.12m，出绳顶 z=1.343m。",
            "SM_Pendulum_RopeAnchor": "拉绳终点地锚：扫描木桩+铁环+3圈绳结挂点 z=1.02m。",
            "SM_PullRope_Short": "滑轮顶出口→甲士手位 的拉绳短段（标称2.02m，+Z，运行时沿Z按实际长度/2.02缩放，形变<~8%）。",
            "SM_PullRope_Long": "甲士手位→端点地锚 的拉绳长段（标称2.71m，+Z，运行时沿Z按实际长度/2.71缩放）。",
        }.get(a["name"], "拉绳队配件")
        blend_name = {"SM_Pendulum_PulleyStand": "05_PulleyStand.blend", "SM_Pendulum_RopeAnchor": "06_RopeAnchor.blend",
                      "SM_PullRope_Short": "07_PullRopeShort.blend", "SM_PullRope_Long": "08_PullRopeLong.blend"}.get(a["name"])
        add_asset(a["name"], "worker pulley / pull rope", blend_name, a["name"] + ".fbx", a.get("tris"), a.get("verts"),
                  a.get("material_slot_order"), ["T_Pendulum_Wood_*", "T_Pendulum_Iron_*", "T_Pendulum_Rope_*", "T_Pendulum_RopeCoil_*"],
                  usage, "Quixel Old_Wooden_Pole/Worn_Wooden_Beam/Rope_Coil（已入库）+ ambientCG Rope003/Metal041B/Wood051 (CC0) + Blender 建模")

    files = []
    for p in sorted(STAGE.rglob("*")):
        if p.is_file():
            rel = str(p.relative_to(STAGE)).replace("\\", "/")
            if rel.startswith("Work/drill_root/") or rel.startswith("Backups/") or "__pycache__" in rel:
                continue
            files.append({"rel": rel, "bytes": p.stat().st_size, "sha256": sha256(p)})
    provenance = [
        {"asset": "Beach_Boulder_ukopeijs (SM + T_D/N/R)", "source": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs", "provider": "Quixel Megascans (已入库)", "license": "Fab/Quixel Megascans EULA（已入库资源，未下载/未代选许可）", "used_for": "SM_Pendulum_Bob 高模基底与 T_Pendulum_Bob_D/N/R；石塔基座碎石减速网格", "path_in_stage": "SourceAssets/Quixel/Textures/T_Pendulum_Bob_*; Work/intermediate_glb/SM_OpeningArt_Bob.raw.glb"},
        {"asset": "Rope_Coil_vcsoddfs (SM + T_D/N)", "source": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Rope_Coil_vcsoddfs (Fab listing 8ec7aab4-8be8-442e-95ab-840a8fa32932 免费)", "provider": "Quixel Megascans (已入库；Fab 免费条目)", "license": "Fab/Quixel Megascans EULA（已入库）", "used_for": "SM_Pendulum_PulleyStand 两个真实扫描绳卷道具（原生UV0）及 T_Pendulum_RopeCoil_D/N", "path_in_stage": "SourceAssets/Quixel/Textures/T_Pendulum_RopeCoil_*; Work/intermediate_glb/SM_OpeningArt_RopeCoil.raw.glb"},
        {"asset": "Old_Wooden_Pole_ueqfdi0ga (SM)", "source": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Old_Wooden_Pole_ueqfdi0ga", "provider": "Quixel Megascans (已入库)", "license": "Fab/Quixel Megascans EULA（已入库）", "used_for": "滑轮架木柱、地锚木桩（减速重建模，盒投影UV）", "path_in_stage": "Work/intermediate_glb/SM_OpeningArt_WoodPole.raw.glb"},
        {"asset": "Worn_Wooden_Beam_tgmsdc0fa_01 (SM)", "source": "Stage/Fab/DarkRuinsSample/Content/MS/3D/Worn_Wooden_Beam_tgmsdc0fa", "provider": "Quixel Megascans (已入库)", "license": "Fab/Quixel Megascans EULA（已入库）", "used_for": "滑轮架底枕木与斜撑木（减速重建模，盒投影UV）", "path_in_stage": "Work/intermediate_glb/SM_OpeningArt_WoodBeam.raw.glb"},
        {"asset": "ambientCG Rock061 (2K-JPG)", "source": "https://ambientcg.com/a/Rock061", "provider": "ambientCG", "license": "CC0 1.0", "used_for": "T_Pendulum_Stone_D/N/R：石塔砌块、横梁、石箍、磨痕环、绳卷材质（UE DX 法线；Blender 内翻绿预览）", "path_in_stage": "SourceAssets/ambientCG/Rock061; Assets/Textures/T_Pendulum_Stone_*"},
        {"asset": "ambientCG Rope003 (2K-JPG)", "source": "https://ambientcg.com/a/Rope003", "provider": "ambientCG", "license": "CC0 1.0", "used_for": "T_Pendulum_Rope_D/N/R：吊索、吊兜、绳卷、拉绳", "path_in_stage": "SourceAssets/ambientCG/Rope003; Assets/Textures/T_Pendulum_Rope_*"},
        {"asset": "ambientCG Wood051 (2K-JPG) + ASSETMCP 本地 1K 副本", "source": "https://ambientcg.com/a/Wood051 ; E:\\Projects\\ASSETMCP\\assets\\realistic-materials-wood051", "provider": "ambientCG / ASSETMCP 本地库", "license": "CC0 1.0", "used_for": "T_Pendulum_Wood_D/N/R：滑轮、楔块、木构件；ASSETMCP 1K 副本仅作来源凭证留存", "path_in_stage": "SourceAssets/ambientCG/Wood051; SourceAssets/ASSETMCP/Wood051; Assets/Textures/T_Pendulum_Wood_*"},
        {"asset": "ambientCG Metal041B (2K-JPG)", "source": "https://ambientcg.com/a/Metal041B", "provider": "ambientCG", "license": "CC0 1.0", "used_for": "T_Pendulum_Iron_D/N/R/M：吊耳、轴销、铁箍、抱箍穿销、滑轮轴与螺栓", "path_in_stage": "SourceAssets/ambientCG/Metal041B; Assets/Textures/T_Pendulum_Iron_*"},
        {"asset": "ambientCG Rock032 / Rock049 / Rope001, Quixel Limestone_Slab 提取纹理", "source": "SourceAssets/ambientCG/Rock032|Rock049|Rope001; SourceAssets/Quixel/Textures/T_Pendulum_Stone_*（旧候选）", "provider": "评测候选，未进入最终材质", "license": "CC0 1.0 / 已入库 Quixel", "used_for": "仅对比留档，未被任何最终 FBX/材质引用", "path_in_stage": "SourceAssets/"},
        {"asset": "Fab 付费候选 bbcfc774/38224747/d1ac80cf/8e93e740", "source": "公开商品页核对（KRW 标价/需选许可）", "provider": "Fab 第三方卖家", "license": "付费/需代选许可 → 按约束未使用、未下载", "used_for": "仅核对候选，未采用", "path_in_stage": "-"},
    ]
    manifest = {
        "schema": "pendulumart_delivery_manifest_v1",
        "generated_local": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "stage_root": "Stage/World/PendulumArt",
        "task": "朝歌巨摆阵：石球/石塔/横梁/吊索/滑轮/拉绳真实资产替换准备（仅 Stage/World/PendulumArt 写入）",
        "constraints_observed": [
            "未启动/重启/关闭 UE 编辑器或游戏进程；未使用 UE/MCP/桌面操作；仅轻量离线 Python/Blender 后台。",
            "未修改 Source/Content/Config/Tools/uproject/引擎/ASSETMCP 安装；仅生成补丁副本与工具。",
            "未付费、未代选许可、未接受条款、未读取凭据、未 git 提交/清理。",
            "未触碰 BuildFigureParts 拉绳甲士所在行（原第1140行内容逐字节保留，仅行号随插入后移至1164）。",
        ],
        "assets": asset_rows,
        "textures": tman,
        "provenance": provenance,
        "import_plan": {
            "tool": "Stage/World/PendulumArt/Tools/import_pendulum_art_ue.py",
            "config_in_ue": "Content/Data/threebody-pendulum-art.json -> /Game/Chaoge/PendulumArt",
            "batches": [
                {"batch": 1, "name": "textures", "items": "18 x 2K PBR images -> /Game/Chaoge/PendulumArt/Textures (BC normal/masks/default, no VT, max 2048)", "call": "mod.run_batch('textures')", "approx_memory": "~90MB VRAM once streamed"},
                {"batch": 2, "name": "materials", "items": "7 materials via MaterialEditingLibrary (D desat*tint / N strength / R scale+offset / M metal)", "call": "mod.run_batch('materials')"},
                {"batch": 3, "name": "meshes", "items": "9 FBX -> /Game/Chaoge/PendulumArt/Meshes; material slots by MESH_SLOTS; lightmap 64; no collision; optional 3-LOD attempt", "call": "mod.run_batch('meshes')"},
                {"batch": 4, "name": "validate", "items": "slot/material/LOD presence report", "call": "mod.run_batch('validate')"},
            ],
            "apply_runtime_patch": "python Stage/World/PendulumArt/Tools/apply_pendulum_art.py (dry-run) -> --execute (only after user approval; backs up to Stage/World/PendulumArt/Backups)",
            "rollback": "python Stage/World/PendulumArt/Tools/rollback_pendulum_art.py --execute ; UE content removal via Tools/rollback_content_ue.py inside UE Python",
            "max_fbx_preview_bytes": 6.3,
        },
        "performance": {
            "lod0_tris": {
                "SM_Pendulum_TowerA": towers[0].get("tris") if towers else None,
                "SM_Pendulum_TowerB": towers[1].get("tris") if len(towers) > 1 else None,
                "SM_Pendulum_Lintel": lintel.get("tris"),
                "SM_Pendulum_SwingRig": swing.get("tris"),
                "SM_Pendulum_Bob": bob.get("tris"),
                "SM_Pendulum_PulleyStand": next((a.get("tris") for a in pulley if a["name"] == "SM_Pendulum_PulleyStand"), None),
            },
            "per_pendulum_lod0_tris_nominal": (towers[0]["tris"] + lintel["tris"] + swing["tris"] + bob["tris"]) if towers else None,
            "all_13_lod0_tris_upper_bound": ((2 * towers[0]["tris"] + lintel["tris"] + swing["tris"] + bob["tris"]) * 13 + next((a["tris"] for a in pulley if a["name"] == "SM_Pendulum_PulleyStand"), 0) * 7) if towers else None,
            "new_component_count_max": "13*(2 tower + 1 lintel + 1 swingrig + 1 bob) + 7*(1 stand + 2 ropes + 1 anchor) = 93",
            "texture_budget": "18 x 2K maps ~74MB source, ~130-180MB VRAM compressed; shared across all pendulums; no VT, no 4K/8K, no Nanite",
            "cull_distances_cm": {"tower": 16000, "lintel": 14000, "bob": 12000, "swingRig": 12000, "pulley": 6500, "anchor": 4500, "pullRope": 4500},
            "shadow_casters": "tower/lintel/bob yes; swingRig/rope/anchor no; pulley yes",
            "low_spec_notes": "摆角/周期/同步完全沿用；如需进一步降载，可仅对 SwingRig 降 LOD 或缩短 cull_swing_cm；材质/资产缺失时逐摆回退原内置几何。",
        },
        "verification": {
            "static": {"ok": stat.get("ok"), "passed": stat.get("passed"), "total": stat.get("total")},
            "rollback_drill": {"ok": drill.get("ok"), "restored_original_hash": drill.get("rolled_back_hash_equals_original"), "new_files_removed": drill.get("new_files_removed_after_rollback")},
            "previews_available": sorted(p.name for p in (STAGE / "Previews").glob("*.png")),
        },
        "file_inventory": {"count": len(files), "total_bytes": sum(f["bytes"] for f in files), "files": files},
    }
    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("MANIFEST assets=%d textures=%d files=%d bytes=%.1fMB" % (len(asset_rows), len(tman), len(files), sum(f["bytes"] for f in files) / 1048576.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
