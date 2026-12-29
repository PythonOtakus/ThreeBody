# UE 常驻侧重定向流水线（`Tools/ue_ik_retarget.py`）

## 0. 边界

- 只在**已打开的唯一常驻 ThreeBody UE 5.9 编辑器**内运行（官方 MCP Python 执行或编辑器 Python 控制台）。脚本自身不启动/停止编辑器或 PIE、不编译、不调用 MCP、不改 Source/Config、不使用 subprocess/系统命令。
- 默认模式 `probe`（只读）：只加载检查资产、调用 `validate_retargeter` 读取报告、检查已安装文件哈希，写 `Saved/MotionTransfer/Reports/<stamp>_probe/probe.json`，**不创建/保存/删除任何资产**。
- 写操作仅在 `MOTION_TRANSFER_MODE=apply` 或显式调用 `run_apply(...)` 时发生。

## 1. 资产与接口（UE 5.9 源码核实）

- 官方接口：`unreal.IKRetargetBatchOperation.run_batch_retarget_with_results(FIKRetargetBatchOperationInputs)`（`IKRetargetBatchOperation.h`，PythonCallable，逐资产返回 `source_asset / retargeted_asset / status / reason`；失败时抛脚本错误）。
- 重定向器控制器：`unreal.IKRetargeterController.get_controller(rtg)`，方法 `set_ik_rig`、`assign_ik_rig_to_all_ops`、`set_preview_mesh`、`auto_map_chains(EXACT, bForceRemap)`、`validate_retargeter`、`set_retarget_op_enabled`、`add_default_ops`、`auto_align_all_bones`、`get_chain_map`。
- 动画数据/采样：`unreal.AnimationBlueprintLibrary`（`remove_all_animation_notify_tracks`、`remove_bone_animation`、`set_root_motion_enabled`、`set_is_root_motion_lock_forced`、`set_root_motion_lock_type`、`extract_root_track_transform`、`get_num_frames`、`get_animation_notify_track_names`）；`unreal.AnimPoseExtensions`（`get_anim_pose_at_frame`、`get_bone_names`、`get_bone_pose`、`get_curve_names`、`get_curve_weight`、`is_valid`）。
- 枚举：`RetargetSourceOrTarget.SOURCE/TARGET`、`AutoMapChainType.EXACT`、`RetargetAutoAlignMethod.CHAIN_TO_CHAIN`、`RootMotionRootLock.ZERO`、`AnimDataEvalType.COMPRESSED/RAW`、`AnimPoseSpaces.WORLD`。
- 重定向器创建：`EditorAssetLibrary.duplicate_asset(template, dest)` 复制 GASP `RTG_UEFN_to_UE5_Mannequin`（保留其 Pelvis Motion / FK / Speed Planting / Align Pole Vector / Offset Goals / Blend To Source / Curve Remap 调优）到 `/Game/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny`，再用控制器把目标 IK Rig 换成项目 `IK_SKM_Manny_Simple` 并 `assign_ik_rig_to_all_ops(TARGET, ...)`。`IK_UEFN_Mannequin` 与项目目标 IK Rig 的链名一致（Head/Spine/Clavicle/Pinky/FootIK/HandIK）。
- 若复制重定向器在 `validate_retargeter(SKM_UEFN_Mannequin, SKM_Manny_Simple)` 后不 ready，先禁用 `ops_that_cannot_run`（如目标 IK Rig 无 Solver 时的 Run IK Rig）并重验；仍不 ready 则回退：清空 op → 设源/目标 IK Rig → `add_default_ops()` → 精确链映射 → `auto_align_all_bones(TARGET, CHAIN_TO_CHAIN)` → 再验证。失败则中止并保留报告，不产生半成品输出。

## 2. 小批次与回退

- 试点 22 条按清单 `pilot_batch` 分 6 批（默认 `batch_size=4`，可 `MOTION_TRANSFER_BATCH_SIZE` 调整 1–8）。
- 每批调用一次 `run_batch_retarget_with_results`，`include_referenced_assets=False`、`prefix="MT_"`、`target_path="/Game/Guard/MotionTransfer/Anims"`、`overwrite_existing_files=False`（默认）。
- 批异常或返回数量不足 → 该批自动降级为逐条单件批重试；单件仍失败只记录该条 `failed_batch`，不影响其他片段。
- 单条失败阶段细分：`not_installed` / `installed_hash_mismatch` / `skipped_existing` / `skipped_load_failed`（Tier B 门控跳过）/ `failed_load` / `failed_skeleton` / `failed_assetdata` / `failed_retarget` / `failed_output_load` / `failed_postprocess`。
- 已有输出默认跳过；`MOTION_TRANSFER_OVERWRITE=1` 才允许覆盖（账本标记 `pre_existing`，回滚不会删除既有输出）。

## 3. 临时源副本与通知存根

1. 安装器把清单内动画与支撑资产按原 `/Game` 相对路径复制进 `Content`（不覆盖既有文件）。
2. `apply` 前为 Tier A 引用的 5 个 Foley 通知在 `/Game/Blueprints/AnimNotifies/` 创建最小 `AnimNotify` 蓝图存根（若已存在则不创建也不删除）。
3. 对每条选中源动画：校验安装副本 SHA-256 → 加载为 `AnimSequence`（Tier B 加载失败即跳过）→ `remove_all_animation_notify_tracks` → 保存。此时源副本不再引用任何蓝图通知/PoseSearch/PSD。
4. 批重定向完成后（无论成功/异常，`finally`）：删除本次临时源动画副本与本次创建的存根，并仅清理因此变空的目录（`--keep_temp`/`MOTION_TRANSFER_KEEP_TEMP=1` 可保留）。

## 4. 去根漂移（重定向输出后处理）

GASP 源动画多为 `bEnableRootMotion=True`，若直接用于主线 `AnimationSingleNode` 可能产生根位移/漂移。对每个重定向输出：

1. **先采集**：按帧采样 `extract_root_track_transform`（180 点上限），记录原始根轨迹、净 XY 位移、路径长度、平均速度、Z 范围（写入报告，可用于速度校准）。
2. `remove_all_animation_notify_tracks` 清除复制来的通知轨道。
3. `remove_bone_animation(seq, "root", bIncludeChildren=False, bFinalize=True)` 移除 root 轨道，root 恒为参考姿势（原点）。
4. `set_root_motion_lock_type(RootMotionRootLock.ZERO)`、`set_is_root_motion_lock_forced(True)`、`set_root_motion_enabled(False)`，保存。
5. 保存后回读 `is_root_motion_enabled`、`is_root_motion_lock_forced`、`get_root_motion_lock_type`，并在运动提取中验证 root 的 `drift_max_xy_cm / net_xy_cm / z` 接近 0（阈值建议 ≤0.01–0.05 cm）。

这样即使后续有人重新开启 root motion，root 轨道也已不存在，不会把源位移带回姿态；同时 `pelvis` 保留原地周期运动。

## 5. 足接触相位与高度数据提取

对每个输出序列：
- 采样：`AnimPoseExtensions.get_anim_pose_at_frame`，优先 `AnimDataEvalType.COMPRESSED`（贴近运行时），无效时回退 `RAW`；`evaluate_curves=True`、`extract_root_motion=False`、`incorporate_root_motion_into_pose=False`。帧步长使样本 ≤360，并包含首尾帧。
- 骨骼（组件空间 `AnimPoseSpaces.WORLD`）：`root`、`pelvis`、`foot_l`、`foot_r`、`ball_l`、`ball_r`。
- 曲线：`contact_l`、`contact_r`、`movedata_speed`、`phase`、`enable_warping`（大小写不敏感匹配 `AnimPose.get_curve_weight`）。
- 每片段输出 `Saved/MotionTransfer/Reports/<run_id>/<clip_id>.json`：
  - `summary.root`：根漂移/净位移/Z 范围（验证去根漂移）；
  - `summary.pelvis`：高度 min/avg/max、XY 跨度、首尾接缝；
  - `summary.feet.foot_l/foot_r`：高度 min/avg/max；接触来源（`curve:contact_l/r` 阈值 >0.5，或无曲线时高度阈值 min+2.5cm）；接触占空比；接触区间 `[start,end]` 秒；接触期平均高度；接触期最大/平均水平滑移速度；首尾接缝；逐样本接触标志；
  - `summary.movedata_speed` / `phase`：avg/min/max；
  - `samples[]`：逐样本时间、骨骼坐标（4 位小数）、曲线值，供离线对比/画图。
- 汇总写入 `Saved/MotionTransfer/Reports/<run_id>/motion_summary.json`，含 `counts`、各输出摘要、`speed_hints`（`movedata_speed_avg` 与 `pre_root_avg_speed_cm_s`）供 `make_config_patch.py --motion-report` 选用。

## 6. 低开销与生命周期

- 单次 apply 仅在编辑器 Python 中顺序处理小批次；不重启编辑器、不打开独立窗口/PIE、不编译、不加载 PoseSearch 插件、不复制音频链。
- 无 `UCLASS/USTRUCT`、无反射/持久布局改动、无模块级静态缓存或析构逻辑；脚本为单次执行过程式 Python，运行结束不保留跨 PIE 引用。
- 运行前后 `Content` 持久新增仅：支撑资产（15 个文件，9,784,545 B ≈ 9.3 MiB，供重定向器/源网格复用）+ 重定向输出 `Anims/MT_*`（按片段）+ 重定向器资产（约 40 KiB）；临时源副本与存根已清理，重启后无需挂载/重跑脚本即可直接使用输出资产。
- 账本：`Saved/MotionTransfer/Runs/<run_id>/ledger.json` 记录创建的重定向器、输出、存根、跳过/失败与清理结果；`summary.json` 记录结果。`run_rollback(run_id)` 仅删除账本内、位于 `/Game/Guard/MotionTransfer/` 或本次创建的存根路径的资产，`pre_existing` 项拒绝删除。

## 7. 直达 SK_Guard 评估模式

`MOTION_TRANSFER_TARGET=guard`（或 `run_apply(target_mode="guard")`）使用目标 IK Rig `/Game/Guard/Characters/Guard/IK_Guard`、目标网格 `SK_Guard`、输出 `/Game/Guard/MotionTransfer/Anims_Guard`、重定向器 `RTG_UEFN_to_Guard`。由于现有 `ABP_Guard` 是 `RetargetPoseFromMesh` 模式（从源网格姿态重定向到 `SK_Guard`），该模式只作为直达 `SKEL_Guard` 的评估资产，不会自动被 `ABP_Guard` 播放；默认主路径仍是重定向到 `SK_Mannequin` 后经 `ABP_Guard + RTG_Guard` 生效。
