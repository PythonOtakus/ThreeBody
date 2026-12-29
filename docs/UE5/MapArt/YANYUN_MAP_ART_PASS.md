# 朝歌之路 · 整体地编优化（Yanyun Art Pass）交付说明

日期：2026-12-26  
范围：A–H 全图可见美术优化（地表调色与去条纹、空气透视与统一后处理、远景雪山、写实林境与湖岸/林下植被、箱庭式林丛围合、PN 写实草甸、巨型锥形露头收敛、四类穿帮修复）。  
原则：**只改可见外观，不改碰撞/玩法/任务坐标/存档**；不修改 `Tools/OpenEditor.ps1`、`Config/`、`.uproject`；全部改动可通过恢复源码与清单回退。  
参考研究：[REFERENCES.md](REFERENCES.md)（Tomb Raider hub/箱庭、Black Myth: Wukong UE5/关卡得失、Ghost of Tsushima / Horizon / Crysis 草地渲染综述）。

## 1. 设计蓝图

- 整体设计图：[yanyun_overall_map.png](yanyun_overall_map.png)（可交互 HTML：[yanyun_overall_map.html](yanyun_overall_map.html)）
- 审美草案：[doubao_art_direction.txt](doubao_art_direction.txt)
- 核心方向：山水骨架先行、三层景深、路径即叙事、植被按湿度/坡度成群落、去沙漠化用色、暖侧光+冷天光统一；第二轮进一步强化“门槛林丛—围合小院—地标背景林—步移景异”的箱庭节奏，并把草地从“散点草簇”升级为写实扫描草甸。

## 2. 已落地内容

### 2.1 地表调色（新材质，纯调色+世界噪声，彻底去条纹）

- 新增 `/Game/Chaoge/SurfaceNext/Materials/M_ChaogeTerrain_Yanyun`，由 [import_yanyun_terrain_ue.py](../../../Stage/World/SurfaceNext/Scripts/import_yanyun_terrain_ue.py) 生成；旧 `M_ChaogeTerrain_Blend` / `M_ChaogeTerrain_Valley` / `M_ChaogeTerrain_PBR` 未改动。
- **去条纹**：`PaletteMix` 土壤=1.0 / 岩石=0.94 / 焦土=1.0，贴图明暗细节钳制到 0.96–1.04，法线强度 0.96→0.36，不再让贴图方向性纹理主导地表；改为纯调色色带 + 3 层世界坐标噪声 + 低饱和苔斑/草甸色块。
- 色带为 **暖赭 → 灰褐/橄榄 → 中性灰 → 冷灰蓝 → 霜白/雪白**；冷色段去掉青绿/高饱和蓝跳变，消除雪线彩虹色带。
- `ThreeBodyLandscape.cpp` 的 `EvaluateTerrainField` 暖区基线 0.60→0.50；`BuildVisualTerrain` / `BuildFootprintTrails` 优先加载 Yanyun 材质，缺失自动回退 Valley。

### 2.2 天空、雾与统一后处理

- `BuildSkyActors`：统一调色（饱和 0.97、对比 1.04、阴影饱和 0.94、阴影对比 1.0、阴影增益 0.96/1.00/1.05、高光增益 1.06/1.01/0.93、Filmic 曲线、暗角 0.22、曝光 +0.18 EV），保留 SSR/AO/Bloom/MotionBlur。
- `ApplySky`：仅对偏暖日光做去橙中性化（70%×Warmth，保留寒夜/蓝日冷光）；补光 1.4×、天光 1.65×；阴影补光以同亮度中性灰混入 35% 去死蓝；雾色向冷青灰收拢并保留朝阳方向暖散射，开启高度衰减与最大不透明度。

### 2.3 收敛巨型锥形露头与山坡嵌石

- `ThreeBodyRouteArt.inl::Populate`：删除陡坡大石露头循环，改为仅在 **缓坡脚/台地边缘（Rise 2.2–4.6）** 散落 2.0–4.0m 低矮岩块；`Boulders` 仅在 Rise≤4.5 缓坡放置并下沉；路旁岩块仅在 Rise≤5.5 处放置、高度压低并减少 88% 概率。
- 保留 C 缩影岩 P1 岩檐、分岔岩片/脚印/湖岸卵石等既有叙事小景。

### 2.4 远景山体环（干净网格重建，根治悬空碎片/白色平板/尖刺）

- **最终方案**：仅使用已入库 `Iceland_Environment` 的 `SM_Mountain_02..09`（8 种完整写实雪山网格，原槽为 WorldGridMaterial，运行时覆盖为 `MI_Iceland_Mountains_03` 偏岩 / `_04` 偏雪），共 **32 个独立 StaticMeshComponent**：南北外圈各 9 座（中心 `|Z|=1300–1380m`）、东西外圈各 5 座（`|X|=1520–1600m`）、四角补位 4 座（`±1420, ±1050m`）。这些网格按 1/100 比例制作（10.24m 宽），统一 XYZ 缩放 **62–76**，实际宽约 635–778m、高约 125–360m；禁用竖向量向拉伸。
- **落地与安全距离**：按网格真实 `Bounds.Min.Z` 落地，基底下沉到可玩边界地表 -14m 隐藏底边；南/北外圈最近边缘距可玩边界约 **570m**，不会压顶或穿入可玩区。全部无碰撞、无导航影响、**关闭投影**，Cull 5km。
- **根因排查（逐类隔离截图证据）**：
  - `SM_Mountain_01`：网格自带悬浮白色弧带碎片 → **永久弃用**（用户截图左上/右上漂浮白带来源）；
  - `SM_Iceland_Plateus_01`（配 MI_06）：悬浮黄色岩石碎片 → **弃用**；
  - `SM_Iceland_Crest`：高处可见白色平板顶/条带 → **弃用**；
  - `SM_Iceland_Mountain_02`：竖向尖刺碎冰感过强 → **弃用**；
  - 原实现 `ZScale 0.55–0.78` 相对 XY `0.36–0.46` 造成 1.5–2 倍竖向拉伸，是尖刺/高墙观感的重要成因，已改为统一缩放。
- **持久化复拍**：`Saved/MapArtPass/snow_fix_final/`（含高地 `gh_n`、`gh_e`、`east_high_s`、`south_ridge_s/se`、`north_ridge_n` 与 A/B/G 等机位）；日志确认 `Iceland 远景山体环完成：32 座（SM_Mountain_02..09 干净网格 + MI_03/04，统一缩放，无悬空碎片网格）`。

### 2.5 写实林境与湖岸/林下植被（在线 Fab 免费 Megaplants + 箱庭围合加密）

- 已安装 8 个免费 Megaplants 包到 `Content/Megaplant_Library/`（详见根目录 `ASSET_MANIFEST.json` / `CREDITS.md`）：银杏、巨竹、日本桧柏、垂柳、欧洲蕨、蒲草、干芦苇、日本虎杖；其中虎杖因首次 SkinnedAsset 构建内存需求过大（单变体估算 4.6GB，触发编辑器 OOM）**未接入场景**；银桦、黑桤木未安装。
- **适配方式**：主网格只含树干/茎，叶片在 `Instances` 下独立 StaticMesh；原材质实例父级依赖未启用的实验插件 `ProceduralVegetationEditor`。未改 `.uproject`、未启用插件；新建自有 `M_Yanyun_Bark`（不透明）与 `M_Yanyun_Foliage`（双面遮罩，含 Skeletal/Static/Instanced/Nanite Usage 标记），由 [make_tree_materials_ue.py](../../../Stage/World/Yanyun/Scripts/make_tree_materials_ue.py) 生成，用各包贴图 MID 调色，枝叶用静态枝叶簇 HISM 批量附着。
- **箱庭式围合（第二轮新增）**：按“门槛林丛—围合小院—地标背景林—步移景异”在 C 岩檐、D 营地、E 台地、F 巨摆、G 王宫、H 湖岸补充成对/半环状银杏、巨竹、桧柏、垂柳、蕨类与蒲草/干芦苇簇；主路中央保持 4.8m 净空，D 营地保留望向石窗/湖面的视线，H 湖岸保留湖面远景；不制造假可走边界（全部无碰撞）。
- **当前落位（792 个主体组件 + 24,297 个枝叶 HISM 实例 / 54 组）**：

| 物种 | 主体组件 | 枝叶 HISM 实例 | HISM 组 | 用途与分布 |
|---|---:|---:|---:|---|
| 银杏 Ginkgo | 197 | 8,274 | 5 | C/D/E/F/G/H 成片秋金林丛与门槛框景，金黄 Tint |
| 巨竹 Giant Bamboo | 162 | 5,184 | 7 | C 背坡、D 营地、E/F、G 坡与 H 湖南岸的密集竹林 |
| 日本桧柏 Japanese Cypress | 138 | 6,348 | 6 | A/B 霜原林缘、E/F/G 深绿常绿林丛与地标背景林 |
| 垂柳 Arroyo Willow | 41 | 1,066 | 8 | 避热湖/浸泡湖岸线与 D 营地水岸围合 |
| 欧洲蕨 Bracken Fern | 182 | 2,366 | 8 | 林缘/树下地被与林下中层叶片 |
| 蒲草 Common Bulrush | 55 | 770 | 8 | 双湖浅滩水草（叶+蒲棒） |
| 干芦苇 Dry Common Reed | 17 | 289 | 12 | 湖岸稍高处金黄枯苇带 |

- 日本桧柏原 `T_Japanese_Cypress_Foliage_01_CA` 贴图 alpha 全为 0（素材异常），暂用竹叶 CA 深绿染色替代。
- 所有新植被避开路线（4.8m 净空）、火源、拾取物、皮帐、金字塔、巨摆与任务点；滨水植物限制在近岸带且不没入过深水体（地面 > -0.35m）。

### 2.6 全图写实草甸（在线 Fab 免费 Project Nature Grass Library）

- **资产来源**：`temperate Vegetation: optimized Grass Library`（Project Nature，Fab 免费，listing `8b68642e-35f4-438e-82b4-799fc2228303`，`Content/PN_GrassLibrary/`，约 1.09 GB，110 个扫描草丛网格；原 `MA_Grass` 为 Masked + Two-Sided Foliage + Pivot Painter 风动 + Subsurface，8K 母贴图 `springGrass_Albedo_8k_I` / Normal / Opacity）。**未启用 `ProceduralVegetationEditor`，未改 `.uproject`，未新建材质资产**；运行时创建 MID 仅覆盖 `Tint` / `Brightness` / `Saturation` / `ColorVariation`。
- **选用草种**：18 个低面数扫描草丛（50–478 面，平均约 222 面/簇）；贴地草毯只用 6 个 50–356 面超低面数草丛（平均约 154 面/簇）。
- **两层分布**：
  1. **主草层**：沿 7 条主/支路走廊（46 段、约 3,985m）2.05–30m；0.46m 抖动网格 + 0.25m 空间去重 + 双尺度噪声斑块（13m / 4.2m）；2.05–4.5m 路缘降密降尺、4.5–14m 核心 ×1.25、14–24m ×0.70、24–30m ×0.30。
  2. **贴地草毯层**：A–H 八个分区圆盘（半径 0.95×分区半径）+ 路缘 2.05–6.5m 带 + **F 巨摆入口 (390,-70,r62)** 与 **F/G 宫门鞍部 (560,-150,r66)** 两个补谷圆盘（主路线在宫门处经 `ThreeBodyPalaceLayout` 改道到 WestPass，原走廊留下空档）；0.42/0.44m 步长 + 0.22m 去重。
- **分区色型（按最近 `Regions[A–H]` 分配）**：
  - 青绿 Lush：`Tint(0.86,0.98,0.70)` / Brightness 0.98 / Saturation 0.95 / ColorVariation 0.08
  - 霜白 Frost：`Tint(0.94,0.88,0.68)` / Brightness 0.94 / Saturation 0.72 / ColorVariation 0.07
  - 金橄榄 Golden：`Tint(1.00,0.90,0.64)` / Brightness 0.98 / Saturation 0.88 / ColorVariation 0.08
  - 湿绿 Wet：`Tint(0.80,0.95,0.68)` / Brightness 0.96 / Saturation 1.00 / ColorVariation 0.08
- **关键修正：ColorVariation**：PN 母材质默认 `ColorVariation = 0.02`；最初设为 0.28–0.35 时 SpeedTree 逐实例变色过强，产生白/薄荷/黑褐“彩色纸屑”观感；降到 0.07–0.08 后恢复自然草绿/枯草黄，是真实感提升最大的单项修正。
- **路缘与过滤**：2.05–4.2m 优先短草、尺度 0.55–0.95、密度 0.30–1.0 渐入；`IsMeadowSpotFree` 排除路线 <2.05m、脚印道 <0.65m、坡度 >0.40、湖岸 LakeQ<1.16、营地/岩檐/火源/拾取/树/巨摆安全区。草簇全部无碰撞，保留踩实土路与裸土呼吸斑。
- **当前落位**：**351,438 簇**（青绿 130,950 / 霜白 41,557 / 金橄榄 155,810 / 湿绿 23,121），**72 组 HISM**；矮草 cull 90→130m、高草 110→150m；无 Tick。原 `OpeningArt::BuildDryGrass` A–B 既有 230 簇干草保留，不再使用 OpeningArt 草作为全图草甸。

### 2.7 四类穿帮修复

1. **远处雪山渲染 bug（已根治）**：先移除悬空碎片网格 `SM_Mountain_01`，但复测在东南高地仍发现 `SM_Iceland_Plateus_01` 悬浮岩石、`SM_Iceland_Crest` 白色平板顶、`SM_Iceland_Mountain_02` 尖刺；最终全部弃用，改用干净 `SM_Mountain_02..09` + `MI_Iceland_Mountains_03/04`，统一缩放 62–76 并外推到边界外约 570m。A 区向西/西北与东南高地 360° 环视均无悬浮碎片、无白色平板、无尖刺墙，仅保留自然的远处雪峰天际线。
2. **脚印悬空**：`BuildFootprintTrails::AppendPrint` 原用仅适用于 A–B 精修区的 `FineRenderedHeightM`，导致 C→D 分岔脚印按精修区边缘高度浮空；改为统一采样 `ThreeBodyLand::RenderedGroundCm`，D 营地/分岔脚印已贴地。
3. **山体嵌石人为感**：删除陡坡大石露头循环并过滤陡坡 `Boulders`/路旁大石；只保留缓坡脚低矮岩块，山坡表面不再出现“贴片巨石”。
4. **雪地彩虹色带 / 草地条纹**：冷色带改为低饱和中性灰蓝过渡并降低冷度噪声幅度；地表材质改为纯调色+噪声苔斑、弱化法线与贴图明暗细节，条纹与彩虹色带消除。

### 2.8 新增源码、脚本与文档

- `Source/ThreeBody/ThreeBodyYanyunArt.inl`（新文件，10 个函数，全部登记进 `docs/UE5/NATIVE_FUNCTIONS.json`）
- `Source/ThreeBody/ThreeBodyWorldDirector.cpp`（含入新 inl、`BuildLandmarksAndProps` 末尾调用、`BuildSkyActors` / `ApplySky` 调光）
- `Source/ThreeBody/ThreeBodyLandscape.cpp`（Yanyun 材质切换与回退、`EvaluateTerrainField`、脚印贴地采样、法线强度）
- `Source/ThreeBody/ThreeBodyRouteArt.inl`（`Populate` 露头/嵌石收敛）
- `Stage/World/SurfaceNext/Scripts/import_yanyun_terrain_ue.py`
- `Stage/World/Yanyun/Scripts/make_tree_materials_ue.py`
- 新资产：`M_ChaogeTerrain_Yanyun.uasset`、`M_Yanyun_Bark.uasset`、`M_Yanyun_Foliage.uasset`；新下载：`Content/PN_GrassLibrary/`（Fab 免费草地库）
- 研究笔记：`docs/UE5/MapArt/REFERENCES.md`；资产台账：`ASSET_MANIFEST.json` / `CREDITS.md`

## 3. 验证记录

| 项目 | 结果 | 证据 |
|---|---|---|
| 普通原生边界测试 | `TOTAL=861 PASSED=861 FAILED=0` | `Saved/MapArtPass/native_tests_normal.log` |
| 严格原生边界测试 | `TOTAL=862 PASSED=862 FAILED=0` | `Saved/MapArtPass/native_tests_strict.log` |
| 审计行 | `Native audit COMPLETE files=50 moduleFiles=2 functions=940 category2=940 category3=0 fragments=1 errors=0 publicAliases=13/13 strict=True` | 严格日志 |
| 纯构建 | 最终纯构建 `Result: Succeeded`（`Saved/MapArtPass/full_build.log`） | 见下说明 |
| 持久化重启 | 固定 `Tools/OpenEditor.ps1` 重启为 PID **45656**；PIE 重建日志：Iceland 32 座（`SM_Mountain_02..09 + MI_03/04`），银杏 197 / 巨竹 162 / 桧柏 138 / 垂柳 41 / 蕨类 182 / 蒲草 55 / 干芦苇 17，PN 草甸 351,438 簇 / 72 组 HISM；无自有材质 usage 告警 | `Saved/Logs/ThreeBody.log` |
| PIE 启动耗时 | 热启动 **2.958s**；冷启动首次加载 PN 贴图/材质 17.847s | `Saved/Logs/ThreeBody.log` |
| 重草机位帧率 | low_b / low_d / g_slope / lake_clean 均稳定 **30.0 FPS**（编辑器/低配 30 限帧，无掉帧） | `measure_fps.py` 实测 |
| 持久化复拍（草甸） | 11 机位重拍至 `Saved/MapArtPass/final4/`（9 验收机位 + `grass_close_b` / `grass_close_d` 近地机位，含 `summary_normal.json`） | 见下 |
| 持久化复拍（雪山根治） | 12 机位重拍至 `Saved/MapArtPass/snow_fix_final/`：高地 `gh_n` / `gh_e` / `gh_nw` / `east_high_s`、边界 `south_ridge_s/se` / `north_ridge_n`、`a_low_west` / `low_b` / `low_a` / `g_slope` / `over_center`；逐类隔离后确认无 `SM_Mountain_01`/`Plateus_01`/`Crest`/`Iceland_Mountain_02` 引用 | 见下 |

> 说明：迭代期使用 Live Coding 快速验证；此前一次 Live Coding 在链接补丁阶段编辑器退出，按固定流程纯构建（`Tools/build_ue.ps1`，不带 `-Run`）成功并用 `Tools/OpenEditor.ps1` 重启恢复。雪山根治后再次执行最终纯构建、官方 `ExitEditor` 退出、固定入口重启 PID **45656** 并复测门禁与持久化复拍。日本虎杖首次加载触发编辑器 OOM，随后移除引用、保留其余 7 种；虎杖资产仍保留在 `Content/Megaplant_Library/Shrub_Japanese_Knotweed/` 未引用。

### 雪山根治对照图（左：修复前 / 右：修复后）

- 东南高地北望（`SM_Mountain_01` 悬浮白带 + 尖刺峰）：[compare_snow_gh_n.jpg](compare_snow_gh_n.jpg)
- 东南高地南望（`SM_Iceland_Mountain_02` 白色尖刺）：[compare_snow_east_high.jpg](compare_snow_east_high.jpg)
- 修复后补充：[after_snow_gh_n.jpg](after_snow_gh_n.jpg) · [after_snow_gh_e.jpg](after_snow_gh_e.jpg) · [after_snow_east_high_s.jpg](after_snow_east_high_s.jpg) · [after_snow_south_ridge_se.jpg](after_snow_south_ridge_se.jpg) · [after_snow_north_ridge_n.jpg](after_snow_north_ridge_n.jpg) · [after_snow_a_low_west.jpg](after_snow_a_low_west.jpg)

### 本轮草甸对照图（左：上一轮 OpeningArt 草 / 右：本轮 PN 草甸）

- B 枯树火场：[compare_grass_low_b.jpg](compare_grass_low_b.jpg)
- D 营地与土路：[compare_grass_low_d.jpg](compare_grass_low_d.jpg)
- A 灰白曙光霜原：[compare_grass_low_a.jpg](compare_grass_low_a.jpg)
- F 巨摆外环：[compare_grass_low_f.jpg](compare_grass_low_f.jpg)
- F/G 宫门坡（补谷前后）：[compare_grass_g_slope.jpg](compare_grass_g_slope.jpg)
- 近景/补充：[after_grass_close_b.jpg](after_grass_close_b.jpg)（草甸+土路近景）· [after_grass_close_d.jpg](after_grass_close_d.jpg)（岩前草穗近景）· [after_grass_lake_clean.jpg](after_grass_lake_clean.jpg)（湖岸）· [after_grass_low_b.jpg](after_grass_low_b.jpg) · [after_grass_low_d.jpg](after_grass_low_d.jpg) · [after_grass_low_a.jpg](after_grass_low_a.jpg) · [after_grass_g_slope.jpg](after_grass_g_slope.jpg)

### 上一轮对照图（保留）

- 总览（中心 D/E 区）：[compare_over_center.jpg](compare_over_center.jpg)
- 总览（西部 C 区）：[compare_over_west.jpg](compare_over_west.jpg)
- D 营地皮帐与湖岸入口：[compare_low_d.jpg](compare_low_d.jpg)
- F 巨摆外环：[compare_low_f.jpg](compare_low_f.jpg)
- A 灰白曙光：[compare_low_a.jpg](compare_low_a.jpg)
- B 枯树火场：[compare_low_b.jpg](compare_low_b.jpg)
- 补充机位：[after_lake_clean.jpg](after_lake_clean.jpg)（避热湖北岸垂柳/银杏）· [after_fern_close.jpg](after_fern_close.jpg)（林下蕨类）· [after_h_lake.jpg](after_h_lake.jpg)（H 干仓湖岸）· [after_d_forest.jpg](after_d_forest.jpg)（D 营地林境）· [after_g_slope.jpg](after_g_slope.jpg)（G 王宫方向林丛）· [after_a_low_west.jpg](after_a_low_west.jpg)（A 向西雪山远景与去条纹地表）· [after_over_east.jpg](after_over_east.jpg)

## 4. 性能、边界与已知限制

- **无碰撞改动**：新增山体、植被、草甸全部 `NoCollision` / `SetCanEverAffectNavigation(false)`，不修改玩法查询、任务点、存档格式、C# 规则或 GM 目录。
- **渲染规模**：792 个骨骼主体组件 + 54 组枝叶 HISM（24,297 实例）+ 72 组草甸 HISM（351,438 实例）+ 32 个远山组件（`SM_Mountain_02..09` × 62–76，`MI_Iceland_Mountains_03/04`，无投影、Cull 5km）；树/灌木剔除距离 14–28m 至 14–28km 区间配置，草矮草 90→130m / 高草 110→150m；无 Tick 动画。草甸总潜在三角面约 0.6 亿，靠 HISM 实例剔除控制可见量；当前编辑器 30 限帧下重草机位稳定 30 FPS，但未在 RX 5600 OEM 等低配硬件完成正式基准；若帧率不足，可优先降低 `BuildMeadow` 的 `MaxInstances`（420,000→260,000）或核心接受率、缩短 cull 终点。
- **未启用插件**：未启用 `ProceduralVegetationEditor`，未修改 `.uproject`；PVE 预设不参与场景。
- **未完成/限制**：
  - 银桦、黑桤木未安装；日本虎杖因 OOM 未接入；桧柏叶片贴图为临时替代；A/B 阴影区已提亮但仍偏冷。
  - `over_center` / `over_east` 高空总览（140–155m）因草剔除终点 150m，仍以地表苔斑/色块为主，近地草甸不参与远景。
  - PN 自带的 `LandscapeTextures/ground_I..VII` 扫描地表贴图尚未并入 `M_ChaogeTerrain_Yanyun`，后续可做草地地表微细节层。
  - `temperate Vegetation: Meadow Flowers`（免费候选）未安装；野花/灌木点缀留待后续。
  - 草甸为视觉组件，无风动碰撞/穿过互动；风动来自 `MA_Grass` 的 Pivot Painter 世界风场，不新增 Tick。
  - 雪山已根治坏网格：`SM_Mountain_01`、`SM_Iceland_Plateus_01`、`SM_Iceland_Crest`、`SM_Iceland_Mountain_02` 永久不再用于背景环；若后续要增加远山种类，必须先逐类隔离检查是否有悬浮碎片/平板顶。截图中的白色折叠中景是可玩地形高海拔霜白带（高边界山脊），不属于远景山体；如需弱化需单独调地表材质冷色带。
- **回退**：移除 `ThreeBodyWorldDirector.cpp` 中 `#include "ThreeBodyYanyunArt.inl"` 与 `BuildLandmarksAndProps` 末尾调用、删除新 inl；恢复 `ThreeBodyLandscape.cpp` 材质路径、`Warm` 基线、脚印采样与法线强度；恢复 `ThreeBodyRouteArt.inl::Populate` 与 `BuildSkyActors` / `ApplySky` 旧体；按 `NATIVE_FUNCTIONS.json` 还原对应条目。新材质/脚本/已下载 Fab 资产（含 `PN_GrassLibrary`）可保留不用，不影响旧材质回退。无数据/存档迁移。

## 5. GM 快速验收

前置：常驻编辑器 Selected Viewport PIE（当前 PID **45656**）。先执行 `gm pos` 保存原位；建议 `gm sky dusk`；需要自由机位时 `gm fly`（再按一次退出）。本轮为纯视觉改动，**未新增 GM 指令或面板入口**，沿用既有传送/自由机位；面板入口：F7 搜索地点或控制台输入。

| 验收点 | 指令 | 操作 | 预期现象 |
|---|---|---|---|
| 东南高地雪山环视（根治验证） | `gm tp g` → `gm fly`（或 `gm tp f`） | 飞到东南高地参考机位（眼位 (675,-200,130m)），依次转向北 yaw 90° / 东 yaw 0° / 西 yaw 180° / 南 yaw -90°；或边界 `south_ridge_s` (550,-350,145m) yaw -90° | 远处雪山为完整自然的雪峰山脊；**无悬空白色弧带/碎石碎片、无白色平板顶、无尖刺碎冰山**；`Saved/Logs/ThreeBody.log` 应见 `Iceland 远景山体环完成：32 座（SM_Mountain_02..09 干净网格 + MI_03/04...）` |
| A 区霜原草甸 / 雪山远景 | `gm tp a` → `gm fly` | 朝足迹道与西侧雪坡环视（参考 `low_a` 机位：眼位 (-690,196,14.5m)、pitch -8°、yaw -24°；或 `a_low_west`：pitch 2°、yaw 180°） | 足迹道两侧为枯绿霜原草甸（非散点绿点）；道心保持踩实裸土；远处仅干净雪峰天际线，无雪山巨墙/弧墙、无悬浮碎片、无彩虹色带与草地条纹 |
| B 枯树火场草甸 | `gm tp b` → `gm fly` | 俯瞰火塘与林缘（参考 `low_b` 机位：眼位 (-512,102,28m)、pitch -6°、yaw -60°；或近地 `grass_close_b`：(-500,96,26.5m)、pitch -8°、yaw -55°） | 火塘四周为连续草甸 + 踩实土路，草丛有自然风动与透光，无白/黑杂色纸屑 |
| D 营地草甸 / 脚印贴地 | `gm tp d` → `gm fly` | 俯瞰营地前缘与分岔（参考 `low_d`：(-70,40,32m)、pitch -3°、yaw -49°）；或近地看岩前草穗（`grass_close_d`：(-44,24,34.5m)、pitch -12°、yaw 123.7°） | 营地周围为青绿草甸与竹林/银杏框景；C→D 分岔脚印贴地不悬空；近景可见草叶/穗头；无贴片巨石 |
| D 湖岸湿地 | `gm tp lake` → `gm fly` | 转向避热湖北岸（参考 `lake_clean`：眼位 (20,20,42m)、pitch -16°、yaw -79°） | 垂柳灌木、干芦苇/蒲草、金黄银杏、翠竹、湖岸草带与湖面；无碰撞阻挡 |
| F 巨摆外环 / G 王宫与 F-G 鞍部 | `gm tp f` → `gm fly`（或 `gm tp g`） | 朝金字塔/王宫方向环视（参考 `low_f`：眼位 (380,-60,44m)、pitch -10°、yaw -25°；`g_slope`：眼位 (480,-140,40m)、pitch -3°、yaw -19°） | 竹林/银杏/桧柏林丛与草甸补谷生效，F/G 之间坡地不再大片空秃；地面无条纹；巨摆/金字塔位置碰撞不变 |
| 恢复 | `gm back`（多次传送用最初 `gm pos` 坐标）· `gm time 1` | 仍在飞行则按 `gm fly` 退出 | 回到原位 |

> 说明：新树/草/芦苇均无碰撞，不会阻挡角色或改变射线玩法；若需回退视觉，按第 4 节源码回退即可。验收时可在 `Saved/Logs/ThreeBody.log` 搜索 `PN 写实草甸完成` 确认 `351438 簇 / 72 组 HISM`。
