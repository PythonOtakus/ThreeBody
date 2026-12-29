# 离线验证结果汇总（纯离线，无 UE 进程）

所有验证仅使用只读字节解析、项目既有实机报告 JSON 与内存 mock。复现命令见 `README.md`。

## 1. 与既有实机证据比对 — `Reports/offline_vs_live_validation.json`

| 项目 | 样本 | 实测最大误差 | 校验门槛/性质 | 结果 |
|---|---:|---:|---|---|
| `probe_facing.json` 位置（4 片段 × 5 帧 × 10 骨） | 200 点 | 0.007764 cm | `< 0.02 cm` | PASS |
| `probe_facing.json` pitch / yaw | 200 点 | 0.004963° / 0.00498° | `< 0.1°` | PASS |
| `measure_candidates.json` root 净位置 | 23 条 | 0.000041 cm | `<= 0.02 cm` | PASS |
| `measure_candidates.json` root 路径长 | 23 条 | 0.000236 cm | `<= 0.05 cm` | PASS |
| `measure_candidates.json` root 旋转 | 23 条 | 0.0° | `<= 0.1°` | PASS |
| `measure_candidates.json` root 最大 XY 偏移 / 均速 | 23 条 | 0.000311 cm / 0.004287 cm/s | 仅汇总记录（不单独设失败门槛） | PASS（failures 空） |
| `measure_candidates.json` 骨盆均/最小/最大高度与 XY 跨度 | 23 条 | 0.000550 cm（各分项 ≤0.00055） | 仅汇总记录 | PASS（failures 空） |
| `measure_candidates.json` 骨盆/双足/双球首尾接缝（seam） | 23 条 | 0.000530 cm | `<= 0.02 cm` | PASS |
| `measure_candidates.json` 93 骨 full_pose_seam max / avg | 23 条 | 0.000477 / 0.000499 cm | 仅汇总记录 | PASS（failures 空） |
| `measure_candidates.json` 足均/最小/最大高度 | 23 条 | 0.000544 cm（各分项 ≤0.000544） | 仅汇总记录 | PASS（failures 空） |
| `measure_candidates.json` contact_l/r 占空比与接触区间 | 23 条 | 0.0 | 占空比 `<= 0.0002`；区间逐一相等 | PASS |
| `measure_candidates.json` 曲线名称集合 | 23 条 | 全匹配 | 完全相同 | PASS |
| 现有 33 条成品逐帧报告采样（6 骨位置） | 4,522 点 | **0.000084 cm** | `< 0.02 cm` | PASS |
| 现有 33 条成品逐帧曲线值 | 全部报告曲线点 | 5e-6 | `< 1e-4` | PASS |
| 现有 33 条成品的长度/帧数/曲线名/rootless 标志/无 root 通道 | 33 条 | 全部一致（`enabled=false, forced=true, lock=ZERO, root_CONTROL absent`） | 硬性检查 | PASS |

> 证据目录：`Saved/MotionTransfer/Reports/mt_clean_v3_20261222/`、`Saved/MotionExtra/Reports/mt_extra_v1_20261222/`、`Saved/MotionExtra/Backups/20261222-164825_motion_extra/{probe_facing,measure_candidates}.json`、`docs/UE5/MOTION_{TRANSFER,EXTRA}_ASSETS.json`。

## 2. 关键帧 bundle 校验 — `Reports/bundle_verification.json`

- 16 / 16 条通过。
- bundle（round-trip 重建）相对源包直接解码：最大位置误差 **1e-6 cm**、最大旋转误差 **1e-6°**。
- 按 bundle 重新计算裁剪/root 策略后的输出指标 vs `expected_output_metrics`：最大差 **0.0**。
- 输出曲线在 30 fps 采样帧上的线性键值 vs 源曲线精确值：最大差 **1.8e-7**。
- 结构：全部 93 骨 × 完整源帧（`bones[].positions/rotations/scales`），以及每条曲线的 `source_keys` / `output_keys`；无 NaN、四元数归一化误差 0；有曲线的片段 `validation.scalar_vs_legacy_curve_max_abs_diff` 全部为 0.0（无曲线片段为空）。
- 曲线导出特殊处理（见 `Data/bundles/*.json` 的 `curves[].output_curve_export`）：
  - `enable_warping` / `disable_additiveleans` 三次曲线 → 120 Hz 线性重采样，相对精确三次最大误差 ≤0.000922；
  - `enable_turninplacesteering` 阶跃曲线（`Walk_Stop`、`Run_Stop`、`Stand_Turn`）→ 240 Hz，官方跳变点落在 240 Hz 网格上，30fps 帧采样精确，输出线性边沿 ≤4.17ms；
  - 其余线性曲线保留源键/精确裁剪；所有 `output_keys` 时间严格递增。

## 3. 选片连续性与 root 偏差 — `Reports/continuity_report.json`、`Reports/run_direction_audit.json`

### 3.1 40 项连续性/语义检查：`failed_checks=[]`

其中带 `pass` 规则的检查全部为 true；`info` / `blend_gap` / `reserve` / `comparison` / `limitation` 为记录项。

| 检查 | 实测 |
|---|---|
| 官方 Run Loop F 去 root 后朝向 | 肩朝向均值 85.937° vs 行进 yaw 90° = **-4.063°** |
| 官方 Walk Loop F | 肩 89.375° vs 90° = -0.625° |
| 官方 Crouch Loop F（高位蹲行自然姿态） | 肩 106.247° vs 90° = +16.247°（在 20° 规则内；为蹲伏躯干姿态，并非派生 hack） |
| `Run_Start_F_Lfoot` f0 → Relaxed Stand Idle | 0.000 cm |
| `Run_Start_F_Lfoot` f90 → Run Loop 最佳 f75 | max 7.233 cm / avg 2.747 cm / 骨盆 1.399 cm（需短融合） |
| `Run_Stop_F_Lfoot` f0 → Run Loop 最佳 f55 | max 0.995 cm / avg 0.058 cm / 骨盆 0.000 cm |
| `Run_Stop_F_Lfoot` f115 → Relaxed Stand Idle | max 0.166 cm / avg 0.012 cm / 骨盆 0.000 cm |
| `Run_Stop_F_Lfoot` profile | 首速 375.0 cm/s；`last_move_over_1cm_s_frame=44` (1.467s)；尾段缓冲至 f115 精确回 idle |
| `Walk_Start_F_Lfoot` f0 → Idle / f105 → Walk Loop 最佳 f92 | 0.000 / max 0.230 cm |
| `Walk_Stop_F_Lfoot` f0 → Walk Loop 最佳 f82 / f111 → Idle | max 0.265 / 0.000 cm |
| `Stand_Turn_090_L` f0/f60 局部姿态 → Idle；root yaw | 0.000 / 0.000 cm；0→-90° |
| `Run_Turn_L_090_Lfoot` f0 → Run Loop 最佳 f55；root yaw | max 0.947 / avg 0.073 cm；90→0 (-90°) |
| `Run_Turn_L_090_Lfoot` f118 → Run Loop 最佳 f53 | max 5.430 / avg 2.713 cm / 骨盆 1.433 cm（需短融合） |
| `Run_Pivot_F_B_Lfoot` f0 → Run Loop f45..69 最佳 f54 | max 5.129 / avg 0.269 cm / 骨盆 0.000 cm |
| Pivot 语义检查 | root yawΔ 0.0°、肩Δ +25.22°、头Δ +2.47°、骨盆 twist 114.4°、root 前进峰 +414.233cm、净 -496.756cm、路径 1325.223cm → backpedal 式，不是整体 180° |
| 保留候选 `Run_Turn_L_180_Lfoot` | 4.0s/120f，root yaw 0→-180°，340.62cm/s，root 净 [0,-596.469,0]；首/末对 Run Loop 最佳 max 0.947 / 5.430 cm |
| `Jump_Start` f0 → Idle | 0.000 cm |
| `Jump_Start` root Z 弧 | 顶点 f35 (1.167s) +103.300cm；末帧 -626.866cm；源 bundle 根键复核 f20=0、f21=+2.99cm |
| `Jump_Land` 官方接地点 | f15 (0.5s)，root XYZ = [0,0,0]；官方起点 [0,-168.159,474.041]；裁剪 [15,115] → 100 帧 / 3.3333s |
| `Jump_Land` f115 → Idle | 0.000 cm |
| JumpStart 末帧 vs FallLoop 最佳 f19 | max 33.401 / avg 18.206 / 骨盆 18.174 cm（blend gap） |
| JumpLand 接地点 vs FallLoop 最佳 f69 | max 24.878 / avg 16.057 / 骨盆 11.413 cm（blend gap） |
| `Stand_to_Crouch` f0 → Relaxed Idle / f75 → 深蹲 Idle Loop | 0.000 / 0.000 cm |
| `Crouch_to_Stand` f0 → 深蹲 Idle Loop / f75 → Relaxed Idle | 0.000 / 0.000 cm |
| `M_Neutral_Crouch_Idle_Break_v01..05` f0 → 深蹲 Idle Loop | 各 max 0.004 / avg 0.001 cm / 骨盆 0.000 |
| `Crouch_Stop_F_Lfoot` f150 → 深蹲 Idle Loop | max 0.101 / avg 0.029 cm / 骨盆 0.000 cm |
| `Crouch_Stop_F_Lfoot` f0 → Crouch Loop 最佳 f22 | max 5.480 / avg 1.931 / 骨盆 1.520 cm（需短融合） |
| 高/低蹲高度差 | Crouch Loop 68.378cm vs 深蹲 Idle 43.441cm，差 24.937cm |
| LookAtPOI 待机 f0 vs 官方 Relaxed Stand Idle f0 | max 25.084 / avg 5.544 / 骨盆 0.906 cm；旋转 max 90.0° / avg 12.804°（最大差来自 LookAt 辅助骨 `poi`） |
| LookAtPOI 行走 f0 vs 官方 Relaxed Walk Loop f0 | 骨盆 0.000；全骨 max 36.034 / avg 0.387 cm；旋转 max 90.0° / avg 0.968°（最大差 `poi`） |
| LookAtPOI 蹲行 f0 vs 官方 Neutral Crouch Loop f0 | 骨盆 0.000；全骨 max 77.014 / avg 0.864 cm；旋转 max 90.0° / avg 2.522°（最大差 `poi`） |

### 3.2 临时派生正向跑偏差（`Reports/run_direction_audit.json`）

| 指标 | 数值 |
|---|---:|
| 已加载 FL 成品相对源 FL yaw 标定（骨盆） | -0.051° |
| 已加载 FR 成品相对源 FR yaw 标定（骨盆） | +0.664°（均值 +0.307°） |
| 已加载 FL/FR 肩部标定均值 | -0.095° |
| 官方 F 源骨盆 local yaw 均值 / 肩原地朝向均值 | 88.333° / 85.937°（行进 yaw 90°） |
| 官方 F 在 Manny 上的期望估计（非实机验证） | 88.639° / 85.843° |
| 现有派生 `MT_..._F` 骨盆 / 肩相对期望偏差 | **-44.808° / -35.333°** |
| 现有派生 `MT_..._F_Alt` 骨盆 / 肩相对期望偏差 | **+45.191° / +45.077°** |
| 官方 F 相对 FL 的源朝向增益 | 骨盆 +45.000°，肩 +35.342°（非刚性旋转） |

## 4. 工具离线干跑 — `Reports/tools_offline_verification.json`

9 个工具脚本 AST 语法解析全部通过；mock 干跑覆盖 14 个场景（使用内存 mock `unreal` 模块 + 真实 bundle JSON）：

| 场景 | 结果 |
|---|---|
| `preflight_full`（16 条计划；api_checks 全 true） | 通过 |
| `preflight_no_assets_created`（只读；mock registry 保持 5 个只读输入） | 通过 |
| `apply_full_16`（8 批 retarget，每批 2 条；逐条后处理/校验/清理 temp source） | 通过（16 verified；16 输出保留；temp source=0） |
| `apply_full_policies`（16 条 root 策略校验；ledger 16 clean_source + 16 output） | 通过 |
| `promote`（两条 Jump/Land 到运行时已写死候选路径） | 通过（2 promoted） |
| `cleanup_promote`（只删两条 promote 目标，隔离输出仍 16） | 通过（results=2） |
| `collision_refusal`（目标已存在时拒绝、不改任何资产） | 通过（registry_unchanged=true） |
| `cleanup_full`（apply 账本 32 条 owned 记录：16 temp source 已删 + 16 output 本次删；Stage 清零） | 通过（results=32，remaining=0） |
| `apply_full_jumpland_override_keep_sources`（`MSR_FULL_JUMPLAND=1 MSR_KEEP_SOURCES=1`） | 通过（115 帧 / 3.833333s / rootless；保留临时源 2 个资产） |
| `cleanup_full_jumpland_keeps_removed` | 通过（results=2） |
| `apply_policy_override_preserve_root`（`Run_Loop_F` + `Jump_Start` 强制 preserve_root） | 通过（2 verified，策略均为 preserve_root） |
| `cleanup_override`（2 条 × clean_source/output 记录） | 通过（results=4） |
| `no_original_dirty_source_loaded` | 通过（共记录 95 次 load，禁止的原始动画路径 0 次） |
| `no_unexpected_mock_asset_paths` | 通过（unexpected 空） |

- mock 运行期生成的临时报告/账本位于 `Reports/_mock_resident/`，已清理；结构化结果保留在 `Reports/tools_offline_verification.json`（其中的 mock 报告路径为运行期路径）。
- **Mock 未验证（与真实 UE 的差距）**：真实 `AnimSequenceFactory`/`create_asset`、标准 `AnimDataModel` 写入与压缩保存、93 骨（含虚拟骨）`add_bone_curve`、真实 `IKRetargetBatchOperation` 与曲线重映射、真实 COMPRESSED 姿态、DDC/内存/耗时、资产在编辑器中的可见性与 PIE 外观。详见 `Docs/UE_RESIDENT_RUNBOOK.md`。
