[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$NoWait,
    [ValidateRange(5, 180)]
    [int]$WaitForWindowSeconds = 75
)

# ThreeBody full editor launcher.
# - Opens C:\Users\Anantian\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe directly with the full .uproject path.
# - Never passes -game, smoke/fire self-test switches, or -NullRHI.
# - Uses low-spec console variables and process-local DDC environment only.
# - Never writes system settings, engine files, or drivers, and never kills another process.
# - Refuses to start a duplicate instance for the same project; activates the existing window if possible.

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ProjectName = 'ThreeBody'
$UProject = Join-Path $ProjectRoot ($ProjectName + '.uproject')
$EditorExe = 'C:\Users\Anantian\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe'
$ModuleDll = Join-Path $ProjectRoot 'Binaries\Win64\UnrealEditor-ThreeBody.dll'
$LogPath = Join-Path $ProjectRoot 'Saved\Logs\ThreeBody.log'
$LocalDdc = Join-Path $ProjectRoot 'Saved\LowSpec\DDC\Local'
$SharedDdc = Join-Path $ProjectRoot 'Saved\LowSpec\DDC\Shared'

function Format-Arg {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value)
    if ($Value.Length -eq 0) { return '""' }
    if ($Value -notmatch '[\s"]') { return $Value }
    return '"' + ($Value -replace '"', '\"') + '"'
}

function Test-CommandLineHasProject {
    param(
        [AllowEmptyString()][string]$CommandLine,
        [Parameter(Mandatory = $true)][string]$ProjectPath
    )
    if ([string]::IsNullOrEmpty($CommandLine)) { return $false }
    $needle = ($ProjectPath -replace '/', '\').ToLowerInvariant()
    $haystack = ($CommandLine -replace '/', '\').ToLowerInvariant()
    return $haystack.Contains($needle)
}

function Get-ProjectEditorProcesses {
    $result = @()
    $procs = @(Get-CimInstance Win32_Process -Filter "Name='UnrealEditor.exe'" -ErrorAction SilentlyContinue)
    foreach ($p in $procs) {
        if (Test-CommandLineHasProject -CommandLine ([string]$p.CommandLine) -ProjectPath $UProject) {
            $result += $p
        }
    }
    return $result
}

function Get-ProjectBuildProcesses {
    $result = @()
    $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    foreach ($p in $procs) {
        $name = [string]$p.Name
        $cmd = [string]$p.CommandLine
        if ([string]::IsNullOrEmpty($cmd)) { continue }
        if ($name -match '^(UnrealEditor-Cmd|UnrealBuildTool|MSBuild|cl|ShaderCompileWorker|link)\.exe$') {
            if (Test-CommandLineHasProject -CommandLine $cmd -ProjectPath $ProjectRoot) {
                $result += $p
            }
        } elseif ($name -match '^powershell(\.exe)?$') {
            if ($cmd -match 'LowSpec\.ps1' -and $cmd -match '-Mode\s+Build') {
                $result += $p
            }
        }
    }
    return $result
}

function Activate-ExistingEditor {
    param([int]$ProcessId)
    try {
        $shell = New-Object -ComObject WScript.Shell
        $activated = $shell.AppActivate($ProcessId)
        if ($activated) {
            Write-Output ('[OpenEditor] Activated existing editor window for PID={0}.' -f $ProcessId)
        } else {
            Write-Output ('[OpenEditor] Existing editor PID={0} found; window activation was not available.' -f $ProcessId)
        }
    } catch {
        Write-Output ('[OpenEditor] Existing editor PID={0} found; activation note: {1}' -f $ProcessId, $_.Exception.Message)
    }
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
    ('-ExecCmds=' + (Format-Arg -Value $execCommands))
) -join ' '

Write-Output '[OpenEditor] ThreeBody full editor launcher (low-spec, real RHI, embedded editor window).'
Write-Output ('[OpenEditor] Editor exe : {0}' -f $EditorExe)
Write-Output ('[OpenEditor] UProject   : {0}' -f $UProject)
Write-Output ('[OpenEditor] Module DLL : {0}' -f $ModuleDll)
Write-Output ('[OpenEditor] Arguments  : {0}' -f $launchArgs)
Write-Output ('[OpenEditor] DDC local  : {0}' -f $LocalDdc)
Write-Output ('[OpenEditor] DDC shared : {0}' -f $SharedDdc)
Write-Output '[OpenEditor] Forbidden switches are never passed: -game, -NullRHI, -ThreeBodySmokeTest, -ThreeBodyFireSelfTest.'
Write-Output ''

$missing = @()
if (-not (Test-Path -LiteralPath $EditorExe -PathType Leaf)) { $missing += ('UnrealEditor.exe (' + $EditorExe + ')') }
if (-not (Test-Path -LiteralPath $UProject -PathType Leaf)) { $missing += ('UProject (' + $UProject + ')') }
if (-not (Test-Path -LiteralPath $ModuleDll -PathType Leaf)) { $missing += ('Built module (' + $ModuleDll + ') - run Tools\LowSpec.ps1 -Mode Build first') }
if ($missing.Count -gt 0) {
    Write-Output ('[OpenEditor] NOT READY - missing {0} required item(s):' -f $missing.Count)
    foreach ($m in $missing) { Write-Output ('  - ' + $m) }
    if ($DryRun) { exit 2 }
    exit 2
}

# 1. Avoid duplicate editor instances for this project. Never stop an existing process.
$existing = @(Get-ProjectEditorProcesses)
if ($existing.Count -gt 0) {
    $first = $existing[0]
    Write-Output ('[OpenEditor] Existing UnrealEditor for this project found: PID={0}; not launching a duplicate.' -f $first.ProcessId)
    Write-Output ('[OpenEditor] CommandLine: {0}' -f ([string]$first.CommandLine))
    if (-not $DryRun) {
        Activate-ExistingEditor -ProcessId ([int]$first.ProcessId)
    }
    exit 0
}

# 2. Do not launch an editor while this project is being built by another process.
$builders = @(Get-ProjectBuildProcesses)
if ($builders.Count -gt 0) {
    Write-Output ('[OpenEditor] Build-related process(es) for this project are running ({0}); wait for them to finish before opening the editor.' -f $builders.Count)
    foreach ($b in $builders) {
        Write-Output ('  - PID={0} {1}: {2}' -f $b.ProcessId, $b.Name, ([string]$b.CommandLine))
    }
    exit 5
}

if ($DryRun) {
    Write-Output '[OpenEditor] DryRun result: READY - no duplicate instance/build detected; nothing was launched or written.'
    exit 0
}

foreach ($dir in @($LocalDdc, $SharedDdc)) {
    [void][System.IO.Directory]::CreateDirectory($dir)
}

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

    $proc = Start-Process -FilePath $EditorExe -ArgumentList $launchArgs -WorkingDirectory $ProjectRoot -PassThru
} catch {
    Write-Output ('[OpenEditor] ERROR: failed to start UnrealEditor.exe: ' + $_.Exception.Message)
    exit 1
} finally {
    foreach ($name in $envNames) {
        [Environment]::SetEnvironmentVariable($name, $savedEnv[$name], 'Process')
    }
}

Write-Output ('[OpenEditor] Started UnrealEditor.exe PID={0}.' -f $proc.Id)

if ($NoWait) {
    Write-Output ('[OpenEditor] Not waiting for the window (-NoWait). Log: {0}' -f $LogPath)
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
            Write-Output ('[OpenEditor] ERROR: editor exited early with code {0}.' -f $proc.ExitCode)
            if (Test-Path -LiteralPath $LogPath -PathType Leaf) {
                Write-Output ('[OpenEditor] Last log lines ({0}):' -f $LogPath)
                Get-Content -LiteralPath $LogPath -Tail 25 -ErrorAction SilentlyContinue | ForEach-Object { Write-Output ('  ' + $_) }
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
    Write-Output ('[OpenEditor] Main window visible: PID={0}; Title="{1}".' -f $proc.Id, $title)
    Write-Output ('[OpenEditor] Editor left running. Log: {0}' -f $LogPath)
    exit 0
}

if ($proc.HasExited) {
    Write-Output ('[OpenEditor] ERROR: editor exited with code {0} before a window was confirmed.' -f $proc.ExitCode)
    exit 4
}
Write-Output ('[OpenEditor] WARNING: PID={0} is running but its main window was not confirmed within {1}s.' -f $proc.Id, $WaitForWindowSeconds)
Write-Output ('[OpenEditor] The editor process was left running. Check the window/taskbar and log: {0}' -f $LogPath)
exit 6
