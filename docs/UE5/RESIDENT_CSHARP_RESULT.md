# 常驻 UE 实机验收 · UnrealSharp C# 结果记录（2026-12-21）

- 工程根：`E:\Projects\ThreeBody`（`ChaogeUE5.uproject`）
- 本会话目标：唯一一次重开常驻 UE，经官方 MCP 导入 Bo 服饰材质、FabScene probe、Selected Viewport PIE 实机验收（Bo ACCEPT/WARDROBE/动画/截图、营火 interaction_probe、真实 C# 非 fallback、无重开热重载）。
- **结论先行：本轮未完成实机验收。** 唯一一次获授权的编辑器启动（PID 5340）在引擎启动 / UnrealSharp 初始化阶段失败并自行退出，尚未创建主窗口、MCP 服务器未启动、未进入编辑器世界/PIE、未执行任何资产导入或交互。按“编辑器崩溃/退出后绝对不要再启动，分析并尽可能离线修复”的约束，**未启动第二次**；已定位根因、完成离线修复并通过离线 UAT 构建验证。当前 `UnrealEditor` 进程数为 0。

---

## 1. 验收状态总表

| 项目 | 状态 | 证据 / 说明 |
|---|---|---|
| 实际构建产物、覆盖层、插件 DLL 哈希核验 | **通过** | 原生模块 `UnrealEditor-ChaogeUE5.dll`、`ChaogeGameplay.dll`、原 `UserCode.LoadOrder.json`、13 个覆盖/规则文件、8 个 UnrealSharp DLL、PIN、枚举补丁哈希与 `BuildVerification.json` / `ActivationRecord.json` 全部一致 |
| C# 路径 / 隔离 .NET SDK 可运行 | **通过** | `Stage/CSharp/DotNet/dotnet.exe --info` 返回 SDK 10.0.405 / 运行时 10.0.16；`Script/` 规则源码与 `Stage/CSharp/Overlay/` 一致 |
| 依赖与 MCP 前置 | **通过（静态）** | UE `5.9.0-61469031`、`UnrealEditor.exe`、MetaHumanCharacter / ProceduralMeshComponent / ModelContextProtocol 插件均在；启动前端口 8000 未监听、无 UE/UBT 进程；空闲内存 21.23 GB / 31.84 GB，GPU AMD RX 5600 OEM 4,293,918,720 B |
| 备份并仅抑制恢复 `MHC_Bo_Candidate` 等资产页签 | **通过** | 已备份 `EditorPerProjectUserSettings.ini`；仅 3 行最小改动，MRU 等其余设置保留；失败退出后配置哈希未变 |
| 包装脚本支持 `-Unattended` 启动 | **通过（离线语法 + DryRun）** | 修补 `Stage/CSharp/OpenEditor-WithUnrealSharp.ps1`，保留 `Tools/OpenEditor.ps1` 预检与低配参数，仅附加 `-unattended`；备份原文件 |
| 通过包装脚本启动唯一一次常驻低配 UE | **已执行 1 次，失败退出** | PID 5340，22:48:25 启动；22:51:55 UnrealSharp 初始化报 CS0579 后 `RequestExitWithStatus(1,1)`，进程退出；启动器此前因 `-unattended` 无主窗口返回 6 |
| 官方 MCP 连通 / `status.py` | **未通过（未到达）** | 失败日志中 `LogModelContextProtocol: Starting MCP server` 出现 0 次；`status.py --expected-pid 5340` 连接被拒（端口 8000 未监听） |
| 服饰材质导入（`import_bo_wardrobe_via_mcp.py`） | **未执行** | 需在已打开编辑器经 MCP 执行；本轮无可用编辑器。检查时 `Content/Chaoge/Wardrobe` 尚不存在，`Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json` 尚未生成 |
| `docs/UE5/FAB_SCENE.md` 安全 probe | **未执行** | 需编辑器/AssetRegistry；未调用任何会写入的 FabScene 命令 |
| Selected Viewport PIE / Bo ACCEPT / WARDROBE / 动画 / 截图 | **未执行** | 日志 `LogChaoge`、`ChaogeFollower`、`ChaogeWardrobe` 均为 0 条 |
| 营火 `interaction_probe` / 实际 C# 非 fallback / 无重开热重载 | **未执行** | 未进入 PIE；无运行时 `[FireBridge]` 日志 |
| 退出 PIE 后保留唯一常驻 UE | **未达成** | 编辑器在启动阶段自行退出，当前 `UnrealEditor`/`UnrealEditor-Cmd` 数量 0；未重启 |
| 离线修复 C# 运行时构建失败 | **通过** | 修补 `Script/ChaogeGameplay.csproj` 与 `Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj`；执行与运行期相同的 UAT `BuildUserSolution` 命令（离线、无 UE 进程）返回 `BUILD SUCCESSFUL` / exit 0 |

---

## 2. 启动前核验（22:46–22:47）

### 2.1 实际构建、C# 路径、依赖哈希

- `Binaries/Win64/UnrealEditor-ChaogeUE5.dll`：2,763,776 B，SHA-256 `e800b54d75f021968781c0bf5d88c7c362f4fd0fd527039ac557b241f663df10`（与 `ActivationRecord.json` / `BuildVerification.json` 一致）。
- `Binaries/Managed/net10.0/ChaogeGameplay.dll`：22,016 B，SHA-256 `6161d95ddaf8fe444a17f7a58919cf59b1c6c0e8a3b735b0243baa47ac814ca2`（一致）。
- 激活时 `UserCode.LoadOrder.json`：`{"Priority":0,"Collectible":true,"LoadOrder":["ChaogeGameplay"]}`，SHA-256 `f27dd10d13c19ee93913c561e660540cb1d0ba4cba9424a44967f6b5b7b3b3d8`（一致）。
- 8 个 `Plugins/UnrealSharp/Binaries/Win64/UnrealEditor-UnrealSharp*.dll` 全部存在且 SHA-256 与 `BuildVerification.json` 一致；`Modules` 8 项全部对应；`UNREALSHARP_PIN.json` 一致；`EnumExporter.cs`（Vendor 与 Plugins）SHA-256 均为补丁后 `a92feb3f...31e523cc`；Overlay 13 个文件与活动工程逐字节一致。
- 原生 DLL 含 UTF-16 标记 `/Script/UnrealSharp.ChaogeFireRulesBridge_C`、`ApplyCommand`、`ChaogeWardrobe: attached Bo wardrobe`、`WARDROBE_HOOK`、`ACCEPT real_metahuman`；`ChaogeGameplay.dll` 含 `UChaogeFireRulesBridge`、`ApplyCommand`、`FireRulesProtocol`、`Chaoge.FireRules`、`FirePlayState`、`FireRulesMath` 等元数据。
- 工程内 .NET SDK：`Stage/CSharp/DotNet/dotnet.exe --info` → SDK 10.0.405、运行时 10.0.16、Host 10.0.16。
- 引擎 `E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe`、`MetaHumanCharacter.uplugin`、`ProceduralMeshComponent.uplugin`、`ModelContextProtocol.uplugin` 均存在。
- 启动前 `UnrealEditor`/`UnrealEditor-Cmd`/`UnrealBuildTool`/`dotnet` 相关进程数为 0；TCP 8000 未监听；空闲物理内存 21.23 GB / 31.84 GB。

### 2.2 配置备份与最小改动

- 原文件：`Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini`，140,562 B，2093 个 CRLF，SHA-256 `813347f218c37e3ff45c65c42e9f9b26e6dd7bd7ca2e14f7c4cb196223f6d8af`。
- 备份：`Stage/CSharp/Backups/EditorPerProjectUserSettings-20261221-224708.ini`（逐字节复制，哈希一致）。
- 修改后：140,491 B，2092 个 CRLF，SHA-256 `6e853cc18cba7b54cf2f7f630142054b5c758867863593cd570a5fcaa090ccb6`。
- 仅 3 处改动：
  1. `RestoreOpenAssetTabsOnRestart=AlwaysPrompt` → `NeverRestore`
  2. `[AssetEditorSubsystem]` 下 `CleanShutdown=False` → `True`
  3. 删除 `OpenAssetsAtExit=/Game/Chaoge/Cast/MHC_Bo_Candidate.MHC_Bo_Candidate`
- **保留**：`[AssetEditorSubsystemRecents] MRUItem0=/Game/Chaoge/Cast/MHC_Bo_Candidate`、布局、视口、ContentBrowser、消息日志等所有其他用户设置；未改 `Saved/Autosaves/`（`PackageRestoreData.json` 中 `Packages: []`，未删除任何自动保存文件）。
- 失败启动退出后再次核对：配置 SHA-256 保持 `6e853cc18c...`，上述 3 项改动未被覆盖；未打开任何角色预览窗口。
- 过程记录：`Saved/ResidentReview/prelaunch_config_fix.json`。

### 2.3 启动包装脚本修补（使用 `-Unattended`）

- 文件：`Stage/CSharp/OpenEditor-WithUnrealSharp.ps1`。
- 原文件备份：`Stage/CSharp/OpenEditor-WithUnrealSharp.ps1.bak-pre-unattended`（SHA-256 `c17c0f841e3fe95be2d874e3b5d54f3d55ec114a45a2e13591fcc1d6f9dc0ced`）。
- 修补后 SHA-256：`89328fbf79d2aa399385fff37246aa05c4f70f8ea2ce13f8b43044e38fdc8231`；PowerShell `Parser::ParseFile` 0 错误；`-DryRun` 返回 READY。
- 原因：原脚本 `$ForwardArgs` 数组 splat 给 `Tools/OpenEditor.ps1` 不能可靠透传开关，且 `Tools/OpenEditor.ps1` 按约束未修改、不支持附加 UE `-unattended`。
- 行为：未加 `-Unattended` 时仍调用 `Tools/OpenEditor.ps1`（并正确转发 `DryRun/NoWait/WaitForWindowSeconds`）；加 `-Unattended` 时先用 `Tools/OpenEditor.ps1 -DryRun` 做同一套权威预检（文件、重复实例、构建进程），READY 后以与 `Tools/OpenEditor.ps1` 完全相同的低配参数启动，仅额外加 `-unattended`。实际启动参数：
  `E:\Projects\ThreeBody\ChaogeUE5.uproject -NoSplash -unattended -ExecCmds="r.DynamicGlobalIlluminationMethod 0, r.ReflectionMethod 0, r.Lumen.DiffuseIndirect.Allow 0, r.Lumen.Reflections.Allow 0, r.Shadow.Virtual.Enable 0, r.Streaming.PoolSize 1024, r.ScreenPercentage 67, t.MaxFPS 30"`

---

## 3. 唯一一次编辑器启动与失败证据（PID 5340）

- 启动命令：`powershell -NoProfile -ExecutionPolicy Bypass -File Stage\CSharp\OpenEditor-WithUnrealSharp.ps1 -Unattended`
- 启动时间：2026-12-21 22:48:25；启动器 PID 5340。
- 启动器在 75 秒内未检测到 `MainWindowHandle`，返回退出码 6（进程仍在运行）。鉴于 `-unattended` 且引擎初始化耗时较长，未重启，继续只读观察日志。
- 日志 `Saved/Logs/ChaogeUE5.log`（完整副本：`Saved/ResidentReview/editor_launch_5340_failure.log`，276,807 B，SHA-256 `3f133f94c970674529054aff0e96a0b9e65dec874f71f8b4cc778bdccef29307`）关键时间线：
  - 22:48:25 进程启动，D3D12 初始化正常，无 D3D12 OOM/设备移除/Critical error/Fatal error。
  - 22:51:36 `UnrealSharpUtilities`、`UnrealSharpCompiler`、`UnrealSharpBinds`、`UnrealSharpAsync`、`UnrealSharpRuntimeGlue`、`UnrealSharpEditor` 加载。
  - 22:51:46 `LogUnrealSharpUtilities: RunUAT task completed in 9.384721 seconds.`（生成 `Script/ChaogeUE5.RuntimeGlue/`：`GameplayTags.cs`、`TraceChannel.cs` 及 RuntimeGlue 构建产物）。
  - 22:51:47 `UnrealSharpCore` 加载后，其 `StartupModule()` 自动执行 `BuildUserSolution`：
    `BuildUserSolution -ScriptDir=E:/Projects/ThreeBody/ -ScriptsForProject=... -Project=... -OutputPath=.../Binaries/Managed/net10.0 -TargetConfiguration=Development -clp=ErrorsOnly`
  - 22:51:55 UAT 输出 `dotnet publish ... (configuration: Release)`，随后 8 个 `error CS0579`：
    - `E:\Projects\ThreeBody\Script\obj\Release\net10.0\.NETCoreApp,Version=v10.0.AssemblyAttributes.cs(4,12): error CS0579`（`TargetFrameworkAttribute` 重复）
    - `...\Script\obj\Release\net10.0\ChaogeGameplay.AssemblyInfo.cs(13..19,12): error CS0579`（`AssemblyCompany/Configuration/FileVersion/InformationalVersion/Product/Title/VersionAttribute` 重复）
  - 22:51:55 `[UnrealSharp] System.Exception: Process exited with code 1` → `AutomationTool exiting with ExitCode=1 (Error_Unknown)` / `BUILD FAILED`。
  - 22:51:55 `LogUnrealSharp: Error: UnrealSharp could not be initialized, see the errors above. Exiting.`；因 `-unattended` 使 `Dialogs::IsHeadless()` 为真，直接 `FPlatformMisc::RequestExitWithStatus(1, 1)`。
  - 随后 `UnrealEditor.exe` 数量为 0；日志在此结束，未进入 `ChaogeGameplay` 模块启动、未启动 MCP 服务器（`Starting MCP server` 0 次）、未打开地图/PIE。
- 未再启动第二次；未打开角色预览；未执行资产导入或 PIE。

---

## 4. 根因与离线修复

### 4.1 根因

1. UnrealSharp 编辑器运行时在每个进程启动时会生成 `Script/ChaogeUE5.RuntimeGlue/`（含其自身 `ChaogeUE5.RuntimeGlue.csproj`、`GameplayTags.cs`、`TraceChannel.cs`，以及 `bin/`、`obj/` 下的生成 `.cs`）。
2. 用户工程 `Script/ChaogeGameplay.csproj` 使用 `Microsoft.NET.Sdk` 默认递归 `Compile` 通配符，作用范围为 `Script/**/*.cs`，未排除子目录 `ChaogeUE5.RuntimeGlue/`。因此 `ChaogeGameplay` 同时编译了：
   - `Script/ChaogeUE5.RuntimeGlue/*.cs`（本就属于独立 RuntimeGlue 项目），以及
   - `Script/ChaogeUE5.RuntimeGlue/obj/**/*.AssemblyInfo.cs`、`.NETCoreApp,Version=v10.0.AssemblyAttributes.cs` 等生成文件；
   - 这些重复的 `AssemblyInfo` 特性与 `ChaogeGameplay` 自己的 `obj/Release/net10.0/*.cs` 冲突，触发 8 条 CS0579。
3. 激活尝试 5 仅执行了一次 `BuildUserSolution`，当时 `Script/ChaogeUE5.RuntimeGlue/` 尚未在用户脚本目录生成，所以未暴露；首次真实启动时 UnrealSharpRuntimeGlue 先生成该子目录，才触发冲突。
4. 另观察到运行期 `UnrealSharpCore` 的 `-ScriptDir=E:/Projects/ThreeBody/` 会让 UAT 同时加载 `Plugins\UnrealSharp\Build\Scripts\bin\Development\UnrealSharp.Automation.dll` 与遗留的 `Stage\CSharp\Vendor\UnrealSharp\Build\Scripts\bin\Development\UnrealSharp.Automation.dll`（`Find 26 projects`）。按约束未删除/清理 Vendor 历史构建产物；离线 UAT 在此情况下已成功，记录为残余风险。

### 4.2 修复内容（最小改动）

在以下两个文件（活动工程 + 暂存 Overlay，内容一致）的 `</PropertyGroup>` 之后增加：

```xml
  <ItemGroup>
    <!-- UnrealSharp 启动时在 Script 下生成 ChaogeUE5.RuntimeGlue 项目；从用户项目默认 Compile 通配符中排除其源码与 bin/obj 生成文件，避免重复 AssemblyInfo 特性（CS0579）。 -->
    <Compile Remove="ChaogeUE5.RuntimeGlue\**\*.cs" />
    <None Remove="ChaogeUE5.RuntimeGlue\**" />
  </ItemGroup>
```

- `Script/ChaogeGameplay.csproj`：SHA-256 `2f1419bec79cf4e9c8c26d758ad05728d60f44bdcc0695c85b6d5e75082f4a2a`（1,242 B）
- `Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj`：同 SHA-256，逐字节一致。

### 4.3 离线验证（无 UE 进程、无窗口）

1. **MSBuild 编译项评估**（`dotnet msbuild Script/ChaogeGameplay.csproj -p:Configuration=Release -getItem:Compile`）：
   - 仅 5 个正确源文件：`ChaogeFireRulesBridge.cs`、`FireRules/FirePlayState.cs`、`FireRules/FireRulesMath.cs`、`FireRules/FireRulesProtocol.cs`、`FireRules/FireRuleTypes.cs`。
   - 含 `RuntimeGlue`、`obj`、`bin` 的编译项数量 = 0。
2. **执行与运行期完全相同的 UAT 命令**（使用隔离 .NET SDK 环境；未启动 UE）：
   `RunUAT.bat BuildUserSolution -ScriptDir=E:/Projects/ThreeBody/ -ScriptsForProject=E:/Projects/ThreeBody/ChaogeUE5.uproject -Project=E:/Projects/ThreeBody/ChaogeUE5.uproject -OutputPath=E:/Projects/ThreeBody/Binaries/Managed/net10.0 -TargetConfiguration=Development -clp=ErrorsOnly`
   - 结果：`[UnrealSharp] Running dotnet publish ...` → `[UnrealSharp] Emitting assembly load order 'UserCode' for assemblies: ChaogeGameplay, ChaogeUE5.RuntimeGlue` → `BUILD SUCCESSFUL`，`AutomationTool exiting with ExitCode=0 (Success)`，退出码 0。
   - 日志：`Saved/Logs/offline-uat-BuildUserSolution.log`（1,848 B，SHA-256 `4137b5bf0abfb14a08213ff7176339bb5bcb015201383ad8d51e7bc899fa95ce`）。
3. **离线构建产物**：
   - `Binaries/Managed/net10.0/ChaogeGameplay.dll`：22,016 B，SHA-256 `6161d95ddaf8fe444a17f7a58919cf59b1c6c0e8a3b735b0243baa47ac814ca2`（与激活记录一致，源码语义未变）。
   - `Binaries/Managed/net10.0/UserCode.LoadOrder.json`：88 B，`{"Priority":0,"Collectible":true,"LoadOrder":["ChaogeGameplay","ChaogeUE5.RuntimeGlue"]}`，SHA-256 `0a23f88c13c74bd4836dcdf60f17067dc2b2969f9e7def9d5a91903d84efd644`。
   - `Binaries/Managed/net10.0/ChaogeUE5.RuntimeGlue.dll`：9,728 B，SHA-256 `c12b99aaeac0ba9ddc7fe45efa28c34020202789f54917612487c00d6741dea2`；`ChaogeUE5.RuntimeGlue.deps.json` 2,707 B，SHA-256 `c4f8371a6c1481aff3eff29cd1df5fd7408cebe70284dd20a8902fe6e4a93f5f`。
   - 原生模块未变化：`Binaries/Win64/UnrealEditor-ChaogeUE5.dll` SHA-256 仍为 `e800b54d...63df10`。
   - 生成的 `Script/ChaogeUE5.RuntimeGlue/`、`Intermediate/UnrealSharp/` 等为 UnrealSharp 官方流程产生的构建/生成物，未删除。

---

## 5. 未执行项目（因编辑器在 MCP 就绪前退出，且不允许再次启动）

以下全部**未执行**，无结果可报告，不得视为通过：

- `Tools/Cast/run_via_resident_mcp.py` / `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_via_mcp.py` 导入 `/Game/Chaoge/Wardrobe/Textures/T_BoWardrobe_{BC,N,ORM}` 与 `/Game/Chaoge/Wardrobe/M_BoWardrobe`，及 `import_bo_wardrobe_report.json` 生成。
- 服饰材质资产加载/参数核验（Two Sided、Opaque、Default Lit、BC/Normal/ORM 参数）。
- `Tools/FabScene/fab_scene_ue.py` 的 `status` / `probe`（只读 AssetRegistry 扫描）及 `apply/rollback`。
- `Tools/ResidentReview/start_pie.py`（Selected Viewport PIE）、`capture_acceptance.py`、`interaction_probe.py`。
- Bo 日志 `ChaogeFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low ...`、`BODY/FACE/OUTFIT/COMPONENTS/ANIM`、`WARDROBE_HOOK wardrobe_attached ...`、`ChaogeWardrobe: attached Bo wardrobe ... fallbackMat=0`；`MATERIAL_FALLBACK` / `AttachToBo failed` 均未产生。
- Bo 实机截图、跟随移动/转身/远距传送、材质近景、默认白 T 恤隐藏检查、Wardrobe 重建/重进 PIE 单实例检查。
- 营火 3 捆碎柴 + 3 次打火真实交互与截图。
- 运行期实际 C# 调用（`[FireBridge] UnrealSharp C# 营火规则已接管`、`managedCalls>0`、`fallbackCalls=0`）与无重开热重载验证（原计划在 `Script/` 临时加无害标记并恢复）。
- 退出 PIE 后保留唯一常驻编辑器：当前没有编辑器进程（`UnrealEditor` 数量 0），因此也无可保留的常驻实例。

---

## 6. 当前工作区改动、备份与进程状态

| 文件 | 状态 | 备份 / 说明 |
|---|---|---|
| `Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini` | 已最小修改（3 行） | 备份 `Stage/CSharp/Backups/EditorPerProjectUserSettings-20261221-224708.ini` |
| `Stage/CSharp/OpenEditor-WithUnrealSharp.ps1` | 已修改（支持 `-Unattended`） | 备份 `Stage/CSharp/OpenEditor-WithUnrealSharp.ps1.bak-pre-unattended` |
| `Script/ChaogeGameplay.csproj` | 已修改（排除生成的 RuntimeGlue 子目录） | 活动工程文件 |
| `Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj` | 已同步修改 | 与活动文件逐字节一致 |
| `Binaries/Managed/net10.0/*` | 离线 UAT 更新/生成 | `ChaogeGameplay.dll` 哈希未变；新增/更新 RuntimeGlue 与 `UserCode.LoadOrder.json` |
| `Script/ChaogeUE5.RuntimeGlue/`、`Intermediate/UnrealSharp/` | 运行时/离线 UAT 生成 | 未清理 |
| `Saved/ResidentReview/editor_launch_5340_failure.log` | 失败启动完整日志副本 | 276,807 B |
| `Saved/Logs/offline-uat-BuildUserSolution.log` | 离线修复验证日志 | 1,848 B |
| `Saved/ResidentReview/prelaunch_config_fix.json` | 配置改动差异与哈希记录 | 新增证据 |
| `docs/UE5/RESIDENT_CSHARP_RESULT.md` | 本文件 | — |

- 进程状态（结束前核对）：`UnrealEditor.exe`、`UnrealEditor-Cmd.exe`、`UnrealBuildTool.exe`、`dotnet.exe`、`MSBuild.exe` 匹配进程数 **0**；TCP 8000 无监听。
- 未执行 `git` 提交/清理；未修改 `Tools/OpenEditor.ps1`、`Source/` 源码、`Config/`、`ChaogeUE5.uproject`、引擎文件或系统设置；未付费、上传、下载或读取登录凭据。

---

## 7. 后续需另行授权的步骤（本轮未做）

1. 若允许再次重开唯一常驻编辑器：直接运行已修补的启动入口（低配 + `-unattended`）：
   `powershell -NoProfile -ExecutionPolicy Bypass -File Stage\CSharp\OpenEditor-WithUnrealSharp.ps1 -Unattended`
   预期 UnrealSharpCore 的 `BuildUserSolution` 按本次离线验证的同一路径成功并进入 MCP（端口 8000）；**本轮未再次执行**。
2. 启动后用真实 PID 执行只读 `Tools/ResidentReview/status.py --expected-pid <pid>`，再按 `docs/UE5/WARDROBE_BO.md` 经官方 MCP 导入服饰材质并核验；`docs/UE5/FAB_SCENE.md` 的 `probe`；随后 `start_pie.py` / `capture_acceptance.py` / `interaction_probe.py`，并检查 Bo `ACCEPT`/`WARDROBE_HOOK`/C# `[FireBridge]` 日志与运行期非 fallback、热重载标记。
3. 如未来 UAT 出现 Vendor/Plugins 双 `UnrealSharp.Automation` 加载副作用，再单独决定是否处理 `Stage/CSharp/Vendor/UnrealSharp/Build/Scripts/{bin,obj}` 遗留构建产物（本轮未删除/移动任何历史文件）。

---

## 8. 第二次授权启动与实机验收结果（2026-12-21 23:00–23:19，PID 2492）

- 背景：第 1–7 节 PID 5340 失败后已完成 `Script/ChaogeGameplay.csproj` 的 RuntimeGlue 排除修复；用户随后重新授权“仅这一次”通过 `Stage/CSharp/OpenEditor-WithUnrealSharp.ps1` 重开常驻低配 UE 完成 C# 实机验证。
- **结论先行：本轮核心验收全部通过。** 唯一常驻 UE PID 2492 启动成功，UnrealSharp 成功加载 `ChaogeGameplay` 与 `ChaogeUE5.RuntimeGlue` 并建立 C# Hot Reload；官方 MCP 正常；Bo 服饰材质经 MCP 导入并核验；FabScene `status/probe` 只读通过；Selected Viewport PIE 内完成 Bo `ACCEPT`/`WARDROBE`/动画/多组截图、营火 `interaction_probe`（3 捆柴+3 次打火）、真实 C# 托管调用（`managedCalls>0`、`fallbackCalls=0` 等价日志证据）以及 PIE 内无重开原地热补丁（加标记→生效→恢复→再生效）。结束 PIE 后保留**唯一**常驻编辑器 PID 2492（未重启、未崩溃、未重开编辑器、未打开角色预览）。

### 8.1 启动前核验（按实际差异为准）

- `Script/ChaogeGameplay.csproj` 与 `Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj`：均为修复后 `2f1419bec79cf4e9c8c26d758ad05728d60f44bdcc0695c85b6d5e75082f4a2a`（1,242 B，含 `ChaogeUE5.RuntimeGlue\**\*.cs` 排除项），覆盖层与活动文件一致。`BuildVerification.json` 中 `overlayAndRuleFiles` 的 `Script/ChaogeGameplay.csproj=7ebc4cb…` 是修复前旧值（历史字段），本轮以实际修复后哈希与离线 UAT 产物为准。
- `Binaries/Managed/net10.0/UserCode.LoadOrder.json`：`{"Priority":0,"Collectible":true,"LoadOrder":["ChaogeGameplay","ChaogeUE5.RuntimeGlue"]}`，SHA-256 `0a23f88c13c74bd4836dcdf60f17067dc2b2969f9e7def9d5a91903d84efd644`（修复后离线 UAT 产物，已含 RuntimeGlue）；`ChaogeGameplay.dll` 启动前 22,016 B、`6161d95d…814ca2`（与 ActivationRecord 一致）；`ChaogeUE5.RuntimeGlue.dll` 9,728 B、`c12b99aa…1dea2`；`Script/ChaogeUE5.RuntimeGlue/` 存在。
- 原生模块 `Binaries/Win64/UnrealEditor-ChaogeUE5.dll`：2,763,776 B、`e800b54d…63df10`（未变）；8 个 UnrealSharp 插件 DLL、`UNREALSHARP_PIN.json`（`5e4096a4…39b8`）、Vendor/Plugins 两份 `EnumExporter.cs`（`a92feb3f…523cc`）均与 BuildVerification 一致。
- 启动前无 `UnrealEditor`/`UnrealEditor-Cmd`/`UnrealBuildTool`/`dotnet`/`MSBuild` 进程，TCP 8000 未监听，空闲内存 21.16 GB / 32.61 GB，GPU AMD RX 5600 OEM 4,293,918,720 B；`Tools/OpenEditor.ps1 -DryRun` 返回 `READY`（`Tools/OpenEditor.ps1` 未改，SHA-256 `b1f2d53b…8a8a`）。
- 启动前记录：`Saved/ResidentReview/prelaunch_resume_2nd.json`。

### 8.2 配置备份与最小抑制（禁止恢复资产页签/角色预览）

- 原始备份（沿用上轮）：`Stage/CSharp/Backups/EditorPerProjectUserSettings-20261221-224708.ini`（140,562 B，`813347f2…6f8af`）。
- 本轮再次备份启动前状态：`Stage/CSharp/Backups/EditorPerProjectUserSettings-20261221-230007.ini`（140,491 B，`6e853cc1…0ccb6`）。
- 启动前与原始文件仅 3 处差异（其余 MRU/布局/视口/ContentBrowser/时间戳等全部保留，未打开角色预览）：
  1. `RestoreOpenAssetTabsOnRestart=AlwaysPrompt` → `NeverRestore`
  2. `[AssetEditorSubsystem] CleanShutdown=False` → `True`
  3. 删除 `OpenAssetsAtExit=/Game/Chaoge/Cast/MHC_Bo_Candidate.MHC_Bo_Candidate`
- 停止 PIE 后编辑器自身将运行态写回配置文件（最终 140,513 B，SHA-256 `caeea4954a1c82e1bd922884dbe65e619792e02c8a2fd158af2cb22e53bc4761`）：`RestoreOpenAssetTabsOnRestart=NeverRestore` 保持、`OpenAssetsAtExit` 为空、`MRUItem0=/Game/Chaoge/Cast/MHC_Bo_Candidate` 保留；仅 `CleanShutdown` 因编辑器仍在运行而写回 `False`（运行态；无资产恢复条目）。启动与运行期间未打开任何角色预览/资产编辑器窗口。

### 8.3 唯一一次启动与 MCP 就绪

- 命令：`powershell -NoProfile -ExecutionPolicy Bypass -File Stage\CSharp\OpenEditor-WithUnrealSharp.ps1 -Unattended -NoWait`
- 结果：启动器返回 0，**UnrealEditor.exe PID 2492**；完整低配参数（`-NoSplash -unattended` + `r.DynamicGlobalIlluminationMethod 0, r.ReflectionMethod 0, r.Lumen.DiffuseIndirect.Allow 0, r.Lumen.Reflections.Allow 0, r.Shadow.Virtual.Enable 0, r.Streaming.PoolSize 1024, r.ScreenPercentage 67, t.MaxFPS 30`），非 `-game`/命令行/独立进程。
- 日志时间线：23:00:32 UnrealSharp 插件模块加载；23:00:38 `RunUAT task completed in 5.24s`，成功加载 `ChaogeGameplay.dll`、`ChaogeUE5.RuntimeGlue.dll`、`ChaogeUE5.dll`（0 CS0579）；23:00:51 `Project 'ChaogeGameplay' loaded for incremental generation.` / `C# Hot Reload is ready.`；23:00:53 `Starting MCP server on port 8000`；23:01:40 `status.py --expected-pid 2492` 成功：`editor_pid=2492`、`project=E:/Projects/ThreeBody/`、`engine=5.9.0-61469031`、`pie_running=False`、Editor world `/Engine/Maps/Entry`。全程无 D3D12 OOM/Fatal error/RequestExit。

### 8.4 Bo 服饰材质：首次失败、必要修补、清理半成品、重导入与核验

1. 首次经官方 MCP 执行 `python Tools\Cast\run_via_resident_mcp.py --expected-pid 2492 --script Stage\Characters\Wardrobe\Scripts\import_bo_wardrobe_via_mcp.py --timeout 200`：
   - 3 张贴图成功导入并保存（`T_BoWardrobe_BC/N/ORM`，2048²）。
   - 材质步骤失败：`connect_material_expressions failed: MaterialExpressionComponentMask['R'] -> MaterialExpressionLinearInterpolate[Alpha] err=None`（`Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py:297`），报告 `success=false`；内存残留 10 节点未保存半成品 `M_BoWardrobe`（磁盘无 `M_BoWardrobe.uasset`）。诊断证据：`Saved/ResidentReview/wardrobe_import_diag.json`、`wardrobe_expr_diag.json`。
2. 根因（UE 5.9 Python 实测）：`MaterialExpressionComponentMask`/`Multiply`/`LinearInterpolate` 单输出节点的唯一输出名是 `""`（`get_material_expression_output_names` 返回 `[""]`）；只有 `TextureSampleParameter2D`/`VertexColor` 才有 `RGB/R/G/B/A`。原脚本把掩码/乘法节点的 `"R"/"G"/"B"/"RGB"` 直接当输出名传给连接 API，返回 False。
3. 必要修补：修改 `Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py`（备份 `Stage/CSharp/Backups/import_bo_wardrobe_ue.py.pre-maskfix.bak`，原 `3ae304dc…5305` → 修补后 `c5468e8d244479a85ac8c279dd7eee882386d1d668e6cb316dfcea1f0f0e78b0`，16,190 B，`ast.parse` 通过）：
   - 新增 `_resolve_output()`：按 `get_material_expression_output_names` 解析真实输出名（`""` 主输出/`RGB` 兼容/单输出节点自动映射）。
   - `link()` 与 `prop()` 使用解析后的输出名；调用点改为主输出 `""`（`lerp out_alpha`、`multiply out_a`、`prop(rough/metal)`）。
4. 清理本次失败残留（只删本次在内存创建且磁盘不存在的半成品）：通过 MCP 调用 `EditorAssetLibrary.delete_asset('/Game/Chaoge/Wardrobe/M_BoWardrobe')` → `delete_asset_ok=true`、`exists_after=false`（`Saved/ResidentReview/wardrobe_cleanup_report.json`）。
5. 再次经官方 MCP 运行导入：**`success=true`**（23:04:11–23:04:18），复用 3 张贴图（`imported` 均 `false`），新建材质 15 节点；报告 `Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json`（`c546…` 脚本配套报告 `b9946fd8…`）。磁盘资产：
   - `Content/Chaoge/Wardrobe/M_BoWardrobe.uasset`（19,592 B，`996934bf…105a`）
   - `Textures/T_BoWardrobe_BC.uasset`（7,603,738 B，`85960a63…462e`）
   - `Textures/T_BoWardrobe_N.uasset`（4,506,666 B，`13560aba…3ad5`）
   - `Textures/T_BoWardrobe_ORM.uasset`（5,743,626 B，`7131490c…1ea10d`）
6. 材质核验（`Saved/ResidentReview/wardrobe_material_verify.json`，`ok=true`）：
   - Opaque、Two Sided=True、Default Lit、Surface、TangentSpaceNormal=True；15 个表达式，0 错误表达式；使用贴图仅上述 3 张。
   - 参数 `BaseColorTex/NormalTex/OrmTex` 分别指向 BC/N/ORM；连接：BaseColor←`Multiply("Final base color")`、Roughness←`ComponentMask("ORM.G roughness")`、Metallic←`ComponentMask("ORM.B metallic")`、Normal←`NormalTex RGB`，全部 `output_name` 非空/有效。
   - 贴图 2048×2048：BC `TC_DEFAULT` sRGB=True `TEXTUREGROUP_CHARACTER`；N `TC_NORMALMAP` sRGB=False `flip_green_channel=False` `TEXTUREGROUP_CHARACTER_NORMAL_MAP`；ORM `TC_MASKS` sRGB=False `TEXTUREGROUP_CHARACTER`；均 `compression_no_alpha=True`。

### 8.5 FabScene 安全只读 probe

- 通过 MCP `execute_python` 调用 `Tools/FabScene/fab_scene_ue.py` 的 `run_command("status")` 与 `run_command("probe")`，未调用 `apply`/`rollback`，未写入 `Saved/FabScene/fab_scene_state.json`（最终不存在）。
- 结果（`Saved/ResidentReview/fab_scene_editor_probe.json`）：`status ok=true, pie_running=false, managed_actor_count=0, state_file_exists=false`；`probe ok=true, read_only=true, game_asset_count=265`（原 261 + 新导入 Wardrobe 4）；`rock_candidates=[]`、`rock_selected=[]`、`fire_candidates=[]`、`fire_selected=[]`；`landed_assets_loadable` 10 项全部 `loadable=true`（Terrain PBR、Rock/Gravel 贴图各 3、Terrain_Blend、Flame、Smoke）。未改资产、未保存关卡。

### 8.6 Selected Viewport PIE 实机验收（第一轮 PIE 23:05:02–23:14:38，PID 2492）

- 启动：`python Tools\ResidentReview\start_pie.py --expected-pid 2492` → `PlayMode_InViewPort`，PIE world `/Engine/Maps/UEDPIE_0_Entry.Entry`（`Saved/ResidentReview/pie/start_20261221_230502.json`）。
- Bo 启动日志（`Saved/ResidentReview/pie_start_230502_bo_fire_lines.txt`）：
  - `ChaogeFollower: ACCEPT real_metahuman=Bo_UE_Optimized_Low blueprint=…/BP_Bo_UE_Optimized_Low_C actor=BP_Bo_UE_Optimized_Low_C_0 attach_root=SceneComponent_81 rel_loc=(0,0,0) rel_yaw=-90 mesh_forward=+Y root_forward=+X rel_scale=1.00 ground=feet`
  - `BODY comp=Body mesh=…/SKM_MHC_Bo_Candidate_BodyMesh bones=342 head_bone=yes`；`FACE … bones=875 facial_bones=843`；`OUTFIT comp=SkeletalMesh mesh=MHC_Bo_Candidate_Outfits`；`COMPONENTS primitives=9 grooms=6 … unique_follower=Bo`
  - `ANIM idle=AS_MH_Neutral_Stand_Idle_Loop len=10.00s move=AS_MH_Neutral_Run_Loop_F len=2.50s pose=A_pose_fixed_by_local_anim …`
  - `ChaogeWardrobe: attached Bo wardrobe verts=17986 tris=31695 joints=77 missingJoints=0 … refBones=342 shellMaxCm=1.00 clothVerts=13895 rigidVerts=4091 updateHz=30.0 material=/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe fallbackMat=0`
  - `ChaogeFollower: WARDROBE_HOOK wardrobe_attached verts=17986 tris=31695 shell_cm=1.00 update_hz=30.0 default_outfit_hidden=1 fallback=off …`
  - 日志 `MATERIAL_FALLBACK=0`、`AttachToBo failed=0`、`wardrobe_attach_failed=0`。
- 官方 C# 桥接日志：`[FireBridge] UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ChaogeFireRulesBridge_C）。`；全程 `[FireBridge] C++ 营火规则回退生效` 0 次。
- `capture_acceptance.py`（`Saved/ResidentReview/acceptance_20261221_230534/`）：3 张 1280×772 正常 HUD 截图（`01_A_third_person.png` 1,400,715 B、`02_wenwang_crates.png` 1,422,502 B、`03_B_fire_scene.png` 1,416,009 B）；帧耗时均值 33.33 ms / p95 33.33 ms（`t.MaxFPS 30` 上限），定位误差 1.4–1.7 cm；`summary.json`、`frame_times.csv` 已生成。
- `interaction_probe.py`（`Saved/ResidentReview/interaction_20261221_230553/`，13 张截图 + `summary.json`）：
  - 木箱：5 次 E 全部 `handledTicks=1`；日志“木箱打开：半人高的箱身…”→“五层沙漏…”。
  - 同伴（周文王 + Bo）：对话后 Wenwang 移动 868.1 cm、**Bo 移动 1015.6 cm**；按 W 前进后主角 369.0 cm、Wenwang 319.9 cm、**Bo 450.6 cm**；距主角 545.0 / 606.6 cm。
  - 营火：3 捆柴 + 3 次打火共 6 次 E 全部 `handledTicks=1`；日志依次为“三捆碎柴已在手…”、“第一次打火只溅火星…”、“第二次打火仍只溅火星…”、“枯树下的营火重新燃起…”；截图 `07_fire_00_unlit_side.png`、`08_fire_01_lit_side.png`、`09_fire_02_lit_steady.png`（火焰已点燃，HUD 打火 3/3、营火已燃·回暖中）。
- Bo 实机对象与视觉（`Saved/ResidentReview/bo_inspect.json` 及截图目录）：
  - PIE 内 `BP_Bo_UE_Optimized_Low_C_0`：Body/Face/Hair 可见，默认 Outfits 组件 `SkeletalMesh`（MHC_Bo_Candidate_Outfits）`visible=false`；1 个 Wardrobe `ProceduralMeshComponent_0` `visible=true`，`material_0=/Game/Chaoge/Wardrobe/M_BoWardrobe.M_BoWardrobe`，`num_materials=1`（无重复第二套）；Body/Face 为 `ANIMATION_SINGLE_NODE` / `AnimSingleNodeInstance`。
  - 截图证据目录：`bo_wardrobe_20261221_230845/`（7 张，含跟随移动 `heroMoveCm=453.6`、`boMoveCm=247.2`）、`bo_close_20261221_230956/`（6 张）、`bo_detail_20261221_231111/`（8 张）；推荐图：`bo_detail_20261221_231111/bo_23_strafe_a_right.png`（Bo 全身 + 灰麻破边长袍/深色兽皮肩披/腰带/绑腿）、`bo_23_strafe_a_left.png`（暖光下侧向/近景，衣层与白 T 隐藏）、`interaction_20261221_230553/05_companions_01_following.png`（主角+Bo+周文王同框）。
  - 目检注记：Wardrobe 灰麻长袍/灰紫短斗篷与卷领/兽皮肩披/腰带/破损下摆/裹缠与旧靴可见，默认白 T 恤/短裤未外露，未见明显皮肤穿出；PBR 纹理层次与明暗变化可见。部分逆光截图偏暗，1280 分辨率下极小细节（青铜扣/剑鞘纹饰）有限；未发现需要调整 `WardrobeShellOffsetCm` 的明显穿模。

### 8.7 真实 C# 调用非 fallback 与无重开热重载验证

1. **首次变更（UnrealSharp 机制，记录在案）**：23:13:48 在 PIE 内首次修改 `Script/ChaogeFireRulesBridge.cs` 方法体加临时 `warmth` 标记，UnrealSharp 自动检测并编译，但输出 `First C# change since startup, doing a full reload so later ones can be patched.` / `These C# changes can't be patched while playing, they need a full reload once PIE stops.`（`Saved/ResidentReview/hot_reload_probe_result.json`）。未应用补丁；脚本立即恢复源文件（`df1f7072…`），PIE/编辑器未受影响。随后同一编辑器内用官方 `StopPIE` 停止该 PIE，UnrealSharp 在非 PIE 自动完成首次 ChaogeGameplay 全量重载：卸载/重载 `ChaogeGameplay` 与 `ChaogeUE5.RuntimeGlue`，`C# Hot Reload completed in 0.19 seconds.`（23:14:38）；**PID 2492 未变、未重启编辑器**。
2. **第二次 PIE 的空闲停止（如实记录）**：23:15:20 重进 Selected Viewport PIE 后 Bo/C# 日志正常；23:15:54 在约 30 秒无 MCP 操作后发生 `BeginTearingDown` 退出 PIE（日志无 Error/Fatal、无 MCP StopPIE、编辑器 PID 2492 仍存活；原因未确认，疑与 unattended 空闲/失焦有关）。随后 23:17:14 重进 Selected Viewport PIE，并立即执行探针（保持 MCP 心跳），全程 PIE 保持运行。
3. **PIE 内原地热补丁验证通过**（`Saved/ResidentReview/hot_reload_probe_result2.json`，`ok=true`）：
   - 在 PIE world `/Engine/Maps/UEDPIE_0_Entry.Entry` 不变、editor PID 2492 不变的前提下：
   - 23:17:50 写临时标记（仅 `ApplyCommand` 方法体内对 `"op":"warmth"` 打无害日志）：`Picked up changes to ChaogeFireRulesBridge.cs` → `Patched ChaogeGameplay in place, no full reload needed.` → **`C# hot patch done in 0.06 seconds.`**
   - 传送到 B 营火旁 0.85 s 触发真实 `warmth`：日志出现 **27 行** `LogChaoge: Display: HOT_RELOAD_PROBE_20261221 managed warmth op invoked`，`[FireBridge]` 回退 0 行。
   - 23:17:54 恢复源文件：再次 `Patched ChaogeGameplay in place, no full reload needed.` / `C# hot patch done in 0.06 seconds.`（未重开 PIE/编辑器）。
   - 再次在营火旁触发 `warmth`：标记 0 行、fallback 0 行；源文件哈希恢复 `df1f7072…` 且与 `Stage/CSharp/Overlay/Script/ChaogeFireRulesBridge.cs` 一致。
   - 另在 23:17:18–19 曾发生过一次同机制原地补丁（0.26 s + 恢复 0.08 s），用于确认脚本判定；其对应 `hot_reload_probe_result.json` 因判定把 “no full reload needed” 误当失败而标记 `ok=false`，实际日志证明补丁生效，已修正脚本后完成上述完整验证。
4. **最终托管证据**：启动后日志 `[FireBridge] UnrealSharp C# 营火规则已接管` 共 3 次（3 次 PIE 入口），`[FireBridge] C++ 营火规则回退生效` **0 次**；`hot_patch_done` 4 次、`Patched ChaogeGameplay in place` 4 次。C# 调用实际执行且非 fallback；`warmth` 标记 27 行由热补丁后的 C# 产生。

### 8.8 运行产物变化（如实记录）

- `Binaries/Managed/net10.0/ChaogeGameplay.dll`：启动前 `6161d95d…814ca2`（22,016 B）→ 进程内 UnrealSharp 自动构建后 `b4baa02fdf32acd7ebf5016de46059ebc0a97efbde2d00ce3a780b383519c422`（22,016 B，热补丁前/后/最终均相同）。磁盘 DLL 与 `Script` 中间产物均**不含** `HOT_RELOAD_PROBE_20261221` 标记；最终源码已恢复原版，DLL 为原版源码编译产物。
- `Binaries/Managed/net10.0/ChaogeUE5.RuntimeGlue.dll`：`c12b99aa…1dea2`（9,728 B）→ 自动构建 `0d8e7576bdb94a49e0f052570939a5636d3cea342a5e39a5eaad616d0e8ebf1f`（8,704 B）。
- `Binaries/Managed/net10.0/UserCode.LoadOrder.json` 保持 `0a23f88c…efd644`（含两个程序集）；`Binaries/Win64/UnrealEditor-ChaogeUE5.dll` 保持 `e800b54d…63df10`。
- 源码/配置：`ChaogeUE5.uproject`（`293f5e88…425`）、`Config/DefaultUnrealSharp.ini`（`b09e2843…822`）、`Source/ChaogeUE5/ChaogeBoWardrobe.inl`（`49644c83…3f5`）、`ChaogeWorldDirectorFollower.inl`（`730945e7…9b5`）、`ChaogeFireBridge.cpp`（`909035b5…de5`）、`ChaogeGameMode.cpp`（`154afd96…c9d2`）、`Script/FireRules/*.cs` 均未改。
- 新增/修改文件：`Stage/Characters/Wardrobe/Scripts/import_bo_wardrobe_ue.py`（必要修补 `c5468e8d…`）、`Content/Chaoge/Wardrobe/` 4 资产、`Stage/Characters/Wardrobe/Docs/import_bo_wardrobe_report.json`、`Stage/CSharp/Backups/`（配置 `-230007.ini`、`import_bo_wardrobe_ue.py.pre-maskfix.bak`、`ChaogeFireRulesBridge.cs.pre-hotreload.bak`）、`Saved/ResidentReview/` 下证据文件（本报告第 8 节所有引用）、`docs/UE5/RESIDENT_CSHARP_RESULT.md` 追加本节。

### 8.9 最终状态（23:19）

- 进程：仅 **1 个 `UnrealEditor.exe` PID 2492**（命令行 `…ChaogeUE5.uproject -NoSplash -unattended -ExecCmds="r.DynamicGlobalIlluminationMethod 0, …, t.MaxFPS 30"`），无 `UnrealEditor-Cmd`/`UnrealBuildTool`/`dotnet`/`MSBuild`，无独立游戏进程/额外窗口。
- 资源：WorkingSet ≈ 4.55 GB（4,768,923,648 B）；系统空闲内存 16,950 MB / 32,609 MB；TCP 8000 由 PID 2492 监听。
- 官方 MCP `status.py --expected-pid 2492`：`editor_pid=2492`、`project=E:/Projects/ThreeBody/`、`engine=5.9.0-61469031`、`pie_running=False (pie_worlds=0)`、仅 Editor world `/Engine/Maps/Entry`。
- 日志总计（`ChaogeUE5.log` 655,687 B，`Saved/ResidentReview/final_evidence_summary.json`）：`firebridge_takeover=3`、`firebridge_fallback=0`、`bo_accept=3`、`wardrobe_attached=3`、`wardrobe_hook_attached=6`、`material_fallback=0`、`attach_failed=0`、`wardrobe_attach_failed=0`、`anim_line=3`、`mcp_start=1`、`hot_patch_done=4`、`patched_in_place=4`、`hot_reload_completed=2`、`d3d_oom=0`、`fatal_error=0`、`request_exit_with_status=0`。
- `Saved/FabScene/fab_scene_state.json` 不存在；`Tools/OpenEditor.ps1` 未修改；`Stage/CSharp/OpenEditor-WithUnrealSharp.ps1` 保持上轮修补 `89328fbf…8231`；未改引擎/系统/系统环境，未付费/上传/下载/读凭据，未执行 `git` 提交/清理。
- 与用户约束的对照：仅通过 `Stage/CSharp/OpenEditor-WithUnrealSharp.ps1 -Unattended` 启动唯一一次常驻完整低配 UE（PID 2492），其后未重启、未关闭；全部编辑器/资产/交互操作均经官方 MCP（`resident_mcp.py` 校验 `--expected-pid 2492`）；PIE 仅使用 Selected Viewport（`PlayMode_InViewPort`）；退出 PIE 后保留唯一常驻 UE；未打开角色预览。
