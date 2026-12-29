# P1 样板镜头与地貌验收（2026-12-25）

本轮按 [P1 路线图](THREEBODY_ROADMAP.md) 完成四个样板镜头的第一轮交付：**C 缩影岩入口、分岔回望、D 皮帐入口、D 湖岸逆光**。全部改动只使用现有地形、分区、扫描资产与材质，不新增第二套地表，不引入可绕行单面扫描片。

## 1. 交付结论

| 项目 | 结果 | 证据 |
|---|---|---|
| 同天象同机位前后图 | 四组全部完成（烈日天象，改前/改后同相机参数） | 下方对照图；原图在 `Saved/Migration/ManagedPass25/final_pair/` |
| C 缩影岩入口 | 岩板三角暗斑消除；支石接触压实、中央阴影通道保留；远看轮廓可读 | `compare_c_shelter.png`、`c_debug_*.png`、`after_c_approach.png` |
| 分岔回望 | 营前路线两侧新增断裂岩片/半埋断块/坡脚堆积，两股引导脚印汇入营前；远处石窗与两处火塘保持可见 | `compare_d_junction.png` |
| 皮帐入口 | 新增门槛贴地毡垫、四角檐脊拉绳与地桩；原帐篷侧翼系绳/铺盖保留，入口通道不遮挡 | `compare_d_tent.png`、`walk_shots/d_tent_threshold.png` |
| 湖岸逆光 | 双湖新增贴真实水线的**不等宽湿岸带**；避热湖北岸浅湾新增 6 处局部卵石簇与少量半埋岸石；保留原水下可见度/波纹/反射 | `compare_d_lake.png`、`walk_shots/d_lake_waterline.png` |
| 连续走过验收 | C 4 段、分岔 4 段、皮帐 2 段、湖岸去/回 3 段全部用真实 W 输入到达，无卡死、无异常复位；另测浅滩→深水游泳→返回岸上 | `walk_probe.json`、`lake_swim_probe.json`、`walk_shots/` |
| 离线/边界门禁 | 普通 861/861、严格 862/862 全通过；930 函数、category2=930、category3=0 | `native_tests_normal.log`、`native_tests_strict.log` |
| 持久化构建 | `Tools/build_ue.ps1` 纯构建成功（5 动作，Result: Succeeded），常驻编辑器 PID 10864 重启后 PIE 复验 | `full_build.log`、`final_persisted/` |

## 2. 同机位前后对照

> 改前图均在本轮改动生效前，以与改后**完全相同的相机位置/朝向/天象**实拍；历史旧图（`ChaogeValley/C_Shelter.png` 等，2026-12-23）仅用于背景参照，当前版本地形/材质已与旧图不同。

| 镜头 | 改前 | 改后 | 并排 |
|---|---|---|---|
| C 缩影岩入口 | ![](ChaogeValley/P1/before_c_shelter.png) | ![](ChaogeValley/P1/after_c_shelter.png) | [对照](ChaogeValley/P1/compare_c_shelter.png) |
| 分岔回望 | ![](ChaogeValley/P1/before_d_junction.png) | ![](ChaogeValley/P1/after_d_junction.png) | [对照](ChaogeValley/P1/compare_d_junction.png) |
| D 皮帐入口 | ![](ChaogeValley/P1/before_d_tent.png) | ![](ChaogeValley/P1/after_d_tent.png) | [对照](ChaogeValley/P1/compare_d_tent.png) |
| D 湖岸逆光 | ![](ChaogeValley/P1/before_d_lake.png) | ![](ChaogeValley/P1/after_d_lake.png) | [对照](ChaogeValley/P1/compare_d_lake.png) |

相机参数（UE 世界，米；自由观景镜头 FOV 55°）：

- C 缩影岩：眼位 `(-305.0, 170.0, 11.35)`，Pitch `2°`，Yaw `-64°`；宽景 `(-308.5, 177.2, 12.7)`，Pitch `1.5°`，Yaw `-60°`。
- 分岔回望：眼位 `(-70.0, 40.0, 32.0)`，Pitch `-3°`，Yaw `-49°`。
- 皮帐入口：眼位 `(-81.0, 17.5, 30.0)`，Pitch `1°`，Yaw `-23°`。
- 湖岸逆光：眼位 `(26.0, -20.5, 28.7)`，Pitch `-7°`，Yaw `-30°`。

## 3. 改动内容

### 3.1 C 缩影岩入口（`ThreeBodyWorldDirector.cpp` → `BuildLandmarksAndProps`）

- **三角暗斑根因**：通过逐块隐藏/关闭投影与 WorldNormal、线框、无光、碰撞对照确认，原暗斑不是贴图/破面，而是扫描岩板内部重叠壳层在掠射光下的自遮挡（关闭岩板投影即消失，调整灯光 bias、关闭 VSM 均无效）。西北挡风主石也会把低模三角影投到岩板正面。
- **修法**：
  - 主岩檐放大到 `13.4×9.2×3.6m`、中心 `(-295.9, 155.65, 4.95)`、Pitch `4.5°`，覆盖旧影 `(-295,158)` 与新影 `(-303,158)` 两处站位；
  - 主岩檐可见面 `CastShadow=false`，新增一份**沿光传播方向偏移 0.42m 的隐藏投影副本**（`SetCastHiddenShadow(true)`、`SetVisibility(false)`、无碰撞），保留岩檐落地阴影轮廓且不再把自遮挡打回岩面；
  - 西北主石后移/压低并关闭投影，只保留后层轮廓与碰撞；
  - 西支石抬高并压入岩檐底面，东支石加大压紧，中央保持可通行阴影凹口；岩脚补 15 块无碰撞半埋碎石。
- **有效阴影核对**：两处站位碰撞射线均保持 3/3 高度遮挡（见 §4.2），旧影站位位于主岩檐碰撞悬挑下。

### 3.2 分岔回望（`ThreeBodyRouteArt.inl` → `Populate`；`ThreeBodyLandscape.cpp` → `BuildFootprintTrails`）

- 在取景机位前方的来路两侧放置 4 块半埋断裂岩片（`Plate`）和 2 块半埋断块（`Crag`），全部满足 `Clear > 3.3m` 路线净空，中线留空；另布置 4 处坡脚堆积簇（`Shale/Chip`，无碰撞）。
- `BuildFootprintTrails` 在原有 A–B 两串脚印的同一个单 Section 网格中追加：
  - 两股在营前汇合的分岔引导脚印（深暖土色）；
  - 皮帐迎风侧（西北侧）绕行旧足迹（色更淡）；
  - D 营地火塘 #3（皮帐前）与 #2（石窗内）的**顺风（西北风→东南）灰烬拖痕**：主带 + 两侧细碎分流，5 列顶点色从中心炭灰渐隐到地表土色，贴合渲染地面，无碰撞、无新地表层。

### 3.3 D 皮帐入口（`ThreeBodyWorldDirector.cpp` → `BuildLandmarksAndProps`）

- 保留 `SM_CampHide` 本体（含侧翼系绳、木桩、室内铺盖）。
- 新增**四角檐脊拉绳 + 地桩**：从前后 A 架脊顶拉到入口两侧地桩，避开正门视线；地桩按地表高度埋入并外倾。
- 新增**门槛贴地毡垫**：逐顶点贴合 `RenderedGroundCm`，边缘收薄、中心微抬，复用现有 `M_ValleyDarkHide`（直接路径加载），无碰撞、不参与导航。

### 3.4 D 湖岸逆光（`ThreeBodyWorldDirector.cpp` → `BuildWater`；`ThreeBodyRouteArt.inl` → `Populate`）

- `BuildWater` 在双湖水面后新增贴地湿岸带：沿湖心射线求地形与水位真实交点，外缘按 `0.035–0.32m` 水位升高量随机收放形成**不等宽湿线**；3 行顶点色由湿泥过渡到近地表土色；复用 `M_ChaogeTerrain_Blend` 世界坐标材质，无碰撞、不投影。
- 避热湖北岸浅湾新增 6 处局部卵石簇（每簇 5–7 颗半埋 `Shale/Chip/Scree`，共约 40 颗）与 4 块半埋岸石（`Crag`，避开浅滩任务点 `(32,-23)` 与路线净空）；原先连续铺满的暗带已改为局部成簇。

## 4. 验证

### 4.1 C 调试视图（普通 / WorldNormal / 线框 / 无光 / 碰撞）

| 普通 | WorldNormal | 线框 | 无光 | 碰撞 |
|---|---|---|---|---|
| [普通](ChaogeValley/P1/after_c_shelter.png) | [WorldNormal](ChaogeValley/P1/c_debug_normals.png) | [线框](ChaogeValley/P1/c_debug_wireframe.png) | [无光](ChaogeValley/P1/c_debug_unlit.png) | [碰撞](ChaogeValley/P1/c_debug_collision.png) |

改前同机位四视图保存在 `Saved/Migration/ManagedPass24/before/debug_*` 与 `docs/UE5/ChaogeValley/P1/c_before_debug_*.png`。无光视图确认岩板纹理连续，暗斑纯属投影；改后普通视图无三角暗斑，碰撞线框显示主岩檐/支石碰撞完整。

### 4.2 阴影站位遮挡射线（`walk_probe.json` → `shadeRays`）

每个站位取 1.72/1.22/0.80m 三个高度向太阳发射碰撞射线：

| 站位 | 暮色基础太阳方向 `(-0.77,-0.51,0.47)` | C 换影后太阳方向 `(0.36,-0.83,0.42)` |
|---|---:|---:|
| `c_pre_shade (-281,152)` | 0/3（应暴露） | 0/3（应暴露） |
| `c_shade_old (-295,158)` | **3/3 遮挡** | **3/3 遮挡** |
| `c_shade_new (-303,158)` | 0/3（换影前应暴露） | **3/3 遮挡** |

### 4.3 连续实走（真实 W 输入，`walk_probe.py` / `walk_probe.json`）

前置：Selected Viewport PIE；`gm sky dusk`、`gm heal`、`gm lock` 冻结温度结算（避免烈日长时间测试触发游戏内热衰竭检查点救护；首轮未冻结时确实出现过该救护复位，冻结后全部通过）；每段仅用真实 `W` 输入与逐步转向，不使用传送推进。

| 路线 | 途经点（m） | 分段数 | 总步数 | 单步位移范围（m） | 结果 |
|---|---|---:|---:|---:|---|
| C 缩影岩 | `(-281,152) → (-283,160.5) → (-291.5,162) → (-295,158) → (-303,158)` | 4 | 28 | 0.896–1.331 | 全部到达；旧/新影站位各截图 |
| 分岔→营前 | `(-90,84) → (-80,66) → (-71,46) → (-62.5,37) → (-57.5,30.5)` | 4 | 50 | 1.013–1.414 | 全部到达；最大单步爬升 0.907m（坡道正常） |
| 皮帐门槛 | `(-78,15.5) → (-74.5,14.9) → (-71.9,14.0)` | 2 | 7 | 0.751–0.896 | 全部到达；毡垫/拉绳处无阻挡 |
| 湖岸去程 | `(33,-21.5) → (33,-23.6) → (33,-26.0)` | 2 | 5 | 0.845–0.896 | 全部到达；浅滩连续 |
| 湖岸回程 | `(33,-26.0) → (33,-21.5)` | 1 | 4 | 0.991–1.158 | 全部到达 |

- 全部 94 个采样步无 `move < 0.015m` 卡死、无 `>2m` 异常跳变；`stuck=false`。
- 过程截图：`Saved/Migration/ManagedPass25/walk_shots/`（`c_old_station.png`、`c_new_station.png`、`d_junction_mid.png`、`d_junction_camp.png`、`d_tent_threshold.png`、`d_lake_waterline.png`、`d_lake_wade.png`、`d_lake_return.png`），关键图同步在 `docs/UE5/ChaogeValley/P1/`： [C 旧影站位](ChaogeValley/P1/walk_c_old_station.png) · [C 新影站位](ChaogeValley/P1/walk_c_new_station.png) · [分岔营前](ChaogeValley/P1/walk_d_junction_camp.png) · [皮帐门槛](ChaogeValley/P1/walk_d_tent_threshold.png) · [湖岸水线](ChaogeValley/P1/walk_d_lake_waterline.png) · [湖岸游泳](ChaogeValley/P1/walk_d_lake_exit_swim.png)。目视确认角色脚下贴地、C 两处站位头顶净空、皮帐门槛毡垫贴合、湖岸浅滩无漂浮石/镜头穿水。
- **深水游泳探针**（`lake_swim_probe.json`）：从 `(33,-21.5)` 持续 W 前进，y 从 `-22.5` 到 `-39.1`，角色高度由 `26.74m` 降至约 `25.55m` 后稳定浮起，喷溅组件 `spray=true`；反向 W 返回至 `y=-27.1, z=26.61` 回到浅滩。截图 `d_lake_swim_6.png`、`d_lake_exit_swim.png`。脚步溅水/跳水冲击/划水/滴落的分段判定复用既有 `ThreeBodyShore` 与 C# 规则，本轮未改动其逻辑。

### 4.4 离线与原生边界审计

- 改动仅涉及 4 个原生函数体：`ThreeBodyWorldDirector.cpp::BuildWater`、`ThreeBodyWorldDirector.cpp::BuildLandmarksAndProps`、`ThreeBodyLandscape.cpp::BuildFootprintTrails`、`ThreeBodyRouteArt.inl::Populate`；已同步更新 `docs/UE5/NATIVE_FUNCTIONS.json` 的起止行与 SHA-256（其余 926 个函数指纹未变）。
- 普通：`TOTAL=861 PASSED=861 FAILED=0`；严格（`THREEBODY_STRICT_NATIVE=1`）：`TOTAL=862 PASSED=862 FAILED=0`。
- 审计行：`Native audit COMPLETE files=49 moduleFiles=2 functions=930 category2=930 category3=0 fragments=1 errors=0 publicAliases=13/13 strict=True`。

### 4.5 持久化构建

- `Tools/build_ue.ps1` 纯构建（不带 `-Run`）：`Using Unreal Build Accelerator local executor to run 5 action(s)`，`Result: Succeeded`，`Binaries/Win64/UnrealEditor-ThreeBody.dll` 更新时间 `2026-12-25 20:35:07`。
- 常驻编辑器经固定 `Tools/OpenEditor.ps1` 重启为 PID 10864，Selected Viewport PIE 复验：`RouteArt: instances=10956 cliff=2005`（基线 10887 / cliff 2001），四镜头重拍至 `Saved/Migration/ManagedPass25/final_persisted/`，与 Live Coding 后 `final_pair/after/` 内容一致（平均像素差 2.9–4.3/255，来自帧间采样/抗锯齿差异）。

## 5. 性能、回退与资产说明

- **未新增 UE 资产/材质**：复用 `M_ChaogeStrata`、`M_ChaogeTerrain_Blend`、`M_ValleyDarkHide`、`M_ChaogeLakeDeep` 与现有扫描 HISM 批次。
- **新增渲染对象**：C 隐藏投影副本 1 个静态网格组件（只进阴影深度，不进主通道）；皮帐门槛毡垫 1 个 PMC、8 个细圆柱（4 绳+4 桩）；双湖湿岸带 2 个 PMC（约 192×3 顶点/湖）；脚印/灰烬共用原 `BuildFootprintTrails` 单 PMC 单 Section；路线实例总数 10887→10956（+69，含 C 岩脚碎石 15、分岔岩片/堆积、湖岸卵石簇与 4 块岸石）。
- **碰撞/玩法**：新湿岸带、毡垫、拉绳、碎石、脚印、灰烬均无碰撞；新增 `Crag` 岸石与分岔断块走原 `Place` 净空过滤（避开路线与浅滩任务点）。未改动任何 C# 规则、GM 目录或存档格式。
- **回退**：本轮改动集中在 4 个原生函数与审计清单；若需回退，恢复 `Saved/Migration/ManagedPass25/final_source_backup/` 中三个源文件并撤销 `NATIVE_FUNCTIONS.json` 中 4 条指纹，再重编即可；无数据/存档迁移。
- **已知限制**：既有下沉 6 米粗地形投影网格（`BuildVisualTerrain` 中 PMC_73）在烈日/暮色下仍可能把细长地形影投到湖面局部（俯瞰可见，地面样板机位不可见）；本轮未改动该既有地形投影网格，避免影响全图地形阴影。湖岸卵石为视觉装饰，不参与碰撞。

## 6. GM 快速验收

前置：在常驻编辑器 `Selected Viewport PIE` 中（当前持久化构建 PID 10864）；先 `gm pos` 记住原位；美术观察建议 `gm sky dusk` 或 F7「烈日」；需要自由机位用 `gm fly`（再按一次退出），结束 `gm back` / `gm time 1` 恢复。

| 验收点 | 面板 / 指令 | 操作步骤 | 预期现象 |
|---|---|---|---|
| C 缩影岩 | F7 →「C 缩影岩」或 `gm tp c`；对照机位：`gm fly` 自由飞行至 §2 C 参数（眼位 `(-305,170,11.35)` / Yaw `-64°` / Pitch `2°`） | 看岩檐正面：无三角暗斑；支石紧贴岩檐、中央保留阴影凹口；从 `c_pre_shade` 绕前走到旧影/新影站位 | 岩面连续受光；旧影/新影站位头顶有悬挑、可站立；十几米外能读出岩檐凹口 |
| 分岔回望 | F7 →「D 石窗营地」或控制台 `gm tp -70 40 -49`（无独立 F7 条目，可用 `gm tp d` 后向西北步行） | 面向营地方向观察：近处断裂岩片/半埋断块/坡脚碎石，地面两股脚印汇向营前，远处石窗框住营火与火把 | 路线中线通畅；近景岩片半埋不漂浮；石窗与营火保持可见 |
| 皮帐入口 | F7 →「皮帐入口」或 `gm tp tent`；对照机位：`gm fly` 自由飞行至 §2 参数（`(-81,17.5,30)` / Yaw `-23°` / Pitch `1°`） | 观察四角拉绳与地桩、入口门槛毡垫贴地、侧翼系绳与内部铺盖；绕到入口正面 | 拉绳从脊顶拉到两侧地桩；毡垫贴合地面不悬空；入口通道不被遮挡 |
| 湖岸逆光 | F7 →「避热湖岸」或 `gm tp lake`；对照机位：`gm fly` 自由飞行至 §2 参数（`(26,-20.5,28.7)` / Yaw `-30°` / Pitch `-7°`） | 沿岸观察浅湾水线：不等宽湿带、色带沉积、局部卵石簇与半埋岸石；向湖内 W 走到深水再返回 | 湿线宽窄随岸变化；卵石成簇半埋；水下/波纹/反射保持；入水浮起游泳，返回浅滩不卡住 |
| 恢复 | `gm sky dusk`、`gm heal`、`gm back`；若用过 `gm lock` 再执行一次解除温度冻结；`gm fly` 退出观景 | — | 回到原位与正常天象/温度结算 |

## 7. 已实测与未验证范围

**已实测**：上述四组同天象同机位前后图；C 普通/WorldNormal/线框/无光/碰撞视图；两处阴影站位碰撞射线；94 步真实 W 输入连续行走与过程截图；湖岸浅滩→深水→返回探针；普通/严格离线门禁；纯构建落盘与持久化 PIE 四镜头复拍。

**未验证 / 不在本轮范围**：全 4 种天象与昼夜循环下的全部角度；从新存档完整通关；所有支线/攀爬/摆锤区域；4K/超宽屏与低配帧率预算、内存峰值；水下游泳分段判定（脚步溅水/跳水冲击/持续划水/滴落）仅确认沿用既有实现与浅水/深水过渡，未在本轮逐项重测每个特效触发阈值；`M_ValleyDarkHide` 毡垫为现有皮革材质复用，不是新建织物资产。
