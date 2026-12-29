# Dark Ruins Megascans Sample（Quixel）VaultCache 迁移与重试落地报告

- 执行时间：2026-12-22 01:41–03:39（本机时间，UTC+8）
- 前置报告：`docs/UE5/DARK_RUINS.md`（初轮/复核均因 0% “下载失败”未获取，目标目录为空）
- 官方链接：https://www.fab.com/listings/836ed2f8-e2d6-49be-98d3-59d104bd351e
- Listing ID：`836ed2f8-e2d6-49be-98d3-59d104bd351e`；卖家：`Quixel Megascans`
- **结论：成功。** 已通过官方 Epic Games Launcher 界面把 Fab Library 数据缓存目录改到 `E:\Epic\VaultCache`，正常退出并仅重启启动器一次；刷新 Fab 库后在 Fab「我的库」对 `Dark Ruins Megascans Sample` 点击「创建项目」并完成下载/安装。
  - 目标目录 `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample` 已落地：**13,803 个文件 / 25.46 GB（27,339,661,007 B）**，含 `DarkRuinsSample.uproject`（337 B，EngineAssociation `5.9`）；无 0 字节文件。
  - 下载/安装耗时约 **1 小时 30 分 32 秒**（02:05:59–03:36:31）；`DownloadState` 已清空为 `[]`，任务完成日志 `AlertCode=[ok]`。
  - **未自动打开样例**；未启动新的 UnrealEditor（全程仅存在另一会话原有 PID 11292）。
  - 本轮仓库仅新增本文件 `docs/UE5/DARK_RUINS_RETRY.md`（另加获授权的下载落地与 Launcher 缓存设置）。

---

## 1. 执行边界

- 仅通过官方 **Epic Games Launcher** 界面操作（原 PID 916，版本 `20.3.13`，`E:\DevTools\EpicGamesLauncher`；重启后 PID 19468，版本仍 `20.3.13`）。未升级启动器（配置中 `LastActiveVersion=20.3.13`、`UpgradeDeclined=True` 保持）。
- 未访问非官方素材站、未调用私有接口、未读取凭据/令牌/Cookie、未读取任何私有数据库内容（仅查看 `listings_v1.db` 的文件存在性/大小/时间等元数据）。
- 未付费、未选择新许可、未接受新条款；条目原已在库。
- **只正常退出并重启 Launcher 一次**：01:45:17 通过系统托盘图标右键菜单「退出」正常退出（01:45:26 前所有 `EpicGamesLauncher`/`EpicWebHelper` 进程退出）；01:48:49 仅重新启动一次（PID 19468）。全程未使用强杀/结束进程。
  - 说明：01:41 曾调用 `CloseMainWindow`，但启动器设置中「最小化到系统托盘」已勾选（未改动该设置），关闭请求只触发了最小化到托盘、进程未退出；随后才通过托盘菜单「退出」完成唯一一次正常退出。
- 未触碰、关闭、重启或操作任何 `UnrealEditor` / 游戏进程或窗口；仅对目标 Epic Launcher 窗口操作。另一会话的 `UnrealEditor` PID 11292（01:28:58 启动）全程未触碰，任务结束时仍仅有该 PID。
- 共享桌面存在另一会话高频操作（切换前台/最小化窗口）；未强抢输入、未写入其它窗口，界面操作仅针对目标窗口。启动器在下载期间被最小化后下载继续在后台完成，未因窗口遮挡重试或额外重启。
- 未修改主工程 `Source/`、`Content/`、`Config/`、`Tools/`、`.uproject` 等其它工程文件；未打开或导入样例资产。

## 2. VaultCache 迁移（官方设置）

### 2.1 变更前

- 官方设置 UI（设置 → 下载与安装 → 转至下载设置，Download Settings）中 **Advanced → Fab Library Data Cache Directory** 显示：
  `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`
- `GameUserSettings.ini` 中无显式缓存路径键（使用默认路径）。
- 旧 C 盘缓存实际内容仅：
  `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache\FabLibrary\listings_v1.db`，53,248 B，初始时间 2026-12-21 13:08:19。
- 目标目录 `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample` 已预建且为 **0 项**；`E:\Epic` 尚不存在。

### 2.2 变更操作与验证

1. 01:48:49 新建空目录 `E:\Epic\VaultCache`（0 项）。
2. 在官方 Launcher 的 Download Settings → Advanced → **Fab Library Data Cache Directory** 点击 **Change**，打开官方文件夹选择对话框「选择保管库缓存位置」，在输入框填入 `E:\Epic\VaultCache`，点击「选择文件夹」。
3. 官方 UI 立即显示新路径：**`E:\Epic\VaultCache\`**；其它设置项均未改动（`Default Install Directory` 仍为 `C:\Program Files\Epic Games\`，自动更新/下载限速/云存储/代理等未改）。
4. 日志证据（`C:\Users\Administrator\AppData\Local\EpicGamesLauncher\Saved\Logs\EpicGamesLauncher.log`）：
   - 01:56:24 `LogDownloadManager: Warning: OnVaultCacheLocationSelected FolderName E:/Epic/VaultCache`
   - 01:56:25 `DirectoryPreparation: Request Prepare: E:/Epic/VaultCache/`；`Process Result: ok`
5. **新路径实际生效证据**：下载开始后，Launcher 在 E 盘新缓存写入（C 盘未写入下载内容）：
   - `E:\Epic\VaultCache\FabLibrary\Dark_Ruins_Megascans_Sample-836ed2f8\unreal-engine\manifest`（2,976,061 B，02:06:02）
   - `E:\Epic\VaultCache\DarkRuinac4b642bf8b9V1\`（下载 stage/分块，持续增长至完成）
   - 最终 E 盘缓存共 **13,805 个文件 / 27,345,613,718 B（约 25.47 GB）**。
   - 磁盘余量对照：C 盘可用任务开始约 22.82 GB → 结束约 22.04 GB（基本未变）；E 盘可用 356.26 GB → 304.20 GB（减少约 52.06 GB，与目标落地 25.46 GB + 新缓存 25.47 GB 相符）。

### 2.3 手动改动项

- **无手动配置/注册表编辑**：全部通过官方 Launcher 界面完成；启动器自身写入了必要的 Launcher 设置/缓存数据。
- 补充观察：`GameUserSettings.ini` 仅在过程中刷新了窗口状态等非缓存项（未出现显式 VaultCache 键）；日志显示本次会话启动时（01:52:49）已打开的旧 `C:/ProgramData/Epic/EpicGamesLauncher/VaultCache/FabLibrary/listings_v1.db` 句柄未在本次会话内切换到 E 盘（E 盘未生成 `listings_v1.db`）。由于仅允许重启一次，未再重启验证下次启动是否在 E 盘重建列表库；但新缓存路径已由 manifest 与下载 stage 实际落在 E 盘完整验证。

### 2.4 C 盘旧数据保留

- 未移动、未删除 C 盘旧 `VaultCache` 目录；`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache\FabLibrary\listings_v1.db` 仍在原位，大小仍为 **53,248 B**。
- 该文件的 `LastWriteTime` 在任务过程中被 Launcher 自身更新（02:06:03、03:36:31）；本任务未手动编辑/删除/移动它，按要求未读取其内部内容。

## 3. 正常退出/重启与 Fab 库刷新

- 01:45:17 系统托盘溢出面板 → 右键 Epic 图标 → 点击「退出」；01:45:26 前 Launcher 与全部 EpicWebHelper 正常退出（未强杀）。
- 01:48:49 仅一次重新启动官方 Launcher（PID 19468，主窗口句柄 `0x820A4A`，窗口恢复为 `248,48–1688,948`）；未点击升级。
- 刷新操作：**虚幻引擎 → 库 → Fab 库** 点击黄色刷新按钮（悬停提示「刷新 Fab 物品」）；日志多次出现 `LogCommunityPortalOSS: Display: ...found 350 entitled apps`（01:59:21、02:00:57、02:01:39）。
  - 旧版「Fab 库」卡片列表仍显示 `0.0 B`；未从该老入口下载/创建。
- 随后通过 **左侧 Fab → 我的库** 正常加载，顶部直接显示 `Dark Ruins Megascans Sample`（Quixel Megascans，带缩略图）。

## 4. Dark Ruins 官方创建项目重试

### 4.1 创建前安全校验（02:05:58）

- 目标目录 `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample` 存在且为 **空目录（0 项）**（既有项目如有文件先检查；本次不覆盖、不重复创建）。
- 官方 Fab 详情抽屉：`Dark Ruins Megascans Sample` → 导出目标 `虚幻引擎` / 格式 `UE` → 点击蓝色「创建项目」。
- 官方原生对话框「选择工程名称和位置」实际填写：
  - 名称：`DarkRuinsSample`
  - 文件夹：`E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample`
  - 引擎版本：`5.9`（下拉显示“为工程选择引擎版本 5.9”，未切换）
  - 预览路径：`E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample/DarkRuinsSample.uproject`
- 02:05:58 点击「创建」；未出现初轮的立即 0% “下载失败”，右下角 Toast 显示「下载中… 0%」。

### 4.2 下载任务与完成证据

- `C:\ProgramData\Epic\EpicGamesLauncher\Data\DownloadManager\DownloadState_594c79f4a40e4160b9814964243f6be3.json` 在下载期间包含唯一任务：
  - `AppName`：`DarkRuinac4b642bf8b9V1`（Namespace `89efe5924d3d467c839449ab6ab52e7f`，ItemId `aafa85a424d04402b654171e43e63d52`）
  - `Owner`：`VaultCache`；`InstallType`：`Install`
  - `DestinationPath`：`E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample`
  - `DestinationProjectName`：`DarkRuinsSample`
  - `OverrideEngineAssociation`：`5.9`
  - `bOverwriteExisting`：`false`
- 时间线：
  - 02:05:59 任务开始（Toast 下载中 0%）。
  - 02:06:02–02:06:03 E 盘生成 manifest 及 `DarkRuinac4b642bf8b9V1\stage` 分块；02:08:55 E 缓存已达 1,037.1 MB。
  - 下载/读取阶段：日志 `LogBuildPatchServices` 持续构造 `Content/...` 文件（`MS`、`CustomAssets`、`AssetZoo` 等）；速率约 7 MB/s（波动）。
  - 03:16:44 起目标目录开始写入（进入安装/构造阶段，首个采样 142 文件/1,409.5 MB）。
  - 03:36:31 完成：`LogDownloadManager: HandleTaskComplete: App ...:DarkRuinac4b642bf8b9V1 completed with manifest already committed`，`AlertCode=[ok] IncompleteInstall=0`；`Build Stat: FailureType: NoError / The operation was successful.`。
  - 03:36:37 `DarkRuinsSample.uproject` 已存在，`DownloadState` 已清空为 `[]`；03:36:50 后台监控确认成功结束。
- 总耗时：02:05:59 → 03:36:31 ≈ **1 小时 30 分 32 秒**。未出现下载失败/磁盘不足/网络中断导致的失败记录。

## 5. 下载落地核查（离线只读）

- 目标目录：`E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample`
  - 总计：**13,803 个文件 + 11,047 个目录（共 24,850 项），27,339,661,007 B（约 25.46 GB）**。
  - 0 字节文件：**0 个**。
  - 顶层结构：
    | 项 | 文件数 | 体积 | 说明 |
    |---|---:|---:|---|
    | `DarkRuinsSample.uproject` | 1 | 337 B | 工程描述文件 |
    | `Config/` | 4 | 0.1 MB | `DefaultEditor.ini`、`DefaultEngine.ini`、`DefaultGame.ini`、`DefaultInput.ini` |
    | `Content/` | 13,798 | 26,073.1 MB | 资源、地图、外部 Actor 等 |
  - 文件类型统计：
    - `.uasset` 13,717 个（约 26,070 MB）
    - `.umap` 79 个（约 2 MB）
    - `.ini` 4 个
    - `.png` 2 个（约 1 MB）
    - `.uproject` 1 个
- `DarkRuinsSample.uproject` 内容核查：
  - `FileVersion`: 3；`EngineAssociation`: `"5.9"`
  - 启用插件：`ModelingToolsEditorMode`（Editor）、`Water`、`WaterExtras`
  - 无 `Source/` 目录（内容型示例工程）。
- `Content/` 主要目录分布（只读统计）：
  - `MS/`：933 文件，20,114.1 MB（Megascans 主资产；含 `3D/`、`Decals/`、`Surfaces/` 子目录）
  - `CustomAssets/`：422 文件，3,906.7 MB
  - `Previewer/`：9 文件，1,315.3 MB
  - `Textures/`：22 文件，238.5 MB
  - `Materials/`：75 文件，184.9 MB
  - `Smart/`：27 文件，147.4 MB
  - `__ExternalActors__/`：11,865 文件，61.1 MB
  - `AssetZoo/`：59 文件，41.2 MB
  - `StarterContent/`：10 文件，30.7 MB
  - 另有 `Effects/`、`PLBPs/`、`Splash/`、`MSPresets/`、`Lighting/`、`Geometry/`、`Maps/`、`Blueprints/`、`ThirdPerson/`、`__ExternalObjects__/`、`Sequences/` 等。
- 启动器日志完成阶段无错误；监控中出现的 `FailureType: NoError`、`FailureReasonText: The operation was successful.` 为成功统计；另有个别 `LogWebView: Uncaught TypeError ... 'date' of undefined` 网页脚本警告，未影响下载/安装结果。
- **未自动打开样例**：完成时仅存在另一会话原有 `UnrealEditor` PID 11292（01:28:58 启动）；未出现新 UnrealEditor/游戏进程，样例未被打开、导入或修改。
- 桌面/公共桌面未发现 02:00 后新建的 `.lnk` 快捷方式（任务配置 `bCreateShortcut=true`，本次未实际观察到快捷方式文件落地；不影响工程落地）。

## 6. 最终状态与写入清单

| 路径/设置 | 状态 |
|---|---|
| `docs/UE5/DARK_RUINS_RETRY.md` | **新增（本报告，本轮唯一仓库文档写入）** |
| `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample\` | **已落地完整项目**：13,803 文件 / 25.46 GB；含 `DarkRuinsSample.uproject`、`Config/`、`Content/`；保持原样供后续离线盘点/使用 |
| `E:\Epic\VaultCache\` | **新建并写入官方下载缓存**：`FabLibrary\Dark_Ruins_Megascans_Sample-836ed2f8\unreal-engine\manifest` + `DarkRuinac4b642bf8b9V1\`（13,805 文件 / 约 25.47 GB；未清理、全部保留） |
| Epic Launcher 全局设置 | 官方 UI 中 `Fab Library Data Cache Directory`：`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache` → **`E:\Epic\VaultCache\`**（其余设置未改；无手动配置/注册表编辑） |
| `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache\` | 原位保留，未移动/删除；`listings_v1.db` 仍 53,248 B（Launcher 自身更新过其修改时间；未读取内部内容） |
| `EpicGamesLauncher` 进程 | PID 19468（01:48:53 启动，仍运行，未升级、未再次重启）；`EpicWebHelper` 为其子进程 |
| `UnrealEditor` 进程 | 仅另一会话 PID 11292（未触碰；无新增编辑器/游戏进程） |

- 主工程其它文件未改动；临时截图/监控/脚本均放在系统临时目录，任务结束已清理，不属于仓库产物。
- 与初轮对比：初轮 C 盘缓存默认位置+仅 53 KB 列表库、两次在 0% 无错误详情地失败；本轮将缓存迁至空间充足的 E 盘并正常重启/刷新后，官方创建项目任务成功建立并完整下载安装（无失败可记录）。
