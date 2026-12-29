# Game Animation Sample（Epic Games）Fab 创建项目落地与离线动作资产审计报告

- 执行时间：2026-12-22 12:40–13:35（本机时间，UTC+8）
- 项目：`E:\Projects\ThreeBody`（ThreeBody）
- 目标 Fab 条目：**Game Animation Sample**（`880e319a-a59e-4ed2-b268-b32dac7fa016`），卖家 **Epic Games**，类型 `tutorials-examples`，来源 `acquired`，许可 `personal`，引擎版本列表含 `UE_5.9`，分发方式 `complete_project`（已拥有；`Saved/ResidentReview/fab_pass01_library/all_items.json` 核实）
- 前置步骤参考：`docs/UE5/DARK_RUINS_RETRY.md`（Fab 库数据缓存已在 `E:\Epic\VaultCache`，官方 Launcher 已登录）
- **结论：成功。**
  - 通过当前已登录的 Epic Games Launcher（PID 19468，`E:\DevTools\EpicGamesLauncher`）官方界面，在 Fab「我的库」对 `游戏动画示例 / Game Animation Sample` 点击「创建项目」，在官方对话框填写名称 `MotionSample`、文件夹 `E:/Projects/ThreeBody/Stage/Fab/MotionSample`、引擎版本 `5.9`（保持默认 5.9 未切换）并点击「创建」。
  - 下载/安装日志成功标志：`Build Stat: FailureType: NoError / The operation was successful.`、`LogDownloadManager: HandleTaskComplete: AppId [89efe5924d3d467c839449ab6ab52e7f:c5c0cc79127c41a19fa7aaf5293d2677:GameAnimationSample_5.9] AlertCode=[ok] QueueLen=1 IncompleteInstall=0 AutoResume=1`、`completed with manifest already committed`；`DownloadState_594c79f4a40e4160b9814964243f6be3.json` 已清空为 `[]`。
  - 时间线：**13:01:19** 任务入队开始下载构建 → **13:20:28** 下载构建完成（`FailureType: NoError`）→ **13:20:29** 转入本地缓存安装（`RequestInstallFromCache`，`found 3914 file(s) under source 'E:/Epic/VaultCache/GameAnimationSample_5.9/data'`，`bMove 0`）→ **13:24:12** 安装完成。总耗时约 **22 分 53 秒**。
  - 落地完整：`E:\Projects\ThreeBody\Stage\Fab\MotionSample` 共 **3914 个文件 / 253 个目录 / 7,479,598,177 B（约 6.966 GiB）**，无 0 字节文件；`MotionSample.uproject` 内容 `FileVersion: 3`、`EngineAssociation: "5.9"`、`EpicSampleNameHash: "1673045636"`。
  - **未打开该示例、未编译、未启动/关闭/重启任何编辑器/游戏或独立窗口**；未触碰另一会话正在使用的 `UnrealEditor`（PID 11876）与 `UnrealTraceServer`（PID 11112）；Launcher 进程未重启（PID 19468 仍存活、`Responding=True`），窗口最终恢复为隐藏/托盘状态（`IsWindowVisible=False`，句柄 0x820A4A），测试结束时前台已还给原窗口（Codex，0x142054E）。

---

## 1. 执行边界与操作记录

- **入口**：仅使用当前已登录的官方 Epic Games Launcher 现有进程（PID 19468，启动于 01:48:53）与官方网页/原生界面。未升级、未重启、未结束 Launcher 进程；未操作 Launcher 设置（Fab 库缓存目录维持上次已生效的 `E:\Epic\VaultCache`）；未修改任何注册表/配置文件。
- **未触碰**：另一会话的 `UnrealEditor` PID 11876、`UnrealTraceServer` PID 11112、`CrashReportClientEditor` PID 16956；未使用 UE MCP；未打开/导入/编译该示例；未写入主工程 `Source/`、`Content/`、`Config/`、`Tools/`、`.uproject` 或任何既有 Stage 目录。
- **未选择/接受**：未付费、未代选许可、未点击任何新条款或 EULA；条目原已在库（`已保存在我的库中`），直接点击「创建项目」。
- **未读取/未使用**：未读取凭据、令牌、Cookie、私有数据库内容（仅读取 Launcher 自己的下载状态/日志文件用于确认任务与成功标志）；未调用非官方接口；未上传文件；**未执行任何 git 操作**。
- **桌面交互说明（尽量不干扰）**：
  - 开始时 Launcher 窗口处于“最小化到系统托盘”的隐藏状态，PID 19468 的窗口 `0x820A4A` 不可见。曾用 `SW_SHOWNOACTIVATE`/Z 序探查，发现窗口虽可命中但 WebView 内容不重绘（透明/未恢复），且使任务栏按钮出现。
  - 之后通过系统托盘溢出面板（`Win+B`→`Enter` 打开，或按坐标点击）对 Epic 图标操作并配合 `ShowWindow(SW_SHOW)`，使 Launcher 自行重建 Portal（日志 12:49:09 重建并新建 `EpicWebHelper`；WebView 正常加载）并恢复显示；随后全部下载创建操作均在官方界面完成。
  - 操作期间保持在同一次工具调用内完成“打开面板→点击/输入→立即截图核对”，降低对用户桌面使用的影响；在 13:01 创建任务后立即用 `SW_MINIMIZE` 最小化，13:24 完成后再用 `SW_HIDE` 恢复不可见状态并把前台还给 Codex。**未重启/关闭 Launcher，未强杀任何进程。**
  - 下载期间仅在约 13:04–13:24 间以约 90–115 秒间隔做只读状态轮询（无后台常驻监控任务、无无法退出的任务；曾有一次前台命令超时被自动转后台后很快完成，随后改用较短等待）。

---

## 2. 官方创建项目与下载证据

### 2.1 创建前校验

- 目标目录 `E:\Projects\ThreeBody\Stage\Fab\MotionSample` 开始时**不存在**；新建为空目录（0 项）后，通过官方对话框创建。
- 磁盘：E 盘初始可用约 **303.54 GiB**，C 盘约 21.97 GiB；缓存目录 `E:\Epic\VaultCache` 已存在（内含上次 Dark Ruins 残留缓存 `DarkRuinac4b642bf8b9V1`、`FabLibrary`，未清理、未改动）。
- 官方对话框实际值：
  - 名称：`MotionSample`
  - 文件夹：`E:/Projects/ThreeBody/Stage/Fab/MotionSample`
  - 为工程选择引擎版本：`5.9`（未切换）
  - 预览路径：`E:/Projects/ThreeBody/Stage/Fab/MotionSample/MotionSample.uproject`
  - 按钮：`创建` / `不创建`

### 2.2 DownloadState 任务内容（13:01:19 创建，现已清空）

- `AppId`：`NamespaceId=89efe5924d3d467c839449ab6ab52e7f`，`ItemId=c5c0cc79127c41a19fa7aaf5293d2677`，`AppName=GameAnimationSample_5.9`
- `InstallConfig`：`DestinationPath=E:/Projects/ThreeBody/Stage/Fab/MotionSample`，`OverrideEngineAssociation=5.9`，`DestinationProjectName=MotionSample`，`bOverwriteExisting=false`，`bIsExecutable=true`，`bIsCodeProject=false`，`bCreateShortcut=true`
- `Owner=VaultCache`，`InstallType=Install`
- 日志确认安装源/缓存：安装目录 `E:/Epic/VaultCache/GameAnimationSample_5.9/data`，暂存 `.../stage`；构建版本 `GameAnimationSample_5.9 5.9.0-61469031+++UE5+Release-5.9-Windows`；官方 CDN 列表（`egs-cloudfront-chunks.epicgamescdn.com`、`epicgames-download1.akamaized.net`、`egdownload.fastly-edge.com` 的 `Builds/Rocket/Automated/GameAnimationSample/CloudDir`）。

### 2.3 下载/安装时间线（只读证据）

| 时间(HH:MM:SS) | 观察 |
|---|---|
| 13:01:19 | 任务入队；缓存 `E:\Epic\VaultCache\GameAnimationSample_5.9\stage\...` 开始写入；官方对话框关闭，右下角 Toast「下载中… 0%」 |
| 13:04:03 | 缓存 1.04 GiB / 650 文件（目标仍 0） |
| 13:08:07 | 缓存 2.86 GiB / 1473 文件 |
| 13:12:17 | 缓存 4.33 GiB / 3016 文件 |
| 13:16:26 | 缓存 5.45 GiB / 3915 文件 |
| 13:20:28 | `LogBuildPatchServices: Build Stat: FailureReasonText: The operation was successful. / FailureType: NoError`（下载构建完成） |
| 13:20:29 | `RequestInstallFromCache ... manifest 'E:/Epic/VaultCache/GameAnimationSample_5.9/manifest', source '.../data', destination 'E:/Projects/ThreeBody/Stage/Fab/MotionSample', project 'MotionSample'`；`found 3914 file(s) ... bMove 0` |
| 13:21:36 | 目标已写入 992 文件 / 3.53 GiB（缓存 6.97 GiB） |
| 13:24:12 | `HandleTaskComplete ... AlertCode=[ok] QueueLen=1 IncompleteInstall=0 AutoResume=1`；`completed with manifest already committed`；`FailureType: NoError`；`DownloadState=[]`；目标 3914 文件 / 6.97 GiB |
| 13:24–13:32 | 目标与缓存数量/字节数稳定；Launcher 隐藏、存活；无新增 UnrealEditor/游戏进程 |

> 13:16–13:20 期间缓存字节数短暂不变但 Launcher 保持与 Epic CDN 的 443 连接与日志心跳，随后直接出现下载完成 Build Stat，属于大块收尾，不是卡死。

### 2.4 磁盘变化（GiB，1 GiB = 1024³）

| 项 | 任务前 | 任务后 | 变化 |
|---|---:|---:|---:|
| E 盘可用 | 303.54 | 289.48 | -14.06 |
| C 盘可用（参考） | 21.97 | 19.94 | -2.03（非本任务下载路径写入；属系统/其他会话波动） |

- 目标项目：`7,479,598,177 B = 6.966 GiB`
- 新缓存 `E:\Epic\VaultCache\GameAnimationSample_5.9\`：**3915 文件 / 7,480,408,481 B = 6.967 GiB**（`data/` 3914 文件 + `manifest` 810,325 B）；按流程保留，未清理。
- 合计新增占用约 **13.93 GiB**，与 E 盘可用减少约 14.06 GiB 吻合。

---

## 3. 落地完整性核查（离线只读）

### 3.1 目标目录 `E:\Projects\ThreeBody\Stage\Fab\MotionSample`

- 总计：**3914 个文件 + 253 个目录**，总字节 **7,479,598,177 B（约 6.966 GiB）**；**0 字节文件：0 个**。
- 顶层结构：

| 顶层项 | 文件数 | 体积 | 说明 |
|---|---:|---:|---|
| `MotionSample.uproject` | 1 | 1,483 B | `EngineAssociation: "5.9"`，`FileVersion: 3`，`Category: "Samples"`，`EpicSampleNameHash: "1673045636"` |
| `Config/` | 7 | 0.10 MB | 7 个 `.ini`（DefaultEngine/Game/Editor/Input/DeviceProfiles/GameplayTags/NetworkPrediction） |
| `Content/` | 3899 | 5,571.56 MB | 3891 个 `.uasset`、5 个 `.umap`、3 个 `.mp4`（55 MB） |
| `Binaries/` | 5 | 7.70 MB | `Win64/` 预编译编辑器模块（`UnrealEditor-GameAnimationSample.dll` 46,592 B、`.pdb`、`.target`、`.modules`、`.uclasses`） |
| `Build/` | 1 | 0.0007 MB | `UnrealGameSync.ini`（717 B） |
| `DerivedDataCache/` | 1 | 1,553.75 MB | 1 个 `.ddp`（1,629,221,432 B） |

- 文件类型统计：`.uasset` 3891（约 5.53 GB，5,514.29 MB），`.umap` 5（2.28 MB），`.mp4` 3（54.99 MB），`.ini` 8（7 Config + 1 Build），`.ddp` 1（1553.75 MB），`.uproject` 1，`.dll` 1，`.pdb` 1，`.target` 1，`.modules` 1，`.uclasses` 1。
- `MotionSample.uproject` 启用的插件（原文）：`ModelingToolsEditorMode`、`AnimationWarping`、`RigLogic`、`LiveLink`、`LiveLinkControlRig`、`PoseSearch`、`AnimationLocomotionLibrary`、`MotionWarping`、`HairStrands`、`Chooser`、`Mover`、`NetworkPrediction`、`ChaosMover`、`AnimationLayering`、`MovieSceneAnimMixer`、`DrawDebugLibrary`、`SmartObjects`、`Locomotor`、`CurveExpression`、`GameplayInteractions`；`MoverExamples` 为 `Enabled: false`。**无 `Source/` 目录**，带预编译编辑器二进制，属内容/蓝图示例工程。
- 公共桌面/用户桌面未发现本时段新建的 `.lnk` 快捷方式（`bCreateShortcut=true` 但未见落地，不影响工程）。
- 与上次 Dark Ruins（25.46 GB 内容）不同，本示例主体更小：**真正核心动画在 `Content/Characters/UEFN_Mannequin/Animations`（约 2345 个文件）**，其余 1.55 GB 为工程自带 `DerivedDataCache` 的 `.ddp`。

### 3.2 Content 目录分布（顶层及二级）

| 目录 | 文件数 | 大小(MB) |
|---|---:|---:|
| `Audio/` | 316 | 27.3 |
| `Blueprints/` | 176 | 35.7 |
| `Characters/` | 2823 | 4969.1 |
| `Characters/UEFN_Mannequin/`（含 Animations） | 2363 | 2737.2 |
| `Characters/Echo/`（新 5.9 示例角色） | 134 | 1116.2 |
| `Characters/Paragon/` | 198 | 750.0 |
| `Characters/UE5_Mannequins/` | 108 | 349.3 |
| `Characters/UE4_Mannequin/` | 20 | 16.4 |
| `Input/` | 28 | 0.4 |
| `IsolatedExamples/`（Locomotor 45 / LookAtPOI 49） | 94 | 141.7 |
| `Levels/` | 57 | 39.8 |
| `MetaHumans/` | 365 | 299.9 |
| `Misc/` | 1 | 0.3 |
| `Movies/` | 3 | 55.0 |
| `Widgets/` | 36 | 2.7 |

`Characters/UEFN_Mannequin` 子目录：`Animations/` 2345 文件；`Materials/` 5；`Meshes/` 3（`SK_UEFN_Mannequin.uasset` 105 KB、`SKM_UEFN_Mannequin.uasset` 3,255.5 KB、另 1）；`Rigs/` 7；`Textures/` 3。
`Animations/` 下分布：`Walk/` 452 文件、`Run/` 457、`Crouch/` 431、`Jump/` 145、`Sprint/` 65、`Idle/` 48、`Slide/` 40、`Poses/` 41、`AimOffset/` 45、`Avoidance/` 12、`Ragdoll/` 47、`Traversal/` 145（Catch/Climb/Hurdle/Mantle/Vault）、`Interactions/` 187（Bench/Shoves/Tackle/Takedowns）、`LookAtPOI/` 17、`MotionMatchingData/` 199（Channels/Databases{Dense,Extreme_Sparse,Relaxed,Sparse}/Schemas/Normalization_Sets/Chooser）、`ExperimentalStateMachineData/` 14。

---

## 4. 离线资产盘点方法

- 纯 Python 只读解析 `.uasset` 包头（不运行 Unreal Editor、不调用 UE MCP、不加载工程）：
  - 复用 `Stage/HeroArmFix/Tools/HeroArmFix/uasset_evidence.py` 的 `parse_package()`（UE5.9 package version 1018 可读）。
  - 脚本：`Stage/Fab/MotionSampleAudit/scripts/audit_motionsample.py` → 读取全部 3891 个 `.uasset` 的包名、导入表/导出表、真实类名、Skeleton 引用、包依赖、对象引用、文件大小。
  - 脚本：`Stage/Fab/MotionSampleAudit/scripts/build_manifests.py` → 生成分类/标签清单、关联资产清单与 `summary.json`。
- 覆盖与限制：
  - **全部 1857 个 `AnimSequence` 解析成功，无遗漏、无解析错误**；129 个 `AnimMontage`、12 个 `BlendSpace`、3 个 `BlendSpace1D`、104 个 `PoseSearchDatabase`、27 个 `PoseSearchSchema`、24 个 `PoseSearchInteractionAsset`、12 个 `ChooserTable` 等均解析并进入清单。
  - 全部 3891 个 uasset 中 2698 个包头可解析；1193 个老版本/特殊序列化包（如 `UE5=1009/1003/…` 的旧资源、SoundWave、MetaHuman Poses、Texture、Dense/Sparse PoseSearch 库等）包头解析受限，但仍逐文件保留在 `assets_inventory_all.csv/json`（含真实相对路径与字节数，`class` 标记为 `<parse_error:...>`）。
  - `Animations/` 下 2345 个文件中 2278 个成功归入清单；其余 67 个均为辅助资产（Dense 35、Sparse 16、8 个 Traversal `AM_*_Montage`、`AO_Blend_Curve`、`PSS_*`/`PSN_*` 等），**不包含任何 `AnimSequence`**，不影响动作序列清单完整性。

---

## 5. 核心动作资产清单（供主会话筛选）

### 5.1 统一骨架与真实路径规则

- **唯一主骨架（1857/1857 条序列全部引用）**：
  - 游戏路径：`/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin`
  - **真实磁盘路径**：`E:\Projects\ThreeBody\Stage\Fab\MotionSample\Content\Characters\UEFN_Mannequin\Meshes\SK_UEFN_Mannequin.uasset`（105 KB）
- **对应蒙皮网格**：`/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin` → `...\Content\Characters\UEFN_Mannequin\Meshes\SKM_UEFN_Mannequin.uasset`（3,255.5 KB）
- **骨骼/后处理/物理/IK 资产**（`...\Content\Characters\UEFN_Mannequin\Rigs\`）：
  - `ABP_UEFN_Mannequin_PostProcess.uasset`、`CR_UEFN_Mannequin_FullBodyIK.uasset`、`IK_UEFN_Mannequin.uasset`、`MDT_UEFN_Mannequin.uasset`、`PA_UEFN_Mannequin.uasset`（物理资产）、`PM_UEFN_Mannequin.uasset`
- **重定向目标（IK Retargeter，源均为 UEFN Mannequin）**：
  - `...\Content\Characters\Echo\Rigs\RTG_UEFN_to_Echo.uasset`（`/Game/Characters/Echo/Rigs/RTG_UEFN_to_Echo`）
  - `...\Content\Characters\Paragon\Heroes\TwinBlast\Rigs\RTG_UEFN_to_TwinBlast.uasset`
  - `...\Content\Characters\UE4_Mannequin\Rigs\RTG_UEFN_to_UE4_Mannequin.uasset`
  - `...\Content\Characters\UE5_Mannequins\Rigs\RTG_UEFN_to_UE5_Mannequin.uasset`
  - 另有 MetaHuman 重定向资产位于 `Content\MetaHumans\Common\...\Rigs\RTG_UEFN_to_Metahuman_*.uasset`
- **动画蓝图（主要）**：
  - `/Game/Blueprints/SandboxCharacter_CMC_ABP`、`/Game/Blueprints/SandboxCharacter_Mover_ABP`（另 `ABP_GenericRetarget`、`ABP_Echo_PostProcess`、`ABP_UEFN_Mannequin_PostProcess`、`ABP_Walker` 等）
  - 对应真实文件在 `...\Content\Blueprints\SandboxCharacter_CMC_ABP.uasset` 等，一般引用 `CHT_CMCCharacterAnimations` / `CHT_MoverCharacterAnimations_PoseMatch` / `PoseSearch` 数据库。

> **路径换算**：游戏路径 `/Game/A/B/C` ↔ 真实文件 `E:\Projects\ThreeBody\Stage\Fab\MotionSample\Content\A\B\C.uasset`。
> 例：`/Game/Characters/UEFN_Mannequin/Animations/Walk/M_Neutral_Walk_Loop_F` ↔ `E:\Projects\ThreeBody\Stage\Fab\MotionSample\Content\Characters\UEFN_Mannequin\Animations\Walk\M_Neutral_Walk_Loop_F.uasset`。

### 5.2 序列总量、风格与分类统计

- **AnimSequence 总计 1857 条**（全部在 `Content/Characters/UEFN_Mannequin/Animations/` 下）：`Neutral` 风格 904 条、`Relaxed` 风格 893 条；其余 60 条为 `Additive`（`M_Additive_Stand_Breath`，1 条）、`ragdoll`（33）、`interaction`（14）、`LookAtPOI`（11）、状态机数据（1）；`Relaxed` 为另一套更松弛的动作风格，不是单纯镜像。
- 每条序列都带 `Lfoot` / `Rfoot`（左脚/右脚落地起始相位）等后缀，左右各一套；`Neutral`/`Relaxed` 两套可分别筛选。
- 按目录分类（AnimSequence 数）：

| 分类(category) | 数量 | Neutral | Relaxed | 说明 |
|---|---:|---:|---:|---|
| walk | 440 | 218 | 222 | 行走循环/启动/停止/转向/Pivot/回身/Spin/步法网格/切换/跨步态过渡 |
| run | 436 | 215 | 221 | 跑步循环/启动/停止/转向/Pivot/回身/Spin/步法网格/切换/跨步态过渡 |
| crouch | 425 | 207 | 218 | 蹲姿循环/启动/停止/转向/Pivot/回身/Spin/步法网格/切换/蹲站过渡 |
| jump | 145 | 79 | 66 | 起跳(Start)/离地(Off)/落地(Land 86)/下落循环(Loop_Fall) |
| traversal | 78 | 44 | 34 | Hurdle/Mantle/Vault/Climb/Catch（攀越/翻越/抓边） |
| interaction | 62 | – | 48 + 14 | Bench/Shove/Tackle/Takedown + ragdoll interaction |
| sprint | 54 | 33 | 21 | 冲刺循环/启动/停止/转向/回身/步法/过渡 |
| idle | 45 | 23 | 21 (+1 Additive) | 站立/蹲姿 Idle Loop、Break 变体、原地转身、呼吸 Additive |
| aim_offset | 42 | 42 | – | 瞄准偏移姿态（非locomotion） |
| slide | 40 | 16 | 24 | 滑铲 Into/Loop/Out 与形态过渡 |
| poses | 33 | 15 | 18 | 走/跑/冲刺 Lean 姿态与混合空间用姿态 |
| ragdoll | 33 | – | 33 | 布娃娃 Flail/Getup/Reach 等 |
| avoidance | 12 | 12 | – | Idle 小幅闪避/位移 |
| lookatpoi | 11 | – | 11 | 巡逻/手势/注视测试 |
| state_machine_data | 1 | – | – | `StrafeOffsetCurveContainer` |

按角色的数量（关键）：

| 分类 | loop | start | stop | turn | pivot | reface | spin | transition | grid_step | 其他 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| walk | 24 | 28 | 28 | 24 | 28 | 30 | 36 | 12 | 230 | 0 |
| run | 26 | 28 | 28 | 24 | 28 | 28 | 35 | 12 | 227 | 0 |
| crouch | 20 | 28 | 28 | 32 | 28 | 28 | 34 | 8 | 219 | 0 |
| sprint | 4 | 8 | 8 | 16 | 0 | 6 | 0 | 8 | 4 | 0 |
| jump | 2(Fall) | 34 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | off 23 + land 86 |
| idle | 3 | 0 | 0 | 18 | 0 | 0 | 0 | 0 | 0 | break 23 + 1 Additive |
| slide | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | into 12 + out 22 |

> 注：`grid_step` 是走/跑/蹲/冲刺的二维移动网格与步法/幅度变体（Box / Hourglass / Diamond / Quad / Arc / Prism / Shuffle / Strafe / Slope），不是单独的“步态过渡”。`Switch` 与 `trans` 已归入 transition。

### 5.3 各需求类别代表序列（真实完整路径）

以下均为 `AnimSequence`，骨架均为 `/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin`，真实文件为 `E:\Projects\ThreeBody\Stage\Fab\MotionSample\Content\Characters\UEFN_Mannequin\Animations\<目录>\<名字>.uasset`。**完整列表（含依赖）见 `anim_sequences_all.csv`。**

| 需求 | 目录 | 数量 | 代表真实资产路径（游戏路径） |
|---|---|---:|---|
| **idle** | `Animations\Idle` | 45 | `/Game/Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Stand_Idle_Loop`、`.../M_Relaxed_Stand_Idle_Loop`、`.../M_Neutral_Crouch_Idle_Loop`；`.../M_Neutral_Stand_Idle_Break_v01..v05`、`.../M_Relaxed_Stand_Idle_Break_v01..v12`；`.../M_Neutral_Crouch_Idle_Break_v01..v05`；`.../M_Neutral_Stand_Turn_045_L/R`、`_090_`、`_135_`、`_180_`；`.../M_Relaxed_Stand_Turn_*`；`.../M_Neutral_Idle_turn_left`、`.../M_Neutral_Idle_turn_right`；`.../M_Additive_Stand_Breath` |
| **walk** | `Animations\Walk` | 440 | 循环：`.../M_Neutral_Walk_Loop_F`、`.../M_Neutral_Walk_Loop_B`、`.../M_Neutral_Walk_Loop_FL/FR/BL/BR/LL/LR/RL/RR`、`.../M_Relaxed_Walk_Loop_F`、`.../M_Neutral_Walk_Slope_up_Loop_F`；启动：`.../M_Neutral_Walk_Start_FL_Lfoot`、`.../M_Neutral_Walk_Start_BL_Rfoot`、`.../M_Relaxed_Walk_Start_F_Lfoot`；停止：`.../M_Neutral_Walk_Stop_F_Lfoot`、`.../M_Neutral_Walk_Stop_FL_Rfoot`、`.../M_Relaxed_Walk_Stop_F_Rfoot`；转向：`.../M_Neutral_Walk_Turn_L_045_Lfoot`、`.../M_Neutral_Walk_Turn_R_135_Rfoot`；`.../M_Neutral_Walk_Pivot_BL_FR_Lfoot`；`.../M_Neutral_Walk_Reface_Start_B_L_090`、`.../M_Neutral_Walk_Reface_Stop_180_R_Rfoot`；`.../M_Neutral_Walk_Spin_L_090_Lfoot`；过渡：`.../M_Neutral_Transition_Walk_to_Run_Lfoot`、`.../M_Neutral_Transition_Run_to_Walk_Lfoot`、`.../M_Relaxed_Transition_Run_to_Walk_Lfoot`、`.../M_Relaxed_Transition_Sprint_to_Walk_Rfoot`；步法网格：`.../M_Neutral_Walk_Arc_F_Small_L`、`.../M_Neutral_Walk_Box_B_LL_Lfoot`、`.../M_Neutral_Walk_Diamond_FL_FR_Lfoot`、`.../M_Neutral_Walk_Hourglass_...`、`.../M_Neutral_Walk_Quad_...`、`.../M_Relaxed_Walk_Switch_LR_LL_Lfoot` |
| **run** | `Animations\Run` | 436 | 循环：`.../M_Neutral_Run_Loop_F`、`.../M_Neutral_Run_Loop_B`、`.../M_Neutral_Run_Loop_Strafe_FL`、`.../M_Relaxed_Run_Loop_F`；启动：`.../M_Neutral_Run_Start_F_Lfoot`、`.../M_Neutral_Run_Start_BL_Rfoot`；停止：`.../M_Neutral_Run_Stop_FL_Lfoot`、`.../M_Relaxed_Run_Stop_F_Rfoot`；转向：`.../M_Neutral_Run_Turn_L_045_Lfoot`、`.../M_Relaxed_Run_Turn_R_180_Rfoot`；`.../M_Neutral_Run_Pivot_BL_FR_Lfoot`；`.../M_Neutral_Run_Reface_Start_B_L_090`；`.../M_Neutral_Run_Spin_L_090_Lfoot`；过渡：`.../M_Neutral_Transition_Walk_to_Run_Rfoot`、`.../M_Neutral_Transition_Sprint_to_Run_Lfoot`、`.../M_Relaxed_Transition_Walk_to_Run_Lfoot`；网格：`.../M_Neutral_Run_Arc_Small_L`、`.../M_Neutral_Run_Box_B_LL_Lfoot`、`.../M_Neutral_Run_Diamond_FL_FR_Rfoot`、`.../M_Neutral_Run_Hourglass_...`；另有 `BS_Relaxed_Run_Loop_F_Slopes.uasset`（BlendSpace1D 坡度混合） |
| **sprint** | `Animations\Sprint` | 54 | `.../M_Neutral_Sprint_Loop_F`、`.../M_Neutral_Sprint_Loop_FL`、`.../M_Relaxed_Sprint_Loop_F`；`.../M_Neutral_Sprint_Start_F_Lfoot`、`.../M_Neutral_Sprint_Stop_F_Lfoot`、`.../M_Neutral_Sprint_Turn_L_090_Lfoot`、`.../M_Relaxed_Sprint_Turn_180_R_Rfoot`；`.../M_Neutral_Sprint_Reface_Start_F_L_090`；`.../M_Neutral_Transition_Run_to_Sprint_Lfoot`、`.../M_Relaxed_Transition_Walk_to_Sprint_Rfoot`；`.../M_Neutral_Sprint_Diamond_FL_FR_Lfoot` |
| **crouch** | `Animations\Crouch` | 425 | 循环：`.../M_Neutral_Crouch_Loop_F`、`.../M_Neutral_Crouch_Loop_B`、`.../M_Relaxed_Crouch_Loop_F`；启动/停止：`.../M_Neutral_Crouch_Start_FL_Lfoot`、`.../M_Neutral_Crouch_Stop_FL_Rfoot`、`.../M_Relaxed_Crouch_Start_F_Lfoot`、`.../M_Relaxed_Crouch_Stop_F_Rfoot`；转向：`.../M_Neutral_Crouch_Turn_L_045_Lfoot`、`.../M_Neutral_Crouch_Idle_Turn_090_R`、`.../M_Relaxed_Crouch_Turn_180_R_Rfoot`；`.../M_Neutral_Crouch_Pivot_BL_FR_Lfoot`；`.../M_Neutral_Crouch_Reface_Start_B_L_090`；`.../M_Neutral_Crouch_Spin_L_090_Lfoot`；蹲站过渡：`.../M_Neutral_Transition_Crouch_to_Stand`、`.../M_Neutral_Transition_Stand_to_Crouch`、`.../M_Relaxed_Transition_Crouch_to_Stand`、`.../M_Relaxed_Transition_Stand_to_Crouch`；网格：`.../M_Neutral_Crouch_Box_B_LL_Lfoot`、`.../M_Neutral_Crouch_Diamond_FL_FR_Lfoot`、`.../M_Neutral_Crouch_Hourglass_...` |
| **jump** | `Animations\Jump` | 145 | 起跳：`.../M_Neutral_Jump_B_Start_Lfoot`、`.../M_Neutral_Jump_B_Start_Rfoot`、`.../M_Neutral_Jump_F_Start_Lfoot`；离地：`.../M_Neutral_Jump_B_Off_Run_Lfoot`、`.../M_Neutral_Jump_F_Off_Walk_Rfoot`；下落循环：`.../M_Neutral_Jump_Loop_Fall`、`.../M_Relaxed_Jump_Loop_Fall`；**落地(land, 86 条)**：`.../M_Neutral_Jump_B_Land_Run_Heavy`、`.../M_Neutral_Jump_B_Land_Run_Light`、`.../M_Neutral_Jump_B_Land_Stand_Heavy_Lfoot`、`.../M_Neutral_Jump_B_Land_Stand_Light_Rfoot`、`.../M_Neutral_Jump_B_Land_Walk_Heavy`、`.../M_Neutral_Jump_F_Land_Run_Heavy_Lfoot`、`.../M_Neutral_Jump_F_Land_Roll_Lfoot`；Relaxed：`.../M_Relaxed_Jump_RL_Land_Walk_Light` 等（Stand/Run/Walk/Sprint × Heavy/Light/Roll/Stumble/Across/Cliff） |
| **slide** | `Animations\Slide` | 40 | `.../M_Neutral_Slide_FootOut_Into_Lfoot`、`.../M_Relaxed_Slide_FootOut_Into_Sprint_Rfoot`、`.../M_Neutral_Slide_FootOut_Loop`、`.../M_Neutral_Slide_KneesOut_Loop`、`.../M_Neutral_Slide_FootOut_Out_Idle_Stand`、`.../M_Relaxed_Slide_KneesOut_Out_Moving_Run`、`.../M_Relaxed_Slide_FootOut_trans_KneesOut` |
| **avoidance** | `Animations\Avoidance` | 12 | `.../M_Neutral_avoid_idle_move_0_6m_BL_Lfoot`、`.../M_Neutral_avoid_idle_move_0_6m_FL_Lfoot`、`.../M_Neutral_avoid_idle_move_1_0m_F_Rfoot`、`.../M_Neutral_avoid_idle_move_1_0m_RR_Rfoot` |
| **poses / lean** | `Animations\Poses` | 33 | `.../M_Neutral_Run_Lean_Pose_Base`、`.../M_Neutral_Run_Lean_Pose_Left/_Right/_into/_out`、`.../M_Neutral_Sprint_Pose_Lean_L/R_base/into/out/hold`、`.../M_Relaxed_Run_Pose_Lean_F/B/L/R/Base`、`.../M_Relaxed_Walk_Pose_Lean_F/B/L/R/Base`、`.../M_Relaxed_Stand_Pose_Head_Turn_L/R/Base`；配套 `BS1D_Additive_Lean_Run.uasset`、`BS_Relaxed_Run_Lean_*`、`BS_Relaxed_Walk_Leans` 等 BlendSpace |
| **traversal（附加）** | `Animations\Traversal` | 78 | Hurdle/Mantle/Vault/Climb/Catch，例如 `.../M_Neutral_Traversal_Hurdle_*`、`.../M_Neutral_Traversal_Mantle_*`、`.../M_Neutral_Traversal_Vault_*`、`.../M_Neutral_Traversal_Climb_*`；另有 `.../Interactions/...`、`.../Ragdoll/...` 等 62/33 条 |
| **lookatpoi / aim_offset（附加）** | `Animations\LookAtPOI`、`AimOffset` | 11 / 42 | `.../LookAtPOI/LookAtPOI_test_relaxed_idle_loop`、`.../LookAtPOI/LookAtPOI_test_walk_loop` 等；`.../AimOffset/M_Neutral_AO_Stand_X0_Y0` 等 |

> 说明：上表 `...` 均代表前缀 `/Game/Characters/UEFN_Mannequin/Animations/<对应目录>/`；完整不缩写的 `asset_path`、`package_file`、`skeleton_file` 见 CSV。`Relaxed` 风格在部分角色没有每个变体（例如 Sweep），以 CSV `style` 列筛选为准。

### 5.4 依赖（每条序列）

- 所有 1857 条序列的共有依赖（包级）：
  - `/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin`（骨架）
  - `/ACLPlugin/ACLAnimBoneCompressionSettings`
  - `/Engine/Animation/DefaultVariableFrameStrippingSettings`
- 其余依赖按序列不同（全量去重仅 29 个包）：
  - **曲线压缩设置**：`/Game/Misc/SandboxAnimCurveCompressionSettings`（1182 条）或 `/ACLPlugin/ACLAnimCurveCompressionSettings`（675 条）
  - **动画通知蓝图（Foley/脚步/落地音效触发）**：`/Game/Blueprints/AnimNotifies/BP_AnimNotify_FoleyEvent_Walk_L|R`、`_Run_L|R`、`_Crouch_L|R`、`_Scuff_L|R`、`_Handplant_L|R`、`_Land`、`_Jump`、`_Roll`；`BP_NotifyState_EarlyTransition`；动画修改器 `AM_BakePhaseCurveFromFootstepNotifies`
  - **PoseSearch 数据库**（供运动匹配/状态机 Chooser）：`/Game/Characters/UEFN_Mannequin/Animations/ExperimentalStateMachineData/PSD_SM_CMC_Transitions`（308 条）、`PSD_SM_CMC_Loops`（35 条）、`PSD_SM_CMC_Idles`（6 条）；对象引用 `PSD_SM_CMC_Transitions`（349 次）
  - **姿态基座**：少量序列引用 `Poses/M_Neutral_Run_Lean_Pose_Base`、`M_Relaxed_Run_Pose_Lean_Base`、`M_Relaxed_Walk_Pose_Lean_Base`、`M_Relaxed_Stand_Pose_Head_Turn_Base`、`AimOffset/M_Neutral_AO_Stand_X0_Y0`（作为 Additive/Lean 或 Pose 驱动）
  - 完整依赖字符串已逐行写入 `anim_sequences_all.csv` 的 `dependencies` 列（分号分隔）；`object_refs` 为 `Class:Object` 形式引用。
- **关联资产**（详见 `anim_related_assets.csv`，399 行）：
  - `AnimMontage` 129（主要为 `Interactions/**/M_*_Montage`、`Ragdoll/AM_*`、`Traversal/**/AM_*` 等，均引用对应 `AnimSequence`）
  - `PoseSearchDatabase` 104、`PoseSearchSchema` 28、`PoseSearchInteractionAsset` 24、`PoseSearchNormalizationSet` 2
  - `ChooserTable` 15（含 `CHT_CMCCharacterAnimations`、`CHT_MoverCharacterAnimations_PoseMatch`、`CHT_CharacterInteractionPSDs`、`CHT_PoseSearchDatabases*`、`CHT_GetUpMontages` 等）
  - `BlendSpace` 12、`BlendSpace1D` 3（坡度/Lean/AimOffset/LookAtPOI/Ragdoll）
  - `AnimBlueprint` 6（清单内；工程共解析到 9 个，另 3 个在其它目录，含 `SandboxCharacter_CMC_ABP`、`SandboxCharacter_Mover_ABP`）、`Skeleton` 2（UEFN、Mech）、`SkeletalMesh` 9、`IKRetargeter` 4、`ControlRigBlueprint` 3、`ControlRigRuntimeAsset` 1、`PhysicsAsset` 1。

---

## 6. 交付物与使用建议

### 6.1 交付物（全部位于 `Stage/Fab/MotionSampleAudit/`，不属于主工程源码）

| 文件 | 行/大小 | 用途 |
|---|---|---|
| `REPORT.md` | 本文件 | 执行、证据、盘点结论与筛选索引 |
| `anim_sequences_all.csv` | 1857 行数据，约 1.63 MB | **主筛选清单**：列 `category, subcategory, style, role, tags, asset_name, asset_path, package_file, skeleton_path, skeleton_file, dependencies_count, dependencies, object_refs, size_bytes, size_mb, content_rel_file` |
| `anim_related_assets.csv` | 399 行数据，约 0.60 MB | 关联资产清单（Montage/BlendSpace/Chooser/PoseSearch/ABP/Skeleton/Mesh/Rig 等）及真实路径、依赖、引用 |
| `assets_inventory_all.csv` / `assets_inventory_all.json` | 3891 行 | 全部 `.uasset` 的离线包头扫描结果（含未能解析的老格式包的真实路径与字节数） |
| `summary.json` | – | 机器可读统计（分类/风格/角色/标签/依赖计数） |
| `scripts/audit_motionsample.py`、`scripts/build_manifests.py` | – | 可复现的纯 Python 离线解析/清单生成脚本（只读，不启动 UE） |

### 6.2 给主会话的筛选建议

1. **先按 `style` + `category` + `role` + `tags` 过滤**：例如“Neutral 行走循环、任意脚”筛选 `category=walk AND role=loop AND style=Neutral`；主会话若要复用到长袍角色，优先选 `Neutral`/`Relaxed` 中动作幅度小、贴身较好的 `Loop`、`Start`、`Stop`，并按 `Lfoot/Rfoot` 取齐左右。
2. **不要整包导入**：本示例仅核心 AnimSequence 1857 条 + 关联资产/皮肤/音频等就已 6.97 GiB（工程自带 `.ddp` 1.55 GB），建议只挑少量 `.uasset` 拷贝或通过重定向资源处理；主工程当前常驻编辑器为 UE5.9，骨架与资产版本匹配（`SK_UEFN_Mannequin` 为新 UEFN 骨架，与项目现有 Guard/UE4 骨架不同，需走 `RTG_UEFN_to_*` 的 IK Retarget 或重新定向，不要假设可直接共用骨骼）。
3. **依赖注意**：序列依赖 `SK_UEFN_Mannequin`、ACL 压缩设置、Foley 通知蓝图与 PoseSearch 数据库；若只拷贝单条序列，至少同时处理这些引用（否则可能丢通知/曲线压缩或引用丢失）。
4. **本任务未做任何导入/验证播放**：所有结论基于官方下载日志与离线包头/文件清单，未打开或编译示例。

---

## 7. 终态核对（13:32–13:35）

| 项 | 状态 |
|---|---|
| `E:\Projects\ThreeBody\Stage\Fab\MotionSample\` | 完整项目，3914 文件 / 6.966 GiB，`MotionSample.uproject`（`5.9`），保持原样、未打开/未改动 |
| `E:\Epic\VaultCache\GameAnimationSample_5.9\` | `data/` + `manifest`，3915 文件 / 6.967 GiB，保留未清理 |
| `DownloadState_...json` | `[]`（空，任务结束） |
| `EpicGamesLauncher` | **PID 19468 仍运行**（启动于 01:48:53，未重启），主窗口 `0x820A4A` 最终 `IsWindowVisible=False`（隐藏/托盘状态，回到任务开始时状态）；子进程 `EpicWebHelper` 均由 Launcher 自身管理 |
| 前台窗口 | 已还给原窗口 Codex（`0x142054E`） |
| `UnrealEditor` | 仅另一会话 PID 11876（06:13:19 启动，未触碰）；未新增任何 UE/游戏/独立窗口进程 |
| 桌面快捷方式 | 未发现本时段新建的 `.lnk` |
| 仓库变更 | 仅新增 `Stage/Fab/MotionSample/`（Launcher 下载创建）与 `Stage/Fab/MotionSampleAudit/`（报告/清单/脚本）；未改主工程文件、未做 git 操作 |

> 备注：`Stage/Fab/MotionSample` 及 `Stage/Fab/MotionSampleAudit` 为本任务新增产物；若后续需要把清单并入主工程文档或纳入版本管理，由主会话/用户自行处理（本任务未执行 git 操作）。
