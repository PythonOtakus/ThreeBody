# IdleRescue · 玩家 idle 半蹲离线诊断与最小资产修复方案

> **阶段边界（必须遵守）**：本阶段仅写入 `Stage/Animation/IdleRescue/`。**未执行**任何 UE 编辑器/独立窗口启动或操作、**未使用** UE MCP、**未编译** UE/C++/Live Coding、**未进入** PIE、**未修改**现用 `Source/`、`Content/`、`Config/`、`Tools/`、`Saved/` 或 `.uproject`、**未触碰**其它会话/常驻编辑器、**未改系统**、**未上传项目**、**未读凭据**、**未付费**、**未执行 git 清理/提交**。所有 UE 内操作与实机验收均由后续调度会话按本文执行；因此**未实机验证**，不声称实机通过。

## 1. 结论

玩家主角 idle **确实是半蹲**（不是测试误判）：

| 指标（idle_front，Body `SK_Guard` 世界骨骼） | baseline `MM_Idle`（实测正常） | gaitstudio v1 `17:57` | gaitstudio v2 `18:16`（当前） | 判定 |
|---|---:|---:|---:|---|
| 骨盆相对地面高度（均值） | **102.43 cm** | 94.64 cm | **92.61 cm** | v2 低 **9.82 cm** |
| 膝伸展角 左 / 右（180°=伸直） | **156.48° / 158.71°** | 134.53° / 132.60° | **112.17° / 116.82°** | v2 屈曲多 **44.31° / 41.89°** |
| 球骨离地 左 / 右（均值） | **+0.73 / +0.75 cm** | -1.36 / -1.51 cm | **+9.13 / +9.77 cm** | v2 双脚球骨悬空约 9~10 cm |
| 脚踝离地 左 / 右（均值） | 9.61 / 9.86 cm | 7.15 / 6.98 cm | 18.51 / 19.93 cm | v2 脚踝抬高约 9~10 cm |
| 头顶离地（均值） | 170.10 cm | 162.29 cm | 160.45 cm | v2 矮 9.64 cm |
| 骨盆 2s 最大晃动 | 0.236 cm | 2.093 cm | 3.670 cm | v2 严重失稳 |
| 头部最大晃动 | 0.759 cm | 4.890 cm | 4.383 cm | v2 摇摆过大 |
| 帧图观感（003/004） | 站立、双脚自然分开、腿直 | 已屈膝半蹲 | 双膝明显弯曲内扣、髋后坐下沉 | 见 `Reports/image_evidence.json` |

**根因（真实数据指向）**：GaitStudio 当前 idle 使用的重定向片段 `MT_LookAtPOI_test_relaxed_idle_loop` **自身站高被压缩**——MotionTransfer 输出 ground truth 为骨盆 90.39 cm（原生 102.43 cm，低约 12 cm）、`foot_l/foot_r` 16.31/17.31 cm、`ball_l/ball_r` 8.53/8.82 cm。GaitStudio PIE 源骨骼（idle pelvis 93.4 cm、ball 9.4/9.8 cm）与 Body QA（92.61 cm、ball 9.13/9.77 cm）都与片段数据一致。**不是曲线问题，也不只是 FootIK 开关问题**：

- **曲线**：该 idle 片段只有 `DisableFaceOverride` / `face__*` 表情曲线，没有 `contact_l/r`、`phase` 或 pelvis/腿修正曲线；PIE 中 `contact_l/r=0`、`DisableFaceOverride=1`。
- **ControlRig / FootIK**：v1（`alpha=1`，FootIK 开启）双球骨被压到 -1.36/-1.51 cm、骨盆 94.64 cm、膝 134.5/132.6°，**仍然半蹲**；v2（`alpha=0`，`build_step3_abp_v2.py` 为防跑步摆脚被钉地而关闭）暴露片段原始状态：球骨 +9.1~9.8 cm、膝 112/117°。**关闭 FootIK 不是根因，也不应简单把 alpha 全局恢复为 1**。
- **蹲姿是否被误当站姿**：否。真实蹲伏仍存在：v2 `crouch_walk_back` 的 Body 骨盆均值 48.63 cm（相对站立 92.61 cm 下降 44 cm，胶囊半高 40 cm），走 `DefaultSlot` 原生 Montage，与本次 idle 修复互不影响。
- **上游系统性问题（本阶段不改）**：MotionTransfer 重定向后的**所有站立类片段**骨盆都在 87.6~90.7 cm（`LookAtPOI_test_relaxed_idle_loop` 90.39、`M_Neutral_Stand_Idle_Break_v01` 89.89、gesture 系列 90.5~90.7、avoid idle 87.6~89.0）。重定向器 `RTG_UEFN_to_Manny` 为 `duplicate_repointed`，目标 IK Rig 被指定为项目 FootIK Rig `IK_SKM_Manny_Simple`（含 FBIK 参数、无 `calf_correctiveRoot` 链），而官方模板目标 `IK_UE5_Mannequin_Retarget` 含 `calf_correctiveRoot_l/r` 与 `PinToInput`；root 轨道已移除且 root lock ZERO、root 采样全 0。**强嫌疑：目标 IK Rig 替换导致 pelvis/腿链平移缩放未还原 Manny 站高**——需后续在 UE 侧重跑重定向验证（见 §8），本包不动它。

**修复（最高优先级、最小改动）**：在常驻 UE 内仅改**已新建的 GaitStudio 资产本身**（不动源资产/不改源码/无新插件/不重启编辑器）：

1. `/Game/Guard/GaitStudio/ABP_GuardGaitSource`：把 Idle 的 `AnimGraphNode_SequencePlayer` 从 `MT_LookAtPOI_test_relaxed_idle_loop` 还原为**本项目实测正常的原生** `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle`；保持 `MM_Jump`、`MM_Land`、`MT_M_Relaxed_Jump_Loop_Fall`、`BS_GuardGaitStand` 引用与 ControlRig `alpha=0` 不变。
2. `/Game/Guard/GaitStudio/BS_GuardGaitStand`：把 **Speed==0 的 9 个样本**（Direction -180..180）的动画改为原生 `MM_Idle`；保留 direction/speed/rate_scale=1.0、其余 **13 个** walk/run/sprint 样本、轴 Direction[-180,180]×Speed[0,900]、loop/marker_based_sync/`sample_index_with_markers=9`/runtime data valid。
3. 可选元数据补丁：`Saved/GaitStudio/runtime_tuning.json` 的 `assets.idle_clip` → `MM_Idle`（C++ `LoadTuning()` 不读取 `assets.*`，不影响运行行为；见 `Patches/`）。

**为什么不用 ABP 副本**：`Source/ThreeBody/ThreeBodyHeroGait.inl` 的 `GaitAbpAssetPath()`/`GaitAbpClassPath()` 硬编码 `/Game/Guard/GaitStudio/ABP_GuardGaitSource(.ABP_GuardGaitSource_C)`（约 56~63、216~217 行），且 `LoadTuning()` 不读取 `assets.source_abp_*`。新建副本无法在“不改源码、不编译、不重启”的条件下切换，因此只改已新建的 GaitStudio 资产本身。

## 2. 量化验收阈值（由 baseline 真数据推导；须实机确认）

离线工具：`Tools/idle_rescue_lib.py::THRESHOLDS`。基线为 `baseline_20261222_135410` 的 `MM_Idle`，当前失败样本为 `gaitstudio_v2`；阈值留出合理余量。**这些是离线门限，实机首轮后可按实测分布再收紧，但不能把离线 PASS 当成实机通过。**

| 检查项（Body 骨骼，无输入 idle） | baseline | v1 | v2 | 阈值 |
|---|---:|---:|---:|---|
| 骨盆相对地面均值 | 102.43 | 94.64 | 92.61 | **99.0 ~ 106.0 cm** |
| 左膝伸展角（180=直） | 156.48° | 134.53° | 112.17° | **≥ 148.0°** |
| 右膝伸展角 | 158.71° | 132.60° | 116.82° | **≥ 148.0°** |
| 左右膝伸展角差 | 2.23° | 1.93° | 4.65° | **≤ 15.0°** |
| 左/右球骨离地均值 | +0.73/+0.75 | -1.36/-1.51 | +9.13/+9.77 | **各 -2.5 ~ +2.5 cm** |
| 球骨最坏离地/穿地幅度（全样本） | 0.82 | 1.62 | 10.00 | **≤ 3.5 cm** |
| 左右球骨高度差 | 0.01 | 0.15 | 0.65 | **≤ 2.0 cm** |
| 左/右脚踝高度（辅助） | 9.61/9.86 | 7.15/6.98 | 18.51/19.93 | **各 6.5 ~ 14.0 cm** |
| 头顶相对地面 | 170.10 | 162.29 | 160.45 | **167.0 ~ 176.0 cm** |
| 头部最大晃动（2~2.5s） | 0.759 | 4.890 | 4.383 | **0.15 ~ 2.5 cm**（自然呼吸/不僵死、不过晃） |
| 左右手最大晃动 | 2.877/2.035 | 4.115/3.298 | 4.400/3.617 | **各 0.2 ~ 6.0 cm** |
| 骨盆最大晃动 | 0.236 | 2.093 | 3.670 | **≤ 1.2 cm** |
| 左/右脚最大位移 | 0.090/0.081 | 0.229/0.254 | 0.593/0.698 | **各 ≤ 0.6 cm** |
| 静止速度 | 0.0 | 0.0 | 0.0 | **≤ 1.0 cm/s** |

蹲伏回归门限（可选 C 测试；v2 真蹲体感/数据：骨盆 48.63 cm，较站立降 44 cm）：蹲伏骨盆均值 **≤ 70.0 cm** 且相对站立下降 **≥ 25.0 cm**，`is_crouched=true`，日志出现 `HERO_GAIT driver=abp role=crouch_idle` 且无 fallback。

离线自测结果（真实 QA 数据，`Reports/threshold_selftest.json`）：**baseline PASS 18/18**，**gaitstudio v1 FAIL 6 项**（骨盆/双膝/头顶/头部晃动/骨盆晃动），**gaitstudio v2 FAIL 12 项**（骨盆/双膝/球骨×3/脚踝×2/头顶/头部晃动/骨盆晃动/右脚稳定）；我们离线算出的 sway 与 QA 原始 `analysis.json` 数值一致（≤0.02 cm）。

## 3. 交付物

| 路径 | 作用 |
|---|---|
| `Reports/idle_pose_metrics.json` | 三套 `pose_samples.csv` 的 idle 量化与阈值判定 |
| `Reports/threshold_selftest.json` | 阈值自测（真实数据断言 11/11 + MT 片段证据） |
| `Reports/root_cause_report.json` | 根因证据汇总（片段 ground truth、图片、曲线/ControlRig 排除、重定向器嫌疑、证据文件哈希） |
| `Reports/image_evidence.json` | baseline/v1/v2 的 003/004 图片哈希、尺寸与目视评估 |
| `Reports/offline_verify.json` | 离线综合自查结果（语法、脚本运行、阈值、补丁、安全扫描、只读证据） |
| `Tools/idle_rescue_lib.py` | 共享几何/指标/阈值库（离线与 PIE 共用） |
| `Tools/diagnose_idle_pose.py` / `verify_idle_metrics.py` / `build_root_cause_report.py` / `snapshot_inputs.py` | 离线复算与证据生成 |
| `Tools/ue_idle_rescue_apply.py` | **编辑器内**资产修复脚本（probe/apply/rollback；只改 ABP/BS 两个 GaitStudio 资产） |
| `Tools/run_ue_idle_rescue.py` | **宿主机**官方 MCP 运行器（校验常驻编辑器 PID/项目；PIE 运行时拒绝写模式） |
| `Tools/verify_idle_rescue_pie.py` | **宿主机**官方 MCP 只读实机验收工具（idle 量化 + 日志 + 可选 C 蹲伏回归） |
| `Tools/offline_verify_idle_rescue.py` | 综合离线自查（不接触 UE/MCP/编译/PIE/git；53/53 PASS） |
| `Tools/test_apply_with_mock.py` | 假 `unreal` 模块离线自测 apply/幂等/rollback/并发保护（20/20 PASS，不碰真实资产） |
| `Patches/asset_repair_manifest.json` | 机器可读资产补丁规格：允许改/必须保留/期望回读/阈值/回滚 |
| `Patches/01_runtime_tuning_idle_clip.patch` + `expected/` | 可选元数据最小文本补丁与期望文件 |
| `Baseline/prepare_snapshot.json` | 准备时现用输入哈希快照（证明本阶段未动现用源码/源资产） |

## 4. 后续调度会话执行步骤（本阶段未执行）

> 前置：使用**唯一常驻编辑器**；严禁重启/关闭编辑器、严禁新开独立游戏窗口；全部写操作经官方本地 MCP（`Tools/ResidentReview/resident_mcp.py`，`http://127.0.0.1:8000/mcp`，校验 PID 与项目目录）。编辑器 PID 以当前实际为准（旧记录 11876），下面用 `<PID>` 表示。

### 4.1 只读 probe（确认当前资产状态；PIE 运行中也允许）
```powershell
cd E:\Projects\ThreeBody
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode probe
```
查看 `Stage/Animation/IdleRescue/Reports/idle_rescue_probe_<run_id>.json`：确认 BS 22 样本、9 个 Speed==0 样本、marker index 9；ABP 序列播放器 = [idle, jump, fall, land]、ControlRig alpha=0；记录 `would_change`。

### 4.2 apply 前先退出 PIE（若正在 PIE）
调度会话用既有 `Tools/ResidentReview/stop_pie.py --expected-pid <PID>`（或当前既有关闭 PIE 流程）；不要结束/重启编辑器。本工具自身检测到 PIE 也会拒绝 apply。

### 4.3 应用最小资产修复（仅改 2 个 GaitStudio 资产）
```powershell
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode apply
```
- 成功后记录报告 `Reports/idle_rescue_apply_<run_id>.json` 与账本 `Runs/<run_id>/ledger.json`（含 before/after 快照与文件 sha256）。
- 期望回读：BS `num_samples=22`、`idle_indices=[0..8]` 全部 `MM_Idle`、`sample_index_with_markers=9`、runtime data valid、13 个非 idle 样本逐项等于 before；ABP idle=`MM_Idle`、jump=`MM_Jump`、land=`MM_Land`、fall=`MT_M_Relaxed_Jump_Loop_Fall`、ControlRig alpha=0；`ok=true`。
- 若当前资产已被其它会话改成已修复状态，脚本识别 `already_applied=true` 且不写盘；若结构异常则安全失败/不改盘并报告。
- 可选元数据补丁（不应用不影响运行）：用 `Patches/01_runtime_tuning_idle_clip.patch` 修改 `Saved/GaitStudio/runtime_tuning.json`（注意：该文件可能被另一会话后续重建覆盖）。

### 4.4 重新进入嵌入 Selected Viewport PIE（同一编辑器）
```powershell
python Tools\ResidentReview\start_pie.py --expected-pid <PID> --wait-world 30
```

### 4.5 实机验证（只读采样 + 可选 C 蹲伏回归；C 会在 finally 再按一次恢复）
```powershell
python Stage\Animation\IdleRescue\Tools\verify_idle_rescue_pie.py --expected-pid <PID> --with-crouch
```
- 输出目录默认 `Stage/Animation/IdleRescue/Reports/pie_idle_rescue_<stamp>/`：`report.json`、`samples_idle.json`、`samples_crouch.json`（连接后默认先 `--settle 1.0` 秒等 PIE 稳定再采样）。
- 工具只做：官方 MCP `IsPIERunning`/`ListWorlds` 检查（无 PIE 直接拒绝，不启动 PIE）、`execute_python` 只读采样 `HeroNext_Body`/`HeroNext_Source`、读取 `Saved/Logs/ThreeBody.log` 尾部；`--with-crouch` 通过官方 `InputToolset.ApplyInput` 注入 C 键按下/恢复。不保存任何资产。
- 通过条件：§2 全部 idle 阈值 PASS；`source_anim_instance_abp=ABP_GuardGaitSource_C`、mode Blueprint、`log_driver_ready_abp`、无 `HERO_GAIT_FALLBACK`/`HERO_GAIT_MONTAGE_FAIL`、日志见 `role=idle`；可选蹲伏检查 PASS。
- 可另行运行既有截图/全量回归（由调度决定；注意另一会话正在更新 QA 工具）：
  ```powershell
  python Tools\LocomotionQA\locomotion_qa.py --expected-pid <PID> --tag idle_rescue
  ```
  查看 003/004 idle 正/侧图确认直立、膝直、双脚落地、裙摆/布料无穿插。离线补充分析可复用 `Stage/Animation/GaitStudio/Tools/GaitStudio/gait_analyze.py`（只读）。

### 4.6 退出 PIE 并记录
调度会话按既有 `Tools/ResidentReview/stop_pie.py --expected-pid <PID>` 退出 PIE；确认常驻编辑器 PID 未变。

### 4.7 回滚（如观感/回归不达标）
先退出 PIE，然后：
```powershell
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode rollback --run-id <apply_run_id>
```
- 脚本按 `Runs/<run_id>/ledger.json` 的 before 快照恢复 BS 0 速样本动画与 ABP idle 序列播放器，compile/save/reload 并回读比对。
- 并发保护：若 apply 之后两个资产文件 sha256 与账本 after 不一致（其它会话又改过），rollback 默认拒绝；确认必须回滚时才用 `--force-rollback`（会覆盖他人改动）。

## 5. 官方 MCP 通道与 API 依据

- 客户端：`Tools/ResidentReview/resident_mcp.py`（只读引用，不改）。连接 `http://127.0.0.1:8000/mcp`，握手后校验 `instance.processId == <PID>` 与 `projectDirectory == E:/Projects/ThreeBody`，否则拒绝。本包不启动/重启/结束任何进程。
- 工具集：`EditorToolset.EditorAppToolset.IsPIERunning`、`SceneCaptureToolset.SceneCaptureToolset.ListWorlds`、`editor_toolset.toolsets.python_scripting.PythonScriptingTools.execute_python`、`InputToolset.InputToolset.ApplyInput`。
- 编辑器 Python 内 API（均已在引擎 5.9 头文件/既有成功报告核对）：
  - `unreal.AnimationLibrary/AnimationBlueprintLibrary.get_nodes_of_class(abp, unreal.AnimGraphNode_SequencePlayer)`（既有 `build_step3_abp_v2.py` / `probe_abp_edit.py` 已成功读写节点并 compile/save）。
  - `unreal.BlendSpaceController.ReplaceSampleAnimation(SampleIndex, Animation, bSetupUndoRedo=False, bPrintPythonCommand=False)`（头文件 `BlendSpaceController.h`；`probe_ue2_latest.json` 已确认 `bs_controller_methods` 含 `replace_sample_animation`）。
  - `unreal.BlendSpace.get_controller()` / `unreal.BlendSpaceScriptingLibrary.get_controller(bs)`；`get_sample(i)` / `get_num_samples()` / `get_sample_index_with_markers()` / `is_runtime_data_valid_for_sample_count()`（既有 `build_step2_bs_v2.py` 已成功回读 22 样本）。
  - `unreal.BlueprintEditorLibrary.compile_blueprint(abp)`、`unreal.EditorAssetLibrary.save_loaded_asset(asset, False)`（既有 v2 构建脚本已成功）。
  - PIE 检测：`unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world() is not None`（引擎 `UnrealEditorSubsystem.cpp`：有 PIE 时返回 PIE world，否则返回 nullptr）。
- 本包没有修改 `Tools/ResidentReview/resident_mcp.py`；`run_ue_idle_rescue.py`/`verify_idle_rescue_pie.py` 通过 `sys.path.insert` 只读复用它。

## 6. 客户端/资产状态注意事项（与另一会话并行）

- 本阶段期间检测到 GaitStudio 资产与 QA 工具正被另一会话继续修改：`BS_GuardGaitStand.uasset` 于 18:24:10 被 `build_step2_bs_v2.py` 重存（22 样本不变，run_f 改为 sprint@0.75，哈希变为 `9760f317...`，与当前账本一致）；`Tools/LocomotionQA/qa_analysis.py` 在 18:38 左右被更新。**修复脚本不硬编码资产旧哈希**：apply/rollback 均以运行时读取的 before 快照为准，并要求 BS 结构在修改前后保持一致；`Runtime_tuning` 与资产索引若有变化会被记录/回读校验。
- 本次仅修改运行时的 idle/BS 0 速行；另一会话可继续其运动改动。若其重新运行 `build_step2_bs_v2.py`/`build_step3_abp_v2.py` 会把 idle 改回 `MT_LookAtPOI_test_relaxed_idle_loop`，届时重跑本包 `--mode apply` 即可恢复（或请其采用 `asset_repair_manifest.json` 的 idle 规则）。
- 建议后续把 `Saved/GaitStudio/asset_plan.json` 构建输入里的 idle 角色改为原生 `MM_Idle`（需另一会话在其资产流水线中处理；本阶段不改其文件）。

## 7. 已知风险与未验证项（如实）

1. **未实机验证**：本阶段未运行 UE/PIE；`MM_Idle` 在 GaitStudio ABP（ControlRig alpha=0，而非 baseline 的 alpha=1）下的实际脚底/球骨高度可能略不同于 baseline；阈值已留 ±2.5cm 球骨余量，必须由 §4.5 实测确认。若实测球骨略超阈值，优先保持 alpha=0（不破坏跑步摆脚），再评估状态化 FootIK 或上游重定向修复，不直接全局恢复 alpha=1。
2. **UE Python 细节风险**：`replace_sample_animation` 以位置参数 `(idx, anim, False, False)` 调用（失败会回退 2 参数/关键字），成功返回 bool；`get_nodes_of_class` 和 compile/save 模式已在既有编辑器报告成功，但 apply/rollback 脚本本身**尚未在 UE 运行时执行**，首次执行请先 `--mode probe`，并保留失败报告/账本（失败会恢复内存修改，不保存半成品）。
3. **并发改动**：另一会话可能在同一时间重存 GaitStudio 资产或重进 PIE；写模式在检测到 PIE 时拒绝，rollback 校验 after 哈希防覆盖；若 apply 中资产被他人同时保存，结果报告会暴露回读/哈希异常，按报告与账本处理。
4. **上游重定向系统性问题**：所有 `MT_*` 站立片段骨盆约 88~91cm 的问题仍存在；本包只还原了 idle 与 BS 0 速行，走/跑等 GaitStudio 样本的观感/落脚仍受其影响（非本阶段任务）。彻底修复应在 MotionTransfer 侧恢复官方目标 IK Rig/骨盆缩放后重跑并全量复测。
5. **验证工具依赖日志格式**：`verify_idle_rescue_pie.py` 依赖 `HERO_LOAD_REQUEST` 之后的 `HERO_GAIT_*` 日志切片；若另一会话改日志格式，实例检查仍有效但日志项可能误报，需按当时日志调整。

## 8. 上游 MotionTransfer 修复线索（后续，不在本包执行）

1. 核对 `RTG_UEFN_to_Manny` 目标 IK Rig：模板 `RTG_UEFN_to_UE5_Mannequin` 的 target 为 `IK_UE5_Mannequin_Retarget`（含 `calf_correctiveRoot_l/r`、`PinToInput`），现有重定向器被 repoint 到 `IK_SKM_Manny_Simple`（FootIK/FBIK rig，含 `bAllowStretch`/`GlobalPullChainAlpha`/`Free`）。尝试恢复官方 target IK rig 或按引擎 IK Retargeter 的 Pelvis Motion/FK Chain 设置重新配置，重跑单条 `LookAtPOI_test_relaxed_idle_loop` 验证：输出骨盆 ~102cm、ball ~0~2cm、膝伸展 ~156°（与原生 MM_Idle 同量级），再决定是否全量重跑并用 GASP idle 替换；在此之前以原生 `MM_Idle` 为默认站姿。
2. 重跑后需重新生成 `BS_GuardGaitStand` 与 `ABP_GuardGaitSource`（或仅 idle 样本）并跑同一实机验收工具与 LocomotionQA 滑步/落脚回归。
