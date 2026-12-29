# AdventureNext 单项离线接入结果（ThreeBody / UE 5.9 / 2026-12-22）

> 结论：**已完成 Stage/Gameplay/AdventureNext 到当前主工程的接入，并通过真实离线 UBT 编译、UAT 托管绑定构建、C# 营火规则单测与离线几何/断点回归；本项保留，未回退。**
> 全程**未启动/重开 UE 编辑器、游戏进程、Live Coding 或 PIE**，未执行任何需要启动引擎的测试；未修改系统/引擎；未执行 git commit/clean/清理或上传/付费。
> 本次只改本项允许的文件：主工程 4 个目标文件（`ThreeBodyGameMode.cpp`、`ThreeBodyGameModeBox.inl`、新增 `ThreeBodyAdventureNext.inl`、新增 `Content/Data/threebody-adventure-next.json`）、`Stage/Gameplay/AdventureNext/` 内本项交付物与本文档。**主角、HUD、PlayerController、WorldDirector、守卫资产/实现、Config、`.uproject`、Script 源码及既有 Stage 均未改。**

---

## 1. 预检、精确备份与隔离回退演练（写入主工程前）

| 项目 | 结果 / 证据 |
|---|---|
| 进程预检 | 全程无 `UnrealEditor`、`UnrealEditor-Cmd`、`ThreeBody`、`UnrealBuildTool`、`UAT`、`LiveCoding` 进程；应用前后均复核 |
| 本项精确备份 | `Saved/AdventureNextIntegration/20261222_055627/backup/`：逐字节备份 `Source/ThreeBody/ThreeBodyGameMode.cpp`（基线 `A2A2A3D4…`）与 `ThreeBodyGameModeBox.inl`（基线 `4360AD8C…`）；记录两个新增目标当时不存在；完整备份 `Stage/Gameplay/AdventureNext/` 原始 25 个文件到 `backup/stage_original/` |
| 清单/哈希 | `preflight_backup.json`、`control_before.json`（470 个受控文件哈希）、`backup_manifest.json` |
| 回退脚本 | `Saved/AdventureNextIntegration/20261222_055627/restore_backup.py`；默认只恢复 4 个主工程目标；`--stage` 额外恢复 `Stage/Gameplay/AdventureNext` 原始交付树；当前目标若出现清单外的并行修改则**整体拒绝、不部分写入** |
| 隔离小样本演练 | `rehearse_backup_rollback.py` → `rehearsal_result.json`：官方安装器 `check/apply/check/rollback`、本项备份恢复、Stage 还原、并行修改拒绝覆盖四项全部 `ok=true`；无关哨兵（HUD、世界数据、守卫配置、docs）逐字节未变。最终清单哈希更新后再次演练仍全 `ok=true` |
| 官方安装器备份 | `Stage/Gameplay/AdventureNext/.install-backups/` 保留 `20261222-060502`、`20261222-060648`、`20261222-060718`、`20261222-060810`；最终应用前备份为 `20261222-060810` |
| 回退命令（保留备查） | `python Saved\AdventureNextIntegration\20261222_055627\restore_backup.py`；仅回退 Stage 时加 `--stage`；已实跑 `--dry-run`：2 个目标将恢复基线、2 个新增目标将删除 |

说明：本轮因修复编译问题多次执行“官方 rollback 当前 overlay → 重新 apply 修复版”，每次都校验哈希；最终活动文件与 `Stage/Gameplay/AdventureNext/install_manifest.json` 的 Overlay 哈希一致。

---

## 2. 最终接入文件与哈希（主工程）

| 文件 | 阶段 | 字节 | SHA-256 |
|---|---|---:|---|
| `Source/ThreeBody/ThreeBodyGameMode.cpp` | 改前基线 | 69,309 | `A2A2A3D4DDA8EF8AD3E778543934D836EB49589EFA7212D4B1310121DF742259` |
| 同上 | 最终活动 / Stage Overlay | 141,285 | `18A0DADF1281DCC632732B152996C94E84D1AEDB469382BB56C853BBC6856411` |
| `Source/ThreeBody/ThreeBodyGameModeBox.inl` | 改前基线 | 48,156 | `4360AD8C904D236C8F46AFF3EEFDBACAA27FC823B93575CBB57D0070C563A25A` |
| 同上 | 最终活动 / Stage Overlay | 48,520 | `84AF61C4C0E7766F2AB440DC60A076EEB493D65B1709452076C71A4E6437B4B3` |
| `Source/ThreeBody/ThreeBodyAdventureNext.inl` | 新增（最终活动 / Overlay） | 30,057 | `6029C16C73B5E00A4202AE85273D880EEEAAF669A91016240399B5A49F477299` |
| `Content/Data/threebody-adventure-next.json` | 新增（最终活动 / Overlay） | 26,881 | `DF3C7F96BF2C09C0544FA43D7F9EFFC1C0DE40143CA3D44DFAD350E4EDB826EA` |

`ThreeBodyGameModeBox.inl` 相对基线仅新增 `#include "ThreeBodyAdventureNext.inl"` 与 `FState::Adv` 字段；木箱实现零改动。

### 受保护文件核验

- 构建后与初始 470 项控制快照逐项比对：**468 项未变**，仅上述 2 个既有目标变化；新增控制路径仅 2 个目标文件（另加本文档）。`Script/`（含 `Script/FireRules` 与 `Script/ThreeBodyFireRulesBridge.cs`）哈希均未变。
- 明确未改：`ThreeBodyHUD.cpp`（`9F6C6764…`）、`ThreeBodyHUDLook.inl`（`B04B05A2…`）、`ThreeBodyHUD.h`（`9E696254…`）、`ThreeBodyHeroGuardPass.inl`（`F7CE359A…`）、`ThreeBodyHeroAppearance.cpp`（`759DEE78…`）、`ThreeBodyPlayerController.cpp`（`2C613E07…`）、`Content/Data/threebody-guard-pass01.json`（`E9FFA9CD…`）、`ThreeBodyGuardPass01.inl`、`ThreeBodyWorldDirector.*`、`Config/`、`ThreeBody.uproject`。
- `/Game/Guard` 资产未触碰；无新增插件/模型/贴图/资产。

### Stage/Gameplay/AdventureNext 同步更新的本项文件

- 修改：`Source/ThreeBody/ThreeBodyGameMode.cpp`、`ThreeBodyAdventureNext.inl`、`Content/Data/threebody-adventure-next.json`、`Tools/verify_offline.py`、`Tools/mcp_route_automation.py`、`README.md`、`Docs/VERIFICATION.md`、`install_manifest.json`、`Patches/*.patch`、`Docs/offline_feasibility_report.json`、`Docs/dryrun/*/dryrun_summary.json`。
- 新增本项文件：`Tools/verify_breakpoints.py`、`Docs/breakpoints_report.json`（已列入备份清单的 `stageCreatedFiles`，`--stage` 回退时删除）。

---

## 3. 编译问题与真实离线构建

### 3.1 本轮修复的编译问题（均在本项内）

1. **`bBFireLitSeen` 未声明**：`ThreeBodyGameMode.cpp` 点燃分支引用，但 `FRunState` 缺失；新增值类型 `bool bBFireLitSeen = false;`（随 `FRunState` 每 PIE 重置）。
2. **非法的命名空间别名写法**：Stage 原文 `using AN = ThreeBodyAdventureNext;` 在 C++ 中只能是类型别名；改为全部直接使用全限定 `ThreeBodyAdventureNext::`（移除别名行），并补充 `ThreeBodyAdventureNext::FDialogueLine` 两处限定。
3. **`bBoxDoneSeen` 未加 `Adv->`**：`Interact` 中三处裸字段引用修正为 `Adv->bBoxDoneSeen`。
4. 以上每轮修复都执行“Stage 更新 → 重建 manifest/补丁 → 离线校验 → rollback 旧 overlay → apply 新 overlay → 哈希复核 → UBT 重试”；失败日志保留于 `runs/ubt_1.log`、`ubt_2.log`、`ubt_3.log`。

### 3.2 最终真实离线构建（隔离环境，无 UE 进程）

环境仅进程级设置（遵循 `Stage/CSharp/README.md`）：`DOTNET_ROOT=Stage/CSharp/DotNet`、`PATH` 前置同上、`UE_USE_SYSTEM_DOTNET=1`、`UE5Rules_DefineConstants=UE_5_8_OR_LATER`、`DOTNET_CLI_HOME=Stage/CSharp/.dotnet-home`、`NUGET_PACKAGES=Stage/CSharp/.nuget-packages`、`MSBUILDDISABLENODEREUSE=1`。

- **UBT**：
  ```powershell
  E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -WaitMutex -FromMsBuild -MaxParallelActions=2
  ```
  **exit 0，`Result: Succeeded`，27.26 s**；日志 `runs/ubt_4.log`、`runs/ubt_4_result.json`。
  产物 `Binaries/Win64/UnrealEditor-ThreeBody.dll`：**3,098,112 B**，SHA-256 `5188AB6595D38FA721E9B16A56325B6AE146A1BDC8736BFCB8CE25558FA5ADF4`。
- **UAT 托管绑定**（未传 `-ScriptDir`，避免 UE 5.9 递归扫描 `Stage/CSharp/Vendor` 冲突）：
  ```powershell
  E:\DevTools\UE_5.9\Engine\Build\BatchFiles\RunUAT.bat BuildUserSolution -ScriptsForProject="E:\Projects\ThreeBody\ThreeBody.uproject" -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -OutputPath="E:\Projects\ThreeBody\Binaries\Managed\net10.0" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2
  ```
  **exit 0，`BUILD SUCCESSFUL`，4.57 s**；`ThreeBodyGameplay` 与 `ThreeBody.RuntimeGlue` 发布；日志 `runs/uat_1.log`、`runs/uat_1_result.json`。
  - `Binaries/Managed/net10.0/ThreeBodyGameplay.dll`：22,016 B，`050CE8CFB132885AC6C7E4FEE0CF4A9ECB625CE3BB6EE3667C6E78CC41A36BC7`
  - `Binaries/Managed/net10.0/ThreeBody.RuntimeGlue.dll`：9,728 B，`E3D3C5F000642B0A952E7A04FD84078FB3513456DDA4B9D9119CB9BDFCE81598`
  - `Binaries/Managed/net10.0/UserCode.LoadOrder.json`：91 B，`2372A83A4286321DC8183486589D4D2E0A327EDA420BECD58B6CE18316C92676`，内容 `{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBodyGameplay","ThreeBody.RuntimeGlue"]}`
- **C# 营火规则单测**：`powershell -NoProfile -ExecutionPolicy Bypass -File Stage\CSharp\Build-Rules.ps1` → **`TOTAL=85 PASSED=85 FAILED=0 RESULT=PASS`**，exit 0（日志 `runs/csharp_rules.log`）。
- 构建后再次确认无任何 UE/构建进程残留。

---

## 4. 本项审计与修复要点

### 4.1 持久状态跨 PIE / 悬挂

- 新状态仍全部挂在既有 `ThreeBodyBoxObs::FState::Adv`（按 `FObjectKey(World)` 的 `GStates`，含仅 `TWeakObjectPtr` 弱引用）；`Adv`/配置/检查点仅含值类型、`FString`、`TArray`、`FVector`，无 `UObject`/裸指针/智能指针/反射声明/新增静态容器。
- `StartPlay` 先清理旧 World 状态并重新赋值 `BoxState->Adv = FRunState()`、重读 JSON、重置检查点；另显式复位静态 `GCompanionAvoidCache = FCompanionAvoidCache()`，避免旧 World 地址复用后沿用偏移。
- 离线生命周期模型覆盖“旧 World 失效清理 / 同地址新 World 刷新，不继承旧进度”；`verify_breakpoints.py` 解析并校验字段类型白名单。

### 4.2 键位冲突 / 输入

- `ThreeBodyPlayerController.cpp` 与 Stage 基线逐字节一致，未新增/重绑任何键位；AdventureNext 只复用既有 `E`（交互）、`C`（俯身）、`Space`（跳跃），无新语义词。
- 卫士预览 `G`（进入/退出预览）与 `F`（动作循环）仍由既有 `ThreeBodyGuardPass01.inl` 处理；`threebody-guard-pass01.json` 的 `trigger_key=G`、`action_key=F` 未动。
- 实机验收脚本 `ALLOWED_KEYS` 仍仅含 `W/A/S/D/LeftShift/C/SpaceBar/E/R`，禁止 `G/F/T/V/M/Tab/1–8`。

### 4.3 路线软锁 / 断点

- **F 外围巡道顺序软锁修复**：`bPatrolLowDone` 与 `bPatrolClimbDone` 双向完成；无论先低身穿洞再攀检修台，还是先攀检修台再低身过洞，都能置 `bPendulumPassed` 并放行 G；`GetObjectiveText` 增加“先检修台后低洞”的明确引导。
- **F 直接穿摆**：真实侧别翻转计数保留；**直接撞击清空未完成穿摆进度**（`ResetPendulumCrossingAfterHit`），外层尘浪仍只逼退、不清进度/不计失败；走通后不撤销通行。
- **F 检查点安全**：新增 `IsSafePendulumCheckpointCm`，按真实 13 座巨摆的 `PendulumAmplitude/BobLocalY/BobRadius` 计算扫掠带 + 胶囊半径 + 尘浪缓冲（默认 1.84 m）。闸门中心危险带（-1.46/-1.62 m 空隙）不写入检查点；安全侧/凹室（3.55/2.38 m）可保存；通用安全采样同样排除；二次连续撞击仅允许回到安全检查点或安全凹室。
- **C 过顶提示**统一为热值 >50 延后（与代码/JSON/README 一致）；C 热倒两次开启 ×0.75 辅助；冰沟二次失足延长裂纹窗口 0.9 s；湖区热倒不退安置状态/不丢卷，离湖拦回不改变阶段；G 通报需先走通 F；占卜冷却内连按不跳段；H 复苏需 ≥2 卷并两段交互，庆典需先卸卷，回殿复命需庆典完成；6 条分支模型均闭合到长夜终局。

### 4.4 存档 / 失败重试安全

- 工程内**不存在** `USaveGame`/`SaveGameToSlot`/`LoadGameFromSlot`/`SavePackage` 等磁盘存档 API；当前“存档/检查点”均为 per-PIE 内存状态（`FCheckpoint` 纯值），PIE 重开按设计重置进度。
- `FCheckpoint` 不含皮卷/携带字段；传送/复位只清瞬态动作（Traverse/冰区侧别/摆门侧别），不清已解锁路线、已得皮卷与 A–H 进度；C/冰/湖/摆失败均不丢卷。
- 直接撞击清进度后从安全点重试；F 摆线中心不存检查点；回退脚本对目标哈希做白名单校验，异常并行修改整体拒绝。

### 4.5 C# 火堆交互

- 原 `FireBridge` 调用集合与基线完全一致（`ResetAll/AddWood/TryStrike/Tick/ResetTransient/EvaluateWarmthAtHero` 及 `runtime.strike3_ignites` 等自检锚点全部保留）；`FireBridge.TryStrike` 决策仍先于 `Director->SetFireLit(0, true)`。
- 修复点燃后 `b_fire_lit` 对话在队列/`LineTimer` 占用时被跳过的问题：改为追加队列（`EnqueueGroup(..., false)`），不再丢失“烧脱水者/路旁皮卷只作记认/转身背火”原著对话；`bBFireLitSeen` 防止重复入队。
- C# 纯规则源码、桥接 CS 与 UAT 托管绑定均已复验（85/85 单测 + UAT 成功）。

### 4.6 守卫与原著身份

- 卫士资产配置 `truth.role` 仍为“朝歌王宫洞门卫士（关隘/城门守卫）；G/F 验收键，不进入 A–B 原著主线”；两名守卫 ID/角色仍为 `GuardGateL/GuardGateR`（王宫洞门卫士·左/右）；`EThreeBodyFigure::Guard`（干仓甲士）未被 AdventureNext 占用或改写。守卫/主角/HUD 文件哈希与配置均未变。
- 对白说话人限定为原著角色/旁白（海人、周文王、追随者、纣王、门卫、大臣）；`e_stars` 按说话人拆分为 7 句（海人提问 / 周文王回答），`h_final_2` 拆分为 4 句（大臣→纣王→周文王→纣王），`f_intro` 明确归属周文王；长夜终局保留“三颗飞星/脱水/exit/四十八年/第 137 号文明/重新启动”等原文母题。

---

## 5. 离线验证结果（禁止冒充实机）

| 验证 | 结果 | 说明 |
|---|---|---|
| `python Stage\Gameplay\AdventureNext\Tools\verify_offline.py` | **610/610 PASS**，退出码 0 | 静态/禁止项/基线哈希/BOM/既有 tokens/数据坐标与地形/C 三椭球射线/薄冰与巨摆时序/湖区热预算/4 分支状态机/清单自检；报告 `Stage/Gameplay/AdventureNext/Docs/offline_feasibility_report.json` |
| `python Stage\Gameplay\AdventureNext\Tools\verify_breakpoints.py` | **350/350 PASS**，退出码 0 | 真实地形/湖/巨摆/门洞数据 **102 段通路** + **6 条断点分支**（upper/lower/lower_ice_only/ladder/patrol 两顺序）+ 跨 PIE + 键位 + 检查点/重试 + C# 火堆桥 + 原著/卫士身份；报告 `Stage/Gameplay/AdventureNext/Docs/breakpoints_report.json` |
| 真实数据几何关键值 | 均通过 | C 旧影/新影各 ≥2 射线遮挡且不在岩体碰撞内；负重步行跨薄冰 1.39 s < 1.5 s；巨摆安全窗 2.647/2.671 s ≥2.2 s；湖区干石架高于水位、浅水在安全带、往返/搬卷/回殿各段可行走；G 门洞局部 (1.3 m, 0) 与纣王/出生点分离；F 闸门中心危险带净空 -1.46/-1.62 m、安全凹室净空 2.38–8.55 m |
| 实机路线脚本离线 dry-run | upper / lower / ladder / patrol / retry **全部 exit 0** | `mcp_route_automation.py` 已按 `e_stars` 实际行数（7）发送 E；全部计划路点在真实地形可行走、无禁键；摘要刷新到 `Stage/Gameplay/AdventureNext/Docs/dryrun/<branch>/dryrun_summary.json`，复跑日志保存在证据目录 |
| `python Tools\verify_ue_static.py` | **1033/1033 PASS**，失败 0（基线预检 1034/0） | 仅静态扫描，不等同 UE 运行时 |
| 控制文件哈希/禁止项 | 通过 | 构建后 468 项控制文件未变；无 git commit/clean；无系统/引擎修改；无 UE 进程（构建前后均查） |

说明：`verify_offline.py` / `verify_breakpoints.py` / dry-run 均不连接 UE、不启动任何进程；dry-run 通过不代表实机真实按键已走通。

---

## 6. 仍需人工在允许的实机环境验证（未执行）

按要求本轮**没有启动/重开 UE 编辑器或游戏，也没有 Live Coding / PIE / 官方 MCP 调用**，因此以下项目均**未验证**，不得视为通过：

1. 之后在允许窗口内用常驻编辑器加载工程并新建 Selected Viewport PIE；确认启动日志出现 `[AdventureNext] 玩法数据已加载：…（对话组 65，浸泡日 8，巨摆闸 2，冰区 2）` 与 `[FireBridge] UnrealSharp C# 营火规则已接管`（若出现回退日志则需另查）。
2. 既有 `-ThreeBodyFireSelfTest` / `-ThreeBodySmokeTest` 运行时回归（本轮只跑了离线的 C# 规则单测、UAT 构建和 UBT 编译，未运行引擎入口）。
3. 运行实机验收脚本（需先手动启动全新 PIE；脚本会拒绝非 A 出生状态）：
   ```powershell
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch upper --screenshots
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch lower --screenshots
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch ladder
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite route --branch patrol
   python Stage\Gameplay\AdventureNext\Tools\mcp_route_automation.py --suite retry
   ```
   实机重点：实际跑图碰撞（帐篷/箱子/仓库墙/守卫/石阶）、真实按键时长与安全窗、F 巡道两种顺序手测、凹室/摆线检查点复活安全、C 两次热倒、薄冰 1.5 s 崩裂、湖区边界拦回、G 原路退出、H 搬满 10 捆/复苏/庆典/回殿、镜头/HUD/字幕实际读感。
4. 实机画面与性能：`G/F` 卫士预览、木箱近景、HUD 排版（HUDNext 既有）在 AdventureNext 新目标/字幕下的实际显示；4 GB 显存与帧时间。
5. 持久化边界：本轮确认工程没有磁盘存档系统；若产品需要跨 PIE/跨会话存档，需另立独立项设计实现，本轮未添加。

---

## 7. 证据索引（保留）

| 证据 | 路径 |
|---|---|
| 证据根目录 | `Saved/AdventureNextIntegration/20261222_055627/` |
| 预检/备份/哈希清单 | `preflight_backup.json`、`backup_manifest.json`、`control_before.json`、`backup/files/`、`backup/stage_original/` |
| 回退脚本与演练 | `restore_backup.py`、`rehearse_backup_rollback.py`、`rehearsal_result.json` |
| 安装日志（含多次修复循环） | `install_apply.log`、`install_rollback_before_fix1.log`、`install_apply_fix1.log`、`install_rollback_before_fix2.log`、`install_apply_fix2.log`、`install_rollback_before_fix3.log`、`install_apply_fix3.log` |
| UBT 失败/成功日志与结果 | `runs/ubt_1.log`、`ubt_2.log`、`ubt_3.log`、`ubt_4.log`、`ubt_4_result.json` |
| UAT 托管构建日志/结果 | `runs/uat_1.log`、`uat_1_result.json` |
| C# 规则单测日志 | `runs/csharp_rules.log` |
| 构建产物与最终哈希 | `artifacts_after_build.json`、`final_file_hashes.json`、`active_after_apply.json` |
| 最终离线校验日志 | `final_offline.log`、`final_breakpoints.log`、`final_static.log`、`final_dryrun_*.log` |
| Stage 离线报告/路线摘要 | `Stage/Gameplay/AdventureNext/Docs/offline_feasibility_report.json`、`Stage/Gameplay/AdventureNext/Docs/breakpoints_report.json`、`Stage/Gameplay/AdventureNext/Docs/dryrun/*/dryrun_summary.json` |
| 最终回退命令 | `python Saved\AdventureNextIntegration\20261222_055627\restore_backup.py`（加 `--stage` 同时还原 Stage/Gameplay/AdventureNext 原始交付树；安装器备份仍保留于 `Stage/Gameplay/AdventureNext/.install-backups/`） |
