# ThreeBody 常驻编辑器验收工具（ResidentReview）

面向**同一个常驻 UE 5.9 编辑器**（当前 PID **27876**，项目 `ThreeBody`）的低开销热更新 + 内嵌 PIE 验收流程。
所有脚本**只通过本机已启用的官方编辑器 MCP（`http://127.0.0.1:8000/mcp`）** 操作当前编辑器，**仅手动逐个调用**，不自动串联、不开独立窗口、不启动独立 `-game` 进程、不杀进程、不重启/关闭编辑器、不改 `Source/`、`Config/` 或 `.uproject`。

> 本轮（只读检查轮）只做只读连通检查、脚本与说明，**没有**触发 Live Coding 编译、没有启停 PIE、没有写 `Saved/` 产物、没有打开任何窗口。

---

## 1. 本轮只读连通性检查结论

检查入口与边界：

- 官方接口：UE 5.9 `ModelContextProtocol` 插件本机 Streamable HTTP 端点 `http://127.0.0.1:8000/mcp`（仅 `127.0.0.1`）。
- 客户端：`resident_mcp.py`，只做 `initialize` / `tools/call`，强制校验服务端返回的 `processId` 与 `projectDirectory`；不读取凭据、不访问任何私有历史。
- 参考记录：`Tools/EditorPIE.py`、`Saved/Logs/EditorPIE.log`、`Saved/Logs/ThreeBody.log`（仅本项目本机记录）。

本轮实测只读结果：

| 项目 | 结果 |
|---|---|
| 常驻编辑器进程 | `UnrealEditor` PID **27876**（`E:\DevTools\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe`） |
| 官方 MCP 握手 | 成功，`serverInfo.name = unreal-mcp`，版本 `5.9.0-61469031` |
| MCP 自报实例 | PID **27876**、项目 `E:/Projects/ThreeBody/`、引擎 `5.9.0-61469031` |
| 当前 PIE 状态 | `pieRunning = false`（`EditorAppToolset.IsPIERunning` 只读查询） |
| 当前世界 | Editor 世界 `/Engine/Maps/Entry`（capturable） |
| Live Coding 就绪 | `IsLiveCodingReady = true`（只读查询，**未调用** `CompileLiveCoding`） |
| 上轮 PIE 记录 | `EditorPIE.log` 显示 5.9.0 内嵌 PIE 启动并截图成功；`ThreeBody.log` 末尾显示上轮 PIE 已正常结束 |

已确认的官方工具集与用途：

- `EditorToolset.EditorAppToolset`：`IsPIERunning` / `StopPIE` / `StartPIE`
- `LiveCodingToolset.LiveCodingToolset`：`IsLiveCodingReady` / `EnableLiveCoding` / `CompileLiveCoding`
- `SceneCaptureToolset.SceneCaptureToolset`：`ListWorlds` / `CaptureGameViewport`（PIE 视口含 HUD 的 PNG）
- `PerfToolset.StatsToolset`：`GetFrameTimings`（帧耗时 / 线程 / GPU）
- `editor_toolset.toolsets.python_scripting.PythonScriptingTools`：`execute_python`（PIE 内通过 `unreal` API 定位角色与镜头）

---

## 2. 文件清单

| 文件 | 作用 | 是否改编辑器状态 |
|---|---|---|
| `resident_mcp.py` | 官方本机 MCP 客户端库（仅 Python 标准库）；也可 `python resident_mcp.py` 当只读状态探针 | 只读 |
| `status.py` | 只读查询 PID、项目、PIE、世界列表 | 只读 |
| `stop_pie.py` | **手动步骤 1**：结束当前嵌入 PIE，不关闭编辑器 | 仅在 PIE 活跃时调用官方 `StopPIE` |
| `livecoding_compile.py` | **手动步骤 2**：Live Coding 编译，收集工具返回与新日志 | 调用官方 `CompileLiveCoding` |
| `start_pie.py` | **手动步骤 3**：同一编辑器重进嵌入 Selected Viewport PIE | 调用官方 `StartPIE`（`PlayMode_InViewPort`） |
| `capture_acceptance.py` | **手动步骤 4**：三张正常游戏 HUD 截图 + 帧耗时采集 | 在已运行 PIE 内定位角色/镜头、截图、采样 |

运行产物统一写到 `Saved/ResidentReview/`（仅运行脚本时产生；不会写 `Source/`、`Config/` 或 `Tools/` 其他位置）。

---

## 3. 手动验收流程（在 `E:\Projects\ThreeBody` 目录下逐条执行）

每个脚本都是独立的一步，**不要自动串联或后台启动**；上一步确认成功后再执行下一步。

### 0) 只读确认编辑器和 PIE 状态（随时可跑）

```powershell
python Tools\ResidentReview\status.py
```

预期：`editor_pid=27876`、`project=E:/Projects/ThreeBody/`，并显示 `pie_running` 与世界列表。若 PID 不匹配，脚本会拒绝连接，不会误操作其他编辑器。

### 1) 结束当前嵌入 PIE（不关闭编辑器）

```powershell
python Tools\ResidentReview\stop_pie.py
```

- 无活动 PIE：只打印提示并退出 0，不调用 `StopPIE`。
- 有活动 PIE：调用官方 `EditorAppToolset.StopPIE`，等待 `IsPIERunning=false` 且 PIE 世界消失；之后再次通过 MCP 确认 PID 27876 仍在响应，证明编辑器未被关闭。
- 报告：`Saved/ResidentReview/pie/stop_<时间>.json`。
- 不杀进程、不关闭编辑器、不改配置。

### 2) Live Coding 编译并查日志

```powershell
python Tools\ResidentReview\livecoding_compile.py
```

- 默认在 PIE 活跃时**拒绝编译**（退出码 2），先执行步骤 1。
- 先只读轮询 `IsLiveCodingReady`（默认最多 10 秒）；若尚未就绪且希望脚本请求官方启动 Broker/Agent，可显式加 `--enable`（当前只读检查时已为 `true`）。
- 调用官方 `LiveCodingToolset.CompileLiveCoding`，保存工具返回的编译状态 / `LogLiveCoding` 输出 / UBT 诊断，并读取本次调用后新增的 `Saved/Logs/ThreeBody.log` 中与 Live Coding/编译/错误相关的行。
- 报告：`Saved/ResidentReview/hot_reload/compile_<时间>.json`。
- 退出码：`0` 调用完成且未发现失败标记；`2` PIE 活跃被拒；`3` Live Coding 未就绪；`4` 结果/日志中出现失败标记（请先检查报告再继续）；`1` 调用异常。
- 不重启编辑器、不杀进程，不修改 `Source/`。

### 3) 重进嵌入 Selected Viewport PIE

```powershell
python Tools\ResidentReview\start_pie.py
```

- 若已有 PIE 活跃则**拒绝**（退出码 2），不打断当前 PIE。
- 使用官方 `EditorAppToolset.StartPIE`，内存参数显式指定：
  - `playMode = "PlayMode_InViewPort"`（Selected Viewport 内嵌 PIE，不是浮动/新进程窗口）
  - `bSimulate = false`
  - `warmupSeconds = 2.0`（默认，仅本次请求内存参数，不写 Config）
- 启动后轮询 `IsPIERunning` + `ListWorlds`，确认出现可截图的 PIE 世界后成功退出。
- 报告：`Saved/ResidentReview/pie/start_<时间>.json`。

### 4) 三张正常游戏 HUD 截图 + 帧耗时

```powershell
python Tools\ResidentReview\capture_acceptance.py
```

运行前提：步骤 3 刚启动的**全新正常 PIE**（地图未打开、HUD 未被 `H` 隐藏；正常游戏默认 HUD 可见）。脚本不会启停 PIE。

脚本在**同一次 PIE** 内依次定位并采集三个点位（坐标由源码/导出数据核对，落点均在可通行平地）：

| 序号 | 场景 | 位置/朝向（UE 世界，X 东 Y 南 Z 上，cm） | 截图文件 |
|---|---|---|---|
| 1 | A 灰白曙光 · 第三人称 | 出生点 `(-70400, 20400)`，朝向 `yaw -23.63° / pitch -10°`（沿主线金线） | `screenshots/01_A_third_person.png` |
| 2 | 周文王 / 五层木箱附近 | 周文王 `(-69200,19500)` 西南侧 4.8m 处 `(-69584, 19788)`，正对周文王 `yaw -36.87° / pitch -8°`（在 6.5m 交互范围内） | `screenshots/02_wenwang_crates.png` |
| 3 | B 枯树火场 | B 营火 `(-50300,8600)` 西北侧 5.0m 处 `(-50700, 8300)`，看向营火与南侧枯树群 `yaw 36.87° / pitch -8°` | `screenshots/03_B_fire_scene.png` |

实现方式（全部官方接口）：

- 定位：`PythonScriptingTools.execute_python` 在当前 PIE 世界内用 `unreal` API 向下 `line_trace_single` 取地面高度，把主角放到地面并把 `PlayerController` 控制朝向设为目标角度（保持普通第三人称 SpringArm 镜头，无 HUD 改动）。
- 截图：`SceneCaptureToolset.CaptureGameViewport`（明确包含 PIE 视口与 HUD 的 PNG；默认最长边 `1280`，可用 `--resolution` 调整）。
- 帧耗时：每个点位稳定后，用 `PerfToolset.StatsToolset.GetFrameTimings` 采样（默认 24 次、间隔 0.05s，可用 `--samples` / `--interval` 调整），记录 `frameMs`、`gameThreadMs`、`renderThreadMs`、`rhiThreadMs`、`gpuMs`，汇总 mean/min/max/p50/p95 与由平均帧时折算的 FPS。
- 输出目录：`Saved/ResidentReview/acceptance_<时间戳>/`
  - `screenshots/01_A_third_person.png`
  - `screenshots/02_wenwang_crates.png`
  - `screenshots/03_B_fire_scene.png`
  - `frame_times.csv`（每个点位的原始帧耗时样本）
  - `summary.json`（各项定位回读、稳定后状态、帧耗时统计、截图尺寸/字节数/SHA-256、截图工具元数据、编辑器 PID/世界信息）

低开销默认值：`--resolution 1280 --samples 24 --interval 0.05`；采样发生在截图之前，避免把截图本身的开销算进正常帧耗时。

---

## 4. 常见失败处理（均只需手动处理，不自动重启/杀进程）

| 现象 | 处理 |
|---|---|
| `status.py` 连接失败 / PID 不匹配 | 说明编辑器 MCP 或常驻实例已变化；**不要**杀进程或自动重启，先人工确认编辑器状态。 |
| `stop_pie.py` 提示 PIE 仍活跃 | 等待数秒后重新运行；仍失败则人工查看编辑器当前模态/编译状态，脚本不会强杀。 |
| `livecoding_compile.py` 退出码 2 | 先执行 `stop_pie.py`，等 PIE 结束后再编译。 |
| `livecoding_compile.py` 退出码 3 | 确认编辑器 Live Coding 已启用；可显式重跑 `python Tools\ResidentReview\livecoding_compile.py --enable`。 |
| `livecoding_compile.py` 退出码 4 | 查看 `Saved/ResidentReview/hot_reload/compile_<时间>.json` 中的 `toolResultText` / `newLogLines`，修复 C++ 后重新手动编译。 |
| `start_pie.py` 提示已有 PIE | 先运行 `stop_pie.py`；不要自动重启编辑器。 |
| `capture_acceptance.py` 退出码 2 | 当前没有活跃 PIE：先执行步骤 3 `start_pie.py`。 |
| 截图里出现地图/隐藏 HUD | 用 `stop_pie.py` → `start_pie.py` 手动重开全新 PIE（不要按 `M`/`H`），再重跑 `capture_acceptance.py`。 |

---

## 5. 安全边界（与 `AGENTS.md` 一致）

- 仅操作本机已启用的官方编辑器接口与**同一个常驻编辑器 PID 27876**。
- 不创建独立游戏窗口/进程，不调用 `-AllowStandalone`，不执行 `SmokeTest` / `LowSpec` / 构建脚本。
- 不结束、不重启 `UnrealEditor`；`stop_pie.py` 只结束 PIE 会话，并通过后续 MCP 响应确认编辑器仍存活。
- 不写 `Source/`、`Config/`、`.uproject`、`Tools/OpenEditor.ps1`。
- 不读取凭据或私有历史；仅使用项目内记录与本机官方本地 MCP 接口。
- 所有步骤均手动逐条执行，无自动启动、无自动串联。
