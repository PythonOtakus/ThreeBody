# 证据分析（只读工程/引擎/缓存真实数据）

## 1. 引擎与常驻插件事实

- 引擎：`E:/DevTools/UE_5.9`，`Engine/Build/Build.version`：5.9.0，Changelist `61469031`，分支 `++UE5+Release-5.9`。
- 项目 `ThreeBody.uproject`：`EngineAssociation=5.9`，仅显式启用 `ProceduralMeshComponent`、`MetaHumanCharacter`、`UnrealSharp`；未启用 `PoseSearch`。
- 常驻日志 `Saved/Logs/ThreeBody.log` 已加载：
  - `IKRig`、`IKRigDeveloper`、`IKRigEditor`（注册了 `IKRigToolset`、`IKRetargeterToolset`、`IKRetargetEvaluationToolset`）
  - `ControlRig`、`FullBodyIK`、`PythonScriptPlugin`、`EditorScriptingUtilities`、`Interchange`/`InterchangeAssets`/`InterchangePipelines`
  - `AnimationData`/`AnimationDataController`、`AnimationModifiers`、`AnimGraph`、`AnimGraphRuntime`、`BlueprintGraph`
- 常驻日志中 **`PoseSearch` 出现 0 次**（`PoseSearch.uplugin` 的 `EnabledByDefault=false`），因此依赖 `/Script/PoseSearch` 的源动画不能假定无告警加载，本方案不要求启用该插件或重启。

## 2. 现有项目重定向链（uasset 真实解析）

| 资产 | 类型 | 关键事实 |
|---|---|---|
| `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SKM_Manny_Simple` | SkeletalMesh | 骨架 `SK_Mannequin`；材质 MI_Manny_01/02_New、物理资产 `PA_Mannequin` |
| `.../SKM_Quinn_Simple` | SkeletalMesh | 同一骨架 `SK_Mannequin`；材质 MI_Quinn_01/02 |
| `.../SK_Mannequin` | Skeleton | 含 `root/pelvis/foot_l/foot_r/ball_l/ball_r/hand_l/hand_r/spine_03/head` |
| `.../IK_SKM_Manny_Simple` | IKRigDefinition | 预览网格 `SKM_Manny_Simple`；链含 Head、Spine、LeftClavicle、LeftFootIK、LeftHandIK、LeftPinky、RightClavicle、RightFootIK、RightHandIK、RightPinky；**无 FBIK Solver** |
| `/Game/Guard/Characters/Guard/IK_Guard` | IKRigDefinition | 预览网格 `SK_Guard`；链名与上者一致 |
| `/Game/Guard/Characters/Guard/RTG_Guard` | IKRetargeter | 硬引用 `IK_SKM_Manny_Simple`（源）与 `IK_Guard`（目标）；含 Pelvis Motion、Retarget FK Chains、Retarget IK Goals、Root Motion、Run IK Rig、Remap Curves |
| `/Game/Guard/Blueprints/ABP_Guard` | AnimBlueprint | `AnimGraphNode_RetargetPoseFromMesh` 引用 `RTG_Guard`；骨架 `SKEL_Guard` |
| `Content/Data/threebody-hero-next.json` | 数据配置 | 6 个动画槽（idle/walk/jog/fall/jump/land）；`source_mesh=SKM_Quinn_Simple`，fallback `SKM_Manny_Simple` |

主线 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl`（SHA-256 `f7ce359a…`）读取 `threebody-hero-next.json` 的 6 条动画路径，用 `AnimationSingleNode` 在源网格播放，`ABP_Guard` 用 `RTG_Guard` 重定向到 `SK_Guard`。因此只需把 6 条路径指向新的 `SK_Mannequin` 骨架重定向产物即可生效，无需改主线代码。

## 3. GASP UEFN 源侧事实

| 资产 | 事实 |
|---|---|
| `Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin` | Skeleton；含 `root/pelvis/foot_l/foot_r/ball_l/ball_r` 等 |
| `Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin` | SkeletalMesh；硬依赖材质、LOD 设置、骨架、PostProcess ABP、物理资产；闭包 11 个包 9.07 MiB |
| `Characters/UEFN_Mannequin/Rigs/IK_UEFN_Mannequin` | IKRigDefinition；预览网格 `SKM_UEFN_Mannequin`；链名与项目目标链一致 |
| `Characters/UE5_Mannequins/Rigs/IK_UE5_Mannequin_Retarget` | IKRigDefinition；含 `IKRigFBIKSolver` |
| `Characters/UE5_Mannequins/Rigs/RTG_UEFN_to_UE5_Mannequin` | IKRetargeter；硬依赖上述两个 IK Rig；含 Pelvis Motion、FK Chains、Run IK Rig、Root Motion、Speed Planting、Align Pole Vector、Offset Goals、Blend To Source、Curve Remap 等调优设置；目标重定向姿势为 GASP 的 UE5 Mannequin 调优 |
| UEFN 动画 | 30fps，多数 `bEnableRootMotion=True`；携带 `contact_l/contact_r/movedata_speed/phase/enable_warping` 等曲线；`SK_UEFN_Mannequin` 骨架 |

### 3.1 依赖陷阱（真实闭包实测）

以 `M_Neutral_Walk_Loop_F` 为例，其 `AnimSequence` 直接导入：
- `/Script/PoseSearch` 通知类（`AnimNotifyState_PoseSearchBlockTransition/BranchIn/ExcludeFromDatabase` 等）
- `/Game/Characters/UEFN_Mannequin/Animations/ExperimentalStateMachineData/PSD_SM_CMC_Loops`（PoseSearch 数据库，反向硬引用 25+ 动画与 Schema）
- `/Game/Blueprints/AnimNotifies/BP_AnimNotify_FoleyEvent_Walk_L/R`（蓝图通知 → 父蓝图 → `/Game/Audio/Foley/AC_FoleyEvents` → MetaSound/SoundWave 链）
- `/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin`、`/Game/Misc/SandboxAnimCurveCompressionSettings`

递归闭包实测：`M_Neutral_Walk_Loop_F` 闭包 324 个包约 47.0 MiB（含大量音频 MetaSound/SoundWave 与 30+ 动画）；`M_Neutral_Stand_Idle_Loop` 闭包 292 个包约 17.2 MiB（经 PSD 拉入 Crouch/Transition 等动画与 Foley 音频）。因此**绝不复制 GASP 的蓝图通知/音频/PoseSearch 链**。

对 2345 个 UEFN 动画包的只读扫描（`Reports/cache_scan.json`）：
- 1879 个 `AnimSequence`；
- 1071 个导入 `/Script/PoseSearch`；694 个导入 `/Script/GameplayTags`；90 个导入 `/Script/InterchangePipelines`；
- 允许常驻脚本白名单（CoreUObject/Engine/MovieScene/ControlRig/AnimationData/AnimationModifiers/InterchangeEngine/InterchangePipelines/UnrealEd/AnimGraph/AnimGraphRuntime/BlueprintGraph/PhysicsCore/GameplayTags）后，无 `/Script/PoseSearch` 的动画共 808 个；其中 656 个没有其他 `/Game` 依赖（仅可能引用 Foley 蓝图通知，含通知的 110 个），其余 152 个还含 PSD 或其他 `/Game` 依赖。

### 3.2 处理策略（不拷链、不重启、可回退）

1. **Tier A（安全）**：不导入 `/Script/PoseSearch`、无 PSD；只可能引用 5 个 Foley 蓝图通知（`BP_AnimNotify_FoleyEvent_Walk_L/R`、`Run_L/R`、`Scuff_R`）。UE 运行前在 `/Game/Blueprints/AnimNotifies/` 临时创建父类为 `AnimNotify` 的同名最小蓝图存根（约 1 KB 级，不加载音频/父蓝图链），源动画即可解析通知类；加载后立即 `remove_all_animation_notify_tracks` 并保存，随后删除临时源副本与存根。
2. **Tier B（预检门）**：导入 `/Script/PoseSearch` 通知（部分还引用 PSD）。apply 时先尝试加载；能加载为有效 `AnimSequence` 则同样剥通知、保存并重定向；若因缺少 PoseSearch 类/PSD 加载失败，则记录 `skipped_load_failed` 并跳过，不阻断 Tier A 输出，主槽位由 Tier A 回退片段承担。
3. 所有重定向输出统一剥通知、移除 root 骨骼轨道、关闭根运动并强制零根锁（见 `Docs/RETARGET_PIPELINE.md`），最终工程不保留任何 PoseSearch/蓝图通知/音频依赖。
4. 原包只读：缓存目录只读解析与复制；暂存/安装均不写缓存。项目 `Content` 仅新增原始 `/Game` 相对路径文件；临时源动画与存根在运行后清理。

## 4. 选片理由（真实标签/长度/依赖）

试点 22 条（`Selection/selection_plan.json` 中 `pilot=true`，6 个批次）：
- Idle：`M_Relaxed_Stand_Idle_Loop`（10.0s，Tier B，PoseSearch 通知 only）、`LookAtPOI_test_relaxed_idle_loop`（11.67s，Tier A，含注视/面部曲线）、`M_Neutral_Stand_Idle_Break_v01`（4.73s，Tier A，待机小动作）。
- Walk：`M_Relaxed_Walk_Loop_F`（4.1s，Tier B 主）、`M_Relaxed_Walk_Loop_FL/FR`（4.1s，Tier A 斜向）、`LookAtPOI_test_walk_loop`（4.1s，Tier A 回退）、`M_Neutral_Walk_Start_FL_Lfoot`（3.1s，Tier A 起步）。
- Jog/Run：`M_Relaxed_Run_Loop_F`（2.9s，Tier B 主）、`M_Relaxed_Run_Loop_FL`（2.9s，Tier A 完全无通知）、`LookAtPOI_test_sprint_loop`（2.0s，Tier A 回退）。
- Sprint：`M_Neutral_Sprint_Loop_FL`（2.0s，Tier A）、`M_Neutral_Sprint_Stop_FL_Lfoot`（4.7s，Tier A 停止）。
- 跳落：`M_Relaxed_Jump_F_Start_Stand_Lfoot`（2.83s，Tier B 起跳）、`M_Relaxed_Jump_Loop_Fall`（3.33s，Tier A 下落循环）、`M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`（3.83s，Tier B 轻落地）。
- 蹲：`M_Neutral_Crouch_Loop_FL`（3.8s，Tier A 蹲行）、`LookAtPOI_test_crouch_loop`（3.7s，Tier A 蹲待机）、`M_Neutral_Crouch_Start_F_Lfoot`（2.57s，Tier A 蹲行起步）。
- 交互：`LookAtPOI_test_relaxed_gesture_agree_v2`（10.8s，Tier A 点头/同意手势）、`M_interaction_bench_idle_loop`（25.0s，Tier A 长椅坐姿循环）、`M_Relaxed_Traversal_Vault_1_0_stand_F_Lfoot`（2.57s，Tier A 翻越）。

扩展 20 条（`pilot=false`，默认不跑）：
- 蹲起过渡：`M_Relaxed_Transition_Stand_to_Crouch`、`M_Relaxed_Transition_Crouch_to_Stand`（均 Tier B，含 PSD）；由于无 PoseSearch 的站↔蹲过渡在 GASP 中不存在，这两条只在扩展批次中作为预检门候选，失败则保持现有主线蹲姿降级。
- 转向：`M_Neutral_Stand_Turn_090_L/R`、`M_Neutral_Stand_Turn_180_L`（Tier B）。
- 多方向/冲刺：`M_Neutral_Walk_Loop_B`、`M_Neutral_Run_Loop_B`、`M_Relaxed_Sprint_Loop_F`、`M_Neutral_Run_Stop_FL_Lfoot`（Tier B）。
- 步态过渡：`M_Relaxed_Transition_Walk_to_Run_Lfoot`、`Run_to_Walk_Lfoot`、`Run_to_Sprint_Lfoot`（Tier B）。
- 交互/滑铲/闪避：`LookAtPOI_test_relaxed_gesture_come_on_in`、`..._disagree_v2`、`M_relaxed_ragdoll_shove_stand_F_A`、`M_Neutral_Slide_FootOut_Into_Lfoot/Loop/Out_Idle_Stand`、`M_Neutral_avoid_idle_move_0_6m_F_Rfoot`、`M_Neutral_Crouch_Stop_FL_Lfoot`（均 Tier A）。

> 说明：LookAtPOI 系列与 UEFN_Mannequin 共用同一 `SK_UEFN_Mannequin` 骨架（`M_` 男性/中性来源），其 `face__*`/`lookatpoi_*` 曲线会被复制为无害浮点曲线；目标骨架无对应面部骨骼也不影响身体姿态。

## 5. 已知风险与未验证项

- 未在常驻 UE 中运行 probe/apply；Tier B 在缺 PoseSearch 插件时是“可加载并丢弃通知”还是“加载失败”未知，脚本已对两种情况做门控与回退。
- GASP `RTG_UEFN_to_UE5_Mannequin` 复用到项目 `IK_SKM_Manny_Simple` 时，目标 IK Rig 无 FBIK Solver，`Run IK Rig` 等 op 预计不可运行；脚本会读取 `validate_retargeter` 的 `ops_that_cannot_run` 自动禁用并重验，失败则回退默认 ops 重建。
- 重定向后的比例/脚底高度/滑步观感、根锁定效果、配置 6 槽在 PIE 中的实际效果均未验证，必须以实机 `motion_summary.json` 与 PIE 日志/截图为准。
- 直达 `SK_Guard`（`--target guard`）只提供评估输出；现有 `ABP_Guard` 是 `RetargetPoseFromMesh` 模式，不会自动播放 `SKEL_Guard` 动画，需另行改播放路径（本阶段不做）。
