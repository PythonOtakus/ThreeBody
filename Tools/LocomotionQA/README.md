# LocomotionQA — 常驻编辑器内走跑/衣摆/光照基准回放与独立验收工具

面向 ThreeBody（UE 5.9，工程 `E:\Projects\ThreeBody`）的**改前基准 / 改后复测**工具：在**同一个常驻编辑器（默认 PID 11876）**的**嵌入 Selected Viewport PIE** 中，只通过官方本机编辑器 MCP（`http://127.0.0.1:8000/mcp`）驱动真实游戏输入、采集真实视口帧与低开销骨骼轨迹，离线生成指标、接触表、衣摆放大表和压缩短片，并可与任意一次后续运行做同口径对比。

> 本工具**不启动、不结束 PIE**，**不启动任何新 UE/游戏进程或窗口**，**不关闭/重启编辑器**，**不编译/Live Coding**，**不修改 `Source/`、`Config/`、`Content/`、`.uproject` 或任何游戏资产**。所有运行产物只写到 `Saved/LocomotionQA/<run>/`。

---

## 1. 文件清单

| 文件 | 作用 |
|---|---|
| `locomotion_qa.py` | 采集/编排入口（官方 MCP 2 个并发会话：actor 发真实输入、observer 采样/截帧/帧时）；也提供 `--analyze-only` 与 `--compare` |
| `qa_analysis.py` | 离线分析与媒体生成：步态/滑步/关节摆幅/衣摆、转身、起跳、逆光亮度、帧率对比、接触表、衣摆放大表、短片、运行对比 |
| `qa_common.py` | 常量（QA 机位点、采样骨骼、场景定义）、I/O、统计与 3D/投影几何 |
| `README.md` | 本文档 |

运行产物（每次一个时间戳目录，基准示例）：

```
Saved/LocomotionQA/baseline_20261222_135410/
  summary.json             # 采集元数据、审计、日志切片摘要、93 项检查结果
  analysis.json            # 完整离线指标（各序列步态/转身/跳跃/逆光/媒体索引/局限）
  metrics.json             # 扁平指标（供 compare 使用）
  pose_samples.csv         # 真实骨骼世界轨迹 + 角色速度/朝向/动画资产/相机/地面高度
  shots.json / shots_labeled.json
  input_events.json        # 每次 ApplyInput 的按键、时长、heldTicks/handledTicks/mappedTo
  perf_samples.json / frame_timings.json / frame_timings.csv   # 独立帧时测量（与截图分开）
  logs/ThreeBody_session_slice.log / hero_events.json
  screenshots/*.png        # 真实 PIE 视口帧（默认相机 1280x772、近景走跑 960x579、次级 800x483）
  contact_sheets/sheet_*.jpg (17) + hem_*.jpg (7)
  clips/*.mp4 (9)          # 由真实帧按实际时间间隔拼成的短 mp4（低码率，仅辅助看相位）
```

单次完整基准运行实测约 **80 MB**（截图 ~71 MB、接触表 ~4.8 MB、短片 ~0.7 MB、其余 ~4 MB）。重跑会新建目录，不会覆盖旧运行；如需清理只删除自己确认过的 `Saved/LocomotionQA/<run>/`。

---

## 2. 前置条件与复测命令（在 `E:\Projects\ThreeBody` 下逐条执行）

```powershell
# 0) 只读确认常驻编辑器 PID / PIE 状态（不会启动或关闭任何东西）
python Tools\ResidentReview\status.py --expected-pid 11876 --json

# 1) 由操作者按既有 ResidentReview 流程进入嵌入 Selected Viewport PIE（本工具自己不启停 PIE）
python Tools\ResidentReview\start_pie.py --expected-pid 11876 --wait-world 30

# 2) 采集 + 离线分析（真实输入走/跑/冲刺/蹲行/急转/起跳落地/待机/不同帧率/逆光对照）
python Tools\LocomotionQA\locomotion_qa.py --expected-pid 11876 --tag baseline

# 3) 改后（或任意候选版本）原样再跑，得到新的 Saved\LocomotionQA\baseline_<时间戳>
python Tools\LocomotionQA\locomotion_qa.py --expected-pid 11876 --tag candidate

# 4) 同口径对比（输出 candidate 目录下的 compare_to_baseline_*.json 并打印关键指标差）
python Tools\LocomotionQA\locomotion_qa.py --compare Saved\LocomotionQA\baseline_20261222_135410 Saved\LocomotionQA\candidate_<时间戳>

# 5) 只离线重析/重建接触表（不连 UE、不需要 PIE）
python Tools\LocomotionQA\locomotion_qa.py --analyze-only Saved\LocomotionQA\baseline_20261222_135410

# 6) 操作者退出 PIE 并确认同一常驻编辑器存活
python Tools\ResidentReview\stop_pie.py --expected-pid 11876 --wait 20
python Tools\ResidentReview\status.py --expected-pid 11876 --json
```

可选参数：

| 参数 | 含义 |
|---|---|
| `--tag <名>` | 默认 `baseline`；输出目录 `Saved/LocomotionQA/<tag>_<YYYYMMDD_HHMMSS>` |
| `--out-dir <目录>` | 指定输出目录（本工具只允许写 `Saved/LocomotionQA` 下的运行目录） |
| `--center X,Y` | QA 地面点（世界 cm，默认 `-68800,21200`：在 A 区出生点东北约 16 m，四向 10 m 路径坡度较缓） |
| `--only <逗号列表>` | 仅调试用：`default_hud,setup_close,idle,backlight,jog_back,jog_front,jog_side_L,jog_side_R,sprint_back,sprint_front,crouch_walk_back,turn_90,turn_180,jump,fps`（缺阶段时分析检查会如实 FAIL） |
| `--no-media` | 不建接触表/短片（指标与检查照常） |
| `--timeout <秒>` | 单次 MCP 请求超时（默认 60） |
| `--analyze-only <run目录>` | 离线重跑指标 + 媒体生成 |
| `--compare <base目录> <cand目录>` | 离线对比两次运行 |

退出码：`0` 全部采集/分析检查通过；`1` 有检查失败或内部异常；`2` 拒绝（无活动 PIE / 无 PIE 世界 / 参数错误）。

---

## 3. 采集内容（全部使用真实游戏输入）

输入全部经官方 `InputToolset.InputToolset.ApplyInput` 低层按键注入，走游戏原生输入绑定：
`W/S` = `MoveForward ±1`、`A/D` = `MoveRight ∓/+1`、`LeftShift`、`SpaceBar`、`C`、`H`、`MouseScrollUp/Down`。**不是**物理键鼠事件、不触碰系统鼠标键盘、不抢窗口焦点。

| 阶段 | 真实输入 | 采集内容 |
|---|---|---|
| `default_hud` | 仅传送布景 | 默认 HUD + 默认跟随相机（740 cm/FOV 55）前/后 2 张 1280x772 |
| `setup_close` | `H`、`MouseScrollUp` ×2 | 隐藏 HUD；用真实滚轮输入把游戏 `TargetZoomCm` 从 740 缩到 490 cm；临时 `TargetOffset Z=18 cm`（结束时恢复 58） |
| `idle` | 无输入 2.04 s | 受光近景前/侧/后 3 张 + 2 s 待机骨骼采样 |
| `jog_back/front/side_L/side_R` | `W` / `S` / `A` / `D` 各 3.0/2.8 s | 每个方向：指标回放（纯采样，无截图）+ 视觉回放（真实帧 8–10 张 + 停步回到待机的后帧 + 采样标签） |
| `sprint_back/front` | `LeftShift+W` / `LeftShift+S` 2.4 s | 指标回放 + 视觉回放（7–8 帧） |
| `crouch_walk_back` | `C` 蹲下 → `W` 2.8 s → `C` 起身 | 验证胶囊半高 88→40→88、`HERO_CROUCH on=1/0`；蹲姿静帧 + 走路帧；同时记录“视觉是否真的下蹲” |
| `turn_90` | `W` 1.2 s → 立刻 `A` 1.5 s | 真实 90° 急转：轨迹、速度/朝向/滑移角/支撑脚滑移/动画切换 + 7 帧 |
| `turn_180` | `W` 1.2 s → 立刻 `S` 1.5 s | 180° 折返：同上 + 8 帧 |
| `jump` | `SpaceBar` 0.10 s | 起跳/滞空/落地/回待机：`isFalling`、脚踝离地高度、动画资产顺序、5 帧指定时刻真截图 |
| `backlight` | 同 `S` 2.4 s（受光/逆光朝向对照） | 同一位置/同一近景跟随机位：受光待机前/后与逆光待机前/后 960 帧；逆光正常跑 5 帧；固定身体 ROI 的亮度统计（带 stale-frame 复拍保护） |
| `fps` | `t.MaxFPS` 30 / 60 / 0（仅内存 CVar，结束恢复原值 30） | 每个上限：无截图性能回放（`GetFrameTimings` 约 30 Hz 采样）+ 无截图步态回放 + 2 帧视觉对照 |
| `restore` | `H`（恢复 HUD）、滚轮回 740、恢复 `TargetOffset Z=58`、恢复 `t.MaxFPS` | 1280x772 最终默认 HUD/默认相机复原证明帧 + 程序化状态核对 |

相机说明：全程是主角自己的 `SpringArm + Camera` 默认第三人称跟随相机（`SocketOffset=(0,42,0)`、`TargetOffset Z=58→临时 18→58`、相机延迟/碰撞/控制旋转保持默认）。近景只是用**真实鼠标滚轮输入**触发的游戏内缩放（`TargetZoomCm: 740→490`），并临时改运行期 `TargetOffset Z=18` 以把全身（头到靴、衣摆与双腿）收进画面；FOV 仍由游戏逻辑驱动（待机/慢行 55°，冲刺自动升到约 58.4°）。不写任何配置或资产。

帧时与截图分离：`fps` 阶段的性能采样回放**不截图、不做骨骼快照**；截图通过 `SceneCaptureToolset.CaptureGameViewport` 直接取 PIE 视口真实帧（单张约 0.18–0.30 s），视觉回放中把截图与姿态采样交替执行。

---

## 4. 指标口径与解读（重要局限）

- **骨骼轨迹**：每个快照读取当前真正渲染的 `HeroNext_Body`（SK_Guard）世界空间骨骼：`root, pelvis, spine_03/04/05, neck_01, head, clavicle/upperarm/lowerarm/hand L/R, thigh/calf/foot/ball L/R, skirt_main` + 16 根最低衣摆尖端骨（`skirt_4,8,…,56`、`front_l_5`、`front_r_5`）。快照经官方 MCP `execute_python` 串行执行，实测约 **15–18 Hz**（RPC 往返 + 3 次地面 line trace 约 60 ms）；`pose_samples.csv` 记录了真实采样率。
- **支撑脚/滑步**：在每条步态 `metrics` 回放中，以“踝骨高度 − 足下地形 trace 高度”的间隙判定接触：`gap ≤ steady_min_gap + 6 cm` 为支撑；同时输出 lift 3/6/8 cm 敏感性。支撑滑移速度 = 支撑判定期内踝骨世界 XY 速度（cm/s）；`meanStanceSpeedCmS` 越低越好。这是基于骨骼与地形的运动学证据，不等同于引擎 foot IK 接触事件或物理摩擦；约 15 Hz 采样对 0.6 s 慢跑周期足够，但对 0.32 s 冲刺周期偏粗（见局限）。**自适应接触回退（GaitStudio 适配）**：当高腾空跑步/冲刺在 lift=6cm 下每侧检测到的支撑事件不足 2 次或没有完整同侧周期时，`gaitEvents`（步频/步长/周期）与视觉跨度覆盖会改用实际接触检测的 10/12/15cm 阈值重试，并在 `gaitEvents.contactLiftCm`、`gaitEvents.adaptiveContactFallback`、`footSlideAdaptive` 与 `footPhases.adaptive*` 中明确记录；主 `footSlide` 仍保持 lift6 口径不变，便于与基线对比。
- **关节摆幅**：由骨骼位置计算大腿屈伸、膝屈曲、肩摆、肘屈曲、躯干扭转/前倾、骨盆起伏与侧摆（度/cm），用于量化“是否僵直/完全不动”，不能替代美术姿态评审。
- **衣摆**：① `hem–pelvis` 欧氏距离变化范围（cm）：若接近 0 说明这些衣摆骨相对骨盆是刚性随动（没有独立裙摆骨骼动画）；② 衣摆尖端骨到腿骨轴线（大腿/小腿段）的最小距离（cm）与最近骨/侧/时刻：**是骨-骨轴线距离，不是网格表面碰撞**，表面穿模以真实截图为最终证据；③ 衣摆高度（相对地面）。
- **转身**：速度方向/角色 yaw 达到目标变化 90% 的时间、最低速度与跌幅、速度-朝向滑移角、支撑脚滑移速度与动画资产序列振荡。
- **跳跃**：`isFalling` 估计滞空、起跳延迟、最大脚踝净空/骨盆高度、单节点动画资产顺序（Idle→Jump→Fall→Land→Idle）、落地到回待机延迟。
- **逆光**：固定归一化身体 ROI（x=0.34–0.50W，y=0.20–0.94H）的 sRGB 灰度均值/中位数/P10/暗像素占比（<40、<60）。ROI 含少量背景边，不是分割掩膜；受光/逆光机位与焦距/姿势相同，可作相对对照。
- **帧率**：`GetFrameTimings`（`frameMs/gameThreadMs/renderThreadMs/rhiThreadMs/gpuMs`）在无截图的独立回放中每约 33 ms 采一次；`t.MaxFPS` 只在本 PIE 运行期内存修改并恢复。渲染/GPU 受 RX5600 OEM 4GB 与当前视口影响。
- **标签**：接触表说明行来自“同次回放中时间最近的真实姿态快照”（`sampleDeltaS` 记录偏差，>0.45 s 视为过期不采用）。`L/R up/down` 只是按上述间隙阈值的近似标注。

已知局限（工具与数据都如实标注）：

1. 输入是官方 MCP 的低层 legacy 键位注入，不是 OS 物理键鼠自动化；适合复现游戏逻辑，不可用于测输入设备延迟。
2. 姿态采样约 15–18 Hz；冲刺（周期 ~0.32 s）只有约 5 个样本/周期，`sprint_back` 的步频/步长/滑移可能出现 Strike 漏检（基准里 `sprint_back` cadence 193.7 与稳定的 `sprint_front` 365.9 不一致，应视为低置信；不要拿 `sprint_back` 做严格验收阈值）。高腾空片段在 lift6 下漏检时，`gaitEvents` 会按上文自适应回退到 10/12/15cm 并标注所用阈值；该回退只改善事件/周期检测，主滑移仍为 lift6，报告需同时看 `adaptiveContactFallback`。
3. 布料/ChaosCloth 状态按 hero 配置动态审计：基准配置 `disable_cloth=true`（`allow_cloth_actors=false`）；启用布料后（`disable_cloth=false`，如 `docs/UE5/CLOTH_PASS01.md`）记录 `UClothingSimulationInteractor` 遥测（`num_cloths`、动态/运动学粒子、迭代/子步、`simulation_time_ms`）并要求与配置一致。官方 Python 不暴露模拟布粒子位置，**表面穿模仍以真实多帧画面为最终证据**、骨距量化辅助。
4. 单次完整采集约 80 MB / 约 1 分 10 秒；如磁盘紧张可用 `--no-media`（约 71 MB，主要是截图），或只保留关键时刻后自行删帧。
5. 逆光亮度 ROI 含少量背景；两组待机帧的站姿微动/idle 相位不完全同一帧，属相对量级证据，不宣称精确测光。

---

## 5. 验收检查与对比用法

- 采集阶段 23 项检查：PIE/PID、`SK_Guard`/`SK_Guard_Head`、隐藏单节点源、运行时布料状态与 hero 配置一致（配置关闭时 `disable_cloth_simulation=True/allow_cloth_actors=False`；配置启用时 `False/True` 且 `UClothingSimulationInteractor` 有 cloth/动态粒子且模拟时间 > 0，并记录遥测）、LOD 钳制、67 根裙摆/前襟骨、材质槽、真实输入处理、滚轮缩放生效、相机默认参数保持、最终全部运行期状态恢复（相机臂/偏移/FOV/视点/`t.MaxFPS`/PIE 存活）。
- 分析阶段 70 项检查：每个走跑/冲刺/蹲行场景 ≥6 张真实帧且覆盖 ≥1 步态周期、左右脚支撑相均出现；转身/跳跃真帧数量与状态/动画顺序；待机骨架确实在动；逆光对照帧齐全；3 个帧率上限的独立性能样本 ≥20 且测到真实帧率差；采样到 6 个原生动画资产与 `HERO_STATE` 六类键；蹲伏开关日志；`HERO_BUILD cloth_disabled` 与配置一致且 `groom_sim=0`、无 HERO 错误。基准合计 **93/93 PASS**（改后含布料启用同样 93/93）。`analysis.json`/`metrics.json` 新增 `cloth` 运行时状态与交互器遥测块。
- `--compare` 会输出全部数值指标差与 `focusDeltas`（步频、步长、支撑滑移、关节摆幅、骨盆/衣摆、转身/起停时间、跳跃、逆光亮度、帧时等）。建议改后验收同时看：`summary.json` 仍全 PASS、`compare` 的关键差 + 实拍接触表/放大表是否仍见穿模/逆光/蹲行无姿态。

---

## 6. 写入边界与运行期状态恢复

- 工具代码只位于 `Tools/LocomotionQA/`；运行数据只在 `Saved/LocomotionQA/`；基准说明在 `docs/UE5/LOCOMOTION_BASELINE.md`。
- 每次运行结束（包括异常路径）都会尽力恢复：`C` 起身、滚轮反向恢复 740 cm、`TargetOffset Z=58`、`t.MaxFPS` 原值、`H` 恢复 HUD；正常路径有程序化检查，并留一张 `99_restored_default_hud_defaultcam.png`。
- 基准写入前的精确状态清单、哈希、回退脚本与沙箱回退演练在 `Saved/LocomotionQA/backup_20261222_131749/`（见 `backup_manifest.json`、`rollback.py`、`rehearsal_result.json`）。
