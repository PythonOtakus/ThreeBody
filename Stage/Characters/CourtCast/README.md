# Stage/Characters/CourtCast · 拉绳甲士 28 人 + 干仓守兵真实资产与动作包

> 工作目录：`E:\Projects\ThreeBody\Stage\Characters\CourtCast`（本任务唯一写入位置）
> 目标工程：`E:\Projects\ThreeBody\ThreeBody.uproject` · UE 5.9
> 本阶段**未**操作 UE/桌面/编辑器 MCP、**未**启动/关闭/重启任何编辑器或游戏/Standalone、**未**运行构建/热编译/PIE/导入脚本、**未**修改正式 `Source/Content/Config/ThreeBody.uproject/Tools/其它 Stage`、**未** `git commit`/`git clean`、**未**付费/代选许可/接受新条款/读取凭据/上传项目内容。下文所有验证均为**离线**静态/Blender 结果，不冒充实机结果。

---

## 1. 现状核对与“不重复/不越界”结论

| 场景 | 现状（已只读核对） | 本包处理 |
|---|---|---|
| 拉绳甲士 7 组 × 4 = 28 人 | `ThreeBodyWorldDirector.cpp::BuildPendulums()` 中用 `BuildFigureParts(WorkerRoot, 4)` 生成旧几何人 | **替换**为 `ThreeBodyCourtCast::AddRopeGuard(this, WorkerRoot, S, J)`；真实 `SK_Guard`/`SK_Guard_Head` + 7 个相位母体 + 21 个 LeaderPose 跟随者 |
| 干仓守兵 1 人 | `BuildFigures()` 中 `CreateFigure(EThreeBodyFigure::Guard, 2, (502,-265), ...)` 复用 Style 2 旧几何（与纣王共用 Style 2） | **只改干仓分支**：保留 `FigureRoots[3]`/`ThreeBodyPortraitLight::TagFigureRoot` 语义，挂真实守兵（完整外观 + 2 Groom 仅此 1 人） |
| 纣王 | 同一 `CreateFigure(King, 2, ...)` / `BuildFigureParts` Style 2 分支 | **完全未动**（overlay 中保留原调用与 Style 2 代码） |
| 洞门守兵 | 已由 `ThreeBodyGuardPass01.inl` 用真实 `SK_Guard` 系列接入（`GuardGateL/R`，近距按需加载 + G 预览） | **完全未动**；`ThreeBodyCourtCast` 不创建任何洞门守兵，不重复 |
| 玩家（行旅者/海人） | `ThreeBodyHeroGuardPass.inl` + `threebody-hero-next.json`：成品材质、Groom、ChaosCloth、兜帽/皮卷配件 | **完全未动**；本包拉绳队无 Groom、精简头/身槽位、土褐调色 MID，与玩家发式/衣着/装备颜色/配件区分 |
| 文王 / Bo（追随者） | 既有实现 | **完全未动** |
| 巨摆结构/绳/滑轮 | `BuildPendulums()` 中既有结构 | **未改任何一行**；只在 28 人创建点替换为真实守兵，并用运行时计算的绳线横向偏移把 row0 守兵对齐到既有绳线 |

**只改必要的 28 人创建点与干仓守兵分支 + 最小生命周期接入**：`ThreeBodyWorldDirector.cpp` 共 5 处替换、13 行 diff（含 1 行 include、1 行 Reset、1 行 28 人调用、干仓分支 7 行、1 行 Tick）；不新增 `UCLASS/USTRUCT/UPROPERTY/UFUNCTION`，不改头文件/类布局/Config/`.uproject`/`Build.cs`/`Tools`。

---

## 2. 交付物清单（全部在 `Stage/Characters/CourtCast`）

| 路径 | 内容 | 备注 |
|---|---|---|
| `Overlay/Source/ThreeBody/ThreeBodyCourtCast.inl` | 运行时非反射实现（28 拉绳甲士 + 1 干仓守兵） | 纯 ASCII；可直接作为 `Source/ThreeBody/ThreeBodyCourtCast.inl` 合入 |
| `Overlay/Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 已接入最小改动的 director 副本 | 与 `Baseline/Source/ThreeBody/ThreeBodyWorldDirector.cpp` 生成最小 diff |
| `Patches/CourtCast_combined.patch` | 合并补丁（新增 inl + 修改 director） | 已在 Stage 沙箱真实 `git apply --check` / `git apply` / 回滚演练 |
| `Patches/01_ThreeBodyCourtCast.inl.patch`、`02_ThreeBodyWorldDirector.cpp.patch` | 分项补丁 | 同左 |
| `Assets/Anims/CC_RopePull_Loop.bundle.json` | 新拉绳循环：93 骨、30fps、120 帧/121 keys、4.0s、UEFN 骨架原始 FK | Blender 离线生成；供后续 UE 导入脚本创建 AnimSequence |
| `Assets/Anims/CC_RopePull_Loop.bundle.sha256` | bundle sha256 锁定 | 当前 `6772466e…` |
| `Assets/Anims/CC_RopePull_Loop.fbx` | 同动作的 UEFN 骨架+121 帧 Action FBX | 供 DCC 检查/备用导入源 |
| `Assets/Anims/CC_RopePull_Loop.validation.json` | 离线运动学验证（IK 残差、接缝、前/后倾、抓握径向距离等） | 非 UE 结果 |
| `Assets/Docs/CC_RopePull_Loop_offline_kinematics.png` | 离线骨骼运动学示意图（侧/前视，含绳线与环握截面） | 非引擎截图 |
| `Assets/Reference/MSR_M_Relaxed_Stand_Idle_Loop.json` | 固化母本（93 骨静息/待机姿态与层级） | 防止并行 Stage 改动影响复现；sha `eea06c74…` |
| `Selection/source_manifest.json` | 素材名/来源/权属/许可/哈希/依赖/实际用途/公开 Fab 候选 | 逐文件 sha256；含“未获取未使用”候选 |
| `Tools/build_ropepull_animation.py` | Blender 5.2.2 LTS 后台 `--factory-startup` CPU 生成脚本 | 可复现 bundle/FBX/validation/示意图 |
| `Tools/render_ropepull_kinematics.py` | 离线骨骼示意图生成 | 仅用 PIL |
| `Tools/ue_import_ropepull.py` | 低开销 UE5.9 导入/重定向/校验/清理程序 | **本阶段未执行**；后续在常驻编辑器内显式运行 |
| `Tools/make_overlay_and_patches.py` | 生成 overlay、补丁并做沙箱 apply/回滚演练 | 只写 Stage/Characters/CourtCast |
| `Tools/build_manifest.py` | 生成素材清单 | 只写 Stage/Characters/CourtCast |
| `Tools/verify_offline.py` | 综合离线静态校验（当前 65/65 PASS） | 见 `Reports/offline_verify.json` |
| `Baseline/` | 改动前 `ThreeBodyWorldDirector.cpp` 备份与 27 个关键只读文件/资产哈希 | 27 个中仅 `Stage/Animation/MotionSourceReview/...` 被并行会话修改，其余正式/Guard 资产哈希全部未变 |
| `Reports/offline_verify.json`、`Reports/overlay_and_rollback_drill.json` | 离线校验与补丁/回滚演练证据 | 不伪报 UE 实机 |
| `Docs/UE_IMPORT_AND_ACCEPTANCE.md` | 精确导入清单、命令、PIE 验收与回滚步骤 | 供后续有权限会话照做 |

---

## 3. 真实资产选择、权属与精简方案

### 3.1 已拥有本地 Fab：Chinese Ancient Guard（`/Game/Guard`）
- 来源：Fab listing `5afb5897-282e-4e4f-97fc-bba3f14c2392`，seller `ankagamestudio`，https://www.fab.com/listings/5afb5897-282e-4e4f-97fc-bba3f14c2392
- 权属记录（来自 `docs/UE5/CHINESE_GUARD.md`，早于本任务官方安装）：`owned=true`、`licenses=["personal"]`、`acquiredVia="acquired"`；本任务**未**再次安装/加库/选择许可/接受条款。
- 实际使用（详见 `Selection/source_manifest.json` 逐文件集）：
  - `SK_Guard`（身体，约 125,362 面）+ `SK_Guard_Head`（头，约 6,872 面，51 `Morph-*`）—— 28 个拉绳 + 1 个干仓全部为真实骨架网格，无基本体/代码拼人。
  - `SKEL_Guard`、`ABP_Guard`、`RTG_Guard`、`IK_Guard` —— 保持 GuardPass01 已验证的 `隐藏源 SKM_Quinn_Simple 原生 SingleNode -> ABP_Guard RetargetPoseFromMesh -> SK_Guard` 链路。
  - `MI_Guard_Clo/Misc/Pants/Skirt/Weapon/Head/EyeR_Baked` 及 `M_Guard_Base` —— `M_Guard_Base` 仅有 `B/N/ORM` 纹理参数、无调色向量；拉绳队用 5 个**共享 256px** 调色 MID（覆写 BaseColor `B`）做土褐衣甲识别，全部 28 人共用；干仓守兵使用原始成品材质。
  - `GRM_Guard1/2 + Binding` —— **仅干仓守兵 1 人**加载（模拟关闭、无投影）；28 名拉绳甲士 **0 Groom**。
- 依赖：Groom/HairStrands 通过反射创建组件（与 GuardPass01/HeroNext 相同），不新增 `Build.cs`/`.uproject` 插件项；ChaosCloth/Cloth 在运行时关闭（`bAllowClothActors=false`、`bDisableClothSimulation=true`）。

### 3.2 已拥有本地 Epic Game Animation Sample（`Stage/Fab/MotionSample`）
- Fab listing `880e319a-a59e-4ed2-b268-b32dac7fa016`（Epic Games，公开页面记录为免费 Game Animation Sample；本地 `Stage/Fab/MotionSample` 已存在）。
- 使用 `SK_UEFN_Mannequin`（91 raw + 2 virtual 骨）与 `M_Relaxed_Stand_Idle_Loop` 的干净静息/待机 FK bundle 作为 Blender 骨架与姿态基底；读取 `M_relaxed_ragdoll_shove_stand_F_A` 只做“双手前伸并拢发力”姿态的量测参考（f20–f30：双手间距约 35–40cm、高约 90–117cm、前伸约 45–50cm）；运行时**不加载**原始 MotionSample 动画包。

### 3.3 公开 Fab 候选（只查询公开页，**未获取、未使用**）
- **Free Sample Animation Set**（VanillaLoop，https://www.fab.com/listings/5b737d10-b4cd-4294-8f6b-757b9088039d）：公开页显示 **Free**（schema.org `price 0.0 KRW`），格式含 Unreal Engine/Unity，Epic Skeleton（UE5 Mannequin，含 IK 骨），包含 **“Pull Set: Two-handed rope pulling loop (Unreal Engine)”**。本机 Fab 缓存/库**没有**该包；本任务禁止加库/选择许可/下载/接受条款，故**未获取、未写入任何资产或补丁**，仅列为“用户后续零元添加后可替换”的候选。
- **Pull Set**（https://www.fab.com/listings/5450332f-725b-4559-a603-8407d6a6787f）：公开描述含 64 条拉动/绳索动作（Epic Skeleton / UE5 Mannequin），属付费候选，本任务**未获取、未使用、不假设许可/价格**。

---

## 4. 拉绳动作：真实基底 + Blender 离线 IK 调整（非运行时摆姿势）

- 输入：固化的 UEFN 静息/待机姿态（`Assets/Reference/MSR_M_Relaxed_Stand_Idle_Loop.json`）。
- 生成：`E:\Blender\blender.exe --background --factory-startup --python Stage\Characters\CourtCast\Tools\build_ropepull_animation.py`（CPU，约 13 秒）。
- 做法：
  - 在 Blender 内建立 91 根原始骨的 Armature（UEFN 骨层级）；在骨架空间用原生 IK 约束求解双臂（目标=腕）与双腿（目标=踝），自动校准 pole angle；骨盆/脊柱/颈头为闭式周期控制；手脚/指节为按目标绳轴线（沿身体前方 +Y、高约 105cm、视觉半径 3.4cm）离线求解的 FK/IK 姿态并烘入 121 帧。
  - 双手改为**横跨绳轴反向环握**：前手（左）掌心向上托绳、后手（右）掌心向下压绳，手指绕绳卷曲；沿绳前后错握约 14cm，随拉拽沿绳向后滑移 20cm。
  - 4.0s 循环（≈巨摆半周期 4.007s；运行时按 `0.5*PendulumPeriodSeconds()/AnimLen` 校正播放率）：0–10% 蓄势、10–42% 发力后倾、42–56% 保持、56–86% 放松回位、86–100% 落位；峰值帧约在第 50 帧（2.0s），与巨摆极值相位对齐；7 站采用不同相位偏移与轻微速率倍率形成“间歇错拍”。
- 离线指标（详见 `CC_RopePull_Loop.validation.json`）：
  - 腕 IK 残差最大 0.005cm（左 0.001 / 右 0.005）；踝残差最大 0.004cm；循环接缝旋转/位移 0。
  - 躯干前倾 -5.8° → 后倾 +18.2°；骨盆前后约 10.5cm、下蹲约 3.7cm；双踝全程锁定（0.004cm 内，数值为四元数舍入量级）。
  - 指节到绳轴径向均值 4.95–5.13cm（绳表面 3.4cm + 手指半径量级）；拇指部分关节离线径向较小、可能被绳体遮挡，需 PIE 目检调整（不伪报已目检）。
  - 步幅姿态：前脚（左）踝 y=+23cm、后脚（右）踝 y=-21cm，足底保持水平。
- **未做**：未在 UE 中重定向/显示过该动作；UEFN→SK_Mannequin→SK_Guard 的二级重定向后手指/腕比例、绳高贴合需在 PIE 验收中确认。

---

## 5. 运行时方案与性能设计（`ThreeBodyCourtCast.inl`）

- **按需一次加载**：玩家/相机靠近拉绳区或干仓（≤12500cm）才加载共享 `SKM_Quinn_Simple`、`SK_Guard`、`SK_Guard_Head`、`ABP_Guard_C`、`MM_Idle`、可选 `CC_RopePull_Loop`、8 个 Groom 资产（仅干仓用）；远处 `DEFERRED` 零加载、零组件。
- **28 人 = 7 站 × 4 人**：
  - 每站 1 个隐藏 `Source`（`SKM_Quinn_Simple`，`AlwaysTickPoseAndRefreshBones`，原生 `AnimationSingleNode`）+ 1 个母体 `Body/Head`（`SK_Guard` + `ABP_Guard`，头部 LeaderPose）+ 3 个跟随者 `Body/Head`（真实 `SK_Guard`/`SK_Guard_Head`，`SetLeaderPoseComponent(MotherBody, true, false)`）。
  - 共 7 个动画源在评估（非 28 个独立 `ABP_Guard` 重定向），21 个跟随者不评估自身动画（`bFollowerShouldTickPose=false`，仅引擎轻量 `UpdateFollowerComponent`），无每帧手工姿态混合、无原始姿态内存操作、无运行时程序化摆四肢。
- **拉绳队材质/部件精简**：每个拉绳 = 5 个身体材质段（隐藏 `M_Transparent`）+ 2 个头部材质段（仅 `MI_Guard_Head`、`MI_Guard_EyeR_Baked`；隐藏 Teeth/Eyelashes/occlusion/lacrimal）；5 个共享 256px MID 跨 28 人共用；**0 Groom、0 布料、0 Morph 更新、0 独立材质**；`SetForcedLOD(1)`（注：`SK_Guard` 资产本身只有 LOD0，无更低 LOD 可切）。
- **干仓守兵 1 人**：原始全部身体/头部材质槽 + 2 个 Groom（模拟关闭/无投影）+ `MM_Idle`；作为单一完整细节守兵保留。
- **Significance**：每站按相机/焦点距离 10000cm 激活（900cm 滞回），远离即隐藏并停组件 tick/源动画；未激活时零绘制/零动画；`FULL_ROSTER` 仍生成 28 个真实守兵组件，但通常只激活 1–3 个站（4–12 人可见），其余在阈值外不渲染。
- **节奏同步**：原生 `SetPosition` 漂移校正（>0.08s 才 seek），`PlayRate=(0.5*PendulumPeriod)/AnimLen*站速率倍率`，站相位偏移 `kStationPhaseSec`/`kStationRateMul`。
- **绳线对位**：`ComputeRopeAlignmentCm` 用与 `BuildPendulums` 相同的绳端点/地形高度计算局部横向偏移（尤其 row0 约 15cm）并记录每站 4 行的 `rope_lat_cm`/`rope_h_delta_cm`；只平移守兵视觉，不改绳/滑轮/巨摆结构。
- **生命周期/防跨世界**：静态 `RuntimeMap` 以 `TWeakObjectPtr<AThreeBodyWorldDirector>` 为键，值内 `FGCObject` 持有 UObject 引用；`ResetDirector` 销毁自建组件并清空；`FWorldDelegates::OnWorldCleanup` 清空对应世界运行态；无静态 UObject 强引用/全局缓存析构问题。
- **回退安全**：若合入补丁但尚未导入 `CC_RopePull_Loop`，真实守兵仍生成并播放 `MM_Idle`，日志明确输出 `ROPE_ANIM_MISSING`（不用旧几何人冒充）；导入后自动使用新循环。

---

## 6. 离线校验与备份/回滚演练结果

- `python -X utf8 Stage\Characters\CourtCast\Tools\verify_offline.py` → **PASS 65/65**（`Reports/offline_verify.json`）：
  - 关键正式文件与 Guard/玩家/文王/Bo 等基线哈希未变（27 项中仅并行 `Stage/Animation/MotionSourceReview/...` 被其它会话改动，已改用 CourtCast 内固化副本，并在报告中列为外部变化）。
  - overlay 仅 5 处替换/13 行变更；纣王分支、GuardPass01 钩子、Style 2 分支保持；无反射宏；UE5.9 本地头文件 API 签名核对通过（`SetLeaderPoseComponent` 3 参、`ShowMaterialSection`、`SetForcedLOD`、`PlayAnimation/SetPosition/SetPlayRate`、`UMaterialInstanceDynamic::Create/GetTextureParameterValue`、`GetLODInfo`、`OnWorldCleanup`、RT 获取等）。
  - 28 人架构常量、拉绳区无 Groom 创建、仓库最多 2 Groom、无布料、无 `SetMorphTarget`、无原始 MotionSample 动画路径加载、弱引用/清理钩子存在。
  - bundle 完整性：93 骨/121 keys/30fps、四元数单位长度、无缝循环、双脚全程静止、手高/行程合理、IK 残差 <0.05cm、FBX 文件头有效。
  - 所有 Python 工具 `py_compile` 通过；导入脚本默认 `preflight`、守卫根路径 `/Game/Guard/CourtCast/`、无启动编辑器/独立进程调用。
- 补丁沙箱演练（`Reports/overlay_and_rollback_drill.json`）：`git apply --check` rc=0、`git apply` rc=0、应用结果与 overlay 逐字节一致、按基线备份恢复并移除新增 inl 后哈希恢复基线 `c993cd7b…`。

---

## 7. 合入/导入/验收/回滚

请严格按 `Docs/UE_IMPORT_AND_ACCEPTANCE.md` 执行。**本阶段未触碰常驻编辑器 PID 11876**；后续任何 UE 操作须由用户在已授权会话中按原 AGENTS.md/常驻编辑器规则进行，禁止启动第二编辑器/Standalone，禁止关闭既有编辑器。
