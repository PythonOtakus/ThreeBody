# Land 分工接入说明（A 灰白曙光 → B 枯树火场 地表视觉升级）

## 交付文件

```
ChaogeUE5/Stage/World/Land/
├─ baseline/ChaogeWorldDirector.h      # 原工程基线副本（合并/回滚用）
├─ baseline/ChaogeWorldDirector.cpp
├─ Source/ChaogeWorldDirector.h        # 可直接覆盖到 Source/ChaogeUE5/
├─ Source/ChaogeWorldDirector.cpp
├─ Source/ChaogeLandscape.h            # 新增地形文件（无需改 Build.cs）
├─ Source/ChaogeLandscape.cpp
└─ INTEGRATION.md
```

接入步骤（仅合并时执行）：

1. 将 `Stage/World/Land/Source/` 下 4 个文件复制到 `ChaogeUE5/Source/ChaogeUE5/`，覆盖同名 `ChaogeWorldDirector.h/.cpp`，新增 `ChaogeLandscape.h/.cpp`。
2. 不改 `ChaogeUE5.Build.cs`：只用到现有模块 `Core / CoreUObject / Engine / ProceduralMeshComponent`，无新 uasset、无贴图、无联网资源。
3. 不改 `Source/` 其它文件、角色、GameMode、路线数据或火源交互。
4. 回滚：用 `Stage/World/Land/baseline/` 两个文件覆盖回 `Source/ChaogeUE5/` 并删除 `ChaogeLandscape.h/.cpp`。

## 实现要点

- **为什么能真正显示**：现有 `/Engine/BasicShapes/BasicShapeMaterial` 只暴露 `Color` 参数，顶点色/贴图不会显示。因此可见地表由 `ProceduralMeshComponent` 按 22 色调色板拆成多个 Section，每个 Section 绑定一个 `GetMaterialHex()` 动态材质实例；岩层、碎石、枯草、脚印、焦土同样走 `GetMaterialHex()`，不依赖顶点色。
- **地表**（`BuildVisualTerrain`）：粗网格 2 块 × 3 m 覆盖全图，A–B 焦点叠加 1 块 2 m 精修层（X[-768,-330]、Z[0,300]）。按坡度、凹地、朝北坡、风蚀条纹与噪声分色：A 区霜蓝/霜白/冻泥/灰白，B 区暖赭褐 + 不规则焦土，中东部冷灰蓝砾原；陡坡按高度与噪声分层理岩色；顶点加 0–4.6 cm 细碎起伏与对应法线，打破光滑三角面。
- **风蚀层岩**（`BuildStrataOutcrops`）：低面数 `CylinderMesh` 压扁层片 + `CubeMesh` 棱角石板交替叠置，沿等高走向贴地；A–B 手选视廊两侧、断层、湖岸及全图陡坡确定性散布，自动避开路线色带、火塘、树、拾取物与出生点。
- **聚簇碎石**（`BuildClusteredGravel`）：`CubeMesh` 随机压扁/倾斜/半埋，幂律大小 + 簇状分布，6 个颜色 ISM；避开路线色带、两串脚印、火塘与拾取物。
- **两串可追踪脚印**（`BuildFootprintTrails`）：单块无碰撞 PMC、3 个颜色分区（土缘 / 周文王深褐 / 追随者冷灰）。周文王步幅 0.86 m、靴印较大；追随者步幅 0.72 m、靴印 0.86 倍。沿金线前 4 段（出生点 → B 火场前约 12 m）铺设在**金线色带外侧左带**，并逐印按到路线中心线的实际距离外推，避免被 2.5 m 宽路线色带盖住。原 `BuildLandmarksAndProps` 6.1 的单色平铺圆片已移除，石堆路标保留。
- **稀疏枯草**（`BuildDryGrass`）：4 个颜色 ISM 的细长 `CubeMesh` 叶片，每簇 4–6 片、风偏倾斜；A–B 焦点约 110 簇，全图上限 230 簇；避开焦土核心、路线、脚印、水面、树与拾取物。
- **B 焦土**（`BuildScorchedEarth`）：围绕火塘 (-503, 86) 的多瓣不规则炭黑/焦褐/灰烬/烟炱叠片、放射状烟炱与 34 根炭枝，全部贴视觉地表、无碰撞；原 6.2 的纯色平面圆片已移除，炭柴保留。火源位置、点燃逻辑、拾柴交互均未改动。

## 碰撞 / 路线 / 玩法保护

- `BuildTerrain()` 仍生成原来的 72 块 3 m 网格与完全相同的复杂碰撞、对象通道；仅 `SetVisibility(false)` + `SetCastShadow(false)` 关闭其可见渲染。角色移动、射线遮挡（缩影岩等）、`TerrainHeightM` 数据均不变。
- `BuildRoutes()`、`BuildWater()`、`BuildFires()`、`BuildPickups()`、`BuildFigures()`、`ApplySky()`、`UpdateVisuals()` 未改动。
- 所有新增网格/实例均无碰撞、不参与玩法查询；全部在 `BuildWorld()` 一次性搭建，`UpdateVisuals()` 每帧无新增开销。无新增 UPROPERTY 成员。

## 低配（RX5600 / 32 GB）开销估算

- 可见地形约 32.8 万三角形（替换原 26.2 万纯色地形），约 50–60 个 Section 绘制调用；原 72 块碰撞地形不再渲染。
- 层岩约 6–8 万三角形 / 11 个 ISM；碎石约 3 千实例、约 3.6 万三角形 / 6 个 ISM；枯草约 1.2 千片、约 1.5 万三角形 / 4 个 ISM；脚印约 640 步、约 1.8 万三角形 / 3 个 Section；焦土约 9 千三角形 / 6 个 ISM。新增绘制调用约 30 个，全部为静态一次性构建。
- 新增实例均关闭投影（仅层岩 ISM 投影），材质实例约 50 个，无透明材质、无每帧参数更新。

## 自检与实机复核建议

- 已完成：静态括号/声明定义一致性检查、基线 diff 核对（仅改动暂存区 4 个源文件）、离线复算调色板分布（A 区霜蓝/霜白/冻泥占主导；B 区暖赭褐 + 焦黑/炭褐/灰烬；中东部冷灰蓝砾原）、UTF-8 BOM 补齐。按分工规则**未启动 UE、未编译**。
- 合并编译后建议复核：
  1. A 出生点朝前：应看到灰白霜地与金线外侧两串并行靴印；沿金线走到 B 火塘，靴印连续、不被路线色带遮住。
  2. B 火塘：不规则焦土与灰烬、炭枝，火源点燃/拾柴位置与原先一致。
  3. 跑动/跳跃/缩景岩射线：脚下碰撞与原版一致；观察 A–B 焦点层与粗网格交界无裂缝/闪烁。
  4. 日志检索 `Land 地表细节完成` / `Land 两串脚印` / `Land 风蚀层岩` 等统计。
- 可调参数集中在 `ChaogeLandscape.cpp`：`TrailLatWenwang/TrailLatFollower`（脚印带横向位置，若路线色带宽度变化需同步）、`TrailS0/TrailS1`（脚印起止里程）、`VisualHeightM` 的起伏幅度、`PickTerrainPalette` 的暖冷/霜/焦土阈值。
