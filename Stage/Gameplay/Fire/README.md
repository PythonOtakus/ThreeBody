# Fire 分工 · A–B 枯树火场完整可玩流程

> 仅写入 `ChaogeUE5/Stage/Gameplay/Fire/`。未改动 `Source/`、未启动 UE、未编译、未联网、未委派、未删除、未提交。
> 所有需要改动的原文件先完整复制到 `Baseline/` 留档，再在 `Overlay/` 副本上修改。

## 1. 交付内容

| 路径（相对 `Stage/Gameplay/Fire/`） | 去向 | 说明 |
| --- | --- | --- |
| `New/ChaogeFireLogic.h` / `.cpp` | `Source/ChaogeUE5/` | **新增**。`FFirePlayState` 打火状态机、朝向/蹲下/背风回暖评估、风向几何、纯逻辑自检 |
| `New/ChaogeFireInteraction.h` / `.cpp` | `Source/ChaogeUE5/` | **新增**。`AChaogeFireFXActor`：一次性火星 + 点燃辉光，空闲不 Tick |
| `Overlay/Source/ChaogeUE5/ChaogeGameMode.h` / `.cpp` | 覆盖 `Source/ChaogeUE5/` 同名 | 接入三次打火、靠火回暖、传送清锁、HUD 读取接口、`-ChaogeFireSelfTest` 验收入口 |
| `Overlay/Source/ChaogeUE5/ChaogeHUD.h` / `.cpp` | 覆盖 `Source/ChaogeUE5/` 同名 | 火塘面板、交互提示、状态行、碎柴/打火进度、火星/点燃进度条 |
| `Baseline/Source/ChaogeUE5/*` | 不复制 | 改动前的 4 个原文件快照（SHA-256 前 12 位见下），供合并/对比 |
| `Tools/check_source.cjs` | 不复制 | 静态自检：括号配平 + 禁止残留旧字段引用 |
| `Patches/optional_worlddirector_flame_growth.md` | 不复制 | **可选**独立补丁说明；本交付不要求改 `WorldDirector` / `Character` |

基线快照（2026-12-21 15:17 前后自 `Source/ChaogeUE5/` 复制，复制时与 Source 一致）：
`ChaogeGameMode.h f33c8f96e8d2`、`ChaogeGameMode.cpp a02dd649b88f`、`ChaogeHUD.h 973e2bba4fc8`、`ChaogeHUD.cpp 5c61439059f0`。
合并前若 `Source/` 已被其他分工推进，请先用 `Baseline` 与当前 `Source` 做三方对比，只挑 Fire 相关段落到最新文件（改动集中在：`StartPlay`、`GetObjectiveText`、`UpdateWarmth`、`TeleportHeroToGround`、`FindInteractContext` 第 7 段、`Interact` 的 `PickWood`/`IgniteCampfire`、HUD `DrawNormalHud` 及新增 `DrawFirePanel`）。

## 2. 接入步骤（由合并/编译方在允许编译时执行）

```powershell
# 在仓库根目录 E:\Projects\ThreeBody 执行
$s = 'ChaogeUE5\Source\ChaogeUE5'; $f = 'ChaogeUE5\Stage\Gameplay\Fire'
Copy-Item "$f\New\ChaogeFireLogic.h","$f\New\ChaogeFireLogic.cpp","$f\New\ChaogeFireInteraction.h","$f\New\ChaogeFireInteraction.cpp" $s -Force
Copy-Item "$f\Overlay\Source\ChaogeUE5\ChaogeGameMode.h","$f\Overlay\Source\ChaogeUE5\ChaogeGameMode.cpp","$f\Overlay\Source\ChaogeUE5\ChaogeHUD.h","$f\Overlay\Source\ChaogeUE5\ChaogeHUD.cpp" $s -Force
```

无需改 `ChaogeUE5.Build.cs`（只用现有 `Core/CoreUObject/Engine/InputCore/RHI/ProceduralMeshComponent` 与内置 `/Engine/BasicShapes/Sphere`、`BasicShapeMaterial`）。
建议先跑一次静态检查：`node ChaogeUE5\Stage\Gameplay\Fire\Tools\check_source.cjs`（本交付已通过：8 个文件全部 `errors=0`）。

## 3. 玩法与数值（与策划案 A–B 对应）

- **拾柴**：三捆碎柴沿用原有拾取点与 `E` 交互，`FFirePlayState::AddWood` 上限 3，不溢出。
- **打火**：在 B 火塘 580 cm 内按 `E`。碎柴不足 3 捆时只提示、不计数。
  - 第 1 次：`SparkOnly`，6 颗短促火星（≤0.46 s），Toast + 日志 + HUD 火星条；**不消耗碎柴、不点燃**；进入 0.62 s 输入锁。
  - 第 2 次：`SparkOnly`，9 颗稍快火星，Toast 提示“只差最后一次”；仍不消耗、不点燃。
  - 第 3 次：`Ignited`，16 颗火星 + 暖色无阴影点光约 1 s 上冲回落 + HUD“火势渐旺”1.15 s 过渡；`Director->SetFireLit(0,true)`，消耗 3 捆碎柴，体温 +35（沿用旧版），目标推进到 C 缩影岩。
- **防重复 / 防软锁**：
  - 输入锁内连按 `E` 返回 `Ignored`，不推进次数、不重复迸火星；点燃后 `FindInteractContext` 不再给出打火入口，`TryStrike` 永久拒绝。
  - 传送（1–8 / 地图）调用 `ResetTransient`：只清输入锁与在途火星，**保留**已拾碎柴、打火次数和已点燃状态；打火途中传送后可立刻接着打，不软锁。
  - `UpdateFirePresentation` 每帧推进计时，并在 `FireState.bLit && !Director->IsFireLit(0)` 时自动补燃，防状态漂移。
- **靠火回暖**（`UpdateWarmth`，B 火塘 750 cm 内且已点燃；其他 21 处已点燃火源仍为 `+8.0/s`；两者同时靠近取较高值）：

| 身体朝向（角色实际朝向） | 站立 | +蹲下 `C` | +背风侧 | +蹲下 +背风 |
| --- | ---: | ---: | ---: | ---: |
| 面向火堆（只暖胸口） | +3.0/s | +5.0/s | +5.5/s | +7.5/s |
| 侧身 | +4.5/s | +6.5/s | +7.0/s | +9.0/s |
| 背对火堆 | +7.0/s | +9.0/s | +9.5/s | **+11.5/s** |

  - 朝向按角色身体 `ActorRotation.Yaw`（向某方向挪步即转身）；蹲下按 `IsCrouchActive()`（`C` 键，与矮门共用）。
  - 背风判定：B 火场风向为**西北风 → 吹向东南**，`IsLeewardOfFire` 要求距火堆 ≥70 cm 且在火堆东南侧（与风向夹角 <约 75°）。HUD 火塘面板直接写出风向与“背风面在火堆东南侧”。
  - 环境基准速率（暮 −0.25 / 夜 −1.2 / 热 −0.10 / 蓝 +0.15）与失温 6 秒救援逻辑不变。

## 4. HUD 提示（`ChaogeHUD`）

- **B 枯树火塘面板**（距 B 火场 65 m 内且非飞行时显示在左上地标卡下方；576p 等矮屏自动上移避让）：
  三格打火进度（第 1/2 格=火星，第 3 格=点燃）、标题状态、主提示行、“背火/蹲下/背风”是/否与下一档加速建议、风向与背风面说明、火星（0.46 s）/输入锁/点燃（1.15 s）细进度条。
- **交互提示条**：`火镰第 1 次打火 · 只溅火星（E）` → 输入锁期间 `火星未落… 稍候再打第 2 次火（E）` → `火镰第 3 次打火 · 点燃引火物（E）`；火星/锁定期边框变暖黄并带火星进度条；缺柴时显示 `营火需要 3 捆碎柴（当前 x/3）`。
- **左下生存面板**：新增 `打火 x/3`；靠近已点燃 B 火塘时状态行显示 `火塘回暖 +x.x/s · 背火:是/否 蹲下:是/否 背风:是/否`。
- **当前目标 / Toast / 日志**：三阶段目标随拾柴、打火次数、点燃实时更新；每次有效打火都有独立 Toast 与日志。

## 5. 验证

### 5.1 已执行（不编译、不启动 UE）

```powershell
node ChaogeUE5\Stage\Gameplay\Fire\Tools\check_source.cjs
```

8 个文件括号/花括号配平 0 错误，GameMode 中无 `bFireLit` / `WoodCount` 旧字段残留。另已人工逐条核对下述自检断言。

### 5.2 进程内自检（合并并编译后，由编译方执行）

```powershell
& "E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe" "E:\Projects\ThreeBody\ChaogeUE5\ChaogeUE5.uproject" `
  -game -windowed -ResX=1024 -ResY=576 -NoSplash -ChaogeFireSelfTest -AbsLog="E:\Projects\ThreeBody\ChaogeUE5\Saved\Logs\fire-selftest.log"
```

- 仅命令行带 `-ChaogeFireSelfTest` 时启用（且 `-ChaogeSmokeTest` 优先，二者互不干扰）；0.25 s 后同步运行“纯逻辑 + 真实 GameMode/WorldDirector/Character 流程”，打印 `[ChaogeFireTest] [PASS]/[FAIL] ...` 与 `RESULT=PASS|FAIL`，随后自行退出（退出码 `0` 通过 / `3` 失败）。
- 纯逻辑（38 条断言）：缺柴/上限、前两次只火星且不耗柴、输入锁内连按忽略、火星短促 0.46 s、锁 0.62 s 释放、第 3 次点燃并消耗 3 柴、点燃后拒绝再次触发、传送清锁保进度、全部数值档位与风向几何、其他火源 `+8/s` 及双火源取高。
- 真实流程（20 个检查点，其中拾柴检查循环 3 次）：真实 `TeleportToRegion` / `Interact` 拾完 3 捆柴；空手按 E 无效；第 1 次火星后立刻重复按 E 被忽略；打火中传送 A→B 后立刻可打第 2 次；第 3 次点燃且 `Director->IsFireLit(0)==true`；点燃后重复按 E 无效且目标推进；真实角色朝向下面向 `3.0` / 背对 `7.0` / 背风 `5.5` / 背风背对 `9.5`；模拟 1 s 体温 40→49.5；导演层被误熄后自动补燃；D 营地火盆仍为 `8.0`。
- 该模式会改动当前对局状态并退出，**不要**在正常游玩或带存档流程时开启。
- 原有冒烟探针不变：`-ChaogeSmokeTest` 逻辑与日志标记未改，仍应得到 `[ChaogeSmoke] RESULT=PASS`；HUD 火塘面板在 A 出生点不显示，不影响截图。

### 5.3 手动验收清单（1280×720，低配参数）

1. 1→2 到 B：面板显示 `引火物未燃 · 打火 0/3`，目标提示拾 3 捆碎柴。
2. 依次拾 3 捆：计数 1/3→3/3，目标变为“到营火旁按 E 打火”。
3. 火塘旁按 E：出现短促火星 + Toast“第 1 次…只迸出几粒火星”，火不亮、碎柴仍 3/3、面板 1/3；立刻连按 E 不涨次数。
4. 等约 0.6 s 再按 E：第 2 次火星，提示“只差最后一次”，火仍不亮。
5. 再等约 0.6 s 按 E：火星 + 暖光，营火点燃、碎柴 0/3、目标变为 C；之后按 E 不再触发。
6. 点燃后：站在火边面向火堆约 +3.0/s；挪步转身背对约 +7.0/s；按 C 蹲下再加 2.0；走到火堆东南侧（背风）再加 2.5，全满足 +11.5/s，面板“是/否”与速率实时变化。
7. 打第 1 次火后立刻按 1 传送再按 2 回来：打火次数保留、可立刻继续，不卡死。点燃后传送再回来，火仍亮。

## 6. 低配预算（RX5600 / 32 GB）

- 无新材质资产/贴图/模型，仅复用引擎内置 Sphere 与 BasicShapeMaterial（1 个 MID，颜色只设一次）。
- 组件：16 个隐藏状态的小球（NoCollision、无阴影、不接收贴花）+ 1 盏无阴影点光（衰减半径 1250 cm）。
- `AChaogeFireFXActor` 生成后 Tick 默认关闭，空闲零更新；只有打火后 0.42–1.0 s 内 Tick 并停用；每次最多 16 个粒子简单弹道积分。
- 状态机与回暖计算为纯数值运算，无射线/无物理查询、每帧 O(1)（另遍历 21 个火源索引做距离判断，与原逻辑相同量级）；HUD 仅在 B 火场 65 m 内多绘制 1 个面板。

## 7. 未改动 / 边界

- 未改 `Source/`、`ChaogeWorldDirector.*`、`ChaogeCharacter.*`、`ChaogePlayerController.*`、`ChaogeWorldData.*`、构建脚本或其他分工目录。
- 未执行编译与实机运行（按分工约束），因此“已编译通过”需由合并方在允许编译时确认；本文档只声明静态检查与断言的人工核对结果。
- 火镰没有新增独立按键或依赖动画资产，仍用 `E` 交互键；“转身”通过角色移动朝向实现（与 `bOrientRotationToMovement` 一致）。
