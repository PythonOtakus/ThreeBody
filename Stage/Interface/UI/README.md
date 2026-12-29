# Stage/Interface/UI — 朝歌之路 · 电影化 HUD 与舆图（视觉基准）

分工名：**UI**。当前为第一版可直接集成的实现；按分工约束**未启动 UE、未编译、未安装、未联网**，实机编译与截图由后续集成会话完成。

> 注意：本次工作期间 `Source/ChaogeUE5/ChaogeHUD.*` 已被 Fire 组更新（含 `DrawFirePanel` 等）。本目录 `Baseline/` 保留的是分工开始时的原始文件（哈希见下），未覆盖 `Source/` 或他人目录。后续集成请以本目录 `Overlay/` 为视觉基准，并按第 7 节合并 Fire 的 HUD 增量。

## 1. 交付物

```text
Stage/Interface/UI/
├─ Baseline/Source/ChaogeUE5/ChaogeHUD.h      原始基线（sha256 973e2bba…835064）
├─ Baseline/Source/ChaogeUE5/ChaogeHUD.cpp    原始基线（sha256 5c614390…30d90a）
├─ Overlay/Source/ChaogeUE5/ChaogeHUD.h       可直接替换的改造头文件
├─ Overlay/Source/ChaogeUE5/ChaogeHUD.cpp     可直接替换的改造实现（约 2670 行）
├─ Checks/verify_ui_stage.py                  只读总自检（API / BOM / 字形 / 布局 / 键位）
├─ Checks/audit_ui_metrics.py                 可选：真实字体度量审计（需 Pillow）
├─ Checks/audit_map_overlaps.py               可选：舆图标签/圆标碰撞审计（需 Pillow）
└─ README.md
```

- 仅改动 `ChaogeHUD.h/.cpp`；**不需要**修改 `ChaogeUE5.Build.cs`、`.uproject`、`Config/`、`PlayerController`、`Character` 或 `GameMode`。
- 保持原有模块：`Core / CoreUObject / Engine / InputCore / RHI / ProceduralMeshComponent`。
- 无新增 UMG、材质、贴图或字体资产；全部为 `AHUD` Canvas 程序化绘制。
- 公开接口不变：`AChaogeHUD()`、`DrawHUD()`、`HitTestMap(const FVector2D&, int32&) const`。内部私有辅助可随集成调整。

## 2. 接入步骤

### 2.1 单独接入（当前 Source 还没有 Fire HUD 增量时）

```powershell
$ui = "E:\Projects\ThreeBody\ChaogeUE5\Stage\Interface\UI\Overlay\Source\ChaogeUE5"
$dst = "E:\Projects\ThreeBody\ChaogeUE5\Source\ChaogeUE5"
Copy-Item "$ui\ChaogeHUD.h"  "$dst\ChaogeHUD.h"  -Force
Copy-Item "$ui\ChaogeHUD.cpp" "$dst\ChaogeHUD.cpp" -Force
python ChaogeUE5\Tools\verify_ue_static.py
```

然后由有编译权限的会话正常编译 `ChaogeUE5Editor Win64 Development`。中文源码已带 UTF-8 BOM；若编辑器改写编码，请保持 BOM。

### 2.2 与 Fire 组 HUD 逻辑合并（推荐给后续集成会话）

1. 先合入 Fire 的 GameMode / 新玩法逻辑，再取本目录 `Overlay/ChaogeHUD.*` 作为 HUD 视觉底稿。
2. 对照 Fire 的 `Stage/Gameplay/Fire/Overlay/Source/ChaogeUE5/ChaogeHUD.cpp`（或合并后的 `Source`）与 `Baseline` 的差异，只搬运 Fire 的**功能增量**：`DrawFirePanel`、行囊/状态行新增的打火与火塘回暖文案、交互条火星进度。
3. 按第 7 节把这些增量改写入本实现的 `FUI` 视觉体系；不要回退 `Panel/Bar` 旧黑框，也不要改 `HitTestMap` 的点击几何。
4. 保留本头文件的呈现状态成员（`NormalAlpha / MapAlpha / ToastAge / RegionBannerAge / PromptAlpha / ObserveAlpha / PendulumAlpha / RescueAlpha / ObjectivePulse / JournalPulse / ShownPromptText / RegionHover[8] / WrapCache` 等）。

## 3. 界面层级（普通 HUD 去掉常驻调试面板与大黑框）

| 区域 | 常驻内容 | 情境出现 / 动画 |
|---|---|---|
| 左上 | 朝歌之路小日晷题名、地标圆徽、地名、海拔、已访数 | 进入任意地标时 5 秒揭示卡（大日晷徽、名称、副题、2 行简介、风蚀刻线），淡入淡出后回落为紧凑标题；与同文“抵达 X · 地名”Toast 去重 |
| 正上 | 日晷天象盘：13 刻度（对应 13 座同步巨摆）、星轨双翼、缓慢转动的晷针、天象名与图标 | 飞行时下方出现“飞行观景 · V 落地”；天象变色（暮=金、寒夜=冷青月、大太阳=暖橙、蓝日=青白） |
| 右上 | 当前目标（最多 3 行）+ 最近履迹（最多 2 行） | 目标/日志变化时对应引线与文字脉冲；触发结局后追加三颗小星与“长夜纪事 · 第 137 号文明 · 四十八年” |
| 左下 | 体温日晷刻度盘（270° 弧 + 数值 + 火焰标）、热暴露细标尺（30/65 阈值刻线 + 当前值）、环境语义行、行囊（鱼干 [R]、碎柴 x/3、皮卷 搬运中/未持） | 体温 <25 盘弧与数值呼吸告警；热暴露 >65 危险色；岩影/蒙皮遮头/烈日/寒夜/蓝日/暮各有专用文案与颜色；进度行（同伴同行、双星 x/2、占卜 x/6、解冻 %、入仓 x/10）只在相关地点/阶段出现 |
| 正下 | 无 | **交互**：E 青铜圆徽 + 居中提示 + 金线收束；**观星**：星轨定盘进度条 + 百分比；**巨摆律**（F 区或 105 m 内且非飞行）：相位波形、距中线时间、危险/安全间隙；**失温求援**：最高优先级红金警示与倒计时 |
| 右下 | 常驻 `M 舆图`、`H 隐界` + 5 个页码点 | 5 页键位每 4.8 秒轮播并淡入淡出：移步/奔跑/跳跃/俯身 → 交互/鱼干/视角/缩放 → 天象/飞行/上升/下降 → 舆图/传送/合图 → 隐界/左键点选地标。**全部原操作均保留** |
| 顶部居中偏下 | 无 | Toast 字幕：顶部羽化墨晕 + 金线菱形 + 居中文字，按剩余时间与出现年龄自然淡入淡出；长文最多 3 行自动换行 |

常驻元素只用局部四角羽化墨晕或局部椭圆墨晕保证亮背景可读，不使用带边框的矩形面板；普通 HUD 不显示 `CH0 · UE5`、经纬度、网格/导出技术信息等调试内容。

### 全屏舆图（`M` / `Tab` 打开，`Esc` 关闭）

- 背景：深墨渐变 + 低透明冷青/暖铜晕 + 两段缓慢闪烁的星轨弧。
- 标题栏：`朝歌舆图 / 山河行路录 · 八处地标`；右侧显示天象、浸泡湖解冻百分比、已访数；不再出现 1536×768、3 m 网格、导出脚本等技术字样。
- 图纸：`DrawTexture(MapTexture, Mx, My, Mw, Mh, 0.0f, 0.0f, 1.0f, 1.0f)` 底图 + 暖铜/冷青罩色 + 极淡 12×6 逻辑格 + 四周压暗 + 青铜双线框、角饰、铆点、风蚀刻痕。
- 内容：裂谷（虚线 + 断层副线）、双湖（48 段主轮廓 + 24 段柔光，解冻后变色并标“已解冻”）、13 座巨摆（虚线椭圆阵界 + 13 节点）、路线（金线带暗底、高光与两枚移动星芒；侧径/巡道为冷青/灰青虚线；未启运卷道暗白点线，解锁后金白点线）、四层收分金字塔、8 个可选地标、朝向玩家指针、指北针与 128 m 比例尺、图例。
- 地标：当前=冷青呼吸环 + 金色弧；已访=矿金环；未访=虚线环；悬停=外圈金环 + 上方数字键帽提示。G 的标注特判放在圆标左侧并加短引线，避免压住金字塔；所有标注在 1024×576 下经碰撞审计。
- 右侧 **行路索引**：8 行（圆徽、地名、在此/已访/未访、海拔、数字键帽），悬停与点击均有效；下方 **地点详情** 显示悬停地点（否则当前所在地）的标题、副题、最多 2–4 行简介与 1–2 行最近日志，自动按剩余高度收束；底部保留 `M / Tab / Esc 合图 · 点击圆标或行路索引传送` 与 `数字键 1-8 可直达地标 · 悬停查看地点`。
- 点击几何全部集中在匿名命名空间的 `MakeMapLayout` 与 `RegionAtMouse`：`DrawMap` 与 `HitTestMap` 共用同一组 `SheetX/Y/W/H`、`RowStart`、`RowH`、`MarkerHitR`。**不要只改绘制坐标或只改命中半径**。
- 打开/关闭：普通 HUD 与舆图交叉淡入淡出（`NormalAlpha` / `MapAlpha`，`FInterpTo`）；地图底图在过渡帧用顶点色 Alpha 平滑淡入，完全打开时走 9 参数标准调用。`H` 隐藏 HUD 时归零两套透明度，`H` 恢复后重新淡入。

## 4. 配色、符号与原创性

| 语义 | 色值 | 用途 |
|---|---|---|
| 暖象牙白 | `#EFE5CF` / `#C7BCA4` | 正文、数值、主层级 |
| 矿金 | `#C9A15F` / `#E9CD92` | 标题、主线、已访、边框、键帽 |
| 冷青 | `#8CC9CE` / `#4D959C` / `#6CA29A` | 当前地标、观测、安全间隙、水体、日志、冷状态 |
| 暖橙 | `#E2A75C` | 警示、热暴露 >30、蒙皮遮头、部分热天象 |
| 危险珊瑚 | `#D97058` | 体温 <25、热暴露 >65、巨摆危险、失温求援 |
| 深墨（仅羽化/底图） | `#050D0F` / `#0B181A` | 局部可读性衬底与舆图底，不做常驻不透明面板 |

全部符号（日晷、星轨、火焰、日轮、月牙、鱼、柴束、皮卷、星芒、波纹、地标圆徽、风蚀刻痕）均由 `FDrawLine / DrawRect / DrawText` 原语在 C++ 内程序化生成，无外部图片、无具体游戏资产描摹。**无 Unicode 装饰符号 / emoji**；全部非 ASCII 字符仅为常用汉字与 `· 、 ， 。 ： ； （ ）`，已逐字核对引擎字库 cmap。

## 5. 中文显示与防溢出

- 引擎默认 `MediumFont` 为 `CoreStyle` 10pt Regular（`Roboto-Regular.ttf`），复合字体自动回退 `Engine/Content/Slate/Fonts/DroidSansFallback.ttf`（已在 5.9 引擎源码 `LegacySlateFontInfoCache.cpp` 中确认）。本实现所有文字（含英文数字）统一用 `GEngine->GetMediumFont()`，层级靠 Scale 而非混用不同 `UFont`，避免缺字与度量不一致。
- 本机自检覆盖 **211 个非 ASCII 字符（209 个汉字）**，在 `Roboto-Regular/Medium + DroidSansFallback` 中 100% 有映射；`Roboto.uasset` 也确认引用 `DroidSansFallback`。
- 打包时保留引擎字体：`BaseGame.ini` 已配置 `+EngineExtraStageFiles=(Path="Content/EngineFonts")`；若未来改成裁剪引擎 Slate 字体，需保留以上字体并做一次打包实机确认。
- 全部动态长文（目标、日志、Toast、交互提示、地标揭示简介、索引详情）都按 `GetTextSize` 真实度量换行，并用 `Ellipsize` 兜底；`WrapLines` 结果缓存，文本/宽度/缩放不变时零排版开销。
- 三档分辨率参数：

| 分辨率 | U (`ComputeUiScale`) | 正文像素高（约） | 舆图行高 | 详情区高 | 标题/Toast/目标最坏行数 |
|---|---|---|---|---|---|
| 1024×576 | 0.85 | 目标 12.2px / 提示 12.5px | 33.5px | 102px | 标题 2.0U / Toast 1 行 / 目标 2 行 |
| 1280×720 | 1.00 | 目标 14.4px / 提示 14.7px | 40.0px | 139px | 标题 2.0U / Toast 1 行 / 目标 2 行 |
| 1920×1080 | 1.50 | 目标 21.6px / 提示 22.0px | 60.0px | 208px | 标题 3.0U / Toast 1 行 / 目标 2 行 |

（像素高按 10pt = 13.33px、`Roboto+Droid` 实际字形宽度估算；实际行高由运行时 `GetTextSize` 决定。最坏目标为全部 7 段任务文案逐一测算，均 ≤2 行；Toast 最长 1 行，上限预留 3 行，因此不会溢出局部墨晕。）

## 6. 低配（RX5600 / 32GB）与性能控制

- 不启用 Tick；`DrawHUD` 内用 `FPlatformTime::Seconds()` 求帧间隔（上限 0.1s），状态推进为常数级。
- 无新纹理/材质/UMG；唯一 `UTexture2D` 仍是 96×48 的 `MapTexture`，首次打开地图时创建一次。纹理失败降级从旧版 4608 个 1px 矩形改为 32×16=512 个采样块。
- 普通 HUD 主要绘制量约 300–400 个 Canvas 原语；舆图全开约 1000 个以内：双湖从 384 段降至 144 段（48 主轮廓 + 24 柔光/湖），星轨每弧 22 段，实心圆徽 10 段粗弧 + 十字填充。
- 羽化墨晕为 16–24 个低透明矩形；文字块在亮背景上才加 1 次偏移阴影，暗底舆图标题/页脚不加阴影。
- 换行缓存上限 96 条，超限整表清空；不存在逐帧字符串表/纹理重建。
- 所有动画为透明度、位移（≤11px）和少量线段旋转/相位脉冲，无后处理、无 RenderTarget、无高面数几何。

## 7. Fire 组 HUD 增量合并接入点

Fire 在 `Stage/Gameplay/Fire/Overlay/Source/ChaogeUE5/ChaogeHUD.*` 中只新增了私有 `DrawFirePanel` 和若干读取新 GameMode 字段的绘制（公开接口未变）。后续把 Fire 的 GameMode/玩法合入后，按下表迁移到本实现：

| Fire 视觉/功能 | 建议落点（本实现文件） | 视觉规范 |
|---|---|---|
| B 枯树火塘面板（距 B 火场 65 m 内或 `GetFireWarmthBreakdown().bNearB` 且非飞行） | 在 `DrawHUD` 或 `DrawNormalHud` 管理 `FirePanelAlpha`（`FInterpTo`，目标条件同上）；新增 `DrawFireRite(FUI&, GM, float TopY, float Alpha)`，位置在 `DrawRegionIdentity` 之下（`x=26U`, `TopY = 揭示卡底部 + 10U`，或紧凑标题底部 + 10U；宽度 `min(340U, SW*0.33f)`） | 不用 `DrawPanel/DrawBar`；用 `CornerScrim`/`SoftBand` 局部墨晕 + 三枚火星菱形进度 + 金/青细线 + 1 条细进度轨（`GetFireSpark01()` 火星、`1-GetFireStrikeLock01()` 锁、`GetFireIgniteBlend01()` 点燃）。颜色：火星 `ColWarn` 混 `ColDanger`、点燃 `ColGoldBright`、完成 `ColCyan`。显示 `GetFireStrikeCount()/GetFireStrikesNeeded()`、状态、主提示、背火/蹲下/背风建议，所有长句用 `Ui.WrapLines(..., MaxLines)` 限高 |
| 行囊新增 `打火 x/3` | `DrawVitals` 行囊行 `DrawSupply` 增加第 4 项（图标可用两枚交叠火星/火镰菱形），放在“碎柴”之后、“皮卷”之前；`SupplyW` 总宽已做 `ColW/TotalW` 自动收缩，沿用即可 | 使用 `GetFireStrikeCount()` 与 `GetFireStrikesNeeded()`（或 `FFirePlayState::RequiredWood`） |
| 靠近已点燃 B 火塘的“火塘回暖 +x.x/s · 背火/蹲下/背风”状态行 | `DrawVitals` 环境语义行 `State` 的优先级放在 `RescueRemaining` 之后、`Heat>65` 之前：若 `GetFireWarmthBreakdown().bNearB && IsFireLit() && GetFireWarmthRate()>0.05f`，显示 `GetFireWarmthRate()` 与 `bBackToFire`；可沿用 Fire 匿名命名空间中的速率/档位描述函数，但颜色映射到 `ColWarn`（仅胸口）/`ColCyan`（良好）/`ColGood` | 建议行宽 `ColW` 用 `Ui.FitScale` 避免 576p 溢出；不要重排体温盘和热暴露标尺 |
| 交互条火星/锁/点燃态 | `DrawPromptAndObserve`：`GM->IsFireSparking()` 时在提示下划线位置再加 1 条细进度条（宽度同 `Observe` 条 `BarW`，高 `2.4U`，`GetFireSpark01()` 填充，火星色 `ColWarn→ColDanger` 混色）；`GM->IsFireStriking()` 时 E 圆徽外弧变暖金并按 `Ui.Time*5` 脉冲。提示文案本身由 GameMode 的 `GetInteractPrompt()` 给出，无需改 | 复用 `SoftBand`、`BottomUsed` 堆叠和 `Phase` 逻辑；观星进度与火星进度互斥，不会同帧出现 |
| 目标 / Toast / 日志打火文案 | 不需要改 HUD：`DrawObjective`、`DrawHUD` 的 Toast 状态机、地图详情日志已自动读取 `GetObjectiveText()/GetToastText()/GetJournalLine()` | 保持自动更新与原有淡入淡出 |

地图部分 Fire 未改，不需要合并。合并后按第 8 节重新跑静态校验，并实机确认 B 火场打火/背风/点燃和所有旧操作都正常。

## 8. 自检与实机核验要点

### 已执行的只读自检（不编译、不启动 UE）

```powershell
python ChaogeUE5\Stage\Interface\UI\Checks\verify_ui_stage.py      # 169 项通过，0 失败
python ChaogeUE5\Stage\Interface\UI\Checks\audit_ui_metrics.py     # 186 项通过，0 失败（需 Pillow）
python ChaogeUE5\Stage\Interface\UI\Checks\audit_map_overlaps.py   # 135 项通过，0 失败（需 Pillow）
```

- `verify_ui_stage.py`：Baseline 哈希、UTF-8 BOM、`generated.h` 顺序、方法定义、禁止项/外部依赖、静态校验所需 API（含 9 参数 `DrawTexture` 与 `GetMousePosition(float&, float&)`）、30 个 GameMode 状态 getter、全部 30+ 项键位/语义文案、211 个非 ASCII 字符 cmap 覆盖、三档分辨率布局不变量。
- `audit_ui_metrics.py`：按 10pt 字体实际宽度逐段换行，核对 1024×576 / 720p / 1080p 下索引 8 行名称与状态列不挤压、详情标题/标签不重叠、描述完整放入详情区、至少保留 1 行日志、页脚不互压、目标 ≤2 行、行囊/Toast 宽度。
- `audit_map_overlaps.py`：核对 17 个标签（8 地标 + F 副标 + 裂谷 + 双湖 + 状态 + 金字塔 + 指北 + 比例尺）互不重叠、不越图面、不压非自身圆标，8 个圆标互不重叠（三档分辨率 135 项）。

### 集成会话的实机核验清单

1. **编译**：UE 5.9 Development 编译零错误；`ChaogeUE5.h/.cpp`、Build.cs、uproject 未要求改动。
2. **中文与分辨率**：1024×576、1280×720、1920×1080 窗口各截一张普通 HUD 与一张舆图；检查无方框/缺字、无文本溢出/互相遮挡、1024×576 下正文与键位仍清晰。建议同时用 `stat unit` 或引擎帧分析记录 RX5600 端到端帧时。
3. **普通 HUD 状态**：
   - 出生淡入；进入任意 A–H 时 5 秒揭示卡出现→回落为紧凑标题，且无重复抵达 Toast；其他 Toast 正常显示并淡出。
   - 目标推进（B 火/换影/双星/巨摆/占卜/干仓/结局）触发右上脉冲与三颗星结局行；日志更新脉冲。
   - 寒夜体温下降 <25 呼吸告警；靠近火源回暖；`R` 鱼干归零变灰；热暴露 >30/>65 变色；烈日岩影、蒙皮遮头、求援 6 秒倒计时均出现且优先级正确。
   - 靠近 F 时巨摆律波形出现，摆球过中线时由冷青安全态变珊瑚危险态；离开 F 或飞行时淡出。
   - 靠近可交互物：E 徽 + 提示；E 双星台地观测时显示观星进度与百分比；结束后淡出。
   - 右下 5 页键位轮播 24 秒内可看完所有操作；`H` 隐藏/恢复 HUD 正常。
4. **舆图与输入**：
   - `M` / `Tab` 打开（普通 HUD 淡出、舆图淡入），`Esc` 合图（舆图淡出、普通 HUD 淡入）；`H` 隐藏 HUD 时会自动关闭地图且不锁移动。
   - 鼠标移到 8 个圆标与 8 行索引：对应高亮、数字键帽提示、地点详情切到悬停地点；移开后回到当前所在地。
   - 逐一用鼠标点击 8 个圆标与 8 行索引中心/边缘，均能传送到正确 `0–7` 地标并合图；`1–8` 快捷键仍有效；`HitTestMap` 命中区域与高亮范围一致。
   - 玩家指针位置/朝向随角色与镜头 yaw 变化；浸泡湖解冻后水色、文字与图例（运卷道已启/未启）同步变化；十捆皮卷入仓后运卷道点线变亮。
   - 悬停/点击测试请覆盖 1024×576：G 标注（金字塔左下方）、F 副标、H 与浸泡湖标签不互相压盖。
5. **Fire 合并后回归**：在 B 火场 65 m 内出现火塘面板，打火三阶段（火星→输入锁→点燃）进度、提示条、Toast/日志、行囊“打火 x/3”、火塘回暖状态行均正确；65 m 外或飞行时淡出；A、C–H 及地图点击/1–8/E/R/T/V/M/Tab/H/Esc 全部保持原行为。
6. **打包**：打一次 Windows 包确认 `DroidSansFallback.ttf` 与 `EngineFonts` 被 cook/stage；若精简引擎字体，保留 `Engine/Content/Slate/Fonts/Roboto-Regular.ttf`、`DroidSansFallback.ttf`、`Roboto-Medium.ttf` 及 `Engine/Content/EngineFonts/Roboto.uasset`。

## 9. 已知边界

- 本阶段按分工未编译/启动 UE，因此“零编译错误、实际截图、真实帧耗时”尚待集成会话证实；所有静态/离线检查结果仅代表结构与测量层通过。
- 中文回退依赖引擎默认复合字体（Roboto + DroidSansFallback）。本工程默认 `BaseEngine.ini` 与引擎内容包含该回退，未新增项目字体文件；若后续项目在 `DefaultEngine.ini` 覆盖字体，请保持等价 CJK 回退。
- 地图底图仍是 96×48 导出色块纹理，不是高分辨率手绘图；细部信息由湖岸轮廓、路线折线、地标与注记叠加表达，以保证 RX5600 与打包体积友好。
- 所有动画只由 HUD 呈现状态驱动，不读写玩法状态，不改变 `GameMode` 的计时、相位或输入语义；暂停/地图切换期间玩法计时仍由 GameMode 决定。
