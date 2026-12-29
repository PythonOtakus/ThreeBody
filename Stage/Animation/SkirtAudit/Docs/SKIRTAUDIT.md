# SkirtAudit · 行旅者长袍下摆与腿部穿模修复（数据开关，待合并）

> 独占目录：`Stage/Animation/SkirtAudit/`。**本阶段仅离线准备与校验**：未启动/操作 UE，未使用 UE MCP，未运行 PIE，未 Live Coding/编译，未开任何独立窗口，未修改现用 `Source/`、`Config/`、`Script/`、`Content/`、`Tools/`、`Stage/Characters/HeroNext/` 或 `.uproject`，未上传/付费、未 git 清理/提交。
> 核心修复：**纯数据**把 `Content/Data/threebody-hero-next.json` 的 `performance.disable_cloth` 从 `true` 改为 `false`（并同步生成器/校验/评审工具）。`Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 与所有资产/动画/灯光逐字节不变；合并后**无需编译、无需 Live Coding、无需重开编辑器**，只需退出并重新进入 PIE 读取新 JSON。

---

## 1. 结论（TL;DR）

| 项 | 结论与证据 |
|---|---|
| 现象 | 行旅者（海人）主角走/跑时，Guard 长袍外层裙摆与腿部严重穿模（既有实机截图 `Saved/ResidentReview/hero_armfix_20261222_081150/screenshots/09_walk.png`、`10_jog_run.png` 可见下摆与腿遮挡/穿插） |
| 直接根因 | 现用配置 `performance.disable_cloth: true`。`ThreeBodyHeroGuardPass.inl` 在创建 `Body` 时据此设置 `Body->bAllowClothActors = false; Body->bDisableClothSimulation = true;`（在 `RegisterComponent()` 之前），因此 `SK_Guard` 内嵌的原包 ChaosCloth（`Wuxia_Clothing` + `PHYS_Guard` 腿胶囊）完全没有创建/模拟 |
| 动作为何仍穿模 | `RTG_Guard` / `IK_Guard` 只重定向人形骨（Root/Spine/Neck/Head/四肢/手指），不含 `skirt_*`/`front_*` 裙骨链；`AnimNode_RetargetPoseFromMesh`/`FKChainsOp` 对非重定向子骨保持 local rest 并随父骨（pelvis）更新。布料关闭后，外层裙（Section0 / `MI_Guard_Skirt`）只按蒙皮权重随骨盆刚性摆动，没有任何腿部碰撞避让，走跑大腿/小腿摆动时必然插入裙摆 |
| 最小修复 | `performance.disable_cloth: false`。现有 C++ 已将其映射为 `Body->bAllowClothActors = true; Body->bDisableClothSimulation = false;` 并保留 URO 关闭与原生单节点动画；`ChaosCloth` 是引擎默认加载插件（日志显示已挂载），`p.ClothPhysics` 默认 1、`p.ClothPhysics.LODThreshold=-1`，Body 被钳制到唯一 LOD0，原包 `Wuxia_Clothing` 自动启用 |
| 是否要改资产/C++/动画/灯光 | **不需要也不改**。不修改 `SK_Guard`/`Wuxia_Clothing`/`PHYS_Guard`/`ChaosClothConfig`（避免同时改动 GuardPass01 守卫与跨 PIE 共享状态）；不改动画、不手工摆姿/IK、不改 UCLASS 反射/持久结构布局、不加文件级 static/析构缓存、不隐藏腿、不剪裙、不缩角色、不禁走跑、不规避特定角度 |

---

## 2. 真实资产离线证据（只读解析 `.uasset`）

解析器：`Tools/SkirtAudit/uasset_cloth.py`（仅标准库，只读项目资产；输出 `Docs/OFFLINE_EVIDENCE.json`）。

### 2.1 `SK_Guard.uasset`（24,373,274 B，UE5=1017）
- 7 个导出：`AnimCurveMetaData#1`、`ChaosClothConfig`、`ChaosClothSharedSimConfig`、`Wuxia_Clothing#1 (ClothingAssetCommon)`、`InterchangeAssetImportData#1`、`SK_Guard (SkeletalMesh)`、`SkeletalMeshDescriptionBulkData#1`。
- 6 个材质槽顺序：`MI_Guard_Skirt (M_skirt8)`、`M_Transparent (M_skirt_004)`、`MI_Guard_Pants (M_pants10)`、`MI_Guard_Clo (M_clo10)`、`MI_Guard_Weapon (M_weapon10)`、`MI_Guard_Misc (M_misc10)`；`LODInfo[0].LODMaterialMap=[]`。
- RefSkeleton 152 骨，`skirt_main` 与 56 根 `skirt_2..57`、`front_l_2..6`、`front_r_2..6`、`weapon_2..5` 均挂在 pelvis/skirt_main 下；唯一 LOD0。
- LOD0 6 个 Section，总计 77,632 顶点 / 125,362 三角 / 376,086 索引，`ActiveBoneIndices` 143 个：
  - **Section0**：材质 0 `MI_Guard_Skirt`，11,218 顶点 / 18,966 三角，`BaseIndex=0`、`BaseVertexIndex=0`，`CorrespondClothAssetIndex=0`，`ClothingData.AssetGuid=3327ce3a5f3f7845ac0df51ae3f6d182`、`AssetLodIndex=0`，`ClothMappingDataLODs[0]` 有 **56,090 = 5×11,218** 条映射（多层 cloth deformer 采样），`BoneMap=78`，`MaxBoneInfluences=12`。→ 外层裙由 `Wuxia_Clothing` 直接驱动；
  - Section1：`M_Transparent`，2,369 顶点 / 4,400 三角，无 cloth 绑定（与物理网格尺寸几乎一致的原始辅助段）；
  - Section2：`MI_Guard_Pants`，4,740 顶点 / 8,266 三角；
  - Section3：`MI_Guard_Clo`，15,627 / 27,978；Section4 `MI_Guard_Weapon`，29,425 / 42,356；Section5 `MI_Guard_Misc`，14,253 / 23,396。
- Section0 蒙皮权重（归一化无误）：按组权重和 skirt 6924.54、pelvis 1844.71、thigh 1295.88（含 thigh_twist）、front 658.82、spine 494.03、calf 0.02；`thigh/calf` 权重和 >0.3 的顶点 1,384 个（布料关闭时这些顶点会直接随腿/骨盆拉动）。

### 2.2 内嵌 `Wuxia_Clothing#1 (ClothingAssetCommon)`
- `PhysicsAsset=PHYS_Guard`，`AssetGuid=3327ce3a5f3f7845ac0df51ae3f6d182`，`ReferenceBoneIndex=1 (pelvis)`，`LodMap=[0]`，1 个 LOD；`ClothConfigs` 引用本包内嵌 `ChaosClothConfig` 与 `ChaosClothSharedSimConfig`；`UsedBoneNames` 78 根与 `UsedBoneIndices` 全部对应骨架（含 skirt/front/thigh/l/r、thigh_twist、spine_02..04、pelvis、calf_l 等）。
- `PhysicalMeshData`（LOD0）：
  - **2,352 顶点 / 13,200 索引（4,400 三角）**，`max_vertex_index=2351`；bounds X[-37.86,37.47] Y[-24.32,20.46] Z[35.53,120.43]；法线 2,352、顶点色 2,352；
  - `MaxBoneWeights=12`、`NumFixedVerts=0`、`InverseMasses` 全 0（Chaos 不用预计算）；`BoneData` 2,352 点，最大非零影响 12，权重归一化错误 0；
  - 物理网格权重分组和：skirt 1473.22、front 307.28、pelvis 303.93、thigh 160.46、spine 107.11、calf 0.01；
  - `WeightMaps` 4 项：key1 `MaxDistance` 2,352 值，**min 0 / max 100 / mean 65.9369**，**273 个 0（腰部固定/运动学） / 2,079 个 >0（动态模拟）**；z>100 基本为 0，z 55–85 多为 100，下摆 z 35–55 均值 83.48；keys 2–4（BackstopDistance/BackstopRadius/AnimDriveStiffness）为空数组；`PointWeightMaps` 1 项（`CurrentTarget=MaxDistance`、`bEnabled=true`、2,352 值与运行时 key1 完全一致）；
  - 过渡参数 `bUseMultipleInfluences=true`、`SkinningKernelRadius=100.0`、`bSmoothTransition=true`；`EuclideanTethers` 0 批、`GeodesicTethers` 1 批共 1,871 条（`bUseGeodesicDistance=true`）。

### 2.3 内嵌 Chaos 配置（仅列非默认覆盖项）
- `ChaosClothConfig`（6 项覆盖）：`bUseBendingElements=true`、`CollisionThickness=3.0`、`FrictionCoefficient=0.0`、`bUseCCD=true`、`DampingCoefficient=0.05`、`AnimDriveStiffness={Low=0.4, High=1.0(默认)}`；其余为 UE5.9 默认：`MassMode=Density`、`Density=0.35`、Edge/Bending/Area Stiffness `{1,1}`、`bUseGeodesicDistance=true`、`TetherStiffness/TetherScale={1,1}`、`Drag={0.035,1}`、`Lift={0.035,1}`、`AnimDriveDamping={0,1}`、`GravityScale=1`、`bUseLegacyBackstop=false`、`bUseSelfCollisions=false`、`bUseSelfCollisionSpheres=false`、`LinearVelocityScale={0.75,0.75,0.75}`、`AngularVelocityScale=0.75`、`bUseContinuousCollisionDetection=false` 等。
- `ChaosClothSharedSimConfig`（1 项覆盖）：`IterationCount=2`；其余默认 `MaxIterationCount=10`、`SubdivisionCount=1`、`bUseLocalSpaceSimulation=true`、`bUseXPBDConstraints=false`。
- 结论：这是原生已调好的成品衣料参数（碰撞厚度 3cm、无自碰撞、2 次迭代、局部空间模拟），CPU/显存开销有界。

### 2.4 `PHYS_Guard.uasset`（304,024 B）
- 22 个 `SkeletalBodySetup` / **23 个碰撞形状**（全部会被 ChaosCloth collider 在 `ChaosClothingSimulationCollider.cpp` L569-820 从 ClothingAsset 的 `PhysicsAsset` 提取作为 collider，不逐个检查 collision enabled）。
- 腿部胶囊（rest 组件空间，按骨架 FK × `FKSphylElem` 本地变换计算）：
  - `thigh_l` R=9.75，A(8.68,4.66,91.83)–B(11.24,5.15,67.72)；`calf_l` R=10.0，A(12.61,3.44,63.40)–B(17.74,1.08,14.22)；
  - `thigh_r` R=9.75，A(-8.38,5.20,91.80)–B(-10.76,4.51,67.68)；`calf_r` R=10.5，A(-13.50,0.84,60.65)–B(-18.08,-1.26,16.69)；
  - pelvis 双胶囊 R=11.89（A≈(-2.92,2.12,99.84)–B≈(4.88,2.16,99.88)）与 R=11.25（A≈(-2.0,4.5,93.19)–B≈(2.0,4.5,93.19)）；另有 spine/neck/head/锁骨/上臂/前臂/手/脚形状。

### 2.5 静止位间距（验证资产本身无静态穿模）
按“顶点到最近 4 条腿胶囊（thigh_l/calf_l/thigh_r/calf_r）表面的有符号距离”计算（负=在胶囊内）：
- 物理布料网格 2,352 点：**min +1.904 cm，0 个在胶囊内，65 个 <3cm（碰撞厚度 3cm，属原包正常贴腿/外推量）**；
- 渲染 Section0（外层裙）11,218 点：**min +0.978 cm，0 个在胶囊内，405 个 <3cm**；
- Section1：min +1.903cm，0 内，65 个 <3cm；
- Section2 裤子腿主导顶点 2,894 个：min -9.52cm、median -1.66cm、p95 +2.94cm、max +8.10cm（裤子本身贴身，位于腿碰撞胶囊内部是物理代理的正常现象，不是外层穿模）。
- 结论：静止位外层裙与物理网格均无在腿胶囊内的点；穿模来自**走跑时关闭布料后裙摆只随骨盆刚性摆动**，而非静态建模错误。

---

## 3. 之前为何禁用 cloth？风险重评

### 3.1 历史原因（证据）
- 旧 `ThreeBodyHeroGuardPass.inl` 顶部注释写“4GB 显存：关闭 ChaosCloth 与 Groom 模拟/投影”；`docs/UE5/HERO_NEXT.md`、`GUARD_PASS01.md`、`CHINESE_GUARD.md` 也把关闭 cloth 作为低开销/低配策略（GuardPass01 至今仍禁用；文档未给出实测帧时/显存对比，也未记录 ChaosCloth 崩溃或引擎缺陷）。
- 旧实机日志 `HERO_BUILD ... cloth_disabled=1` 表明此前 cloth 从未真正运行过，因此“关闭是否必要/开启是否稳定”没有实机数据，只属保守性能取舍。
- 另外旧方案曾因手工姿态采样/混合崩溃而回退到原生单节点动画；本次**不触碰动画/姿态路径**，只让原包布料模拟恢复。

### 3.2 启用风险与低开销依据
| 风险 | 评估 / 缓解 |
|---|---|
| CPU 模拟开销 | 仅玩家 `Body` 一个 cloth 组件：2,352 点 / 4,400 三角 / 23 collider / 2 iterations / 1 substep / 局部空间模拟；无自碰撞、无额外碰撞源；GuardPass01 守卫仍禁用 cloth（不会多份模拟叠加） |
| GPU deformer | `SK_Guard` Section0 11,218 顶点 × 5 映射由 cloth deformer 驱动（原包本来如此设计），仅限主角单实例、唯一 LOD0；同资产的所有数据原本已随 24.3MB `SK_Guard` 加载，不新增资产/贴图/RT |
| 显存 | 不新增 RT/MID；HeroArmFix 已将 Body/Head/Hair 的 MID/RT 移除（运行时 RT 约 1.5MiB）；cloth 主要增加 CPU 侧粒子/约束数据与少量 GPU deformer buffer，需在 RX5600 OEM 4GB / 目标 30fps 下用 `review_hero_next.py` 的 `frame_timings.json` 与 `gait_probe.py` 回调帧时实测确认 |
| 共享资产/跨 PIE 污染 | 不改 `SK_Guard`/`Wuxia_Clothing`/`PHYS_Guard`/`ChaosClothConfig`；运行时若需细调，只用组件级/每实例 `UChaosClothingSimulatorInteractor`/`UChaosClothingInteractor` 队列命令（`Tools/SkirtAudit/gait_probe.py` 只读采样，不写资产）；离开 PIE 后资产无状态残留 |
| 传送/隐藏重进 | 组件默认 `bResetAfterTeleport=true`、`TeleportDistanceThreshold=300cm`、`ClothBlendWeight=1`、`ClothMaxDistanceScale=1`；`Body` 在 `RegisterComponent()` 前已设置 cloth 开关，PIE 世界 `bShouldSimulatePhysics` 满足时自动 `RecreateClothingActors()`；若后续实机发现隐藏后再显示布料未重置，可用官方 API `Body->ForceClothNextUpdateTeleportAndReset()` 作为独立硬化项，但当前不预先改源码 |
| 渲染异常/固件兼容 | 原包 `Wuxia_Clothing` 是 Guard 成品衣料，理论上本来就为 `SK_Guard` 制作；开启后需实机检查守卫/主角材质、阴影、可见性无回归；配置仅对 `Body` 生效（`Head`/`Source` 仍显式关闭 cloth） |
| LOD / 插件 | `SK_Guard`/`Wuxia_Clothing` 只有 LOD0；Body `SetForcedLOD` 钳制到 1；ChaosCloth 插件默认加载，`p.ClothPhysics=1`、`p.ClothPhysics.LODThreshold=-1`（需实机 `p.ClothPhysics` CVar 未被启动参数关闭） |
| 可回退性 | 配置单字段可回退：`disable_cloth=true`（或安装器恢复备份）后重进 PIE 即恢复原行为，无需任何编译/编辑器重启 |

### 3.3 明确不采用的“假修复”
不隐藏腿/裙子、不删减或裁剪长袍、不改角色缩放、不禁用走跑、不隐藏特定角度、不改材质透明度、不修改共享资产/动画/灯光；不新增 UCLASS/UPROPERTY/UFUNCTION/持久结构体字段、不引入全局 static 析构缓存/跨 PIE 悬空引用。

---

## 4. 交付文件（全部在 `Stage/Animation/SkirtAudit/`）

| 文件 | 合并后位置 | 作用 |
|---|---|---|
| `Content/Data/threebody-hero-next.json` | 同路径覆盖 | 仅改 `performance.disable_cloth=false` + 新增 `truth.cloth_fix_reason` |
| `Tools/HeroNext/build_hero_next.py` | 同路径覆盖 | 生成器默认 `disable_cloth=False` + truth 同步，重跑不会回退 |
| `Tools/HeroNext/verify_hero_next.py` | 同路径覆盖 | 更新 cloth 断言 + 真实资产证据校验（6 段/section0 绑定/2352 点/4400 三角/78 骨/MaxDistance 0..100/腿胶囊/config）+ C++ 原生开关绑定 |
| `Tools/HeroNext/review_hero_next.py` | 同路径覆盖 | 实机验收读取 Body cloth 开关与 `UClothingSimulationInteractor` 指标（num_cloths/dynamic/kinematic/iterations/substeps/sim_time），断言 cloth 启用激活与 `HERO_BUILD cloth_disabled=0`，walk/jog 阶段也校验交互器活跃 |
| `Tools/SkirtAudit/uasset_cloth.py` | 新增 | 只读 `.uasset` 证据解析器（纯标准库，可复现全部真实资产数据） |
| `Tools/SkirtAudit/gait_probe.py` | 新增 | 连续步态穿透采样工具（官方 MCP + Slate 逐帧回调；离线 CPU 蒙皮基线穿透 + 布料交互器遥测 + 可选真实布料粒子 ingest + 自测） |
| `Tools/SkirtAudit/install_skirtaudit.py` | 新增 | 增量安装器：`--dry-run` / `--apply [--with-docs] [--force]` / `--restore-backup`，哈希备份、冲突拒绝、幂等 |
| `Tools/SkirtAudit/verify_skirtaudit.py` | 新增 | 主离线验证器（stage/installed 双模式、最小 diff、控制哈希、资产证据、gait_probe 自测、补丁 git apply 回放、安装器沙箱） |
| `Docs/SKIRTAUDIT.md`（`--with-docs` 可安装） | `docs/UE5/SKIRTAUDIT.md` | 本文件：诊断、证据、合并/回退、实机验收计划 |
| `Docs/CLOTH_DIAG_DRAFT.md` | 不安装 | 可选真实布料粒子诊断 C++ 草案与帧格式（未编译/未应用，与核心修复分离） |
| `Docs/OFFLINE_EVIDENCE.json` | 不安装 | 真实资产解析证据（SK_Guard/Wuxia_Clothing/PHYS_Guard/config/rest clearance） |
| `Docs/OFFLINE_REPORT.json` | 不安装 | 离线验证完整报告（通过数、哈希、证据摘要） |
| `Baseline/` | 不安装 | 改前基线快照 + `baseline_hashes.json`（含控制文件/Guard 资产/uproject/OpenEditor.ps1 哈希） |
| `Patches/01…05*.patch` | 不安装 | 改前→候选 unified diff（4 个覆盖文件 + 1 个新增工具包；**不含任何 Source/资产改动**） |
| `README.md` | 不安装 | 简明合并/回退/验收入口 |
| `Tools/HeroArmFix/*`（沿用） | — | 仅用于读取基线/与 HeroArmFix 安装后状态对齐；不改它 |

**明确不改动**：`Source/*`、`Script/*`、`Config/*`、`Content/Guard/*` 及其他 `Content` 资产、`Tools/OpenEditor.ps1`、`Tools/SmokeTest.ps1`、`Tools/LowSpec.ps1`、`Tools/build_ue.ps1`、`Tools/verify_ue_static.py`、`Tools/HeroNext/{simulate_motion,install_hero_next}.py`、`Tools/ResidentReview/*`、`Stage/Characters/HeroNext/*`、`ThreeBody.uproject`、`ThreeBody.Build.cs`、`docs/UE5/HERO_NEXT*.md`。

---

## 5. 合并与回退（在 `E:\Projects\ThreeBody` 下执行）

### A. 增量安装器（推荐）
```powershell
cd E:\Projects\ThreeBody

# 1) 离线自检（只读工程；刷新 Stage\Animation\SkirtAudit\Docs\OFFLINE_REPORT.json）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\verify_skirtaudit.py

# 2) 预演（不写任何文件、不建备份目录）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --dry-run

# 3) 正式安装（默认备份到 Stage\Animation\SkirtAudit\Backups\<时间戳>\）
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --apply
#    可选：同时安装说明到 docs\UE5\SKIRTAUDIT.md
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --apply --with-docs

# 4) 合并后离线复核
python Tools\SkirtAudit\verify_skirtaudit.py
python Tools\HeroNext\verify_hero_next.py
```
安装器只覆盖 4 个文件、新增 4 个工具文件（+可选 docs 1 个）；已安装目标重复执行输出 `already installed`；拒绝覆盖与基线/候选都不符的文件（除非 `--force`，仍先备份）；末尾打印 `restoreCommand`。

### B. 手动补丁（unified diff）
```powershell
cd E:\Projects\ThreeBody
git apply --check Stage\Animation\SkirtAudit\Patches\01_threebody-hero-next.json.patch
git apply --check Stage\Animation\SkirtAudit\Patches\02_build_hero_next.py.patch
git apply --check Stage\Animation\SkirtAudit\Patches\03_verify_hero_next.py.patch
git apply --check Stage\Animation\SkirtAudit\Patches\04_review_hero_next.py.patch
git apply --check Stage\Animation\SkirtAudit\Patches\05_skirtaudit_tools.patch
# 全部 --check 通过后逐个 git apply（不要 --reject/--3way 强推）
```

### 回退
```powershell
# 安装器自动回退（恢复覆盖前逐字节文件、删除新增工具与空目录，不动无关文件）
python Tools\SkirtAudit\install_skirtaudit.py --restore-backup Stage\Animation\SkirtAudit\Backups\<时间戳>
# 尚未安装 Tools\SkirtAudit 时用 stage 内安装器：
python Stage\Animation\SkirtAudit\Tools\SkirtAudit\install_skirtaudit.py --restore-backup Stage\Animation\SkirtAudit\Backups\<时间戳>
```
手动回退：`git apply -R` 逆序撤销补丁，或用 `Baseline/` 对应文件覆盖回原位并删除新增 `Tools/SkirtAudit/`（及可选 docs），核对 `Baseline/baseline_hashes.json`。
**最小运行时回退**：只把 `Content/Data/threebody-hero-next.json` 的 `performance.disable_cloth` 改回 `true`（或恢复 Baseline 副本），退出并重进 PIE 即回到原状态；无需编译/重启编辑器。

### 合并前确认
1. 工程根 `E:\Projects\ThreeBody`；`Baseline/baseline_hashes.json` 的 controls（`Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 等）与现用一致；若其他会话已改过 4 个目标文件，安装器退出码 3 拒绝（人工核对后可 `--force`）。
2. Python 3.10+ 可运行离线工具；本机经验证 Python 3.14 + numpy 2.5.5（`gait_probe.py` 无 numpy 时自动回退纯 Python 慢路径；离线解析/校验纯标准库）。
3. `Content/Guard/Characters/Guard/SK_Guard.uasset` 等 Guard 资产未被修改；`Content/Data/threebody-hero-next.json` 的生成器/校验/评审三项工具保持同包版本（HeroArmFix 之后）。

---

## 6. 实机验收计划（由后续常驻编辑器会话执行；本阶段未做）

1. **无需编译 / 无需 Live Coding / 无需重启编辑器**。若常驻编辑器已有旧 PIE：只退出并重新进入 PIE（如 `Tools/ResidentReview/stop_pie.py` → `start_pie.py`），不要结束/重启 `UnrealEditor`；新 JSON 在玩家 `BeginPlay` 构建 `UThreeBodyHeroAppearance` 时读取。
2. 先跑离线复核：`python Tools\SkirtAudit\verify_skirtaudit.py` 与 `python Tools\HeroNext\verify_hero_next.py` 应全 PASS。
3. 在常驻编辑器的 PIE 内运行更新后的验收脚本：
   ```powershell
   python Tools\HeroNext\review_hero_next.py --expected-pid <PID>
   ```
   核对：
   - 日志 `HERO_BUILD ... cloth_disabled=0`；
   - Body `allow_cloth_actors=True`、`disable_cloth_simulation=False`；`UClothingSimulationInteractor` 存在，`num_cloths=1`，动态粒子约 2,079、运动学约 273（总 2,352；允许引擎版本造成的小差异，但应 >0 且总和约 2,352），`simulation_time_ms > 0`；
   - **截图对比**：`09_walk.png`、`10_jog_run.png`（原穿模机位）以及 `02/04` 等长短袍下摆：走/跑过程中外层裙应随腿部碰撞外推避让，腿不再从裙面穿出；`15_guard_preview_G.png` 守卫（GuardPass01 仍禁用 cloth）和材质/头/发无回归；
   - 注意新断言与前次 HeroArmFix 截图比较（裸眼确认比单纯日志更关键）。
4. 连续多步态采样：
   ```powershell
   python Tools\SkirtAudit\gait_probe.py --expected-pid <PID> --out-dir Saved\ResidentReview\skirtaudit_<stamp>
   ```
   （可选 `--walk-duration 2.4 --jog-duration 2.0 --repeat-phases`；默认自动传送到配置的 review 测试点并隐藏 HUD，逐帧采样 W / Shift+W 连续步态。）
   查看 `gait_report_summary.json` / `gait_report.json`：
   - `cloth_runtime_active: true` 且交互器遥测正常；
   - 每个 phase 的 `speed_cm_s`、`fps_from_callback_dt`、`continuous_gait_window` 与 `cycles`；
   - `skinned_baseline_without_cloth` 指标表示**关闭布料后**外层裙按当前步态骨骼摆动的穿模量（用于量化问题基线，不应误当作开启布料后的实际裙摆；开启后真实裙摆由 ChaosCloth 驱动）；
   - 若后续接入 `Docs/CLOTH_DIAG_DRAFT.md` 的真实布料粒子诊断数据，可用 `gait_probe.py --analyze-frames <raw frames.json>` 得到 `cloth_particles` 的模拟布粒子对腿胶囊穿透统计；
   - 同时检查 `review_hero_next.py` 的 `frame_timings.json` 与 gait 回调 fps，确认 RX5600 OEM 4GB 下仍满足目标帧时（若卡顿按第 7 节回退/另案调参与实测）。
5. 退出 PIE 后执行 `python Tools\HeroNext\review_hero_next.py --cleanup-log` 检查 `HERO_RELEASE` 且无错误；确认编辑器常驻。
6. 若发现布料模拟异常/性能不达标：只需把 `disable_cloth` 改回 `true` 并重进 PIE（或安装器回退），不需要改源码/重启编辑器。

> 本阶段未执行上述任何 UE/PIE 操作；所有“应”“预期”均需实机确认。

---

## 7. 离线验证状态与边界

- 已执行（全部离线，见 `Docs/OFFLINE_REPORT.json`）：基线/控制哈希、配置最小差异、生成器逐字节复现、C++ 控制文件哈希与原生开关顺序、真实资产解析证据、更新后的 `verify_hero_next.py` stage 模式全量通过、`gait_probe.py --self-test`（真实资产 rest 蒙皮复现、合成步态穿模检测、合成布料粒子穿透、连续段统计）、5 个补丁临时 git `apply` 逐字节回放、安装器隔离沙箱（dry-run/apply+docs/幂等/冲突拒绝/force 备份恢复/回退）。
- **未执行（不得声称已通过）**：UE 编辑器操作、MCP 实机采样、PIE/截图肉眼验收、Live Coding/编译、真实 GPU 布料变形验证、RX5600 4GB 显存/帧时实测、守卫/其他系统回归。
- 已知边界：
  1. UE 官方 Python 不暴露模拟布料顶点位置（`GetClothingSimData`/`GetClothSimulatedPosition_GameThread` 非 UFUNCTION），因此 `gait_probe.py` 实机默认得到的是“未启用布料的 CPU 蒙皮基线穿透 + 真实布料交互器健康遥测”；真实模拟布粒子的定量穿透需后续按可选 C++ 诊断草案导出粒子位置再分析，或由评审会话结合连续截图肉眼确认。
  2. 静态离线证据只能证明资产与配置具备原生避让机制、静止位无穿模；走/跑动态下的实际布料表现和性能必须由后续实机验证。
  3. 旧文档 `docs/UE5/HERO_NEXT*.md` 仍记录 HeroArmFix 阶段（当时 cloth 仍禁用）；本包不修改旧文档，新增本文件说明最新状态。
  4. 若项目以后修改 `SK_Guard`/`Wuxia_Clothing`/`PHYS_Guard` 或升级 UE 版本导致包格式/版本条件变化，`uasset_cloth.py` 的固定布局可能不适用，需要同步更新并重跑离线验证。
