# Stage/Interface/HUDNext — 朝歌之路 · 第三人称冒险 HUD 细节重制

分工名：**HUDNext**。本目录是独立暂存交付：**只在 `Stage/Interface/HUDNext/` 写入**，不修改现用 `Source/`、`Config/`、`Content/`、`Tools/`、`Script/`、`Web/` 或 `.uproject`；未启动/操作 UE、未编译、未 Live Coding、未截图、未联网、未提交 git。真实 UE 合并、编译/热更、PIE 画面与性能由后续集成会话完成（见第 6 节验收清单）。

- 对照策划案：`Web/docs/朝歌之路-箱庭式动作冒险策划案.md`（第 7–8 章 A–H 流程、危机公平、情境显示、中文排版与低干扰要求）。
- 对照实机画面：`Saved/ResidentReview/guard_pass01_20261222_025444/screenshots/00_A_default_deferred.png`、`interaction_20261222_025709/*`（含抵达揭示、木箱近景、火塘未燃/已燃、同伴同行、HUD 元素遮挡与文字密度）。
- 改动文件**只有 2 个**：`Source/ThreeBody/ThreeBodyHUD.cpp`、`Source/ThreeBody/ThreeBodyHUDLook.inl`（Overlay 与工程同结构）。**不改 `ThreeBodyHUD.h`**，不新增任何 UI 资源/uasset/字体/图集/模块/配置。

---

## 1. 交付物与哈希

```text
Stage/Interface/HUDNext/
├─ README.md
├─ Baseline/Source/ThreeBody/ThreeBodyHUD.h       只读基线（未改动，适用条件校验用）
├─ Baseline/Source/ThreeBody/ThreeBodyHUD.cpp     改前基线副本
├─ Baseline/Source/ThreeBody/ThreeBodyHUDLook.inl 改前基线副本
├─ Overlay/Source/ThreeBody/ThreeBodyHUD.cpp      可直接替换的改造文件
├─ Overlay/Source/ThreeBody/ThreeBodyHUDLook.inl  可直接替换的改造文件
├─ Patches/ThreeBodyHUD_HUDNext.patch             基于基线的统一补丁（仅上述 2 文件）
├─ Scripts/
│  ├─ check_hud_next.py                           可复现离线总校验（含沙箱安装器自测）
│  ├─ hud_layout_model.py                         离线版面模型/字体度量/示意渲染（仅供校验）
│  ├─ install_hud_next.py                         安全增量安装/回滚工具（默认干跑）
│  └─ make_manifest.py                            重新生成 Docs/manifest.json
├─ Docs/
│  ├─ manifest.json                               基线/Overlay/补丁哈希、适用条件、文件清单
│  ├─ check_report.json                           最近一次离线校验完整报告
│  └─ preview/*.png                               离线版面示意（**非 UE 实机截图**）
```

| 文件 | 基线 SHA-256（改前） | 基线字节 | Overlay SHA-256（改后） | Overlay 字节 |
|---|---|---:|---|---:|
| `Source/ThreeBody/ThreeBodyHUD.cpp` | `20bb174c42886d16a368b8637c54e52c60d989968495deed6797e4563abce1cc` | 55,037 | `c66fb794393cb70c5921850531efa06505d940a6f5504b089787a52ada360605` | 56,722 |
| `Source/ThreeBody/ThreeBodyHUDLook.inl` | `9c495d9c92d866dad2f6ddb3c10b0f12bcb67f9087eaaa9346fc2c182efa6b23` | 85,707 | `6a82f098ae1aabe91511be6843b9563108b2b29d42019b87fa7c611b0874e9cb` | 118,501 |
| `Source/ThreeBody/ThreeBodyHUD.h` | `9e6962540a5e0221e1cd849b01ae2c4f50bc63cd90d2da907dfaa5aa9b191f70` | 2,415 | **不变（不交付 Overlay）** | 2,415 |

- 补丁：`Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch`，2 文件，+1,386 / −565 行，保留首行 UTF-8 BOM 字符上下文，LF。
- 精确字节/补丁哈希以 `Docs/manifest.json` 为准（本文档定稿后重新生成）。

### 适用条件（合并前必须满足）

1. 现用 `Source/ThreeBody/ThreeBodyHUD.h` 的 SHA-256 **等于上表基线**（本阶段禁止头文件布局/反射改动）。
2. 现用 `Source/ThreeBody/ThreeBodyHUD.cpp`、`ThreeBodyHUDLook.inl` 的 SHA-256 **均等于上表基线**。
3. 若已被并行会话修改：**不要整文件覆盖**；先 `git apply --check Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch`，能过则用补丁；不能过则按补丁 hunk 人工三方合并，或由调度方重新生成 Overlay 后重跑本目录校验。`install_hud_next.py` 默认在哈希不等于基线时拒绝写入（退出码 2）。

---

## 2. 合并 / 安装 / 回滚

### 方式 A：统一补丁（推荐给调度合并）

```powershell
cd E:\Projects\ThreeBody
git apply --check Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch
git apply       Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch
# 回滚：
git apply --reverse Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch
```

### 方式 B：增量安装器（默认干跑，核对哈希 + 自动备份 + 原子替换）

```powershell
cd E:\Projects\ThreeBody
python Stage/Interface/HUDNext/Scripts/install_hud_next.py            # 干跑：只读校验，打印 READY/已安装/冲突
python Stage/Interface/HUDNext/Scripts/install_hud_next.py --apply    # 备份现用两文件到 Stage/Interface/HUDNext/Backups/<时间>/ 后原子覆盖
python Stage/Interface/HUDNext/Scripts/install_hud_next.py --revert Stage/Interface/HUDNext/Backups/<时间>
```

- 只复制 2 个目标文件；**拒绝修改 `ThreeBodyHUD.h`**；不动 `Config/Content/Tools/Build.cs/uproject`。
- 冲突（现用文件 ≠ 基线/Overlay）默认阻止；确需覆盖用 `--force`（仍先备份、仍校验头文件）；沙箱已覆盖安装→重复安装→回滚→冲突拒绝→`--force`→头文件改动拦截。
- 不会启动 UE、不会编译、不会提交/清理 git。

### 合并后由集成会话执行（本阶段未执行）

1. 在同一常驻 UE 5.9 编辑器保存两文件，按现有流程正常编译 / Live Coding；确认零错误。
2. 本改动**没动头文件/反射/静态数据**：新增自由函数全部在 `ThreeBodyHUD.cpp` 匿名命名空间内的 `ThreeBodyHUDLook.inl` 或 cpp 匿名命名空间；`FUiAssets`/`EUiShape`/`FUI` 数据布局未变；无新增 `static` 存储、无新增 UObject 长期指针（仍只有既有 `MapTexture` 与既有的字体/形状贴图缓存 `AddToRoot`）；无新反射类，满足同编辑器安全 Live Coding 条件。
3. 重新进入 PIE，按第 6 节逐项截图/操作/计时验收。

---

## 3. 设计落实：保留什么、重做了什么

### 3.1 保留的既有优秀部分

- **游戏逻辑零改动**：`DrawHUD` 只读取既有 GameMode/Character/Controller getter；`ThreeBodyHUD.h` 成员、`HitTestMap`、舆图 `MakeMapLayout/MapToSheet/RegionAtMouse` 几何、`ComputeMapLayout/MapPoint` 逐字未改（校验脚本比对通过）。
- **键位与调试开关全部保留**：`WASD`、`Shift`、`空格`、`C`、`E`、`R`、`鼠标`视角、`滚轮`缩放、`T` 天象、`V` 飞行、`M/Tab` 舆图、`1–8` 地标传送、`左键`点选、`H` 隐界、`Esc` 合图；舆图页脚完整键位表、地标行路索引与点击命中不变；`H` 隐藏 HUD 仍提前返回并关闭地图输入模式。
- **既有母题与图标**：顶部 13 刻度日晷/晷针/星轨、火焰/太阳/鱼/柴/皮卷/星芒/月牙等细线图标、抵达大圆徽、青铜金线菱形与风蚀刻线、舆图整屏结构。
- **字体与图集复用**：沿用既有运行时 `UFont`（`msyh.ttc` / `msyhbd.ttc`，缺失回退等线/黑体/宋体→引擎字体）与既有的 3 张 64×64 形状贴图（SoftBox/Glow/Disc）；**0 新增资源**。所有文字/换行/收缩仍走引擎 `GetTextSize`/`K2_DrawText` 与 `WrapLines/FitScale`。
- **文案语义**：所有旧状态/教程/键位/结局/舆图链条保留；仅把重复的“（E）”改为行内键帽、把过长单行拆为标题+动作+大倒计时等更易读层级（见 `manifest` 与校验 D 节）。

### 3.2 针对实机截图问题的重做

| 旧画面问题（ResidentReview 截图） | HUDNext 处理 |
|---|---|
| 左/右/下多块深色圆角板同时压屏，雪地/木箱近景显闷 | `DrawHudScrim`：外圈椭圆墨晕 + 九宫格羽化底，底板不透明度由 ~0.50–0.62 降到 0.42（字幕 0.34、行记 0.26），局部可读而不形成厚重面板；常驻左/右/下限宽，中心大面积留空 |
| 抵达揭示卡下方紧贴火塘面板，两卡叠成高墙 | 左上列统一同宽（`HudLeftColumnW`，304–392×U），揭示卡与火塘面板留 8–10U 呼吸间距；揭示卡分层错峰入场、4.5s 后回落紧凑块 |
| 交互提示重复“（E）”，且飞行/观察提示也挂着误导性的 E 圆徽 | `BuildPromptRuns` 自动剥离尾部“（E）/(E)”并排成行内键帽；句中独立 `E/C/V/R/M/T/H` 逐个变键帽（如“王宫矮门 · 按 `C` 俯身，再按 `E` 进入”→双键帽；“按 `V` 返回”不再出现 E）；无按键的说明/等待提示用冷青空心菱形，不误导 |
| Toast 固定在画面中上 y=196U，木箱近景时压住箱盖/主体，且换句硬切 | 字幕移到正下方、交互提示之上的电影字幕位；宽度限制在左下生命面板与右下键位间的**安全区**（过长自动均衡换行/轻微缩字号），不压人物躯干与两侧信息；新句替换时上一条淡出上飘 + 新句滑入（`ToastAge<0`，0.18s），带金色菱形/收束线 |
| 火塘面板 5 行密集文字、背火/蹲下/背风“是/否”纯文本串 | 四行层级：标题+状态 / 3 进度格+打火计数+主状态 / 状态胶囊（背火·蹲下·背风：实心绿点+“是” vs 空环+“否”，胶囊高亮）+风向 / 下一档提速提示或拾柴提示；火星/输入锁/点燃仍保留底部细进度条；全部旧语义保留 |
| 缺少不打开舆图就能看出的行进方向 | 日晷下方新增**行路针**：98U 半宽的细刻度轨 + 滑动金针/越界折角箭头（按相机 yaw 与下一处未访地标方位差映射到 ±72°）+“下一处 · A 名 距离 m”；八处已访改显“八处已访 · 自由探索”；舆图对应地标加双段缓转金弧、详情标签显示“下一处” |
| 对话/日志只存在于 M 舆图，短 Toast 消失后无上下文 | 左下生命面板上方新增**行记**：常驻最新一条历史/对白（最多 2 行，冷青菱形+金线，与舆图日志同符号）；新条目到达时旧句作短暂上方回声上飘淡出、新句滑入；失温求援时自动淡出让出危机焦点 |
| 危机状态只有摘要文字/细条，缺氛围与倒计时层级 | 失温求援重做：火焰呼吸圆徽 + 大标题 + 行内 `R` 键帽行动句 + 1.74U 大倒计时数字（秒）+ 6 秒刻度倒计时条；巨摆波形按危险度分段着色（安全冷青/临界金/危险珊瑚）+ 危险脉冲顶线 + 发光相位指针；低体温/高热/求援新增**低透明四角/底缘暗涌**（最大约 0.20 Alpha，不铺满屏）；体温 25 阈值刻线、热暴露 30/65/100 刻度与高热光点保留并加脉冲；状态行前缀呼吸状态点 |
| 当前目标纯文本，进度只能逐字读 | 目标卡宽字距“当前目标”+地点标签+行动句；自动解析文案里的 `（n/m）`/`（0/3，E）` 显示 m 格短进度条（n 格金亮，其余暗槽）；更新时左缘金条短促扫入 + 顶线微亮 |
| 分辨率/比例适配无离线证据 | 版面全部由 `ComputeUiScale`/`Ui.LineHeight`/实测宽度驱动；离线在 1024×576、1280×720、1280×772、1366×768、1600×900、1920×1080、2560×1080 共 7 档 × 12 类状态做矩形不重叠/越界/溢字审计 |

### 3.3 各区域职责与动画（普通 HUD）

| 区域 | 常驻内容 | 情境与动画 |
|---|---|---|
| 左上 | 竖金线 + 圆徽 + 地名 + “已访 x/8 · 海拔 +xm · 同伴同行” | 进入/重访地标 5s 揭示卡（眉题/大圆徽/地名/副题/最多 2 行描述/元信息，逐层错峰淡入 + 水平滑入）；淡出 Crossfade 回落紧凑块；B 区下方顺延火塘面板 |
| 正上 | 日晷 13 刻度/晷针/星轨 + 天象胶囊 + 短色线 + 行路针 | 晷针按历法缓慢转动；天象换色；飞行时插入“飞行观景 · 按 `[V]` 落地”；行路针角度/距离实时更新；全访后显示自由探索 |
| 右上 | 宽字距“当前目标”+ 地点标签 + 行动句 + 进度格 | 目标变化：左缘光条扫入、标签提亮、描边/进度格微脉冲；结局追加三枚星芒与“长夜纪事 · 第 137 号文明 · 四十八年” |
| 左下 | 体温 270° 刻度盘 + 热暴露标尺 + 情境语义行 + 行囊（鱼干/`R`、碎柴、皮卷） | 体温 <25 盘后呼吸光/数字变色；热暴露 >65 头部发光；失温/高热状态点脉冲；行囊耗尽/负重/未持颜色与字重区分 |
| 左下之上 | 行记（最新历史/对白，最多 2 行） | `JournalPulse` 驱动新旧交替：新句滑入、旧句回声淡出上飘；求援时淡出 |
| 正下 | 无 | 自下而上堆叠：**交互提示**（行内键帽 + 火星进度）、**观星进度**（占星百分比 + 四等分刻度条 + 星芒滑块，观星时隐藏重复提示行）、**电影字幕**（安全区均衡换行/交叉过渡）、**巨摆律**（分段波形+距中线+状态）、**失温求援**（倒计时+时间条）；出现均带上滑/淡入 |
| 右下 | `M 舆图` + 次要 `H 隐界` | 常驻低干扰；完整键位表仍在舆图页脚 |

### 3.4 舆图（`M` / `Tab`）轻量精修

- 标题“朝歌舆图”改宽字距渲染；其余结构、图面湖泊/裂谷/13 摆/路线/金字塔/旅人/比例尺/图例/行路索引/详情/页脚键位保持。
- 下一处未访地标：圆标外加两段缓转金弧（与行路针呼应）；右侧详情在未悬停时标签显示“下一处”（悬停仍“点击传送”、当前“身在此处”）。
- **命中几何零变化**：`MakeMapLayout`、`MapToSheet`、`RegionAtMouse`、`HitTestMap`、`ComputeMapLayout`、`MapPoint` 以及地图其余未改函数由校验脚本逐字比对基线一致。

---

## 4. 资源、Live Coding 安全与性能

- **新资源 = 0**：没有新增 `.uasset/.ttf/.png/mat/UMG/Config`；`EUiShape` 仍为 `SoftBox/Glow/Disc` 3 张 64×64 贴图（`Shape[3]` 不变）；`MapTexture` 仍为 96×48；`FUiAssets` 结构、`AddToRoot`、`CreateTransient`、`LoadObject`、字体加载逻辑与 `#include` 列表与基线一致。**显存增量 0**（4GB 显存约束无新增负担）。
- **Live Coding 边界**：
  - `ThreeBodyHUD.h` 字节不变；无 `UCLASS/USTRUCT/UENUM/UPROPERTY/UFUNCTION/GENERATED_BODY`。
  - 无新增 `static` 变量/全局静态析构；新增 `constexpr float`（内部链接、平凡类型）与局部结构体 `FRichRun`（栈上）不产生静态析构。
  - 跨 PIE 安全：未新增任何缓存的 UObject 指针；只复用既有 `AThreeBodyHUD` 成员做呈现动画（`ToastAge`、`LastToastText`、`JournalPulse` 等），不持有 Pawn/Actor/World 指针。
  - 所有新辅助函数在 `ThreeBodyHUD.cpp` 的匿名命名空间内（`ThreeBodyHUDLook.inl` 仍被包含在 `namespace { ... }` 内）；`FUI` 仅新增成员函数（`MeasureTracked/DrawTracked`），未新增数据字段。
- **逐帧开销（估算，非实测）**：
  - 未启用 `Tick`；每帧只增少量线段/文字原语：行路针约 25–35 条线/菱形；危机边缘氛围 5 个 `Glow` 贴图块且仅低体温/高热/求援时绘制；两个宽字距标题共约 10 次逐字 `K2_DrawText`；字幕交叉过渡仅持续 0.18s、最多同时 2 组文字；行记最多 2+1 行；观星/巨摆/求援仅在对应状态出现，且总高度受控动态堆叠。
  - 文字度量仍按需调用 `GetTextSize`，`WrapCache` 仍≤96 条清空；新增的 `FString/TArray` 均为栈上局部小对象，无每帧场景/纹理/材质查询；无 RenderTarget、无后处理、无批量 `LoadObject`。
  - 既有 UObject 缓存、日志与失败回退路径不变（字体仍回退引擎默认，布局全部自适应）。

---

## 5. 已执行的离线验证（可复现）

```powershell
cd E:\Projects\ThreeBody
python Stage/Interface/HUDNext/Scripts/make_manifest.py
python Stage/Interface/HUDNext/Scripts/install_hud_next.py      # 干跑，应输出 READY
git apply --check Stage/Interface/HUDNext/Patches/ThreeBodyHUD_HUDNext.patch
python Stage/Interface/HUDNext/Scripts/check_hud_next.py --preview Stage/Interface/HUDNext/Docs/preview --report Stage/Interface/HUDNext/Docs/check_report.json
```

最近一次结果（详见 `Docs/check_report.json`）：

- **离线总校验：PASS = 1497，FAIL = 0，WARN = 0，SKIP = 0**（含 5 张离线版面示意生成；约 22 s）。
  - `A-deliverables` 22：基线/头文件哈希、BOM/UTF-8/LF/括号平衡、Overlay 仅 2 文件、manifest 一致、补丁与 baseline→overlay 逐字一致、现用工程 `git apply --check` 通过。
  - `B-live-coding` 29：无反射宏/新框架/对象指针/new/delete；include 不变；`static` 声明集合与基线完全一致；`FUiAssets/EUiShape` 未变、`FUI` 字段仍在；`AddToRoot/CreateTransient/LoadObject/GetDllExport` 次数不变；匿名命名空间包含关系正确。
  - `C-api-contract` 94：`GM->` 调用全部是 `ThreeBodyGameMode.h` 既有只读 getter（不含 `Interact/SetSky/SetToast/...`）；`Hero->`/`PC->` 调用全部为既有只读接口；14 个舆图命中/几何/绘制函数与基线逐字一致。
  - `D-semantics` 91：原有键位文本、火塘/巨摆/观星/求援/目标/结局/行囊/舆图语义全部保留或拆分为等价分段；无玩法写入调用。
  - `E-glyphs` 7：Overlay 共 **739 个非 ASCII 字符（719 个汉字）**，微软雅黑常规/粗体 cmap 全覆盖；UE 5.9 `DroidSansFallback.ttf` 覆盖全部 CJK 与标点、`Roboto-Regular/Medium` 覆盖 ASCII、`EngineFonts/Roboto.uasset` 仍含 `DroidSansFallback` 引用。
  - `F-text-logic` 140：45 条真实交互提示分词断言（E/C/V/R 键帽与无重复括号）、20 条真实目标进度解析、C++ 源锚点、字幕状态机镜像模拟（首显/计时/新句负年龄过渡/过渡不重置/完成无缝接续/同文重播/到期清空）、长字幕均衡换行/≤3 行。
  - `G-layout` 1101：7 档分辨率 × 12 类极端状态 + 8 个地标揭示卡 + 45 条提示 + 20 条目标 + 9 条最长字幕 + 11 条最长行记 + 6 种火塘状态：**0 重叠、0 越界、0 文本溢出/截断**，行路针/提示最小缩放不低于下限。
  - `H-preview` 3：5 张离线示意图写入 `Docs/preview/`（图底明确标注 `OFFLINE LAYOUT PREVIEW (NOT A UE SCREENSHOT)`）。
  - `I-installer-sandbox` 10：临时目录副本内验证干跑 READY → apply 哈希等于 Overlay → 重复 apply 幂等 → revert 恢复基线 → 冲突时干跑/apply 退出码 2 且不改文件 → `--force` 可装并自动备份 → 头文件被改时 `--force` 也被拦截。
- **离线度量的边界**：`hud_layout_model.py` 用 Pillow + `msyh.ttc/msyhbd.ttc`，字号 14.0×Scale、行高保守取 17.6×Scale（UE 5.9 运行时 FreeType 行高约 1.32em，实机截图反推约 17.2×Scale；字号宽度略放宽约 4% 作安全余量）。真实 UE 仍以 `GetTextSize/FitScale/WrapLines` 实时测量为准；若合并后修改版式常量/文案，请重新跑校验并更新模型。

**本阶段明确未做（不得视为已验收）**：未编译 C++ 工程、未在常驻 UE 执行 Live Coding、未启动/操作 PIE、未截取真实 UE 画面、未测真实帧时间/显存。`Docs/preview/*.png` 是用同一版面公式渲染的离线示意，不是实机截图。

---

## 6. 集成会话实机验收清单（待执行）

1. **编译/热更**：常驻 UE 5.9 编辑器内保存两文件并编译或 Live Coding，零错误；确认 `ThreeBodyHUD.h` 未被改动。
2. **默认画面（A 点，1280×720 / 1280×772 / 1024×576 / 1920×1080 各一张）**：左上紧凑地点、正上日晷+行路针、右上当前目标、左下温标/热暴露/行囊与行记、右下 `M 舆图 · H 隐界`、底部交互提示/字幕不重叠、不挡角色躯干与远处地标；中文字形无豆腐块/溢出/截断。
3. **B 枯树火场**：
   - 抵达揭示卡约 5s（分层入场、淡出无跳变）与下方火塘面板不重叠；离开火场 65m 外/飞行时火塘面板消失。
   - 未燃（碎柴不足/可打火）、火星进度（`FireSpark01`）、输入锁、第 3 次点燃过渡、已燃后三种目标（背火/蹲下/背风）胶囊从“否”到“是”实时切换，底部提示与下一档建议正确；“碎柴不足 / 前两次只溅火星…” 等教程语义仍在。
   - 拾柴/打火时 Toast 连续替换：新句淡入、旧句上飘淡出无闪烁；行记更新时旧句回声短暂停留。
4. **交互键帽**：靠近各交互物检查提示：木箱/火塘/拾柴/周文王（仅 `E` 键帽）、王宫矮门（`C` 与 `E` 双键帽）、飞行中（`V` 键帽、不再有 E）、观察中（观星卡 + 行内说明，无重复提示行）、失温求援（`R` 键帽）。所有原按键 `E/R/C/V/T/M/Tab/H/Esc/1–8/鼠标滚轮/左键点击舆图` 行为不变。
5. **探索导航**：站在 A/B/C/E/F 及区外各检查行路针方向与距离是否与实际下一处未访地标方位一致（转动镜头时指针在 ±72° 轨道滑动、背后目标端点亮折角箭头）；打开 `M` 舆图确认下一处圆标双金弧与详情“下一处”；八处全访后显示“八处已访 · 自由探索”；`H` 隐界正常。
6. **危机提示**：低体温（<25 呼吸盘/数字、四角暗涌、状态点）、高热（>65 红色状态点/热条头部发光/暖色四角暗涌、>30 变色）、失温求援（大倒计时+时间条+红金顶线+四角暗涌，救援期间行记淡出，提示/字幕/巨摆按自下而上堆叠不重叠）、巨摆（安全/危险波形分段、距中线、脉冲金/珊瑚顶线、指针；离开 F 或飞行淡出）、观星进度（0–100% 星芒滑块、四段刻度、结束淡出并恢复交互提示）。
7. **状态变化与收尾**：目标更新脉冲与 `（n/m）` 进度格同步（B 0–3、E 0–2、G 0–6、H 0–10）；行囊耗尽/负重/未持与体温/热暴露阈值颜色；结局“三颗星 + 长夜纪事…”仍显示；观星/火塘/巨摆/求援/字幕/提示同时出现的极端画面无重叠。
8. **真实观感与性能**：在常驻编辑器 Selected Viewport PIE 对照 `Saved/ResidentReview` 旧图截取同机位对照图（A 默认、木箱近景、B 火场烟火/已燃）；记录帧时（P50/P95/P99、最长帧）与显存相对基线无回退（本改动理论显存增量 0）。若某处文字在真实字体度量下偏紧/偏松，优先微调 `ThreeBodyHUDLook.inl` 的 `HudSideMargin/HudTopMargin/HudBottomMargin`、左右列宽或面板内部间距，并同步 `hud_layout_model.py` 后重跑校验。
9. **舆图输入回归**：`M/Tab` 开合淡入淡出、8 圆标/8 行索引悬停与点击命中（`HitTestMap`）、`1–8` 传送、`Esc` 合图、`H` 隐藏时自动关图且不锁移动；详情“下一处/点击传送/身在此处/已访/未访”。

---

## 7. 已知边界与维护提示

- 本阶段只在暂存目录落盘；所有“通过”均为离线检查结果，不代表 UE 编译/渲染/性能已通过。
- 字体依赖现有机制：若目标机缺微软雅黑文件或 SlateCore 导出符号不可用，会按既有回退链退化到等线/黑体/宋体/引擎 `DroidSansFallback`；版面用 `GetTextSize/FitScale/WrapLines` 自适应，但字形观感会与离线示意图不同，需实机复核字距/行高。
- 字幕状态机复用既有字段 `ToastAge` 的符号语义（`<0` 为交叉过渡阶段，`-ToastAge` 为已过渡秒数；`LastToastText` 在过渡期间保留上一条）；`DrawHUD` 与 `DrawToast` 必须成对维护，勿被并行修改拆散。
- 普通 HUD 正交堆叠依赖 `DrawVitals` 返回顶边、`DrawPromptAndObserve/DrawToast/DrawPendulum/DrawRescue` 返回堆叠顶边；若后续调换调用顺序或改返回约定，请同步更新 `hud_layout_model.py` 并重跑 `check_hud_next.py`。
- 行路针按 UE 现有地图坐标约定（`Hero Loc.X*0.01 → 地图 X`、`Hero Loc.Y*0.01 → 地图 Z`，相机 `ControlRotation.Yaw`）计算；若未来角色/镜头朝向约定改变，需复核指针左右方向。
- 舆图本体的命中布局、湖泊/路线/地标/图例等几何逻辑未动；只新增“下一处”弧环/详情标签与标题宽字距渲染。
- `check_hud_next.py` 的版面审计依赖 Pillow + 系统微软雅黑；无 Pillow 时该节会明确 SKIP 而非伪通过。引擎字体检查需要 UE5.9 目录（默认识别 `E:\DevTools\UE_5.9` 或 `--ue-root`）。
- 预览图只表达版式/层级/安全区，不表达真实场景光影与 UE 实际 UI 边缘羽化效果；请以实机截图为准。
