# MotionExtra · 动作素材补全结果（常驻 UE5.9 实机生成与核验）

- 结论：**PASS**。在不重启/不关闭编辑器、不进 PIE、不使用 Live Coding、不改游戏代码/配置/插件、不动上次 20 个成品的约束下，新增 **13 条独立可加载 `AnimSequence`**：2 条真正前向 Run F（**387.39 cm/s**）、5 条真正静止原地蹲待机循环（root=0、速度=0、双脚接触 100%）、1 条滑铲接蹲待机、5 条干净方向性起步/停步参考；**0 失败、0 临时资产残留**。
- 执行环境：唯一常驻 `UnrealEditor` **PID 11876**（全程未重启/关闭，结束时仍存活响应），UE **5.9.0-61469031**，`pieRunning=false`，脏 Content/Map 包为空；未启动新 UE/游戏窗口、未触网/未读凭据/未上传、未改 `Source/Config/.uproject/Tools/Stage/Animation/GaitStudio`、未运行低配/独立启动脚本、未触碰 git 清理/提交。
- 资产保全：写前 **738 个 Content 文件**（717 个 `.uasset`）与 **38 个 docs 文件**全量 SHA-256 留档；完成后 **738/738 原 Content 文件与 38/38 原 docs 文件逐字节未变**，Content 仅新增本项 **13 个输出 `.uasset`**，docs 仅新增本项 2 个文件；**36 个受保护关键资产**（上次 20 个 `MT_*`、`RTG_UEFN_to_Manny`、支撑骨架/网格/GAIT 配置等）哈希全部未变；**23 个临时源副本 + 2 个派生临时资产**已全部经官方 `EditorAssetLibrary.delete_asset` 删除（25/25 文件确认不存在）。
- 机器可读源数据：`docs/UE5/MOTION_EXTRA_ASSETS.json`；逐片段逐帧运动报告：`Saved/MotionExtra/Reports/mt_extra_v1_20261222/`；备份/回退/演练：`Saved/MotionExtra/Backups/20261222-164825_motion_extra/`。

## 1. 写前状态、备份与回退演练

| 项目 | 实测结果 |
|---|---|
| 写前编辑器状态 | PID 11876；MCP `unreal-mcp` 5.9.0-61469031；项目 `E:/Projects/ThreeBody/`；`pieRunning=false`；世界仅 `/Engine/Maps/Entry`；`dirty_content=[]`、`dirty_map=[]`；官方 `AnimationLibrary` / `AnimationDataController` / `IKRetargetBatchOperation` 均可用 |
| 独立时间戳备份目录 | `Saved/MotionExtra/Backups/20261222-164825_motion_extra/`（`pre_state.json`、`existing_content_manifest.json` 738 文件哈希、`existing_docs_manifest.json` 38 文件哈希、`protected_assets_sha256.json` 36 项、`planned_additions.json`、`install_ledger.json`、`ue_assets_ledger.json`） |
| 回退工具 | `rollback_owned_files.py`：仅删除账本中 `owned=true` 且 SHA-256 仍精确匹配的 `Content/**` 与 `docs/UE5/**` 新增文件；拒绝任何非 owned/越界/哈希不符项；不触碰 `Saved/`、不删原有 Content |
| 副本回退演练 | `rehearse_rollback.py` → `rollback_rehearsal/rollback_rehearsal_report.json`：**PASS**（dry-run 5/5、实际回退 5/5、授权目录裁剪、3 个哨兵文件保留、篡改哈希文件被拒绝删除并保留） |
| 写前计划 | 先暂存干净候选并实测，再确定最终 13 条输出清单；所有临时文件与派生资产逐项记录哈希/包路径/清理状态 |

## 2. 全量离线扫描与依赖判定（1879 条 AnimSequence + 插件 + 项目现有）

扫描范围：`Stage/Fab/MotionSample/Content/Characters/UEFN_Mannequin/Animations` 全部 **2345 个 `.uasset`**（其中 **1879 条 `AnimSequence`，1879/1879 均为 `SK_UEFN_Mannequin` 骨架**，其余为 BlendSpace/PSD/PSS/其他），使用 `mt_uasset.py` 解析每个包的导出类、导入包、骨架、脚本包、通知蓝图与注册表标签；同时扫描 `E:/DevTools/UE_5.9/Engine/Plugins/MetaHuman/MetaHumanCharacter/Content` 与项目 `Content/Guard/**` 现有动画。完整逐包数据在 `Saved/MotionExtra/Backups/20261222-164825_motion_extra/scan_motionsample.json`。

| 分类（1879 条 UEFN AnimSequence） | 数量 | 判定 |
|---|---:|---|
| 直接依赖 `/Script/PoseSearch`（含 353 条同时引用 PSD） | 1071 | **禁止加载**：常驻编辑器未加载 PoseSearch 插件；不得强载或改原包 |
| 无 PoseSearch、引用 Foley/Notify 蓝图（且 PSD 引用为 0） | 259 | **不可完整迁入**：真实 Foley 通知父蓝图 `BP_AnimNotify_FoleyEvent` 闭包需 280 个官方包（约 11.5MB），且官方包内缺 **10 个** 被 MetaSound 预设引用的叶子 SoundWave（`..._14/_18/_21/_24/_27/_29/_30/_31` 等）；按“完整迁入”标准全部排除，未创建任何通知存根、未加载任何 Foley 片段/音频 |
| 无 PoseSearch、Additive（`AAT_RotationOffsetMeshSpace`） | 36 | 非完整动作循环，不用于重定向 |
| 无 PoseSearch、无 Notify、非 Additive → **干净 Tier-A** | **513** | 仅依赖常驻脚本（`/Script/Engine`、`/Script/AnimationData`、`/Script/AnimationModifiers`、`/Script/ControlRig`、`/Script/CoreUObject`、`/Script/MovieScene`、`/Script/InterchangeEngine`、`/Script/UnrealEd` 等）与 `SK_UEFN_Mannequin` / `SandboxAnimCurveCompressionSettings`（及 Poses/AimOffset 姿势基） |

干净 513 条按目录：Run 116、Crouch 114、Walk 96、Ragdoll 29、AimOffset 27、Takedowns 24、Idle 22、Tackle 16、Slide 16、Poses 13、Avoidance 12、LookAtPOI 10、Shoves 8、Traversal 6、Jump 2、Bench 1、ExperimentalStateMachineData 1。**干净集中没有正向 Run 循环、没有正向蹲行循环、没有 Start/Stop/Turn、没有 Jump Start/Land**（这些全在 PoseSearch 或 Foley 不可完整迁入组）。

### 2.1 点名高价值片段实测依赖

| 片段 | 实际依赖/结论 |
|---|---|
| `Idle/M_Neutral_Crouch_Idle_Break_v01..v05` | **干净 Tier-A**（无 PoseSearch/Notify/PSD；带 `contact_l/r`、`movedata_speed` 等曲线）→ UE 实测 root 位移=0、速度=0、双接触 100%、首尾全骨架接缝 ≤0.036cm → **全部 5 条重定向为静止蹲待机** |
| `Idle/M_Neutral_Crouch_Idle_Loop` | 直接 `/Script/PoseSearch` + PSD `ExperimentalStateMachineData/PSD_SM_CMC_Idles` + `AnimNotifyState_PoseSearchBranchIn` → **禁止加载**，未加载/未复制 |
| `Run/M_Neutral_Run_Loop_F` | `/Script/PoseSearch` + PSD + Foley 通知 → **禁止加载** |
| `Run/M_Relaxed_Run_Loop_F` | `/Script/PoseSearch` + Foley 通知 → **禁止加载** |
| `Run/M_Neutral_Run_Loop_F_L_20/_R_20`、`Run/M_Neutral_Run_Loop_FL/FR/BL/BR`、`Sprint/M_Neutral_Sprint_Loop_F_L_20/F_R_20/FL/FR` | 无 PoseSearch，但均依赖 Foley 通知蓝图（闭包缺 10 个官方 SoundWave）→ 不完整、不迁入 |
| `Run/M_Relaxed_Run_Loop_FL`、`Run/M_Relaxed_Run_Loop_FR` | **干净 Tier-A**（87 帧/2.9s，`contact_l/r`，根轨 ±45° 斜向 (+X/+Y 或 -X/+Y)，净位移 1087.5cm/2.9s=375cm/s）→ 用作官方 `AnimationDataController` 派生正向 F 的合法源 |
| `Jump/M_Neutral_Jump_F_Start_Stand_*`、`Jump/M_Neutral_Jump_F_Land_Stand_Light_*`、`Jump/M_Neutral_Jump_F_Off_Run_*` | 全部直接或间接 `/Script/PoseSearch`（多数含 PSD）→ **禁止加载**；无 PoseSearch 的 `Jump_*_Land_Stumble`、`*_Off_Run/Walk` 仍为 Foley 通知依赖 → 不可完整迁入 |
| `Idle/M_Neutral_Stand_Turn_*`、`M_Relaxed_Stand_Turn_*`、`Crouch/M_Neutral_Crouch_Idle_Turn_*`、`Run/M_Neutral_Run_Start_F_*`、`Run_Stop_F_*`、`Walk_Start_F_*`、`Walk_Stop_F_*` | 均含 `/Script/PoseSearch`（多数含 PSD 与 Foley）→ **禁止加载** |
| `Idle/M_Neutral_Idle_turn_left/right` | 无 PoseSearch，但引用 Foley 通知蓝图（闭包缺 10 个 SoundWave）→ 不可完整迁入 |
| `Idle/M_Neutral/Relaxed_Stand_Idle_Break_v*`、`LookAtPOI_test_patrol_idle_loop_V2`、`M_Neutral_avoid_idle_move_*`、`M_Neutral_Slide_FootOut_Out_Idle_Crouch` | **干净 Tier-A**；按高价值选取 5 条 Avoidance + 1 条 Slide-Out-Idle-Crouch 重定向（其余保留为后续候选） |

### 2.2 原生 MetaHumanCharacter 插件同源资产（只读离线解析，未加载/未改）

- 插件内容 `MetaHumanCharacter/Content/Optional/Animation` 共 **56 条 AnimSequence**：**38 条 `metahuman_base_skel`**（含 25 条 `UEFNAnimPreset/Locomotion/AS_MH_*`：`Run_Loop_F/B/LR/RL`、`Run_Start_F/B/LR/RL`、`Run_Stop_F/B/LR/RL`、`Stand_Idle_Loop`、`Walk_Loop_F/B/LR/RL`、`Walk_Start_*`、`Walk_Stop_*`；另有 Technical/Face loops 等）+ **18 条 `Face_Archetype_Skeleton`**。
- 其骨架为 `/MetaHumanCharacter/Female/Medium/NormalWeight/Body/metahuman_base_skel`（或 Face 骨架），**不是 `SK_UEFN_Mannequin`，也不是 `SK_Mannequin`**；全部脚本仅常驻脚本、无 `/Game` 依赖，`bEnableRootMotion=false`（原地、无 `contact/movedata` 曲线）。现有 `RTG_UEFN_to_Manny` 链无法直接消费；要使用需新建 MH IK Rig + Retargeter，超出“复用上次同一链/小范围安全”范围，故仅作离线记录，未加载、未复制、未修改。

### 2.3 Guard 包同骨架现有原生动画（确认安全，未修改）

项目现有 `SK_Mannequin` 原生动画（只读扫描）：`MM_Jump`（0.867s/26f）、`MM_Land`（0.867s/26f）、`MM_Fall_Loop`（3.0s/90f）、`MM_Idle`（7.567s/227f）、`MF_Unarmed_Jog_Fwd`（1.767s/53f，旧基线名义 435cm/s）、`MF_Unarmed_Walk_Fwd`（1.5s/45f）、`MM_Dash`、`MM_WallJump` 等；脚本仅常驻脚本、`/Game` 依赖仅 `SK_Mannequin`，无 PoseSearch/PSD/Foley 引用。**本项未改未删**；其中 `MM_Jump`/`MM_Land`/`MM_Fall_Loop` 仍作为起跳/落地/下落安全回退。

## 3. 安全官方生成路径

### 3.1 正向 Run F：官方 `AnimationDataController` 非破坏派生 + 复用上次重定向链

1. 从干净 Tier-A `M_Relaxed_Run_Loop_FL`（根位移方向 +45°，角色骨盆朝向 ~+48°）与 `M_Relaxed_Run_Loop_FR`（-45°）出发；原包只读复制到临时路径，逐字节哈希核对。
2. 通过官方 `EditorAssetLibrary.duplicate_asset` 生成临时派生包；读取源 root 轨 88 个关键帧（帧 0..87），**仅**把 root 轨的平移与旋转四元数按精确偏航旋转（FL `+45°`，FR `-45°`；缩放不变），调用官方 `dup.controller.set_bone_track_keys("root", positional, rotational, scaling, False)`（`AnimSequencerController`/`AnimationDataController`，包在 `open_bracket/close_bracket` 内），保存派生包。
3. 派生后回读验证：root 轨迹为 `[0, 0, 0] → [0, +1087.5, 0] cm`（纯 +Y 正向），根偏航分别为 +45°/-45°，长度 2.9s/87f、`contact_l/r` 曲线保留；派生临时包哈希与验证见 `derive_forward_run.json`。原 FL/FR 源文件字节未改；派生临时包在重定向后删除。
4. 复用上次 `RTG_UEFN_to_Manny`（**只读加载 + `validate_retargeter` 校验 `is_ready=true`、`ops_that_cannot_run=[]`，未保存/未修改该资产**），`IKRetargetBatchOperation.run_batch_retarget_with_results`，`target_path=/Game/Guard/MotionTransfer/Anims`、前缀 `MT_`、`overwrite_existing_files=False`，每次最多 2 条源批量。

### 3.2 13 条输出批次（5 批，全部成功 0 失败）

| 批次 | 片段 | 结果 |
|---|---|---:|
| `extra_01_run_forward` | `M_Relaxed_Run_Loop_F`、`M_Relaxed_Run_Loop_F_Alt`（派生） | 2/2 retargeted + verify PASS |
| `extra_02_crouch_idle_01_03` | `M_Neutral_Crouch_Idle_Break_v01..v03` | 3/3 retargeted + verify PASS |
| `extra_03_crouch_idle_04_05_slide` | `M_Neutral_Crouch_Idle_Break_v04..v05`、`M_Neutral_Slide_FootOut_Out_Idle_Crouch` | 3/3 retargeted + verify PASS |
| `extra_04_steps_01` | `M_Neutral_avoid_idle_move_1_0m_F_Rfoot`、`M_Neutral_avoid_idle_move_0_6m_B_Lfoot` | 2/2 retargeted + verify PASS |
| `extra_05_steps_02` | `M_Neutral_avoid_idle_move_1_0m_B_Lfoot`、`0_6m_LL_Lfoot`、`0_6m_RR_Rfoot` | 3/3 retargeted + verify PASS |

每条输出沿用上次后处理口径：移除全部通知轨（UE5.9 保留 1 条默认空轨）、`remove_bone_animation("root")` 去根轨、`set_root_motion_enabled(False)`、`set_is_root_motion_lock_forced(True)`、`root_motion_lock_type=ZERO`、保存，再由 `AnimPoseExtensions` 逐帧提取姿态/足部/曲线并与源曲线核对。

## 4. 13 条实测产出（输出资产回读 + 逐帧报告）

`前置根位移/均速` 为清理 root 轨前采集输出根轨迹（用于速度/方向；输出本身无 root motion、根姿态恒 0）；`骨盆均/最小/最大` 单位 cm；`接触 L/R` 为 `curve:contact_l/r` 占空比；`循环接缝` 为输出首尾帧骨盆距离。

| 输出资产（`/Game/Guard/MotionTransfer/Anims/`） | 类别 | 长度(s) / 帧 | 前置根净位移 XYZ (cm) / 均速 (cm/s) | 骨盆 均/最小/最大 (cm) | 接触 L/R | 骨盆循环接缝(cm) | 输出曲线 |
|---|---|---:|---|---:|---|---:|---|
| `MT_M_Relaxed_Run_Loop_F` | run | 2.9 / 87 | [0.00, 1123.44, 0.00] / 387.39 | 90.01 / 77.59 / 102.53 | 0.2273 / 0.2386 | 18.3496 | contact_l, contact_r |
| `MT_M_Relaxed_Run_Loop_F_Alt` | run | 2.9 / 87 | [0.00, 1123.44, 0.00] / 387.39 | 90.00 / 77.58 / 102.54 | 0.2273 / 0.2386 | 18.3248 | contact_l, contact_r |
| `MT_M_Neutral_Crouch_Idle_Break_v01` | Idle | 2.466667 / 74 | [0.00, 0.00, 0.00] / 0.00 | 36.92 / 36.49 / 37.85 | 1.0 / 1.0 | 0.0000 | disable_ao, contact_l, contact_r, movedata_speed |
| `MT_M_Neutral_Crouch_Idle_Break_v02` | Idle | 3.566667 / 107 | [0.00, 0.00, 0.00] / 0.00 | 37.57 / 35.92 / 46.39 | 1.0 / 1.0 | 0.0046 | contact_l, contact_r, movedata_speed |
| `MT_M_Neutral_Crouch_Idle_Break_v03` | Idle | 6.566667 / 197 | [0.00, 0.00, 0.00] / 0.00 | 37.37 / 36.44 / 38.32 | 1.0 / 1.0 | 0.0000 | contact_l, contact_r, movedata_speed |
| `MT_M_Neutral_Crouch_Idle_Break_v04` | Idle | 2.766667 / 83 | [0.00, 0.00, 0.00] / 0.00 | 36.61 / 36.25 / 36.85 | 1.0 / 1.0 | 0.0000 | disable_ao, contact_l, contact_r, movedata_speed |
| `MT_M_Neutral_Crouch_Idle_Break_v05` | Idle | 6.566667 / 197 | [0.00, 0.00, 0.00] / 0.00 | 36.83 / 36.40 / 37.26 | 1.0 / 1.0 | 0.0000 | disable_ao, contact_l, contact_r, movedata_speed |
| `MT_M_Neutral_Slide_FootOut_Out_Idle_Crouch` | Slide | 6.0 / 180 | [0.00, 232.44, 0.00] / 38.74 | 37.41 / 20.54 / 54.14 | 0.9171 / 0.8729 | 18.4831 | contact_l, contact_r |
| `MT_M_Neutral_avoid_idle_move_1_0m_F_Rfoot` | Avoidance | 2.266667 / 68 | [0.00, 103.31, 0.00] / 45.58 | 87.79 / 81.68 / 90.20 | 0.7826 / 0.8406 | 1.7491 | contact_l, contact_r |
| `MT_M_Neutral_avoid_idle_move_0_6m_B_Lfoot` | Avoidance | 3.133333 / 94 | [0.00, -61.98, 0.00] / 19.78 | 87.61 / 77.75 / 91.57 | 0.8526 / 0.9368 | 1.0445 | contact_l, contact_r |
| `MT_M_Neutral_avoid_idle_move_1_0m_B_Lfoot` | Avoidance | 2.366667 / 71 | [0.00, -103.31, 0.00] / 43.65 | 87.77 / 79.17 / 91.04 | 0.9028 / 0.7778 | 1.7823 | contact_l, contact_r |
| `MT_M_Neutral_avoid_idle_move_0_6m_LL_Lfoot` | Avoidance | 2.3 / 69 | [61.98, 0.00, 0.00] / 26.95 | 87.95 / 82.61 / 90.20 | 0.9143 / 0.8286 | 0.8756 | contact_l, contact_r |
| `MT_M_Neutral_avoid_idle_move_0_6m_RR_Rfoot` | Avoidance | 2.333333 / 70 | [-61.98, 0.00, 0.00] / 26.56 | 87.79 / 78.82 / 90.34 | 0.8451 / 0.8732 | 0.8890 | contact_l, contact_r |

补充实测：
- **正向 Run F**：`MT_M_Relaxed_Run_Loop_F` 与 `MT_M_Relaxed_Run_Loop_F_Alt` 前置根净位移均 **+Y 1123.44cm / 2.9s = 387.39 cm/s**（落在 380~440cm/s 目标区间），X/Z=0；足接触 L 22.7% / R 23.9%（与源一致）；无 contact 曲线缺失；两版本差异在左右摆动相位（骨盆 XY 跨度互为镜像约 22.1/21.2cm）；输出根漂移 0.0cm。
- **静止蹲待机**：`Break_v01..v05` 前置根位移 **0/0/0**、均速 **0**、`movedata_speed` 曲线逐帧均 **0.0**、`contact_l/r` 占空比均 **100%**、循环接缝 0~0.0046cm；源实测 root=0/速度=0/全骨架首尾接缝 0~0.036cm（v01/v03/v04/v05 为 0；v02 为 0.036）。输出骨盆均高 36.61~37.57cm（站立 idle 90.39cm，下降约 **53cm**；属深蹲/低位蹲待机）。
- **滑铲接蹲待机**：`MT_M_Neutral_Slide_FootOut_Out_Idle_Crouch` 前置 +Y 232.44cm/6.0s（38.74cm/s），骨盆均高 37.41cm，末段进入与 Break 同一蹲待机姿态族。
- **方向性起步/停步参考（Avoidance）**：前置根位移分别为 F +Y 103.305cm（1.0m，45.58cm/s）、B -Y 61.983cm（0.6m，19.78cm/s）、B -Y 103.305cm（1.0m，43.65cm/s）、LL +X 61.983cm（0.6m，26.95cm/s）、RR -X 61.983cm（0.6m，26.56cm/s）；去根轨后为原地脚步动作，双接触占空比 ~78%~94%，首尾骨盆接缝 0.88~1.78cm。

## 5. 未补齐缺口与安全回退（如实列出）

| 缺口 | 原因 | 现有安全回退（未改） |
|---|---|---|
| 原地转身（idle turn） | Stand/Crouch Turn 与 `Crouch_Idle_Turn_*` 全部 PoseSearch(+PSD)；`M_Neutral_Idle_turn_left/right` 仅 Foley 通知但闭包缺 10 个 SoundWave，不满足“完整迁入” | 现有 `ABP_Unarmed`/BlendSpace 方向混合 + 胶囊 `RotationRate=620°/s`；未新增伪造转身 |
| 跳起 / 落地（正向 clean） | 全部 `Jump_F_Start_Stand_*` / `Jump_F_Land_Stand_*` / `Off_Run` 等直接/间接 PoseSearch(+PSD)；无 PoseSearch 的 `Land_Stumble`/`Off_Run` 仍为不完整 Foley 闭包 | 现有同骨架原生 `MM_Jump`（0.87s）、`MM_Land`（0.87s）、`MM_Fall_Loop`（3.0s）及已有 `MT_M_Relaxed_Jump_Loop_Fall` |
| 正向起步/停步（Start_F/Stop_F） | `Run/Walk/Sprint_Start_F_*`、`Stop_F_*` 全部 PoseSearch(+PSD)；斜向 Start/Stop 无 PoseSearch 但均为不完整 Foley 闭包 | 本项新增 5 条干净 Avoidance 方向步 + 已有 `MT_M_Neutral_avoid_idle_move_0_6m_F_Rfoot`；原生 `ABP_Unarmed` 起停 + 原生 Jog/Walk |
| 正向蹲行（标准 Crouch_Loop_F） | `M_Neutral_Crouch_Loop_F` 为 PoseSearch+PSD；`M_Relaxed_Crouch_Loop_F` 为 PoseSearch；`F_L_20/F_R_20` 为 Foley 闭包不完整 | 已有 `MT_LookAtPOI_test_crouch_loop`（232.44cm/s，半蹲）仍可用；注意与本次深蹲 idle（骨盆 37cm vs 69cm）高度差约 32cm，GaitStudio 接入时需处理过渡或待后续合法来源 |

> 说明：本项严格遵守“禁止强行加载缺插件 PoseSearch 依赖、禁止创建通知存根、禁止改原包、禁止整包加载”；Foley 通知闭包因官方缓存实际缺 10 个 SoundWave，不视为“可完整迁入”，故未加载/未复制任何 Foley 资产。若后续会话获准补齐官方 Foley 音频或启用 PoseSearch，可再评估上述缺口；本项不建议用现有不完整闭包或伪造通知硬启。

## 6. 验证结论（编辑器内 + 离线 + 日志）

| 验证项 | 结果 |
|---|---|
| 独立加载（最终，清理全部临时资产后） | 官方 MCP `ue_final_verify.py` → `final_load_verification.json`：**13/13 有效**；均为 `AnimSequence`，骨架 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin`，161 骨骼含 root/pelvis/foot_l/foot_r/ball_l/ball_r/hand_l/hand_r；`COMPRESSED` 姿态在帧 0/中/末均有效，root 姿态均 `[0,0,0]` |
| Root motion / 通知 | 13/13 `root_motion_enabled=false`、`root_motion_lock_forced=true`、`root_motion_lock_type=<RootMotionRootLock.ZERO: 2>`；`notify_events=[]`、`notify_event_names=[]`，仅 1 条 UE5.9 默认空通知轨；`AnimNotifyList`/`AnimSyncMarkerList` 为空；root 逐帧 drift `0.0cm` |
| 动作曲线 | 13/13 输出曲线集合与源一致（Case-insensitive 对比 `curves_missing=[]`）：Run F `contact_l/contact_r`；Crouch Idle v01/v04/v05 `disable_ao,contact_l,contact_r,movedata_speed`；v02/v03 `contact_l,contact_r,movedata_speed`；Slide/Avoidance `contact_l,contact_r` |
| 离线 uasset 解析 | `offline_verify_extra.py` → `offline_verification.json`：**13/13 PASS**；导出 `AnimSequence`，`imports_skeleton=['SK_Mannequin']`，脚本全部在常驻 allowlist，`/Game` 外部依赖仅 `SK_Mannequin` 与 `/Game/Misc/SandboxAnimCurveCompressionSettings`，无 `/Script/PoseSearch`、无 PSD/Notify/Foley/音频引用，`bEnableRootMotion=False`，帧数/长度与回读一致 |
| 原有内容 / docs 保全 | Content 写前 738 文件（哈希 `existing_content_manifest.json`）：**738 unchanged / 0 changed / 0 missing**；新增集合严格等于 13 个输出 `.uasset`；docs 写前 38 文件全部未变，仅新增本项 2 文件；36 项受保护资产（含上次 20 `MT_*`、`RTG_UEFN_to_Manny`）哈希全部一致；`RTG_UEFN_to_Manny` 加载校验 `is_ready=true`、`ops_that_cannot_run=[]`（只读，未保存） |
| 临时资产清理 | `temp_cleanup_mcp.json`：23 个临时源副本 + 2 个派生临时资产 = **25/25** `delete_asset` 返回 True、`does_asset_exist` 清理后全部 False、磁盘文件全部不存在；新建临时目录仅 `Animations/Poses`（写前已有）保留，其余空目录已裁剪；`ue_assets_ledger.json` 记录 13 输出哈希与 2 派生清理状态 |
| 最终编辑器状态 | 官方 MCP 复查：PID **11876** 存活响应、`pieRunning=false`、`dirty_content=[]`、`dirty_map=[]`、世界 `/Engine/Maps/Entry`；`final_editor_state.json` 留档 |
| 日志 | 操作窗口内无缺包/加载失败/重定向失败；仅见 UE5.9 `LogAnimationCompression: Warning: EnsureDependenciesAreLoaded: [ConditionalPostLoad Dependency] ... InterchangeAssetImportData/FbxAnimSequenceImportData`（与既有 `MT_*` 输出同类的良性 import user-data 后载提示，不影响独立加载与姿态采样）及 `ScanPathsSynchronous` 提示 |

## 7. GaitStudio 接入建议（本项未修改 GaitStudio）

- `run_f`（正向跑）：优先 `MT_M_Relaxed_Run_Loop_F`（387.39cm/s，+Y；`_Alt` 为左右镜像/相位变体可作备选）；435cm/s 目标对应 RateScale≈1.123（在既有 clamp 0.75–1.35 内），810 冲刺仍用 `MT_LookAtPOI_test_sprint_loop`（723.14cm/s）。
- `crouch_idle`（静止蹲待机）：`MT_M_Neutral_Crouch_Idle_Break_v01`（2.47s，最平稳、跨度最小）、`v04`（2.77s）、`v02`（3.57s）、`v03`/`v05`（6.57s 长变化）全部静止可循环；**重要**：骨盆均高 36.6–37.6cm，比现有半蹲 `MT_LookAtPOI_test_crouch_loop`（69.4cm）低约 32cm；接入时需用低位蹲行/过渡混合或调整胶囊视觉高度，避免蹲走↔蹲待机切换时上下跳变。
- `slide_out_to_crouch`：`MT_M_Neutral_Slide_FootOut_Out_Idle_Crouch`（6.0s，+Y 232.44cm，末态与蹲待机同族），补全 `MT_M_Neutral_Slide_FootOut_Into_Lfoot → _Loop → _Out_Idle_Crouch` 链路（`_Out_Idle_Stand` 已有）。
- 起步/停步方向步参考：`MT_M_Neutral_avoid_idle_move_1_0m_F_Rfoot`、`0_6m_B_Lfoot`、`1_0m_B_Lfoot`、`0_6m_LL_Lfoot`、`0_6m_RR_Rfoot`（加已有 `0_6m_F_Rfoot`）；适合做 idle↔locomotion 的方向脚步/急停参考，不等同于完整 Start/Stop 过渡，接入前需实机 PIE 观察。
- 原地转身、正向跳起/落地、完整 Start/Stop：维持现有原生回退（见 §5），本项未产出对应新资产。

## 8. 备份、回退清单与复测数据路径

- 备份目录：`Saved/MotionExtra/Backups/20261222-164825_motion_extra/`
  - 状态/哈希：`pre_state.json`、`existing_content_manifest.json`、`existing_docs_manifest.json`、`protected_assets_sha256.json`、`planned_additions.json`、`final_planned_additions.json`、`preservation_report.json`、`final_editor_state.json`
  - 账本/清单：`install_ledger.json`（23 临时源，已全部标记 `deleted_via_editor_delete_asset`、`final_file_exists=false`）、`ue_assets_ledger.json`（2 派生临时源 + 13 输出，含 SHA-256/字节数）、`final_rollback_manifest.json`（13 Content 输出 + 2 docs，精确 SHA-256）
  - 回退工具/演练：`rollback_owned_files.py`、`rollback_rehearsal/rollback_rehearsal_report.json`（PASS）
  - 生成/验证脚本：`scan_motionsample.py`、`ue_measure_candidates.py`、`ue_derive_forward_run.py`、`extra_retarget_runner.py`、`ue_call_batch.py`、`ue_cleanup_temps.py`、`ue_final_verify.py`、`offline_verify_extra.py`、`mcp_run_file.py`
  - 证据 JSON：`scan_motionsample.json`、`measure_candidates.json`、`derive_forward_run.json`、`extra_clip_registry.json`、`outputs_metrics.json`、`temp_cleanup_mcp.json`、`final_load_verification.json`、`offline_verification.json`、`batch_result_*.json`
- 运行报告：`Saved/MotionExtra/Reports/mt_extra_v1_20261222/`（`motion_summary.json` + 13 组 `<id>.json` 逐帧/`<id>.verify.json`）；`Saved/MotionExtra/Runs/mt_extra_v1_20261222/{state,summary}.json`。
- 回退步骤（仅撤销本项时需要，由后续窗口在常驻编辑器中执行）：
  1. 用官方 `EditorAssetLibrary.delete_asset` 仅删除 `ue_assets_ledger.json` 中 13 个 `output_anim`（`/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Run_Loop_F*`、`MT_M_Neutral_Crouch_Idle_Break_v01..05`、`MT_M_Neutral_Slide_FootOut_Out_Idle_Crouch`、`MT_M_Neutral_avoid_idle_move_*` 新增 5 条）；2 个派生临时源与 23 临时源已不存在，无需再删。
  2. 删除新增 `docs/UE5/MOTION_EXTRA_RESULT.md`、`docs/UE5/MOTION_EXTRA_ASSETS.json`（SHA-256 见 `final_rollback_manifest.json`）；**不要删除任何原有 Content/docs 文件**。
  3. 用 `existing_content_manifest.json`/`existing_docs_manifest.json`/`protected_assets_sha256.json` 复核 738 个原 Content、38 个原 docs、36 受保护资产全部逐字节一致；或运行 `rollback_owned_files.py --ledger final_rollback_manifest.json --root E:/Projects/ThreeBody` 做哈希校验回退（仅删除新增自有文件，拒绝任何篡改/越界文件）。

## 9. 已知限制与后续建议

- 按本项指令**未进入 PIE、未做视觉验收**；自然度/衣摆穿模/足底贴地（ControlRig FootIK）需后续 PIE 真帧检查，本报告仅提供真实回读/逐帧数据与独立加载证据。
- 静止蹲待机为深蹲姿态（骨盆均高 36.6–37.6cm，脚踝/脚掌骨骼高度与 standing idle 同一基线水平附近，`contact_l/r` 100%），若 GaitStudio 现有半蹲蹲走（骨盆 69.4cm）直接切换会有明显高度差；建议后续要么配套低位蹲行过渡，要么在获准安全来源后替换。
- `EnsureDependenciesAreLoaded` 日志为 UE5.9 对动画导入 user-data 子对象的良性提示，13 条输出独立加载、姿态/曲线/根锁均验证通过。
- 若未来允许启用 PoseSearch 或补齐官方 Foley 音频（10 个缺失 SoundWave），可重新评估 `M_Neutral_Crouch_Idle_Loop`、`M_Neutral/Relaxed_Run_Loop_F`、Start/Stop/Turn、Jump Start/Land 等；在此之前现有安全回退与本次新增资产可独立使用。
