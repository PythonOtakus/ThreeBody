# ThreeBody 全工程统一改名结果记录（2026-12-22）

- 工程根：`E:\Projects\ThreeBody`（UE 5.9.0-61469031 安装版）
- 当前唯一常驻编辑器：**`UnrealEditor.exe` PID 11292**（`ThreeBody.uproject`，低配 + `-unattended`，无 PIE，Responding=True）
- 迁移执行：`Tools\RenameThreeBody\Rename-ThreeBody.ps1 -Execute`，runId **`20261222-011023`**，结果 **`EXECUTE_OK`**
- C# 绑定：`UnrealSharp` 已激活状态保持，**未重复运行** `Activate-UnrealSharp.ps1` 真实接入；通过项目内隔离 .NET 10 环境重建 `ThreeBodyEditor`、`ThreeBodyGameplay` 与规则单测
- 结论先行：**全部步骤完成并通过验证**。旧编辑器经官方 MCP `ExitEditor`（不丢弃未保存修改）正常关闭一次；真实迁移 316 项操作完成；UBT/UAT/85 项单测全部成功；唯一一次启动 PID 11292 成功；Selected Viewport PIE 实测工程路径、类名、C# 接管、Bo 角色、Fab 岩石/营火、交互、动画骨架重定向与截图全部通过；PIE 已退出，PID 11292 保持常驻。

---

## 1. 关闭旧编辑器前核验与备份

### 1.1 官方 MCP 状态（PID 29100）

证据：`Saved/ResidentReview/pre_rename_state.json`

- 官方 MCP `initialize`：`serverInfo.name=unreal-mcp`、`5.9.0-61469031`；`processId=29100`、`projectName=ChaogeUE5`、`projectFile=E:/Projects/ThreeBody/ChaogeUE5.uproject`、`projectDirectory=E:/Projects/ThreeBody/`
- `IsPIERunning = false`，世界仅 `/Engine/Maps/Entry`（Editor，无 PIE 世界）
- `GetOpenAssets = []`、`GetSelectedAssets = []`
- Python 只读：`dirty_map=[]`、`dirty_content=[]`、`editor_world=/Engine/Maps/Entry.Entry`——**无未保存项目/关卡/资产**
- 进程：`UnrealEditor.exe PID=29100`（`ChaogeUE5.uproject -NoSplash -unattended -ExecCmds=...`）与 `LiveCodingConsole PID=26700`

### 1.2 备份与基线清单

- 关键文件备份：`Stage\CSharp\Backups\pre-rename-20261222-010457\`，14 个文件（`ChaogeUE5.uproject`、4 个 `Config/*.ini`、Script 两项、Stage/CSharp 脚本与 Overlay、`Tools\OpenEditor.ps1`、`Tools\export_chaoge.cjs`、`EditorPerProjectUserSettings.ini`），逐文件 SHA-256 记录 `pre-rename-backup.json`
- Content 基线：`Saved\ResidentReview\pre_rename_content_manifest.json`（688 文件 / 2,516,466,804 B，逐文件路径+大小+SHA-256）
- 活动文件基线：`Saved\ResidentReview\pre_rename_active_manifest.json`（1978 文件）

### 1.3 正常关闭旧编辑器（唯一一次）

- 通过官方 MCP `EditorToolset.EditorAppToolset.ExitEditor` 调用，参数默认 `bDiscardUnsavedChanges=false`（不丢弃未保存工作）
- 云端/本地关闭日志：`Saved\Logs\ChaogeUE5_2.log` 末尾（本机 01:07:27–01:07:33）依次 `LogExit: Object subsystem successfully closed` → `LogHttpServerModule: All listeners stopped` → `LogExit: Exiting` → `Log file closed`
- 确认退出：PID 29100 不存在，`LiveCodingConsole` 随编辑器一起退出；无 UE/构建进程残留
- 未重启旧编辑器、未杀进程

### 1.4 新编辑器启动前配置（避免恢复资产页签）

- 备份并最小修补 `Saved\Config\WindowsEditor\EditorPerProjectUserSettings.ini`：
  - 备份：`Stage\CSharp\Backups\EditorPerProjectUserSettings-20261222-012850-pre-threebody.ini`（字节级一致）
  - `RestoreOpenAssetTabsOnRestart=NeverRestore`（原已保持）、`CleanShutdown=True`（旧进程退出时写回 `False`，补为 True）、无 `OpenAssetsAtExit` 行；其余 3237 个 CRLF/设置保持不变
  - `Saved\Autosaves\PackageRestoreData.json` 为 `RestoreEnabled=false, Packages=[]`，未删除任何用户文件

---

## 2. 真实改名执行（DryRun / Execute / Verify）

### 2.1 DryRun

- 关闭后等待 120 秒静默窗口，执行 `Rename-ThreeBody.ps1 -DryRun`：退出码 **0**，`RESULT: READY`，`environment blockers: none`
- 计划：`totalOps=316 isolateMoves=69 renameDirs=4 renameFiles=49 rewriteBackups=97 creates=97`

### 2.2 Execute

- 执行 `Rename-ThreeBody.ps1 -Execute`：退出码 **0**，`RESULT: EXECUTE_OK`
- Manifest：`Tools\RenameThreeBody\runs\20261222-011023\manifest.json`（status=`completed`，ops=316，rewrites=97，isolated=69）
- 备份：`Tools\RenameThreeBody\backups\20261222-011023\`（`edits/` 97 个改写前原件 + `isolated/` 旧生成物；共 555 个文件），无删除
- 执行后内置复核：`checks=93 failures=0`

### 2.3 只读复核与校验

| 检查 | 结果 |
|---|---|
| `Rename-ThreeBody.ps1 -Verify`（迁移后首轮） | `checks=93 failures=0`，**VERIFY_PASS** |
| `node Tools\export_chaoge.cjs --check` | 5 个产物全部 `OK`（退出码 0） |
| `node Tools\verify_data.cjs` | 通过 201 项 / 失败 0 项（退出码 0） |
| `python -B Tools\verify_ue_static.py` | 通过 1031 项 / 失败 0 / 提示 0（退出码 0） |
| Content 逐文件哈希对比（迁移后、启动前） | 688 文件：`missing=0 added=0 changed=1`，仅 `Content/Data/chaoge-world.json` 的 `toolSha256`（`6b88e2868a5e→2d220b3ffd0c`，大小仍 1,908,447 B）；`chaoge-terrain.bin` 与其余 686 个资产（含 `/Game/Chaoge/**`、`/Game/Guard/**`、`/Game/Iceland_Environment/**`、`/Game/Vefects/**`）字节不变 |
| 构建/启动后二次 Content 对比 | 同前：`missing=0 added=0 changed=1`（仍仅该 JSON），PIE 未保存/改写任何资产 |

### 2.4 关键改名结果

- 根：`ChaogeUE5.uproject → ThreeBody.uproject`（SHA-256 `1d31c85e9a558778b1e1d6daa9c82ef0d78d6458044615faa12fe469b8d97550`，554 B）；模块 `ChaogeUE5 → ThreeBody`；`UnrealSharp`/`ProceduralMeshComponent`/`MetaHumanCharacter` 插件保持启用
- 源码：`Source/ChaogeUE5/ → Source/ThreeBody/`；`ChaogeUE5.Target.cs → ThreeBody.Target.cs`；`ChaogeUE5Editor.Target.cs → ThreeBodyEditor.Target.cs`；C++ 文件/类/符号 `Chaoge* → ThreeBody*`（`AThreeBodyGameMode`、`AThreeBodyCharacter`、`AThreeBodyWorldDirector`、`AThreeBodyHUD`、`AThreeBodyPlayerController`、`AThreeBodyFireFXActor`、`UThreeBodyHeroAppearance`、`FThreeBodyFireRulesBridge`、`LogThreeBody`、`THREEBODY_API` 等）；`Source/ThreeBody/Generated/ThreeBodyWorldData.h/.cpp`
- C#：`Script/ThreeBodyGameplay.csproj`（`AssemblyName=ThreeBodyGameplay`、`RootNamespace=ThreeBody.Gameplay`，排除 `ThreeBody.RuntimeGlue\**`）；`Script/ThreeBodyFireRulesBridge.cs`（`namespace ThreeBody.Gameplay`、`UThreeBodyFireRulesBridge`）；`Script/FireRules/*.cs` 与 `Stage/CSharp/Source/ThreeBodyFireRules*`（`namespace ThreeBody.FireRules`）；`Stage/CSharp/Overlay` 同步（`ThreeBody.uproject`、`Source/ThreeBody/*`、`Script/ThreeBody*`）
- 配置：`Config/DefaultEngine.ini` 默认及服务器 GameMode 指向 `/Script/ThreeBody.ThreeBodyGameMode`；`Config/DefaultGame.ini` `ProjectName=ThreeBody`；`Config/DefaultUnrealSharp.ini` 保持 `bEnableNamespaceSupport=False`
- `CoreRedirects`（写入 `Config/DefaultEngine.ini`）：
  - `[/Script/Engine.Engine]`：2 条 `ActiveGameNameRedirects`（`ChaogeUE5` 与 `/Script/ChaogeUE5` → `/Script/ThreeBody`）
  - `[CoreRedirects]`：7 条 `ClassRedirects`（`/Script/ChaogeUE5.Chaoge{Character,FireFXActor,GameMode,HUD,PlayerController,WorldDirector,HeroAppearance}` → `/Script/ThreeBody.ThreeBody*`）、1 条 UnrealSharp 托管类重定向（`/Script/UnrealSharp.ChaogeFireRulesBridge_C → /Script/UnrealSharp.ThreeBodyFireRulesBridge_C`）、1 条 `PackageRedirects=(OldName="/Script/ChaogeUE5",NewName="/Script/ThreeBody")`
- 工具/文档：`Tools/ResidentReview/*`、`Tools/Cast/*`、`Tools/FabPass01/*`、`Tools/FabScene/*`、`Tools/export_chaoge.cjs`（及其工具哈希 `f5133489814d…→c0ca50f4f19a…` 同步到 `Content/Data/chaoge-world.json` 与 `Tools/export-summary.json`）、`Tools/OpenEditor.ps1`、`LowSpec.ps1`、`build_ue.ps1`、`SmokeTest.ps1`、`verify_all.ps1`、`verify_data.cjs`、`verify_ue_static.py`、`Stage/CSharp/{Activate-UnrealSharp,OpenEditor-WithUnrealSharp,Build-Rules}.ps1`、`Stage/CSharp/README.md`、根 `AGENTS.md`/`README.md`/`.gitignore`、活跃 `docs/UE5/{LowSpec,SmokeTest,DATA_FORMAT,CAST_REFERENCE,FAB_SCENE}.md` 全部已改写并对齐
- 明确未动：`Content/**` 资产文件名/路径与二进制（仅 `chaoge-world.json` 元哈希）、`/Game/Chaoge/**` 等资产包引用、`Plugins/**`、`Web/**`（小写 `chaoge` 数据/内容命名保留）、`reference/**`、`.git/**`、历史文档与迁移前 `Stage` 暂存/备份、`Saved/**`（日志等保留）；`Tools/Relocate/**` 未触碰；未执行任何 `git` 写操作或提交

### 2.5 迁移工具修正（构建后 `-Verify` 判定）

- 真实 `-Execute` 后首轮 `-Verify` 为 93/0 通过。完成重建/首次启动后，新构建按设计重新生成 `Script/bin`、`Script/obj` 与 `Binaries/Managed/net10.0/{UserCode,GlueCode}.LoadOrder.json`（旧物已在 `isolated`，新目录/文件内 0 个 `Chaoge` 名/引用），原 `-Verify` 仍按迁移前状态要求这些路径不存在，因此产生 3 项误报
- 已修正 `Tools/RenameThreeBody/Rename-ThreeBody.ps1` 的 `Invoke-PostVerify`：
  - 允许 `Script/bin`、`Script/obj` 存在，但要求其内无任何 `Chaoge` 名称文件
  - 允许新 LoadOrder JSON 存在，但要求其内容不含 `Chaoge`；仍禁止旧 `Chaoge*` 托管 DLL/旧原生模块/旧目录
- 修正后 PowerShell 语法解析 0 错误，重建后 `-Verify`：**`checks=94 failures=0 RESULT: VERIFY_PASS`**（退出码 0）
- 同步更新 `Tools/RenameThreeBody/README.md`（执行状态、94 项说明、已激活场景不重跑 `Activate-UnrealSharp.ps1` 的说明、`-Unattended -NoWait` 启动说明）

---

## 3. 隔离 .NET 10 重建与旧产物清理

未运行 `Activate-UnrealSharp.ps1` 真实激活；预先只读执行 `Activate-UnrealSharp.ps1 -DryRun` 确认预检通过（0 错误）。构建全部在临时脚本注入的项目内隔离环境执行（不写系统 PATH/注册表）：

- `DOTNET_ROOT=E:\Projects\ThreeBody\Stage\CSharp\DotNet`、`PATH` 前置同目录、`UE_USE_SYSTEM_DOTNET=1`、`UE5Rules_DefineConstants=UE_5_8_OR_LATER`、`DOTNET_CLI_HOME=Stage\CSharp\.dotnet-home`、`NUGET_PACKAGES=Stage\CSharp\.nuget-packages`、`MSBUILDDISABLENODEREUSE=1`
- 项目内 `dotnet --version = 10.0.405`

### 3.1 UBT `ThreeBodyEditor`

- 命令：`Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -WaitMutex -FromMsBuild -MaxParallelActions=2`
- 结果：退出码 0，`[252/252] WriteMetadata ThreeBodyEditor.target`，`Result: Succeeded`（含 UnrealSharp 插件模块与游戏模块；`Log: Saved\Logs\rename-ubt-ThreeBodyEditor.log`）
- 产物：`Binaries\Win64\UnrealEditor-ThreeBody.dll` **2,830,848 B**，SHA-256 `f6271cb1047b702a57f5d8c5015d2b37810e0dc52043edeb889ca4aa24bb9390`；`UnrealEditor.modules` 仅 `{"ThreeBody":"UnrealEditor-ThreeBody.dll"}`；`UnrealEditor.uclasses` 已生成；`Binaries\Win64` 无旧 `*ChaogeUE5*`

### 3.2 UAT `BuildUserSolution`

- 命令：`RunUAT.bat BuildUserSolution -ScriptsForProject="E:\Projects\ThreeBody\ThreeBody.uproject" -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -OutputPath="E:\Projects\ThreeBody\Binaries\Managed\net10.0" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2`
- 结果：退出码 0，`BUILD SUCCESSFUL`（`AutomationTool exiting with ExitCode=0`；`Log: Saved\Logs\rename-uat-BuildUserSolution.log`）
- 产出（构建后）：`ThreeBodyGameplay.dll` 22,016 B，SHA-256 `050ce8cfb132885ac6c7e4fee0cf4a9ecb625ce3bb6ee3667c6e78cc41a36bc7`；`UserCode.LoadOrder.json` 初始 `{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBodyGameplay"]}`；`GlueCode.LoadOrder.json` `{"Priority":100,"Collectible":false,"LoadOrder":["ThreeBody"]}`

### 3.3 规则单测

- `Stage\CSharp\Build-Rules.ps1`（隔离 SDK 10.0.405、`-m:2`、`Stage\CSharp\Source\ThreeBodyFireRules*`）：退出码 0，**`TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS`**（`Log: Saved\Logs\rename-Build-Rules.log`）

### 3.4 旧产物隔离与无重复/旧引用确认

- 被隔离（位于 `Tools\RenameThreeBody\backups\20261222-011023\isolated\`）：旧 `Script/ChaogeUE5.RuntimeGlue`、`Script/bin`、`Script/obj`、`ManagedChaogeUE5.sln(.projects.json)`、Stage 规则 `bin/obj`、全部 `Binaries/Win64/*ChaogeUE5*`（含 Live Coding patch 文件）、`Binaries/Managed/net10.0/Chaoge*` 与旧 LoadOrder、`Intermediate/Build/BuildRules/ChaogeUE5*`、`Intermediate/Build/Win64/.../ChaogeUE5*`、`Intermediate/UnrealSharp/UHT/Editor/ChaogeUE5`、`Intermediate/UnrealSharp/Build`
- 重建后活动路径（`Source/Script/Config/Tools/Stage/Overlay/Binaries/Intermediate/Plugins/UnrealSharp`，排除备份）旧名文件/目录扫描：**0**
- `Binaries\Managed\net10.0` 仅：`ThreeBody.dll`、`ThreeBodyGameplay.dll`、`ThreeBody.RuntimeGlue.dll`、`UnrealSharp*.dll`、`Microsoft.Build.Locator.dll` 及运行时 JSON；无 `Chaoge*`
- 首次编辑器启动自动生成 `Script\ThreeBody.RuntimeGlue\`（`ThreeBody.RuntimeGlue.csproj`、`GameplayTags.cs`、`TraceChannel.cs`、`bin/obj`）与 `Intermediate\UnrealSharp\UHT\Editor\ThreeBody\`；`Memo`/LoadOrder 更新为 `{"Priority":100,"Collectible":false,"LoadOrder":["ThreeBody"]}`（GlueCode）与 `{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBody.RuntimeGlue","ThreeBodyGameplay"]}`（UserCode，SHA-256 `1b19c6d482375cbece896de1952487b53f90497d9cf86732950ad29e09c15351`，91 B）
- 无重复编译/重复程序集：单次 UBT/UAT 构建；`ThreeBody.RuntimeGlue.dll` 9,728 B（SHA-256 `9f6ebf34057f95df4b8005e79c7e50e6c4c8eed0d7be67fdfe1e66a9961949d2`）；`UnrealSharp` 插件 8 个 DLL 均存在；构建日志无 `Chaoge`/CS 错误/重复冲突

---

## 4. 唯一一次启动与常驻编辑器验收（PID 11292）

### 4.1 启动

- 命令：`powershell -NoProfile -ExecutionPolicy Bypass -File "E:\Projects\ThreeBody\Stage\CSharp\OpenEditor-WithUnrealSharp.ps1" -Unattended -NoWait`
- 包装器先经 `Tools\OpenEditor.ps1 -DryRun` 返回 `READY`，再以完整低配参数启动：
  `ThreeBody.uproject -NoSplash -unattended -ExecCmds="r.DynamicGlobalIlluminationMethod 0, r.ReflectionMethod 0, r.Lumen.DiffuseIndirect.Allow 0, r.Lumen.Reflections.Allow 0, r.Shadow.Virtual.Enable 0, r.Streaming.PoolSize 1024, r.ScreenPercentage 67, t.MaxFPS 30"`
- 启动器输出 `Started UnrealEditor.exe PID=11292`，退出码 0；**未再启动第二次**；未打开独立游戏窗口/进程
- 日志：`Saved\Logs\ThreeBody.log`；关键启动行：RuntimeGlue `RunUAT task completed` → `Successfully loaded plugin: 'ThreeBodyGameplay'` → `Successfully loaded plugin: 'ThreeBody.RuntimeGlue'` → `Project 'ThreeBodyGameplay' loaded for incremental generation` → `C# Hot Reload is ready.` → `Starting MCP server on port 8000`；无 CS0579/Fatal/D3D12 OOM/RequestExitWithStatus
- 启动初期一次 `status.py` 因编辑器慢任务提示被阻塞（工具未做任何修改），等待就绪后重试成功；没有重启

### 4.2 官方 MCP 只读核验（经 `Tools\ResidentReview\resident_mcp.py`，PID 11292）

- `status.py --expected-pid 11292`：
  `editor_pid=11292`、`project=E:/Projects/ThreeBody/`、`engine=5.9.0-61469031`、`pie_running=False (pie_worlds=0)`、world 仅 `/Engine/Maps/Entry`
- 最终状态证据 `Saved\ResidentReview\post_rename_final_state.json`：MCP `projectName=ThreeBody`、`projectFile=E:/Projects/ThreeBody/ThreeBody.uproject`；PIE 停止后 `dirty_map=[]`、`dirty_content=[]`、`openAssets=[]`
- 类名（Python `unreal.load_class` 全部解析成功）：
  - `/Script/ThreeBody.ThreeBodyGameMode`
  - `/Script/ThreeBody.ThreeBodyCharacter`
  - `/Script/ThreeBody.ThreeBodyWorldDirector`
  - `/Script/ThreeBody.ThreeBodyHUD`
  - `/Script/ThreeBody.ThreeBodyPlayerController`
  - `/Script/ThreeBody.ThreeBodyFireFXActor`
  - `/Script/ThreeBody.ThreeBodyHeroAppearance`
  - `/Script/UnrealSharp.ThreeBodyFireRulesBridge_C`
- 配置默认 GameMode：`GameMapsSettings.global_default_game_mode.export_text() = /Script/ThreeBody.ThreeBodyGameMode`
- PIE 内运行时类：GameMode `/Script/ThreeBody.ThreeBodyGameMode`、PlayerController `/Script/ThreeBody.ThreeBodyPlayerController`、Hero `/Script/ThreeBody.ThreeBodyCharacter`、HUD `/Script/ThreeBody.ThreeBodyHUD`、Director `/Script/ThreeBody.ThreeBodyWorldDirector`
- 重定向核验：
  - `Config\DefaultEngine.ini` 中 2 条 `ActiveGameNameRedirects`、7 条 C++ `ClassRedirects`、1 条 UnrealSharp 桥接类重定向、1 条 `PackageRedirects` 全部存在并通过 `-Verify`；启动日志无 `LogCoreRedirects` 错误/告警
  - 旧/新类路径：直接 Python `load_class/load_object` 旧 `/Script/ChaogeUE5.*` 返回 null——引擎 `ClassRedirects` 在 LinkerLoad/资产导入解析阶段生效，而非直接运行时类查找；已扫描全部 688 个 Content 文件，0 个包含 `ChaogeUE5`/`ChaogeGameMode`/`ChaogeCharacter`/`ChaogeFireRulesBridge` 旧引用，无旧资产依赖被破坏
  - 动画骨架重定向：PIE 日志 `ThreeBodyFollower: ANIM ... anim_skel=/MetaHumanCharacter/Female/Medium/NormalWeight/Body/metahuman_base_skel... body_skel=/Game/Chaoge/Cast/MH_Bo_Optimized/Common/Female/Medium/NormalWeight/Body/metahuman_base_skel... retarget=UE_skeleton_name_remap`（真实 Bo 动画重定向生效）

### 4.3 Selected Viewport PIE 启动与运行证据

- 启动：`python Tools\ResidentReview\start_pie.py --expected-pid 11292` → `PlayMode_InViewPort`，PIE world `/Engine/Maps/UEDPIE_0_Entry.Entry`（报告 `Saved\ResidentReview\pie\start_20261222_013241.json`）
- **C# 接管**：`LogThreeBody: Display: [FireBridge] UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C）。`（整段日志 takeover=1，fallback=0，无 `C++ 营火规则回退生效` 警告）
- **Bo 真实 MetaHuman / Wardrobe**：
  - `ThreeBodyFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low blueprint=/Game/Chaoge/Cast/MH_Bo_Optimized/Bo_UE_Optimized_Low/BP_Bo_UE_Optimized_Low.BP_Bo_UE_Optimized_Low_C`
  - Body 342 骨 / Face 875 骨（843 面部骨）/ Outfit 默认 `MHC_Bo_Candidate_Outfits` 隐藏
  - `ThreeBodyWardrobe: attached Bo wardrobe verts=18298 tris=32205 baseVerts=17986 baseTris=31695 extraVerts=312 extraTris=510 weatherVerts=4327 swayVerts=1688 joints=78 missingJoints=0 ... material=/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe fallbackMat=0`
  - `WARDROBE_HOOK ... default_outfit_hidden=1 fallback=off`；`HAIR_STYLE grooms_tuned=1 length_scale=1.16 names=Hair`
  - PIE 内组件：Bo `BP_Bo_UE_Optimized_Low_C_0` Body/Face/Hair+5 Groom 可见、`SkeletalMesh`（默认 Outfits）不可见、`ProceduralMeshComponent_0` 可见且材质 `M_BoWardrobe`
- **Fab 岩石/营火**：
  - `ThreeBodyFabPass01: BUILD config_ok=1 rocks=18 collision_boxes=12 rock_tris=219663 foliage=0 foliage_tris=0 campfire_vfx=1 audio=1`
  - `CAMPFIRE_VFX attached system=/Game/Vefects/Free_Fire/Shared/Particles/NS_Fire_Small_Simple.NS_Fire_Small_Simple actor=NiagaraActor_0 fire=0 scale=1.10 ... lit=0 legacy_dynamic_suppressed=1`
  - `CAMPFIRE_AUDIO attached sound=/Game/Vefects/Free_Fire/Shared/Audio/SFX_FireSmall_L.SFX_FireSmall_L volume=0.55 lit=0`
  - PIE 内只读检查：18 个 `StaticMeshComponent` 使用 `SM_Mountain_08`/`SM_Mountain_09`（`/Game/Iceland_Environment/...`）且可见；12 个 `BoxComponent`（`BoxComponent_0..11`，含 `[234.7,234.7,53.6]` 等半尺寸）；点燃后 `NiagaraComponent0` `visible=true`、asset=`NS_Fire_Small_Simple`；`AudioComponent_0` sound=`SFX_FireSmall_L`
- **交互与 C# 规则**（`interaction_probe.py --expected-pid 11292`）：
  - 木箱 5 次 E：`handledTicks=[1,1,1,1,1]`
  - 同伴：对话后周文王移动 868.1 cm、Bo 移动 1015.6 cm；按 W 后主角 369.0 cm、周文王 319.9 cm、Bo 450.6 cm；距主角 545.0 / 606.6 cm
  - 营火：3 捆碎柴 + 3 次打火共 6 次 E：`handledTicks=[1,1,1,1,1,1]`；日志依次“三捆碎柴已在手”→“第一次打火只溅火星”→“第二次打火仍只溅火星”→“枯树下的营火重新燃起”；日志 `CAMPFIRE_STATE fire=0 lit=1 vfx_active=1 audio=1`
  - `newJournalLines=7`（`LOG_PATH` 已指向 `Saved/Logs/ThreeBody.log`，旧日志路径问题已随改名修正）
  - 托管 C# 路径：3 捆柴/3 次打火/Tick/ResetAll 等调用均成功，回退 0 次
- **Bo 火边取暖表演**：将主角引导至火塘旁后，日志 `ThreeBodyFollower: BO_PERF state=warm_fire real_metahuman=Bo dist_fire_cm=126 lean_deg=4.7 look_yaw=41.6 warm=0.74 anim=idle wardrobe_secondary=on`（另有 `state=cold_brace` 起始态）

### 4.4 截图证据（全部官方 `SceneCaptureToolset.CaptureGameViewport`，1280×772）

| 内容 | 路径（相对工程根） | 大小 |
|---|---|---:|
| A 点第三人称（含 HUD） | `Saved/ResidentReview/acceptance_20261222_013325/screenshots/01_A_third_person.png` | 1,405,980 B |
| 周文王 / 木箱 | `Saved/ResidentReview/acceptance_20261222_013325/screenshots/02_wenwang_crates.png` | 1,427,896 B |
| B 火场（Fab 岩石 + 营火场景） | `Saved/ResidentReview/acceptance_20261222_013325/screenshots/03_B_fire_scene.png` | 1,415,020 B |
| 木箱 7 张 / 同伴 3 张 / 营火未燃、点燃、稳态 3 张（共 13 张） | `Saved/ResidentReview/interaction_20261222_013342/` | 1.24–1.42 MB/张 |
| 已燃营火 + 火边 Bo 取暖 + Fab 岩石近景 | `Saved/ResidentReview/rename_fab_review/10_fire_bo_warm.png` | 1,457,690 B（SHA-256 `636678118fe06937e775a269a2de83bb59e38f5009142ed40af14a0b71094391`） |

- 共 17 张 PNG；完整路径/字节/SHA-256 见 `Saved/ResidentReview/rename_runtime_evidence.json` 与 `acceptance_20261222_013325/summary.json`、`interaction_20261222_013342/summary.json`
- 帧耗时（`t.MaxFPS 30` 上限）：三机位各 24 样本，frame mean 均 **33.33 ms**、p95 **33.33 ms**，定位误差 1.4 / 1.5 / 1.7 cm；未出现卡顿/界面阻塞，未加载全部 Fab 资产（仅运行时引用 2 个岩石网格、1 个 Niagara 系统、1 个音频）

### 4.5 退出 PIE 与最终常驻状态

- `python Tools\ResidentReview\stop_pie.py --expected-pid 11292`：退出码 0，`PIE stopped; editor still alive: PID 11292`（报告 `Saved\ResidentReview\pie\stop_20261222_013705.json`）
- 最终 `status.py --expected-pid 11292`：`editor_pid=11292`、`project=E:/Projects/ThreeBody/`、`pie_running=False (pie_worlds=0)`、仅 `/Engine/Maps/Entry`
- 进程：仅 `UnrealEditor.exe PID=11292`（StartTime 2026-12-22 01:28:58，Responding=True，WorkingSet ≈ 4641 MB）；无 `UnrealEditor-Cmd`/`UnrealBuildTool`/`AutomationTool`/`dotnet`/`MSBuild`/`LiveCodingConsole` 残留
- 未关闭/重启新编辑器；未杀进程；未启动独立游戏/额外窗口；未改系统/引擎/系统环境；未执行 git 提交/清理
- `EditorPerProjectUserSettings.ini` 运行态由编辑器写回 `CleanShutdown=False`（常驻运行中正常），`RestoreOpenAssetTabsOnRestart=NeverRestore` 保持、无 `OpenAssetsAtExit`

---

## 5. 本轮写入/产物摘要

| 类别 | 路径 |
|---|---|
| 迁移清单与备份 | `Tools/RenameThreeBody/runs/20261222-011023/manifest.json`；`Tools/RenameThreeBody/backups/20261222-011023/{edits,isolated}/`（555 文件） |
| 迁移工具更新 | `Tools/RenameThreeBody/Rename-ThreeBody.ps1`（构建后 Verify 判定）、`Tools/RenameThreeBody/README.md` |
| 关闭前备份 | `Stage/CSharp/Backups/pre-rename-20261222-010457/`、`Stage/CSharp/Backups/EditorPerProjectUserSettings-20261222-012850-pre-threebody.ini` |
| 构建日志 | `Saved/Logs/rename-ubt-ThreeBodyEditor.log`、`Saved/Logs/rename-uat-BuildUserSolution.log`、`Saved/Logs/rename-Build-Rules.log` |
| 编辑器日志 | `Saved/Logs/ThreeBody.log`（PID 11292）；历史 `ChaogeUE5*.log` 保留 |
| 核验 JSON | `Saved/ResidentReview/{pre_rename_state,pre_rename_content_manifest,pre_rename_active_manifest,post_rename_content_compare,post_rename_final_state,post_rename_artifact_hashes,rename_runtime_evidence}.json` |
| 验收输出 | `Saved/ResidentReview/acceptance_20261222_013325/`、`interaction_20261222_013342/`、`rename_fab_review/10_fire_bo_warm.png`、`pie/start_20261222_013241.json`、`pie/stop_20261222_013705.json` |
| 本文档 | `docs/UE5/THREEBODY_RENAME_RESULT.md` |

- 全流程仅对受控工作区内绝对路径使用原生 `Move-Item -LiteralPath` / `Copy-Item`（由迁移工具与备份脚本执行）；**无删除操作、无 git 提交**；`Content/**` 资产零缺失/零覆盖（除已说明的 JSON 元哈希）
- 迁移完成后新增 `Script/ThreeBody.RuntimeGlue/`、`Binaries/Managed/net10.0/ThreeBody.RuntimeGlue.*`、`Intermediate/UnrealSharp/UHT/Editor/ThreeBody/` 等新生成物；旧生成物均在备份隔离区，可审计/回滚
