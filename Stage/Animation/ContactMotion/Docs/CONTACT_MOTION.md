# ContactMotion · 玩家主角蹲伏穿地调查与最小接入包（离线准备，待合入/实机验证）

> 独占目录：`Stage/Animation/ContactMotion/`。本阶段**未操作 UE / 编辑器 MCP / 桌面 / PIE / 独立进程**，未编译，未修改 `Source/`、`Content/`、`Config/`、`Saved/`、`Tools/`、`.uproject`、其它 Stage、引擎或 ASSETMCP 安装；未执行 git 提交/清理/上传/读凭据/付费。所有产物均在 `Stage/Animation/ContactMotion/`。
> 已修复的站姿资产样本（`ABP_GuardGaitSource`、`BS_GuardGaitStand`、`MM_Idle`）**未改动**，并准备了重建脚本副本与防回退校验。

## 1. 一句话结论

主动 C 蹲伏时腿陷进地面、骨盆仅 22.89cm，不是胶囊/VisualRoot 基准错误，而是 **当前深蹲动画片段 + 两级重定向畸变叠加**：官方 `M_Neutral_Crouch_Idle_Loop` 源本身正常（骨盆 43.44cm、膝 55/39°、球骨 3.17/3.18cm），但已转 `MT_M_Neutral_Crouch_Idle_Break_v01` 已被压到骨盆 36.54cm、膝 23/19°、脚抬高 9–15cm；实机 Body 再经 `ABP_Guard + RTG_Guard`（`Run IK Rig` 启用，`IK_Guard` FBIK `RootBone=pelvis / RootBehavior=Free`）把骨盆进一步拉低到 **21.45cm（均值 22.89）**、膝 **5.75°/23.88°**、**右小腿骨 `calf_r` 低于地面 7.31cm（最坏 -7.76cm）**。同时蹲待机（22.89cm）与蹲行（约 65.44cm）有约 42.5cm 高度差，原 C++ 只有 0.28/0.30s Montage 淡入淡出、没有站↔蹲过渡；旧验收只看“骨盆下降 ≥25cm”漏判了穿地。

## 2. 关键实测数据（全部来自现有真实数据）

| 数据源 | 骨盆 Z (cm) | 膝伸展角 L/R (°) | 球骨 L/R (cm) | 脚踝 L/R (cm) | 小腿骨 calf_r (cm) | 备注 |
|---|---:|---:|---:|---:|---:|---|
| 官方源 `M_Neutral_Crouch_Idle_Loop`（UEFN，root-relative） | 43.44 | 55.0 / 39.0 | 3.17 / 3.18 | 9.54 / 15.55 | 24.0 | 正常深蹲 |
| 现有 `MT_M_Neutral_Crouch_Idle_Break_v01`（SK_Mannequin） | 36.54 | 23.3 / 18.7 | 8.49 / 13.60 | 18.71 / 30.20 | 12.3 | 已畸变：脚抬高、腿折叠 |
| 现有实机 Body 蹲待机（PIE `samples_crouch_idle.json`，n=12） | **22.89**（min 21.45） | **5.75 / 23.88** | 11.47 / 13.93 | 23.22 / 29.84 | **-7.31（min -7.76）** | 右小腿低于地面，截图截断 |
| 实机站立（修复后 `samples_idle_front.json`，n=25） | 102.45 | 156.56 / 158.75 | +0.74 / +0.75 | 9.61 / 9.87 | 48.3 | 原生 MM_Idle，不退化 |
| 官方源 `M_Neutral_Crouch_Loop_F`（高位蹲行） | 68.38 | 98.5 / 99.8 | 均 6.52 / 5.88（接触低点 2.3/2.4） | 14.2 / 13.9 | — | 225.0cm/s，root +832.5cm |
| 官方源 `Stand_to_Crouch` / `Crouch_to_Stand` | 51.22 均 / 86.59 均 | 站↔蹲 | 3.0–7.1 | — | — | 2.5s，root=0，脚接地 |
| 官方源 `Crouch_Stop_F_Lfoot` | 53.42 均 | 由高位到深蹲 | — | — | — | **preserve_root，+477.62cm/5s** |

- **胶囊/脚底基准正确**：`ThreeBodyCharacter` 初始胶囊 34×88，`ACharacter::Crouch` 默认 `bCrouchMaintainsBaseLocation=true` 把胶囊缩到半高 40 并把胶囊中心下移 48cm，胶囊底仍在地面；PIE 站立 actor_z=1158.8、蹲伏 actor_z=1110.8、`ground_z=actor_z-caph=1070.796` 两者一致，root 骨世界 Z=1070.796，`VisualRoot` 每帧 `-HalfH` 贴地。不是 VisualRoot 重复扣 48/88。
- **Source/Body 相对变换**：Source（SKM_Quinn_Simple，SK_Mannequin）挂 VisualRoot，yaw -90°、scale 1；Body（SK_Guard）相对 Source 为零，由 `ABP_Guard` 的 `RetargetPoseFromMesh` 经 `RTG_Guard`（SK_Mannequin→SK_Guard）重定向。
- **RTG_Guard 实测 op**：`Pelvis Motion`（按目标/源参考骨盆高度 105.23/95.897=1.0973 比例缩放）、`Retarget FK Chains`（20 链、平移 None）、`Retarget IK Goals` 关闭、**`Run IK Rig` 开启**、`Root Motion`、`Remap Curves`。`IK_Guard` 求解器：`RootBone=pelvis`、`Iterations=20`、`RootBehavior=EPBIKRootBehavior::Free`、`bAllowStretch=false`、`GlobalPullChainAlpha=0.0`，4 个 effector（`ball_l/ball_r/hand_l/hand_r`）。自由根让 FBIK 在极限深蹲时把骨盆/脊柱/头拉低 12–18cm 并把右小腿压到地下。
- **MT 上游重定向同样有畸变**：`RTG_UEFN_to_Manny` 的 `Run IK Rig` 用 `IK_SKM_Manny_Simple`（同样 `RootBone=pelvis / RootBehavior=Free`）且多开了 BlendToSource/OffsetGoals/SpeedPlanting/PoleVector；深蹲 `MT_*` 已被压 6.9cm 并抬脚 9–15cm。仅换新动画但不修重定向仍会穿地/畸变。
- **高度差/切换**：蹲待机 22.89cm vs 蹲行实机约 65.44cm，差 42.55cm；原 C++ `Montage_Play` 0.28/0.30s 直接交叉淡化，无站蹲过渡。
- **根运动**：现有 33 条 MT 全部 rootless（移除 root 轨、锁 ZERO、`HasRootMotion=false`），`PickSequence` 明确拒绝 `HasRootMotion()`。官方 `Crouch_Stop_F_Lfoot` 为 preserve_root（+477.62cm / 5s，f66 root 才停），而胶囊 230→0 实际约 0.13s 刹停；直接去根播放会滑步 ~4.8m，保留根运动又需新增根运动消费，故**不直接接入**，蹲走停止改用原生 Montage 交叉淡化回深蹲待机。

## 3. 选片与拒绝项（官方 MotionSourceReview + 现有 33 条）

| 角色 | 选片（输出资产 `/Game/Guard/ContactMotion/Anims/`） | 理由/数据 |
|---|---|---|
| 蹲待机 | `CM_M_Neutral_Crouch_Idle_Loop`（官方 `M_Neutral_Crouch_Idle_Loop` 10s/300f，rootless） | 深蹲静止、root=0、骨盆 43.44、膝 55/39°、球骨 3.17/3.18 接地；有 contact/movedata 曲线；比 Break_v01..05 更长更稳 |
| 蹲行 | `CM_M_Neutral_Crouch_Loop_F`（官方 `M_Neutral_Crouch_Loop_F` 3.7s/111f，rootless） | 高位前向蹲行，源 225cm/s；contact/phase/movedata 曲线；头高 ≤106.7cm（缩放后 ~121cm）<1.68m 门；无 LookAt 辅助骨 |
| 站→蹲 | `CM_M_Relaxed_Transition_Stand_to_Crouch`（2.5s/75f，root=0） | 官方真实过渡；脚全程接地（球骨 3.0–7.1cm）；头在 f4（~0.13s）低于 168cm |
| 蹲→站 | `CM_M_Relaxed_Transition_Crouch_to_Stand`（2.5s/75f，root=0） | 反向真实过渡，f75 回到 Relaxed Stand Idle，原生淡出到 MM_Idle |
| 蹲停 | 不使用 `Crouch_Stop_F_Lfoot`；用原生 Montage 0.36s 混合从 `CrouchWalk` 回 `CrouchIdle` | `Crouch_Stop` preserve_root +477.62cm/5s，与当前 rootless 与 0.13s 刹停不匹配；去根会滑步 |
| 拒绝 | 旧 `MT_M_Neutral_Crouch_Idle_Break_v01/v04`、`MT_LookAtPOI_test_crouch_loop`、`Crouch_Start_F_Lfoot`、Tier-B 缺失 MT | 旧资产已畸变/穿地；Start/Stop 均 preserve_root；Tier-B 无输出 |

所有选中 4 条源动作本身均 root=0 或按 `remove_root_zero_lock` 去除 root（`Crouch_Loop_F` 官方 root +832.5cm，去除后原地循环），输出 `HasRootMotion=false`、锁 ZERO，符合当前 `PickSequence` 与 rootless Montage 路径。

## 4. 最小接入方案（资产 + 文本补丁，均未应用）

### 4.1 隔离资产工具（后续在常驻 UE 内执行，本阶段未运行）
`Tools/ue_contact_motion_assets.py`（官方 API：`duplicate_asset` / `IKRigSolverToolset` / `IKRetargeterController` / `IKRetargetOpToolset` / `AnimSequenceFactory` / `AnimationDataController` / `IKRetargetBatchOperation` / `AnimPoseExtensions`）：
- 只在 `/Game/Guard/ContactMotion/` 下创建：
  1. `Rigs/IK_Guard_ContactMotion`：复制 `IK_Guard`，FBIK `RootBehavior` 改为 `PIN_TO_INPUT`（根骨=pelvis 固定在 Pelvis Motion 输出，四肢仍 IK 解算，阻止骨盆被拉低）。
  2. `Rigs/RTG_Guard_ContactMotion`：复制 `RTG_Guard`，目标 IK Rig 指向 `IK_Guard_ContactMotion` 并 assign 到全部 op；保留 Pelvis Motion/FK/Run IK/Root Motion/Curve Remap。
  3. `Blueprints/ABP_Guard_ContactMotion`：复制 `ABP_Guard`，仅把 `AnimGraphNode_RetargetPoseFromMesh.IKRetargeterAsset` 指向 `RTG_Guard_ContactMotion`，编译保存。
  4. `Rigs/RTG_UEFN_to_Manny_ContactMotion`：复制 `RTG_UEFN_to_Manny`，仅启用 `Pelvis Motion + Retarget FK Chains + Remap Curves`，关闭 BlendToSource/OffsetGoals/SpeedPlantIK/RunIK/PoleVector，并把 Pelvis Motion 全局平移 offset 从 (0,0,-1) 设为 0。
  5. 用 4 个已验证官方 JSON bundle（`Data/bundles/`，3 条来自 MotionSourceReview 字节一致副本 + 新提取 `CM_M_Neutral_Crouch_Idle_Loop`）创建干净 UEFN 源 AnimSequence，用新干净重定向器小批（≤2）重定向，移除 root 轨/通知、锁 ZERO、校验后清理 `_Src`。
- 模式：`CM_MODE=preflight`（默认只读）/`apply`/`verify`/`rollback`；账本与报告写 `Stage/Animation/ContactMotion/Runs/<run_id>/`；拒绝 PIE 运行中写入；拒绝加载原始 `/Game/Characters/UEFN_Mannequin/Animations/...` 包。
- 本阶段**没有创建任何 .uasset**；创建后的真实 UE 行为需后续实机验收。

### 4.2 最小文本补丁（`Patches/`，均通过 `git apply --check`，未应用）
1. `01_threebody_hero_gait_contact_motion.patch` → **仅** `Source/ThreeBody/ThreeBodyHeroGait.inl`：
   - `GaitCollectRolePaths` 优先新路径 `/Game/Guard/ContactMotion/Anims/CM_*`（旧 MT 路径仅作缺失时最后回退）；新增 `stand_to_crouch`/`crouch_to_stand` 角色。
   - 新增原生 Montage 状态机：`CrouchEntering`（站→蹲 one-shot，近尾 0.10s 原生切到 `CrouchIdle/CrouchWalk`）→ `CrouchIdle ↔ CrouchWalk`（滞回 85/55cm/s + 0.06s 去抖，`Montage_Play` 原生 0.34/0.36s 交叉淡化）→ `CrouchExiting`（蹲→站 one-shot，近尾 0.18s 原生淡出到 ABP 站姿）；空中/落地蹲伏不误播站→蹲；移动中按 C 直接进入蹲行；不手工采样/混姿、不改世界 Z、不隐藏身体、不改物理胶囊。
   - 新增可选 `transition_blend_in_sec`/`transition_blend_out_sec`（默认 0.22s）；保留 `HERO_GAIT_LOAD/READY` 原字段并追加 `crouch_enter/crouch_exit`。
2. `02_threebody_hero_next_abp_contact_motion.patch` → `Content/Data/threebody-hero-next.json` 仅 2 行：Body 动画蓝图切到 `/Game/Guard/ContactMotion/Blueprints/ABP_Guard_ContactMotion(.ABP_Guard_ContactMotion_C)`，其余配置不动。
3. `03_runtime_tuning_contact_motion.patch` → `Saved/GaitStudio/runtime_tuning.json`：`assets.crouch_*` 元数据改为 CM 名称；`crouch.walk_natural_speed_cm_s` 232.44→**254.25**（225.0 × 105.23/93.119，按 SK_Guard/SK_UEFN 骨盆参考高度比例，rate@230=0.9046）；`blend_in/out` 0.28/0.30→**0.34/0.36**；新增 `transition_blend_in/out_sec` 0.22。若不合入此 JSON，C++ 仍可用旧 0.28/0.30 与新默认 0.22，但蹲行速度匹配略差。

- 与 `Stage/Animation/HemDynamics` **无接口冲突**：本包只改 `ThreeBodyHeroGait.inl`（HemDynamics 改 `ThreeBodyHeroGuardPass.inl` 的 include 与 `Apply(Body)` 两处），不触碰 GuardPass/Character；HemDynamics 补丁锚点仍唯一存在。
- **不增加 GPU/运行时物理**：不改胶囊尺寸/移动参数/布料/粒子/后处理/物理资产；`IK_Guard_ContactMotion` 仍为同一 FBIK（Iterations=20，仅 RootBehavior=PinToInput），无额外求解器；仅新增 4 条小型 AnimSequence 与几个小型复制资产，内存略增、每帧动画/重定向开销不变。

### 4.3 合入/回滚（由后续调度会话在常驻 UE 执行；本阶段未执行）
```powershell
# 0) 离线复核（只读，仅刷新 Stage/Animation/ContactMotion/Reports）
python Stage\Animation\ContactMotion\Tools\verify_static.py
# 1) 退出 PIE 后，在常驻 UE 官方 MCP execute_python 中：
#    os.environ["CM_MODE"]="preflight"; runpy.run_path(r"E:/Projects/ThreeBody/Stage/Animation/ContactMotion/Tools/ue_contact_motion_assets.py", run_name="__main__")
#    确认 ok=True 后 CM_MODE="apply" 重跑；再 CM_MODE="verify"；记录 Runs/<run_id>/ledger.json
# 2) 宿主机应用最小文本补丁（自动备份 + 哈希校验；先 --dry-run）
python Stage\Animation\ContactMotion\Tools\apply_patch.py --dry-run
python Stage\Animation\ContactMotion\Tools\apply_patch.py --apply
# 3) 同一常驻编辑器内编译/Live Coding 后，进入嵌入 Selected Viewport PIE，运行实机判据：
python Stage\Animation\ContactMotion\Tools\verify_contact_motion_pie.py --expected-pid 11876 --with-screenshots --with-low-door
```
回滚：
- 先退出 PIE；`python Stage\Animation\ContactMotion\Tools\apply_patch.py --rollback Stage\Animation\ContactMotion\Backups\<stamp>`（若之后有他人改动默认拒绝，`--force-rollback` 才强覆盖）。
- UE 资产回滚：`CM_MODE=rollback`（读最新 ledger 或 `CM_LEDGER=...`），只删除账本内 `/Game/Guard/ContactMotion/` 下 owned 资产并做哈希校验；随后按备份恢复 `threebody-hero-next.json` 即可完全回到原 `ABP_Guard + RTG_Guard + IK_Guard` 链。
- 本阶段已做离线沙箱回滚演练（`Reports/rollback_rehearsal.json`：3/3 应用后哈希正确、回滚后逐字节恢复基线，正式文件未动）。

## 5. 防回退（动作重建不再生成旧站立）

- 原 `Saved/GaitStudio/Tools/make_plan.py` 的 idle 行与 ABP override 指向 `MT_LookAtPOI_test_relaxed_idle_loop`，`build_step3_abp_v2.py` 也会把 ABP Idle 换回旧 MT；若重跑会覆盖已修复站姿。**本阶段未改这些原脚本/原资产**。
- 已在 `RebuildGuard/` 提供副本：
  - `make_plan_mmidle.py` → 输出 `asset_plan.MM_Idle.json`：idle 9 个样本与 ABP idle override 全部为原生 `MM_Idle`，移除旧 idle clip，`crouch_roles` 同步为 CM 名称；含 `idle_anti_regression` 说明。
  - `build_step2_bs_v2_mmidle.py`：读新计划，重建 BS 后断言 9 个零速样本全部 `/MM_Idle.MM_Idle`、无旧 idle、22 样本、marker 9；只写报告到 `Stage/Animation/ContactMotion/Runs/RebuildGuard/`，不改 `Saved/GaitStudio` 账本。
  - `build_step3_abp_v2_mmidle.py`：Idle SequencePlayer 强制 `MM_Idle`，编译保存后回读断言含 `MM_Idle` 且无旧 MT idle、ControlRig alpha=0；报告写 Stage。
- `Tools/verify_no_idle_regression.py` 已运行 **26/26 PASS**：当前 `ABP_GuardGaitSource`/`BS_GuardGaitStand` 字节哈希仍为修复后值（`4419dfef…`/`adcc4bb5…`），`MM_Idle`/旧 MT idle 哈希未变，`readback_final.json` 确认 ABP idle=`MM_Idle`、BS 9 零速=`MM_Idle`、13 非零速保留；原 Saved 创建脚本与旧 `asset_plan.json` 字节未变。

## 6. 实机判据（`Tools/verify_contact_motion_pie.py` 已准备，未运行）

脚本只连接常驻官方 MCP（校验 PID/项目），PIE 未运行直接拒绝，**不启停 PIE**；用 `InputToolset.ApplyInput` 注入真实 C/W；只写 `Stage/Animation/ContactMotion/Reports/pie_*`。核心硬门槛：
1. **站立回归**：与 IdleRescue strict 同门槛（骨盆 99–106、膝均值 150–165/全样本 145–166、球骨 ±2.5/最坏≤3.5、脚踝 6.5–14、头顶 167–176、晃动/静止、防 T 姿/弯腰代理）；Body 动画实例须含 `ABP_Guard_ContactMotion`，Source 为 `ABP_GuardGaitSource_C` 且 Source 隐藏、Body 可见。
2. **C 蹲下**：`press_c_handled`；日志见 `role=crouch_enter`→`crouch_idle`；过渡全程球骨 ≥-2.5cm、脚踝/小腿骨 ≥5cm；稳态骨盆 35–65cm、头 ≤140cm 且 ≤168cm 门净高、膝 25–90°、球骨 -1.5~+4.5、脚踝 6–22、小腿骨 ≥8cm、手 ≥15cm、骨盆较站降 ≥35cm、晃动/速度门槛；过渡到达深蹲 ≥0.20s 且单样本骨盆下降 ≤20cm（非瞬切）。
3. **C+W 蹲行**：`role=crouch_walk`；速度 180–245cm/s、胶囊半高 40、骨盆 55–90、头 ≤168、膝 65–140°；全程球骨 ≥-2.5、小腿骨/脚踝 ≥5；源 contact 曲线支撑期球骨高度 -2.5~+8cm、支撑脚水平滑速均值 ≤260cm/s（超 260 失败，报告给出实测）；源动画路径须为 `CM_M_Neutral_Crouch_Loop_F`。
4. **松 W 蹲停**：≤1.0s 速度降到 ≤5cm/s；`crouch_idle` 角色出现；停步全程无穿地；稳态满足蹲待机门槛；单样本骨盆下降 ≤15cm（非瞬切）。
5. **再按 C 起身**：`role=crouch_exit`→`idle`；最终站立严格门槛再次全过；过渡无穿地；到骨盆 ≥95cm 用时 ≥0.4s 且单样本上升 ≤20cm（非瞬切）。
6. **手/剑与日志/路径**：采样 `hand_l/r`、`weapon_1..4` 最低离地；日志无 `HERO_LOAD_ERROR/HERO_GAIT_FALLBACK/HERO_GAIT_MONTAGE_FAIL/HERO_GAIT_SEQ_SKIP`；`HERO_GAIT_SEQ` 的 crouch_idle/crouch_walk/stand_to_crouch/crouch_to_stand 四条均指向 `/Game/Guard/ContactMotion/Anims/CM_*`，不得选中旧 `MT_M_Neutral_Crouch_Idle_Break`/`MT_LookAtPOI_test_crouch_loop`。
7. **1.68m 低门（可选 `--with-low-door`）**：按 `ThreeBodyWorldDirector.cpp` 实际参数（Portal 661.5,-151.9m、外法线 -0.25/0.9683、石闸净高 1.68m、站立胶囊 1.76m 不能过、蹲胶囊 0.80m）传送到门外 1.8m，按 C 后头高须 ≤168cm、胶囊半高 40，按 W 2.2s 沿门内方向位移 >250cm，全程无穿地；结束恢复主角位置/朝向并起身。截图（`--with-screenshots`）人工复核前后掌、膝、手/剑、裙摆与低门。

## 7. 有根据的不确定项（需后续实机确认）

1. **新资产尚未在 UE 创建/加载**：本阶段只写工具与官方 bundle；`IK_Guard_ContactMotion` 的 `PinToInput` 改法、`ABP_Guard_ContactMotion` 节点复制改引用、`RTG_UEFN_to_Manny_ContactMotion` 关 op 后的真实 UE 行为未经实机；首次务必先 `CM_MODE=preflight` 再 `apply`。
2. **新重定向输出精确高度**：离线按参考骨比例推算，深蹲目标骨盆约 45–50cm、膝约 55/39°、脚球应贴地；实际因引擎 FK 链插值/目标骨局部长度不同会有几 cm 偏差，故 PIE 门槛给出合理区间；若 `calf`/球骨仍略偏，优先检查 `IK_Guard_ContactMotion` 是否确实 PinToInput 及新重定向器启用 op 是否仅 3 个。
3. **站立/走跑回归**：PinToInput 后站立骨盆预计从 102.45 升到 ~102.9cm（仍在 99–106），膝伸展可能更接近 162–165°（上限 166°）；若超限，可回滚或评估在 `RTG_Guard_ContactMotion` 保留原站立专用链（需另设计，不在本最小包内）。必须先跑 `verify_contact_motion_pie.py` 的站立回归，不通过则不要合入配置补丁。
4. **蹲行自然速度 254.25cm/s**：由源 225.0 × SK_Guard/SK_UEFN 骨盆参考高比 1.1301 推导；实机支撑脚滑速由 PIE 脚本测量，若均值仍高可在 `runtime_tuning.json` 调 `crouch.walk_natural_speed_cm_s`（只改 JSON 数值，不改资产/源码），并重跑判据。
5. **蹲停 0.36s 交叉淡化观感**：因 `Crouch_Stop` 根运动不兼容而采用原生混合，深蹲 45–50cm ↔ 高位蹲行 ~75cm 的 25–30cm 高度差会在停步时约 0.36s 内落回深蹲；如观感仍突兀，后续可研究 root-motion-aware 停步或裁剪桥接，但本包不伪造动画/不做运行时手工混姿。
6. **`ABP_Guard_ContactMotion` Python 节点类可用性**：工具通过 `unreal.AnimGraphNode_RetargetPoseFromMesh`（或 `load_class` 回退）获取节点；若常驻 Python 未暴露该类，preflight 会报错且不写盘，届时需用官方编辑器 Python 另法改节点或由集成会话手工复制节点引用（仍只动新资产）。
7. **1.68m 低门测试**：依赖 PIE 内可传送且地形/平台高度与 `ThreeBodyWorldDirector` 常量一致；若门口地面线 Trace 到台阶/平台不同高度，脚本按实际 Trace ground_z 放置，位移判据按门内方向向量计算；不修改关卡/碰撞。
8. **布料/裙摆**：本包不改布料参数（避免与 `Stage/Animation/HemDynamics` 冲突）；深蹲时裙摆与膝/地面的穿插需截图目检；若需调布料，由 HemDynamics sidecar 独立处理。

## 8. 证据与文件索引

- `Reports/root_cause_evidence.json`：胶囊/VisualRoot、参考骨、RTG/IK 二进制解析、PIE 实测、MT/官方源逐帧测量与根因链。
- `Reports/selection_metrics.json`：4 条选片与拒绝项指标/理由。
- `Reports/bundle_verify.json`、`Data/bundles/`：官方 bundle（3 条字节一致副本 + 新提取 `CM_M_Neutral_Crouch_Idle_Loop`）。
- `Reports/idle_regression_check.json`：26/26 防回退校验。
- `Reports/offline_verify.json`：综合静态验证（含补丁 `git apply --check`、脚本语法、工具静态边界、基线控制哈希未变）。
- `Reports/rollback_rehearsal.json`：沙箱备份/应用/回滚演练。
- `Patches/`：3 个 unified diff + expected 副本 + rollback_manifest。
- `RebuildGuard/`：MM_Idle 重建脚本副本与新计划。
- `Tools/`：bundle 提取、证据分析、补丁生成/应用/回滚演练、防回退校验、常驻 UE 资产工具、PIE 判据、静态验证。
