# 周文王真实 MetaHuman（Walter 预设）绑定、源纹理与组装结果

- 日期：2026-12-22（本机时间）
- 常驻编辑器：`UnrealEditor.exe` **PID 11876**（`5.9.0-61469031`，项目 `E:/Projects/ThreeBody/`）
- 操作通道：仅 `Tools/ResidentReview/resident_mcp.py`（官方本地 MCP `http://127.0.0.1:8000/mcp`，每次连接校验 PID 与项目目录）
- 交付结论：**Walter 预设已完成官方 `JointsAndBlendShapes` 绑定和面部/身体 2K 源纹理下载，候选资产已保存并回读（`146,662,465 B`）。但随后官方 `build_meta_human` 组装期间常驻编辑器因系统内存/页面文件不足发生致命 OOM，组装未完成、未落盘；当前 MCP 拒连，按约束未重启/关闭/启动第二个编辑器。UE Optimized Low 产物与蓝图路径尚不存在。**

## 1. 总览

| 项目 | 结果 | 证据 |
|---|---|---|
| 预设来源 | 官方年长男性预设 **Walter**，仅此一个角色；未用 Bo/Aoi/其他脸，未建第二个云端人物 | 引擎 `Walter.uasset` 9,999,940 B，SHA-256 `6d7ff0dbb85233284ed1981e88c956b048f820e3a0d5c37e36f011897cabfbb4` |
| 接棒门禁 | 已满足：`docs/UE5/IDLE_RESCUE_RESULT.md` 于 19:12:02 落盘且明确原 PIE 已停、同一编辑器空闲；官方 status `editorPid=11876`、`pieRunning=false`、`pieWorldCount=0` | `Saved/WenwangMHC/readiness.log`、`baseline_manifest.json` |
| 本地候选 | **成功**：`/Game/Chaoge/Cast/MHC_Wenwang_Candidate`（`MetaHumanCharacter`），与源预设对象独立 | `step1_duplicate_preset.json` |
| 官方绑定请求 | **成功**：只提交一次 `request_auto_rigging`，`JOINTS_AND_BLEND_SHAPES`、`report_progress=true`、`blocking=false`；现有登录有效自动完成，无手工登录 | `step2_request_rig.json`、`step3_*`、日志 19:13:58–19:17:19 |
| 绑定保存/回读 | **成功**：19:18:05 保存，`9,987,844 → 48,952,944 B`；回读 `has_face_dna_blendshapes=true` | `step3_save_rig.json`、`step3_readback_rig.json` |
| 2K 源纹理请求 | **成功**：只提交一次 `request_texture_sources`（面部 + 身体，8 项期望分辨率均为 `RES2K=2048`；`report_progress=true`、`blocking=false`） | `step4_request_textures.json`、日志 19:20:20–19:21:14 |
| 2K 纹理核验/保存/回读 | **成功**：面部 9 键 + 身体 11 键全部为 2048×2048；`has_high_resolution_textures=true`、`can_build_meta_human=true`；19:21:33 保存至 **146,662,465 B**，19:21:41 回读通过 | `step4_save_textures.json`、`step4_readback_textures.json`、`polls/textures_004.json` |
| UE Optimized / Low 组装 | **失败（未落盘）**：19:22:14 发起 `build_meta_human`；19:27:35 编辑器报 `Ran out of memory allocating 1073741824 (1024.0 MiB)`、`页面文件太小，无法完成操作`；19:28:40 致命错误，19:28:44 请求退出；MCP 连接于 19:28:46 断开 | `mcp_logs/step5_build_20261222_192214_error.json`、`incident_build_oom.json`、`ThreeBody.log` |
| 组装产物/蓝图/骨骼路径 | **不存在**：`Content/Chaoge/Cast/MH_Wenwang_Optimized/` 与 `/Game/Chaoge/Cast/MH_Wenwang_Optimized` 均未创建；无 `BP_Wenwang_UE_Optimized_Low`、网格/DNA/骨架落盘 | 磁盘检查、`baseline_diff_final.json` |
| 现有资产保护 | 基线核对 **通过**：Content 仅新增候选 1 个允许文件，其余 759 个逐字节未变；Bo 候选（146,489,824 B，`7b007892…`）与 Bo Optimized 未改；Source/Config/uproject/Tools/OpenEditor.ps1/Stage/Characters/WenwangCast 未改；无 `/Game/MetaHumans` | `baseline_diff_final.json`（`ok=true`） |
| 编辑器现状 | 官方 status 在 19:29:26、19:29:49 等多次返回 MCP 拒连；日志显示引擎自行退出。**本任务未重启/关闭/终止编辑器或启动任何窗口/PIE** | `status_after_build_crash.txt`、日志 |

## 2. 预设与本地候选

- 源预设（引擎只读，未改）：`Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Presets/Walter.uasset`
  - 9,999,940 B，SHA-256 `6d7ff0dbb85233284ed1981e88c956b048f820e3a0d5c37e36f011897cabfbb4`（与 `Stage/Characters/WenwangCast/Selection/build_choice.json` 登记一致）。
  - 官方年长男性预设，明显皱纹/风霜、灰白须发；默认 Groom 为 `WI_Hair_S_BobLayered` 中长灰发 + `WI_Goatee_L_Wavy` + `WI_Goatee_S_SoulpatchStrip` + `WI_Mustache_L_Wavy`。
- 本地复制（官方 `AssetTools.duplicate_asset`，不打开编辑器窗口/不恢复预览）：
  - UE 路径：`/Game/Chaoge/Cast/MHC_Wenwang_Candidate`
  - 磁盘：`Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset`
  - 初建：9,987,844 B，SHA-256 `675bc65dd97ab11b2277dfd198753784a2a955e8c1b11b307addb672fe8277d3`（19:12:52）
  - 初检：`has_face_dna_blendshapes=false`、`has_high_resolution_textures=false`；`desired_texture_sources_resolutions` 8 项均为 `<RequestTextureResolution.RES2K: 2048>`。
- 低风险适配说明：**未对 Walter 的原生面容/须发做未经验证的改造**（未替换为 Aoi 脸或削改身份；未改引擎预设/配置）。这样保证官方绑定与源纹理严格来自同一个 Walter 预设。 Walter 为非东亚年长脸、体型偏瘦，服饰由后续专用 Wardrobe/贴合调参解决；如后续要用官方自带发髻/面容选项微调，应作为独立步骤先备份候选并另行验证，不在本次已完成资产上冒险叠加。

## 3. 官方绑定（JointsAndBlendShapes）

- 提交脚本：`Saved/WenwangMHC/ue_step2_request_rig.py`（通过 `run_ue.py` 官方 MCP 执行）
- 2026-12-22 19:13:58：
  - `MetaHumanCharacterAutoRiggingRequestParams`：`rig_type=MetaHumanRigType.JOINTS_AND_BLEND_SHAPES`、`report_progress=True`、`blocking=False`。
  - 先以官方 `try_add_object_to_edit` 注册候选（不打开任何资产编辑器页签、不 spawn 预览 actor），随后只调用一次 `request_auto_rigging`。
  - 日志 19:13:58 `Requesting Auto-Rigging for MHC_Wenwang_Candidate. Rig Type: Joints and Blend Shapes. Report Progress: true. Blocking: false`。
- 登录：现有登录有效，插件自动完成鉴权（日志 19:14:15 `LogMetaHumanAuth: Display: User name is <已省略>`、`rig_log_events` 出现 `mh_auth_login_success`）；**未读取凭据/令牌、未代接受条款、未触发手工登录**。
- 非阻塞轮询（15 s 间隔只读 `has_face_dna_blendshapes`/`has_high_resolution_textures`/`can_build_meta_human`，无并发请求）：
  - 日志 19:17:19 `自动绑定在57.001秒内完成`（提示：插件日志秒数与轮询观测墙钟不同；实际提交 19:13:58 → 轮询在 19:17:20 观测到 `has_face_dna_blendshapes=true`，总约 3 分 22 秒）。
- 检测成功立即保存（`ue_step3_save_rig.py`，19:18:05）：
  - `save_loaded_asset=true`、`save_asset=true`
  - 文件大小 `9,987,844 → 48,952,944 B`
  - SHA-256 `675bc65d… → 85e7457deb7a6ea3f8caa465ee4cde7ece0e6f6dc7925fcffe16d2df491ceb48`
  - 独立只读回读（`ue_step3_readback_rig.py`）：`has_face_dna_blendshapes=true`、`has_high_resolution_textures=false`、`can_build_meta_human=false`（缺纹理，符合预期）。

## 4. 面部与身体 2K 源纹理

- 2026-12-22 19:20:19 提交唯一一次 `request_texture_sources`（`ue_step4_request_textures.py`）：
  - `report_progress=True`、`blocking=False`。
  - 8 项期望源分辨率全部为 2K：`face_albedo/face_normal/face_cavity/face_animated_maps/body_albedo/body_normal/body_cavity/body_masks = RequestTextureResolution.RES2K (2048)`。
  - 日志 19:20:20：`Face: Albedo 2k, Normal 2k, Cavity 2k, Anim. Maps: 2k / Body: Albedo 2k, Normal 2k, Cavity 2k, Masks: 2k`。
- 完成日志：19:21:02 身体源纹理下载完成（官方打印 28.517 s）、19:21:14 面部源纹理下载完成（官方打印 42.012 s）。
- 轮询核验（19:21:29，`polls/textures_004.json` / `ue_check_textures.py`）：
  - `has_face_dna_blendshapes=true`、`has_high_resolution_textures=true`、`can_build_meta_human=true`。
  - 面部 9 键（信息图 9 键齐）：
    - `BASECOLOR`、`BASECOLOR_ANIMATED_CM1`、`BASECOLOR_ANIMATED_CM2`、`BASECOLOR_ANIMATED_CM3`、`NORMAL`、`NORMAL_ANIMATED_WM1`、`NORMAL_ANIMATED_WM2`、`NORMAL_ANIMATED_WM3`、`CAVITY`
    - 实际纹理对象尺寸全部为 **2048×2048**。
  - 身体 11 键（信息图 11 键齐）：
    - `BODY_BASECOLOR`、`BODY_NORMAL`、`BODY_CAVITY`、`BODY_UNDERWEAR_BASECOLOR`、`BODY_UNDERWEAR_NORMAL`、`BODY_UNDERWEAR_MASK`、`CHEST_BASECOLOR`、`CHEST_NORMAL`、`CHEST_CAVITY`、`CHEST_UNDERWEAR_BASECOLOR`、`CHEST_UNDERWEAR_NORMAL`
    - 实际纹理对象尺寸全部为 **2048×2048**。
- 保存与回读（`ue_step4_save_textures.py` / `ue_step4_readback_textures.py`）：
  - 19:21:33 保存：`save_loaded_asset=true`、`save_asset=true`；`48,952,944 → 146,662,465 B`。
  - SHA-256：`85e7457d… → b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09`。
  - 19:21:41 独立回读：`has_face_dna_blendshapes=true`、`has_high_resolution_textures=true`、`can_build_meta_human=true`、面部 9 键/身体 11 键无缺失。
- 崩溃后磁盘复核：`Content/Chaoge/Cast/MHC_Wenwang_Candidate.uasset` 仍为 **146,662,465 B**、SHA-256 `b0309cc2347bdecb3e658c03d19be56fa00426eabbe10478faffd368305c3d09`。这是本任务已完整落盘的有效阶段成果。

## 5. UE Optimized / Low 组装尝试与 OOM 事故

- 19:22:14 调用 `ue_step5_build.py` → `MetaHumanCharacterEditorSubsystem.build_meta_human`，参数：
  - `pipeline_type=OPTIMIZED`、`pipeline_quality=LOW`、`animation_system_name="AnimBP"`
  - `absolute_build_path=/Game/Chaoge/Cast/MH_Wenwang_Optimized`
  - `name_override=Wenwang_UE_Optimized_Low`
  - `common_folder_path=/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common`
  - `enable_wardrobe_item_validation=True`
- 构建前守卫通过（候选已绑定且 2K 纹理齐全、目标目录在磁盘与 AssetRegistry 中均不存在）。
- 19:27:35 日志出现致命内存不足：
  - `LogMemory: Warning: Freeing 33554432 bytes (32.0 MiB) from backup pool to handle out of memory.`
  - `Ran out of memory allocating 1073741824 (1024.0 MiB) bytes with alignment 1. Last error msg: 页面文件太小，无法完成操作。`
  - 19:28:40 `Critical error` / `Crash in runnable thread Background Worker #9`；19:28:44 `FPlatformMisc::RequestExit(1)`、`Engine exit requested`。
  - 19:28:46 本机 MCP 调用因连接被重置报 `WinError 10054`；此后 `Tools/ResidentReview/status.py --expected-pid 11876 --json` 多次返回 MCP 连接被拒绝（`WinError 10061`）。
- 结果：
  - 没有 `Saved/WenwangMHC/step5_build.json`（进程在函数返回前终止；`mcp_logs/step5_build_20261222_192214_error.json` 记录调用异常）。
  - 没有 `Content/Chaoge/Cast/MH_Wenwang_Optimized/`、没有 `Content/MetaHumans/`。
  - 因此 **没有产出可引用的 `BP_Wenwang_UE_Optimized_Low`、`SKM_MHC_Wenwang_Candidate_BodyMesh/FaceMesh`、DNA、骨架或 Groom 组装资产路径**，也没有完成蓝图状态/骨骼/依赖的组装后只读核验。
  - 候选资产（已保存的绑定+2K 纹理）未被覆盖；基线全量 SHA-256 复核 `baseline_diff_final.json` 显示 `ok=true`、Content 仅新增该候选、Bo 及所有其他原文件未变。
- 约束遵守：编辑器由引擎自身因 OOM 退出；**本任务没有重启、终止、关闭任何进程或新开窗口/PIE/独立游戏**，没有尝试重发任何云请求、没有修改 `Source/`、`Config/`、`ThreeBody.uproject`、`Tools/OpenEditor.ps1`、`Stage/Characters/WenwangCast`，没有 git 提交/清理，没有读取凭据或上传项目/小说/照片/其他角色。无预览截图（按要求未保留角色预览）。

## 6. 残留风险与下一步

1. **先解决宿主机内存条件（需用户/管理员处理，不在本任务范围）**：构建时可用物理内存/页面文件不足（32 GB 内存、4 GB 显存环境，报错明确为页面文件太小）。请在编辑器未运行时释放内存/关闭其他占用程序或由管理员扩大 Windows 页面文件，再手动重新打开常驻编辑器；本任务不代做系统变更或重启。打开后先用只读状态确认新 PID/项目并重新确认候选 flags。
2. **切勿重复绑定/纹理请求**：`MHC_Wenwang_Candidate` 磁盘上已是“JointsAndBlendShapes + 2K 源纹理”完成态；恢复编辑器后先只读加载确认 `has_face_dna_blendshapes=true`、`has_high_resolution_textures=true`、`can_build_meta_human=true`。若成立，只需运行本地 `ue_step5_build.py`（在 `Saved/WenwangMHC`；需按当时真实编辑器 PID 调整 `run_ue.py` 的 `--expected-pid`，当前脚本按 PID 11876 写死），成功后再依次 `ue_step6_save_built.py` → `ue_step7_verify_asset.py` → `ue_step8_release_editing.py`。`ue_step2/ue_step4` 均有重复提交守卫，不要删除这些记录重试。
3. **后续成功时的预期路径**（当前均不存在，供恢复后核对）：
   - 蓝图：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Wenwang_UE_Optimized_Low/BP_Wenwang_UE_Optimized_Low`
   - 身体网格：`.../Wenwang_UE_Optimized_Low/Body/SKM_MHC_Wenwang_Candidate_BodyMesh`
   - 面部网格：`.../Wenwang_UE_Optimized_Low/Face/SKM_MHC_Wenwang_Candidate_FaceMesh`
   - 服装：`.../Wenwang_UE_Optimized_Low/Clothing/MHC_Wenwang_Candidate_Outfits`
   - 共享依赖：`/Game/Chaoge/Cast/MH_Wenwang_Optimized/Common/...`
4. **主体贴合需注意项**（尚未有组装后实机验证，以下是设计/后续验证要点）：
   - Walter 是官方年长男性预设：皱纹风霜、灰白胡须较贴合“年长/须发”方向，但族裔为非东亚脸；如果必须更贴近东亚审美，需另行授权官方本地面容/发髻选项微调并备份候选，禁止换用另一个角色同脸。
   - 体型偏瘦，现有 Wardrobe 为既有壮实体型数据，肩/胸/袖/腰贴合风险高；组装后需实机检查皮肤穿出，必要时调 `WardrobeShellOffsetCm`（先 0.7–1.2 范围目检）。默认中长灰发/山羊胡可能需评估与古风发髻/服饰搭配。
   - 默认未开启任何角色预览/未做截图；4 GB 显存下不打开 MetaHuman 角色编辑器/蓝图预览，避免再次因高质量预览/4K 辅助纹理造成显存或内存压力。
   - 专用 Wardrobe（`/Game/Chaoge/WenwangCast/Wardrobe`）及 C++ 运行期补丁合并不是本任务范围，均未执行；需后续调度单独完成并按 Stage 清单实机验收。
5. **回滚**：本任务真实改动仅新增候选资产（组装目录未产生）。预备回滚脚本 `Saved/WenwangMHC/rollback.py`（默认 dry-run，仅删除允许的候选/组装新路径，拒绝触碰基线与 Bo；沙盒演练 `rollback_drill.json` 通过）。未对真实工程执行回滚；如未来需移除候选，建议在用户明确确认且编辑器停止时运行，不触碰 Bo/其他资产。

## 7. 证据与脚本索引（全部位于 `Saved/WenwangMHC/`）

- 基线与完整性：`baseline_manifest_initial.json`、`baseline_manifest.json`（接棒前）、`baseline_diff_final.json`、`status_initial.json`、`readiness.log`、`status_after_build_crash.txt`。
- 复制/绑定：`step1_duplicate_preset.json`、`step2_request_rig.json`、`step3_save_rig.json`、`step3_readback_rig.json`、`check_rig_latest.json`、`polls/rig_*.json`、`rig_phase_state.json`。
- 纹理：`step4_request_textures.json`、`step4_save_textures.json`、`step4_readback_textures.json`、`check_textures_latest.json`、`polls/textures_*.json`、`texture_phase_state.json`。
- 组装事故：`mcp_logs/step5_build_20261222_192214_error.json`、`incident_build_oom.json`、`workflow.log`；`ThreeBody.log`（19:13–19:28）。
- 回滚/工具：`rollback.py`、`rollback_drill.py`、`rollback_drill.json`、`PLAN.md`及 `ue_*.py` / `host_*.py` / `run_ue.py` / `snapshot_baseline.py` / `verify_baseline.py`。
- 只读工具：`Tools/ResidentReview/status.py --expected-pid 11876 --json`（事故后拒连）；全部 UE 调用仅经 `Tools/ResidentReview/resident_mcp.py`，每次连接校验 PID/项目并拒绝 PIE 运行态。

## 8. 时间线摘要

| 时间（本机） | 事件 |
|---|---|
| 19:12:02 | 就绪监测确认 `IDLE_RESCUE_RESULT.md` 落盘（18,196 B）且 PID 11876 PIE 空闲 |
| 19:12:12 | 接棒并生成接棒前全量基线 |
| 19:12:52 | Walter 本地复制为 `MHC_Wenwang_Candidate` 并保存（9,987,844 B） |
| 19:13:58 | 提交唯一一次 `request_auto_rigging(JOINTS_AND_BLEND_SHAPES)`（非阻塞）；19:14:15 自动登录成功 |
| 19:17:19–19:17:20 | 绑定完成日志/轮询检测 `has_face_dna_blendshapes=true` |
| 19:18:05 | 绑定保存并回读通过（48,952,944 B，`85e7457d…`） |
| 19:20:19–19:20:20 | 提交唯一一次 2K 源纹理请求（非阻塞） |
| 19:21:02 / 19:21:14 | 身体 / 面部源纹理下载完成日志 |
| 19:21:29–19:21:41 | 核验 9+11 键 2048×2048、保存至 146,662,465 B、独立回读通过（`b0309cc2…`） |
| 19:22:14 | 开始 `build_meta_human`（OPTIMIZED + LOW） |
| 19:27:35 | 构建中发生 OOM（分配 1 GiB 失败、页面文件太小） |
| 19:28:40–19:28:46 | 引擎致命错误并请求退出；MCP 连接断开（无 step5 结果、无组装落盘） |
| 19:29:49 起 | `status.py` 官方通道拒连；停止任何 UE 操作，仅做离线基线/哈希终检并写本报告 |
