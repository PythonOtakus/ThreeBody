# 朝歌之路 · 网页版 → 独立 UE5 工程迁移报告

> 迁移日期：2026-12-21
> 源：`E:\Projects\ThreeBody` 当前工作区（含未提交的朝歌网页版实现与数据）
> 目标：`E:\Projects\ThreeBody\ChaogeUE5`（独立 UE5 工程）
> 实施方式：单人完成；仅新建/写入 `ChaogeUE5/`；未联网、未安装软件、未访问凭据、未提交/推送。
> **实测边界：数据导出、数据校验、静态校验已实际执行；UE5 编译/启动/运行/截图因本机缺少 UE5 与 C++ 工具链而未执行。**

---

## 1. 环境检查与交付结论

### 1.1 已确认的本机环境

| 检查项 | 结果 |
|---|---|
| 操作系统 | Windows，项目盘 `C:` / `D:` / `E:` 可用 |
| UE5 | **未找到**。常见安装目录、环境变量、Epic 注册表、启动器清单、`AppData\Local\UnrealEngine\5.3`（仅缓存目录）均无引擎 |
| 编译工具链 | **未找到** Visual Studio / vswhere / MSVC / MSBuild / clang / dotnet SDK |
| 非本次创建的 `Tools/LowSpec.ps1` | 创建于 04:18:58，并非本次实施写入；只读 `-DryRun` 显示其默认候选 `E:\UE_5.9`、`E:\Epic Games\UE_5.9` 同样不存在（退出码 2） |
| 可用工具 | Node.js v22.23.5、Python 3.14.10、PowerShell、Git 2.56.1 |
| 既有网页版改动 | 迁移前 `git status` 显示已有 16 个已修改文件和大量未跟踪文件；本次未编辑/删除其中任何一个 |

### 1.2 因此实际完成到什么程度

- **已完成并实测**：真实导出现有 `js/chaoge-data.js` 的完整地形与全部关联场景数据；生成自包含 C++ 数据；写出完整 `.uproject`、配置、可构建形态的 Runtime C++ 模块（世界搭建、角色、相机、碰撞、输入、规则、HUD、交互）；导出/验证/构建脚本与中文文档；数据与静态验证全部通过。
- **未完成（环境所限）**：在 UE5 内编译、运行、实机验证与画面/手感校准。本报告和 README 中所有“运行时会如何”均为基于源码与数据的实现说明，不是实机验收结果。`Tools/build_ue.ps1` 在检测到本机引擎后可直接构建/启动，或按 README 手动执行 UBT。

---

## 2. 文件清单与职责

| 路径 | 行数/大小（约） | 职责 |
|---|---|---|
| `ChaogeUE5.uproject` | — | 模块 `ChaogeUE5`（Runtime），启用 `ProceduralMeshComponent`，关联 `5.9`（可改为实际 5.x 版本） |
| `Config/DefaultEngine.ini` | — | 默认地图 `/Engine/Maps/Entry`、GameMode、重力 -1500、动态光照（无静态光照）、关闭自动曝光/运动模糊 |
| `Config/DefaultGame.ini` | — | 项目信息、打包时强制 Cook Entry 地图与 `/Engine/BasicShapes` |
| `Config/DefaultInput.ini` | — | WASD/方向轴、MouseX/MouseY、旧式轴灵敏度 |
| `Source/ChaogeUE5.Target.cs` / `ChaogeUE5Editor.Target.cs` | — | Game / Editor 构建目标（`BuildSettingsVersion.Latest`、`EngineIncludeOrderVersion.Latest`，兼容 5.3+ 各小版本） |
| `Source/ChaogeUE5/ChaogeUE5.Build.cs` | — | 依赖 `Core, CoreUObject, Engine, InputCore, ProceduralMeshComponent` |
| `Source/ChaogeUE5/ChaogeUE5.h/.cpp` | 少量 | 模块宏与 `LogChaoge` |
| `Source/ChaogeUE5/ChaogeTypes.h` | — | 天象 `EChaogeSky`、人物 `EChaogeFigure`、交互 `EChaogeInteract` |
| `Source/ChaogeUE5/ChaogeMath.h` | 约 230 | 坐标换算、地形插值、`LakeQ`、`WalkableMeters`、`ApronY`、噪声、颜色、摆动相位 |
| `Source/ChaogeUE5/Generated/ChaogeWorldData.h/.cpp` | 约 100 / 1.5 MB | 导出器生成的常量数据，禁止手改 |
| `Source/ChaogeUE5/ChaogeWorldDirector.h/.cpp` | 约 170 / 1,100 | 运行时搭建世界与表现更新 |
| `Source/ChaogeUE5/ChaogeCharacter.h/.cpp` | 约 90 / 470 | 主角、碰撞运动、弹簧臂相机、飞行、外观与步态 |
| `Source/ChaogeUE5/ChaogePlayerController.h/.cpp` | 约 50 / 190 | 输入绑定、地图鼠标模式、地标传送、滚轮、飞行提示 |
| `Source/ChaogeUE5/ChaogeGameMode.h/.cpp` | 约 120 / 1,050 | 规则核心、交互判定、天象、换影、巨摆碰撞、观测、占卜、干仓与结局 |
| `Source/ChaogeUE5/ChaogeHUD.h/.cpp` | 约 50 / 700 | 普通 HUD、全屏路线图、地图命中测试 |
| `Content/Data/chaoge-world.json` | 1.9 MB | 完整导出（可读） |
| `Content/Data/chaoge-terrain.bin` | 527,364 B | 513×257 Float32-LE 高程 |
| `Tools/export_chaoge.cjs` | 约 650 | 可复现导出器（Node 标准库） |
| `Tools/render_preview.py` | 约 300 | 生成审图 PNG / SVG |
| `Tools/verify_data.cjs` | 约 330 | 201 项数据校验 |
| `Tools/verify_ue_static.py` | 约 420 | 673 项工程静态校验 |
| `Tools/ensure_utf8_bom.py` | 少量 | 为 C++/PS1 中文文件补 UTF-8 BOM |
| `Tools/build_ue.ps1` | 约 110 | 探测本机 UE5（含 `E:\UE_5.9` 等候选）、构建、可选 `-game` 启动 |
| `Tools/verify_all.ps1` | 约 31 | 一键运行导出复现/数据/预览/静态校验 |
| `Tools/LowSpec.ps1`（非本次创建） | 255 | 工作期间出现在工程目录内的低配构建 helper；本次未修改/未删除，仅运行了只读 `-DryRun`，其同样报告 `E:\UE_5.9` 缺失 |

实际行数以 `Docs/VALIDATION_REPORT.md` 中的统计为准。

---

## 3. 数据迁移：从只读源到零 IO 运行时

```text
js/chaoge-data.js（只读，SHA-256 记录在产物 meta 中）
        │  node Tools/export_chaoge.cjs
        ▼
chaoge-world.json ──► 人/脚本可读事实源（米；x 东 / z 南 / y 上）
chaoge-terrain.bin ─► Float32-LE 513×257
ChaogeWorldData.h/.cpp（+ UTF-8 BOM）──► C++ 直接编译进模块
        │
        ▼
UE5 运行时：Chaoge::TerrainHeightM / GroundZCm 等用同一三角剖分（对角线 b–d）
X = x·100，Y = z·100，Z = y·100（厘米，点映射一一对应）
```

关键导出项（全部由源数据实际计算，不是手抄近似）：

| 数据 | 来源/算法 | 导出结果 |
|---|---|---|
| 高程网格 | 对 513×257 个 3 m 网格点实际调用 `chaogeY(x,z)` | 131,841 点，高程 4.375–144.622 m；与 `chaogeY` 最大偏差 5.0e-5 m；二进制与 JSON 一致 |
| 地表分块色/地图底色 | 复算网页 `cgWeights`（R 暖赭/G 冷灰/B 霜雪），双湖/裂谷冰带/金字塔暗部纳入地图色 | 72 块色 + 96×48 地图底色 |
| 八地标/出生点 | `CG_REGION_LIST`、`CG_REGIONS`、`CG_SPAWN`（`chaoge-app.js`） | 坐标、文案、半径、实测标高 `actualY`、出生点 `spawnY` |
| 7 条路线 | `CG_ROUTES` | 53 个节点，主线 1946.41 m；带海拔、设计东/北、长度、最大坡度、阻挡采样 |
| 裂谷线 | `CG_RIFT_LINE` | 7 点 + 地表高度 |
| 双湖 | `CG_WATER`、`cgLakeOutline(q=1.19, 96)`、`cgLakeOutline(q=1.0, 72)` | 两湖参数 + 两套轮廓 |
| 浮冰 190 | 按 `chaoge-water.js` 的 40/54/46/50 数量与湖形参数，以独立确定性 LCG 生成位置（未复制其内部私有随机数序列） | 湖内 40+54、岸圈 46+50，全部通过 q/高度校验 |
| 金字塔 | 按 `chaoge-world.js` 的 8 层收分 + 1.018 外挑檐口几何重算（并修复了导出器初版顶点索引错误） | 140 三角面/420 索引，无退化面；顶高 = 地面 +104 m；四角与洞门法线 |
| 13 巨摆 + 7 站位 | `CG_PENDULUMS` + 比例（H×1.08、塔宽 .09H、球半径 .077H） | 含 `bobLocalYSource`（网页 −0.772H）与 `bobLocalY`（UE −0.922H）及原因字段 |
| 22 火源 | 逐条对应 `chaoge-world.js` 中 `fire()` 调用（含 G 洞门由 `pout` 推导的三处） | 5 营火 / 16 火把 / 1 火盆；B 营火唯一 `initiallyLit=false, ignitable=true` |
| 7 旗杆 / 13 枯树 / 3 碎柴 / 10 皮卷 / 2 星碑 / H 追随者点 | `chaoge-world.js` 对应代码段，位置贴合 `groundY` 等效插值 | 含可站立/不在深水/距火堆净空校验 |
| 314 碎石 | 确定性 LCG 按净空规则散布（260 常规 + 54 裂谷），避开路线、地标核心、湖、金字塔 104 m、摆阵、干仓、E 台地 | 全部贴地，校验无侵入路线/金字塔 |
| 四天象 | `CG_SKY_STATES` 原值 | 颜色 RGB、日光方向、强度、雾密度、veil/day 等 |

复现方式：`node Tools/export_chaoge.cjs`；`--check` 会重新计算并与现有 5 个产物逐字节比较（已通过）。

---

## 4. 场景搭建迁移对照

| 网页版元素（`chaoge-world.js` / 文档） | UE5 实现 | 迁移程度 / 说明 |
|---|---|---|
| 1536×768 m 地形、513×257 顶点、3 m 网格 | 72 块 PMC，逐块 3 m 网格 + 碰撞，材质取块色 | 完整数据；视觉为每块单色材质（非多纹理混合） |
| 远山裙边（四边 strip + apronY） | C++ 复算 `ApronY`/noise，4 条 PMC 带状网格 | 几何/高度算法一致；单色雾化，无顶点色雪线 |
| 避热湖/浸泡湖 + 浮冰 + 解冻 | 两片 96 点扇面 + 4 组 ISM 浮冰；`Thaw` 切水色/隐浮冰 | 几何与数量一致；无自定义波动/菲涅尔/折射 Shader |
| 7 条路线贴地带 | 每段 6 m 采样贴地色带；运卷道按解锁显隐；湖面段跳过 | 金/替代/解锁路线 3D + 地图全覆盖；替代线未逐块放亮石，绳梯仅数据/地图 |
| 裂谷崖壁/冰沟/冰瀑/碎石 | 地形自带下切 + 54 块裂谷岩 ISM + 冰沟路线带 | 崖壁/冰瀑实例化装饰未逐一复刻 |
| 实例化岩石 11 类（数千块） | 260 块冷/暖巨石 + 54 裂谷岩 ISM（无碰撞） | 规模缩减以控制运行时组件/三角面；关键巨石（C）有碰撞 |
| A 脚印 150 m / 路标石堆 | ISM 脚印 + 金/旧仓脊线/巡道路标石堆 | 复刻做法与净空条件 |
| B 枯树群、火塘、焦土、碎木 | 13 树（首棵 10.5 m）、焦土盘、炭柴、营火/火把、3 捆可拾碎柴 | 枯树简化为圆柱主干+分枝 |
| C 缩影岩三块倾斜巨石 | 3 个带碰撞旋转椭球体，含碰撞供换影射线 | 实际碰撞遮挡；形状为椭球近似 |
| D 石窗拱（11+4 块）、皮帐、木箱、皮卷、火源 | 基础几何体逐件拼装，石块带碰撞 | 帐篷用两片斜板近似；石拱为 15 个椭球体 |
| E 圆台、双环、两座 6.2 m 星碑、星盘/铜环、基线石刻 | 圆台/铜环(分段盒)/星碑/星盘/铜环/石刻全部搭建 | 铜环无 Torus 基础网格，以事件环段近似 |
| F 13 座巨摆（柱/梁/绳索/球/旗）+ 拉绳队 | 每座 2 柱+4 铜箍+横梁+4 吊索+球+旗；7 站位 28 名甲士+绳+滑轮 | 塔高/相位/半径/拉绳站位一致；拉绳队静态、球绳长调整见 §6 |
| G 金字塔 8 层 104 m + 圆台 + 洞门 + 火光 | 导出网格 PMC 碰撞 + 圆台 + 洞门柱/梁/檐/暖光双层+台阶；新增半落石闸 | 完整轮廓与配色近似；石闸为玩法新增（留 1.68 m 净高） |
| H 干仓（缩放 1.22/1.26/1.22、9 层叠涩、铜脊、扶壁）、广场、石阶、木桩、10 捆皮卷 | 全部按 JS 尺寸×缩放逐块生成；广场/铜环/6 级石阶/木桩；10 皮卷可搬 | 干仓不开放内部（与网页一致，门内暗面封闭） |
| 7 旗杆 + 20 面旗（含 13 摆旗） | 7 根杆+球顶 + 7 旗 + 13 摆旗，Cube 薄片轻摆动画 | 无 GPU 顶点布料，仅整体旋转轻摆 |
| NPC：周文王、追随者、纣王、干仓甲士 + 主角 | 5 个结构化人形（Wenwang/King/Guard 固定或同行，Follower 随剧情从 A 移至 H） | 无骨骼/头模/PBR，外观为几何体风格化 |

---

## 5. 玩法迁移对照

图例：● 网页版已有并迁移；◆ 网页版列为待接入/策划案首章机制，本次在 UE 版中实际实现；○ 仅部分实现/简化；— 未实现（列入待办）。

| 系统 / 机制 | 状态 | 网页版 | UE5 实现说明 |
|---|---|---|---|
| 第三人称行走/奔跑/跳跃 | ● | `chaoge-app.js` 自写速度/重力/碰撞 | `ACharacter` + `CharacterMovement`：435/810 cm/s，跳跃 550 cm/s，重力 1500 cm/s²；45°→53° 可走坡度；55 cm 跨步 |
| 镜头（跟随/过肩/缩放/避障） | ● | 手算目标点，地形高度抬升，缩放 2.6–26 m | 弹簧臂 7.4 m + 0.42 m 过肩 + 球形扫掠避障；滚轮缩放；俯仰 −35°…+72° |
| 地形坡度/深水/边界阻挡 | ● | `cgWalkable` + 圆形障碍推离 | 胶囊与真实碰撞体；`WalkableMeters` 兜底（越界/深水/陡坡回最近安全点）；深水判定 `q<1.32 且地面低于水位-0.3` |
| 地标 A–H 识别与访问记录 | ● | 区域内 HUD 卡片、visited | 最近地标半径判定、HUD 卡片、A–H 八格访问标记、日志 |
| 1–8 地标传送 | ● | `cgGo` 到 `CG_SPAWN` | 相同 8 个出生点、沿主线方向自动对镜头；同伴跟随时会同步到身后可站点 |
| 四天象切换 `T` | ● | 天光/穹顶/雾/水/合成参数 | 方向光+补光+天光+雾+SkyAtmosphere+水色/浮冰联动 |
| 全屏路线图 `M/Tab` + 鼠标点击 | ●（增强） | Canvas 手绘地图、右侧列表可点 | HUD 自绘底图纹理+湖泊/裂谷/金字塔/13 摆/7 路线/地标/玩家指针；鼠标点击地图圆圈或列表；1–8 可用 |
| 飞行观景 `V` | ● | 相机独立飞行、无碰撞、C 下降 | 角色转为无碰撞飞行体、隐藏模型、臂长 0、空格/C 升降、Shift 加速、退出回到可行走地面 |
| 隐藏 HUD `H` | ● | body class 切换 | HUD 跳过绘制并自动关闭地图输入模式 |
| 地标建筑与火光 | ●（风格化） | 详细几何 + 自定义火焰 Shader + 3 点光池 | 内置几何体搭建 + 22 个火焰锥/芯 + 22 个无阴影点光（按 22 火源实际数量） |
| 巨摆同步摆动 | ● | 13 座同相 `sin(t*.784)*.197` | 同公式；`SwingRoot` 每帧旋转、绳/球/旗随动 |
| ◆ 巨摆地面扫掠碰撞与安全窗 | ◆ | 未实现 | 每帧 9 点扫掠球–胶囊线段距离；命中击退+扣体温+4.2 s 连击重置；HUD 危险条/距中线/安全窗；摆球下放至贴地（见 §6） |
| ◆ B 拾柴、蒙皮/点火 | ◆ | 仅场景火塘 | 3 捆可拾碎柴（E），3/3 后营火 E 点燃；B 营火初始熄灭；点燃回温 35；靠近火源 +8/s |
| ◆ 换影（三射线遮挡、热暴露、迟滞、蒙皮遮头、入影 2 s） | ◆ | 未实现 | 头/胸/髋 3 条 `ECC_Visibility` 射线，≥2 命中入影；10 Hz 采样 + 0.2 s 迟滞；酷热 +10/+3/−16；2 s 入影完成；100 脱力回最近安全点 |
| ◆ 体温/鱼干/失温求援 | ◆ | 未实现 | 100 体温；寒夜 −1.2/s、暮 −0.25/s、蓝日 +0.15/s、酷热 −0.1/s；火边 +8/s；R 吃 2 份鱼干各 +45；归零 6 s 后最近安全点苏醒（45） |
| ◆ 双星两次观测 | ◆ | 未实现 | E 启动 2 秒观测，需在石台 18.5 m 内保持静止（0.45 s 停步缓冲后限速 1.6 m/s）；2 次后切蓝日并记日志 |
| ◆ 王宫矮门俯身 + 六段占卜 + 解冻 | ◆ | 未实现 | 半落石闸净高 1.68 m 强制蹲伏；占卜需在门内局部区蹲伏按 E；六段文本来自策划；完成即 `Thaw=1`、切蓝日、追随者移至 H |
| ◆ H 搬卷、卸卷、负重与捷径解锁 | ◆ | 未实现 | 10 捆皮卷逐一拾取/搬运（×0.86、背负可见）/广场卸下；首捆解锁 `unlockTransport`（3D 亮石带与地图白点线同时解锁）；10/10 有完成日志 |
| ◆ 同伴同行与对话 | ◆ | 周文王/追随者固定站位 | A 处 E 开启同行；Wenwang 与 Follower 直线追随（地面吸附、避开深水/陡坡、距离过远时追到身后）；再对话 4 段提示 |
| ◆ 唯一追随者移至 H 与复苏结局 | ◆ | 未实现（网页版只有 A 处站位） | 占卜完成后同一 Follower 根节点移至 H 湖岸；H 按 E 复苏后切寒夜并写入“第 137 号文明 · 四十八年长夜”日志与 Toast；可继续探索 |
| 目标/日志/Toast/坐标/天象 HUD | ●（增强） | 地标卡/coords/天象 | 另加当前目标、最近日志、体温/热暴露条、碎柴/鱼干/皮卷/观测/占卜/解冻/同行、A–H 标记、操作卡 |
| ◆ 状态与规则说明 | ◆ | — | 目标卡按 B→C→E→G→H 顺序推进；阶段切换有 Toast/日志 |
| 音频与音乐、字幕/口型、11 段演出回放、旧档迁移 | — | 网页版有完整旧流程与演出 | 未迁移；见 §9 |
| 垂直攀爬/贴壁横移/放梯、薄冰承重、耐力、翻越/悬挂 | — | 网页版朝歌未实现 | 未实现；列为待办 |
| 室内（长隧道、鼎火大殿、干仓内部） | — | 网页版未实现 | 未实现；列为待办 |
| 触控/手柄、改键 UI、摄影模式、地方音效 | — | 网页部分有触控/摄影（面向旧流程） | 未迁移；键鼠优先 |

---

## 6. 关键设计决策与可追溯调整

1. **不使用外部/项目 uasset，改为运行时程序化搭建**：由于没有 UE 编辑器环境无法生成 `.umap/.uasset`，若依赖编辑器手工摆场景就无法交付可构建内容。本工程改为 `AChaogeGameMode::StartPlay` 时由 C++ 创建全部 Actor/组件，数据来自编译进模块的 `ChaogeWorldData`；打包只需 Cook 引擎内置基础网格。代价是首次加载有搭建开销、材质只能是 `BasicShapeMaterial` 参数化纯色，不能复刻 PBR 多纹理/法线/自定义水面 Shader。
2. **数据自带而非运行时读 JSON**：`Export` 同时写 JSON 与 C++；运行时零文件 IO、不会因打包遗漏 JSON 失败；JSON 保留为可读事实源与校验对象。
3. **金字塔顶点索引修复**：初版导出器把“顶点三元组数组”误按扁平数组除以 3 计算索引，导致 14 个退化/重复面；在未进入 UE 前被 `verify_data.cjs` 的退化三角面检查发现并修复（`base = P.length`），之后 140 个面全部为独立合法三角形。该案例说明数据校验确实发挥作用。
4. **巨摆球绳长下放（有记录的玩法调整）**：
   - 网页版 `pendula.js` 球心在 `-0.772H`，以 H=18.9–22.7 m 计算，球底离地约 3 m；网页版本身没有巨摆碰撞，所以视觉成立。
   - 策划案要求“石球以同一节律掠过地面”“碰撞用摆球半径加角色胶囊半径沿前后两帧球心扫掠”“连续安全窗 ≥ 2.2 s”。
   - UE 版保持：塔高 `H×1.08`、摆心高度 `gy+H`、球半径 `.077H`、角速度 `.784`、振幅 `.197` 全部不变；只将球心绳长改为 `-0.922H`。过中线时球底 = `H + (-.922H) - .077H = +.001H` ≈ 2–3 cm，摆幅极限时抬升约 0.4 m，既不会大幅穿地，又能真实扫过角色胶囊。
   - 导出 JSON 保留 `bobLocalYSource` 并在 `bobAdjustment` 说明；`verify_data.cjs` 同时校验源值与 UE 值、离地间隙与安全窗（由 `|sin φ| ≥ 0.6` 算得连续安全窗 2.365 s）。
5. **四天象与客观冷热**：网页版四天象主要是视觉；UE 版把“酷热”与热暴露绑定，其余天象热值回落；首次进入 C 自动切酷热以便机制可被自然发现；完成观测/占卜切回蓝日以便流程推进，同时 `T` 始终可手动切换（目标提示允许）。
6. **输入方案**：采用 C++ `BindKey` + `DefaultInput.ini` 旧式 `BindAxis`，避免依赖 EnhancedInput 的 `.uasset` 映射文件；在 UE5.3 中旧式输入仍受支持。
7. **HUD 采用 AHUD Canvas**：不生成 UMG 资产，所有界面在 `ChaogeHUD.cpp` 内完成；地图底图以运行时 `UTexture2D` 避免每帧数千个矩形。中文字符串直接写入 UTF-8 BOM 源文件，依赖引擎 CJK 字体回退。
8. **不修改网页版**：UE 工程内所有路径、导出、文档与脚本自包含在 `ChaogeUE5/`。

---

## 7. 验证与证据

- 数据校验：`Tools/verify_data.cjs` — **201 项通过，0 失败**。
- 静态校验：`Tools/verify_ue_static.py` — **673 项通过，0 失败**（含头文件声明↔cpp 定义配对；因此不太可能遗漏成员函数定义）。
- 导出复现：`export_chaoge.cjs --check` — 5 个产物 OK。
- 统一入口：`verify_all.ps1` — 退出码 0。
- 构建脚本实测：`build_ue.ps1` — 退出码 3（未检测到 UE5），输出手动构建命令。
- 完整数值与输出见 `Docs/VALIDATION_REPORT.md`。

---

## 8. 首次在 UE5 中运行的检查清单（按优先级）

以下项目因本机无 UE 无法验证，接手者应逐项确认（多数只需一次短试玩）：

1. **编译**：打开工程或跑 `build_ue.ps1`。重点检查可能的 API 差异点：
   - `UDirectionalLightComponent::SetAtmosphereSunLight / SetDynamicShadowDistanceMovableLight / SetDynamicShadowCascades`；
   - `AExponentialHeightFog::GetComponent()->SetFogInscatteringColor / SetFogHeightScattering`（`SetFogInscatteringColor`、`SetFogHeightFalloff`）；
   - `USkyLightComponent::SetLightColor`；
   - `ASkyAtmosphere` 的 Spawn；
   - `UProceduralMeshComponent::CreateMeshSection_LinearColor` 8 参数重载与 `bUseAsyncCooking/bUseComplexAsSimpleCollision` 可见性；
   - 5.4–5.9 下 Target.cs 的 `BuildSettingsVersion.Latest` 与 `EngineIncludeOrderVersion.Latest` 兼容性；
   - `ChaogeWorldData.cpp` 的 13 万项初始化列表编译耗时/内存。
2. **启动与默认 Pawn**：确认 `/Engine/Maps/Entry` 在目标引擎版本存在、`GlobalDefaultGameMode` 生效、`InitGame` 中生成的 PlayerStart 被使用；若 Pawn 未生成，`StartPlay` 有兜底生成/附身逻辑，但应看日志确认没有 “Failed to find PlayerStart”。
3. **画面基础**：
   - 地形/水面/金字塔绕序是否正确（法线朝上/朝外）；PMC 是否被背面剔除；若不可见优先检查 `CreateMeshSection_LinearColor` 顶点绕序/法线。
   - `BasicShapeMaterial` 的 `Color` 参数是否生效（场景是否呈现暖赭/冷灰/雪色、火焰与暖光）；若所有模型灰白，改用可用的材质参数名或替换为常规 `MaterialInstanceDynamic`。
   - 自动曝光关闭后四套天象亮度是否合适；若过暗/过亮，调整 `ApplySky` 中太阳 `×2.1`、补光 `×1.9`、天光 `×0.55` 与雾密度 `×45` 的系数，并对照 `docs/media/chaoge/*.png` 校准。
   - SkyAtmosphere 在暮/夜/蓝日下是否造成意外过亮/过暗；必要时关闭 `AtmosphereActor` 或切换为自定义天穹。
4. **输入与镜头**：
   - 鼠标 Y 轴方向（README 已给一行反转方法）；
   - GameAndUI 模式下地图鼠标点击、Esc/M/Tab 开关是否正常；若 `WasInputKeyJustPressed` 在 UI 模式漏键，改用 `BindKey`；
   - 弹簧臂与 22 盏无阴影点光下 FPS；如过低，可把点光改为 3 盏就近池化或减少阴影级联。
5. **碰撞与玩法**：
   - 角色是否能稳定站在 72 块 PMC 地形上（无抖动/穿透）；是否会被 `WalkableMeters` 兜底误拉回（E 台地/干仓石阶/木桩等高于地形处）；
   - C 缩影岩阴影是否可在酷热下触发（真实球体/椭球碰撞遮挡与位置关系）；若过难发现，在 HUD/地表加阴影边界提示或微调太阳方向；
   - G 半落石闸：站立被挡、按 C 可过、`UnCrouch` 在闸下被正确阻止、暖光门前可触发占卜；
   - 巨摆：走进摆阵时是否被摆球击中、击退方向/强度是否合理；安全窗是否与视觉一致；
   - 塌缩/失温/连击重置后的落点、镜头与输入是否正常；`PlaceCompanionsNearHero` 的同伴落点是否安全。
6. **HUD 与地图**：
   - 中文是否有方块/缺字（引擎 CJK 回退）；必要时在 `DefaultEngine.ini` 或 HUD 指定中文字体；
   - 1280×720 与 1920×1080 下卡片/提示/地图是否重叠；当前布局按 1280×720 推导，其他宽高比可能需要微调；
   - 地图 `UTexture2D` 创建是否成功（若失败自动退回 4608 个矩形，可能掉帧）；
   - 地图点击命中与面板列表行是否对齐。
7. **打包**：Cook `/Engine/BasicShapes` 与 Entry；如运行时报 `SpawnActor<ASkyAtmosphere>` 或内置基础网格缺失，检查 Cook 日志并补 `DirectoriesToAlwaysCook`。

---

## 9. 待办（按建议顺序）

**P0 · 让工程在真实 UE5 中编译运行**
- 在带 UE 5.3 + VS2022 的机器上编译、修复 API/头文件/生成代码差异；启动 `-game` 跑通 A→H 全流程并截图对照参考图。
- 校准四天象光照/曝光/雾/天空与材质颜色；确认 PMC 绕序与碰撞表现。
- 确认中文 HUD 字体回退与常用分辨率布局。

**P1 · 玩法与体验补齐**
- 修复试玩中发现的镜头、碰撞、蹲伏过门、阴影判定、观测停步、巨摆击打与同伴落点问题。
- 巨摆拉绳队随相位拉绳动画（当前静态造型）；旗帜布料顶点动画（当前整体轻摆）。
- 在 C 区域为阴影安全边提供更清晰的视觉提示（策划要求不依赖亮色油漆，可用地面干湿/边缘箭头/伙伴动作）。
- 地面材质层次：当前每块单色，可用多材质/顶点色材质或导入自制贴图增强暖赭/冷灰/雪/湿岸层次。

**P2 · 策划案完整首章**
- 室内场景：G 长隧道→鼎火大殿→阴阳图/顶孔光斑；H 干仓内部与八夜庆典/雪埋金字塔。
- 垂直动作系统：贴壁横移、抓边上攀、放梯/绳梯解锁、翻越/悬挂/薄冰承重/耐力；需要骨骼动画与锚点数据。
- 双人交互动作（帮扶、递卷、暂存/取回、入水/复苏表演）与多轮对话/字幕/日志系统；五名核心人物独立头模/服装与骨骼动画（可评估转换网页版 `heads.js` 等现有数据，但需编辑器中导入资源）。
- 音频：摆阵低频/号子/绳响/风蚀鞍部/火焰/旁白与基础音效。
- 存档：新版本结构化存档（不直接投放旧坐标），旧首章节点映射到 A–H；失败/安全点/捷径/观测日志持久化。
- 手柄/触控/改键/摄影模式与无障碍选项。

**P3 · 工程化**
- 128 m×72 逻辑格的内容流式/LOD、视觉实例合批（HISM/ISM）与性能预算验收；两档画质。
- 自动化测试：UE Automation/Functional Test 或带 `-nullrhi -game` 的冒烟脚本（启动→世界搭建计数→传送/交互/状态断言）；当前 `build_ue.ps1` 只构建/启动，不自动断言。
- 若后续在编辑器中制作资产，建议把 `ChaogeWorldData` 保留为唯一数据源，避免手工摆点与 `chaoge-data.js` 漂移：可增加“导出 JSON → 编辑器导入/Commandlet 校验”流程。
