# IdleRescue 执行前离线自审（2026-12-22 18:46~18:56）

> 本文件由接棒执行会话离线编写，仅记录审阅、备份、演练与工具准备；此时**未进行任何 UE 写操作、未 start/stop PIE、未修改资产**。当前只读 `status.py --expected-pid 11876` 显示 PIE 仍在运行、`docs/UE5/GAIT_STUDIO_RESULT.md` 尚未落盘，故按约束等待前序会话交棒。

## 1. 审阅范围

- `Stage/Animation/IdleRescue/README.md`、`Docs/IDLE_RESCUE.md`、`Patches/asset_repair_manifest.json`、`Patches/01_runtime_tuning_idle_clip.patch`
- `Stage/Animation/IdleRescue/Tools/ue_idle_rescue_apply.py`、`run_ue_idle_rescue.py`、`verify_idle_rescue_pie.py`、`idle_rescue_lib.py`、`test_apply_with_mock.py`
- 最新证据：`Saved/GaitStudio/Reports/build_step2_bs_v2.json`、`build_step3_abp_v2.json`、`Saved/LocomotionQA/gaitstudio_final2_20261222_183900/`、`Saved/GaitStudio/runtime_tuning.json`、`Source/ThreeBody/ThreeBodyHeroGait.inl::LoadTuning()`

## 2. 现状核实（离线）

| 项 | 实测/证据 | 结论 |
|---|---|---|
| 编辑器身份/状态 | `status.py --expected-pid 11876`：editorPid=11876，project=E:/Projects/ThreeBody/，pieRunning=true | 前序会话 PIE 占用中，未交棒 |
| `docs/UE5/GAIT_STUDIO_RESULT.md` | 不存在 | 前序正式 UE 任务未收尾 |
| `ABP_GuardGaitSource.uasset` | 396031 B，SHA-256 `6c451164dce506440e6dad72869c06e2ac57fdd781430cbc0e8cff22c57c9c89`，mtime 18:14:00 | 回读报告 Idle SequencePlayer = `MT_LookAtPOI_test_relaxed_idle_loop` |
| `BS_GuardGaitStand.uasset` | 46350 B，SHA-256 `9760f3177b8e13efb93b9ae356916436fbd16862e464ca5e92785c3659778e9e`，mtime 18:24:10 | 22 样本；0..8 Speed=0 全为 MT idle；marker_index=9；runtime valid |
| `runtime_tuning.json` | 2107 B，SHA-256 `bc4ab3349cf82864223c88882e678c70fe7c5525f7506486ec9d1bd7bb2c5fc5`，`assets.idle_clip=LookAtPOI_test_relaxed_idle_loop` | 与 `Baseline/runtime_tuning.prepare.json` 完全一致；`LoadTuning()` 实际读取 enabled/crouch/jump_overlay/land_overlay，不读取 `assets.*`，但作为调校元数据应保持准确 |
| 最新 QA `gaitstudio_final2_20261222_183900` | 采集 58/58 PASS；`pose_samples.csv` idle_front 33 样本：骨盆 93.88cm、膝 116.5/119.8°、球骨 +9.08/+9.62cm（最坏 10.0）、头 161.72cm、骨盆晃动 2.18cm | QA 不设站姿门槛故 PASS，但主角 idle 半蹲确实存在；离线 idle 门槛 12 项 FAIL |
| 基线 `baseline_20261222_135410` idle_front | 骨盆 102.43cm、膝 156.48/158.71°、球骨 +0.73/+0.75cm、头 170.10cm；附加量：躯干前倾 4.7°、手臂下垂角 14.5/9.3°、手-上臂 z -55/-56cm | 原生 `MM_Idle` 为对照基准 |
| 离线组自查 | `offline_verify.json` 53/53 PASS；`mock_apply_selftest.json` 20/20 PASS | 离线包本身通过 |

## 3. 自审发现与补强（不放宽任何门槛）

1. **未覆盖的精确备份**：离线 `apply` 只写 before 语义快照与 ledger，不保存 .uasset 原始字节。
   - 补强：`Work/backup_targets.py` 已备份当前 ABP/BS/runtime_tuning 原始字节并核验 SHA-256，另记录 `Content/Guard/GaitStudio/**` 与 `MM_Idle/ABP_Unarmed/BS_Idle_Walk_Run/MT_LookAtPOI...` 共 13 个文件哈希清单（`Work/backups/pre_relay_20261222/`）。执行前会再次备份最新状态，绝不覆盖旧快照或用旧快照覆盖近期改动。
2. **回滚演练**：`Work/rollback_rehearsal.py` 已离线通过：真实备份字节恢复演练 3/3（沙箱内模拟变更→恢复→SHA-256 字节一致）；隔离沙箱运行现有 `test_apply_with_mock.py` 20/20（apply/幂等/rollback/并发保护），未覆盖离线组旧报告。
3. **apply 回读校验不够严格**：`ue_idle_rescue_apply.py` 对 BS 非零速样本只比对 `animation_pkg`，对 ABP 仅比对 alpha 首节点属性等。
   - 补强：`Work/asset_readback.py` + `Work/compare_readback.py` 做独立只读回读与严格比对：22 样本/9 idle/13 非零速全字段（含完整动画路径）逐项一致、轴/marker/runtime_valid/loop 一致；ABP 4 个 SequencePlayer 中仅 idle 变化、Jump/Land/Fall 保持原路径、ControlRig 节点完整记录与 Alpha Pin=0 不变、BlendSpace 节点不变；原始 `MM_Idle/MT_idle` 文件哈希不变。
4. **验收门槛缺口**：离线 `idle_rescue_lib.py` 膝角只有下限 148°、没有反弓上限；且 `verify_idle_rescue_pie.py` 不测 W 起步/松键回站、重进、默认/正面/侧面/停步截图与 T 姿/弯腰代理。
   - 补强：`Work/verify_idle_rescue_full.py` 保留原离线门槛且新增更严格门槛：骨盆 99~106cm、左右膝均值 150~165°、全样本膝角 145~166°（防半蹲/反弓）、球骨均值 ±2.5cm（最坏≤3.5）、脚踝 6.5~14cm、头顶 167~176cm、头部自然微动与稳定阈值、静止速度≤1cm/s；另有防 T 姿/弯腰代理（躯干前倾≤15°、手臂下垂角≤45°、手低于上臂≥20cm；基线分别 4.7°、14.5/9.3°、55/56cm）。覆盖零输入站立、W 持续输入起步、松键回站、C 显式蹲伏/再站、截图、日志与实例检查、运行期机位/HUD/滚轮恢复；`reenter` 模式覆盖停止再进 PIE 后持久化验证。
5. **日志切片口径**：已修正为从最近 `HERO_LOAD_REQUEST` 起读取，避免漏掉 PIE 启动早期 `HERO_GAIT_READY driver=abp role=idle`。
6. **调校元数据维护**：`Work/update_runtime_tuning.py` 仅把 `assets.idle_clip` 单行替换为 `MM_Idle`，备份+哈希校验+断言其它所有字段深度相等；不会用旧补丁覆盖未来变化。资产保存本身保证重进生效，元数据同步避免误导。
7. **上游/重建风险**：`Saved/GaitStudio/asset_plan.json`（idle 仍列 MT 片段）与 `build_step2_bs_v2.py/build_step3_abp_v2.py` 若被重新运行会把 idle 改回 MT；本任务按边界不改构建输入/脚本，只在结果报告中记录该残余风险。`MT_*` 上游重定向站高问题保留为后续事项。

## 4. 接棒门槛（必须同时满足）

1. `docs/UE5/GAIT_STUDIO_RESULT.md` 已落盘且内容完整、短时间大小/mtime 稳定；
2. `python Tools/ResidentReview/status.py --expected-pid 11876 --json` 显示 `editorPid=11876`、`projectDirectory=E:/Projects/ThreeBody/`、`pieRunning=false`、`pieWorldCount=0`；
3. 确认前序会话收尾结束、编辑器空闲后，才作为唯一操作员开始：再次备份 → probe → apply → 严格回读/作用域/调校元数据 → start PIE → full 实机验收 → stop PIE（仅自己开的）→ reenter 实机验收 → stop PIE（仅自己开的），保持同一编辑器 PID 11876 常驻。

若等待超过 20 分钟仍未同时满足，则停止在只读状态报告，不做任何 UE 改动。
