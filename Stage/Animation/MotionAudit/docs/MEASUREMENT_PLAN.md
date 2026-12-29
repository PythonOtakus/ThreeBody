# MotionAudit 实机多帧测量方案（待后续授权 PIE）

> 本阶段**没有运行**任何 UE/编译/PIE/MCP；本文件与 `measure_motion.py` 仅完成离线准备与公式合成自测。后续由调度会话在**唯一常驻编辑器**内完成合并/编译 → 嵌入 Selected Viewport PIE → 运行本工具。

## 1. 前置与红线

- 仅使用既有常驻 `UnrealEditor` 与官方本地 MCP（`Tools/ResidentReview/resident_mcp.py` 的 `ResidentMcpClient` / `--expected-pid`）；**不重启/关闭编辑器、不启动独立游戏、不另开窗口**。
- 需先由调度会话用既有 `Tools/ResidentReview/start_pie.py` 启动嵌入 PIE；`measure_motion.py` 自己会 `REFUSED` 若无 PIE。
- 工具不写 `Source/Content/Config`，只在 `--out-dir` 写 `summary.json`、`samples/<scenario>.json`、`samples/<scenario>.log.txt`。输出目录建议 `Saved/ResidentReview/motion_audit_<时间戳>`。
- 如要测试 `action_strike_repeat`，需通过 `--strike-vantage x,y,z,yaw` 提供可重复触发 `strike` 的篝火交互点；否则该场景自动 `skipped`（不伪造）。
- 工具通过 `unreal.register_slate_post_tick_callback` 在 PIE 每帧采样（`GameplayStatics` 读角色/骨骼/移动组件，无写玩法状态），用 `InputToolset.ApplyInput` 按正常按键序列驱动（W/A/S/D/LeftShift/SpaceBar/C/E），不调用控制台修改状态。

## 2. 运行方式

```powershell
# 1) 合并并 Live Coding 编译后，确认嵌入 PIE 已在运行（预期 PID）
python Tools\MotionAudit\measure_motion.py --expected-pid <PID> `
  --scenarios idle,walk_stop,jog,sprint,turn_right,jump,jump_moving,crouch_walk,action_pickup,action_bow,action_headcover_repeat,action_carry `
  --out-dir Saved\ResidentReview\motion_audit_<stamp>

# 2) 可选：限定场景 + 指定 strike 触发点 + 自定义阈值
python Tools\MotionAudit\measure_motion.py --expected-pid <PID> `
  --scenarios action_strike_repeat --strike-vantage -49460,9470,2403.7,0 `
  --out-dir Saved\ResidentReview\motion_audit_strike_<stamp>
```

离线复核已采集样本（不连 UE）：
```powershell
python Tools\MotionAudit\measure_motion.py --offline-analyze saved_samples.json --out-dir report_dir
```

## 3. 场景与测量目标

| 场景 | 驱动 | 重点指标 |
|---|---|---|
| `idle` | 无输入 1.4s | 静立稳定性、无姿态跳变、无 yaw 抖动、帧间隙 |
| `walk_stop` | W 2.0s 后松开 0.8s | 起步加速、Idle↔Walk 过渡、停步制停、支撑脚滑步、落回 Idle 是否跳帧 |
| `jog` | LeftShift+W 2.0s 后松开 0.5s | 慢跑足锁/滑步、Walk↔Jog BlendSpace 权重过渡、速度/步频匹配 |
| `sprint` | LeftShift+W 3.0s 后松开 0.4s | 810 cm/s 时 BS 600 上限的 overdrive 补偿、滑步率、步频、GlobalAnimRateScale 平滑 |
| `turn_right` | W 0.8s → W+D 1.0s → W 0.6s → 停 0.4s | 转向/斜向 8 方向 BlendSpace 过渡、角色 yaw 转速/急转、速度方向跃变 |
| `jump` | SpaceBar 0.1s 后落地 1.5s | Idle→Jump→Fall→Land→Idle 过渡、骨骼跳变、足底落地、帧间隙 |
| `jump_moving` | W 0.5s → SpaceBar → W 1.2s | 移动起跳/落地相位恢复、空中方向、恢复后滑步 |
| `crouch_walk` | C → W 1.2s → C | 胶囊半高切换、无代码蹲姿（如实报告缺资产）、蹲行移动是否正常/不失真 |
| `action_pickup` | 木堆点 E | `pickup` 状态/日志保持，未映射动画不产生非法 anim 日志 |
| `action_bow` | 文王对话点 E | `bow` 状态/日志保持，无异常动作叠加 |
| `action_headcover_repeat` | 蒙头点 E×3（0.22s 间隔） | 重复触发状态日志 3 次、无重复 anim、斗篷/头发切换正常、无跳帧 |
| `action_carry` | 皮卷交互点 E | `carry_scroll` 状态/拾取日志；如当前 GameMode 状态不可触发则仅记录不硬失败 |
| `action_strike_repeat`（可选） | 指定篝火点 E×3（0.20s 间隔） | 映射动作 `MM_Attack_01` Montage 重复触发：每次先 Stop 旧 Montage 再 Play 新；日志 `repeat/rapid`；Montage 不叠播；角色位置不因根运动漂移 |

## 4. 指标定义（`metrics_motion.py`）

- **足锁/滑步**（`foot_metrics`）：
  - 以 `foot_l/foot_r` 世界坐标相对胶囊底高度判定支撑相（`z <= floor+z 3cm` 且竖直速度 <=35 cm/s 且非下落）；
  - 统计支撑相内脚世界水平速度 `stance_slip_cm_s` 与占角色水平速度百分比 `stance_slip_pct_of_hero_speed`；理想足锁应接近 0；同时统计每个连续支撑段的漂移速度/位移。
  - 说明：测试点假设较平坦；坡地/台阶场景需后续增加地面射线校正，当前指标会如实标注假设。
- **姿态跳变/跳帧**（`pose_jump_metrics`）：
  - 每相邻帧计算 14 根跟踪骨（root/pelvis/spine/neck/head/hands/lowerarms/feet/balls）最大世界位移 `pose_step_cm` 与速度；
  - 阈值 `max(40cm, 3.5×中位数)` 记为 spike，记录 top spikes 用于定位是哪个骨/哪个时间点（状态切换/落地/传送等）。
- **帧间隙**（`frame_timing_metrics`）：
  - 采样 `t`/回调 `dt` 的中位数/p95/最大；`dt > max(0.08s, 2.5×p50)` 计帧间隙（记录 seq/t/dt），识别卡顿/跳帧。
- **转向**（`turn_metrics`）：
  - 角色 yaw 每帧变化/角速度/角加速度；单帧 `|Δyaw|>18°` 记急转；速度方向 `atan2(vy,vx)` 每帧变化 `>25°` 记速度方向突变（检查方向 BlendSpace 是否抖动/瞬切）。
- **重复触发/日志一致性**（`analyze_action_logs`）：
  - 解析 `HERO_ACTION kind=... why=... duration=...`、`HERO_ACTION_ANIM ... repeat/rapid ...`、`HERO_ACTION_ANIM_FAIL`；
  - 映射动作 kind（来自 motion config 非空 `actions`）触发数必须等于动画日志数（无丢失/孤立/重复叠播），未映射 kind 不得出现动画日志，fail=0；
  - 通过 `expect_triggers` 检查重复触发次数；`action_headcover_repeat` 期望 `cover>=3`，`action_strike_repeat` 期望 `strike>=3`。

## 5. 临时阈值（**未实机标定，仅初始门限；可用 `--thresholds-json` 覆盖**）

| 键 | 默认 | 含义 |
|---|---:|---|
| `foot_contact_band_cm` | 3.0 | 足底相对胶囊底接触带 |
| `foot_contact_vz_cm_s` | 35.0 | 支撑相竖直速度限 |
| `foot_slip_cm_s_p95` | 45.0 | 支撑相脚世界滑速 p95 上限 |
| `foot_slip_pct_p95` | 22.0 | 支撑相滑速占角色速度百分比 p95 上限 |
| `pose_step_spike_cm` / `pose_step_spike_factor` | 40.0 / 3.5 | 姿态跳变阈值 |
| `pose_step_spikes_max` | 0 | 允许跳变次数 |
| `frame_gap_max` | 0 | 允许帧间隙数 |
| `snap_yaw_step_deg` | 18.0 | 单帧急转 yaw 阈值 |
| `turn_dir_step_max_deg` | 25.0 | 速度方向单帧变化阈值（turn/loco 场景） |
| `action_missing_max` / `action_fail_max` | 0 / 0 | 动作日志不一致/fail 上限 |

> 这些数值只用于统一报告初始判定；**不得把合成夹具 PASS 当作实机通过**。实机首轮后应由调度者结合录像/采样分布修订阈值并保留基线。

## 6. 交付验收建议（后续调度执行）

1. 离线：`verify_motion_audit.py` PASS；主工程补丁合并后复跑同工具为 `installed`。
2. 编译：在常驻编辑器 Live Coding（或既定安全流程）编译改动，无编译错误/警告新增；若失败保留 `Tools/ResidentReview/livecoding_compile.py` 日志并按备份回滚。
3. 实机基线：先跑 `measure_motion.py --scenarios idle,walk_stop,jog,sprint,turn_right,jump,jump_moving,crouch_walk,action_pickup,action_bow,action_headcover_repeat,action_carry`；保存原始 samples/log/summary。
4. 定向补跑：提供篝火交互点后跑 `action_strike_repeat`；检查角色位置是否因 Montage 根运动漂移、重复触发 Montage 是否重建/停止正常。
5. 回退路径：切 `driver="single_node_blendspace"`（改 JSON 重载/重编译视 Live Coding 流程）复测一轮，确认 ABP 不可用时仍有原生 2D BlendSpace 回退；再切 `legacy` 确认旧路径不崩。
6. 边界确认：材质/配件/Groom/斗篷/皮卷/表情与原 HeroArmFix 一致；G 门卫预览、Bo、传送/退出飞行后 `ResetMotion` 无旧动作残留（`HERO_RELEASE` 日志/无悬空引用崩溃）；布料保持禁用与低配目标。

## 7. 已知未测与工具边界

- `measure_motion.py` 的编辑器内 sampler 脚本未在真实 UE5.9 Python 运行时执行过（本阶段禁止 UE）；若 `register_slate_post_tick_callback`/骨骼查询 API 与预期有差异，工具会通过 `errors` 字段暴露，需在后续 PIE 调试（不会影响资产/源码）。
- 蹲行无现成序列，当前只会看到胶囊半高与移动速度变化，不产生蹲姿动画；不应用代码姿态伪造。
- 无转身/起停/交互专属序列，转向/起停自然度仅来自 `ABP_Unarmed` crossfade + BlendSpace；交互 `pickup/bow/cover` 仍无专属动画。
