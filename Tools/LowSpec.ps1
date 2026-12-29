[CmdletBinding()]
param(
    [ValidateSet('Build', 'Run', 'BuildRun')]
    [string]$Mode = 'BuildRun',

    [switch]$DryRun,

    [switch]$AllowStandalone,

    [string]$EngineRoot,

    [ValidateRange(1, 4)]
    [int]$MaxParallelActions = 4,

    [ValidateRange(640, 3840)]
    [int]$ResX = 1280,

    [ValidateRange(360, 2160)]
    [int]$ResY = 720,

    [ValidateRange(25, 100)]
    [int]$ScreenPercentage = 67,

    [ValidateRange(256, 4096)]
    [int]$TexturePoolMB = 1024,

    [ValidateRange(1, 240)]
    [int]$FpsCap = 30
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$ProjectName = 'ThreeBody'
$TargetName = 'ThreeBodyEditor'
$TargetPlatform = 'Win64'
$TargetConfiguration = 'Development'

function Resolve-FullPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $expanded = [Environment]::ExpandEnvironmentVariables($Path.Trim())
    if (-not [System.IO.Path]::IsPathRooted($expanded)) {
        $expanded = Join-Path (Get-Location).Path $expanded
    }
    return [System.IO.Path]::GetFullPath($expanded)
}

function Get-LeafStatus {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (Test-Path -LiteralPath $Path -PathType Leaf) { return 'OK' }
    return 'MISSING'
}

function Get-ContainerStatus {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (Test-Path -LiteralPath $Path -PathType Container) { return 'OK' }
    return 'MISSING'
}

function Format-Arg {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value)
    if ($Value.Length -eq 0) { return '""' }
    if ($Value -notmatch '[\s"]') { return $Value }
    return '"' + ($Value -replace '"', '\"') + '"'
}

function Format-Command {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $parts = @((Format-Arg -Value $FilePath))
    foreach ($item in $Arguments) {
        $parts += (Format-Arg -Value $item)
    }
    return ($parts -join ' ')
}

function Write-Field {
    param(
        [Parameter(Mandatory = $true)][string]$Label,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Value
    )
    Write-Output ('{0,-17}: {1}' -f $Label, $Value)
}

$needsBuild = ($Mode -eq 'Build' -or $Mode -eq 'BuildRun')
$needsRun = ($Mode -eq 'Run' -or $Mode -eq 'BuildRun')

$projectRoot = Split-Path -Parent $PSScriptRoot
$uproject = Join-Path $projectRoot ($ProjectName + '.uproject')

# Known E: locations are checked only when -EngineRoot is not supplied.
$explicitEngine = $PSBoundParameters.ContainsKey('EngineRoot')
if ($explicitEngine) {
    if ([string]::IsNullOrWhiteSpace($EngineRoot)) {
        Write-Output '[LowSpec] ERROR: -EngineRoot cannot be empty.'
        exit 1
    }
    try {
        $candidateRoots = @((Resolve-FullPath -Path $EngineRoot))
    } catch {
        Write-Output ('[LowSpec] ERROR: invalid -EngineRoot path: ' + $_.Exception.Message)
        exit 1
    }
    $engineSource = 'parameter -EngineRoot'
} else {
    $candidateRoots = @('C:\Users\Anantian\Epic Games\UE_5.9', 'E:\DevTools\UE_5.9', 'E:\UE_5.9', 'E:\Epic Games\UE_5.9')
    $engineSource = 'known path; use -EngineRoot to override'
}

# Prefer the first candidate that has the executables required by the selected mode.
$selectedEngineRoot = $null
foreach ($candidate in $candidateRoots) {
    $candidateBuildBat = Join-Path $candidate 'Engine\Build\BatchFiles\Build.bat'
    $candidateEditorExe = Join-Path $candidate 'Engine\Binaries\Win64\UnrealEditor.exe'
    $candidateOk = $true
    if ($needsBuild -and -not (Test-Path -LiteralPath $candidateBuildBat -PathType Leaf)) { $candidateOk = $false }
    if ($needsRun -and -not (Test-Path -LiteralPath $candidateEditorExe -PathType Leaf)) { $candidateOk = $false }
    if ($candidateOk) {
        $selectedEngineRoot = $candidate
        break
    }
}
if ($null -eq $selectedEngineRoot) {
    foreach ($candidate in $candidateRoots) {
        if (Test-Path -LiteralPath $candidate -PathType Container) {
            $selectedEngineRoot = $candidate
            break
        }
    }
}
if ($null -eq $selectedEngineRoot) {
    $selectedEngineRoot = $candidateRoots[0]
}

$buildBat = Join-Path $selectedEngineRoot 'Engine\Build\BatchFiles\Build.bat'
$editorExe = Join-Path $selectedEngineRoot 'Engine\Binaries\Win64\UnrealEditor.exe'

$engineStatus = Get-ContainerStatus -Path $selectedEngineRoot
$buildStatus = Get-LeafStatus -Path $buildBat
$editorStatus = Get-LeafStatus -Path $editorExe
$projectStatus = Get-LeafStatus -Path $uproject

$missing = @()
if ($needsBuild -and $buildStatus -ne 'OK') {
    $missing += ('Build.bat (' + $buildBat + ')')
}
if ($needsRun -and $editorStatus -ne 'OK') {
    $missing += ('UnrealEditor.exe (' + $editorExe + ')')
}
if ($projectStatus -ne 'OK') {
    $missing += ($ProjectName + '.uproject (' + $uproject + ')')
}

$localDdc = Join-Path $projectRoot 'Saved\LowSpec\DDC\Local'
$sharedDdc = Join-Path $projectRoot 'Saved\LowSpec\DDC\Shared'

$execCommands = @(
    'r.DynamicGlobalIlluminationMethod 0'
    'r.ReflectionMethod 0'
    'r.Lumen.DiffuseIndirect.Allow 0'
    'r.Lumen.Reflections.Allow 0'
    'r.Shadow.Virtual.Enable 0'
    "r.Streaming.PoolSize $TexturePoolMB"
    "r.ScreenPercentage $ScreenPercentage"
    "t.MaxFPS $FpsCap"
) -join ', '

$buildArgs = @(
    $TargetName
    $TargetPlatform
    $TargetConfiguration
    "-Project=$uproject"
    "-MaxParallelActions=$MaxParallelActions"
    '-WaitMutex'
)

$editorArgs = @(
    $uproject
    '-game'
    '-windowed'
    "-ResX=$ResX"
    "-ResY=$ResY"
    '-NoSplash'
    "-ExecCmds=$execCommands"
)

$banner = if ($DryRun) {
    'DryRun: check only; no install, build, cache write, or game launch will run.'
} elseif ($needsRun -and -not $AllowStandalone) {
    'Mode=' + $Mode + ': standalone launch blocked (explicit -AllowStandalone required); no build or launch will run.'
} else {
    'Mode=' + $Mode + ': executing after prerequisite checks.'
}
Write-Output ('[LowSpec] ' + $banner)

$engineParamText = if ($explicitEngine) { $EngineRoot } else { '<auto>' }
Write-Field -Label 'Parameters' -Value ('Mode={0} DryRun={1} EngineRoot={2} MaxParallelActions={3} ResX={4} ResY={5} ScreenPercentage={6} TexturePoolMB={7} FpsCap={8}' -f $Mode, [bool]$DryRun, $engineParamText, $MaxParallelActions, $ResX, $ResY, $ScreenPercentage, $TexturePoolMB, $FpsCap)
Write-Field -Label 'EngineRoot' -Value ('{0} [{1}] ({2})' -f $selectedEngineRoot, $engineStatus, $engineSource)
if (-not $explicitEngine) {
    Write-Field -Label 'Known candidates' -Value ($candidateRoots -join '; ')
}
Write-Field -Label 'Build.bat' -Value ('{0} [{1}]' -f $buildBat, $buildStatus)
Write-Field -Label 'UnrealEditor.exe' -Value ('{0} [{1}]' -f $editorExe, $editorStatus)
Write-Field -Label 'UProject' -Value ('{0} [{1}]' -f $uproject, $projectStatus)
Write-Field -Label 'UBT target' -Value ('{0} {1} {2}' -f $TargetName, $TargetPlatform, $TargetConfiguration)
Write-Field -Label 'UBT workers' -Value ('{0} (hard cap 4)' -f $MaxParallelActions)
Write-Field -Label 'Cache (local DDC)' -Value $localDdc
Write-Field -Label 'Cache (shared DDC)' -Value ($sharedDdc + ' (project-local for child process)')
Write-Field -Label 'Cloud DDC' -Value 'disabled for child process (UE-CloudDataCachePath cleared)'
Write-Field -Label 'Window / render' -Value ('{0}x{1} windowed game mode, screen percentage {2}%' -f $ResX, $ResY, $ScreenPercentage)
Write-Field -Label 'Texture budget' -Value ('r.Streaming.PoolSize = {0} MB' -f $TexturePoolMB)
Write-Field -Label 'Frame cap' -Value ('t.MaxFPS = {0}' -f $FpsCap)
Write-Field -Label 'Lumen' -Value 'off (r.DynamicGlobalIlluminationMethod 0, r.ReflectionMethod 0, r.Lumen.DiffuseIndirect.Allow 0, r.Lumen.Reflections.Allow 0)'
Write-Field -Label 'Virtual shadows' -Value 'off (r.Shadow.Virtual.Enable 0)'
Write-Field -Label 'Recoverability' -Value 'per-launch args + child-process env only; no ini/registry/global env writes'

Write-Output ''
Write-Output 'Planned commands:'
if ($needsBuild) {
    Write-Output ('[Build] ' + (Format-Command -FilePath $buildBat -Arguments $buildArgs))
    Write-Output ('        env: UE-LocalDataCachePath={0}; UE-SharedDataCachePath={1}; UE-CloudDataCachePath=<cleared>' -f $localDdc, $sharedDdc)
}
if ($needsRun) {
    Write-Output ('[Run]   ' + (Format-Command -FilePath $editorExe -Arguments $editorArgs))
}
Write-Output ''

if ($missing.Count -gt 0) {
    $resultLabel = if ($DryRun) { 'DryRun result' } else { 'Execution blocked' }
    Write-Output ('{0}: NOT READY - {1} required path(s) missing for Mode={2}:' -f $resultLabel, $missing.Count, $Mode)
    foreach ($item in $missing) {
        Write-Output ('  - ' + $item)
    }
    Write-Output 'Nothing was installed, built, cached, or launched.'
    exit 2
}

if ($DryRun) {
    Write-Output ('DryRun result: READY - required paths found for Mode={0}; nothing was installed, built, cached, or launched.' -f $Mode)
    exit 0
}

if ($needsRun -and -not $AllowStandalone) {
    Write-Output '[LowSpec] BLOCKED: standalone game launch requires explicit -AllowStandalone (Mode=Run/BuildRun).'
    Write-Output '[LowSpec] Preferred: Tools\OpenEditor.ps1 (same persistent editor) + Selected Viewport PIE / Live Coding when applicable.'
    Write-Output '[LowSpec] Explicit pure build is unaffected: use -Mode Build. Never auto-restart or close the editor.'
    Write-Output '[LowSpec] Nothing was installed, built, cached, or launched.'
    exit 10
}

try {
    [void][System.IO.Directory]::CreateDirectory($localDdc)
    [void][System.IO.Directory]::CreateDirectory($sharedDdc)
} catch {
    Write-Output ('[LowSpec] ERROR: cannot create project-local DDC directories: ' + $_.Exception.Message)
    exit 1
}

$envNames = @('UE-LocalDataCachePath', 'UE-SharedDataCachePath', 'UE-CloudDataCachePath')
$savedEnv = @{}
foreach ($name in $envNames) {
    $savedEnv[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

$exitCode = 0
try {
    [Environment]::SetEnvironmentVariable('UE-LocalDataCachePath', $localDdc, 'Process')
    [Environment]::SetEnvironmentVariable('UE-SharedDataCachePath', $sharedDdc, 'Process')
    [Environment]::SetEnvironmentVariable('UE-CloudDataCachePath', $null, 'Process')

    if ($needsBuild) {
        Write-Output ('[Build] ' + (Format-Command -FilePath $buildBat -Arguments $buildArgs))
        & $buildBat @buildArgs
        $buildExit = $LASTEXITCODE
        if ($null -eq $buildExit) { $buildExit = 0 }
        if ($buildExit -ne 0) {
            Write-Output ('[LowSpec] Build failed with exit code {0}; run skipped.' -f $buildExit)
            $exitCode = $buildExit
        } else {
            Write-Output '[LowSpec] Build finished.'
        }
    }

    if ($needsRun -and $exitCode -eq 0) {
        Write-Output ('[Run]   ' + (Format-Command -FilePath $editorExe -Arguments $editorArgs))
        & $editorExe @editorArgs
        $runExit = $LASTEXITCODE
        if ($null -eq $runExit) { $runExit = 0 }
        $exitCode = $runExit
        if ($runExit -ne 0) {
            Write-Output ('[LowSpec] Game exited with code {0}.' -f $runExit)
        }
    }
} catch {
    Write-Output ('[LowSpec] ERROR: ' + $_.Exception.Message)
    if ($exitCode -eq 0) { $exitCode = 1 }
} finally {
    foreach ($name in $envNames) {
        [Environment]::SetEnvironmentVariable($name, $savedEnv[$name], 'Process')
    }
}

exit $exitCode
