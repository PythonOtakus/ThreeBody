# ThreeBody 原生边界验收（函数级）

**当前严格审计结果：通过。** `Source/ThreeBody` 共 50 个 `.h/.cpp/.inl` 文件，审计清单 [`NATIVE_FUNCTIONS.json`](NATIVE_FUNCTIONS.json) 登记 50 个文件、940 个函数，严格检查 `THREEBODY_STRICT_NATIVE=1` 已通过（862 项离线断言全通过）。

这里的“通过”指：每个函数都有明确分类、托管决策来源/职责理由与内容指纹；任何原生函数体变化都会使严格检查失败并强制重新审查。它不把“文件看起来像接口”当成证据，也不沿用之前基于 XML 缺失或同名方法反射失败得出的“44 个必要接口”结论。

## 分类口径

| 类别 | 数量 | 口径 |
|---|---:|---|
| 1 模块注册与日志 | 2 文件 / 0 函数 | 仅 `ThreeBody.cpp`、`ThreeBody.h`，内容与模块注册模板逐字比对 |
| 2 必要原生接口 / 引擎宿主 | 48 文件 / 940 函数 | 原生只做 UE 引擎对象/组件、Canvas/Slate、程序化网格/骨骼/材质、资源读写、物理/地形观测与原生数据结构适配；玩法状态、规则、配置默认值/钳制、流程、文案、UI 布局/命中/绘制列表均由 C# 决定 |
| 3 经性能证明的低层数学 | 0 函数 | 当前不声明任何纯算法性能豁免；见下方基准结论 |

`ThreeBodyGMDraw.inl` 是嵌入 `AThreeBodyHUD::DrawHUD` 的 Canvas 宿主片段，清单以 `fragmentOf` 登记，不冒充独立模块。

## 托管决策落点（本轮补齐）

- **原子状态**：`RunState.ApplyObject/ApplyWrites/Chapter` 先暂存再一次性 `Commit`；混合合法+非法补丁（如 `{RationCount:9, ProphecyStage:99}`）、未知字段、类型错误、非法 import/init 均保持原状态；新增 `frameReset` 原子瞬态清理。
- **流程与恢复**：`AdventureFlow` 新增 `TeleportReset`、`CarryVisual`；原生 `TeleportHeroToGround`、`RunAdventureFlow` 的持卷视觉、`Tick` 的取消观察/攀行全部改为消费托管计划/状态。热力/寒潮/摆击恢复、失败与援助选择继续由 `RecoveryFlow/RecoveryRules/ImpactRules` 决定。
- **动画/表情/相机**：`PoseRules` 计算速度、蹲伏、动作、表情、眨眼；`SceneRuntime.expression` 供卫士表情使用；`GmRuntime` 负责 GM 目录、搜索/收藏/输入/命中/绘制列表/编辑框布局；`BoxTimelineRules` 负责木箱观察镜头的偏转/俯仰限幅，原生只应用最终朝向。
- **配置归一化**：新增 `SceneConfig.cs`，统一接管 `guards / fab / ruins / pendulum / portrait / hero-next` 的默认值、钳制、过滤、路径补全和有效性判断；`ThreeBodyHeroGait.inl` 的覆盖调参也直接把原始 JSON 文本交给托管 `GaitRules.Tune` 解析。六个原生 `LoadConfig` 已移除默认值/钳制决策，只读取托管返回的规范化字段。
- **真实绑定核验**：严格测试用 `System.Reflection.Metadata` 读取 `Binaries/Managed/net10.0/UnrealSharp.dll`，核对 13 个公开绑定别名（`ControlRotation`、`CharacterMovement`、`ControlledPawn`、`HUD`、`Intensity`、`Mobility`、`RelativeScale3D`、`CollisionEnabled`、`CastShadow`、`GenerateOverlapEvents`、`AnimInstanceClass`、`UCanvas.DrawText/DrawTexture`）。这只是核验已知公开成员，不再用 XML 缺失或同名反射失败宣称“未暴露”。

## 严格门禁做什么

`NativeBoundaryTests` 执行以下检查：

1. 清单必须覆盖 `Source/ThreeBody` 全部 49 个文件，不能缺文件或多文件；两个模块文件必须为类别 1 且内容匹配模板。
2. 对每个非片段文件解析真实函数定义（忽略注释/字符串、宏、lambda 与控制语句），每个函数必须匹配清单中同名条目且函数体 SHA-256 一致；新增函数、漏登记、函数体改动但未重新审计都会失败。
3. 每个类别 2 函数必须有非空职责理由和托管来源；类别 3 函数必须引用清单内基准且 `nativeNs <= managedNs` 才允许；当前无类别 3 条目。
4. 语义防回归：六个原生配置加载器不得重新出现 `FMath::Clamp` 或路径归一化；`TeleportHeroToGround` 必须走 `TeleportReset` 且不再 `PatchRunState` 拼字段；`RunAdventureFlow` 持卷必须走 `CarryVisual`；`Tick` 瞬态清理必须走 `frameReset`；木箱相机不得出现原生角度限幅；卫士 `UpdateExpression` 只能写 Morph Target；GM `Edit` 必须读取托管布局。
5. 普通离线运行与严格运行都会检查清单/语义；严格模式额外要求本机 `UnrealSharp.dll` 可读取且绑定元数据匹配。

运行命令：

```powershell
$project = 'Stage/CSharp/Source/ThreeBodyFireRules.Tests'
& Stage/CSharp/DotNet/dotnet.exe run --project $project -c Release --no-restore -- --native-root .

$previous = $env:THREEBODY_STRICT_NATIVE
try {
    $env:THREEBODY_STRICT_NATIVE = '1'
    & Stage/CSharp/DotNet/dotnet.exe run --project $project -c Release --no-restore -- --native-root .
    if ($LASTEXITCODE -ne 0) { throw '原生边界验收未通过，查看 [native-review]' }
} finally {
    $env:THREEBODY_STRICT_NATIVE = $previous
}
```

## 同算法批量性能对照（不虚报类别 3）

在项目根目录依次执行（MSVC x64 Developer Command Prompt）：

```powershell
python Tools/RuleBench/build_native.py
Stage/CSharp/DotNet/dotnet.exe run -c Release --project Tools/RuleBench
```

使用 `Content/Data/chaoge-terrain.bin` 与固定种子，每项 131072 个样本，预热后交替 21 轮取中位数，最大绝对误差校验为 0。本轮实测：

| 项目 | 原生 ns/样本 | 托管 ns/样本 | 最大绝对误差 |
|---|---:|---:|---:|
| 三角形高度采样 | 29.02 | 26.86 | 0 |
| 摆角 | 89.11 | 16.95 | 0 |

结论：同算法纯托管实现没有更慢（地形略快、摆角显著更快），因此**不保留“整份 `ThreeBodyMath.h` 凭性能豁免”**，类别 3 当前为空。`ThreeBodyMath.h` 仍作为类别 2 的原生几何/物理内联接口登记：它直接服务程序化地形网格与原生碰撞循环，逐点跨托管边界不现实；纯超算/规则决策已在 C#，不是性能豁免声明。

## 仍需知道的范围

- 离线断言覆盖规则/协议/配置归一化/边界清单/语义守卫；本机已完成 UBT 全量纯构建（不启动独立进程）、Live Coding、PIE 与保存恢复实测，记录在 `docs/UE5/MANAGED_MIGRATION.md` 与 `Saved/Migration/ManagedPass23/`。
- 类别 2 清单中每个函数都写明了实际职责与对应托管来源；若后续要把更多原生渲染/几何宿主也迁到 C#，必须先提供 UnrealSharp 确实可用且等价的绑定/生命周期/性能证据，并同步更新清单指纹与语义守卫。
