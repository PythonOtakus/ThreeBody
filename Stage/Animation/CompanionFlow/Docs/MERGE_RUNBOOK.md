# CompanionFlow · 安全合并 / 回退 Runbook（供调度会话执行）

> 本阶段（离线备选）**没有**执行以下任何 UE 操作、也没有写入现用 `Source/Content/Script/Config/Tools`。
> 以下是后续由调度会话在唯一常驻编辑器中执行的最小步骤。全程不要重启/关闭编辑器，不要新开独立游戏窗口，不得重启/清理其他会话。

## 0. 合并前检查（只读）

```powershell
cd E:\Projects\ThreeBody

# 1) 离线全套自检（只读工程/引擎；只刷新 Stage\Animation\CompanionFlow\Reports\；不碰 UE）
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\verify_companionflow.py
# 期望：RESULT: PASS ... failed=0；关键报告见 Reports\offline_report.json

# 2) 干跑安装器（默认 dry-run；确认两个目标与基线快照一致、无冲突）
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --dry-run

# 3) 确认当前常驻编辑器 PID / PIE 状态（使用实际 PID，下面以 <PID> 代替）
python Tools\ResidentReview\status.py --expected-pid <PID> --json
```

- 安装器以 `Stage\Animation\CompanionFlow\Baseline\baseline_hashes.json` 为基线；若目标文件已被其他会话改动，`--apply` 会以**退出码 3 拒绝**且不覆盖；先人工核对/更新基线再决定，不要直接 `--force`。
- 如果只想先验证 Bo 跟随动作、暂不动衣层：使用 `--skip-wardrobe`，只合并 `ThreeBodyWorldDirectorFollower.inl`（补丁 `01`）。补丁 `02`（Wardrobe 同帧刷新）可独立取舍，证据见 `Docs/ROOT_CAUSE.md` §2。

## 1. 合并（由调度会话在 PIE 已停止、无脏包时执行）

```powershell
# 先按既有常驻流程退出 PIE（若在运行）并确认无脏资产
python Tools\ResidentReview\stop_pie.py --expected-pid <PID> --wait 20
python Tools\ResidentReview\status.py --expected-pid <PID> --json

# 方式 A：安全安装器（推荐；自动备份到 Stage\Animation\CompanionFlow\Backups\<时间戳>\ 并写 install_manifest.json）
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --apply
# 仅 Bo 动作： python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --apply --skip-wardrobe

# 方式 B：手动补丁（在仓库根执行；补丁沙箱回放已通过，但真实应用会改现用 Source）
# git apply --check Stage\Animation\CompanionFlow\Patches\CompanionFlow_combined.patch
# git apply       Stage\Animation\CompanionFlow\Patches\CompanionFlow_combined.patch
```

合并面仅两个现有文件（不新增文件、不改 Content/Config/Tools/.uproject/Build.cs/头文件/UCLASS/USTRUCT）：
- `Source/ThreeBody/ThreeBodyWorldDirectorFollower.inl`
- `Source/ThreeBody/ThreeBodyBoWardrobe.inl`（可跳过）

## 2. 常驻编辑器 Live Coding（由调度会话用既有官方流程，只编译一次）

- 仅让当前常驻编辑器执行一次官方 Live Coding；示例（以实际 PID 与脚本参数为准）：
  ```powershell
  python Tools\ResidentReview\livecoding_compile.py --expected-pid <PID> --enable
  ```
- 若 Live Coding 未就绪/失败：不要重启/关闭编辑器；先按既有 `Tools/ResidentReview` 流程启用/排查后重试一次，保留失败报告与备份。
- 编译后确认 PID 不变、无脏包（`status.py --expected-pid <PID> --json`、既有脏包检查脚本）。

## 3. 实机验收（同一常驻编辑器、Selected Viewport PIE 新会话）

按 `Docs/MEASUREMENT_PLAN.md`：
```powershell
python Tools\ResidentReview\start_pie.py --expected-pid <PID> --wait-world 30
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\measure_bo_follow.py --expected-pid <PID> --tag cf_after
python Tools\ResidentReview\stop_pie.py --expected-pid <PID> --wait 20
```
- `measure_bo_follow.py` 只调用官方 MCP，**不启动/停止 PIE**；输出在 `Saved\ResidentReview\cf_after_<stamp>/summary.json`。
- 先确认日志：`ThreeBodyFollower: LOCO_BLEND native=1 samples=9 ...`、无 `LOCO_FALLBACK`；若 Wardrobe 补丁合并，确认 `ThreeBodyWardrobe: UPDATE_MODE bone_finalized=1`。
- 若需改步速常量（170/420）：只改 `ThreeBodyWorldDirectorFollower.inl` 顶部 `BoWalkNaturalSpeedCmS`/`BoRunNaturalSpeedCmS`，重新 Live Coding + 重进 PIE 测量；同步更新 `audit_assets.py` 里的样本坐标预期表（或仅按候选源码实际值为准；`simulate_loco.py` 自动读候选源码）。

## 4. 回退（精确、可验证）

```powershell
# 用安装器备份恢复（恢复后哈希与基线一致；备份目录保留不删）
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\install_companionflow.py --restore-backup Stage\Animation\CompanionFlow\Backups\<时间戳>
# 让常驻编辑器回到旧逻辑：由调度会话执行一次官方 Live Coding（不要重启/关闭编辑器）
python Tools\ResidentReview\livecoding_compile.py --expected-pid <PID> --enable
```
- 手动补丁回退也可将 `Baseline\Source\ThreeBody\*.inl` 复制回 `Source\ThreeBody\`（两者与合并前逐字节一致，哈希见 `Reports/offline_report.json` / `Baseline\baseline_hashes.json`）。
- 本阶段未修改、也无需回退其他任何文件；`Stage\Animation\CompanionFlow\Reports\` 和 `Backups\` 保留作证据。

## 5. 合并后离线复核（可选）

```powershell
python -B Stage\Animation\CompanionFlow\Tools\CompanionFlow\verify_companionflow.py
```
合并后，verify 的“当前工程目标仍等于基线”检查会变为 FAIL（这是预期的，因为已合并）；其余静态/离线检查可用于确认候选副本和报告完整。若需保留合并后证据，请直接把 `Saved\ResidentReview\cf_after_<stamp>\summary.json` 归档。
