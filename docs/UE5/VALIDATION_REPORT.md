# 朝歌 UE5 迁移验证报告

> 运行日期：2026-12-21
> 机器：Windows（PowerShell 5.1.19041.4474），Node.js v22.23.5，Python 3.14.10，Git 2.56.1
> 结论：**数据导出/复现校验、数据一致性校验、工程静态校验全部通过；UE5 编译与运行未执行（本机无 UE5、无 C++ 工具链）。**
>
> **最新环境复测（2026-12-21，VS2022 与 Epic 安装后）：VS2022 Build Tools / MSVC / Windows SDK 已实测可用，`E:\DevTools\UE_5.9` 尚不存在，引擎仍未安装；详见新增 §7（覆盖 §1 工具链旧结论）。**

---

## 1. 环境检查记录

| 项目 | 命令 / 检查位置 | 实测结果 |
|---|---|---|
| UE5 常见安装目录 | `C:\Program Files\Epic Games`、`D:\Program Files\Epic Games`、`E:\Epic Games`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9` 等 | 均不存在 |
| UE 环境变量 | `UE_ROOT`、`UE5_ROOT`、`UNREAL_ENGINE_ROOT` | 未设置（环境变量中无 UE 项） |
| Epic 注册表 / 启动器清单 | `HKLM:\SOFTWARE\EpicGames\Unreal Engine\5.*`、`HKCU:\SOFTWARE\Epic Games\Unreal Engine\Builds`、`C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat` | 无记录 / 文件不存在 |
| 缓存目录 | `C:\Users\Administrator\AppData\Local\UnrealEngine\5.3` | 仅有 `Saved` 用户缓存，不是引擎 |
| Visual Studio / MSVC | `vswhere.exe`、`C:\Program Files\Microsoft Visual Studio`、`C:\Program Files (x86)\Microsoft Visual Studio`、`cl/msbuild/clang++/g++/dotnet` | 均未找到 |
| 编译器探测（PowerShell） | `Get-Command cl, clang, clang++, gcc, g++, clang-cl, msbuild, cmake, ninja` | 无输出 |
| 可用工具 | `node --version`、`python --version`、`git --version` | v22.23.5 / 3.14.10 / 2.56.1 |
| 目录内非本次创建的 `Tools/LowSpec.ps1` | `powershell -File Tools/LowSpec.ps1 -Mode BuildRun -DryRun`（只读 DryRun） | 退出码 2：`E:\UE_5.9`、`E:\Epic Games\UE_5.9` 及 `Build.bat`、`UnrealEditor.exe` 缺失；未写入/安装/启动任何东西 |

`Tools/build_ue.ps1` 实测（本机）：

```text
未在本机检测到 Unreal Engine 5（Build.bat 不存在）。
已检查：-UERoot、UE_ROOT/UE5_ROOT/UNREAL_ENGINE_ROOT、Epic 注册表与启动器清单、常见安装目录。
本脚本不会下载或安装引擎。安装 UE5.3+ 与 Visual Studio 2022 C++ 工具链后，重新运行本脚本或手动构建：
  Engine\Build\BatchFiles\Build.bat ChaogeUE5Editor Win64 Development -Project="E:\Projects\ThreeBody\ChaogeUE5\ChaogeUE5.uproject" -WaitMutex
BUILD_UE_EXIT=3
```

---

## 2. 最终统一验证输出（`Tools/verify_all.ps1`）

```text
===== 1/4 导出可复现校验（不写入）=====
OK   Content/Data/chaoge-world.json
OK   Content/Data/chaoge-terrain.bin
OK   Source/ChaogeUE5/Generated/ChaogeWorldData.h
OK   Source/ChaogeUE5/Generated/ChaogeWorldData.cpp
OK   Tools/export-summary.json
源哈希 bf250325404d81a3…  内容哈希 eaf67a67dccd7a25…
计数 {"terrainVertices":131841,"terrainTriangles":262144,"terrainChunks":72,"regions":8,"routes":7,"routePoints":53,"lakes":2,"lakeOutlinePoints":96,"floes":190,"pendulumCount":13,"ropeWorkers":28,"fires":22,"poles":7,"trees":13,"woodPickups":3,"scrollPickups":10,"boulders":314,"pyramidTiers":8,"pyramidVertices":140,"pyramidTriangles":140,"starSites":2,"skies":4}
主线长度 1946.4 m，路线最大坡度 {"gold":0.9485,"altLower":0.9747,"altRidge":0.6702,"altPatrol":0.1287,"unlockLadder":7.7165,"unlockRidge":0.4121,"unlockTransport":1.2372}
不可通行采样点 {"gold":0,"altLower":0,"altRidge":0,"altPatrol":0,"unlockLadder":3,"unlockRidge":0,"unlockTransport":0}
导出产物与重新计算结果一致。
===== 2/4 数据一致性校验 =====
=== 朝歌 UE5 数据校验 ===
通过 201 项，失败 0 项
源文件哈希 bf250325404d81a365c74257cc6d834b956d443bc894e96f7deb71bc4efcea15
工具哈希   b256f772e92818e181e58dc4a951610b6260aa83a54d99252f1299f5034bb4f3
内容哈希   eaf67a67dccd7a25b12cb2e0c30fc38d558478e7813fe30a8bb4f79c4ad5a892
地形 513×257，高程 4.375 .. 144.622 m，与 chaogeY 最大偏差 5.00e-5 m
主线 1946.4109 m；路线最大坡度 {"gold":0.9485,"altLower":0.9747,"altRidge":0.6702,"altPatrol":0.1287,"unlockLadder":7.7165,"unlockRidge":0.4121,"unlockTransport":1.2372}
路线不可通行采样 {"gold":0,"altLower":0,"altRidge":0,"altPatrol":0,"unlockLadder":3,"unlockRidge":0,"unlockTransport":0}
全部数据校验通过。
===== 3/4 预览图与路线 SVG =====
WROTE Docs/terrain-preview.png, Docs/route-map.svg
===== 4/4 C++/工程静态校验 =====
BOM_ADDED 0 []
=== 朝歌 UE5 静态校验 ===
通过 673 项，失败 0 项，提示 0 项
全部静态校验通过（注意：静态校验不能替代 UE5 编译与运行测试）。
全部自动验证通过（注意：本脚本不包含 UE5 编译和运行测试；那需要本机 UE5，使用 Tools/build_ue.ps1）。
VERIFY_ALL_EXIT=0
```

---

## 3. 校验覆盖内容

### 3.1 `verify_data.cjs`（201 项）

- **源与哈希**：`meta.sourceSha256` 与当前 `js/chaoge-data.js` 一致；`toolSha256` 与当前导出器一致；`ExportContentSha256/ExportSourceSha256` 与 C++ 生成数据一致；生成 C++ 文件带 UTF-8 BOM。
- **完整地形**：网格 513×257；JSON 高程数量 131,841；二进制 527,364 字节；全部点有限；**全部 131,841 点与 `chaogeY` 最大偏差 5.00e-5 m**（4 位小数舍入）；Float32 二进制与 JSON 一致；高程 4.375–144.622 m；72 逻辑块颜色；地图色 96×48×3。
- **地标/出生点**：8 个地标的坐标/文案/半径/设计标高与源一致；实测标高等于地形三角插值，误差 ≤1.2 m；8 个 `CG_SPAWN` 出生点非深水且坡度可通行。
- **路线**：7 条路线 53 节点逐点与 `CG_ROUTES` 和地面插值一致；长度重算一致；主线 1946.41 m；主线按 A→B→C→D→E→F→G→H 顺序串联（每个地标 45 m 内）；6 条可步行/解锁路线最大坡度 <1.36、静态阻挡采样 0；绳梯 `unlockLadder` 最大坡度 7.7165、3 个阻挡采样，属垂直崖梯预期；运卷道 `unlockTransport` 可解锁且在 3D 中显示。
- **双湖/浮冰**：两湖中心/半径/旋转/水位/盆底与 `CG_WATER` 一致；96 点轮廓落在 q=1.19；湖心低于水面、岸圈有高于水面的点；浮冰 190 块分类计数 40/54/46/50；湖内/岸圈 q 范围、尺寸、顶面高度与边界全部通过。
- **金字塔**：8 层收分 / 104 m / 基座 37.8 / 地面 37.6；420 顶点/420 索引/140 三角面；索引合法、**退化三角面 0 个**（初版导出器的 14 个退化面被本校验捕获并修复）；最高点 141.6 m = 地面 +104；四角/洞门/外法线一致。
- **巨摆/拉绳队**：13 摆坐标、`hBase`、`h=1.08×hBase`、球半径 `.077H`、源球心 `-0.772H`、UE 球心 `-0.922H` 全部一致；过中线球底离地间隙 0–0.12 m；连续安全窗 2.365 s ≥ 2.2 s；周期约 8.0 s；7 组拉绳站位对应偶数索引摆（28 人）；摆阵不压主线节点。
- **火源/旗杆/树/拾取物/星碑/碎石**：火源 22 处（B2/D4/E2/F6/G3/H5；5 营火/16 火把/1 火盆）；仅 B 营火初始熄灭且可点燃；位置高度贴合地形。旗杆 7、枯树 13（B 主树 10.5 m）、B 碎柴 3（可站立、不在深水、距营火 >7 m）、H 皮卷 10（干仓南墙外）、H 追随者点可站立且不在深水、星碑 2、碎石 314（260+54 裂谷）未侵入路线/金字塔核心。
- **天象/交互参数**：四天象顺序、强度、雾密度、日光方向与 `CG_SKY_STATES` 一致；3 柴/10 卷/2 次观测/2 s；+10/+3/−16、100 上限、3 射线 ≥2 遮挡；移动/负重/跳跃/重力/镜头/安全窗/解冻/边界余量全部校验。
- **C++ 生成数组**：`TerrainHeights` 含 131,841 数值；`MapColors` 13,824；`TerrainChunkColors` 216；`PyramidIndices` 420；全部场景符号在生成头文件中声明并在 cpp 中定义。

### 3.2 `verify_ue_static.py`（673 项）

- `.uproject` 模块名 `ChaogeUE5`、启用 `ProceduralMeshComponent`、`EngineAssociation` 非空；Game/Editor Target.cs 使用 `Latest`；Build.cs 五个依赖；配置中默认地图、GameMode 路径、重力、打包 Cook 项、输入轴（W/S、A/D、方向键、MouseX/MouseY、灵敏度、LookUp 反相）。
- 5 个 UCLASS 头文件：`GENERATED_BODY()`、模块 API 宏、`generated.h` 为最后一个 include 且位于 `UCLASS` 前；`IMPLEMENT_PRIMARY_GAME_MODULE`。
- 全部 C++/头文件的 `{}`/`()`/`[]` 在去除注释与字符串后平衡；含非 ASCII 的源文件与 PowerShell 脚本带 UTF-8 BOM；生成数据带 BOM。
- **逐类方法声明 ↔ 定义配对**（解析类体、内联函数体、块注释与访问修饰符后，检查头文件每个非内联成员函数在对应 cpp 有 `Class::Method(` 定义，且 cpp 每个 `Class::Method` 都在头文件声明或内联）；全部匹配，未发现缺失定义。
- 所有 `ChaogeWorldData::Symbol` 引用均在生成头文件声明；生成 cpp 中定义/声明存在且哈希为最新；本地 include 均可解析，资产路径仅 `/Engine/` 或 `/Script/`；无 `http://`、`https://`、TODO/FIXME/PLACEHOLDER。
- 已知易错点：无 `IsObservatingForHud` 残留；`SetToast` 位于 public 区；天光颜色/强度代码存在；GameMode 包含 `CapsuleComponent.h`；`SetupAttachment` → `RegisterComponent` 顺序；PMC `CreateMeshSection_LinearColor` 8 参数与材质设置顺序；`AddTopTri` 朝上绕序；复杂碰撞标志；金字塔索引修复 `base = P.length`；HUD `DrawRect/DrawLine/DrawText/DrawTexture/GetTextSize/CreateTransient/GetPlatformData` 调用；地图 `DrawTexture` 9 参数。
- 输入绑定：SpaceBar、C、LeftShift、E、T、M、Tab、V、H、R、Escape、鼠标左键、滚轮上/下、One–Eight；四个 `BindAxis(FName(TEXT(...)))`。
- 玩法覆盖 token：三射线遮挡（Heights[3]）、0.2 s 迟滞、入影 2 s、+10/+3 与 Heat −16、巨摆扫掠、双星两次观测、六段占卜、`Thaw=1.0`、运卷道解锁、结局、唯一追随者 `bFollowerAtH`、鱼干、三个世界搭建子步骤、角色速度/跳跃/坡度/负重/镜头/蹲伏/飞行、HUD 及 22 火源/13 摆等。
- 显式检查导出 JSON 金字塔 140 索引为 `0..419` 独立顺序。

---

## 4. 关键产物哈希与统计（验证时）

| 产物 | 大小 | SHA-256 前 16 位 |
|---|---:|---|
| `Content/Data/chaoge-world.json` | 1,908,435 B | `c4e3fa5ba9da801b` |
| `Content/Data/chaoge-terrain.bin` | 527,364 B | `1f8d6f12c618144f` |
| `Source/ChaogeUE5/Generated/ChaogeWorldData.h` | 6,008 B | `f02ccfa795c51211` |
| `Source/ChaogeUE5/Generated/ChaogeWorldData.cpp` | 1,506,703 B | `9c1db4ad7508770c` |
| `Tools/export_chaoge.cjs` | 45,457 B | `b256f772e92818e1` |
| `Tools/verify_data.cjs` | 23,390 B | `0e5a944573264772` |
| `Tools/verify_ue_static.py` | 22,673 B | `c830dd95e7e47752` |
| `Docs/terrain-preview.png` | 891,425 B | `f0179e173d338c9c` |
| `Docs/route-map.svg` | 10,037 B | `7c4d8f57e1cf3151` |

哈希常量：

- 数据源 `js/chaoge-data.js`：`bf250325404d81a365c74257cc6d834b956d443bc894e96f7deb71bc4efcea15`
- 导出内容：`eaf67a67dccd7a25b12cb2e0c30fc38d558478e7813fe30a8bb4f79c4ad5a892`

工程统计（加本报告前）：

- `ChaogeUE5/` 共 41 个文件（含本报告后 42 个），约 5.23 MB；
- 手写 C++ 源码/头文件（不含生成的 `ChaogeWorldData.*`）共 **4,374 行**：
  `ChaogeWorldDirector.cpp` 1,497、`ChaogeGameMode.cpp` 913、`ChaogeHUD.cpp` 631、`ChaogeCharacter.cpp` 407、`ChaogePlayerController.cpp` 231、`ChaogeMath.h` 186、`ChaogeWorldDirector.h` 146、`ChaogeGameMode.h` 142、`ChaogeCharacter.h` 81、`ChaogePlayerController.h` 46、`ChaogeHUD.h` 38、`ChaogeTypes.h` 33、`ChaogeUE5.Build.cs` 16、`ChaogeUE5.cpp` 4、`ChaogeUE5.h` 3。

---

## 5. 未执行 / 未验证清单（如实声明）

以下均因本机缺少 UE5 与 C++ 工具链而 **没有执行**，不得视为通过：

1. UBT 生成工程文件、编译 `ChaogeUE5Editor Win64 Development`、UHT 头文件解析（仅做了规则级静态替代检查）。
2. UE5.9（或其它 5.x）实际 API 兼容性：`UDirectionalLightComponent` 的大气/级联阴影 setter、`UExponentialHeightFogComponent` 的 `SetFogInscatteringColor` 等、`USkyLightComponent::SetLightColor`、`ASkyAtmosphere` spawn、`UProceduralMeshComponent::CreateMeshSection_LinearColor` 8 参数重载、`UInstancedStaticMeshComponent::AddInstance` 等。
3. 启动流程：`/Engine/Maps/Entry` 加载、`InitGame` 内生成 `APlayerStart` 是否被 `RestartPlayer` 采用、`StartPlay` 世界搭建是否崩溃或超时、`PlayerController`/HUD 绑定是否正常。
4. 画面：材质 `Color` 参数是否生效、四天象光照亮度/雾/天空、PMC 绕序是否可见、弹簧臂/镜头避障、中文字符回退、1920×1080 布局。
5. 交互与玩法手感：实际换影阴影位置/射线、蹲伏过闸、巨摆击退/重置、观测停步、同伴跟随与落点、地图鼠标点击、失温/热暴露节奏。
6. 性能（72 块 PMC 碰撞、约 13.3 万顶点远山、22 动态点光、数百组件）、Cook/打包（IoStore、`/Engine/BasicShapes`、Entry 地图）。
7. UE 内自动化测试/截图/录屏：**没有**。

这些项目的风险与首次 UE 运行的逐项检查步骤已写入 `Docs/MIGRATION_REPORT.md` §8 与 README §8.2。

---

## 6. 工作区保护核查

- 本次实施所有主动写入均在 `E:\Projects\ThreeBody\ChaogeUE5\`。
- `git status --short` 中仅新增未跟踪目录 `?? ChaogeUE5/`；仓库原有 22 个已修改的跟踪文件与原有未跟踪的网页版/文档/工具文件仍在，暂存区为空（`git diff --cached --name-only` 为 0 项）。
- 没有提交、没有推送、没有联网下载、没有安装软件。
- **例外说明**：`ChaogeUE5/Tools/LowSpec.ps1`（10,587 B，创建时间 2026-12-21 04:18:58）并非本次实施写入，推测来自并行环境/助手；本次只读取并运行了只读 `-DryRun`，未修改、未删除。该文件不影响 `export_chaoge.cjs`、`verify_data.cjs`、`verify_ue_static.py`、`verify_all.ps1` 的校验结果。

---

## 7. 最新环境复测说明（2026-12-21，VS2022 与 Epic 安装后）

> 本节为最新实测记录，覆盖 §1 中“未检测到 Visual Studio / MSVC / Windows SDK”和 `LowSpec.ps1` 候选路径的旧结论；§2–§6 保留迁移当时观测与验证留档。

### 7.1 VS2022 / MSVC / Windows SDK 实测

| 项目 | 实测命令 / 路径 | 结果 |
|---|---|---|
| vswhere | `C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe` | 存在，文件版本 `3.1.7+f39851e70f` |
| VS 实例 | `vswhere.exe -all -products * -format json` | Visual Studio Build Tools 2022；`installationPath=E:\DevTools\VS2022\BuildTools`；`installationVersion=17.14.38010.16`；产品版本 `17.14.47`；`isComplete=true`、`isRebootRequired=false` |
| VS 组件 | `vswhere.exe -all -products * -requires <id> -property installationPath` | `Microsoft.VisualStudio.Component.VC.Tools.x86.x64`、`Microsoft.VisualStudio.Component.Windows11SDK.26100`、`Microsoft.Component.MSBuild` 均命中 `E:\DevTools\VS2022\BuildTools`；`Microsoft.VisualStudio.Workload.NativeGame`、`NativeDesktop`、`Microsoft.VisualStudio.Component.Windows10SDK.19041` 查询为空（当前为 Build Tools，不是完整 IDE） |
| MSVC | `E:\DevTools\VS2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\cl.exe` | 存在；经 `VsDevCmd.bat -arch=amd64 -host_arch=amd64` 调用 `cl.exe` 显示 `19.44.35230 x64`，退出码 0；同版本另有 `Hostx86\x64\cl.exe` |
| MSBuild | `E:\DevTools\VS2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe` | 存在；经 VsDevCmd 调用 `msbuild.exe -version -nologo` 输出 `17.14.60.43110`；`MSBuild\Microsoft\VC` 含 `v150/v160/v170` |
| Windows SDK | `C:\Program Files (x86)\Windows Kits\10`；注册表 `HKLM:\SOFTWARE\WOW6432Node\Microsoft\Microsoft SDKs\Windows\v10.0` | `InstallationFolder=C:\Program Files (x86)\Windows Kits\10\`、`ProductVersion=10.0.26100`；`Include`/`Lib` 仅有 `10.0.26100.0`；`Include\10.0.26100.0\um\Windows.h`、`ucrt\stdio.h`、`Lib\10.0.26100.0\um\x64\kernel32.lib`、`ucrt\x64\ucrt.lib`、`bin\10.0.26100.0\x64\rc.exe` 均存在 |
| PATH / dotnet | `Get-Command cl, msbuild, dotnet` | `cl`/`msbuild` 不在默认 PATH，经 `VsDevCmd.bat` 加载环境后可正常调用；未发现独立 `dotnet` 命令 |

### 7.2 Unreal Engine 探测

- `E:\DevTools\UE_5.9`：**不存在**；`Engine\Build\BatchFiles\Build.bat`、`Engine\Binaries\Win64\UnrealEditor.exe` 均缺失。
- 同查 `E:\UE_5.9`、`E:\Epic Games\UE_5.9`、`D:\UE_5.9`、`C:\UE_5.9`、`C:\Program Files\Epic Games`、`D:\Epic Games`、`E:\Epic Games`、`C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat` 均不存在。
- 环境变量 `UE_ROOT`、`UE5_ROOT`、`UNREAL_ENGINE_ROOT` 均为空。
- Epic Games Launcher 已安装：`E:\DevTools\EpicGamesLauncher` 目录存在，`E:\DevTools\Installers\epic_launcher_install.log` 记录 `Epic Games Launcher 1.3.210.0` 安装成功（04:17:05）；本轮未操作启动器、未登录、未等待引擎安装。
- 结论：**引擎仍未安装，本轮未执行 `LowSpec.ps1 -Mode Build`，也未进行 UE 编译/运行/截图；未安装任何软件、未操作启动器、未等待。**

### 7.3 脚本更新与复跑结果

- `Tools/LowSpec.ps1`：自动候选根目录更新为 `E:\DevTools\UE_5.9` → `E:\UE_5.9` → `E:\Epic Games\UE_5.9`；显式 `-EngineRoot` 仍只使用指定路径。
- `Tools/build_ue.ps1`：未传 `-UERoot` 时在环境变量、注册表、启动器清单和常见目录之前优先探测 `E:\DevTools\UE_5.9`；显式 `-UERoot` 仍优先。
- `Docs/LowSpec.md`、`README.md`：已同步首选探测顺序、低配入口与本机工具链现状。

复跑 `powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -DryRun`（退出码 2，未写入/构建/缓存/启动）：

```text
Parameters       : Mode=BuildRun DryRun=True EngineRoot=<auto> MaxParallelActions=4 ResX=1280 ResY=720 ScreenPercentage=67 TexturePoolMB=1024 FpsCap=30
EngineRoot       : E:\DevTools\UE_5.9 [MISSING] (known path; use -EngineRoot to override)
Known candidates : E:\DevTools\UE_5.9; E:\UE_5.9; E:\Epic Games\UE_5.9
Build.bat        : E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat [MISSING]
UnrealEditor.exe : E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe [MISSING]
UProject         : E:\Projects\ThreeBody\ChaogeUE5\ChaogeUE5.uproject [OK]
DryRun result: NOT READY - 2 required path(s) missing for Mode=BuildRun:
  - Build.bat (E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat)
  - UnrealEditor.exe (E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe)
Nothing was installed, built, cached, or launched.
LOWSPEC_DRYRUN_EXIT=2
```

复跑 `powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\verify_all.ps1`（退出码 0）：

- 1/4 导出可复现校验：5 个产物全部 `OK`，源哈希 `bf250325404d81a3…`，内容哈希 `eaf67a67dccd7a25…`。
- 2/4 数据一致性校验：通过 201 项，失败 0 项。
- 3/4 预览：`WROTE Docs/terrain-preview.png, Docs/route-map.svg`（重新写入后 SHA-256 仍为 `f0179e173d338c9c…`、`7c4d8f57e1cf3151…`，与 §4 一致）。
- 4/4 C++/工程静态校验：`BOM_ADDED 0 []`；通过 673 项，失败 0 项，提示 0 项。
- 全部自动验证通过（注意：本脚本不包含 UE5 编译和运行测试）。

复跑 `powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\build_ue.ps1`：退出码 3，提示未检测到 Unreal Engine 5，已检查 `-UERoot`、`E:\DevTools\UE_5.9`、环境变量、Epic 注册表/启动器清单与常见安装目录。

### 7.4 写入边界

- 本轮仅修改 `ChaogeUE5/Tools/LowSpec.ps1`、`ChaogeUE5/Tools/build_ue.ps1`、`ChaogeUE5/Docs/LowSpec.md`、`ChaogeUE5/README.md`、`ChaogeUE5/Docs/VALIDATION_REPORT.md`；`verify_all.ps1` 按设计重写 `ChaogeUE5/Docs/terrain-preview.png`、`ChaogeUE5/Docs/route-map.svg`（内容哈希不变）。
- 未修改仓库根目录网页版文件或其它既有未提交改动；`git diff --cached --name-only` 为空。
- 未安装软件、未操作 Epic 启动器、未删除文件、未提交 Git；因引擎未安装未执行 `-Mode Build`。
