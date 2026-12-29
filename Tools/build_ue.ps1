param(
    [string]$UERoot = "",
    [switch]$NoBuild,
    [switch]$Run,
    [switch]$AllowStandalone,
    [string]$Configuration = "Development"
)
# 朝歌 UE5 构建/运行脚本：只使用本机已安装的引擎，不下载、不安装任何东西。
# 与目录内既有的 LowSpec.ps1 互不覆盖；LowSpec 额外支持低配渲染参数与 DryRun。
# 自动探测优先检查 C:\Users\Anantian\Epic Games\UE_5.9，再检查 -UERoot、环境变量、注册表/启动器清单与常见目录。
# 保护：-Run 实际启动独立游戏必须显式同时附加 -AllowStandalone（仅在用户明确要求时使用）；
# 不带 -Run 的显式纯构建不受影响。日常优先 Tools\OpenEditor.ps1 打开同一常驻编辑器，
# 在编辑器内用 Selected Viewport PIE / 适用时 Live Coding；禁止自动重启或关闭编辑器。
# 用法：
#   powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1
#   powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1 -Run -AllowStandalone
#   powershell -ExecutionPolicy Bypass -File Tools\build_ue.ps1 -UERoot "D:\Epic Games\UE_5.3" -Run -AllowStandalone
$ErrorActionPreference = "Stop"
if ($Run -and -not $AllowStandalone) {
    Write-Host "独立游戏启动已拦截：-Run 必须显式附加 -AllowStandalone（仅在用户明确要求时使用）。"
    Write-Host "首选入口：Tools\OpenEditor.ps1（同一常驻编辑器）+ 编辑器内 Selected Viewport PIE / 适用时 Live Coding。"
    Write-Host "显式纯构建不受影响：不带 -Run 运行本脚本即可。禁止自动重启或关闭编辑器；未构建、未启动。"
    exit 10
}
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$UProject = Join-Path $ProjectRoot "ThreeBody.uproject"
if (-not (Test-Path -LiteralPath $UProject)) { Write-Host "找不到 ThreeBody.uproject: $UProject"; exit 2 }

function Find-UERoot {
    param([string]$Hint)
    $cands = New-Object System.Collections.Generic.List[string]
    if ($Hint) { $cands.Add($Hint) }
    $cands.Add("C:\Users\Anantian\Epic Games\UE_5.9")
    foreach ($n in @("UE_ROOT", "UE5_ROOT", "UNREAL_ENGINE_ROOT")) {
        $v = [Environment]::GetEnvironmentVariable($n)
        if ($v) { $cands.Add($v) }
    }
    Get-ItemProperty "HKLM:\SOFTWARE\EpicGames\Unreal Engine\5.*" -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.PSObject.Properties["InstalledDirectory"]) { $cands.Add($_.PSObject.Properties["InstalledDirectory"].Value) }
    }
    $hcub = Get-ItemProperty "HKCU:\SOFTWARE\Epic Games\Unreal Engine\Builds" -ErrorAction SilentlyContinue
    if ($hcub) {
        foreach ($p in $hcub.PSObject.Properties) {
            if ($p.Name -notlike "PS*") { $cands.Add([string]$p.Value) }
        }
    }
    $launcher = "C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat"
    if (Test-Path -LiteralPath $launcher) {
        try {
            $json = Get-Content -LiteralPath $launcher -Raw | ConvertFrom-Json
            foreach ($inst in $json.InstallationList) {
                if ($inst.AppName -like "UE_5*") { $cands.Add([string]$inst.InstallLocation) }
            }
        } catch { }
    }
    $bases = @(
        "C:\Program Files\Epic Games", "D:\Program Files\Epic Games", "E:\Program Files\Epic Games",
        "D:\Epic Games", "E:\Epic Games", "C:\Epic Games", "C:\UnrealEngine", "D:\UnrealEngine", "E:\UnrealEngine",
        "C:\", "D:\", "E:\"
    )
    foreach ($direct in @("E:\UE_5.9", "E:\UE_5.8", "E:\UE_5.7", "E:\UE_5.6", "E:\UE_5.5", "E:\UE_5.4", "E:\UE_5.3",
                          "D:\UE_5.9", "D:\UE_5.8", "D:\UE_5.7", "D:\UE_5.6", "D:\UE_5.5", "D:\UE_5.4", "D:\UE_5.3",
                          "C:\UE_5.9", "C:\UE_5.8", "C:\UE_5.7", "C:\UE_5.6", "C:\UE_5.5", "C:\UE_5.4", "C:\UE_5.3")) {
        if (Test-Path -LiteralPath $direct) { $cands.Add($direct) }
    }
    foreach ($b in $bases) {
        if (Test-Path -LiteralPath $b) {
            Get-ChildItem -LiteralPath $b -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match '^UE_5\.\d+$' -or $_.Name -match '^UnrealEngine' } |
                ForEach-Object { $cands.Add($_.FullName) }
            if ($b -in @("C:\Program Files\Epic Games", "D:\Program Files\Epic Games", "E:\Program Files\Epic Games", "D:\Epic Games", "E:\Epic Games", "C:\Epic Games")) {
                $epicSub = Join-Path $b "Epic Games"
                if (Test-Path -LiteralPath $epicSub) {
                    Get-ChildItem -LiteralPath $epicSub -Directory -ErrorAction SilentlyContinue |
                        Where-Object { $_.Name -match '^UE_5\.\d+$' -or $_.Name -match '^UnrealEngine' } |
                        ForEach-Object { $cands.Add($_.FullName) }
                }
            }
        }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path -LiteralPath (Join-Path $c "Engine\Build\BatchFiles\Build.bat"))) {
            return (Resolve-Path -LiteralPath $c).Path
        }
    }
    return $null
}

$ue = Find-UERoot $UERoot
if (-not $ue) {
    Write-Host "未在本机检测到 Unreal Engine 5（Build.bat 不存在）。"
    Write-Host "已检查：-UERoot、C:\Users\Anantian\Epic Games\UE_5.9、UE_ROOT/UE5_ROOT/UNREAL_ENGINE_ROOT、Epic 注册表与启动器清单、常见安装目录。"
    Write-Host "本脚本不会下载或安装引擎。安装 UE5.3+ 与 Visual Studio 2022 C++ 工具链后，重新运行本脚本或手动构建："
    Write-Host "  Engine\Build\BatchFiles\Build.bat ThreeBodyEditor Win64 Development -Project=`"$UProject`" -WaitMutex"
    exit 3
}

Write-Host "使用 UE5 引擎：$ue"
$buildBat = Join-Path $ue "Engine\Build\BatchFiles\Build.bat"
$editorExe = Join-Path $ue "Engine\Binaries\Win64\UnrealEditor.exe"
$target = "ThreeBodyEditor"
$arch = "Win64"

if (-not $NoBuild) {
    Write-Host "开始构建 $target $arch $Configuration ..."
    & $buildBat $target $arch $Configuration "-Project=$UProject" -WaitMutex -FromMsBuild
    if ($LASTEXITCODE -ne 0) {
        Write-Host "构建失败，退出码 $LASTEXITCODE。请查看上方 UBT/MSVC 输出。"
        exit $LASTEXITCODE
    }
    Write-Host "构建成功。"
}

if ($Run) {
    if (-not (Test-Path -LiteralPath $editorExe)) { Write-Host "找不到 UnrealEditor.exe: $editorExe"; exit 4 }
    Write-Host "启动游戏（-game -log）：$UProject"
    & $editorExe $UProject -game -log
    exit $LASTEXITCODE
}
Write-Host "仅构建完成。加 -Run -AllowStandalone 才可启动独立 -game 试玩（仅在用户明确要求时使用）；日常请用 Tools\OpenEditor.ps1 + 编辑器内 Selected Viewport PIE。"
