# 周文王 MetaHuman 2K 内存预算组装结果（AssemblyBudget，成功）

- 执行时间：2026-12-22 21:29–21:45（本机时间）
- 常驻编辑器：`UnrealEditor.exe` **PID 19736**（`ThreeBody - 虚幻编辑器`，UE `5.9.0-61469031`，项目 `E:/Projects/ThreeBody/`，官方 MCP `127.0.0.1:8000/mcp`）
- 过程约束：唯一常驻编辑器、Selected Viewport PIE（本次未进入 PIE）、未重启/关闭/终止编辑器或任何进程、未修改引擎/Config/`.uproject`/`Tools/OpenEditor.ps1`/候选/Bo。
- 目标产物：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low`（官方 `UE Optimized / Low` 装配，2K 非 VT 烘焙）。

## 结论先行

- **周文王 `UE Optimized / Low` 已成功组装并落盘**：`Content/Chaoge/Cast/MH_Wenwang_Optimized/` 共 **268 个文件、336,416,204 B（320.8 MiB）**，蓝图 `/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low`（`MHExportQuality=Low`、`BS_UP_TO_DATE`）。
- **内存预算目标达成**：Body 烘焙贴图为 **2048×2048 非 VT**（`T_Body_BC`/`T_Body_N`/`T_Body_SRMF` 2048，`T_Body_Scatter` 512）；Head LOD5to7 为 **1024×1024 非 VT**（`T_Head_LOD5to7_BC/N/SRMF` 1024、`Scatter` 256）；构建输出无任何 `_VT` 输出贴图。
- 仅有的 4 个 `_VT` 文件是官方 MetaHuman 通用占位贴图 `Common/Lookdev_UHM/Common/Textures/Placeholders/T_Flat_*_VT`（128×128，各约 8 KB），Bo 的官方构建目录中同样存在，与烘焙输出无关。
- 验收：`verify_budget_assembly.json` **`success=true`，27 项检查全部为 true**；可选旧 `step7_verify_asset.json` 也 **`success=true`（12 项全 true）**；后置预检 `host_preflight_post_20261222_214540.json` 中 `all_protected_checks_ok=true`。
- 编辑器结束时仍为唯一 PID 19736、Responding=true、`pieRunning=false`、`pieWorldCount=0`、无打开资产。

## 执行过程与结果

| 阶段 | 关键命令/报告 | 结果 |
|---|---|---|
| 5.1 只读预检 + 探针 | `preflight_host.py` → `host_preflight_pre_20261222_212951.json`；`ue_probe_assembly_budget.py` → `probe_latest.json` | 内存 **GREEN_RECOMMENDED**（可用物理 15.089 GiB、可用提交 6.417 GiB、资产编译可用 6506.8 MiB）；候选哈希/体积正确、`has_face_dna_blendshapes=true`、`has_high_resolution_textures=true`；默认 Low 管线与调色板 CDO 可访问 |
| 5.2 创建预算管线 | `ue_prepare_budget_pipeline.py` → `prepare_budget_pipeline_latest.json`；`ue_verify_budget_pipeline.py` → `verify_budget_pipeline.json` | 创建并保存 3 个资产（见下）；`verify_budget_pipeline` `success=true`，13 项 checks 全 true |
| 5.3 预算构建 | 两次预检 `host_preflight_build_20261222_213609_a.json` / `_213623_b.json`（均 GREEN、`prepared=true`、`ready=true`）；`ue_build_wenwang_budget.py`（耗时 **339.068 s**）→ `build_budget_low_latest.json`、`built_files_manifest_budget_20261222_213636.json` | `success=true`、`temporary_state_restored=true`、`candidate_intact=true`、`bo_intact=true`、`config_unchanged=true`、`on_disk_asset_count=268`、`metahumans_dir_exists=false`；`build_exception` 仅为预期的 Face ControlRig 非致命提示（`Cannot break link ... Face_ControlBoard_CtrlRig`），不影响保存 |
| 5.4 只读验收/释放/后置 | `ue_verify_budget_assembly.py` → `verify_budget_assembly.json`；`ue_step7_verify_asset.py` → `Saved/WenwangMHC/step7_verify_asset.json`；`ue_step8_release_editing.py` → `step8_release_editing.json`；`preflight_host.py` → `host_preflight_post_20261222_214540.json` | 预算验收 `success=true`（27/27 checks）；旧 step7 参考验收 `success=true`（12/12 checks）；后置保护哈希一致，构建目录/预算目录存在属预期 |

### 新增预算资产（`Content/Chaoge/Cast/AssemblyBudget/`）

| 资产 | 大小 | SHA-256 |
|---|---:|---|
| `BP_Wenwang_BudgetLow2K.uasset` | 9,309 B | `bb7fd9c3be97a51424e438db45bfbcde00ea8121e0550a191049546b1caf5fc3` |
| `Wenwang_BodyBaking_2K_NoVT.uasset` | 6,734 B | `32bf5ca4433b57bcb33f4f444485d91f893b5e4510830ed6d1d52835570d57f4` |
| `Wenwang_FaceBaking_2K_NoVT.uasset` | 34,573 B | `c7f4c7e4caca22f06c14fa396fa6a7622d77b5abcf876e52fa28511863ea233f` |

### 构建输出关键指标

- 蓝图：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low`（204,949 B，`MHExportQuality=Low`、`BS_UP_TO_DATE`、无 Bo 依赖）
- Body：2048² 非 VT（`T_Body_BC` 2,419,658 B；`T_Body_N` 6,283,715 B；`T_Body_SRMF` 8,495,062 B；`T_Body_Scatter` 512²）
- Head LOD5to7：1024² 非 VT（`T_Head_LOD5to7_BC` 1,337,287 B；`T_Head_LOD5to7_N` 2,196,217 B；`T_Head_LOD5to7_SRMF` 1,833,376 B；`T_Head_LOD5to7_Scatter` 256²）
- 目录：`Content/Chaoge/Cast/MH_Wenwang_Optimized/` 268 文件 / 320.8 MiB；无 `/Game/MetaHumans`
- 低配管线映射与 4 个临时 cvar 已在 `finally` 恢复并校验（`project_settings_pipeline_restored=true`、`cvar_restore_ok=true`）；`/MetaHumanCharacter/BuildPipeline/BP_DefaultLegacyPipeline_Low` 始终未被修改。

## 执行中修复的脚本问题（UE 5.9 Python 反射差异）

原 `Stage/Characters/AssemblyBudget/` 准备脚本首次实机执行时暴露了 3 处 UE 5.9 Python 差异，已修正（原文件备份于 `Saved/AssemblyBudget/script_backups_20261222_2131/`）：

1. **`BakedMaterials` 位置**：它是 `UMetaHumanMaterialBakingSettings` 顶层字段，不在每个 `FMetaHumanTextureGraphOutputProperties` 上。已修正 `ue_prepare_budget_pipeline.py`、`ue_verify_budget_pipeline.py`、`ue_build_wenwang_budget.py`、`ue_verify_budget_assembly.py`、`ue_probe_assembly_budget.py` 的读取位置。
2. **枚举 Map 写入**：UE 5.9 Python 用新建 dict 给 `TMap<FName, EMetaHumanBuildTextureResolution>` 赋值会损坏枚举项（读回报 `Cannot pythonize '0'`）。已改为**原地修改** `get_editor_property` 返回的 Map 对象再写回；`MaxTextureResolutions.Face` 表保持原值（当前最高 512，无需截断）。诊断报告：`Saved/AssemblyBudget/diag_map_write.json`、`diag_map_roundtrip.json`。
3. **VT 检查范围**：`no_vt_textures_in_build_root` 原先把 `Common/Lookdev_UHM/.../Placeholders/T_Flat_*_VT`（官方通用占位贴图）误算入输出；现区分 `vt_texture_names_in_outputs=[]` 与 `official_placeholder_vt_textures`（4 项），并新增 `vt_only_official_common_placeholders=true` 检查。Bo 官方构建同样包含这 4 个占位文件可作为对照。

- 两次失败尝试只在内存产生未保存包且未落盘；已用 `Saved/AssemblyBudget/cleanup_failed_prepare_memory.py` 清理并确认 `Content/Chaoge/Cast/AssemblyBudget` 为空目录后移除，再重新准备。清理记录：`cleanup_failed_prepare.json`。

## 保护与回滚

- 受保护文件全程未变：`MHC_Wenwang_Candidate.uasset`（146,662,465 B / `b0309cc2…`）、`MHC_Bo_Candidate.uasset`（`7b007892…`）、`MH_Bo_Optimized/`（250 文件 / 493,912,128 B / combined `b249535f…`）、`Config/*.ini`（4 文件）、`Source/`（42 文件）、`ThreeBody.uproject`、`Tools/OpenEditor.ps1`。
- 回滚方式仍按 `Stage/Characters/AssemblyBudget/README.md` §8 使用 `rollback_assembly_budget.py`（默认 dry-run）：`--targets all` 仅删除新增的 `Content/Chaoge/Cast/AssemblyBudget/` 与 `Content/Chaoge/Cast/MH_Wenwang_Optimized/` 及对应报告/日志；**不要使用旧的 `Saved/WenwangMHC/rollback.py`**（会删除候选）。

## 证据文件

- `Saved/AssemblyBudget/`：`probe_latest.json`、`prepare_budget_pipeline_latest.json`、`verify_budget_pipeline.json`、`build_budget_low_latest.json`、`built_files_manifest_budget_20261222_213636.json`、`verify_budget_assembly.json`、`host_preflight_pre_20261222_212951.json`、`host_preflight_build_20261222_213609_a.json`、`host_preflight_build_20261222_213623_b.json`、`host_preflight_post_20261222_214540.json`、`mcp_logs/`、`script_backups_20261222_2131/`、`diag_*.json`、`cleanup_failed_prepare.json`
- `Saved/WenwangMHC/step7_verify_asset.json`、`step8_release_editing.json`
- 摘要：`Saved/AssemblyBudget/resume_summary.json`

## 后续仍未执行（另行调度）

1. 把 `Stage/Characters/ElderGarments`（破毛兽皮外披/旧麻袍/青铜短剑）与 `Stage/Characters/WenwangCast` 的服装/选型补丁合入运行时，并在 PIE 中对真实周文王组装体做目检与穿模验收。
2. 场景离线包 `Stage/World/PalaceArt`、`Stage/World/PendulumArt`、`Stage/World/OpeningArt`、`Stage/World/OpeningLand` 的导入/补丁合并/Live Coding/PIE 验收（均尚未进入 `Source/`/`Content/`）。
3. 可选 `Light Foliage` Fab 安装与项目根统一 `ASSET_MANIFEST.json`/`CREDITS.md` 清单。
