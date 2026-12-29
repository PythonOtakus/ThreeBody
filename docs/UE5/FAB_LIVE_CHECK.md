# Fab 实时入口核查记录（阻塞）

> 核查时间：2026-12-21 23:25（本机时间）
> 目标：仅经现有登录的官方 Epic Launcher 或常驻 UE PID 2492 的 Fab 官方可见界面 / 官方支持的现成接口，确认 `Mountain Tops`、`Perfect Fire VFX` 是否在用户 Fab 库，并在满足“明确已拥有、免费添加无需付费/领取/签约、兼容 UE 5.9、明确包体 < 2GB”时把第一个合适环境包添加到 `Stage/Fab/FabStaging.uproject` 做隔离检查。
> **结论先行：阻塞，未完成库归属确认与添加。实际添加/下载/落盘均为 0；未打开 `FabStaging.uproject`；`Stage/Fab/Content/` 资产数仍为 0；主项目未改动。**

## 1. 结论与未达成项

| 事项 | 实际结果 |
|---|---|
| `Mountain Tops` 是否在 Fab 库 | **未确认**：官方只读库检索返回“未登录 Fab”，不能据此判定“在库”或“不在库” |
| `Perfect Fire VFX` 是否在 Fab 库 | **未确认**：同上，官方只读库检索返回“未登录 Fab” |
| 包体 < 2GB 是否明确 | **未确认**：官方公开目录检索不返回文件大小；需登录的详情接口同样返回“未登录 Fab” |
| 是否添加到 `Stage/Fab/FabStaging.uproject` | **未执行**：无安全官方入口可定向暂存工程，且所有权/包体前置条件未确认 |
| 下载/安装/导入结果 | **0 个包、0 个文件**；未调用安装工具，未触发下载 |
| 包体实测与后续裁剪 | **未进入该阶段**：无下载、无落地资产、无实测包体字节数；不得记为已落地 |

## 2. 已检查的官方入口

### 2.1 常驻 UE 2492 的官方 MCP / FabToolset（仅用只读工具）

- 端点：`http://127.0.0.1:8000/mcp`（本机回环，由 PID 2492 监听）
- 官方服务：`unreal-mcp`，版本 `5.9.0-61469031`，报告 `projectDirectory=E:/Projects/ThreeBody/`、`editorPid=2492`
- 官方插件：UE 5.9 `Engine/Plugins/Fab`（`Fab.uplugin` 版本 `0.0.23`）自带 `FabToolset.FabToolset` 工具集；其工具标注 `accessMode = read` 的包括 `SearchFabMyLibrary`、`GetFabListingDetails`、`SearchFabListings`
- 未打开、恢复或操作任何编辑器窗口；仅通过已运行的官方本地 MCP 接口做只读查询

### 2.2 官方 Epic Games Launcher 与编辑器可见窗口（只读枚举，不打扰）

| 进程 | 窗口状态 | 本轮处理 |
|---|---|---|
| `EpicGamesLauncher` PID 916 | 主窗口 `0x111372`：`Visible=False`、`Minimized=True`；所有顶层窗口均不可见/隐藏或托盘；当前前台为其它窗口 | 未恢复、未置前、未点击、未新开窗口 |
| `UnrealEditor` PID 2492 | 主窗口 `0x4C13D8`：`Visible=True`、`Minimized=True`；非前台；无可见 Fab 标签页 | 未恢复、未置前、未打开 Fab 面板 |

因此，当前没有可直接使用且不会打断用户界面的官方可见界面入口。

## 3. 官方 Fab 接口实际返回

### 3.1 库归属查询（只读，失败于未登录）

通过官方 `FabToolset.FabToolset.SearchFabMyLibrary` 分别检索：

- `keywords="Mountain Tops"` → `Not signed in to Fab. Use fab_sign_in to sign in, then try again.`
- `keywords="Perfect Fire VFX"` → `Not signed in to Fab. Use fab_sign_in to sign in, then try again.`

补充只读调用 `GetFabListingDetails`（两个 Listing UID）同样返回：

- `Not signed in to Fab. Use fab_sign_in to sign in, then try again.`

**判定**：官方 FabToolset 当前没有可用的已登录 Fab 会话；未调用 `FabSignIn`（会打开系统浏览器并涉及登录操作，本轮禁止），未读取任何令牌/凭据/私有数据库。

### 3.2 公开目录交叉核对（无需登录的只读检索，不代表拥有）

官方 `SearchFabListings` 返回了精确匹配条目；仅用于核对公开元数据与 `fabUrl`，**不能证明已拥有或在库**（其工具说明明确：公开目录检索不报告所有权，且 `free=true` 仅表示至少一个许可免费）。

| 条目 | Listing UID | 卖家 | 公开 `fabUrl` | `free` | 公开兼容版本 | 当前编辑器安装选项 | 大小 |
|---|---|---|---|---|---|---|---|
| `[FREE] Mountain Tops for Unreal Engine 5+` | `8cdfadfb-5fa6-4b4e-99db-1a02b01295c2` | Arghanion's Puzzlebox | https://www.fab.com/listings/8cdfadfb-5fa6-4b4e-99db-1a02b01295c2 | `true` | 含 `UE_5.3`–`UE_5.9` | `unreal-engine` / `UE_5.9` / `asset_pack` | 返回无大小字段，**未确认** |
| `Perfect Fire VFX` | `d2136c01-8d35-403f-a637-146e8173bdb3` | Vefects | https://www.fab.com/listings/d2136c01-8d35-403f-a637-146e8173bdb3 | `true` | 含 `UE_4.27`–`UE_5.9` | `unreal-engine` / `UE_5.9` / `asset_pack` | 返回无大小字段，**未确认** |

- 两包在公开目录中均显示免费且提供 UE 5.9 `asset_pack` 选项；`Mountain Tops` 是环境包候选。
- 但“免费公开可检索”不等于“明确已拥有”，也不等于“已加入库”；`2GB` 包体上限因无大小数据无法核对。
- 来源：本次官方工具返回原文已保存到本机临时目录 `C:\Users\Administrator\AppData\Local\Temp\opencode\fab_live_check\`（不属于工程产物）。

## 4. 未调用安装/登录的原因

1. **所有权未确认**：官方库接口报告未登录 Fab，无法确认两包是否在库；`GetFabListingDetails` 也不可用，无法取得需登录的详情/大小。
2. **包体未确认**：没有实测或官方明确包体字节数，不满足“明确包体小于 2GB”。
3. **安装目标不安全**：官方 `InstallFabListing` 的语义是把内容安装/导入到**当前运行编辑器打开的主工程**（这里是 `E:/Projects/ThreeBody` 的 `ChaogeUE5`），不能定向到 `Stage/Fab/FabStaging.uproject`；若要改用它，就必须打开暂存工程或把内容装入主工程，二者分别违反“禁止打开该工程”和“不要改主项目”。
4. **Launcher 可见界面不可用**：现有官方启动器窗口被隐藏/最小化且非前台；恢复或激活它会打扰用户当前界面，新开窗口/登录/浏览器同样被禁止。
5. 未调用 `FabSignIn`、`InstallFabListing`，未进行付费、领取、签约、接受许可、上传、读取令牌/私有数据库、抓包或非官方接口调用。

## 5. 暂存目录与主项目只读核验

`Stage/Fab/` 在核查前后未做任何写入，实际内容如下：

| 路径 | 字节数 | SHA-256 | 说明 |
|---|---:|---|---|
| `Stage/Fab/FabStaging.uproject` | 213 | `78eda7ca7207c07215b68b39b7083fcc6ff60c9a8a41d47785ae373605886779` | 仍为无代码 UE 5.9 暂存工程，未被打开 |
| `Stage/Fab/Content/.gitkeep` | 183 | `e3d17a194f900962689c8797877416781cc3a146f03f53e11bd8b3ed9206291a` | `Content/` 内仍只有占位文件 |
| `Stage/Fab/FAB_IMPORT_MANIFEST.md` | 11,666 | `ab63ba8f9cf06fbf1b6ba59083b08986104904913bcd769b9231b54ea69ee876` | 旧清单未改 |
| `Stage/Fab/fab_library_cached_assets.json` | 18,725 | `b32c99f1248e550fd6129cd94496578b0240433c10092e850177da5087198cd9` | 91 条目录缓存快照未改；不等于已拥有/已下载 |

- `Stage/Fab/Content/` 中 `.uasset`/`.umap` 数量：**0**。
- 主项目 `Content/` 中 `.uasset` 只读计数：**265**（未做写入/导入/保存；未改 `Source/`、`Config/`、`Content/`、`.uproject`）。
- 进程：`EpicGamesLauncher` PID 916 与 `UnrealEditor` PID 2492 均仍在运行且响应正常；未启动/重启/关闭任何编辑器、游戏或新进程。

## 6. 后续解除阻塞条件（本轮未执行）

1. 需在**已登录 Fab 的官方可见界面**中人工确认两包是否在库、核对 UE 5.9 兼容性与实际包体大小（尤其确认 `< 2GB`）；或由用户本轮之外明确授权不涉及禁止项的登录方式，再复用官方只读 `SearchFabMyLibrary`。
2. 若确认满足条件，仍需一个**不打开暂存工程、不写入主工程**的官方“添加到指定 `.uproject`”入口（例如现有已登录且可安全操作的官方 Launcher 界面）；当前环境不具备该安全入口。
3. 只有实际添加到 `Stage/Fab/FabStaging.uproject` 后，才进入包体实测、内容清点与后续裁剪记录；在此之前不得声称任何 Fab 包已落地。
