# PortraitLight · 主角/同伴/周文王/卫士背光补光（最小补丁，暂存待合并）

> 独占目录：`Stage/Characters/PortraitLight/`。**本阶段仅离线准备与校验：未改动现用 `Source/`、`Content/`、`Script/`、`Config/`、`Tools/`、`Stage/` 其它目录；未使用 UE MCP、未编译 UE、未启动/操作任何 UE 或独立窗口、未读凭据、未上传/付费、未改系统、未执行 git 清理/提交。**
> 所有实机画质/性能结论仍需后续调度会话在常驻编辑器中执行 `Tools/PortraitLight/review_portrait_light.py` 确认；本文件不声称已完成实机验证。

---

## 1. 问题与真实证据

`Config/DefaultEngine.ini` 关闭了 Lumen GI/反射、AutoExposure 与 Virtual Shadow Maps：
`r.DynamicGlobalIlluminationMethod=0`、`r.ReflectionMethod=0`、`r.DefaultFeature.AutoExposure=False`、`r.Shadow.Virtual.Enable=0`。
角色在逆光/阴影中只有微弱方向补光与天光，没有来自亮地面的间接反弹；暗衣、黑发与背光侧脸在固定曝光下压到近黑。

离线读取既有真实截图（只读，ROI 与像素证据见 `Docs/evidence/reference_metrics.json`）：

| 真实截图（改前） | 实测亮度（0–255，p50） | 近黑裁剪（≤4/255） | 结论 |
|---|---:|---:|---|
| `hero_armfix_.../02_idle_front_near.png` 逆光主角躯干衣物 | **3.0** | **62.5%** | 暗衣几乎纯黑 |
| `hero_armfix_.../05b_idle_front_near_lit.png` 同机位受光对照头部/衣物 | 131.2 / 64.0 | 0% / 0.09% | 材质本身健康、无高光裁剪 |
| `bo_fit_.../final_run2_reentry_08_closeup_front_upper.png` Bo 暗侧脸 / 受光侧脸 | **2.5** / 115.3 | **72.6%** / 0.6% | 半张脸死黑；暗侧衣料 p50 3.3（53.6%≤4） |
| `guard_pass01_diag_.../exp00_baseline_R.png` 卫士脸/躯干 | **9.7 / 5.4** | 30.7% / 26.4% | 洞门近景背光黑 |
| 同目录 `exp01_key3000.png` 诊断柔光对照脸 | 111.4 | 0.69% | 3000 级柔光即可读且不裁剪（验证补光路线可行） |
| `overnight_route_upper_v9_resumeFinal/12_long_night_ending.png` 寒夜主角背面 / 卫士 | **12.1 / 4.4** | 28.2% / 48.4% | 寒夜洞门人物过暗，地面 55.7 仍可见 |

说明：现有 `Saved/` 中没有蓝日（恒纪元·蓝日）实机截图；蓝日由真实天象表 + 离线光照预算（§5）覆盖，并在后续 PIE 验收工具中专门采集。

---

## 2. 方案对比与选择

| 方案 | 效果 | 问题/风险 | 结论 |
|---|---|---|---|
| 提高曝光 / 局部曝光后处理 | 整体提亮 | 同时洗白地面/天空、破坏四天象明暗与夜色；属全局作弊 | 拒绝 |
| 提高现有全局 `FillLight` / `SkyLight` | 阴影略亮 | 地面/山体一起变亮；无 Lumen 时难以只抬角色暗部；夜色/黑位被污染 | 拒绝 |
| 关闭角色投影/改材质粗糙度 | 不改曝光 | 背光面与主光点积仍为 0；关投影产生漏光；自发光/材质覆盖会造成自发光感或颜色泛红 | 拒绝 |
| 预览专用灯（只 G 相机） | 预览好看 | 不是正常游玩；退出预览或 A–B 主线无效 | 拒绝 |
| **PortraitLight（本方案）** | **全程正常游玩有效** | 3 盏无阴影可移动灯，仅通道 1 照人物；不动地面、曝光、材质、阴影 | **采用** |

### 2.1 核心机制（UE 原生，低开销）

1. **人物灯光通道隔离**：`UPrimitiveComponent::SetLightingChannels(true, true, false)` 给主角、Bo（MetaHuman 身体/脸/服装/Groom/服饰 PMC）、周文王、纣王与两名卫士（SK_Guard/Head/Grooms）的全部可见 primitive；保留通道 0 以继续接收原有太阳、天光、补光、营火、洞门环境灯与 G 预览灯。所有新补光灯 `SetLightingChannels(false, true, false)`。世界地形/岩石/地面/道具保持仅通道 0，**新灯对世界几何贡献严格为 0**（UE5.9 `DeferredLightPixelShaders.usf` 中 `GetLightingChannelMask & LightingChannelMask` 分支；`DeferredLightingCommon.ush` 光通道计算已核对本地引擎源码）。
2. **视角侧天空漫射（`PortraitLight_SkyWrap`，DirectionalLightComponent）**：无阴影、无体积散射、无间接/反射/GI、`SpecularScale=0.02`、`AtmosphereSunLight=false`；方向来自相机侧上方半球（随相机水平方向以 `3.2/s` 平滑跟随），模拟周围天空/反射板的全向柔和漫射，任何观察方向都能给可见面补光。
3. **视角侧地面反弹（`PortraitLight_GroundBounce`，DirectionalLightComponent）**：同上，自相机侧下方向上（`SpecularScale=0.015`），模拟亮地面/雪地反弹，托起下颌、衣摆与暗侧发丝，避免“头灯”平光。
4. **近景受限柔光反射板（`PortraitLight_Reflector`，PointLightComponent）**：单位无平方衰减，`AttenuationRadius=650cm`、`SourceRadius=38cm`、`SoftSourceRadius=76cm`、`SpecularScale=0.05`、无阴影、无体积散射；位于当前画面最近人物胸前 `140cm（朝相机）+35cm（右）+30cm（上）` 固定站位处，**距离人物恒定**（不会因镜头拉近而按平方反比爆亮）；位置 `10/s` 平滑跟随，超过 `1100–1600cm` 平滑淡出，超过 `220cm` 位移瞬移吸附避免拖尾；切换对焦人物时先快速淡出到 0 再切换，避免灯光拖影/跳变。主角享有 `400cm` 选择偏置，正常第三人称始终以主角为主；其他人物由两盏环境方向补光覆盖，近景/同框时也进入反射板半径。
5. **四天象参数**（JSON 可调，寒夜更冷更暗、蓝日偏冷、烈日中性不泛红）：

| 天象 | ambient_sky | ambient_bounce | local_intensity | 天空色 / 反弹色 / 近景色（线性） |
|---|---:|---:|---:|---|
| dusk 暮/灰白曙光 | 0.62 | 0.26 | 1400 | (0.80,0.87,1.00) / (0.92,0.90,0.86) / (0.88,0.92,1.00) |
| night 寒夜 | 0.58 | 0.24 | 720 | (0.46,0.60,0.96) / (0.50,0.58,0.80) / (0.58,0.72,1.00) |
| heat 大太阳 | 0.50 | 0.21 | 1300 | (0.84,0.91,1.00) / (0.89,0.88,0.83) / (0.86,0.91,1.00) |
| blue 蓝日 | 0.50 | 0.22 | 850 | (0.64,0.82,1.00) / (0.68,0.78,0.94) / (0.70,0.86,1.00) |

天空色与近景色 **R≤B**，反弹色仅略暖中性（R/B≤1.08、R/G≤1.04，烈日反弹 R/B=1.072）；合成新增光色度逆光正面 R/G≈0.94、R/B≈0.86，绝不偏红。亮度变化/换天象/开关均用指数平滑（`IntensityFadeRate=4.0`、`ColorFollowRate=3.2`），无突跳。原营火点光仍是暖主光；人物靠近已点燃火源（≤520cm）时近景反射板最多 +10% 强度、最多 10% 暖色混合，不改变色调倾向。

### 2.2 保护既有表现

- **不触碰材质/贴图/自发光/后处理/曝光/相机 FOV/阴影设置/玩法数据**；不改 `/Game/Guard`、英雄 JSON、Bo、周文王、守卫配置。
- **G 卫士预览**：`ThreeBodyGuardPass01::IsPreviewActive()` 为真时整套 PortraitLight 平滑淡出至 0，预览相机/原有 9 灯/构图/动作完全保持已验收表现；退出预览后平滑恢复。
- **HUD/菜单/飞行**：主角飞行隐藏时自动跳过主角对焦；HUD/地图/木箱近景相机不改动；对焦/灯强平滑，无相机转动跳变。

---

## 3. 最小改动与安全的 Live Coding 合并

**零头文件、零 UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION 改动、零现有结构体布局改动、零 Config/Content 资产改动、零构建依赖改动。**

新增/修改文件（合并后）：

| 文件 | 性质 | 说明 |
|---|---|---|
| `Source/ThreeBody/ThreeBodyPortraitLight.inl`（新） | 非反射实现 | 约 1100 行；配置解析、三灯、通道标记、平滑对焦、世界清理、诊断日志；仅由 `ThreeBodyWorldDirector.cpp` 包含 |
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp`（改） | **仅 +5 行** | include + BuildWorld Reset/Build + CreateFigure 标记 + UpdateVisuals Tick |
| `Content/Data/threebody-portrait-light.json`（新） | 数据配置 | 四天象参数、半径/偏移/跟随速率/限制、A/B 验收阈值 |
| `Tools/PortraitLight/*.py`（新 7 个） | 工具 | 配置规范/度量/参考截图分析/预算模拟/校验/安装器/实机 A/B+性能评审 |
| `docs/UE5/PORTRAIT_LIGHT.md`（可选） | 文档 | 本文件；`--with-docs` 安装 |

`ThreeBodyWorldDirector.cpp` 的 5 行差异：

```diff
 #include "ThreeBodyDarkRuinsPass01.inl"
+#include "ThreeBodyPortraitLight.inl"
 ...
 	ThreeBodyFollower::ResetFollower(this);
+	ThreeBodyPortraitLight::ResetDirector(this);
 ...
 	ThreeBodyDarkRuinsPass01::Build(this);
+	ThreeBodyPortraitLight::Build(this);
 ...
 	FigureRoots[static_cast<int32>(Which)] = Root;
+	ThreeBodyPortraitLight::TagFigureRoot(Root, static_cast<int32>(Which));
 ...
 	ThreeBodyDarkRuinsPass01::Tick(this, Time, DeltaTime, FocusCm);
+	ThreeBodyPortraitLight::Tick(this, Time, DeltaTime, FocusCm);
```

### 3.1 生命周期与热编译安全

- **无静态对象析构**：运行时表为函数内 `static TMap<...>* Map = new TMap<...>()`（堆分配、只含弱键与纯值状态，不随 DLL 卸载析构）；唯一静态局部句柄是 `FDelegateHandle`（POD）。不缓存任何裸 `UObject*`/`UClass*`/材质指针；三盏灯与组件由 Director Actor 拥有，随世界销毁。
- **退出 PIE 清理**：`FWorldDelegates::OnWorldCleanup` 触发 `ReleaseRuntime(Key,false)` → `PL_RELEASE destroy=0 world_cleanup=1`，移除运行时表、注销 ConsoleVariable（仅创建者注销）、清空弱引用。`BuildWorld` 重建时 `ResetDirector` 销毁 3 个自有组件并注销变量。
- **不新建 UObject 资产/贴图/RT**：仅 3 个 `NewObject` 灯光组件；无新反射类型、无 `Build.cs`/`.uproject` 变更，兼容常驻编辑器 Live Coding（仍需后续按常驻会话流程编译一次）。
- **调试/AB 开关**：ConsoleVariable `pl.PortraitLight.Enable`（默认 1；0 时平滑淡出到 0 用于同机位 A/B 与紧急回退，不改变通道标记，关闭时角色等价基线）。

---

## 4. 离线已验证内容（真实数据）

运行：

```powershell
python Stage\Characters\PortraitLight\Tools\PortraitLight\verify_portrait_light.py
```

覆盖（结果见 `Docs/OFFLINE_REPORT.json`）：

1. **基线与控制文件哈希**：`Baseline/baseline_hashes.json` 记录目标与 16 个控制文件（头文件、GuardPass01、Follower、Character、Hero、GameMode、Generated 数据、Config、Guard/Hero JSON、uproject）；校验现用文件全部未变。
2. **最小 diff**：候选 `ThreeBodyWorldDirector.cpp` 相对基线精确 **+5 行 / -0 行**，保留 UTF-8 BOM + LF；不新增头文件。
3. **静态安全**：`.inl` 无反射宏/材质/自发光/后处理/曝光/资产加载/强引用缓存；仅白名单静态局部；三盏灯全部 `SetCastShadows(false)`、`SetCastVolumetricShadow(false)`、`SetAffectReflection(false)`、`SetAffectGlobalIllumination(false)`、`SetVolumetricScatteringIntensity(0)`、`SetIndirectLightingIntensity(0)`、通道 1；人物通道 `(true,true,false)`。
4. **配置一致**：JSON 规范化可复现、参数边界断言；C++ 默认标量与四天象 `SetProfile` 数值逐项等于 JSON。
5. **引擎 API 证据**：本地 `E:\DevTools\UE_5.9` 源码确认 `SetLightingChannels`、延迟光照通道分支、点光柔光源、方向光禁用大气太阳、AffectReflection/GI、`IConsoleManager::UnregisterConsoleObject` 均存在。
6. **真实基线截图度量**：见 §1 与 `Docs/evidence/reference_metrics.json`（26/26 预期检查通过：基线黑影成立，受光对照正常）。
7. **校准光照预算**：`Docs/evidence/lighting_budget.json` 32/32 检查通过，使用 `Generated/ThreeBodyWorldData.cpp` 真实四天象表与导演现有公式；估算逆光正面（0–255）：

| 天象 | 逆光基线（肤/衣/发） | 加 PortraitLight 后（肤/衣/发） | 新增/主光强度 | 受光正面肤色变化 | 仅环境补光（非对焦卫士/同伴）肤/衣/发 |
|---|---|---|---|---:|---|
| dusk | 9.3 / 2.1 / 1.1 | **68.8 / 30.5 / 19.7** | 21.1% | 123→138 | 44 / 22 / 11 |
| night | 2.9 / 0.6 / 0.3 | **46.4 / 18.5 / 10.5** | 45.0% | 41→63 | 30 / 10 / 5 |
| heat | 16.5 / 4.0 / 2.1 | **66.5 / 29.3 / 18.7** | 20.3% | 61→88 | 43 / 21 / 11 |
| blue | 12.4 / 2.8 / 1.5 | **55.3 / 23.2 / 14.1** | 23.7% | 82→97 | 40 / 19 / 10 |

   - 寒夜营火（B 营火原有点光 1101.6 unitless，2m 侧前）：估算 **54.2 / 22.7 / 13.7**，原营火暖主光保留。
   - 新增光色度（逆光正面） R/G≈0.94、R/B≈0.86（中性偏冷，绝不偏红）；世界几何新增辐照度 = 0。
8. **补丁回放**：在 `Stage/Characters/PortraitLight/Sandbox/` 临时 git 仓库逐字节回放 `01_ThreeBodyWorldDirector.cpp.patch`、`02_portrait_light_new_files.patch`、`03_docs.patch`（临时目录用后删除）。
9. **安装器沙箱**：dry-run 零写入；apply 逐字节一致并生成备份；重复 apply 幂等；冲突退出码 3 不覆盖；`--force` 先备份再覆盖；`--restore-backup` 逐字节恢复基线并删除新建文件/空目录。
10. **工具语法**：7 个 Python 工具 `ast.parse` 通过；评审工具内嵌 UE-Python 片段 `compile` 通过（数量/占位符已校验）。

**未执行（不得声称已通过）**：UE 编译/Live Coding、PIE 中真实画面/材质/高光裁剪/地面像素差/360°转动、实际帧时与 GPU 耗时、G 预览回归与日志清理。

---

## 5. 合并与回退

### A. 增量安装器（推荐）

```powershell
cd E:\Projects\ThreeBody

# 1) 离线校验（只读工程；刷新 Stage/Characters/PortraitLight/Docs/OFFLINE_REPORT.json）
python Stage\Characters\PortraitLight\Tools\PortraitLight\verify_portrait_light.py

# 2) 预演（不写任何文件）
python Stage\Characters\PortraitLight\Tools\PortraitLight\install_portrait_light.py --dry-run

# 3) 正式安装（备份到 Stage/Characters/PortraitLight/Backups/<时间戳>/；可加 --with-docs）
python Stage\Characters\PortraitLight\Tools\PortraitLight\install_portrait_light.py --apply
# 可选：同时安装文档 docs/UE5/PORTRAIT_LIGHT.md
python Stage\Characters\PortraitLight\Tools\PortraitLight\install_portrait_light.py --apply --with-docs

# 4) 合并后离线复核
python Tools\PortraitLight\verify_portrait_light.py
# 5) 回退（恢复 WorldDirector.cpp 基线哈希，删除新建 inl/JSON/工具/可选文档与空目录）
python Tools\PortraitLight\install_portrait_light.py --restore-backup Stage\Characters\PortraitLight\Backups\<时间戳>
```

安装器只写计划内 1 个覆盖文件 + 9 个新文件（+可选 1 文档）；目标 `WorldDirector.cpp` 若已偏离基线/候选会以退出码 3 拒绝（除非 `--force`，仍先备份）；不调用 UE/git/UBT，不改 `Config/`、`.uproject`、头文件或任何其它目录。

### B. 手动补丁（标准 unified diff）

```powershell
git apply --check Stage\Characters\PortraitLight\Patches\01_ThreeBodyWorldDirector.cpp.patch
git apply --check Stage\Characters\PortraitLight\Patches\02_portrait_light_new_files.patch
git apply --check Stage\Characters\PortraitLight\Patches\03_docs.patch   # 可选文档
# 确认 --check 全部通过后再逐个 git apply；不要 --reject/--3way 强推
```

手动回退：`git apply -R` 逆序撤销，或用 `Baseline/Source/ThreeBody/ThreeBodyWorldDirector.cpp` 覆盖原位并删除新增 inl、JSON、`Tools/PortraitLight/` 与可选文档。运行时紧急关闭只需控制台 `pl.PortraitLight.Enable 0`（不改文件）。

---

## 6. 合并后常驻编辑器的验证步骤（由后续调度会话执行；本阶段未做）

1. 合并后按常驻会话既有流程执行一次 Live Coding（仅编译改动，不要重启/关闭编辑器；先确认无活动 PIE、目标常驻 PID 正确）。
2. 启动全新 Selected Viewport PIE（正常 HUD）：`python Tools\ResidentReview\start_pie.py --expected-pid <PID>`。
3. 运行实机 A/B + 性能 + 360° + G 预览工具（约 2–3 分钟；会通过真实 E 键在 B 营火拾柴/打火 3 次，若不需要可加 `--skip-campfire`）：

```powershell
python Tools\PortraitLight\review_portrait_light.py --expected-pid <PID> --out-dir Saved\ResidentReview\portrait_light_<时间>
# 可选：独立复核图片指标（评审工具内部已用同一模块判定）
python Tools\PortraitLight\analyze_screenshots.py --review-dir Saved\ResidentReview\portrait_light_<时间>
```

评审工具会传送到确定性测试机位并调用真实游戏按键（`T` 切天象、`R` 吃鱼干防寒夜失温、`E` 拾柴/打火、`G` 预览、`H` 隐显 HUD），不修改任何剧情/天气/火焰内部状态；它会先在暮色预加载洞门卫士并完成洞门 A/B/性能，再进入短寒夜快速采集，避免冷启动 DDC 加载把夜间拖到失温复位。工具产出：`summary.json`（全部断言、A/B 对分析、日志切片）、`frame_timings.json`、`screenshots/`（A 关闭 / B 开启同机位成对图、360° 8 方向、G 预览抑制图）。

验收要点（阈值见 JSON `review.thresholds`）：
- 结构：3 灯存在、通道仅 1、无阴影/体积/间接、Specular≤0.06；人物所有 primitive 通道 0+1；非人物世界 primitive 通道 1 违规=0；最终审计覆盖主角、Bo、周文王、纣王、双卫士与 Grooms。
- 每对 A/B：整身差分中位亮度白昼 ≥24、夜间 ≥14 且不超过 115/170，中位提升 ≥12；脸部 ROI ≥38 且 ≤170、衣料 ROI ≥16 且 ≤125；暗→可读（A≤8 → B≥16）比例 ≥45%；高光 ≥245 占比≤1.5%、≥250≤1%、p90 不越界；新增光 R/G≤1.15、R/B≤1.20；地面中位差≤4、p95≤12、高光裁剪无增加；暗背景中位差≤2；夜间全帧均值差≤3；白昼人物中位亮度≤0.70×地面中位亮度（保留剪影/黑位）；受光正面提升≤40%、p90≤235。
- 360°：8 个方向（收紧到人物中心框 `[590,340,710,690]`）全部可读、无裁剪、相邻方向中位差≤50、反射板强度波动≤12%。
- G 预览：进入后 `PL_SUPPRESS active=1` 且三灯残余≤1；退出恢复镜头与补光。
- 性能：英雄/洞门两处 A/B 帧时 p95 差≤1.5ms、GPU p95 差≤0.8ms（30fps 上限下帧时量化，重点看 GPU）。
- 退出 PIE 后清理与日志：

```powershell
python Tools\ResidentReview\stop_pie.py --expected-pid <PID>
python Tools\PortraitLight\review_portrait_light.py --cleanup-log
python Tools\HeroNext\review_hero_next.py --cleanup-log      # 确认主角既有清理未回归
```

`--cleanup-log` 要求最后一次 `PL_BUILD` 之后存在 `PL_RELEASE`，且本 PIE 中 `ThreeBodyPortraitLight` 无 Error/parse_failed；常驻编辑器进程保持存活。另建议顺带跑 `python Tools\HeroNext\review_hero_next.py --expected-pid <PID>` 与门卫/主线验收确认无回归（PortraitLight 不触碰其逻辑）。

---

## 7. 画质调参、风险与已知边界

1. **参数可调**：若实机 A/B 偏暗/偏亮，只改 `Content/Data/threebody-portrait-light.json` 中对应天象 `local_intensity` / `ambient_sky` / `ambient_bounce`（工具 `build_portrait_light.py` 会校验安全边界；C++ 默认值仅作为 JSON 缺失兜底；若改 JSON 需重进 PIE 重新读取，无需重编译）。若改 C++ 默认需同步 JSON 并通过 verify。
2. **为什么不用全局曝光/环境提亮**：默认渲染关闭 Lumen 与 AutoExposure；全局提亮会洗白地面/雪地/蓝日天空并抬高夜景黑位。PortraitLight 对世界几何贡献为 0，只抬人物暗部。
3. **高光风险**：反射板为 1400/720/1300/850 unitless、1.5m 站位、SourceRadius 38/Soft 76、SpecularScale 0.05；比卫士诊断 3000 近距灯更柔，且不照地面。实机仍须用评审工具确认头发/皮肤高光裁剪分位；如果实机 hair specular 过强，优先降 `local.specular_scale` 到 0.02–0.03 或降该天象 `local_intensity`，不要加后处理曝光。
4. **蓝日缺既有实机基线截图**：当前 `Saved/` 无蓝日画面；本次以真实 `Skies` 数据 + 校准模型覆盖，后续评审工具会采蓝日正面/3/4/侧面 A/B 实机图。
5. **通道 Python 属性名兼容**：`review_portrait_light.py` 对 `FLightingChannels` 位域尝试多种 Python 字段名并做字符串兜底；若实机 `get_editor_property("lighting_channels")` 暴露方式不同导致读取为 None，应据实机 MCP 的实际字段名修正工具（不影响 C++ 通道生效），同时用 A/B 像素差（地面 ROI Δ≈0）交叉验证通道隔离。
6. **营火闪烁与地面 A/B 容差**：B 营火点光有火势脉动，营火场景 A/B 地面差值给 1.5× 容差；非营火场景严格 4/12。若仍因火焰闪烁略微超阈值，应选远离火堆的静态地面/背景 ROI，而不是放宽全局阈值。
7. **G 预览**：预览激活时 PortraitLight 归零，保留 GuardPass01 已验收灯光；因此 G 预览的补光改善来自既有预览灯组，不是本方案的“预览作弊”；正常靠近洞门游玩时 PortraitLight 仍生效并照亮卫士/纣王。
8. **性能**：三盏灯均无阴影、无体积、无 IES、无 RT/GI/反射贡献，且使用通道 1 stencil 分支；只有角色像素执行光照计算。点光半径 650cm 聚类范围小；环境两盏方向光虽为全屏 pass 但通道不匹配的像素早期跳过。仍以实机 `GetFrameTimings` A/B 为准（4GB RX5600 低配预算）。
9. **未覆盖/未声称**：本轮未编译、未运行 PIE、未实测 GPU/显存、未验证 Grooms 在通道 1 下的全部着色细节（引擎路径已核对，需实机截图确认），亦未做 A–H 全流程重跑；这些由后续调度会话按 §6 完成。
