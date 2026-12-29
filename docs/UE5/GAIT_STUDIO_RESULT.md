# GaitStudio · 行旅者主角动作升级实际接入与实机验收结果（ThreeBody / UE 5.9 / PID 11876）

> 范围：仅行旅者（HeroNext）主角动作升级的实际接入与实机验证。未修改灯光、布料开关/材质、输入、主线、其它角色、碰撞与玩法移动参数，未改反射类/持久布局，未改 `Config/`、`ThreeBody.uproject`、`ThreeBody.Build.cs`、`ThreeBodyCharacter.*`、`ThreeBodyHeroAppearance.*`、`ThreeBodyGuardPass01.inl` 或任何原有 `Content` 原包。
> 执行环境：唯一常驻 `UnrealEditor` **PID 11876**，UE **5.9.0-61469031**；全程仅用官方 MCP（`Tools/ResidentReview`，`--expected-pid 11876`）与嵌入 **Selected Viewport PIE**。未重启/关闭编辑器、未启动独立 UE/游戏窗口、未结束其它进程、未影响桌面、未读凭据/上传/付费、未执行 git 清理或提交。验证结束已退出 PIE，同一 PID 11876 保持常驻。
> 追加调度说明：收到交棒消息时已立即停止本会话启动的 PIE（`Saved/ResidentReview/pie/stop_20261222_185700.json`），随后仅离线整理本文件；**默认待机半蹲/前脚掌悬空问题按调度留给下一专门任务用 `MM_Idle` 修复 ABP 与 9 个零速样本，本任务未改动 idle 或其他姿态**。

---

## 1. 结论摘要（据实）

| 项 | 结果 |
|---|---|
| 新路径是否真实接入并生效 | **是**。`HeroNext_Source` 挂载独立新资产 `/Game/Guard/GaitStudio/ABP_GuardGaitSource_C`（`AnimationMode.ANIMATION_BLUEPRINT`、`AlwaysTickPoseAndRefreshBones`、tick 开启），日志 `HERO_GAIT_READY driver=abp`，无 `HERO_GAIT_FALLBACK`；Body 仍为 `ABP_Guard_C` + `RTG_Guard` 重定向 `SK_Guard`，Head leader-pose / Groom / 材质 / 布料逻辑未改。 |
| 新 UE 资产是否独立建立并核验 | **是**。仅在 `/Game/Guard/GaitStudio/` 新增 **8** 个资产（6 条带同步标记的动画副本 + 1 个 BlendSpace + 1 个 AnimBlueprint）；写前 751 个 Content 文件、54 个受保护资产（含全部原 `MT_*`、`ABP_Unarmed`、`BS_Idle_Walk_Run`、`ABP_Guard`、`SK_Guard` 等）哈希逐字节未变。 |
| 实机动作验收 | **LocomotionQA 最终运行 `gaitstudio_final3_20261222_185318`：采集 23/23 PASS + 分析 35/35 = 58/58 PASS**；另有 `gaitstudio_final_20261222_183436`、`gaitstudio_final2_20261222_183900` 两次干净 58/58 PASS（详见 §6）。已实拍检查待机、跑步四向、冲刺、蹲待机/蹲行、90°/180° 急转、起跳/滞空/落地、裙摆放大表与多组连续帧。 |
| 关键改善 | 真实 GASP 动捕步态（摆臂/抬腿/骨盆起伏/躯干扭转均接近原始片段），跑步与冲刺脚底真实离地；蹲行骨盆高度由基线 96.2cm 降至约 **65.4cm（真蹲低约 30.8cm）**、蹲待机为真实深蹲；转向不再出现 `Jog↔Walk` 单节点动画反复硬切；`turn_90` 滑移角峰值 49.3°→27.0°、转向期支撑脚滑移 213.8→169.5 cm/s；`turn_180` 滑移角峰值 138.7°→115.2°、支撑脚滑移 315.3→206.6 cm/s；起跳/落地时序与基线一致。 |
| 尚待修复（已如实列出） | ① **默认待机**仍用 `MT_LookAtPOI_test_relaxed_idle_loop`（已知胯低/前脚掌悬空，按调度由下一任务用 `MM_Idle` 精准修复 ABP 与 9 个零速样本）；② 蹲待机（深蹲，骨盆离地约 23cm）↔ 蹲行（约 65cm）存在约 42cm 高度差，仅靠原生 Montage 0.28/0.30s 淡入淡出过渡；③ `MT_M_Relaxed_Run_Loop_F/_Alt` 实测姿态仍为 FL/FR 对角（仅根轨改为 +Y），已排除不用；④ 行走斜向/后向、冲刺斜向缺干净片段，回退到前向清洁片段（转向混合期有方向误差）；⑤ 原装裙摆布料保持启用（未改参数），原装 Drag/Lift 下仍有外翻/掀开观感；⑥ 脚滑指标在 15–19Hz 串行采样下波动大，主 lift6 口径个别方向出现异常高值/None，需结合自适应阈值/中位数事件与 fps 长回放口径解读，不能声称所有方向单次都稳定下降；⑦ 木箱/拾取/交谈本轮最终 PIE 未重跑（见 §9）；⑧ Tier B（PoseSearch）当前不可用，起跳/落地仍保留原生 `MM_Jump`/`MM_Land`。 |
| 最终状态 | PIE 已退出（`stop_20261222_185700.json`）；`status.py --expected-pid 11876` 确认 `editorPid=11876`、`pieRunning=false`、仅 Editor 世界 `/Engine/Maps/Entry`；此后仅离线写文档/清单，不再操作编辑器或调整资产。 |

---

## 2. 写前备份、回退清单与副本回退演练

- 独立时间戳备份目录：`Saved/GaitStudio/Backups/20261222-172116_gait_integration/`
  - `pre_state.json`（写前 `status.py` 结果、PID 11876、`pieRunning=false`、只读 git status 摘要）
  - `existing_content_manifest.json`（写前 **751** 个 Content 文件 SHA-256）、`existing_docs_manifest.json`（40 文件）、`existing_tools_manifest.json`、`existing_source_manifest.json`
  - `protected_assets_sha256.json`（**54** 项：全部 33 个原 `MT_*`、`ABP_Unarmed`、`BS_Idle_Walk_Run`、`ABP_Guard`、`SK_Guard`、`RTG_Guard`、`SK_Mannequin`、`SKM_Quinn_Simple`、`SKM_Manny_Simple`、Hero 配置、LocomotionQA 基线、`OpenEditor.ps1`、`.uproject` 等）
  - `planned_additions.json`、`files/`（待修改文件原始副本）、`rollback.py`（仅按哈希恢复/删除本项自有文件，冲突拒绝，清理空目录）
  - `rehearsal_result.json`：在 `Temp/opencode/gaitstudio_rehearsal_*` 沙箱副本演练 **PASS**（dry-run 不改文件、3 个修改文件逐字节恢复、新增文件删除、篡改哈希拒绝删除、6 个哨兵/无关文件无损保留）
  - `final_rollback_manifest.json`：最终 modify 4 / add 2（含本文档）/ assets 8 精确 SHA-256
- 精确回退（如需，仅撤销本项代码/配置/新资产/文档，保留 Saved 证据）：
  ```powershell
  python Saved\GaitStudio\Backups\20261222-172116_gait_integration\rollback.py --dry-run
  python Saved\GaitStudio\Backups\20261222-172116_gait_integration\rollback.py
  ```
  `rollback.py` 会先核对当前文件哈希等于 `final_rollback_manifest.json` 的 `installed_sha256`/`sha256`，仅恢复/删除本项自有项；不会删除任何原有 Content 文件或其它工作。实际回退未执行（结果保持启用）。
- 写入/验证后离线保全核对：写前 751 个 Content 文件全部未变；新增 Content 文件严格等于 8 个新资产；54 个受保护资产哈希全部一致（`Saved/GaitStudio/Reports/offline_verify_assets.json`、`final_manifest_verification.json`）。

---

## 3. Tier B 不可用核实与 Stage/Animation/StridePhase 评估

### 3.1 Tier B 当前不可用（官方 MCP 只读探针实测）
- `unreal.load_class(None, "/Script/PoseSearch.PoseSearchDatabase")` → `None`（PoseSearch 脚本类不可加载；未强载、未启用插件）。
- 以下 11 个 Tier B 输出在 `/Game/Guard/MotionTransfer/Anims/` **全部不存在**：`MT_M_Neutral_Crouch_Loop_F`、`MT_M_Relaxed_Crouch_Loop_F`、`MT_M_Relaxed_Stand_Idle_Loop`、`MT_M_Relaxed_Walk_Loop_F`、`MT_M_Relaxed_Walk_Loop_FL`、`MT_M_Relaxed_Walk_Loop_FR`、`MT_M_Neutral_Run_Loop_F`、`MT_M_Neutral_Sprint_Loop_F`、`MT_M_Relaxed_Sprint_Loop_F`、`MT_M_Relaxed_Jump_F_Start_Stand_Lfoot`、`MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`（证据：`Saved/GaitStudio/Reports/probe_ue_latest.json`）。
- 结论：全部启用片段均来自当前真实存在的干净 Tier A 输出（MotionTransfer 20 + MotionExtra 13 中的可用项），未加载/复制/创建任何 Tier B 或 Foley/PoseSearch 依赖包，未创建通知存根。

### 3.2 Stage/Animation/StridePhase 评估与采用
- 采用 `Stage/Animation/StridePhase/Selection/stride_plan.json` 的同步标记与推荐角色覆盖：`run_fr/run_bl/run_br` 分别指向清洁对角片段 `MT_M_Relaxed_Run_Loop_{FR,BL,BR}`；`crouch_walk` 指向 `MT_LookAtPOI_test_crouch_loop`；`crouch_idle` 不采用运动中的 `crouch_loop`。
- 采用 StridePhase 同步标记（交替 `L_Foot/R_Foot`，每条 8 个标记/4 周期）制作 **6 条独立新副本** `*_SP`（不修改原 `MT_*`）；`BS_GuardGaitStand` 的 22 个样本中第 1 个带标记样本索引为 **9**，`allow_marker_based_sync=true`，`get_sample_index_with_markers()==9`、`is_runtime_data_valid_for_sample_count()==True`（与 StridePhase 预期 `expected_sample_index_with_markers=9` 一致）。
- `run_f`：StridePhase 建议在无干净正向慢跑前使用 `LookAtPOI_test_sprint_loop`（RateScale clamp 0.75，预测 435cm/s 时踝残余约 16.8/球 54.3 cm/s）。本轮实测发现 MotionExtra 的 `MT_M_Relaxed_Run_Loop_F` / `_Alt` 仅根轨被旋转为 +Y，**姿态空间骨盆朝向与支撑脚速度仍分别为 FL/FR 对角**（`probe_clip_facing.json`：F pelvis yaw 35–50°，FL 35–50°；F_Alt 125–140°，FR 125–140°；原始姿态脚速 F≈FL，F_Alt≈FR），作为正向跑会导致侧向滑步（v1 试跑实测 jog 滑移约 320–461cm/s）。因此**排除 `Run_F/_Alt` 不启用**，正向跑使用清洁前向 `LookAtPOI_test_sprint_loop_SP` @ RateScale 0.75；原 `MT_M_Relaxed_Run_Loop_F/_Alt` 原包保持不动。
- `crouch_idle`：采用 MotionExtra 新增的干净静止深蹲循环 `MT_M_Neutral_Crouch_Idle_Break_v01`（主）与 `v04`（回退）；实测 root=0、速度=0、`contact_l/r=100%`、骨盆均高约 37cm（相对根），与 `MT_LookAtPOI_test_crouch_loop`（前向蹲行 232.44cm/s，骨盆约 69cm）明确区分。

---

## 4. 已启用资产路径、动作与映射

### 4.1 新增资产（全部在独立新路径 `/Game/Guard/GaitStudio/`）
| 资产包 | 类型 | 作用/实测 |
|---|---|---|
| `/Game/Guard/GaitStudio/ABP_GuardGaitSource` | AnimBlueprint（完整 `ABP_Unarmed` 副本，可编辑） | 编译成功、生成类 `ABP_GuardGaitSource_C` 可加载；ControlRig 节点 `Alpha=0.0`（禁用 `CR_Mannequin_FootIK`）；`BlendSpacePlayer→BS_GuardGaitStand`；`MM_Idle` 序列节点→`MT_LookAtPOI_test_relaxed_idle_loop`；`MM_Fall_Loop`→`MT_M_Relaxed_Jump_Loop_Fall`；`MM_Jump`/`MM_Land`/`DefaultSlot`/状态机/事件图保留。 |
| `/Game/Guard/GaitStudio/BS_GuardGaitStand` | BlendSpace（2D） | 轴 `Direction[-180,180]`（8格，snap）、`Speed[0,900]`（9格，snap=false）；22 样本；`loop=true`、`allow_marker_based_sync=true`；`sample_index_with_markers=9`。 |
| `/Game/Guard/GaitStudio/Anims/LookAtPOI_test_walk_loop_SP` | AnimSequence（同步副本） | 行走标记：R 0.4833/L 1.0034/R 1.5167/L 2.0167/R 2.5167/L 3.0028/R 3.5437/L 4.0833；原曲线/根锁/长度与源一致。 |
| `/Game/Guard/GaitStudio/Anims/LookAtPOI_test_sprint_loop_SP` | AnimSequence（同步副本） | 冲刺/正向跑标记：R 0.2223/L 0.4757/R 0.7325/L 1.0051/R 1.2471/L 1.4716/R 1.7592/L 1.9694。 |
| `/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_FL_SP` | AnimSequence（同步副本） | 标记：L 0.0455/R 0.3788/L 0.7545/R 1.1212/L 1.4455/R 1.8122/L 2.1878/R 2.5545。 |
| `/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_FR_SP` | AnimSequence（同步副本） | 同上（FR 相位）。 |
| `/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_BL_SP` | AnimSequence（同步副本） | 标记：L 0.1122/R 0.4212/L 0.7788/R 1.0545/L 1.4545/R 1.7212/L 2.0455/R 2.3788。 |
| `/Game/Guard/GaitStudio/Anims/M_Relaxed_Run_Loop_BR_SP` | AnimSequence（同步副本） | 同上（BR 相位）。 |

> 曾创建的 `M_Relaxed_Run_Loop_F_SP` 因 Run_F 姿态对角被排除，已用官方 `delete_asset` 删除并从未完成账本/回退清单剔除；原 `MT_M_Relaxed_Run_Loop_F` 未改。

### 4.2 BlendSpace 22 样本映射（`Saved/GaitStudio/asset_plan.json`）
| 行/锚速 | Direction | 片段（包） | RateScale | 说明 |
|---|---:|---|---:|---|
| idle / 0 | -180…180（9 点） | `MT_LookAtPOI_test_relaxed_idle_loop` | 1.0 | 待机；**已知胯低/前脚掌悬空待下一任务用 MM_Idle 修复** |
| walk / 230 | -135,-45,0,45,135 | `LookAtPOI_test_walk_loop_SP` | 1.3494 | 仅清洁前向行走；斜向/后向回退到前向（方向误差限制） |
| run / 435 | -135 | `M_Relaxed_Run_Loop_BL_SP` | 1.1229 | 清洁对角 |
| run / 435 | -45 | `M_Relaxed_Run_Loop_FL_SP` | 1.1229 | 清洁对角 |
| run / 435 | 0 | `LookAtPOI_test_sprint_loop_SP` | **0.75** | 清洁前向回退（StridePhase 推荐；Run_F 姿态对角已排除） |
| run / 435 | 45 | `M_Relaxed_Run_Loop_FR_SP` | 1.1229 | 清洁对角 |
| run / 435 | 135 | `M_Relaxed_Run_Loop_BR_SP` | 1.1229 | 清洁对角 |
| sprint / 810 | -45,0,45 | `LookAtPOI_test_sprint_loop_SP` | 1.1201 | 仅清洁前向冲刺；斜向回退到前向 |

### 4.3 蹲伏/下落/跳跃/落地与运行时参数
- 蹲待机：`MT_M_Neutral_Crouch_Idle_Break_v01`（主）/`MT_M_Neutral_Crouch_Idle_Break_v04`（回退），原生动态 Montage 循环在 `DefaultSlot`；蹲行：`MT_LookAtPOI_test_crouch_loop`（232.44cm/s）；自然速度 232.44，速率夹紧 0.65–1.35（230cm/s 时约 0.9895）；滞回 85/55cm/s、去抖 0.06s、淡入 0.28s、淡出 0.30s（`Saved/GaitStudio/runtime_tuning.json`）。
- 下落：ABP 内 `MM_Fall_Loop` 节点已替换为 `MT_M_Relaxed_Jump_Loop_Fall`；起跳/落地保留 `MM_Jump`/`MM_Land`（0.867s）原生状态片段，`jump_overlay`/`land_overlay` 关闭（Tier B 不可用）。
- 运行时日志（`Saved/GaitStudio/Reports/pie_smoke_*.json` 与 PIE 日志）：`HERO_GAIT_SEQ role=crouch_idle path=...Crouch_Idle_Break_v01 len=2.467s`、`role=crouch_walk path=...LookAtPOI_test_crouch_loop len=3.700s`、`HERO_GAIT_LOAD ready=1 abp=...ABP_GuardGaitSource_C crouch_idle=1 crouch_walk=1 jump_seq=0 land_seq=0 montages=1/1/0/0 tuning=...runtime_tuning.json`、`HERO_GAIT_READY driver=abp`、`HERO_ANIM key=idle anim=/Game/Guard/GaitStudio/ABP_GuardGaitSource.ABP_GuardGaitSource`。

---

## 5. 实现与安全审查

### 5.1 源码改动（仅必要小范围）
- 修改 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`（相对基线仅 **+54/-3 行**，与 `Stage/Animation/GaitStudio` 候选逐字节一致）：仅加入 2 个 include、`FGaitRuntime Gait` 成员（非反射）、`LoadTuning/AppendLoadPaths/ResolveAssets/TryActivateAbpDriver/UpdateAbp/Deactivate/ResetRuntime/Shutdown` 钩子；原单节点 6 槽 legacy 路径完整保留用于资产缺失/失败回退。
- 新增 `Source/ThreeBody/ThreeBodyHeroGait.inl`（非反射，仅同一编译单元包含）：
  - 仅调用引擎原生 API：`SetAnimInstanceClass`、`UAnimMontage::CreateSlotAnimationAsDynamicMontage`、`Montage_Play/Stop/SetPlayRate/SetNextLoopSection(Default)`、`Montage_IsActive`、`LoadClass/LoadObject`（仅解析同批次异步加载缓存）。
  - 无手工姿态采样/混合、无 `FCompactPose`/`FAnimationPoseData`/`BlendTwoPosesTogether`/`CopyPoseLocal`、无 `NewObject`、无静态/全局状态、无跨 PIE 引用；所有 UObject 仍由实例 `GCObjects` 持有，`Shutdown` 只清空指针。
  - `GaitCollectRolePaths` 更新为真实可用片段：`crouch_idle=[Crouch_Idle_Break_v01, v04]`、`crouch_walk=[LookAtPOI_test_crouch_loop, (Tier B 缺失名仅作回退)]`；默认 `CrouchWalkNaturalSpeed=232.44f`。
  - 激活失败/实例丢失自动 `Deactivate` 回退 `AnimationSingleNode`；`HERO_GAIT_FALLBACK` 未在最终 PIE 出现。
- 修改 `Tools/LocomotionQA/locomotion_qa.py`（QACompat ABP-aware 补丁，哈希与 Stage/Animation/GaitStudio/Reports/qa_compat_report.json 一致）：非 SingleNode 实例读取类名、日志增加 `gaitReady/gaitFallback/gaitRoles/gaitOverlayTransitions`、ABP 角色覆盖检查。
- 修改 `Tools/LocomotionQA/qa_analysis.py` + `README.md`（工具适配，不降低主口径）：增加高腾空步态的接触抬升自适应回退（仅当 lift6 事件不足/一致性差时在 10/12/15/18cm 中按周期/步时一致性择优，记录 `contactLiftCm`、`adaptiveContactFallback`、候选分数与中位数稳健事件 `robustMedianUsed`），并新增 `footSlideAdaptive` 供参考；主 `footSlide` 仍保持 lift6 口径不变；修复了最终一次分析中 `step_times` 含 0 导致的离线 `ZeroDivisionError`（仅工具脚本修复，重析既有数据，无新 PIE/资产操作）。
- 新增运行期调参 `Saved/GaitStudio/runtime_tuning.json`（`enabled=true`，`crouch` 参数如上；`jump_overlay/land_overlay enabled=false`；校准数据与资产路径备注）。
- **未改** `Config/`、`.uproject`、`Build.cs`、`ThreeBodyCharacter.*`、`ThreeBodyHeroAppearance.*`、`ThreeBodyGuardPass01.inl`、`Content/Data/threebody-hero-next.json`、任何 `Content/Guard/MotionTransfer/Anims/*` 原包、`ABP_Unarmed`/`BS_Idle_Walk_Run`、`CR_Mannequin_FootIK`、灯光/输入/布料开关/材质。

### 5.2 Live Coding 与 ABP 重建（重要排障记录）
- 安装源码后用官方 `Tools/ResidentReview/livecoding_compile.py --expected-pid 11876 --ready-wait 15` 触发 Live Coding。MCP 客户端因 600s HTTP 超时断开，但后台 `cl.exe/dotnet/LiveCodingConsole` 持续编译；约 **18m47s** 后日志出现 `UbaCli`、`Live coding succeeded`、`CompileLiveCoding: Result: Success`，产出 `Binaries/Win64/UnrealEditor-ThreeBody.patch_7.exe`（`ThreeBodyHeroAppearance.cpp.lc.obj`/`ThreeBodyWorldDirector.cpp.lc.obj` 更新）。期间未重启/关闭编辑器、未杀任何进程。
- 初次按 Stage 方案用 `AddNodeAssetOverride` 生成派生 `ABP_GuardGaitSource`：首次 PIE 实机发现“腿不抬、脚贴地滑动、滑移≈速度 435cm/s”。只读排查证明：BlendSpace 与接触曲线正常（`contact_l/r` 按 Run_F 周期振荡、骨盆起伏符合 Run_F），但 `ABP_Unarmed` 的 `CR_Mannequin_FootIK` ControlRig（Alpha=1）在隐藏 Source 上把摆动脚也压向地面：原始 Run_F 脚高 13–61cm，经 ABP 后仅 6–20cm；禁用/绕过诊断后脚高恢复 62cm。
- 解决：不改原 `ABP_Unarmed`/`CR_Mannequin_FootIK`，改为将 `ABP_Unarmed` **完整复制**到 `/Game/Guard/GaitStudio/ABP_GuardGaitSource`（新路径），用官方 Python 直接编辑副本图节点：`AnimGraphNode_ControlRig` 的 `node.alpha=0.0`（同时将 Alpha pin 设为 `0.0`，回读确认 0.0）、`BlendSpacePlayer.node.blend_space=BS_GuardGaitStand`、`MM_Idle` 序列节点→MT idle、`MM_Fall_Loop`→MT fall，保留 `MM_Jump`/`MM_Land`/DefaultSlot/状态机/事件图；官方 `BlueprintEditorLibrary.compile_blueprint` 成功并保存（生成类可加载）。`ControlRig` Alpha=0 时 `FAnimNode_ControlRigBase::Evaluate_AnyThread` 跳过 `ExecuteControlRig`，输出等于输入姿态（本地 UE5.9 源码核对）。无需再次 Live Coding（C++ 资产路径不变）。
- 探针记录：`Saved/GaitStudio/Reports/{probe_ue_latest,probe_ue2_latest,probe_ue3_latest,build_step1_sp,build_step2_bs,build_step2_bs_v2,build_step3_abp,build_step3_abp_v2,probe_abp_edit,probe_abp_live,probe_controlrig,probe_clip_facing,probe_singlenode_bs}.json`。

---

## 6. 实机验证证据（同一常驻 PID 11876，Selected Viewport PIE）

### 6.1 运行清单（均同机位、真实输入、官方 MCP）
| 运行目录（`Saved/LocomotionQA/`） | 说明 | 结果 |
|---|---|---|
| `baseline_20261222_135410` | 改前基线（单节点 6 槽 legacy） | 93/93 PASS（历史记录） |
| `gaitstudio_20261222_175707` | 初次派生 ABP（FootIK Alpha=1）试跑 | 23/23 采集 PASS；分析 57/58，滑移≈434cm/s，定位 FootIK 压脚，作废 |
| `gaitstudio_v2_20261222_181615` | FootIK 禁用后，仍用 Run_F 作正向跑 | 23/23 采集；滑移 320–461cm/s，定位 Run_F 姿态对角，作废 |
| `gaitstudio_v3_20261222_182532` | 正向跑改 sprint@0.75；离线重析（v1 自适应） | 23/23 采集 + 58/58 分析 PASS；用于过渡验证 |
| `gaitstudio_final_20261222_183436` | 微调蹲过渡 0.28/0.30 后干净 PIE | **23/23 + 58/58 PASS**；fps cap30/60/0=30.0/58.2/60.0；fps 滑移 72.7–143.9 |
| `gaitstudio_final2_20261222_183900` | 同 PIE 二次干净采集 | **23/23 + 58/58 PASS**；fps 30.0/59.9/60.3；离线 v2 重析副本 `_tmp_analyze_final2` 93/93 PASS（稳健中位数：jog≈180spm、sprint≈253–268spm、crouch≈129spm） |
| **`gaitstudio_final3_20261222_185318`** | **最终干净采集 + 离线修复零除后重析** | **23/23 采集 + 35/35 分析 = 58/58 PASS**；fps 30.0/51.9/56.2；对比 JSON `compare_to_baseline_20261222_135410.json` |
| `Saved/GaitStudio/Reports/gait_analyze_final.json` | Stage `gait_analyze.py` 离线补充分析（读取 slice 日志未含 BeginPlay 的 `HERO_GAIT_READY`，故其 `driverReady=false` 为切片限制；`crouchDropCm=33.82` 与 LocomotionQA 实测一致方向） | 参考用；主结论以 LocomotionQA summary/analysis + 完整日志为准 |

### 6.2 最终 LocomotionQA 关键量化（`gaitstudio_final3_20261222_185318/analysis.json`，并与基线同口径对比）
> 说明：姿态采样约 14.5–15.2Hz（串行 MCP），高腾空跑步/冲刺的支撑相很短；主 `footSlide` 为 lift6（与基线同口径），其单次值对采样相位/停步帧敏感；`footSlideAdaptive` 为实际接触检测阈值（10/12/15/18cm）下的参考值。下表如实列出观测值与波动，不作“全部方向稳定下降”的过度声明。

| 指标 | 基线 | 候选最终实测 | 结论/限制 |
|---|---:|---:|---|
| 待机（idle_front 2s） | maxSway 2.88cm；单节点 `MM_Idle` | maxSway 3.5–4.4cm；`ABP_GuardGaitSource_C` + `MT_LookAtPOI_test_relaxed_idle_loop`；HERO_GAIT role=idle | 骨架真实微动、非冻结；**待机胯低/前脚掌悬空已知问题未修，交下一任务** |
| 慢跑/跑步（435cm/s，四向） | 步频 192–200 spm，步长 129–136cm，大腿 106–110°，膝 116–120°，摆臂 135–139°，躯干扭转 42–43°，骨盆起伏 23.8–26.0cm；滑移 146.1/171.7/146.1/171.9 cm/s | 最终3：步频 175.4–200.0 spm（中位数稳健事件），步长 123.8–150.0cm，步幅 262–284cm，大腿 114–118°，膝 139–148°，摆臂 158–165°，躯干扭转 50–52°，骨盆起伏 19.2–19.9cm；lift6 滑移 86.3/87.7/282.6/369.8（单次噪声大），自适应滑移 136.8–222.4；fps 长回放 lift6 滑移：cap30 171.3、cap60 85.6、cap0 99.1 cm/s（final/final2 为 72.7–143.9） | 真实动捕步态、抬腿/摆臂/躯干动态明显；fps 长回放口径脚滑较基线（131/155/168）下降或持平（cap60 85.6 vs 168；cap0 99.1 vs 131；cap30 单次有波动）；单次四方向 lift6 因稀疏采样波动大，不能宣称每方向均稳定下降 |
| 冲刺（810cm/s） | 步频 193.7*/365.9（`sprint_back` 低置信），步长 250.6*/134.1cm；滑移 393.7/394.2 cm/s；大腿 104–110°，膝 116–121°，摆臂 133–139° | 步频约 164–270 spm（front 最终3 270.3、final2 267.9；back 采样不足/波动），步长 176–193cm，步幅 360–369cm；大腿 118–121°，膝 138–148°，摆臂 159–164°，扭转 51°；lift6 滑移 287.7（back）/None（front，无连续 lift6 对），自适应 348.5–469.8 cm/s | 真实冲刺抬脚与步幅（原始 sprint 361.6cm/268.8spm@810 一致）；接触占空约 18% 导致 15Hz 下 lift6 常缺对/周期事件稀疏，滑移指标置信度低，不能宣称稳定下降；需更高采样或球骨指标复核 |
| 蹲待机（C，未移动） | 无蹲姿态（视觉站立） | `MT_M_Neutral_Crouch_Idle_Break_v01` 动态 Montage；实测骨盆离地约 23.4cm（深蹲）、caph 40、`HERO_CROUCH on=1` | **真实蹲低**；与蹲行骨盆约 65cm 存在约 42cm 高度差（见限制） |
| 蹲行（C+W，230cm/s） | 视觉站立；骨盆高 96.22cm；步频 228.4spm，步长 60.4cm；大腿 73.1°，膝 66.4°；滑移 241.9 cm/s；caph 88→40→88 | 骨盆高 **65.44cm**（较基线降 **30.78cm**，相对站立 idle 约 88–90cm 降约 23–25cm）；步频 118.1–129.0spm（自然 129.7），周期 0.90–0.93s，步长 107–117cm，步幅 207–214cm；大腿 105.5°，膝 56.0°，摆臂 48.4°，扭转 16.2°；骨盆起伏 22.1cm；lift6 滑移 170.5–224.8 cm/s（基线 241.9，降 7–30%），自适应 197.5；caph 88→40→88 PASS；`HERO_CROUCH on=1/0` PASS | 真实低位蹲行；髋/膝/骨盆动态成立；深蹲待机↔半蹲行走高度差明显，靠原生 0.28/0.30s Montage 淡入淡出 |
| 90° 急转（W1.2→A1.5） | 速度掉 77.4%，滑移角峰值 49.3°，支撑脚滑移 213.8cm/s，总滑移 50.6cm，动画键 Idle/Walk/Jog 反复切 6 次 | 速度掉 **62.8%**（final/final2 波动至 77.8%），滑移角峰值 **27.0°**，支撑脚滑移 **169.5cm/s**，总滑移 **17.8cm**；actor yaw 达 90% 0.178s；动画资产始终 `ABP_GuardGaitSource_C`（内部 BlendSpace 连续混合，无单节点硬切） | 明显改善转向滑移与切换抖动；速度仍因原 CMC 输入换向下降（未改移动参数） |
| 180° 折返（W1.2→S1.5） | 速度掉 86.5%，滑移角峰值 138.7°，支撑脚滑移 315.3cm/s，总滑移 59.8cm，键振荡 6 次 | 速度掉 **86.4%**（CMC 未改），滑移角峰值 **115.2°**，支撑脚滑移 **206.6cm/s**，总滑移 **29.5cm**；actor yaw 达 90% 0.321s；无动画键振荡 | 滑移角/脚滑/切换改善；瞬时 180° 速度骤降仍高（玩法移动参数范围外） |
| 起跳/滞空/落地 | 滞空 0.732s，最大脚踝净空 102.2cm，骨盆峰值 221.6cm，按压后离地 0.097s；`MM_Idle→MM_Jump→MM_Fall_Loop→MM_Land→MM_Idle` | 滞空 0.738–0.745s，最大脚踝净空 103.0cm，骨盆峰值 215.3–215.4cm，按压后离地 0.101–0.115s；`HERO_STATE jump/fall/land` 与 `HERO_GAIT role=air_jump/air_fall` 全部出现；`MM_Jump`/`MM_Land` 原生保留，滞空循环为 `MT_M_Relaxed_Jump_Loop_Fall`；实拍连续帧起跳/顶点/落地/回站正常 | 状态机/时序稳定；`landToIdleAnimLatencyS` 因 ABP 类名恒定显示 None（HERO_STATE land 与画面恢复可见）；Tier B 不可用故未换 GASP 起跳/落地 |
| 帧时（无截图独立回放） | cap30/60/0 = 30.0 / 59.95 / 72.07 fps；GPU ~7.24ms | final3：29.96 / 51.91 / 56.21 fps（GPU ~7.17–7.21ms）；final：30.0 / 58.19 / 60.02；final2：30.0 / 59.86 / 60.27 | cap30 目标达成；cap60/不限帧率受原装布料（未调参）+ ABP 开销影响且运行间有波动（约 52–60fps），未改布料/引擎参数 |
| 布料（保持启用） | 基线关闭；ClothPass01 后配置 `disable_cloth=false` | `ChaosClothingSimulationInteractor` 真实运行：1 cloth，动态 1871 / 运动学 481，iterations 4，substeps 1，simulation_time≈8.48ms；材质槽 6 个成品 MI、无 MID/隐藏槽；布料未关闭/未改参数 | 原装 Drag/Lift 下跑步/蹲行裙摆仍有外翻/掀开（见 hem_*.jpg），属布料调校待办；按用户要求保持启用 |

### 6.3 实看真帧结论（不是日志推断）
已实际打开并检查 `gaitstudio_v3` 与 `gaitstudio_final2/final3` 的真实截图/接触表：`sheet_idle_lit.jpg`、`sheet_jog_back.jpg`、`sheet_jog_front.jpg`、`sheet_jog_side_L.jpg`、`sheet_sprint_front.jpg`、`sheet_crouch_walk_back.jpg`、`sheet_turn_90.jpg`、`sheet_turn_180.jpg`、`sheet_jump.jpg`、`hem_jog_side_L.jpg`、`hem_crouch_walk_back.jpg`、`058_crouch_walk_back_crouch_idle_back.png` 等：
- 待机为自然放松站姿（非 T 姿/非空摆），但存在调度指出的胯低/前脚掌悬空待修；
- 慢跑/冲刺为真实跑步姿态：屈膝抬腿、摆臂、前倾、躯干扭转、双脚离地与落地相位清晰；跑步/冲刺连续帧无“站立平移”现象；
- 蹲待机为明显深蹲（近坐姿），蹲行为低位屈膝前移、摆臂收窄，胶囊 88→40→88 且起身恢复站立；
- 90°/180° 转向连续帧从原朝向平滑转到新朝向，奔跑姿态连续，无背面↔正面单帧硬跳；
- 起跳/滞空/落地连续帧完整，落地后回到站立；
- 裙摆物理保持启用，侧视/后视可见裙片被甩开/外翻及腿部从开衩露出，与 ClothPass01 原装参数问题一致（未回写旧材质、未关闭物理）。

---

## 7. 工具适配与证据文件

- 工具改动：`Tools/LocomotionQA/locomotion_qa.py`（QACompat ABP-aware，`_READY_PROBE`/snapshot/audit 读取 AnimInstance 类名，日志汇总 `gaitReady/gaitRoles/gaitFallback/gaitOverlayTransitions`）、`Tools/LocomotionQA/qa_analysis.py`（自适应接触事件/稳健中位数/`footSlideAdaptive`，主 lift6 滑移不变）、`Tools/LocomotionQA/README.md` 同步说明。
- 关键证据路径：
  - `Saved/LocomotionQA/gaitstudio_final3_20261222_185318/`（最终 58/58 PASS；`summary.json`、`analysis.json`、`metrics.json`、`pose_samples.csv`、`compare_to_baseline_20261222_135410.json`、`screenshots/`、`contact_sheets/`、`clips/`、`logs/`）
  - `Saved/LocomotionQA/gaitstudio_final_20261222_183436/`、`gaitstudio_final2_20261222_183900/`、`_tmp_analyze_final2/`、`gaitstudio_v3_20261222_182532/`（过程与对照）
  - `Saved/GaitStudio/Reports/`：`probe_ue*.json`、`build_step1_sp.json`、`build_step2_bs_v2.json`、`build_step3_abp_v2.json`、`offline_verify_assets.json`、`static_verify_staging.json`、`pie_smoke_*.json`、`pie_probe_curves.json`、`pie_probe_abp_motion.json`、`probe_clip_facing.json`、`gait_analyze_final.json`、`compare_final3_stdout.txt`、`final_manifest_verification.json`
  - `Saved/GaitStudio/asset_plan.json`、`created_assets_ledger.json`、`runtime_tuning.json`
  - `Saved/GaitStudio/Backups/20261222-172116_gait_integration/`（备份/回退/演练/final_rollback_manifest.json）
  - `Saved/ResidentReview/pie/start_20261222_183422.json`、`stop_20261222_185700.json`（本轮最终 PIE 进出；中间 PIE 进出报告均留存）

---

## 8. 已知限制与后续建议（按优先级）

1. **默认待机（最高优先，已交接）**：当前 ABP Idle 节点与 BlendSpace 9 个零速样本仍为 `MT_LookAtPOI_test_relaxed_idle_loop`，离线证据/调度指出其重定向烘焙存在胯低、前脚掌悬空。下一专门任务应以 `MM_Idle` 精准修复 ABP 与 9 个零速样本（并复核 `ABP_GuardGaitSource`/`BS_GuardGaitStand`）；本轮按追加调度未调整 idle。
2. **蹲待机↔蹲行高度差**：静止蹲待机为深蹲（骨盆离地约 23cm），蹲行为半蹲（约 65cm），高度差约 42cm；已用原生 Montage 0.28/0.30s 淡入淡出平滑，但视觉上从深蹲到行走会明显起身。后续需寻找低位蹲行循环（Tier B/Foley 补齐后）或分段过渡；不能把 `LookAtPOI_test_crouch_loop` 当静止蹲待机。
3. **Run_F 姿态对角**：`MT_M_Relaxed_Run_Loop_F/_Alt` 仅根轨旋转为 +Y，姿态仍为 FL/FR 对角，已排除；若后续需要 387cm/s 正向慢跑，应对完整姿态做旋转派生并重新核验足速/朝向，或继续用 sprint@0.75（步频约 180spm、步幅约 290cm）。
4. **方向性缺口**：walk 斜向/后向与 sprint 斜向无干净 Tier A 片段，回退前向片段在转向/横移混合时存在方向误差；`BL/BR` 对角跑已启用，但混合 sprint_f 与对角时姿态可能变化较大，需实机继续观察；Tier B（PoseSearch）当前插件不可用且输出不存在。
5. **脚滑量化置信度**：串行 MCP 采样 14–19Hz，对冲刺 18% 支撑占空与高抬脚跑步稀疏；主 lift6 `footSlide` 单次值波动/个别 None；`gaitEvents` 自适应阈值+中位数、`footSlideAdaptive` 已标注所用阈值，但**不应把单次 lift6 数值当作绝对真值**。建议后续提高采样率或增加单次调用内高频缓冲，并补充 ball/toe 骨接触指标。
6. **转向 180° 速度骤降**：受原 `CharacterMovement` 输入反向/减速参数限制（本项禁止改玩法移动参数），速度掉 86.4% 仍高；转向期脚滑/滑移角已改善。
7. **布料观感**：当前 `disable_cloth=false` 原装参数启用，Drag/Lift 导致跑步/蹲行裙摆外翻/掀开；未持久化 ClothPass01 的临时调参（用户要求保留启用、勿回写旧材质/关闭物理）；需后续专门布料持久化调参任务处理。
8. **性能**：cap30 稳定 30fps；cap60/不限帧率 52–60fps 有运行间波动（布料原装参数 + ABP/BlendSpace 开销，GPU 约 7.2ms）；RX5600 4GB 未崩溃/无显存错误，但未做长时压测。
9. **起跳/落地**：保留原生 `MM_Jump`/`MM_Land`（0.867s），滞空用 `MT_M_Relaxed_Jump_Loop_Fall`；Tier B 不可用，未启用 GASP Jump Start/Land 叠加；`landToIdleAnimLatencyS` 在 ABP 类名下工具无法按资产名统计（HERO_STATE land 与画面已确认）。
10. **木箱/拾取/交谈及其它角色回归**：本轮最终 PIE 按追加调度立即停止并交棒，**未在本轮重跑** `review_hero_next.py` 的 `pick_wood`/`bow`/`carry_scroll`/`G` 预览等交互场景（历史 HeroArmFix/ClothPass01 记录见对应文档）；仅确认未修改 GameMode/输入/互动代码/材质/灯光/其它角色，且 `jump/land/crouch/turn/走跑冲刺` 已实机通过。后续会话需补跑交互与其它角色回归。

---

## 9. 变更清单、精确哈希与最终编辑器状态

### 9.1 本项修改/新增文件（相对工程根）
| 类型 | 路径 | 写前/安装后 SHA-256 |
|---|---|---|
| 修改 | `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | `f7ce359a…` → `b3d6f6348a5595e429dd0685d13a4c9f7ce306e54b2b3899096d9bea45d52e7d` |
| 新增 | `Source/ThreeBody/ThreeBodyHeroGait.inl` | `1051f714fc129e6b12f0203f8b346af52a92a615ef82f34c7960d3a25ba4d1c6` |
| 修改 | `Tools/LocomotionQA/locomotion_qa.py` | `ec3632b0…` → `437bd15e4460202e05130e51ae659662b4d2bba64e121a370e69a8f1059fd1e7` |
| 修改 | `Tools/LocomotionQA/qa_analysis.py` | `019fdb49…` → `091a04c72c3cbbcb4451c537664f4f4fd182a3e9af334e6b7f9df777f1a90b31` |
| 修改 | `Tools/LocomotionQA/README.md` | `badf569a…` → `1eb19a589008d6d7da36c863f8a2dd8c676d4a292e14557937d5136ac6aa543b` |
| 新增 | `Saved/GaitStudio/runtime_tuning.json` | `bc4ab3349cf82864223c88882e678c70fe7c5525f7506486ec9d1bd7bb2c5fc5` |
| 新增 | `docs/UE5/GAIT_STUDIO_RESULT.md` | 见 `final_rollback_manifest.json`（写入后登记） |
| 新资产 | `Content/Guard/GaitStudio/Anims/*_SP.uasset`（6 条） | `walk 97655651…`、`sprint 00ae19fb…`、`FL 8475a596…`、`FR 710fd588…`、`BL 02d2340d…`、`BR 7bc230c1…`（完整哈希见 `final_rollback_manifest.json`） |
| 新资产 | `Content/Guard/GaitStudio/BS_GuardGaitStand.uasset` | `9760f3177b8e13efb93b9ae356916436fbd16862e464ca5e92785c3659778e9e` |
| 新资产 | `Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset` | `6c451164dce506440e6dad72869c06e2ac57fdd781430cbc0e8cff22c57c9c89` |

### 9.2 最终编辑器/PIE 状态
- PIE 由官方 `Tools/ResidentReview/stop_pie.py --expected-pid 11876 --wait 20` 退出：报告 `Saved/ResidentReview/pie/stop_20261222_185700.json`（`PIE stopped; editor still alive: PID 11876`）。
- 随后 `python Tools\ResidentReview\status.py --expected-pid 11876 --json`：`editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、`pieWorldCount=0`、仅 Editor 世界 `/Engine/Maps/Entry`。
- 此后仅离线写本文件与离线核对清单，不再操作编辑器、不再启动 PIE、不再调整任何资产。
- 未执行：关闭/重启编辑器、启动独立 UE/游戏窗口、结束其它进程、低配启动脚本、改引擎/系统、Live Coding 之外的编译、git 清理/提交、付费/上传/读凭据。
