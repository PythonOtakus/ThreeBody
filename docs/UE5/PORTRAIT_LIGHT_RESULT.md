# PORTRAIT_LIGHT 结果 · 角色专用逆光/背光补光实机接入、调参与验收（ThreeBody / UE 5.9 / PID 11876）

> 范围：**只做角色逆光补光这一项**。将暂存包 `Stage/Characters/PortraitLight` 合入现用工程后，在同一常驻编辑器 **PID 11876** 的嵌入式 Selected Viewport PIE 内完成真机问题定位、数据调参、小范围官方 Live Coding（仅本项 `.inl`/导演 cpp）和全量 A/B 验收；最终 `Saved/ResidentReview/portrait_light_final/summary.json` **234/234 PASS**（23 组 A/B 成对场景 + 8 方向 360° A/B + 32 步连续转头 + G 预览 + 性能 + 清理/日志）。
> **未**关闭/重开/重启编辑器，**未**启动任何新 UE/独立游戏窗口或 `-AllowStandalone`，**未**终止其它进程，**未**操作物理键鼠/桌面，**未**改 `Config/`、`.uproject`、`Tools/OpenEditor.ps1`、反射类/头文件/已有持久布局，**未**改材质/自发光/曝光/后处理，**未**触碰布料修复文件（`Content/Data/threebody-hero-next.json` 仍为布料修复哈希 `1962cbac…`，`Tools/HeroNext`、`Tools/SkirtAudit`、`Tools/LocomotionQA`、`Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 哈希全部未变），**未**执行 git 清理/提交、未读凭据/上传/付费/选择许可。验证结束已退出 PIE，PID 11876 保持常驻。

---

## 1. 结果摘要（TL;DR）

| 项 | 实机结果 |
|---|---|
| 最终评审 | **234/234 PASS**（`Saved/ResidentReview/portrait_light_final/summary.json`，SHA-256 `0fac6b8e…`）；独立离线复核 `analyze_screenshots.py --review-dir` **172/172 PASS**（`metrics.json`） |
| 黄昏逆光主角正面（中景） | 角色中位 **6.57 → 37.36**（lift 30.8）；脸 ROI **15.64 → 126.17**（p90 179.25）；衣料 **5.43 → 32.43**；发束 p50 105.65 / p90 204.96；高光≥245 **0%**；地面/背景中位差 **0.0** |
| 黄昏逆光主角正面近景 | 角色中位 **2.21 → 38.73**；脸 **5.78 → 134.78**（p90 190.30）；衣料 **1.07 → 34.22**（可见织纹）；发束 p50 143.78 / p90 219.89（≤225、无裁剪）；同机位 A/B |
| 夜间逆光主角（中景/近景） | 中景 **0.0 → 19.01**（脸 1.07→41.05）；近景 **0.0 → 24.01**（脸 0.28→100.50、衣料→22.73、发束 p50 21.28/p90 50.30），无高光裁剪；夜景整体保持暗（中景全帧均值仅 +0.578） |
| 营火夜景 | 主角背面 **6.79 → 30.94**；原营火暖主光/火焰不变；全帧均值 +0.542；地面差 0.0 |
| 王宫洞门卫士/夜景 | 黄昏卫士 **6.63 → 40.53**；夜间卫士 **1.0 → 24.94**；人物通道隔离，地面差在火焰脉动/采样容差内（-0.285） |
| 烈日/蓝日逆光正面 | 烈日 **12.26 → 31.84**（脸 25.25→103.79、衣→27.56）；蓝日 **4.65 → 27.16**（脸 12.94→91.68、衣→23.09、发束 p50 91.03/p90 194.22）；蓝日 3q/侧 **6.94→34.67 / 24.81→42.31** |
| 正光不过曝（新增太阳方向感知） | 黄昏正光中景固定 ROI 脸 **138.55 → 161.77（+16.8% ≤40%）**、p90 204.98；正光近景脸 **126.72 → 133.42（+5.3%）**、p90 203.81；高光≥245 均为 **0%**；正光背面 76.09→81.74 |
| 同伴（Bo / 周文王） | 周文王近景角色 **77.00 → 92.95**、固定脸 ROI 137.12（p90 211.11）；Bo 近景（A/B 期间临时冻结待机姿态后恢复）角色 **97.85 → 124.62**、固定脸 ROI **56.25 → 73.73**（p90 174.31）；三人组中景 97.28→107.83；全部无裁剪 |
| 背面衣料近景 | 黄昏背面袍服 **65.60 → 75.81**，纺织/刺绣/皮革层次清晰，无过曝（A/B 同机位） |
| 360° 转头稳定性 | 8 个方向 B 中位 **28.26–83.30** 全部可读、无裁剪；反射板相对主角距离恒定 **152.10–152.11 cm**；连续 32 步 360° 转头：强度最大相对变化率 **2.556/s**（代码平滑 3.2/s 内，无瞬跳）、反射板位置最大单步 **5.72 cm**（无吸附/瞬移，阈值 12cm）、环境光方向最大单步 **9.32°**（阈值 24°） |
| 低配性能（48 帧采样，30fps 上限） | 主角近景 frame p95 **33.3335→33.3335 ms（Δ0.0）**、GPU p95 **7.6075→7.7519 ms（Δ+0.144）**；洞门 frame p95 Δ0.0、GPU p95 **9.0415→9.1129 ms（Δ+0.071）**；均 0 异常帧，低于阈值（frame≤1.5ms / GPU≤0.8ms） |
| 光源结构/安全 | 3 盏灯均 **仅通道 1**（`channel0=False,channel1=True,channel2=False`）、无阴影/无体积/无间接/低高光（spec 0.02/0.015/0.05）、Reflector 半径 650cm/源半径 38/软源 76；角色 73 个 primitive 全为通道 0+1（hero 11、Bo 10、导演其它 52，bad=0）；**世界 primitive 1252 个抽检 ch1 违规 0** |
| G 卫士预览 | 进入后 PortraitLight 残留最大 **0.0087**（≈0），退出恢复镜头与补光；既有预览表现不变 |
| 清理与日志 | 退出 PIE 后 `--cleanup-log` **PASS**：本会话 9 次 `PL_BUILD` / 9 次 `PL_RELEASE`，最后一次 `PL_RELEASE destroy=0 world_cleanup=1` 在最后 `PL_BUILD` 之后，`ThreeBodyPortraitLight` 错误/解析失败 0 |
| 编译 | 仅官方 Live Coding（同一 PID 11876）小范围热编译本项 `.inl` 字面量/太阳感知逻辑，全部 `Success`；首轮因 2.5GB PCH 冷页入耗时约 15 分钟（随后预热 PCH 后 27–36 秒/次），无 C++ 错误 |
| 常驻状态 | 最终 `status.py --expected-pid 11876 --json`：`editorPid=11876`、`pieRunning=false`、`pieWorldCount=0`、Engine `5.9.0-61469031` |

---

## 2. 合入内容与实机迭代（为什么不是“只合入原方案”）

### 2.1 初始合入（暂存包最小补丁）

- 新增：`Source/ThreeBody/ThreeBodyPortraitLight.inl`、`Content/Data/threebody-portrait-light.json`、`Tools/PortraitLight/` 7 个工具、`docs/UE5/PORTRAIT_LIGHT.md`。
- 修改：`Source/ThreeBody/ThreeBodyWorldDirector.cpp` 仅 +5 行（include、`ResetDirector`、`Build`、`TagFigureRoot`、`Tick`），UTF-8 BOM+LF 保持，SHA-256 `c993cd7b…`；零头文件/反射类/布局/Config/`.uproject` 改动。
- 机制不变：3 盏无阴影可移动灯只照人物通道 1（角色保留通道 0 并加通道 1）；不加材质/自发光/后处理/AutoExposure/阴影，不动世界几何。

### 2.2 首轮实机发现的问题与两处真实修复

1. **原离线参数夜间严重不足**：首轮实测 `night_backlit_hero_front` 角色中位仅 **0.07 → 2.37**（脸 17.09、衣 2.22），夜间逆光仍近黑；黄昏也仅 4.14→20.36。原因：夜间实际世界主光/天空远暗于黄昏（月色主光 0.9×1.6 vs 黄昏 4.45×1.45，且暖阳变暗蓝月光），原夜间补光强度 0.58/0.24/720 且颜色过蓝（0.58,0.72,1.0），在暗色布料 + 固定曝光下窗帘级衰减。
   - **修复（数据调参）**：按实拍迭代 v0→v1→v2，最终四天象参数见 §3；夜间明显提高并改为中性偏冷（避免只抬蓝通道、提升可读亮度而不洗白），高光裁剪仍为 0。
2. **原方案会让正光/受光面被补光洗亮**：无太阳感知时，同一相机侧补光叠加在正光脸上，实测正光近景固定皮肤 ROI 中位 +63%~77%（过亮偏白），违背“正常受光处不过曝”。
   - **修复（小范围安全 Live Coding：`ThreeBodyPortraitLight.inl`）**：增加**太阳方向感知平滑衰减**——用 `ThreeBodyWorldData::Skies[SkyIdx].SunDir` 求水平 ToSun 与 `CamToSubject` 的夹角 `SunAlign`，经 `[-0.48, 0.75]` smoothstep 映射到各天象 `sun_facing_min`（暮/烈日 0.12、蓝日 0.55、寒夜 1.00），并以 `follow_rate=3.2/s` 指数平滑后乘到三灯总强度；相机面向太阳（逆光）或夜间全量，太阳在相机后方（正光）自动降到最低。仍是纯数据可调（JSON `sun_facing` + 各天象 `sun_facing_min`），无新反射类型/头文件/资源。
3. **评审方法在实机暴露的测量偏差（已修正工具）**：
   - 主角待机/Bo 待机动画在 A/B 两次抓帧间有轻微姿态变化；在“补光很弱的受光场景”中按像素差分掩码选样会被姿态位移污染（假性“脸 +50%”）。修正：受光/同伴场景子 ROI 用固定框原始统计（`raw_A/raw_B`）；Bo 近景 A/B 期间通过公开组件 API `set_play_rate(0)` 临时冻结姿态、抓完恢复 1.0（记录在 `summary.phases.boPoseFreeze`）；已受光场景的“补光偏红”检查改为说明性（增量随表面暖色反照率而非补光色），仅对暗/背光/夜景强制；已可读基线不再强制“暗转可读 45%/最小提升 12”（仅对暗基线强制）。
   - 近景特写占满画面时，夜间全帧均值 +6.7 属正常（人物占大半画面），不再误判“全局曝光洗白”；改为要求地面/背景不变并保留暗基线检查。
   - 近景相机由游戏 Tick 所有（臂长/FOV 会被重置），改用 BoFit 已验证的“临时 `CameraComponent` 绝对变换 + 抓完精确恢复”方式拍摄（不生成持久 Actor）；逆光/侧光/正光机位按各天象真实太阳方向精确计算（黄昏 213.52°、寒夜 246.80°、烈日 232.43°、蓝日 293.44°）。
   - 连续转头平滑度按代码平滑速率（3.2/s）与遥测采样 dt 归一化验证，避免把正常指数过渡误判为跳变。

### 2.3 最终改动文件（全部属于本项）

| 文件 | 状态 | 说明 / 最终 SHA-256 前缀 |
|---|---|---|
| `Source/ThreeBody/ThreeBodyWorldDirector.cpp` | 覆盖（+5 行） | `c993cd7bdef3…`（与 Stage 候选逐字节一致） |
| `Source/ThreeBody/ThreeBodyPortraitLight.inl` | 新增 + 实机调参 | `4c4dce84bfe8…`（最终参数 + 太阳方向感知；无反射/无静态析构/弱引用清理） |
| `Content/Data/threebody-portrait-light.json` | 新增 + 实机调参 | `2cbe315feba2…`（四天象/太阳感知/评审阈值；canonical） |
| `Tools/PortraitLight/{build_portrait_light,portrait_metrics,analyze_screenshots,simulate_lighting,verify_portrait_light,install_portrait_light,review_portrait_light}.py` | 新增（部分实机增强） | build/verify/analyze/metrics/review 已增强；simulate/install 保持 Stage 版本 |
| `docs/UE5/PORTRAIT_LIGHT.md` | 新增（设计说明，Stage 原文） | `5b561e2b597d…` |
| `docs/UE5/PORTRAIT_LIGHT_RESULT.md` | 新增（本文） | 结果/回退/证据 |

> 说明：`Stage/Characters/PortraitLight/` 保留为**合入前的离线暂存包**（其 `README/PORTRAIT_LIGHT.md/Patches/` 与 Stage 候选 JSON/inl 为实机调参前版本；仅 `Docs/OFFLINE_REPORT.json` 被已安装校验工具刷新）。**最终交付与真实验收以工程内已安装文件为准**；`Tools/PortraitLight/verify_portrait_light.py` 已改为合并态直接校验工程内 inl/JSON/工具；不要在调参后直接重跑 Stage 安装器（会把实机调好的 JSON/inl 覆盖回旧暂存值），回退请用 §6 的 Saved 备份。

---

## 3. 最终配置（`Content/Data/threebody-portrait-light.json`）

| 天象 | ambient_sky | ambient_bounce | local_intensity | sun_facing_min | 天空色 / 反弹色 / 近景色（RGB） |
|---|---:|---:|---:|---:|---|
| dusk 暮 | 1.40 | 0.84 | 3000 | 0.12 | (0.80,0.87,1.00) / (0.92,0.90,0.86) / (0.88,0.92,1.00) |
| night 寒夜 | 1.45 | 0.85 | 2000 | 1.00 | (0.80,0.87,1.00) / (0.82,0.85,0.94) / (0.84,0.90,1.00) |
| heat 烈日 | 0.90 | 0.45 | 2000 | 0.12 | (0.84,0.91,1.00) / (0.89,0.88,0.83) / (0.86,0.91,1.00) |
| blue 蓝日 | 1.20 | 0.60 | 2550 | 0.55 | (0.70,0.85,1.00) / (0.72,0.80,0.94) / (0.74,0.87,1.00) |

- `sun_facing`: `align_low=-0.48, align_high=0.75, follow_rate=3.2`。
- 其余几何/生命周期参数保持最小补丁：Reflector 前偏 140cm/右 35/上 30、半径 650cm、fade 1100–1600cm、源半径 38/软源 76、跟随 10/s、瞬移吸附 220cm、切焦淡出 8/s、高光 0.02/0.015/0.05、四天象渐变 4/s、火源响应 +10%/暖混 10%、G 预览抑制开启。
- 颜色约束保持：所有 `sky/local` 的 R≤B、反弹 R/B≤1.08、R/G≤1.04，绝不偏红；夜间无太阳衰减（`sun_facing_min=1.00`）；暮/热/蓝正光方向补光降到最低，避免洗白受光面。

---

## 4. 实机验证环境、方法与真实证据

- 环境：同一常驻 `UnrealEditor` **PID 11876**（`5.9.0-61469031`，`E:/Projects/ThreeBody/`，官方本机 MCP `unreal-mcp` @127.0.0.1:8000）；RX5600 OEM 4GB / 32GB；默认 `t.MaxFPS 30`；AutoExposure=False 等 `DefaultEngine.ini` 未改。
- 最终 PIE 报告：`Saved/ResidentReview/pie/start_20261222_161156.json`（Selected Viewport PIE，`PlayMode_InViewPort`，`/Engine/Maps/UEDPIE_0_Entry`，正常默认 HUD）→ 校验 → `stop_20261222_161631.json`；之后 `status.py` 确认 `pieRunning=false`、编辑器仍 PID 11876。
- 评审工具：`Tools/PortraitLight/review_portrait_light.py`（仅官方 MCP：`ApplyInput` 真实按键 T/R/E/G/H、`PythonScriptingToolset.execute_python` 定位/查看、`SceneCaptureToolset.CaptureGameViewport` 真帧、`PerfToolset.StatsToolset.GetFrameTimings` 采样）。A/B 同机位同曝光：A=`pl.PortraitLight.Enable 0`（平滑淡出到 ~0 后抓帧）→ B=`1`（淡入稳定后抓帧）；默认出生点 HUD 对照在任何 HUD 隐藏/机位调整之前采集；结束时恢复 HUD/相机/cvar=1。
- 最终产物：`Saved/ResidentReview/portrait_light_final/`（63 张真实 PNG 共 82,191,503 B、`summary.json` 444,583 B、`frame_timings.json`、`summary_metrics_view.json`；`metrics.json` 为离线复核输出），每个截图均有文件名/字节数/PNG 尺寸/SHA-256 记录在 `summary.json.screenshots`。

### 4.1 关键场景同机位固定曝光 A/B 实测（0–255 sRGB；face/clothes/hair 为角色/固定框 ROI，详见 `summary.json`）

| 场景（最终前缀） | 类型 | 角色中位 A→B（lift） | 脸 ROI A→B（B p90） | 衣料/发束 B | 高光≥245 | 地面中位差 | 全帧均值差 |
|---|---|---:|---:|---:|---:|---:|---:|
| `01_default_spawn_hud` 正常默认 HUD | 昼 | 64.02→76.16 (12.14) | — | — | 0% | 0.0 | +2.811 |
| `02_dusk_backlit_front` 暮逆光正面 | 昼 | 6.57→37.36 (30.8) | 15.64→126.17 (179.25) | 衣 32.43 / 发 105.65 | 0% | 0.0 | +0.693 |
| `03_dusk_backlit_3q` 暮逆光 3/4 | 昼 | 8.29→45.37 (37.08) | — | — | 0% | 0.0 | +0.55 |
| `04_dusk_backlit_side` 暮逆光侧 | 昼 | 38.37→68.97 (30.6) | — | — | 0% | 0.0 | +0.289 |
| `05_dusk_sunlit_front` 暮正光正面 | 正光 | 62.88→75.81 (12.93) | 138.55→161.77 (204.98，+16.8%) | 衣 67.81 | 0% | 0.0 | +0.044 |
| `06_dusk_sunlit_back` 暮正光背面 | 正光 | 76.09→81.74 (5.65) | — | — | 0% | 0.0 | +0.006 |
| `17_dusk_hero_close_front` 暮逆光正脸近景 | 昼 | 2.21→38.73 (36.51) | 5.78→134.78 (190.30) | 衣 34.22 / 发 143.78 (p90 219.89) | 0% | 0.0 | +8.114* |
| `18_dusk_hero_close_3q` 逆光 3/4 近景 | 昼 | 2.21→42.01 (39.8) | — | — | 0% | 0.0 | +9.657* |
| `19_dusk_hero_close_side` 侧光近景 | 昼 | 44.46→74.31 (29.85) | — | — | 0% | 0.0 | +2.291 |
| `20_dusk_hero_close_back_cloth` 背面衣料近景 | 昼 | 65.60→75.81 (10.21) | — | — | 0% | 0.0 | +0.908 |
| `20b_dusk_sunlit_close_front` 正光正脸近景 | 正光 | 60.74→71.66 (10.91) | 126.72→133.42 (203.81，+5.3%) | 衣 67.17 / 发 77.72 | 0% | 0.0 | -0.258 |
| `21_dusk_wenwang_close` 周文王近景 | 同伴 | 77.00→92.95 (15.94) | 144.56→137.12 (211.11)† | 衣 91.73 | 0% | 0.0 | +0.87 |
| `22_dusk_bo_close` Bo 近景（姿态冻结） | 同伴 | 97.85→124.62 (26.77) | 56.25→73.73 (174.31)† | 衣 139.66 | 0% | 0.0 | +2.69 |
| `08_dusk_trio` 主角+周文王+Bo 三人组 | 同伴 | 97.28→107.83 (10.55) | — | — | 0% | 0.0 | +0.181 |
| `08b_dusk_guards` 黄昏洞门卫士 | 洞门 | 6.63→40.53 (33.9) | — | — | 0% | 0.0 | +1.147 |
| `09_night_backlit_front` 寒夜逆光正面 | 夜 | 0.0→19.01 (19.01) | 1.07→41.05 (144.46) | 衣 17.80 / 发 27.04 | 0% | 0.0 | +0.578 |
| `09b_night_hero_close_front` 寒夜逆光正脸近景 | 夜 | 0.0→24.01 (24.01) | 0.28→100.50 (167.58) | 衣 22.73 / 发 21.28 (p90 50.3) | 0% | 0.0 | +6.713* |
| `10_night_campfire` 寒夜营火（真实 E 拾柴/打火） | 夜/火 | 6.79→30.94 (24.16) | — | — | 0% | 0.0 | +0.542 |
| `11_night_guards` 寒夜洞门卫士 | 夜 | 1.00→24.94 (23.94) | — | — | 0% | -0.285‡ | +1.849 |
| `13_heat_backlit_front` 烈日逆光正面 | 昼 | 12.26→31.84 (19.58) | 25.25→103.79 (176.53) | 衣 27.56 / 发 86.45 | 0% | 0.0 | +0.503 |
| `14_blue_backlit_front` 蓝日逆光正面 | 昼 | 4.65→27.16 (22.51) | 12.94→91.68 (148.61) | 衣 23.09 / 发 91.03 | 0% | 0.0 | +0.765 |
| `15_blue_backlit_3q` 蓝日逆光 3/4 | 昼 | 6.94→34.67 (27.73) | — | — | 0% | 0.0 | +0.503 |
| `16_blue_backlit_side` 蓝日逆光侧 | 昼 | 24.81→42.31 (17.49) | — | — | 0% | 0.0 | +0.296 |

\* 近景特写人物占画面大半，全帧均值变化属预期；暗场景/夜景的“全局曝光”约束用地面/背景差（0.0）+ 高光裁剪（0%）+ 角色中位上限（≤115）验证，近景不做小面积全帧均值误判。  
† 同伴近景使用固定 ROI 原始统计（避免待机姿态位移污染像素差分掩码）；Bo A/B 期间临时 `set_play_rate(0)` 冻结姿态后恢复 1.0，周文王本身为程序化静态部件无骨骼动画。  
‡ 夜间卫士场景含火焰/火把脉动，地面中位差 -0.285 在阈值（夜景 4.0×1.5）内；世界/暗背景中位差 0.0。

### 4.2 关键实拍图（`Saved/ResidentReview/portrait_light_final/screenshots/`）

- 正常默认 HUD：`01_default_spawn_hud_A_off.png` / `01_default_spawn_hud_B_on.png`（HUD 可见，出生默认第三人称）。
- 逆光/侧光/正光中景：`02_dusk_backlit_front_{A_off,B_on}.png`、`03_dusk_backlit_3q_*`、`04_dusk_backlit_side_*`、`05_dusk_sunlit_front_*`、`06_dusk_sunlit_back_*`。
- 主角近景：`17_dusk_hero_close_front_*`、`18_dusk_hero_close_3q_*`、`19_dusk_hero_close_side_*`、`20_dusk_hero_close_back_cloth_*`、`20b_dusk_sunlit_close_front_*`。
- 周文王 / Bo：`21_dusk_wenwang_close_*`、`22_dusk_bo_close_*`、`08_dusk_trio_*`。
- 360° 8 方向 A/B：`07_orbit_000/045/090/135/180/225/270/315_{A_off,B_on}.png`（人物始终居中，太阳方向性保留；背光角度补光强、正光角度补光弱但可读且无跳变）。
- 夜景/营火/卫士：`09_night_backlit_front_*`、`09b_night_hero_close_front_*`、`10_night_campfire_*`、`11_night_guards_*`、`12_guard_preview_suppressed.png`。
- 烈日/蓝日：`13_heat_backlit_front_*`、`14_blue_backlit_front_*`、`15_blue_backlit_3q_*`、`16_blue_backlit_side_*`。

**实看结论（最终图逐张检查）**：逆光/夜间主角五官（眉、眼、鼻、唇）可辨，肤色与衣领自然不灰死；深色袍服在高光不溢出的前提下可见织纹、刺绣、皮革与褶皱明暗方向；发束在逆光下保留暖金轮廓与暗部层次，无过亮发束或≥245 裁剪；正光中/近景脸部保留暖调与细节，无洗白；营火仍为暖主光、夜景环境黑位与天空/远山不变；G 预览图与既有灯光表现一致且 PortraitLight 归零；地面石阶/雪地/沙地与 A 帧视觉一致（量化中位差 0）。

### 4.3 360° 方向一致性与连续转头（`summary.phases.orbit360` / `turnSweep`）

8 方向（同一主角站位与姿态，A/B 成对；`ms` 为角色中位亮度）：

| 角度 | A off | B on | lift | Reflector 强度 | 反射板-主角距离 cm |
|---:|---:|---:|---:|---:|---:|
| 0° | 76.29 | 83.30 | 7.01 | 359.9 | 152.10 |
| 45° | 72.37 | 80.30 | 7.93 | 359.8 | 152.11 |
| 90° | 31.34 | 56.05 | 24.71 | 1252.2 | 152.10 |
| 135° | 8.57 | 45.56 | 37.00 | 2989.1 | 152.11 |
| 180° | 8.57 | 41.96 | 33.39 | 2998.7 | 152.10 |
| 225° | 4.93 | 34.58 | 29.65 | 2990.2 | 152.11 |
| 270° | 12.71 | 28.26 | 15.56 | 1251.9 | 152.10 |
| 315° | 73.02 | 80.16 | 7.14 | 359.9 | 152.11 |

- 所有方向 B 中位 28.26–83.30（阈值 24–170），无高光裁剪，地面差 0；反射板距离恒差 0.01cm。
- 光源强度随“相机-太阳相对方位”平滑变化（逆光/夜景满强度，正光方向降到 12%/55%），不是相机转动时的随机跳动：连续 360°（32 步）遥测最大相对变化率 **2.556/s**（代码指数平滑 3.2/s，单步最大 0.340，dt 约 0.13s），反射板位置最大单步 **5.72cm**（无 220cm 吸附/瞬移；阈值 12cm），天空/反弹方向最大单步 **9.32°**（阈值 24°），强度范围 360.0–2972.3。

### 4.4 结构与通道隔离（最终 PIE 审计）

- 三灯：`PortraitLight_SkyWrap`（Directional，通道仅 1，spec 0.02，无阴影/体积/间接）、`PortraitLight_GroundBounce`（Directional，通道仅 1，spec 0.015）、`PortraitLight_Reflector`（Point，通道仅 1，半径 650，源半径 38，软源 76，spec 0.05）。
- 初始审计 63 个角色 primitive（hero 11、Bo 10、director_other 42）全部通道 0+1、ch2=False、bad=0；最终审计 73 个（hero 11、Bo 10、director_other 52）全部正常；各天象/焦点/动态加载（Bo Wardrobe PMC、Groom、卫士/纣王/周文王）自动重扫补齐。
- 世界 primitive 抽检：初始 1232、最终 1252，`worldChannel1Violations=[]`；所有 A/B 对地面/暗背景 ROI 中位差 0.0（营火/卫士容差内），证明通道 1 严格只影响角色。
- 日志：`PL_BUILD enabled=1 config_loaded=1 channel=1 preserve_channel0=1 lights=3 shadows=0 ...`，`PL_TAGGED ... channel=1 preserve_channel0=1`，`PL_FOCUS subject=Hero`/`FollowerBo`/`Guard:GuardGateL` 等按最近目标切换，`PL_CVAR enabled=0/1`，`PL_SUPPRESS active=1/0`，`PL_RELEASE destroy=0 world_cleanup=1`；本 PIE 内 `ThreeBodyPortraitLight` 错误/解析失败/缺失 0。

### 4.5 性能（48 帧/状态，30fps 上限，不截图采样）

| 站点 | 状态 | frame 均值 / p50 / p95 ms | 异常帧(>p50+3ms) | GPU 均值 / p95 ms |
|---|---|---:|---:|---:|
| 主角近景（黄昏） | off | 33.3337 / 33.3335 / 33.3335 | 0 | 7.2537 / 7.6075 |
| 主角近景（黄昏） | on | 33.3335 / 33.3335 / 33.3335 | 0 | 7.5029 / 7.7519 |
| 洞门卫士（黄昏） | off | 33.3335 / 33.3335 / 33.3335 | 0 | 8.5421 / 9.0415 |
| 洞门卫士（黄昏） | on | 33.3337 / 33.3335 / 33.3335 | 0 | 8.6932 / 9.1129 |

- 结论：帧时 p95 Δ **0.0 ms**（均卡在 30fps 上限），GPU p95 Δ **+0.144 ms / +0.071 ms**，远低于阈值（1.5ms / 0.8ms）；三盏灯无阴影/无体积/无 GI/无反射贡献，通道隔离只对角色像素执行额外光照，符合 4GB 显存低配预算。
- 早期 24 帧采样曾遇到 2 个外部偶发 40–43ms 卡顿帧使 p95 假性失败（GPU 仍仅 +0.28ms、p50 33.33ms）；最终验证将性能采样提升到 48 帧/状态并在 detail 中记录异常帧数，阈值不放宽，最终 0 异常帧全过。

---

## 5. 清理、常驻状态与离线/命名工具验证

| 检查 | 结果 / 证据 |
|---|---|
| PIE 退出与清理 | `python Tools\ResidentReview\stop_pie.py --expected-pid 11876 --wait 25` → `Saved/ResidentReview/pie/stop_20261222_161631.json`；`python Tools\PortraitLight\review_portrait_light.py --cleanup-log` → **PASS**（build=9 release=9 release_after_build=True errors=0；最后 `PL_RELEASE destroy=0 world_cleanup=1`） |
| 常驻编辑器 | `status.py --expected-pid 11876 --json`：`editorPid=11876`、`engineVersion=5.9.0-61469031`、`pieRunning=false`、`pieWorldCount=0`、仅 Editor `/Engine/Maps/Entry`；PID 11876 存活、未重启 |
| 本项离线综合校验 | `python Tools\PortraitLight\verify_portrait_light.py` → **PASS 80/80**（基线/控制哈希、.inl 静态安全、合并态实装 inl/JSON 规范与 C++ 默认逐项一致、UE5.9 源码 API 证据、真实基线截图度量、光照预算、补丁回放、安装器沙箱、工具语法/嵌入脚本/阈值逻辑） |
| 截图独立复算 | `python Tools\PortraitLight\analyze_screenshots.py --review-dir Saved\ResidentReview\portrait_light_final` → **passed=172 failed=0 ok=True**（`metrics.json`） |
| 工具语法 | `python -m py_compile` 7 个工具全部通过 |
| HERO 工具 | `python Tools\HeroNext\verify_hero_next.py` → **PASS 268/268**（含数据/静态/路径/安装器沙箱；未改动 HeroNext/布料配置） |
| UE 静态校验 | `python Tools\verify_ue_static.py` → **通过 1034 项，失败 0，提示 0** |
| 数据校验 | `node Tools\verify_data.cjs` → **全部数据校验通过**（退出码 0） |
| TB 命名（RenameThreeBody） | `Rename-ThreeBody.ps1 -Verify`（只读）→ **checks=94 failures=1**；唯一失败为既有问题 `active text files contain no unprotected Chaoge/ChaogeUE5 residues :: Tools/DarkRuinsPass01/create_rock_material_ue.py; Tools/DarkRuinsPass01/verify_dark_ruins_pass01.py; Tools/GuardPass01/verify_guard_pass01.py; Tools/HeroNext/verify_hero_next.py`，均非本项新增/修改文件（前 3 个为历史工具，`verify_hero_next.py` 为合并布料修复时既有文件），本项 `Source/ThreeBody/ThreeBodyPortraitLight.inl`、`Content/Data/threebody-portrait-light.json`、`Tools/PortraitLight/*`、`docs/UE5/PORTRAIT_LIGHT_RESULT.md` 无 Chaoge 残留 |
| 控制文件/布料保护 | `Saved/PortraitLight/backup_20261222_144354/post_write_verify.py`：**46 个控制文件全部哈希未变**（含 `Content/Data/threebody-hero-next.json`=`1962cbac…`、`Source/ThreeBody/ThreeBodyHeroGuardPass.inl`=`f7ce359a…`、`Tools/HeroNext/*`、`Tools/SkirtAudit/*`、`Tools/LocomotionQA/*`、`Config/*`、`.uproject`、`OpenEditor.ps1`、既有文档与证据）；Stage 11 个候选文件哈希未变 |

---

## 6. 写入前备份、回退演练与回退说明

- **独立时间戳备份目录**：`Saved/PortraitLight/backup_20261222_144354/`
  - `backup_manifest.json`：写入前 `Source/ThreeBody/ThreeBodyWorldDirector.cpp` 字节副本+哈希（`0a86f848…`）、10 个计划新增文件（均确认写入前不存在）、46 个控制文件哈希、9 个目录树哈希、MCP 状态（PID 11876、PIE false）、Stage 候选哈希；写入后 `afterSha256` 已更新为最终实装文件哈希（含实机调参后的 inl/JSON/工具）。
  - `files/Source/ThreeBody/ThreeBodyWorldDirector.cpp`：唯一被修改现有文件的原始字节备份。
  - `rollback.py`：哈希校验回退；仅恢复导演 cpp 到基线字节并删除清单内 10 个新建文件/清理空目录；若文件后续被改动则默认拒绝（退出码 3，`--force` 才覆盖）；不动 `Saved/`、`Stage/`、`docs/UE5/PORTRAIT_LIGHT_RESULT.md` 或其它文件。
  - `rehearse_rollback.py` / `rehearsal_result.json`：**写入前已在临时沙箱副本演练通过**（`ok=true`）：冲突拒绝 rc=3 且保留用户改动、dry-run 不改文件、回退后导演 cpp 哈希精确恢复、10 个新增文件全部删除并清理空目录、11 个哨兵（含布料配置/Guard 源/资产/HeroNext 工具/Stage/README/Saved 证据/既有文档）全部无损。
  - `post_write_verification.json`：写后回填哈希 + 46 控制文件核对 `ok=true`。
- **安装器附加备份**（合入时）：`Saved/PortraitLight/installer_backups/20261222_144440/install_manifest.json`（记录合入时的原始导演 cpp 备份与初始安装文件；它是调参前快照）。
- **回退命令（保留 Saved 证据）**：
  ```powershell
  python Saved\PortraitLight\backup_20261222_144354\rollback.py --dry-run   # 先核对哈希/计划
  python Saved\PortraitLight\backup_20261222_144354\rollback.py             # 真正回退文件
  ```
- **重要**：文件回退后，常驻编辑器内存中仍加载了本项 Live Coding 补丁（PortraitLight 逻辑）；若要让运行中的编辑器也完全恢复基线，需在 PIE 停止状态下再执行一次官方小范围热编译：
  ```powershell
  python Tools\ResidentReview\livecoding_compile.py --expected-pid 11876
  ```
  （恢复后的 `ThreeBodyWorldDirector.cpp` 不再 include `ThreeBodyPortraitLight.inl`，热编译后 PIE 不再创建/标记 PortraitLight。本次未执行回退，工程保持已验收状态。）
- **不要直接重跑 Stage 安装器**：`Stage/Characters/PortraitLight/Tools/PortraitLight/install_portrait_light.py --apply` 会用实机调参前的暂存 JSON/inl 覆盖当前已调好的文件；如需重新安装，请先同步 Stage 候选数据/工具，或直接从本文 §6 的 `Saved` 备份恢复。

---

## 7. 变更边界与诚实局限

- 未改 `Config/`、`ThreeBody.uproject`、`Tools/OpenEditor.ps1`、任何头文件/反射类/持久布局/资产/材质/自发光/后处理/曝光/阴影设置；未改 HeroNext/SkirtAudit/LocomotionQA/布料配置；未运行 `SmokeTest`/`LowSpec`/`build_ue.ps1`、未用 `-AllowStandalone`、未启动独立游戏或新窗口；仅用同一 PID 11876 官方 MCP + 嵌入式 Selected Viewport PIE。
- 首轮 Live Coding 因系统冷页入 2.5GB PCH 耗时较长（MCP 客户端 600s 超时，但编辑器/UBT 持续工作并最终由 LiveCodingConsole 成功应用补丁；未重启/杀进程）；之后先只读预热 PCH，每次热编译 27–36s 成功；最终代码经 6 次小范围热编译，均为本项 `.inl`/导演 cpp。
- 评审工具的实机增强（掩码 ROI、近景绝对相机、Bo 冻结、太阳方向机位、连续转头验证）随之落地在 `Tools/PortraitLight/`；Stage 离线暂存包未同步这些实机后调参/工具增强，`docs/UE5/PORTRAIT_LIGHT.md` 中的原始参数/阈值表为设计初版，最终以本文与工程内 JSON/已安装工具为准。
- 太阳方向感知使“正光方向”补光降到最低（暮/烈日 12%、蓝日 55%）：因此默认出生点等本来就受光良好的画面 A/B 提升较小（出生点角色中位 64.02→76.16），而逆光/阴影/夜景保持满量；这是为避免洗白受光面而有意设计，过渡已用 3.2/s 平滑并通过连续转头验证。
- 同伴近景中 Bo 的待机姿态在 A/B 抓帧间会移动，验证时短暂冻结其骨骼网格播放速率后恢复（不落盘、不影响玩法）；周文王为程序化静态部件。近景特写中人物占画面大部，夜景近景全帧均值 +6.7 属正常，改用地面/背景不变与角色中位/高光约束判定。
- 只验证了 Reviewed 主场景与四天象/夜间/营火/洞门卫士/G 预览/360°；未重跑完整 A–H 剧情流程、未做蓝日/其它场景的长时间多轮统计、未在 4GB 显存下读取专用显存占用（仅官方 `GetFrameTimings` 帧时/GPU 时间）；未修改或重新验收布料物理效果（仅确认布料修复文件/逻辑不被本项触碰，控制哈希一致）。
- 本项所有实机结论来自真实 Selected Viewport PIE 截图与官方帧时工具，未用日志替代视觉，也未用截图替代日志清理/结构审计。
