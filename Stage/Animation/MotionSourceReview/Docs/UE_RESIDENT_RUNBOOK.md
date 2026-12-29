# 后续常驻 UE 运行手册（尚未执行）

> 本手册供**用户后续授权的同一常驻 UE 5.9 会话**使用。本离线阶段没有连接 UE MCP、没有执行以下内容、没有启动或操作任何 UE/独立窗口。不要启动新编辑器、不要重启/关闭现有 `UnrealEditor`。

## 0. 执行前人工/宿主检查（必须）

1. 常驻编辑器仍是同一个 PID（上次记录 PID 11876，运行前以实际为准），**PIE=false**；脚本本身不能强制探测 PIE，宿主必须先行确认并拒绝在 PIE 中执行。
2. 运行前确认没有未保存的 dirty Content/Map；本工具不保存其它包、不碰地图，但避免在脏状态误操作。
3. 仅使用官方 MCP `execute_python`（或编辑器 Python 控制台）在常驻进程内执行；不要用独立 Python 调 `import unreal`。
4. 先只读备份/记录 `Content/Guard/MotionSourceReview/` 与 `Content/Guard/MotionTransfer/Anims/` 当前状态哈希（可选，脚本账本也会记录自己创建的资产）。
5. 确认以下只读资产存在：`Content/Guard/MotionTransfer/Rigs/RTG_UEFN_to_Manny.uasset`、`Content/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.uasset`、`SKM_UEFN_Mannequin`、`SKM_Manny_Simple`；运行前 preflight 的 `validate_retargeter` 会再验就绪。
6. 运行前离线 `python Stage/Animation/MotionSourceReview/Tools/verify_bundles.py` 应为 PASS；manifest 与 `bundle_index.json` 的 `selection_sha256` 一致（preflight 也会检查）。
7. **环境变量清理**：常驻编辑器 Python 进程的 `os.environ` 可能在多次 execute 间保留。每次切换模式前显式清除不用的变量（尤其 `MSR_ONLY`、`MSR_POLICY_OVERRIDE`、`MSR_FULL_JUMPLAND`、`MSR_KEEP_SOURCES`、`MSR_LEDGER`、`MSR_SOURCE_ROOT`、`MSR_OUTPUT_ROOT`），避免沿用上一步的子集/覆盖策略。

## 1. 入口模板与输出命名

宿主已有的官方 MCP Python 执行器发送以下代码（由用户后续执行；本阶段未发送）：

```python
import os, runpy
for k in ("MSR_ONLY", "MSR_POLICY_OVERRIDE", "MSR_FULL_JUMPLAND", "MSR_KEEP_SOURCES", "MSR_LEDGER",
          "MSR_SOURCE_ROOT", "MSR_OUTPUT_ROOT"):
    os.environ.pop(k, None)  # 清理可能残留的旧选项；需要时再按下文显式设置
os.environ["MSR_MODE"] = "preflight"          # 先 preflight；确认 ok=True 后再改 "apply"
os.environ["MSR_RUN_TAG"] = "pre01"
runpy.run_path(r"E:/Projects/ThreeBody/Stage/Animation/MotionSourceReview/Tools/ue_rebuild_retarget.py", run_name="__main__")
```

脚本无模块级 UObject 缓存；每次运行从磁盘读真实 bundle 索引并校验 sha256。`tag` = `YYYYMMDD_HHMMSS` +（若设置 `MSR_RUN_TAG` 则 `_<run_tag>`）。各模式写出：

| 模式 | 报告 | 账本 |
|---|---|---|
| `preflight` | `Stage/Animation/MotionSourceReview/Reports/resident_preflight_<tag>.json` | 无 |
| `apply` | `Reports/resident_<tag>/preflight.json`、`summary.json`、逐条 `<clip_id>.verify.json` | `Runs/resident_<tag>_ledger.json` |
| `promote` | `Reports/resident_promote_<tag>/summary.json` | `Runs/resident_promote_<tag>_ledger.json` |
| `cleanup` | `Reports/resident_cleanup_<tag>/summary.json` | 无（读取指定/最新账本） |

## 2. 推荐步骤

### Step A — `preflight`（只读，不创建任何资产）

设置 `MSR_MODE="preflight"`、`MSR_RUN_TAG="pre01"`（其余选项清理），预期：

- 控制台 `MSR_PREFLIGHT ok=True clips=16 errors=0`；
- 报告 `Reports/resident_preflight_<stamp>_pre01.json`：`api_checks` 全 true，`pipeline_assets.retargeter.validation.is_ready=true`，`plan` 16 条，`collisions` 为空；
- 如果 `api_checks` 有 false 或 retargeter 校验失败：停止，不要继续 apply，把报告反馈再调整脚本/环境；
- 若报告显示 `selection_manifest.json changed after bundle build`：先在离线重跑 `build_bundles.py` 与 `verify_bundles.py`。

### Step B — 先小批 `apply`（建议 2–4 条关键片段试水）

建议先验证覆盖各分支的 4 条：
- `Run_Loop_F`（官方真前向跑，rootless 后处理，5 条曲线含 cubic/linear `enable_warping`）
- `Run_Start_F_Lfoot`（preserve_root + 5 曲线 + root 方向/yaw=0 检查）
- `Stand_Turn_090_L`（preserve_root + 阶跃曲线 `enable_turninplacesteering` + root yaw -90° 检查）
- `Jump_Land_Core`（带裁剪 15..115，无曲线，rootless）

```python
os.environ["MSR_MODE"] = "apply"
os.environ["MSR_ONLY"] = "Run_Loop_F,Run_Start_F_Lfoot,Stand_Turn_090_L,Jump_Land_Core"
os.environ["MSR_RUN_TAG"] = "pilot01"
# 其余 MSR_* 选项按第 0 节清理
```

检查 `Reports/resident_<stamp>_pilot01/summary.json` 与 `Reports/resident_<stamp>_pilot01/preflight.json`：
- `ok=true`、`counts.verified_outputs=4`、`failed=[]`、`counts.requested=4`；
- 每条的 `Reports/resident_<stamp>_pilot01/<clip_id>.verify.json` 中 `ok=true`：
  - rootless：`root_motion_enabled=false`、`root_motion_lock_forced=true`、`root_motion_lock_type` 含 `ZERO`，`has_root_bone_track=false`，root 姿态 `root_pose_max_abs_cm <= 0.05`，通知轨 ≤1 且事件空，曲线集合匹配，帧数/长度匹配；
  - preserve_root：`root_motion_enabled=true`、`root_motion_lock_forced=true`、`root_motion_lock_type` 含 `REF_POSE`，`root_direction_dot_vs_source >= 0.95`、`root_net_ratio_vs_source` 在 0.90–1.20（预期约 1.03x），若有 yaw 变化则实际 `root_yaw_change_actual_deg` 与源期望差 ≤15°；
- `_Src` 中 4 条临时 clean source 已被 `delete_asset` 清理（以报告/账本与 `EditorAssetLibrary.does_asset_exist` 为准）；
- 账本 `Runs/resident_<stamp>_pilot01_ledger.json` 记录 owned 的 clean_source（已删）与 output（存在）。

### Step C — 全量 `apply`（pilot 成功后）

脚本 preflight 会因已有 pilot 输出冲突而**拒绝覆盖**（安全）。两种选择：
- **方案 1（推荐）**：先对 pilot 账本执行 `cleanup` 删除 pilot 输出，再全量 `apply` 一次：

```python
os.environ["MSR_MODE"] = "cleanup"
os.environ["MSR_RUN_TAG"] = "cleanup_pilot01"
os.environ["MSR_LEDGER"] = r"E:/Projects/ThreeBody/Stage/Animation/MotionSourceReview/Runs/resident_<stamp>_pilot01_ledger.json"
# 清理完成后清除临时选项，再全量 apply：
os.environ.pop("MSR_ONLY", None)
os.environ.pop("MSR_LEDGER", None)
os.environ.pop("MSR_POLICY_OVERRIDE", None)
os.environ.pop("MSR_FULL_JUMPLAND", None)
os.environ.pop("MSR_KEEP_SOURCES", None)
os.environ["MSR_MODE"] = "apply"
os.environ["MSR_RUN_TAG"] = "full01"
```

- **方案 2**：保留 pilot 4 条，仅 apply 剩余 12 条（设置 `MSR_ONLY` 为以下逗号列表）：
  `Stand_Idle_Relaxed,Walk_Loop_F,Walk_Start_F_Lfoot,Walk_Stop_F_Lfoot,Run_Stop_F_Lfoot,Run_Turn_L_090_Lfoot,Run_Pivot_F_B_Lfoot,Jump_Start,Stand_to_Crouch,Crouch_to_Stand,Crouch_Stop_F_Lfoot,Crouch_Loop_F`

预期：`MSR_APPLY_DONE ok=True verified=16/16 failed=0`，报告目录 `Reports/resident_<stamp>_full01/`（`summary.json` 与 16 个 `<clip_id>.verify.json`），账本 `Runs/resident_<stamp>_full01_ledger.json`；`Content/Guard/MotionSourceReview/Anims` 新增 16 个 `MSR_*.uasset`；`_Src` 资产清零（目录仅在不含文件时自动尝试移除）。

如果某条在 clean source verify / retarget / output verify 失败：
- 查看 `summary.json` 的 `failed`、`outputs` 与账本 `batches`/`clean_sources`、逐条 verify 文件；
- 失败的 own 临时源/输出保留在 ledger；可显式指定该 ledger 执行 cleanup 后修复再试；
- 不要手工覆盖现有 `MT_*` 或其它会话资产。

### Step D — 可选 `promote`（只影响现有运行时已写死候选路径）

仅在 Step C 全部通过、Jump/Land 输出为默认 rootless 策略（不要用 `MSR_POLICY_OVERRIDE=preserve_root`）、且你决定让现有 `ThreeBodyHeroGait.inl` 的可选 Jump/Land overlay 能找到候选时执行。**promote 不会修改 `runtime_tuning.json`、C++、ABP 或旧 33 条成品**；只复制两条输出并拒绝覆盖已存在目标。它固定读取 manifest 默认隔离输出路径 `/Game/Guard/MotionSourceReview/Anims`（若 apply 改过 `MSR_OUTPUT_ROOT`，不要用 promote）：

```python
os.environ["MSR_MODE"] = "promote"
os.environ["MSR_RUN_TAG"] = "promote01"
# 清理 MSR_ONLY / MSR_LEDGER / MSR_POLICY_OVERRIDE / MSR_FULL_JUMPLAND 等
```

映射（与 `selection_manifest.json` 的 `promotion_map` 相同）：
- `/Game/Guard/MotionSourceReview/Anims/MSR_M_Relaxed_Jump_F_Start_Stand_Lfoot` → `/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_F_Start_Stand_Lfoot`
- `/Game/Guard/MotionSourceReview/Anims/MSR_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot` → `/Game/Guard/MotionTransfer/Anims/MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`

预期：`MSR_PROMOTE_DONE ok=True promoted=2 errors=0`；报告 `Reports/resident_promote_<stamp>_promote01/summary.json`，账本 `Runs/resident_promote_<stamp>_promote01_ledger.json`。两条均为 rootless/无通知/目标路径正确。若源不存在或目标已存在，promote plan 预检会直接报错并中止；此时不要强删，先确认归属。
- 现有运行时的 `GaitCollectRolePaths()` 已写死这两个路径名；`PickSequence()` 会跳过 `HasRootMotion()==true` 的片段，所以必须保持 rootless（工具默认就是）。
- Jump/Land overlay 实际启用/`hold_sec` 等由用户后续在 `Saved/GaitStudio/runtime_tuning.json` 或运行时调优中决定；不在本工具范围。
- 其余 14 条为后续运动状态机/过渡接入准备的隔离资产，不自动被现有 ABP 引用。

### Step E — 可在同一 UE 内追加的验证（不改资产）

建议随后由用户在常驻编辑器内只读检查（可用官方 `AnimationLibrary` / `AnimPoseExtensions`，风格参考 `Saved/MotionExtra/Backups/.../ue_final_verify.py`）：

1. 逐条加载 `/Game/Guard/MotionSourceReview/Anims/MSR_*`：class=AnimSequence、skeleton=`SK_Mannequin`、`get_play_length`/`get_num_frames` 与 `summary.json` 一致；`is_root_motion_enabled`/`is_root_motion_lock_forced`/`get_root_motion_lock_type` 与 policy 一致；`get_animation_curve_names` 与 `curves` 一致；`get_animation_notify_events` 空。
2. 对 `MSR_M_Relaxed_Run_Loop_F` 取 COMPRESSED/RAW pose 0/中/末帧，检查去 root 后原地 `foot_l/foot_r/ball` 与骨盆朝向；确认再套 `RTG_Guard` 到 `SK_Guard`（既有重定向链/ABP）时视觉朝前、无 ±45° 斜跑。
3. 在 Selected Viewport PIE 或资产预览中（用户后续自行执行）观察：
   - 官方 Run/Walk/Crouch/Fall 循环与既有 33 条 `MT_*` 的脚底高度、滑步、摆臂；
   - `MSR_Run_Start` + `MSR_Run_Loop`、`MSR_Run_Turn` + loop 的 0.1–0.2s 交叉淡化；`MSR_Run_Stop` 的急停与回 idle 融合；
   - `MSR_Stand_Turn_090_L` 的 root yaw 是否在 root-motion-aware 播放/胶囊旋转下正确；
   - `MSR_Stand_to_Crouch` / `MSR_Crouch_to_Stand` 与深蹲 Break 的衔接、是否需缩短 2.5s 尾部；
   - 若 promote 并启用 overlay：`jump_start`/`land` 对 FallLoop 的短融合、`hold_sec` 调参；不要直接使用未测 tuning。
4. 读取 `Saved/Logs` 检查新增资产无缺包/警告；如有 `EnsureDependenciesAreLoaded` 导入 user-data 提示应与既有输出同类良性提示（待实机确认）。

## 3. 回滚/清理

### 3.1 删除本次隔离输出与临时源

```python
os.environ["MSR_MODE"] = "cleanup"
os.environ["MSR_RUN_TAG"] = "cleanup01"
os.environ["MSR_LEDGER"] = r"E:/Projects/ThreeBody/Stage/Animation/MotionSourceReview/Runs/resident_<stamp>_full01_ledger.json"
```

- 只删除账本 `created_assets` 中 `owned=true` 且 `kind in (clean_source, output, promoted_output)` 的资产，包路径还必须在 `/Game/Guard/MotionSourceReview/` 下或 manifest `promotion_map` 目标集合中，否则记录错误并拒绝；
- 每项用官方 `EditorAssetLibrary.delete_asset` 并复查 `does_asset_exist=false`；报告写 `Reports/resident_cleanup_<tag>/summary.json`；不提供 `MSR_LEDGER` 时默认取 `Runs/` 下最新 `resident_*_ledger.json`（建议始终显式指定）；
- 若 promote 过，用 promote 账本（`Runs/resident_promote_<stamp>_..._ledger.json`，或看 promote 报告里的 `ledger` 字段）再 cleanup 只会删两条已 promote 的 `MT_*` Jump/Land，不触碰旧 33 条 `MT_*`；
- 不要手工删除无账本归属的资产；现有 33 条成品、retargeter、支撑资产不属本次所有权，cleanup 永远不会删它们；
- 空目录 `Content/Guard/MotionSourceReview/` 可能残留（无 `.uasset` 文件）；如需要由用户确认空目录后删除。

### 3.2 完整回退到本阶段前

1. `cleanup` 所有本次账本（isolated / promote）。
2. 校验 `Content/Guard/MotionTransfer/Anims/` 中既有 33 条哈希与 `Saved/MotionTransfer/Backups/.../protected_assets_sha256.json` 一致（若期间无其它会话改动）。
3. 删除/归档 `Stage/Animation/MotionSourceReview/Reports/resident_*`、`Runs/resident_*` 或整个 `Stage/Animation/MotionSourceReview/`（如用户确认撤回本批离线准备）。
4. 本阶段离线没有向 `Content/` 写入任何文件；以上 cleanup 只针对**未来**实机 apply/promote 产生的资产。

## 4. 可选覆盖参数（谨慎，用于对比实验而非默认）

- `MSR_ONLY=clip_id,clip_id`：只选择 manifest 中指定片段；未知 id 会在 preflight 报错。
- `MSR_FULL_JUMPLAND=1`：仅对 `Jump_Land_Core` 忽略 [15,115] 裁剪，输出官方完整帧 0..115（115 帧间隔 / 116 键 / 3.8333s）rootless（默认裁剪输出 100 帧 / 101 键 / 3.3333s）。注意全片前 0.5s 含 +4.74m 空中下落段，若用于 `bJustLanded` overlay 会出现前段悬空/姿态预落；默认裁剪版更符合落地用途。该片段无曲线，故覆盖安全。
- `MSR_POLICY_OVERRIDE=preserve_root`：对所有选中片段输出改为保留 root（含默认 rootless 的循环/Jump）。可用于离线/UE 研究 root motion，但会令 `HasRootMotion()==true`，现有 `PickSequence` 会拒绝；也会使 Jump/Land 无法通过 promote 的 rootless 校验。
- `MSR_POLICY_OVERRIDE=remove_root_zero_lock`：对所有选中片段强切 rootless。可生成 Start/Stop/CrouchStop 的原地探索版；**Turn/Pivot 的 root yaw/转向会丢失**（局部姿态无整体转向），不要把它当完整转向 clip。
- `MSR_KEEP_SOURCES=1`：保留 `_Src` 临时 clean source（仅排障；账本 cleanup 可删除）。
- `MSR_BATCH_SIZE`（默认 2，脚本钳制到 1..2）。
- `MSR_OUTPUT_ROOT`/`MSR_SOURCE_ROOT`：必须位于 `/Game/Guard/MotionSourceReview/` 下（脚本硬性检查），不能指向 live `MotionTransfer` 目录；promote 固定使用 manifest 默认输出根。

## 5. 预期可能的实机偏差与处置

| 现象 | 可能原因 | 处置 |
|---|---|---|
| preflight `api_checks` 缺项 | 当前 Python 暴露名与上次会话不同（如 `get_animation_notify_event_names`、`FrameRate` 构造） | 把报告反馈，仅调整工具按实际 API；不要改用独立窗口或未知插件 |
| preflight 因哈希/碰撞失败 | manifest 改过未重建；或上次运行残留输出 | 离线重跑 `build_bundles.py` + `verify_bundles.py`；冲突时确认账本归属后显式 cleanup，勿覆盖已有资产 |
| 行为不符预期（只跑了几条/策略不对） | 常驻 Python 进程残留了上一步 `MSR_ONLY`/`MSR_POLICY_OVERRIDE`/`MSR_FULL_JUMPLAND` 等环境变量 | 每次运行前按第 0 节清理所有不用的 `MSR_*` 变量 |
| clean source 创建后 verify 长度/帧数不对 | `set_frame_rate`/`set_number_of_frames` 在新模型上的重算行为差异（项目默认帧率非30等） | 看 `preflight.json`、verify 错误；用官方 `get_play_length`/`get_num_frames` 实测后调整调用顺序（如直接 `set_play_length` 等价） |
| `add_bone_curve('VB hand_l_prop_01')` 返回 False | 虚拟骨不在 `FindBoneIndex` FinalNameMap 或 Python 化差异 | 先确认骨架 Final bones；离线可改为仅保留 91 原始骨（虚拟骨由引擎计算）并重生成 bundle，不影响人形 retarget 目标 |
| clean source 姿态检查 >0.5cm | 源桥接数据/DataModel 评估语义差异或 root 锁行为 | 看具体骨/帧误差；用已加载官方 33 条输出做同法实测比对；不要放宽阈值掩盖问题 |
| 重定向后曲线集合不一致（少 `enable_warping`/`steeringtargettime` 等） | `RTG_UEFN_to_Manny` 的 Curve Remap 未复制某些未注册/辅助曲线 | 记录缺失曲线；用 `AnimationLibrary.add_curve + add_float_curve_keys` 从 bundle 的 output_keys 补回（bundle 含精确键），再保存校验；不要伪造曲线 |
| preserve_root 输出 root 净位移/方向不适合 | 重定向比例换算或 batch 设置不同 | 看 verify `pre_root_motion`/ratio/dot；source UEFN→Manny 既有比例约 1.03x；若方向反/为0，检查重定向器 root 设置与源 clean root 标志 |
| `get_animation_track_names` 不含/含 root 与预期不符 | `AnimationSequencerDataModel` 输出 GetBoneTrackNames 基于控制通道的返回差异 | 以 `remove_bone_animation` 实际执行结果与 root 姿态/锁定+rootless flag 为准；报告错误后调整校验逻辑 |
| Jump/Land overlay 在 PIE 中滑入/跳变 | 与既有 FallLoop 姿态差 16–33cm、hold/blend 未调 | 维持 overlay 默认关闭；在 `runtime_tuning` 短融合/调 `hold_sec` 并用 LocomotionQA 对比，不通过则回退不推广 |
| 长尾 Stop/Crouch 过渡显得拖 | 官方动作稳定尾较长（Stop 到根停后仍缓冲，CrouchTransition 全片 2.5s） | 用 `Montage_Stop`/BlendOut 在 root 停止或到位后退出，或后续授权追加真实帧裁剪版本；不要合成假帧 |
