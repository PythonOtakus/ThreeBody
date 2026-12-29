# ThreeBody 实机进程冒烟测试

`Tools/SmokeTest.ps1` 是面向已安装 UE5.9 且已编译游戏模块后的可重复、有限时真实进程测试入口。它**不编译、不安装、不联网、不操作 Epic**，只启动本次测试自己创建的 `UnrealEditor.exe -game` 进程并验证证据。

## 前置条件

1. 本机已安装 UE5.9（默认探测 `C:\Users\Anantian\Epic Games\UE_5.9`、`E:\DevTools\UE_5.9`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9`，或通过 `-EngineRoot` 指定）。
2. 已由用户自行通过 `Tools\LowSpec.ps1 -Mode Build` 或 UBT 生成 `Binaries\Win64\UnrealEditor-ThreeBody.dll`。缺少模块二进制时脚本直接 `NOT READY`（退出码 2），不会启动编辑器去触发重编译提示。

## 快速使用

```powershell
# 仅检查路径和计划命令：不建目录、不启动任何进程
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\SmokeTest.ps1 -DryRun

# 真实窗口冒烟：默认最多 180 秒，靠进程内探针通过后自行退出，超时只清理本次启动的 PID
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\SmokeTest.ps1 -TimeoutSeconds 180

# 显式指定引擎目录与更严格超时
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\SmokeTest.ps1 -EngineRoot "C:\Users\Anantian\Epic Games\UE_5.9" -TimeoutSeconds 120
```

## 默认低负载窗口参数

- `-game -windowed -ResX=1024 -ResY=576 -NoSplash`，`r.ScreenPercentage 50`（约 512×288 内部 3D 分辨率）。
- 关闭 Lumen GI / Lumen 反射及其 `Allow` 项、关闭虚拟阴影。
- `r.Streaming.PoolSize 768`，`t.MaxFPS 30`，与 `Tools/LowSpec.ps1` 的低负载方向一致。
- 仅通过本次命令行参数和子进程 `-AbsLog=<本次证据目录>\game.log` 生效，不写 ini / 注册表 / 全局环境变量。

## 进程内探针（`-ThreeBodySmokeTest`）

`AThreeBodyGameMode` 仅在命令行含 `-ThreeBodySmokeTest` 时进入探针状态机；正常游戏不启用、不改变玩法。探针在日志中输出可独立校验的 `[ThreeBodySmoke]` 标记：

| 检查 | 证据标记（节选） |
| --- | --- |
| 真渲染非 NullRHI | `RHI_NAME=D3D12 REAL_RHI=1 CAN_RENDER=1`（拒绝空 RHI、`FApp::CanEverRender()==false` 或名称含 `Null`） |
| 真实游戏视口 | `VIEWPORT=1024x576 VIEWPORT_OK=1` |
| 关卡已加载 | `LEVEL=Entry ... LEVEL_LOADED=1`（`HasBegunPlay()`、本 GameMode 生效） |
| 玩家出生且世界搭建成功 | `PLAYER_CLASS=ThreeBodyCharacter PLAYER_SPAWNED=1 DIRECTOR_BUILT=1` |
| 玩家真实位移 | 通过 `MoveForwardAxis(1.0f)` 驱动角色移动 1 秒，要求 `MOVE_DELTA_CM >= 50` 并记录 `MOVE_CHECK=PASS` |
| 实际游戏 PNG 截图 | 隐藏 HUD 后通过 `FScreenshotRequest::RequestScreenshot` 保存 3D 画面，轮询文件落盘并输出 `SHOT_SAVED=... SIZE=...` |
| 总结果 | 全部通过后输出 `RESULT=PASS`，0.6 秒后调用 `FPlatformMisc::RequestExitWithStatus(false, 0, ...)` 自行退出 |

探针总耗时约数秒（不含引擎冷启动/首次着色器编译）；脚本另有 30–600 秒墙钟硬超时。

## 脚本独立校验与证据

`SmokeTest.ps1` 不只相信进程退出码，还会重新读取日志与 PNG：

- 日志：`RESULT=PASS`、真实 RHI、视口尺寸、关卡加载、玩家出生/世界搭建、位移值、截图落盘标记；同时拒绝 `RESULT=FAIL`、`Fatal error:`、`Unhandled Exception`、`Assertion failed:`、`LogThreeBody: Error:`。
- 截图：文件存在且 ≥ 8192 字节、PNG 文件头有效、可被 `System.Drawing` 解码、尺寸 ≥ 640×360，并按 32×24 网格采样确认真实画面非纯色/非黑屏（颜色数、亮像素、平均亮度）。
- 每次运行在 `Saved\SmokeTests\smoke-<yyyyMMdd-HHmmss>-<8位随机>\` 下生成：
  - `game.log`：完整 UE 日志；
  - `chaoge-smoke.png`：真实游戏截图；
  - `summary.json`：脚本校验明细摘要。

## 进程安全

- 脚本只通过自己 `Process.Start()` 返回的 `$proc` 对象跟踪 PID；超时/失败时先 `CloseMainWindow()`，再仅对本次拥有的 PID 调用 `$proc.Kill()`。
- 脚本**不按进程名杀进程**，不调用 `Stop-Process` / `taskkill /IM` 等；启动前仅只读列出已有 `UnrealEditor` / `ThreeBody` PID 作为提示，绝不向它们发送信号。
- 每次运行使用独立证据目录和独立 `-AbsLog`，不覆盖已有日志/截图；`-DryRun` 不创建目录也不启动进程。
- 不传 `-NullRHI`，探针和脚本双重要求真实渲染 RHI。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 日志与截图证据全部通过 |
| `1` | 脚本参数/启动/内部错误 |
| `2` | 未就绪：缺少引擎、工程或已编译游戏模块（DryRun 与真实运行一致） |
| `3` | 进程已结束但证据校验失败（缺少标记、非零退出、截图无效、日志致命错误等） |
| `4` | 超过 `-TimeoutSeconds` 墙钟超时（仅清理本次拥有的进程后判失败） |

> 当前状态：本机 `E:\DevTools\UE_5.9` 仅有安装器占位目录，`UnrealEditor.exe`、引擎头文件与游戏模块尚未就绪，因此尚未执行真实启动，仅完成脚本语法、`-DryRun` 与静态校验。
