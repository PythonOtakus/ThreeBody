# Fab Field Assets 交接报告（2026-12-22）

## 结论先行

- **本次实际下载/安装/导入到主工程的素材：0 个。** 未产生任何 `Content/Fab` 文件，`%TEMP%/FabLibrary` 也为空（0 文件 / 0 B）；不声称任何素材已入库或可用。
- **阻塞原因（非协议/许可/登录）**：周文王 MHC 任务在 `build_meta_human` 期间触发系统内存/页面文件不足，常驻编辑器于 **19:28:44** 自行退出（`Ran out of memory allocating 1024.0 MiB`）。`docs/UE5/MH_WENWANG.md` 于 19:33:03 落盘且 MHC 文件稳定，但 **PID 11876 已不存在、官方 MCP 拒连**。
- 按约束**未重启、未新开第二个编辑器/游戏、未终止进程、未进入 PIE**；因此官方 `FabToolset` 无法调用，未执行任何 `SearchFabListings`/`InstallFabListing`/`FabSignIn` 调用，未付费、未代选许可、未接受条款、未读取凭据、未用 GUI/私有接口。
- 未改动 `Content/`、`Source/`、`Config/`、`ThreeBody.uproject`、`Tools/OpenEditor.ps1` 或任何已有资产；未做 git 提交/清理。

## 门禁与状态核实

| 项目 | 实测 |
|---|---|
| 等待检查 | 仅文件轮询，每 60 秒；19:23:57–19:32:03 `MH_WENWANG.md` 未出现，19:33:03 出现（17,284 B），19:34:03 稳定 92.1 秒后通过文件门禁 |
| MHC 收尾 | `Saved/WenwangMHC/result.json` 完成于 19:32:31；OOM 19:27:35；引擎请求退出 19:28:44；无残留 MHC 后台任务（编辑器已退出） |
| 官方身份/状态 | `python Tools\ResidentReview\status.py --expected-pid 11876 --json` 在 19:34:33、19:34:58、19:36:04 均失败：MCP `127.0.0.1:8000/mcp` WinError 10061 连接被拒绝；`Saved/FabFieldAssets/status_after_gate.txt`、`editor_unavailable.json` |
| 编辑器/窗口 | 未由本任务启动、重启、关闭或终止任何进程；未打开窗口/PIE；未操作其他 PID |

## 候选核对（仅离线，基于已有官方详情/搜索原始 JSON）

| 顺序 | 素材（完整 Fab URL） | 既有官方详情/搜索结论 | 状态 |
|---:|---|---|---|
| 1 | [Burnt Log](https://www.fab.com/listings/9faa1951-0a40-4812-b3be-cb97234c96fc) `9faa1951-0a40-4812-b3be-cb97234c96fc` | 免费（Personal/Professional/UEFN Reference only 均免费）；闭合扫描网格 1.63 m，2K 候选；`installOptions` 待空闲后官方搜索确认 | 未安装（编辑器不可用） |
| 2 | [Burnt Firewood Pack](https://www.fab.com/listings/06a51e44-9f42-4f57-8c07-b06dfdc34d6c) `06a51e44-9f42-4f57-8c07-b06dfdc34d6c` | 免费；闭合扫描网格 0.15×0.26×0.12 m，含 Basecolor/Normal/Roughness/Gloss/Specular/AO 等；`installOptions` 待官方搜索确认 | 未安装（编辑器不可用） |
| 3 | [Ice Cliff](https://www.fab.com/listings/82a92999-bb1e-4ad0-bfde-fbed9aa1535c) `82a92999-bb1e-4ad0-bfde-fbed9aa1535c` | 免费；开放冰崖网格 1.67×6.61×6.14 m，冰/雪 PBR 通道；既有官方搜索结果 `installOptions=[{"assetFormat":"gltf"}]` | 未安装（编辑器不可用） |
| 4 | [Large Ice Cliff](https://www.fab.com/listings/57a50abd-8f5d-4110-b060-f8685a64a0d0) `57a50abd-8f5d-4110-b060-f8685a64a0d0` | 免费；开放冰崖网格 2.47×5.01×4.10 m；既有官方搜索结果 `installOptions=[{"assetFormat":"gltf"}]`；路径与第 3 件不同名 | 未安装（编辑器不可用） |
| 5 | [Frozen Lake](https://www.fab.com/listings/3c70ccb9-fdb3-4e06-84fc-78c166fc7222) `3c70ccb9-fdb3-4e06-84fc-78c166fc7222` | 免费；冰面材质 2×2 m、4096 px/m，含 Basecolor/Normal/Roughness/Gloss/Specular/AO/Transmission 等；`installOptions` 待官方搜索确认 | 未安装（编辑器不可用） |
| 6（可选） | [Historic Medieval Farm Torch Rusted](https://www.fab.com/listings/81c6cba2-4dcf-4c60-a1af-827a39b12c52) `81c6cba2-4dcf-4c60-a1af-827a39b12c52` | 免费；2.36 m 锈蚀火把杆；既有官方搜索结果 `installOptions=[{"assetFormat":"gltf"}]`；项目火把为程序网格、DarkRuins 无火把，故优先评估它 | 未安装（编辑器不可用） |
| 未选 | [Tundra Dead Tree](https://www.fab.com/listings/80098d87-75f6-431f-a2a7-5ed0d1e40356) `80098d87-75f6-431f-a2a7-5ed0d1e40356` | 免费；但 `DarkRuinsSample` 已有 `Dead_Tree_qlEtl`、`Dead_Tree_rlthg`，避免重复 | 不选 |

- 所有候选均未执行下载/入库/许可档位选择；`limitedTimeFree` 未触发（既有详情未标限免）；未选择 Raw/8K/付费/插件/整项目。
- 官方 Fab 插件源码离线审查确认：Quixel 若提供 `gltf` 会仅保留 `gltf` 安装项，走 Quixel 专用工作流；`choose-file` 返回 `fileId/fileName`，计划优先 2K Medium/High 并禁止 Raw/8K。因编辑器不可用，未能取得新的实时 `installOptions` 或 `choose-file` 列表。

## 文件/保护/回滚

- 基线快照：`Saved/FabFieldAssets/baseline_manifest.json`（Content 760、Source 42、Config 4 文件全量 SHA-256；含 `ThreeBody.uproject`、`Tools/OpenEditor.ps1`、用户配置备份）。
- 安装后差异：`Saved/FabFieldAssets/post_install_diff.json` — `ok=true`，Content 760/760、Source 42/42、Config 4/4 全部未变，新增 0、缺失 0、冲突 0；`Content/Fab` 不存在；用户配置未变。
- 回滚脚本 `Saved/FabFieldAssets/rollback.py`（默认 dry-run，仅允许删除非基线的 `Content/Fab/` 新增文件，拒绝基线/越界路径，可选恢复配置备份）；沙盒演练 `rollback_drill.json` 通过（`ok=true`）。本次无项目素材改动，无需执行真实回滚。
- 未证明项：因 0 个素材落盘，无新增 `.uasset`、AssetRegistry 注册、纹理通道、三角数或引用路径可报告；无 Fab 缓存残留。

## 后续恢复条件（不在本任务执行）

1. 由用户/主会话在满足内存/页面文件条件下手动恢复常驻编辑器；本任务不重启、不启动编辑器。
2. 恢复后重新核实官方 MCP 的编辑器 PID/工程/非 PIE/无打开资产，并重新授权接棒（脚本当前按 PID 11876 校验，PID 变化时不得直接运行）。
3. 按顺序重新执行官方 `SearchFabListings` 获取真实 `installOptions`，逐件 `InstallFabListing`（每次仅一件，完成落盘/无后台任务后再下一件），优先 2K Medium/High `gltf`，核实实际文件、注册、通道、三角数与引用后再更新本报告。

## 证据目录

`Saved/FabFieldAssets/`：`candidate_targets.json`、`wait_gate.log`、`wait_state.json`、`baseline_manifest.json`、`post_install_diff.json`、`rollback_drill.json`、`status_after_gate.txt`、`editor_unavailable.json`，以及预置的 `fab_ops.py`、`ue_py_runner.py`、`ue_verify_fab_assets.py`、`ue_save_new_assets.py`、`wait_install.py`、`snapshot_baseline.py`、`verify_baseline.py`、`rollback.py`。

---

## 接续执行结果（2026-12-22 21:10–21:28，成功）

> 用户授权后，在新恢复的唯一常驻编辑器 **PID 19736**（`ThreeBody - 虚幻编辑器`，官方 MCP `127.0.0.1:8000/mcp`，非 PIE、无打开资产）上接续执行。原始 `fab_ops.py` / `ue_py_runner.py` 仍保留 PID 11876 的旧校验；本次使用 `Saved/FabFieldAssets/fab_ops_resume.py` 与 `ue_py_runner_resume.py`（仅把期望 PID 改为 19736），未修改既有脚本或 `Tools/OpenEditor.ps1`。

### 安装结果（全部 6/6 成功）

| 顺序 | 素材（Fab Listing） | 选择档位（官方 choose-file） | 工程落点 | 新增文件 | 大小 | 实测几何/资产 | 贴图通道 |
|---:|---|---|---|---:|---:|---|---|
| 1 | [Burnt Log](https://www.fab.com/listings/9faa1951-0a40-4812-b3be-cb97234c96fc) `9faa1951`（Quixel Megascans） | `burnt_log_vcsaeeyfa_ue_mid.zip`（2K） | `/Game/Fab/Megascans/3D/Burnt_Log_vcsaeeyfa` | 5 | 23.08 MB | StaticMesh `vcsaeeyfa_tier_2`：1,434 三角 / 915 顶点，尺寸 162.6×29.2×29.2 cm（≈1.63 m） | 2K B/N/ORM（2048²，各 3 个参数） |
| 2 | [Burnt Firewood Pack](https://www.fab.com/listings/06a51e44-9f42-4f57-8c07-b06dfdc34d6c) `06a51e44`（Quixel Megascans） | `burnt_firewood_pack_tkvmbanva_ue_mid.zip`（2K） | `/Game/Fab/Megascans/3D/Burnt_Firewood_Pack_tkvmbanva` | 9 | 21.87 MB | 5 个 StaticMesh 变体（`_000`–`_004`）：1,234–1,568 三角，尺寸 17.8–26.0 × 9.4–14.7 × 8.0–11.4 cm | 2K B/N/ORM |
| 3 | [Ice Cliff](https://www.fab.com/listings/82a92999-bb1e-4ad0-bfde-fbed9aa1535c) `82a92999`（Quixel Megascans） | `ice_cliff_uhprdg2fa_ue_mid.zip`（2K） | `/Game/Fab/Megascans/3D/Ice_Cliff_uhprdg2fa` | 6 | 25.35 MB | StaticMesh `uhprdg2fa_tier_2`：4,508 三角 / 2,568 顶点，尺寸 661.1×166.9×613.9 cm（≈6.61×1.67×6.14 m） | 2K B/N/ORM/T（Transmission） |
| 4 | [Large Ice Cliff](https://www.fab.com/listings/57a50abd-8f5d-4110-b060-f8685a64a0d0) `57a50abd`（Quixel Megascans） | `large_ice_cliff_vdsrdd0fa_ue_mid.zip`（2K） | `/Game/Fab/Megascans/3D/Large_Ice_Cliff_vdsrdd0fa` | 6 | 24.86 MB | StaticMesh `vdsrdd0fa_tier_2`：2,427 三角 / 1,715 顶点，尺寸 500.8×247.1×410.1 cm（≈5.01×2.47×4.10 m） | 2K B/N/ORM/T |
| 5 | [Frozen Lake](https://www.fab.com/listings/3c70ccb9-fdb3-4e06-84fc-78c166fc7222) `3c70ccb9`（Quixel Megascans） | `frozen_lake_tcbkdcfr_2k_ue_mid.zip`（2K） | `/Game/Fab/Megascans/Surfaces/Frozen_Lake_tcbkdcfr` | 5 | 24.42 MB | 贴图集：MI `MI_tcbkdcfr`（父材质 `/Game/Fab/Materials/Standard/M_MS_Srf_Trm`）+ 4 张贴图 | 2K B/N/ORM/T |
| 6（可选） | [Historic Medieval Farm Torch Rusted](https://www.fab.com/listings/81c6cba2-4dcf-4c60-a1af-827a39b12c52) `81c6cba2`（Quixel Megascans） | `historic_medieval_farm_torch_rusted_xiwoahf_ue_mid.zip`（2K） | `/Game/Fab/Megascans/3D/Historic_Medieval_Farm_Torch_Rusted_xiwoahf` | 5 | 18.14 MB | StaticMesh `SM_xiwoahf_tier_2`：2,396 三角 / 1,632 顶点，尺寸 14.4×13.3×236.0 cm（≈2.36 m） | 2K B/N/ORM |

- **许可复核**：安装前对 6 个候选重新执行 `SearchFabListings` + `GetFabListingDetails`：全部 `free=true`、`limitedTimeFree` 未触发、Personal 许可免费、`aiGenerated=false`；无付费/登录/选档/接受条款动作。
- **档位策略**：公开资料与 `Frozen Lake` 文件名确认 Quixel 档位为 `raw=8K / high=4K / mid=2K / low=1K`；全部选择 **2K `ue_mid`**，未选 Raw/8K。
- **最终保存**：6 次 gltf 导入后，新包先处于内存/自动保存（`Saved/Autosaves/..._Auto1.uasset`），随后按既有流程通过官方 MCP `execute_python` 运行 `ue_save_new_assets.py`，使用 `EditorAssetLibrary.save_asset(..., only_if_is_dirty=True)` 保存到 `Content/Fab/...`；6 次保存均 `success=true`、0 错误。

### 保护与校验

- 基线全哈希复核 `Saved/FabFieldAssets/post_install_diff_resume_final.json`：**`ok=true`**；Content 760 → 864 文件，新增 **104**（全部在 `Content/Fab/` 白名单内：68 个 Fab 共享母材质/函数/默贴图 + 36 个 6 件资产文件），`added_bytes=154,626,013`（约 147.5 MiB）；旧 Content 760 文件 **0 变更 / 0 缺失**；Source 42/42、Config 4/4 全哈希未变；`ThreeBody.uproject`、`Tools/OpenEditor.ps1` 哈希未变；`violations=[]`。
- 逐件只读核验报告：`Saved/FabFieldAssets/verify/{burnt_log,burnt_firewood_pack,ice_cliff,large_ice_cliff,frozen_lake,torch_rusted}.json`（均 `success=true`、errors=[]）；保存报告：`Saved/FabFieldAssets/save/*.json`。
- 原始响应与日志：`Saved/FabFieldAssets/raw/resume_*`、`resume_candidates_verified.json`、`ue_py_logs/*`、`wait_install_<id>.json`、`resume_summary.json`。
- 过程说明：`Large Ice Cliff` 保存/核验曾因 PowerShell 写出的请求 JSON 带 UTF-8 BOM 被 UE Python 拒绝（日志 2 条 `FAB_FIELD_SAVE_FAILED`/`FAB_FIELD_VERIFY_FAILED`，无资产影响），改用无 BOM UTF-8 后成功；其余无导入失败。
- 结束时编辑器仍为唯一进程 **PID 19736**、`idle=true`、`pieRunning=false`、无打开资产；未重启/关闭编辑器，未进入 PIE，未修改 Source/Config/uproject。
- 尚未执行：上述 6 件素材仅完成入库与核验，**尚未布置到关卡/运行时引用或 PIE 验收**；`Light Foliage` 仍未安装。
