# OpeningLand 设计说明（离线准备）

## 1. 目标与边界

- 目标：默认实机开场第一眼（A 出生点朝东北、看向 B 枯树火场）与 A–B 走廊的高品质取景；解决：
  1. 近景/中景地面“匀色白地、过曝发平、缺少真实冻土颗粒”；
  2. 背景右侧高坡“平滑白墙/假地平线”；
  3. 一眼多面体的小石头与等距碎石；
  4. 等距棕色饼状多边形脚印；
  5. 岩体不抢人物/木箱/追随者留白，保留严寒荒原的克制。
- 非目标：不改主角、照明、天象、HUD、热源时序、交互、碰撞地形、路线数据、B 火塘焦土逻辑；不负责木箱/枯树/柴/草；
  不引入纯代码建模的可见几何。
- 硬约束：仅复用真实扫描网格与 PBR；不启动 UE、不编译；不新增 UCLASS/USTRUCT/UPROPERTY/反射成员；不引入静态可变
  UObject 状态、全局析构、跨 PIE 悬空引用；只新增少量内容资产；低配 RX5600 4GB 友好。

## 2. 画面问题定位（基于真实数据）

- **地形**：`Content/Data/chaoge-terrain.bin`（513×257，3m 网格）在 A（-704,204）→ B（-496,92）方向约 100–130m 处
  为一段 60–90m 高的陡坡；开场镜头里顶部的大面积浅白即该坡面，并非远山缺失。
- **材质**：旧 `M_ChaogeTerrain_Blend` 将霜/雪调色板大面积铺在地表，反照率偏高、法线在霜区衰减、对比不足；
  参考截图中近景亮度 0.596、中景 0.733（标准差 0.023）、背景坡 0.744（标准差 0.024，梯度仅 0.0038）。
- **石块**：旧 `ThreeBodyLandscape.cpp` 内 `AppendGravelRock/BoulderRock/OutcropRock` 用 8 面双锥、扰动二十面体、
  环+顶点手工拼石，并实例约 3000 件；截图里的橙白多面体碎石与生硬排布来源于此。
- **脚印**：旧实现逐印 PMC 多边形（靴底 + 土缘），与地表没有投影融合，视觉上为棕色平片，且密度/轮廓较规则。

## 3. 素材选择（真实扫描、紧凑 2K、低显存）

### 3.1 新增 9 个轻量扫描网格（来自 `Stage/Fab/DarkRuinsSample/Content/MS/3D`，SHA-256 逐个入清单）

| 资产 ID | 源目录（`/Game/MS/3D/...` 保留） | 字节 | 角色 |
|---|---|---:|---|
| `iceland_assembly` | `Icelandic_Rock_Assembly_tdbmcflda/SM_..._N1` | 1,085,231 | 冰岛风蚀**群岩组合**（主岩群核心） |
| `iceland_plates` | `Icelandic_Rock_Plates_skxfS/SM_..._N1` | 1,397,866 | 冰岛层叠岩板/岩台 |
| `boulder_a` | `Beach_Boulder_ukopeijs/SM_..._01_N1` | 911,834 | 中大型半埋漂砾 A |
| `boulder_b` | `Beach_Boulder_ukopeess/SM_..._01_N1` | 1,027,606 | 中大型半埋漂砾 B |
| `boulder_c` | `Beach_Boulder_uisjbbis/SM_..._01_N1` | 813,736 | 中大型半埋漂砾 C |
| `pebble_c` | `Beach_Rock_wenobjws/SM_..._01_N1` | 108,952 | 小砾石/碎砾 C |
| `pebble_d` | `Nordic_Beach_Rock_uknnfet/SM_..._02_N1` | 53,714 | 小砾石/碎砾 D |
| `quarry_ridge` | `Quarry_Cliff_ubjuddqda/Smart/SM_..._00_N1` | 1,519,077 | 采石场破碎岩脊/坡面岩块 |
| `coastal_cliff` | `Huge_Nordic_Coastal_Cliff_venrdcgga/SM_..._03_N1` | 1,684,109 | 大型海岸崖块，用作壁面主扶壁 |
| **合计** | 9 个新增网格 | **8,602,125 (8.20 MiB)** | 单个 ≤1.70 MB |

- 只复制 `.uasset` 网格本体，**不**复制示例贴图、主材质 `M_MS_CustomGeneral`/Smart 主材质、函数、VT 或示例关卡。
- 每个新网格内部只引用自身 `/Game/MS/3D/<name>/...` 与一个 relay MI 路径；脚本在该空路径新建轻量 MI（父为现有
  `M_ChaogeDarkRuinsRock` 或本包同级色调 MI），资产加载 100% 可解析。
- **为何不取 Limestone / Limestone_Rubble / Quarry_Cliff_ub5tefsda**：源码包中这些网格 141–286 MB、法线 56–72 MB、
  8K/4K 贴图链带 VT；在 4GB 显存上单个都超过本包全部预算。保留其“风化石灰岩/巨崖”视觉意图由 `coastal_cliff`、
  `quarry_cliff`、`quarry_ridge`、`iceland_*` 等轻量 Megascans 件实现。

### 3.2 复用的 4 个现有扫描件（`Content/MS/3D`，零复制）

`quarry_cliff`（4,615 tris）、`cracked_cliff`（5,574 tris）、`rock_a`（446 tris）、`rock_b`（490 tris）。既有项目路径与
文件字节不变；只通过 C++ HISM 实例化与颜色变体 MI 复用。

### 3.3 材质复用与新增纹理

- 岩石主材质：**直接复用**现有 `/Game/Chaoge/DarkRuins/Materials/M_ChaogeDarkRuinsRock`（UV0、2K
  `T_Chaoge_Rock_D/N/R`、法线 XY 归一、粗糙度 [0.35,0.98]、Specular 0.32）；新建 3 个色调 MI：
  `Buff (0.84,0.76,0.64)`、`Cold (0.65,0.73,0.83)`、`Dark (0.40,0.41,0.44)`。不新建岩石母材质、不复制大贴图。
- 地表主材质：新建 `/Game/Chaoge/OpeningLand/Materials/M_OpeningLand_Terrain`：
  - 12 个采样来自现有 2K `T_Chaoge_Gravel_{D,N,R}`（sandy_gravel_02）与 `T_Chaoge_Rock_{D,N,R}`（rock_boulder_dry）的
    近/远双尺度（远权重 0.38；Gravel 近 4.55m/远 14.7m 旋转 24°/−38°；Rock 近 2.94m/远 10.5m 旋转 67°/−21°）；
  - 3 个采样来自现有 1K `/Game/Iceland_Environment/Textures/Snow/T_snow_02_{diff,nor,rough}_1k`（单尺度 2.78m 旋转 12°），
    用于真实雪/霜颗粒；sampler 类型由脚本按每张贴图自身 `compression_settings/srgb` 动态选择，不改旧贴图设置。
  - 76 个表达式（mock 统计）：3 个世界噪声（38m/6.9m/0.95m）+ 1 个 Custom HLSL 节点输出 BaseColor / NormalOut / RoughnessOut。
  - 关键调色：冷土≈`0.88×[0.78,0.88,1.01]×grayscale-mixed gravel`（线性 luma 约 0.15–0.18）、暖土≈`0.92×[0.98,0.90,0.81]`；
    霜壳仅由 `snowField = 0.62c + 0.34·SnowCoverage + 0.42·(0.62NMacro+0.38NMid) − 0.38 − 0.22·rockMask` 经
    `smoothstep(0.46,0.80)` 生成斑块，且被岩性/焦土/细噪声打断；雪色 `SnowD × [0.46,0.50,0.55]` 并乘 0.86–1.04 变化，
    不再使用旧版高亮冷色调色板整片铺白。
  - 反照率上限 `MaxAlbedoLuma=0.46`，总乘 `AlbedoScale=0.92`；粗糙度取真实 R 图并按雪/焦土混合，夹 [0.32,0.96]；
    法线直接使用引擎已解码 N（无二次 `*2-1`），混入真实雪法线，`NormalStrength=0.92`（旧 0.80 且雪区衰减）；Specular 0.30。
  - 标量参数默认：`NormalStrength 0.92 / RoughnessScale 1.0 / MaxAlbedoLuma 0.46 / SnowCoverage 0.55 / AlbedoScale 0.92 /
    MicroContrast 1.35`；C++ 运行时对自建材质 MID 再写入后 3 项。
- 脚印贴花：新建 `/Game/Chaoge/OpeningLand/Materials/M_OpeningLand_Footprint_Decal`：
  - `MD_DeferredDecal` + `BLEND_Translucent`、`tangent_space_normal=False`；`BaseColor`、`Roughness`、`Opacity` 连接后，
    UE 5.9 自动走 DBuffer Color/Roughness（无需已弃用的 `DecalBlendMode` 属性；`r.DBuffer` 默认开启）。
  - 采样 `FootprintStrip.R`（线性掩码，Wrap）作为 Opacity 源；采样现有 `T_Chaoge_Gravel_D` 细节（UV×8）经 `luma`
    调制土色，避免纯色平涂；`MudOpacity` Leader 0.44 / Follower 0.38、`MudRoughness` 0.90/0.92、`MudColor` 偏冷褐。
  - 仅新增 2 张 512×2048 不可压缩线性掩码（每张约 46–52 KB PNG；GPU BC 掩码约 ~1 MiB 级），不改旧贴图。

## 4. 运行时 C++ 设计（仅 `ThreeBodyLandscape.cpp` + 纯数据 `.inl`）

### 4.1 地表与倒角接收

- `BuildVisualTerrain` 优先载入 `M_OpeningLand_Terrain`，缺失时按旧 `M_ChaogeTerrain_Blend` → 旧 `M_ChaogeTerrain_PBR` →
  暖砂纯色逐级回退；地形顶点/三角剖分/法线/顶点掩码公式（`EvaluateTerrainField`）与碰撞地形完全不动。
- `CommitTerrain` 仅把 `SetReceivesDecals(false)` 改为 `true`，让 2 块可见地表接收 DBuffer 贴花。

### 4.2 扫描岩体归一与贴地（`OpeningLandRocks.inl` + 新 helper）

`OpeningLandRocks.inl` 为纯数据：13 条网格路径、13 条 relay 路径、3 条色调 MI 路径、2 条脚印 MI 路径、39 条
`FOpeningRockSpec`、340 条 `FOpeningPebbleSpec`。无反射宏、无 UObject、无 TArray、无静态可变变量。

每条主岩 `ComputeOpeningRockTransform(Bounds, X, Z, Yaw, Height, MaxRadius, SinkFrac, FootRadius)`：

1. `Horiz = max(sqrt(ExtX²+ExtY²), 1cm)`；`s = min(Height·100 / (2·ExtZ), MaxRadius·100 / Horiz)`；
   因此无论扫描件原生尺寸是 0.2m 还是 60m，最终可见高度≤目标、水平包围半径≤`MaxRadius`，防止异常巨物。
2. 最低落地点：在中心 + 8 个方位（半径 `MaxRadius·FootprintScale`）调用 `RenderedGroundHeightM()`：
   焦点矩形内用既有 `FineRenderedHeightM`（2m 层，含 `FineLift`），矩形外用 `CoarseRenderedHeightM`（3m 网格同对角线
   三角插值）→ 贴的是**实际可见网格**而非连续噪声，坡面上不会悬空露底。
3. `CenterZ = GroundMin·100 + SinkFrac·Height·100 − (Bounds.Origin.Z − ExtZ)·s`；再补偿包围盒非居中轴心
   （水平 `Bounds.Origin.XY·s` 随 Yaw 旋转；Z 轴心计入上式），让归一后的包围盒中心落在规划 `(X,Z)`。
4. 纯 Yaw 变换（无 Pitch/Roll，避免坡面悬角）；实例 `FTransform(Yaw, Loc, s)` 加入按 `(Asset, Tone, Shadow)` 分组的 HISM；
   仅近/中路岩体开投影（壁面及远处岩体 `bCastShadow=false`），砾石一律不投影。

`NewOpeningRockHISM` 统一设置 `Movable / NoCollision / no overlap / no physics / no gravity / no nav / no decals /
no DF / no dynamic indirect`，每次搭建至多 21+12=33 个 HISM 组件（按色调与投影布尔分组），全部由 Director 持有、随
World 销毁，无额外持久成员。

### 4.3 岩群与碎砾布局

- **主岩体 39 件**（`layout_plan.json` 可逐条审）：
  - 前场 A 右侧 4 件（S 17.5–44m，lat +5.4…+7.3m）：1 块半埋漂砾 + 1 组风蚀群岩 + 1 块薄板 + 1 块漂砾，均带碎砾裙；
  - 左侧 S 58m 起 3 件（板岩台、群岩、漂砾），让开木箱/周文王/追随者及主角起始画面；
  - 崖脚/两侧走廊 24 件（S 58–248m）：`iceland_assembly` 8、`iceland_plates` 8、`boulder_*` 12、`cracked_cliff` 等，
    交替错位、目标高 0.4–2.2m、`MaxRadius` 0.95–3.0m；
  - 右侧可见壁面 11 件（`wall_*`）：A 前场看去的白坡/坡面与上缘，目标高 2.2–6.0m、半径 2.6–5.8m、`FootprintScale` 0.58–0.62，
    含 `coastal_cliff`、`quarry_cliff`、`quarry_ridge`、`iceland_assembly/plates`、`cracked_cliff`；全部 `bCastShadow=false`
    以避免远处大阴影开销与杂乱；11 件离线投影均落在截图可见壁带内（x 472–1224, y 46–141）。
- **碎砾 340 件**（4 个真实小扫描：`rock_a` 112 / `rock_b` 116 / `pebble_c` 66 / `pebble_d` 46；高度 0.055–0.30m，
  半径上限 0.36m，半埋 32–46%）：由主岩脚部裙（202 件）、24 处路侧不对称簇、6 处壁脚碎屑扇组成；沿坡向/切线有短尾迹，
  部分有较大“锚石”，不再全图铺满。
- 真实约束（`generate_layout.py` 生成时检查 + `verify_offline.py` 独立复算）：
  - 路线：`route_dist(x,z) ≥ 半径 + 1.65`（主岩）/ `+1.55`（碎砾）（金线/替代路线合计 7 条）；
  - 脚印带：到足迹中心带距离 ≥ `半径 + 0.62`；
  - 出生点 A：主岩 ≥4.4m+半径、碎砾 ≥3.0m+半径；其它区域出生点 2.6/1.8m；
  - 初始两人站位：主岩 ≥2.0m+半径、碎砾 1.15m+半径；木箱位于周文王旁约 1.4m 内，被同范围覆盖；
  - 13 枯树 `collideRadius+0.9/0.45`、13 拾取物 `0.9/0.45`、22 火源 `2.4/1.0`、B 火塘 `7.5/5.5`、所有路标石堆
    `1.1/0.6`、旧 314 岩 `1.08×半径+0.65/0.25`、两湖 `LakeQ<1.06`；
  - 实测最小净空：主岩距路线 **3.72m**、距脚印带 **1.96m**；碎砾距路线 **1.55m**、距脚印带 **1.75m**；A 前场左侧 S<55
    主岩 0 件。

### 4.4 脚印贴花

- 2 张 512×2048 线性掩码（`Textures/`，由 `generate_footprint_masks.py` 确定性生成，可按需复现）：
  - 覆盖带宽 0.84m × 沿路 16.0m（横 610 px/m、纵 128 px/m，1 texel≈1.6mm×7.8mm）；
  - 每步由脚跟/前掌/鞋尖/足弓 4 个软 SDF 叠加 + 压痕光晕 + 胎纹微调制；步幅 0.842m（19 印/16m，Leader）与
    0.727m（22 印/16m，Follower），每步横移 ±3cm、朝向 ±0.06rad、长宽 ±5–6%、强度 0.36–1.0（含 3/5 个淡印）、
    4/2 个前掌拖痕、1 个前掌缺失印；沿路方向首尾无切印（掩码在 V 方向周期连续）。
  - 横带内墨迹范围约 ±0.14m，离 0.42m 带边有 ≥0.28m 透明余量，横向不会把鞋印切边。
- C++ `BuildFootprintTrails`：对金线前 4 段按 `TrailS0=10`、`TrailS1=258.13` 裁剪（均由原辅助函数给出），每段 × 2 串生成
  1 个 `UDecalComponent`，共 **8 块**。每块：
  - `DecalSize = (DepthHalf, 0.42m, SpanLen/2)`；中心位于该段切向中点 + 左右串横向偏移 `TrailLatWenwang/Follower(MidS)`；
    中心高度取 5×3 个地面采样的 min/max 中点，`DepthHalf = (max−min)/2 + 2m`，足以覆盖坡面起伏与路肩；
  - 局部轴：`X=向下`（投射方向）、`Y=右法向`、`Z=X×Y=路线切向`；匹配 UE 贴花 UV 约定（`DecalUV=(localZ,localY)`：
    `TexCoord.x` 沿路、`TexCoord.y` 横带，脚本里 `strip_uv = (across, along·TrailVScale + TrailVOffset)`）；
  - 每个贴花建一个 MID（父为 2 个脚印 MI），写 `TrailVOffset=GTrailPhaseM[Trail][Seg]/16`、`TrailVScale=SpanLen/16`；
    不在折点前后外延重叠。`GTrailPhaseM` 由 `generate_layout.py` 读取真实掩码行后逐段选取，使每块直段贴花首尾都落在掩码
    空白带（端点到最近墨迹 ≥0.06m；实际 Leader 0.155/0.114/0.130/0.260m，Follower 0.135/0.138/0.072/0.166m）。
    因此折点处贴花端盖仅共点相接、零重叠，既不会重复旋转叠画同一枚鞋印，也不会把鞋印切半；段内仍按 16m 周期连续。
  - 0.84m 带内墨迹最坏侧偏（弧线偏离直段 0.254m + 掩码墨迹 0.137m = 0.391m）仍 < 0.42m 带半宽（已校验）；
    带内边缘与 2.5m 金线色带（半宽 1.25m）保持 ≥0.05–0.10m 净空，实际脚印墨迹距路线中心线更远 ≥0.35m。
  - 无碰撞；退出 PIE 时随 Director 销毁，MID 同时挂入 `MaterialRoots` 保持生命周期。

## 5. 低配开销估算（实机以 audit/帧时间为准）

| 项 | 数量/预算 |
|---|---|
| 新增网格包 | 9 个 / 8.20 MiB（最大 1.70 MB）；+ 复用现有 4 个 |
| 主岩 HISM 实例 | 39（21 个组件，按资产×色调×投影分组；含投影 10 组、无投影 11 组） |
| 碎砾 HISM 实例 | 340（12 个组件，资产×色调，全部不投影） |
| HISM 总组件 | ≤33（约 33 draw 批次 × LOD；HISM 自动 LOD0–LOD4） |
| 已知 4 资产的 LOD0 三角估计 | ≈20.0 万（39 主岩中 17 个属已知统计，340 碎砾按 ~460 tris 估）；新增 9 件三角以编辑器 audit 实际值为准，单件包 ≤1.7MB 且 HISM LOD 生效 |
| 材质 | 2 个新母材质（76 / 25 表达式）+ 14 MI；地形 15 采样、3 噪声、1 HLSL；贴花 2 采样 |
| 新贴图 | 仅 2 张 512×2048 线性掩码（约 1–2 MiB 压缩显存级）；其余全部复用现有 2K/1K |
| 贴花 | 8 个 Deferred Decal（DBuffer Color/Roughness；无新增大贴图） |
| 碰撞/导航/物理 | 新增 0；旧 72 块碰撞地形、角色移动/射线、玩法逻辑不变 |
| 每帧逻辑 | 新增 0（仅 BuildWorld 一次性搭建） |

## 6. 关键风险与已采取的控制

| 风险 | 控制 |
|---|---|
| 无 UE 实机，材质节点/HLSL 可能编译细节差异 | 复用已工作 SurfaceNext 的 GraphBuilder/采样写法；仅用简单 HLSL 运算；mock 校验连线/参数/双跑；实机 `import_report.json`/日志/截图验收；保留回退链 |
| 新增扫描件被误认为含 VT/大贴图 | 只复制 SM_*.uasset；逐文件检查无 Custom/Smart/MSVT/VirtualTexture 字符串；无贴图导入 |
| 网格原生尺寸/轴心未知 | 运行时 `GetBounds()` 同时限高与限半径并补偿 XY/Z 轴心；离线只以 `MaxRadius/Height` 预算做净空与构图 |
| 坡面岩体悬空 | 8 向足印环取最低可见地表 + SinkFrac；无 Pitch/Roll；实机 audit 可看真实 bounds 后微调 Sink |
| 贴花在 4GB/DBuffer 配置不显示或过强 | `BLEND_Translucent+DeferredDecal` 在 UE5.9 自动 DBuffer；保留 `MudOpacity` MI 可调；若 DBuffer 关闭按 INTEGRATION 表排查；源码回退即可恢复旧实现 |
| 并行会话改同一 cpp | 补丁只覆盖 5 类锚点；不与草/焦土函数相邻到正文；安装前哈希/`git apply --check`；失败即停、绝不整文件覆盖 |
| 视觉调参成本 | 颜色/覆盖率/强度集中在 6 个地表标量、2 个 MI 参数与 `layout_plan` 站点表；`generate_layout.py` 一键重生 `.inl` |
