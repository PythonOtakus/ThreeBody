# Offline inventory only. No editor connection, builds, source touches or log writes.
[CmdletBinding()]
param(
    [string]$Project = (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent),
    [string]$UbtLogs = (Join-Path $env:LOCALAPPDATA 'UnrealBuildTool'),
    [ValidateRange(1,500)][int]$Limit = 10
)
$ErrorActionPreference = 'Stop'
$Project = (Resolve-Path -LiteralPath $Project).Path
$history = Join-Path $Project 'Saved/ResidentReview/hot_reload'
if (Test-Path -LiteralPath $history) {
    foreach ($file in (Get-ChildItem -LiteralPath $history -Filter 'compile_*.json' -File | Sort-Object Name -Descending | Select-Object -First $Limit)) {
        try { $event = Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json }
        catch { Write-Warning "Unreadable record $($file.Name)"; continue }
        $message = [string]$event.toolResultText
        $kind = if ($message -match '^Result: Failure') { 'Failure' }
            elseif ($message -notmatch '^Result: Success') { 'Unknown' }
            elseif ($message -match '\blink\.exe\b') { 'Linked' }
            elseif ($message -match 'up.to.date|no changes') { 'NoChange' }
            else { 'OtherSuccess' }
        [pscustomobject]@{ Type='Editor'; Record=$file.Name; Result=$kind; Seconds=$event.compileElapsedSeconds; PID=$event.editorPid }
    }
}
if (Test-Path -LiteralPath $UbtLogs) {
    $count = 0
    foreach ($file in (Get-ChildItem -LiteralPath $UbtLogs -Filter 'Log*.txt' -File | Where-Object Name -Match '^Log(-backup-.*)?\.txt$' | Sort-Object LastWriteTime -Descending)) {
        $log = Get-Content -LiteralPath $file.FullName -Raw
        if (!$log -or $log -notmatch '(?im)^Command line:.*ThreeBodyEditor.*-LiveCoding\b') { continue }
        $units = @([regex]::Matches($log,'(?m)^\[\d+/\d+\] Compile \[x64\] ([^\r\n]+)') | ForEach-Object { $_.Groups[1].Value.Trim() })
        $duration = [regex]::Match($log,'Total time in Unreal Build Accelerator local executor: ([\d.]+) seconds')
        [pscustomobject]@{ Type='UBT'; Record=$file.Name; Written=$file.LastWriteTime; UbaSeconds=$duration.Groups[1].Value; Count=$units.Count; Units=$units }
        if (++$count -ge $Limit) { break }
    }
}
# Compare the ordinary build with its own compiler dependency list, never .lc.obj.
$objects = Join-Path $Project 'Intermediate/Build/Win64/x64/UnrealEditor/Development/ThreeBody'
if (!(Test-Path -LiteralPath $objects)) { Write-Warning 'No Win64 Development objects'; return }
foreach ($file in (Get-ChildItem -LiteralPath $objects -Filter '*.cpp.dep.json' -File)) {
    $unit = $file.Name -replace '\.dep\.json$',''
    $obj = Get-Item -LiteralPath (Join-Path $objects "$unit.obj") -ErrorAction SilentlyContinue
    $patch = Get-Item -LiteralPath (Join-Path $objects "$unit.lc.obj") -ErrorAction SilentlyContinue
    if (!$obj) { Write-Warning "Missing $unit.obj"; continue }
    try { $data = (Get-Content -LiteralPath $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json).Data }
    catch { Write-Warning "Unreadable dependencies for $unit"; continue }
    $newer = @()
    $missing = @()
    foreach ($path in (@($data.Source,$data.PCH) + @($data.Includes) | Sort-Object -Unique)) {
        if (!$path -or !$path.StartsWith($Project + '\',[StringComparison]::OrdinalIgnoreCase)) { continue }
        $dep = Get-Item -LiteralPath $path -ErrorAction SilentlyContinue
        if (!$dep) { $missing += $path }
        elseif ($dep.LastWriteTimeUtc -gt $obj.LastWriteTimeUtc) { $newer += $dep.Name }
    }
    [pscustomobject]@{ Type='Object'; Unit=$unit; Baseline=$obj.LastWriteTime; Patch=$patch.LastWriteTime; NewerLocal=$newer; MissingLocal=$missing }
}
