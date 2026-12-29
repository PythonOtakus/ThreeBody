[CmdletBinding()]
param(
    [string]$EngineRoot = "",

    [ValidateRange(30, 600)]
    [int]$TimeoutSeconds = 180,

    [ValidateRange(640, 1920)]
    [int]$ResX = 1024,

    [ValidateRange(360, 1080)]
    [int]$ResY = 576,

    [ValidateRange(25, 100)]
    [int]$ScreenPercentage = 50,

    [ValidateRange(256, 4096)]
    [int]$TexturePoolMB = 768,

    [ValidateRange(1, 120)]
    [int]$FpsCap = 30,

    [switch]$DryRun,

    [switch]$AllowStandalone
)
# ThreeBody real-process smoke test.
# Launches a windowed low-spec UnrealEditor.exe -game process with -ThreeBodySmokeTest,
# enforces a wall-clock timeout, and validates log markers plus an actual PNG screenshot.
# Standalone launch guard: an actual launch requires the explicit -AllowStandalone switch;
# -DryRun is unaffected. Preferred workflow is one persistent editor via Tools/OpenEditor.ps1
# with in-editor Selected Viewport PIE and Live Coding when applicable; never auto-restart
# or close the editor. Do not pass -AllowStandalone unless the user explicitly requests it.
# It NEVER builds/installs the engine, NEVER touches Epic services, and NEVER kills
# processes it did not start. Only the Process object returned by this script's own
# Start() call is cleaned up on timeout or failure.

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$UProject = Join-Path $ProjectRoot 'ThreeBody.uproject'
$ModuleDll = Join-Path $ProjectRoot 'Binaries\Win64\UnrealEditor-ThreeBody.dll'

function Resolve-FullPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    $expanded = [Environment]::ExpandEnvironmentVariables($Path.Trim())
    if (-not [System.IO.Path]::IsPathRooted($expanded)) {
        $expanded = Join-Path (Get-Location).Path $expanded
    }
    return [System.IO.Path]::GetFullPath($expanded)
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

function Get-MatchValue {
    param(
        [AllowEmptyString()][string]$Text,
        [Parameter(Mandatory = $true)][string]$Pattern,
        [int]$Group = 1
    )
    if ([string]::IsNullOrEmpty($Text)) { return $null }
    $match = [regex]::Match($Text, $Pattern, [System.Text.RegularExpressions.RegexOptions]::Multiline)
    if ($match.Success) { return $match.Groups[$Group].Value }
    return $null
}

# ---------------------------------------------------------------------------
# 1. Discover an installed engine and require an already-built game module.
# ---------------------------------------------------------------------------
$explicitEngine = $PSBoundParameters.ContainsKey('EngineRoot')
if ($explicitEngine) {
    if ([string]::IsNullOrWhiteSpace($EngineRoot)) {
        Write-Output '[Smoke] ERROR: -EngineRoot cannot be empty.'
        exit 1
    }
    try {
        $candidateRoots = @((Resolve-FullPath -Path $EngineRoot))
    } catch {
        Write-Output ('[Smoke] ERROR: invalid -EngineRoot path: ' + $_.Exception.Message)
        exit 1
    }
    $engineSource = 'parameter -EngineRoot'
} else {
    $candidateRoots = @('C:\Users\Anantian\Epic Games\UE_5.9', 'E:\DevTools\UE_5.9', 'E:\UE_5.9', 'E:\Epic Games\UE_5.9')
    $engineSource = 'known path; use -EngineRoot to override'
}

$selectedEngineRoot = $null
foreach ($candidate in $candidateRoots) {
    $candidateExe = Join-Path $candidate 'Engine\Binaries\Win64\UnrealEditor.exe'
    if (Test-Path -LiteralPath $candidateExe -PathType Leaf) {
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

$editorExe = Join-Path $selectedEngineRoot 'Engine\Binaries\Win64\UnrealEditor.exe'
$missing = @()
if (-not (Test-Path -LiteralPath $editorExe -PathType Leaf)) {
    $missing += ('UnrealEditor.exe (' + $editorExe + ')')
}
if (-not (Test-Path -LiteralPath $UProject -PathType Leaf)) {
    $missing += ('ThreeBody.uproject (' + $UProject + ')')
}
if (-not (Test-Path -LiteralPath $ModuleDll -PathType Leaf)) {
    $missing += ('Built game module (' + $ModuleDll + ') - run Tools\LowSpec.ps1 -Mode Build first')
}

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

$plannedRunDir = Join-Path $ProjectRoot 'Saved\SmokeTests\smoke-<timestamp>-<id>'
$plannedArgs = @(
    $UProject
    '-game'
    '-windowed'
    "-ResX=$ResX"
    "-ResY=$ResY"
    '-NoSplash'
    '-unattended'
    "-ExecCmds=$execCommands"
    '-ThreeBodySmokeTest'
    "-ThreeBodySmokeOutDir=$plannedRunDir"
    "-AbsLog=$plannedRunDir\game.log"
)

$banner = if ($DryRun) {
    'DryRun: check only; nothing will be created, built, or launched.'
} elseif (-not $AllowStandalone) {
    'Standalone launch guard: explicit -AllowStandalone is required; no process will be started.'
} else {
    'Real-process smoke test: launching the built game windowed with low-spec settings.'
}
Write-Output ('[Smoke] ' + $banner)
Write-Output ('[Smoke] EngineRoot       : {0} ({1})' -f $selectedEngineRoot, $engineSource)
Write-Output ('[Smoke] UnrealEditor.exe : {0}' -f $editorExe)
Write-Output ('[Smoke] UProject         : {0}' -f $UProject)
Write-Output ('[Smoke] Built module     : {0}' -f $ModuleDll)
Write-Output ('[Smoke] LowSpec window   : {0}x{1} windowed, screen percentage {2}%, pool {3} MB, FPS cap {4}' -f $ResX, $ResY, $ScreenPercentage, $TexturePoolMB, $FpsCap)
Write-Output ('[Smoke] Wall-clock limit : {0}s' -f $TimeoutSeconds)
Write-Output ('[Smoke] Planned command  : ' + (Format-Command -FilePath $editorExe -Arguments $plannedArgs))
Write-Output ''

if ($missing.Count -gt 0) {
    $label = if ($DryRun) { 'DryRun result' } else { 'Execution blocked' }
    Write-Output ('{0}: NOT READY - {1} required item(s) missing:' -f $label, $missing.Count)
    foreach ($item in $missing) {
        Write-Output ('  - ' + $item)
    }
    Write-Output '[Smoke] Nothing was created, installed, built, cached, or launched.'
    exit 2
}

if ($DryRun) {
    Write-Output '[Smoke] DryRun result: READY - engine, project, and built module found; nothing was launched.'
    exit 0
}

if (-not $AllowStandalone) {
    Write-Output '[Smoke] BLOCKED: actual standalone game/smoke launch requires explicit -AllowStandalone.'
    Write-Output '[Smoke] Preferred: Tools\OpenEditor.ps1 (same persistent editor) + Selected Viewport PIE / Live Coding when applicable.'
    Write-Output '[Smoke] Never auto-restart or close the editor. Nothing was created, built, cached, or launched.'
    exit 10
}

# ---------------------------------------------------------------------------
# 2. Create an isolated evidence directory and launch our own game process.
# ---------------------------------------------------------------------------
$runStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$runId = [Guid]::NewGuid().ToString('N').Substring(0, 8)
$runDir = Join-Path $ProjectRoot ('Saved\SmokeTests\smoke-' + $runStamp + '-' + $runId)
$logPath = Join-Path $runDir 'game.log'
$shotPath = Join-Path $runDir 'chaoge-smoke.png'
$summaryPath = Join-Path $runDir 'summary.json'

try {
    [void][System.IO.Directory]::CreateDirectory($runDir)
} catch {
    Write-Output ('[Smoke] ERROR: cannot create evidence directory: ' + $_.Exception.Message)
    exit 1
}

$launchArgs = @(
    $UProject
    '-game'
    '-windowed'
    "-ResX=$ResX"
    "-ResY=$ResY"
    '-NoSplash'
    '-unattended'
    "-ExecCmds=$execCommands"
    '-ThreeBodySmokeTest'
    "-ThreeBodySmokeOutDir=$runDir"
    "-AbsLog=$logPath"
)

# Read-only snapshot for reporting; these processes are never stopped or signaled.
$preExistingPids = @()
try {
    $preExistingPids = @(Get-Process -Name 'UnrealEditor', 'ThreeBody' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
} catch { }
if ($preExistingPids.Count -gt 0) {
    Write-Output ('[Smoke] Existing UnrealEditor/ThreeBody PIDs left untouched: ' + ($preExistingPids -join ', '))
}

$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
$proc = $null
$procStarted = $false
$ownedPid = $null
$timedOut = $false
$exitCode = $null
$launchError = $null

try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $editorExe
    $psi.Arguments = (($launchArgs | ForEach-Object { Format-Arg -Value $_ }) -join ' ')
    $psi.WorkingDirectory = $ProjectRoot
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $false

    $newProc = New-Object System.Diagnostics.Process
    $newProc.StartInfo = $psi
    [void]$newProc.Start()
    $proc = $newProc
    $procStarted = $true
    $ownedPid = $proc.Id
    Write-Output ('[Smoke] Started owned PID={0}; evidence dir: {1}' -f $ownedPid, $runDir)

    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while (-not $proc.HasExited) {
        if ([DateTime]::UtcNow -ge $deadline) {
            $timedOut = $true
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if (-not $timedOut) {
        try { $exitCode = $proc.ExitCode } catch { $exitCode = $null }
    }
} catch {
    $launchError = $_.Exception.Message
} finally {
    if ($procStarted -and $null -ne $proc) {
        if (-not $proc.HasExited) {
            Write-Output ('[Smoke] Cleaning up only owned PID={0} (graceful close, then kill if needed)...' -f $proc.Id)
            try { [void]$proc.CloseMainWindow() } catch { }
            $exitedGracefully = $false
            try { $exitedGracefully = $proc.WaitForExit(3000) } catch { }
            if (-not $exitedGracefully) {
                try { $proc.Kill() } catch { }
                try { [void]$proc.WaitForExit(5000) } catch { }
            }
        }
        try {
            if ($null -eq $exitCode -and $proc.HasExited) { $exitCode = $proc.ExitCode }
        } catch { }
        try { $proc.Dispose() } catch { }
    }
}
$stopwatch.Stop()
$durationSeconds = [Math]::Round($stopwatch.Elapsed.TotalSeconds, 2)

# ---------------------------------------------------------------------------
# 3. Independently verify log evidence and the screenshot artifact.
# ---------------------------------------------------------------------------
$logExists = Test-Path -LiteralPath $logPath -PathType Leaf
$logText = ''
if ($logExists) {
    try {
        $loaded = Get-Content -LiteralPath $logPath -Raw -Encoding UTF8 -ErrorAction Stop
        if ($null -ne $loaded) { $logText = [string]$loaded }
    } catch {
        $logText = ''
    }
}

$rhiName = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] RHI_NAME=(\S+) REAL_RHI=1 CAN_RENDER=1'
$vpWidth = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] VIEWPORT=(\d+)x(\d+) VIEWPORT_OK=1' -Group 1
$vpHeight = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] VIEWPORT=(\d+)x(\d+) VIEWPORT_OK=1' -Group 2
$levelName = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] LEVEL=(\S+) WORLD=\S+ LEVEL_LOADED=1'
$playerClass = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] PLAYER_CLASS=(\S+) PLAYER_SPAWNED=1 DIRECTOR_BUILT=1'
$hudClass = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] HUD_CLASS=(\S+) HUD_LOADED=1'
$moveText = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] MOVE_CHECK=PASS MOVE_DELTA_CM=([0-9]+(?:\.[0-9]+)?)'
$moveDelta = $null
if ($null -ne $moveText) {
    try {
        $moveDelta = [double]::Parse($moveText, [System.Globalization.CultureInfo]::InvariantCulture)
    } catch { $moveDelta = $null }
}
$shotMarker = Get-MatchValue -Text $logText -Pattern '\[ThreeBodySmoke\] SHOT_SAVED=(.+) SIZE=(\d+)' -Group 1

$checks = [ordered]@{}
$checks.launch_ok = [string]::IsNullOrEmpty($launchError)
$checks.no_timeout = (-not $timedOut)
$checks.exit_code_zero = ($null -ne $exitCode -and [int]$exitCode -eq 0)
$checks.log_exists = $logExists
$checks.rhi_real = ($null -ne $rhiName -and $rhiName.Length -gt 0 -and $rhiName -notmatch '(?i)null')
$checks.viewport_ok = ($null -ne $vpWidth -and $null -ne $vpHeight -and [int]$vpWidth -ge 640 -and [int]$vpHeight -ge 360)
$checks.level_loaded = ($null -ne $levelName -and $levelName.Length -gt 0)
$checks.player_spawned = ($null -ne $playerClass -and $playerClass -like '*ThreeBodyCharacter*')
$checks.hud_loaded = ($null -ne $hudClass -and $hudClass -eq 'ThreeBodyHUD')
$checks.player_moved = ($null -ne $moveDelta -and $moveDelta -ge 50.0)
$checks.result_pass_marker = [regex]::IsMatch($logText, '\[ThreeBodySmoke\] RESULT=PASS')
$checks.no_fail_marker = (-not [regex]::IsMatch($logText, '\[ThreeBodySmoke\] RESULT=FAIL'))
$checks.no_fatal_log = (-not [regex]::IsMatch($logText, '(?m)(Fatal error:|Unhandled Exception|Assertion failed:|LogThreeBody: Error:)'))

$shotExists = Test-Path -LiteralPath $shotPath -PathType Leaf
$shotLength = 0
$shotPng = $false
$shotWidth = 0
$shotHeight = 0
$distinctColors = 0
$brightSamples = 0
$meanLuminance = 0.0
$decodeError = $null

if ($shotExists) {
    try { $shotLength = (Get-Item -LiteralPath $shotPath).Length } catch { $shotLength = 0 }
    try {
        $bytes = [System.IO.File]::ReadAllBytes($shotPath)
        if ($bytes.Length -ge 8) {
            $shotPng = ($bytes[0] -eq 0x89 -and $bytes[1] -eq 0x50 -and $bytes[2] -eq 0x4E -and $bytes[3] -eq 0x47 -and
                        $bytes[4] -eq 0x0D -and $bytes[5] -eq 0x0A -and $bytes[6] -eq 0x1A -and $bytes[7] -eq 0x0A)
        }
        Add-Type -AssemblyName System.Drawing
        $bmp = New-Object -TypeName System.Drawing.Bitmap -ArgumentList $shotPath
        try {
            $shotWidth = [int]$bmp.Width
            $shotHeight = [int]$bmp.Height
            $colorSet = New-Object 'System.Collections.Generic.HashSet[int]'
            $lumSum = 0.0
            $samples = 0
            $bright = 0
            for ($gy = 0; $gy -lt 24; $gy++) {
                for ($gx = 0; $gx -lt 32; $gx++) {
                    $px = [int](($gx + 0.5) * $shotWidth / 32.0)
                    $py = [int](($gy + 0.5) * $shotHeight / 24.0)
                    if ($px -ge $shotWidth) { $px = $shotWidth - 1 }
                    if ($py -ge $shotHeight) { $py = $shotHeight - 1 }
                    $color = $bmp.GetPixel($px, $py)
                    $key = ([int]$color.R * 65536) + ([int]$color.G * 256) + [int]$color.B
                    [void]$colorSet.Add($key)
                    $lum = (0.2126 * [int]$color.R) + (0.7152 * [int]$color.G) + (0.0722 * [int]$color.B)
                    $lumSum += $lum
                    if ($lum -gt 8.0) { $bright++ }
                    $samples++
                }
            }
            $distinctColors = $colorSet.Count
            $brightSamples = $bright
            if ($samples -gt 0) { $meanLuminance = [Math]::Round($lumSum / $samples, 2) }
        } finally {
            if ($null -ne $bmp) { $bmp.Dispose() }
        }
    } catch {
        $decodeError = $_.Exception.Message
    }
}

$checks.screenshot_exists = ($shotExists -and $shotLength -ge 8192)
$checks.screenshot_logged = ($null -ne $shotMarker)
$checks.screenshot_png = $shotPng
$checks.screenshot_size = ($shotWidth -ge 640 -and $shotHeight -ge 360)
$checks.screenshot_nonblank = ($distinctColors -ge 32 -and $brightSamples -ge 24 -and $meanLuminance -gt 1.0)

$failedChecks = @($checks.Keys | Where-Object { -not $checks[$_] })
$passed = ($failedChecks.Count -eq 0)
$statusText = if ($passed) { 'PASS' } else { 'FAIL' }

$summary = [ordered]@{
    status = $statusText
    timestamp = (Get-Date).ToString('o')
    project = $ProjectRoot
    engineRoot = $selectedEngineRoot
    ownedPid = $ownedPid
    exitCode = $exitCode
    timedOut = $timedOut
    timeoutSeconds = $TimeoutSeconds
    durationSeconds = $durationSeconds
    launchError = $launchError
    checks = $checks
    rhi = $rhiName
    level = $levelName
    playerClass = $playerClass
    hudClass = $hudClass
    moveDeltaCm = $moveDelta
    screenshot = [ordered]@{
        path = $shotPath
        exists = $shotExists
        bytes = $shotLength
        pngSignature = $shotPng
        width = $shotWidth
        height = $shotHeight
        distinctSampleColors = $distinctColors
        brightSamples = $brightSamples
        meanLuminance = $meanLuminance
        decodeError = $decodeError
    }
    logPath = $logPath
    screenshotPath = $shotPath
}

try {
    ($summary | ConvertTo-Json -Depth 6) | Set-Content -LiteralPath $summaryPath -Encoding UTF8
} catch {
    Write-Output ('[Smoke] WARNING: cannot write summary.json: ' + $_.Exception.Message)
}

Write-Output ''
Write-Output ('[Smoke] RESULT: ' + $statusText)
Write-Output ('[Smoke] Duration: {0}s (limit {1}s, timedOut={2}, exitCode={3})' -f $durationSeconds, $TimeoutSeconds, $timedOut, $exitCode)
Write-Output ('[Smoke] Evidence: RHI={0}; level={1}; player={2}; hud={3}; moveDeltaCm={4}; screenshot={5}x{6}, colors={7}, meanLum={8}' -f $rhiName, $levelName, $playerClass, $hudClass, $moveDelta, $shotWidth, $shotHeight, $distinctColors, $meanLuminance)
if (-not $passed) {
    Write-Output '[Smoke] Failed checks:'
    foreach ($name in $failedChecks) {
        Write-Output ('  - ' + $name)
    }
    if ($null -ne $decodeError) {
        Write-Output ('[Smoke] Screenshot decode note: ' + $decodeError)
    }
}
Write-Output ('[Smoke] Log       : ' + $logPath)
Write-Output ('[Smoke] Screenshot: ' + $shotPath)
Write-Output ('[Smoke] Summary   : ' + $summaryPath)

if ($passed) { exit 0 }
if ($timedOut) { exit 4 }
if (-not [string]::IsNullOrEmpty($launchError)) { exit 1 }
exit 3
