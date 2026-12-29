# 合并与常驻 UE 运行手册（供调度会话执行）

> 本阶段（离线）**未执行**以下任何安装/UE/配置应用步骤；所有命令由调度会话在合适窗口执行。禁止在未带确认的情况下启动新 UE 进程；以下 UE 步骤均通过**已在运行的常驻编辑器**官方 MCP Python 执行。

## 1. 离线自查（只读）

```powershell
cd E:\Projects\ThreeBody
python Stage\Animation\MotionTransfer\Tools\offline_verify.py
# 期望：ok=true，Reports\offline_verify.json 全部通过
```

## 2. 安装暂存源资产到项目 Content（add-only，不覆盖既有文件）

```powershell
# 先干跑（不写任何文件；默认 scope=pilot：22 条试点 + 15 支撑资产 = 37 文件）
python Stage\Animation\MotionTransfer\Tools\install_assets.py --dry-run

# 正式安装：仅新增 Content 下原 /Game 相对路径文件；任何冲突会在写入前整体中止
python Stage\Animation\MotionTransfer\Tools\install_assets.py --apply
# 记录：Stage\Animation\MotionTransfer\Backups\<时间戳>\install_ledger.json

# 如需运行扩展集（20 条），再显式安装扩展源副本：
# python Stage\Animation\MotionTransfer\Tools\install_assets.py --scope expansion --apply
```

安装内容（pilot 默认）：22 条试点源动画（临时副本，供重定向后清理）+ 15 个支撑资产（IK Rig ×3、`SK_UEFN_Mannequin`、`SKM_UEFN_Mannequin` 及其材质/贴图/PA/PostProcess/姿态动画、`SandboxAnimCurveCompressionSettings`）。不复制任何 Foley 蓝图、音频、MetaSound、PoseSearch PSD。未运行的扩展源动画不会提前进入 Content，避免其 PoseSearch/通知引用长期残留。

回滚安装（仅在尚未/已经回滚 UE 输出后执行）：

```powershell
python Stage\Animation\MotionTransfer\Tools\install_assets.py --restore Stage\Animation\MotionTransfer\Backups\<时间戳>\install_ledger.json
```

## 3. 常驻编辑器只读 Probe

在**已有常驻 ThreeBody 编辑器**的官方 MCP Python 执行环境运行（不启动/不重启编辑器）：

```python
import runpy
runpy.run_path(r"E:/Projects/ThreeBody/Stage/Animation/MotionTransfer/Tools/ue_ik_retarget.py", run_name="__main__")
# 默认 MOTION_TRANSFER_MODE=probe：只读检查，写 Saved/MotionTransfer/Reports/<stamp>_probe/probe.json
```

或显式调用：

```python
import sys
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/MotionTransfer/Tools")
import ue_ik_retarget as mt
report = mt.run_probe()
```

检查 `probe.json`：
- `checks.class_*`、`fn_run_batch_retarget_with_results` 为 true；
- `source_ik_compatible` / `target_ik_compatible` 为 true；
- `assets.template_validation` 的 `ops_that_cannot_run` / `errors` / `warnings`（预期可能含 Run IK Rig 相关不可运行项）；
- `checks.installed_clips == 42`、`missing_or_mismatched_clips == 0`。

## 4. 小批次试点 Apply（先 4 条，再完整 pilot）

### 4.1 超小试跑（4 条，先验证全链路）

```python
import sys
sys.path.insert(0, r"E:/Projects/ThreeBody/Stage/Animation/MotionTransfer/Tools")
import ue_ik_retarget as mt
s = mt.run_apply(scope="pilot", target_mode="manny", batch_size=4, max_clips=4,
                 run_id="mt_pilot_probe4", keep_temp=False)
print(s.get("ok"), s.get("counts"), s.get("error"))
```

### 4.2 完整 pilot（22 条，6 批）

```python
s = mt.run_apply(scope="pilot", target_mode="manny", batch_size=4, run_id="mt_pilot_v1")
print(s.get("ok"), s.get("counts"), s.get("error"))
```

- 结果：`Saved/MotionTransfer/Reports/mt_pilot_v1/motion_summary.json`、逐片段 `<clip_id>.json`、`Saved/MotionTransfer/Runs/mt_pilot_v1/ledger.json`。
- 预期：Tier A 全部 `retargeted`；Tier B（idle/walk/jog/jump/land 主片段）经预检门，加载成功则重定向，失败则记录 `skipped_load_failed`（不阻断 Tier A）。
- 每个输出应满足：`postprocess.verify_root_motion_enabled == false`、`verify_root_motion_lock_forced == true`、`verify_root_motion_lock_type` 含 `ZERO`、`motion.root.drift_max_xy_cm <= 0.05`、`motion.eval_error` 为空。
- 查看 `postprocess.root_track_removed`、`motion.feet.*.contact_duty/contact_intervals_sec/contact_slide_speed_*`、`speed_hints`。

### 4.3 可选扩展（20 条，默认不跑）

```powershell
python Stage\Animation\MotionTransfer\Tools\install_assets.py --scope expansion --dry-run
python Stage\Animation\MotionTransfer\Tools\install_assets.py --scope expansion --apply
```

```python
s = mt.run_apply(scope="expansion", target_mode="manny", batch_size=4, run_id="mt_exp_v1")
# 或先 max_clips=4 小批试跑
```

### 4.4 可选直达 SK_Guard 评估

```python
s = mt.run_apply(scope="pilot", target_mode="guard", batch_size=4, run_id="mt_guard_eval")
# 输出 /Game/Guard/MotionTransfer/Anims_Guard/MT_*；ABP_Guard 不会自动播放，仅作评估资产
```

### 4.5 回滚本次 UE 输出

```python
import ue_ik_retarget as mt
mt.run_rollback("mt_pilot_v1")
# 仅删除 ledger.json 中 created_assets 且位于 /Game/Guard/MotionTransfer/ 或本次存根路径的资产；pre_existing 输出不删
```

若需彻底移除本次安装：先 `run_rollback`，再执行第 2 节的 `install_assets.py --restore ...`。

## 5. 生成 6 槽配置补丁（数据变更，不改主线代码）

实机 pilot 完成后，用实测报告生成补丁（自动在优先级列表中选择成功的主/回退片段，并写入实测速度）：

```powershell
python Stage\Animation\MotionTransfer\Tools\make_config_patch.py `
  --motion-report Saved\MotionTransfer\Reports\mt_pilot_v1\motion_summary.json

# 只读校验补丁可应用
git apply --check Stage\Animation\MotionTransfer\Patches\01_threebody-hero-next.motiontransfer.patch
```

产物：`Stage\Animation\MotionTransfer\Patches\01_threebody-hero-next.motiontransfer.patch`、`Stage\Animation\MotionTransfer\Selection\threebody-hero-next.motiontransfer.json`、`Stage\Animation\MotionTransfer\Reports\config_patch_report.json`。

调度会话确认后再应用（本阶段不执行）：

```powershell
git apply Stage\Animation\MotionTransfer\Patches\01_threebody-hero-next.motiontransfer.patch
```

预期 6 槽映射（优先主片段，失败时自动回退到 Tier A）：
- `idle`：`MT_M_Relaxed_Stand_Idle_Loop` → 回退 `MT_LookAtPOI_test_relaxed_idle_loop`
- `walk`：`MT_M_Relaxed_Walk_Loop_F` → 回退 `MT_LookAtPOI_test_walk_loop`
- `jog`：`MT_M_Relaxed_Run_Loop_F` → 回退 `MT_M_Relaxed_Run_Loop_FL` / `MT_LookAtPOI_test_sprint_loop`
- `jump`：`MT_M_Relaxed_Jump_F_Start_Stand_Lfoot`
- `fall`：`MT_M_Relaxed_Jump_Loop_Fall`
- `land`：`MT_M_Relaxed_Jump_F_Land_Stand_Light_Lfoot`

`source_mesh` 保持原配置（`SKM_Quinn_Simple`）不变；如 PIE 观感比例/脚底有偏差，可单独把 `source_mesh` 改为 `SKM_Manny_Simple`（两者共用 `SK_Mannequin` 骨架，同一套重定向动画均兼容）。

## 6. 常驻 PIE 验收清单（由调度会话执行）

1. 应用配置补丁后，在既有常驻编辑器进入 Selected Viewport PIE；不要重启编辑器/不要新开独立游戏。
2. 检查日志：
   - `ThreeBodyHeroNext: HERO_ANIM_READY key=idle|walk|jog|jump|fall|land anim=/Game/Guard/MotionTransfer/Anims/MT_...`
   - 无 `HERO_ANIM_MISSING`；无 `HERO_LOAD_ERROR`。
3. 视觉检查：待机/行走/慢跑/起跳/下落/落地循环与过渡是否自然；角色是否仍由 `ABP_Guard + RTG_Guard` 重定向到 `SK_Guard`；手臂/脚底/比例是否异常；确认无根位移漂移（角色不被动画自身推走）。
4. 低开销/内容卫生：
   - `Content/Characters/UEFN_Mannequin/Animations/` 下临时源动画已清理（若 `keep_temp=False`）；`Content/Blueprints/AnimNotifies/` 下临时存根已清理且空目录已移除；
   - 无新增插件/无 `.uproject` 改动；常驻日志无 PoseSearch/Blueprint notify 缺失告警刷屏；
   - 重启后直接进入 PIE 仍可播放（无需任何挂载/重跑脚本）。
5. 如需进一步集成多方向/蹲/交互片段：按 `Selection/manifest.json` 中 `output_package` 与 `motion_summary.json` 的足接触/速度数据，由后续配置/ABP 方案接入；本阶段不改主线代码。
6. 若失败：按第 4.5 回滚 UE 输出 + 第 2 节恢复安装文件 + 回退配置补丁（`git apply -R`），并保留 `Saved/MotionTransfer/Reports/<run_id>/` 供分析。

## 7. 已知限制（必须如实向用户汇报）

- 以上 UE 步骤在本离线阶段**均未执行**；`offline_verify.py` 通过只代表磁盘数据/依赖/静态安全/补丁可应用性通过。
- Tier B 片段依赖 `/Script/PoseSearch` 通知；在常驻编辑器缺 PoseSearch 插件时可能加载告警/失败，脚本已做预检门与回退，但真实结果需实机确认。
- 站↔蹲过渡、站姿转向、直行冲刺/后退等无 PoseSearch 版本缺失，已放在扩展集并标记 Tier B；试点已覆盖蹲行/蹲待机/蹲起步与多方向 walk/run、起停、跳落、交互手势/长椅/翻越。
- `RTG_UEFN_to_UE5_Mannequin` 复用到 `IK_SKM_Manny_Simple` 的调优姿势/脚高/滑步效果未实机确认；必要时在常驻编辑器根据 `motion_summary.json` 调整重定向器或改用默认 ops 重建模式。
