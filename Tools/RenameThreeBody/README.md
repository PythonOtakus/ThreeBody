# ThreeBody 统一改名迁移工具（Tools/RenameThreeBody）

> 状态（2026-12-22）：**已对当前仓库真实执行迁移并通过验收**。runId `20261222-011023`（316 项操作，写后复核 93/0），随后使用项目内隔离 .NET 10 环境完成 UBT `ThreeBodyEditor` / UAT `ThreeBodyGameplay` / 规则回归重建，并唯一一次通过 `Stage\CSharp\OpenEditor-WithUnrealSharp.ps1 -Unattended -NoWait` 启动常驻编辑器（PID 11292）完成 Selected Viewport PIE 实测。完整记录见 `docs/UE5/THREEBODY_RENAME_RESULT.md`。
> 本目录 `backups\20261222-011023` 保留迁移时全部原文件/隔离旧产物；`runs\20261222-011023\manifest.json` 为可审计清单。

## 1. 文件

| 文件 | 作用 |
|---|---|
| `Rename-ThreeBody.ps1` | 主工具：默认/显式 `-DryRun` 只读审计与计划；`-Execute` 一次性执行；`-Verify` 只读复核；`-Rollback -Manifest <json>` 逆序回滚；`-Rollback -DryRun` 预览回滚 |
| `Invoke-Preview.ps1` | 隔离样本预演器：复制代表性子集到系统临时目录，执行 DryRun → Execute → Verify → 非编译数据/静态校验 → 模拟新生成物 → Rollback → 再次 DryRun；不编译、不启动 UE、不改真实工程 |
| `README.md` | 本操作说明、边界、当前只读审计与下一位 OpenCode 的执行清单 |
| `PREVIEW_REPORT.md` | 本次隔离样本预演的结果摘要（临时样本与日志位置） |

## 2. 命令与退出码

真实仓库（仅 `-DryRun` / `-Verify` 随时只读；`-Execute` / `-Rollback` 必须等所有 UE/构建/其他分工会话停止并且编辑器由人工关闭后执行）：

```powershell
# 1) 只读规划/审计（不创建目录、不写清单；不启动/关闭 UE）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -DryRun

# 2) 一次性真实迁移（需通过所有预检）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Execute

# 3) 迁移后只读复核
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Verify

# 4) 回滚（先 --DryRun 预览，再实际回滚）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Rollback -DryRun -Manifest "E:\Projects\ThreeBody\Tools\RenameThreeBody\runs\<runId>\manifest.json"
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Rollback -Manifest "E:\Projects\ThreeBody\Tools\RenameThreeBody\runs\<runId>\manifest.json"
```

退出码：

| 模式 | 0 | 10 | 20 | 30 |
|---|---|---|---|---|
| `-DryRun` | 结构通过且无环境阻断，计划 READY | 计划已输出但存在环境阻断（UE/构建/其他迁移进程、静默期内写入） | 结构/路径/冲突/哈希预检失败 | — |
| `-Execute` | 执行并只读复核通过 | 环境阻断（未写任何文件） | 结构预检失败（未写任何文件） | 执行失败已尝试自动回滚，或写入完成但复核失败 |
| `-Verify` | 全部只读检查通过 | — | — | 有检查失败 |
| `-Rollback` | 逆序回滚完成 | 环境阻断（未移动） | 清单路径/格式/工作区校验失败 | 回滚存在冲突/未完成（已尽量继续并写报告） |

- `-DryRun` 完全只读（不创建 `runs/`、`backups/`）。`-Execute` 才创建 `Tools/RenameThreeBody/runs/<runId>/manifest.json` 与 `backups/<runId>/...`。
- `-Execute` 执行前检查：工作区固定为 `E:\Projects\ThreeBody`；运行中的 `UnrealEditor*` / `UnrealEditor-Cmd` / `UnrealBuildTool` / `ShaderCompileWorker` / `UnrealPak` / `AutomationTool` / `UnrealVersionSelector` / 旧 `ChaogeUE5` 或 `ThreeBody` 独立进程；工作区相关 `dotnet/MSBuild/cl/link` 构建进程；另一个 `Rename-ThreeBody.ps1` 进程；默认强制除 `.git/` 与 `Tools/RenameThreeBody/` 外的全仓最近 `120s` 静默窗口（可 `-QuietSeconds` 调整，不建议关闭）。
- `-IsolatedFixture` 仅用于隔离样本预演（必须在系统临时目录或 `Tools/RenameThreeBody/` 下、不能指向真实仓库；跳过进程/静默检查）。**不要对真实仓库使用该开关。**

## 3. 安全约束（脚本实际行为）

- **所有移动**只调用 PowerShell 原生 `Move-Item -LiteralPath ... -Destination ...`；每个相对/绝对路径在移动或创建前都校验解析后的绝对路径位于当前工作区内，并拒绝路径段中的 `..` 与重解析点/symlink。
- **从不删除原文件**：脚本中没有 `Remove-Item` / `File.Delete` / `Directory.Delete`。
  - 被改写的原文件先移动到 `backups/<runId>/edits/<最终相对路径>`，再写入新文件。
  - 旧生成物移动到 `backups/<runId>/isolated/<原相对路径>`。
  - 回滚时，新创建/改写出的新文件移动到 `backups/<runId>/quarantine/<序号>/<路径>`；迁移后新生成的 `ThreeBody*` 产物先移动到 `backups/<runId>/quarantine-postmigration/`；原文件/原备份逆序移回。
  - 新建空目录可能保留（不删除）。
- 不调用 `git`，不读写/暂存/重置/清理 `.git/`；不改第三方插件源码（`Plugins/UnrealSharp` 整体只读保留）；不改引擎/系统设置；不启动/关闭/重启编辑器或游戏。
- 不合并不覆盖用户变更：若目标 `ThreeBody*` 路径已存在、输入文件重复/缺失、源文件在规划后变化，预检或执行前哈希校验会阻断，不会覆盖。
- `-Execute` 中途失败自动按已写日志逆序回滚（`failed_rolled_back`）；仍会保留清单和回滚报告供人工核对。写入完成后再复核失败不会自动回滚（状态会提示，可手动 `-Rollback`）。
- 回滚同样要求真实仓库先无 UE/构建进程并满足静默窗口；`-Rollback -DryRun` 只读打印逆序动作。

## 4. 当前只读审计与迁移范围

### 4.1 实际改名的对象（活动工程范围）

- 根 `ChaogeUE5.uproject` → `ThreeBody.uproject`（模块 `ChaogeUE5` → `ThreeBody`）。
- `Source/ChaogeUE5/` → `Source/ThreeBody/`；`Source/ChaogeUE5.Target.cs` → `Source/ThreeBody.Target.cs`；`Source/ChaogeUE5Editor.Target.cs` → `Source/ThreeBodyEditor.Target.cs`。
- 所有活动源码文件名/类/接口/符号中精确的 `Chaoge`/`ChaogeUE5` 前缀统一为 `ThreeBody`，例如：
  - `AChaogeCharacter → AThreeBodyCharacter`、`AChaogeGameMode → AThreeBodyGameMode`、`AChaogeWorldDirector → AThreeBodyWorldDirector`、`AChaogeHUD → AThreeBodyHUD`、`AChaogePlayerController → AThreeBodyPlayerController`、`AChaogeFireFXActor → AThreeBodyFireFXActor`、`UChaogeHeroAppearance → UThreeBodyHeroAppearance`。
  - `FChaogeFireRulesBridge → FThreeBodyFireRulesBridge`、`ChaogeWardrobe → ThreeBodyWardrobe`、`ChaogeFollower → ThreeBodyFollower`、`ChaogeBoxObs → ThreeBodyBoxObs`、`ChaogeLand → ThreeBodyLand`、`Chaoge:: → ThreeBody::`、`ChaogeWorldData → ThreeBodyWorldData`。
  - `LogChaoge → LogThreeBody`；命令行开关 `-ChaogeSmokeTest` → `-ThreeBodySmokeTest`、`-ChaogeSmokeOutDir` → `-ThreeBodySmokeOutDir`、`-ChaogeFireSelfTest` → `-ThreeBodyFireSelfTest`；日志标签 `[ChaogeSmoke]`/`[ChaogeFireTest]` 同步改为 `[ThreeBodySmoke]`/`[ThreeBodyFireTest]`。
  - 模块宏 `CHAOGEUE5_API → THREEBODY_API`；`CHAOGE_BO_WARDROBE_INL → THREEBODY_BO_WARDROBE_INL`。
  - `ChaogeBoWardrobe.inl / ChaogeBoWardrobeData.inl / ChaogeGameMode.cpp / ChaogeGameMode.h` 等全部随文件和符号改名。
- C# / UnrealSharp：
  - `Script/ChaogeGameplay.csproj → Script/ThreeBodyGameplay.csproj`（`AssemblyName=ThreeBodyGameplay`、`RootNamespace=ThreeBody.Gameplay`，排除 `ThreeBody.RuntimeGlue\**`）。
  - `Script/ChaogeFireRulesBridge.cs → Script/ThreeBodyFireRulesBridge.cs`：`namespace ThreeBody.Gameplay`、`UThreeBodyFireRulesBridge`、路径 `/Script/UnrealSharp.ThreeBodyFireRulesBridge_C`。
  - `Script/FireRules/*.cs`、`Stage/CSharp/Source/ChaogeFireRules` → `ThreeBodyFireRules`、`ChaogeFireRules.Tests` → `ThreeBodyFireRules.Tests`、`ChaogeFireRules.csproj` → `ThreeBodyFireRules.csproj`、测试项目同理；命名空间 `Chaoge.FireRules → ThreeBody.FireRules`。
  - `Stage/CSharp/Overlay` 全部：`ChaogeUE5.uproject → ThreeBody.uproject`、`Script/ChaogeGameplay.csproj`、`Script/ChaogeFireRulesBridge.cs`、`Source/ChaogeUE5/` 目录与 `ChaogeFireBridge.*`、`ChaogeGameMode.*`、`ChaogeUE5.Build.cs` 等。
  - `Stage/CSharp/Activate-UnrealSharp.ps1`、`Build-Rules.ps1`、`OpenEditor-WithUnrealSharp.ps1`、`README.md` 的路径/目标/程序集/日志校验同步改名（`ThreeBodyEditor`、`UnrealEditor-ThreeBody.dll`、`ThreeBodyGameplay.dll`、`Saved\Logs\ThreeBody.log` 等）。
- 构建/启动/调试/MCP 工具与活跃文档：
  - `Tools/OpenEditor.ps1`、`LowSpec.ps1`、`build_ue.ps1`、`SmokeTest.ps1`、`verify_all.ps1`、`EditorPIE.py`、`render_preview.py`、`verify_data.cjs`、`verify_ue_static.py`、`Tools/export_chaoge.cjs`（文件名保留，内容同步）、`Tools/ResidentReview/*.py` 与 README、`Tools/Cast/*`、`Tools/FabPass01/*`、`Tools/FabScene/*`（含当前 manifest/inventory）等。
  - `Config/DefaultEngine.ini`：默认 GameMode 指向 `/Script/ThreeBody.ThreeBodyGameMode`，并追加兼容重定向（见 4.2）。
  - `Config/DefaultGame.ini`：`ProjectName=ThreeBody`、标题/描述中的 `ChaogeUE5`/`Chaoge:` 更新；`Config/DefaultUnrealSharp.ini` 与 Overlay 注释路径更新。
  - 根 `AGENTS.md`、`README.md`、`.gitignore` 中项目名/路径同步更新。
  - 活跃文档白名单：`docs/UE5/LowSpec.md`、`SmokeTest.md`、`DATA_FORMAT.md`、`CAST_REFERENCE.md`、`FAB_SCENE.md`，以及 `Tools/**/README.md` 与 `Stage/CSharp/README.md`。
- 生成数据与哈希：
  - `Source/ThreeBody/Generated/ThreeBodyWorldData.h/.cpp` 随源改名/内容同步（命名空间 `ThreeBodyWorldData`，包含 `Generated/ThreeBodyWorldData.h`）。
  - `Tools/export_chaoge.cjs` 内容改写后自身 SHA-256 变化；`Content/Data/chaoge-world.json` 的 `meta.toolSha256` 与 `Tools/export-summary.json` 的 `toolSha256` 同步更新；`contentSha256` 与 `sourceSha256` 保持，`chaoge-terrain.bin` 字节不动。
  - `Tools/verify_ue_static.py` 补齐 `Dom/`、`Policies/`、`Serialization/` 允许头路径（UnrealSharp JSON 桥接已有依赖 `Json` 模块，旧校验器漏列；不改业务校验）。
- **CoreRedirects（写入 `Config/DefaultEngine.ini`）**：
  - `[/Script/Engine.Engine]` 加 `+ActiveGameNameRedirects=(OldGameName="ChaogeUE5",NewGameName="/Script/ThreeBody")` 与 `+ActiveGameNameRedirects=(OldGameName="/Script/ChaogeUE5",NewGameName="/Script/ThreeBody")`。
  - `[CoreRedirects]` 加 7 个 `ClassRedirects`（`/Script/ChaogeUE5.ChaogeCharacter → /Script/ThreeBody.ThreeBodyCharacter` 等全部 UCLASS，`A/U` 前缀按 UE 反射规则剥离）、1 个 UnrealSharp 托管桥接类重定向（`/Script/UnrealSharp.ChaogeFireRulesBridge_C → /Script/UnrealSharp.ThreeBodyFireRulesBridge_C`）及 `+PackageRedirects=(OldName="/Script/ChaogeUE5",NewName="/Script/ThreeBody")`。

### 4.2 明确保留不改的部分

- `.git/**`、`LICENSE`、`.gitattributes`；`reference/**`。
- `Content/**` 下全部二进制资产与资产文件名/内部：不重命名、不改写、不移动任何 `.uasset/.umap`；包括 `Content/Chaoge/**`、`Content/Guard/**`、`Content/Data/chaoge-terrain.bin`、`Content/Data/chaoge-fab-pass01.json` 等（仅生成 JSON `Content/Data/chaoge-world.json` 的 `toolSha256` 元字段更新）。
- 资产包路径与资产名：`/Game/Chaoge/...`、`Content/Chaoge/...`、`M_ChaogeFlame`、`M_ChaogeSmoke`、`M_ChaogeTerrain_PBR`、`M_ChaogeTerrain_Blend`、`T_Chaoge_*`、`/Game/Chaoge/Cast/...` 等全部原样保留以免断引用。
- `Plugins/**`（含 `Plugins/UnrealSharp` 官方源码、`UNREALSHARP_PIN.json`、插件构建产物与 `Stage/CSharp/Vendor|Downloads|DotNet|.dotnet-home|.nuget-packages`）。
- `Web/**` 整体保留（语言/内容资源）：`Web/js/chaoge-data.js`、`chaoge-world.js`、`chaoge-water.js`、`chaoge-app.js`、`chaoge-rocks.js`、`chaoge-erosion.js`、`chaoge-terrain-mat.js`、`Web/assets/chaoge-surface.js`、`Web/css/chaoge.css`、`?chaoge=`、`window.chaogeDebug`、`CHAOGE_BOUNDS` 等小写 `chaoge`/朝歌地图数据命名保持不变；`Tools/export_chaoge.cjs` 继续以 `Web/js/chaoge-data.js` 为共享数据源，工具中读取/校验该数据源与 `chaogeY` 的共享引用保留。
- 历史证据与备份：`docs/UE5/MIGRATION_REPORT.md`、`VALIDATION_REPORT.md`、`METAHUMAN_STATUS.md`、`MH_BO.md`、`WARDROBE_BO.md`、`RESIDENT_CSHARP_RESULT.md`、`FAB_INVENTORY.md`、`FAB_LIVE_CHECK.md`，以及当前并行会话新增且不在活跃白名单的 `CHINESE_GUARD.md`、`DARK_RUINS.md`、`FAB_PASS01.md` 等文档；`Saved/**`（日志、崩溃、自动保存、配置、截图证据等）；`Stage/CSharp/Backups|Checks|ActivationRecord.json|BuildVerification.json|base-hashes.json|manifest.json`、`*.bak-pre-unattended`；`Tools/Relocate/**`（历史迁移工具、备份、清单）；其他 `Stage/Gameplay/Fire|Hero|Land|Surface|SurfaceNext|UI|Wardrobe|Fab` 暂存/基线/补丁目录。
- 中文“朝歌”内容/原著语义不替换（脚本只替换精确 `Chaoge`/`ChaogeUE5` 等 ASCII 项目符号，不替换中文“朝歌”）。
- 小写 `chaoge` 数据/内容文件名与 `export_chaoge.cjs` 文件名保留；脚本只改其内部项目符号/路径。`Tools/export_chaoge.cjs` 改名后仍叫 `export_chaoge.cjs`，因为它是数据/内容管线文件名而非 `Chaoge` 前缀；若要进一步改为 `export_threebody.cjs` 需同步所有引用与哈希，不属于本次安全改名范围。

### 4.3 旧产物隔离与 C# 绑定重建准备

`-Execute` 会把以下旧生成物**移动**到 `Tools/RenameThreeBody/backups/<runId>/isolated/`（不删除）：

- `Script/ChaogeUE5.RuntimeGlue/`、`Script/bin/`、`Script/obj/`、`Script/ManagedChaogeUE5.sln`、`Script/ManagedChaogeUE5.sln.projects.json`。
- `Stage/CSharp/Source/ChaogeFireRules/{bin,obj}`、`Stage/CSharp/Source/ChaogeFireRules.Tests/{bin,obj}`。
- `Binaries/Win64/*ChaogeUE5*`（`UnrealEditor-ChaogeUE5.dll/.pdb/.patch_*`、`ChaogeUE5Editor.target` 等）、`Binaries/Win64/UnrealEditor.modules`、`UnrealEditor.uclasses`。
- `Binaries/Managed/net10.0/` 下 `ChaogeGameplay.*`、`ChaogeUE5.*`、`ChaogeUE5.RuntimeGlue.*`、`GlueCode.LoadOrder.json`、`UserCode.LoadOrder.json`（保留 `UnrealSharp*.dll` 等插件运行库）。
- `Intermediate/Build/BuildRules/ChaogeUE5*`、`Intermediate/Build/Win64/ChaogeUE5Editor`、`Intermediate/Build/Win64/x64/ChaogeUE5Editor`、`Intermediate/Build/Win64/UnrealEditor/Inc/ChaogeUE5`、`Intermediate/Build/Win64/x64/UnrealEditor/Development/ChaogeUE5`、`Intermediate/UnrealSharp/UHT/Editor/ChaogeUE5`、`Intermediate/UnrealSharp/Build`。

下一次构建/启动编辑器时将按新名重新生成（不是本工具在准备阶段生成，也不由工具打开 UE）：

- `Script/ThreeBody.RuntimeGlue/`（UnrealSharp 启动时自动生成）、`Script/ManagedThreeBody.sln(.projects.json)`（UAT 重新生成）。
- `Intermediate/UnrealSharp/UHT/Editor/ThreeBody/`、`Binaries/Managed/net10.0/ThreeBodyGameplay.dll`、`ThreeBody.RuntimeGlue.dll`、`ThreeBody.dll`、`UserCode.LoadOrder.json`、`GlueCode.LoadOrder.json` 等。
- `Binaries/Win64/UnrealEditor-ThreeBody.dll`、`ThreeBodyEditor.target`、`Intermediate/.../ThreeBody*`。

回滚已加固：若迁移后已重新编译/启动并生成了上述 `ThreeBody*` 生成物，`-Rollback` 会先把它们移动到 `backups/<runId>/quarantine-postmigration/...`（不删除），再恢复旧文件；因此不会因新生成物占位而失败。若迁移后改过源文件，回滚时新内容也会保留在 `quarantine/` 中（活动路径恢复为迁移时原状）。

## 5. 当前只读审计结果（最近一次真实 `-DryRun`）

- 初始真实 `-DryRun -QuietSeconds 0 -HidePlan` 结构预检通过：计划合计 **316** 项操作 = 隔离移动 **69** + 目录改名 **4** + 文件改名 **49** + 改写备份 **97** + 新文件写入 **97**。导出器工具哈希 `f5133489814d... → c0ca50f4f19a...`。
- 该次只读检查检测到 `UnrealEditor`（PID 29100）、`LiveCodingConsole`（PID 26700）并返回退出码 **10**；**未写入任何文件**，也未接触编辑器。
- 其他会话在准备期间新增了 `Content/Guard/**` 与 `docs/UE5/CHINESE_GUARD.md`、`DARK_RUINS.md`、`FAB_PASS01.md` 等，并更新了 `Tools/FabPass01/review_fab_pass01.py` 等。工具按分类保护二进制 Content 与未在白名单中的新文档；实际执行时以当下重新计算的 DryRun 计划为准，本 README 的操作数不会硬编码到脚本中。
- 已核对：当前工作区 C# 基线 9 个文件与 `Stage/CSharp/Overlay` 对应文件 SHA-256 全部一致；4 个 `Script/FireRules/*.cs` 与 `Stage/CSharp/Source/ChaogeFireRules` 对应文件一致（迁移对双方做同样改写，`Activate-UnrealSharp.ps1` 重跑时 C# 相同文件会被跳过/保留）。
- 注意：历史 PID 与工具默认值（如 `resident_mcp.py` 中 `DEFAULT_EDITOR_PID = 27876`）不随改名改变；下一次启动编辑器后请用实际 PID 显式传给 `run_via_resident_mcp.py` / `resident_mcp.py`，不要误连旧进程。

## 6. 下一位 OpenCode 执行步骤（等所有其他任务结束、编辑器已由人工关闭后）

### 6.1 前置停止与只读预检

1. 确认其他会话停止写入；由人工关闭当前 UE 编辑器（不要由脚本/命令强杀）；确认没有 `UnrealEditor*`、`UnrealEditor-Cmd`、`UnrealBuildTool`、`UnrealShaderWorker`、`AutomationTool`、`UnrealPak`、工作区 `dotnet/MSBuild/cl/link` 等进程，并等待至少 120 秒无写入（`-QuietSeconds 120`）。先只读查看 `git status --short`，确认并行会话的新改动已保存并理解本次迁移会改写/备份哪些文件。
2. 运行只读预检：

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -DryRun
   ```

   期望退出码 `0`（`RESULT: READY`）。若 `10`，按输出的 `BLOCK:` 处理进程/静默窗口后重跑；若 `20`，按 `STRUCTURAL / PREFLIGHT ERRORS` 修正输入或冲突（不要强行执行）。`-HidePlan` 可只看摘要；加上完整计划会逐项列出隔离/改名/改写文件。
3. 如果 DryRun 计划计数与本 README 第 5 节不同，属于其他任务新增/改动导致的正常重算；逐项核对新增的改写在你的预期内。

### 6.2 一次性执行与只读复核

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Execute
```

- 成功退出码 `0`，末尾 `RESULT: EXECUTE_OK`；记录输出中的 `<runId>` 与 `manifest` 路径。生成 `Tools\RenameThreeBody\runs\<runId>\manifest.json`、`backups\<runId>\edits|isolated`。若失败退出 `30`，先读 `manifest.json` 的 `error/status` 与 `runs\<runId>\rollback-*.json`，不要直接重复 `-Execute`（已存在 `ThreeBody*` 会被预检拒绝）。
- 只读复核（全部不编译、不启动 UE）：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Verify
  node "E:\Projects\ThreeBody\Tools\export_chaoge.cjs" --check
  node "E:\Projects\ThreeBody\Tools\verify_data.cjs"
  python -B "E:\Projects\ThreeBody\Tools\verify_ue_static.py"
  ```

   - 2026-12-22 真实执行（`20261222-011023`）在 `-Execute` 后首轮 `-Verify` 为 **93/0**；重建/启动后工具修正为 **94 项**：`Script/bin` 与 `Script/obj` 允许由新构建重新生成，但要求内部无任何 `Chaoge` 文件名；`GlueCode.LoadOrder.json` / `UserCode.LoadOrder.json` 允许存在，但要求内容不含 `Chaoge`（实际分别为 `["ThreeBody"]` 与 `["ThreeBodyGameplay","ThreeBody.RuntimeGlue"]`）。重建后复跑 `-Verify` 为 **94/0 PASS**。

   期望：工具 `VERIFY_PASS`（本次样本为 93 项检查；真实执行首轮为 93 项检查）；`export_chaoge.cjs --check` 5 个产物全部 `OK`；`verify_data.cjs` 201/201；`verify_ue_static.py` 0 失败。工具已把 `verify_ue_static.py` 的 JSON 头白名单补上。

### 6.3 C# 绑定重新生成（在允许编译/重开编辑器时按顺序做；不是本次准备阶段动作）

1. （可选，先验证纯 C# 规则与单测，不启动 UE，不编译 C++）：

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\Build-Rules.ps1"
   ```

   `Build-Rules.ps1` 已改为 `Source\ThreeBodyFireRules.Tests\ThreeBodyFireRules.Tests.csproj`，使用 `Stage\CSharp\DotNet` 隔离 SDK；预期 `RESULT=PASS`（此前的 85 项测试）。若只做迁移验收可跳过此可选步骤。

2. 确认没有 UE 进程后，先预检再执行 UnrealSharp 接入/重建（UBT + UAT；不会自动重启/关闭编辑器）：
   - **注意（2026-12-22 已激活场景）**：若 `Plugins\UnrealSharp` 与覆盖层已激活（本次改名即如此），**不要重跑 `Activate-UnrealSharp.ps1`**（避免重复激活/覆盖）；直接使用项目内 `Stage\CSharp\DotNet` 隔离环境执行等价命令：`Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -WaitMutex -FromMsBuild -MaxParallelActions=2`、`RunUAT.bat BuildUserSolution -ScriptsForProject="E:\Projects\ThreeBody\ThreeBody.uproject" -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -OutputPath="E:\Projects\ThreeBody\Binaries\Managed\net10.0" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2`，再运行 `Stage\CSharp\Build-Rules.ps1`。本次实测 UBT `Result: Succeeded`、UAT `BUILD SUCCESSFUL`、规则单测 85/85。

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\Activate-UnrealSharp.ps1" -DryRun
   powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\Activate-UnrealSharp.ps1"
   ```

   - 脚本会使用改名后的 Overlay（`Stage\CSharp\Overlay\ThreeBody.uproject` 等）与 `Source\ThreeBodyFireRules`，构建 `ThreeBodyEditor`、`ThreeBodyGameplay.dll` 并写 `Binaries\Managed\net10.0\UserCode.LoadOrder.json`（应包含 `"ThreeBodyGameplay"`）；`Binaries\Win64\UnrealEditor-ThreeBody.dll` 必须存在。旧的9个 Overlay 基线文件与对应活动文件一致，若你此后改过活动 `Source`，脚本可能报冲突并要求确认；不要在未确认时传 `-ForceSourceOverlay`（它会先备份再覆盖）。
   - 若 C# 规则源码在迁移后已手工改动，先同步 `Stage\CSharp\Source\ThreeBodyFireRules` 与 `Script\FireRules`，避免独立单测与运行时副本不一致。

3. 启动同一个常驻编辑器（只有用户允许重开且只重开一次时；优先编辑器内 Selected Viewport PIE + Live Coding）：

   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\OpenEditor-WithUnrealSharp.ps1" -Unattended -NoWait
   ```

   - `-Unattended` 使包装器先执行 `Tools\OpenEditor.ps1 -DryRun` 预检后以低配 + `-unattended` 启动唯一一次；`-NoWait` 避免无主窗口时等待 75 秒返回 6。本次实测 PID 11292 启动成功、`ThreeBodyGameplay.dll` 与 `ThreeBody.RuntimeGlue.dll` 加载、`C# Hot Reload is ready`、MCP 8000 就绪；后续请用实际 PID（本次 11292）传 `--expected-pid`。

   - 该包装器已更新为项目 `ThreeBody.uproject`、`ThreeBody` 模块/日志路径 `Saved\Logs\ThreeBody.log`，继续调用 `Tools\OpenEditor.ps1` 并注入项目内 .NET 10 隔离环境。不要重复弹独立游戏窗口；不要自动重启/关闭编辑器。
   - 首次启动时 UnrealSharpRuntimeGlue 会重新生成 `Script\ThreeBody.RuntimeGlue\`、`Intermediate\UnrealSharp\UHT\Editor\ThreeBody\`、`Binaries\Managed\net10.0\ThreeBody.dll`（glue）、`ThreeBody.RuntimeGlue.dll`、新的 `UserCode.LoadOrder.json` / `GlueCode.LoadOrder.json` 等；应只看到新程序集，不再出现旧 `ChaogeGameplay` / `ChaogeUE5.RuntimeGlue` 活动产物（旧物已在 `backups\<runId>\isolated`）。
   - 在 `Saved\Logs\ThreeBody.log` 核对桥接与构建：C# 类型 `/Script/UnrealSharp.ThreeBodyFireRulesBridge_C`（原 `ChaogeFireRulesBridge_C` 已重定向/改名）、`UThreeBodyFireRulesBridge`、`ThreeBodyGameplay`、`LogThreeBody`、`ThreeBodyFollower` / `ThreeBodyWardrobe` 等。若出现旧程序集/旧类路径残留或加载失败，停止继续，检查 `manifest.isolated/rewrites` 与活动路径，不要把历史备份直接删除；可按 6.4 回滚或只隔离新生成物后重试。
   - 编辑器内验证仍沿用手动步骤 `Tools\ResidentReview\*.py` / `Tools\Cast\run_via_resident_mcp.py --expected-pid <实际PID>`；传给 MCP 的 PID 要是新编辑器真实 PID，脚本默认历史 PID 27876 已过时。

### 6.4 回滚

```powershell
# 只读预览回滚动作（含 post-migration 新生成物隔离提示）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Rollback -DryRun -Manifest "E:\Projects\ThreeBody\Tools\RenameThreeBody\runs\<runId>\manifest.json"

# 实际回滚（要求无 UE/构建进程并满足静默窗口）
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Rename-ThreeBody.ps1" -Rollback -Manifest "E:\Projects\ThreeBody\Tools\RenameThreeBody\runs\<runId>\manifest.json"
```

- 回滚逆序：先把迁移后新生成的 `ThreeBody*` 产物（`Script/ThreeBody.RuntimeGlue`、新 `Script/bin|obj`、新 `ManagedThreeBody.sln*`、新 `Binaries/*ThreeBody*`、新 `ThreeBodyGameplay/GlueCode/UserCode` 产物、`Intermediate/UnrealSharp/UHT/Editor/ThreeBody`、`Intermediate/UnrealSharp/Build`、`Stage/.../ThreeBodyFireRules*/bin|obj` 等）移动到 `backups\<runId>\quarantine-postmigration\`；再逆序撤销改写/改名/隔离并恢复原旧 DLL/旧 RuntimeGlue/旧 sln 等；改写后的 ThreeBody 文件保存在 `backups\<runId>\quarantine\`。
- 回滚报告写在 `runs\<runId>\rollback-<时间>.json`；若 `ok=false` 或退出 `30`，按报告逐条处理，不要删除原文件。回滚不会恢复/删除新建的空目录。
- 具体回滚已由样本预演验证：`missing=0 changed=0`、无额外活动文件，旧文件全部字节级恢复，新生成物全部在隔离区。

## 7. 隔离样本预演（本次已执行）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Tools\RenameThreeBody\Invoke-Preview.ps1"
```

- 只在系统临时目录创建 `RenameThreeBodyPreview-*`（不删除旧样本；每次唯一），复制代表性子集和模拟旧/新生成物，不触碰真实仓库，不编译，不启动任何 UE 进程。
- 最近一次结果：**28/28 通过**，包括工具 DryRun/Execute/Verify、`export_chaoge.cjs --check`、`verify_data.cjs`（201/201 项）、`verify_ue_static.py`、`Rollback -DryRun`、实际 Rollback 后原文件快照逐文件 SHA-256 一致、模拟迁移后新生成物被隔离到 `quarantine-postmigration`、回滚后 DryRun 再次通过。详见 `PREVIEW_REPORT.md`。
