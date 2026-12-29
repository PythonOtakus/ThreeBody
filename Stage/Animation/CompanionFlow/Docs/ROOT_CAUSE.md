# CompanionFlow · 根因与真实证据（Bo 跟随动作 / 腿部与衣层）

> 范围：仅基于**只读工程、真实引擎资产解析、已有实机记录**分析；本阶段未启动/操作 UE、未用 UE MCP、未编译、未进 PIE。
> 下述“模型/仿真”均明确标注，**不是实机通过结论**。

## 1. 现用 Bo 跟随动作的实际代码路径

| 环节 | 现用实现（基线副本 `Baseline/Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl`） | 直接后果 |
|---|---|---|
| 动画资产 | 只载入 `AS_MH_Neutral_Stand_Idle_Loop`(10.00s) 与 `AS_MH_Neutral_Run_Loop_F`(2.50s)，见 `BuildRealFollower` 416–437 | 只有“站立/向前跑”两条循环；走路、后退、左/右移、急转方向均无动作可用 |
| 播放方式 | `AnimationSingleNode` + `ApplySingleNodePose`：`PlayAnimation(Seq, bLoop)`、`SetPlayRate`、`SetPosition(StartTime)`（139–156） | 每次切换都**重置时间到 0**，没有 BlendSpace/Montage/状态机原生交叉融合 |
| 起停判定 | `MovingHold`：速度>120cm/s 时每帧 +Dt、上限 0.5；停下后每帧 −2Dt；`>0.12` 才进入移动、否则回 Idle（533–563） | 起步延迟约 0.10–0.13s 后直接硬切到 Run 循环；停步后**仍以全速 Run 循环原地跑约 0.19s**（0.38/2≈0.19s），随后硬切回 Idle 第 0 帧 |
| 步速同步 | `DesiredMoveRate`：Walk 档 `Speed/170`，Run 档 `Speed/420` 并 clamp（222–231）；实际只加载了 Run，故固定约 `435/420=1.036` | 没有由慢到快的步态混合、没有起步/停步减速阶段；速度变化只靠粗暴 PlayRate 缩放 |
| 跟随根运动 | `AThreeBodyGameMode::UpdateCompanions`→`FollowOne`（`ThreeBodyGameMode.cpp` 1616–1686；Follower 调用 1699）以固定 **435 cm/s** 直线追队位，进入 70cm 容差即停；`Director->PlaceFigure`（`ThreeBodyWorldDirector.cpp` 1770–1777）每帧 `SetWorldLocation` + `SetWorldRotation` | 根节点**起步即满速、到位即零速**；根朝向**单帧直接跳转**（可一次 90°/180°）。Follower 在其后一帧才读到位移（`UpdateVisuals` 在 `UpdateCompanions` 之前调用，`ThreeBodyGameMode.cpp` 508 vs 539） |
| 角色表现层 | `UpdateFollower` 在 `BoActor` 相对变换上叠加 `LookYaw`（仅 idle 看向火/主角）、Lean、寒颤、`BobZ`，基准 Yaw=-90（574–647） | 姿态修复/暖火/注视逻辑本身有效且需保留；但移动时 `LookYaw` 目标为 0，**转向完全依赖根 yaw 的单帧跳变**，没有任何朝向平滑 |
| 既有实机记录 | `docs/UE5/BO_FIT_FINAL.md` 明确“Bo 当前只使用本地 idle/run 单节点动画”；其两轮 35/35 只验证了服装不撕裂、E 同行与 W 随行能移动，未验证动作衔接/急转/停步 | 单节点硬切、无方向动作与根 yaw 跳变属于已存在但未验收的动作问题 |

### 1.1 “静止→行走→奔跑、急转、停步”僵硬的具体根因

1. **无原生过渡（pose pop）**：Idle(10s) 与 Run(2.5s) 之间直接 `PlayAnimation` + `SetPosition(0)`；两段动作相位/姿态不连续，切换瞬间肢体跳变。
2. **起步无加速/步态过渡**：根一帧到 435cm/s，动画延迟 0.12s 判定后直接以 Run 循环 0 帧起跑；没有 Walk 段，也没有原生 Start 动作。
3. **停步原地跑**：根到位立即 0cm/s，但 `MovingHold` 从 0.5 衰减到 0.12 需约 0.19s，此期间仍以 `1.036` 速率播放 Run 循环；之后硬切 Idle 第 0 帧。
4. **急转根 yaw 瞬间跳变**：`PlaceFigure` 每帧 `SetWorldRotation(Facing)`；当主角反向或侧移，Bo 根朝向一帧内翻 90°/180°，但动画仍是 Run_Loop_F，结果像“朝新方向平移 + 姿态拧转/滑步”。`UpdateFollower` 的 `BaseYawQ(-90+LookYaw+ShiverYaw)` 只叠加在根之上，不修正根跳变。
5. **无方向动作**：没有 B/L/R 循环，无法在转向/被镜头避让横向推动（`UpdateCompanions` 的 `CurOffset` 横向平滑）时自然后退或侧移。
6. **次要运动缺失**：只有 `MoveRate` 常数级变化，没有原生权重插值；姿态层 `LeanDeg` 只有 1.0°（moving）常量，移动中无任何基于速度的过渡。

## 2. 衣物跟随根因（有实证）

### 2.1 衣层总是慢于身体姿态至少一帧（源码 + 引擎时序证据）

- `ThreeBodyBoWardrobe.inl` 当前由 **Core FTSTicker** 驱动（8–9、674–691、715–755），30Hz 累加节流；
- `UpdateCloth`（757–817）读取 `Leader->GetComponentSpaceTransforms()` 后 `UpdateMeshSection_LinearColor`；
- 引擎 `LaunchEngineLoop.cpp` 中 `FTSTicker::GetCoreTicker().Tick(...)` 位于**帧末**（`FFrameEndSync::Sync(EndFrame)` 之后，约 6257 行）；而 Body 的骨骼求值/渲染发生在 world tick/渲染前；PMC 本帧帧末改写只能在下一次渲染体现 → **衣层至少滞后身体姿态 1 帧**；当显示帧率高于 30fps 时，30Hz 节流再叠加 1–2 帧更新间隔，滞后更明显。
- 在 30fps 目标下，跑动摆腿约 270°/s 量级时 1 帧≈9° 腿角误差，下摆/袖口会出现明显“粘住/拖后/滑动”观感；这与 `BO_FIT_FINAL.md` 的“服装不撕裂”并不矛盾——矩阵顺序已修好，但**时间同步**未修。

### 2.2 次级“风摆”与步态无关

`UpdateCloth` 800–808 行对所有 `VertexSway>0` 的顶点叠加 `sin(AnimTime*1.65/1.10/2.40 + 相位)` 的绝对时间偏移（最大约 1.85cm 量级）；它不读取速度、加速度、步态相位或转向，因此跑动/停步时衣物仍像“微风里轻摆”，没有随步频的次级跟随感，观感偏僵硬。

## 3. 腿部与长袍相穿（有实证，但本轮不改几何/权重）

### 3.1 真实衣层数据（`ThreeBodyWardrobeData.inl` 解码，见 `Reports/wardrobe_audit.json`）

- 数据规模：17,986 顶点 / 31,695 三角 / 77 关节槽，全部顶点权重和=255、槽/索引合法。
- 长袍分区 Robe（Tile 0）：3,286 顶点，Z 范围 10.96–159.0cm；
- 下摆权重（z<60cm，560 顶点）：**腿骨平均权重 0.5649、最大 0.6824、全部 560 顶点均含腿权重**；权重占比 pelvis 32.64%、thigh_l 27.75%、thigh_r 28.75%、calf/foot 0.0%；z<20cm 平均腿权重 0.6792。
- 即长袍下摆只按**左右 thigh 的线性平均 + pelvis/spine** 做 LBS：没有小腿/脚权重，没有布料模拟/碰撞/腿胶囊避让；大步抬膝时裤腿/裸腿轮廓会从下摆前片/侧片顶出。

### 3.2 既有实拍画面证据

- `Saved/ResidentReview/bo_fit_20261222/final_run1_12_following_run_a_hud.png`：Bo 跑向主角，长袍前片下部可见腿部（肤色/大腿膝部）透出；
- `Saved/ResidentReview/bo_fit_20261222/final_run1_13_following_run_b_hud.png`：更明显，大腿/膝部整段从长袍正中穿出；
- 对比静止近景（如 `final_run1_04_closeup_left_side.png`、`final_run1_06_closeup_back_full.png`）下摆完整贴合。故为**跑动步态下的腿-衣相穿**，非静止贴合问题。

### 3.3 本轮处理边界

按用户约束（严禁手写姿态/几何、不改数据权重、不重建资产），本轮**不对腿部相穿做“假修复”**：不改 `ThreeBodyWardrobeData.inl`、不重新生成权重、不隐藏腿/裙片。`02_ThreeBodyBoWardrobe.sameframe.patch` 只消除 2.1 的帧滞后；腿-衣相穿列为已确认未解决项，后续若批准可在 `Stage/Characters/Wardrobe` 生成器侧重建下摆权重或改用原生布料方案，并单独验收。

## 4. 方案与取舍（为何用运行时原生 BlendSpace）

- `UAnimSingleNodeInstance` 只能播一个 `UAnimationAsset`；`UAnimMontage` 在单节点下是整身覆盖，不能与底动作交叉混合；新建 AnimBP/BlendSpace 资产需要编辑器建资产且可能触碰 Content/重开流程。
- UE 5.9 `UBlendSpace` 支持单节点播放入口（`PlayAnimation(BlendSpace)` + `SetBlendSpacePosition`，`AnimSingleNodeInstanceProxy.cpp` 587–600/171–212），内部走引擎原生 `BlendPosesTogether`、同步标记 L/R 与 `TargetWeightInterpolationSpeedPerSec` 权重插值；并且 `AddSample/ResampleData` 在编辑器构建可用（`#if WITH_EDITOR`），无需落盘新资产。
- 因此选择：**运行时创建临时 `UBlendSpace`（RF_Transient），仅采样引擎 MetaHumanCharacter 自带 9 条原生循环**（Idle、Walk/Run 的 F/B/L/R），配合视觉朝向平滑、输入速度斜坡、步速同步与现有姿态/服饰/照明/交流层。这即“少量动捕混合”：全部 9 条均来自 Epic 原生 UEFNAnimPreset 动捕/动作集，不引入外部/不确定授权资产。
- 未用原生 Start/Stop/Pivot 单次动作：单节点无法与循环底动作原生交叉淡入淡出；要使用它们需新建 AnimBP 或手写姿态采样混合，违反“零新资产/不手写姿态/低热编译风险”约束。此取舍与后续可升级路线记录在 `IMPLEMENTATION_NOTES.md`。
