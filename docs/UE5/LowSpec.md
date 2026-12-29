# ThreeBody LowSpec 轻量构建运行入口

`Tools/LowSpec.ps1` 是面向 Win10 的轻量 UE5.9 本地构建/运行入口，默认按 **Xeon E5-2676v3 12 核 / 32GB RAM / AMD RX5600 4GB 保守预算 / E 盘机械盘** 配置，并优先自动发现 `C:\Users\Anantian\Epic Games\UE_5.9`。只依赖 Windows PowerShell 5.1+，不安装任何东西、不联网、不委派。

## 快速使用

在仓库根目录（UE5 项目根目录，`ThreeBody.uproject` 所在目录）执行：

```powershell
# 只检查并打印参数与计划命令，不创建缓存、不编译、不启动游戏
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -DryRun

# 仅 UBT 构建
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Mode Build

# 仅直接启动低负载窗口游戏模式（不构建）
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Mode Run

# 默认：先构建，成功后直接启动（构建失败不会启动）
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -Mode BuildRun

# 显式指定引擎根目录（默认会优先自动探测 C:\Users\Anantian\Epic Games\UE_5.9），或微调低配参数
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\LowSpec.ps1 -EngineRoot "C:\Users\Anantian\Epic Games\UE_5.9" -MaxParallelActions 3 -ResX 1024 -ResY 576 -ScreenPercentage 50 -TexturePoolMB 768 -FpsCap 24
```

## 参数

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `-Mode` | `BuildRun` | `Build` / `Run` / `BuildRun` |
| `-DryRun` | 关闭 | 只检查路径并输出解析后的参数、计划命令，不产生任何构建或启动行为 |
| `-EngineRoot` | 自动发现 | UE 根目录（包含 `Engine` 的目录，不是 `Engine` 本身）；省略时依次检查 `C:\Users\Anantian\Epic Games\UE_5.9`、`E:\DevTools\UE_5.9`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9` |
| `-MaxParallelActions` | `4` | UBT 最大并发，允许 `1..4`，硬上限 4 |
| `-ResX` / `-ResY` | `1280` / `720` | 窗口分辨率，范围 `640..3840` / `360..2160` |
| `-ScreenPercentage` | `67` | 3D 渲染分辨率百分比，`25..100` |
| `-TexturePoolMB` | `1024` | `r.Streaming.PoolSize` 纹理流送池预算（MB），`256..4096` |
| `-FpsCap` | `30` | `t.MaxFPS` 帧率上限，`1..240` |

参数越界会在执行前被 PowerShell 参数校验拒绝。

## 路径发现规则

- 脚本位于 `Tools\LowSpec.ps1`，项目文件固定解析为上级目录的 `ThreeBody.uproject`。
- 引擎根目录需具备以下布局（按当前模式检查所需文件）：
  - `<EngineRoot>\Engine\Build\BatchFiles\Build.bat`（`Build`、`BuildRun` 需要）
  - `<EngineRoot>\Engine\Binaries\Win64\UnrealEditor.exe`（`Run`、`BuildRun` 需要）
  - `ThreeBody.uproject`（所有模式都需要）
- 未传 `-EngineRoot` 时，依次检查 `C:\Users\Anantian\Epic Games\UE_5.9`、`E:\DevTools\UE_5.9`、`E:\UE_5.9`、`E:\Epic Games\UE_5.9`，选用第一个满足当前模式文件要求的目录；显式传入 `-EngineRoot` 时只使用该路径，不做回退，便于暴露路径错误。
- `Tools/build_ue.ps1` 未传 `-UERoot` 时同样优先探测 `C:\Users\Anantian\Epic Games\UE_5.9`，再查环境变量、Epic 注册表/启动器清单与其它常见安装目录。
- 不查注册表、不递归扫描磁盘、不读取无关文件；找不到时 DryRun 输出 `NOT READY` 和缺失项，退出码为 `2`。若 `C:\Users\Anantian\Epic Games\UE_5.9` 仍处于等待登录安装状态，脚本不会等待、不会唤起启动器或安装器，直接按缺失处理。

## 默认低负载配置

构建命令模板（实际路径与参数值以 DryRun 输出为准）：

```text
"<EngineRoot>\Engine\Build\BatchFiles\Build.bat" ThreeBodyEditor Win64 Development "-Project=<uproject>" "-MaxParallelActions=4" -WaitMutex
```

- 目标固定为 `ThreeBodyEditor`、平台 `Win64`、配置 `Development`。
- UBT 并发最多 4（`-MaxParallelActions` 校验范围 `1..4`），`-WaitMutex` 避免与其他 UBT 实例冲突。
- 构建产物、`Intermediate` 与日志由 UBT 留在项目目录内。

运行命令模板：

```text
"<EngineRoot>\Engine\Binaries\Win64\UnrealEditor.exe" "<uproject>" -game -windowed -ResX=1280 -ResY=720 -NoSplash -ExecCmds="r.DynamicGlobalIlluminationMethod 0, r.ReflectionMethod 0, r.Lumen.DiffuseIndirect.Allow 0, r.Lumen.Reflections.Allow 0, r.Shadow.Virtual.Enable 0, r.Streaming.PoolSize 1024, r.ScreenPercentage 67, t.MaxFPS 30"
```

| 项目 | 默认值 | 作用 |
| --- | --- | --- |
| 启动形态 | `-game -windowed -NoSplash` | 绕过编辑器界面，直接启动带窗口的独立游戏模式；脚本等待游戏退出并返回其退出码 |
| 窗口与内部分辨率 | `1280x720`，`r.ScreenPercentage 67` | 内部分辨率约 `858x482`，显著降低显卡填充与显存压力 |
| Lumen | 关闭 | `r.DynamicGlobalIlluminationMethod 0`、`r.ReflectionMethod 0` 及两项 `r.Lumen.*.Allow 0` 同时覆盖 GI 与反射 |
| 虚拟阴影 | 关闭 | `r.Shadow.Virtual.Enable 0`，回退到常规阴影路径 |
| 纹理预算 | `r.Streaming.PoolSize 1024` | 流送池限制为 1024MB，为 4GB 显存留出渲染目标和缓冲余量（流送预算，不是硬性显存上限） |
| 帧率上限 | `t.MaxFPS 30` | 降低 CPU/GPU 持续负载与机械盘读盘压力 |
| UBT 并发 | 最多 4 | 降低编译期 CPU 与内存峰值 |

若真实 `-EngineRoot` 或其目录层级不同，请用 `-EngineRoot` 指向包含 `Engine` 的正确根目录；脚本不会自动安装引擎或编译工具链。实际构建前还需本机具备 VS2022 C++ 工具链与 Windows SDK（本机 2026-12-21 实测：VS2022 Build Tools `17.14.38010.16`、MSVC `14.44.35207`、Windows SDK `10.0.26100.0`；`E:\DevTools\UE_5.9` 尚未安装）。

## 项目内缓存与可恢复性

实际执行（非 DryRun）时，脚本只为本次子进程临时设置 DDC 环境变量，并强制指向 `Saved\LowSpec\DDC` 下：

- `UE-LocalDataCachePath=<项目>\Saved\LowSpec\DDC\Local`
- `UE-SharedDataCachePath=<项目>\Saved\LowSpec\DDC\Shared`（即使原环境指向外部/网络共享，子进程也只写项目内）
- 清除子进程继承的 `UE-CloudDataCachePath`

`Local` 与 `Shared` 目录仅在非 DryRun 执行时创建；脚本退出前在 `finally` 中恢复原有进程环境变量。

可恢复性保证：

- 所有画质/分辨率/帧率开关都是本次启动的命令行参数或控制台变量，Lumen/虚拟阴影/纹理池/帧率不会写入任何 `ini`、`.uproject`、注册表或 `setx` 全局环境变量。
- 关闭游戏或脚本结束后即自动恢复；之后用普通快捷方式或不带参数的正常入口启动，即回到项目原始画质设置。
- 脚本不改动项目的引擎或用户全局配置；UE/UBT 自身的日志与中间文件位于项目 `Saved`、`Intermediate` 内。
- 如需回收低配缓存，关闭 UE/UBT 后删除 `Saved\LowSpec` 即可，下次实际执行会自动重建。

## DryRun 与退出码

- `-DryRun` 只做参数校验、路径存在性检查和计划命令生成，输出解析后的路径、有效参数、`[Build]` / `[Run]` 命令；不创建目录、不修改环境变量、不调用 `Build.bat`、UBT 或 `UnrealEditor.exe`、不安装或启动任何程序。
- 退出码：`0` 表示检查通过（DryRun READY）或执行成功；`2` 表示当前模式所需路径缺失（仍会打印计划命令与缺失项）；`1` 表示脚本/启动错误或参数绑定错误；实际执行时 UBT 或游戏的失败退出码会原样返回。
