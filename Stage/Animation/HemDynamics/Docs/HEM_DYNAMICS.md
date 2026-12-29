# HemDynamics · 行旅者（Guard 成品）ChaosCloth 长袍下摆运行时调优技术报告

> 本文件位于 `Stage/Animation/HemDynamics/Docs/HEM_DYNAMICS.md`，只作为离线准备交付物，不自动安装到 `docs/UE5/`。
> 阶段边界：未启动/操作 UE，未使用 UE MCP，未运行 PIE，未编译/Live Coding，未开独立窗口，未改动 `Source/Content/Script/Config/Tools` 与 `ThreeBody.uproject`，未碰其它会话。所有写操作仅发生在 `Stage/Animation/HemDynamics/`。

## 1. 结论

- **根因**：玩家 `HeroNext_Body` 的 `SK_Guard` 原包嵌入 `Wuxia_Clothing`（ChaosCloth）。原包 `ChaosClothConfig` 的 `Drag/Lift` 有效系数均为 `Low=0.035`（资产没有 Drag/Lift 权重图，权重图缺失时引擎取 Low）。跑动时相对气流沿裙面法线产生显著升力，叠加速度相关的 30fps 迭代/低阻尼，让外层裙（Section0 `MI_Guard_Skirt`）在 `jog_side_L` 帧 3–8 严重向上翻起并露出/穿插腿部。
- **最小且已 fresh-PIE 验证的默认调参**（由另一执行者通过运行时 interactor 实测）：
  - `SetWind(Drag=0, Lift=0, OuterDrag=0, OuterLift=0, AirDensity=1.225 kg/m³(传参 1.225e-6), WindVelocity=0)`
  - `SetDamping(DampingCoefficient=0.12, LocalDampingCoefficient=0.0)`
  - `SetNumIterations(1)`（30fps 下实际 2 次迭代；原包 `IterationCount=2` 在 30fps 实际 4 次）
  - 其余原包参数保持：`Substeps=1`、`bUseCCD=true`、`CollisionThickness=3.0`、`FrictionCoefficient=0.0`、`AnimDriveStiffness=[0.4,1.0]`、`LinearVelocityScale=[0.75,0.75,0.75]`、`GravityScale=1`。
- **工程化交付**：新增无反射、无常驻状态、零新链接依赖的 `ThreeBodyHemDynamics.inl` + sidecar JSON；在 `ThreeBodyHeroGuardPass.inl` 仅增加 1 行 include 与 1 行 `ThreeBodyHemDynamics::Apply(Body);`（`TryBuildVisuals` 中 `Body->RegisterComponent()` 之后一个调用点）。
- **为什么不用直接 C++ API**：`ThreeBody.Build.cs` 没有依赖 `ChaosCloth` / `ClothingSystemRuntimeInterface`，现有链接响应 `UnrealEditor-ThreeBody.dll.rsp` 也未链接这两库；若直接 `#include` 并调用 `UChaosClothingInteractor` 非内联导出函数会造成链接失败或需要改 `Build.cs`/重启编辑器。改为：
  - 直接调用已链接 `Engine` 导出的 `USkeletalMeshComponent::GetClothingSimulationInteractor()`；
  - 读取 `UClothingSimulationInteractor::ClothingInteractors`（头文件内联数据）并按运行时类名 `ChaosClothingInteractor` 选中；
  - 通过 UE 自带 UFUNCTION 反射（`FindFunction` + `ProcessEvent`，严格检查 `ParmsSize`、返回类型、参数名/类型/大小）调用 `SetWind/SetDamping/...`。
- **可靠性**：反射找不到函数/参数不符只会返回 false 并记 `HEM_DYN_CMD_FAIL`，不会把坏参数传进引擎；无新增 UCLASS/USTRUCT/UPROPERTY/UFUNCTION、无 `static` 变量、无析构/跨 PIE 指针、无 `FHeroImpl`/`FConfig` 布局变更。GuardPass01 与共享资产不受影响。

---

## 2. 现象与实测证据

### 2.1 截图

- 原包（`disable_cloth=false`，资产原参数）：`Saved/LocomotionQA/clothpass01_20261222_141633/contact_sheets/hem_jog_side_L.jpg`
  - `#03–#08`（t=1.23–2.68s，v=435cm/s）外层裙整片向上翻起、卷成扇面，腿/膝从裙面穿出/被暴露。
- 临时运行时调参对照：
  - `tune_wind0_20261222_142419/contact_sheets/hem_jog_side_L.jpg`：仅把 Drag/Lift 置零后，上翻基本消失，裙摆自然下垂；迭代仍 4 次，sim 约 8.7ms。
  - `tune_wind0_damp_iter1_20261222_142648/contact_sheets/hem_jog_side_L.jpg`：再设阻尼 0.12、迭代 1（实际 2 次），裙摆更稳定，高分辨率帧未见明显膝盖穿出。
  - `tune_noccd_20261222_142906/contact_sheets/hem_jog_side_L.jpg`：同会话在上一档基础上关闭 CCD；sim 降至约 2.9–3.8ms，侧视稳定，但未做 fresh-PIE/冲刺极值复验。
  - `clothpass01_tuned_20261222_143126/contact_sheets/*.jpg`：fresh PIE 只应用 `wind0+damp0.12+iterations1`，全量 103 张截图，含 `jog_front/jog_back/jog_side_L/jog_side_R/sprint_front/sprint_back/crouch_walk_back/turn_90/turn_180/jump/fps`；**58/58 自动检查 PASS**，侧视/前视/蹲行裙摆保持下垂覆盖大腿，无原包式上翻。

### 2.2 现有 LocomotionQA 遥测（只读引用）

| 运行目录 | 自动检查 | cloth 迭代@30fps | substeps | dynamic/kinematic | sim time ms | 30fps 帧时 mean ms | 说明 |
|---|---|---:|---:|---|---:|---:|---|
| `clothpass01_20261222_141633` | 58 PASS / 0 FAIL | 4 | 1 | 1871 / 481 | 8.4296 | 33.399 | 原包参数基线；侧视翻卷 |
| `tune_wind0_20261222_142419` | 25/5（仅子集序列，缺省项 FAIL） | 4 | 1 | 1871 / 481 | 8.7456 | — | 只运行时 `set_wind` 置零；侧视翻卷消失 |
| `tune_wind0_damp_iter1_20261222_142648` | 35/5（子集） | 2 | 1 | 1871 / 481 | 4.8142 | 33.3413 | 运行时 `set_wind`+`set_damping(0.12,0)`+`set_num_iterations(1)` |
| `tune_noccd_20261222_142906` | 35/5（子集） | 2 | 1 | 1871 / 481 | 2.909 | 33.3366 | 同会话继承上一档 + `set_collision(..., use_ccd=false)` |
| `clothpass01_tuned_20261222_143126` | **58 PASS / 0 FAIL** | **2** | **1** | 1871 / 481 | **5.5965** | **33.3404** | fresh PIE 仅应用 balanced 组合，103 截图；sim -33.6% |

> `tune_*` 的 `result=FAIL` 是因为 `onlyFilter` 只跑了 `jog_front/jog_side_L/setup_close/sprint_front`（或加 `fps/sprint_back`），缺少 idle/backlight/jump/crouch 等检查项；不是 cloth 运行失败。真正 fresh-PIE 全量 PASS 是 `clothpass01_tuned_20261222_143126`（58/58）。

### 2.3 真实资产与物理量（离线只读解析，可复现）

解析器 `Tools/SkirtAudit/uasset_cloth.py`（只读）结果详见 `Docs/OFFLINE_EVIDENCE.json`：

- `SK_Guard.uasset` sha256 `2b0a13a5…`：LOD0 6 段，Section0 `MI_Guard_Skirt` 11,218 顶点/18,966 三角，绑定 `Wuxia_Clothing` GUID `3327ce3a…` LOD0，56,090 条 5× cloth 映射。
- `Wuxia_Clothing` 物理网格：2,352 顶点 / 4,400 三角；**总面积 10,757.32 cm² = 1.0757 m²**；密度 0.35 kg/m² → 原始总质量 **0.3765 kg**，其中 267 个顶点低于 `MinPerParticleMass=0.0001 kg` 被钳制，钳制后总质量 0.3853 kg；`MaxDistance` 权重 273 个 0 / 2,079 个 >0。
- 原包 `ChaosClothConfig` 有效值：`Density=0.35`、`Drag={0.035,1}`、`Lift={0.035,1}`（无权重图→有效 0.035）、`AirDensity=1.225 kg/m³`（配置默认）、`bUsePointBasedWindModel=false`、`DampingCoefficient=0.05`、`LocalDampingCoefficient=0`、`CollisionThickness=3.0`、`FrictionCoefficient=0.0`、`bUseCCD=true`、`AnimDriveStiffness={0.4,1}`、`AnimDriveDamping={0,1}`、`LinearVelocityScale=[0.75,0.75,0.75]`、`AngularVelocityScale=0.75`、`FictitiousAngularScale=1.0`、`GravityScale=1`、`bUseSelfCollisions=false`。
- `ChaosClothSharedSimConfig` 有效值：`IterationCount=2`、`MaxIterationCount=10`、`SubdivisionCount=1`、`bUseLocalSpaceSimulation=true`。
- `PHYS_Guard`：22 bodies / 23 shapes；4 条腿胶囊（`thigh_l R=9.75`、`calf_l R=10.0`、`thigh_r R=9.75`、`calf_r R=10.5` cm）已由 ChaosCloth 自动提取为 collider；静止位物理裙片对 4 条腿胶囊最小有符号距离 +1.90cm、0 个在胶囊内（65 个 <3cm，属碰撞厚度范围）。
- 气动升力估算（`VelocityField.h` 公式，`Cl=Drag=0.035`，`V=0.75*移动速度` 满相对流）：
  - 170 cm/s：约 29.9 cm/s²（0.030g）
  - 435 cm/s：约 195.6 cm/s²（**0.199g**）
  - 810 cm/s：约 678.1 cm/s²（**0.692g**）
  - 该值仅表示量级；实际相对流受速度缩放/裙面运动/约束影响。经验上 `wind0` 截图直接证明置零后上翻消失。

---

## 3. UE5.9 ChaosCloth / ClothingSystemRuntime 源码核对

关键源码位置（本机 `E:\DevTools\UE_5.9`）：

| 主题 | 文件与结论 |
|---|---|
| 运行时交互器 API | `Engine/Plugins/ChaosCloth/Source/ChaosCloth/Public/ChaosCloth/ChaosClothingSimulationInteractor.h`：`UChaosClothingSimulatorInteractor`（`SetNumIterations/SetMaxNumIterations/SetNumSubsteps/EnableGravityOverride/...`）+ `UChaosClothingInteractor`（`SetMaterial/SetLongRangeAttachment/SetCollision/SetBackstop/SetDamping/SetAerodynamics/SetWind/SetPressure/SetGravity/SetAnimDrive/SetVelocityScale/SetVelocityClamps/ResetAndTeleport`），均为 `BlueprintCallable` UFUNCTION 且方法 `CHAOSCLOTH_API` 导出，但模块未链接 ChaosCloth 库 |
| 命令队列与生效时机 | `ChaosClothingSimulationInteractor.cpp`：方法仅把 lambda 加入 `Commands/ConfigCommands`；`Sync()`（模拟前、保证不与运行中模拟重叠）在 game thread 执行，cloth 端写入 cloth config，main 端写入 solver config；因此从 `TryBuildVisuals` 排队的命令会在下一次 cloth tick 生效 |
| 参数赋值映射 | `ChaosClothingSimulationInteractor.cpp` L109-224：`SetCollision` 写 `CollisionThickness/FrictionCoefficient/UseCCD/SelfCollisionThickness`；`SetDamping` 写 `DampingCoefficient/LocalDampingCoefficient`；`SetWind` 写四向 Drag/Lift、FluidDensity、WindVelocity；`SetAnimDrive` 写 Stiffness/Damping（FVector2D 低/高档）；`SetVelocityScale` 写 Linear/Angular/FictitiousAngular；`SetGravity` 写 GravityScale/UseGravityOverride/GravityOverride；`SetVelocityClamps` 写四个 clamp 开关与上限 |
| 风阻/升力公式 | `Engine/Source/Runtime/Experimental/Chaos/Public/Chaos/VelocityField.h` L45-49/L245-257：无权重图时 `FPBDFlatWeightMap` 取 Low (`PBDFlatWeightMap.h` L62-69)；力 = `0.25*rho*DoubleArea*[(CdI-ClI)*VDotN*V + ClI*V²*N]`（内侧）或 `(ClO-CdO)*VDotN*V - ClO*V²*N`（外侧）；默认 `Cl=Drag=0.035` 时阻力项抵消、留下法向升力项 `0.25*rho*DoubleArea*Cl*V²*N`。`CollectionPropertyFacade.h` L656-664：配置中不存在的 `OuterDrag/OuterLift` 写入是 no-op；`VelocityField.cpp` L61-68 在 `OuterDragIndex==INDEX_NONE` 时让 OuterDrag 随 Drag（Lift 同理），故把 `Drag/Lift` 置 0 同时消除外侧项 |
| 风阻参数单位 | `SetWind` 的 `AirDensity` 为历史 `kg/cm³`：存储值 = 参数 ×100³；`VelocityAndPressureField` 再除以 `WorldScale³=100³`；因此 `AirDensity=1.225e-6` 对应配置的 1.225 kg/m³。本模块 JSON 用直观的 `air_density_kg_m3` 并内部乘 1e-6；`wind_velocity_cm_s` 直接对应 `SetWind` 的 cm/s（内部存 m/s 再乘 100） |
| 时间步与迭代 | `ChaosClothingSimulationSolver.cpp`：`ClothingSimulationSolverDefault::SolverFrequency=60`（L109）、`MinNumIterations=1`、`MaxNumIterations=10`、`DynamicSubstepDeltaTime=0`；`Update()` L2214-2255：`ConfigNumSubsteps=max(NumSubsteps,1)`，默认动态子步关闭；legacy solver 的 `TimeDependentNumIterations = Round(60 * DeltaTime * ConfigNumIterations)` 再 clamp 到 `[1, ConfigMaxNumIterations]`；`SubstepDeltaTime=DeltaTime/NumUsedSubsteps`。**30fps `dt=1/30` → 迭代 1 实际 2 次、迭代 2 实际 4 次**；`Substeps=2` 把 1/30 拆为两段 1/60 子步（约束/碰撞收敛更细，CPU 约 ×2） |
| 时间步平滑 | `ChaosClothingSimulation.cpp` L596-602：`p.ChaosCloth.UseTimeStepSmoothing=true`，`SmoothedDeltaTime=Prev+(Delta- Prev)*0.1`；初始 `StartDeltaTime=1/30`（Solver.cpp L120），稳定 30fps 下 1:1；`Context->DeltaSeconds` 由 `FillDeltaSeconds` clamp 到 `MaxPhysicsDelta`（默认 1/30） |
| 速度缩放/惯性 | `ChaosClothingSimulationCloth.cpp` L1136-1174：`LinearVelocityScale=0.75` 表示 cloth 接收参考骨 75% 线速度（剩余 25% 体现为相对运动/气动流与滞后）；`AngularVelocityScale=0.75`；`FictitiousAngularScale=1.0` 用于离心等虚拟力；`VelocityScaleSpace=ReferenceBoneSpace`。组件级 `ClothVelocityScale`（默认 1）再乘于 Context |
| 重力 | `ChaosClothingSimulationCloth.cpp` L788-814/L1188-1192：世界重力 × `GravityScale`；`bUseGravityOverride` 仅在 solver 级 override 未启用时生效；`SetGravity` 的 `bIsGravityOverridden=true` 可覆盖为自定义重力向量 |
| 阻尼/碰撞/CCD | 同上 L1212-1220：`SetProperties(GroupId, Damping, LocalDamping, CollisionThickness*MeshScale, Friction)`；`SetUseCCD`。`CollisionThickness` 是粒子到 collider 表面的额外外推厚度；`FrictionCoefficient` 为 cloth-collider 摩擦（`PBDSoftBodyCollisionConstraint.cpp` L80-132/L265+）；CCD 用扫掠检查防止快速粒子穿过薄碰撞体；`SelfCollisions` 是非 Animatable 属性（`ChaosClothingSimulationConfig.cpp` L226-229），无法通过本 interactor 开启，原包也是关闭 |
| 子步作用 | `Solver.cpp` L2254-2268：每个子步前调用 `PreSubstep(alpha)` 插值运动学/碰撞体位置后推进；增加子步改善高速运动碰撞与约束收敛，但不改变 `IterationCount` 公式，成本约线性增加 |
| 动画拉力 | `PBDAnimDriveConstraint.h/.cpp`：把粒子拉向蒙皮动画目标位置并带速度阻尼；原包 Stiffness Low=0.4（无权重图→0.4）；提高到 0.55 可减少裙摆滞后/穿插但会牺牲自然摆动；`SetAnimDrive` 同时支持 Low/High（当前无权重图只取 Low） |
| 物理粒子读取 | `SkeletalMeshComponent.h` L974-978/L1687-1691：`bWaitForParallelClothTask=true` 时可在 game thread 调用 `GetCurrentClothingData_GameThread()`；`ChaosClothingSimulation.cpp` L725-838 `AppendSimulationData()` 将粒子经 `ReferenceSpaceTransform.InverseTransformPosition(...)` 转为 **pelvis 参考骨局部空间**，`Data.Transform` 是从当前参考骨/组件变换得到的世界变换；**世界坐标 = `Data.Transform.TransformPosition(Pos)`** |
| 外部碰撞源 | UE5.9 存在 `USkeletalMeshComponent::AddClothCollisionSource(USkeletalMeshComponent*, UPhysicsAsset*)`（`SkinnedMeshComponent.h` L2595，`SkeletalMeshComponentPhysics.cpp` L3287+）；但现玩家没有与 Guard 骨架/比例对齐的第二套 `UPhysicsAsset`（隐藏 `Source` 是 Quinn 人台，比例/骨架不同，添加它会带来错位与额外 collider 开销）；`PHYS_Guard` 已含 23 个 shapes/4 条腿胶囊，当前无需外部源。若后续动捕需要手/臂碰撞，`PHYS_Guard` 已有手臂/躯干形状，另加外部源必须基于与 Body 同骨架的 PhysicsAsset 并做性能/穿透复验 |
| 链接/导出 | `Intermediate/Build/Win64/x64/UnrealEditor/Development/ThreeBody/UnrealEditor-ThreeBody.dll.rsp` 仅链接 Core/CoreUObject/Engine/InputCore/RHI/ProceduralMeshComponent；`Engine.Build.cs` 的 public dependency 使 include 路径含 `Runtime/ClothingSystemRuntimeInterface/Public` 与 `ClothSysRuntimeIntrfc/UHT`，但没有对应 `.lib`；`GetClothingSimulationInteractor` 是 Engine 导出（`SkeletalMeshComponent.h` L1682 `ENGINE_API`）。结论：可 include 基类头读取数据，不可直接调用其 `GetClothingInteractor()` 等非内联导出函数；ChaosCloth 方法只能走反射或改 Build.cs |

---

## 4. 30fps 实际生效参数

公式：`effective_iters = clamp(Round(60 * SmoothedDeltaTime * ConfigIterations), 1, MaxIterations)`。

| ConfigIterations | 30fps (dt=1/30) 实际迭代 | 60fps 实际迭代 | 备注 |
|---:|---:|---:|---|
| 1（balanced/fast/robust） | **2** | 1 | 比原包 30fps 少一半迭代步；实测 5.5965ms |
| 2（asset_default） | **4** | 2 | 原包 30fps 实际 4 次；实测 8.4296ms |
| 3 | 6 | 3 | 上限 `MaxIterations=10` |
| 4 | 8 | 4 | — |

其他 30fps 相关事实：
- `Substeps=1`：每帧单步 1/30s；`balanced` 不变。`robust` 候选 `Substeps=2`：每帧 2 步 1/60s，迭代仍实际 2 次 → 每帧 4 个迭代-子步组合（与 30fps 原包 4 迭代单步的求解次数相当，但碰撞/插值更细，CPU 约 `balanced` 的 2 倍）。
- 时间步平滑 `p.ChaosCloth.UseTimeStepSmoothing=true`（默认）与 `StartDeltaTime=1/30`：稳态 30fps 平滑值即 1/30；切到 60fps/卡顿时平滑过渡，不改变上述公式结构。若运行时有人把 `p.ChaosCloth.Solver.DisableTimeDependentNumIterations=1`，则迭代不再随 fps 缩放（本项目默认 false，`hemdynamics_rt.py --inspect` 会读取该 CVar）。
- `MaxPhysicsDeltaTime` 默认 1/30：`FillDeltaSeconds` 对超过 1/30 的帧间隔做上限截断，避免长 hitch 一步爆炸。
- 实测验证：`clothpass01_20261222_141633` 遥测 `iterations=4`（原包 2@30fps）；`clothpass01_tuned_20261222_143126` 遥测 `iterations=2`（balanced 1@30fps）；两者 `substeps=1`、粒子数 1871/481 不变。

---

## 5. 参数杠杆评估（为何选这些档位）

| 参数 | 对当前下摆问题的效果 | 代价/风险 | 本阶段处理 |
|---|---|---|---|
| 风阻/升力 Drag/Lift | **主因**。原包 0.035 是整片上翻的直接来源；置 0 后 `tune_wind0` 截图立即正常 | 几乎无额外成本；失去跑动时的自然布料风鼓（当前成品外观更受控） | `minimal/balanced/fast/robust` 均四向置 0；JSON 保留 `air_density_kg_m3`/`wind_velocity_cm_s` 供未来有风场景 |
| 全局点阻尼 `DampingCoefficient` | 0.05→0.12 抑制裙片高速摆动/过冲与翻卷，截图更稳 | 过高会让裙摆发滞/像塑料；0.12 已实测观感好 | `balanced=0.12/0.0`；`robust=0.14/0.02`（局部阻尼候选） |
| 迭代 `SetNumIterations` | 原包 30fps 4 次降到 2 次，sim -33.6%，约束仍足够稳；**同时降开销** | 30fps 收敛略软；60fps 下实际 1 次（时间相关公式保证时间刚度近似一致） | `balanced/fast/robust=1` |
| 子步 `SetNumSubsteps` | 提高碰撞/约束时间分辨率，对后续更快动捕/大摆幅最直接 | CPU 近似线性 ×N | `balanced=1`；`robust=2`（未验证候选） |
| 碰撞厚度 `CollisionThickness` | 3cm 已是原包；增到 4.5cm 可把大腿/膝推离裙面更远，减轻残余擦穿 | 过大可能让裙面在腿间鼓起/僵硬；成本低 | 默认保持 3.0；`robust=4.5`（候选） |
| 摩擦 `FrictionCoefficient` | 原包 0；适度 0.12 让碰撞后的裙面不沿腿滑动太快、减少钻入 | 过大可能粘腿/拉扯；上限引擎 clamp [0,1] | 默认保持 0；`robust=0.12`（候选） |
| CCD | 原包开；防快速粒子穿薄碰撞体。关闭可再省约 40% sim 时间（同会话观察） | 高速/后续动捕下可能增加穿模 | `balanced` 保持 true；`fast` 可关（需 fresh-PIE 复核） |
| AnimDriveStiffness | 0.4→0.55 让裙片更贴近蒙皮目标，减少滞后穿入 | 过大会僵硬；原包无权重图只取 Low | 默认保持 0.4；`robust=0.55/1.0`（候选） |
| 速度缩放/惯性 `LinearVelocityScale/AngularVelocityScale/FictitiousAngularScale` | 原包 0.75/0.75/1.0；调高更贴身但转弯/启停甩动更大，调低更滞后但相对流更大 | 对步态与观感敏感，不宜在无 A/B 数据下改 | 默认不动；模块/JSON 支持调参 |
| 重力 `SetGravity` | 原包 scale=1；可加大重力让裙摆更下垂 | 影响整体动态与布料重量感，未测 | 默认不动；模块/JSON 支持 |
| 速度/加速度 clamp | 可在高速动捕/瞬移边缘保护模拟稳定 | 可能截断自然甩动；默认不启用 | 模块/JSON 支持，默认所有档不启用 |
| 自碰撞 | 原包关闭且非 Animatable，interactor 无法开启 | 需编辑原始资产（禁止） | 不采用 |
| 外部碰撞源 | 现有 `PHYS_Guard` 已有腿/骨盆/手臂形状；隐藏 Source 是人台，错位风险大 | 额外 collider CPU 开销、骨架对齐问题 | 评估后不采用；保留未来同骨架 PhysicsAsset 扩展方向 |

---

## 6. 模块架构、极简接入与安全设计

### 6.1 生产接入（唯一调用点）

`ThreeBodyHeroGuardPass.inl` 差异仅 2 行：

```diff
 #include "GameFramework/PlayerController.h"
+#include "ThreeBodyHemDynamics.inl"
 ...
 			const int32 BodyForced = ApplyForcedLod(Body, Config.Perf.BodyForcedLod, TEXT("Body"));
+			ThreeBodyHemDynamics::Apply(Body);
```

- `Apply(Body)` 在 `Body` 创建并 `RegisterComponent()` 之后调用（此时 `OnRegister()` 已执行 `RecreateClothingActors()`，PIE 世界中交互器已存在；若不存在则只输出 `HEM_DYN_NO_CLOTH_INTERACTOR` 警告，不崩溃、不修改开关）。
- **与 GaitStudio/后续动捕会话合并**：`Stage/Animation/GaitStudio/Candidate/Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 的 11 处改动不涉及本补丁的两个锚点（include 列表末尾与 `ApplyForcedLod` 行后；可选诊断锚点 `UpdateExpression(TimeSeconds);` 也未改），离线检查其锚点各唯一存在 1 次。建议**先合入 GaitStudio，再合入 HemDynamics**：我们的安装器/补丁按锚点插入 2 行并保留 GaitStudio 全部改动；GaitStudio 切到 `ABP_GuardGaitSource`/`Gait.UpdateAbp` 后，`Apply(Body)` 仍只操作 `Body` 的 ChaosCloth interactor、不依赖动画源，`Sample()` 放在动画/状态更新之后。若 HemDynamics 先合并，GaitStudio 安装器的基线哈希冲突检查可能拒绝，需人工按锚点合并。
- 不修改 `LoadConfig`、`FConfig`、`FHeroImpl`、`UThreeBodyHeroAppearance` 的字段/反射/布局；模块状态全部在 `Apply` 的栈上临时对象里，调用结束即释放，无跨帧/跨 PIE 引用。
- 运行期每次需要调参只读 `Content/Data/threebody-hem-dynamics.json`；改 JSON 并重新进入 PIE 即生效，无需编译/重启编辑器/重载资产。
- 若 sidecar 缺失：安全回退为内置 `balanced`（并打 warning）；若 JSON 无效/预设缺失：同样回退内置 `balanced`。若想回退原包请显式设 `preset="asset_default"` 或 `enabled=false`（不要只删文件）。

### 6.2 反射调用为何安全

- `FReflectedCall`：
  - `Target->FindFunction(FName)` 仅接受存在、无返回值、`0 < ParmsSize <= 256` 的函数；
  - `TFieldIterator<FProperty>` 按参数名匹配，校验 `CPF_Parm` 且非 `CPF_ReturnParm`；
  - `FFloatProperty/FIntProperty/FBoolProperty` 用引擎自己的 `SetPropertyValue_InContainer`（正确处理 bool bitfield）；
  - `FVector2D/FVector` 参数校验 `Prop->GetSize()==sizeof(T)` 后按 `GetOffset_ForUFunction()` 写入 16 字节对齐、清零的参数缓冲；任一参数缺失/类型不符立即放弃本次调用并返回 false；
  - `ProcessEvent` 仅在参数完整且校验通过时调用，无局部/跨帧裸指针保存。
- `FindChaosClothInteractor` 只从本 Body 的 `UClothingSimulationInteractor::ClothingInteractors` 中选取运行时类名为 `ChaosClothingInteractor` 的对象；默认不依赖固定资产键名（若配置 `cloth_interactor_name` 也可指定，如运行期观察到的键是 `Wuxia_Clothing_0`）。
- 所有命令只在 game thread 调用；`Apply` 明确检查 `IsInGameThread()`。
- 若后续 UE 小版本改变 UFUNCTION 参数名/签名（本项目固定 UE5.9.0），命令会记 `HEM_DYN_CMD_FAIL ...` 且不影响其他命令/模拟；`hemdynamics_rt.py` 可即时验证并直接用 Python 调参兜底。

### 6.3 热编译/常驻编辑器友好

- 只新增 `.inl`，不新增 `.cpp`/模块规则；`.inl` 被现有 `ThreeBodyHeroAppearance.cpp`（经 `ThreeBodyHeroGuardPass.inl`）包含，UBT/Live Coding 依赖扫描可识别。
- 无 UCLASS/USTRUCT/UPROPERTY/UFUNCTION/GENERATED_BODY；无文件级 static/全局对象/destructor；无 FGCObject/TStrongObjectPtr；无 `new/delete`；不会产生跨 PIE 悬空引用。
- 不修改 `Tools/OpenEditor.ps1`、`Config/`、`.uproject`、任何资产或原始成品。
- 运行期 Python 工具也支持在不编译的情况下直接在当前 PIE 应用/测量各档（效果只在当前 PIE，退出重进回到 JSON 选定档）。

---

## 7. 分档参数（sidecar `Content/Data/threebody-hem-dynamics.json`）

| 档位 | 命令（仅列非空节） | 状态/依据 | 预期 sim 成本（30fps） |
|---|---|---|---|
| `asset_default` | 无（模块不创建命令） | 回退原包；fresh PIE 即还原原表现 | 4 iter × 1 sub = 1.00×（实测 8.43ms） |
| `minimal` | `SetWind(0,0,0,0, 1.225 kg/m³, 0)` | 同会话 `tune_wind0` 截图；翻卷消失，成本不变 | 1.00×（8.75ms 实测噪声内） |
| **`balanced`**（默认） | `SetWind(...0)` + `SetDamping(0.12,0)` + `SetNumIterations(1)` | **fresh-PIE 58/58 PASS，103 截图** | 2 iter × 1 sub = 0.50×（实测 5.60ms，-33.6%） |
| `fast` | balanced + `SetCollision(thickness=3, friction=0, use_ccd=false, self=2)` | 同会话 `tune_noccd` 观察；需 fresh-PIE 复核高速穿模 | 2 iter × 1 sub + 无 CCD（观察 2.91ms，约 -65%） |
| `robust` | `SetWind(...0)` + `SetDamping(0.14,0.02)` + `SetCollision(4.5,0.12,CCD=true,2)` + `SetAnimDrive([0.55,1],[0,1])` + `SetMaxNumIterations(10)` + `SetNumIterations(1)` + `SetNumSubsteps(2)` | **候选、未实机**；面向后续动捕/高速大摆幅 | 2 iter × 2 sub = 1.00×（相对 balanced 约 2×；未实测） |

配置可选字段（模块均支持并 clamp，当前档位未全部启用）：`velocity_scale{linear[3], angular, fictitious_angular}`、`gravity{scale, override, override_vector_cm_s2}`、`velocity_clamps{...}`、`cloth_interactor_name`、`diagnostics.enable`。

**快速切换与回退**：
- 改 JSON `"preset"` → 退出并重进 PIE（无需编译/重启 UE）→ 看 `HEM_DYN_CFG/HEM_DYN_APPLY` 日志与 `hemdynamics_rt.py --inspect`。
- 运行期临时 A/B：`python Stage\Animation\HemDynamics\Tools\HemDynamics\hemdynamics_rt.py --expected-pid <PID> --apply minimal|balanced|fast|robust --inspect`（不退出 PIE；效果持续到退出 PIE 或再次 apply）。
- 回退：`"preset": "asset_default"`（或 `"enabled": false`）重进 PIE；或 `install_hemdynamics.py --restore-backup`；或 `git apply -R` 逆序撤销补丁。

---

## 8. 后续常驻编辑器实机验证方案（本阶段未执行）

### 8.1 合并后冒烟

1. 运行离线 `verify_hemdynamics.py`（49/49）。
2. dry-run/apply 安装器或 `git apply` 核心补丁；由常驻会话做一次编译/Live Coding（不重启编辑器），退出并重进 PIE。
3. 查看 `Saved/Logs/ThreeBody.log` 中本会话行：
   - 期望 `HERO_BUILD ... cloth_disabled=0`；
   - `ThreeBodyHemDynamics: HEM_DYN_CFG preset=balanced source=json enabled=1 commands=3 ...`；
   - `ThreeBodyHemDynamics: HEM_DYN_APPLY preset=balanced source=json applied=3 failed=0 iterations_req=1 substeps_req=-1 effective_iterations_30fps=2 cloth=...`。
   - 若 `HEM_DYN_CMD_FAIL` 出现：对应反射方法/参数名不匹配（不应有；把日志发回即可修）；若 `HEM_DYN_NO_CLOTH_INTERACTOR`：确认 `performance.disable_cloth=false` 且 Body 已注册。
4. 在已运行 PIE 上执行：`python Stage\Animation\HemDynamics\Tools\HemDynamics\hemdynamics_rt.py --expected-pid <PID> --inspect`，核对：
   - `ChaosClothingSimulationInteractor`，`num_cloths=1`、`kinematic_particles≈481`、`dynamic_particles≈1871`、`num_iterations=2`（30fps cap 下）、`num_substeps=1`、`simulation_time_ms` 低于原包；
   - CVar：`p.ChaosCloth.UseLegacyEvolution=1`、`p.ChaosCloth.UseTimeStepSmoothing=1`、`p.ClothPhysics=1`、`p.ClothPhysics.LODThreshold=-1`、`t.MaxFPS` 原值（默认 30）。
5. 跑既有 `Tools/LocomotionQA/locomotion_qa.py --expected-pid <PID> --tag hem_balanced_verify`（不改该工具），确认 58/58 与 `hem_jog_side_L.jpg` 帧 3–8 无上翻、前视/冲刺/蹲行无回归；再跑 `hemdynamics_rt.py --apply fast/robust --inspect` 做快速视觉对照（`robust` 关注裙面是否僵硬/鼓包与 sim 时间；`fast` 关注冲刺/大角度是否穿模）。正式 fresh-PIE 验收每个档改 JSON 重进 PIE。
6. 退出 PIE 后确认 `HERO_RELEASE`、无错误、编辑器仍常驻。

### 8.2 真实穿透诊断（可选，低开销按需）

- 安装核心补丁后再应用 `02_hemdynamics_diag_optional.patch`（或安装器 `--with-diagnostics`），把 JSON `diagnostics.enable=true`。`Apply` 会设置 `Body->bWaitForParallelClothTask=true`（仅诊断期间；增加 game-thread 等 cloth task 的同步开销），`Sample()` 每帧（仅在 `bWaitForParallelClothTask` 为 true 时进入）执行：
  1. `GetCurrentClothingData_GameThread()` 取 `FClothSimulData`；
  2. `World = Data->Transform.TransformPosition(FVector(Data->Positions[i]))`（修正草案“世界空间”误解；源码见上表）；
  3. 用 `Body->GetComponentSpaceTransforms()` + `ComponentToWorld` 将 `PHYS_Guard` 4 条腿胶囊的 bone-local 端点变换到世界（常量由真实资产离线提取并校验，误差 <1e-6cm）；
  4. 计算 2,352 个物理粒子到 4 条胶囊表面的最近有符号距离（负=进入腿胶囊），写入 `Saved/HemDynamics/hem_cloth_diag.ndjson` 每帧一行摘要（约 300B/帧，不含全量点，低开销；但写文件+等待仅诊断时开启）。
- 分析：`python Stage\Animation\HemDynamics\Tools\HemDynamics\hem_diag.py Saved\HemDynamics\hem_cloth_diag.ndjson --out Stage\Animation\HemDynamics\Docs\DIAG_REPORT.json`，关注 `worst_depth_cm`、`frames_with_penetration_lt_0`、`per_leg_max_inside_particles`；阈值默认 `<=0.5cm PASS_MINOR`、`0.5–1.5cm WARN`、`>1.5cm FAIL_PENETRATION`，可按实机标定。测完把 `diagnostics.enable=false`。
- 指标边界：物理模拟粒子 vs `PHYS_Guard` 腿胶囊代理，不等于渲染三角面与裤子网格的精确相交；外裙渲染面由 cloth deformer 从物理粒子映射（5× 映射/核半径 100），可能略有表面偏差；不含 pelvis 胶囊。必须与连续截图共同判定。

---

## 9. Guard 动作 / 后续动捕兼容性

- 调参仅绑定到 `HeroNext_Body` 自己的 `UClothingSimulationInteractor` 实例；不写回 `SK_Guard/Wuxia_Clothing/PHYS_Guard/ChaosClothConfig` 资产，不影响 GuardPass01（其 cloth 仍禁用且无 interactor 修改），不改变共享材质/灯光/动画。
- 模块不依赖具体动画蓝图、AnimSequence、源网格或骨骼名（腿胶囊常量仅用于**可选诊断**，生产 `Apply` 不读骨骼）；后续改用动捕动画/ABP/混合树/不同步幅时，`balanced` 行为仍直接适用。已只读校验与并行 `Stage/Animation/GaitStudio` 候选的 2 个生产锚点/1 个诊断锚点各唯一存在且无 hunk 重叠（建议先合并 GaitStudio 再合并本包；合并时保留对方的 `FGaitRuntime Gait` 与 `Gait.UpdateAbp` 改动）。
- 30fps↔60fps 切换由引擎时间相关迭代公式自动保持近似时间刚度（30fps 2 次 / 60fps 1 次），不会因帧率改变而失去收敛。
- 动捕风险：更大的大腿/膝摆幅（当前 jog 大腿摆幅约 108°、膝屈约 118°、冲刺 810cm/s）可能让原包 3cm 碰撞/零摩擦残留擦穿；此时用 `robust` 档（2 子步/4.5cm/摩擦/AnimDrive 0.55）做 fresh-PIE A/B，必要时通过 sidecar 的 `velocity_scale`/`velocity_clamps`/`gravity` 微调；任何调整都无需改动动画代码。
- 若未来动捕引入手/道具/披风与裙摆碰撞，才需要考虑同骨架 `UPhysicsAsset` 的 `AddClothCollisionSource`；当前不添加，避免错位与 4GB 机器额外开销。

---

## 10. 可行性与尚未验证边界

**已由本阶段离线证明**：
- 原包问题来源与已验证调参链路有真实资产、源码公式、既有运行遥测、5 组 LocomotionQA 数据与截图支撑；
- `balanced` 参数等于 fresh-PIE 通过（58/58、sim -33.6%、30fps 帧时保持）的运行时参数；
- 核心补丁只改 2 行 + 2 个新文件，`git apply --check` 通过、最小性由验证器断言；
- 新模块静态满足无反射/无静态状态/无新链接符号/无未链接直接调用；安装器沙箱覆盖 dry-run/apply/幂等/restore/diagnostics/冲突拒绝；49/49 离线 PASS；
- `PHYS_Guard` 腿胶囊 local 常量与资产解析逐项一致；诊断工具可分析真实 NDJSON（当前无真实 NDJSON，因未启动 UE）。

**尚未验证（后续常驻编辑器会话执行）**：
1. 合并后本模块在 UE5.9 中一次 Live Coding/编译是否零错误（特别是 `ClothingSimulationInteractor.h` include 与模板/反射代码在项目 PCH 下的编译；离线仅做了静态/结构检查，未调用编译器）。
2. 模块首次运行日志 `HEM_DYN_APPLY applied=3 failed=0`（反射参数名与 `ProcessEvent` 实际调用是否与 Python 路径一致）。
3. 模块方式（排队命令在 `Sync` 执行）与 Python 即时调用的观感是否完全一致；`balanced` fresh-PIE 由本模块路径复验。
4. `fast` fresh-PIE 冲刺/转向/动捕极端动作是否穿模；`robust` 视觉是否僵硬/鼓包、sim 时间是否可接受。
5. 真实物理粒子穿透数值（需可选诊断补丁 + NDJSON）与截图量化；4GB 显存/GPU deformer 实机占用（既有测试 GPU mean ~7.35ms、cap30 33.34ms，但未测显存）。
6. 后续动捕动作全流程（跳跃/急停/转身/大摆幅蹲起）回归。

**失败/回退路径**：任何反射命令失败只会打日志（不影响原 cloth 模拟，保持原参数）；若需要立刻回退，改 JSON `asset_default`/`enabled=false` 重进 PIE，或用安装器 `--restore-backup` 恢复 `ThreeBodyHeroGuardPass.inl` 并删除新增的两个文件；不需要重启编辑器（除非合并后首次编译需要 Live Coding 流程处理）。

---

## 11. 文件与离线验证复现

```powershell
cd E:\Projects\ThreeBody
python Stage\Animation\HemDynamics\Tools\HemDynamics\verify_hemdynamics.py
# 当前输出：PASS (49 passed, 0 failed)，刷新 Docs\OFFLINE_REPORT.json 与 Docs\OFFLINE_EVIDENCE.json
```

- 验证器只读工程文件与既有 `Saved/LocomotionQA` 证据；只在 `Stage/Animation/HemDynamics/` 内写报告与临时沙箱（结束即删）；`git apply --check` 为只读；不启动 UE/MCP/编译。
- `Baseline/control_hashes.json` 记录了开工时 12 个控制/资产文件哈希，验证器确认现用 `Source/Content/Tools/Config/*` 与资产未被触碰。

**关键交付路径**：
- `Stage/Animation/HemDynamics/Source/ThreeBody/ThreeBodyHemDynamics.inl`
- `Stage/Animation/HemDynamics/Content/Data/threebody-hem-dynamics.json`
- `Stage/Animation/HemDynamics/Patches/01_hemdynamics_core.patch`
- `Stage/Animation/HemDynamics/Patches/02_hemdynamics_diag_optional.patch`
- `Stage/Animation/HemDynamics/Tools/HemDynamics/{install_hemdynamics.py,hemdynamics_rt.py,hem_diag.py,verify_hemdynamics.py}`
- `Stage/Animation/HemDynamics/Docs/{HEM_DYNAMICS.md,OFFLINE_EVIDENCE.json,OFFLINE_REPORT.json}`
