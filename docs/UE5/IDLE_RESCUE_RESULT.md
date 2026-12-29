# IdleRescue · 玩家默认待机（idle）半蹲修复实机验收结果

> 任务：只修复玩家主角（HeroNext）默认闲置姿势资产。对象：`/Game/Guard/GaitStudio/ABP_GuardGaitSource` 的站立 Idle SequencePlayer，以及 `/Game/Guard/GaitStudio/BS_GuardGaitStand` 全部 9 个零速（Speed==0）样本，精准替换为原生 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle`。
> 环境：唯一常驻 `UnrealEditor` **PID 11876**，UE **5.9.0-61469031**，项目 `E:/Projects/ThreeBody/`。全程仅用 `Tools/ResidentReview` 与官方本机编辑器 MCP，在嵌入 **Selected Viewport PIE** 实机验证；**未**关闭/重启编辑器、**未**启动独立进程/窗口、**未**结束任何进程、**未**编译、**未**改 `Source/`、`Config/`、`ThreeBody.uproject`、任何原始包/其它 GaitStudio 资产/`Tools/`、**未**执行 git 提交或清理、**未**读凭据/上传/付费。
> 交棒等待：前序会话 PIE 结束并落盘 `docs/UE5/GAIT_STUDIO_RESULT.md`（19:03:21，稳定 35226 B、202 行）后，只读 `status.py` 确认 `editorPid=11876`、`pieRunning=false`、仅 Editor 世界；此后才作为唯一编辑器操作员开始写入。本次启动的两次 PIE 均由本任务停止，结束时同一 PID 11876 仍常驻、PIE=false。

---

## 1. 结论

| 项 | 结果 |
|---|---|
| 默认 idle 是否修复 | **是**。ABP Idle SequencePlayer 与 BS 9 个零速样本均已替换为原生 `MM_Idle`；`MM_Idle` 为 `AnimSequence`、骨骼 `SK_Mannequin`、长度 7.5667s，来源包哈希未变。 |
| 实机站立观感 | **正常直立**：正面/侧面/默认视角/停步/蹲后再站均为自然站姿、双腿伸展落地、手臂自然下垂；无 T 姿、半蹲、脚掌悬空、弯腰冲刺站姿；截图未见明显裙摆穿插/外翻异常。 |
| 站立量化 | 修复后零输入 idle 正面：骨盆 **102.45 cm**（基线 102.43）、膝伸展 **156.56 / 158.75°**（基线 156.48 / 158.71，全部样本 155.79~159.38°）、球骨离地 **+0.74 / +0.75 cm**（基线 +0.73 / +0.75，全样本最坏 0.824）、脚踝 9.61 / 9.87 cm、头顶 170.11 cm、静止速度 0.0 cm/s。与原生基线一致，修复前为骨盆 93.19 cm、膝 114.55 / 118.34°、球骨 +9.14 / +9.67 cm。 |
| 状态切换 | **W 起步 → 松键回站** PASS：W 按住 1.5s 最大速度 435 cm/s、位移 632.2 cm，日志 `idle→walk→run→walk→idle`；松键后 0.161s 速度降至 ≤1 cm/s，回站 20 样本严格门槛全过。<br>**显式 C 蹲伏 → 再按 C 站立** PASS：蹲伏骨盆 22.89 cm（较站立降 79.56 cm）、`crouched=True`、胶囊半高 40、日志 `role=crouch_idle`；再按 C 回站骨盆 102.43 cm、膝 156.63 / 158.82°、球骨 +0.72 / +0.76 cm。 |
| 重进 PIE | **PASS**。停止后再进入新的嵌入 PIE（world_time@connect=13.21s），默认视角/正面零输入 idle 严格门槛全部通过（骨盆 102.46 cm、膝 156.68 / 158.88°、球骨 +0.73 / +0.76 cm），日志 `HERO_GAIT_READY driver=abp`、仅 `role=idle`、无 fallback/load error；磁盘资产回读仍为 `MM_Idle`。 |
| 严格回读/变更范围 | **PASS**。独立前后回读比对 29/29：ABP 4 个 SequencePlayer 仅 idle 改变（Jump=`MM_Jump`、Fall=`MT_M_Relaxed_Jump_Loop_Fall`、Land=`MM_Land` 不变）；ControlRig 节点完整记录与 Alpha/Alpha Pin 仍为 0/0.0；BlendSpace 节点不变；BS 22 样本、9 个零速（0..8）为 `MM_Idle`、13 个非零速样本全字段不变、轴/Direction[-180,180]×Speed[0,900]/grid 8×9、marker index 9、runtime valid=true、loop/marker sync 保持。<br>作用域核对：仅允许的 3 个文件变化（ABP、BS、runtime_tuning.json），其余受控 10 个文件（6 个 `*_SP`、`MM_Idle`、`ABP_Unarmed`、`BS_Idle_Walk_Run`、`MT_LookAtPOI_test_relaxed_idle_loop`）SHA-256 全部逐字节未变。 |
| 备份/回滚演练 | 写前已备份真实字节与 SHA-256；回滚演练 PASS（沙箱字节恢复 3/3 + 隔离 mock apply/rollback 20/20）。 |
| 最终状态 | 仅停止本任务启动的 PIE 两次（`stop_20261222_190803.json`、`stop_20261222_190859.json`）；最终只读 status：`editorPid=11876`、`pieRunning=false`、`pieWorldCount=0`，同一编辑器常驻。 |

---

## 2. 修改内容与调校元数据

### 2.1 允许的两个 GaitStudio 资产（官方 MCP，ledger run_id=`rescue_1905_apply`）

| 资产 | 修改前 | 修改后 |
|---|---|---|
| `/Game/Guard/GaitStudio/ABP_GuardGaitSource` | Idle SequencePlayer = `/Game/Guard/MotionTransfer/Anims/MT_LookAtPOI_test_relaxed_idle_loop` | Idle SequencePlayer = `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle`；编译并保存加载资产；Jump/Fall/Land/BlendSpace/ControlRig alpha=0 不变 |
| `/Game/Guard/GaitStudio/BS_GuardGaitStand` | Speed==0 样本 0..8（Direction -180..180）= MT idle | 样本 0..8 全部 = `MM_Idle`（保留 22 样本、marker index 9、runtime valid、轴/loop/mirror sync、13 个非零速样本及 dir/speed/rate_scale 等全字段） |

资产文件哈希（SHA-256）：

| 文件 | 修改前 | 修改后 |
|---|---|---|
| `Content/Guard/GaitStudio/ABP_GuardGaitSource.uasset`（396031 B） | `6c451164dce506440e6dad72869c06e2ac57fdd781430cbc0e8cff22c57c9c89` | `4419dfef854f7fe16c76ac6ea23e73eb76ecb8fb93c8cc7a73091edbd8e0a646` |
| `Content/Guard/GaitStudio/BS_GuardGaitStand.uasset`（46350 B） | `9760f3177b8e13efb93b9ae356916436fbd16862e464ca5e92785c3659778e9e` | `adcc4bb5293a56b0f6479be369f0a7cc024d9e12cf6373091395b55ee71ad1ce` |

执行/证据：`Stage/Animation/IdleRescue/Reports/idle_rescue_apply_rescue_1905_apply.json`（ok=true，errors=0）、`Stage/Animation/IdleRescue/Runs/rescue_1905_apply/ledger.json`（applied）、`Stage/Animation/IdleRescue/Work/reports/readback_before.json`、`readback_after.json`、`readback_compare_final.json`、`readback_final.json`。

### 2.2 现有调校元数据维护

- `Saved/GaitStudio/runtime_tuning.json` 仅单字段更新：`assets.idle_clip` `LookAtPOI_test_relaxed_idle_loop` → `MM_Idle`。
- SHA-256：`bc4ab334...c5fc5`（2107 B）→ `bcb6a256b4fde1dee78d89c5ad7fe96d9010ed919ded353e6be13532b4c9ecca`（2082 B）；脚本断言除该字段外所有嵌套字段与值深度一致（`enabled=true`、`crouch`、`jump_overlay=false`、`land_overlay=false`、`calibration` 全保持）。
- 说明：`ThreeBodyHeroGait.inl::LoadTuning()` 实际只读取 `enabled/crouch/jump_overlay/land_overlay`，不读取 `assets.*`；**重进生效靠的是两个资产已编译保存**。元数据同步为避免后续误判 idle 仍来自 MT 片段；备份位于 `Stage/Animation/IdleRescue/Work/backups/runtime_tuning_before_20261222_190504/runtime_tuning.json`，更新记录 `Stage/Animation/IdleRescue/Work/reports/runtime_tuning_update_*.json`。

---

## 3. 写前自审、备份、回滚与安全边界

- 自审记录：`Stage/Animation/IdleRescue/Work/self_audit_idle_rescue.md`。审阅了 `Stage/Animation/IdleRescue` 文档、manifest、apply/run/verify/lib/mock 脚本、最新 GaitStudio 回读与 QA、`threebody` 运行调校读取逻辑；发现并补强：二进制备份、更严格回读比对（原 apply 对 BS 非 idle 仅比 `animation_pkg`、对 CR 仅比 alpha 属性）、膝角上/下限与防 T 姿/弯腰/起步停步/重进验收、日志从最近 `HERO_LOAD_REQUEST` 起读。
- 写前再次核实当前真实状态：probe 与独立回读确认 PIE=false、BS 22 样本（9 个零速仍为 MT idle、marker 9、runtime valid）、ABP idle 仍为 MT idle、ControlRig alpha=0.0；资产哈希与 18:14/18:24 版本相同，未覆盖任何近期改动，也未采用旧快照覆盖现场。
- 备份：`Stage/Animation/IdleRescue/Work/backups/pre_apply_20261222_1905/`（ABP/BS/runtime_tuning 原始字节 + `backup_manifest.json` 含 13 个受控文件 SHA-256）；另有 `pre_relay_20261222/` 只读预备份。
- 回滚演练（离线、真实资产未动）：`Stage/Animation/IdleRescue/Work/rollback_rehearsal/rollback_rehearsal_result.json` —— 真实备份字节恢复演练 3/3 逐字节一致；隔离沙箱运行现有 apply/rollback mock 自测 20/20（apply/幂等/rollback/并发保护），未覆盖旧报告。
- 精确回滚命令（仅在必须回退时、且先退出 PIE）：
  ```powershell
  python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid 11876 --mode rollback --run-id rescue_1905_apply
  ```
  该工具按 ledger before 语义恢复 ABP/BS 并校验哈希；若 apply 后有他人改动会拒绝覆盖（`--force-rollback` 才会强覆盖）。`runtime_tuning.json` 如需回退，使用上述备份文件按哈希恢复。
- 作用域核对：`Stage/Animation/IdleRescue/Work/reports/scope_after_assets.json`（仅 ABP/BS 变化，11 个未变）与 `scope_final.json`（仅 ABP/BS/runtime_tuning 变化，10 个未变，unexpected/missing 均为空）。
- 严格离线自测：`Stage/Animation/IdleRescue/Work/reports/strict_eval_selftest.json` 用真实 QA 数据验证新增严格门槛——基线 `MM_Idle` PASS，修复前 `gaitstudio_v2/final2` 均 FAIL，确认未放宽门槛。
- 未修改：`Source/`、`Config/`、`ThreeBody.uproject`、`Tools/OpenEditor.ps1`、`Tools/ResidentReview/*`、任何原始 `Content` 包（`MM_Idle`、`ABP_Unarmed`、`BS_Idle_Walk_Run`、`MT_*`）、`BS_GuardGaitStand` 非零速样本、蹲姿/跳跃/下落/落地引用、ControlRig/IK 设置、粒子/材质/碰撞/缩放。未编译/Live Coding，未执行 git。

---

## 4. 实机验证（官方 MCP，嵌入 Selected Viewport PIE）

### 4.1 启动/停止与报告

- 我启动/停止的 PIE（仅自己开的）：`start_20261222_190530.json` → `stop_20261222_190803.json` → 重进 `start_20261222_190820.json` → `stop_20261222_190859.json`（均在 `Saved/ResidentReview/pie/`，编辑器 PID 11876 全程存活）。
- 完整验收：`Saved/IdleRescue/20261222_1905/full/report.json` —— **ok=true，20/20 checks PASS，failed_checks=[]**；原始样本 `samples_*.json`，截图 `screenshots/01..08`，日志切片 `logs_slice.log`。第一次运行的原始数据与报告保留在 `full_initial_summary_name_bug/`（物理检查 0 失败，仅我自写汇总脚本必选检查名后缀匹配 bug 导致 ok=False；修正后重跑得到 `full/` 干净报告）。
- 重进验收：`Saved/IdleRescue/20261222_1905/reenter/report.json` —— **ok=true，12/12 checks PASS，failed_checks=[]**；截图 `10..11`。
- 验收脚本：`Stage/Animation/IdleRescue/Work/verify_idle_rescue_full.py`（仅官方 MCP：`IsPIERunning`/`ListWorlds`/`execute_python` 只读采样/`InputToolset.ApplyInput` 注入真实游戏按键/`CaptureGameViewport`；不启停 PIE、不改资产/配置/视口状态；所有运行期 HUD/滚轮/TargetOffset 在 finally 恢复）。

### 4.2 前后站立实测（body `SK_Guard` 世界骨骼，零输入）

| 状态（idle_front 采样） | 骨盆离地(cm) | 膝伸展角 L/R(°) | 球骨离地 L/R(cm) | 脚踝 L/R(cm) | 头顶(cm) | 骨盆晃动(cm) | 速度(cm/s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 基线原生 `MM_Idle`（baseline_20261222_135410） | 102.43 | 156.48 / 158.71 | +0.73 / +0.75 | 9.61 / 9.86 | 170.10 | 0.236 | 0.0 |
| 修复前 `gaitstudio_final3_20261222_185318` | 93.19 | 114.55 / 118.34 | +9.14 / +9.67 | 18.34 / 19.90 | 160.87 | 2.097 | 0.0 |
| **修复后 full idle_front（n=27）** | **102.45** | **156.56 / 158.75** | **+0.74 / +0.75** | **9.61 / 9.87** | **170.11** | **0.221** | **0.0** |
| 修复后 full idle_spawn（n=28） | 102.42 | 156.59 / 158.79 | +0.72 / +0.76 | 9.58 / 9.87 | 170.00 | 0.713 | 0.0 |
| 修复后 full idle_side（n=14） | 102.47 | 156.89 / 158.88 | +0.73 / +0.77 | 9.57 / 9.87 | 170.08 | 0.379 | 0.0 |
| 修复后 松键回站 settled（n=20） | 102.49 | 156.95 / 158.94 | +0.74 / +0.78 | 9.59 / 9.88 | 170.11 | 0.465 | 0.0 |
| 修复后 蹲后再站（n=27） | 102.43 | 156.63 / 158.82 | +0.72 / +0.76 | 9.58 / 9.87 | 170.01 | 0.733 | 0.0 |
| 重进 PIE idle_front（n=27） | 102.46 | 156.68 / 158.88 | +0.73 / +0.76 | 9.61 / 9.86 | 170.16 | 0.679 | 0.0 |

strict 门槛全部满足且不弱于离线门槛：骨盆 99~106cm；膝均值 L/R 150~165°；膝全样本 145~166°（实际 155.79~159.38°，不反弓/不屈蹲）；膝差 ≤15°（实际 2.19°）；球骨均值 ±2.5cm、最坏 ≤3.5cm（实际 0.824）、左右差 ≤2.0cm（0.013）；脚踝 6.5~14cm；头顶 167~176cm；头部微动 0.15~2.5cm（0.72）、手 0.2~6cm（2.72/1.83）、骨盆晃动 ≤1.2cm（0.221）、脚位移 ≤0.6cm（0.083/0.075）、速度 ≤1cm/s（0.0）。防 T 姿/弯腰代理：躯干前倾 4.70°≤15°、手臂下垂角 L/R 14.63/9.50°≤45°、手-上臂 z -55.12/-55.86cm≤-20cm（基线 4.7°、14.5/9.3°、-55/-56cm），无 T 姿/弯腰冲刺站姿。

### 4.3 输入与状态切换（full 报告）

- **零输入站立**：默认出生点、QA 前视、侧视采样均 PASS；`source.anim_instance_class` 全部样本 = `ABP_GuardGaitSource_C`。
- **W 起步**：真实 `ApplyInput` 按 W 1.5s（handled=true）；20 样本最大速度 435.0 cm/s、均值 371.0 cm/s、XY 位移 632.2 cm；日志出现 `role=walk`、`role=run`，随后 `role=idle`；无 fallback。
- **松键后回站**：松键后 0.161s 速度 ≤1cm/s，最终速度 0.0；松键后 27 样本，settled 20 样本严格门槛 PASS（数值见上表）；停步过渡截图 0.35s/0.90s 与停步后正面图正常。
- **显式蹲伏与再站立**：真实 C 按下（handled=true）→ `crouched=True`、capsule half=40、蹲伏 idle 12 样本骨盆 22.89cm（较站立降 79.56cm ≥25cm，crouch 门槛 PASS）、日志 `role=crouch_idle overlay=crouch_idle`；再按 C → `crouched=False`、回站 27 样本严格门槛 PASS、日志回 `role=idle`；无 fallback。
- **运行期恢复**：`restore.restored=true` —— HUD 恢复（hud_hidden=false）、真实滚轮还原相机臂长 740、TargetOffset Z=58、SocketOffset (0,42,0)、CameraLag/Collision/UsePawnControlRotation 默认值保持；未改 FOV/视点/碰撞/缩放。
- **日志/实例**：`HERO_GAIT_READY driver=abp ABP_GuardGaitSource`、`role=idle` 出现；`HERO_GAIT_FALLBACK/HERO_GAIT_MONTAGE_FAIL/HERO_LOAD_ERROR` 均未出现（full logs checks 全 true，roles=`idle/run/walk/crouch_idle`；reenter roles=`idle`，checks 全 true）。

### 4.4 重进 PIE

停止 PIE 后重进新 PIE：默认视角 HUD 正常；`world_time@connect=13.21s`；默认出生点与正面 idle 严格门槛均 PASS（上表）；日志重载 `HERO_GAIT_READY driver=abp`、无 fallback/load error；运行后再次只读回读资产仍为 `MM_Idle`，文件哈希与 apply 后一致。

### 4.5 目视核对（截图）

已目视检查改前 `gaitstudio_final3` 003/004 与改后全部关键截图：修复前双膝明显屈曲内扣、整体下沉、脚部观感悬空；修复后：
- 默认视角（HUD/默认相机）：自然站立；
- 正面近景：直立、双腿自然伸展、双脚落地、手臂下垂、无 T 姿、无弯腰冲刺站姿、裙摆/前襟未见明显穿插异常；
- 侧面近景：躯干直立、膝不反弓、前后脚掌贴地、裙摆自然垂落；
- 停步过渡 0.35s/0.90s 与停步后正面：回站直立、无残蹲/悬空；
- 显式蹲伏：真实深蹲（与站立明显区分）；蹲后再站：恢复自然直立；
- 重进 PIE 默认/正面：与首次修复后一致。

---

## 5. 简明证据索引

- 证据包（含改前/改后关键截图副本、指标汇总与哈希）：`Saved/IdleRescue/20261222_1905/evidence/`
  - `README.md`（简明指标/检查/截图哈希）
  - `metrics_summary.json`、`evidence_manifest.json`
  - 截图：`before_idle_front_gaitstudio_final3.png`、`before_idle_side_gaitstudio_final3.png`、`after_default_view_hud.png`、`after_idle_front.png`、`after_idle_side.png`、`after_stop_transition_0.35s.png`、`after_stop_transition_0.90s.png`、`after_stopped_idle_front.png`、`after_crouch_idle.png`、`after_stand_after_crouch.png`、`reenter_default_view_hud.png`、`reenter_idle_front.png`
- 完整原始报告/样本/日志/截图：`Saved/IdleRescue/20261222_1905/full/`、`Saved/IdleRescue/20261222_1905/reenter/`
- 前序改前基准：`Saved/LocomotionQA/gaitstudio_final3_20261222_185318/`（58/58 PASS 但不设站姿门槛）；更早基线 `Saved/LocomotionQA/baseline_20261222_135410/`
- 离线自审/工具/备份/报告：`Stage/Animation/IdleRescue/Work/`（`self_audit_idle_rescue.md`、`backups/`、`reports/`、`rollback_rehearsal/`、`verify_idle_rescue_full.py` 等）
- 官方 apply/ledger：`Stage/Animation/IdleRescue/Reports/idle_rescue_apply_rescue_1905_apply.json`、`Stage/Animation/IdleRescue/Runs/rescue_1905_apply/ledger.json`
- PIE 启停报告：`Saved/ResidentReview/pie/start_20261222_190530.json`、`stop_20261222_190803.json`、`start_20261222_190820.json`、`stop_20261222_190859.json`

---

## 6. 残余风险与后续（不在本次范围）

1. **构建输入仍指向旧 idle**：`Saved/GaitStudio/asset_plan.json` 与 `Saved/GaitStudio/Tools/build_step2_bs_v2.py` / `build_step3_abp_v2.py` 仍以 `MT_LookAtPOI_test_relaxed_idle_loop` 为 idle 输入；若前序流水线被重跑，会覆盖本次修复。本次按“仅改两个 GaitStudio 资产 + 维护运行调校元数据”的边界**未改**这些构建输入/脚本；后续如重建资产需同步改用原生 `MM_Idle`，或重跑 `Stage/Animation/IdleRescue/Tools/run_ue_idle_rescue.py --mode apply`。
2. **上游重定向站高问题保持原样**：其它 `MT_*` 站立/行走片段仍受 MotionTransfer 重定向骨盆压缩影响（见 `Stage/Animation/IdleRescue/Docs/IDLE_RESCUE.md` §8）；本次只修玩家默认 idle 与 BS 零速样本，非零速样本/蹲姿/跳跃/下落/落地未动。
3. **蹲待机观感**：显式蹲伏沿用既有深蹲片段（骨盆约 22.9cm，视觉为深蹲/跪坐感），本次仅验证蹲伏仍有效且可回站，未修改蹲姿资产。
4. **验证方法边界**：输入为官方 MCP `InputToolset.ApplyInput` 低层键位注入（非物理键鼠）；命中检查/观感以真实 PIE 视口截图与骨骼数据为证据，不宣称网格表面碰撞为零。
5. **最终状态**：PIE 已停（我们启动的两次均已停止），常驻编辑器 PID 11876 保持运行且空闲；未影响其它工作。
