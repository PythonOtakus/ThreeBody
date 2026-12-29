# Hero · 行旅者（海人）玩家外观

> 暂存区：`ChaogeUE5/Stage/Characters/Hero/`（仅写本目录；未修改 `Source/`、同伴、GameMode、Config）。第一版真实实现已完成，按分工约束**未编译、未启动 UE**。
> 注意：工作区内有并行集成会话同步过较早的 Hero 快照；合并时请以本目录当前文件为准重新复制，不要直接依赖滞后快照。

## 文件与基线

| 文件 | 用途 | SHA-256（前 16 位） |
|---|---|---|
| `Baseline/ChaogeCharacter.h`、`Baseline/ChaogeCharacter.cpp` | 未修改的原始基线，供三路比较/回滚 | `4a3fdd7b9fb47e4c` / `518d20a279d69d5b` |
| `ChaogeCharacter.h`、`ChaogeCharacter.cpp` | 替换到 `Source/ChaogeUE5/`；对外接口全部保留 | `de6023753204922a` / `e18c402df2f2e896` |
| `ChaogeHeroAppearance.h`、`ChaogeHeroAppearance.cpp` | **新增** `UChaogeHeroAppearance`（自包含外观模块） | `b73991126434bc2d` / `6f81770fad2ab64f` |

## 接入步骤（不改 Build.cs / uproject / GameMode / 同伴）

1. 将本目录四个文件复制到 `ChaogeUE5/Source/ChaogeUE5/`（覆盖旧的 `ChaogeCharacter.h/.cpp`，新增 `ChaogeHeroAppearance.h/.cpp`）。
2. 让构建系统重跑 UHT 并编译模块（`ProceduralMeshComponent` 已在现有 `ChaogeUE5.Build.cs` 与 `.uproject` 中，无需新增模块或资产）。
3. 进入 A 点后按验收镜头检查：默认过肩背影、左右侧脸、冲刺/急停、蹲行穿矮门、`E` 遮头、搬卷负重、`V` 飞行返回、地图传送。

```powershell
# 合并方在构建前执行（本分工未执行）
$src = "ChaogeUE5\Source\ChaogeUE5"; $hero = "ChaogeUE5\Stage\Characters\Hero"
Copy-Item "$hero\ChaogeCharacter.h","$hero\ChaogeCharacter.cpp","$hero\ChaogeHeroAppearance.h","$hero\ChaogeHeroAppearance.cpp" $src -Force
```

回滚：用 `Baseline/ChaogeCharacter.*` 覆盖回 `Source/ChaogeUE5/`，并移除新增的 `ChaogeHeroAppearance.*`。

## 保留的契约

- **公开接口零改动**：构造、Tick/BeginPlay、`MoveForwardAxis`/`MoveRightAxis`/`SetSprintHeld`/`ToggleCrouchAction`/`ToggleFly`/`SetFlyUpActive`/`SetFlyDownActive`/`ZoomCamera`/`SetHeadCovered`、`TeleportToGroundCm`/`ApplyKnockback`/`SetCarryingScroll`、全部 `Is*/Get*`。
- **移动/碰撞/相机逐项沿用基线**：胶囊 34×88、Pawn 碰撞、步行 4.35 m/s、奔跑 8.1 m/s、负重 ×0.86、蹲伏 230 cm/s、跳跃 550、重力/加速度/摩擦/台阶 55/坡度 53°、`SpringArm` 740/42/58/Probe 14/ECC_Camera/相机滞后、FOV 与滚轮缩放、`UpdateWalkableGuard` 与地图/深水/越界兜底逻辑。
- 新外观组件全部 `NoCollision`、`GenerateOverlapEvents=false`，不参与相机探针、巨摆碰撞或遮阳射线。
- 仅私有视觉成员替换为 `HeroAppearance`；`SetHeadCovered`、`SetCarryingScroll`、飞行显隐、传送复位转发到外观，全工程调用点无需改动。

## 外观与动态摘要

- **写实比例行旅者（约 1.80 m 含发髻）**：深青立领外袍 + 赭红披肩、暖麻色衬袍、赭金腰封与皮腰带、朱红腰结垂带；右髋斜挎皮革行囊（翻盖、双铜扣、卷毯束带）与腰侧小皮囊；皮革护腕、绑带、亚麻绑腿与收口皮靴；短须、鼻梁鼻翼、耳与左耳铜环；发髻、盘绕发束、朱红束带、铜簪与双垂发带。
- **全程序化**：运行时 `ProceduralMeshComponent` + `/Engine/BasicShapes/BasicShapeMaterial` 动态实例，无外部模型/贴图/骨骼/蒙皮；双层布料（外层+内衬阴影面）避免开衩露底。
- **布料随速度自然过渡**：披肩、外袍四片（后双长片+侧短衩片）、衬袍半围、两条腰封垂带、两条发带、遮头蒙皮共 6 套双面布料；速度/风/转向全部阻尼平滑，阻尼拖尾、速度抬升、双谐波+切向摆动、步幅弹跳随速度增强；负重时披肩在皮卷内侧自动贴平让出空间。
- **步态与重心**：解析式两段腿 IK（脚踝目标、脚跟着地→放平→蹬地），非对称支撑行程贴合 0.82 m 腿长且支撑相按实际速度后移；骨盆双频起伏、左右移重、髋部扭转，肩臂反相摆+肘部随前摆加深；加减速造成躯干后仰/前扑与骨盆前后移，转向带入弯侧倾；落地下沉阻尼弹簧；滞空前脚抬、后脚收踢、双臂外展；负重收摆前抱。
- **呼吸**：胸腔随呼吸扩张（肩/头联动），频率与幅度由运动强度驱动并滞后恢复；站立有轻微张望与重心微动。
- **矮门深蹲**：匹配引擎默认蹲伏半高 40 cm（胶囊 0.8 m）：骨盆下降 0.55 m/后移 0.125 m、躯干前倾 69°、头随躯干收拢、手臂前探护身；袍摆/衬袍/垂带纵向压至 38% 并略横向撑开，垂带枢轴锚定腰结；静态头顶约 0.79 m。
- **遮头 / 负重**：`E` 遮头时隐藏发带并显示带褶皱的毛皮披罩（覆盖发髻与肩背）；搬卷时显示斜跨背部的皮卷（皮封、束带、铜端钮），卸卷隐藏。

## 低配预算（RX5600 / 32GB）

- 71 个程序化 section（默认可见 64；负重皮卷 5 个、遮头蒙皮 2 个默认隐藏），约 1 万三角形（含双面布料内壳），29 个动态材质实例（按配色复用），无贴图/灯光/后期/骨骼。
- 每帧仅 5 块可见布料约 384 个顶点（遮头时替换为 450 个）更新位置与法线，使用固定拓扑 `UpdateMeshSection_LinearColor(..., bSRGBConversion=false)`；不可见蒙皮/发带跳过更新。
- 无异步网格烘焙、无运行时碰撞、无 `StaticMeshComponent` 拼块；仅约 20 个场景节点做旋转/位移更新。

## 自检（未编译）

- 已核对 UE 5.9 引擎头文件：`CreateMeshSection_LinearColor`/`UpdateMeshSection_LinearColor`、`FProcMeshTangent`、`FRotationMatrix`（Roll 方向）、`UCharacterMovementComponent::CrouchedHalfHeight=40`、`TObjectPtr` 派生转换、基础组件 API。
- 静态检查：括号/花括号闭合、所有多 section 构建器先 `Reserve(12)`、lambda 捕获、发冠真实顶点索引、6 套布料构建/更新注册、命名空间隔离（避免 unity build 重名）、UTF-8 BOM。
- 数值扫描（独立脚本，非引擎运行）：站/走/跑/蹲伏支撑相 IK 均可达（走/跑最大腿距 0.820 m ≤ 0.821 m），脚底误差约 0–1 cm；深蹲最高点约 0.785 m；披肩基面 0 顶点陷入躯干；蹲伏+落地时袍摆离地 > 8 cm。
- **未执行**：UE 编译、启动、截图与手感实测（分工约束）。合并方首次编译后请重点看：中文字符串/BOM、UHT 生成、`bUseUnity` 下新 cpp 编译，以及矮门、遮头、负重与相机拉近时的观感。
