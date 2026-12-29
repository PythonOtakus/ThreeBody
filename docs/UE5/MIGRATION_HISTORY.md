> 历史迁移记录。命令、目录与完成度反映迁移时的状态，当前入口见[仓库首页](../../README.md)。

# 朝歌之路 · 独立 UE5 迁移工程

> 位置：`E:\Projects\ThreeBody\ThreeBody`（独立子目录；仓库根目录网页版文件、既有未提交改动均未触碰）
> 目标引擎：Unreal Engine 5.3+（`.uproject` 的 `EngineAssociation` 设为 `5.9`；`Tools/LowSpec.ps1` 与 `Tools/build_ue.ps1` 自动发现时优先 `E:\DevTools\UE_5.9`，再回退其它 5.x 位置；Target.cs 使用 `Latest` 构建设置）
> 当前状态（2026-12-21，VS2022 与 Epic 安装后复测）：**VS2022 Build Tools `17.14.38010.16`、MSVC `14.44.35207`（cl `19.44.35230`）、MSBuild `17.14.60.43110`、Windows SDK `10.0.26100.0` 已实测可用；`E:\DevTools\UE_5.9` 仍不存在（引擎尚未安装）。完整数据导出、数据校验与静态校验已通过；UE5 编译、启动与截图仍未执行。**

> **常驻编辑器优先（约定）**：首选 `Tools/OpenEditor.ps1` 打开同一个常驻 UE 编辑器，在编辑器内使用 **Selected Viewport PIE** 试玩，C++ 改动适用时用 **Live Coding**；严禁频繁弹出独立游戏窗口或每次重启，禁止自动重启或关闭编辑器。独立游戏/冒烟实际启动（`Tools/SmokeTest.ps1`、`Tools/LowSpec.ps1` 的 `Run`/`BuildRun`、`Tools/build_ue.ps1 -Run`）默认被拦截，必须显式附加 `-AllowStandalone`（仅用户明确要求时使用）；`-DryRun` 与显式纯构建（`LowSpec.ps1 -Mode Build`、`build_ue.ps1` 不带 `-Run`）不受影响。详见 `AGENTS.md`。

---

## 1. 一眼看懂交付物

| 内容 | 位置 | 状态 |
|---|---|---|
| UE5 工程入口 | `ThreeBody.uproject` | 已写，未在本机 UE 打开 |
| 工程配置 / 输入映射 | `Config/DefaultEngine.ini`、`DefaultGame.ini`、`DefaultInput.ini` | 已写，静态校验通过 |
| 真实 C++ 游戏模块 | `Source/ThreeBody/`（4,374 行手写 C++ + 1.5 MB 生成数据） | 已写，**未编译（UE 引擎未安装；VS2022/MSVC/SDK 已就绪）** |
| 可复现数据导出器 | `Tools/export_chaoge.cjs` | 已运行，`--check` 一致 |
| 完整地形与场景数据 | `Content/Data/chaoge-world.json`（1.9 MB）、`chaoge-terrain.bin`（527,364 B）、`Source/ThreeBody/Generated/` | 已从当前 `js/chaoge-data.js` 实际生成 |
| 数据校验 | `Tools/verify_data.cjs` | 201 项全部通过 |
| 工程静态校验 | `Tools/verify_ue_static.py` | 673 项全部通过 |
| 地图预览 | `Docs/terrain-preview.png`、`Docs/route-map.svg` | 由导出数据生成 |
| UE 构建/运行脚本 | `Tools/build_ue.ps1` | 已更新：优先探测 `E:\DevTools\UE_5.9`；实测退出码 3（引擎仍未安装） |
| 统一验证脚本 | `Tools/verify_all.ps1` | 复跑通过（导出/数据 201 项/静态 673 项，退出码 0） |
| 低配构建/运行入口与说明 | `Tools/LowSpec.ps1`、`Docs/LowSpec.md` | 已更新：自动候选优先 `E:\DevTools\UE_5.9`；`-DryRun` 实测退出码 2（引擎缺失，未写入/构建/启动） |
| 迁移/格式/验证报告 | `Docs/MIGRATION_REPORT.md`、`Docs/DATA_FORMAT.md`、`Docs/VALIDATION_REPORT.md` | 已写；最新环境复测见验证报告 §7 |

**没有做的事（遵循约束）**：没有联网下载、没有安装任何软件、没有访问凭据或项目无关私有数据、没有提交/推送 Git、没有修改或删除 `ThreeBody` 之外的任何文件。

---

## 2. 本机环境复测结论（2026-12-21，VS2022 与 Epic 安装后）

- 工作目录：`E:\Projects\ThreeBody`（Git 仓库 `main`，迁移前已有大量已修改和未跟踪的网页版文件）。
- **VS2022 C++ 工具链已安装并实测可用**：`vswhere.exe`（3.1.7）查到 Visual Studio Build Tools 2022，安装路径 `E:\DevTools\VS2022\BuildTools`，版本 `17.14.38010.16`（产品版本 `17.14.47`），已装 `Component.VC.Tools.x86.x64`、`Component.Windows11SDK.26100`、`Component.MSBuild`；未检出 `NativeGame`/`NativeDesktop` 工作负载（当前为 Build Tools，不是完整 IDE）。
- **MSVC / MSBuild 实测路径与版本**：`E:\DevTools\VS2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\cl.exe`（经 `VsDevCmd.bat -arch=amd64` 调用显示 cl `19.44.35230`）；`E:\DevTools\VS2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe`（`17.14.60.43110`）。
- **Windows SDK 实测**：`C:\Program Files (x86)\Windows Kits\10`，Include/Lib 仅 `10.0.26100.0`；`Windows.h`、`stdio.h`、`kernel32.lib`、`ucrt.lib`、`rc.exe` 均存在。
- **Unreal Engine 仍未安装**：`E:\DevTools\UE_5.9`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9`、`D:\UE_5.9`、`C:\UE_5.9` 及常见 Epic 目录均不存在，`Build.bat`/`UnrealEditor.exe` 缺失；`UE_ROOT/UE5_ROOT/UNREAL_ENGINE_ROOT` 为空；启动器清单 `C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat` 不存在。Epic Games Launcher 已安装（`E:\DevTools\EpicGamesLauncher`，安装日志显示 1.3.210.0 成功），但本轮未操作启动器、未等待引擎下载/登录安装。
- **引擎探测脚本已更新**：`Tools/LowSpec.ps1` 自动候选顺序为 `E:\DevTools\UE_5.9` → `E:\UE_5.9` → `E:\Epic Games\UE_5.9`；`Tools/build_ue.ps1` 也在环境变量/注册表/启动器清单/常见目录之前优先探测 `E:\DevTools\UE_5.9`。复跑 `LowSpec.ps1 -DryRun` 退出码 2（首选路径缺失），`build_ue.ps1` 退出码 3（未找到引擎）。
- 可用工具：Node.js v22.23.5、Python 3.14.10、PowerShell 5.1.19041.4474、Git 2.56.1。
- **因此仍无法执行 UE 构建、自动化运行或实机截图；所有“运行时表现”均属未测，详见第 8 节与 `Docs/VALIDATION_REPORT.md` §7。**

---

## 3. 在装有 UE5 的机器上如何运行

### 3.1 前置条件

- Unreal Engine **5.3 或更新 5.x**（需带引擎源码模板/启动器安装均可）。`.uproject` 的 `EngineAssociation` 默认写 `5.9`；两个构建脚本自动发现时都优先检查 `E:\DevTools\UE_5.9`（随后回退 `E:\UE_5.9`、`E:\Epic Games\UE_5.9` 或其它常见位置）。如实际安装的是 5.3–5.8 或位于其它位置，首次启动时在项目选择器里切换引擎版本，或把该字段改成对应版本号，或用 `-EngineRoot` / `-UERoot` 显式指定。`Source/*.Target.cs` 使用 `BuildSettingsVersion.Latest` 与 `EngineIncludeOrderVersion.Latest`，不绑定单一小版本。
- Visual Studio 2022（C++ 工具链与 Windows SDK）。本机已实测 Build Tools `17.14.38010.16`、MSVC `14.44.35207`、Windows SDK `10.0.26100.0` 可用；UE 引擎本体尚未安装。
- 不需要下载任何第三方资产；场景全部由 UE 内置 `/Engine/BasicShapes/*` 和运行时 `ProceduralMeshComponent` 生成。

### 3.2 低配构建 / 运行入口（LowSpec.ps1，低配机优先）

低配机使用 `Tools/LowSpec.ps1`，完整参数、低负载开关、DDC 隔离与恢复说明见 [`Docs/LowSpec.md`](Docs/LowSpec.md)：

```powershell
cd E:\Projects\ThreeBody\ThreeBody
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -DryRun         # 只检查路径并打印计划命令（不受保护影响）
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Mode Build      # 仅 UBT 构建（显式纯构建，不受影响）
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Mode BuildRun -AllowStandalone   # 仅用户明确要求时：构建后独立启动
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Run -AllowStandalone             # 仅用户明确要求时：独立运行
# 显式指定引擎根目录（纯构建示例）：
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -EngineRoot "E:\DevTools\UE_5.9" -Mode Build
```

> 默认 `Mode=BuildRun` 在未附加 `-AllowStandalone` 时会直接拦截（退出码 10，不构建、不启动）；日常试玩请改用 `Tools/OpenEditor.ps1` 打开的常驻编辑器内 Selected Viewport PIE。

- 未传 `-EngineRoot` 时按 `E:\DevTools\UE_5.9` → `E:\UE_5.9` → `E:\Epic Games\UE_5.9` 自动探测，首个满足当前模式文件要求的目录生效；显式传入时只用该路径。
- 默认低负载：1280×720 窗口、`r.ScreenPercentage 67`、关闭 Lumen 与虚拟阴影、纹理池 1024 MB、`t.MaxFPS 30`、UBT 并发上限 4；DDC 强制指向项目内 `Saved\LowSpec\DDC`，不改 ini/注册表/全局环境变量。
- 脚本只探测本机已安装引擎，不下载、不安装、不操作 Epic 启动器；`E:\DevTools\UE_5.9` 未就绪时 `-DryRun` 输出 `NOT READY` 并退出 2，不会等待安装完成。

### 3.3 脚本构建 / 启动（build_ue.ps1）

```powershell
cd E:\Projects\ThreeBody\ThreeBody
powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1
# 构建并独立试玩（仅用户明确要求时）：
powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1 -Run -AllowStandalone
# 引擎不在默认位置时：
powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1 -UERoot "D:\Epic Games\UE_5.3" -Run -AllowStandalone
```

脚本只探测本机引擎，不下载、不安装。未传 `-UERoot` 时优先检查 `E:\DevTools\UE_5.9`，再查环境变量、Epic 注册表/启动器清单与常见安装目录；未找到引擎时退出码为 3。不带 `-Run` 为显式纯构建，不受 `-AllowStandalone` 保护影响；`-Run` 缺少 `-AllowStandalone` 时直接拦截（退出码 10，不构建、不启动）。

### 3.4 手动构建 / 打开

```powershell
# 在 UE 根目录执行（按实际安装位置调整）
Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody\ThreeBody.uproject" -WaitMutex

# 日常首选：用 Tools\OpenEditor.ps1 打开同一个常驻编辑器，在编辑器内用 Selected Viewport PIE（适用时 Live Coding）；
# 无编辑器窗口直接运行（仅用户明确要求时）：
Engine\Binaries\Win64\UnrealEditor.exe "E:\Projects\ThreeBody\ThreeBody\ThreeBody.uproject" -game -log
```

默认地图使用引擎自带的空地图 `/Engine/Maps/Entry`，`GlobalDefaultGameMode` 指向 C++ 类 `/Script/ThreeBody.ThreeBodyGameMode`；进入后由 GameMode 在运行时搭建全部世界，不依赖项目内 `.umap` 或 `.uasset` 资产文件。打包配置已把 `/Engine/Maps/Entry` 与 `/Engine/BasicShapes` 加入 cook。

---

## 4. 操作说明

| 按键 | 功能 |
|---|---|
| `W A S D` / 方向键 | 随镜头方向移动（步行 4.35 m/s；地形坡度 > 53°、深水、地图边界自动阻挡） |
| `Shift` | 奔跑（8.10 m/s，FOV 55→58.4 平滑变化）；飞行时加速 |
| 空格 | 跳跃（初速 5.5 m/s，重力 15 m/s²）；飞行时上升 |
| `C` | 蹲伏 / 起身（穿过王宫矮门必须蹲伏）；飞行时下降 |
| 鼠标移动 | 旋转第三人称镜头（俯仰限制 −35°…+72°） |
| 滚轮 | 镜头距离 2.6–26 m（默认 7.4 m，弹簧臂球形扫掠避障） |
| `E` | 上下文交互（拾柴、生火、对话、遮头、观测、进矮门占卜、搬卷/交卷、复苏追随者） |
| `R` | 吃随身鱼干（初始 2 份，体温 +45） |
| `T` | 循环四天象：乱纪元·暮 → 寒夜 → 大太阳·酷热 → 恒纪元·蓝日 |
| `M` / `Tab` | 打开/关闭全屏路线图；地图打开时可用鼠标点击地标圆圈或右侧列表传送 |
| `1`–`8` | 传送到地标 A–H（传送到 `CG_SPAWN` 出生点并自动朝向主线） |
| `V` | 飞行观景（角色化为无碰撞相机：WASD 平移、空格上升、C 下降、Shift 加速、再按 V 落脚） |
| `H` | 隐藏 / 恢复 HUD（隐藏时自动退出地图输入模式） |
| `Esc` | 关闭地图 |
| 鼠标左键 | 仅地图打开时用于点击地标/列表 |

> 鼠标 Y 轴方向：物理鼠标上移 → 镜头仰起、下移 → 俯视。`DefaultInput.ini` 的 `LookUp` 对 `MouseY` 使用 `Scale=1.000000`（UE 的 `MouseY` 以鼠标上移为正、`FRotator.Pitch` 以仰视为正，两者同号；仅在配置这一处修正，控制器 `OnLookUp` 保持直接累加）。

---

## 5. 可玩流程（从 A 到结局）

1. **A 灰白曙光**：出发点。靠近周文王按 `E`，他会与追随者开始同行（之后再按 `E` 可循环听 4 段提示）；周文王背五层木箱，追随者披灰紫斗篷。打开地图（`M`）可看到地形、路线、双湖、裂谷、金字塔、13 座巨摆与玩家指针。
2. **B 枯树火场**：在枯树旁拾取 3 捆碎柴（`E`），到未点燃的营火旁按 `E` 生火。点燃后靠近任何火源体温 +8/s。`T` 可切到寒夜测试体温消耗，`R` 吃鱼干，失温 6 秒后回最近安全点。
3. **C 缩影岩**：首次进入 C 区域会自动切入“大太阳·酷热”。烈日下热暴露 +10/s（按 `E` 蒙皮遮头后 +3/s），岩影中 −16/s；判定用头/胸/髋三条真实射线对世界碰撞做遮挡（至少 2 条被挡，0.2 秒迟滞）。在岩影里连续停留 2 秒完成“换影”。热暴露达到 100 会脱力并送回最近安全点（热值回落到 35）。
4. **D 石窗营地**：半圆巨石拱、皮帐、木箱、两处营火与火把（环境与取暖点）。
5. **E 双星台地**：站到圆形石台旁按 `E` 观测，保持不动约 2 秒（前 0.45 秒为停步缓冲）；完成两次观测后进入“短恒纪元·蓝日”，并打开后续目标。
6. **F 巨摆外环**：13 座巨摆严格同相：`angle = sin(t × 0.784) × 0.197`，周期约 8.01 秒。每帧用前后两帧摆球球心做 9 点连续扫掠，对角色胶囊做球–线段距离判定；命中会被冲击尘浪击退并扣体温，4.2 秒内连续命中两次送回最近安全点。靠近 F 时 HUD 显示危险度条、“距中线 x.x s”和安全间隙提示；按当前振幅/球半径，连续安全窗约 2.36 秒（≥ 策划目标 2.2 秒）。外围 `altPatrol` 避摆巡道可绕行。7 个站位共 28 名拉绳甲士与麻绳、滑轮、旗帜就位。
7. **G 王宫洞门**：洞门有半落石闸，站立胶囊（1.76 m）过不去；按 `C` 俯身（默认蹲伏胶囊约 0.8 m 高）走到橙色暖光前按 `E`，每次推进一段，共六段占卜（乱 41 日 → 恒 5 日 → 乱 23 日 → 恒 18 日 → 乱 8 日 → 长恒 3 年 9 个月）。完成后浸泡令下：浸泡湖解冻（水面由冰蓝转青绿，湖内与岸圈浮冰消隐），追随者被移到 H 湖岸等待。
8. **H 干仓湖岸**：西立面长仓、叠涩屋顶、圆形石台、铜环、六级入水石阶、10 捆皮卷、营火/火把与甲士。按 `E` 搬起皮卷（移动速度 ×0.86，角色背负皮卷可见），送到圆形广场按 `E` 卸下；第一捆入仓解锁 H↔F“运卷道”（地图白点线变亮，3D 亮石带出现）。十捆可全部搬完。走到浸泡湖岸边的追随者旁按 `E` 复苏，触发结局：三颗飞星、长夜、第 137 号文明将经历四十八年长夜（可继续自由探索）。

当前目标卡会按顺序引导；八处地标首次抵达都会记入日志并点亮左下 A–H 标记。

---

## 6. 工程结构与实现要点

```text
ThreeBody/
├─ ThreeBody.uproject
├─ Config/                              # 地图/GameMode/渲染/物理/旧式输入轴
├─ Content/Data/
│  ├─ chaoge-world.json                 # 完整可读导出（131,841 高程点）
│  └─ chaoge-terrain.bin                # Float32-LE 高程网格
├─ Source/
│  ├─ ThreeBody.Target.cs / ThreeBodyEditor.Target.cs
│  └─ ThreeBody/
│     ├─ ThreeBody.Build.cs             # Core/CoreUObject/Engine/InputCore/ProceduralMeshComponent
│     ├─ ThreeBody.h/.cpp               # 模块入口与 LogThreeBody
│     ├─ ThreeBodyTypes.h                  # 天象/人物/交互枚举
│     ├─ ThreeBodyMath.h                   # 坐标换算、地形插值、湖形 q、噪声、远山裙边
│     ├─ Generated/ThreeBodyWorldData.h/.cpp  # 导出器生成的只读数据
│     ├─ ThreeBodyWorldDirector.h/.cpp     # 运行时搭建全部地形/建筑/湖/摆阵/火源/光照/人物
│     ├─ ThreeBodyCharacter.h/.cpp         # 第三人称主角、弹簧臂相机、飞行、步态
│     ├─ ThreeBodyPlayerController.h/.cpp  # 输入绑定、地图/鼠标模式、1–8 传送、滚轮缩放
│     ├─ ThreeBodyGameMode.h/.cpp          # 规则核心：天象、换影、热/体温、巨摆碰撞、交互、结局
│     └─ ThreeBodyHUD.h/.cpp               # 纯 C++ Canvas HUD 与可点击全屏路线图
├─ Docs/                                # 中文迁移报告、数据格式、验证报告、预览图
└─ Tools/                               # 导出、预览、验证、构建脚本
```

### 6.1 运行时世界（不使用外部美术资产）

- **地形**：`ThreeBodyWorldData::TerrainHeights`（513×257）按 12×6 = 72 个逻辑块（每块 128 m，对应策划案 128 m 格）生成 `UProceduralMeshComponent`，3 m 网格、约 26.2 万三角面、每块带复杂碰撞；块颜色取导出器按网页 `cgWeights` 口径计算的 72 色（暖赭 / 冷灰 / 霜雪）。
- **远山裙边**：按 `js/chaoge-world.js` 的 `apronY` 与四边放样公式在 C++ 重建（同一整数哈希值噪声），无碰撞、不投影，避免“浮空岛”。
- **双湖**：避热湖 y=26、浸泡湖 y=12.5；96 点 `cgLakeOutline(q=1.19)` 扇面 + 190 块浮冰（湖内 40+54、岸圈 46+50）实例化球体压扁；解冻随 `Thaw` 切换颜色并隐藏浸泡湖浮冰。
- **路线**：7 条路线的实际控制点与宽度；金线、三条替代路线、湖西回营、运卷道生成贴地色带（遇深水段跳过）；绳梯为垂直崖梯（仅地图显示，不生成可步行带）。
- **金字塔**：由导出器按 `js/chaoge-world.js` 原算法重算的 8 层收分 + 外挑檐口网格（140 三角面、底边 82 m、顶高 104 m，最高点 141.6 m），运行时校正朝外绕序并建碰撞；大型圆台基座、洞门石柱/过梁/檐口/暖光/石阶。
- **巨摆与拉绳队**：13 座摆的塔柱、铜箍、横梁、四根吊索、摆球、旗帜全部由基础几何体生成；塔高 = `H×1.08`（17–22.7 m），摆心高度、摆球半径、相位与数据一致。**可追溯玩法调整**：球心绳长由网页版 `-0.772H`（球底离地约 3 m，只能看不能撞）下放到 `-0.922H`，过中线时球底 ≈ +0.001H 贴地，从而让扫掠碰撞真正成立；导出 JSON 同时保留 `bobLocalYSource=-0.772H` 与 `bobLocalY=-0.922H` 并在 `bobAdjustment` 中注明。28 名拉绳甲士为静态造型（未做逐人拉绳动画）。
- **其他**：B 枯树群 13 棵、C 三块带碰撞巨石、D 石窗拱（11 块拱石 + 4 块侧石）、皮帐、木箱、E 圆台/铜环/双星碑与发光星盘、H 干仓/广场/石阶/木桩、7 根旗杆、A 前 150 m 脚印与 3 层石堆路标、260 块冷/暖碎石与 54 块裂谷岩块、22 处火源（5 营火 / 16 火把 / 1 火盆；B 营火唯一初始熄灭）。
- **天象**：`ADirectionalLight`（主光+可移动级联阴影）、`ADirectionalLight`（半球补光，无阴影）、`ASkyLight`、`AExponentialHeightFog`、`ASkyAtmosphere`；颜色/强度/雾密度/日光方向全部来自 `CG_SKY_STATES` 导出值，关闭自动曝光保持四态差异。
- **主角**：`ACharacter` + `UCharacterMovementComponent`（胶囊 34×88 cm、重力 15 m/s²、跳跃 5.5 m/s、步行 4.35 / 奔跑 8.1 / 负重 ×0.86 / 蹲伏 / 53° 可走坡度）。外观由内置 Cube/Sphere/Cylinder/Cone 拼成，腿臂独立枢轴按步幅摆动，负重时显示背负皮卷；相机为 `USpringArmComponent` 7.4 m 过肩偏移 0.42 m，自带球形扫掠避障。
- **HUD**：纯 C++ `AHUD` Canvas 绘制，不依赖 UMG 资产或外部字体文件。地图底图由 `MapColors` 运行时创建 96×48 `UTexture2D`，叠加真实湖泊轮廓、裂谷、金字塔、13 摆、路线、地标和朝向玩家指针。

### 6.2 关键参数对照

| 项 | 网页版 / 策划案 | UE5 实现 |
|---|---|---|
| 外景 / 高程网格 | 1536×768 m / 513×257 顶点，3 m | 同（完整导出，逐点误差 ≤ 5e-5 m） |
| 主线长度 | ≈1.95 km（实际 1946.4 m） | 1946.41 m；导出并生成贴地色带 |
| 八地标 | A(64/180/12)…H(1280/656/16) | 同坐标 / 半径 / 文案，实测标高单独记录 |
| 巨摆 | 13 座，ω=0.784、振幅 0.197、球半径 .077H | 同相位、同摆动；球心 −0.922H 贴地（见上） |
| 火源 | `chaoge-world.js` 实际 `fire()` 调用 22 处 | 22 处全部导出并生成火光/铜盆/火把造型/点光 |
| 双湖 | 避热湖 26 m；浸泡湖 12.5 m（初始冰封） | 同；190 块浮冰；解冻切换 |
| 移动 / 跳 / 负重 | 4.35 / 8.1 m/s，5.5 m/s，×0.86，g=15 | 同（cm 单位换算：435 / 810 / 550 cm/s，重力 1500 cm/s²） |
| 换影 | 头/胸/髋 3 射线，≥2 遮挡，10 Hz，0.2 s 迟滞；+10/+3/−16 | 同（`LineTraceSingleByChannel` 对真实碰撞） |
| 观测 / 占卜 | 2 次观测；沙漏五段 + 长期承诺 | 2 次 × 2 秒；六段按 `E` 推进 |
| 四天象 | 暮 / 寒夜 / 酷热 / 蓝日 | 四套光照、雾、天空、水色联动 |

更细的对照、设计取舍与待办见 `Docs/MIGRATION_REPORT.md`。

---

## 7. 数据导出与验证（可复现）

在 `ThreeBody` 目录下执行：

```powershell
# 1) 从当前 ../js/chaoge-data.js 重新导出（写 JSON / 二进制 / C++ 生成数据）
node Tools\export_chaoge.cjs

# 2) 只校验现有导出是否与重新计算结果逐字节一致（不写入）
node Tools\export_chaoge.cjs --check

# 3) 数据一致性校验（重新读取真实 js/chaoge-data.js 对照全部导出）
node Tools\verify_data.cjs

# 4) 生成 Docs/terrain-preview.png 与 Docs/route-map.svg
python Tools\render_preview.py

# 5) 补齐 C++/PowerShell 的 UTF-8 BOM 并运行工程静态校验
python Tools\ensure_utf8_bom.py
python Tools\verify_ue_static.py

# 一键运行 1–5（不写入导出、不改网页版）：
powershell -ExecutionPolicy Bypass -File Tools\verify_all.ps1
```

导出器无第三方依赖，仅用 Node 标准库；不含时间戳，产物哈希由源文件哈希、工具哈希与内容哈希追踪。`--check` 会重新计算全部 5 个产物并逐字节比较。

### 产物

| 文件 | 说明 |
|---|---|
| `Content/Data/chaoge-world.json` | 完整导出元数据 + 地形高程/地图底色/分块色 + 地标/出生点 + 7 路线 + 双湖与浮冰 + 13 摆与拉绳站位 + 22 火源 + 旗杆/枯树/拾取物/星碑/碎石 + 金字塔网格 + 天象 + 交互数值 |
| `Content/Data/chaoge-terrain.bin` | 513×257 Float32 小端高程（米，行优先 `iz*513+ix`），527,364 字节 |
| `Source/ThreeBody/Generated/ThreeBodyWorldData.h/.cpp` | 与 JSON 同源的 C++ 常量（UTF-8 BOM），运行时零文件 IO、零外部资产 |
| `Tools/export-summary.json` | 计数、路线长度/坡度/阻挡采样与三个 SHA-256 |
| `Docs/terrain-preview.png` / `Docs/route-map.svg` | 审图用预览 |

字段与坐标细则见 `Docs/DATA_FORMAT.md`。

---

## 8. 实测结果与未测范围

### 8.1 已实际运行并通过

| 检查 | 结果 |
|---|---|
| `node Tools/export_chaoge.cjs` | 成功写出 5 个产物；源哈希 `bf250325…`、内容哈希见验证报告 |
| `node Tools/export_chaoge.cjs --check` | 5 个产物全部 `OK`，重新计算结果逐字节一致 |
| `node Tools/verify_data.cjs` | **201 项通过，0 失败**（全部 131,841 高程点与 `chaogeY` 最大偏差 5.0e-5 m；路线/双湖/浮冰/金字塔/巨摆/火源/天象/C++ 数据完整） |
| `python Tools/verify_ue_static.py` | **673 项通过，0 失败**（配置、UHT 头、声明/定义配对、符号引用、输入轴/按键、破坏性笔误、LWC 数值类型、玩法覆盖） |
| `vswhere / MSVC / SDK` 实测 | Visual Studio Build Tools 2022 `17.14.38010.16`（`E:\DevTools\VS2022\BuildTools`）、MSVC `14.44.35207`（cl `19.44.35230`）、MSBuild `17.14.60.43110`、Windows SDK `10.0.26100.0`；详见验证报告 §7 |
| `powershell Tools/verify_all.ps1` | 复跑通过（退出码 0）：导出 5 产物一致、数据校验 201/201、静态校验 673/673，详见验证报告 §7 |
| `powershell Tools/build_ue.ps1` | 退出码 3：优先探测 `E:\DevTools\UE_5.9` 后仍未找到 UE5，按预期报告并给出安装后命令 |
| `powershell Tools/LowSpec.ps1 -DryRun` | 退出码 2：自动候选 `E:\DevTools\UE_5.9`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9`；首选目录缺失，报告所需 `Build.bat`/`UnrealEditor.exe` 缺失；未写入/构建/缓存/启动 |
| 既有网页版保护 | 所有写入都位于新建的 `ThreeBody/`；仓库原有修改与未跟踪文件未被编辑/删除/提交 |

### 8.2 未测（必须说明）

- **UE5 编译未执行**：本机已具备 VS2022 Build Tools / MSVC / Windows SDK 并实测可用，但 `E:\DevTools\UE_5.9` 等位置均无 UE 引擎，无法执行 UBT/UHT 编译，也无法发现 MSVC 实编译错误或 UE 5.x 特定 API 签名差异；`verify_ue_static.py` 只能做规则级静态检查。
- **运行时未启动（引擎未安装）**：未验证 `AThreeBodyGameMode::StartPlay` 世界搭建是否无崩溃、组件顺序/碰撞/性能如何、Shader 与天空大气表现、中文字体在目标引擎默认 Slate 字体下的回退效果。
- **画面未校准**：关闭自动曝光后的方向光/补光/天光/点光强度与雾密度、材质颜色在 UE 中的实际观感均未经截图校准；`BasicShapeMaterial` 的颜色参数与 `SkyAtmosphere` 行为需实机确认。
- **玩法手感未测试**：镜头灵敏度/俯仰方向、角色步态、蹲伏穿门净空、换影阴影是否容易找到、观测停步阈值、巨摆击退与两次命中重置、同伴跟随速度、地图点击命中与 720p/1080p 布局等均需实机试玩调整。
- **性能与打包未测试**：72 块 PMC 碰撞 + 约 134k 顶点的远山裙边 + 数百个基础几何组件 + 22 盏动态点光在目标机器的帧率、Cook/打包（IoStore、内置资产）均未实测。
- **无音频、无存档、无过场回放**：见待办。

详细清单见 `Docs/MIGRATION_REPORT.md` 与 `Docs/VALIDATION_REPORT.md`。

---

## 9. 已知取舍与限制

- **没有原创美术资产**：角色、建筑、植被都是 UE 内置基础几何体的结构化拼装（刻意保持自包含、无外部下载）。这能表达尺度、轮廓、地标辨识和玩法，但达不到网页版 PBR 头模/衣料/皮肤特写级别。
- **巨摆球绳长调整**：为落实“地面扫掠碰撞”，摆球球心从 `-0.772H` 下放到 `-0.922H`；见 6.1。
- **拉绳队静态**：28 人造型、绳、滑轮、旗在位，但不随相位做逐人拉绳动画。
- **室内未实现**：G 王宫长隧道/鼎火大殿/阴阳图，H 干仓内部（网页版亦未开放室内）。
- **部分高层机制简化**：换影只做三射线热暴露与 2 秒入影；没有遮挡物透视剪影；没有耐力/负重攀爬/挂边/翻越/薄冰承重/绳梯放梯；追随者跟随为地面吸附的直线追随，不做 NavMesh 寻路；无触控 UI。
- **地图与字体**：HUD 用 Canvas 自绘中文字符串，依赖引擎默认字体回退（UE 通常带 CJK Fallback）；如目标引擎裁剪字体，需在项目设置里指定中文字体。
- **路线带简化**：替代/解锁路线在 3D 中以连续贴地色带表示（地图上仍按虚线/点线区分），未逐块摆放亮石；绳梯只在数据与地图中保留为垂直捷径。
- **透视/碰撞细节**：装饰碎石、旗帜、火焰、脚印、浮冰等不参与碰撞；主要地形、岩石、建筑、塔柱、摆球碰撞体、石台与山墙均参与碰撞。未做 LOD/流式加载，整图一次性搭建。

---

## 10. 参考

- `../docs/朝歌之路-箱庭式动作冒险策划案.md`
- `../docs/朝歌地图-实现说明.md`
- `../js/chaoge-data.js`、`../js/chaoge-world.js`、`../js/chaoge-app.js`、`../js/pendula.js`、`../js/hearth.js`、`../js/chaoge-water.js`、`../js/chaoge-rocks.js`、`../js/scenery.js`、`../js/models.js`
- `../docs/media/chaoge/terrain.png`、`route.svg`、`heat.png`、`rift.png`、`arrival.png`（仅作为设计参考阅读，未复制到工程内）
