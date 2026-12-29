# 朝歌巨摆阵 · PendulumArt 交付说明（Stage/World/PendulumArt）

> 范围：仅 `Stage/World/PendulumArt` 写入；未修改 `Source/`、`Content/`、`Config/`、`Tools/`、`ThreeBody.uproject`、引擎或 `E:\Projects\ASSETMCP` 安装；未启动/重启 UE 或独立游戏；未付费、未代选许可等级、未接受条款、未读取凭据、未提交 git。  
> 恢复调度：本阶段最后一部分 Blender 渲染在 `Saved/RecoveryWen/RESTORED.md` 落盘前暂停，仅做轻量离线工具/补丁/校验；详见 §7「待接续步骤与状态」。

## 1. 交付产物一览

| 目录 | 内容 |
|---|---|
| `Assets/Blend/` | 可编辑 `.blend`：`00_PendulumArt_Master.blend`（名义整组巨摆 + 拉绳滑轮站 + 地面/灯光，贴图以 `//../Textures/` 相对路径引用）、`01_Bob.blend`、`02_SM_Pendulum_TowerA/B.blend`、`03_Lintel.blend`、`04_SwingRig.blend`、`05_PulleyStand.blend`、`06_RopeAnchor.blend`、`07_PullRopeShort.blend`、`08_PullRopeLong.blend` |
| `Assets/FBX/` | 9 个仅视觉 StaticMesh（单位米，Z-up，FBX 轴 `-Y forward / Z up`，`FBX_SCALE_ALL`）：`SM_Pendulum_TowerA/B`、`SM_Pendulum_Lintel`、`SM_Pendulum_SwingRig`、`SM_Pendulum_Bob`、`SM_Pendulum_PulleyStand`、`SM_Pendulum_RopeAnchor`、`SM_PullRope_Short/Long` |
| `Assets/Textures/` | 18 张 2K 贴图（Color/Normal DX/Roughness/Metallic），全部来自 CC0 ambientCG 或已入库 Quixel 扫描贴图抽取，无生成像素、无 4K/8K、无 VT |
| `Patch/` | 最小接入补丁副本：`Source/ThreeBody/ThreeBodyPendulumArt.inl`（新增 .inl）、`Source/ThreeBody/ThreeBodyWorldDirector.cpp`（补丁副本）、`threebody_pendulum_art.patch`（unified diff） |
| `Config/` | `threebody-pendulum-art.json`：资产路径、标称尺寸契约、性能剔除/阴影策略、材质参数 |
| `Tools/` | `import_pendulum_art_ue.py`（编辑器内分批导入+建材质+挂槽）、`apply_pendulum_art.py`（人工合入，默认 dry-run + 哈希校验 + 备份）、`rollback_pendulum_art.py`（回滚，默认 dry-run）、`rollback_content_ue.py`（UE 侧内容回滚） |
| `Scripts/` | 数据获取/抽取/Blender 构建/装配渲染/补丁生成/回滚演练/静态验证全部脚本（可复现） |
| `Evidence/` | 各类机器可读报告：`static_verification_report.json`、`patch_report.json`、`rollback_drill_report.json`、`asset_*_report.json`、`texture_manifest.json`、`fbx_roundtrip_report.json`、`delivery_manifest.json` 等 |
| `Governance/` | `baseline_hashes.json`（既有输入文件基线哈希）、`OWNED_ROOT.json`、`external_changes.json`（记录外部并发会话对 `Stage/World/OpeningArt/Scripts/extract_textures.py` 的改动，非本任务） |
| `Previews/` | 7 张 1280×720 原生 Blender Cycles（CPU 6 线程低采样）最终预览：`01_hero_low_angle.png`、`02_lintel_saddle_closeup.png`、`03_bob_cradle_closeup.png`、`04_tower_bearing_closeup.png`、`05_tower_shaft_base_closeup.png`、`06_pulley_rig_closeup.png`、`07_wide_array.png`；中间 `quick_*.png` 已清理 |
| `SourceAssets/` | CC0 下载（ambientCG 2K-JPG 原始 zip 与解压）、`ASSETMCP/Wood051` 1K 副本、`Quixel/Textures` 抽取贴图、`metadata/sources_manifest.json` 来源与许可清单 |

## 2. 真实素材来源、权属与用途（逐项）

| 素材名 | 来源/权属 | 许可/处理 | 实际用途 | Stage 路径 |
|---|---|---|---|---|
| `Beach_Boulder_ukopeijs`（SM + T_D/N/DpRF） | 已入库 `Stage/Fab/DarkRuinsSample/Content/MS/3D/Beach_Boulder_ukopeijs`（Quixel Megascans） | 已入库资源直接使用；未下载/未代选许可 | **SM_Pendulum_Bob** 真实扫描高模基底（18,734 三角，原生 UV0）在 Blender 内焊接→细分→径向饱满化+低频起伏雕塑→抛光→保持 UV0 减面至 30,000 三角；`T_Pendulum_Bob_D/N/R` 原生扫描贴图；石塔基座碎石由其减速网格生成 | `Work/intermediate_glb/SM_OpeningArt_Bob.raw.glb`、`SourceAssets/Quixel/Textures/T_Pendulum_Bob_*` |
| `Rope_Coil_vcsoddfs`（SM + T_D/N） | 已入库 DarkRuinsSample（Quixel Megascans；对应 Fab 条目 `8ec7aab4-8be8-442e-95ab-840a8fa32932`，公开页显示 Free） | 已入库资源直接使用 | 滑轮架的两个真实扫描绳卷道具（降面 5,619 三角，保留原生 UV0）+ `T_Pendulum_RopeCoil_D/N` | `Work/intermediate_glb/SM_OpeningArt_RopeCoil.raw.glb`、`SourceAssets/Quixel/Textures/T_Pendulum_RopeCoil_*` |
| `Old_Wooden_Pole_ueqfdi0ga`（SM） | 已入库 DarkRuinsSample（Quixel） | 已入库资源直接使用 | 滑轮架木柱、地锚木桩（焊接+3,816 三角，盒投影 UV） | `Work/intermediate_glb/SM_OpeningArt_WoodPole.raw.glb` |
| `Worn_Wooden_Beam_tgmsdc0fa_01`（SM） | 已入库 DarkRuinsSample（Quixel） | 已入库资源直接使用 | 滑轮架底枕木、斜撑木（2,998 三角，盒投影 UV） | `Work/intermediate_glb/SM_OpeningArt_WoodBeam.raw.glb` |
| `ambientCG Rock061` 2K-JPG | https://ambientcg.com/a/Rock061 | **CC0 1.0** | `T_Pendulum_Stone_D/N/R`：石塔砌块、石横梁、石箍、抱箍石、磨痕环、绳卷材质（DX 法线；Blender 预览内翻绿） | `SourceAssets/ambientCG/Rock061`、`Assets/Textures/T_Pendulum_Stone_*` |
| `ambientCG Rope003` 2K-JPG | https://ambientcg.com/a/Rope003 | **CC0 1.0** | `T_Pendulum_Rope_D/N/R`：吊索、吊兜、绳结、槽内绳、拉绳 | `SourceAssets/ambientCG/Rope003`、`Assets/Textures/T_Pendulum_Rope_*` |
| `ambientCG Wood051` 2K-JPG + `E:\Projects\ASSETMCP\...\realistic-materials-wood051` 1K 副本 | ambientCG / ASSETMCP 本地库 | **CC0 1.0** | `T_Pendulum_Wood_D/N/R`：滑轮、木楔、木构件；ASSETMCP 1K 副本只读复制作来源凭证 | `SourceAssets/ambientCG/Wood051`、`SourceAssets/ASSETMCP/Wood051` |
| `ambientCG Metal041B` 2K-JPG | https://ambientcg.com/a/Metal041B | **CC0 1.0** | `T_Pendulum_Iron_D/N/R/M`：吊耳、轴销、铁箍、抱箍穿销、滑轮轴/螺栓 | `SourceAssets/ambientCG/Metal041B` |
| 候选未用：ambientCG `Rock032/049/Rope001`、Quixel `Limestone_Slab` 抽取贴图 | 公开 CC0 / 已入库 Quixel | 仅评测留档，**未被任何最终 FBX/材质引用** | — | `SourceAssets/ambientCG/Rock032|Rock049|Rope001`、`SourceAssets/Quixel/Textures`（旧 Stone 抽取） |
| Fab 候选 `bbcfc774…`、`38224747…`、`d1ac80cf…`、`8e93e740…` | 公开 Fab 商品页 | 前三个显示 KRW 付费/需选许可；`8e93e740`（Coiled Rope）付费 → 按约束未下载未使用 | 仅核对，不进入产物 | — |

> 说明：`8ec7aab4…`（Rope Coil，Quixel Megascans，Free）与已入库 `Rope_Coil_vcsoddfs` 为同一资产，直接使用入库实物，无需登录/领取。所有最终贴图/网格列表见 `Evidence/delivery_manifest.json` 与 `Evidence/texture_manifest.json`。

## 3. 造型与工程要点

### 3.1 饱满近球的风蚀巨石（SM_Pendulum_Bob）
- 真实扫描 `Beach_Boulder_ukopeijs` 原本偏扁（Z/X≈0.60）。Blender 管线：焊接 9,369 顶点/18,734 三角 → 1 级简单细分 → 轴向等化（消除扁板）→ 径向雕塑 `r' = L(θ,φ)·(1 + 0.11·s)`（`L` 为 ±9% 平滑非规则起伏，`s` 为原始扫描径向剥蚀/裂痕信号）→ 二次轴向等化 → 轻抛光 → 折叠减面至 30,000 三角（保留原生 UV0）。
- 结果（`asset_bob_report.json`）：尺寸 **1.7684 × 1.7684 × 1.7682 m**（归一化单位），半径 **min 0.753 / mean 0.907 / max 1.000**，`mean/max=0.9066`；非规则石面由真实扫描裂痕+法线贴图提供，**没有使用任何基本体球替代**。
- 运行时契约：网格本地原点=石心、最大顶点半径=1 m；组件缩放 = `P.BobRadius`（米），视觉半径=R_cm，与 `PendulumBobRadiusCm` 扫掠球一致；组件位于 `SwingRoot` 下 `(0,0,P.BobLocalY×100)`；摆长 `BobLocalY=-0.922H` 与碰撞半径 `0.077H` 原值不改。名义模型下（H=20，中心距地约1.56m）巨石底部离地约 **0.20 m**，随摆动按原同步公式起落，视觉主体完全落在游戏判定球内（最大半径不越过碰撞球）。

### 3.2 承重收分石塔（SM_Pendulum_TowerA/B，约 30,288 三角/座）
- 三段立体收分：**三级放脚基座**（半宽 1.30→1.18→1.07m，底面 2.6m 级）→ **下宽上窄塔身**（半宽 1.00/1.02 → 0.78/0.755m，15 层大块错缝砌石、隅石交替长短、每块独立倒角/崩角/微倾）→ **四层叠涩柱头**（0.86→0.955→1.05→**1.125m 承压盖板石**，总高 20.9m）。柱头三道锻铁拉箍+铆钉；塔脚 4 块真实扫描岩块半埋护脚。
- 运行时放置：`BaseZ = PivotZ + 0.10·S − 20.9·S`（`S=H/20`），使**塔顶承压面精确落在横梁底面**（任意 H 均对齐，误差 0）；中心 `±0.28H`；原 `AddBoxM` 塔身碰撞盒保留、仅隐藏渲染（位置/尺寸不变）。

### 3.3 石横梁 / 绳卷 / 吊耳枢轴（SM_Pendulum_Lintel，18,392 三角）
- 三块叠石横梁（x∈[-7.2,7.2]m，高 1.6m，厚 1.8m）+ 中心鞍座石箍（±0.655m）+ 9 圈固定绳卷（槽内间隙 4.5mm）+ 2 道捆扎绳；两端 `x=±5.6m` 处各设一对**承压抱箍石**（z 0.10–0.67m，压坐于塔顶盖板石上，从前后夹住横梁）+ 锻铁穿销；中心下方为双铁吊耳板+轴销（半径 0.105m，位于原点枢轴，绳眼内径净空 6mm）+ 硬木承压楔块+柱箍铁板铆钉。
- 与塔顶交界：柱头盖板石顶面 z=20.9 ↔ 横梁底面 z=+0.10（相对枢轴）；抱箍石底面 z=+0.10 压在同一承压面上，形成可信承重节点。

### 3.4 吊索与石底吊兜（SM_Pendulum_SwingRig，59,488 三角）
- 顶眼 5 圈绕轴绳环（半径 0.163m，轴 0.105m+绳半径 0.052m+6mm 净空），下接 6 圈缠扎/束口；**8 根张紧三股纤维绳**从顶部绳束扇形散开至 8 个结点（2 道环石腰箍，h=+0.40R / +0.16R）；每处结点 4 圈缠结+1 道 bridle 环。
- **4 道 U 形吊兜**：从每对相对结点沿竖直平面下行绕过石底再回到对侧结点（贴合扫描表面，窗口最大凸包+最小距离外推），另加石底 3 圈捆扎，形成真正托住石体的吊兜而非仅上提。
- 2 道贴合石面的**受力磨痕环**（闭合薄带，M_PendulumStoneWear 深色粗糙石质，避免高光金属感）。
- 净空验证（`asset_swingrig_report.json`）：腰箍最小净空 4.3–4.7mm、8 根立绳最小 4.8mm、4 道吊兜最小 4.3mm、绳眼 6.0mm（全部 >0，无主要穿模）；所有绳索 UV 沿长度/周向展开，随父组件旋转不滑动。

### 3.5 滑轮与拉绳（SM_Pendulum_PulleyStand 27,320 三角 / Anchor 5,980 / PullRope Short 1,136 / Long 1,392）
- 滑轮架：真实扫描木柱（竖立）+ 扫描底枕木/斜撑 + 车削带槽硬木滑轮（半径 0.235m，槽底 0.190m，铁轴套/轴销/夹板/铁箍/螺栓）+ 槽内 3 圈绳 + 顶部切线短出绳（0.13m）+ 2 个真实扫描绳卷（原生 UV0）。
- 约定：站地原点，滑轮中心 z=1.12m，出绳顶 `z=1.343m` 沿本地 +X。运行时按 `atan2(Hand-Pulley)` 偏航；短拉绳从出绳顶 `(Pulley.X, Pulley.Y, W.Ground+1.343)` 到 `Hand`，长拉绳从 `Hand` 到 `End`（内部手位端不再加缠绕环，接缝连续；外端保留缠扎）；地锚桩置于 `End` 处地形，铁环高度 1.02m 与 `End.z` 对齐。
- 拉绳为真实三股扭转截面几何+真 PBR 绳贴图；仅沿 +Z 等比拉伸至实际长度（Short 2.02m / Long 2.71m，形变 <8%）。

## 4. 最小接入补丁与导入工具

- **运行时副本**：`Patch/Source/ThreeBody/ThreeBodyPendulumArt.inl`（不新增 UCLASS/USTRUCT/UPROPERTY/UFUNCTION，不改头文件/反射布局/成员顺序）。
- **改动范围**（`Evidence/patch_report.json`）：`ThreeBodyWorldDirector.cpp` 仅 6 处局部改动——1 行 `#include`、1 行 `ResetDirector`、`BuildPendulums` 开头 2 行、塔/梁视觉块外包 `if (bUsePendulumArt)`（保留隐藏碰撞盒 + 原逻辑 `else` 回退）、摆锤/斜索块换成 `BuildPendulumDecor` + 原逻辑回退、滑轮/拉绳三行换成 `BuildWorkerRig` + 原逻辑回退。
- **角色分工保护**：`BuildFigureParts(WorkerRoot, 4);` 原第 1140 行逐字节未改（补丁后行号 1164）；`BuildFigureParts` 函数至文件尾逐字节一致；`FPendulumVisual` 初始化第 1115–1125 行逐字节一致。
- **玩法/collision/同步**：摆角、周期、共用相位、`SwingRoot` 层级、`PendulumVisuals` 字段与 `PendulumBobCm/PrevBobCm/RadiusCm` 查询原样；视觉 Bob 组件同时写入 `V.BobMesh`；原塔身碰撞盒仍由 `AddBoxM(..., true)` 创建；所有新组件 `NoCollision / 无重叠 / 无物理 / 不导航 / 不接收贴花`，并设 `CullDistance` 与阴影策略（配置见 `Config/threebody-pendulum-art.json`）。
- **回退与清理**：配置缺失/解析失败/任一网格缺失 → `CanUseArt=false` → 原内置几何路径完整执行；`BuildWorkerRig` 失败 → 原两根圆柱杆+方块；`ResetDirector` 销毁本模块创建的组件并清空；`OnWorldCleanup` 释放运行时表与 `FGCObject` 引用（WeakObjectPtr + FGCObject，模式与 `ThreeBodyDarkRuinsPass01.inl` 一致）。
- **数据契约**：13 座巨摆均满足 `PillarWidth=0.09H`、`BobLocalY=-0.922H`、`BobRadius=0.077H`，故全部视觉共用 `S=H/20` 均匀缩放；塔/梁/摆/绳的标称尺寸与标称位置对齐见 `Evidence/patch_report.json` 与 `Config`。

### 导入工具批次（`Tools/import_pendulum_art_ue.py`，由用户在常驻编辑器内手动运行）
1. `mod.run_batch("textures")`：18 张 2K 贴图 → `/Game/Chaoge/PendulumArt/Textures`（`_N`→TC_NORMALMAP、`_R/_M`→TC_MASKS、`_D`→sRGB TC_DEFAULT；关闭 VT、max 2048、允许流送；不覆盖既有资产）。
2. `mod.run_batch("materials")`：7 个材质（`MaterialEditingLibrary`：Desaturate→Tint→BaseColor；NormalStrength；RoughnessScale+Offset 钳制；MetalTint；Specular 0.32；无 VT/无 4K）。
3. `mod.run_batch("meshes")`：9 个 FBX → `/Game/Chaoge/PendulumArt/Meshes`（`import_materials=False`，按 `MESH_SLOTS` 顺序挂入上步材质，lightmap 64，关 Nanite，关闭自动碰撞；尝试生成 3 级 LOD，失败仅日志不中断）。
4. `mod.run_batch("validate")`：输出贴图/材质/网格槽位/LOD 校验 JSON。
5. 人工确认后：`python Stage/World/PendulumArt/Tools/apply_pendulum_art.py`（dry-run）→ `--execute`（校验基线 SHA、备份到 `Stage/World/PendulumArt/Backups/<stamp>`，复制 `.inl`、补丁副本与 `Content/Data/threebody-pendulum-art.json`）；随后按项目既有流程做 Live Coding（仅在用户确认的恢复窗口/无重任务时）。

## 5. 性能与 4GB 显存预算

- 新贴图合计 18 张 2K（1 张 2048×1024 绳索贴图），源文件 74 MiB；显存压缩后约 130–180 MiB；无 VT、无 4K/8K、无 Nanite。
- 组件：13 座×(2 石塔+1 横梁+1 吊索+1 摆锤)=65 + 7 站×(1 滑轮+2 拉绳+1 地锚)=28 → **最多 93 个纯视觉组件**（替换原约 290 个内置几何组件）。
- LOD0 三角：石塔 30.3k×2、横梁 18.4k、吊索 59.5k、摆锤 30.0k → 名义每座 168.5k；13 座 + 7 站全量上限约 **2.38M**（全都在 12–16m 剔除距离内才触发）；剔除距离：塔 160m / 梁 140m / 摆与索 120m / 滑轮 65m / 地锚与拉绳 45m。阴影投射：石塔/横梁/摆锤开，吊索/拉绳/地锚关，滑轮开。
- 若目标机仍吃紧：优先降低 `cull_swing_cm`（如 9000）或关闭 `cast_shadow_bob`/`cast_shadow_tower`，或在 Blender 中对 `SM_Pendulum_SwingRig` 再做 0.55× 减面（UV/净空需重跑 04 脚本校验）。

## 6. 验证与回滚

### 已执行的轻量验证
- `python Stage/World/PendulumArt/Scripts/verify_pendulumart.py` → **84/84 PASS**（`Evidence/static_verification_report.json`）：基线文件未被本任务修改（外部并发会话改动另记 `Governance/external_changes.json`）、补丁范围/BuildFigureParts 保护、`.inl` 静态规则、JSON/材质参数一致、FBX 签名与材质槽字节、贴图清单哈希/许可、报告契约（半径、饱满度、净空、槽位）、所有脚本/工具 `py_compile`、导入工具逻辑模拟（`test_import_tool_mock.py` → `import_tool_mock_report.json`：18 贴图/7 材质/9 网格/validate ok）。
- `git apply --check` 对 `Patch/threebody_pendulum_art.patch` 通过（只读检查，未写入正式树）。
- 回滚演练（`Scripts/rollback_drill.py` → `Evidence/rollback_drill_report.json`）：在 `Work/drill_root` 模拟项目树上 apply → 校验补丁后哈希/BuildFigureParts 尾部一致 → rollback → 恢复原文件 SHA 并移除新增文件，**ok=true**。
- 资产报告：`asset_bob_report.json`、`asset_towers_report.json`、`asset_lintel_report.json`、`asset_swingrig_report.json`、`asset_pulley_report.json`、`quixel_mesh_report.json`、`quixel_texture_report.json`、`texture_manifest.json`。
- FBX 回读（`fbx_roundtrip_report.json`）：9 个 FBX 重新导入干净 Blender 场景，三角数/UV 层/材质槽顺序与导出报告一致（Bob 30,000 tris/UVMap/M_PendulumBob；SwingRig 59,488 tris/UVMap/[M_PendulumRope, M_PendulumStoneWear]；Lintel 18,392 tris/4 槽）。
- 最终原生预览（`Previews/01..07_*.png`）：低机位主视图、横梁鞍座/绳卷特写、巨石—吊索—石底吊兜特写、石塔柱头—横梁承压抱箍特写、塔身收分与基座/摆锤离地关系、滑轮架—拉绳—地锚连接、多座阵列远景（7 座链接克隆示意，仅预览场景使用）。

### 回滚步骤（人工）
1. 源码/配置：`python Stage/World/PendulumArt/Tools/rollback_pendulum_art.py`（dry-run）→ `--execute`：从 `Stage/World/PendulumArt/Backups/<stamp>` 恢复 `ThreeBodyWorldDirector.cpp`，删除新增的 `ThreeBodyPendulumArt.inl` 与 `Content/Data/threebody-pendulum-art.json`。未 apply 过则无需操作。
2. UE 内容（可选）：在编辑器 Python 内执行 `Stage/World/PendulumArt/Tools/rollback_content_ue.py`，仅删除 `/Game/Chaoge/PendulumArt` 下由本工具创建的资产。
3. 兜底：即使只删部分内容，`CanUseArt`/`BuildWorkerRig` 失败会逐摆/逐站回退原内置几何，不崩溃；配置删除后 `PA_BUILD config_ok=0` 直接走原路径。

### 低负荷可视验证方法（恢复窗口、用户手动）
1. 确认 `Saved/RecoveryWen/RESTORED.md` 已落盘且无其他 Blender/UE 重任务、`Stage/Characters/AssemblyBudget/ASSEMBLY_ACTIVE.flag` 不存在；用 `python Tools/ResidentReview/status.py --expected-pid 11876`（或只读 MCP 状态）确认唯一常驻编辑器 PID 11876 空闲、无活动 PIE 或等待用户结束自己的操作。
2. 按 §4 四批依次在编辑器 Python 中运行 `run_batch("textures"/"materials"/"meshes"/"validate")`；每批后检查日志与返回 JSON，批次间等待 2–3 秒。
3. dry-run 查看 `apply_pendulum_art.py`，确认后再 `--execute`；按项目现有 Live Coding 流程编译（仅在恢复窗口、无烘焙任务时），确认 `PA_BUILD config_ok=1`、`PA_ASSETS loaded=9/9 missing=0`、`PA_DECOR_DONE pendulums=13`、`PA_STATIONS_DONE stations=7`；若出现 `PA_ASSET_MISSING`/`config_ok=0` 会自然回退。
4. 在 Selected Viewport PIE 中仅做低开销检查：分别到 G/F 区域远观 13 座同步摆动，核对摆角/周期与原版一致（`PendulumBobCm` 与碰撞不变）、摆锤离地约 0.2m 且最低点在判定球内、绳索随摆动无滑移、拉绳队甲士仍由原 `BuildFigureParts` 生成且手位与短/长拉绳衔接；G 预览/站立点用少量截图（1–2 张）确认无闪烁/黑材质。检查完停止自己启动的 PIE，保持同一编辑器常驻。
5. 性能观测：只统计新增 93 组件与 6 套 2K 贴图；若低配机帧率不足按 §5 调整配置（无需改代码）。

## 7. 收尾状态（恢复窗口内已完成）

- `Saved/RecoveryWen/RESTORED.md` 于 2026-12-22 20:32 落盘；确认 `Stage/Characters/AssemblyBudget/ASSEMBLY_ACTIVE.flag` 不存在、无其他 Blender 进程后，用 `Scripts/finalize_after_recovery.py`（CPU 6 线程，后台 `--factory-startup`，单次顺序执行）完成全部收尾，日志见 `Evidence/finalize_log.txt`：
  1. 20:35 重跑 `01_prep_bob.py`→`05_build_pulley.py`（共约 80 s）：全部退出码 0；刷新各 Blend/FBX 为最终材质参数与相对贴图路径；核心统计：Bob 30,000 tris、尺寸 1.7684³ m、mean/max=0.9067；TowerA/B 各 30,288 tris；Lintel 18,392 tris；SwingRig 59,488 tris，净空 band 4.3–4.7mm / 立绳 4.8mm / 吊兜 4.3mm / 绳眼 6.0mm；PulleyStand 27,320 tris、Anchor 5,980、PullRope 1,136/1,392。
  2. 20:36–20:41 运行 `06_assemble_preview.py --all`（293 s）：保存 `00_PendulumArt_Master.blend`、刷新 `fbx_roundtrip_report.json`、输出 7 张 1280×720 最终预览；清理中间 `quick_*.png`。
  3. 重跑 `verify_pendulumart.py` → **84/84 PASS**、`rollback_drill.py` → `ok=True`、`build_delivery_manifest.py` → 201 文件 / 602.1 MB 清单（清单本身位于 Evidence 内，其文件哈希为生成时快照）。
- 未执行（留待用户明确批准后进行）：正式树合入 `Tools/apply_pendulum_art.py --execute`、UE 内运行 `Tools/import_pendulum_art_ue.py` 四批导入、Live Coding、PIE 验收。本阶段未改动任何正式 `Source/Content/Config/Tools/uproject` 文件，未操作 UE/编辑器 MCP/桌面，未启动/重启/关闭任何 UE 进程。
- 外部并发事项：`Stage/World/OpeningArt/Scripts/extract_textures.py` 在 19:20:45 被其他会话更新（本任务只读引用其函数），已记录于 `Governance/external_changes.json`；恢复调度期间 `Saved/RecoveryWen/RESTORED.md` 记录恢复启动遭遇 UnrealSharp/.NET SDK 模态阻塞（PID 25972），本任务未触碰该进程/窗口。
