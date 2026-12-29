# Stage/Animation/IdleRescue · 玩家 idle 半蹲离线诊断与最小修复准备包

> 仅写 `Stage/Animation/IdleRescue/`；**未执行** UE/MCP/编译/PIE/窗口/git 清理或提交/系统改动；默认**未实机验证**，后续由调度会话在唯一常驻编辑器按文档验证。

## 问题与结论

- 玩家主角 idle **确实是半蹲**：对比 `Saved/LocomotionQA/{baseline_20261222_135410, gaitstudio_20261222_175707, gaitstudio_v2_20261222_181615}` 的 `idle_front` 与 003/004 图像：
  - 骨盆相对地面：baseline `MM_Idle` **102.43 cm** → v2 **92.61 cm**（低 9.82 cm）
  - 膝伸展角（180=直）：baseline **156.48/158.71°** → v2 **112.17/116.82°**（屈曲多约 42~44°）
  - 球骨离地：baseline **+0.73/+0.75 cm** → v2 **+9.13/+9.77 cm**（悬空）
- 根因是 GaitStudio 使用的重定向片段 `MT_LookAtPOI_test_relaxed_idle_loop` **本身站高被压缩**（MotionTransfer 输出：骨盆 90.39 cm、ball 8.53/8.82 cm；所有站立类 `MT_*` 均 87.6~90.7 cm）。**不是**曲线驱动（仅 face 曲线，contact=0），**不是**单纯 FootIK 关闭（v1 alpha=1 也半蹲），真实蹲伏仍保留（v2 蹲行骨盆 48.63 cm，降 44 cm）。
- 强嫌疑上游原因：MotionTransfer 把重定向目标 IK Rig 从官方 `IK_UE5_Mannequin_Retarget` 换成 `IK_SKM_Manny_Simple`（详见 `Reports/root_cause_report.json`）；本包不改它（另一会话资产，需重跑重定向验证）。

## 最小修复（仅改两个新建 GaitStudio 资产，不改源资产/源码/插件/不重启）

1. `ABP_GuardGaitSource` 的 Idle SequencePlayer → 原生 `/Game/Guard/Demo/ThirdPerson/Characters/Mannequins/Anims/Unarmed/MM_Idle`
2. `BS_GuardGaitStand` 的 9 个 `Speed==0` 样本 → 原生 `MM_Idle`（保留 22 样本、方向/速率、其余 13 个 walk/run/sprint 样本、轴、marker sync/index 9、runtime valid）
3. 保持 ControlRig alpha=0、Jump/Land/Fall/BlendSpace 引用不变；不碰 `ABP_Unarmed`/`BS_Idle_Walk_Run`/`MM_Idle`/`MT_*`/Source/Config/Tools/Content 其它资产。

## 后续调度会话执行（详见 `Docs/IDLE_RESCUE.md`）

```powershell
cd E:\Projects\ThreeBody
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode probe    # 只读
# （若 PIE 运行中先由调度会话退出 PIE；工具自身也会在 PIE 中拒绝写模式）
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode apply    # 仅改 2 个 GaitStudio 资产 + 回读
python Tools\ResidentReview\start_pie.py --expected-pid <PID> --wait-world 30            # 既有嵌入 PIE
python Stage\Animation\IdleRescue\Tools\verify_idle_rescue_pie.py --expected-pid <PID> --with-crouch
# 退出 PIE；如需回滚：
python Stage\Animation\IdleRescue\Tools\run_ue_idle_rescue.py --expected-pid <PID> --mode rollback --run-id <apply_run_id>
```

## 离线自查与主要产物

```powershell
python Stage\Animation\IdleRescue\Tools\offline_verify_idle_rescue.py
```

- `Reports/offline_verify.json`：语法、脚本重跑、真实数据阈值自测、补丁内存应用、安全扫描、只读快照检查
- `Reports/root_cause_report.json` / `image_evidence.json` / `idle_pose_metrics.json` / `threshold_selftest.json`
- `Tools/`：阈值库、离线分析、UE 内资产补丁（probe/apply/rollback）、官方 MCP 运行器、PIE 只读验收工具
- `Patches/`：`asset_repair_manifest.json`（资产补丁规格）、`01_runtime_tuning_idle_clip.patch`（可选元数据）
- `Docs/IDLE_RESCUE.md`：诊断数据、阈值、官方 MCP 步骤、回滚、风险与上游线索

**未实机验证**：`MM_Idle` 在 GaitStudio ABP（ControlRig alpha=0）下的实机球骨/脚踝高度与呼吸观感需按 §4.5 实测确认；离线门限为 `骨盆 99~106cm`、`膝伸展 ≥148°`、`球骨 ±2.5cm`、`头顶 167~176cm`、自然晃动/稳定阈值，详见文档。
