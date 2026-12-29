# CompanionFlow · 实现说明与安全边界

> 候选文件（均只在 `Stage/Animation/CompanionFlow/Candidate/`，未写入现用 `Source/`）：
> - `Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl`：Bo 跟随原生循环混合（核心补丁 `01`）
> - `Source/ThreeBody/ThreeBodyBoWardrobe.inl`：衣层同帧刷新（可选补丁 `02`，实证滞后；可单独不合并）

## 1. Follower 补丁（`01_ThreeBodyWorldDirectorFollower.loco.patch`）

### 1.1 数据与样本（全部真实存在，见 `Reports/asset_audit.json`）

引擎 `E:\DevTools\UE_5.9\Engine\Plugins\MetaHuman\MetaHumanCharacter\Content\Optional\Animation\UEFNAnimPreset\Locomotion\` 共 25 条 uasset；本轮选用 9 条循环：

| 角色 | 资产 | 长度/帧 | 根运动 | 标记 | BlendSpace 坐标 (X前,Y右) |
|---|---|---|---:|---|---|
| Idle | AS_MH_Neutral_Stand_Idle_Loop | 10.00s / 300 | False | 无 | (0, 0) |
| WalkF | AS_MH_Neutral_Walk_Loop_F | 4.000s / 120 | False | L,R | (+170, 0) |
| WalkB | AS_MH_Neutral_Walk_Loop_B | 4.033s / 121 | False | L,R | (-170, 0) |
| WalkL | AS_MH_Neutral_Walk_Loop_LR | 3.967s / 119 | False | L,R | (0, -170) |
| WalkR | AS_MH_Neutral_Walk_Loop_RL | 3.967s / 119 | False | R,L | (0, +170) |
| RunF | AS_MH_Neutral_Run_Loop_F | 2.500s / 75 | False | L,R | (+420, 0) |
| RunB | AS_MH_Neutral_Run_Loop_B | 2.567s / 77 | False | L,R | (-420, 0) |
| RunL | AS_MH_Neutral_Run_Loop_LR | 2.367s / 71 | False | L,R | (0, -420) |
| RunR | AS_MH_Neutral_Run_Loop_RL | 2.433s / 73 | False | L,R | (0, +420) |

- 9 条同属 `metahuman_base_skel`（与现用 Idle/Run 同一插件骨架与重定向路径）；30fps；AAT_None 非叠加；同步标记 L/R 循环模式兼容（`loop_marker_patterns_cyclic_ok=True`，BlendSpace 标记同步可按 L/R 对齐步相）。
- 方向命名按插件 `AnimPreset_MetaHumanLocomotion` 的映射：`Walk Loop L`→`Walk_Loop_LR`、`Walk Loop R`→`Walk_Loop_RL`；LR=向左、RL=向右，故左坐标 Y=-speed，右坐标 Y=+speed。

### 1.2 运行时构建（`BuildBoLocoBlendSpace` / `ApplyBlendSpacePose`）

1. 校验 9 条资产非空、有骨架、时长>0.05s、`HasRootMotion()==false`、骨架对象一致；否则直接返回 nullptr。
2. `NewObject<UBlendSpace>(Body, NAME_None, RF_Transient)`（不落盘、不写 Content、不建蓝图；类为引擎 `UBlendSpace` 而非新子类）。
3. `SetSkeleton(firstClip->GetSkeleton())`；经反射 `UBlendSpace::BlendParameters` 设两轴范围 `[-525,+525]`、GridNum=8、Snap/Wrap off（反射失败也不影响 AddSample 自动扩范围）。
4. `AddSample(Clip, Coord)` 9 次（`PRAGMA_DISABLE_DEPRECATION_WARNINGS` 包裹 UE5.9 的 6.0 弃用告警）；设置 `TargetWeightInterpolationSpeedPerSec=12.0`、`bTargetWeightInterpolationEaseInOut=true`；调用 `ResampleData()`。
5. 校验 `GetNumberOfBlendSamples()==9 && IsRuntimeDataValidForSampleCount()` 后返回；`ApplyBlendSpacePose`：`SetAnimationMode(AnimationSingleNode)`→`PlayAnimation(BS,true)`→`SetPlayRate(1)`→`GetSingleNodeInstance()->SetBlendSpacePosition(0)`。
6. 任何一步失败：返回 nullptr，`BuildRealFollower` 走原 `ApplySingleNodePose(Idle)` 路径并打 `LOCO_FALLBACK` 警告，**旧行为完整保留**。
7. 非编辑器构建：`UBlendSpace::AddSample` 在 UE5.9 头文件里位于 `#if WITH_EDITOR`，故 `BuildBoLocoBlendSpace` 用 `#if !WITH_EDITOR` 明确返回回退；当前常驻编辑器 Development Editor PIE 走原生混合。若未来打包/Game 目标需要同等效果，应改为预创建正式 BlendSpace/AnimBP 资产（不在本轮最小补丁内）。

### 1.3 每帧驱动（`UpdateFollower` 原生分支）

- **根位移测速**：沿用 `Root->GetComponentLocation()` 帧差（2D）；`Dist>300cm` 判定传送并全部重置。
- **视觉朝向平滑**：`DisplayYawWorld` 以 `540°/s` 上限 + `20/s` 指数缓动追随 `RootRot.Yaw`；`FacingOffsetDeg = Unwind(DisplayYaw - RootYaw)` 加到原有 `BaseYawQ`：`-90° + FacingOffsetDeg + LookYaw + ShiverYaw`。Root 本身位置/朝向/FollowOne 不变，不改碰撞/交互/根逻辑。急转时视觉朝向连续转过去，配合局部速度投影自动经过后退/侧移循环再回正向。
- **局部速度输入**：`VelWorld` 投影到当前显示朝向（前/右）得到 `TargetInput`；速度<20cm/s 置 0；上限 `420*1.35=567cm/s`。
- **输入斜坡**：按 `2600cm/s²` 加速（含转向矢量变化）、`3200cm/s²` 减速（仅当目标与当前同向减小）；以最大步长逼近目标，使输入连续经过 Idle↔Walk↔Run 与四向样本。
- **步速同步**：样本坐标本身等于自然速度；在样本凸包内 BlendSpace 线性权重满足“加权自然速度=输入速度”，故 `PlayRate=1` 即同步；输入>420 时 `PlayRate=clamp(input/420, 0.85, 1.35)`（跟随根 435→1.0357）。`simulate_loco.py` 对 65 个凸包内点数值验证重心速度误差 <1e-12。
- **BlendSpace 原生权重过渡**：`TargetWeightInterpolationSpeedPerSec=12` 让样本组切换由引擎保留旧样本并插值权重（约 0.08–0.2s 完成），避免 Idle↔Run 姿态硬切。
- **状态/日志**：`bMoving = Speed>40 || InputSpeed>30`；速度/目标输入为 0 时 `WarmBlend/LookYaw/Lean/Shiver/BobZ` 自动回到原 idle 逻辑；`LookYaw` 以 `DisplayYawWorld` 为参考（稳定后与 RootYaw 等价）。
- **切换日志**：仅步态/方向桶或 moving 变化时写 `ThreeBodyFollower: LOCO_STATE gait=<idle|walk|run> dir=<Idle|F|B|L|R> moving=<0|1> speed=.. input=(x,y) rate=.. facing_err=.. root_yaw=..`；传送写 `teleport_reset=1`。构建成功写 `LOCO_BLEND native=1 samples=9 ... marker_sample=<idx> idle_len=... walk_f_len=... run_f_len=...`。
- **回退分支**：`bLocoNative` 为 false（构建失败/弱引用失效/非编辑器）时，执行与原基线完全相同的 `MovingHold` + `ApplySingleNodePose` 单节点逻辑；`DisplayYawWorld=RootRot.Yaw`、`FacingOffsetDeg=0`。

### 1.4 保留项（零改动）

- 不改 `ThreeBodyGuardPass01.inl`（G 守卫）、`ThreeBodyHeroGuardPass.inl`、`ThreeBodyWorldDirector.cpp/.h`（`ResetFollower`/`PlaceFigure` 未动）、`ThreeBodyGameMode.cpp`（FollowOne/对话/交互未动）、`Config/`、`.uproject`、`ThreeBody.Build.cs`、任何 Content 资产。
- Bo 身份与装配不变：`BP_Bo_UE_Optimized_Low`、真实 Body/Face、Face leader pose、Outfits 隐藏、LOD1 强制、`TuneRealBoHair`、`TryApplyBoWardrobe` 调用顺序均保留。
- Bo 姿态修复保留：Lean/Roll（绕父空间 Y/X）、`BobZ`、寒颤 `ShiverRoll/ShiverYaw`、`LookYaw`（火/主角注视及 ±58° 限制）、`WarmBlend` 3.2/s 暖火过渡与 `BO_PERF` 日志、`-90°` 基准均为原公式；仅朝向项增加 `FacingOffsetDeg`（回退路径恒 0）。

### 1.5 生命周期与热编译安全

- 未新增 `UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION`、无头文件/反射/持久结构体布局修改；未新增 `static` 局部/全局容器、Ticker、线程或析构路径。
- `FState` 仅增加非反射临时字段（`TWeakObjectPtr<UBlendSpace>`、`FVector2D`、float/bool/int）；`StateMap()` 仍是原函数内静态 map，只持弱引用/POD，不增加析构期 UObject 访问。
- `UBlendSpace` 强引用由 `UAnimSingleNodeInstance::CurrentAsset`（引擎 `UPROPERTY(Transient)`，见 API 审计）持有；PIE 结束/角色销毁时随 AnimInstance 释放；`FState` 弱引用失效时每帧检测并安全回退。`ResetFollower` 无需新增清理（仍先 `ThreeBodyWardrobe::Detach`、销毁 Bo Actor、移除 state）。
- `UBlendSpace::BlendParameters` 通过 `FindFProperty<FStructProperty>` 写入（只写临时对象，不改类布局）；反射失败不致命。
- 常量/代码均为 `.inl` 内函数与 `inline const float` 常量，适合常驻编辑器 Live Coding 的热补丁模式（仍需调度会话在**退出 PIE 后**执行官方单次 Live Coding，不重启编辑器）。

### 1.6 可调参数（全部为 `inline const float`，在 Follower.inl 顶部）

`BoWalkNaturalSpeedCmS=170`、`BoRunNaturalSpeedCmS=420`（初值取自现用 `DesiredMoveRate` 分母，**待实机足底滑移标定**）；`BoLocoAccelCmS2=2600`、`BoLocoDecelCmS2=3200`；`BoLocoFacingTurnDegPerSec=540`、`BoLocoFacingEasePerSec=20`；`BoLocoTargetWeightSpeedPerSec=12`；`BoLocoInputRangeScale=1.25`、`BoLocoMaxInputScale=1.35`、`BoLocoRunPlayRateMax=1.35`、`BoLocoEpsSpeedCmS=20`。
若实机发现 Walk 自然速度偏差，只需改 `170/420` 两个常量并同步 `audit_assets.py` 的预期/`simulate_loco.py` 会自动从候选源码读取；无需改样本布局。

### 1.7 已知限制/风险（必须由实机确认）

1. 9 条循环为**原生动捕/动作集**，未使用 Start/Stop/Pivot 单次片段（原因见 ROOT_CAUSE §4）；起步/停步靠输入斜坡 + BlendSpace 权重插值 + PlayRate 模拟，不是专门的 Start/Stop 表演动作；这是没有新 AnimBP 资产时的取舍。
2. 步速常量 170/420 未在 Bo 实机足底测量；如实际自然速度不同会出现支撑脚滑步，需按 `MEASUREMENT_PLAN.md` 用 `measure_bo_follow.py` 的足底代理与画面调常量。
3. 运行期临时 BlendSpace 依赖编辑器构建的 `UBlendSpace::AddSample`；`#else` 回退旧单节点，保证编译/打包不破，但非编辑器构建不会自动获得新效果（需正式资产方案）。
4. 未验证引擎在常驻 PID 下对临时 BlendSpace 的实际加载/重映射/动画表现；`asset_audit.py` 已核对引擎源码路径与全部 API 签名，但仍以实机验证为准。
5. 腿部-长袍相穿未修复（见 ROOT_CAUSE §3）；`measure_bo_follow.py` 的截图用于目检记录，不自动声称消除穿模。

## 2. Wardrobe 补丁（`02_ThreeBodyBoWardrobe.sameframe.patch`，可独立取舍）

- 新增 `FDelegateHandle BoneFinalizedHandle` 与 `OnBoneTransformsFinalized()`；在 `Init` 用 `InLeader->RegisterOnBoneTransformsFinalizedDelegate(FOnBoneTransformsFinalizedMultiCast::FDelegate::CreateLambda(...))` 注册弱引用回调；该委托在 `USkeletalMeshComponent::FinalizeBoneTransform`（由 `FinalizeAnimationUpdate` 调用）末尾广播，时序位于本帧渲染前。
- 回调内检查 `bInitialized/bPaused/bVisible/Leader.IsVisible()` 后直接 `UpdateCloth(AnimTime)`；`Tick` 在委托有效时只推进 `AnimTime` 并做生命周期/可见性检查，不再做 30Hz 帧末 LBS 刷新；委托失效/非编辑器?（委托是运行时 API，无编辑器限制）时仍走原 ticker 节流逻辑。
- `Shutdown` 先 `UnregisterOnBoneTransformsFinalizedDelegate`（`!IsEngineExitRequested()` 且 `IsValid(Leader)`）再销毁 PMC；PIE 结束 Leader 失效时跳过注销，不产生悬空调用。
- 保持 `BO_FIT_FINAL` 的矩阵顺序 `InvRefM[B] * Pose[B].ToMatrixWithScale()`、权重/数据/材质/几何/外扩/`SetVisible/SetPaused/SetUpdateRateHz` API 不变；日志保留原 `attached ... fallbackMat=%d` 字段并追加 `update_mode=bone_finalized|ticker_fallback`，另加 `UPDATE_MODE bone_finalized=1|0 ...`。
- 注意：委托有效时衣层**每个被渲染帧**刷新（不再被 30Hz 节流；目标 30fps 下与原频率相同，60fps 下衣层 CPU/动态顶点上传约 ×2）；`SetUpdateRateHz` 仅作为 ticker 回退路径的节流参数保留。4GB RX5600 下需在实机 `frame_timings` 复核（`measure_bo_follow.py` 已采集末尾帧时；也可用既有 `review_hero_next.py` 复核整体帧时）。
- 不改 `ThreeBodyBoWardrobeData.inl`、不解决腿部相穿、不改次级风摆公式。

## 3. 交付文件清单（全部位于 `Stage/Animation/CompanionFlow/`）

| 路径 | 作用 |
|---|---|
| `Baseline/Source/ThreeBody/*.inl` + `baseline_hashes.json` | 改前基线副本、基线/控制文件哈希快照 |
| `Candidate/Source/ThreeBody/*.inl` | 两个候选实现（最小合并面仅此 2 个现有文件） |
| `Patches/01_...loco.patch`, `02_...sameframe.patch`, `CompanionFlow_combined.patch` | 基于当前基线 unified diff（沙箱 `git apply` 逐字节回放通过） |
| `Tools/CompanionFlow/audit_assets.py` | 真实引擎资产/Bo 资产/引擎 API 只读审计 |
| `Tools/CompanionFlow/audit_wardrobe.py` | 真实衣层数据解码与权重统计、Wardrobe 补丁检查 |
| `Tools/CompanionFlow/simulate_loco.py` | 控制模型离线仿真（明确非 UE 实机） |
| `Tools/CompanionFlow/make_patches.py` | 生成补丁/基线快照/沙箱回放 |
| `Tools/CompanionFlow/verify_companionflow.py` | 综合离线校验（含安装器干跑/沙箱/冲突/回退） |
| `Tools/CompanionFlow/install_companionflow.py` | 安全安装器（默认 dry-run、哈希备份、冲突拒绝、恢复） |
| `Tools/CompanionFlow/measure_bo_follow.py` | 后续常驻 PIE 官方 MCP 实机测量脚本（不启停 PIE） |
| `Reports/*.json` | 真实离线输出：`asset_audit.json`、`wardrobe_audit.json`、`loco_simulation.json`、`patch_replay.json`、`install_dryrun.json`、`installer_sandbox.json`、`offline_report.json` |
| `Docs/*.md`, `README.md` | 根因、实现、合并、实机验收说明 |
