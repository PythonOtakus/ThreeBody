# 隔离样本预演报告（RenameThreeBody）

> 执行时间：2026-12-22（本机时间）
> 真实仓库：`E:\Projects\ThreeBody`
> 预演脚本：`Tools\RenameThreeBody\Invoke-Preview.ps1`
> 预演样本（系统临时目录，未删除）：`C:\Users\Administrator\AppData\Local\Temp\RenameThreeBodyPreview-20261222-005325-78b282b7`
> 结果：**28/28 通过（`PREVIEW_PASS`）**；未编译 C++/C#，未启动/关闭/操作任何 UE 编辑器或游戏进程，未改动真实仓库中的工程文件。

## 1. 预演方法

`Invoke-Preview.ps1` 只读复制当前仓库的活动文件/工具/配置/生成数据及 `Content/Chaoge` 小样本到系统临时目录（333 个文件快照），并额外放入模拟旧生成物（`Script/ChaogeUE5.RuntimeGlue`、`Script/bin|obj`、`Binaries` 旧 DLL/加载清单、`Intermediate` 旧 UHT/构建目录等）。随后始终以 `-WorkspaceRoot <样本> -IsolatedFixture` 在样本内执行：

1. `-DryRun -HidePlan` → 退出码 0；
2. `-Execute` → 退出码 0，生成样本内 `Tools/RenameThreeBody/runs/20261222-005354/manifest.json`，状态 `completed`；
3. `-Verify` → `checks=93 failures=0`；
4. 样本内非编译只读校验：`node Tools/export_chaoge.cjs --check`（5 产物 OK）、`node Tools/verify_data.cjs`（201/201 通过）、`python -B Tools/verify_ue_static.py`（退出码 0）；
5. 不改源文件地创建模拟“迁移后重新生成”的新 `ThreeBody*` 产物（`Script/ThreeBody.RuntimeGlue`、`Script/bin`、`Script/ManagedThreeBody.sln`、`Binaries/Win64/UnrealEditor-ThreeBody.dll`、`Binaries/Win64/UnrealEditor.modules`、`Binaries/Managed/net10.0/ThreeBody{Gameplay,.RuntimeGlue,}.dll`、`UserCode.LoadOrder.json`、`Intermediate/UnrealSharp/UHT/Editor/ThreeBody`、`Intermediate/UnrealSharp/Build`、`Stage/CSharp/Source/ThreeBodyFireRules/bin`）；
6. `-Rollback -DryRun -Manifest ...` → 退出码 0；随后 `-Rollback -Manifest ...` → 退出码 0，`rollback-20261222-005433.json` 记录 `ok=True, actions=286, issues=0`（其中 12 项为迁移后新生成物隔离，274 项为清单逆序恢复/隔离）；
7. 再次 `-DryRun` → 退出码 0（可重新执行状态）。

## 2. 通过项（28/28）

- 夹具复制到真实工作区之外的临时目录（`files=333` 快照基线；`before-snapshot.json`）。
- `DryRun exit 0`、`Execute exit 0`、`manifest completed`。
- 新 `ThreeBody.uproject` 存在、旧 `ChaogeUE5.uproject` 不存在；`Source/ThreeBody/ThreeBody.Build.cs` 存在、旧 `Source/ChaogeUE5` 不存在。
- `Script/ThreeBodyGameplay.csproj` 存在且 `ThreeBodyGameplay` / `ThreeBody.Gameplay` 正确；`Script/ThreeBodyFireRulesBridge.cs` 含 `ThreeBody.Gameplay` 与 `UThreeBodyFireRulesBridge`。
- 旧 `Script/ChaogeUE5.RuntimeGlue` 不在活动路径，备份存在于 `backups/<runId>/isolated/Script/ChaogeUE5.RuntimeGlue`；旧 `Binaries/Managed/net10.0/ChaogeGameplay.dll` 不在活动路径，备份存在。
- `Stage/CSharp/Overlay/ThreeBody.uproject` 存在且旧 Overlay uproject 不存在；`Config/DefaultEngine.ini` 指向 `/Script/ThreeBody.ThreeBodyGameMode` 且含 `CoreRedirects`/`PackageRedirects`。
- `Content/Chaoge/**`、`Web/js/chaoge-data.js`、`Content/Data/chaoge-terrain.bin` 在 Execute 前后逐字节一致（保护资产路径/资产名/数据源未改）。
- 工具 `Verify` 退出码 0（93 项检查）。
- `node Tools/export_chaoge.cjs --check` 退出码 0；`node Tools/verify_data.cjs` 退出码 0（201 项通过，0 失败）；`python -B Tools/verify_ue_static.py` 退出码 0。
- `Rollback -DryRun` 退出码 0；实际 `Rollback` 退出码 0。
- 回滚后与 `before-snapshot.json` 对比：`missing=0 changed=0`，`extra=`（活动工作区没有多出工具目录之外的文件）；旧生成物与全部原始源文件逐字节恢复。
- `backups/<runId>/quarantine/` 与 `backups/<runId>/quarantine-postmigration/` 证据存在（无删除）；`Script/ThreeBody.RuntimeGlue` 等新生成物被安全隔离。
- 回滚后再次 `DryRun exit 0`。

## 3. 预演暴露并已修复的问题

1. 主脚本 `Verify` 在空数组上访问 `.Name` 触发 StrictMode 异常 → 改为 `ForEach-Object { $_.Name }` 拼接待诊断字符串；重新预演通过。
2. 旧 `verify_ue_static.py` 未把 UnrealSharp JSON 桥接使用的 `Dom/`、`Policies/`、`Serialization/` 列为允许头路径 → 在迁移改写该脚本时补齐这 3 个前缀（不放松其他校验）。
3. 回滚若发生在重新编译/重开编辑器之后，新的 `ThreeBody*` 生成物会与旧文件恢复冲突 → 增加 `quarantine-postmigration` 先隔离新生成物，再逆序恢复，样本已验证。

## 4. 真实仓库只读 DryRun（同一时段）

- 真实仓库 `-DryRun -QuietSeconds 0 -HidePlan`：结构预检通过，计划 `totalOps=316`（`isolateMoves=69`、`renameDirs=4`、`renameFiles=49`、`rewriteBackups=97`、`creates=97`）；检测到 `UnrealEditor PID=29100`、`LiveCodingConsole PID=26700`，退出码 `10`，**未写入任何文件**（真实 `Tools\RenameThreeBody\` 下没有 `runs/`、`backups/`、`preview/`）。
- 工具目录本次仅新增：`Rename-ThreeBody.ps1`、`Invoke-Preview.ps1`、`README.md`、`PREVIEW_REPORT.md`。

## 5. 原始日志位置（临时目录，未清理）

- `dryrun.log`、`execute.log`、`verify.log`、`rollback-dryrun.log`、`rollback.log`、`dryrun-after-rollback.log`
- `before-snapshot.json`、`summary.json`
- `node-export-check.log`、`node-verify-data.log`、`python-verify-static.log`
