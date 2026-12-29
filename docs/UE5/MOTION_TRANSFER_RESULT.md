# MotionTransfer 常驻 UE5.9 干净源 IK 重定向结果

- 结论：**PASS**（20 条独立 `AnimSequence` 产出，全部通过真实骨架/曲线/root/独立加载与离线依赖校验；0 失败、0 临时源残留）。
- 执行环境：唯一常驻 `UnrealEditor` **PID 11876**，UE **5.9.0-61469031**；全程未重启/关闭编辑器、未启动新 UE/游戏窗口、未进入 PIE、未用 Live Coding、未改 C++/Config/Source/Tools/.uproject、未启用/重开插件、未触碰 git 清理/提交、未打开 Stage/Fab/MotionSample 工程。
- 本阶段仅新增动作资产与文档：Content 下新增 **36** 个本项文件（15 个支撑资产 + 1 个本项 Retargeter + 20 个输出动画）；**原有 702 个 Content 文件全部 SHA-256 逐字节未变**；20 条临时源副本已用官方 `delete_asset` 清理。
- 现有运行时链 `ABP_Guard → RTG_Guard → SK_Guard` 未改动、未切换现用 6 槽配置 `Content/Data/threebody-hero-next.json`；供后续 GaitStudio/玩法会话接入。

## 1. 安全审查、发现与处置

| 项目 | 结果 |
|---|---|
| 写前状态 | PIE=false，dirty Content=[]，dirty Map=[]，目标目录/文档均不存在；PID 11876 响应正常 |
| 备份/回退 | `Saved/MotionTransfer/Backups/20261222-162718_clean_retarget/`：写前 702 文件全量哈希、受保护资产哈希、计划新增/回退清单；**副本回退演练 PASS**（37 项删除、2 哨兵保留、篡改哈希拒绝删除） |
| 工具风险 1 | 离线脚本硬编码 `unreal.AnimationBlueprintLibrary`，当前编辑器未暴露；已在 Saved 独立运行器中改用官方 `unreal.AnimationLibrary` 同名方法（帧数/通知清理/root 轨道/root motion/root track），未改 Stage 原工具 |
| 工具风险 2 | 离线脚本期望通知轨道列表为空，但 UE5.9 源码 `RemoveAllAnimationNotifyTracks` 按设计保留 1 条默认空轨道（`SetNum(1)`）；实际输出 `notify_events=[]`、无 notify 蓝图依赖，按官方语义验证通过 |
| 工具风险 3 | 离线 `run_apply` 会创建临时 Blueprint 通知存根（Foley），且混合 Tier B PoseSearch 预检；按用户要求**未创建任何存根、未加载缺失依赖的 Tier B/Foley 源**，改用纯干净 Tier A 源 |
| 源筛选 | MotionTransfer 清单 42 条仅选 17 条（A 类且 notify/PoseSearch/PSD/extra script 全空），排除 25 条（8 条 A 类 Foley + 17 条 Tier B）；GaitStudio 额外 10 条全排除（6 条 A 类 Foley + 4 条 Tier B PoseSearch/PSD）；另从只读缓存补入 3 条同标准干净 Relaxed Run FL/FR/BL/BR 对称片段（FR/BL/BR） |
| 曲线修复 | 官方重定向省略了 2 条手势片段中恒为 0 的 `lookatpoi_torso_limit_v_neg`；已用官方 `AnimationLibrary.add_curve` + `add_float_curve_keys` 从源逐帧采样补回（325/218 keys），复核曲线集合与源完全一致 |
| 保全校验 | 702/702 原有 Content 文件哈希一致；新增文件集合严格等于计划 36 项；20 条临时源文件全部清零；受保护关键资产哈希未变 |

## 2. Retargeter 与执行批次

- 源：`/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin`（骨架 `SK_UEFN_Mannequin`，IK Rig `IK_UEFN_Mannequin`，官方 GASP 5.9 真动捕）
- 目标：`SKM_Manny_Simple` / 骨架 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin`（161 骨骼），IK Rig `IK_SKM_Manny_Simple`
- 本项 Retargeter：`/Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny`（复制官方模板 `RTG_UEFN_to_UE5_Mannequin` 并重定向到项目 IK Rig；`validate_retargeter` `is_ready=true`、`ops_that_cannot_run=[]`、28 链映射）
- 批次（每批少量，官方 `IKRetargetBatchOperation.run_batch_retarget_with_results`，`overwrite_existing_files=False`）：

| 批次 | 片段数 | 结果 |
|---|---:|---|
| `pilot_core_01_idle_walk` | 2 | 全部 retargeted + verify PASS |
| `pilot_core_02_sprint_runfl` | 2 | 全部 retargeted + verify PASS |
| `batch_03_crouch_idle_fall_avoid` | 4 | 全部 retargeted + verify PASS |
| `batch_04_gestures_bench` | 4 | 全部 retargeted + verify PASS |
| `batch_05_vault_shove_slide` | 4 | 全部 retargeted + verify PASS |
| `batch_06_slideout_run_sym` | 4 | 全部 retargeted + verify PASS |

## 3. 实测产出与运动/足部/根位移数据

- 长度/帧数来自输出资产回读；`根漂移` 为输出姿态根骨骼最大 XY 漂移（全部 0.0cm）；`前置根位移/均速` 为清理 root 轨道前采集的源根轨迹（用于速度/方向校准；输出均无 root motion）。
- 足部接触：`curve:contact_*` 为源真实曲线；`height_threshold_2.5cm` 为 LookAtPOI 源无 contact 曲线时的官方高度阈值回退（完整逐帧足高/标志在逐片段报告中）。

### 3.1 移动/步态/跳跃/蹲行核心

| 输出资产 | 语义角色 | 长度(s)/帧 | 前置根位移(cm) / 均速(cm/s) | 方向 | 骨盆均高(cm) | 足接触 L/R | 输出根漂移(cm) | 源曲线 |
|---|---|---:|---|---|---:|---|---:|---|
| `MT_LookAtPOI_test_relaxed_idle_loop` | idle | 11.667 / 350 | 0.00 / 0.00 | 原地 | 90.39 | 100.0% / 100.0% (height_threshold_2.5cm) | 0.00 | disablefaceoverride, face__r_eye_v, face__r_eye_h, face__l_eye_v, face__l_eye_h |
| `MT_LookAtPOI_test_walk_loop` | walk_f | 4.100 / 123 | 698.86 / 170.45 | 前(+Y) | 87.99 | 11.3% / 8.1% (height_threshold_2.5cm) | 0.00 | face__r_eye_v, face__r_eye_h, face__l_eye_v, face__l_eye_h, DisableFaceOverride |
| `MT_LookAtPOI_test_sprint_loop` | run_f_fallback, sprint_f_fallback | 2.000 / 60 | 1446.27 / 723.14 | 前(+Y) | 87.62 | 3.3% / 6.6% (height_threshold_2.5cm) | 0.00 | face__r_eye_v, face__r_eye_h, face__l_eye_v, face__l_eye_h, DisableFaceOverride |
| `MT_M_Relaxed_Run_Loop_FL` | run_fl, run_f_diagonal_fallback | 2.900 / 87 | 1123.44 / 387.39 | 左前 FL | 93.29 | 22.7% / 23.9% (curve:contact_l/r) | 0.00 | contact_l, contact_r |
| `MT_M_Relaxed_Run_Loop_FR` | run_fr | 2.900 / 87 | 1123.44 / 387.39 | 右前 FR | 93.45 | 22.7% / 23.9% (curve:contact_l/r) | 0.00 | contact_l, contact_r |
| `MT_M_Relaxed_Run_Loop_BL` | run_bl | 2.600 / 78 | 1007.22 / 387.39 | 左后 BL | 90.15 | 20.2% / 26.6% (curve:contact_l/r) | 0.00 | contact_l, contact_r |
| `MT_M_Relaxed_Run_Loop_BR` | run_br | 2.600 / 78 | 1007.22 / 387.39 | 右后 BR | 88.65 | 20.2% / 26.6% (curve:contact_l/r) | 0.00 | contact_l, contact_r |
| `MT_LookAtPOI_test_crouch_loop` | crouch_walk_forward_clean | 3.700 / 111 | 860.03 / 232.44 | 前(+Y) | 69.42 | 11.6% / 7.1% (height_threshold_2.5cm) | 0.00 | face__r_eye_v, face__r_eye_h, face__l_eye_v, face__l_eye_h, DisableFaceOverride |
| `MT_M_Neutral_Stand_Idle_Break_v01` | idle_variation | 4.733 / 142 | 0.00 / 0.00 | 原地 | 89.89 | 100.0% / 100.0% (curve:contact_l/r) | 0.00 | contact_l, contact_r, movedata_speed |
| `MT_M_Relaxed_Jump_Loop_Fall` | fall | 3.333 / 100 | 0.00 / 0.00 | 原地 | 96.62 | 2.0% / 1.0% (height_threshold_2.5cm) | 0.00 | （无曲线） |
| `MT_M_Neutral_avoid_idle_move_0_6m_F_Rfoot` | avoid_step_start | 2.833 / 85 | 61.98 / 21.88 | 前(+Y) | 88.98 | 89.5% / 81.4% (curve:contact_l/r) | 0.00 | contact_l, contact_r |

### 3.2 互动/手势/滑铲/受击/翻越

| 输出资产 | 语义角色 | 长度(s)/帧 | 前置根位移(cm) / 均速(cm/s) | 骨盆均高(cm) | 足接触 L/R | 输出根漂移(cm) | 源曲线(数量) |
|---|---|---:|---|---:|---|---:|---|
| `MT_LookAtPOI_test_relaxed_gesture_agree_v2` | interaction_gesture_agree | 10.800 / 324 | 0.00 / 0.00 | 90.60 | 100.0% / 100.0% | 0.00 | 29 |
| `MT_LookAtPOI_test_relaxed_gesture_come_on_in` | interaction_gesture_come_on | 5.800 / 174 | 0.00 / 0.00 | 90.75 | 93.1% / 53.1% | 0.00 | 22 |
| `MT_LookAtPOI_test_relaxed_gesture_disagree_v2` | interaction_gesture_disagree | 7.233 / 217 | 0.00 / 0.00 | 90.54 | 63.3% / 39.9% | 0.00 | 24 |
| `MT_M_interaction_bench_idle_loop` | interaction_bench_idle | 25.000 / 750 | 0.00 / 0.00 | 50.86 | 0.0% / 0.0% | 0.00 | 2 |
| `MT_M_Relaxed_Traversal_Vault_1_0_stand_F_Lfoot` | traversal_vault | 2.567 / 77 | 771.34 / 300.52 | 80.48 | 5.1% / 3.9% | 0.00 | 0 |
| `MT_M_relaxed_ragdoll_shove_stand_F_A` | reaction_shove | 3.333 / 100 | 0.00 / 0.00 | 89.17 | 78.2% / 88.1% | 0.00 | 2 |
| `MT_M_Neutral_Slide_FootOut_Into_Lfoot` | slide_into | 6.067 / 182 | 2859.83 / 471.40 | 34.49 | 2.2% / 1.6% | 0.00 | 2 |
| `MT_M_Neutral_Slide_FootOut_Loop` | slide_loop | 10.000 / 300 | 4648.73 / 464.87 | 28.32 | 0.0% / 0.0% | 0.00 | 2 |
| `MT_M_Neutral_Slide_FootOut_Out_Idle_Stand` | slide_out_to_stand | 6.000 / 180 | 232.44 / 38.74 | 84.06 | 91.7% / 86.2% | 0.00 | 2 |

> 完整逐帧数据（270–360 采样点/片段的 `t/frame/bones(root,pelvis,foot_l,foot_r,ball_l,ball_r)/curves`、接触区间、滑移速度、循环接缝）见 `Saved/MotionTransfer/Reports/mt_clean_v3_20261222/<clip_id>.json` 与 `motion_summary.json`；机器可读全量映射见 `docs/UE5/MOTION_TRANSFER_ASSETS.json`。

### 3.3 关键发现：蹲行片段

- `MT_LookAtPOI_test_crouch_loop` 原清单标为 `crouch_idle`，但实测源根位移 **+Y 860.03cm / 3.7s（232.44 cm/s）**、骨盆均高 **69.42cm**（对比站立 idle 90.39cm，下降约 **20.97cm**）、左右脚接触区间呈周期步态（L: 0–0.033, 0.867–0.933, 1.8–1.867, 2.733–2.767, 3.633–3.7s；R: 0.4–0.5, 1.367–1.4, 3.2–3.233s），方向与 forward walk/sprint 一致（+Y）。因此它是**干净 Tier-A 前向蹲行循环**，已作为 `crouch_walk` 的清洁候选记录；**不可当作静止蹲待机**。

## 4. 验证结论

- **真实骨架**：20/20 输出为 `AnimSequence`，骨架 `SK_Mannequin`（161 骨骼，含 root/pelvis/foot_l/foot_r/ball_l/ball_r/hand_l/hand_r），`RetargetSourceAsset = SKM_Manny_Simple`；uasset 解析 `imports_skeleton=['SK_Mannequin']`，无 UEFN 网格/骨架依赖。
- **动作曲线**：20/20 输出曲线集合与官方源实际曲线完全一致（含补回的 2 条零值 LookAtPOI 曲线）；`contact_l/contact_r/movedata_speed` 等原有曲线保留；LookAtPOI 源本身无 contact 曲线，报告明确使用 `height_threshold_2.5cm` 并保留逐帧足高/标志。
- **去 root 漂移**：20/20 `root` 骨骼轨道已移除；`is_root_motion_enabled=false`、`is_root_motion_lock_forced=true`、`RootMotionRootLock.ZERO`；姿态采样根 XY/Z 漂移均 **0.0cm**；前置根轨迹完整保留在报告 `postprocess.pre_root_motion`。
- **去 notify/无坏引用**：20/20 `notify_events=[]`、无 notify 蓝图/PoseSearch/PSD/Foley 引用（仅保留 UE5.9 官方 1 条默认空轨道）；uasset `/Game` 依赖仅为 `SK_Mannequin` 与保留的 `SandboxAnimCurveCompressionSettings`，全部存在且可解析。
- **独立加载**：清理临时源后，官方 MCP 分批 5×4 条重新加载 20/20 成功，pose 有效、根姿态 `[0,0,0]`；`RTG_UEFN_to_Manny` 加载成功并指向正确源/目标 IK Rig（28 链）。
- **编辑器状态**：结束时同一 PID **11876** 存活响应，PIE=false，dirty Content=[]，dirty Map=[]，世界 `/Engine/Maps/Entry`；无崩溃/导入失败/缺包日志。
- **报告路径**：`Saved/MotionTransfer/Reports/mt_clean_v3_20261222/{source_inspection,final_load_verification,offline_verification,motion_summary,temp_source_cleanup_mcp,raw_motion_evidence}.json`；逐片段 `<clip_id>.json` / `<clip_id>.verify.json`。（`raw_motion_evidence.json` 聚合保留 20 条清理 root 前的原始根轨迹采样、足部相位/接触标志与骨盆/根位移摘要。

## 5. GaitStudio 对齐（本阶段不应用，仅产出资产与映射）

已读取 `Stage/Animation/GaitStudio/Docs/GaitStudio.md`、`Selection/gait_extra_selection.json`、`gait_asset_map.json`；**未修改 Stage、未生成 GaitStudio ABP/BlendSpace、未切换当前动作**。基于本批实际干净输出，后续接入映射如下：

| GaitStudio 角色 | 本批实际可用清洁输出 | 状态/说明 |
|---|---|---|
| `idle` | `MT_LookAtPOI_test_relaxed_idle_loop` | available_clean_fallback：GaitStudio role map priority-1 Tier-A fallback is available; priority-0 M_Relaxed_Stand_Idle_Loop (Tier B, /Script/PoseSearch import) not attempted. |
| `walk_f` | `MT_LookAtPOI_test_walk_loop` | available_clean_fallback：Forward walk loop 4.1s, pre-root +Y 698.86cm / 170.45 cm/s. |
| `walk_fl` | — | missing_clean：M_Relaxed_Walk_Loop_FL (Tier A) references Foley notify blueprints; excluded (no stubs). GaitStudio fallback_role walk_f is available. |
| `walk_fr` | — | missing_clean：M_Relaxed_Walk_Loop_FR (Tier A) references Foley notify blueprints; excluded. GaitStudio fallback_role walk_f is available. |
| `walk_bl` | — | missing_clean：GaitStudio extra M_Neutral_Walk_Loop_BL is Tier A with Foley notify refs; excluded. Fallback walk_f available. |
| `walk_br` | — | missing_clean：GaitStudio extra M_Neutral_Walk_Loop_BR is Tier A with Foley notify refs; excluded. Fallback walk_f available. |
| `run_f` | `MT_LookAtPOI_test_sprint_loop` | available_clean_fallback：No pure-forward clean Tier-A jog loop exists in staged/extra selection (M_Relaxed_Run_Loop_F and M_Neutral_Run_Loop_F are Tier B PoseSearch/Foley). LookAtPOI_test_sprint_loop is GaitStudio role-map Tier-A fallback (forward +Y, 723.14 cm/s; use RateScale clamp); M_Relaxed_Run_Loop_FL is a clean 45-degree forward-left run loop (387.39 cm/s), not pure forward. |
| `run_fl` | `MT_M_Relaxed_Run_Loop_FL` | available_clean：45-degree forward-left run loop, 387.39 cm/s, contact_l/r curves preserved. |
| `run_fr` | `MT_M_Relaxed_Run_Loop_FR` | available_clean_override_name：Clean Relaxed Run Loop FR added from read-only GASP cache (symmetric to FL, 387.39 cm/s, contact_l/r). GaitStudio map expects MT_M_Neutral_Run_Loop_FR (Tier A Foley, excluded); next session should override map candidate to MT_M_Relaxed_Run_Loop_FR. |
| `run_bl` | `MT_M_Relaxed_Run_Loop_BL` | available_clean_override_name：Clean back-left run loop added from cache, 387.39 cm/s; override GaitStudio candidate from Foley-dependent Neutral name. |
| `run_br` | `MT_M_Relaxed_Run_Loop_BR` | available_clean_override_name：Clean back-right run loop added from cache, 387.39 cm/s; override GaitStudio candidate from Foley-dependent Neutral name. |
| `sprint_f` | `MT_LookAtPOI_test_sprint_loop` | available_clean_fallback：Forward sprint loop 2.0s, 723.14 cm/s, clean Tier A. |
| `sprint_fl` | — | missing_clean：M_Neutral_Sprint_Loop_FL (Tier A) references Foley notify blueprints; excluded. Fallback sprint_f available. |
| `sprint_fr` | — | missing_clean：GaitStudio extra M_Neutral_Sprint_Loop_FR Tier A Foley refs excluded; fallback sprint_f available. |
| `fall` | `MT_M_Relaxed_Jump_Loop_Fall` | available_clean：Clean in-place fall loop 3.33s; feet off ground (pelvis avg 96.62cm). |
| `crouch_idle` | — | missing_clean：Manifest assigned LookAtPOI_test_crouch_loop role=crouch_idle, but objective data proves it MOVES forward (+Y 860.03cm/3.7s, 232.44 cm/s, pelvis 69.42cm). It is mapped to crouch_walk, NOT crouch idle. No clean stationary crouch idle in selected/cache clean set; Tier B/dirty crouch sources excluded. |
| `crouch_walk` | `MT_LookAtPOI_test_crouch_loop` | available_clean_override_name：Clean forward crouch-walk loop discovered in clean Tier-A LookAtPOI_test_crouch_loop: 3.7s, +Y 860.03cm (232.44 cm/s), pelvis avg 69.42cm (crouch drop ~21cm vs standing 90.39cm), periodic foot contacts. GaitStudio map must point crouch_walk to MT_LookAtPOI_test_crouch_loop in next session instead of Foley/PoseSearch-dependent M_Neutral_Crouch_Loop_* candidates. |
| `jump_start` | — | missing_clean：M_Relaxed_Jump_F_Start_Stand_Lfoot is Tier B /Script/PoseSearch-only; excluded due plugin not loaded/import risk. GaitStudio intentionally keeps native ABP Jump anyway. |
| `land` | — | missing_clean：M_Relaxed_Jump_F_Land_Stand_Light_Lfoot is Tier B /Script/PoseSearch-only; excluded. GaitStudio keeps native ABP Land. |

- **正向循环满足情况**：`idle`=`MT_LookAtPOI_test_relaxed_idle_loop`；`walk_f`=`MT_LookAtPOI_test_walk_loop`（170.45 cm/s）；`run_f` 清洁回退=`MT_LookAtPOI_test_sprint_loop`（723.14 cm/s，GaitStudio 需按 clamp 限速）；`sprint_f`=`MT_LookAtPOI_test_sprint_loop`；**前向蹲行 `crouch_walk`=`MT_LookAtPOI_test_crouch_loop`（232.44 cm/s，骨盆下降约 21cm）**。
- **左右对称**：run 四向对角 **FL/FR/BL/BR 全部为干净 Relaxed Run Loop（387.39 cm/s）**；注意 GaitStudio 资产映射当前写的是 `MT_M_Neutral_Run_Loop_{FR,BL,BR}`（对应源为 Tier-A Foley 依赖，已排除），**下一会话需把角色候选改写为本批实际资产 `MT_M_Relaxed_Run_Loop_{FR,BL,BR}`**（见 JSON `next_session_override_candidates`）。walk/sprint 斜向无干净源，配置将回退到 `walk_f`/`sprint_f`（均可用）。
- **缺口（未用存根/PoseSearch 冒险补齐）**：walk 四斜向、sprint 两斜向、`crouch_idle` 静止蹲待机、`jump_start`/`land`（Tier B PoseSearch-only）、转身/起停及过渡片段。GaitStudio 的 Jump/Land 原设计保留 ABP 原生 0.67/0.87s 状态，不受影响；蹲行需把 `crouch_walk` 指向 `MT_LookAtPOI_test_crouch_loop`，而静止蹲待机仍需后续有干净源或经批准窗口处理。
- **额外可用干净片段**：`MT_M_Neutral_Stand_Idle_Break_v01`（待机变化）、`MT_M_Neutral_avoid_idle_move_0_6m_F_Rfoot`（idle 前向小步/起步参考）、3 个手势（agree/come_on_in/disagree）、长椅互动 idle、翻越、受击 shove、滑铲 3 段，详见 JSON/报告。

## 6. 备份、回退清单与操作路径

- 独立时间戳备份目录：`Saved/MotionTransfer/Backups/20261222-162718_clean_retarget/`
  - `pre_state.json`、`existing_content_manifest.json`（702 文件全量 SHA-256）、`post_state_content_manifest.json`（738 文件全量 SHA-256）、`protected_assets_sha256.json`、`planned_additions.json`、`clean_clip_registry.json`
  - `install_ledger.json`（35 个安装项：15 支撑保留 + 20 临时源已删除及逐项哈希）、`ue_assets_ledger.json`（本项创建的 1 Retargeter + 20 输出及历史失败清理记录）、`preservation_report.json`（702/702 原文件未变、36 新增严格匹配）
  - `rollback_manifest.json`、`final_rollback_manifest.json`（最终自有文件精确清单 + 回退顺序）、`rollback_owned_files.py`（有界哈希校验回退）、`clean_retarget_runner.py`（常驻安全运行器）、`rollback_rehearsal/rollback_rehearsal_report.json`（PASS）

回退步骤（仅在需要撤销本阶段时，由后续窗口在常驻编辑器中逐条执行）：
1. 用官方 `EditorAssetLibrary.delete_asset` 仅删除 `Saved/MotionTransfer/Backups/20261222-162718_clean_retarget/ue_assets_ledger.json` 中 `file_exists=true` 的 `/Game/Guard/MotionTransfer/Anims/MT_*` 与 `/Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny`（绝不删除 pre-existing 项）。
2. 若需彻底卸载支撑资产，必须在步骤 1 全部删除后，再按 `install_ledger.json` 中 15 个 `support` 条目哈希核验后经官方 `delete_asset` 删除；20 个临时源已不存在，无需再清。
3. 删除新增的 2 个文档文件（见 `final_rollback_manifest.json` 的 docs 条目，哈希校验）；**不要删除任何原有 Content 文件**。
4. 重新核对 `existing_content_manifest.json` 与 `protected_assets_sha256.json`，确认 702 个原文件 SHA-256 完全一致。

## 7. 已知限制与后续建议

- 本阶段**未做视觉/PIE 验收**（按用户要求不启动 PIE）；自然度/比例/脚底高度需后续会话在 Selected Viewport PIE 检查。数据层面已提供长度、足接触相位、滑移速度、骨盆高度、前置根位移/速度与根漂移。
- 未修改 `Content/Data/threebody-hero-next.json`，未修改 `ABP_Guard`/`RTG_Guard`/`ABP_Unarmed`，未生成 GaitStudio 资产；下一步请基于 `docs/UE5/MOTION_TRANSFER_ASSETS.json` 的 `gaitstudio.next_session_override_candidates` 应用 GaitStudio（含前向蹲行/ run 对称覆盖）。
- 若后续需要干净的 walk/sprint 斜向、静止蹲待机、起跳/落地、转身/启停片段，建议经用户批准后在可启用 PoseSearch/受控方式下补齐，或筛选更多完全无 Foley/PoseSearch 依赖的官方干净源；本阶段严格未做通知存根、未加载缺依赖 Tier B、未做二进制替换。

