# OpeningLand · 开场 A–B 地表 / 扫描岩群 / 脚印贴花（离线交付包）

> 范围：`Stage/World/OpeningLand` **唯一写入目录**。本包未启动/操作任何 UE 进程、未编译 C++、未运行 PIE、未改
> 现用 `Source/`、`Content/`、`Config/`、`Tools/`、`.uproject` 或其它会话文件。所有“通过”均为离线校验
> （真实工程数据 + 脚本静态检查 + 离线 UE Python API mock），**不代表实机材质编译或画面验收**。

## 1. 针对截图的诊断（真实数据）

参考截图：`Saved/ResidentReview/portrait_light_final/screenshots/01_default_spawn_hud_B_on.png`（1280×772）。
离线读取该图计算（见 `Reports/verification.json → baseline_screenshot_metrics`）：

| 区域 | 平均亮度 | 亮度标准差 | 平均梯度 | 说明 |
|---|---:|---:|---:|---|
| 近景右侧地表 `760,600–1230,730` | 0.596 | 0.089 | 0.0109 | 大片发灰匀色，缺少砂砾/冻土层次 |
| 中景地表 `900,420–1230,560` | 0.733 | **0.023** | **0.0046** | 大面积过曝浅白，纹理几乎被压平 |
| 背景坡面 `760,110–900,170` | 0.744 | **0.024** | **0.0038** | 右侧“白坡/假地平线”几乎无中高频细节 |

结合 `Content/Data/chaoge-terrain.bin` 实算：A 出生点（-704, 204, 12.0m）朝 B（-496, 92）方向约 100–130m 处
存在一段高 60–90m 的陡坡（约 -640…-597, 150…230），它才是开场画面顶部的“白坡/平滑地平线”，而不是可简单
用远景山模遮住的天空线。因此本包把“打破地平线”落实为**在这段可见坡面与崖脚布置真实扫描岩体 + 重做地表
材质**，而不是在远处堆巨大的山模。

同时定位现有问题来源（`Source/ThreeBody/ThreeBodyLandscape.cpp`，SHA-256 前 16 位 `0749f97dbc42f758`）：

- `M_ChaogeTerrain_Blend` 把大面积霜/雪调色板压过真实 2K 纹理，法线衰减、线性反照率偏高 → 白、平、匀。
- `BuildStrataOutcrops` / `BuildClusteredGravel` 使用匿名命名空间里的 `AppendOutcropRock` / `AppendBoulderRock` /
  `AppendGravelRock` 程序化多面体（八面双锥、扰动二十面体、环+顶点）→ 一眼多面体、等距碎石感。
- `BuildFootprintTrails` 用单个 PMC 多边形（靴底轮廓 + 土缘）逐印铺设 → 等距棕色“饼”，与地表无投影融合。
- A 前场左侧是木箱 / 周文王 / 追随者 tableau，路径左带为空；岩体应主要在右侧与中景崖壁，不抢人物。

## 2. 交付方案（待合并实现已落盘）

| 模块 | 落盘内容 | 关键规格 |
|---|---|---|
| 地表材质 | `M_OpeningLand_Terrain`（编辑器 Python 创建，幂等） | 15 个采样：现有 2K `T_Chaoge_Gravel/Rock` 双尺度 12 采样 + 现有 1K `Snow` 3 采样；1 个 HLSL 节点（76 表达式）；斑驳霜壳而非整片白；法线权重 0.92；`MaxAlbedoLuma=0.46`、`AlbedoScale=0.92`、`SnowCoverage=0.55` |
| 地表网格 | 保留原可见地形 PMC 与碰撞数据不变 | 仅切换材质（缺失自动回退旧混合材质/旧 PBR/纯色）、`SetReceivesDecals(true)`；粗 3m + 焦点 2m 层次/顶点掩码/焦土逻辑不动 |
| 扫描岩群 | `Source/OpeningLandRocks.inl`（纯数据）+ `BuildStrataOutcrops` 重写 | 真实 Megascans 扫描件 **39 件** 主岩体，**21 个 HISM 组**；按 `UStaticMesh::GetBounds()` 统一归一为目标高度 + 水平半径硬上限；取足印环最低可见地表半埋；无碰撞/无反射成员 |
| 扫描碎砾 | `BuildClusteredGravel` 重写 | 4 种真实扫描小石，**340 件**（全图不再 3000+ 多面体），**12 个 HISM 组**；只落岩脚/路线两侧/坡脚裙，带非均匀大小、尾迹与半埋 |
| 脚印贴花 | `M_OpeningLand_Footprint_Decal` + 2 张 512×2048 线性掩码 + 8 块 `UDecalComponent` | 金线 A–B 前 4 段 × 2 串（周文王步幅 0.842m / 追随者 0.727m）；0.84m 窄带居中投射，`GTrailPhaseM` 逐段把贴花首尾对齐到掩码空白带（折点端盖共点相接、零重叠、不切印），`TrailVOffset/TrailVScale` 按段映射；真实扫描砾石细节 × 冷褐土色 × 0.38–0.44 不透明度；无多边形靴印 |
| 新增扫描网格 | 9 个轻量 `.uasset` 从 `Stage/Fab/DarkRuinsSample` 增量复制（保留 `/Game/MS/3D/...` 原路径） | 合计 **8,602,125 B（8.20 MiB）**，单个 ≤1.70 MB；不复制 140–285 MB 的 Limestone/Rubble 大件、不复制示例主材质/贴图/VT |
| 合并/回退 | `Scripts/install_opening_land.py`（默认 dry-run） | 仅新增 9 个 Content/MS 文件；`git apply` 仅改 `Source/ThreeBody/ThreeBodyLandscape.cpp` 并新增 `Source/ThreeBody/OpeningLandRocks.inl`；反向回退仅在无漂移时执行 |
| 验证 | `Scripts/verify_offline.py`、`Scripts/mock_ue_check.py`、`Scripts/audit_opening_land_ue.py` | 离线 **272/272 PASS**；mock 双跑幂等通过；编辑器只读审计脚本待集成会话运行 |

### 2.1 开场镜头可见性与布局保护（真实地形 / 路线 / 拾取物数据复算）

- 参考镜头离线拟合（仅用于布点/校验，不改运行时控制）：`(-709.54, 206.81, 14.44)m`，yaw −23.74°，pitch −9.79°，FOV 55°。
- **39 件主岩体**分布：
  - A 前场右侧 4 件（S 17.5–44m，lat +5.4…+7.3m）；A 左侧在 S<55m **0 件**，木箱/周文王/追随者/主角画面不被岩体遮挡。
  - 崖脚与两侧走廊 24 件（S 58–248m，lat ±5.7…8.6m，左右错落、不等距）。
  - 右侧白坡/壁面 11 件（`wall_*`，目标高 2.2–6.0m、半径 2.6–5.8m）；其中 11 个离线投影落在画面可见壁带（x 472–1224, y 46–141），直接打散匀色白坡上缘与坡面。
- 全 39 主岩体 + 340 碎砾均通过：路线净空（含 `MaxRadius` 上界）主岩 ≥**3.72m**、碎砾 ≥**1.55m**（金线色带半宽
  1.25m）；脚印带净空主岩 ≥**1.96m**、碎砾 ≥**1.75m**；并避开 8 出生点、初始两人站位/木箱、13 枯树、13 拾取物、22 火源、
  B 火塘焦土、路标石堆、314 个旧碰撞/装饰岩位置及两片湖面。
- 视觉预览（**离线投影叠加，不是实机重拍**）：
  - `Docs/preview_screen_overlay.png`：真实参考截图 + 规划岩体/足迹带的离线投影与预算图例。
  - `Docs/preview_topdown.png`：A–B 走廊真实高程 hillshade + 全部岩体/碎砾/脚印带俯视。
  - `Docs/preview_footprints.png`：两张掩码与扫描砂砾底色的叠加预览。

### 2.2 明确不碰的部分

- `Source/ThreeBody/ThreeBodyLandscape.h`、`ThreeBodyWorldDirector.*`、`ThreeBodyGameMode*`、角色/照明/HUD/火源/交互/配置/Build.cs：
  **无补丁**。
- `BuildLandscapeDetail`、`BuildDryGrass`（另一会话负责草）、`BuildScorchedEarth`、共享辅助（`VisualHeightM`、
  `FineRenderedHeightM`、`TrailLat*`、`TrailS0/S1`、`DistanceToTrail`、`IsDryLand`、`IsNear*` 等）保持原样，补丁前后
  逐字节函数体一致已校验。
- `BuildTerrain` 的 72 块碰撞地形、`BuildRoutes`、`BuildWater`、`BuildFires`、`BuildPickups`、`BuildFigures`、`ApplySky`/
  `UpdateVisuals` 全部未改；新增 HISM/Decal 全部无碰撞、无重叠事件、无物理/导航。
- 光照、热源时序、B 火塘焦土顶点掩码、可收集物位置、金线/替代路线几何与宽度、镜头/移动参数均未改。
- 另一会话可能在 `BuildDryGrass` 或其它文件并行修改：本补丁的 hunk 只在 includes、材质常量、岩石辅助块、
  `BuildVisualTerrain`、section 2–4（含 `BuildFootprintTrails` 到 section 5 之前）；不动草/木箱/枯树/柴的锚点。

## 3. 文件地图

```text
Stage/World/OpeningLand/
├─ README.md                          # 本文件
├─ INTEGRATION.md                     # 常驻编辑器热合并 / 验收 / 回退 runbook
├─ CREDITS.md                         # 来源与许可
├─ Docs/
│  ├─ DESIGN.md                       # 选型、材质 HLSL、HISM 归一、贴花坐标与预算
│  ├─ VALIDATION.md                   # 离线验证 272 项、局限与实机待验清单
│  ├─ preview_screen_overlay.png      # 参考截图 + 离线投影
│  ├─ preview_topdown.png             # 真实地形 hillshade + 布点
│  └─ preview_footprints.png          # 掩码/地表合成预览
├─ Patches/01_ThreeBodyLandscape_OpeningLand.patch   # 9 hunks, 仅 Landscape.cpp
├─ Baseline/ThreeBodyLandscape.cpp    # 原始基线（SHA-256 0749f97d…）
├─ Source/
│  ├─ ThreeBodyLandscape.cpp          # 补丁后的完整参考副本（不直接覆盖使用）
│  └─ OpeningLandRocks.inl            # 新纯数据文件（39 主岩 + 340 碎砾规格 + 路径）
├─ Textures/
│  ├─ T_OpeningLand_Footprint_Leader.png     # 512×2048 RGB 线性掩码
│  └─ T_OpeningLand_Footprint_Follower.png
├─ Data/
│  ├─ assets_manifest.json            # 13 扫描件（4 现有 + 9 新增）SHA-256 / relay 路径
│  ├─ layout_plan.json                # 39 + 340 布点、来源地形 sha、镜头提示
│  ├─ layout_stats.json               # 净空/数量/预算/岩体计数
│  └─ footprint_masks.json            # 步幅/覆盖/低强度/拖痕/掩码统计
├─ Scripts/
│  ├─ generate_footprint_masks.py     # 重生成 PNG 与预览（numpy + Pillow，确定性）
│  ├─ generate_layout.py              # 重生成 inl/布局/清单（真实地形校验）
│  ├─ preview_layout.py               # 重生成两张布点预览
│  ├─ create_opening_land_assets_ue.py# 常驻编辑器内幂等创建材质/MI/导入 2 掩码
│  ├─ audit_opening_land_ue.py        # 编辑器内只读审计（真实 bounds/tris/材质绑定）
│  ├─ mock_ue_check.py                # 离线 mock UE Python API（非实机）
│  ├─ install_opening_land.py         # 安全增量导入/源码补丁/回退（默认 dry-run）
│  └─ verify_offline.py               # 一键离线验证（272 项）
└─ Reports/
   ├─ verification.json               # 机器可读最终结果
   ├─ mock_import_report.json         # 明确标注 mock 的双跑报告
   └─ verify_console.txt              # 最近一次离线验证控制台输出
```

## 4. 三条命令（离线）

```powershell
# 1) 默认 dry-run：不动任何现用文件，打印 9 个新增网格复制计划和 git apply 检查
python Stage\World\OpeningLand\Scripts\install_opening_land.py

# 2) 复跑离线验证（272 项；约数秒）
python Stage\World\OpeningLand\Scripts\verify_offline.py

# 3) 仅重新生成派生产物（如需改布点/掩码；只写 Stage/World/OpeningLand）
python Stage\World\OpeningLand\Scripts\generate_footprint_masks.py
python Stage\World\OpeningLand\Scripts\generate_layout.py
python Stage\World\OpeningLand\Scripts\preview_layout.py
# 之后重算补丁（若改了 inl 或 cpp）：见 INTEGRATION.md 或由集成会话重生成
```

> 实际合并顺序（先 `--apply-content` → 编辑器 Python 建资产 → `--apply-source` → Live Coding → PIE → 回退）
> 见 `INTEGRATION.md`。**不要直接复制 `Source/ThreeBodyLandscape.cpp` 覆盖现用文件**，除非确认无并行改动；
> 默认使用 `Patches/01_ThreeBodyLandscape_OpeningLand.patch`。

## 5. 验收口径（必须由后续常驻 UE 会话完成）

本包只承诺“离线正确且可安全合并”。真正高品质的最终判据是常驻编辑器默认主游戏 PIE：

1. 默认 A 出生点第一眼：近景不再是匀色白地；灰白冻土有砂砾/冻壳/斑驳纹理、正常强度与层次；右侧白坡被冷灰扫描岩体打散；左侧木箱/周文王/追随者/主角清晰不被遮挡、不加抢眼巨岩。
2. 沿 A–B 路径：两串脚印为贴地、略淡、深浅/轮廓不完全一致的冷褐土印，步幅可区分且不被路线色带盖住；无棕色等距“饼”。岩体与砾石为真实扫描轮廓、半埋自然、无多面体、无悬空、无堵路。
3. 近路碰撞、B 火塘焦土、拾取/交互位置、默认照明、天象/热源时序与退出 PIE 无残留/无报错均保持。
4. 4GB RX5600 目标：帧时间不高于当前基线显著恶化；`Land Opening ...` 日志无缺失、无材质编译错误。
