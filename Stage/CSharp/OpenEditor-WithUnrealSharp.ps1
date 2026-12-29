[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$NoWait,
    [ValidateRange(5, 180)]
    [int]$WaitForWindowSeconds = 75,
    [switch]$Unattended
)

# 仅注入当前进程的隔离环境后调用既有 Tools\OpenEditor.ps1；不修改该脚本，不自动启动任何进程除非用户主动运行本脚本。
# 2026-12-21：增加 -Unattended：先由 Tools\OpenEditor.ps1 -DryRun 做同一套只读预检（文件/重复实例/构建进程），
# 再以与 Tools\OpenEditor.ps1 完全相同的低配参数启动，仅额外附加 -unattended（避免 AMD/阻塞弹窗）；未指定时行为不变。
Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$StageDir = $PSScriptRoot
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $StageDir "..\..")).Path
$DotNetDir = 'C:\Program Files\dotnet'
$DotNetExe = Join-Path $DotNetDir "dotnet.exe"
$OpenEditor = Join-Path $ProjectRoot "Tools\OpenEditor.ps1"

if (-not (Test-Path -LiteralPath $DotNetExe)) {
    Write-Host "[OpenEditor-CSharp] 找不到系统 .NET SDK：$DotNetExe"
    exit 2
}
if (-not (Test-Path -LiteralPath $OpenEditor)) {
    Write-Host "[OpenEditor-CSharp] 找不到既有编辑器脚本：$OpenEditor"
    exit 2
}

# 与 Activate-UnrealSharp.ps1 保持同一套项目内隔离环境；仅影响本进程及其子进程，不写系统设置。
$env:DOTNET_ROOT = $DotNetDir
if (-not $env:PATH.StartsWith($DotNetDir + ";", [System.StringComparison]::OrdinalIgnoreCase)) {
    $env:PATH = $DotNetDir + ";" + $env:PATH
}
$env:UE_USE_SYSTEM_DOTNET = "1"
$env:UE5Rules_DefineConstants = "UE_5_8_OR_LATER"
$env:DOTNET_CLI_HOME = Join-Path $StageDir ".dotnet-home"
$env:NUGET_PACKAGES = Join-Path $StageDir ".nuget-packages"
$env:DOTNET_CLI_TELEMETRY_OPTOUT = "1"
$env:DOTNET_SKIP_FIRST_TIME_EXPERIENCE = "1"
$env:DOTNET_MULTILEVEL_LOOKUP = "0"
$env:DOTNET_NOLOGO = "1"
$env:MSBUILDDISABLENODEREUSE = "1"

$openArgs = @{}
if ($DryRun) { $openArgs['DryRun'] = $true }
if ($NoWait) { $openArgs['NoWait'] = $true }
if ($WaitForWindowSeconds -ne 75) { $openArgs['WaitForWindowSeconds'] = $WaitForWindowSeconds }

Write-Host "[OpenEditor-CSharp] DOTNET_ROOT=$DotNetDir"
if (-not $Unattended) {
    & $OpenEditor @openArgs
    exit $LASTEXITCODE
}
if ($DryRun) {
    & $OpenEditor @openArgs
    exit $LASTEXITCODE
}

# -Unattended：先用既有脚本做权威只读预检；若已有项目编辑器实例则复用并退出，不启动第二个进程。
$preflight = & $OpenEditor -DryRun 2>&1 | Out-String
$preflightExit = $LASTEXITCODE
Write-Host ($preflight.TrimEnd())
if ($preflightExit -ne 0) { exit $preflightExit }
if ($preflight -match 'Existing UnrealEditor') {
    Write-Host '[OpenEditor-CSharp] Existing project editor detected by preflight; reusing it, no launch.'
    exit 0
}
if ($preflight -notmatch 'DryRun result: READY') {
    Write-Host '[OpenEditor-CSharp] Preflight did not report READY; refusing unattended launch.'
    exit 5
}

$ProjectName = 'ThreeBody'
$UProject = Join-Path $ProjectRoot ($ProjectName + '.uproject')
$EditorExe = 'C:\Users\Anantian\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe'
$LogPath = Join-Path $ProjectRoot 'Saved\Logs\ThreeBody.log'
$LocalDdc = Join-Path $ProjectRoot 'Saved\LowSpec\DDC\Local'
$SharedDdc = Join-Path $ProjectRoot 'Saved\LowSpec\DDC\Shared'

function Format-Arg {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value)
    if ($Value.Length -eq 0) { return '""' }
    if ($Value -notmatch '[\s"]') { return $Value }
    return '"' + ($Value -replace '"', '\"') + '"'
}

foreach ($dir in @($LocalDdc, $SharedDdc)) {
    [void][System.IO.Directory]::CreateDirectory($dir)
}

$execCommands = @(
    'r.DynamicGlobalIlluminationMethod 0'
    'r.ReflectionMethod 0'
    'r.Lumen.DiffuseIndirect.Allow 0'
    'r.Lumen.Reflections.Allow 0'
    'r.Shadow.Virtual.Enable 0'
    'r.Streaming.PoolSize 1024'
    'r.ScreenPercentage 67'
    't.MaxFPS 30'
) -join ', '
$launchArgs = @(
    (Format-Arg -Value $UProject)
    '-NoSplash'
    '-unattended'
    ('-ExecCmds=' + (Format-Arg -Value $execCommands))
) -join ' '

$envNames = @('UE-LocalDataCachePath', 'UE-SharedDataCachePath', 'UE-CloudDataCachePath')
$savedEnv = @{}
foreach ($name in $envNames) {
    $savedEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
$proc = $null
try {
    [Environment]::SetEnvironmentVariable('UE-LocalDataCachePath', $LocalDdc, 'Process')
    [Environment]::SetEnvironmentVariable('UE-SharedDataCachePath', $SharedDdc, 'Process')
    [Environment]::SetEnvironmentVariable('UE-CloudDataCachePath', $null, 'Process')
    Write-Host "[OpenEditor-CSharp] Unattended launch args: $launchArgs"
    $proc = Start-Process -FilePath $EditorExe -ArgumentList $launchArgs -WorkingDirectory $ProjectRoot -PassThru
} catch {
    Write-Host ('[OpenEditor-CSharp] ERROR: failed to start UnrealEditor.exe: ' + $_.Exception.Message)
    exit 1
} finally {
    foreach ($name in $envNames) {
        [Environment]::SetEnvironmentVariable($name, $savedEnv[$name], 'Process')
    }
}

Write-Host ('[OpenEditor-CSharp] Started UnrealEditor.exe PID={0}.' -f $proc.Id)
if ($NoWait) {
    Write-Host ('[OpenEditor-CSharp] Not waiting for the window (-NoWait). Log: {0}' -f $LogPath)
    exit 0
}

$deadline = [DateTime]::UtcNow.AddSeconds($WaitForWindowSeconds)
$windowSeen = $false
$title = ''
while ([DateTime]::UtcNow -lt $deadline) {
    Start-Sleep -Milliseconds 500
    try {
        $proc.Refresh()
        if ($proc.HasExited) {
            Write-Host ('[OpenEditor-CSharp] ERROR: editor exited early with code {0}.' -f $proc.ExitCode)
            if (Test-Path -LiteralPath $LogPath -PathType Leaf) {
                Write-Host ('[OpenEditor-CSharp] Last log lines ({0}):' -f $LogPath)
                Get-Content -LiteralPath $LogPath -Tail 25 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host ('  ' + $_) }
            }
            exit 4
        }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) {
            $title = [string]$proc.MainWindowTitle
            if ($title.Length -gt 0) {
                $windowSeen = $true
                break
            }
        }
    } catch {
        # Process may still be initializing; retry until deadline.
    }
}
try { $proc.Refresh() } catch { }
if ($windowSeen) {
    Write-Host ('[OpenEditor-CSharp] Main window visible: PID={0}; Title="{1}".' -f $proc.Id, $title)
    Write-Host ('[OpenEditor-CSharp] Editor left running. Log: {0}' -f $LogPath)
    exit 0
}
if ($proc.HasExited) {
    Write-Host ('[OpenEditor-CSharp] ERROR: editor exited with code {0} before a window was confirmed.' -f $proc.ExitCode)
    exit 4
}
Write-Host ('[OpenEditor-CSharp] WARNING: PID={0} is running but its main window was not confirmed within {1}s.' -f $proc.Id, $WaitForWindowSeconds)
exit 6
