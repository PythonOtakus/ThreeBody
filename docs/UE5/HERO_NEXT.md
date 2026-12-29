# HeroNext：行旅者（海人）成品外观替换设计与合并手册

> 范围：`Stage/Characters/HeroNext/` 独立暂存交付；**未修改现用工程文件，未启动/操作 UE，未编译，未运行 PIE，未进行 git 提交/清理。**
> 目标资产：已安装 `/Game/Guard` 的 Chinese Ancient Guard（`SK_Guard` / `SK_Guard_Head` / `GRM_Guard1/2` / `ABP_Guard` / 示例动作），参考已验证的 `docs/UE5/GUARD_PASS01.md` 与 `Source/ThreeBody/ThreeBodyGuardPass01.inl` 骨架/重定向/头部/头发/清理实现。
> 约束：仅写 `ThreeBodyHeroAppearance.cpp` + 新增专用 inl + 数据配置；`ThreeBodyCharacter.cpp` 无需改动（零差异）；不改任何 `.h`/`Config`/`.uproject`/`Build.cs`/`GuardPass01`/`WorldDirector`/资产；保持 `ThreeBody` 命名；Live Coding 安全；低显存开销。
>
> **2026-12-22 离线崩溃修复覆盖说明**：`docs/UE5/HERO_NEXT_RESULT.md` 记录首帧在 `CopyPoseLocal` 触发 `NamedValueArray.h:436` 断言（同一 `FAnimationPoseData` 同时作为 `BlendTwoPosesTogether` 两个输入）。本项修复按安全回退约束，已彻底移除手工姿态采样、混合、组件空间写回、程序化姿态叠加与腿 IK，改为复用 `GuardPass01` 已实机验证的 UE 原生 `AnimationSingleNode + PlayAnimation` 路径；并修复 `FSharedString`→`FString` 键转换与 `bAirborne` 编译问题。完整过程、备份/回退、离线构建与回归检查见 `docs/UE5/HERO_NEXT_FIX.md`。下文 §3.5 已同步为当前实现。

---

## 1. 目标与身份边界

- **替换对象**：`AThreeBodyCharacter` 的 `UThreeBodyHeroAppearance`（旧实现用 ProceduralMesh + BasicShapeMaterial 拼出几何人）。新实现完全由 `/Game/Guard` 成品骨骼网格、真实 PBR 材质、Groom 发丝与既有动画蓝图构成，不再创建任何旧几何人体。
- **行旅者独立变体（与王宫门卫区分）**：
  - 隐藏守卫的剑材质槽（`MI_Guard_Weapon`），海人不配青铜剑；
  - 以真实 `MI_Guard_Clo/Misc/Pants/Skirt` 为父级创建 `UMaterialInstanceDynamic`，保留原 `N/ARM` 贴图，仅对 `B`（BaseColor）通过运行时 `UTextureRenderTarget2D` 重着色：深青外袍、暖褐裙摆、冷灰裤、暖皮配件；
  - 头部/眉眼/发丝使用真实 MI 参数微调（`MI_Guard_Head`、`MI_Guard_Face_Eyelashes`、`MI_Guard_Hair` 的 `Color/colorn/RoughnessN/HairMelanin/HairRedness/...`，仅在参数确实存在时写入并记录 resolved 数）；
  - 追加可切换的蒙皮兜帽与背负皮卷小配件，承接既有 `bHeadCovered` / `bCarryingScroll` 玩法状态（旧行旅者外观中的蒙头/携卷仍可读）；主体人形始终是成品守卫资产，不是几何拼人。
- **不触碰身份**：Bo 追随者（`BP_Bo_UE_Optimized_Low` / MetaHuman）、周文王（`AThreeBodyWorldDirector` 内置形象）、王宫守卫 `GuardPass01`、主线规则/UI/输入/相机/移动参数全部保持原样；共享的 `/Game/Guard` MI/Mesh/Groom 资产不被改写，门卫外观不受 MID 影响。

---

## 2. 文件清单与适用条件

### 2.1 暂存目录文件（`Stage/Characters/HeroNext/`）

| 相对路径 | 类型 | 说明 |
|---|---|---|
| `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` | 覆盖既有 cpp | 定义 `UThreeBodyHeroAppearance` 全部既有接口并包含新 inl；保持既有 IWYU 头以满足 `Tools/verify_ue_static.py` |
| `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | 新增 | 非反射实现（命名空间 + 普通结构，无 `UCLASS/USTRUCT/UPROPERTY/UFUNCTION/GENERATED_BODY`） |
| `Content/Data/threebody-hero-next.json` | 新增 | 数据配置（`pass=HERO_NEXT`，22 个对象引用，全部位于 `/Game/Guard`） |
| `Baseline/Source/ThreeBody/ThreeBodyHeroAppearance.cpp` | 改前快照 | SHA-256 `00f7ff4c17bf8b3290b90415a6da66c0988ac6d13542aa92b5a138f5395039dd`（85,989 B） |
| `Baseline/Source/ThreeBody/ThreeBodyCharacter.cpp` | 改前快照 | SHA-256 `d9a0a6463bff4dad45b16052d3f2dca96a310b13758e5d9524dfd0464a947f4d`（11,951 B）；**安装时不修改** |
| `Baseline/Source/ThreeBody/ThreeBodyHeroAppearance.h` | 改前快照 | SHA-256 `c258eabb508ecd519b273e3f09e7dfb5b0a123727db51a451dc6f8a59ed6994c`（2,552 B）；**不改** |
| `Patches/ThreeBodyHeroAppearance.cpp.patch` | 补丁 | 从基线精确 diff 到暂存 cpp（unified diff，含 BOM 字节） |
| `Patches/HeroNext_new_files.patch` | 补丁 | 新增 inl 与 JSON 的新文件补丁 |
| `Tools/HeroNext/build_hero_next.py` | 工具 | 生成/核验配置（若在 Stage 目录运行写入 Stage 的 Content/Data） |
| `Tools/HeroNext/verify_hero_next.py` | 工具 | 离线综合验证（见 §7） |
| `Tools/HeroNext/simulate_motion.py` | 工具 | 离线原生单节点状态/播放率/切换模拟 |
| `Tools/HeroNext/install_hero_next.py` | 工具 | 增量安装/预演/备份/回滚 |
| `Tools/HeroNext/review_hero_next.py` | 工具 | 实机 MCP 验收与截图（不启停 PIE） |
| `docs/UE5/HERO_NEXT.md` | 文档 | 本文件 |
| `docs/OFFLINE_REPORT.json` | 报告 | 离线验证结果、哈希、预算 |

候选文件最终 SHA-256：`ThreeBodyHeroAppearance.cpp` `759dee788152f5f6ac97db2b10ff1cc43c7c2e794a266f1dc74c0903d8d8d122`（3,868 B）；`ThreeBodyHeroGuardPass.inl` `f7ce359aee835f0469956bd6eab614785289e7d973886aad1f7fa9f8bf60a237`（80,875 B）；`threebody-hero-next.json` `d8662c7d866ea4497e100e5bae3a959a210727b2cffdb04c8b85ddf0eb1d5d42`（10,154 B，2026-12-22 安全回退修正版）。

### 2.2 合并后工程位置

- 覆盖：`Source/ThreeBody/ThreeBodyHeroAppearance.cpp`
- 新增：`Source/ThreeBody/ThreeBodyHeroGuardPass.inl`、`Content/Data/threebody-hero-next.json`
- 工具：`Tools/HeroNext/{build_hero_next,verify_hero_next,simulate_motion,install_hero_next,review_hero_next}.py`
- 可选：`docs/UE5/HERO_NEXT.md`
- **零改动**：`ThreeBodyCharacter.cpp`、`ThreeBodyCharacter.h`、`ThreeBodyHeroAppearance.h`、`ThreeBodyGuardPass01.inl`、`ThreeBodyWorldDirector.*`、`ThreeBodyGameMode.*`、`ThreeBodyHUD.*`、`ThreeBodyPlayerController.*`、`Config/`、`ThreeBody.uproject`、`Source/ThreeBody/ThreeBody.Build.cs`、`Tools/OpenEditor.ps1`、`/Game/Guard/**`、`/Game/Chaoge/**`。

### 2.3 适用条件

1. `/Game/Guard` 已安装且包含配置列出的 22 个对象（离线校验逐项核对磁盘 `.uasset`）。
2. 合并目标 `ThreeBodyHeroAppearance.cpp` 与 `Baseline` 哈希一致（或已安装同一份候选文件）；否则安装器拒绝覆盖（`--force` 才先备份后覆盖），或改用补丁人工三路合并。
3. 同一常驻 UE 5.9 编辑器 Live Coding：无新反射类型/头文件布局变更；无 `Build.cs` 模块新增（仅使用现有 `Engine`/`Core`/`CoreUObject`/`ProceduralMeshComponent` 模块；Groom 继续通过反射访问 `/Script/HairStrandsCore.GroomComponent`，不新增依赖）。
4. 资产与配置均位于磁盘工程目录；无需保存/新建任何 UE 资产。
5. 安装后从工程根运行 `Tools/HeroNext/verify_hero_next.py` 时仍会读取 `Stage/Characters/HeroNext/{Baseline,Patches,Tools}` 做基线/补丁/沙箱复核；验收完成前请保留 `Stage/Characters/HeroNext/`（安装器不会删除它）。

---

## 3. 运行时设计

### 3.1 资产装配（轻量、异步、按需回退）

- 配置路径：`Content/Data/threebody-hero-next.json`（`pass=HERO_NEXT`，由 `build_hero_next.py` 确定性生成）。
- `UThreeBodyHeroAppearance::Build` → `FImpl::Initialize` 读取配置并发起**单次** `FStreamableManager::RequestAsyncLoad`：
  - 21 个运行时对象（主源 `SKM_Quinn_Simple`、`SK_Guard`、`SK_Guard_Head`、`ABP_Guard` 包、2 Groom + 2 Binding、6 动画、7 个真实 MI；约 63.9 MB / 60.9 MiB 序列化体量）；
  - **不包含**整包、`BP_Guard`、`ABP_Unarmed`、示例关卡 `OverView`、`LevelPrototyping`、Rigs/CR_Mannequin、控制台/Input；`SKM_Manny_Simple`（15.8 MiB）仅当主源不可用时在完成回调中同步回退加载。
- 异步回调只捕获 `TWeakObjectPtr<UThreeBodyHeroAppearance>`，回到游戏线程后校验弱引用/`bDestroyed`，统一解析对象；装配/渲染资源创建延后到下一次角色 Tick，避免在加载回调中重入渲染。
- 未就绪前不显示旧程序化几何体（角色暂时无可见组件），就绪后组件在玩家 Tick 中一次装配；`HERO_WAIT_LOAD`、`HERO_LOAD_REQUEST`、`HERO_LOAD_DONE`、`HERO_LOAD_ERROR` 等日志使用 `ThreeBodyHeroNext:` 前缀，**刻意避开** `GuardPass01` 脚本会统计的 `LOAD_BEGIN/LOAD_SHARED/LOAD_FAILED/LOAD_INCOMPLETE/...` 键名，避免干扰既有验收/回归脚本。

### 3.2 组件层级与重定向

```
Owner (AThreeBodyCharacter)
└─ CapsuleComponent
   └─ HeroNext_VisualRoot            (每帧 z=-胶囊半高，脚底贴地)
      └─ HeroNext_Source             (SKM_Quinn_Simple/回退 Manny；隐藏、AlwaysTickPoseAndRefreshBones、原生单节点播放)
         └─ HeroNext_Body            (SK_Guard；ABP_Guard；ParentSkeletalMeshComponent 重定向)
            └─ HeroNext_Head         (SK_Guard_Head；LeaderPose=Body；保留6真实材质槽与51 Morph)
               ├─ HeroNext_Groom0    (GRM_Guard1 + Binding；挂 Head；模拟/投影关闭)
               ├─ HeroNext_Groom1    (GRM_Guard2 + Binding；同上)
               └─ HeroNext_Cowl      (ProceduralMesh 小配件，蒙头时显示；挂 head 骨)
            └─ HeroNext_Scroll       (ProceduralMesh 小皮卷，携卷时显示；挂 spine_04 骨)
```

- Source：关闭碰撞/物理/重力/导航/贴花/阴影，`SetHiddenInGame(true)`；完全复用 `GuardPass01` 已验证的原生单节点路径：`VisibilityBasedAnimTickOption = AlwaysTickPoseAndRefreshBones`、`SetAnimationMode(AnimationSingleNode)`、`PlayAnimation(Seq, bLoop)`，由源网格自身 tick 求值，不再手工写入组件空间变换；`ApplyVisibility` 在显示/隐藏（飞行观景）时同步启停 Source/Body/Head/Groom tick。Body 仍保留 `AddTickPrerequisiteActor(Owner)` 与 `AddTickPrerequisiteComponent(Source)`，Head `AddTickPrerequisiteComponent(Body)`，Groom `AddTickPrerequisiteComponent(Head)`，确保“Actor Tick 状态更新 → Source 原生求值 → Body 重定向 → Head LeaderPose/配件/Groom”顺序稳定。
- Body：`SetAnimInstanceClass(ABP_Guard_C)`；关闭 ChaosCloth（`bAllowClothActors=false; bDisableClothSimulation=true`）；关闭 UpdateRateOptimization；`SetForcedLOD` 按实际 LOD 数钳制（`SK_Guard` 仅 1 级，请求 2 夹到 1 并写 `HERO_LOD ... lods=1 requested=2 applied=1` 如实日志）；只渲染不参与碰撞/物理/导航。
- Head：`SetLeaderPoseComponent(Body, true, true)`，保留头网格 6 个真实材质槽（头/牙/右眼/睫毛/遮蔽/泪液），独立 tick 更新表情 Morph；`SK_Guard_Head` 仅 1 级 LOD 同样如实记录。
- Groom：继续走反射创建 `/Script/HairStrandsCore.GroomComponent`；注册前通过反射写 `SimulationSettings.bOverrideSettings=true` 与 `SolverSettings.bEnableSimulation=false`，无 `[Groom] override` 警告；Groom 不投影、不参与碰撞/物理；注册到 Head 骨骼后通过 `UPrimitiveComponent::SetMaterial` 套用头发变体 MID。
- 材质槽匹配：按 `USkeletalMesh::GetMaterials()[i].MaterialInterface->GetName()` / `MaterialSlotName` 包含关键字解析（`Guard_Clo/Misc/Pants/Skirt/Weapon/Head/Face_Eyelashes`），找不到仅告警不崩溃。
- 隐藏武器：按 `GetLODInfo(0)->LODMaterialMap` 处理（为空时直接 `ShowMaterialSection(Slot, 0, false, 0)`），日志 `HERO_HIDDEN_SLOT target=Body label=Weapon index=4 hidden=1`。

### 3.3 真实材质实例 + 运行时调色

- 真实 MI 父级（显式异步加载，约 170 KB）：`MI_Guard_Clo/Misc/Pants/Skirt/Head/Face_Eyelashes/Hair`；资产自带 `M_Guard_Base`（已验证只提供纹理参数 `B/N/ARM`，无颜色参数）。
- 衣料调色（4 个槽）：
  1. `UMaterialInstanceDynamic::Create(真实 MI, App)` 得到 MID（加入 `App->MaterialInstances` 与实例 `FGCObject`）；
  2. 读取父级 `B` 纹理参数（真实 `T_Guard_*_B`）；
  3. 创建 `UTextureRenderTarget2D`（`RTF_RGBA8_SRGB`、`bAutoGenerateMips=false`、`InitAutoFormat(Res,Res)`、`UpdateResourceImmediate(true)`），用 `FCanvas` + `FCanvasTileItem` 以调色乘以原 BaseColor 绘制一次（4 次绘制/整个生命周期），把 RT 赋给 MID 的 `B` 参数；原 `N/ARM` 保留。
  4. 若 `B` 参数缺失/RT 不可用，保留真实 MI 原材质并记录 `HERO_TINT_FALLBACK`，不影响可用性。
  - 默认调色（线性乘法，可在 JSON 调整）：Clo `[0.55,1.35,1.60]` 深青、Skirt `[1.55,0.75,0.50]` 暖褐、Pants `[0.55,0.65,0.80]` 冷灰蓝、Misc `[1.15,0.85,0.65]` 暖皮；配件另用 512/256 小 RT（兜帽 512、皮卷卷体/束带 256）。
  - RT 静态占用：4×1024²×4 + 1×512²×4 + 2×256²×4 ≈ **17.5 MiB**（不含共享源贴图）。
- 头部/眉眼/发丝：`TrySetScalar/TrySetVector` 先 `Get*ParameterValue` 确认参数真实存在再写入（避免静默无效与虚构参数）；日志 `HERO_MAT ... scalars=a/n vectors=b/m`。若资产参数名与预期不符，只跳过该参数不报错。
- 颜色/调参均不改写 `MI_Guard_*` 资产本体，只作用于 MID/RT，因此门卫与后续 Play 实例不受影响。

### 3.4 配件（仅小道具，不是人体）

- `HeroNext_Cowl`（挂 Head `head` 骨）：13×8 网格双面壳（外/内两张 section），正前方按高度留 20°–124° 面部开口，顶点范围约头颅后侧/顶部到肩部（±35 cm）；材质为基于真实 MI 的小尺寸调色 MID；默认隐藏，`bHeadCovered` 时显示并同时隐藏两套 Groom（避免头发穿出），`bHeadCovered` 关闭即恢复。
- `HeroNext_Scroll`（挂 Body `spine_04` 骨）：对角斜跨后腰的卷体圆柱 + 两道束带，约数百三角形；默认隐藏，`bCarryingScroll` 时显示。初始相对位置由骨骼参考姿态换算，之后随脊柱动画运动。
- 配件均 `NoCollision`、不参与物理/导航，属于已完成胸前/背后状态的小道具；主要人形/头部/头发/衣甲全部来自成品骨骼网格与真实材质。

### 3.5 动作系统（原生单节点播放 + ABP_Guard 重定向，安全回退）

不创建新动画资产、不加载 `ABP_Unarmed`/ControlRig，也**不做任何纯代码姿态建模**。复用 `GuardPass01` 已实机验证的原生路径：

1. **隐藏源网格只做原生播放**：`Source` 设为 `AlwaysTickPoseAndRefreshBones`，使用 `SetAnimationMode(EAnimationMode::AnimationSingleNode)` + `PlayAnimation(Seq, bLoop)` / `SetPlayRate(Rate)` 播放既有 `AnimSequence`（`MM_Idle`、`MF_Unarmed_Walk_Fwd`、`MF_Unarmed_Jog_Fwd`、`MM_Jump`、`MM_Fall_Loop`、`MM_Land`），由源网格自身 tick 求值；`ABP_Guard` 的 `RetargetPoseFromMesh` 从 `ParentSkeletalMeshComponent` 读取并重定向到 `SK_Guard`，`Head` LeaderPose 跟随，布料禁用，Groom 绑定头部。
2. **安全状态切换**：`Update` 仅维护状态机与只读状态日志，不采样/混合/写组件空间姿态：
   - 速度带沿用原阈值：`IdleW/WalkW/JogW` 由平滑速度计算，`JogW > 0.5` 选原生 `jog`、`WalkW > 0.25` 选原生 `walk`，否则 `idle`；Walk/Jog 播放率按 `Speed / NaturalSpeed`（配置 fallback 170/450 cm/s）并夹在配置上下限。
   - 空中状态机：起跳（竖直速度 > 20）切原生 `jump`（单次）→ 条件（`JumpTime ≥ 0.78*JumpLen` 或竖直速度 < -60）切原生 `fall`（循环）；走下边缘直接 `fall`；落地切原生 `land`（单次），到 `LandLen * LandFadeEnd` 后回到地面原生序列。
   - 仅在原生序列 key 变化时调用 `PlayAnimation`（避免每帧重置动画），key 不变时只更新 `SetPlayRate`；日志 `HERO_ANIM key=... loop=... rate=...`、`HERO_STATE key=idle|walk|jog|jump|fall|land ...`。
   - `HERO_CALIB` 仅记录配置的 fallback 自然速度（`mode=fallback_native`），不再做运行时手工姿态采样标定。
3. **移除的风险路径**：`CopyPoseLocal`/`EvalSeqLocal`/`BlendPosesLocal`/`PoseToComponentSpace`/`WriteSourcePose`、`FCompactPose`/`FBlendedCurve`/`FStackAttributeContainer`/`FAnimationPoseData`/`BlendTwoPosesTogether`、组件空间写回、`ApplyProceduralOverlay`/`SolveLegIKCS`/`RotateSubtreeCS` 全部从运行时移除（仅保留一次性静态参考骨换算 `FillUpComponentSpaceTransforms` 用于配件初始挂点）。
4. **降级说明**：蹲伏保留胶囊半高/`HERO_CROUCH` 状态与日志，但不再注入程序化蹲伏姿态；拾取/打击/鞠躬/蒙头动作保留只读 GameMode 状态触发的 `HERO_ACTION` 日志与计时（供验收探针与表情增益使用），不注入程序化动作姿态。这是“宁可保留安全的动作切换也不要冒险”的明确取舍，避免在无法实机验证的情况下使用手工姿态/IK 链路。
5. **表情**：解析 8 个 Morph（`EyeBlinkLeft/Right`、`BrowDownLeft/Right`、`EyeSquintLeft/Right`、`MouthPressLeft/Right`），4.8 s 周期眨眼 0.13 s + 轻微警觉表情，动作中增益 1.8×；日志 `HERO_EXPR_SETUP resolved=8/8`、`HERO_EXPR_BLINK`（原生 `SetMorphTarget`）。
6. **主状态日志**：`HERO_STATE key=...`、`HERO_CROUCH on=0/1`、`HERO_ACTION kind=pickup|strike|bow|cover why=...`、`HERO_HEAD_COVER`、`HERO_CARRY`、`HERO_SHOWN`、`HERO_ANIM`，供实机探针自动断言。

### 3.6 可见性、G 视角与清理

- `SetShown(false)`（飞行观景）隐藏根节点并停 Source/Body/Head/Groom tick；`SetShown(true)` 恢复并保持 Source 隐藏。`SetHeadCovered`/`SetCarryingScroll` 更新 Groom/Cowl/Scroll 可见性。`ResetMotion` 清空空中/蹲伏/动作状态、GameMode 基线与原生序列 key，下次 Update 重新从待机/目标状态开始原生播放。
- **G 视角**：不读写 `ThreeBodyGuardPass01` 的状态，不使用其相机/灯光；共享 `/Game/Guard` 资产内存，不重复加载贴图。G 进入门卫预览/退出恢复玩家视点由既有逻辑负责，本实现保持主角组件继续可见/更新；验收脚本自动测试 G 进入与退出后主角仍在、视点恢复、Bo/导演仍在。
- **PIE 退出清理**：无全局静态表/`FDelegateHandle`/世界清理全局 lambda；`FImpl` 继承 `FGCObject` 持有全部加载对象/MID/RT；异步回调只捕获 `TWeakObjectPtr`；`UThreeBodyHeroAppearance::BeginDestroy` 调用 `Shutdown`：取消并释放 `FStreamableHandle`、清空 `GCObjects` 与 `Assets` 裸指针、清空组件/材质指针并记录 `HERO_RELEASE built=%d objects=%d async_handle=%d`；组件 Outer 为玩家 Actor 且登记在既有 `App->OwnedVisuals` UPROPERTY，随 PIE 世界销毁，无跨 PIE 旧指针。

### 3.7 性能与显存

- 每帧 CPU：原生单节点 Source 播放 1 条既有 AnimSequence（原生引擎求值与 ABP_Guard 重定向）、状态机/只读 GameMode 快照、1 次 8 Morph 表情更新；无手工姿态采样/混合/IK/组件空间写回；无逐帧资产加载/无动态材质重建；RenderTarget 仅装配时绘制一次。
- 显存：共享 `/Game/Guard` 源网格/贴图/材质（同一 PIE 中门卫预览复用同一批 UObject）；新增约 17.5 MiB RGBA8 RT + 若干 MID/小配件网格（约数百三角形）。Body/Head 阴影开、Groom 不投影、布料与 Groom 模拟关闭、Source 不渲染不投影。
- 单 LOD 事实：`SK_Guard`/`SK_Guard_Head` 资产只有 LOD0；配置请求 forced LOD=2 在运行时钳制到 1 并如实日志，不声称已有 LOD1 减面。
- 首次加载：沿用 Guard Pass01 实测的 DDC 构建特性（首次冷加载可能数十秒，DDC 热后极快）；本实现异步请求不阻塞 `BeginPlay`，未就绪时保持无旧几何体显示。

---

## 4. 配置参数速查（`Content/Data/threebody-hero-next.json`）

| 区块 | 关键项 | 默认/说明 |
|---|---|---|
| `assets` | `source_mesh`/`source_fallback_mesh`/`body_mesh`/`head_mesh`/`anim_blueprint`/`grooms`/`animations`/`material_bases` | 全部位于 `/Game/Guard`，22 个对象磁盘核验 |
| `appearance.materials` | `tint_enabled`、`body_slots[4]`、`hidden_body_slots[Weapon]`、`head_slots[2]`、`hair_groom`、`accessories` | 改色只需改 `tint_color`（线性乘色 0..2.5）与 `tint_resolution` |
| `appearance.accessories` | `cowl/scroll` 的骨骼名、`pivot_offset_cm`、`cast_shadow` | 兜帽挂 `head`，皮卷挂 `spine_04` |
| `performance` | `async_load`、`hide_until_ready`、forced LOD、阴影、`disable_cloth`、`groom_simulation`、`max_tint_resolution` | 低配默认：布料关、Groom 模拟/投影关、LOD 钳制 |
| `expression` | 眨眼周期/时长、眉/眯眼/抿唇、动作增益 | 轻微自然表情 |
| `animation` | 步速带、自然速度 fallback、播放率上下限、空中切换阈值、落地/蹲伏/拾取/互动参数 | 调手感/防滑步主入口 |
| `review` | `test_spot_cm`、`wood_vantage_cm`、`talk_vantage_cm`、`headcover_vantage_cm`、镜头臂距 | 实机脚本取景与交互定位 |

修改配置后运行 `python Tools\HeroNext\build_hero_next.py`（在 Stage 树中生成）与 `verify_hero_next.py`；如已安装，注意同步更新暂存与工程配置。

---

## 5. 合并后实测清单（由后续会话执行；本阶段未做）

1. `Tools/verify_ue_static.py` 与 `Tools/HeroNext/verify_hero_next.py` 离线通过。
2. 非 PIE 下 Live Coding 编译成功；编辑器 PID 不变，无自动重启。
3. 进入嵌入 Selected Viewport PIE，等待 `HERO_LOAD_DONE ... ready=1` 与 `HERO_BUILD`：
   - Source 隐藏；Body=`SK_Guard` + `ABP_Guard`；Head=`SK_Guard_Head` LeaderPose=Body；2 个 Groom 绑定；武器槽 `HERO_HIDDEN_SLOT`；无 T 姿、无旧程序化人体。
   - 观察 `HERO_TINT`/`HERO_TINT_FALLBACK`：若出现 fallback（某些引擎/资产参数差异），先记录再决定是否调整；若 RT 调色偏色，只需改 JSON `tint_color` 后重进 PIE。
4. 运行 `python Tools\HeroNext\review_hero_next.py --expected-pid <PID>`：自动产出 `summary.json`、`frame_timings.json` 与 17 张截图（正/背远近距离、3/4、蹲伏、跳跃/滞空/落地、走/跑、拾木、对话动作、蒙头、携卷、G 门卫预览、G 退出恢复）。检查 `RESULT: PASS`。
5. `stop_pie.py` 退出 PIE 后运行 `python Tools\HeroNext\review_hero_next.py --cleanup-log` 检查 `HERO_RELEASE`（须在最后一次 `HERO_BUILD` 之后且无 HeroNext 错误行），并确认编辑器仍常驻。
6. 回归：现有 `capture_acceptance.py`、`interaction_probe.py`、`review_guard_pass01.py`（确认 G 预览/门卫仍工作，日志键不冲突，Bo ACCEPT 日志仍在）。

---

## 6. 已知限制与调参建议（实测前必读）

1. **离线构建与实机边界**：当前实现已通过离线 UBT/UAT 构建与静态/回归检查（见 `docs/UE5/HERO_NEXT_FIX.md`）；但本轮禁止启动 UE/PIE，所有实机观感、资产加载耗时/显存实占、`ABP_Guard` 重定向观感、配件渲染、G 预览/门卫回归与帧时仍需后续在唯一常驻编辑器内验收，不得视为已实机通过。
2. **单 LOD**：资产仅 LOD0，远景开销靠不投影 Source、Groom 不模拟/不投影、共享资产降低总占用。
3. **首次加载耗时**：若该常驻编辑器从未加载过 `/Game/Guard`，首次异步加载仍需 DDC/贴图构建（可能数十秒）；建议先在编辑器加载一次或让 DDC 热后再验收；若必须消除首次等待，后续可改 `FStreamableManager` 预取策略（本阶段不引入额外复杂度）。
4. **RT 调色**：FCanvas 绘制采用线性乘色并写入 `RTF_RGBA8_SRGB`；不同渲染路径下饱和度/亮度可能偏保守，按 PIE 截图微调 JSON `tint_color` 即可，无需改代码/资产。若 `M_Guard_Base` 的 `B` 参数名或 RT 资源在目标构建不可用，会自动回退为真实 MI 原贴图（仍然可用，只是颜色与门卫更接近）；日志 `HERO_TINT_FALLBACK` 会明确提示。
5. **程序化配件材质**：兜帽/皮卷使用 `ProceduralMeshComponent` + 真实 MI 派生 MID；若引擎对 `bUsedWithSkeletalMesh` 材质在 PMC 上出现渲染警告/不显示，可在 JSON 将对应 `tint_enabled` 设为 false 或后续替换为静态成品小道具（不影响主体守卫外观；本阶段不新建资产）。配件只承接状态，不是主视觉。
6. **蹲伏/拾取/互动降级**：为保证离线可确信安全，本实现不再用代码叠加蹲伏/拾取/打击/鞠躬/蒙头姿态或腿 IK；蹲伏仅保留胶囊半高与状态日志，动作仅保留只读状态触发日志与表情增益。原生 `MM_Idle/Walk/Jog/Jump/Fall/Land` 仍正常切换；如后续实机确认需要蹲伏/动作专属观感，应优先引入/复用 UE 原生动画资产而非恢复手工姿态混合。
7. **手部/脚底细节**：脚底接触由原生源动画经 `RTG_Guard` 重定向保证；如见轻微滑步，可调整 JSON `walk_natural_speed_fallback`/`jog_natural_speed_fallback` 或播放率上下限（`HERO_CALIB mode=fallback_native` 日志会输出当前 fallback）。`SK_Guard` 裙摆骨骼未在源骨架中独立驱动，蹲伏时裙摆仅跟随胶囊/身体重定向，需后续实机目检。
8. **头身匹配**：沿用 Guard Pass01 验证的 `SK_Guard_Head` LeaderPose + 同骨架；若更改 `appearance.scale` 会同时影响头身与脚底高度，默认 1.0。

---

## 7. 离线验证与工具说明

- `python Stage\Characters\HeroNext\Tools\HeroNext\build_hero_next.py`：生成配置（UTF-8 无 BOM、LF 换行，确定性可复现）并核对 22 个对象磁盘存在（本次输出 79,720,770 B 引用体量、21 个运行时对象约 63.9 MB / 60.9 MiB）。
- `python Stage\Characters\HeroNext\Tools\HeroNext\verify_hero_next.py`：离线综合验证（当前 **252/252 通过**，2026-12-22 修正版），覆盖：
  - 基线/安装状态哈希（cpp/Character/Header）、补丁/安装器沙箱（dry-run/apply/幂等/备份/回滚/冲突拒绝）、**真实 `git apply` 临时仓库逐字节回放（Character.cpp 不动）**；
  - 配置 schema/可复现性/资产路径与预算、骨架/材质参数（`B/N/ARM`/`Color/colorn/RoughnessN`）/Morph/材质槽/Groom 绑定/动画骨架元数据；
  - C++ 静态安全（无反射宏、无文件级静态、无全局清理句柄、弱回调异步加载、FGCObject+Shutdown+取消句柄、隐藏武器槽、真实 MI→MID→RT 调色、表情/头发/配件、Guard 日志键隔离、BOM/括号平衡、既有 IWYU 头与 `UThreeBodyHeroAppearance` 方法完整性）；
  - **崩溃触发路径回归**：强制检查所有手工姿态 token（`FAnimationPoseData`/`FCompactPose`/`FBlendedCurve`/`FStackAttributeContainer`/`GetAnimationPose`/`BlendTwoPosesTogether`/`CopyPoseLocal`/`EvalSeqLocal`/`WriteSourcePose`/`FMemMark`/`GetEditableComponentSpaceTransforms` 等）在可执行代码中不存在、无同源双输入 `BlendTwoPosesTogether` 调用、无程序化姿态叠加/腿 IK；并要求存在 GuardPass01 已验证的原生单节点 `AnimationSingleNode + PlayAnimation + AlwaysTickPoseAndRefreshBones` 路径、`FString(*Pair.Key)` 与无失效 `WriteSourcePose/bAirborne` 路径；
  - 原生状态权重/播放率/空中状态机模拟子进程、实机脚本离线语法与截图覆盖项检查；
  - 另以临时工程镜像实测“安装器 `--apply --with-docs` → 从镜像运行 `Tools/HeroNext/verify_hero_next.py`”，安装后模式同样通过；
  - 结果写入 `Stage/Characters/HeroNext/docs/OFFLINE_REPORT.json`。
- `python Stage\Characters\HeroNext\Tools\HeroNext\simulate_motion.py`：纯 Python 数值模拟；验证 Idle/Walk/Jog 权重归一与原生 key 选择、Walk/Jog 播放率夹紧、60 Hz 跳跃 `idle→jump→fall→land→idle` 原生单节点切换序列与动作计时（不再模拟手工 IK/姿态叠加）。
- `python Stage\Characters\HeroNext\Tools\HeroNext\install_hero_next.py --help` / `--dry-run` / `--apply` / `--restore-backup <dir>`：见 README §3。
- `python Stage\Characters\HeroNext\Tools\HeroNext\review_hero_next.py --help`：实机 MCP 验收参数；`--cleanup-log` 为退出 PIE 后离线日志检查（本项修复轮次未执行实机）。

> 本项修复轮次明确**没有**执行：启动/操作 UE 编辑器或游戏、Live Coding、PIE、独立进程/窗口、桌面输入、截图、git 提交/清理、系统/引擎修改、上传/付费。已执行的是离线备份/回退演练、离线静态/沙箱/回归校验与真实离线 UBT/UAT 编译（证据见 `docs/UE5/HERO_NEXT_FIX.md`）。
