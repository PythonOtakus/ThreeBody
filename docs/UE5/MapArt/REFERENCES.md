# 地编与植被真实感参考研究（Tomb Raider / Black Myth: Wukong / 现代草地渲染）

日期：2026-12-26  
用途：指导《三体·朝歌之路》整体地编优化第二轮（箱庭式结构与草地真实感）。

## 1. 参考来源

### 1.1 古墓丽影：崛起 —— Hub / 箱庭设计

- Crystal Dynamics 官方开发博客（Jason Botta, Design Director）：*Dev Blog: The Evolution of Tomb Raider Hubs*（2015-11-05），转载于 Tomb Raider Passion：<https://tombraiderpassion.bg/en/2015/11/05/dev-blog-the-evolution-of-tomb-raider-hubs>
- Tom Clement：*Tomb Raider’s St Francis’ Folly and Intention in Level Design*（2018-05-25）：<https://thomasclement.net/2018/05/25/tomb-raiders-st-francis-folly-and-intention-in-level-design>
- 机核《古墓丽影：崛起关卡分析（废弃矿坑）》：<https://gcores.com/articles/190512>

提炼原则：

1. **Shelling（壳体搭建）**：关卡设计师与场景美术共同搭建 hub，先确定玩法动线、战斗空间、解谜点与隐藏区域，再让美术在其上生长，而不是先堆模型再找路。
2. **大远景 + 清晰地标**：Hub 空间必须提供 grand vistas、clear and discernible landmarks、多条可读的穿越路线、隐藏区域与奖励；地标用于“重新定向”，不是每处都塞满视觉奇观。
3. **主路可读、支路有诱因**：只走主线的玩家能顺畅推进；愿意探索的玩家能从视觉线索（光、色彩、地形缺口、植被密度变化）发现支路与隐藏点。
4. **垂直层叠与回环**：St Francis' Folly 的核心是垂直空间与“绕回上方/后方”的路线；不同高度层能看到彼此，形成空间记忆与回望识别。
5. **功能与叙事闭环**：Hub 中的收集、支线、挑战与核心成长系统相互咬合，避免“为美术而美术”的死角。

### 1.2 黑神话：悟空 —— 写实画面与关卡得失

- Unreal Engine 开发者访谈：*Black Myth: Wukong wows with UE5 Early Access visuals*（搜索摘要与二次引用）：<https://unrealengine.com/developer-interviews/black-myth-wukong-wows-with-ue5-early-access-visuals>
- Game Science 采访（华尔街见闻转载）：保留“单个地图上做出一定箱庭感”，但尊重写实性，不能为回环硬加台阶/电梯：<https://wallstreetcn.com/articles/3724802>
- Medium：*Black Myth: Wukong — The Science Behind Its Highly Detailed Environments*：<https://medium.com/the-vfx-animation-journal/black-myth-wukong-the-science-behind-its-highly-detailed-environments-7e1ca8bdc47e>
- *10 lessons that I learned from Black Myth: Wukong’s Level Design*：<https://medium.com/@icannyyuan/10-lessons-that-i-learned-from-black-myth-wukongs-level-design-ca2ec88a819f>
- Quinnipiac 关卡分析 PDF：<https://mywebspace.quinnipiac.edu/samoraparmalee/portfolio/wukonganalysis.pdf>
- Digital Foundry PC 技术评测：<https://digitalfoundry.net/articles/digitalfoundry-2024-black-myth-wukong-the-pc-tech-review>

提炼原则：

1. **写实素材 + 真实文化母题**：大量使用现实古建/石窟/山水作为参考，使用摄影测量级扫描（Nanite + Lumen + Quixel Megascans 基础二次加工），材质以真实 PBR 为主。
2. **地标克制**：强地标只是“轻微的兴趣锚点”用于重新定向，不应支配整个视野；区域识别更多依赖色调、植被、地形与路径的细微变化。
3. **垂直性与步移景异**：坡地、台地、崖边、洞口、树丛遮挡与豁然开朗交替；避免格子状/均质化铺开。
4. **反面教训**：支路与主路区分不清、空气墙与不可通行边界缺视觉逻辑、大片区域缺少层次会破坏探索感——因此我们要保持主路线可读、用植被/岩石/地形明确“可走/不可走”，不做假可走边界。
5. **植被互动与风感**：草丛/灌木有可感知的风动与穿过反馈，是写实感的重要来源。

### 1.3 现代游戏草地渲染技术综述

- *Grass and trails: fuller, alive, and moving with the wind*（对 Ghost of Tsushima、Horizon Zero Dawn、The Witcher 3、Crysis、UE5/Hellblade II、RDR2 等技术分享的整理）：<https://github.com/csarkosh/game-dayhike/blob/main/docs/rendering/2026-09-15-grass-and-trail-realism.md>
- Ghost of Tsushima GDC 2021：*Procedural Grass in Ghost of Tsushima*：<https://gdcvault.com/play/1027033/Advanced-Graphics-Summit-Procedural-Grass>
- Horizon Zero Dawn GDC 2018：*Between Tech and Art: The Vegetation of Horizon Zero Dawn*：<https://media.gdcvault.com/gdc2018/presentations/gilbert_sanders_between_tech_and.pdf>
- The Witcher 3 GDC 2014：*Landscape Creation and Rendering in REDengine 3*：<https://archive.org/stream/GDC2014Gollent/GDC2014-Gollent_djvu.txt>
- Crysis / GPU Gems 3 ch.16：<https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis>
- 80.lv：*Setting Up a Realistic Grass & Wind Animation in Unreal*：<https://80.lv/articles/tutorial-setting-up-a-realistic-grass-wind-animation-in-unreal>
- 80.lv：*Creating Next-Gen Grass in UE4*（Project Nature 草地库访谈）：<https://80.lv/articles/creating-next-gen-grass-in-ue4/>

提炼原则（按性价比排序）：

1. **草色贴地**：草根部染上地表颜色/暗部，向叶尖过渡变亮；远处草色更贴近地面，消除“贴片浮在土上”的感觉。
2. **成簇变化而非逐株随机**：用 Voronoi/噪声簇控制同一丛草的高度、朝向、颜色、倾斜；避免每株一个随机数导致“均匀噪点”。
3. **法线统一**：草叶/树冠使用视图空间法线压平（或双面植被法线修正），避免卡片翻面发黑，让整片草像体积受光。
4. **逆光透射**：低角度阳光下草叶应透光（Two-Sided Foliage / Subsurface），这是写实感最强的线索之一。
5. **统一风场**：一个全局风向量 + 沿风向传播的噪声阵风 + 正向倾斜（biased lean），草、灌木、树、粒子共享；不是各自零均值抖动。
6. **草甸不是均匀铺满**：成片草甸 + 裸土/岩石/路径留白；路缘草更矮、更稀，形成自然过渡而非硬边圆环。
7. **远近分层**：近景高密度草丛/野花（10–25m），中景简化草簇，远景以地表色斑 + 稀疏草簇 + 草色贴地过渡；草实例宽度随密度补偿。
8. **性能**：草是填充率/过度绘制问题；近景实叶/实体草簇优先，HISM 剔除距离分级，避免全图等密度。
9. **路径即叙事**：真实路径是被踩实的土路（更暗、更硬、更少草），两侧有 4 带不规则过渡（路心裸土 → 踩踏短草 → 过渡草 → 高草），而不是一条纯色带。

## 2. 对《朝歌之路》的落地映射（本轮已落地）

### 2.1 箱庭式结构（A–H 分区）

- 研究结论：采用“门槛林丛—围合小院—地标背景林—步移景异”的结构，而不是全图均匀撒树；地标只做重新定向锚点，主路线保持可读，支路用植被密度/色调/地形缺口给出视觉诱因。
- 本轮落地（`Source/ThreeBody/ThreeBodyYanyunArt.inl::BuildMegaplants`）：
  1. **门槛与框景**：C 岩檐、D 营地、E 台地、F 巨摆、G 王宫前补成对/半环状银杏、巨竹、桧柏与蕨类簇，主路中央保持 4.8m 净空。
  2. **围合小院**：D 营地以竹丛+垂柳+蕨类半围合，保留望向石窗与湖面的视线；H 湖岸以垂柳/蒲草/干芦苇围合，保留湖面远景。
  3. **地标背景林**：F/G 王宫坡与金字塔外环补桧柏/银杏疏林，压住浅色岩坡的空白感；A/B 霜原林缘保留桧柏深绿骨架。
  4. **步移景异**：C 岩檐前密后疏、D 营地外密内疏、E/F 之间保留开阔草甸与远景雪山；F/G 宫门段用草甸补谷填上路线改道后的空档。
  5. **不制造假可走边界**：新增树/草/石全部无碰撞，但视觉上避开陡崖、深水与主路中心；用岩坡、密林、芦苇带自然表达不可走区域。
- 当前落位：Megaplants 主体 **792** 个（银杏 197 / 巨竹 162 / 桧柏 138 / 垂柳 41 / 蕨类 182 / 蒲草 55 / 干芦苇 17），枝叶 HISM **24,297** 实例 / 54 组。

### 2.2 草地真实感（本轮重点）

- 原问题：`SM_OpeningArt_GrassA–D` 是小型扫描单叶/小簇，26,000 簇仍是个体小、分布散、颜色单一、无风动/逆光，远看是“绿点”而非草甸。
- 本轮落地（在线 Fab 免费 `temperate Vegetation: optimized Grass Library`，Project Nature，1.09GB，`Content/PN_GrassLibrary/`）：
  1. **写实扫描资产**：从 110 个扫描草丛中选 **18 个低面数草丛**（50–478 面，平均约 222 面/簇；贴地草毯只用 6 个 50–356 面超低面数草丛）。不启用 `ProceduralVegetationEditor`，不改 `.uproject`；原 `MA_Grass` 的 Masked + Two-Sided Foliage + Pivot Painter 风动 + Subsurface 全部保留，MID 只覆盖 `Tint` / `Brightness` / `Saturation` / `ColorVariation`。
  2. **两层分布**：
     - **主草层**：沿 7 条主/支路走廊 2.05–30m，0.46m 抖动网格 + 0.25m 空间去重 + 双尺度噪声斑块（13m / 4.2m）；2.05–4.5m 路缘降密降尺、4.5–14m 核心加密（×1.25）、14–24m 中密度（×0.70）、24–30m 外缘稀疏（×0.30）。
     - **贴地草毯层**：A–H 八个分区圆盘（半径 0.95×分区半径）+ 路缘 2.05–6.5m 带 + F 巨摆入口 (390,-70,r62) 与 F/G 宫门鞍部 (560,-150,r66) 两个补谷圆盘；0.42/0.44m 步长 + 0.22m 去重，用超低面数草丛填主草层空隙。
  3. **分区色型**：按最近 `Regions[A–H]` 分配 4 套 MID 色型——青绿 Lush、霜白 Frost、金橄榄 Golden、湿绿 Wet；实测配色：Lush (0.86,0.98,0.70)/0.98/0.95、Frost (0.94,0.88,0.68)/0.94/0.72、Golden (1.00,0.90,0.64)/0.98/0.88、Wet (0.80,0.95,0.68)/0.96/1.00（Tint / Brightness / Saturation）。
  4. **关键踩坑：ColorVariation**：PN 母材质 `MA_Grass` 的 `ColorVariation` 默认仅 **0.02**；最初设为 0.28–0.35 时 SpeedTree 逐实例变色过猛，画面出现白/薄荷/黑褐“彩色纸屑”。降到 **0.07–0.08** 后色彩统一为自然草绿/枯草黄，是真实感提升最大的单项修正。
  5. **路缘草带**：2.05–4.2m 优先短草、尺度 0.55–0.95、密度 0.30–1.0 渐入，外侧过渡到高草；`IsMeadowSpotFree` 排除路线 <2.05m、脚印道 <0.65m、坡度 >0.40、湖岸 LakeQ<1.16、营地/岩檐/火源/拾取/树/巨摆安全区；草簇无碰撞，保留踩实土路与裸土呼吸斑。
  6. **风动/逆光/剔除**：保留 Pivot Painter 风动与 Two-Sided Foliage 透光；72 组 HISM；矮草 cull 90→130m、高草 110→150m；不新增 Tick。
- 当前草甸规模：**351,438 簇**（青绿 130,950 / 霜白 41,557 / 金橄榄 155,810 / 湿绿 23,121），72 组 HISM。原 `OpeningArt::BuildDryGrass` A–B 既有 230 簇干草保留，不再使用 OpeningArt 草作为全图草甸。

### 2.3 验证结果与限制

- **已实测**：
  - 近景/中景（D 营地、B 火场、A 霜原、F 巨摆、G 王宫坡、湖岸）：B/D 形成连续草甸与踩实土路；A 为枯绿霜原草甸；`g_slope` 前景补谷生效；近地机位可见草叶、穗头与根部遮挡（`Saved/MapArtPass/final4/grass_close_b.png`、`grass_close_d.png`）。
  - 前后对照：`docs/UE5/MapArt/compare_grass_low_b.jpg`、`compare_grass_low_d.jpg`、`compare_grass_low_a.jpg`、`compare_grass_g_slope.jpg`、`compare_grass_low_f.jpg`。
  - 性能：重草机位（low_b / low_d / g_slope / lake_clean）实测均稳定 **30.0 FPS**（当前编辑器/低配 30 限帧，无掉帧）；热启动 PIE 2.96s；冷启动首次加载 PN 贴图/材质约 17.8s。
- **未验证/限制**：
  - `over_center` / `over_east`（140–155m 高空总览）因草剔除终点 150m，总览仍以地表苔斑/色块为主，近地草甸不参与远景；这是当前 LOD 取舍。
  - PN 自带的 `LandscapeTextures/ground_I..VII` 扫描地表贴图**尚未**并入 `M_ChaogeTerrain_Yanyun`，后续可做草地地表微细节层。
  - `temperate Vegetation: Meadow Flowers`（免费候选）未安装；低配硬件正式帧率基准未测。
  - 桧柏叶片贴图仍为竹叶 CA 替代；日本虎杖因 OOM 未接入；银桦/黑桤木未安装。
