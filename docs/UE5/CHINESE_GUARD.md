# Chinese Ancient Guard（ankagamestudio）入库与朝歌守卫接入备忘

> 记录时间：2026-12-22 00:13–00:36（本机时间，UTC+8）
> 范围：仅处理 `Chinese Ancient Guard` 一个 Fab 资产包；只在非 PIE 状态通过现有已登录官方 Fab MCP 安装一次，并用磁盘与低开销 AssetRegistry 查询做静态核验。未进入 PIE、未编译、未启动独立窗口、未操作主会话的场景与 Bo，也未做任何角色可视/运行时验证。

## 1. 结论先行

- **已入库并已落地**：官方 MCP 库查询返回 `owned=true`、`licenses=["personal"]`、`acquiredVia="acquired"`、`installable=true`；按官方推荐兼容项 `unreal-engine / UE_5.8 / asset_pack` 调用一次 `InstallFabListing`，官方日志确认 `Fab workflow completed for asset 5afb5897-282e-4e4f-97fc-bba3f14c2392`。
- **新资产落盘**：新增 274 个文件、共 `496,493,012` 字节（约 473.5 MiB）；全部为新增，未覆盖任何既有工程文件（安装前快照中 `Content/` 414 个既有文件无缺失/覆盖；同期只有主会话并行写入的 `Content/Data/chaoge-fab-pass01.json` 与 `Source/` 两个 `.inl` 变化，不属于本包）。
- **适合朝歌守卫的主入口**：`/Game/Guard/Blueprints/BP_Guard`（生成类 `BP_Guard.BP_Guard_C`，Character 子类外观预制体）与角色本体 `SK_Guard` + `SK_Guard_Head` + `SKEL_Guard`，配 `MI_Guard_*`、两套 Groom 和 `ABP_Guard` / `RTG_Guard`。
- **最大接入注意点**：包内 **26 个示例动画全部绑定示例骨架 `SK_Mannequin`，没有守卫自身 `SKEL_Guard` 的原生动画序列**；`ABP_Guard` 使用 `AnimNode_RetargetPoseFromMesh + RTG_Guard` 重定向。`BP_Guard` 同时保留示例 `ABP_Unarmed` / `SKM_Quinn_Simple` 与相机/输入引用，接入前需在后续集成阶段核实默认组件和 AnimClass，不能直接当作纯净 NPC 成品。
- **本次未验证**：未打开或加载任何资产做视口检查，未测试动画重定向效果、Groom/ChaosCloth 实际表现、碰撞、性能或 LOD；以上均留待后续集成阶段。

## 2. 官方 MCP 复核与一次性安装

### 2.1 实例与会话核对

- 交接中的旧编辑器 PID 2492 已于 2026-12-22 00:13:37 退出；现常驻官方 MCP 对应新编辑器实例 **PID 29100**（`ChaogeUE5.uproject`，UE `5.9.0-61469031`，项目 `E:/Projects/ThreeBody/`，端点 `http://127.0.0.1:8000/mcp`）。
- 连接时按官方 MCP `initialize` 返回的 instance 元数据校验 PID、项目目录和引擎版本；未操作任何窗口、未重启/关闭编辑器（旧实例退出与新实例启动均发生在本次任务接入前，由主会话环境产生）。
- 本任务只调用了只读查询、一次 `InstallFabListing` 写操作，以及 4 次极轻量、纯 AssetRegistry 的 Python 查询（单次约 0.05 秒，无 `load_asset`、无文件保存、无 UI 操作）。主会话在其间多次进入 PIE，本任务每次触碰编辑器前先查 `IsPIERunning`，PIE 为真时立即停止/不执行编辑器内查询。

### 2.2 库归属与条目详情（只读）

- `SearchFabMyLibrary("Chinese Ancient Guard")` → 1 条：
  - `listingId`：`5afb5897-282e-4e4f-97fc-bba3f14c2392`
  - `title`：`Chinese Ancient Guard`；`seller`：`ankagamestudio`
  - `fabUrl`：https://www.fab.com/listings/5afb5897-282e-4e4f-97fc-bba3f14c2392
  - `owned=true`；`licenses=["personal"]`；`acquiredVia="acquired"`；`addedAt="2026-12-21T16:13:46.084409+00:00"`（本机 2026-12-22 00:13:46）
  - `listingType=3d-model`；`assetFormats=["unreal-engine"]`；`engineVersions=["UE_5.6","UE_5.7","UE_5.8"]`；`distributionMethod="asset_pack"`
  - `installable=true`；`installOptions=[{"assetFormat":"unreal-engine","engineVersion":"UE_5.8","distributionMethod":"asset_pack"}]`
- `GetFabListingDetails` 核对：`free=true`；Personal 许可 `free=true`；Professional 为 `201.13 CNY`（未选择、未购买）；`descriptionTruncated=true`；标签含 `Sword / China / Chinese / Rpg / Ancient / Fantasy / Fighter / Guard / Male / Pbr / Animationblueprint / Epicskeleton` 等。
- 本次未调用 `FabSignIn`，未选择许可档位，未购买/加购，未接受任何新条款，未改引擎或 `.uproject` 插件列表。

### 2.3 安装调用与完成证据

- 安装前确认：`EditorToolset.EditorAppToolset.IsPIERunning` 返回 `false`；`Content/` 无 Chinese/Guard/Ancient/Ankaga 相关既有文件。
- 仅调用一次 `FabToolset.FabToolset.InstallFabListing`（耗时 0.83 秒）：
  ```json
  {"listingId":"5afb5897-282e-4e4f-97fc-bba3f14c2392","assetFormat":"unreal-engine","engineVersion":"UE_5.8","distributionMethod":"asset_pack","title":"Chinese Ancient Guard"}
  ```
- 返回：`status="handed-to-editor"`、`kind="content"`（官方工具明确说明这是已将下载交给编辑器，不等于已立即可用；随后以磁盘/日志复核落地）。
- 日志证据：00:17:23 注册 workflow `1 in flight` → 下载至本机临时 `FabLibrary/<listingId>` → 导入 `Content/Guard/` → 00:19:20 `Fab workflow completed for asset 5afb5897-282e-4e4f-97fc-bba3f14c2392`。之后未再次调用安装。

## 3. 落盘清单与无覆盖核验

| 新增位置 | 文件数 | 字节数 | 说明 |
|---|---:|---:|---|
| `Content/Guard/` | 253 | 496,371,073 | 243 `.uasset` + 1 `.umap` + 9 `.fbx` |
| `Content/__ExternalActors__/Guard/` | 19 | 118,357 | `OverView.umap` 的外置 World Partition Actor |
| `Content/__ExternalObjects__/Guard/` | 2 | 3,582 | 外置 ActorFolder |
| **合计** | **274** | **496,493,012** | 约 473.5 MiB |

`Content/Guard/` 内部分布：

| 子目录 | 文件数 | 字节数 | 内容 |
|---|---:|---:|---|
| `Blueprints/` | 2 | 234,275 | `BP_Guard`、`ABP_Guard` |
| `Characters/Guard/` | 10 | 43,861,328 | 骨架、身体/头部网格、物理资产、IK Rig、IK Retargeter、两套 Groom 及绑定 |
| `Materials/` | 58 | 2,041,018 | 核心 8 Material、13 MIC、34 MaterialFunction、3 SubsurfaceProfile 等 |
| `Textures/` | 79 | 343,330,306 | `Textures/Guard` 28 个守卫专用贴图 + `Textures/Base` 51 个通用基础贴图（均 `.uasset`） |
| `Map/` | 1 | 30,560 | `OverView.umap` 演示关卡 |
| `Demo/ThirdPerson/` | 103 | 106,873,586 | 94 个 Demo 资产 + 9 个 `LevelPrototyping` FBX 源文件 |

- **无覆盖**：安装前 `Content/` 快照 414 个既有文件在安装后全部存在、尺寸/时间未被本包改写；`Config/`（4）、`Plugins/`、`Source/` 的既有文件均不是本任务写入。`Content/Data/chaoge-fab-pass01.json` 与 `Source/ChaogeUE5/ChaogeFabPass01.inl`、`Source/ChaogeUE5/ChaogeWorldDirectorFollower.inl` 的同期变化来自并行主会话，本任务未修改这些源码/配置。
- AssetRegistry 盘点（`/Game/Guard` 等三根路径，`include_only_on_disk_assets=True`）：**265 个 UE 资产条目** = `/Game/Guard` 244 + `/Game/__ExternalActors__/Guard` 19 + `/Game/__ExternalObjects__/Guard` 2；另 9 个 `.fbx` 为 Demo 原型网格源文件，不计入 UE 资产条目。

## 4. 静态资产核验（磁盘 + AssetRegistry）

### 4.1 注册表分类计数

`/Game/Guard` 共 244 个资产，可分为核心层 150 个与 `Demo/ThirdPerson` 示例层 94 个：

| 类型 | 核心层 | Demo 层 | 合计 |
|---|---:|---:|---:|
| Blueprint | 1 | 7 | 8 |
| AnimBlueprint | 1 | 1 | 2 |
| SkeletalMesh | 2 | 2 | 4 |
| Skeleton | 1 | 1 | 2 |
| PhysicsAsset | 1 | 1 | 2 |
| IKRigDefinition | 1 | 1 | 2 |
| IKRetargeter | 1 | 0 | 1 |
| GroomAsset / GroomBindingAsset | 2 / 2 | 0 / 0 | 2 / 2 |
| AnimSequence | 0 | 26 | 26 |
| BlendSpace | 0 | 1 | 1 |
| Material / MaterialInstanceConstant / MaterialFunction / SubsurfaceProfile | 8 / 13 / 34 / 3 | 5 / 10 / 1 / 0 | 13 / 23 / 35 / 3 |
| Texture2D / Texture2DArray / TextureCube | 77 / 1 / 1 | 15 / 0 / 0 | 92 / 1 / 1 |
| ControlRigBlueprint | 0 | 3 | 3 |
| InputMappingContext / InputAction / WidgetBlueprint | 0 / 0 / 0 | 2 / 4 / 2 | 2 / 4 / 2 |
| StaticMesh / NiagaraSystem | 0 / 0 | 11 / 1 | 11 / 1 |
| World | 1 | 0 | 1 |

外置 Actor 19 个：`SkeletalMeshActor` 7、`StaticMeshActor` 2、`WorldPartitionMiniMap` 1、`DirectionalLight` 1、`SkyLight` 1、`SkyAtmosphere` 1、`VolumetricCloud` 1、`ExponentialHeightFog` 1、`PostProcessVolume` 1、`PlayerStart` 1、`Actor` 1、`WorldDataLayers` 1；外置对象 2 个 `ActorFolder`。

### 4.2 核心角色入口

| 入口 | 路径 | 说明（来自磁盘/注册表元数据） |
|---|---|---|
| 外观预制体蓝图 | `/Game/Guard/Blueprints/BP_Guard` | 父类 `/Script/Engine.Character`，生成类 `BP_Guard.BP_Guard_C`；实例对象名含 `Guard_head`、`Groom1`、`Groom`、`Camera`、`SpringArm`、`Arrow`。含 Enhanced Input 演示节点与 ABP/示例引用，详见 §4.6 |
| 角色动画蓝图 | `/Game/Guard/Blueprints/ABP_Guard` | 目标骨架 `SKEL_Guard`；AnimGraph 节点 `AnimGraphNode_RetargetPoseFromMesh` / `AnimNode_RetargetPoseFromMesh`，引用 `RTG_Guard`；事件图有 `TryGetPawnOwner`；无直接 AnimSequence 引用 |
| 身体网格 | `/Game/Guard/Characters/Guard/SK_Guard` | SkeletalMesh，24,373,274 B；引用 `SKEL_Guard`、`PHYS_Guard` 与 5 个 `MI_Guard_*` + `M_Transparent`；含 `Wuxia_Clothing` / ChaosCloth 布料数据字段 |
| 头部网格 | `/Game/Guard/Characters/Guard/SK_Guard_Head` | SkeletalMesh，2,565,215 B；引用 `SKEL_Guard`、`PHYS_Guard` 与头/牙/眼/睫毛/泪液/遮蔽 6 个材质；检出 51 个 `Morph-*` 名称 |
| 骨架 | `/Game/Guard/Characters/Guard/SKEL_Guard` | 被 `SK_Guard`、`SK_Guard_Head`、`ABP_Guard` 引用；152 个 Interchange 元数据骨骼名 |
| 物理资产 | `/Game/Guard/Characters/Guard/PHYS_Guard` | 物理资产，304,024 B；原始引用指向 `SK_Guard` |
| IK 绑定 | `/Game/Guard/Characters/Guard/IK_Guard` | IKRigDefinition，引用 `SK_Guard`；含 LeftArm/RightArm/LeftLeg/RightLeg/Spine/LeftFootIK/RightFootIK 等 Goal 名 |
| IK 重定向 | `/Game/Guard/Characters/Guard/RTG_Guard` | IKRetargeter，引用 `IK_Guard`、`SK_Guard`、Demo 的 `IK_SKM_Manny_Simple` 与 `SKM_Manny_Simple` |
| Groom 发丝 | `/Game/Guard/Characters/Guard/GRM_Guard1`、`GRM_Guard2` 及各自 `_Binding` | 2 套 GroomAsset（约 7.94 MB / 8.47 MB）+ 2 个 Binding；Binding 引用对应 Groom 与 `SK_Guard_Head`；材质 `MI_Guard_Hair` |
| 演示关卡 | `/Game/Guard/Map/OverView` | World；配套 19 个外置 Actor、2 个外置对象；含 7 个加载守卫网格+Demo 动画的 SkeletalMeshActor，以及模板地面/天空/灯光；仅示例，不建议直接并入主关卡 |

### 4.3 骨架、表情与布料

- `SKEL_Guard.uasset` 的 Interchange 元数据提取到 **152 个唯一骨骼名**：常规人形/辅助骨骼 74、`ik_*` 7、`skirt_main + skirt_1..56` 57、`front_l_1..5` 5、`front_r_1..5` 5、`weapon_1..4` 4。人形主干含 `root / pelvis / spine_01..05 / neck_01..02 / head / clavicle / upperarm / lowerarm / hand / thigh / calf / foot / ball` 及 twist/finger 骨骼。
- **与 Fab 描述差异**：整个 `SKEL_Guard.uasset` 磁盘字符串中未检出名为 `ChineseGuard` 的骨骼；后续不要依赖该名字做挂点/动画曲线，需在真实集成时以骨架树为准。
- `SK_Guard_Head.uasset` 磁盘检出 **51 个 `Morph-*` 名称**（Brow/Cheek/Eye/Jaw/Mouth/Nose/Tongue，ARKit 风格）；Fab 卖家描述称 52 个 ARKit blend shapes，本次未加载资产核验最终 MorphTarget 数量与效果。
- `SK_Guard.uasset` 含内嵌 `Wuxia_Clothing` 布料资产名、`MeshClothingAssets`、`ChaosClothConfig` 等字段/引用；仅证明存在布料数据，未运行验证实际模拟、性能或是否生效。

### 4.4 材质与贴图

核心材质资产 58 个（8 Material、13 MIC、34 MaterialFunction、3 SubsurfaceProfile）另加 77 个 Texture2D。主要映射（来自 `.uasset` 磁盘引用）：

| 角色部位/槽组 | 材质实例 | 基材质/依赖 | 主要贴图 |
|---|---|---|---|
| 服装/上衣 | `MI_Guard_Clo` | `M_Guard_Base` | 原料内未检出守卫专用贴图引用（仅见基材质引用；参数未加载） |
| 杂物/配件 | `MI_Guard_Misc` | `M_Guard_Base` | `T_Guard_Misc_B/N/ORM` |
| 裤装 | `MI_Guard_Pants` | `M_Guard_Base` | `T_Guard_Pants_B/N/ORM` |
| 裙甲/下摆 | `MI_Guard_Skirt` | `M_Guard_Base` | `T_Guard_Skirt_B/N/ORM` |
| 武器 | `MI_Guard_Weapon` | `M_Guard_Base` | `T_Guard_Weapon_B/N/ORM`（武器为身体网格材质槽，无独立武器静态/骨骼网格资产） |
| 头部/皮肤 | `MI_Guard_Head` | `M_skin_Base` + `SSP_skin_unified` | `T_Guard_Head_B/N/SRMF/Scatter`、`T_MH_BentNormal_AO` |
| 牙齿 | `MI_Guard_Teeth` | `M_teeth_Base` + `SSP_teeth_unified` | `T_Guard_Teeth_BC/N/SRM/Scatter`、通用牙齿贴图 |
| 右眼 | `MI_Guard_EyeR_Baked` | `M_eye_Base` + `SSP_eye_unified` | `T_Guard_EyeIrisL_BC/N`、`T_Guard_EyeScleraL_BC/N`、通用眼球贴图 |
| 睫毛 | `MI_Guard_Face_Eyelashes` | `M_Eyelashes_Base` | `T_Guard_Eyelash` |
| 头发 | `MI_Guard_Hair` | `/HairStrands/Materials/HairDefaultMaterial` | 由 Groom 使用，依赖 HairStrands/Groom |
| 备用/烘焙头 | `MI_Head_Baked` | `M_skin_Base` + `SSP_skin_unified` | 通用烘焙/占位贴图 |
| 眼部附加 | `MI_eye_occlusion_unified`、`MI_eye_lacrimal_fluid_unified` | `M_eye_occlusion_unified`、`M_eye_lacrimal_fluid_unified` | 头部网格引用 |

- 贴图分布：`/Game/Guard/Textures/Guard` 28 张守卫专用（头/眼/齿/武器/裤/裙/杂物/睫毛等），`/Game/Guard/Textures/Base` 51 张通用基础/辅助贴图；Demo 另有 15 张 Mannequin/原型贴图。未读取像素内容，贴图分辨率与显存占用未测。
- 包内无额外图片素材或角色 FBX 源文件；9 个 FBX 全在 `Demo/ThirdPerson/LevelPrototyping`（门、跳板、靶子、方块/圆柱等示例道具）。

### 4.5 动画与重定向

- 核心层 `ABP_Guard`：目标骨架 `SKEL_Guard`，AnimGraph 为 `AnimNode_RetargetPoseFromMesh`，绑定 `IKRetargeterAsset=RTG_Guard`；依赖 `RTG_Guard` + `SKEL_Guard`。它本身**不直接引用任何 AnimSequence**，也没有状态机式原生动作列表。
- Demo 动画资产共 28 个（26 AnimSequence + 1 BlendSpace + 1 AnimBlueprint `ABP_Unarmed`），全部目标骨架为 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Meshes/SK_Mannequin`，**没有任何一条引用 `SKEL_Guard` / `SK_Guard`**：
  - 待机：`MM_Idle`；混合空间：`BS_Idle_Walk_Run`；
  - 攻击 4：`MM_Attack_01`、`MM_Attack_02`、`MM_Attack_03`、`MM_ChargedAttack`；
  - 慢跑/奔跑 8：`MF_Unarmed_Jog_{Fwd,Fwd_Right,Fwd_Left,Bwd,Bwd_Right,Bwd_Left,Left,Right}`；
  - 行走 8：`MF_Unarmed_Walk_{Fwd,Fwd_Right,Fwd_Left,Bwd,Bwd_Right,Bwd_Left,Left,Right}`；
  - 跳跃/落地 5：`MM_Jump`、`MM_Land`、`MM_Fall_Loop`、`MM_Dash`、`MM_WallJump`；
  - `ABP_Unarmed` 目标 `SK_Mannequin`；部分动画（如 `MM_Idle`、`MF_Unarmed_Walk_Fwd`）另见旧路径/NandiziA 或 `SKM_Quinn_Simple` 的字符串引用，均非守卫骨架。
- `RTG_Guard` 同时引用 `IK_Guard`、`SK_Guard` 和 Demo 的 `IK_SKM_Manny_Simple`、`SKM_Manny_Simple`；结合 `ABP_Guard` 的 `RetargetPoseFromMesh` 节点，后续接入路径应是“示例源动画经重定向驱动守卫”。**源/目标方向、链映射正确性、根运动与脚部 IK 未在编辑器中加载验证**。
- 因此不能把 `MM_*` / `MF_*` 直接赋给守卫骨架并假定可用；后续应先验证 `ABP_Guard` 在 `SK_Guard` 上的重定向表现，再决定守护 NPC 的待机/站岗动作方案。

### 4.6 依赖链与风险点

已核对的对象引用（AssetRegistry 标签 `Skeleton` 对首个 SkeletalMesh 返回 `/Script/Engine.Skeleton'/Game/Guard/Characters/Guard/SKEL_Guard.SKEL_Guard'`；其余结合磁盘原始包引用）：

- `BP_Guard` → `ABP_Guard`、`SK_Guard`、`SK_Guard_Head`、`GRM_Guard1/2`、`GRM_Guard1/2_Binding`、输入 `IA_Jump/IA_Look/IA_MouseLook/IA_Move`；**另引用 Demo `ABP_Unarmed` 与 `SKM_Quinn_Simple`**。
- `ABP_Guard` → `SKEL_Guard`、`RTG_Guard`。
- `RTG_Guard` → `IK_Guard`、`SK_Guard`、Demo `IK_SKM_Manny_Simple`、`SKM_Manny_Simple`；`IK_Guard` → `SK_Guard`。
- `SK_Guard` → `SKEL_Guard`、`PHYS_Guard`、`MI_Guard_Clo/Misc/Pants/Skirt/Weapon`、`M_Transparent`。
- `SK_Guard_Head` → `SKEL_Guard`、`PHYS_Guard`、`MI_Guard_Head/Teeth/EyeR_Baked/Face_Eyelashes`、`MI_eye_occlusion_unified`、`MI_eye_lacrimal_fluid_unified`。
- `GRM_Guard1/2` → `MI_Guard_Hair`、`/HairStrands/Emitters/StableSpringsSystem`；`GRM_Guard1/2_Binding` → 对应 Groom、`SK_Guard_Head`；`MI_Guard_Hair` → `/HairStrands/Materials/HairDefaultMaterial`。
- 插件/模块级引用：`/Script/HairStrandsCore`、`/Script/ChaosCloth`、`/Script/ClothingSystemRuntime*`、`/Script/IKRig`、`/Script/EnhancedInput`、`/Script/ControlRig` 等。本机当前编辑器启动日志显示这些引擎模块已加载，本次未添加插件、未改 `.uproject`/`Config`；后续打包/发布仍需按项目实际插件策略确认 Groom/ChaosCloth 运行支持。
- `OverView.umap` → `BP_ThirdPersonGameMode` + 外置 Actor 持久化引用；磁盘原始字符串另见 `/Game/ThirdPerson/ThirdPersonMap`，该路径不在本包、也不在当前 `Content/`，可能是模板残留或软引用，需后续核实（不作为主关卡入口）。
- 所有核心资产 `/Game/` 引用目标均在包内找到对应文件；`BP_Guard` 对 Demo `ABP_Unarmed`/`SKM_Quinn_Simple` 的引用说明它与示例层耦合，后续接入前需区分硬依赖与残留软引用。

## 5. 朝歌守卫的定位与后续接入建议（本次只做准备）

### 5.1 策划案匹配

- 依据现行策划案与 `docs/UE5/CAST_REFERENCE.md`：朝歌第 F–H 段的甲士/王宫守卫是“盔甲、执械、拉绳/守殿/干仓广场守卫”的群体性 NPC；本包为成品男性古风守卫，带剑材质槽、PBR 贴图、Groom 头发、裙摆与武器附加骨骼、ChaosCloth 数据及可重定向演示动作，**适合作为朝歌甲士/王宫守卫的候选视觉底模**。
- **不要替换**主会话 Bo（`MHC_Bo_Candidate` / `MH_Bo_Optimized`）或周文王、追随者、海人三人：守卫不应作为 Bo 的换装，也不应占用来宾/学者角色；后续只作为独立 NPC 资产族使用。
- 本次未做视口/画面核验，外观、体型比例、朝代服装匹配度和配色仅依据 Fab 元数据与资源命名判断。

### 5.2 推荐入口（后续集成时按需选用）

1. **快速外观预制体候选**：`/Game/Guard/Blueprints/BP_Guard.BP_Guard_C`。基于 Character，已组装守卫身体/头部、两套 Groom、弹簧臂与相机、Enhanced Input 演示逻辑；适合作为“看成品”和后续派生守兵 NPC 的起点。  
   **注意**：它同时带有玩家相机/输入与 `ABP_Unarmed`/`SKM_Quinn_Simple` 引用；接入前须在后续编辑器窗口检查 Components 默认值与 AnimClass，必要时只复用其外观组件或另建纯 NPC 蓝图，不能把演示相机/输入原样挂到玩家或主会话现有角色上。
2. **纯角色资产入口**：`/Game/Guard/Characters/Guard/SK_Guard` + `SK_Guard_Head` + `SKEL_Guard`，配合 `PHYS_Guard`、`MI_Guard_*` 与 `GRM_Guard1/2` 及 Binding、`ABP_Guard`。适合在不引入 Demo 输入/相机的前提下定制守兵蓝图或 Actor；但这需要后续正常集成，不属于本次允许的改动。
3. **动画方案**：优先复用 `ABP_Guard + RTG_Guard + IK_Guard` 验证“示例动作驱动守卫”；如重定向不满足需求，再在后续阶段单独制作/重定向守兵站岗动作，不要误把 Demo `SK_Mannequin` 动画当守卫原生动画。
4. **可忽略的 Demo 层**：`/Game/Guard/Demo/ThirdPerson`（94 个资产 + 9 个 FBX，106.87 MB）与 `/Game/Guard/Map/OverView`（含外置 Actor）只是示例/原型来源，不建议在主关卡引用或整层搬入；本任务未删除/移动任何包内文件。

### 5.3 后续集成验收清单（本次未执行）

- 在空闲、非 PIE 的受控窗口中首次单独打开 `BP_Guard`/`SK_Guard` 核对默认组件绑定、朝向、尺寸、材质槽、眼睛/睫毛/牙齿/泪液状态及 Groom 绑定。
- 实测 `ABP_Guard` 重定向：待机/行走/慢跑是否正常、根运动与脚部 IK 是否贴合、是否有 T-Pose/滑步；根据结果决定是否补做站岗动画。
- 低配性能预算：`SK_Guard` 24.37 MB、核心贴图约 343 MB、两套 Groom 与 `Wuxia_Clothing`/ChaosCloth 可能偏重；大规模甲士群演前须实测显存/帧率，并规划 LOD/远处关闭 Groom 或布料等降级策略（不要在本次改动资产）。
- 检查 `PHYS_Guard` 碰撞体与武器/裙摆物理需求；确认无需 Kawaii 等卖家提及的可选插件（本任务不添加插件）。
- 确认 `OverView` 的 `/Game/ThirdPerson/ThirdPersonMap` 字符串引用性质及 `BP_Guard` 的 Demo 引用是否影响独立 NPC 打包；清理/重定向/派生素材均留待后续，不在本次范围。

## 6. 本轮明确未执行事项

- 未进入 PIE、未启动独立游戏/新窗口、未重启/关闭/结束任何 `UnrealEditor`、未编译 C++ 或触发生成工程文件、未改引擎文件。
- 未添加插件、未改 `ChaogeUE5.uproject`、`Config/`、`Source/`、`Tools/`、主关卡、Bo 或主会话任何文件；未实践场景/Bo 的任何编辑。
- 未做 `load_asset` 批量加载、未保存/重存任何资产、未打开 `OverView` 或任何 Demo 地图；主会话 PIE 运行期间未执行编辑器内 Python/资产操作。
- 未调用 `FabSignIn`、未购买、未自行选择许可、未接受新条款、未调用第二次安装。
- 仓库内本任务唯一写入：官方 Fab 安装落地的新包文件（`Content/Guard/**`、`Content/__ExternalActors__/Guard/**`、`Content/__ExternalObjects__/Guard/**`）及本文档 `docs/UE5/CHINESE_GUARD.md`；只读快照与原始工具返回保存在系统临时目录，不属工程产物。
