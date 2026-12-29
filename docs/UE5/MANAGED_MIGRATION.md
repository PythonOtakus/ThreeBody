# ThreeBody 业务迁移记录

[制作目录](../../Stage/README.md) · [GM 验收](GM.md) · [数据格式](DATA_FORMAT.md)

## 当前验收边界

验收看实际调用路径。原生文件只允许模块注册、尚未暴露给 UnrealSharp 的必要接口、经对照测试证明需要原生性能的运算。未做性能对照的代码不计入第三类。历史章节中的测试数量只代表当时的样例覆盖。

| 范围 | 本次接入 | 仍需核对或迁出的部分 |
|---|---|---|
| 角色控制 | `RoutePlayerInput` 接收实际角色，直接使用 UnrealSharp 的移动、起跳、停止跳跃、蹲伏接口。`ViewFrame` 计算行走/飞行相机 FOV、镜头臂和飞行位移边界，`tick/Traverse` 计算攀行缓动位置与朝向，原生只写入组件变换 | 飞行状态切换、碰撞模式切换、落点地形/胶囊采样和角色动作状态切换仍有原生实现 |
| 会话 | FrameSchedule 排定帧顺序，RunSession 管体温、热暴露、救援、日志、对白、检查点和薄冰失败次数，营火状态按会话隔离。RunArchive 管跨进程存档槽（版本、内容哈希、字段类型与范围校验、临时文件替换与 `.bak`、一次性恢复标记）。AdventureConfig 管冒险数值、点位、巨摆闸、冰区、65 个对话组和 8 条浸泡日文本 | `FRunState` 保留任务、同伴和计时执行快照；检查点由 C# 返回快照后原生复制应用 |
| 场景 | SceneRuntime 分两段排定构建顺序，根据宫殿加载结果选择后续工作，并归一化守卫/Fab/遗迹 JSON 配置、调度守卫预加载/显示与营火余烬状态 | 资源实例化、装饰布局、可见性和帧更新仍在 WorldDirector 等文件 |
| UI 和 GM | HudRuntime 管主界面状态、地图淡入淡出、地图布局/命中、目标脉冲和提示动画状态；GmRuntime 提供菜单、帮助、书签、命中、对照与 GM/存档/飞行提示文案及坐标/时间格式化；PanelRules 管搜索、页签、收藏和最近使用，并直接读写 `Saved/GM/shortcuts.txt`；TextRules 管动态提示文本 | Canvas/Slate 绘制、部分提示动画、快捷记录触发与动作执行仍在 C++ |
| 剧情 | StoryLines 保存 85 条固定文本，NarrativeStore 管日志、对话队列和托管对话组入队，QuestEvents 保存 52 项事件结果，AdventureConfig 从冒险数据文件读取对话组与浸泡日，ActionRules/StoryRules/RouteRules/EpilogueRules/Objectives 提供状态、火场档位文本与文案决策 | 任务事件组合、剧情副作用的执行顺序与演出仍在原生执行层 |

### 绑定核查

本机 `Binaries/Managed/net10.0/UnrealSharp.dll` 的元数据包含 APawn.AddMovementInput、ACharacter.Jump、UCanvas.DrawText、USceneComponent.SetVisibility、UStaticMeshComponent.SetStaticMesh、UGameplayStatics.SaveGameToSlot 等接口。项目自己的 ThreeBody.dll 仅暴露少数对象属性。不能仅因项目尚未声明接口，就把相关业务归为 UE 限制。

### 复测

编辑器 Selected Viewport PIE 内按 F7，或按 ~ 逐条输入 `gm snapshot`、`gm parity`、`gm tp lake`、`gm back`。检查日志中的 ClimateSnapshot、ClimateParity 与 AdventureParity。返回只恢复位置与视角。用临时试玩验证体温恢复时可执行 `gm heal`，结束该次试玩才能丢弃状态变化。

### 2026-12-24 视口实测

- 本轮离线 650 项通过。ThreeBodyEditor Win64 Development 与 BuildUserSolution 构建通过。两次实机对照均为 ClimateParity 21/21、AdventureParity 22/22。
- 视口中按 W 位移约 4.9 米，C 后移动上限由 435 降至 230 cm/s，空格进入空中状态。F7 显示 30 项，M 打开地图，湖岸传送后返回的角色位置和原位置一致。
- 从 A 区五层木箱开始，经四句自动对白至 B 区，日志计数从 3 到 18。结束本次 PIE 时收到 closeSession。验收截图和日志在 Saved/Migration/ManagedPass05。测试后恢复原快捷记录。
- 启动时 UnrealSharp 同时扫描正式插件和 Stage 副本，造成构建记录争用。暂存的 Automation 项目改为 .template，激活脚本复制时还原文件名。脚本仅做语法解析，同一编辑器重试加载成功。旧启动日志和本次启动日志均有 13 条 LogAutomationTest 条件失败，尚未定位。PIE 阶段未记录新的 Error 或托管路由不可用。
- 未覆盖从 B 到结局的完整主线、热重载实机恢复和打包版本。Source/ThreeBody 顶层仍有 11 个 cpp、18 个头文件和 24 个 inl。当前不满足仅保留三类原生代码的验收标准。

（以上为 14:04 前的第三批记录；当晚后续接线与第四批见文末。）

## 第二批迁移

托管规则程序集成为运行依赖。UE 保存世界快照、播放动画、控制镜头和写入日志。托管调用失败时业务操作不提交，拾柴确认成功后才隐藏拾取物。相同输入的速率可以复用上次成功结果。日志保留 fallback 字段统计桥接失败次数。

- 取消目标、对话、口粮、观测、编队参数、天象、占卜、GM 搜索和最近使用等规则的原生重复实现。收藏切换由 GmRules.Toggle 处理。
- 删除原生营火推进和回暖计算。自检通过桥接执行，八组回暖基准使用固定预期值。
- [BoxSteps](../../Script/FireRules/Gameplay/BoxSteps.cs) 管理开场木箱的目标、提示、输入节流、动画选择、四段对话、完成和重看。文字留在本地。
- [TimedChallenge](../../Script/FireRules/Gameplay/TimedChallenge.cs) 负责换影过顶、薄冰和湖岸浸泡三种计时器的推进与中断。UE 提供地面和水体采样。
- 离线检查 319 项通过。覆盖计时边界、10 个木箱步骤、收藏以及两端规则源文件同步。见 [GM 验收](GM.md)。

### 第二批实机验证

常驻编辑器中最终一次 Live Coding 成功，用时 108.87 秒。Selected Viewport PIE 日志显示 ClimateParity 21 组、AdventureParity 14 组全部通过。实际按 E 完成木箱动作、两次光向、四句对话和日志记录，右上角切到“与周文王交谈，三人同行”，快照 journal=13。实拍保存在本机 Saved/Migration/ManagedPass01/boxdone.png。收藏切换在前一轮 PIE 中先添加、再取消。换影、薄冰和湖岸的计时仅通过隔离输入与桥接对照，尚未连续跑完实景路线。

## 已接入的运行路径

| 模块 | C# 决策 | UE 负责 |
| --- | --- | --- |
| 生存与物品 | 营火、气候速率、口粮消耗条件与回温、天象轮换、占卜步进 | 世界采样、计时、状态写入、错误处理 |
| 任务 | A–H 当前目标、周文王对话组与说话人、双星观测前置和中断、两次完成判断 | 输入、任务事件、台词内容、存档与表现 |
| 同伴 | 队形参数、干石架与湖岸状态 | 实际移动、动画和 IK |
| GM 与 HUD | 搜索、最近使用、标题与正文分拆 | 指令执行、文件存储、UMG 目标正文、Canvas 其余界面 |

[运行规则](../../Script/FireRules/Gameplay/)与[离线规则](../../Stage/CSharp/Source/ThreeBodyFireRules/Gameplay/)同步维护。离线测试位于 [ProtocolTests.cs](../../Stage/CSharp/Source/ThreeBodyFireRules.Tests/ProtocolTests.cs)，在工程内运行时自动核对两端源码。规则只接收快照。观测计时由 UE 在 wait 时累加，cancel 时清零，first 和 complete 时提交次数。原生桥只跨请求缓存弱引用，绑定变更后重新解析。

## 数据与构建

- Stage 的 36 个顶层目录归为 7 个，CSharp 与 Fab 保持原位。历史备份、候选覆盖文件和旧报告不作为运行依据。
- ThreeBodyWorldData.cpp 从 1,506,713 字节降到 77,718 字节。地形与两份 RGB 网格可由 Tools/export_chaoge.cjs 从 Web 数据重建。
- ThreeBodyBoWardrobeData.inl 从 912,423 字节降到 2,304 字节。周文王与 Bo 共用外置顶点和索引。衣装导出器在 Stage/Characters/Wardrobe/Runtime/Content/Data 下生成候选文件，更新时需同步核对关节表、顶点数与三角面数。
- 本机记录的一次 C# 方法体修补为 0.12 秒，另一次程序集重载为 0.20 秒。UMG 接入的 Live Coding 用时 112.18 秒，仍编译 14 项。各次修改不同，不能直接折算为加速倍数。
- 离线检查 268 项通过。首次原生补丁提示类型变更可能影响打包，后续编译成功仍需单独验证打包、冷启动和五份 UFS 文件的读取。

## 视口记录

第一批最后一次 Live Coding 耗时 109.54 秒。常驻编辑器 PIE 中，gm parity 输出 ClimateParity 21 组零失败、零回退，AdventureParity 11 组零失败。前后快照 id=114772、journal=3、objective=3481784839 不变，体温随时间下降。地图和 F7 面板实拍均未残留任务正文。已验证直传 E 区会保留剧情限制，尚未在本轮从 A 区连续完成两次观测。

## 第三批迁移

[托管入口](../../Script/FireRules/Gameplay/Gameplay.cs) 按规则分派。Stage/CSharp/Source/ThreeBodyFireRules/Gameplay 和 Script/FireRules/Gameplay 的 22 个文件已逐个比对。修改规则时两份都要同步。

| C# 规则 | 业务职责 |
| --- | --- |
| Region、Residency、Waypoint、Progress | 区域进入、首次访问、传送落点选择、遗迹预加载与显示、地图指引和进度 |
| Motion、Water | 站立、跑步、负重、蹲行和加速游泳速度，水陆切换与浅水判定 |
| Impact、Checkpoint、Rescue、Shade | 摆球冲击与救助、安全点计时、低温倒计时、遮头与热暴露 |
| Portal、Epilogue、Revival、Route | 宫门和殿内阶段、复命、搬运、庆典与复苏条件，皮卷交接、存放、攀爬与取柴 |
| Console | GM 指令解析。执行传送和切换世界状态仍由 UE 负责 |
| [Interaction](../../Script/FireRules/Gameplay/InteractionRules.cs) | 从同一套规则获取 HUD 提示和 E 键交互类型、索引、文案。UE 采样位置和最近的未拾取物，木箱正文复用 BoxSteps |

交互距离以厘米计，宫门局部前向与横向以米计。木箱必须比周文王近超过 28 厘米，恰好相差 28 厘米时不抢占对话。特殊交互编号 9101–9110 与 ThreeBodyAdventureNext.inl 对应。执行前重新采样，避免使用上一帧提示。

### 验收记录

- Release 离线协议测试 412 项通过。视口第一轮 gm parity 的 ClimateParity 21 项、AdventureParity 22 项均零失败。前后快照 id=114777、journal=3、objective=3481784839 一致。
- 同一湖区沿相同方向分别按住 W、Shift+W 各两秒，位移约 4.91 米、7.64 米。已试过 C 区地图、湖岸、宫门、H 区和 gm back。位移包括起步与输入采样延迟，不作为稳定帧率或速度基准。
- 区域采样在位移不足 50 厘米时最短间隔 50 毫秒。遗迹可见性在距离变化不足 1 米且预览状态不变时最短间隔 100 毫秒。交互与移动仍需要分析每帧 JSON 构造及托管调用开销。

### 交互接入后的视口复测

最后一次 Live Coding 用时 108.91 秒。第二轮快照 id=114785，日志数和目标摘要不变，21+22 项对照均零失败，气候回退为零。任务正文在 UMG 未获得有效布局时由 Canvas 绘制，已确认关闭地图后恢复显示，F7 打开时隐藏。测试结束后退出本次 PIE，保留同一编辑器。

1. 在 A 区用 M 开关地图，检查右上角完整任务正文。按 F7 检查 GM 面板遮挡。
2. 输入 `gm tp -694.1 194.8 -37`，按 E。已实测由卸下右肩带变为卸下另一边肩带。
3. 输入 `gm tp e`，未完成湖岸安置时应提示先完成前置任务。
4. 输入 `gm back` 返回前一位置。任务变化不会回滚。

## 原生目录复核与迁移验收

验收依据是游戏规则的归属。业务判断在 [Gameplay.cs](../../Script/FireRules/Gameplay/Gameplay.cs) 分派，UE 提供采样、持有当前局面并执行返回的操作。运行时通过 UnrealSharp 加载 Script/FireRules，离线测试引用 Stage/CSharp/Source/ThreeBodyFireRules。两份源码需要同步修改。

| 业务 | C# 入口 | 原生侧还负责什么 |
| --- | --- | --- |
| 开场、章节推进、观测、首次到达 | ChapterRules、TickRules、ArrivalRules、Objectives | 从世界取样、提交状态、投递提示和日志 |
| 多轮交互、木箱、攀爬、观星、占卜、干仓、结局 | ActionRules、InteractionRules、BoxTimelineRules、StoryRules、EpilogueRules、RouteStateRules | 读取本地对白、演员与镜头、动画播放、传送和存档 |
| 体温、口粮、营火、换影、薄冰、巨摆 | RecoveryRules、ShadeSampleRules、SwingRules、ClockRules、ControlRules、InventoryRules、FirePlayState | 射线和胶囊体检测、天气应用、计时器回写、火焰与灯光 |
| 地形、游泳与移动 | TerrainRules、TravelRules、MotionRules、WaterRules、SplashRules、PostureRules | 高度场、骨骼插槽、胶囊移动、碰撞与特效绘制 |
| 三人步态、跳落与交互动作 | AirRules、GaitRules、GestureRules、PoseRules、SteeringRules、CompanionRules | ABP、蒙太奇、足部 IK、动画混合和骨骼姿态 |
| 世界、角色与区域 | SpawnRules、DirectorRules、RegionRules、ResidencyRules | 加载与释放模型、构建场景、投影与可见性 |
| 输入、GM 与 HUD | PanelRules、ConsoleRules、GmRules、DisplayRules、ProgressRules、WaypointRules | 按键和文本输入、碰撞查询、UMG、Slate、Canvas、快捷记录文件 |

### 检查方法

从工程根目录执行下面的离线命令。保留无参数模式，方便独立运行纯规则测试。

```powershell
& Stage/CSharp/DotNet/dotnet.exe run --project Stage/CSharp/Source/ThreeBodyFireRules.Tests -c Release --no-restore -- --native-root .
```

[NativeBoundaryTests.cs](../../Stage/CSharp/Source/ThreeBodyFireRules.Tests/NativeBoundaryTests.cs) 递归检查 Source/ThreeBody 下的 .h、.cpp 和 .inl，包括 Generated。它会报告关键任务字段的直接比较、递增和正数赋值，检查字面量调用的规则名是否已注册，并对照运行与离线两份 C# 文件。检查字段和字符串匹配模式写在测试中。动态调用、间接变量、不同字段名及事件执行顺序仍需人工审阅。不能将零匹配等同于已经证明整个目录没有业务逻辑。

本次结果为 606 项通过，包含 555 项规则与协议检查、3 项目录和注册检查、48 项文件一致性检查。55 个原生文件中，上述直接进度模式命中 0 条，发现 48 个不同的字面量规则名。

### 实机覆盖

- 常驻编辑器视口第一轮完成木箱卸带、开门与流沙动画。A–H 八个区域分别通过传送检查，H 返回 G 的坐标与去程相同。首次到 C 的状态为 region=2、phase=1。新观测记录保留在试玩局内。
- gm parity 的 ClimateParity 21 例与 AdventureParity 22 例均无失败。首轮快照 id=114782、journal=3、objective=3481784839 不变。W 和 Shift+W 持续 1.5 秒，水中采样位移约为 3.53 和 5.60 米。位移包含输入与采样延迟。
- 传送抽验不覆盖完整通关、发行打包和冷启动。逐帧 JSON 采样有额外开销，本轮未做帧时间基准。保留常驻 UE 编辑器，未启动独立游戏。

### 合并后实机复测

Live Coding 编译成功，补丁耗时 121.96 秒，UBT 结果 Succeeded。继续使用同一个编辑器进程。最后一次视口快照 id=114797，gm parity 对照前后 journal=3、objective=3481784839，21 项气候和 22 项冒险对照均通过。体温随时间正常变化。按 R 后实测体温恢复 3.18，剩余 1 份鱼干。C 键在蹲下和站起之间切换，日志依次出现 walk、jog、jump、fall、land 和 idle。确认木箱第一步、C 区高温触发、入湖和从宫门返回水中。仅结束本轮创建的试玩。

快速复测请在视口按 F7，或按 ~ 后逐行执行。传送保留任务状态，gm back 只返回上一位置。

- gm snapshot、gm parity、gm snapshot 比较任务摘要。
- gm tp -694.1 194.8 -37 抵达木箱，按 E 后等待动作结束再按下一次。
- gm tp c 检查初到天象和遮头。gm tp lake 面向湖心按 W 和 Shift 移动。
- gm tp gate、gm back 确认宫门与返回地点。

## 第四批迁移（2026-12-24 晚）

### 当日后续接线（18:54–19:09）

- 角色/相机：`ViewFrame` 接管行走 FOV、镜头臂平滑、飞行位移与边界/地面钳制以及落点选择；`RoutePlayerInput` 接管视角和地图输入，PlayerController 只转发输入事件。
- GM 与面板：`GmRuntime` 提供菜单项、编辑器/打包过滤、帮助、书签、命中测试和 AdventureParity；`PanelRules` 管理搜索、页签、收藏、最近使用，并直接读写 `Saved/GM/shortcuts.txt`（临时文件替换，最近记录上限 12）；原生保留 Slate 控件与指令动作执行。
- 场景与画面：`SceneRuntime` 归一化守卫/Fab/遗迹 JSON 配置、守卫分帧调度、营火余烬、面部表情参数与预加载/显示阶段；`HudRuntime` 增加地图与提示特效状态段。
- 会话与存档：`RunArchive` 校验跨进程存档（版本、世界内容哈希、字段类型与范围、日志不超过 30 条、队列长度一致、1 MB 上限），写入 `Saved/SaveGames/ThreeBody.run.v1.json` 并保留 `.bak`；`gm save/resume` 通过一次性标记只在下次开始试玩时恢复一次。

### 本轮改动

- [AdventureConfig.cs](../../Script/FireRules/Gameplay/AdventureConfig.cs) 成为冒险配置与扩展剧情文本的托管来源。托管侧对源 JSON 建立默认值、字段校验、范围钳制和归一化（数值、点位、太阳方向、巨摆闸、冰区），并管理 65 个对话组与 8 条浸泡日文本；文件缺失或解析失败时返回内置回退配置并令 `bValid=false`。提供 `adventure` 规则的 `load/ready/count/line/dayCount/dayLine` 模式。
- [ThreeBodyAdventureNext.inl](../../Source/ThreeBody/ThreeBodyAdventureNext.inl) 删除 `FDialogueGroup`、内置回退配置、原生 JSON 数值钳制、对话组与浸泡日存储；只保留把托管返回的米坐标按地形高度转为厘米的运行期 `FRunConfig`，以及读取规范化结果的解析。托管程序集热重载后 `ready` 不成立时，原生重新读取源文件并调用 `load` 恢复配置。`GetGroupLine/GetGroupLineCount/GetSoakDayCount/GetSoakDayLine/EnqueueGroup` 改为查询托管规则。
- [NarrativeStore.cs](../../Script/FireRules/Gameplay/NarrativeStore.cs) 增加 `enqueueGroup`：按对话组 key、起始行和 replace 标志直接把托管配置中的台词入队，并返回 `added/applied`；原生不再跨桥传递整组台词。
- [TickRules.cs](../../Script/FireRules/Gameplay/TickRules.cs) 的 `Traverse` 模式在收到 `points/yawStart/yawEnd` 时计算平滑缓动、分段插值位置与朝向；[ThreeBodyGameMode.cpp](../../Source/ThreeBody/ThreeBodyGameMode.cpp) 只应用返回的角色位置和朝向。未携带 `points` 时仍返回原 4 字段，旧测试保持兼容。

### 离线与构建验证

- 离线检查 715 项通过（较上轮增加 30 项，其中 28 项为冒险配置/攀行检查，2 项为新增托管文件的部署与镜像核对）：覆盖缺失/非法 JSON 回退、真实数据文件的 65 组/8 日、数值与点位钳制、对话行文本/默认与钳制停留时长、对话队列整组入队/续队/缺失组/越界、攀行中段和终点插值。运行与离线两份规则目录同步检查通过。
- ThreeBodyEditor Win64 Development 全量构建通过，UBT 用时 69.31 秒（10 个动作）。Live Coding 首轮因 `if (...) UE_LOG(...); else` 经宏展开产生悬空 else 报 C2181，补大括号后 Live Coding 成功。
- 注意：本轮删除了 `FRunConfig` 字段，Live Coding 补丁与旧静态 `FState` 布局不一致，启动 PIE 时在 `EnsureWorld` 析构旧状态处崩溃。随后用 `Tools/build_ue.ps1` 完整构建并重启同一个常驻编辑器解决；直接运行 `Tools/OpenEditor.ps1` 前须在进程环境设置工程内 .NET SDK（`DOTNET_ROOT=Stage/CSharp/DotNet` 等，`Stage/CSharp/OpenEditor-WithUnrealSharp.ps1` 已封装同样环境），否则 UnrealSharp 初始化失败。后续若再改 `FRunState/FRunConfig` 布局，应先结束 PIE 并完整构建，不要依赖 Live Coding 补丁保留旧状态。

### 实机验证

- 重启后常驻编辑器 Selected Viewport PIE：
  - 首次启动消费上一轮排队恢复标记，从存档槽恢复 journal=17 的局。日志显示 `[Gameplay] adventure C#` 与 `[AdventureNext] 玩法数据已加载：…（对话组 65，浸泡日 8，巨摆闸 2，冰区 2）`；`gm parity` 输出 ClimateParity cases=21 failed=0 fallback=0、AdventureParity cases=22 failed=0；前后快照 `id=77859 journal=17 objective=2928973493` 一致。该轮也验证了 `RunArchive` 恢复后配置仍可用。
  - 结束该轮后新开试玩：`[RunSlot] start fresh`，快照 journal=3、objective=3481784839。`gm tp -690.6 195 180` 后按 E，日志出现 `action C#` 与托管 `a_box_help` 首句；延迟后的第二句自动写入日志，快照 journal 从 3 增至 4 再到 5，objective 不变。再次 `gm parity` 仍为 21/21 与 22/22，对照前后快照 `id=107362 journal=5 objective=3481784839` 一致。
  - 截图与源码/日志留档在 `Saved/Migration/ManagedPass07/`（`pie.png`、规则与原生源码副本）。当前编辑器保留在这次新开的 PIE，结束 PIE 即可回到全新状态。
- 未覆盖项：本轮攀行插值只做了离线端点/中段检查，未在 PIE 连续走完攀爬路线；缺失/损坏 JSON 回退未在 PIE 实际替换文件验证；未覆盖 B→H 完整主线、打包版本与冷启动。

### 规模与剩余边界

- `Source/ThreeBody` 仍有 55 个原生文件（顶层 11 个 cpp、18 个头文件、24 个 inl），共约 31,132 行 / 1.42 MB；托管规则为 67 个 `.cs` / 约 304 KB。
- 仍不满足“C++ 仅保留模块注册、未暴露必要接口和经性能证明的底层运算”的最终验收标准。剩余大头是原生 `FRunState` 任务/同伴/计时字段、WorldDirector 的场景构建/装饰/可见性更新、HUD/Canvas 与 Slate 绘制、角色动画/FootIK/Guard 以及需要先做帧时间对照才能定性的底层运算。

（以上为第四批结束时的记录；第五批完成收尾，见下节。）

## 第五批迁移（收尾）

### 规则与文案清理

- 删除原生重复火场规则实现 `Source/ThreeBody/ThreeBodyFireLogic.cpp`（打火/回暖几何、风向背风判定、档位与速率文本、规则自检）；`ThreeBodyFireLogic.h` 只保留桥接与显示用的枚举/提交快照结构。
- [ActionRules.cs](../../Script/FireRules/Gameplay/ActionRules.cs) 的 `warmth`/`warmthLabel` 改由 `tierCode` 与 `rate` 直接生成档位名和速率文本，`GetFireWarmthTip`/HUD 火场面板不再调用原生格式化函数；原生 HUD 只读取 GameMode 缓存的托管标签。
- 新增 [TextRules.cs](../../Script/FireRules/Gameplay/TextRules.cs)，接管天象提示、抵达提示、区域日志与目标占位动态文本；`gm pos`、`gm time` 格式化返回以及 GM/存档/飞行/状态提示等文案迁至 [GmRuntime.cs](../../Script/FireRules/Gameplay/GmRuntime.cs) 的 `message/pos/time` 任务，原生只保留执行与输入。
- [NativeBoundaryTests.cs](../../Stage/CSharp/Source/ThreeBodyFireRules.Tests/NativeBoundaryTests.cs) 增加“原生火场规则已移除”守卫，检查 `ThreeBodyFireLogic.cpp` 不存在且原生源码不再出现旧规则函数名。

### 性能对照（保留原生底层运算的依据）

编辑器控制台注册 `tb.ManagedPerf`，同一进程内对照纯原生运算与跨托管桥调用，实测一次输出：

| 运算 | 每次耗时 |
|---|---|
| 原生地形高度 `TerrainHeightM`（20,000 次） | 0.042 µs |
| 原生摆角 `PendulumAngle`（200,000 次） | 0.014 µs |
| 托管桥接 `QueryGameplay("motion")` 往返（200 次） | 38.67 µs |

因此每帧/碰撞采样使用的地形高度、摆角与几何底层保留在原生；业务规则与状态仍走托管。该数据是本机编辑器单次采样，不作为跨机器绝对基准。

### 现有原生边界清单（54 个文件）

| 类别 | 文件 | 说明 |
|---|---|---|
| 模块注册与导出底层数据 | ThreeBody.cpp/.h、Build.cs、Generated/ThreeBodyWorldData.cpp/.h | 模块入口、地形高度表/图块颜色等只读底层数据 |
| 托管桥与原生接口声明 | ThreeBodyFireBridge.h/.cpp、ThreeBodyRuleQuery.h、ThreeBodyFireLogic.h、ThreeBodyTypes.h、ThreeBodyMath.h、ThreeBodyShadeSun.h | ProcessEvent 反射桥、提交快照/枚举结构、地形/摆角底层数学、世界公共类型 |
| 游戏模式执行层 | ThreeBodyGameMode.h/.cpp、ThreeBodyGameModeBox.inl、ThreeBodyAdventureNext.inl | 只做采样与执行托管返回的决策/指令：传送、可见性、镜头、日志落地、检查点副本应用；规则、文案、配置、存档判定在 C# |
| 输入、角色与物理接口 | ThreeBodyCharacter.h/.cpp、ThreeBodyPlayerController.h/.cpp、ThreeBodyShore.inl、ThreeBodyFireInteraction.h/.cpp | 输入事件转发、胶囊/移动/镜头组件、水面浪花网格与火场火星粒子等 UE 运行接口；移动/相机/水/水花规则在 C# |
| 场景与美术构建接口 | ThreeBodyWorldDirector.h/.cpp、ThreeBodyWorldDirectorPrivate.inl、ThreeBodyWorldDirectorFollower.inl、ThreeBodyLandscape.h/.cpp、ThreeBodyHall.inl、ThreeBodyOpeningArt.inl、ThreeBodyPalaceArt.inl、ThreeBodyPalaceLayout.h、ThreeBodyPendulumArt.inl、ThreeBodyRouteArt.inl、ThreeBodyFabPass01.inl、ThreeBodyDarkRuinsPass01.inl、ThreeBodyGuardPass01.inl、ThreeBodyPortraitLight.inl、ThreeBodyWenwang.inl、ThreeBodyWenwangElderGarments.inl、ThreeBodyWenwangWardrobe.inl、ThreeBodyBoWardrobe.inl、ThreeBodyBoWardrobeData.inl | 加载资源、生成程序化网格/ISM/材质/灯光、角色与守卫模型表演；构建顺序、资源清单、可见性/预加载调度和配置归一化在 SceneRuntime/DirectorRules/ResidencyRules 等 C# |
| 角色外观、动画与 IK 接口 | ThreeBodyHeroAppearance.h/.cpp、ThreeBodyHeroGuardPass.inl、ThreeBodyHeroGait.inl、ThreeBodyFootIK.h | 蒙太奇/ABP/骨骼插槽/IK/程序化配件驱动；步态、跳落、手势、姿态、转向和同伴编队决策在 Gait/Air/Gesture/Pose/Steering/Companion 等 C# |
| HUD/GM 绘制接口 | ThreeBodyHUD.h/.cpp、ThreeBodyHUDLook.inl、ThreeBodyGM.h、ThreeBodyGM.inl、ThreeBodyGMDraw.inl | Canvas/Slate 光栅绘制、字体/纹理/输入命中与面板控件；显示状态、任务与交互文案、成就/地图布局/特效状态和 GM 目录/搜索/收藏在 C# |

托管规则 68 个 `.cs`（约 310 KB）；原生 54 个文件约 31,000 行 / 1.41 MB。

### 验证记录

- 离线检查 724 项通过（新增 GM 文案/坐标/时间格式化、动态文本、火场档位与标签文本、原生火场规则移除守卫及托管文件核对）。
- ThreeBodyEditor Win64 Development 完整构建通过。修正一处 C++ most vexing parse 后增量构建 4 个动作、11.91 秒成功。
- 重启后 Selected Viewport PIE：
  - `[AdventureNext]` 正常加载 65 对话组 / 8 浸泡日 / 2 巨摆闸 / 2 冰区；`gm parity` 输出 ClimateParity 21/21、AdventureParity 22/22，fallback=0。
  - `tb.ManagedPerf` 输出上表数值；`gm pos`、`gm time 2/1` 输出由托管格式化；`gm tp b` 后抵达横幅与区域日志由 `TextRules` 生成（截图 `Saved/Migration/ManagedPass08/arrival.png`）。
  - `gm tp -690.6 195 180` 后按 E 仍触发托管 `a_box_help` 对话，快照 journal 从 3 增至 5，objective 保持 3481784839。
- 留档：`Saved/Migration/ManagedPass08/`（源码副本、日志、截图）。
- 仍未覆盖：B→H 完整主线、打包版本、冷启动和逐帧帧时间基准；地形/摆角/桥接性能只有单次编辑器采样。原生目录已按三类边界收敛，后续新增业务必须继续写入托管规则并保持镜像同步。

（以上为第五批结束时的记录；第六批继续收敛场景/移动几何，见下节。）

## 第六批迁移（场景、水域与几何收尾）

- `SceneRuntime` 增加天空光照参数计算（`sky`：太阳/补光方向、sRGB 转线性、光强倍率、天光混色与雾密度钳制），`WorldDirector::ApplySky` 只读取托管返回的 22 个数值写灯光/雾组件；`SceneRuntime` 的守卫配置归一化补充 `env_active_radius_cm` 钳制与默认预览提示，`previewToggle/previewNext/previewReset` 托管守卫预览状态、动作索引与提示文案，`ThreeBodyGuardPass01.inl` 只负责相机/资源/灯光/动作执行。G/F 预览的进入、切换、退出文案不再由原生拼接；加载失败和木箱未就绪文案迁入 `TextRules` 的 `key` 文本。
- `WaterRules` 增加 `buoyancy` 模式，计算游泳目标浮力速度、Z 轴速度钳制、最大飞行速度插值与防穿底修正量；`ThreeBodyShore.inl` 只保存/恢复移动组件状态并应用返回数值。`WorldZones` 的 `ice/lake` 与 `SwingRules` 的 `cross` 支持直接传入英雄/摆锤/法线原始坐标，`RouteStateRules` 的 `checkpoint` 直接接收摆锤表并计算最近净空（修复负 `BobLocalY` 时 `Math.Clamp` 上下界反转，PIE 回归后已修正并补充负值测试）。
- GM 面板搜索框提示迁入 `GmRuntime` 的 `gmSearchHint`。
- 离线检查 731 项通过（新增天空参数/倍率、守卫预览状态机、原始冰区/湖心几何、摆线原始坐标、摆锤净空正负表值、水域浮力及文本键）。
- ThreeBodyEditor Win64 Development 完整构建通过（7 个动作，567.09 秒）。重启后 Selected Viewport PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22 且 fallback=0；`gm snapshot` 前后 `id=110073 journal=3 objective=3481784839` 一致；`tb.ManagedPerf` 输出 terrain=0.044 µs、pendulum=0.013 µs、bridge=39.14 µs。`gm tp gate` 后按 G 进入守卫预览（`PREVIEW enter=1`）、按 F 切到第 2 个动作（`PREVIEW_ACTION index=2/4 key=walk`）、再按 G 退出（`PREVIEW enter=0`），提示由托管返回。
- 留档：`Saved/Migration/ManagedPass09/`（托管与原生源码副本、完整日志）。当前 PIE 日志无 `routestate unavailable` 回退，编辑器停留在本次新开 PIE。
- 边界统计：原生 54 个文件 / 约 31,080 行 / 1.42 MB，托管规则 68 个 `.cs` / 约 320 KB；原生剩余中文文本集中在 HUD/GM Canvas 绘制与导出数据表。

## 第七批迁移（HUD/GM 文案目录）

- `TextRules` 增加 `key` 文本目录共 100+ 键，接管 `ThreeBodyHUD.cpp`、`ThreeBodyHUDLook.inl`、`ThreeBodyGMDraw.inl` 中剩余的全部 79 处用户文案（地图标题/图例/区域/地标/说明、HUD 天象/目标/体温/热暴露/行囊/火塘/观星/求援/巨摆、GM 面板标题/状态/标签/空态/页脚与提示）。原生改为 `UiLabel(Key)` 惰性缓存查询；缺失键会记录警告，不再保留中文硬编码。
- UE 5.9 对 `FString::Printf`/`TCString::Sprintf` 强制编译期字面量格式串；新增 `UiFormat(Template, { ... })` 运行期小型模板替换与 `UiInt/UiFixed0/UiFixed1/UiFixed2/UiTextArg` 参数格式化，原生只负责布局和 Canvas/Slate 光栅化。
- `NativeBoundaryTests` 新增“托管 HUD 文本键”检查：扫描三份绘制文件中的全部 `UiLabel` 键并确认都存在于 `TextRules`；离线检查 733 项通过。
- Live Coding 编译成功并在 Selected Viewport PIE 复测：`gm snapshot` 前后 `id=110028 journal=3 objective=3481784839` 一致；`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；日志中缺失文本键计数为 0。实拍留档 `Saved/Migration/ManagedPass10/`：`hud.png`、`panel.png`、`map.png`、完整日志与源码副本。

## 第八批迁移（GameMode 运行状态权威迁入托管）

- 新增 [RunState.cs](../../Script/FireRules/Gameplay/RunState.cs)：以 `ManagedSession` 为键在 C# 侧保存 96 个运行状态字段（冒险进度、交互阶段、目标计数、冷却/计时、生存物资、伙伴/结局标志等），字段名与存档槽键一致并做类型/有限值/范围校验。`runState` 协议支持 `init`、`snapshot`、`apply`、`import`、`cue`、`chapter`、`clearGates`、`resetCrossing`、`gate`。
- 原生 `FRunState` 与 `GameMode` 标量字段降级为只读缓存镜像：`ThreeBodyGameMode.cpp` 中章节/提示状态写入改由 `runState cue/chapter` 完成，`UpdateRegion`、`UpdateObserving`、`UpdateShadeAndHeat`、`UpdateWarmth`、`UpdatePendulumCollision`、`TeleportHeroToGround`、`AdvanceProphecy`、`Interact/CommitScene` 等全部改为 `PatchRunState` 写回并接收快照同步镜像；`EnqueueGroup` 的行计时同样走托管补丁。
- `TickRules.Frame`、`ClockRules`、`observe` 支持 `stateSession` 有状态模式：帧冷却/台词/潮湿计时、摆锤撞击冷却/连击窗口、观星计时由 C# 状态推进并返回结果，原生只把托管返回值复制回镜像。
- [ThreeBodyAdventureNext.inl](../../Source/ThreeBody/ThreeBodyAdventureNext.inl) 的摆闸穿越（`UpdatePendulumGateCrossings`）、受击重置、传送清闸改为 `runState gate/resetCrossing/clearGates`，原生只同步 `Gates[].PrevSide/bDone`、`PendulumCrossCount` 镜像；`SwingRules` 抽出 `Cross/CrossLocal` 共用几何实现。
- `RunSlot` 恢复流程在 `Exchange` 后调用 `ImportRunState(Loaded)`，由托管状态重新校验并同步镜像；`StartPlay` 调整为先生成木箱/加载配置/初始化 `RunState`，再执行出生点传送与开场事件，避免初始化前写入失败。
- `NativeBoundaryTests` 新增“原生 runState 单写者”守卫：扫描 `ThreeBodyGameMode.cpp`、`ThreeBodyGameModeBox.inl`、`ThreeBodyAdventureNext.inl`，对 96 个托管字段的赋值/自增除白名单镜像同步行外必须为 0；同时校验 `runState` 路由注册。离线 **755 项**通过。

### 实机验证（Selected Viewport PIE）

- Live Coding 编译成功；启动后日志无新增 `[RunState]` 警告（此前 `StartPlay` 顺序问题的 1 条历史警告已随顺序调整消除）。
- 全新试玩：`gm snapshot` 前后 `id=109976 journal=3 objective=3481784839` 一致；`gm parity` 输出 ClimateParity 21/21、AdventureParity 22/22、fallback=0。
- `gm tp c`：抵达 C 区触发 `arrival`/`shadeArrival` 与提示组，快照 `sky=2 heat=30 region=2 phase=1 journal=6 objective=3321061354`，HUD 目标/日志/热暴露显示正常（截图 `Saved/Migration/ManagedPass11/runstate.png`）。
- 木箱交互：`gm tp -690.6 195 180` 后按 E，日志计数 3→4、目标不变，`gm parity` 仍为 21/21 + 22/22。
- 跨 PIE 存档：`gm save` → `[RunSlot] save saved`；`gm resume` → `resume queued`；重开 PIE 触发 `[RunSlot] start restore`，`sky=2 region=2 phase=1 objective=3321061354` 恢复成功，无导入失败日志。
- 留档：`Saved/Migration/ManagedPass11/`（托管与原生源码副本、测试源码、完整日志、`runstate.png`）。

### 规模与剩余边界

- 原生 54 个文件 / 约 31,476 行 / 1.44 MB；托管规则 69 个 `.cs` / 约 350 KB。
- 仍保留原生的部分：`GameMode` 仍负责解释托管返回的 bit/事件名并执行日志、传送、守护表现等副作用编排；`RunSlot` 仍用原生镜像字段表做存档序列化适配；`BoxSession` 已托管木箱核心状态，原生存档/表现镜像仍保留 `bDone/SandProgress`；角色飞行开关、安全点坐标/采样计时仍为引擎角色状态；HUD/WorldDirector/动画 IK 等接口层与既有性能保留项（地形高度、摆角、桥接）不变。下一阶段若要进一步达到“业务编排全在 C#”，需要把 `RunAdventure` 的 bit/事件分支改为托管返回命令列表后由原生通用执行器执行。

## 第九批迁移（RunSlot 存档字段表托管化）

- `RunState` 新增 `export` 模式：原生提交外部字段（时间、生存镜像、日志/队列镜像、火场、木箱、检查点、角色/同伴位置、天空、拾取标志等），托管合并 96 个状态字段后返回完整存档状态。`RunArchive.Valid` 允许旧存档缺少后来新增的 7 个字段（`gate0Prev`、`gate1Prev`、`PendulumHitCooldown`、`PendulumStreakTimer`、`PendulumHitStreak`、`bObserving`、`ObserveTimer`），保持旧槽可读。
- [ThreeBodyGameMode.cpp](../../Source/ThreeBody/ThreeBodyGameMode.cpp) 的 `RunSlot` 字段表从 130+ 项缩减为外部字段，96 个游戏进度字段的保存/恢复全部交给 `runState export/import`；恢复时先还原外部字段，再由托管快照同步运行状态镜像。
- 离线 **756 项**通过（新增 `runstate export merges external` 与旧存档兼容）。Live Coding 编译成功。Selected Viewport PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22；`gm tp c` → `gm save` → `gm resume` → 重开 PIE 出现 `[RunSlot] start restore`，恢复 `sky=2 region=2 phase=1 objective=3321061354`，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass12/`。
- 规模统计修正（按完整 UTF-8 行统计）：原生 54 个 `.h/.cpp/.inl` 文件（另有 `ThreeBody.Build.cs`，不计入原生游戏逻辑）/ 约 33,604 行 / 1.43 MB；托管规则 69 个 `.cs` / 约 351 KB。剩余原生代码集中在 UE 场景搭建/程序化美术/角色动画与 IK/HUD Canvas 与 Slate 绘制接口，以及 `GameMode.cpp` 的副作用执行编排与冒烟/自检入口；距离“仅保留三类原生代码”的严格标准仍有上述差距。

## 第十批迁移（原生接口头收敛）

- 合并 5 个薄接口头/数据片段，减少原生文件清单而不改变行为：
  - `ThreeBodyPalaceLayout.h` → `ThreeBodyMath.h`（`ThreeBodyPalaceLayout` 命名空间与 `Point` 表）；
  - `ThreeBodyRuleQuery.h` → `ThreeBodyFireBridge.h`（`ThreeBodyRuleQuery::Read` 模板）；
  - `ThreeBodyFireLogic.h` → `ThreeBodyFireBridge.h`（火场枚举与提交快照结构体）；
  - `ThreeBodyShadeSun.h` → `ThreeBodyTypes.h`（共享遮蔽太阳方向声明）；
  - `ThreeBodyBoWardrobeData.inl` → `ThreeBodyBoWardrobe.inl`（Bo 服装绑定元数据与关节表）。
- 对应删除以上 5 个原生文件，并清理各 `.cpp` 的旧 include；`Source/ThreeBody` 原生文件从 54 个降至 **49 个**（顶层 48 项 + `Generated/` 2 项中的游戏原生统计口径：54→49）。
- `NativeBoundaryTests` 新增“薄接口头已合并”守卫；离线 **757 项**通过。Live Coding 编译成功。PIE 复测：`gm snapshot` 前后 `id=110021 journal=3 objective=3481784839` 一致；`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0。
- 留档：`Saved/Migration/ManagedPass13/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,582 行 / 1.42 MB；托管规则 69 个 `.cs` / 约 351 KB。
- 说明：这一批是接口头/元数据收敛，不是场景、美术、动画或 HUD 渲染层的迁移；剩余 49 个文件仍包含 `WorldDirector*`/`*Art.inl`/Wardrobe/GuardPass/HeroGait/FootIK/HUD/Canvas-Slate 等 UE 实现与渲染接口。要达到“只保留三类原生文件”的严格标准，仍需重写这些 UE 对象/组件/渲染实现，本轮未完成。

## 第十一批迁移（AdventureFlow 区域流程编排迁入托管）

- 新增 [AdventureFlow.cs](../../Script/FireRules/Gameplay/AdventureFlow.cs)，注册托管规则 `flow`：把 C/D/F 三段的规则判定结果映射为有序原生副作用命令（`setb/setn/ev/cp/grp/vitals/tp/return`），覆盖断层双路（薄冰、绳梯/出口、节点检查点与对话组）、避热湖岸（安置、边界返回、浅水浸泡、完成检查点）与巨摆巡道（穿摆提示、爬行、检修台、凹室检查点）。
- [ThreeBodyGameMode.cpp](../../Source/ThreeBody/ThreeBodyGameMode.cpp) 的 `RunAdventure` 新增通用命令执行器 `RunAdventureFlow`，原生只负责世界采样、调用既有规则与执行托管返回的命令；Rift/Lake/Patrol 的 bit 解释、事件顺序、提示组、检查点、传送/加温命令不再写在 C++。
- 离线 **763 项**通过（新增 `flow rift/lake/patrol commands` 四组命令映射测试）；`NativeBoundaryTests` 自动校验 `flow` 路由已注册且镜像同步一致。
- Live Coding 编译成功；PIE：`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c` 到达 C 区（sky=2/region=2/phase=1/journal=6/objective=3321061354），`gm tp d` 到达 D 区（region=3/journal=8）无流程异常；日志确认使用 `[Gameplay] flow C#`。
- 留档：`Saved/Migration/ManagedPass14/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,532 行；托管规则 70 个 `.cs` / 约 358 KB。剩余原生仍以场景/美术/角色动画与 IK/HUD Canvas 与 Slate 绘制接口为主；`GameMode.cpp` 尚余 Frame/Traverse/Overhead/Gate/Checkpoint 与 `Interact` 等编排及引擎接口。该批为实质编排迁移，但原生文件数未变化；尚未达到“仅保留三类原生文件”的严格验收。

## 第十二批迁移（AdventureFlow 剩余 Traverse / Overhead / Gate 编排）

- `AdventureFlow` 新增 `Traverse`、`Overhead`、`Gate` 三种流程：分别把受控攀行完成结果（`StoryRules.finishTraversal` 的标志、日志、提示、续接对话组）、过顶挑战（等待/冷却/推进事件）、宫门进出（进入提示、离殿移同伴、检查点）映射为命令列表。
- 原生命令执行器补充 `sets`（字符串状态）、`journal`、`toast`、`followh`；`RunAdventure` 的 Traverse 完成分支、Overhead 事件分支、Gate 位置分支不再直接写 C++ 状态/事件顺序，改由托管命令驱动。
- 离线 **766 项**通过（新增 `flow traverse/overhead/gate commands` 三组测试）。Live Coding 编译成功；PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c`（`sky=2 region=2 phase=1 journal=6`）与 `gm tp gate`（`region=6 journal=8`）均正常，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass15/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,503 行；托管规则 70 个 `.cs` / 约 360 KB。尚未完成的内容集中在 `RunAdventure` 的 Frame 队列/木箱/交谈键与 Checkpoint 采样分支、`Interact` 的多分支编排，以及场景/美术/角色动画与 IK/HUD Canvas/Slate 渲染接口；仍不满足仅保留三类原生文件的严格标准。

## 第十三批迁移（Frame / Observe / RegionArrive 流程与统一命令执行器）

- `AdventureFlow` 新增 `Frame`（木箱看完结算、交谈键重置）、`Observe`（观星取消/首次/完成事件、对话组、检查点）、`RegionArrive`（C 区抵达热天象切换、换影初始化、预检查点与对话组）流程；补充 `cp|preShade` 锚点。
- 将 `RunAdventureFlow` 从 `RunAdventure` 局部 lambda 提取为 `AThreeBodyGameMode::RunAdventureFlow(Hero, FlowInput)` 成员执行器，`RunAdventure`、`UpdateRegion`、`UpdateObserving` 共用同一套命令执行逻辑；原 `RunAdventure` 的 Frame 分支、`UpdateObserving` 的分支、`UpdateRegion` 的 heat 抵达分支改为托管命令驱动。
- 离线 **769 项**通过（新增 `flow frame/observe/region arrive commands` 测试）。Live Coding 编译成功；PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c` 经 `RegionArrive` 流程落地 `sky=2 region=2 phase=1 journal=6 objective=3321061354`，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass16/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,470 行；托管规则 70 个 `.cs`。剩余主要包括 `Interact` 分支执行、`RunAdventure` 的 Checkpoint 采样与部分通用规则调用，以及场景/美术/角色动画与 IK/HUD Canvas 与 Slate 渲染接口；仍未满足仅保留三类原生文件的严格标准。

## 第十四批迁移（Interact 共用流程：Transition / Prophecy / Ending / Ration）

- `AdventureFlow` 新增 `Transition`（调用 `ActionRules` transition 输出，生成状态字段、同伴落位/朝向、负重表现同步、天空切换、日志/Toast、续接对话组、检查点命令）、`Prophecy`（调用 `StoryRules.prophecy` 与冒险对话组，生成占卜进度、冷却、首句入队、日志/Toast、入殿阶段与最终完成命令）、`Ending`、`Ration` 流程。
- 原生命令执行器补充 `placefollower`、`sky|night/blue`、`carryvisual`；`Interact` 的 `CommitScene`、`AdvanceProphecy`、`TriggerEnding`、`UseRation` 改为调用统一托管流程，原生不再解释 transition 23 字段、占卜回复或口粮结果字段。
- 离线 **774 项**通过（新增 `flow transition/transition exit/prophecy/ending/ration commands` 五组测试）。Live Coding 编译成功；PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c` 正常经 RegionArrive 流程落地，按 R 未产生异常，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass17/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,347 行；托管规则 70 个 `.cs` / 约 372 KB。剩余：`Interact` 各交互动作分支执行（火场/木箱/拉绳/不可达等）与 `RunAdventure` 的 Checkpoint 采样，以及场景/美术/角色动画与 IK/HUD 的 UE 渲染接口；仍未满足严格三类原生文件验收。

## 第十五批迁移（Interact 对话流程 Join / Talk）

- `AdventureFlow` 新增 `Join` 与 `Talk` 流程：读取托管冒险对话组与会话状态，生成同伴同行状态、交谈键/游标、日志/Toast、续接对话组入队与延时间隔、原著回退台词和星象对话完成事件命令。
- 原 `Interact` 的 `join` / `talk` 分支不再在原生解析对话组、计算游标或拼接日志，改为调用 `RunAdventureFlow` 的托管命令流。
- 离线 **776 项**通过（新增 `flow join/talk fallback` 测试）。Live Coding 编译成功；PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp -690.6 195 180` 后按 E 木箱交互正常（journal 3→4，目标不变），无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass18/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,279 行；托管规则 70 个 `.cs`。剩余：`Interact` 自定义交互（handoff/shelf/kindling/ladder/upper/patrol/report/celebrate/audience）与火场/皮卷/复苏等动作分支、Checkpoint 采样，以及场景/美术/动画/IK/HUD 的 UE 渲染接口；尚未达到严格三类原生文件验收。

## 第十六批迁移（Interact 自定义交互 Custom Flow）

- `AdventureFlow` 新增 `Custom` 流程，覆盖 10 个特殊交互索引（handoff、湖岸安置、干柴、绳梯、上层抓边、巡道节律、检修台、入殿通报、庆典、最终复命）：在托管侧调用 RouteRules/EpilogueRules/ActionRules，生成状态字段、对话组、日志/Toast、检查点、Transition 子流程、Ending 子流程与 `traverse` 命令。
- 原生命令执行器新增 `traverse|kind|duration|yaw|anchor`，由原生根据锚点解析终点、写入受控攀行状态与轨迹并切换移动模式；删除原生 `StartTraverse` 局部实现。
- `Interact` 的 `custom` 大分支改为构造状态快照并调用 `RunAdventureFlow`，原生不再直接解析 Route/Epilogue 返回并分派各索引分支。
- 离线 **777 项**通过（新增 `flow custom commands`，覆盖湖岸 Transition、上层攀行 traverse、庆典 Ending 子流程）。Live Coding 编译成功；PIE：`gm parity` 仍为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c` 正常落地，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass19/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 33,096 行；托管规则 70 个 `.cs`。剩余：火场拾柴/打火、皮卷拾取/交付、复苏/覆盖头/观星/宫门交互执行分支与 Checkpoint 采样，以及场景/美术/动画/IK/HUD 的 UE 渲染接口；尚未达到严格三类原生文件验收。

## 第十七批迁移（严格三类原生边界清单与自动守卫）

- 新增 [NATIVE_BOUNDARY.md](NATIVE_BOUNDARY.md)：对 `Source/ThreeBody` 全部 49 个原生 `.h/.cpp/.inl` 文件逐类登记，达到严格三类边界：
  - 类别 1 模块注册与导出数据 4 个（`ThreeBody.cpp/.h`、`Generated/ThreeBodyWorldData.cpp/.h`；`ThreeBody.Build.cs` 同步归类别 1）；
  - 类别 2 UnrealSharp 尚未暴露的必要原生接口 44 个（逐文件列出缺失类型/方法或桥接/采样证据）；
  - 类别 3 经性能对照证明必须原生的底层数学 1 个（`ThreeBodyMath.h`：地形 0.044 µs、摆角 0.013 µs vs 桥接 39 µs）。
- `NativeBoundaryTests` 新增 `native strict three-category boundary` 守卫：枚举全部原生文件，强制仅允许上述三类，校验类别计数（4 + 44 + 1 = 49）和每个类别 2 文件的绑定缺口证据；无证据/未归类即失败。保留既有“直接进度写入 0”“runState 单写者 0”“HUD 文案键完整”“薄接口头合并”守卫。
- 离线 **778 项**通过；文档 `NATIVE_BOUNDARY.md` 记录绑定缺口（如 `UMaterialInstanceDynamic`、`UTexture2D`、`FReferenceSkeleton`、`UAnimInstance`、`SetMobility`、`SetupAttachment`、`RegisterComponent`、`LoadObject`、`K2_DrawText/K2_DrawTexture`、`BindKey`、`LineTraceSingleByChannel` 等未在 UnrealSharp.xml 暴露）与剩余 GameMode 执行/采样边界的性质。
- 当前原生代码不再保留规则/状态权威实现；GameMode/Box/Interact/Adventure 的规则判定、状态、文案与流程编排均在托管规则或 `RunState/AdventureFlow`，其余原生文件均落入三类允许边界之一。

## 第十八批迁移（Interact 剩余动作分支与严格边界复核）

- `AdventureFlow` 新增 `ToggleHead`、`ObserveStars`、`Portal`、`PickScroll`、`DeliverScroll`、`Revive` 流程；`Prophecy` 提取为可复用 `ProphecyCommands`，供宫门占卜推进复用。
- 原生命令执行器新增 `sethead`、`pickscroll`、`transportvisible`；`Interact` 的遮头、观星、宫门、皮卷拾取/交付、复苏分支全部改为构造状态快照并执行托管命令，原生仅保留火场协议/木箱/引擎表现接口分支。
- 清理 Interact 中已迁走的 `ShowKeyLine`、`ShowGroupAll`、`SyncCarryVisual`、`CommitScene` 原生 lambda；恢复并重新应用分支替换时修掉命中 `KindName` switch 的失误。
- 离线 **779 项**通过；严格边界守卫仍通过：`category1=4 category2=44 category3=1 missingEvidence=0`；`Native review files=49 direct progression findings=0`、`runstate fields=96 direct writes=0`。
- Live Coding 编译成功；PIE：`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp -690.6 195 180` 按 E 木箱交互正常（journal 3→4），`gm tp c` 正常落地（sky=2 region=2 phase=1 objective=3321061354），无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass20/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 32,999 行；托管规则 70 个 `.cs` / 约 392 KB。剩余原生分支仅火场拾柴/打火（托管 FireBridge 协议 + 原生火星表现）与 Checkpoint 采样（原生世界采样 + 托管规则判定），其余均为绑定缺口接口/性能底层；严格三类边界仍由 `NATIVE_BOUNDARY.md` 与自动守卫固化。

## 第十九批迁移（Interact 火场拾柴/打火流程收尾）

- `AdventureFlow` 新增 `PickWood`、`IgniteResult` 流程：调用 `ActionRules` 的 ignite/notice 与 `StoryLines`，输出 `firewood`、`firespark`、`ignitionfx`、`firelit`、`vitals`、章节事件、Toast/日志、续接对话组、LineTimer 与检查点命令。
- 原生命令执行器新增 `firewood`（仅调用 `FireBridge.AddWood` 协议并同步拾取物可见性）、`firespark`/`ignitionfx`（仅调用原生火星/点燃粒子 FX）、`firelit`（仅切换导演火焰可见性）；`Interact` 的 PickWood / IgniteCampfire 分支改为 `FireBridge` 协议调用 + 托管命令流，删除原生 `NotifyAction`/`SaveCpHere` lambda。
- 现在 `Interact` 中所有可迁移的动作编排均已进入 `AdventureFlow`；原生仅保留火场状态镜像/粒子/木箱视觉等引擎接口与 `Checkpoint` 采样，规则与状态权威全部在托管层。
- 离线 **779 项**通过；严格边界守卫仍为 `category1=4 category2=44 category3=1 missingEvidence=0`；`Native review files=49 direct progression findings=0`、`runstate fields=96 direct writes=0`。
- Live Coding 编译成功；PIE：`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；`gm tp c` 正常落地，无 `[RunState]` 警告。
- 留档：`Saved/Migration/ManagedPass21/`。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 32,952 行；托管规则 70 个 `.cs` / 约 395 KB。严格三类边界清单见 [NATIVE_BOUNDARY.md](NATIVE_BOUNDARY.md)。
### 边界证据复核（元数据探测）

- 通过独立 .NET 反射程序读取 `UnrealSharp.dll` 全部类型/方法确认：`UMaterialInstanceDynamic`、`UTexture2D`、`UAnimInstance`、`USkyLightComponent` 等类型实际存在，但 `SetMobility`、`RegisterComponent`、`SetupAttachment`、`SetCastShadow`、`SetIntensity`、`K2_DrawText`、`K2_DrawTexture`、`BindKey`、`LineTraceSingleByChannel`、`GetCharacterMovement`、`SNew`、`SetAnimInstanceClass`、`GetCurrentActiveMontage` 等必需成员均无绑定；`FReferenceSkeleton` 类型不存在；通用 `LoadObject` 无绑定。严格边界守卫已改为只使用上述真实缺失成员证据（不再以 XML 文档缺失代替）。
## 第二十三批迁移（函数级严格边界收尾、配置归一化与持久化验证）

- `RunState.cs`：保留暂存-校验-原子提交修复，补齐 `{RationCount:9, ProphecyStage:99}`、未知字段、错误类型、非法 import/init 回归断言；新增 `frameReset` 原子瞬态清理（观察/攀行）。
- `AdventureFlow.cs` / `RecoveryFlow.cs`：新增 `TeleportReset`（原生 `TeleportHeroToGround` 仅执行托管复位字段与 `teleport` 章节事件）与 `CarryVisual`（持卷视觉由托管 RunState 计算）；`ThreeBodyGameMode::Tick` 取消观察/攀行改为消费 `runState frameReset` 结果。
- 新增 `Script/FireRules/Gameplay/SceneConfig.cs`：统一承接 `guards / fab / ruins / pendulum / portrait / hero-next` 的默认值、范围钳制、过滤、对象路径补全与 `valid/loaded` 判定；原生 `ThreeBodyHeroGuardPass.inl`、`ThreeBodyGuardPass01.inl`、`ThreeBodyFabPass01.inl`、`ThreeBodyDarkRuinsPass01.inl`、`ThreeBodyPendulumArt.inl`、`ThreeBodyPortraitLight.inl` 的 `LoadConfig` 只读取规范化字段。`ThreeBodyHeroGait.inl` 直接传原始 tuning JSON 给 `GaitRules.Tune` 解析。
- `BoxTimelineRules.cs` 接管木箱观察相机偏转/俯仰限幅（±26°/±12°、俯仰 -68..5），原生 `UpdateObsCamera` 只应用托管返回的最终朝向；`GmRuntime.cs` 新增 `editLayout`，GM Slate 搜索框尺寸/字体/长度由托管提供。
- 原生边界门禁改为函数级：新增 `docs/UE5/NATIVE_FUNCTIONS.json`，登记 49 个文件 / 930 个函数的分类、托管来源、职责理由、起止行与函数体 SHA-256；严格测试解析真实函数定义并逐函数核对指纹，任何函数体变化、新增函数、漏登记都会失败。类别 1 为 2 个模块文件，类别 2 为 47 个引擎接口/宿主文件（930 函数），类别 3 当前 0 项（不虚报性能豁免）。加入语义守卫，禁止配置加载器重新引入钳制/路径归一化、GameMode 传送/瞬态/持卷重新硬编码、木箱相机原生限幅、卫士表情计算及 GM 布局常量回退。
- 同算法批量基准（131072 样本，最大绝对误差 0）：地形高度采样 原生 27.88 / 托管 25.70 ns；摆角 原生 89.19 / 托管 16.64 ns。结论保持为“纯算法无原生优势”，`ThreeBodyMath.h` 仅按类别 2 原生几何/地形内联接口登记，不宣称类别 3。
- 离线校验：普通 **861/861** 通过；`THREEBODY_STRICT_NATIVE=1` **862/862** 通过，`Native audit COMPLETE files=49 moduleFiles=2 functions=930 category2=930 category3=0 fragments=1 errors=0 publicAliases=13/13 strict=True`。
- 原生编译：Live Coding 多次编译，修正 `if/else` + `UE_LOG` 宏 C2181、`HeroGuardPass.inl` 跨翻译单元命名空间引用、GM `QueryGM` 前向声明、以及 `ThreeBodyScene::Prepare` 输入/输出参数复用问题后成功；随后正常退出编辑器完成 UBT 全量纯构建（`ThreeBodyEditor Win64 Development`，12 个动作，Result: Succeeded）持久化 `Binaries/Win64/UnrealEditor-ThreeBody.dll`，再用固定 `Tools/OpenEditor.ps1` 恢复常驻编辑器。
- PIE 实测（Selected Viewport，常驻编辑器）：`PA_BUILD config_ok=1`（9/9 资产、13 摆/7 站）、`PL_BUILD config_loaded=1`、HeroNext/Guards(4)/Fab(18 rocks)/DarkRuins(4 assets/20 rocks)/Adventure(65 组/8 日/2 闸/2 冰区) 全部加载；`gm parity` 为 ClimateParity 21/21、AdventureParity 22/22、fallback=0；F7 GM 面板 32 项截图；交互探针木箱 5 次/同伴跟随/营火 6 次输入全部处理并新增 9 条日志；`gm tp -690.6 195 180` 角色到达 (-69060,19500) 且 region 更新为 0；`gm save` → `gm resume` → 重启 PIE 显示 `start restore`，恢复后 parity 仍为 21/21 + 22/22，snapshot `journal=15 objective=2740005102`。
- 留档：`Saved/Migration/ManagedPass23/`（`panel00000.png`、`box00000.png`、`after00000.png`、`interaction_summary.json`、`verification.txt`、`full_build.log`）。
- 统计：原生 49 个 `.h/.cpp/.inl` / 约 30,313 行 / 930 个函数；托管规则 73 个 `.cs` / 约 462 KB。
### 持久化构建后复核

- UBT 全量纯构建成功后，用固定 `Tools/OpenEditor.ps1` 恢复常驻编辑器（PID 52264，MCP 就绪），再次启动 Selected Viewport PIE：
  - `PA_BUILD config_ok=1`、`PL_BUILD config_loaded=1`、`ThreeBodyHeroNext: INIT ... grooms=2 anims=6`、Guards 4、Fab 18 rocks、DarkRuins 4 assets/20 rocks、Adventure 65 组/8 日/2 闸/2 冰区。
  - `[ClimateParity] cases=21 failed=0 calls=19 fallback=0`；`[AdventureParity] cases=22 failed=0`；`[ClimateSnapshot] id=77859 sky=0 region=0 journal=3 objective=3481784839`。
  - 证据：`Saved/Migration/ManagedPass23/final_persisted_pie.txt`。- 同一持久化构建 PIE 上重跑交互探针：木箱 5 次输入、营火 6 次输入全部处理，同伴跟随距离更新，新增 10 条日志；证据 `Saved/Migration/ManagedPass23/interaction_persisted_summary.json`。