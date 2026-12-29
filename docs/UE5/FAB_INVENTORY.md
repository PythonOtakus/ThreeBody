# Fab 本地盘点与 A–B 优先级（91 条全量离线复核）

> 复核时间：2026-12-21 23:01（本机时间）
> 主输入：`Stage/Fab/fab_library_cached_assets.json`（18,725 B，mtime `2026-12-21 16:05:58`，SHA-256 前 16 位 `b32c99f1248e550f`）
> 完整性：声明 `count=91`，实际 `assets=91`；Listing UID 与标题均 91 个唯一值，无重复。
> 约束：仅离线只读核对；未联网、未打开 UE、未触发弹窗、未下载、未付费、未上传、未改其它文件。未读取凭据、私有数据库或个人内容；VaultCache 仅作只读表计数，不读取原始行。
> 口径说明：`catcache.bin` 当前 mtime 为 `22:46:11`（875,428 B），晚于 JSON 快照解码时间；本轮未重新解码，91 条以指定 JSON 快照为准。

## 1. 结论先行

- **91 条全部为“仅缓存 / 未下载”**；具备本地已下载、已安装或已放入工程实据的条目为 **0 条**。目录缓存条目不等于拥有、已授权或可离线使用。
- 本地没有与这 91 条对应的实际资源文件：VaultCache 六表全 0 行、无素材目录；已安装清单仅 3 个非 Fab 应用；工程、暂存区与已检查的下载目录均无对应场景包。
- A–B 目前真正可用的是**非 Fab 的既有本地资产**：`Stage/World/Surface` 的 6 张 Poly Haven CC0 2K 贴图及已导入的 6 贴图/2 材质、`Content/Chaoge/Fire` 2 个材质、引擎内置 `BasicShapes`。它们不来自这 91 条，也不计作 Fab 已下载包。
- 优先级计数：**P0 2 条、P1 2 条、P2 8 条、P3 79 条**。离线不能确认价格、授权、当前 UE 5.9 兼容性、实际体积与当前是否仍可下载；旧文档中的兼容/规格仅作线索，需在官方界面人工复核。

## 2. 本地实时证据

| 核查对象 | 实时结果 | 对 91 条的判定 |
|---|---|---|
| `Stage/Fab/fab_library_cached_assets.json` | 18,725 B；91 条、91 唯一 UID/标题；来源为 Launcher 目录缓存 | 仅名单，不是下载或拥有证明 |
| `Stage/Fab/Content/` | 仅 `.gitkeep`；`FabStaging.uproject` 为 5.9 无代码暂存工程，资产 0 | 无落盘/导入包 |
| `LauncherInstalled.dat` | `UE_5.9`、`QuixelBridge_5.9`、`FabPlugin_5.9` 共 3 项，安装位置均指向 `E:\DevTools\UE_5.9` | 无 Fab 素材包 |
| `Data/Manifests/*.item` | 仅上述 3 项，`bIsFab=False`；`Pending/` 为空 | 无 91 条对应安装清单 |
| 官方 VaultCache | 仅 `FabLibrary/listings_v1.db`（53,248 B，mtime `13:08:19`）；`catalog / download_meta / format / listing_acquisition / local_listing / tag` 全为 0 行；无任何素材目录 | 无下载/获取记录实据 |
| 其他 VaultCache / Quixel 库 | 两个标准备用 VaultCache 不存在；常见 Megascans Library、Quixel、Bridge 素材目录均不存在；`AppData\Local\FabPlugins` 仅有 7,443 B `settings_v1.json`（仅列元数据，未打开） | 无旁路素材库 |
| 工程 `Content/` | 261 个 `.uasset`、0 个 `.umap`、661,193,908 B：Cast 251、Surface 7、SurfaceNext 1、Fire 2；无 91 条标题/UID 对应文件 | 无 91 条落入工程 |
| 下载类目录 | `C:\Users\Administrator\Downloads` 仅非场景软件安装/渲染压缩包；`E:\Downloads`、`E:\360Downloads`、`E:\BaiduNetdiskDownload`、`E:\QLDownload`、`E:\qycache`、`D:\HRAppStoreDownload` 未发现 `.uasset/.umap/.fbx/.obj/.glb/.gltf/.usd/.blend` 等场景资产 | 无已下载场景包 |
| 已安装引擎 | `E:\DevTools\UE_5.9\Engine\Content\BasicShapes` 有 9 个内置资产（含 Cube/Sphere/Cylinder/Plane/基本材质等） | 引擎内置，非 91 条 Fab 包 |

## 3. 已下载包清单

### 3.1 91 条中的已下载/已拥有：0 条

| 状态 | 数量 | 判定标准 |
|---|---:|---|
| 已下载/已拥有实据 | **0** | 需有 VaultCache 获取/下载记录、安装清单、工程内资产或下载目录实际文件；本轮均无 |
| 仅缓存（未下载） | **91** | 仅出现在目录缓存 JSON 或旧文档文字中，无实际内容文件 |

### 3.2 A–B 当前真正可用的本地资源（均非 91 条 Fab 包）

| 本地资源 | 实据 | A–B 用途与边界 |
|---|---|---|
| `Stage/World/Surface/Textures/` 6 张 2K JPG | 共 20,594,628 B；来源 Poly Haven CC0：`rock_boulder_dry`、`sandy_gravel_02` 的 D/N/R；已导入 `Content/Chaoge/Surface/Textures/T_Chaoge_Rock_{D,N,R}` 与 `T_Chaoge_Gravel_{D,N,R}`，连同 `M_ChaogeTerrain_PBR` 共 7 个资产 | 已落地岩石/砾石 PBR；可直接作岩组与地表回退材质，不新增贴图 |
| `Content/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Blend.uasset` | 1 个已导入材质 | 现有运行时地表混合材质，保持现状 |
| `Content/Chaoge/Fire/M_ChaogeFlame.uasset`、`M_ChaogeSmoke.uasset` | 2 个已落地材质 | 现有运行时火焰/烟尘已使用；是 `Perfect Fire VFX` 缺失时的现状回退，不是 Niagara 成品 |
| 引擎 `BasicShapes` | `Cube`、`Sphere`、`Cylinder` 等 9 个内置资产 | `Mountain Tops` 缺失时的岩组回退几何体，配现有 PBR 材质 |
| 项目 Cast / Stage Wardrobe | `Content/Chaoge/Cast` 251 个角色资产；`Stage/Characters/Wardrobe` 为角色服饰贴图与 GLB | 角色方向资产，不解决 A–B 场景的岩组、火焰、氛围缺口 |

## 4. 未下载候选与优先级（A–B）

- **P0**：直接补齐 A–B 核心缺口（岩组 / 营火），优先在官方界面核验兼容、体积、许可后再人工获取。
- **P1**：强相关备选，可补大气或山体，但有替换成本、预算或体积风险。
- **P2**：局部可借用的自然/地表/洞穴包；仅在 P0/P1 不满足或只需个别素材时考虑。
- **P3**：不优先或排除（题材不符、角色/工具/音频/城市室内，或旧记录显示版本不兼容）。

| 优先级 | 条目 | 角色与 A–B 判断 | 获取前须核实 |
|---|---|---|---|
| P0 | #84 `[FREE] Mountain Tops for Unreal Engine 5+`（Arghanion's Puzzlebox） | 直接对应 A–B 四处岩组的山岩/崖石网格 | 旧文档对网格/顶点/贴图规格记载互相冲突（14/32 meshes 等），并称 UE 5.3–5.9；需核实际网格数、单网格面数、贴图体积与许可；4GB 显存下仅取少量轻网格并优先复用现有 PBR MID |
| P0 | #78 `Perfect Fire VFX`（Vefects） | 直接对应 B 营火火焰/烟尘/火星与 22 处火源升级 | 旧记录称 UE 4.27–5.9、15 Niagara Systems / 6 CPU Emitters，体积未知；只应取 1–2 个营火/中火焰系统，不作整包加载 |
| P1 | #2 `Realistic Atmosphere`（Robert Khalikov） | 大气/天空/雾效可能同时改善 A 灰白曙光与 B 枯树火场暮色 | 兼容版本、体积、与现有运行时天空/雾是否冲突、低配开销均未核实 |
| P1 | #62 `Midgardr FREE`（Midgard Geographical Society） | 自然山体/岩石环境，主题强相关，可作 Mountain Tops 的后备来源 | 旧记录称 UE 5.3–5.9，但约 2.44 GiB、18 meshes / 约百万顶点 / 62 贴图，明显偏重；须先核单网格面数与显存，低配默认不整包导入 |
| P2 | #76 `African Slate Quarry`（Quixel Megascans） | 采石场板岩/岩块可局部借作近景岩组 | 旧记录称 UE 5.4–5.9；FBX 各档合计约 10.5 GB，UE 格式大小未知，整体过重；只考虑少量岩块/材质 |
| P2 | #8 `Valley of the Ancient`（Epic Games） | 自然峡谷/遗迹环境，可能可借远景岩壁与氛围 | 版本、体积、内容构成均未核实；大型示例，先确认是否值得为少量岩石引入 |
| P2 | #48 `Soul: Cave`（Epic Games） | 洞穴岩体与岩石材质可借作崖壁/岩石补充 | 兼容与体积未核实；整体偏暗、偏洞穴，只宜局部取材 |
| P2 | #32 `20 Heightmaps 4K and Auto-landscape materials`（Kins'Art） | 地形高度/远景山形与自动地表材质参考 | 4K 贴图占显存；当前 A–B 地形由 C++ 运行时生成，不能直接当现成地形替换 |
| P2 | #25 `Landscape Material \| MW Landscape Auto Material`（MAWI United） | 备用地表材质/远景衔接 | 当前已有 `M_ChaogeTerrain_PBR` 与 `M_ChaogeTerrain_Blend`，替换成本高；兼容与性能未核实 |
| P2 | #55 `Procedural Nature Seasons Pack`（PurePolygons） | 自然植被/季节资产包，可能提供枯枝或地表细节 | 标题并非枯树专用，是否偏绿/含无关内容、兼容与体积未知 |
| P2 | #10 `Light Foliage`（MYTHRA TECH） | 稀疏植被可少量补充 A–B 路旁地被 | B 为枯树火场、A 为灰白荒原，需先确认色调与密度，避免变成绿洲 |
| P2 | #18 `Northwood`（Unreal Online Learning） | 学习型环境场景，可能含可借用的自然/雪地静态网格 | 内容、许可、版本与体积未核实；仅作低优先备选 |

**P3 概览（79 条）**：自然关联弱或完全无关的室内、城市、建筑、载具、角色、动画、工具、插件、音频等；其中旧记录提示版本不匹配的条目为 #20（UE 4.7–5.2）、#33（仅 UE 5.4）、#65（仅 UE 5.3–5.4）、#73（UE 4.16–5.2）、#74（UE 4.4–4.24）、#86（UE 5.0/5.5，无 5.9）。逐条理由见下表。

## 5. 全部 91 条逐项清单

> 状态列“仅缓存”均表示：仅见目录缓存，无本地已下载/已安装/已入项文件实据。优先级只针对 A–B 场景素材，不代表其它玩法方向无价值。

| # | 标题 | 开发者 | Listing UID | 状态 | 优先级 | A–B 判断 |
|---:|---|---|---|---|---|---|
| 1 | Sci-Fi Shelter | STONEMOCAP STUDIO | `225ca09c-ed8d-4cc8-a4c5-94b1e86eaba3` | 仅缓存 | P3 | 科幻掩体，与荒原岩组/营火无直接关系 |
| 2 | Realistic Atmosphere | Robert Khalikov | `318bf364-ad54-4c61-b6d6-61b45594ca53` | 仅缓存 | P1 | 大气/天空可服务于 A 曙光与 B 火场氛围 |
| 3 | Modular Building Set | PurePolygons | `474a0598-ed86-40b6-baa1-c801d96ef4ab` | 仅缓存 | P3 | 模块化建筑，非 A–B 自然场景 |
| 4 | Build a Detective's Office Game Environment | Unreal Online Learning | `84edea1c-dd81-4738-b99f-65ab80c1a999` | 仅缓存 | P3 | 办公室室内教学场景，不符 |
| 5 | Warehouse | Quixel Megascans | `a3149fab-3906-4043-b6ee-3937b752a06c` | 仅缓存 | P3 | 仓库内景，不符 |
| 6 | Sci Fi Space Station Interior | YaMaKundra | `08520744-5abc-435c-8a47-f9cfa54658fe` | 仅缓存 | P3 | 空间站内景，不符 |
| 7 | Paragon: Sevarog | Epic Games | `a4882b5e-cfad-4830-a3dd-46a6c31a79b2` | 仅缓存 | P3 | MOBA 角色，非场景素材 |
| 8 | Valley of the Ancient | Epic Games | `0c19880e-21bd-42ba-8287-1caccc3951b1` | 仅缓存 | P2 | 自然峡谷/遗迹环境，可考察远景岩壁与氛围 |
| 9 | Paragon: Wukong | Epic Games | `27054d0c-c26e-4fe3-b6f9-fa778dfcb8b6` | 仅缓存 | P3 | 角色，非场景素材 |
| 10 | Light Foliage | MYTHRA TECH | `30e6c98c-6634-4b7e-b142-2c3cdfde6e1e` | 仅缓存 | P2 | 稀疏植被或可少量补地表，需防偏绿 |
| 11 | Paragon: Morigesh | Epic Games | `29e67175-fa08-448f-822b-37f411530749` | 仅缓存 | P3 | 角色，非场景素材 |
| 12 | Car Dealer | MeikWModels | `06ac3ca0-175f-4331-b232-62ad1011b24e` | 仅缓存 | P3 | 汽车展厅场景，不符 |
| 13 | Simple Multiplayer Survival Kit V1 | Dreamrise Studios | `1c9bd220-6055-4f40-bf7e-adb7dd8e393b` | 仅缓存 | P3 | 联机生存系统模板，非 A–B 美术素材 |
| 14 | Assetsville Town | Assetsville | `fd558d8c-bd7e-461f-8449-a7cc9c277078` | 仅缓存 | P3 | 城镇建筑，不符 |
| 15 | First-Person Movement Template V1 | Treety | `d07bce92-5407-430f-b615-bcaf6a885b41` | 仅缓存 | P3 | 第一人称移动模板，非场景 |
| 16 | KCISA -HWASEONG HAENGGUNG - Korean Traditional Palace | kcisa | `079b55e2-a4da-447e-92a6-b2027d4ccbe1` | 仅缓存 | P3 | 朝鲜传统宫殿建筑，不符 |
| 17 | Downtown West Modular Pack | PurePolygons | `0faf8b5d-7a5f-4fee-a297-7a8efaba8896` | 仅缓存 | P3 | 城市街区模块，不符 |
| 18 | Northwood | Unreal Online Learning | `22e8ec4f-c906-46db-a9a8-85b16c651bc3` | 仅缓存 | P2 | 学习环境，或有自然/雪地网格可借，待核实 |
| 19 | Derelict Corridor Megascans Sample | Quixel Megascans | `d825ff9c-77da-45a4-9619-c989e6dfdda6` | 仅缓存 | P3 | 废弃走廊内景，不符 |
| 20 | Open World Demo Collection | Epic Games | `3262ab8f-f64a-4124-8efd-82cb19df6249` | 仅缓存 | P3 | 旧记录 UE 4.7–5.2 不兼容 5.9；虽含自然资产仅备查 |
| 21 | Utopian City | GeorgeShachnev | `1e9f098e-5157-4cbf-b8a0-803eda37474b` | 仅缓存 | P3 | 城市环境，不符 |
| 22 | Material Tiling Automater | KomodoBit Games | `9159757b-5a7f-44fb-9cb1-90f9758442be` | 仅缓存 | P3 | 材质平铺工具，非 A–B 内容包 |
| 23 | Free Animations Pack | SoerGame | `9e93d929-36e8-45f9-b925-325db1b9385d` | 仅缓存 | P3 | 旧记录仅 10 个动画、无角色/场景，不解决 A–B |
| 24 | Sci-Fi Corridor - Low Poly Environment | PolyArt3D | `2b0e86b8-e287-4c65-b9c4-e43865e2f2c7` | 仅缓存 | P3 | 低模科幻走廊，不符 |
| 25 | Landscape Material \| MW Landscape Auto Material | MAWI United | `6602874e-ef24-48c9-9055-a7ac07384696` | 仅缓存 | P2 | 地表材质备选，但替换现有运行时材质成本高 |
| 26 | Medieval Banquet | Quixel Megascans | `d422ac6c-ce50-4273-8d4a-2ac594a3a2b2` | 仅缓存 | P3 | 宴席内景，不符 |
| 27 | SCI FI: MEGASPIKAN | PROTOFACTOR INC | `a4e97f05-2d19-4f2a-b839-40e5af3c0bc7` | 仅缓存 | P3 | 科幻环境/资产，与荒原火场不符 |
| 28 | Modular Ship Interior Environment | andi475 | `3209f936-17d5-4e7a-86fa-31f5adb0401f` | 仅缓存 | P3 | 飞船内景，不符 |
| 29 | ICVFX Production Test | Epic Games | `17ce3d9c-0843-48ff-96d6-3f49a7163dbd` | 仅缓存 | P3 | 虚拟制片测试场景，不符 |
| 30 | Ultimate C++ Smooth Camera Zoom | Sumo Studio | `12d16da0-a900-49c5-8dd6-983d45f1f1df` | 仅缓存 | P3 | 相机代码插件，非场景素材 |
| 31 | MetaHuman Plugin | Epic Games | `055a6486-ad17-4590-aa1e-261d47f7f041` | 仅缓存 | P3 | 角色插件；工程已有 MetaHuman 管线，A–B 场景不需要 |
| 32 | 20 Heightmaps 4K and Auto-landscape materials | Kins'Art | `2b1c66b2-1f60-4a14-b1da-af08daa72177` | 仅缓存 | P2 | 高度图/地表材质可参考，4K 开销且非直接替换 |
| 33 | Namaqualand Environment and Asset Pack | Poly Haven | `295ed897-fe78-4711-a583-d9b80fde554a` | 仅缓存 | P3 | 旧记录仅 UE 5.4，与 5.9 不匹配；虽含岩地仅备查 |
| 34 | Dynamic City Creator Sample | DynamicCityCreatorSample | `cfea5a68-2931-40a5-a578-82261247e664` | 仅缓存 | P3 | 城市生成示例，不符 |
| 35 | Electric Dreams Env | Epic Games | `d79688f5-29be-4fb2-a650-2d4a813f5306` | 仅缓存 | P3 | 赛博城市环境，不符 |
| 36 | Saloon Interior | Quixel Megascans | `57991a62-f98f-4c6a-9b94-a74ec12f242e` | 仅缓存 | P3 | 酒馆内景，不符 |
| 37 | Free Furniture Pack | Next Level 3D | `baece383-bc75-4de8-971d-25110a169a36` | 仅缓存 | P3 | 家具，不符 |
| 38 | Paragon: Sparrow | Epic Games | `7d76ddf0-d9ce-4d00-939e-d72793534d01` | 仅缓存 | P3 | 角色，非场景素材 |
| 39 | Multiplayer FPS Plugin | vster | `708e1500-4218-4c99-ab20-ab241e163edf` | 仅缓存 | P3 | 联机 FPS 插件，非场景 |
| 40 | Modular Old Power Plant - 65 Assets | Nimikko | `006c8ac4-81fa-4835-819c-b080f37e14ef` | 仅缓存 | P3 | 旧发电厂工业建筑，不符 |
| 41 | Metro Maintenance Station Pack | Nimikko | `5d13e67d-dabc-4809-a731-f5c1cab099fb` | 仅缓存 | P3 | 地铁维护站，不符 |
| 42 | Cesium for Unreal | Cesium | `76c295fe-0dc6-4fd6-8319-e9833be427cd` | 仅缓存 | P3 | 地理数据插件，不解决 A–B 近景素材 |
| 43 | Military Trench Megascans Sample | Quixel Megascans | `f18c343f-b771-47b0-a02a-129771fd9804` | 仅缓存 | P3 | 战壕主题，与 A–B 荒原岩组/营火关联弱 |
| 44 | FPS Weapon Bundle | Deadghost Interactive | `8aeb9c48-b404-4dcd-9e56-1d0ecedba7f5` | 仅缓存 | P3 | 武器，非场景素材 |
| 45 | Modular Sci-Fi village | A.R.M.S - Studio 5 | `19a89859-a7aa-4b53-a62c-a1d95c3b6e3b` | 仅缓存 | P3 | 科幻村落，不符 |
| 46 | Vehicle Game | Epic Games | `a232054e-8204-488e-b278-ece2c40d831f` | 仅缓存 | P3 | 载具游戏模板，不符 |
| 47 | Soul: City | Epic Games | `dd77fee6-0ad2-41ce-b32c-09300c24c9f3` | 仅缓存 | P3 | 城市环境，不符 |
| 48 | Soul: Cave | Epic Games | `75f42402-40bb-4a1b-b557-18e2c9604273` | 仅缓存 | P2 | 洞穴岩体/岩石材质可借作崖壁补充，需核兼容与体积 |
| 49 | Mission to Minerva | KitBash3D | `1b2deaf4-ab44-4857-a8c9-35b34546c408` | 仅缓存 | P3 | 科幻城市建筑套件，不符 |
| 50 | City of Brass: Environments | UppercutGames | `8224e77b-a274-4426-b073-977f47224ed8` | 仅缓存 | P3 | 古城环境，非荒原营火 |
| 51 | City Subway Train Modular | Dekogon Studios | `39abdcd9-baa1-49a0-bb9b-90808d483bca` | 仅缓存 | P3 | 地铁列车，不符 |
| 52 | Epic Zen Garden | Epic Games | `27463ce7-56e0-43c7-ad39-d853da0461de` | 仅缓存 | P3 | 禅意庭园，不符 |
| 53 | City Park Environment Collection | SilverTm | `11cc2abb-126c-4452-9fe4-6f2381d96544` | 仅缓存 | P3 | 城市公园，不符 |
| 54 | Paragon: Greystone | Epic Games | `122fd7bf-6f12-4304-a930-cccbbacdaebc` | 仅缓存 | P3 | 角色，非场景素材 |
| 55 | Procedural Nature Seasons Pack | PurePolygons | `e1958643-f908-4f6e-b58b-4142ed921003` | 仅缓存 | P2 | 自然/季节资产或可局部借枯枝地表，需核实 |
| 56 | City Sample Vehicles | Epic Games | `2909157b-ddfa-4cef-a925-69dc2467021f` | 仅缓存 | P3 | 城市车辆，不符 |
| 57 | Bazaar | Quixel Megascans | `ccde8d34-48fc-4876-b1cd-1658af34ffbb` | 仅缓存 | P3 | 集市建筑/内景，不符 |
| 58 | Old West Learning | Unreal Online Learning | `785da98f-3c56-4736-b898-826116d8f06f` | 仅缓存 | P3 | 西部城镇学习场景，不符 |
| 59 | Sci Fi Alien Facility | YaMaKundra | `43e38f11-c9fc-4987-ad9e-04d884c52189` | 仅缓存 | P3 | 科幻设施，不符 |
| 60 | Paragon: Agora and Monolith Environment | Epic Games | `6f401fb5-88b5-41b4-bf1b-62321414e1f0` | 仅缓存 | P3 | MOBA 竞技场环境，题材与体量不合 |
| 61 | Cyberpunk Industries Vol.1 | Softkick Game Studio | `b9266683-47f1-4905-a8e8-e605188bd50c` | 仅缓存 | P3 | 赛博朋克工业，不符 |
| 62 | Midgardr FREE | Midgard Geographical Society | `654fa6ff-a473-408c-8d16-2741a1eb86ca` | 仅缓存 | P1 | 山体/岩石强相关，但旧记录约 2.44 GiB、面数高，预算风险大 |
| 63 | Home Interior | OShStore | `8791677b-0186-49d0-9847-785bc934d33a` | 仅缓存 | P3 | 家居内景，不符 |
| 64 | Free FPS Template & Tutorial | Infima Games | `6a0af880-2b74-480c-a82c-8e597918dffe` | 仅缓存 | P3 | FPS 模板，非场景素材 |
| 65 | Bullet Interactive Smoke | Theos | `34604c10-bd96-44be-a2be-8b8233774eac` | 仅缓存 | P3 | 旧记录仅 UE 5.3–5.4，且是弹道烟雾，不替代营火 |
| 66 | MetaHumans | Epic Games | `0281d63e-71f7-4e07-a344-5fa721ac4d35` | 仅缓存 | P3 | 角色资产；工程已有 Cast，不解决 A–B 场景 |
| 67 | Bank Building / Interior ( Bank Building Interior Bank Building Atm Cash Money ) | Leartes Studios | `c05d68b9-f099-4cc6-ae27-89a7a8be9a07` | 仅缓存 | P3 | 银行建筑内景，不符 |
| 68 | Free Action RPG Music Pack | Chimera Forge Productions | `e6534487-9be4-4cdf-bad0-772225c75ace` | 仅缓存 | P3 | 音乐包，非场景素材 |
| 69 | Automotive Bridge Scene | Epic Games | `a472df9d-9179-4743-8d41-335f9ef55546` | 仅缓存 | P3 | 汽车展示场景，不符 |
| 70 | City Sample Buildings | Epic Games | `008fe959-5511-428e-93bd-f99b1179f6d5` | 仅缓存 | P3 | 城市建筑，不符 |
| 71 | City Sample | Epic Games | `4898e707-7855-404b-af0e-a505ee690e68` | 仅缓存 | P3 | 大型城市示例，题材与体量均不合 |
| 72 | Project Titan | Epic Games | `c05aac82-4c1a-4e42-96b3-be668dc40fca` | 仅缓存 | P3 | 标题信息不足以证明与 A–B 相关，暂不优先 |
| 73 | Sci-Fi Warrior | RAISOR 4096 | `2ea7cd66-be5b-4c8b-ba68-dbf5f9421217` | 仅缓存 | P3 | 旧记录 UE 4.16–5.2 不兼容，且为角色 |
| 74 | Landscape Mountains | Epic Games | `5d47ae85-ff9b-4e9a-af30-95f23ffc0782` | 仅缓存 | P3 | 旧记录 UE 4.4–4.24 不兼容 5.9；主题相关但仅备查 |
| 75 | Junkyard | Quixel Megascans | `a984aac1-d20f-4232-8ce8-212e1695aaf6` | 仅缓存 | P3 | 废品场主题，与 A–B 自然荒原关联弱 |
| 76 | African Slate Quarry | Quixel Megascans | `578d0ceb-5ccb-425f-abd5-e791a21551b6` | 仅缓存 | P2 | 岩石/板岩可局部取用，但旧记录体量巨大 |
| 77 | European Hornbeam | Quixel Megascans | `c6f917b6-ffcb-4b86-9d9f-5274ba7f6a8e` | 仅缓存 | P3 | 活阔叶树，不符合 B 枯树 |
| 78 | Perfect Fire VFX | Vefects | `d2136c01-8d35-403f-a637-146e8173bdb3` | 仅缓存 | P0 | 直接补齐 B 营火/火焰烟尘；仅需少量 Niagara 系统 |
| 79 | Paragon: Murdock | Epic Games | `89ae5876-3350-432e-882b-7d617e8c7e6f` | 仅缓存 | P3 | 角色，非场景素材 |
| 80 | Modular Military Operation Urban Training Environment - Arabian Pack | CGHERO | `2f06f74d-db49-4ce9-83e5-0f08e51af597` | 仅缓存 | P3 | 城市训练环境，不符 |
| 81 | Advanced Village Pack | Advanced Asset Packs | `250a5622-d5fd-49fc-b1c4-0550a444e117` | 仅缓存 | P3 | 村落建筑，不符 |
| 82 | Ancient Temple Ruins - Modular Environment | Rasmus Bagner | `460311fc-fd70-4660-ac6f-1d5aac245f5c` | 仅缓存 | P3 | 神庙遗迹建筑，不符 |
| 83 | Modular Scifi Mechanic Base | Jay Zheng | `5782c63b-9238-4012-aa4d-53703529dd49` | 仅缓存 | P3 | 科幻基地，不符 |
| 84 | [FREE] Mountain Tops for Unreal Engine 5+ | Arghanion's Puzzlebox | `8cdfadfb-5fa6-4b4e-99db-1a02b01295c2` | 仅缓存 | P0 | 直接匹配 A–B 四处岩组；导入前核规格冲突与面数/贴图预算 |
| 85 | Film and VHS Filters | Lukas Schmidt | `bb546f05-f027-4dfb-85db-ed01efb41fb8` | 仅缓存 | P3 | 后处理滤镜，不解决场景素材缺口 |
| 86 | Smuggler's Cove Asset Pack | Poly Haven | `a0935013-5959-47c2-97d9-75478ded0e6b` | 仅缓存 | P3 | 旧记录 UE 5.0/5.5 无 5.9 不匹配；虽含岩扫仅备查 |
| 87 | Game Animation Sample | Epic Games | `880e319a-a59e-4ed2-b268-b32dac7fa016` | 仅缓存 | P3 | 角色动画示例，非 A–B 场景岩组/火焰/氛围 |
| 88 | Scifi Hallway | Epic Games | `e3cadcef-7709-4e6d-9f56-d6fb2156cb67` | 仅缓存 | P3 | 科幻走廊，不符 |
| 89 | Medieval Village Megascans Sample | Quixel Megascans | `2e11a225-a6ea-4781-a3e1-fe975b461894` | 仅缓存 | P3 | 中世纪村落，不符 |
| 90 | Procedural SciFi Panels | Sergei Tsokalo | `b0f62918-0675-4502-879a-1f82b8f11d0f` | 仅缓存 | P3 | 科幻面板材质，不符 |
| 91 | Coffee Shop Environment ( Coffee Shop Coffee Shop Coffee Shop Interior 3D Cafe ) | Leartes Studios | `a0c7819e-a61d-4a19-8d3b-f0f5e584e6e0` | 仅缓存 | P3 | 咖啡店内景，不符 |

## 6. 后续人工动作（本轮未执行）

1. 在官方 Epic/Fab 界面人工核对 P0 两包的当前许可、价格、UE 5.9 兼容、实际体积与内容清单；不要依据旧文档规格直接导入。
2. 若获取，先放入独立暂存/工程并只取少量资产验证显存与帧率；P1/P2 在 P0 未解决缺口或预算允许时再考虑。
3. 获取并落盘后，重新核对 VaultCache/安装清单/工程实际文件，再更新本表状态；在本轮离线口径下，91 条仍全部是“仅缓存”。
