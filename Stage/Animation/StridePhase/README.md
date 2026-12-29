# Stage/Animation/StridePhase · 动捕步态相位 / 支撑期滑速分析与 UE5.9 Sync Marker 资产层增强（离线准备）

> 独占目录 `Stage/Animation/StridePhase/`。本阶段仅离线准备与校验：**未操作/启动 UE、未使用 UE MCP、未编译/Live Coding、未进入 PIE、未修改现用 `Source/Content/Script/Config/Tools`、未触碰其它阶段/会话、未改系统、未读凭据、未上传、未付费、未执行 git 清理/提交**。所有 UE 内应用与 PIE 验证由后续常驻编辑器会话执行。

## 结论速览

- 实测 20 条 MotionTransfer 输出：7 条干净移动循环（walk / crouch_walk / sprint / Run FL,FR,BL,BR）全部 **4 拍**、8 次左右交替落地，周期 0.50–1.025 s，步频 117–240 spm；其余 13 条静止或非周期片段不加标记。
- 支撑期残差（自然回放）：LookAt walk 足尖 ~14–15 cm/s（踝 ~24–25）；crouch 27–35（踝 55–62）；Run FL/FR 35–45（踝 87–98）；Run BL/BR 14–23（踝 24–41）；sprint 41–108（低置信，仅 2–4 内部帧）。
- 当前 7 条虽同为 4 拍、不会出现 180° 反相，但起点相位相差最多约 0.22 周期（`walk↔Run BL/BR` 归一化相位 RMS **81.3°**）；推荐计划 15 对片段加 `L_Foot/R_Foot` 标记后相位 RMS **45.35° → 9.76°**，最坏接触不一致 **0.48 → 0.24**。后续若新增不同拍数（如 3 拍）片段，标记模式 `[L,R]*N` 在 UE5.9 下仍循环兼容，归一化同步则会漂移一整圈。
- **更值钱的步态/映射调整**（量化证据见 `Reports/gait_adjustments.json`）：
  1. 当前 GaitStudio map 的 `run_fr/run_bl/run_br` 回退为正向 sprint，方向误差 45°/135°，预测足尖残差 346.9 / 849.0 / 857.3 cm/s；改用已存在的 `MT_M_Relaxed_Run_Loop_{FR,BL,BR}` 后降为 44.7 / 1.9 / 4.2 cm/s，BS 平均足尖残差 353.91→199.88 cm/s。
  2. `run_f` 用 723 cm/s sprint 回退到 435 行，RateScale 0.6015 被下限 0.75 截断（足尖残差 54.3 cm/s；0.668× 支撑匹配可降到 10.2 但步频变慢）；等待/纳入另一会话的正向慢跑输出（`--extra-report-dir --assign run_f=...` 自动纳入）。
  3. `crouch_idle` 当前误指移动的 `LookAtPOI_test_crouch_loop`（232.44 cm/s）→ 推荐计划已禁用并需干净静止蹲 idle；`crouch_walk` 推荐回退 `LookAtPOI_test_crouch_loop`。
  4. Run FL/FR（0.725 s，165.5 spm）与 BL/BR（0.650 s，184.6 spm）同根速但步频/滑速不对称，可选支撑匹配 RateScale≈1.24–1.25，需 PIE 目视确认。
- 方案完全资产层、无运行时姿态系统/C++/反射/持久布局改动：对现有 `MT_*` 原地加 Sync Marker（最小改动）、或复制到 `/Game/Guard/StridePhase/Anims/MT_*_SP` 后加标记（原始资产零改动，可选重绑 `BS_GuardGaitStand`）、或实验性裁剪副本（默认不需要，当前均为 4 拍已证明无需裁剪）。全部支持账本回退与幂等重跑。

## 快速命令

```powershell
# 离线重新分析与生成计划（写 Stage/Animation/StridePhase/Reports 与 Selection/stride_plan.json）
python Stage\Animation\StridePhase\Tools\StridePhase\stride_analyze.py
# 自动纳入后续新输出（可重复 --extra-report-dir / --assign）
python Stage\Animation\StridePhase\Tools\StridePhase\stride_analyze.py --extra-report-dir Saved\MotionTransfer\Reports\<run_id> `
  --assign run_f=<clip_id> --assign crouch_idle=<clip_id> `
  --out-dir Stage\Animation\StridePhase\Reports\with_extra --plan-out Stage\Animation\StridePhase\Selection\stride_plan_with_extra.json
# 离线单测 + 综合校验（75/75 PASS，无 UE）
python Stage\Animation\StridePhase\Tools\StridePhase\test_gait_metrics.py
python Stage\Animation\StridePhase\Tools\StridePhase\verify_offline.py
```

后续在**唯一常驻编辑器** Python 执行器内（模块调用，不重启/不重开/不编译）：

```python
import sys
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/StridePhase/Tools/StridePhase")
import ue_stride_sync as sp

print(sp.run("probe"))                            # 只读检查 API/资产/计划/BS
r = sp.run("apply", mode="markers_inplace")       # 方案A：现有 MT_* 原地加 56 个标记
print(r["run_id"], r["ok"], r["errors"])
print(sp.run("verify", run_id=r["run_id"]))       # 回读标记/曲线/根开关/BS sample_index_with_markers
# sp.run("rollback", run_id=r["run_id"])          # 回退：清空标记并核对曲线/根开关，不删 MT_*

# 方案B（不改原始 MT_*）：副本到 /Game/Guard/StridePhase/Anims/MT_*_SP，可选重绑已存在的 BS
# r = sp.run("apply", mode="duplicate", rebind_blendspace="/Game/Guard/GaitStudio/BS_GuardGaitStand")
```

## 交付物

- 文档：`Docs/StridePhase.md`（完整分析、引擎依据、模式/回退、收益/风险、后续 PIE 验证清单）
- 工具：`Tools/StridePhase/{gait_metrics,stride_analyze,ue_stride_sync,offline_mock_unreal,test_gait_metrics,verify_offline}.py`
- 数据/计划：`Selection/stride_plan.json`
- 离线报告：`Reports/{analysis_summary,clip_metrics,bs_current_plan,bs_recommended_plan,pair_sync_metrics,gait_adjustments,gaitstudio_role_overrides_suggested,offline_verify}.json` + `clip_metrics.csv` / `bs_*_samples.csv`

## 状态与未验证项

- 离线校验：`Reports/offline_verify.json` **75/75 PASS**（真实 20 条报告指标、UE5.9 头文件/源码 API 与语义、受保护文件 16+2 哈希、11 项单测、模拟 UE 原地/副本+重绑/裁剪副本/回退演练）。
- **未执行**：任何 UE 资产加载/保存/应用、BlendSpace/ABP 构建、PIE 视觉/脚滑/帧时/显存、git 提交/清理。`trim_duplicate` 依赖的 `UAnimDataController` Python 暴露与切片逻辑为实验性，未实机验证；失败会自动删除副本并清理本轮标记，不破坏源资产。
- 已知关键风险：BS 中所有有标记样本必须模式循环兼容（否则引擎整体关闭 marker sync，`verify` 会报 `sample_index_with_markers == -1`）；`markers_inplace` 保存会改变 `MT_*` uasset 字节（有备份，回退为语义回退）；标记不修复源片段支撑滑移/方向错配/蹲伏映射，需结合 `Reports/gait_adjustments.json` 与 GaitStudio 映射覆盖一起验证。
