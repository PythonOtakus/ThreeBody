# Fab 导入本地清单与真实结果

- 记录时间：2026-12-21 16:06（本机时间）
- 执行范围：仅 Fab 导入排查；未启动 UE、未编译、未改系统/全局设置、未付款、未领取新许可、未代接受条款、未读取凭据/令牌、未上传任何截图、未访问非官方素材站点。
- **结论：本次成功确认了库内候选条目与元数据，但成功下载/添加到工程的素材包为 0 个（`0 downloaded / 0 added`）。请不要把以下库内条目当作已下载。**

---

## 1. 本地盘点结果

| 位置 | 真实状态 |
|---|---|
| `%LOCALAPPDATA%\EpicGames\EpicGamesLauncher\VaultCache` | 不存在 |
| `%APPDATA%\Epic\UnrealEngineLauncher\VaultCache` | 不存在 |
| 实际官方 VaultCache：`C:\ProgramData\Epic\EpicGamesLauncher\VaultCache` | 仅 `FabLibrary\listings_v1.db`（53,248 B）；SQLite 表 `local_listing` / `listing_acquisition` / `download_meta` / `tag` / `format` / `catalog` **全部 0 行**。没有任何已下载的 Fab 素材。 |
| `C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests` | 只有 3 个 `.item`：`Unreal Engine`（UE 5.9，33,222,490,173 B，`E:\DevTools\UE_5.9`）、`Quixel Bridge`（252,773,714 B，引擎插件）、`Fab UE Plugin`（186,263,065 B，引擎插件）。全部 `bIsFab=false`，没有素材包。 |
| `ChaogeUE5\Content` | 仅 `Data\chaoge-terrain.bin`（527,364 B）、`Data\chaoge-world.json`（1,908,435 B）与空的 `Collections`、`Developers\Administrator\Collections`。没有 `.uasset`（整个工程除数据文件/截图/脚本外无 `.uasset` 素材）。 |
| `ChaogeUE5\Stage`（导入前） | 只有 Fire / Hero / Land / UI 的源码补丁目录，没有任何 Fab 素材；`Stage\Fab` 原不存在。 |
| 项目 `assets\` | 项目自有 three.js 相关图片/脚本（非 Fab 素材，未计入导入）。 |
| `C:\Users\Administrator\AppData\Local\FabPlugins\settings_v1.json` | 只有 Fab 插件本地设置（socketExport / diskExport 等），无已下载资产。 |
| `C:\ProgramData\Epic\EpicGamesLauncher\Data\Catalog\catcache.bin` | 875,428 B，2026-12-21 15:37 更新。Base64 编码的目录 JSON，解码后 476 项，其中 **91 项 `type/asset`**（见 `fab_library_cached_assets.json`）。这是 Epic 启动器本地目录缓存（含 `entitlementName`），**只是目录缓存，不是下载文件**。 |

---

## 2. 库内可见候选（本地目录缓存 + Epic 官方公开接口确认）

> 兼容版本、技术规格来自 `https://www.fab.com/i/listings/search` 返回的 `assetFormats[].technicalSpecs`（官方公开接口，未带入任何登录凭据）。
> **资源大小的限制**：官方公开接口对多数 UE 文件不返回大小（`/i/listings/{uid}/asset-formats` 中 UE 格式 `fileSize: null`，搜索接口 `fileSizesRange: null`）；只有个别包/FBX 可见。因此下表“大小”如实标注“未确认（需已登录启动器界面查看）”。

### 2.1 首选（各一个，均为库内已列出的 0 价条目，兼容 UE 5.9）

| 用途 | 确切包名 | 卖家 | Fab Listing UID | 兼容 UE 版本 | 关键规格 / 标签 | 大小 |
|---|---|---|---|---|---|---|
| 写实风化岩壁/石块 | **`[FREE] Mountain Tops for Unreal Engine 5+`** | Arghanion's Puzzlebox | `8cdfadfb-5fa6-4b4e-99db-1a02b01295c2` | **UE 5.3 – 5.9**（`5.3 - 5.9` 文件） | 类别 `environments/mountain`；标签 `Icelandic, Rock, Iceland, Mountain, Environment, Nature, Cliff`；14 个 Unique Meshes、97,959 顶点、30 张贴图（1024²/4096²）、3 材质 + 13 材质函数、9 材质实例、自生成碰撞；描述注明 8K 贴图、Nanite/Lumen、Lumen/Nanite 建议 UE 5.5+ | 公开接口为 `null`，**未确认**（需登录启动器条目查看） |
| Niagara 火焰/烟尘 | **`Perfect Fire VFX`** | Vefects | `d2136c01-8d35-403f-a637-146e8173bdb3` | **UE 4.27 – 5.9** | 类别 `fire-explosions`；标签 `Niagara, Fire, Effect, Visual`；15 个 Unique Effects、**15 个 Niagara Systems、6 个 Niagara Emitters**（CPU）；含 Fire Big/Medium/Small（+ Smoke 变体）与 Fire Floor 01/02；17 张贴图、2 材质、10 材质实例 | 公开接口为 `null`，**未确认**（需登录启动器条目查看） |
| 行旅角色（首选候选） | **`Game Animation Sample`** | Epic Games | `880e319a-a59e-4ed2-b268-b32dac7fa016` | **UE 5.4 – 5.9**（有 `GameAnimationSample_5.4` … `GameAnimationSample_5.9` 共 6 个文件） | 类别 `tools/unreal-engine`；标签 `Animation, Sample, Template, Education`；Epic 官方第三人称角色/动画示例，含可移动角色与动画（公开技术详情仅文档链接） | 公开接口为 `null`，**未确认**；预计为大型示例包 |

### 2.2 备选与不兼容项（同样来自 91 项库目录缓存）

| 包名 | 卖家 | 兼容 UE 版本 | 说明 / 大小 |
|---|---|---|---|
| `African Slate Quarry` | Quixel Megascans | UE 5.4 – 5.9 | 59 meshes、4 surfaces、18 材质；含 FBX：`..._low.zip` 106,611,641 B、`..._mid.zip` 483,589,858 B、`..._high.zip` 1,711,404,204 B、`..._raw.zip` 8,273,718,150 B；UE 格式大小未确认。岩石/悬崖主题但整体采石场体积偏大。 |
| `Namaqualand Environment and Asset Pack` | Poly Haven | **仅 UE 5.4**（与 5.9 不匹配，仅备查） | CC-BY；89 meshes（含 rock 扫描）、202 贴图、4K/8K，写实自然干旱地貌。 |
| `Smuggler's Cove Asset Pack` | Poly Haven | UE 5.0、5.5（无 5.9） | CC-BY；104 meshes，含 Rock Scans（Nanite），需注意版本。 |
| `Midgardr FREE` | Midgard Geographical Society | UE 5.3 – 5.9 | 18 meshes、约 100 万顶点、62 贴图；**公开大小 2,617,545,907 B（≈2.44 GiB）**，体积太大不作首选。 |
| `Landscape Mountains` | Epic Games | UE 4.4 – 4.24 | 不兼容 UE 5.9（仅备查）。 |
| `Open World Demo Collection` | Epic Games | UE 4.7 – 5.2 | 不兼容 UE 5.9；含 21 Rocks、42 meshes、138 贴图。 |
| `Free Animations Pack` | SoerGame | UE 5.3 – 5.9 | 仅 10 个动画（Epic Skeleton，Root Motion/In-place），**不含角色模型**，不能单独作为角色。 |
| `Sci-Fi Warrior` | RAISOR 4096 | UE 4.16 – 5.2 | **不兼容 UE 5.9**；1 个角色（LOD0 34,959 顶点）、13 贴图 4096²，无动画。 |
| `Bullet Interactive Smoke` | Theos | 仅 UE 5.3 – 5.4 | 不兼容 UE 5.9；蓝图烟雾交互系统（1 效果、2 蓝图）。 |
| `Paragon: Greystone / Wukong / Morigesh / Sevarog / Sparrow / Murdock` | Epic Games | 未逐个确认 | 库内有 6 个 Paragon 角色，属于 MOBA 英雄而非行旅角色，未作为首选。 |

- 91 项库目录缓存资产的完整清单见同目录 `fab_library_cached_assets.json`。
- 原始缓存解码与官方接口 JSON 保存在临时目录 `C:\Users\Administrator\AppData\Local\Temp\opencode\fab\`（仅本地，不属于工程产物）。

---

## 3. 为什么本次未能实际添加/下载（具体原因）

1. **其他会话的 computer-use 持续接管桌面，Epic 窗口无法稳定显示与交互**
   - 桌面出现 `ChatGPT 正在使用你的电脑. 按 Esc 取消` 浮层，`codex-computer-use-swift.exe`（PID 13984）与 Codex/ChatGPT 进程持续在前台活动。
   - 初次检查时 Epic 启动器（PID 22880，窗口 23268394）被隐藏/最小化；通过 Win32 `ShowWindowAsync`、`SetWindowPos(HWND_TOPMOST)`、最小化→恢复、`RedrawWindow` 等恢复后，抓屏仍得到 ChatGPT/Codex 或 Cursor 的界面（本机 OCR 逐帧确认），而不是 Epic 界面。
   - `PrintWindow` 对 Slate/GPU 窗口返回纯黑；DWM Thumbnail 对本机窗口返回纯黑；UI Automation 控件树为空（Slate 未启用无障碍树）。
   - 16:03:05 启动器日志记录 `Application is being minimized`，随后 EpicGamesLauncher 进程被关闭退出（非本会话终止）。
   - 16:03:49 重新启动官方启动器（当前 PID 10884，新窗口 2102266 一度最大化到 `(-8,-8)-(1928,1048)` 且为前台），但随后 `SetWindowPos` 返回失败（错误 1400），抓屏仍被切回 Cursor 的 C++ 编辑器界面，无法读取 Fab 库页面或点击“添加到工程”。
2. **本地没有任何已下载的 Fab 素材可作为“添加到工程”的来源**：`FabLibrary\listings_v1.db` 全表 0 行，VaultCache 无素材目录；必须先由已登录启动器界面发起下载。
3. **UI 不可用导致无法确认资源大小**：公开接口对首选 UE 格式返回 `fileSize: null` / `fileSizesRange: null`，因此首选三包的实际下载体积未确认；需在已登录启动器的条目中查看。
4. 因未发起任何下载/添加，未产生覆盖风险：未改动 `ChaogeUE5` 的 `Config`、`Source`、`Content`、插件或引擎目录；仅新增 `Stage\Fab\` 下的文件。

---

## 4. 当前步骤（供用户/主会话手动完成，单次仅一个）

> 先决条件：让占用桌面的其他 computer-use 会话停止操作（或等其结束），保证 Epic 启动器窗口可正常显示。

**第一步（岩石包，唯一一次下载/添加）：**
1. 打开已登录的 **Epic Games 启动器** → **虚幻引擎 → 库 → Fab 库 / 我的 Fab 库**。
2. 找到条目 **`[FREE] Mountain Tops for Unreal Engine 5+`**（Arghanion's Puzzlebox，Listing `8cdfadfb-5fa6-4b4e-99db-1a02b01295c2`）；核对兼容版本 **UE 5.9 / 文件 `5.3 - 5.9`**，并在条目界面记下实际文件大小。
3. 点击 **添加到工程（Add to Project）**；目标工程选择本目录新建的无代码暂存工程：
   `E:\Projects\ThreeBody\ChaogeUE5\Stage\Fab\FabStaging.uproject`
   （若下拉列表未出现，点击浏览/选择该 `.uproject`；该工程 `EngineAssociation` 为 `5.9`，`Content\` 已建好且为空，无代码、无模块，不会触发编译。）
4. 确认后等待官方下载/导入完成（**仅此一个包**）。在 `Stage\Fab\Content\` 下核对新出现的资产目录与文件。
5. 回到本清单登记实际大小与导入结果。

**第二步（火焰/烟尘，另起一次，仅一个）：**
- 在 Fab 库选择 **`Perfect Fire VFX`**（Vefects，`d2136c01-8d35-403f-a637-146e8173bdb3`，UE 4.27–5.9，Niagara Systems 15 / Emitters 6），同样用“添加到工程”选择 `FabStaging.uproject`。

**第三步（行旅角色候选，另起一次，仅一个）：**
- 在 Fab 库选择 **`Game Animation Sample`**（Epic Games，`880e319a-a59e-4ed2-b268-b32dac7fa016`，UE 5.4–5.9），确认其 UE 5.9 文件后添加到 `FabStaging.uproject`；若实际体积不可接受，可在已登录库界面改选其他合适角色包（见 2.2 中不兼容/仅动画的注意事项）。

---

## 5. 本目录产物

| 文件 | 说明 |
|---|---|
| `FAB_IMPORT_MANIFEST.md` | 本清单 |
| `FabStaging.uproject` | 无代码内容工程（`EngineAssociation: 5.9`，无 Modules、`Plugins: []`），作为官方“添加到工程”的暂存目标；当前 `Content\` 为空 |
| `Content\.gitkeep` | 空内容目录占位说明 |
| `fab_library_cached_assets.json` | 从 Epic 启动器 `catcache.bin` 解码出的 91 个 `type/asset` 库条目（标题、卖家、Fab Listing UID、缓存 Item ID） |

### 合规声明
- 未上传任何桌面截图（截图与 OCR 全部在本机临时目录处理）。
- 未读取 Cookies / 登录令牌 / 凭据 / 密码文件；未读取浏览器历史与 Cookie 数据库。
- 未联网到非官方素材站点；仅访问 Epic 官方 `www.fab.com` 公开接口（无凭据）。
- 未付款、未点击购买、未领取任何需要新许可的内容、未代接受任何条款。
- 未修改系统或全局设置、未写入注册表；未启动 Unreal Editor 或任何编译任务；未中断其他会话的进程。
