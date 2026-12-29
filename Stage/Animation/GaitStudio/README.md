# Stage/Animation/GaitStudio · 行旅者 GASP 真动捕原生第三人身运动驱动（离线准备包）

> 独占目录 `Stage/Animation/GaitStudio/`。本阶段仅离线准备与校验：**未启动/操作 UE、未使用 UE MCP、未编译/Live Coding、未进入 PIE、未修改现用 `Source/Content/Script/Config/Tools`、未触碰其它会话/常驻编辑器、未改系统、未读凭据、未上传、未付费、未执行 git 清理/提交**。所有 UE 内资产创建、ABP 编译与 PIE 验收由后续调度会话按 [`Docs/GaitStudio.md`](Docs/GaitStudio.md) 执行。

## 解决什么

基于真实 `docs/UE5/LOCOMOTION_BASELINE.md` 与 `Tools/LocomotionQA` 基准问题：慢跑支撑脚滑移 146–172 cm/s、冲刺 394 cm/s、蹲行 242 cm/s 且视觉仍站立（骨盆仅比站立低 6.26 cm）、急转先掉速再反复 Jog↔Walk 切 6 次、起停骤切、原地单节点硬切。

## 方案（全部 UE 原生，不写姿态节点、不手动混合姿态）

- 隐藏 `HeroNext_Source`（SKM_Quinn_Simple / SKM_Manny_Simple，`SK_Mannequin` 骨架）优先挂载 **派生 AnimBlueprint `/Game/Guard/GaitStudio/ABP_GuardGaitSource`**：继承现有 `ABP_Unarmed` 的原生状态机/DefaultSlot/FootIK，仅用官方 `AddNodeAssetOverride` 替换：
  - `BS_Idle_Walk_Run` → 新建 2D `BS_GuardGaitStand`（Direction×Speed，全部真实 GASP `MT_*` 样本：Idle/Walk/Run/Sprint，逐样本 `RateScale=clamp(anchor/natural,0.75,1.35)`，冲刺不无限提速）
  - `MM_Idle` → GASP Stand Idle；`MM_Fall_Loop` → GASP Fall Loop
  - `MM_Jump/MM_Land` 保持 ABP_Unarmed 0.87s 模板以维持自动过渡时序；GASP Jump/Land 仅作为可选 `DefaultSlot` 动态 Montage，且只有真实运动报告可推断安全 hold 时由构建脚本开启（默认关闭）。
- **真实蹲伏 idle+walk**：`DefaultSlot` 原生动态 Montage 循环覆盖（`LookAtPOI_test_crouch_loop` + 前向 `M_Neutral_Crouch_Loop_F` 扩展优先/Tier A 回退），滞回 85/55 cm/s + 0.12s 去抖 + 0.24/0.28s 原生淡入淡出，动画速率 0.65–1.35×；胶囊/移动速度/输入/相机不变。
- `HeroNext_Body` 继续由现有 `ABP_Guard + RTG_Guard` 从 Source 重定向；布料/材质/灯光/Groom/Head leader pose/表情均未改。
- **安全回退**：资产缺失、tuning 关闭、ABP 实例初始化失败或更新中 AnimInstance 丢失 → 自动退回原 6 槽 `AnimationSingleNode` legacy 路径；`Content/Data/threebody-hero-next.json` 未修改。
- **非反射/热编译友好**：只改 `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` 11 处锚点（+54 行 / -3 行）+ 新增 `Source/ThreeBody/ThreeBodyHeroGait.inl`；无新 UCLASS/USTRUCT/UPROPERTY/UFUNCTION、无静态缓存/析构/跨 PIE 引用；无新插件/PoseSearch。

## 真实资产生成路线（后续常驻编辑器执行；本阶段未执行）

1. MotionTransfer 重定向输出 `MT_*`（`/Game/Guard/MotionTransfer/Anims/`，另一个会话准备）。
2. 额外 10 条片段（6 条 Tier A 对称方向 Walk/Run/Sprint；4 条 Tier B 前向蹲行/前向跑/冲刺备份）已暂存在 [`StagedContent/`](Selection/gait_extra_selection.json)，通过 `install_extra_sources.py --apply` + `ue_ik_retarget.run_apply(manifest_path=Selection/gait_extra_manifest.json, only_ids=...)` 复用官方重定向流水线，输出仍为 `MT_<source>`。
3. [`Tools/GaitStudio/build_gait_assets.py`](Tools/GaitStudio/build_gait_assets.py) 在常驻编辑器内默认只读 `probe`，`GAITSTUDIO_MODE=apply` 才生成 `BS_GuardGaitStand` + `ABP_GuardGaitSource` 和 `Saved/GaitStudio/runtime_tuning.json`；支持账本 `rollback`。

## 快速命令

```powershell
cd E:\Projects\ThreeBody

# 离线自检（只读工程；写 Stage/Animation/GaitStudio/Reports）
python Stage\Animation\GaitStudio\Tools\GaitStudio\verify_gaitstudio.py
python Stage\Animation\GaitStudio\Tools\GaitStudio\test_gait_plan.py

# 主源码安装（默认干跑；apply 前备份到 Stage/Animation/GaitStudio/Backups/<stamp>/）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --dry-run --with-docs --with-tools
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --apply --with-docs --with-tools
# 可选：同时安装 LocomotionQA ABP 兼容候选（修复 _READY_PROBE 在 ABP 下超时 + 两项检查 ABP-aware；备份可回退）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_gaitstudio.py --apply --with-docs --with-tools --with-qa-compat

# 额外 10 条 GASP 源片段 add-only 安装（干跑/apply/按账本回退）
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_extra_sources.py --dry-run
python Stage\Animation\GaitStudio\Tools\GaitStudio\install_extra_sources.py --apply

# 常驻编辑器内（官方 MCP Python / 编辑器 Python；推荐模块调用避免 SystemExit）：
#   import sys; sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/GaitStudio/Tools/GaitStudio")
#   import build_gait_assets as gs
#   gs.run("probe")                  # 只读检查 → Saved/GaitStudio/Reports/<run_id>/probe.json
#   gs.run("apply", overwrite=False) # 生成 2 个新资产 + Saved/GaitStudio/runtime_tuning.json
#   gs.run_rollback("<run_id>")      # 按账本删除本次创建的新资产

# 后续 PIE 候选采集后离线补充分析（基线已用真实数据跑通）
python Stage\Animation\GaitStudio\Tools\GaitStudio\gait_analyze.py `
  --run Saved\LocomotionQA\candidate_<stamp> `
  --baseline Saved\LocomotionQA\baseline_20261222_135410
```

## 交付物与证据

- 源码候选/补丁：`Candidate/Source/ThreeBody/{ThreeBodyHeroGuardPass.inl, ThreeBodyHeroGait.inl}`、`Patches/*.patch`
- 工具：`Tools/GaitStudio/{prepare_stage,make_candidate,gait_plan,build_gait_assets,install_gaitstudio,install_extra_sources,gait_analyze,test_gait_plan,verify_gaitstudio}.py`
- 数据：`Selection/{gait_asset_map,gait_extra_selection,gait_extra_manifest}.json`、`StagedContent/**`（10 文件 9.46 MiB）、`Baseline/**`
- 离线真实校验：`Reports/offline_verify.json`、`baseline_analysis.json`（真实基线：`crouchPelvisDropVsIdleCm=6.255`、滑移 146–394 cm/s、turn 90 键振荡 6 次）、`gait_plan_self_test.json`、`selection_report.json`、`candidate_report.json`
- 完整设计、实机验收、曲线/相位/root motion/足锁验证、风险与回退：[`Docs/GaitStudio.md`](Docs/GaitStudio.md)

## 离线状态与限制

- 已用真实工程/引擎 5.9 源码/真实 uasset/真实 MotionTransfer 清单/真实 LocomotionQA 基准数据完成离线校验（详见 `offline_verify.json`）；**未执行** UE 加载/构建资产/ABP 编译/Live Coding/PIE/视觉/帧时/显存验证，不声称实机通过。
- 已知风险：派生 ABP 覆盖/编译、ControlRig FootIK 在隐藏 Source 上行为、Tier B 前向蹲行加载与否、GASP Jump/Land 叠加观感、无 Sprint 后向 loop；现用 LocomotionQA 的 `_READY_PROBE` 假设 Source 是 SingleNode（ABP 下会 `wait_ready` 超时），故在 `QACompat/` 暂存了可选最小兼容补丁（安装器 `--with-qa-compat` 才安装、备份可回退，本阶段未改现用 Tools）。
