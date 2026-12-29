# Dark Ruins Megascans Sample（Quixel）落地准备报告

- 初报时间：2026-12-22 00:38；复核时间：2026-12-22 00:42–01:05（本机时间，UTC+8）
- 授权依据：`Saved/ResidentReview/fab_user_picks.md`（该条目已实际免费入库，`owned=true`，`licenses=["personal"]`）
- 官方链接：https://www.fab.com/listings/836ed2f8-e2d6-49be-98d3-59d104bd351e
- Listing ID：`836ed2f8-e2d6-49be-98d3-59d104bd351e`；卖家：`Quixel Megascans`
- **结论：未能安全获取完整项目；实际落盘 0 字节。** 目标目录 `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample` 已预建为空目录（供后续重试，保持为空），`docs/UE5/DARK_RUINS.md` 为本轮唯一仓库文档写入。
- **复核结论（仍未获取；目标目录保持空，0 项）：**
  - 【明确证据】已实测 Launcher「虚幻引擎 → 库 → Fab 库」老入口（`/ue/library/`，显示 `0.0 B`）：搜索 `bazaar` 可筛出 1 项，搜索 `dark ruins` 无结果，列表中没有该样例；无法由该入口下载/创建。
  - 【明确证据】实际设置页的 `Fab Library Data Cache Directory` 为 `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`；C 盘可用仅 20.99–22.12 GB，低于第三方标注约 25.2 GB（非官方精确值），无法确认足够缓存；本轮未改动任何设置。
  - 【明确证据】两次失败时段日志无下载错误码/堆栈；`DownloadState` 为 `[]`、`Staged` 为空、下载管理器无 Dark Ruins 失败记录。
  - 【推测】失败更可能发生在 Fab 网页「我的库」把“创建项目”交接到本地原生 Vault/旧版 Launcher（20.3.13）的同步环节；详见第 8 节。

---

## 1. 执行边界

- 仅通过已登录的官方 **Epic Games Launcher**（本机 PID 916，版本 `20.3.13`，`E:\DevTools\EpicGamesLauncher`）的 Fab 正常界面尝试；未访问非官方素材站、未调用私有接口、未读取凭据/令牌/Cookie/浏览器历史。
- 未付费、未选择许可、未接受新条款（条目已在库，界面显示“已保存在我的库中”）。
- 未修改主项目 `ChaogeUE5` 的 `Source/`、`Content/`、`Config/`、`.uproject`、`Tools/`；未启动、重开、关闭或操作任何 UnrealEditor 进程/窗口；未打开样例工程。
- 未修改系统或启动器全局设置（未改 VaultCache 位置、未改下载目录等）。
- 共享桌面存在其他会话/用户操作（桌面窗口、酷狗音乐、其他 UE 会话等），Epic 启动器窗口曾多次被移动/最小化；本轮未主动干扰其它会话。启动器窗口已恢复为原始最小化位置（正常位置 `(187,101)-(1733,938)`）。
- 为读取被遮挡窗口画面，临时编译过本地只读窗口捕获小工具与截图，均放在系统临时目录 `dark_ruins_*`，结束后已全部清理；不属于工程产物。

## 2. 实际尝试记录（官方 Launcher 界面）

### 2.1 入口与库状态

- 启动器左侧 **Fab** → **我的库**，搜索 `Dark Ruins`，结果仅 1 项：`Dark Ruins Megascans Sample` / `Quixel Megascans`。
- 条目右侧详情抽屉显示：
  - **已保存在我的库中**（绿色勾选）
  - 导出目标：`虚幻引擎`
  - 格式：`UE`（Unreal Engine）
  - 按钮：**创建项目**
  - 描述为完整示例工程，提示“高保真、体量大，首次加载可能较久”。
- 启动器本地 `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache\FabLibrary\listings_v1.db` 仍为 **6 张表全部 0 行**（最后修改 2026-12-21 13:08:19），即原生 Vault 数据库未同步出该条目下载元数据；可见的“我的库”来自内嵌 Fab 网页库。

### 2.2 两次“创建项目”尝试

通过条目“创建项目”图标打开官方原生对话框 **“选择工程名称和位置”**：

| 项目 | 实际填写/结果 |
|---|---|
| 名称 | `DarkRuinsSample` |
| 文件夹（最终工程目录） | `E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample` |
| 引擎版本 | `5.9`（下拉显示“为工程选择引擎版本 5.9”，未切换） |
| 预览路径 | `E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample/DarkRuinsSample.uproject` |
| 校验 | 无红字错误，“创建”按钮可用（黑色） |

- **第 1 次（约 00:22–00:23）**：目标目录当时不存在；点击“创建”后对话框关闭，启动器右下角出现“下载中… 0%”，约数秒后变为 **“下载失败”**。目标目录未生成；`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`、`Data\DownloadManager`、`Saved\Data\Staged` 均无该工程落盘/残留文件；未启动任何新 UnrealEditor 进程。
- **第 2 次（约 00:32–00:33）**：先预建空目录 `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample`（空目录，0 项），重新进入同一对话框并再次填写相同名称/路径，点击“创建”后仍出现 **“下载失败”**；目标目录保持 0 项，仍无任何落盘文件/残留；未启动任何新 UnrealEditor 进程。
- 两次失败时启动器主日志 `C:\Users\Administrator\AppData\Local\EpicGamesLauncher\Saved\Logs\EpicGamesLauncher.log` 均没有具体下载错误栈（仅有通用 EOS/WebView 记录）；界面 Toast 只显示“下载失败”，无“重试/详情”可读原因。

### 2.3 磁盘与进程观察

- 尝试前/期间：C 盘可用约 **21.55–21.69 GB**（后续约 21.68 GB），E 盘可用约 **359.38–359.93 GB**。
- 公开第三方页面（UnrealBox，非官方）标注该样例约 **25.2 GB**；官方 Fab 页面仅提示“Due to the high fidelity and size of the project…”，未给出具体大小。
- 尝试期间未新增 UnrealEditor 进程（仅存在其他会话已有的编辑器进程；本轮未触碰）。启动器本身未产生可归因的下载临时文件。

## 3. 初报判断（00:38；证据分级与复核见第 8 节）

1. **官方 Launcher 流程实际失败**：两次通过官方 Fab 库“创建项目”到目标路径均在 0% 报“下载失败”，无落盘、无部分文件、无详细错误（复核失败时段日志仍无错误码/堆栈，见 8.1）。
2. **“单独下载到 E 盘 / 磁盘充足”约束不满足或无法确认**：
   - Epic Launcher 的 Fab 资产/工程缓存 **VaultCache 默认位于 C 盘**：`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`（当前仅 FabLibrary 数据库，无下载内容）。复核实测设置页 `Fab Library Data Cache Directory` 就是该路径（见 8.1）。
   - C 盘可用约 21.7 GB（复核实测 20.99–22.12 GB），小于第三方标注的约 25.2 GB 工程体积；若启动器按默认先缓存/校验再落到目标目录，C 盘空间不足可导致 0% 失败（**此为推测**，日志中没有对应磁盘错误码）。
   - 官方支持文章/论坛确认 VaultCache 位置需在启动器设置中更改；更改属于修改启动器全局设置，并会在 `Stage/Fab` 之外产生写入，超出本轮“禁止改系统/只写 Stage/Fab 专属目录与文档”的边界，故未改。
   - 因此即使关闭空间因素，也无法保证“单独下载到 E 盘”。
3. **原生 Vault 元数据未同步**：`listings_v1.db` 全部 0 行；官方论坛同类问题（EMP-14840，后标记 Fixed）的建议流程是“在 UE 内 Fab 插件添加到库 → Epic Launcher 进入 Unreal Engine → Library 刷新 Fab 库，条目出现在 Vault 后再创建工程”。本机当前 UE 编辑器由其他会话占用/重启，不能打开、操作或新开编辑器；尝试点击左侧“虚幻引擎”仅导航到 `/ue/community`，未完成 Vault 刷新。**复核补充**：实测该老入口 `虚幻引擎 → 库 → Fab 库` 中搜索 `dark ruins` 为空、`bazaar` 可筛出结果，且列表无此条目（见 8.1）。
4. **共享桌面并发操作干扰**：其他会话/用户持续使用桌面，启动器窗口位置漂移/被最小化，无法进行更复杂的界面排查；本轮未采用私有接口、命令行下载或读取凭据等越界方式。

## 4. 未进行的阶段（因未获取文件）

- **未进行离线盘点/筛选**：未获取任何工程文件，无法对风化陡崖、碎石、地面资产做 `.uasset`/贴图/材质实例清点、多边形/贴图规格筛选、依赖（插件/引擎版本/内容包）分析或“可安全导入路径”验证。
- `Stage/Fab/DarkRuinsSample/` 为空目录（0 项）；`Stage/Fab/Content/` 仍仅 `.gitkeep`；未生成任何 `.uproject`/`.uasset`/下载文件。
- 未打开或导入任何样例资产，未改主项目。

## 5. 库内“官方单资产对应项”检查

数据来源（只读）：
- `Stage/Fab/fab_library_cached_assets.json`：由 Epic Launcher 本地目录缓存 `catcache.bin` 解码的 91 个 `type/asset` 条目（本轮再次只读解码 `catcache.bin`，476 项中 Quixel Megascans 仍为以下 10 项，无新增单资产）。
- 启动器“我的库”界面当前计数为 **94**（包含近期新增条目；可见行与搜索结果中未发现 Quixel 单资产风化陡崖/碎石/地面条目）。

库内 **Quixel Megascans** 条目（共 10 项，均为库内条目，**均未下载**）：

| 标题 | 卖家 | 性质/判断 |
|---|---|---|
| `Warehouse` | Quixel Megascans | 场景/资产包，非单资产陡崖/碎石/地面 |
| `Derelict Corridor Megascans Sample` | Quixel Megascans | 走廊示例工程 |
| `Medieval Banquet` | Quixel Megascans | 室内场景 |
| `Saloon Interior` | Quixel Megascans | 室内场景 |
| `Military Trench Megascans Sample` | Quixel Megascans | 战壕示例工程（可能含地面/土石，未下载未验证） |
| `Bazaar` | Quixel Megascans | 场景 |
| `Junkyard` | Quixel Megascans | 废品场示例（可能含碎石/杂物，未下载未验证） |
| `African Slate Quarry` | Quixel Megascans | **最接近的岩石/陡崖类包**；UE 5.4–5.9；59 meshes、4 surfaces、18 材质；含 FBX `low` 106,611,641 B / `mid` 483,589,858 B / `high` 1,711,404,204 B / `raw` 8,273,718,150 B（UE 格式大小未确认） |
| `European Hornbeam` | Quixel Megascans | 单棵角树，非地形/岩石 |
| `Medieval Village Megascans Sample` | Quixel Megascans | 村庄示例工程 |

**结论**：库内 **没有**官方 Quixel Megascans 单资产“风化陡崖 / 碎石 / 地面”对应项；上述 10 项均为示例工程、场景或特定包/单资产（角树），且都只是库内可见、未下载到本机（VaultCache/DownloadManager 无内容）。

库内可作部分替代/后续候选（非本轮目标，均未下载未验证）：
- `African Slate Quarry`（Quixel Megascans，库内，UE 5.4–5.9）：岩石/采石场包，最接近风化岩壁/石块来源，但体积大且不是单资产。
- `Junkyard` / `Military Trench Megascans Sample`（Quixel Megascans，库内）：可能含碎石/地面类网格，需下载后核实。
- `[FREE] Mountain Tops for Unreal Engine 5+`（Arghanion's Puzzlebox，库内，非 Quixel，UE 5.3–5.9）：14 个唯一网格、97,959 顶点、30 张贴图（1024²/4096²）、3 材质 + 13 材质函数、9 材质实例、自生成碰撞；是风化陡崖候选，但非官方 Quixel 单资产，且包体大小未确认。
- `Ancient Temple Ruins - Modular Environment`（Rasmus Bagner，库内，非 Quixel）：模块化遗迹环境，非官方 Quixel 单资产。

## 6. 后续解除阻塞的人工步骤（初报；复核更新见第 8 节。本轮均未执行）

> 复核更新（01:05）：老入口 Fab 库当前无该条目；启动器设置页提示“新版 Epic Games 启动器现已推出 / 立即升级”；修改 Vault 缓存位置与升级/重启启动器均需用户确认（见 8.2–8.3）。

1. **确保 C 盘有足够暂存空间**（建议 ≥ 约 30–35 GB 余量，容纳约 25.2 GB 工程及解压/缓存），或由用户在官方 Launcher 设置中自行把 VaultCache 改到空间充足的磁盘（属于用户自行改设置，本轮未改）。
2. 在官方 Launcher 的 **Unreal Engine → Library** 刷新 Fab 库（或重新打开官方 Fab 界面确认 `listings_v1.db` 出现该条目下载元数据）；如仍显示“下载失败”，检查启动器日志/网络后重试。
3. 在启动器中重新对 `Dark Ruins Megascans Sample` 点击 **创建项目**，名称 `DarkRuinsSample`，文件夹 `E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample`（当前保持空目录），引擎版本 5.9；确认目标路径预览为 `E:/Projects/ThreeBody/Stage/Fab/DarkRuinsSample/DarkRuinsSample.uproject`，并且不会自动启动编辑器后再创建。
4. 下载完成后只在 `Stage/Fab/DarkRuinsSample` 内做**离线只读盘点**：清点 Content 下风化陡崖、碎石、地面相关网格/材质/贴图、记录插件与引擎依赖，再评估可安全导入路径；不要直接打开样例或修改主项目。

## 7. 初轮写入清单（00:38）

| 路径 | 状态 |
|---|---|
| `docs/UE5/DARK_RUINS.md` | 新增（本报告） |
| `E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample\` | 预建空目录（0 项，保持为空供后续重试） |

- 其它仓库文件未改动；临时截图/捕获工具已清理。
- 启动器窗口已恢复为原始最小化状态；未启动/关闭/重启任何 UnrealEditor；未触碰其他会话的 UE 进程。

---

## 8. 第二轮复核记录（2026-12-22 00:42–01:05，本机时间，UTC+8）

本轮只读排查并交叉验证了官方 Launcher 老入口；未再次执行「Fab → 我的库 → 创建项目」，未下载或创建任何文件。

### 8.1 明确证据（实测/官方公开页面）

1. **老入口实测（不同于已失败的 Fab「我的库」）**
   - 路径：Epic Games Launcher（PID 916，版本 `20.3.13`）左侧 **虚幻引擎** → 顶部 **库** → 页面底部 **Fab 库**（日志路由 `/ue/library/`，区块标题“Fab 库”，副标题含“我的 Fab 库”链接，当前显示 `0.0 B`）。
   - 搜索验证：搜索框输入 `bazaar` 即时筛出 1 项 `Bazaar`（带“添加到工程”按钮），证明搜索有效；清空后输入 `dark ruins` 结果为空（无任何卡片/操作按钮）。向下滚动列表可见 `African Slate Quarry`、`Ancient Temple Ruins - Modul...`、`Bazaar`、`Advanced Village Pack` 等，但列表中**没有 Dark Ruins Megascans Sample**。
   - 结论：该「Fab 库」老入口当前不包含本条目，无法从该入口从已拥有库下载/创建，也不存在可点击的条目“创建/下载”按钮。
   - 启动器设置页顶部同时显示“**新版 Epic Games 启动器现已推出 / 立即升级**”提示（未点击升级）。

2. **Vault 缓存设置实际路径（只读查看，未修改）**
   - 启动器 **设置 → 下载与安装 → 转至下载设置** 打开官方“下载管理器（Download Settings，UI Build `v26.11.2-cd1d66a6`）”。
   - **Advanced → Fab Library Data Cache Directory** 当前显示：`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`；右侧 `Change` / `Reset` 未点击。
   - `Default Install Directory` 显示 `C:\Program Files\Epic Games\`（未改）。
   - 实查 `VaultCache` 目录仅有 `FabLibrary` 子目录（整目录 1 个文件、53,248 B，无任何工程/下载内容）；`C:\Users\Administrator\AppData\Local\EpicGamesLauncher\Saved\Data\Staged` 为空（0 项）。
   - 官方公开支持/文档：Epic 帮助《Troubleshooting the Epic Games Launcher》给出日志/缓存清理路径，官方 Epic Developer Community 的 Unreal Engine 安装文档列明 Launcher VaultCache 默认在 ProgramData；社区/教程一致指向默认 `C:\ProgramData\Epic\EpicGamesLauncher\VaultCache`，可在 Launcher 设置中的 “Edit Vault Cache Location / Fab Library Data Cache Directory” 修改。修改属于全局设置，本轮未操作。

3. **磁盘余量（实测）**
   - 任务开始 00:42:20：C 盘可用 **22.12 GB**、E 盘可用 **359.13 GB**；复核结束：C 盘可用 **20.99 GB**、E 盘可用 **359.11 GB**（共享桌面其他会话也在占用，数值有波动）。
   - 官方 Fab listing（`836ed2f8-e2d6-49be-98d3-59d104bd351e`）公开页面/预取 JSON 中没有项目文件大小字段，仅描述提示“high fidelity and size”；第三方 Unrealbox 标注约 **25.2 GB**（非官方口径），官方论坛有用户估“+20GB”，Quixel 官方人员仅表示“this size and complexity…50+ minutes to load”。**精确体量无官方公开数值**。
   - 即使按第三方 25.2 GB 估算，当前 C 盘 20.99–22.12 GB 也不足以确认“足够缓存 + 暂存/解压”，不满足本轮“确认 C 盘有足够缓存才做”的前提。
   - 官方 Fab 页面当前公开信息：免费（Free）、Included formats: Unreal Engine；页面兼容信息为 Unreal Engine 5.5–5.9、Windows、Complete project。

4. **错误详情核查（无错误码/堆栈）**
   - 主日志 `C:\Users\Administrator\AppData\Local\EpicGamesLauncher\Saved\Logs\EpicGamesLauncher.log`：两次失败对应本机时段（00:21:30–00:24:30、00:31:30–00:34:30；日志 UTC 16:21–16:24、16:31–16:34）逐行检查，只有 EOS 窗口焦点切换、WebView `replaceState`、一条 `Cooldown info wasn't found` 等 UI 事件，**没有 Download/Fab 错误码、失败堆栈或磁盘错误**。
   - `cef3.log` 仅有更早的 GPU passthrough 初始化错误和 00:12:57 的 `spdy_session ... invalid stream` 警告，不在失败时段。
   - Windows 应用事件日志最近 24 小时仅有更早（16:03 本机时间）的 `EpicGamesLauncher.exe 20.3.13.0 停止响应` 挂起记录，与 00:22/00:32 失败不重合；失败时段没有应用错误事件。
   - `C:\ProgramData\Epic\EpicGamesLauncher\Data\DownloadManager\DownloadState_594c79f4a40e4160b9814964243f6be3.json` 内容为 `[]`（2 B）；下载管理器“Recently Updated (3)”仅列出 3 个成功项（Unreal Engine 5.9 更新完成、Fab UE Plugin 5.9 安装完成、Quixel Bridge 5.9 安装完成），没有 Dark Ruins 任务或失败项。
   - 结论：两次失败并未留下可追踪的下载任务/缓存文件/错误码，界面 Toast“下载失败”之外无本地错误详情可读。

5. **网络复测（未能证实与失败有因果）**
   - `www.fab.com`、`media.fab.com`、`static.fab.com`、`launcher.store.epicgames.com` 的 TCP 443 可连；官方 Fab listing HEAD 返回 200。
   - 日志 host allow-list 内的 `egs-download-manager.store.on.epicgames.com` DNS 解析为 `18.244.60.29/20/32/34`。首次脚本测 TCP 443 两次超时（8 s）；随后逐 IP 复测 443 均在 0.39–0.45 s 连通；`curl` 访问 HTTPS `/` 收到 CloudFront `HTTP 403`（连接约 11.9 s、TLS 约 14.4 s；根路径返回 403 为边缘响应样式），HTTP `/` 返回 200（连接约 11.9 s）。
   - 本机 WinHTTP 为直连，未见 HTTP(S)_PROXY 环境变量；启动器设置中“使用代理服务器”未勾选。
   - 判断：没有稳定域名阻断证据；首连延迟偏高/抖动，但**是否影响 0% 失败未证实**。

### 8.2 推测（未证实，后续需验证）

- 失败更可能发生在 **Fab 网页「我的库」把“创建项目”交接到本地原生 Vault/旧版 Launcher 的同步环节**：网页侧显示“已保存在我的库中”，但旧版启动器的原生「Fab 库 / Vault」老入口没有该条目（`dark ruins` 搜索为空、`bazaar` 正常；初报记录 `VaultCache\FabLibrary\listings_v1.db` 6 张表 0 行），同时 `DownloadState=[]`、`Staged` 为空、无下载任务/文件/错误码，符合“任务根本未创建成功或元数据未下发即返回下载失败”。
- 启动器设置页有“新版 Epic Games 启动器现已推出 / 立即升级”提示。官方论坛同类问题（Dark Ruins 无法下载/未出现在 Vault；帖子 2258722、2285603；EMP-14840 后标记 Fixed）给出的官方绕过流程是：在 UE 的 Fab 插件中“Add to my library” → 启动器「虚幻引擎 → 库」刷新 Fab 库 → 条目出现在 Vault 后再创建工程。当前旧版启动器老入口仍无条目，**推测**升级官方启动器或完成 Vault 同步后可能恢复；升级/重启启动器、打开 UE 均超出本轮授权，未执行。
- 缓存盘空间是**独立确定的阻塞条件**：即使入口恢复，当前 C 盘 20.99–22.12 GB 低于第三方标注 25.2 GB，且 Vault 默认仍在 C 盘；若不先由用户调整缓存位置或释放空间，仍可能失败（是否为两次 0% 失败的直接原因未知）。

### 8.3 本轮未执行（边界与需用户决定项）

- 未再次在 Fab「我的库」点击“创建项目”，未触发新的下载/缓存写入，未重复同样失败步骤。
- 未点击设置页的 `Change` / `Reset`，未修改或移动 Vault 缓存路径/缓存文件，未删除任何内容，未改动任何全局设置。
- 未点击“立即升级”，未重启/关闭/重新打开 Epic Launcher；未启动、关闭或重启任何 UnrealEditor；未操作 UE MCP；未触碰主工程 `ChaogeUE5`（`Source/`、`Content/`、`Config/`、`Tools/`、`.uproject` 等）。
- 未购买、未签约、未选择新条款（条目已免费拥有）、未上传项目；未解码/使用凭据/令牌/Cookie，未查询 Vault 私有数据库内容，未调用私有接口。
- **需要用户选择的设置/决策**：
  1. 是否允许在官方 Launcher 设置中修改 `Fab Library Data Cache Directory`（如改到 E 盘）或先清理 C 盘腾出足够空间——属于全局设置/磁盘变更；
  2. 是否允许升级到“新版 Epic Games 启动器”并重启启动器（会中断当前会话/共享桌面，本轮禁止）；
  3. 是否可临时使用官方论坛绕过流程（需打开 UE 的 Fab 插件；当前编辑器被其他会话使用）；
  4. 是否允许开启启动器“启用调试日志”后重试（设置变更且产生日志）；或接受后续由用户人工刷新/重试。

### 8.4 窗口状态与写入/清理

- 复核开始时（00:42:20 实测）主窗为最大化：`ShowCmd=3`、实际矩形 `-8,-8–1928,1048`、普通矩形 `248,48–1688,948`，PID 916；结束时已恢复为同一最大化状态与普通矩形，页面恢复为 **虚幻引擎 → 新闻**；期间打开的“下载管理器”子窗已关闭，启动器进程未重启（仍 PID 916）；其他会话的 `UnrealEditor`（PID 29100）未触碰。复核期间曾临时将启动器置前以便点击界面，结束时启动器位于前台。
- 本轮仓库仅更新 `docs/UE5/DARK_RUINS.md`；`E:\Projects\ThreeBody\Stage\Fab\DarkRuinsSample` 保持空目录（0 项）；临时截图/探测目录已全部清理；主工程与 UE MCP 未触碰。
