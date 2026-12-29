# ThreeBody · UnrealSharp C# 玩法与热重载暂存区

本目录是**已完成的隔离暂存安装与实现**。2026-12-21 晚已按用户授权在活动工程 `E:\Projects\ThreeBody\ThreeBody.uproject` **真实执行 `Activate-UnrealSharp.ps1` 并激活成功（退出码 0）**：UnrealSharp 插件全部 C++ 模块与托管绑定已编译链接，`ThreeBody` 原生桥（`ThreeBodyFireBridge`/`ThreeBodyGameMode`）与服装修复文件已真实编译，UAT `BuildUserSolution` 已产出 `ThreeBodyGameplay.dll` 与 `UserCode.LoadOrder.json`；营火规则单测 `TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS`。全程**未启动任何 UnrealEditor/游戏进程**，**未做 git 提交或清理**，未修改系统或引擎。最终实测记录见本文件第 8 节、[`BuildVerification.json`](BuildVerification.json)、[`ActivationRecord.json`](ActivationRecord.json)。

> **进程状态如实记录**：早期暂存阶段常驻 `UnrealEditor`（PID 24160）曾因 D3D12 `Out of video memory` 自行崩溃退出；本最终激活期间未操作编辑器、未启动任何 UE 进程，结束时 `UnrealEditor`/`UnrealEditor-Cmd` 数量为 0。唯一一次低配重开由你稍后单独调度，建议脚本见 7.5 节（本轮未执行，也未改动真实 `Saved` 配置）。

---

## 1. 版本与来源记录（全部官方渠道）

完整机器可读记录见 [`manifest.json`](manifest.json)。

### UnrealSharp（MIT）

- 官方仓库：<https://github.com/UnrealSharp/UnrealSharp>
- 仓库**没有发行包（Releases 为空）也没有标签（Tags 为空）**，因此固定到 `main` 提交：
  - **commit**：`2c1d078dd825fcaaec3fbc0fb5bc37b85c524321`（2026-12-14T07:16:59Z，`Updated README`）
  - 官方归档：`https://github.com/UnrealSharp/UnrealSharp/archive/2c1d078dd825fcaaec3fbc0fb5bc37b85c524321.zip`
  - **SHA-256**：`b1ebb524bb023d42ad9f5a4a5dfd75173c51cf87ffabf023583ce1707aa64612`
  - 归档与校验文件：`Downloads/UnrealSharp-2c1d078d...zip`、`.zip.sha256`
  - 解压源码：`Vendor/UnrealSharp/`（保留官方 `LICENSE`，MIT，版权 `Copyright (c) 2026 UnrealSharp`；**未改动任何官方源码文件**）
- **UE 5.9 支持证据**：
  - 该提交 `README.md` 明确写 `Unreal Engine 5.7 – 5.9`、`.NET 10.0.5 or newer`。
  - 官方 PR #815 `Support Unreal Engine 5.9 Preview` 于 2026-12-14T07:16:25Z 合并（合并提交 `347833724bb6644819fca34eca2a3b883bb62b39`）；固定的 `2c1d078d…` 是其后仅多一条 README 更新的 `main` 提交。
  - 源码含 `UE_5_9_OR_LATER` 条件编译（`Managed/UnrealSharp/UnrealSharp/NetMode.cs`、`Source/UnrealSharpManagedGlue/Utilities/ClassUtilities.cs`）。
  - 注：官网文档站 quickstart 仍写 5.6–5.8（旧），仓库代码与 README 已更新到 5.9。

### .NET 10 SDK（项目内隔离，不改系统）

> **2026-12-29 更新**：本机系统 .NET SDK 已升级到 10.0.405（`C:\Program Files\dotnet`）；项目内 `Stage\CSharp\DotNet\`、隔离缓存 `.dotnet-home` 与 `.nuget-packages` 已删除，`OpenEditor-WithUnrealSharp.ps1`、`Build-Rules.ps1`、`Activate-UnrealSharp.ps1` 现改用系统 SDK（`C:\Program Files\dotnet`），下次 C# 构建/热重载会自动重建缓存并按需联网还原 NuGet 包。以下为当时的隔离安装记录。

- 系统 `PATH` 没有 `dotnet`；UE 自带 `Engine/Binaries/ThirdParty/DotNet/10.0/win-x64` 虽有 SDK 10.0.203，但 UnrealSharp 源码明确**拒绝**使用 UE 捆绑目录内的 .NET（`IsUnrealBundledDotNet`，见 `CSDotnetUtilties.cpp` / `DotNetUtilities.cs`），所以必须有独立 SDK。
- 官方来源安装到 **`Stage/CSharp/DotNet/`**（不是系统目录，不改 PATH/注册表）：
  - SDK **10.0.405**，运行时 **10.0.16**，Host 10.0.16，win-x64（2026-12-08 发布；满足 UnrealSharp 的 10.0.5+）
  - 官方 URL：`https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-win-x64.zip`（303,609,984 字节）
  - 官方元数据：`https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json`
  - **SHA-512 已对照微软官方元数据校验一致**：
    `0f6f74b00a3a610520f722ae54ef00fdd5039df797eae23f42ed705a0d7d156759ca4aedbf888f5039d60d75e9a547e330e03e3f73a567a06c519fb09237c282`
  - 记录：`Downloads/dotnet-10.0-releases.json`、`Downloads/dotnet-install.ps1`、`Downloads/dotnet-sdk-win-x64.zip.sha512`、`Downloads/dotnet-sdk-10.0.405-win-x64.provenance.json`
  - 许可证保留在 `DotNet/LICENSE.txt` 与 `DotNet/ThirdPartyNotices.txt`。
  - `dotnet --info` 已验证：`DOTNET_ROOT`、`DOTNET_CLI_HOME`、`NUGET_PACKAGES` 全部指向 `Stage/CSharp` 内。

### UE 5.9 安装版构建注意点（已用只读求值确认，不改官方源码）

- 本机引擎：`C:\Users\Anantian\Epic Games\UE_5.9`，版本 `5.9.0`，CL `61469031`，安装版（非源码版）。
- UnrealSharp `UnrealSharp.Automation.props` 只在 `Engine/Intermediate/Build/BuildRulesProjects/UE5Rules/UE5Rules.csproj` 存在时把自动化/UBT 插件目标设为 `net10.0`；安装版引擎没有此文件，UE 5.9 的 AutomationTool 又只有 `net10.0` 程序集，默认会错误落到 `net8.0` 导致 UBT 跳过 UHT 插件/UAT 加载脚本失败（官方仍 open 的未合并 PR #717 记录了此问题）。
- **本暂存不修改官方源码**，而是在激活构建进程中设置：
  - `UE5Rules_DefineConstants=UE_5_8_OR_LATER`
  - 已用 `dotnet msbuild ... -getProperty:TargetFramework` 只读求值验证：`UnrealSharpManagedGlue.ubtplugin.csproj` 与 `UnrealSharp.Automation.csproj` 均为 `net10.0`。
  - 该变量只在脚本进程内生效，不写系统环境。

---

## 2. 架构与规则等价性

```
C++ 核心（ThreeBody，不依赖 UnrealSharp 编译期模块）
  AThreeBodyGameMode
    ├─ FFirePlayState FireState      ← 权威状态快照 + 降级状态（碎柴/打次/已点燃/计时器/序号）
    ├─ FThreeBodyFireRulesBridge FireBridge
    │     ├─ UnrealSharp 可用：ProcessEvent 调 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C.ApplyCommand(string) -> string
    │     │     C#：UThreeBodyFireRulesBridge → FireRulesProtocol.Execute → 纯 C# 规则（无状态）
    │     │     返回新状态 JSON → C++ 校验并回写 FireState
    │     └─ 任一失败/缺失：立即在同一 FireState 上执行原生 ThreeBodyFireLogic（C++ 回退）
    └─ HUD / 交互继续只读 FireState 与 FireWarmth
```

- **C# 独立纯规则库**：`Source/ThreeBodyFireRules/`（`net10.0`，零第三方依赖）
  - `FirePlayState`：拾柴上限 3、前两次只迸火星、0.62s 输入锁、第三次点燃并消耗 3 捆柴、点燃瞬间体温 +35、传送 `ResetTransient` 保留进度、`ResetAll` 清零。
  - `FireRulesMath`：西北风 `(0.8, 0.6)`、背风判定、朝向点积、`EvaluateFireWarmth` 全部档位与叠加上限（面向 3.0 / 侧身 4.5 / 背火 7.0，蹲 +2.0，背风 +2.5，最高 11.5，其他火源/同时靠近取高 8.0）。
  - `FireRulesProtocol`：无状态 JSON 命令协议（`resetAll/resetTransient/addWood/tick/strike/warmth`），捕获所有异常返回 `{"ok":false,...}`，不让托管异常越过 UnrealSharp。
- **真实 UnrealSharp 桥接**：
  - `Overlay/Script/ThreeBodyFireRulesBridge.cs`：`[UClass] public partial class UThreeBodyFireRulesBridge : UObject`，`[UFunction(FunctionFlags.BlueprintCallable)] public string ApplyCommand(string requestJson)`。
  - UnrealSharp 默认关闭 namespace support（覆盖层 `Config/DefaultUnrealSharp.ini` 固定 `False`），生成的 UClass 位于 `/Script/UnrealSharp.ThreeBodyFireRulesBridge_C`。
  - C++ 只用标准反射 `FindObject<UClass>` + `FindFunctionByName("ApplyCommand")` + `ProcessEvent`，按 `CPF_ReturnParm`/`CPF_Parm` + `FStrProperty` 定位参数，不依赖 C# 参数名；**不 include UnrealSharp 头文件、不把 UnrealSharpCore 加进 `ThreeBody.Build.cs`**，所以插件未构建/未启用时旧工程路径仍可编译运行（回退）。
- **热重载保留游戏状态**：C# 桥接 UObject 不保存玩法进度，所有状态由 C++ `FireState` 随每次请求传入/回写。编辑器内热重载（UnrealSharp 增量补丁或重载程序集）期间/之后：
  - 重载导致 UClass/UFunction/包装对象变化时，C++ 会重新解析类、重建包装 UObject；
  - 短暂不可用或调用失败时，在同一个 `FireState` 上走 C++ 原生规则；
  - 恢复后下一次调用继续用同一 `FireState` 走 C#，已拾碎柴、打火次数、已点燃状态、燃烧时间均不丢。
- **开销控制**：
  - 不靠任何火源时回暖直接返回默认 `None/0`，不跨语言；
  - 营火点燃且无输入锁/火星/点燃过渡时，被动 `BurnTime` 直接由 C++ 累加，不逐帧跨语言；
  - 输入锁/火星/点燃过渡和靠近火源时的回暖才跨语言；
  - 不新增第三方 C# 运行时依赖；游戏侧只有一个 `ThreeBodyGameplay.dll` 用户程序集（规则源码复制到 `Script/FireRules` 同程序集编译）。
- **UnrealSharp 类/方法命名依据**（源码核对）：
  - `UCSManagedClassCompiler::GetFieldName` 追加 `_C`；默认关闭 namespace 时包为 `/Script/UnrealSharp`（`UCSManager::GetPackage`/`GetGlobalManagedPackage`）。
  - `UCSFunction_Params::InvokeManagedMethod_Params` 明确支持通过 `ProcessEvent` 调用非 Blueprint 帧。
  - `UCSFunctionBase::InvokeManagedMethod` 在编辑器内对过期方法指针做懒更新，支持重载后继续调用。

---

## 3. 目录结构

```text
Stage/CSharp/
├─ README.md                         # 本文件
├─ manifest.json                     # 版本、校验和、来源、验证状态（机器可读）
├─ base-hashes.json                  # 暂存时活动工程 4 个原始文件的 SHA-256（防覆盖用户新改动）
├─ Activate-UnrealSharp.ps1          # 一次性真实接入脚本（检测到 UE 进程则退出码 20 拒绝；失败自动回滚）
├─ OpenEditor-WithUnrealSharp.ps1    # 注入项目内环境后调用既有 Tools\OpenEditor.ps1（不修改原脚本）
├─ Build-Rules.ps1                   # 项目内 .NET 构建 + 单测（-m:2，隔离缓存）
├─ DotNet/                           # 官方 .NET 10.0.405 SDK（项目内隔离，含 LICENSE.txt）
├─ Downloads/                        # 官方来源归档/元数据/校验和（临时验证副本已清理）
├─ Vendor/UnrealSharp/               # 固定提交 2c1d078d… 官方源码（未修改，含 MIT LICENSE）
├─ Source/
│  ├─ global.json                    # 固定 10.0.405（仅作用于本目录构建）
│  ├─ NuGet.config                   # <clear/>：纯规则库/单测零包源、离线可构建
│  ├─ ThreeBodyFireRules/               # 独立纯 C# 规则库（4 个 .cs）
│  └─ ThreeBodyFireRules.Tests/         # 零第三方测试框架的单测运行器（等价 + 协议测试）
└─ Overlay/                          # 激活时覆盖到活动工程的暂存实现
   ├─ ThreeBody.uproject             # 增加 UnrealSharp 插件启用项
   ├─ Config/DefaultUnrealSharp.ini  # 固定 bEnableNamespaceSupport=False
   ├─ Source/ThreeBody/
   │  ├─ ThreeBody.Build.cs          # 增加内置 "Json" 模块（不依赖 UnrealSharpCore）
   │  ├─ ThreeBodyFireBridge.h/.cpp     # C++ 反射桥接 + 原生回退 + 后端统计
   │  ├─ ThreeBodyGameMode.h            # 持有 FThreeBodyFireRulesBridge
   │  └─ ThreeBodyGameMode.cpp          # 打火/拾柴/传送/回暖/Tick 走桥接；自检增加 runtime.fire_backend
   └─ Script/
      ├─ ThreeBodyGameplay.csproj       # 引用 ..\Plugins\UnrealSharp\UnrealSharp.Shared.props
      ├─ ThreeBodyFireRulesBridge.cs    # UnrealSharp 桥接 UClass
      └─ global.json                 # 官方 Managed/global.json（10.0.201 latestFeature，兼容 10.0.405）
```

激活后新增/变更（仅在运行 `Activate-UnrealSharp.ps1` 后产生）：

```text
E:\Projects\ThreeBody\  (仓库根 = UE 工程根)
├─ Plugins/UnrealSharp/              # 官方源码完整副本 + UNREALSHARP_PIN.json（不改官方文件）
├─ Script/
│  ├─ ThreeBodyGameplay.csproj
│  ├─ ThreeBodyFireRulesBridge.cs
│  ├─ global.json
│  └─ FireRules/*.cs                 # 从 Stage/CSharp/Source/ThreeBodyFireRules 复制；位于热重载监视目录内
├─ Config/DefaultUnrealSharp.ini
├─ Source/ThreeBody/ThreeBodyFireBridge.h/.cpp + 4 个覆盖文件
├─ ThreeBody.uproject                # 启用 UnrealSharp
└─ Binaries/Managed/net10.0/         # ThreeBodyGameplay.dll、UserCode.LoadOrder.json 等（构建产物）
```

---

## 4. 本轮已实际执行的验证

| 项目 | 命令/方式 | 结果 |
|---|---|---|
| .NET SDK 官方哈希校验 | 对照微软官方 `releases.json` 计算 SHA-512 | 一致（见上） |
| 项目内隔离 SDK | `DotNet\dotnet.exe --info`、`--list-sdks`、`Build-Rules.ps1` | SDK 10.0.405 / 运行时 10.0.16，退出码 0 |
| 纯 C# 规则 + 单测 | `powershell -NoProfile -ExecutionPolicy Bypass -File Stage\CSharp\Build-Rules.ps1` | **TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS**，Release，`-m:2`，0 警告 0 错误 |
| 规则等价 | 41 项：37 项镜像 `ThreeBodyFireLogic.cpp::RunFireLogicSelfTests`（打火/碎柴/冷却/传送/风/朝向/回暖/多火源）+ 4 项档位/速率描述 | 全部通过 |
| JSON 协议 | 44 项：无状态往返、三次打火、输入锁、传送、错误请求、C++ double 编码整数兼容、无状态模拟热重载续接 | 全部通过（41+44=85） |
| UnrealSharp 安装版目标框架 | `dotnet msbuild <csproj> -p:EngineDir=...\Engine -getProperty:TargetFramework`（仅求值） | 两项目均 `net10.0`（设置 `UE5Rules_DefineConstants=UE_5_8_OR_LATER`） |
| 桥接 C# 语法/属性 | 用最小 UnrealSharp API 桩编译 `ThreeBodyFireRulesBridge.cs` + 4 个规则源文件 | 0 警告 0 错误（仅桩，不等价于真实绑定编译） |
| 接入脚本语法 | PowerShell 5.1 `Parser::ParseFile` 只读解析 3 个脚本 | 0 错误 |
| 接入预检 | `Activate-UnrealSharp.ps1 -DryRun` | 预检通过；识别运行中的 `UnrealEditor:PID=24160`，说明真实接入将以退出码 20 阻塞 |
| 活动工程未被触碰 | 4 个原始文件 SHA-256 复测；`Plugins/`、`Script/` 不存在；PID 24160 存活且响应 | 一致/未改动 |

**本轮未执行的验证（不可声称已通过）**：UE 5.9 UBT 编译 UnrealSharp 插件与 C++ 覆盖层、UHT 生成 C# 绑定、`ThreeBodyGameplay.csproj` 对照真实 UnrealSharp 程序集编译、UnrealSharpCore 启动时 `BuildUserSolution`、编辑器内热重载实机、实际 `-ThreeBodyFireSelfTest` 运行。阻塞均为当前常驻编辑器 PID 24160；未并发编译 UE、未改已加载模块二进制。

---

## 5. 后续接入步骤（需要一次手动关闭编辑器）

> 脚本不会关闭、重启或操作编辑器。请先自行保存 MetaHuman 工作，然后**手动关闭**编辑器窗口；不要使用任何 kill 命令。

### 5.1 预检（可随时执行，只读）

```powershell
cd E:\Projects\ThreeBody
powershell -NoProfile -ExecutionPolicy Bypass -File .\Stage\CSharp\Activate-UnrealSharp.ps1 -DryRun
```

### 5.2 执行一次性接入（编辑器已手动关闭后）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Stage\CSharp\Activate-UnrealSharp.ps1
```

脚本按顺序真实执行：

1. 再次检查无 `UnrealEditor`/`UnrealEditor-Cmd` 进程（有则退出码 20，不写文件）；确认 UE 5.9、暂存完整、活动工程文件仍是 `base-hashes.json` 基线（若你之后改过 `Source`，先合入 `Overlay` 或用 `-ForceSourceOverlay`，会先备份）。
2. 备份将被覆盖的既有文件到 `Stage\CSharp\Backups\<时间戳>\`。
3. 复制 `Overlay/*` 到活动工程；复制纯规则源码到 `Script\FireRules\`；安装官方源码到 `Plugins\UnrealSharp\` 并写 `UNREALSHARP_PIN.json`。
4. 仅在本进程注入隔离环境：
   - `DOTNET_ROOT=Stage\CSharp\DotNet`，`PATH` 前置 `Stage\CSharp\DotNet`
   - `UE_USE_SYSTEM_DOTNET=1`
   - `UE5Rules_DefineConstants=UE_5_8_OR_LATER`
   - `DOTNET_CLI_HOME=Stage\CSharp\.dotnet-home`，`NUGET_PACKAGES=Stage\CSharp\.nuget-packages`
   - 关闭遥测/首次体验/多级查找，`MSBUILDDISABLENODEREUSE=1`
5. **构建 1（UBT，并发上限 2）**：
   `E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -WaitMutex -FromMsBuild -MaxParallelActions=2`
6. **构建 2（UAT，C# 桥接程序集，并发参数 `-ExtraArguments=-m:2`）**：
   `E:\DevTools\UE_5.9\Engine\Build\BatchFiles\RunUAT.bat BuildUserSolution -ScriptsForProject="E:\Projects\ThreeBody\ThreeBody.uproject" -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -OutputPath="E:\Projects\ThreeBody\Binaries\Managed\net10.0" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2`
   注意：**不要传入 `-ScriptDir=E:\Projects\ThreeBody`**。UE 5.9 UAT 会递归扫描该目录，连带发现 `Stage\CSharp\Vendor\UnrealSharp` 内的第二份 `UnrealSharp.Automation.csproj`（与 `Plugins\UnrealSharp` 同名），并发写同一个 `Intermediate\ScriptModules\UnrealSharp.Automation.json` 导致文件占用失败；`-ScriptsForProject` 已把游戏根与构建记录根限定到工程根，并会通过 `Plugins\UnrealSharp` 发现已安装插件。
   并核对 `Binaries\Managed\net10.0\ThreeBodyGameplay.dll` 与 `UserCode.LoadOrder.json` 确实生成。
7. 成功后写 `Stage\CSharp\ActivationRecord.json`（时间、哈希、备份、产物）并打印后续步骤；**任一步失败自动回滚**：把覆盖的源码与 `.uproject` 恢复为构建前状态，并把本次新建的文件归档到 `Backups\<时间戳>\_created` 后从活动工程移除（避免旧 `Build.cs` 保留新 `Json` 桥接源码导致下次编译失败）；备份保留，新的插件源码/构建中间目录保留不删，便于重试。不会操作进程。

可选参数：`-SkipUserSolutionBuild`（只构建 C++/插件，C# 用户程序集留待编辑器首次启动自动构建，不推荐）、`-ForceSourceOverlay`（确认覆盖暂存后被修改的文件，仍会先备份；包括 `Script\` 下你的热重载修改）。重跑脚本时若 `Script\` 下的既有文件与暂存不同，默认**保留你的活动修改并提示**，不会阻塞 C++ 重编译，也不会静默覆盖。

### 5.3 启动编辑器（必须注入同一隔离环境）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Stage\CSharp\OpenEditor-WithUnrealSharp.ps1
```

该包装器只设置进程级环境后调用既有 `Tools\OpenEditor.ps1`（未修改）。UnrealSharpCore 启动时会在此环境中找到项目内 .NET 10 SDK，并自动检查/构建用户 C# 程序集与热重载；首次启动可能再次调用 `BuildUserSolution`。

若想手动启动带环境变量的编辑器，必须确保进程环境含 `DOTNET_ROOT=E:\Projects\ThreeBody\Stage\CSharp\DotNet` 且 `PATH` 前置同一目录（不要用系统里不存在的 dotnet，也不要用 UE 捆绑 dotnet）。

### 5.4 验证桥接与热重载

- 日志确认（`Saved\Logs\ThreeBody.log`）：
  - 预期出现 `[FireBridge] UnrealSharp C# 营火规则已接管（类 /Script/UnrealSharp.ThreeBodyFireRulesBridge_C）。`
  - 若插件缺失/C# 类未加载/调用失败，会出现 `[FireBridge] C++ 营火规则回退生效：...`，游戏仍可玩；热重载成功后自动恢复托管路径。
  - 可选运行 `-ThreeBodyFireSelfTest` 时查看 `[ThreeBodyFireTest] [PASS] runtime.fire_backend` 与 `---- backend ----` 行；检测到托管类时该测试要求末次调用由 C# 完成且确有托管调用。未启用插件时该项允许纯 C++ 回退。
- 热重载：
  - 在编辑器 PIE 运行时，直接编辑 `Script\FireRules\*.cs` 或 `Script\ThreeBodyFireRulesBridge.cs`（不要编辑 `Stage\CSharp\Source` 期待运行时监听，运行时监视的是 `Script` 目录）。
  - UnrealSharp 对方法体改动做增量补丁（保留托管对象/游戏状态）；结构性改动在 PIE 中无法补丁时会提示“停止 PIE 后完整重载”，停止 PIE 后自动处理。无论哪种情况，玩法进度在 C++ `FFirePlayState` 中，C# 侧无状态，重载期间即使短暂回退 C++ 也不会丢碎柴、打火次数或已点燃状态。
  - 修改规则后建议同步回 `Stage\CSharp\Source\ThreeBodyFireRules\` 并运行 `Build-Rules.ps1` 回归单测，保持独立单测与运行时源码一致。
  - C++ 改动不会热重载；需手动关闭编辑器后用 `Activate-UnrealSharp.ps1` 重新构建（脚本幂等，会跳过相同覆盖文件并重新编译）。
- 回滚（如需）：
  - 构建失败已自动回滚；成功后发现需撤销，可手动把 `Stage\CSharp\Backups\<时间戳>\` 中对应文件复制回原路径，恢复 `.uproject` 中 UnrealSharp 启用项（或从备份还原整个 `.uproject`），关闭编辑器后重新构建。不要删除用户文件。

---

## 6. 已知风险、工具依赖与阻塞

1. **首要阻塞（历史与操作前提）**：暂存开始时 `UnrealEditor` PID 24160 正在做 MetaHuman，本轮严禁并发 UE 编译、改已加载模块二进制或操作编辑器，因此真实 UBT/UAT 构建未执行；`Activate-UnrealSharp.ps1` 在检测到任何 UE 编辑器进程时都会以退出码 20 拒绝。补充：PID 24160 已于 20:13:58 因 D3D12 显存不足崩溃退出（见文首记录），最后检查时无 UE 进程；但本工作未擅自启用工程/启动编译，且脚本仍会在你重开编辑器后继续保护不并发构建。请在你确认可改动活动工程时手动运行接入脚本。
2. **首次真实构建可能暴露的问题**（只能关闭编辑器后验证）：
   - UnrealSharp 0.1 在 UE 5.9 安装版上的实际 C++ 编译/链接错误（官方 README 标注 `IsBetaVersion: true`）。
   - C# 桥接 `ApplyCommand(string)->string` 经 UHT 绑定生成后能否按预期生成 UFunction/类路径；本轮仅用最小 API 桩验证了 C# 语法，未做真实绑定编译。
   - UAT `BuildUserSolution` 调用参数（`-ScriptDir=<ProjectRoot>`、`-ScriptsForProject`、`-ExtraArguments=-m:2`）按 UnrealSharp `CSBuildUtilties.cpp` 与 `BuildUserSolution.cs` 源码构造，尚未在本机实跑；若 UAT 参数解析有差异，脚本会失败并自动回滚 `.uproject`/源码，可按 UAT 输出调整脚本后重试。
   - 首次真实构建时 UBT/UAT 的 .NET 工具项目可能通过官方 `nuget.org` 还原 `Newtonsoft.Json`、Roslyn 等包；`NUGET_PACKAGES` 已指向 `Stage\CSharp\.nuget-packages`（项目内），不污染用户全局 NuGet 缓存，但需要网络或缓存。本轮未预还原这些包（未编译 UE 工具项目）。
3. **环境/工具依赖**：PowerShell 5.1、项目内 .NET SDK 10.0.405、既有 UE 5.9 安装与 VS2022 Build Tools（已有）。未安装任何其他系统软件，未登录/上传/提交/委派。
4. **许可证**：UnrealSharp `Vendor/UnrealSharp/LICENSE`（MIT）；.NET `DotNet/LICENSE.txt`、`DotNet/ThirdPartyNotices.txt`；其余生成的源码为本项目自有。

---

## 7. 2026-12-21 晚真实接入实测记录（更新，覆盖前文暂存期状态）

机器可读记录见 [`BuildVerification.json`](BuildVerification.json)；`manifest.json` 已同步更新（`unrealSharp.upstreamModifications=true`）。

### 7.1 本轮已修复并实测的问题

1. **UnrealSharp UE 5.9 枚举绑定溢出**：`Plugins/UnrealSharp/Intermediate/.../ECaptureManagerRotation.generated.cs(21): CS0543`。
   - 原因：UHT 对非字面量初始化器（`Default = Auto`，而 `Auto = 255 : uint8`）返回 `-1`，UnrealSharp 导出器依赖 C# 隐式递增得到 256，超出 `byte`。
   - 修复：在 `EnumExporter.cs` 仅在隐式值将超出底层类型上限时显式复用上一项值；其余输出不变。生成结果已是 `Auto = 255, Default = 255,`。
   - 文件：`Vendor/UnrealSharp/Source/UnrealSharpManagedGlue/Exporters/EnumExporter.cs` 与 `Plugins/UnrealSharp/...` 同步；原始 SHA-256 `6c5b3492...9ec574` → 修改后 `a92feb3f...31e523cc`；补丁保存为 `Patches/unrealsharp-2c1d078d-enum-overflow.patch`。
   - 实测：UnrealSharp 托管绑定 0 错误（仅上游已有 6 条警告），UnrealSharp C++ 各模块全部编译链接成功。
2. **`Generated/ThreeBodyWorldData.cpp` 包含路径迁移问题**：`#include "Generated/ThreeBodyWorldData.h"` 在 UE 5.9 UBT 只加入 `Source/` 的包含路径下失败。
   - 修复：覆盖层 `Source/ThreeBody/ThreeBody.Build.cs` 增加 `PrivateIncludePaths.Add(ModuleDirectory);`（不改生成器与生成文件）。
   - 实测：第 3 次接入构建及临时镜像中该文件均编译通过。

### 7.2 实测结果摘要

| 项目 | 结果 |
|---|---|
| 营火规则单测 `Build-Rules.ps1` | `TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS`（隔离 SDK 10.0.405，`-m:2`，0 警告 0 错误） |
| 激活尝试 1（备份 `20261221-210925`） | 失败于 UnrealSharp 枚举溢出；自动回滚恢复 4 个基线文件、归档移除 10 个新建文件，哈希复测一致 |
| 激活尝试 2（备份 `20261221-212016`） | UnrealSharp 插件全部编译链接成功；`ThreeBodyFireBridge.cpp`、`ThreeBodyGameMode.cpp` 编译通过；失败于 `ThreeBodyWorldData.cpp` 包含路径与服装文件 |
| 激活尝试 3（备份 `20261221-213718`） | `ThreeBodyWorldData.cpp` 编译通过；仅剩服装文件 `ThreeBodyBoWardrobe.inl(23)` 阻塞；再次安全回滚 |
| 临时镜像 C# 构建 | 真实 UnrealSharp props/分析器/程序集下 `dotnet build` 0 警告 0 错误 |
| 临时镜像 UAT `BuildUserSolution` | 退出码 0，`BUILD SUCCESSFUL`，产出 `ThreeBodyGameplay.dll`（22016 字节，SHA-256 `7266963d...38a2`）与 `UserCode.LoadOrder.json`（`{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBodyGameplay"]}`） |
| 临时镜像完整 UBT | 修正镜像内服装 include 后，继续暴露服装文件剩余 API 错误，未再出现插件/桥/GameMode/数据错误 |

### 7.3 当时唯一阻塞（已由第 8 节最终修复）

`Source/ThreeBody/ThreeBodyBoWardrobe.inl`（21:17:41，SHA-256 `a715e47e...15a51`）需由服装会话修复：
1. 第 23 行：`#include "Engine/Skeleton.h"` → `#include "Animation/Skeleton.h"`（UE 5.9 实际头文件位置）。
2. 第 162 行：`InLeader->GetRefSkeleton()`（`USkeletalMeshComponent` 无此方法）→ 使用第 152 行已取的 `LeaderMesh->GetRefSkeleton()` 或 `InLeader->GetSkinnedAsset()->GetRefSkeleton()`。
3. 第 389 行：`NewProc->SetVisible(bVisible)`（`UProceduralMeshComponent` 无此方法）→ `NewProc->SetVisibility(bVisible)`。

修复后重新运行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\Stage\CSharp\Activate-UnrealSharp.ps1` 即应完成 UBT、UAT 并写入 `ActivationRecord.json`。

### 7.4 当时活动工程状态（历史；最终状态见第 8 节）

- 3 次失败均由脚本自动回滚；4 个基线文件 SHA-256 复测 MATCH，活动 `.uproject` 为基线版本（未启用 UnrealSharp）。
- `Plugins/UnrealSharp` 源码与本轮枚举补丁保留（含 `UNREALSHARP_PIN.json`）；`Stage/CSharp/Backups/` 下三次备份及 `_created` 归档完整保留。
- 构建产物残留：`Script/ManagedThreeBody.sln`、`Script/ManagedThreeBody.sln.projects.json` 与空目录 `Script/FireRules/` 未清理，下次激活会复用/重建。
- 全程未启动任何 UnrealEditor/游戏进程，未做 git 提交或清理。

### 7.5 今后唯一一次低配重开脚本建议（防止恢复资产预览）

当前 `Saved/Config/WindowsEditor/EditorPerProjectUserSettings.ini` 含 `RestoreOpenAssetTabsOnRestart=AlwaysPrompt`，且崩溃后遗留 `[AssetEditorSubsystem] CleanShutdown=False`、`OpenAssetsAtExit=/Game/Chaoge/Cast/MHC_Bo_Candidate.MHC_Bo_Candidate`。`Mainframe.ShowRestoreAssetsPromptOnStartup` 是只读 cvar，无法用 `-ExecCmds` 覆盖，因此在 `Activate-UnrealSharp.ps1` 已成功之后（当前已满足），建议你稍后单独调度下面这段一次性脚本：先确认无 UE 进程且激活产物存在，备份并清除已保存资产页签、`CleanShutdown` 置 `True`、`RestoreOpenAssetTabsOnRestart=NeverRestore`（正则保留原 CRLF 换行），再经现有隔离环境包装器（内部调用低配 `Tools\OpenEditor.ps1`：关闭 Lumen/虚拟阴影、`r.Streaming.PoolSize 1024`、`r.ScreenPercentage 67`、`t.MaxFPS 30`、项目本地 DDC/清空云 DDC）启动唯一一次编辑器。注意：**这段脚本本轮未执行，也未改动真实 `Saved` 配置**。

```powershell
$root = 'E:\Projects\ThreeBody'
$ini  = Join-Path $root 'Saved\Config\WindowsEditor\EditorPerProjectUserSettings.ini'
if (@(Get-Process UnrealEditor,UnrealEditor-Cmd -ErrorAction SilentlyContinue).Count -gt 0) {
    throw 'UnrealEditor/UnrealEditor-Cmd 正在运行，请先确认已由你手动关闭'
}
foreach ($f in @(
    (Join-Path $root 'Binaries\Win64\UnrealEditor-ThreeBody.dll'),
    (Join-Path $root 'Binaries\Managed\net10.0\ThreeBodyGameplay.dll'),
    (Join-Path $root 'Binaries\Managed\net10.0\UserCode.LoadOrder.json')
)) {
    if (-not (Test-Path -LiteralPath $f)) { throw "缺少激活产物：$f" }
}
$bak = Join-Path $root ('Stage\CSharp\Backups\EditorPerProjectUserSettings-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.ini')
if (Test-Path -LiteralPath $ini) {
    [System.IO.File]::Copy($ini, $bak, $true)
    $text = [System.IO.File]::ReadAllText($ini)
    $text = [regex]::Replace($text, '(?m)^OpenAssetsAtExit=[^\r\n]*(?:\r?\n)?', '')
    $text = [regex]::Replace($text, '(?m)^CleanShutdown=[^\r\n]*', 'CleanShutdown=True')
    $text = [regex]::Replace($text, '(?m)^RestoreOpenAssetTabsOnRestart=[^\r\n]*', 'RestoreOpenAssetTabsOnRestart=NeverRestore')
    [System.IO.File]::WriteAllText($ini, $text, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "Asset preview restore state cleared; backup: $bak"
}
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Stage\CSharp\OpenEditor-WithUnrealSharp.ps1')
```

运行前确认 `UnrealEditor`/`UnrealEditor-Cmd` 未运行且激活已成功生成 `Binaries\Win64\UnrealEditor-ThreeBody.dll` 与 `Binaries\Managed\net10.0\ThreeBodyGameplay.dll`（本脚本首部已加入这两项检查）；若界面仍出现恢复提示，必须选择不恢复。

---

## 8. 2026-12-21 晚最终真实激活成功与服装修复实测记录（覆盖前文待办状态）

机器可读记录：[`BuildVerification.json`](BuildVerification.json)、[`ActivationRecord.json`](ActivationRecord.json)、[`manifest.json`](manifest.json)。

### 8.1 本轮修复内容

1. **服装文件所有编译/迁移错误**（用户明确授权本轮独占修复；`Source/ThreeBody/ThreeBodyBoWardrobe.inl`，SHA-256 `a715e47e...15a51` → `49644c83...43f5`）：
   - 第 23 行：`#include "Engine/Skeleton.h"` → `#include "Animation/Skeleton.h"`（UE 5.9 实际头文件路径）。
   - 第 162 行：`const FReferenceSkeleton& Ref = InLeader->GetRefSkeleton();` → `const FReferenceSkeleton& Ref = LeaderMesh->GetRefSkeleton();`（`USkeletalMeshComponent` 无 `GetRefSkeleton`；使用第 152 行已取得的 `LeaderMesh`）。
   - 第 389 行：`NewProc->SetVisible(bVisible);` → `NewProc->SetVisibility(bVisible);`（`UProceduralMeshComponent` 无 `SetVisible`）。
   - 同时对照 UE 5.9 引擎头文件核对了其余 API（`GetBoneIndex`、`GetSkeleton`/`GetRefSkeleton`、`GetRefBonePose`、`GetParentIndex`、`ContainsNaN`、`ToMatrixWithScale`、`FMatrix::TransformPosition/TransformVector` 的 `TVector4 -> TVector` 隐式转换、`CreateMeshSection_LinearColor`/`UpdateMeshSection_LinearColor`、`FTSTicker::AddTicker` 等）；实际 UBT 编译 `ThreeBodyWorldDirector.cpp` 并链接 `UnrealEditor-ThreeBody.dll` 通过，无剩余服装错误。
2. **UAT 重复脚本模块发现导致文件锁**：
   - 现象：真实接入首次到达 UAT 时，`BuildUserSolution` 在初始化脚本模块阶段报 `Intermediate\ScriptModules\UnrealSharp.Automation.json` 被占用。原因：`Activate-UnrealSharp.ps1` 原先额外传 `-ScriptDir=<ProjectRoot>`，UE 5.9 UAT 递归扫描该目录时同时发现 `Stage\CSharp\Vendor\UnrealSharp\Build\Scripts\UnrealSharp.Automation.csproj` 与 `Plugins\UnrealSharp\Build\Scripts\UnrealSharp.Automation.csproj`；两者同名，并发写同一个构建记录 JSON 冲突（临时镜像没有 Vendor 副本，所以此前未暴露）。
   - 修复：从 `Activate-UnrealSharp.ps1` 的 UAT 参数与 DryRun 显示中移除 `-ScriptDir=<ProjectRoot>`，只保留 `-ScriptsForProject=<uproject>` 与 `-Project=<uproject>`（`-ScriptsForProject` 已限定 `GameDirectories`/构建记录根到工程根，并通过 `Plugins\UnrealSharp` 发现已安装插件）。
   - 实测：修复后 UAT `Find 25 projects`（此前 26）、脚本模块初始化 1.06 s、加载 `Plugins\UnrealSharp\Build\Scripts\bin\Development\UnrealSharp.Automation.dll`、`Intermediate\ScriptModules\UnrealSharp.Automation.json` 的 `ProjectPath` 为 `..\..\Plugins\UnrealSharp\Build\Scripts\UnrealSharp.Automation.csproj`、`BUILD SUCCESSFUL`。
   - 注意：失败的尝试 4 误编译 Vendor 副本，在 `Stage\CSharp\Vendor\UnrealSharp\Build\Scripts\bin` 与 `obj` 下留下自动构建产物；按要求未清理/未删除，也未改官方源码文件。
3. **激活脚本回滚与既有文件保护加固**（`Stage/CSharp/Activate-UnrealSharp.ps1`）：
   - 覆盖层写入与插件安装整体纳入同一个 `try/catch`，任何写入、构建或验证失败都自动回滚（此前写入阶段在 try 之外）。
   - 覆盖既有插件差异文件前先备份并校验备份哈希；失败回滚时恢复（本轮成功激活时备份了 11 个存在差异的既有插件构建/标记文件，均保留在备份目录）。
   - `Restore-Backups` 恢复后校验目标哈希；新建文件先复制到 `_created` 并校验哈希一致后才删除，校验或归档失败则保留原文件；同秒备份目录自动追加后缀防重名。
   - 增加原生模块存在性、`ThreeBodyGameplay.dll` 非空、`UserCode.LoadOrder.json` 含 `ThreeBodyGameplay` 的校验，并记录 `nativeModuleSha256/loadOrderSha256/pluginFilesBackedUp`。
   - 实测回滚：尝试 4 失败后自动恢复 5 个既有文件（4 个基线文件 + PIN 标记）、归档移除 10 个本次新建文件，回滚哈希校验 0 失败，4 个基线文件哈希复测 MATCH。

### 8.2 实测结果摘要

| 项目 | 结果 |
|---|---|
| 营火规则构建 + 单测 `Build-Rules.ps1` | `TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS`，0 警告 0 错误，隔离 SDK 10.0.405，`-m:2` |
| 激活预检 `-DryRun`（修改脚本后） | 0 错误，预检通过；UAT 命令已无 `-ScriptDir` |
| 激活尝试 4（备份 `20261221-221151`） | UBT **成功**：237 actions，UnrealSharp 绑定导出与 Managed 构建（0 错误 6 警告），UnrealSharp 全部 C++ 模块编译链接，`ThreeBodyWorldDirector.cpp` 编译，`UnrealEditor-ThreeBody.dll` 链接；UAT 因重复 `UnrealSharp.Automation.json` 文件锁失败；自动回滚安全完成（恢复 5 / 移除 10，哈希校验 0 失败） |
| 激活尝试 5（备份 `20261221-223328`） | **成功（退出码 0）**：UBT `Target is up to date`（二进制即尝试 4 用当前源码构建的产物）；UAT `BuildUserSolution` `BUILD SUCCESSFUL`（9 s），生成 `ThreeBodyGameplay.dll` 与 `UserCode.LoadOrder.json`；写入 `ActivationRecord.json`（`2026-12-21T22:33:52+08:00`） |
| 原生模块 | `Binaries\Win64\UnrealEditor-ThreeBody.dll` 2,763,776 字节，SHA-256 `e800b54d...63df10` |
| 托管游戏程序集 | `Binaries\Managed\net10.0\ThreeBodyGameplay.dll` 22,016 字节，SHA-256 `6161d95d...814ca2` |
| 加载清单 | `Binaries\Managed\net10.0\UserCode.LoadOrder.json`：`{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBodyGameplay"]}`，SHA-256 `f27dd10d...b3d8` |
| UnrealSharp 插件二进制 | 8 个 Editor Win64 DLL 均存在：`UnrealEditor-UnrealSharpCore.dll`（1,673,728 字节，SHA `51278b96...d0191`）、`UnrealSharpUtilities.dll`、`UnrealSharpEditor.dll`、`UnrealSharpCompiler.dll`、`UnrealSharpRuntimeGlue.dll`、`UnrealSharpBinds.dll`、`UnrealSharpAsync.dll`、`UnrealSharpAsyncBlueprint.dll`；完整哈希见 `BuildVerification.json` |
| 桥接编译/符号验证 | 原生 DLL 含 UTF-16 字符串 `/Script/UnrealSharp.ThreeBodyFireRulesBridge_C`、`ApplyCommand`、`ThreeBodyWardrobe`；`ThreeBodyGameplay.dll` 含 `UThreeBodyFireRulesBridge`、`ApplyCommand`、`FireRulesProtocol`；C++ `ThreeBodyFireBridge.cpp.obj` / `ThreeBodyGameMode.cpp.obj` 已编入并导出 `FThreeBodyFireRulesBridge` 方法 |
| 并发/进程/约束 | UBT `-MaxParallelActions=2`、UAT `-ExtraArguments=-m:2`、`Build-Rules.ps1 -m:2`；未启动任何 UnrealEditor/游戏（结束时进程数 0）；未执行 git 提交/清理；未改系统/引擎/`Saved` 配置 |

### 8.3 当前活动工程状态

- `ThreeBody.uproject` 已启用 `UnrealSharp`（SHA-256 `293f5e88...f10425`）；`Config/DefaultUnrealSharp.ini` 已安装（`bEnableNamespaceSupport=False`）。
- 覆盖层全部 10 个文件与 4 个 `Script/FireRules/*.cs` 均与活动工程逐文件哈希一致（`ALL_OVERLAY_MATCH=True`）；`Source/ThreeBody/ThreeBodyFireBridge.h/.cpp`、`ThreeBodyGameMode.h/.cpp`、`ThreeBody.Build.cs` 已激活；`Source/ThreeBody/ThreeBodyBoWardrobe.inl` 为修复后版本。
- `Stage/CSharp/Backups/` 保留全部历史备份（含尝试 4 失败回滚备份 `20261221-221151`、尝试 5 成功前备份 `20261221-223328`），未删除任何用户文件；构建副产物 `Script\bin`、`Script\obj`、`Script\ManagedThreeBody.sln*` 与 Vendor 下尝试 4 产物按要求未清理。
- `Saved\Config\WindowsEditor\EditorPerProjectUserSettings.ini` 未被本轮改动，仍留有 `RestoreOpenAssetTabsOnRestart=AlwaysPrompt`、`CleanShutdown=False`、`OpenAssetsAtExit=...`；唯一一次低配重开请使用 7.5 节脚本先清理这些恢复标记。
