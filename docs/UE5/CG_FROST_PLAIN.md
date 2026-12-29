# 灰白曙光 · 开场荒原地编

目标是在《天将明》切回可操控镜头时延续同一片冻原。先做 A 灰白曙光至 B 枯树火场，其他区域保留现有天象和生态。实机要经得起转身、贴地观察和快速移动。CG 的镜头虚化不能代替场景细节。

## 参考与构图

参考 Content/Movies/TianJiangMing.mp4。约 45 秒看伸手方向与远方亮缝，约 53 秒看人物轮廓和星空，约 60 秒看地平线的明暗节奏，约 70 秒看木箱与毛皮在冷光里的细节。保留木箱、两人站位、两列脚印和 B 的枯树。第一眼看见天边的亮带，转视线后用脚印引到枯树，最后才让火成为暖色焦点。近景保留呼气、脸和皮毛的层次，不用压黑四角模拟夜色。

## 实施次序

1. 冻土。用地表世界坐标限定 A–B 走廊，在边缘平滑恢复原色。黑灰矿土、风扫露岩、霜粒分别响应坡度、宏观起伏与细颗粒。路径受踩压后少挂霜，保留已有鞋印和火烧遮罩。优先复用已有扫描贴图及法线。
2. 植被。减少开阔地直立绿草，保留迎风低草、石后枯草、凹地草团和少量露石。剔除与天际线冲突的阔叶树。枯树轮廓、可拾柴和互动提示必须可辨。
3. 山脊。沿视线两翼用 Iceland 扫描岩壁建立断层，中间留低鞍部。检查背面、地脚穿插、远近切换及路线净空。远山不加可交互碰撞，近岩按实际轮廓阻挡。
4. 天象。初始乱纪元暮使用低角度冷光、薄雾和地平线余辉。夜间保留星空，热纪元恢复暖光。曙光方向与木箱的两次方位提示保持一致。严寒呼气与地表风尘共享风向，热天关闭霜尘。
5. 动态与性能。优先复用现有颗粒和风场。沿地表稀疏分布贴地雾，避免穿过人物和 UI。使用实例化、距离剔除和分区加载。先测试 RX 5600 OEM 同分辨率、同天气往返路线，记录帧时间中位数、P95、显存与加载峰值，再决定是否增加体积雾或高精度阴影。

## 验收

新旅程跳过 CG 后先看默认视角。F7 → 传送 → A 或 B，在控制台逐条输入以下指令。

- `gm sky dusk` 和 `gm tp a` 检查地平线、脚印、人物与地表的明暗关系。
- `gm tp -694.1 194.8 2` 检查木箱脚下的地表、草丛穿插、面部和背光。按 E 观察木箱。
- `gm tp b` 回望来路，检查焦土、枯树和营火。再从 A 实走到 B，不能只验传送点。
- `gm sky night`、`gm sky heat` 检查天象切换。用 `gm sky dusk` 回到开场天象，`gm back` 仅恢复上一传送位置。用独立试玩，不写存档。
- 对照 C、D 地表以及星图、拾柴和木箱提示。保留无 HUD 和带 HUD 的同角度实拍。未通过实拍和帧时检查的项目保持待验。

## 第一轮交付记录

- 新材质 M_ChaogeTerrain_FrostPlain 使用 A（−704，204）到 B（−496，92）线段的最近距离，57–133 米之间淡出。保留 M_ChaogeTerrain_Yanyun 作为回退。材质脚本为 Stage/World/SurfaceNext/Scripts/import_yanyun_terrain_ue.py。霜层当前是静态美术遮罩，尚无随气温融化的模拟。
- 复用 PN Grass Library 与 OpeningArt 枯树、现有地表扫描纹理。走廊压低草高、在裸地疏除草团并避开绿树，第二轮日志记录冻原草 19,491 簇。天气沿用 P3 渐变，暮光进入范围 93 米、退出范围 108 米，减少边界闪变。
- Live Coding 两次成功，C# 测试 1,012 项通过。常驻编辑器已拍摄 A、B、C、寒夜与折返，见 Saved/UIOverhaul/front/rimeStart.png、rimeBox.png、rimeA.png、rimeB.png、rimeC.png、rimeNight.png、rimeBack.png。折返时酷热天象继续生效。未完成全程徒步、帧时和显存对照。
- 下一轮从木箱向 B 看，俯角 3 度。rimeA.png 右上大片直壁缺少岩层，挤压天空。先调山口轮廓和谷地视线，再处理地平线亮缝、星空、黄草亮片和风尘。保持行走面、碰撞、任务点与脚印一致。

## 第二轮 · 山口与天际线

- 木箱朝 B 的视线被原地形挡住。沿中心线做低鞍部，保留侧翼山脊，地平线从木箱向 B 的仰角约 4°。第一版保护带留了 12 米，实拍残留一座尖峰。最终保留主路两侧 8 米，相比进入本轮前共调整 7,966 个采样点，角色、地表和碰撞共用该高度源。没有改动角色相机。
- 重烘入口为 Stage/World/SurfaceNext/Scripts/bake_western_ridges.py，使用已有基础高度文件、NumPy 和 Tools/frost_plain.cjs。先执行西侧山岭处理，再切出鞍部。Web 基础导出不包含 UE 后处理，不要直接用 export_chaoge.cjs 的原始结果覆盖游戏高度图。
- 热更新中曾因空高度缓存导致出生点查询越界。恢复时核对了自动保存队列、内存和唯一实例，完成全编。现在读取时检查网格长度，空缓存重新加载。未修改配置或启动入口。
- M_FrostFirmament 使用 UE EngineSky 的 SM_SkySphere、T_Sky_Stars、T_Sky_Clouds_M。暮色与夜晚按走廊距离渐变，星点缩小，曙光压到山口，保留远方 Iceland 山脊。M_FrostSpindrift 复用 Vefects 的 T_VFX_Dust_01，在地表上方随风漂移。酷热切回扬尘，浸水停止呼气与风尘。材质生成脚本为同目录 frost_sky_ue.py。原扫描土壤和石面法线保留，M_ChaogeTerrain_FrostPlain 混入斑驳暗色裸土和薄霜。
- PN Grass Library 低草替代开场黄草，排除 RouteArt 叠加的 Tuft、Reed，OpeningArt 仍负责枯树和柴。没有新增付费资产。
- 规则测试 1,014 项全部通过。编辑器内用 W 和 Shift，从 A 经 (−656,183)、(−610,104)、(−538,126) 到 B (−496,92)，中间无传送。测试前输入 gm lock 暂停温度，结束再输入一次恢复。首轮带截图峰值 472.56 ms，第二次取消途中截图后 1,152 帧的中位数 33.33 ms，P95 为 33.34 ms，最大 73.61 ms。测试使用常驻编辑器的 30 FPS 上限与 67% 渲染比例，不代表打包版或原生分辨率表现。

## 最终复测记录

- 复拍 B 向 A 的反打时，两次试摆放大的西侧扫描岩层，分别出现单面薄边、出生阻挡与可见底面。已撤回两组试摆。保留原有 Iceland 远山，改在地形材质中按世界高度和坡面混入岩层。树干碰撞、碎柴根节点和拾取查询取新的地表高度，足迹和焦土单独保留。最终重烘与磁盘文件逐字节相同，最近改动点距路线 8.03 米。
- 最终 Live Coding 成功，Selected Viewport PIE 新旅程出生正常。无中途传送跑至 (−496.14, 92.12)，距 B 中心约 19 厘米。Saved/Profiling/CSV/Profile(20261229_002822).csv 共 1,153 帧，中位数 33.33 ms，P95 33.34 ms，最高 74.74 ms，GPU P95 12.54 ms。未计入启动与首次加载。
- [开场默认视角](../../Saved/UIOverhaul/front/saddleStart.png) · [朝 B 仰视 5 度](../../Saved/UIOverhaul/front/saddleUp.png) · [木箱旁](../../Saved/UIOverhaul/front/saddleA.png) · [寒夜](../../Saved/UIOverhaul/front/saddleNight.png) · [从火场回望](../../Saved/UIOverhaul/front/saddleReturn.png)
- 已知限制。B 回望西侧山壁仍较平滑，人物背光时面部细节弱。霜层仍为静态遮罩。没有验证全部拾柴动作、打包版帧率、显存峰值或画质与离线 CG 等同。

## 第三轮 · 从枯树火场回望

在试玩中临时隐藏西侧远景裙边，确认山口中间的灰色斜面来自地图边界外的延伸地形。保留边界高度，在西侧按视线逐渐压低裙边。复用 Iceland Environment 的 SM_Mountain_03、05、07、09 和 MI_Iceland_Mountains_03，增加五座中景山体。实例保持等比缩放，不产生碰撞和投影。可行走高度网格未改动。

暮色下，现有人物补光通道的最低方向系数从 0.12 提高至 0.39，距 A–B 线段 52 至 99 米渐退。未调整全屏曝光。近距离周文王衣服仍有局部亮斑，近侧坡面仍较光滑。

- [B 区改前](../../Saved/UIOverhaul/front/westBefore.png) · [B 区改后](../../Saved/UIOverhaul/front/ridgeLightB.png) · [A 区逆光](../../Saved/UIOverhaul/front/ridgeLightA.png)
- 先用 gm sky dusk，再用 gm tp b，朝 A 的方向回望。gm tp -694.1 194.8 2 可验收木箱旁逆光。gm back 返回上一传送位置。
- 两次 Live Coding 成功。最终版本首次跑测中途停在 (−636,149)，重试同一路线无中途传送到达 (−496.15,92.13)，未复现固定碰撞。Saved/Profiling/CSV/Profile(20261229_014129).csv 记录 1,090 帧，中位数 33.33 ms、P95 33.80 ms、峰值 333.34 ms、GPU P95 12.81 ms。录制含输入切换，峰值成因未定位。

## 暮色远山通透度

开场冻原的常规暮色雾密度倍率从 1.85 降至 0.70，散射色改为线性 RGB (0.049, 0.091, 0.164)。保留阴影饱和度、全屏调色、雾起始距离、最大不透明度和 Iceland 材质。其它天气与天象预览沿用原值。

在编辑器试玩按 F7 找传送，或按 ~ 依次输入 `gm sky dusk`、`gm tp -647.585 130.333 -23.748`，视线放平。核对中央雪峰的暗岩和积雪，按 H 隐藏或恢复 HUD。用 `gm sky night` 再 `gm sky dusk` 检查切回后无旧雾，`gm back` 只返回上一位置。

[调整前](../../Saved/UIOverhaul/front/oldMountain.png) · [新试玩自动加载](../../Saved/UIOverhaul/front/hazePosition.png) · [切回暮色](../../Saved/UIOverhaul/front/hazeReturn.png)。1,015 项规则测试通过，常驻编辑器重载后自动读取雾密度 0.01071。

## 第二阶段 · 从山口看朝歌

以 A–B 为样板。最先读到的是谷口和枯树，其次是远处的金字塔，靠近后才需要看清人物、脚印、草簇和冻土。灰白曙光是地名，保留乱纪元的暮色、夜和热天变化。不要用全屏加雾、压黑或景深掩盖问题。

| 顺序 | 施工内容 | 通过条件 |
| --- | --- | --- |
| P0 地表 | 分离米级颗粒与数十米积雪。迎风面与路心露出矿土，背风凹处连成雪窝。用稀霜、灰褐草根、枯草接到草甸 | 山口平视没有等大的白斑和整齐的绿边。贴地仍见砾石法线。火烧遮罩、脚印和路面可读 |
| P0 岩体 | 先修金字塔前方有横纹的圆丘和右侧山壁折面。复用 Iceland 岩层，顺同一倾向错开主岩，坡脚埋入崩落块与碎砾，留出低鞍 | 双向行走及侧看无薄壳、悬石、穿帮，山脊不重复，碰撞不堵路，不遮金字塔尖 |
| P1 光与尺度 | 以 CG 45 秒的地平线为准。低角度侧光勾出坡脊，冷天光托暗面，雾留在谷底。近岩、中景台地、远峰分层 | 暮色能分清雪峰暗岩与亮雪，夜间星空连续，酷热不残留冷色蒙层 |
| P1 叙事与引导 | 木箱旁形成短暂停留的压雪和足迹，脚印从人旁经谷口通向枯树。用焦木和灰烬提示 B，转弯处露出 C 的独特岩廓 | 隐藏 HUD 从 A 走到 B，途中能指出下一地标。不给过路人凭空加营地。木箱、拾柴、点火仍可用 |
| P2 天象响应 | 先让薄霜退去露出湿土，再处理雪窝消融和再冻结，草木依照风向和湿度响应。保留烧痕 | 切换冷暖无突跳，往返不重置局部状态。把美术覆盖与可承重湖冰分开验收 |
| P2 性能 | 先复用噪声、扫描贴图与实例。新增物件分区剔除，重效果先测再开 | RX 5600 OEM 固定分辨率和天气，同路线预热后往返三次，对照中位帧时、P95、显存及加载峰值。无数据不宣称达标 |

### 固定机位与回归

使用独立试玩，不写存档。按 ~ 输入 gm sky dusk，H 隐藏 HUD。木箱用 gm tp -694.1 194.8 2，山口用 gm tp -647.585 130.333 -23.748，两处都朝 B（−496，92），俯角 3 度。再用 gm tp b 面向 A（−704，204），等档案卡消失。改前截图在 Saved/UIOverhaul/front 下，依次为 oldDriftBox.png、oldDriftPass.png、oldDriftTree.png。每轮同机位复拍，标注实际通过的项目。最后按 H 恢复界面，gm back 仅返回上次传送位置，结束独立试玩即可丢弃测试状态。

### P0 第一批实拍记录

ThreeBodyLandscape.cpp 复用坡度与 12 米凹地采样，将 A 到 B 作为固定主风向估算背风积雪。M_ChaogeTerrain_FrostPlain 与生成脚本同步，38 米和 6.9 米噪声主导雪窝，细粒负责边缘和露土纹理，去掉冻原材质的周期岩带。灰褐草根底色最远在走廊外约 244 米淡出。ThreeBodyYanyunArt.inl 复用 PN 草库，按上风处 4 米地面高差及草簇噪声疏除实例。未改地形碰撞。这是静态风向的美术近似，尚无动态积雪厚度。

Live Coding 通过，同一编辑器暮色复拍两轮。[山口改前](../../Saved/UIOverhaul/front/oldDriftPass.png) · [山口改后](../../Saved/UIOverhaul/front/driftPass.png) · [木箱](../../Saved/UIOverhaul/front/driftBox.png) · [枯树回望](../../Saved/UIOverhaul/front/driftTree.png)。山口雪面碎斑减少，远处绿带减弱。金字塔前圆丘的横纹仍在，下一步独立定位该丘网格与材质来源，检查右侧折面和岩脚。未完成昼夜、冷暖、C 区边缘、全程行走和性能回归。

### P0 第二批 · 山口岩层和远丘

从山口对准金字塔左侧条纹，射线落点约为（228，−144，81）米。对远丘西坡单独混合页岩色和原有扫描纹理，保留道路与烧灼遮罩。ThreeBodyRouteArt.inl 复用 Desert Western Cliff、Beach Boulder 与 Nordic Beach Rock。主岩下沿按坡脚四角最低点下埋，移除第一版在陡坡露底的碎板。没有修改地形高度或任务。全场 RouteArt 实例数从 8166 到 8289。

[原山口](../../Saved/UIOverhaul/front/ridgePass.png) · [复拍山口](../../Saved/UIOverhaul/front/ridgeFinal.png) · [B 区朝东北侧看](../../Saved/UIOverhaul/front/ridgeSide2.png)。按上节山口指令复看，或 gm tp b 等提示卡消失，朝（−426，150）看右侧岩壁。

同一常驻编辑器 Live Coding 成功，锁温暮色下 gm tp a 后使用 W 和左 Shift 经（−656，183）、（−610，104）、（−538，126）跑到（−496.16，92.13），无中途传送或卡阻。Saved/Profiling/CSV/Profile(20261229_115612).csv 共 1142 帧，中位 33.33 ms，P95 33.34 ms。只有一次单程，不能据此判断未限帧余量。仍需反向、近看远丘背面、显存与多天气复测。B 区岩层偏暖，后续处理岩根积雪和周围冷灰坡面的衔接。

### P0 第三批 · 岩根积雪和箱边停步

A–B 走廊 108 米内的两种 Beach Boulder 独立分组，复用原扫描法线，通过 M_ChaogeStrata_Rime 调低暖色，按表面朝向在岩顶和台阶积霜。两处背风坡脚由 M_ChaogeTerrain_FrostPlain 混入局部积雪，避开火烧与路心。保持原有碰撞、剔除距离及 8289 个 RouteArt 实例。新增两个岩石实例组。积雪属于静态着色，暂无热天消融。

原有两路鞋印保留，木箱支线由主路第 16 米弯向箱扣，在周文王脚下缩步转向。压雪色仅混入冻原内的足迹覆盖层。独立试玩进入新旅程，在开箱前 F7 搜索传送或按 ~ 输入 gm sky dusk、gm tp -690 194 2，俯视西北方周文王脚下。山口用上一节指令，gm tp b 侧看岩壁。按 H 切换 HUD，gm back 返回上次位置，不回滚任务。

[山口](../../Saved/UIOverhaul/front/toePass.png) · [B 岩根](../../Saved/UIOverhaul/front/toeSide.png) · [木箱脚印](../../Saved/UIOverhaul/front/toeFoot.png)。Live Coding 通过，暮色锁温单程实跑到（−496.05，92.04）。Profile(20261229_121150).csv 计 1151 帧，中位 33.33 ms，P95 33.34 ms，最长 75.91 ms。此后仅调整鞋印明暗并俯拍，未重复采样。尚需反向、多天气、显存和长帧定位。

### 天象响应第一批 · A–B 退雪与复霜

本节取代第三批的静态积雪说明。ThreeBodyWorldDirector 在天象变化时更新 PlainMelt，地表、脚印和两组挂霜岩石共用同一进度。暮色和寒夜目标 0，酷热 1，蓝日 0.42。升温约 9.1 秒、冷却约 14.7 秒走完全程，途中反转从当前值继续。薄霜先退，雪窝与坡脚延后，融化中段地表颜色变深、粗糙度下降。未改变碰撞、湖冰和体温规则。当前是随天象变化的材质表现，不模拟水流、积雪体积或跨存档的融水量。远景雪峰保留。

独立试玩按 F7 搜索传送和天象，或按 ~ 逐条输入 gm lock、gm sky dusk、gm tp -647.585 130.333 -23.748。朝 B 方向，按 H 隐藏界面。输入 gm sky heat 等 12 秒，再 gm sky dusk 等 16 秒。H 恢复界面，再次 gm lock 恢复温度结算，gm back 仅返回上次传送点。不要写入正式存档。

[暮色](../../Saved/UIOverhaul/front/meltCold.png) · [升温](../../Saved/UIOverhaul/front/meltMid.png) · [酷热](../../Saved/UIOverhaul/front/meltHot.png) · [切回暮色约三秒](../../Saved/UIOverhaul/front/meltBare.png) · [复霜](../../Saved/UIOverhaul/front/meltReturn.png)。编辑器构建成功。PIE 期间执行前往 D 与返回山口的指令，四个材质实例读数同步为 0 → 0.367 → 1 → 1 → 0.519 → 0。未独立核对 D 落点。蓝日、打包版与本批帧时尚未复测。

### P1 · 山口暮光与寒夜星空

对照《天将明》45 秒，M_FrostFirmament 保留木箱提示方向的窄亮带，向山口朝 B 的视线铺开冷蓝余辉。降低星点淡入高度，夜间单独衰减余辉。沿用 EngineSky 的 T_Sky_Stars、T_Sky_Clouds_M 和原有天象过渡，未增加贴图采样，未改方向光、雾、地形和碰撞。生成入口为 Stage/World/SurfaceNext/Scripts/frost_sky_ue.py，本轮只更新天空资产。

常驻编辑器 Selected Viewport PIE 新旅程实拍，沿用上文固定机位和 GM 指令。[改前山口](../../Saved/UIOverhaul/front/meltCold.png) · [暮色](../../Saved/UIOverhaul/front/rimPass.png) · [带界面](../../Saved/UIOverhaul/front/rimHUD.png) · [寒夜](../../Saved/UIOverhaul/front/rimNight.png) · [酷热](../../Saved/UIOverhaul/front/rimHeat.png) · [切回暮色看木箱](../../Saved/UIOverhaul/front/rimBox.png) · [B 回望](../../Saved/UIOverhaul/front/rimTree.png)。

山口寒夜不再出现明显白色亮缝，酷热无冷色星幕。金字塔尖仍与远脊重叠，B 回望左侧陡壁有纹理拉伸。未复测徒步、交互、帧时和显存。

## 第三阶段 · 从冻原到缩影岩的连续地貌

开场要让玩家看出严寒刚过、天边尚有余光、前方还有人迹。视线从木箱沿压雪和足迹抵达枯树火场，转弯后看见缩影岩，金字塔留作更远的方向参照。A–B 是施工核心，B–C 是过渡和复查范围，保留 C 岩檐及 D 以后各区的生态差异。以下分批验收，表内均为目标。

| 顺序 | 改动 | 从玩家视角判断是否通过 |
| --- | --- | --- |
| P0 ① 植被 | 先处理从山口侧坡看见的黄绿树带。迎风坡露岩，背风处留高低不齐的小群落，向谷底依次接低草、灌丛和乔木。保留枯树与拾柴点 | 横移、转身和靠近时树冠不再连成一排，树根落地，疏密边界不画直线，C 仍可辨认 |
| P0 ② 山体 | 调整金字塔背后重叠的山脊，复用 Iceland 岩层做次级台地与坡脚，按高度、坡度和背风程度接续雪线 | 塔尖与远脊分开，能从中景残雪读到远峰积雪。B 回望无明显拉伸、露底或重复峰形 |
| P0 ③ 空气透视 | 先分开远峰和中景的明度、对比度，再处理谷底薄雾 | 远峰暗部弱于近岩，近处人物、脚印和提示保持清楚。禁止用全屏雾或景深盖住接缝 |
| P0 ④ 冻土 | 打散等大斑块，沿风向塑造薄霜、矿土和雪窝，坡脚接碎砾，路心保留压雪 | 正常镜头无明显平铺，贴地看有砾石法线，冷热往返保留足迹与焦土 |
| P1 ① 岩根 | 主岩顺层错开，埋入坡脚，按崩落方向逐渐减小碎块 | 侧看无悬石、硬切边或路面穿插，近岩碰撞与轮廓相符 |
| P1 ② 光照 | 低角度侧光区分坡面，冷天光托住人物暗部，篝火只照亮附近柴、石和地表 | 暮色能读脸、皮毛和岩层，寒夜星空连续，酷热无冷色天幕 |
| P1 ③ 寻路 | 在 B 出口给 C 的独特岩廓留出视线，用旧路、灰烬、枯木延续方向 | 隐藏 HUD 从 A 经 B 走到 C，在转弯处能辨认下一地标，木箱、拾柴、点火可用 |
| P2 动态与性能 | 复用风场、草和雪尘，控制实例剔除，热天停霜尘。以已有火场和行路痕迹说明生存处境 | RX 5600 OEM 同天气、分辨率、帧率上限与渲染比例，预热后往返三次，分列帧时中位数、P95、显存和首次加载峰值 |

### 多角度复查

仅用常驻编辑器 Selected Viewport PIE，进入新旅程，不写存档。沿用上文木箱、山口和 B 回望机位，补拍山口左侧高地。当前试玩相机约（−598.76，86.48，31.57）米，偏航 −16.35°、俯角 1.36°。这是相机坐标，不能直接当作角色脚底坐标。由山口步行登坡，看向金字塔左侧，横移并回转一周。每处记录带界面与按 H 隐藏后的画面，区分当前任务 A 和下一地标 C。

F7 搜索传送和天象。控制台逐条使用 `gm sky dusk`、`gm tp -647.585 130.333 -23.748`、`gm tp b`、`gm tp c`。传送仅作定位，另做 A–B–C 双向徒步。用 `gm sky night`、`gm sky heat`、`gm sky dusk` 检查切换。再按 H 恢复界面，若曾用 `gm lock` 则再次输入解除；`gm back` 仅返回上次位置。结束自己的 PIE 丢弃试玩状态，不中断已有试玩。
### 第三阶段 P0 ① · 风口高冠层首批实拍

在新旅程中先用 `gm lock` 暂停温度结算，再用 `gm sky dusk` 和 `gm tp -591.777 83.997 -16.351`，手动抬镜头至俯角约 1.36°，按 H 切换界面。验完再按 H、输入 `gm back` 和 `gm lock`。沿用已有坐标传送，没有新增 GM 命令。实测该点可直接落地，相机与原截图所在试玩的记录相差不到 2 毫米。

ThreeBodyYanyunArt.inl 沿用 Megaplant Library 的银杏、巨竹、日本桧柏，按坡地高度及上风 12 米处高差疏植，同步缩小树干和枝叶。保留原随机序列、枯树、柴和碰撞。两次 PIE 的全图日志中三种树由 188 / 162 / 103 变为 173 / 146 / 97，合计减少 37 株、1,418 个枝叶实例。柳灌木、蕨、香蒲和干芦苇数量不变。

Live Coding 被 UnrealSharp DLL 占用阻止，核对保存状态后正常退出，纯构建成功并恢复常驻编辑器。[侧坡同机位](../../Saved/UIOverhaul/front/rimGroveRock.png) · [带 HUD](../../Saved/UIOverhaul/front/rimGroveHUD.png) · [B 谷口](../../Saved/UIOverhaul/front/rimGroveExit.png) · [B 朝 C](../../Saved/UIOverhaul/front/rimGroveB.png) · [C 回望](../../Saved/UIOverhaul/front/rimGroveCCold.png)。

原视角连续黄绿树带已消失，C 仍有路边林。B 谷口有孤树压住塔尖，直接朝 C 看有近坡遮挡，草甸与冻土衔接仍生硬。下一批先复核孤树和岩坡，再处理雪线。未完成 A–C 全程双向徒步、交互和性能回归。

### 第三阶段 P0 ② · B 望金字塔与坡顶残雪

从 B 望金字塔，隐藏东面 Iceland 山体后塔尖背后的暗脊仍在，临时隐藏地表后消失。ThreeBodyWorldDirector.cpp 的 ApronY 仅在 X 大于 768 米时沿 B 至塔心的延长线压低东侧远景，保留边界高度。原有 Iceland 远峰、可行走高度、碰撞和地标未动。ThreeBodyYanyunArt.inl 在同一视线的高地让出 9 米半宽，向两侧逐渐恢复树高。日本桧柏从 97 株降至 95 株，枝叶从 4462 降至 4370，银杏、巨竹数量不变。

M_ChaogeTerrain_FrostPlain 与 import_yanyun_terrain_ue.py 的着色代码已核对一致。B 外侧坡顶和塔前高地依照高度、岩面权重、原有 38 米和 6.9 米噪声混入残雪，沿用 PlainMelt，避让道路、鞋印和烧痕。首版坡顶过白，第二版增加成片露土。没有增加纹理采样。

常驻编辑器 Live Coding 成功。新旅程中 F7 搜索传送和天象，或用 `gm lock`、`gm tp b`、`gm sky dusk`。等档案卡消失，偏航约 −14°、俯角 3°，观察塔尖上方是否留出天空。[改前](../../Saved/UIOverhaul/front/rimSpurOld.png) · [初版](../../Saved/UIOverhaul/front/rimSpurNew.png) · [调整后](../../Saved/UIOverhaul/front/rimSaddle2New.png) · [山口](../../Saved/UIOverhaul/front/rimSaddle2Pass.png)。

侧坡用 `gm tp -591.777 83.997 -16.351`，俯角约 1.36°。[暮色](../../Saved/UIOverhaul/front/rimSaddle2Rock.png) → `gm sky heat` 等 13 秒看[退雪](../../Saved/UIOverhaul/front/rimSaddle2Heat.png) → `gm sky dusk` 等 17 秒看[复霜](../../Saved/UIOverhaul/front/rimSaddle2Return.png)。按 H 切换并恢复界面，再次 `gm lock` 恢复温度，`gm back` 只回上个位置。结束本轮内嵌试玩，不写存档。

本批通过 B、山口和侧坡的塔尖轮廓检查。塔身下部仍被近坡遮住，B 至 C 的近坡引导、右侧山壁折面、远峰空气透视、全程行走与性能仍待验收。
