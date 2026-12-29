# Tools/Cast — Bo MetaHuman 绑定与组装记录

本目录记录 2026-12-21 通过常驻 UE 5.9 编辑器（PID **24160**）完成的 Bo MetaHuman 绑定、源纹理下载与 **UE Optimized / Low** 组装产物。所有编辑器操作均经 `Tools/ResidentReview/resident_mcp.py`（真实 `--expected-pid 24160`，校验 PID/项目）执行；未重启/关闭编辑器，未新开 UE/游戏进程或窗口，未修改 `Config`/`.uproject`/`Source`，未改地图。

## 结果路径

| 用途 | UE 路径 | 磁盘路径（相对仓库根 `E:\Projects\ThreeBody\`） |
|---|---|---|
| 源预设（只读保留，未修改） | `/MetaHumanCharacter/Optional/Presets/Bo` | 引擎插件 `MetaHumanCharacter/Content/Optional/Presets/Bo.uasset` |
| 绑定/纹理候选（保留） | `/Game/Chaoge/Cast/MHC_Bo_Candidate` | `Content/Chaoge/Cast/MHC_Bo_Candidate.uasset`（146,489,824 B） |
| 组装角色根目录 | `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low` | `Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/` |
| 组装蓝图（入口） | `/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low` | `Content/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.uasset` |
| Common 共享依赖 | `/Game/Chaoge/Cast/MH_Bo_Optimized/Common` | `Content/Chaoge/Cast/MH_Bo_Optimized/Common/` |
| 预览截图 | — | `Saved/ResidentReview/mhc_bo_preview_rigged_textured.png`（1936×1056） |
| 完整报告 | — | `docs/UE5/MH_BO.md` |
| 机器可读清单 | — | `Tools/Cast/bo_assembly_manifest.json` |
| 原始证据 JSON | — | `Saved/ResidentReview/mhc_*.json` |

## 组装参数（官方 `MetaHumanCharacterEditorSubsystem.build_meta_human`）

- `pipeline_type = OPTIMIZED`（UE Optimized，对应官方 `BP_DefaultLegacyPipeline_Low_C`）
- `pipeline_quality = LOW`
- `animation_system_name = AnimBP`
- `absolute_build_path = /Game/Chaoge/Cast/MH_Bo_Optimized`
- `name_override = Bo_UE_Optimized_Low`
- `common_folder_path = /Game/Chaoge/Cast/MH_Bo_Optimized/Common`
- `enable_wardrobe_item_validation = true`

产物：250 个 `.uasset`，共 493,912,128 字节，全部落盘并可由 AssetRegistry 检索。默认 `/Game/MetaHumans` 未被写入。

## 只读复核方法

```powershell
# 在仓库根目录（E:\Projects\ThreeBody）；只读，不提交任何绑定/纹理/组装请求，不保存、不改资产
python Tools\Cast\run_via_resident_mcp.py --expected-pid 24160 --script Tools\Cast\verify_bo_assembly.py --timeout 180
# 结果写入 Saved\ResidentReview\mhc_final_verify.json
```

`verify_bo_assembly.py` 仅做加载与查询：候选资产状态、蓝图（状态/质量标签/依赖）、身体/面部/服装网格（骨骼数、LOD、材质槽、Morph 数）、DNA（RigLogic `load_joints/load_blend_shapes/load_animated_maps`）、面部 ControlRig 状态、路径与磁盘存在性、脏包列表。

## 关键结论（摘要）

- 绑定：`MHC_Bo_Candidate` `has_face_dna_blendshapes = true`（Joints + Blend Shapes），已在 19:37:12 立即保存（9.4MB → 49.2MB）；未重复提交绑定。
- 源纹理：2K 全套下载完成并保存（9 张面部 + 11 张身体，资产 49.2MB → 146.5MB，19:43:52）；`has_high_resolution_textures = true`。
- 组装：`build_meta_human` 日志确认组装成功（19:52:18，358.108s），随后以 `save_directory` 落盘 250 个资产（19:56:05–19:57:23）。
- 骨骼：身体 342 骨 / 2 LOD；面部 875 骨（其中 843 根 `FACIAL_*` 面部绑定骨）/ 2 LOD；服装 342 骨 / 4 LOD。
- 面部：Blend Shapes 由 RigLogic DNA 驱动（面部 DNA `load_blend_shapes=True`），UE Morph Target 为 0 属官方机制；面部 4 个材质槽（牙、左右眼、头皮肤）。
- 蓝图：`BP_Bo_UE_Optimized_Low` 状态 `BS_UP_TO_DATE`，元数据 `MHExportQuality = Low`，18 项依赖全部指向新目录内资产或引擎/插件类，无对 `/MetaHumanCharacter` 插件资产的直接依赖。
- 预览截图：`Saved/ResidentReview/mhc_bo_preview_rigged_textured.png`，显示“纹理源：最新”“绑定状态：关节和混合形状”。

详细时间线、异常说明与约束遵守见 `docs/UE5/MH_BO.md`。
