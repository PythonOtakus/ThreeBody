# HUDNext 单项离线接入结果（ThreeBody / UE 5.9 / 2026-12-22）

> 结论：**已接入并通过真实离线构建与离线布局验证；本项保留未回退。**
> 仅在 HUD 两个实现文件应用更改：`Source/ThreeBody/ThreeBodyHUD.cpp`、`Source/ThreeBody/ThreeBodyHUDLook.inl`，并新增本记录 `docs/UE5/HUD_NEXT_RESULT.md`。`ThreeBodyHUD.h`、主角姿态修复、玩法、Config、Content、Stage 原交付物均未改动。
> 全程未启动任何 UE 编辑器/独立游戏/UBT 以外的引擎程序，未执行 Live Coding、PIE、截图或联网操作；未执行 git 提交/清理，未修改系统或引擎文件。

---

## 1. 预检、精确备份与隔离小样本回退演练

| 项目 | 结果 | 证据 |
|---|---|---|
| 编辑器/游戏/UBT 进程预检 | 无任何 `UnrealEditor` / `UnrealEditor-Cmd` / `ThreeBody` / `UnrealBuildTool` 进程 | `Saved/HUDNextIntegration/20261222_053327/backup_manifest.json` → `preflight` |
| 本项精确备份 | 3 个 HUD 文件逐字节备份（两个目标 + 只读头文件），哈希复核一致 | `Saved/HUDNextIntegration/20261222_053327/backup/files/` |
| 官方安装器备份 | 基线两文件备份 | `Stage/Interface/HUDNext/Backups/20261222-053508/` |
| 回退清单/命令 | 仅恢复两个 HUD 目标；`.h` 永不覆盖；目标当前哈希非 Overlay/最终记录值时拒绝覆盖 | `Saved/HUDNextIntegration/20261222_053327/restore_backup.py`（回退命令：`python Saved/HUDNextIntegration/20261222_053327/restore_backup.py`） |
| 隔离小样本演练（应用前） | ① 官方安装器干跑→apply→revert；② 本项备份→模拟安装→精确回退；③ 目标被额外修改时拒绝覆盖。全部逐字节恢复、无关哨兵文件未变 | `Saved/HUDNextIntegration/20261222_053327/rehearsal_result.json`（`ok=true`） |
| 最终哈希更新后再次演练 | 使用记录最终活动哈希的清单重跑隔离演练，`ok=true` | 同上；初始演练留档 `rehearsal_result_before_final_hashes.json` |
| Stage/Interface/HUDNext 交付物校验（应用前） | 离线总校验 **PASS=1497 FAIL=0 WARN=0 SKIP=0**，含 5 张离线布局预览 | `Saved/HUDNextIntegration/20261222_053327/stage_check_before_apply.json` |
| 静态基线（应用前/后） | `python Tools\verify_ue_static.py`：**1034/1034 PASS** | 命令输出 / 本记录 |

---

## 2. 文件改动与精确哈希

| 文件 | 阶段 | 字节 | SHA-256 |
|---|---|---:|---|
| `Source/ThreeBody/ThreeBodyHUD.cpp` | Stage 基线 | 55,037 | `20bb174c42886d16a368b8637c54e52c60d989968495deed6797e4563abce1cc` |
| 同上 | Stage/Interface/HUDNext Overlay | 56,722 | `c66fb794393cb70c5921850531efa06505d940a6f5504b089787a52ada360605` |
| 同上 | **最终活动文件** | 57,345 | `9f6c67648d76ec774a3849b64284646ea9c129c9af095ec2affef8e0b4f50e32` |
| `Source/ThreeBody/ThreeBodyHUDLook.inl` | Stage 基线 | 85,707 | `9c495d9c92d866dad2f6ddb3c10b0f12bcb67f9087eaaa9346fc2c182efa6b23` |
| 同上 | Stage/Interface/HUDNext Overlay | 118,501 | `6a82f098ae1aabe91511be6843b9563108b2b29d42019b87fa7c611b0874e9cb` |
| 同上 | **最终活动文件** | 119,273 | `b04b05a2cdde8ac77c04883568844ba792ed758674f530a17b4bdfd46ee8ff15` |
| `Source/ThreeBody/ThreeBodyHUD.h` | 未改（=Stage 基线） | 2,415 | `9e6962540a5e0221e1cd849b01ae2c4f50bc63cd90d2da907dfaa5aa9b191f70` |
| `Source/ThreeBody/ThreeBodyHeroGuardPass.inl` | 未改（保持主角姿态修复） | 80,875 | `f7ce359aee835f0469956bd6eab614785289e7d973886aad1f7fa9f8bf60a237` |
| `Source/ThreeBody/ThreeBodyHeroAppearance.cpp` | 未改（保持主角修复） | 3,868 | `759dee788152f5f6ac97db2b10ff1cc43c7c2e794a266f1dc74c0903d8d8d122` |
| `Source/ThreeBody/ThreeBody.Build.cs` | 未改 | 672 | `729d65d74d4b6e9ef86f6f0437c844edee3f57200896c2156656cf7ec727e3a1` |
| `ThreeBody.uproject` | 未改 | 554 | `1d31c85e9a558778b1e1d6daa9c82ef0d78d6458044615faa12fe469b8d97550` |

### 2.1 从 Stage/Interface/HUDNext Overlay 应用后的 HUD-only 精修

Stage/Interface/HUDNext 的 Overlay 已原样应用到当前工程并首次离线编译通过；随后对照实机截图中角色占屏位置与离线预览，发现危机提示和观星字幕存在“压角色”风险，**只在这两个活动 HUD 实现文件内**做了以下离线修正（Stage/Interface/HUDNext 交付物保持只读，未回写）：

1. **失温求援 / 巨摆节律改到左栏安全列**
   - `DrawRescue`、`DrawPendulum` 改为显式接收左栏 `X/W`（`HudLeftColumnW`），宽度与左上揭示卡/火塘面板同宽对齐；
   - `DrawChronicle` 返回顶边，`DrawNormalHud` 将求援卡置于生命面板上方（求援时行记按原逻辑淡出），巨摆卡叠在求援卡/行记上方；
   - 巨摆标题按可用宽度 `FitScaleBold` 自适应，避免窄列下溢出。
2. **观星时字幕不再叠高到角色区**
   - `DrawWayfinder` 返回底边，`DrawToast` 增加 `bTopAnchor`（默认 false，不改变普通底部字幕行为与交叉淡入淡出）；
   - 观测中（`ObserveAlpha > 0.01`）字幕锚定在行路针下方 18U，宽度限制在左上列右缘与右上目标卡左缘之间的安全带内。
3. **保持不变**：头文件、反射/静态存储、资源加载、既有键位/舆图命中、玩法写入调用、字体/图集、所有其他文件均未动；无新增资产/依赖/全局状态。

---

## 3. 真实离线构建与 UAT 托管绑定验证

所有构建均使用已配置的 `Stage/CSharp` 隔离 .NET SDK（SDK 10.0.405 / 运行时 10.0.16），仅设置进程级环境变量，未启动 UE、未修改系统环境：

`DOTNET_ROOT=Stage/CSharp/DotNet`、`PATH` 前置同上、`UE_USE_SYSTEM_DOTNET=1`、`UE5Rules_DefineConstants=UE_5_8_OR_LATER`、`DOTNET_CLI_HOME=Stage/CSharp/.dotnet-home`、`NUGET_PACKAGES=Stage/CSharp/.nuget-packages`、`MSBUILDDISABLENODEREUSE=1`。

### 3.1 UBT（真实离线编译）

命令（与要求一致，`-MaxParallelActions=2`）：

```powershell
E:\DevTools\UE_5.9\Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -WaitMutex -FromMsBuild -MaxParallelActions=2
```

- 首次 Overlay 应用后：exit `0`，`Result: Succeeded`，编译 `ThreeBodyHUD.cpp`、链接 `UnrealEditor-ThreeBody.dll`。
- 布局精修后最终构建：exit `0`，耗时 `24.38 s`，`Result: Succeeded`；日志中仅 1 条既有 `Fab` 插件依赖提示，无 HUD 编译错误/警告。
- 最终产物：`Binaries/Win64/UnrealEditor-ThreeBody.dll`，**3,010,048 B**，SHA-256 `4d5957b2d2b6b2cbb97e207dca7b850bd0b7039d6b85f9e9456ec4e682f57204`。
- 证据：`Saved/HUDNextIntegration/20261222_053327/runs/final/ubt_build.log`、`ubt_build_result.json`（首次日志存于 `runs/before_layout_fix/`）。

### 3.2 UAT 托管绑定 / C# 用户程序集

命令（未传 `-ScriptDir`，避免 UE 5.9 UAT 递归扫描冲突）：

```powershell
E:\DevTools\UE_5.9\Engine\Build\BatchFiles\RunUAT.bat BuildUserSolution -ScriptsForProject="E:\Projects\ThreeBody\ThreeBody.uproject" -Project="E:\Projects\ThreeBody\ThreeBody.uproject" -OutputPath="E:\Projects\ThreeBody\Binaries\Managed\net10.0" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2
```

- 结果：exit `0`，`BUILD SUCCESSFUL`，耗时 `4.64 s`；`ThreeBody.RuntimeGlue`、`ThreeBodyGameplay` 发布成功并生成 `UserCode.LoadOrder.json`。
- 产物：
  - `Binaries/Managed/net10.0/ThreeBodyGameplay.dll`：22,016 B，`050ce8cfb132885ac6c7e4fee0cf4a9ecb625ce3bb6ee3667c6e78cc41a36bc7`
  - `Binaries/Managed/net10.0/ThreeBody.RuntimeGlue.dll`：9,728 B，`e3d3c5f000642b0a952e7a04fd84078fb3513456dda4b9d9119cb9bdfce81598`
  - `Binaries/Managed/net10.0/UserCode.LoadOrder.json`：91 B，`2372a83a4286321dc8183486589d4d2e0a327eda420becd58b6ce18316c92676`，内容 `{"Priority":0,"Collectible":true,"LoadOrder":["ThreeBodyGameplay","ThreeBody.RuntimeGlue"]}`
- 证据：`Saved/HUDNextIntegration/20261222_053327/runs/final/uat_build.log`、`uat_build_result.json`。

### 3.3 一致性核验

- `check_state.py` 逐项比对：`Source/` 除两个 HUD 目标外全部逐字节未变（含 `ThreeBodyHUD.h`、Hero 修复文件）；`Config/`、`Content/Data/`、`Content/Guard/`、`docs/UE5/` 既有文件、`Stage/Interface/HUDNext` 原 18 个交付文件均未变；`Script/` 仅允许的 RuntimeGlue/UAT 生成范围变动。结果见 `state_check_*.json`。
- `python Tools\verify_ue_static.py`：**1034/1034 PASS**。
- 编译/构建后再次确认无 `UnrealEditor` / `UnrealEditor-Cmd` / `ThreeBody` / `UnrealBuildTool` 残留进程。

---

## 4. 布局验证（离线模型，不代表实机渲染）

1. **Stage/Interface/HUDNext 原始交付校验**（应用前）：1497/1497 PASS，含 7 分辨率 × 12 类状态、全部提示/目标/字幕/行记/火塘状态/地标揭示卡，以及 5 张离线示意图。
2. **本次精修的活动布局镜像校验**（`Saved/HUDNextIntegration/20261222_053327/layout_verify/`）：
   - 7 种分辨率：1024×576、1280×720、1280×772、1366×768、1600×900、1920×1080、2560×1080；
   - 14 类状态：探索、火场揭示+火塘、火塘已燃、仅巨摆、仅求援、求援+巨摆、求援+巨摆+揭示+火塘、仅观星、观星+字幕、字幕交叉过渡、观星+字幕+求援+巨摆、地标揭示、结局、飞行+求援；
   - 共 **98 次布局运行**：矩形重叠/越界/溢字 **0**；中央角色保守安全区（`x=Cx±0.13·SW`，`y=0.34·SH…0.835·SH`）遮挡 **0**；侧栏求援/巨摆案例 63 个、顶部字幕案例 21 个均通过；
   - 生成 5 张更新后的离线示意图（`layout_verify/active_preview/`），已人工查看：720p/576p/1080p 下失温求援+巨摆卡位于左栏（与生命/行记/火塘列对齐），观星字幕位于日晷/行路针下方，人物主体与脚部均不被遮挡，文字清晰可读；
   - 报告：`Saved/HUDNextIntegration/20261222_053327/layout_verify/active_layout_report.json`（`ok=true`）。

> 说明：离线模型仅使用字体度量与几何公式验证版式；真实 UE 字距、边缘羽化、屏幕观感与性能仍需后续实机确认。

---

## 5. 未执行项（待后续人工实机验收）

按约束本项**未执行**以下内容，均不得视为已通过：

- 启动/重开 UE 编辑器、Live Coding、Selected Viewport PIE、独立游戏；
- 实机截图、木箱/火塘/对话/巡道/巨摆/观星/失温求援等操作与动画验收；
- 真实帧时间、显存、字体实际渲染效果与遮挡回归（含 4GB 显存环境）；
- 舆图节点悬停/点击命中、`M/Tab/Esc/H/1–8` 等交互回归（本次未改舆图几何、键位与玩法，仅由既有静态校验覆盖）。

---

## 6. 证据索引

| 证据 | 路径 / 哈希 |
|---|---|
| 本项备份清单（基线/最终哈希、控制项、回退命令） | `Saved/HUDNextIntegration/20261222_053327/backup_manifest.json`（SHA-256 `94ee23df0d90a684e1cf5ecedf0bf921499aed78b77536faffbed421da4105a2`） |
| 精确备份文件 | `Saved/HUDNextIntegration/20261222_053327/backup/files/Source/ThreeBody/ThreeBodyHUD.{cpp,h}`、`ThreeBodyHUDLook.inl` |
| 精确回退脚本 | `Saved/HUDNextIntegration/20261222_053327/restore_backup.py` |
| 隔离回退演练 | `Saved/HUDNextIntegration/20261222_053327/rehearsal_result.json`（`ok=true`） |
| 最终活动哈希清单 | `Saved/HUDNextIntegration/20261222_053327/expected_active.json` |
| 应用前 Stage 总校验报告 | `Saved/HUDNextIntegration/20261222_053327/stage_check_before_apply.json`（1497 PASS） |
| 活动布局镜像报告/预览 | `Saved/HUDNextIntegration/20261222_053327/layout_verify/active_layout_report.json`、`active_preview/` |
| 最终 UBT / UAT 日志 | `Saved/HUDNextIntegration/20261222_053327/runs/final/ubt_build.log`、`uat_build.log` 及 `*_result.json` |
| 官方安装器备份 | `Stage/Interface/HUDNext/Backups/20261222-053508/` |
| 静态/状态核验 | `Saved/HUDNextIntegration/20261222_053327/state_check_*.json`、`Tools\verify_ue_static.py`（1034 PASS） |

**回退方式（如需）**：`python Saved/HUDNextIntegration/20261222_053327/restore_backup.py`。脚本只恢复两个 HUD 目标，先校验备份哈希与当前目标是否等于 Overlay 或最终记录哈希；若目标被并行会话额外修改会拒绝覆盖；不触碰头文件、Hero 修复、Stage 交付物、玩法或其他任何文件。
