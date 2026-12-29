[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Execute,
    [switch]$Verify,
    [switch]$Rollback,
    [string]$Manifest = '',
    [string]$WorkspaceRoot = 'E:\Projects\ThreeBody',
    [ValidateRange(0, 86400)]
    [int]$QuietSeconds = 120,
    [switch]$IsolatedFixture,
    [switch]$HidePlan
)

# ThreeBody rename migration tool (ChaogeUE5 / Chaoge -> ThreeBody).
# Default and explicit -DryRun are read-only.
# Real execution is only allowed in the canonical repository root unless
# -IsolatedFixture is given for a synthetic fixture under temp/tool preview.
# All moves use PowerShell native Move-Item -LiteralPath after absolute-path
# containment checks. Existing files are never deleted; rewrites and rollbacks
# move originals/new files into backup/quarantine areas.

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
try { $OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$ExpectedRoot = 'E:\Projects\ThreeBody'
$ToolRel = 'Tools/RenameThreeBody'
$RunSchema = 'threebody-rename-manifest-v1'

# Mode resolution.
$mode = 'DryRun'
if ($Rollback) {
    if ($Execute -or $Verify) { Write-Host '[RenameThreeBody] ERROR: -Rollback cannot be combined with -Execute or -Verify.'; exit 2 }
    $mode = 'Rollback'
} elseif ($Verify) {
    if ($Execute) { Write-Host '[RenameThreeBody] ERROR: -Verify cannot be combined with -Execute.'; exit 2 }
    $mode = 'Verify'
} elseif ($Execute) {
    if ($DryRun) { Write-Host '[RenameThreeBody] ERROR: -Execute cannot be combined with -DryRun.'; exit 2 }
    $mode = 'Execute'
} else {
    $mode = 'DryRun'
    $DryRun = $true
}

$RootFull = [System.IO.Path]::GetFullPath($WorkspaceRoot).TrimEnd('\')
if (-not (Test-Path -LiteralPath $RootFull -PathType Container)) {
    Write-Host ("[RenameThreeBody] ERROR: workspace does not exist: {0}" -f $RootFull)
    exit 20
}
if ($IsolatedFixture) {
    if ([string]::Equals($RootFull, $ExpectedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-Host '[RenameThreeBody] ERROR: -IsolatedFixture must not target the real repository.'
        exit 2
    }
    $tempFull = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath()).TrimEnd('\')
    $toolSampleParent = [System.IO.Path]::GetFullPath((Join-Path $ExpectedRoot $ToolRel)).TrimEnd('\')
    $allowedSample = ($RootFull.StartsWith($tempFull + '\', [System.StringComparison]::OrdinalIgnoreCase)) -or
                     ($RootFull.StartsWith($toolSampleParent + '\', [System.StringComparison]::OrdinalIgnoreCase))
    if (-not $allowedSample) {
        Write-Host ("[RenameThreeBody] ERROR: isolated fixture must live under temp or {0}: {1}" -f $toolSampleParent, $RootFull)
        exit 2
    }
} else {
    if (-not [string]::Equals($RootFull, $ExpectedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        Write-Host ("[RenameThreeBody] ERROR: real workspace must be {0}; got {1}" -f $ExpectedRoot, $RootFull)
        exit 20
    }
}
$rootAttr = [System.IO.File]::GetAttributes($RootFull)
if (($rootAttr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
    Write-Host '[RenameThreeBody] ERROR: workspace root is a reparse point.'
    exit 20
}

$script:RunId = '__RUNID__'

function Normalize-Rel {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$RelPath)
    $n = ($RelPath -replace '\\', '/').Trim()
    while ($n.StartsWith('./')) { $n = $n.Substring(2) }
    return $n.Trim('/')
}

function Get-WorkspacePath {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    if ([string]::IsNullOrWhiteSpace($RelPath)) { throw 'empty relative path' }
    $norm = $RelPath -replace '/', '\'
    if ([System.IO.Path]::IsPathRooted($norm)) { throw ("path must be relative: {0}" -f $RelPath) }
    $segments = $norm.Split('\')
    foreach ($s in $segments) {
        if ($s -eq '' -or $s -eq '.' -or $s -eq '..') { throw ("illegal relative segment: {0}" -f $RelPath) }
    }
    $full = [System.IO.Path]::GetFullPath((Join-Path $RootFull $norm))
    $prefix = $RootFull + '\'
    if (-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw ("path escapes workspace: {0} -> {1}" -f $RelPath, $full)
    }
    return $full
}

function Get-RunRel {
    param([string]$RelPath)
    $n = Normalize-Rel $RelPath
    if ($n -ne '') { [void](Get-WorkspacePath $n) }
    return $n
}

function Assert-NoReparsePoint {
    param([Parameter(Mandatory = $true)][string]$FullPath)
    $target = [System.IO.Path]::GetFullPath($FullPath)
    if (-not ($target -ieq $RootFull -or $target.StartsWith($RootFull + '\', [System.StringComparison]::OrdinalIgnoreCase))) {
        throw ("reparse check outside workspace: {0}" -f $target)
    }
    $cur = $RootFull
    $rel = $target.Substring($RootFull.Length).TrimStart('\')
    if ($rel -ne '') {
        foreach ($seg in $rel.Split('\')) {
            $cur = Join-Path $cur $seg
            if (Test-Path -LiteralPath $cur) {
                $attr = [System.IO.File]::GetAttributes($cur)
                if (($attr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                    throw ("reparse point refused: {0}" -f $cur)
                }
            }
        }
    }
}

function Get-BytesSha256 {
    param([Parameter(Mandatory = $true)][byte[]]$Data)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($Data)) -replace '-', '').ToLowerInvariant()
    } finally { $sha.Dispose() }
}

function Get-FileSha256 {
    param([Parameter(Mandatory = $true)][string]$FullPath)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($FullPath)
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($stream)) -replace '-', '').ToLowerInvariant()
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
}

function Test-BytesEqual {
    param([byte[]]$A, [byte[]]$B)
    if ($A.Length -ne $B.Length) { return $false }
    for ($i = 0; $i -lt $A.Length; $i++) { if ($A[$i] -ne $B[$i]) { return $false } }
    return $true
}

function Read-Utf8Info {
    param([Parameter(Mandatory = $true)][string]$FullPath)
    $bytes = [System.IO.File]::ReadAllBytes($FullPath)
    if ($bytes.Length -ge 2 -and (($bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) -or ($bytes[0] -eq 0xFE -and $bytes[1] -eq 0xFF))) {
        throw ("UTF-16 file is not supported by this UTF-8 migration: {0}" -f $FullPath)
    }
    $hasBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    $text = if ($hasBom) { $utf8.GetString($bytes, 3, $bytes.Length - 3) } else { $utf8.GetString($bytes) }
    return [pscustomobject]@{
        Bytes = $bytes
        Text = $text
        HasBom = $hasBom
        Sha256 = (Get-BytesSha256 $bytes)
        Eol = $(if ($text.Contains("`r`n")) { "`r`n" } else { "`n" })
    }
}

function Convert-TextToBytes {
    param([Parameter(Mandatory = $true)][string]$Text, [bool]$HasBom = $false)
    $enc = New-Object System.Text.UTF8Encoding($HasBom)
    $body = $enc.GetBytes($Text)
    if ($HasBom) {
        $out = New-Object byte[] ($body.Length + 3)
        $out[0] = 0xEF; $out[1] = 0xBB; $out[2] = 0xBF
        [System.Array]::Copy($body, 0, $out, 3, $body.Length)
        return $out
    }
    return $body
}

# ---------------------------------------------------------------------------
# Text rewrite rules
# ---------------------------------------------------------------------------

# Protected spans: original asset package paths, asset names, and the data
# constant CHAOGE_BOUNDS used by the untouched Web data source.
$script:ProtectedPattern = @'
(?:/Game|Content|Saved[\\/]Autosaves[\\/]Game)[\\/]Chaoge[A-Za-z0-9_./\\-]*|\b[A-Za-z0-9]+_Chaoge[A-Za-z0-9_]*\b|\bCHAOGE_BOUNDS\b
'@.Trim()
$script:ProtectedRegex = New-Object System.Text.RegularExpressions.Regex($script:ProtectedPattern)

function Convert-UnprotectedText {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Text)
    if ($Text.Length -eq 0) { return $Text }
    $sb = New-Object System.Text.StringBuilder
    $pos = 0
    foreach ($m in $script:ProtectedRegex.Matches($Text)) {
        if ($m.Index -gt $pos) {
            $chunk = $Text.Substring($pos, $m.Index - $pos)
            $chunk = $chunk.Replace('ChaogeUE5', 'ThreeBody')
            $chunk = $chunk.Replace('Chaoge', 'ThreeBody')
            $chunk = $chunk.Replace('CHAOGEUE5', 'THREEBODY')
            $chunk = $chunk.Replace('CHAOGE_BO_', 'THREEBODY_BO_')
            [void]$sb.Append($chunk)
        }
        [void]$sb.Append($m.Value)
        $pos = $m.Index + $m.Length
    }
    if ($pos -lt $Text.Length) {
        $chunk = $Text.Substring($pos)
        $chunk = $chunk.Replace('ChaogeUE5', 'ThreeBody')
        $chunk = $chunk.Replace('Chaoge', 'ThreeBody')
        $chunk = $chunk.Replace('CHAOGEUE5', 'THREEBODY')
        $chunk = $chunk.Replace('CHAOGE_BO_', 'THREEBODY_BO_')
        [void]$sb.Append($chunk)
    }
    return $sb.ToString()
}

function Add-CoreRedirectLines {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$Text, [string]$Where = 'DefaultEngine.ini')
    if ([regex]::IsMatch($Text, '(?m)^[ \t]*\[CoreRedirects\][ \t]*\r?$')) {
        throw ("{0} already has a [CoreRedirects] section; refusing to duplicate." -f $Where)
    }
    $nl = if ($Text.Contains("`r`n")) { "`r`n" } else { "`n" }
    $activeLines = @(
        '+ActiveGameNameRedirects=(OldGameName="ChaogeUE5",NewGameName="/Script/ThreeBody")',
        '+ActiveGameNameRedirects=(OldGameName="/Script/ChaogeUE5",NewGameName="/Script/ThreeBody")'
    )
    $engineHeader = [regex]::Match($Text, '(?m)^[ \t]*\[/Script/Engine\.Engine\][ \t]*\r?$')
    if (-not $engineHeader.Success) { throw ("{0} has no [/Script/Engine.Engine] section." -f $Where) }
    $insertAt = $engineHeader.Index + $engineHeader.Length
    if ($insertAt -lt $Text.Length -and $Text[$insertAt] -eq "`n") { $insertAt++ }
    $Text = $Text.Insert($insertAt, (($activeLines -join $nl) + $nl))

    $pairs = @(
        @('ChaogeCharacter', 'ThreeBodyCharacter'),
        @('ChaogeFireFXActor', 'ThreeBodyFireFXActor'),
        @('ChaogeGameMode', 'ThreeBodyGameMode'),
        @('ChaogeHUD', 'ThreeBodyHUD'),
        @('ChaogePlayerController', 'ThreeBodyPlayerController'),
        @('ChaogeWorldDirector', 'ThreeBodyWorldDirector'),
        @('ChaogeHeroAppearance', 'ThreeBodyHeroAppearance')
    )
    $redirectLines = New-Object System.Collections.ArrayList
    foreach ($p in $pairs) {
        [void]$redirectLines.Add(('+ClassRedirects=(OldName="/Script/ChaogeUE5.{0}",NewName="/Script/ThreeBody.{1}")' -f $p[0], $p[1]))
    }
    [void]$redirectLines.Add('+ClassRedirects=(OldName="/Script/UnrealSharp.ChaogeFireRulesBridge_C",NewName="/Script/UnrealSharp.ThreeBodyFireRulesBridge_C")')
    [void]$redirectLines.Add('+PackageRedirects=(OldName="/Script/ChaogeUE5",NewName="/Script/ThreeBody")')
    if (-not $Text.EndsWith("`n")) { $Text += $nl }
    $block = @('[CoreRedirects]', '; Compatibility redirects for existing assets; old names are retained only in redirect keys.') + @($redirectLines.ToArray())
    $Text += $nl + ($block -join $nl) + $nl
    return $Text
}

function Remove-AllowedRedirectLines {
    param([string]$Text)
    $lines = $Text -split "`n"
    $out = New-Object System.Collections.ArrayList
    foreach ($line in $lines) {
        $raw = $line.TrimEnd("`r")
        if ($raw -match '^\s*\+\s*(ClassRedirects|PackageRedirects)=.*OldName="/Script/(ChaogeUE5|UnrealSharp\.Chaoge)') { continue }
        if ($raw -match '^\s*\+\s*ActiveGameNameRedirects=.*OldGameName="(/Script/)?ChaogeUE5"') { continue }
        [void]$out.Add($line)
    }
    return ($out.ToArray() -join "`n")
}

function Replace-ExactCount {
    param([string]$Text, [string]$Old, [string]$New, [int]$Expected, [string]$Where)
    $count = 0
    $pos = 0
    $sb = New-Object System.Text.StringBuilder
    while ($true) {
        $idx = $Text.IndexOf($Old, $pos, [System.StringComparison]::Ordinal)
        if ($idx -lt 0) { break }
        [void]$sb.Append($Text, $pos, $idx - $pos)
        [void]$sb.Append($New)
        $pos = $idx + $Old.Length
        $count++
    }
    [void]$sb.Append($Text, $pos, $Text.Length - $pos)
    if ($count -ne $Expected) {
        throw ("{0}: expected {1} occurrence(s) of hash/token, found {2}." -f $Where, $Expected, $count)
    }
    return $sb.ToString()
}

# ---------------------------------------------------------------------------
# Process / quiet-window environment checks (read-only)
# ---------------------------------------------------------------------------

function Get-EnvironmentBlockers {
    param([int]$Seconds)
    $blockers = New-Object System.Collections.ArrayList
    $procNames = @('UnrealEditor', 'UnrealEditor-Cmd', 'UnrealEditor-Win64-DebugGame', 'UnrealEditor-Win64-Debug',
                   'ChaogeUE5', 'ThreeBody', 'UnrealBuildTool', 'UnrealPak', 'ShaderCompileWorker',
                   'UnrealVersionSelector', 'AutomationTool', 'UnrealLaunchDaemon', 'LiveCodingConsole')
    foreach ($n in $procNames) {
        foreach ($p in @(Get-Process -Name $n -ErrorAction SilentlyContinue)) {
            [void]$blockers.Add(("process running: {0} PID={1}" -f $n, $p.Id))
        }
    }
    try {
        $all = @(Get-CimInstance Win32_Process -ErrorAction Stop)
        $byId = @{}
        foreach ($p in $all) { $byId[[int]$p.ProcessId] = $p }
        $selfChain = New-Object 'System.Collections.Generic.HashSet[int]'
        $walk = [int]$PID
        $guard = 0
        while ($byId.ContainsKey($walk) -and $guard -lt 64) {
            if (-not $selfChain.Add($walk)) { break }
            $ppid = [int]$byId[$walk].ParentProcessId
            if ($ppid -le 0) { break }
            $walk = $ppid
            $guard++
        }
        foreach ($p in $all) {
            $procId = [int]$p.ProcessId
            if ($selfChain.Contains($procId)) { continue }
            $name = [string]$p.Name
            $cmd = [string]$p.CommandLine
            if ([string]::IsNullOrEmpty($cmd)) { continue }
            if ($name -match '^(dotnet|MSBuild|cl|link|VBCSCompiler)\.exe$') {
                $low = $cmd.ToLowerInvariant()
                if ($low.Contains('e:\projects\threebody') -or $low.Contains('chaogeue5') -or $low.Contains('threebody.uproject')) {
                    [void]$blockers.Add(("build process running: {0} PID={1}" -f $name, $procId))
                }
            } elseif ($name -match '^(powershell|pwsh)\.exe$' -and $cmd -match '(?i)(?:-File\s+|&\s*)["'']?[^"''\r\n]*Rename-ThreeBody\.ps1' -and $cmd -notmatch '(?i)opencode') {
                [void]$blockers.Add(("another migration script running: {0} PID={1}" -f $name, $procId))
            }
        }
    } catch {
        [void]$blockers.Add(("cannot inspect process command lines: {0}" -f $_.Exception.Message))
    }
    if ($Seconds -gt 0) {
        $cutoff = [DateTime]::UtcNow.AddSeconds(-$Seconds)
        $recent = New-Object System.Collections.ArrayList
        $files = @(Get-ChildItem -LiteralPath $RootFull -Recurse -Force -File -ErrorAction SilentlyContinue)
        foreach ($f in $files) {
            $rel = $f.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if ($rel -match '(?i)^\.git/') { continue }
            if ($rel -match '(?i)^Tools/RenameThreeBody/') { continue }
            if ($f.LastWriteTimeUtc -gt $cutoff) {
                [void]$recent.Add([pscustomobject]@{ Rel = $rel; Utc = $f.LastWriteTimeUtc })
            }
        }
        $shown = 0
        foreach ($r in @($recent | Sort-Object Utc -Descending | Select-Object -First 8)) {
            [void]$blockers.Add(("recent write within {0}s: {1} at {2:yyyy-MM-dd HH:mm:ss}Z" -f $Seconds, $r.Rel, $r.Utc))
            $shown++
        }
        if ($recent.Count -gt $shown) {
            [void]$blockers.Add(("... and {0} more recent file write(s) in {1}s quiet window" -f ($recent.Count - $shown), $Seconds))
        }
    }
    return @($blockers.ToArray())
}

# ---------------------------------------------------------------------------
# Name rules / classification
# ---------------------------------------------------------------------------

function Get-RenamedLeaf {
    param([string]$Name)
    if ([string]::IsNullOrEmpty($Name)) { return $Name }
    if ($Name.Contains('ChaogeUE5')) { $Name = $Name.Replace('ChaogeUE5', 'ThreeBody') }
    if ($Name.StartsWith('Chaoge', [System.StringComparison]::Ordinal)) { $Name = 'ThreeBody' + $Name.Substring(6) }
    return $Name
}

function Test-LeafNeedsRename {
    param([string]$Name)
    return ($Name.Contains('ChaogeUE5') -or $Name.StartsWith('Chaoge', [System.StringComparison]::Ordinal))
}

function Convert-RenamePath {
    param([string]$RelPath)
    $n = Normalize-Rel $RelPath
    if ($n -eq '') { return '' }
    $parts = $n.Split('/')
    $newParts = @()
    foreach ($p in $parts) { $newParts += (Get-RenamedLeaf $p) }
    return ($newParts -join '/')
}

function Test-TextExtension {
    param([string]$Path)
    $ext = ([System.IO.Path]::GetExtension($Path)).ToLowerInvariant()
    return ($ext -in @('.ps1', '.psm1', '.py', '.cjs', '.js', '.json', '.cs', '.cpp', '.h', '.inl',
                        '.csproj', '.sln', '.uproject', '.ini', '.md', '.txt', '.bat', '.cmd', '.xml', '.props', '.targets'))
}

function Test-IsUnderAny {
    param([string]$Rel, [string[]]$Prefixes)
    $r = Normalize-Rel $Rel
    foreach ($pre in @($Prefixes)) {
        $p = Normalize-Rel $pre
        if ($r -ieq $p -or $r.StartsWith($p + '/', [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

# ---------------------------------------------------------------------------
# Virtual plan (read-only simulation; no filesystem writes)
# ---------------------------------------------------------------------------

$script:VPlan = New-Object System.Collections.ArrayList
$script:PlanOps = New-Object System.Collections.ArrayList

function Test-VirtualExists {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    $cur = Normalize-Rel $RelPath
    for ($i = $script:VPlan.Count - 1; $i -ge 0; $i--) {
        $p = $script:VPlan[$i]
        if ($p.op -eq 'move') {
            if ($cur -ieq $p.dst -or $cur.StartsWith($p.dst + '/', [System.StringComparison]::OrdinalIgnoreCase)) {
                $cur = $p.src + $cur.Substring($p.dst.Length)
            } elseif ($cur -ieq $p.src -or $cur.StartsWith($p.src + '/', [System.StringComparison]::OrdinalIgnoreCase)) {
                return $false
            }
        } elseif ($p.op -eq 'create') {
            if ($cur -ieq $p.dst) { return $true }
        }
    }
    $full = Get-WorkspacePath $cur
    return (Test-Path -LiteralPath $full)
}

function Add-PlanMoveOp {
    param(
        [Parameter(Mandatory = $true)][string]$Src,
        [Parameter(Mandatory = $true)][string]$Dst,
        [Parameter(Mandatory = $true)][ValidateSet('file', 'dir')][string]$Kind,
        [string]$ExpectedSha = '',
        [string]$Label = ''
    )
    $src = Normalize-Rel $Src
    $dst = Normalize-Rel $Dst
    [void](Get-WorkspacePath $src)
    [void](Get-WorkspacePath $dst)
    if (-not (Test-VirtualExists $src)) { throw ("PLAN: move source does not exist (virtual): {0}" -f $src) }
    if (Test-VirtualExists $dst) { throw ("PLAN CONFLICT: destination already exists (virtual): {0}" -f $dst) }
    $op = [pscustomobject]@{
        op = 'move'; src = $src; dst = $dst; kind = $Kind; expectedSha = $ExpectedSha; label = $Label
    }
    [void]$script:VPlan.Add($op)
    [void]$script:PlanOps.Add($op)
    return $op
}

function Add-PlanCreateFile {
    param(
        [Parameter(Mandatory = $true)][string]$Dst,
        [Parameter(Mandatory = $true)][byte[]]$Data,
        [string]$Label = ''
    )
    $dst = Normalize-Rel $Dst
    [void](Get-WorkspacePath $dst)
    if (Test-VirtualExists $dst) { throw ("PLAN CONFLICT: create target exists (virtual): {0}" -f $dst) }
    $op = [pscustomobject]@{
        op = 'create'; dst = $dst; kind = 'file'; data = $Data; sha256 = (Get-BytesSha256 $Data); bytes = $Data.Length; label = $Label
    }
    [void]$script:VPlan.Add($op)
    [void]$script:PlanOps.Add($op)
    return $op
}

# ---------------------------------------------------------------------------
# Active text file discovery
# ---------------------------------------------------------------------------

$script:ActiveDocs = @(
    'docs/UE5/LowSpec.md',
    'docs/UE5/SmokeTest.md',
    'docs/UE5/DATA_FORMAT.md',
    'docs/UE5/CAST_REFERENCE.md',
    'docs/UE5/FAB_SCENE.md'
)

$script:StageTopFiles = @(
    'Stage/CSharp/Activate-UnrealSharp.ps1',
    'Stage/CSharp/Build-Rules.ps1',
    'Stage/CSharp/OpenEditor-WithUnrealSharp.ps1',
    'Stage/CSharp/README.md'
)

function Add-CandidateIfText {
    param($List, $Seen, [string]$FullPath, [string]$OrigRel, [string]$FinalRel, [string]$Role)
    if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) { return }
    if (-not (Test-TextExtension $FullPath)) { return }
    $key = $OrigRel.ToLowerInvariant()
    if ($Seen.ContainsKey($key)) { return }
    $Seen[$key] = $true
    [void]$List.Add([pscustomobject]@{ FullPath = $FullPath; OrigRel = $OrigRel; FinalRel = $FinalRel; Role = $Role })
}

function Get-RewriteCandidates {
    param([switch]$PostMigration)
    $list = New-Object System.Collections.ArrayList
    $seen = @{}
    if ($PostMigration) {
        $rootUp = 'ThreeBody.uproject'
        Add-CandidateIfText $list $seen (Join-Path $RootFull $rootUp) $rootUp $rootUp 'uproject'
    } else {
        Add-CandidateIfText $list $seen (Join-Path $RootFull 'ChaogeUE5.uproject') 'ChaogeUE5.uproject' 'ThreeBody.uproject' 'uproject'
    }
    foreach ($f in @('AGENTS.md', 'README.md', '.gitignore')) {
        Add-CandidateIfText $list $seen (Join-Path $RootFull $f) $f $f 'root-doc'
    }
    foreach ($d in @('Config')) {
        $fullDir = Join-Path $RootFull $d
        if (Test-Path -LiteralPath $fullDir -PathType Container) {
            foreach ($fi in @(Get-ChildItem -LiteralPath $fullDir -Recurse -File -Force | Sort-Object FullName)) {
                $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
                Add-CandidateIfText $list $seen $fi.FullName $rel $rel 'config'
            }
        }
    }
    foreach ($doc in $script:ActiveDocs) {
        Add-CandidateIfText $list $seen (Join-Path $RootFull $doc) $doc $doc 'active-doc'
    }
    foreach ($f in $script:StageTopFiles) {
        Add-CandidateIfText $list $seen (Join-Path $RootFull $f) $f $f 'stage-active'
    }

    $scanDirs = @('Source', 'Script', 'Tools', 'Stage/CSharp/Overlay', 'Stage/CSharp/Source')
    $isoPrefixes = @(
        'Script/ChaogeUE5.RuntimeGlue', 'Script/bin', 'Script/obj',
        'Stage/CSharp/Source/ChaogeFireRules/bin', 'Stage/CSharp/Source/ChaogeFireRules/obj',
        'Stage/CSharp/Source/ChaogeFireRules.Tests/bin', 'Stage/CSharp/Source/ChaogeFireRules.Tests/obj'
    )
    if ($PostMigration) {
        $isoPrefixes += @('Script/ThreeBody.RuntimeGlue', 'Script/ManagedThreeBody.sln', 'Script/ManagedThreeBody.sln.projects.json',
                           'Stage/CSharp/Source/ThreeBodyFireRules/bin', 'Stage/CSharp/Source/ThreeBodyFireRules/obj',
                           'Stage/CSharp/Source/ThreeBodyFireRules.Tests/bin', 'Stage/CSharp/Source/ThreeBodyFireRules.Tests/obj')
    } else {
        $isoPrefixes += @('Script/ManagedChaogeUE5.sln', 'Script/ManagedChaogeUE5.sln.projects.json')
    }
    $toolExcluded = @('Tools/Relocate', 'Tools/RenameThreeBody')
    foreach ($scan in $scanDirs) {
        $fullScan = Join-Path $RootFull $scan
        if (-not (Test-Path -LiteralPath $fullScan -PathType Container)) { continue }
        foreach ($fi in @(Get-ChildItem -LiteralPath $fullScan -Recurse -File -Force -ErrorAction SilentlyContinue | Sort-Object FullName)) {
            $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if (Test-IsUnderAny $rel $isoPrefixes) { continue }
            if ($rel -match '(?i)(^|/)__pycache__/') { continue }
            if (Test-IsUnderAny $rel $toolExcluded) { continue }
            if ($PostMigration) {
                if ($rel -match '(?i)^Script/(bin|obj)/') { continue }
                $final = $rel
                if ($scan -in @('Source', 'Script', 'Tools', 'Stage/CSharp/Overlay', 'Stage/CSharp/Source')) { $final = $rel }
            } else {
                $final = $rel
                if ($scan -in @('Source', 'Script', 'Tools', 'Stage/CSharp/Overlay', 'Stage/CSharp/Source')) {
                    $final = Convert-RenamePath $rel
                }
            }
            $role = 'source'
            if ($scan -eq 'Tools') { $role = 'tool' }
            if ($scan -eq 'Script') { $role = 'script' }
            if ($scan -like 'Stage/*') { $role = 'stage-overlay' }
            if ($scan -eq 'Source') { $role = 'source' }
            Add-CandidateIfText $list $seen $fi.FullName $rel $final $role
        }
    }
    return @($list.ToArray() | Sort-Object FinalRel)
}

function Get-IsolationRelativePaths {
    $dirs = New-Object System.Collections.ArrayList
    $files = New-Object System.Collections.ArrayList
    $dirCandidates = @(
        'Script/ChaogeUE5.RuntimeGlue', 'Script/bin', 'Script/obj',
        'Stage/CSharp/Source/ChaogeFireRules/bin', 'Stage/CSharp/Source/ChaogeFireRules/obj',
        'Stage/CSharp/Source/ChaogeFireRules.Tests/bin', 'Stage/CSharp/Source/ChaogeFireRules.Tests/obj',
        'Intermediate/Build/Win64/ChaogeUE5Editor',
        'Intermediate/Build/Win64/x64/ChaogeUE5Editor',
        'Intermediate/Build/Win64/UnrealEditor/Inc/ChaogeUE5',
        'Intermediate/Build/Win64/x64/UnrealEditor/Development/ChaogeUE5',
        'Intermediate/UnrealSharp/UHT/Editor/ChaogeUE5',
        'Intermediate/UnrealSharp/Build'
    )
    foreach ($d in $dirCandidates) {
        $full = Join-Path $RootFull ($d -replace '/', '\')
        if (Test-Path -LiteralPath $full -PathType Container) { [void]$dirs.Add($d) }
    }
    $fileCandidates = @(
        'Script/ManagedChaogeUE5.sln', 'Script/ManagedChaogeUE5.sln.projects.json',
        'Binaries/Win64/UnrealEditor.modules', 'Binaries/Win64/UnrealEditor.uclasses'
    )
    foreach ($f in $fileCandidates) {
        $full = Join-Path $RootFull ($f -replace '/', '\')
        if (Test-Path -LiteralPath $full -PathType Leaf) { [void]$files.Add($f) }
    }
    $binWin = Join-Path $RootFull 'Binaries\Win64'
    if (Test-Path -LiteralPath $binWin -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $binWin -File -Force | Where-Object { $_.Name -like '*ChaogeUE5*' } | Sort-Object Name)) {
            [void]$files.Add('Binaries/Win64/' + $fi.Name)
        }
    }
    $managed = Join-Path $RootFull 'Binaries\Managed\net10.0'
    if (Test-Path -LiteralPath $managed -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $managed -File -Force | Where-Object {
                    $_.Name -like 'ChaogeGameplay.*' -or $_.Name -like 'ChaogeUE5.*' -or
                    $_.Name -like 'ChaogeUE5.RuntimeGlue.*' -or $_.Name -eq 'GlueCode.LoadOrder.json' -or
                    $_.Name -eq 'UserCode.LoadOrder.json'
                } | Sort-Object Name)) {
            [void]$files.Add('Binaries/Managed/net10.0/' + $fi.Name)
        }
    }
    $rulesDir = Join-Path $RootFull 'Intermediate\Build\BuildRules'
    if (Test-Path -LiteralPath $rulesDir -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $rulesDir -File -Force | Where-Object { $_.Name -like 'ChaogeUE5*' } | Sort-Object Name)) {
            [void]$files.Add('Intermediate/Build/BuildRules/' + $fi.Name)
        }
    }
    $seenFiles = @{}
    $uniqueFiles = New-Object System.Collections.ArrayList
    foreach ($f in $files) {
        if (-not $seenFiles.ContainsKey($f.ToLowerInvariant())) {
            $seenFiles[$f.ToLowerInvariant()] = $true
            [void]$uniqueFiles.Add($f)
        }
    }
    return [pscustomobject]@{ Dirs = @($dirs.ToArray()); Files = @($uniqueFiles.ToArray()) }
}

# ---------------------------------------------------------------------------
# Plan builder (pure read-only, computes new bytes in memory)
# ---------------------------------------------------------------------------

function Build-MigrationPlan {
    param([Parameter(Mandatory = $true)][string]$RunId)
    $errors = New-Object System.Collections.ArrayList
    $script:VPlan = New-Object System.Collections.ArrayList
    $script:PlanOps = New-Object System.Collections.ArrayList

    $requiredFiles = @(
        'ChaogeUE5.uproject', 'Config/DefaultEngine.ini', 'Config/DefaultGame.ini',
        'Source/ChaogeUE5/ChaogeUE5.Build.cs', 'Source/ChaogeUE5/ChaogeUE5.h', 'Source/ChaogeUE5/ChaogeUE5.cpp',
        'Source/ChaogeUE5.Target.cs', 'Source/ChaogeUE5Editor.Target.cs',
        'Source/ChaogeUE5/Generated/ChaogeWorldData.h', 'Source/ChaogeUE5/Generated/ChaogeWorldData.cpp',
        'Script/ChaogeGameplay.csproj', 'Script/ChaogeFireRulesBridge.cs',
        'Tools/export_chaoge.cjs', 'Tools/verify_data.cjs', 'Tools/verify_ue_static.py', 'Tools/export-summary.json',
        'Content/Data/chaoge-world.json', 'Content/Data/chaoge-terrain.bin', 'Web/js/chaoge-data.js',
        'Stage/CSharp/Overlay/ChaogeUE5.uproject', 'Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj',
        'Stage/CSharp/Overlay/Script/ChaogeFireRulesBridge.cs',
        'Stage/CSharp/Overlay/Source/ChaogeUE5/ChaogeUE5.Build.cs',
        'Stage/CSharp/Source/ChaogeFireRules/ChaogeFireRules.csproj',
        'Stage/CSharp/Source/ChaogeFireRules.Tests/ChaogeFireRules.Tests.csproj'
    )
    foreach ($rel in $requiredFiles) {
        $p = Join-Path $RootFull ($rel -replace '/', '\')
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { [void]$errors.Add(("required input missing: {0}" -f $rel)) }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $RootFull 'Content\Chaoge') -PathType Container)) {
        [void]$errors.Add('required protected asset directory missing: Content/Chaoge')
    }
    if ($errors.Count -gt 0) {
        return [pscustomobject]@{ Errors = @($errors.ToArray()); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
    }
    if (Test-Path -LiteralPath (Join-Path $RootFull 'ThreeBody.uproject')) {
        [void]$errors.Add('target ThreeBody.uproject already exists (already migrated or user conflict)')
    }
    if (Test-Path -LiteralPath (Join-Path $RootFull 'Source\ThreeBody')) {
        [void]$errors.Add('target Source/ThreeBody already exists (already migrated or user conflict)')
    }
    $enginePath = Join-Path $RootFull 'Config\DefaultEngine.ini'
    $engineInfo = Read-Utf8Info $enginePath
    if ([regex]::IsMatch($engineInfo.Text, '(?m)^[ \t]*\[CoreRedirects\][ \t]*\r?$')) {
        [void]$errors.Add('Config/DefaultEngine.ini already contains [CoreRedirects]')
    }
    if ($errors.Count -gt 0) {
        return [pscustomobject]@{ Errors = @($errors.ToArray()); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
    }

    $backupPrefix = "Tools/RenameThreeBody/backups/$RunId"

    # Isolation moves happen before any rename so old generated artifacts never
    # live in renamed/active paths.
    $iso = Get-IsolationRelativePaths
    $isolated = New-Object System.Collections.ArrayList
    foreach ($d in @($iso.Dirs)) {
        $full = Get-WorkspacePath $d
        Assert-NoReparsePoint $full
        $dst = "$backupPrefix/isolated/$d"
        $op = Add-PlanMoveOp -Src $d -Dst $dst -Kind 'dir' -Label 'isolate-generated-dir'
        [void]$isolated.Add([pscustomobject]@{ Path = $d; Kind = 'dir'; Backup = $dst })
    }
    foreach ($f in @($iso.Files)) {
        $full = Get-WorkspacePath $f
        Assert-NoReparsePoint $full
        $dst = "$backupPrefix/isolated/$f"
        $op = Add-PlanMoveOp -Src $f -Dst $dst -Kind 'file' -ExpectedSha (Get-FileSha256 $full) -Label 'isolate-generated-file'
        [void]$isolated.Add([pscustomobject]@{ Path = $f; Kind = 'file'; Backup = $dst })
    }
    $isoPrefixes = @()
    foreach ($d in @($iso.Dirs)) { $isoPrefixes += $d }
    foreach ($f in @($iso.Files)) { $isoPrefixes += $f }

    # Rename directories parent-first in eligible roots.
    $renameRoots = @('Source', 'Script', 'Tools', 'Stage/CSharp/Overlay', 'Stage/CSharp/Source')
    $dirsToRename = New-Object System.Collections.ArrayList
    $filesToRename = New-Object System.Collections.ArrayList
    foreach ($rr in $renameRoots) {
        $fullRoot = Join-Path $RootFull ($rr -replace '/', '\')
        if (-not (Test-Path -LiteralPath $fullRoot -PathType Container)) { continue }
        foreach ($di in @(Get-ChildItem -LiteralPath $fullRoot -Recurse -Directory -Force -ErrorAction SilentlyContinue)) {
            $rel = $di.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if (Test-IsUnderAny $rel $isoPrefixes) { continue }
            if ($rel -match '(?i)(^|/)__pycache__($|/)') { continue }
            if (Test-IsUnderAny $rel @('Tools/Relocate', 'Tools/RenameThreeBody')) { continue }
            $leaf = ($rel -split '/')[-1]
            if (-not (Test-LeafNeedsRename $leaf)) { continue }
            $depth = ($rel -split '/').Count
            [void]$dirsToRename.Add([pscustomobject]@{ Rel = $rel; Depth = $depth; Leaf = $leaf })
        }
        foreach ($fi in @(Get-ChildItem -LiteralPath $fullRoot -Recurse -File -Force -ErrorAction SilentlyContinue)) {
            $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if (Test-IsUnderAny $rel $isoPrefixes) { continue }
            if ($rel -match '(?i)(^|/)__pycache__($|/)') { continue }
            if (Test-IsUnderAny $rel @('Tools/Relocate', 'Tools/RenameThreeBody')) { continue }
            if ($rr -eq 'Script' -and $rel -match '^Script/ManagedChaogeUE5\.sln(\.projects\.json)?$') { continue }
            if ($rr -eq 'Stage/CSharp/Source' -and $rel -match '(?i)/bin/|/obj/') { continue }
            $leaf = ($rel -split '/')[-1]
            if (-not (Test-LeafNeedsRename $leaf)) { continue }
            [void]$filesToRename.Add([pscustomobject]@{ OrigRel = $rel; Leaf = $leaf })
        }
    }
    foreach ($d in @($dirsToRename.ToArray() | Sort-Object Depth, Rel)) {
        $parentOld = ($d.Rel -split '/')
        if ($parentOld.Count -gt 1) { $parentOld = ($parentOld[0..($parentOld.Count - 2)] -join '/') } else { $parentOld = '' }
        $parentNew = if ($parentOld -eq '') { '' } else { Convert-RenamePath $parentOld }
        $src = if ($parentNew -eq '') { $d.Leaf } else { "$parentNew/$($d.Leaf)" }
        $dstLeaf = Get-RenamedLeaf $d.Leaf
        $dst = if ($parentNew -eq '') { $dstLeaf } else { "$parentNew/$dstLeaf" }
        [void](Add-PlanMoveOp -Src $src -Dst $dst -Kind 'dir' -Label 'rename-dir')
    }
    foreach ($f in @($filesToRename.ToArray() | Sort-Object OrigRel)) {
        $origParts = $f.OrigRel -split '/'
        $dirOld = if ($origParts.Count -gt 1) { ($origParts[0..($origParts.Count - 2)] -join '/') } else { '' }
        $newDir = if ($dirOld -eq '') { '' } else { Convert-RenamePath $dirOld }
        $src = if ($newDir -eq '') { $f.Leaf } else { "$newDir/$($f.Leaf)" }
        $dst = if ($newDir -eq '') { (Get-RenamedLeaf $f.Leaf) } else { "$newDir/$(Get-RenamedLeaf $f.Leaf)" }
        $origFull = Get-WorkspacePath $f.OrigRel
        $sha = Get-FileSha256 $origFull
        [void](Add-PlanMoveOp -Src $src -Dst $dst -Kind 'file' -ExpectedSha $sha -Label 'rename-file')
    }
    $rootUpFull = Join-Path $RootFull 'ChaogeUE5.uproject'
    [void](Add-PlanMoveOp -Src 'ChaogeUE5.uproject' -Dst 'ThreeBody.uproject' -Kind 'file' -ExpectedSha (Get-FileSha256 $rootUpFull) -Label 'rename-file')

    # Compute rewrite content in memory. Export script first because generated
    # data JSON / summary hashes track its bytes.
    $candidates = @(Get-RewriteCandidates)
    $exporterCand = $candidates | Where-Object { $_.OrigRel -eq 'Tools/export_chaoge.cjs' } | Select-Object -First 1
    if ($null -eq $exporterCand) {
        [void]$errors.Add('rewrite candidate missing: Tools/export_chaoge.cjs')
        return [pscustomobject]@{ Errors = @($errors.ToArray()); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
    }
    $oldExporterInfo = Read-Utf8Info (Get-WorkspacePath 'Tools/export_chaoge.cjs')
    $oldExporterSha = $oldExporterInfo.Sha256
    $newExporterText = Convert-UnprotectedText $oldExporterInfo.Text
    $newExporterBytes = Convert-TextToBytes -Text $newExporterText -HasBom $oldExporterInfo.HasBom
    $newExporterSha = Get-BytesSha256 $newExporterBytes

    $worldJsonInfo = Read-Utf8Info (Get-WorkspacePath 'Content/Data/chaoge-world.json')
    $summaryInfo = Read-Utf8Info (Get-WorkspacePath 'Tools/export-summary.json')
    if ($worldJsonInfo.Text.IndexOf($oldExporterSha, [System.StringComparison]::Ordinal) -lt 0) {
        [void]$errors.Add(("Content/Data/chaoge-world.json does not contain current exporter toolSha256 {0}; run node Tools/export_chaoge.cjs once or refresh manually before migration." -f $oldExporterSha.Substring(0, 12)))
    }
    if ($summaryInfo.Text.IndexOf($oldExporterSha, [System.StringComparison]::Ordinal) -lt 0) {
        [void]$errors.Add(("Tools/export-summary.json does not contain current exporter toolSha256 {0}; run node Tools/export_chaoge.cjs once or refresh manually before migration." -f $oldExporterSha.Substring(0, 12)))
    }
    if ($errors.Count -gt 0) {
        return [pscustomobject]@{ Errors = @($errors.ToArray()); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
    }

    $rewriteSpecs = New-Object System.Collections.ArrayList
    foreach ($c in $candidates) {
        $origFull = Get-WorkspacePath $c.OrigRel
        $info = Read-Utf8Info $origFull
        $newText = $null
        $reason = 'text-rewrite'
        if ($c.OrigRel -eq 'Tools/export_chaoge.cjs') {
            $newText = $newExporterText
        } elseif ($c.FinalRel -eq 'Tools/export-summary.json') {
            $newText = Convert-UnprotectedText $info.Text
            $newText = Replace-ExactCount -Text $newText -Old $oldExporterSha -New $newExporterSha -Expected 1 -Where $c.FinalRel
            $reason = 'text-rewrite+generated-toolSha256'
        } elseif ($c.FinalRel -eq 'Config/DefaultEngine.ini') {
            $newText = Convert-UnprotectedText $info.Text
            $newText = Add-CoreRedirectLines -Text $newText -Where $c.FinalRel
            $reason = 'text-rewrite+CoreRedirects'
        } elseif ($c.FinalRel -eq 'Tools/verify_ue_static.py') {
            $newText = Convert-UnprotectedText $info.Text
            $oldAllow = 'elif inc.startswith(("Engine/", "GameFramework/", "Components/", "Camera/", "Materials/", "Modules/", "UObject/", "InputCore", "Misc/", "HAL/", "Math/", "Animation/")):'
            $newAllow = 'elif inc.startswith(("Engine/", "GameFramework/", "Components/", "Camera/", "Materials/", "Modules/", "UObject/", "InputCore", "Misc/", "HAL/", "Math/", "Animation/", "Dom/", "Policies/", "Serialization/")):'
            $newText = Replace-ExactCount -Text $newText -Old $oldAllow -New $newAllow -Expected 1 -Where $c.FinalRel
            $reason = 'text-rewrite+Json-include-allowlist'
        } else {
            $newText = Convert-UnprotectedText $info.Text
        }
        if ($newText -cne $info.Text) {
            $newBytes = Convert-TextToBytes -Text $newText -HasBom $info.HasBom
            if (-not (Test-BytesEqual $newBytes $info.Bytes)) {
                [void]$rewriteSpecs.Add([pscustomobject]@{
                    FinalRel = $c.FinalRel; OrigRel = $c.OrigRel; OldSha = $info.Sha256; NewSha = (Get-BytesSha256 $newBytes);
                    OldBytes = $info.Bytes.Length; NewBytes = $newBytes.Length; Data = $newBytes; Reason = $reason; HasBom = $info.HasBom
                })
            }
        }
    }
    # Generated world JSON only has a metadata hash replaced; contentSha and
    # binary terrain bytes stay unchanged because the exported body is unchanged.
    $newWorldText = Replace-ExactCount -Text $worldJsonInfo.Text -Old $oldExporterSha -New $newExporterSha -Expected 1 -Where 'Content/Data/chaoge-world.json'
    $newWorldBytes = Convert-TextToBytes -Text $newWorldText -HasBom $worldJsonInfo.HasBom
    if (-not (Test-BytesEqual $newWorldBytes $worldJsonInfo.Bytes)) {
        [void]$rewriteSpecs.Add([pscustomobject]@{
            FinalRel = 'Content/Data/chaoge-world.json'; OrigRel = 'Content/Data/chaoge-world.json';
            OldSha = $worldJsonInfo.Sha256; NewSha = (Get-BytesSha256 $newWorldBytes);
            OldBytes = $worldJsonInfo.Bytes.Length; NewBytes = $newWorldBytes.Length; Data = $newWorldBytes;
            Reason = 'generated-toolSha256'; HasBom = $worldJsonInfo.HasBom
        })
    }

    $sortedRewriteSpecs = @($rewriteSpecs.ToArray() | Sort-Object @{ Expression = { if ($_.FinalRel -eq 'Tools/export_chaoge.cjs') { '0' } elseif ($_.FinalRel -eq 'Content/Data/chaoge-world.json') { '1' } else { '2' } } }, FinalRel)
    foreach ($rs in $sortedRewriteSpecs) {
        if (-not (Test-VirtualExists $rs.FinalRel)) {
            [void]$errors.Add(("rewrite target missing after rename: {0}" -f $rs.FinalRel))
            continue
        }
        $backupRel = "$backupPrefix/edits/$($rs.FinalRel)"
        [void](Add-PlanMoveOp -Src $rs.FinalRel -Dst $backupRel -Kind 'file' -ExpectedSha $rs.OldSha -Label 'rewrite-backup')
        [void](Add-PlanCreateFile -Dst $rs.FinalRel -Data $rs.Data -Label ("rewrite: " + $rs.Reason))
    }
    if ($errors.Count -gt 0) {
        return [pscustomobject]@{ Errors = @($errors.ToArray()); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
    }

    return [pscustomobject]@{
        Errors = @()
        Ops = @($script:PlanOps.ToArray())
        Rewrites = @($sortedRewriteSpecs)
        Isolated = @($isolated.ToArray())
        RedirectSummary = [pscustomobject]@{
            OldExporterSha = $oldExporterSha; NewExporterSha = $newExporterSha;
            Classes = 7; ManagedClass = 'ChaogeFireRulesBridge_C -> ThreeBodyFireRulesBridge_C';
            Package = 'ChaogeUE5 -> ThreeBody'; GameName = 'ChaogeUE5 -> /Script/ThreeBody'
        }
    }
}

# ---------------------------------------------------------------------------
# Reporting helpers
# ---------------------------------------------------------------------------

function Get-OpGroups {
    param($PlanResult)
    $isolation = @($PlanResult.Ops | Where-Object { $_.op -eq 'move' -and $_.label -like 'isolate-*' })
    $renameDirs = @($PlanResult.Ops | Where-Object { $_.op -eq 'move' -and $_.label -eq 'rename-dir' })
    $renameFiles = @($PlanResult.Ops | Where-Object { $_.op -eq 'move' -and $_.label -eq 'rename-file' })
    $rewriteBackups = @($PlanResult.Ops | Where-Object { $_.op -eq 'move' -and $_.label -eq 'rewrite-backup' })
    $creates = @($PlanResult.Ops | Where-Object { $_.op -eq 'create' })
    return [pscustomobject]@{
        Isolation = $isolation; RenameDirs = $renameDirs; RenameFiles = $renameFiles;
        RewriteBackups = $rewriteBackups; Creates = $creates
    }
}

function Write-PlanReport {
    param($PlanResult, [string[]]$Blockers, [switch]$PlanOnly)
    $groups = Get-OpGroups $PlanResult
    Write-Host '================ RenameThreeBody ================'
    Write-Host ("mode={0} workspace={1} quietSeconds={2}" -f $mode, $RootFull, $QuietSeconds)
    if ($PlanResult.Errors.Count -gt 0) {
        Write-Host '--- STRUCTURAL / PREFLIGHT ERRORS ---'
        foreach ($e in @($PlanResult.Errors)) { Write-Host ("  ERROR: {0}" -f $e) }
    } else {
        Write-Host ("plan: totalOps={0} isolateMoves={1} renameDirs={2} renameFiles={3} rewriteBackups={4} creates={5}" -f `
            $PlanResult.Ops.Count, $groups.Isolation.Count, $groups.RenameDirs.Count, $groups.RenameFiles.Count, $groups.RewriteBackups.Count, $groups.Creates.Count)
        if (-not $HidePlan) {
            Write-Host '--- isolate generated artifacts (move to backup/isolated; no delete) ---'
            foreach ($o in $groups.Isolation) { Write-Host ("  [ISOLATE] {0} ({1}) -> {2}" -f $o.src, $o.kind, $o.dst) }
            Write-Host '--- rename directories ---'
            foreach ($o in $groups.RenameDirs) { Write-Host ("  [RENAME-DIR] {0} -> {1}" -f $o.src, $o.dst) }
            Write-Host '--- rename files ---'
            foreach ($o in $groups.RenameFiles) { Write-Host ("  [RENAME-FILE] {0} -> {1}" -f $o.src, $o.dst) }
            Write-Host '--- rewrite files (original moved to backup/edits, new file written) ---'
            foreach ($r in $PlanResult.Rewrites) {
                Write-Host ("  [REWRITE] {0}  old={1} new={2} bytes {3}->{4} reason={5}" -f $r.FinalRel, $r.OldSha.Substring(0, 12), $r.NewSha.Substring(0, 12), $r.OldBytes, $r.NewBytes, $r.Reason)
            }
        }
        if ($null -ne $PlanResult.RedirectSummary) {
            Write-Host ("CoreRedirects: 7 ClassRedirects + managed bridge class + PackageRedirects + 2 ActiveGameNameRedirects (exporter sha {0} -> {1})" -f $PlanResult.RedirectSummary.OldExporterSha.Substring(0, 12), $PlanResult.RedirectSummary.NewExporterSha.Substring(0, 12))
        }
        Write-Host 'Protected (no rename/no rewrite): .git, Content/Chaoge & all .uasset, Plugins/UnrealSharp, reference, Web/js/chaoge-data.js, Saved logs, Stage/CSharp/Backups/Vendor/Downloads/DotNet, tools/Relocate history, other Stage staging dirs, historical reports.'
    }
    if ($Blockers.Count -gt 0) {
        Write-Host '--- ENVIRONMENT BLOCKERS ---'
        foreach ($b in $Blockers) { Write-Host ("  BLOCK: {0}" -f $b) }
    } else {
        Write-Host 'environment blockers: none'
    }
    if ($PlanResult.Errors.Count -gt 0) {
        Write-Host 'RESULT: STRUCTURAL_ERROR (no files written)'
    } elseif ($Blockers.Count -gt 0) {
        Write-Host 'RESULT: BLOCKED (plan only; no files written)'
    } elseif ($mode -eq 'DryRun' -or $PlanOnly) {
        Write-Host 'RESULT: READY (no files written)'
    } else {
        Write-Host 'RESULT: PLAN_READY'
    }
    Write-Host '================================================='
}

# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------

function Write-JsonFile {
    param([Parameter(Mandatory = $true)][string]$FullPath, [Parameter(Mandatory = $true)]$Object)
    $dir = Split-Path -Parent $FullPath
    if ($dir -and -not (Test-Path -LiteralPath $dir -PathType Container)) { [void][System.IO.Directory]::CreateDirectory($dir) }
    $json = ($Object | ConvertTo-Json -Depth 12) + "`n"
    [System.IO.File]::WriteAllText($FullPath, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function New-ManifestOp {
    param($Op, [int]$Index)
    $sha = ''
    if ($Op.op -eq 'move') { $sha = [string]$Op.expectedSha } else { $sha = [string]$Op.sha256 }
    $bytes = 0
    if ($Op.op -eq 'create') { $bytes = [int]$Op.bytes }
    return [pscustomobject]@{
        index = $Index; op = $Op.op; label = [string]$Op.label; src = $(if ($Op.op -eq 'move') { [string]$Op.src } else { '' });
        dst = [string]$Op.dst; kind = [string]$Op.kind; sha256 = $sha; bytes = $bytes; status = 'pending'; note = ''
    }
}

function Save-ManifestState {
    param($ManifestObj, [string]$ManifestPath)
    Write-JsonFile -FullPath $ManifestPath -Object $ManifestObj
}

function Invoke-ExecutePlan {
    param($PlanResult, [string]$RunId)
    $runRel = "Tools/RenameThreeBody/runs/$RunId"
    $runDir = Get-WorkspacePath $runRel
    if (Test-Path -LiteralPath $runDir) { throw ("run directory already exists: {0}" -f $runRel) }
    [void][System.IO.Directory]::CreateDirectory($runDir)
    $manifestPath = Join-Path $runDir 'manifest.json'
    $manifest = [pscustomobject]@{
        schema = $RunSchema
        runId = $RunId
        workspaceRoot = $RootFull
        startedUtc = [DateTime]::UtcNow.ToString('o')
        finishedUtc = $null
        status = 'in_progress'
        error = ''
        backupRoot = "Tools/RenameThreeBody/backups/$RunId"
        operations = @()
        rewrites = @($PlanResult.Rewrites | ForEach-Object {
            [pscustomobject]@{ finalRel = $_.FinalRel; origRel = $_.OrigRel; oldSha = $_.OldSha; newSha = $_.NewSha; bytesOld = $_.OldBytes; bytesNew = $_.NewBytes; reason = $_.Reason }
        })
        isolated = @($PlanResult.Isolated)
        redirects = $PlanResult.RedirectSummary
    }
    $ops = @($PlanResult.Ops)
    $mOps = New-Object System.Collections.ArrayList
    for ($i = 0; $i -lt $ops.Count; $i++) { [void]$mOps.Add((New-ManifestOp -Op $ops[$i] -Index ($i + 1))) }
    $manifest.operations = @($mOps.ToArray())
    Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
    $succeeded = $false
    $errMsg = ''
    try {
        for ($i = 0; $i -lt $ops.Count; $i++) {
            $op = $ops[$i]
            $mop = $manifest.operations[$i]
            $mop.status = 'running'
            Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
            if ($op.op -eq 'move') {
                $srcAbs = Get-WorkspacePath $op.src
                $dstAbs = Get-WorkspacePath $op.dst
                Assert-NoReparsePoint $srcAbs
                Assert-NoReparsePoint $dstAbs
                if (-not (Test-Path -LiteralPath $srcAbs)) { throw ("MOVE source missing at execution: {0}" -f $op.src) }
                if (Test-Path -LiteralPath $dstAbs) { throw ("MOVE destination exists at execution: {0}" -f $op.dst) }
                if ($op.kind -eq 'file' -and -not (Test-Path -LiteralPath $srcAbs -PathType Leaf)) { throw ("MOVE expected file: {0}" -f $op.src) }
                if ($op.kind -eq 'dir' -and -not (Test-Path -LiteralPath $srcAbs -PathType Container)) { throw ("MOVE expected dir: {0}" -f $op.src) }
                if ($op.kind -eq 'file') {
                    $actualSha = Get-FileSha256 $srcAbs
                    if (-not [string]::IsNullOrEmpty([string]$op.expectedSha) -and $actualSha -ne [string]$op.expectedSha) {
                        throw ("MOVE source changed since planning: {0} expected {1} actual {2}" -f $op.src, $op.expectedSha, $actualSha)
                    }
                    $mop.sha256 = $actualSha
                }
                $parent = Split-Path -Parent $dstAbs
                if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
                Move-Item -LiteralPath $srcAbs -Destination $dstAbs -ErrorAction Stop
                if (Test-Path -LiteralPath $srcAbs) { throw ("MOVE source still exists after move: {0}" -f $op.src) }
                if (-not (Test-Path -LiteralPath $dstAbs)) { throw ("MOVE destination missing after move: {0}" -f $op.dst) }
                $mop.status = 'done'
            } elseif ($op.op -eq 'create') {
                $dstAbs = Get-WorkspacePath $op.dst
                Assert-NoReparsePoint $dstAbs
                if (Test-Path -LiteralPath $dstAbs) { throw ("CREATE destination exists at execution: {0}" -f $op.dst) }
                $parent = Split-Path -Parent $dstAbs
                if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
                [System.IO.File]::WriteAllBytes($dstAbs, [byte[]]$op.data)
                $written = Get-FileSha256 $dstAbs
                if ($written -ne [string]$op.sha256) { throw ("CREATE hash mismatch after write: {0}" -f $op.dst) }
                $mop.status = 'done'
            } else {
                throw ("unknown plan op: {0}" -f $op.op)
            }
            Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
        }
        $succeeded = $true
    } catch {
        $errMsg = $_.Exception.Message
    }
    if (-not $succeeded) {
        $manifest.status = 'failed'
        $manifest.error = $errMsg
        $manifest.finishedUtc = [DateTime]::UtcNow.ToString('o')
        Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
        Write-Host ("[RenameThreeBody] EXECUTE FAILED: {0}" -f $errMsg)
        Write-Host ("[RenameThreeBody] manifest: {0}" -f $manifestPath)
        Write-Host '[RenameThreeBody] attempting automatic rollback of journaled operations...'
        $rb = Invoke-RollbackCore -ManifestObj $manifest -RunDir $runDir -SkipChecks -Reason 'auto-rollback-after-execute-failure'
        if ($rb.Ok) {
            $manifest.status = 'failed_rolled_back'
            Write-Host '[RenameThreeBody] automatic rollback completed; originals restored, new files quarantined.'
        } else {
            $manifest.status = 'failed_rollback_error'
            Write-Host '[RenameThreeBody] automatic rollback reported issues; inspect rollback report and backup directory.'
        }
        Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
        return [pscustomobject]@{ Ok = $false; ManifestPath = $manifestPath; RunId = $RunId; Error = $errMsg; Rollback = $rb }
    }
    $manifest.status = 'completed'
    $manifest.finishedUtc = [DateTime]::UtcNow.ToString('o')
    Save-ManifestState -ManifestObj $manifest -ManifestPath $manifestPath
    return [pscustomobject]@{ Ok = $true; ManifestPath = $manifestPath; RunId = $RunId; Error = ''; Rollback = $null }
}

# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------

function Resolve-ManifestPath {
    param([string]$PathText)
    if ([string]::IsNullOrWhiteSpace($PathText)) { throw '-Manifest is required.' }
    if (-not [System.IO.Path]::IsPathRooted($PathText)) { throw '-Manifest must be an absolute path.' }
    $full = [System.IO.Path]::GetFullPath($PathText)
    $runsPrefix = (Get-WorkspacePath 'Tools/RenameThreeBody/runs') + '\'
    if (-not $full.StartsWith($runsPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw ("manifest must be inside Tools/RenameThreeBody/runs: {0}" -f $full)
    }
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { throw ("manifest not found: {0}" -f $full) }
    return $full
}

function Get-PostMigrationGeneratedPaths {
    $candidates = @(
        'Script/ThreeBody.RuntimeGlue', 'Script/bin', 'Script/obj',
        'Script/ManagedThreeBody.sln', 'Script/ManagedThreeBody.sln.projects.json',
        'Binaries/Win64/UnrealEditor.modules', 'Binaries/Win64/UnrealEditor.uclasses',
        'Stage/CSharp/Source/ThreeBodyFireRules/bin', 'Stage/CSharp/Source/ThreeBodyFireRules/obj',
        'Stage/CSharp/Source/ThreeBodyFireRules.Tests/bin', 'Stage/CSharp/Source/ThreeBodyFireRules.Tests/obj',
        'Intermediate/Build/Win64/ThreeBodyEditor', 'Intermediate/Build/Win64/x64/ThreeBodyEditor',
        'Intermediate/Build/Win64/UnrealEditor/Inc/ThreeBody',
        'Intermediate/Build/Win64/x64/UnrealEditor/Development/ThreeBody',
        'Intermediate/UnrealSharp/UHT/Editor/ThreeBody', 'Intermediate/UnrealSharp/Build'
    )
    $found = New-Object System.Collections.ArrayList
    $seen = @{}
    foreach ($rel in $candidates) {
        $full = Join-Path $RootFull ($rel -replace '/', '\')
        if (Test-Path -LiteralPath $full) {
            if (-not $seen.ContainsKey($rel.ToLowerInvariant())) { $seen[$rel.ToLowerInvariant()] = $true; [void]$found.Add($rel) }
        }
    }
    $binWin = Join-Path $RootFull 'Binaries\Win64'
    if (Test-Path -LiteralPath $binWin -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $binWin -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -like '*ThreeBody*' } | Sort-Object Name)) {
            $rel = 'Binaries/Win64/' + $fi.Name
            if (-not $seen.ContainsKey($rel.ToLowerInvariant())) { $seen[$rel.ToLowerInvariant()] = $true; [void]$found.Add($rel) }
        }
    }
    $managed = Join-Path $RootFull 'Binaries\Managed\net10.0'
    if (Test-Path -LiteralPath $managed -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $managed -File -Force -ErrorAction SilentlyContinue | Where-Object {
                    $_.Name -like 'ThreeBodyGameplay.*' -or $_.Name -like 'ThreeBody.*' -or $_.Name -like 'ThreeBody.RuntimeGlue.*' -or
                    $_.Name -eq 'UserCode.LoadOrder.json' -or $_.Name -eq 'GlueCode.LoadOrder.json'
                } | Sort-Object Name)) {
            $rel = 'Binaries/Managed/net10.0/' + $fi.Name
            if (-not $seen.ContainsKey($rel.ToLowerInvariant())) { $seen[$rel.ToLowerInvariant()] = $true; [void]$found.Add($rel) }
        }
    }
    $rulesDir = Join-Path $RootFull 'Intermediate\Build\BuildRules'
    if (Test-Path -LiteralPath $rulesDir -PathType Container) {
        foreach ($fi in @(Get-ChildItem -LiteralPath $rulesDir -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'ThreeBody*' } | Sort-Object Name)) {
            $rel = 'Intermediate/Build/BuildRules/' + $fi.Name
            if (-not $seen.ContainsKey($rel.ToLowerInvariant())) { $seen[$rel.ToLowerInvariant()] = $true; [void]$found.Add($rel) }
        }
    }
    $knownDirPrefixes = @($candidates[0..16] | Where-Object { $_ -notmatch '\.(sln|sln\.projects\.json|modules|uclasses)$' })
    foreach ($scan in @('Intermediate/Build', 'Intermediate/UnrealSharp')) {
        $sf = Join-Path $RootFull ($scan -replace '/', '\')
        if (-not (Test-Path -LiteralPath $sf -PathType Container)) { continue }
        foreach ($fi in @(Get-ChildItem -LiteralPath $sf -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -like '*ThreeBody*' } | Sort-Object FullName)) {
            $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if (Test-IsUnderAny $rel $knownDirPrefixes) { continue }
            if (-not $seen.ContainsKey($rel.ToLowerInvariant())) { $seen[$rel.ToLowerInvariant()] = $true; [void]$found.Add($rel) }
        }
    }
    return @($found.ToArray() | Sort-Object)
}

function Get-RollbackPlanLines {
    param($ManifestObj)
    $lines = New-Object System.Collections.ArrayList
    $ops = @($ManifestObj.operations)
    for ($i = $ops.Count - 1; $i -ge 0; $i--) {
        $op = $ops[$i]
        if ($op.status -notin @('done', 'running')) { continue }
        if ($op.op -eq 'create') {
            [void]$lines.Add(("QUARANTINE {0} -> {1}/quarantine/{2}/{0}" -f $op.dst, $ManifestObj.backupRoot, $op.index))
        } elseif ($op.op -eq 'move') {
            [void]$lines.Add(("RESTORE {0} -> {1} ({2})" -f $op.dst, $op.src, $op.kind))
        }
    }
    foreach ($rel in @(Get-PostMigrationGeneratedPaths)) {
        [void]$lines.Add(("QUARANTINE-POSTMIGRATION-GENERATED {0} -> {1}/quarantine-postmigration/..." -f $rel, $ManifestObj.backupRoot))
    }
    return @($lines.ToArray())
}

function Invoke-RollbackCore {
    param($ManifestObj, [string]$RunDir, [switch]$SkipChecks, [string]$Reason = 'manual-rollback')
    $actions = New-Object System.Collections.ArrayList
    $issues = New-Object System.Collections.ArrayList
    $backupRoot = Normalize-Rel ([string]$ManifestObj.backupRoot)

    # First isolate artifacts generated AFTER migration (for example by a
    # rebuild or an editor restart) so they cannot collide with restoring the
    # migration-time backups. New files are preserved in quarantine, never deleted.
    $postGen = @(Get-PostMigrationGeneratedPaths)
    $postSeq = 0
    foreach ($rel in $postGen) {
        $postSeq++
        try {
            $full = Get-WorkspacePath $rel
            if (-not (Test-Path -LiteralPath $full)) { continue }
            Assert-NoReparsePoint $full
            $kind = if (Test-Path -LiteralPath $full -PathType Container) { 'dir' } else { 'file' }
            $qRel = "$backupRoot/quarantine-postmigration/$postSeq/$rel"
            $qAbs = Get-WorkspacePath $qRel
            if (Test-Path -LiteralPath $qAbs) { throw ("post-migration quarantine target exists: {0}" -f $qRel) }
            $parent = Split-Path -Parent $qAbs
            if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
            Move-Item -LiteralPath $full -Destination $qAbs -ErrorAction Stop
            [void]$actions.Add([pscustomobject]@{ index = 0; op = 'quarantine-postmigration'; result = 'quarantined'; path = $rel; kind = $kind; quarantine = $qRel })
        } catch {
            [void]$issues.Add([pscustomobject]@{ index = 0; op = 'quarantine-postmigration'; error = $_.Exception.Message })
        }
    }

    $ops = @($ManifestObj.operations)
    for ($i = $ops.Count - 1; $i -ge 0; $i--) {
        $op = $ops[$i]
        if ($op.status -notin @('done', 'running')) { continue }
        try {
            if ($op.op -eq 'create') {
                $dstAbs = Get-WorkspacePath $op.dst
                if (-not (Test-Path -LiteralPath $dstAbs)) {
                    [void]$actions.Add([pscustomobject]@{ index = $op.index; op = 'create'; result = 'already_absent'; path = $op.dst })
                    continue
                }
                if (-not (Test-Path -LiteralPath $dstAbs -PathType Leaf)) { throw ("quarantine source is not a file: {0}" -f $op.dst) }
                $qRel = "$backupRoot/quarantine/$($op.index)/$($op.dst)"
                $qAbs = Get-WorkspacePath $qRel
                if (Test-Path -LiteralPath $qAbs) { throw ("quarantine target exists: {0}" -f $qRel) }
                $parent = Split-Path -Parent $qAbs
                if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
                Move-Item -LiteralPath $dstAbs -Destination $qAbs -ErrorAction Stop
                [void]$actions.Add([pscustomobject]@{ index = $op.index; op = 'create'; result = 'quarantined'; path = $op.dst; quarantine = $qRel })
            } elseif ($op.op -eq 'move') {
                $dstAbs = Get-WorkspacePath $op.dst
                $srcAbs = Get-WorkspacePath $op.src
                if (-not (Test-Path -LiteralPath $dstAbs)) {
                    if (Test-Path -LiteralPath $srcAbs) {
                        [void]$actions.Add([pscustomobject]@{ index = $op.index; op = 'move'; result = 'already_restored_or_not_applied'; path = $op.src })
                        continue
                    }
                    throw ("rollback source missing: {0}" -f $op.dst)
                }
                if (Test-Path -LiteralPath $srcAbs) { throw ("rollback target already exists: {0}" -f $op.src) }
                $parent = Split-Path -Parent $srcAbs
                if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
                $hashNote = ''
                if ($op.kind -eq 'file' -and -not [string]::IsNullOrEmpty([string]$op.sha256)) {
                    $curSha = Get-FileSha256 $dstAbs
                    if ($curSha -ne [string]$op.sha256) { $hashNote = 'hash-changed-since-migration' }
                }
                Move-Item -LiteralPath $dstAbs -Destination $srcAbs -ErrorAction Stop
                if (Test-Path -LiteralPath $dstAbs) { throw ("rollback source still exists after move: {0}" -f $op.dst) }
                if (-not (Test-Path -LiteralPath $srcAbs)) { throw ("rollback target missing after move: {0}" -f $op.src) }
                [void]$actions.Add([pscustomobject]@{ index = $op.index; op = 'move'; result = 'restored'; from = $op.dst; to = $op.src; note = $hashNote })
            }
        } catch {
            [void]$issues.Add([pscustomobject]@{ index = $op.index; op = $op.op; error = $_.Exception.Message })
        }
    }
    $report = [pscustomobject]@{
        schema = 'threebody-rename-rollback-v1'
        runId = $ManifestObj.runId
        workspaceRoot = $RootFull
        rolledBackAt = [DateTime]::UtcNow.ToString('o')
        reason = $Reason
        ok = ($issues.Count -eq 0)
        actions = @($actions.ToArray())
        issues = @($issues.ToArray())
    }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $reportPath = Join-Path $RunDir ("rollback-$stamp.json")
    if ($actions.Count -eq 0 -and $issues.Count -eq 0) {
        $report.note = 'no done/running operations to roll back'
    }
    Write-JsonFile -FullPath $reportPath -Object $report
    return [pscustomobject]@{ Ok = ($issues.Count -eq 0); Actions = @($actions.ToArray()); Issues = @($issues.ToArray()); ReportPath = $reportPath }
}

# ---------------------------------------------------------------------------
# Verify (read-only)
# ---------------------------------------------------------------------------

function Invoke-PostVerify {
    param([string]$PhaseNote = '')
    $failures = New-Object System.Collections.ArrayList
    $checks = 0
    function Add-Check {
        param([bool]$Cond, [string]$Name, [string]$Detail = '')
        $script:VerifyChecks = $script:VerifyChecks + 1
        if (-not $Cond) { [void]$script:VerifyFailures.Add(($Name + $(if ($Detail) { ' :: ' + $Detail } else { '' }))) }
    }
    $script:VerifyChecks = 0
    $script:VerifyFailures = New-Object System.Collections.ArrayList

    $req = @(
        'ThreeBody.uproject', 'Source/ThreeBody/ThreeBody.Build.cs', 'Source/ThreeBody/ThreeBody.h', 'Source/ThreeBody/ThreeBody.cpp',
        'Source/ThreeBody/Generated/ThreeBodyWorldData.h', 'Source/ThreeBody/Generated/ThreeBodyWorldData.cpp',
        'Source/ThreeBody.Target.cs', 'Source/ThreeBodyEditor.Target.cs',
        'Source/ThreeBody/ThreeBodyGameMode.h', 'Source/ThreeBody/ThreeBodyGameMode.cpp',
        'Source/ThreeBody/ThreeBodyCharacter.h', 'Source/ThreeBody/ThreeBodyCharacter.cpp',
        'Source/ThreeBody/ThreeBodyHUD.h', 'Source/ThreeBody/ThreeBodyHUD.cpp',
        'Source/ThreeBody/ThreeBodyPlayerController.h', 'Source/ThreeBody/ThreeBodyPlayerController.cpp',
        'Source/ThreeBody/ThreeBodyWorldDirector.h', 'Source/ThreeBody/ThreeBodyWorldDirector.cpp',
        'Source/ThreeBody/ThreeBodyFireBridge.h', 'Source/ThreeBody/ThreeBodyFireBridge.cpp',
        'Source/ThreeBody/ThreeBodyHeroAppearance.h', 'Source/ThreeBody/ThreeBodyHeroAppearance.cpp',
        'Source/ThreeBody/ThreeBodyFireInteraction.h', 'Source/ThreeBody/ThreeBodyFireInteraction.cpp',
        'Source/ThreeBody/ThreeBodyBoWardrobe.inl', 'Source/ThreeBody/ThreeBodyBoWardrobeData.inl',
        'Script/ThreeBodyGameplay.csproj', 'Script/ThreeBodyFireRulesBridge.cs',
        'Script/FireRules/FirePlayState.cs', 'Script/FireRules/FireRulesMath.cs',
        'Script/FireRules/FireRulesProtocol.cs', 'Script/FireRules/FireRuleTypes.cs',
        'Stage/CSharp/Overlay/ThreeBody.uproject', 'Stage/CSharp/Overlay/Script/ThreeBodyGameplay.csproj',
        'Stage/CSharp/Overlay/Script/ThreeBodyFireRulesBridge.cs',
        'Stage/CSharp/Overlay/Source/ThreeBody/ThreeBody.Build.cs',
        'Stage/CSharp/Overlay/Source/ThreeBody/ThreeBodyFireBridge.h',
        'Stage/CSharp/Overlay/Source/ThreeBody/ThreeBodyGameMode.cpp',
        'Stage/CSharp/Source/ThreeBodyFireRules/ThreeBodyFireRules.csproj',
        'Stage/CSharp/Source/ThreeBodyFireRules.Tests/ThreeBodyFireRules.Tests.csproj',
        'Stage/CSharp/Source/ThreeBodyFireRules/FireRulesProtocol.cs',
        'Content/Data/chaoge-world.json', 'Content/Data/chaoge-terrain.bin', 'Web/js/chaoge-data.js',
        'Tools/export_chaoge.cjs', 'Tools/verify_data.cjs', 'Tools/verify_ue_static.py', 'Tools/export-summary.json'
    )
    foreach ($rel in $req) {
        Add-Check (Test-Path -LiteralPath (Join-Path $RootFull ($rel -replace '/', '\')) -PathType Leaf) ("required output exists: " + $rel)
    }
    $mustNotExist = @(
        'ChaogeUE5.uproject', 'Source/ChaogeUE5', 'Source/ChaogeUE5.Target.cs', 'Source/ChaogeUE5Editor.Target.cs',
        'Script/ChaogeGameplay.csproj', 'Script/ChaogeFireRulesBridge.cs', 'Script/ManagedChaogeUE5.sln',
        'Script/ManagedChaogeUE5.sln.projects.json', 'Script/ChaogeUE5.RuntimeGlue',
        'Stage/CSharp/Overlay/ChaogeUE5.uproject', 'Stage/CSharp/Overlay/Script/ChaogeGameplay.csproj',
        'Stage/CSharp/Overlay/Source/ChaogeUE5', 'Stage/CSharp/Source/ChaogeFireRules',
        'Stage/CSharp/Source/ChaogeFireRules.Tests', 'Intermediate/UnrealSharp/UHT/Editor/ChaogeUE5'
    )
    foreach ($rel in $mustNotExist) {
        Add-Check (-not (Test-Path -LiteralPath (Join-Path $RootFull ($rel -replace '/', '\')))) ("old path absent: " + $rel)
    }
    # Post-build Script/bin and Script/obj are recreated with ThreeBody artifacts;
    # allow them only when no old-named Chaoge files remain inside.
    $oldScriptArtifacts = New-Object System.Collections.ArrayList
    foreach ($binRel in @('Script/bin', 'Script/obj')) {
        $binFull = Join-Path $RootFull ($binRel -replace '/', '\')
        if (Test-Path -LiteralPath $binFull -PathType Container) {
            foreach ($fi in @(Get-ChildItem -LiteralPath $binFull -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'Chaoge' })) {
                [void]$oldScriptArtifacts.Add(($fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'))
            }
        }
    }
    Add-Check ($oldScriptArtifacts.Count -eq 0) 'old Chaoge artifacts absent from rebuilt Script/bin|obj' ((@($oldScriptArtifacts | Select-Object -First 8)) -join ', ')
    $oldDlls = @(Get-ChildItem -LiteralPath (Join-Path $RootFull 'Binaries\Managed\net10.0') -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -like 'ChaogeGameplay.*' -or $_.Name -like 'ChaogeUE5.*' -or $_.Name -like 'ChaogeUE5.RuntimeGlue.*'
    })
    Add-Check ($oldDlls.Count -eq 0) 'old managed DLL artifacts absent from active Binaries/Managed/net10.0' ((@($oldDlls | ForEach-Object { $_.Name })) -join ', ')
    foreach ($loadOrderName in @('GlueCode.LoadOrder.json', 'UserCode.LoadOrder.json')) {
        $loadOrderPath = Join-Path $RootFull ('Binaries\Managed\net10.0\' + $loadOrderName)
        if (Test-Path -LiteralPath $loadOrderPath -PathType Leaf) {
            $loadOrderText = [System.IO.File]::ReadAllText($loadOrderPath)
            Add-Check ($loadOrderText -notmatch 'Chaoge') ("generated load order has no old Chaoge references: " + $loadOrderName) $loadOrderText
        }
    }
    $oldWin = @(Get-ChildItem -LiteralPath (Join-Path $RootFull 'Binaries\Win64') -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like '*ChaogeUE5*' })
    Add-Check ($oldWin.Count -eq 0) 'old native module artifacts absent from active Binaries/Win64' ((@($oldWin | ForEach-Object { $_.Name })) -join ', ')

    $eng = Read-Utf8Info (Join-Path $RootFull 'Config\DefaultEngine.ini')
    Add-Check ($eng.Text.Contains('GlobalDefaultGameMode=/Script/ThreeBody.ThreeBodyGameMode')) 'DefaultEngine.ini GlobalDefaultGameMode points to ThreeBody'
    Add-Check ($eng.Text.Contains('GlobalDefaultServerGameMode=/Script/ThreeBody.ThreeBodyGameMode')) 'DefaultEngine.ini GlobalDefaultServerGameMode points to ThreeBody'
    Add-Check ($eng.Text -match '(?m)^\[CoreRedirects\]\s*$') 'DefaultEngine.ini has [CoreRedirects]'
    Add-Check ($eng.Text.Contains('+PackageRedirects=(OldName="/Script/ChaogeUE5",NewName="/Script/ThreeBody")')) 'CoreRedirects PackageRedirects present'
    Add-Check ($eng.Text.Contains('+ActiveGameNameRedirects=(OldGameName="/Script/ChaogeUE5",NewGameName="/Script/ThreeBody")')) 'ActiveGameNameRedirects present'
    foreach ($pair in @(
            @('ChaogeCharacter', 'ThreeBodyCharacter'), @('ChaogeFireFXActor', 'ThreeBodyFireFXActor'),
            @('ChaogeGameMode', 'ThreeBodyGameMode'), @('ChaogeHUD', 'ThreeBodyHUD'),
            @('ChaogePlayerController', 'ThreeBodyPlayerController'), @('ChaogeWorldDirector', 'ThreeBodyWorldDirector'),
            @('ChaogeHeroAppearance', 'ThreeBodyHeroAppearance'))) {
        $needle = ('+ClassRedirects=(OldName="/Script/ChaogeUE5.{0}",NewName="/Script/ThreeBody.{1}")' -f $pair[0], $pair[1])
        Add-Check ($eng.Text.Contains($needle)) ("CoreRedirect class: " + $pair[0])
    }
    Add-Check ($eng.Text.Contains('+ClassRedirects=(OldName="/Script/UnrealSharp.ChaogeFireRulesBridge_C",NewName="/Script/UnrealSharp.ThreeBodyFireRulesBridge_C")')) 'CoreRedirect managed bridge class'
    $gameIni = Read-Utf8Info (Join-Path $RootFull 'Config\DefaultGame.ini')
    Add-Check ($gameIni.Text.Contains('ProjectName=ThreeBody')) 'DefaultGame.ini ProjectName=ThreeBody'
    $up = Read-Utf8Info (Join-Path $RootFull 'ThreeBody.uproject')
    Add-Check ($up.Text -match '"Name"\s*:\s*"ThreeBody"') 'ThreeBody.uproject declares ThreeBody module'
    Add-Check ($up.Text -match '"Name"\s*:\s*"UnrealSharp"') 'ThreeBody.uproject keeps UnrealSharp plugin enabled'
    Add-Check ((Get-Content -LiteralPath (Join-Path $RootFull 'Script\ThreeBodyGameplay.csproj') -Raw -Encoding UTF8).Contains('<AssemblyName>ThreeBodyGameplay</AssemblyName>')) 'ThreeBodyGameplay.csproj assembly name'
    Add-Check ((Get-Content -LiteralPath (Join-Path $RootFull 'Script\ThreeBodyGameplay.csproj') -Raw -Encoding UTF8).Contains('<RootNamespace>ThreeBody.Gameplay</RootNamespace>')) 'ThreeBodyGameplay.csproj root namespace'
    Add-Check ((Get-Content -LiteralPath (Join-Path $RootFull 'Script\ThreeBodyFireRulesBridge.cs') -Raw -Encoding UTF8).Contains('namespace ThreeBody.Gameplay')) 'bridge C# namespace ThreeBody.Gameplay'
    Add-Check ((Get-Content -LiteralPath (Join-Path $RootFull 'Script\ThreeBodyFireRulesBridge.cs') -Raw -Encoding UTF8).Contains('UThreeBodyFireRulesBridge')) 'bridge C# UClass renamed'
    $worldJson = Read-Utf8Info (Join-Path $RootFull 'Content\Data\chaoge-world.json')
    $summary = Read-Utf8Info (Join-Path $RootFull 'Tools\export-summary.json')
    $expSha = Get-FileSha256 (Join-Path $RootFull 'Tools\export_chaoge.cjs')
    Add-Check ($worldJson.Text.Contains($expSha)) 'chaoge-world.json toolSha256 matches exporter'
    Add-Check ($summary.Text.Contains($expSha)) 'export-summary.json toolSha256 matches exporter'
    Add-Check (Test-Path -LiteralPath (Join-Path $RootFull 'Content\Chaoge') -PathType Container) 'protected Content/Chaoge directory still exists'

    # Fixed-point check for active text files (ignore intentional redirect keys).
    $cands = @(Get-RewriteCandidates -PostMigration)
    $mismatches = New-Object System.Collections.ArrayList
    foreach ($c in $cands) {
        try {
            $info = Read-Utf8Info $c.FullPath
            $checkText = $info.Text
            if ($c.FinalRel -eq 'Config/DefaultEngine.ini') { $checkText = Remove-AllowedRedirectLines $checkText }
            $again = Convert-UnprotectedText $checkText
            if ($again -cne $checkText) { [void]$mismatches.Add($c.FinalRel) }
        } catch {
            [void]$mismatches.Add($c.FinalRel + ' :: ' + $_.Exception.Message)
        }
    }
    Add-Check ($mismatches.Count -eq 0) 'active text files contain no unprotected Chaoge/ChaogeUE5 residues' (($mismatches | Select-Object -First 8) -join '; ')

    # Old-name path audit in rename-eligible roots (protected Content/Chaoge/Web not included).
    $oldPaths = New-Object System.Collections.ArrayList
    foreach ($rr in @('Source', 'Script', 'Tools', 'Stage/CSharp/Overlay', 'Stage/CSharp/Source')) {
        $fullRoot = Join-Path $RootFull ($rr -replace '/', '\')
        if (-not (Test-Path -LiteralPath $fullRoot -PathType Container)) { continue }
        foreach ($fi in @(Get-ChildItem -LiteralPath $fullRoot -Recurse -Force -ErrorAction SilentlyContinue)) {
            $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if ($rel -match '(?i)^Tools/Relocate(/|$)' -or $rel -match '(?i)^Tools/RenameThreeBody(/|$)') { continue }
            if ($rel -match '(?i)(^|/)(bin|obj|__pycache__)(/|$)') { continue }
            if ($rr -eq 'Script' -and $rel -match '^Script/ThreeBody\.RuntimeGlue(/|$)') { continue }
            $leaf = $fi.Name
            if (Test-LeafNeedsRename $leaf) { [void]$oldPaths.Add($rel) }
        }
    }
    Add-Check ($oldPaths.Count -eq 0) 'no active path/file names still start with Chaoge or contain ChaogeUE5' (($oldPaths | Select-Object -First 8) -join '; ')

    # PowerShell syntax parse (read-only) for active scripts and this tool.
    $psFiles = New-Object System.Collections.ArrayList
    foreach ($rr in @('Tools', 'Stage/CSharp')) {
        $fullRoot = Join-Path $RootFull ($rr -replace '/', '\')
        if (-not (Test-Path -LiteralPath $fullRoot -PathType Container)) { continue }
        foreach ($fi in @(Get-ChildItem -LiteralPath $fullRoot -Recurse -File -Force -Filter *.ps1 -ErrorAction SilentlyContinue)) {
            $rel = $fi.FullName.Substring($RootFull.Length + 1) -replace '\\', '/'
            if ($rel -match '(?i)^Tools/Relocate/' -or $rel -match '(?i)^Stage/CSharp/Backups/') { continue }
            [void]$psFiles.Add($fi.FullName)
        }
    }
    $psErrors = New-Object System.Collections.ArrayList
    foreach ($ps in $psFiles) {
        $tokens = $null; $parseErrors = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile($ps, [ref]$tokens, [ref]$parseErrors)
        if (@($parseErrors).Count -gt 0) {
            [void]$psErrors.Add(($ps.Substring($RootFull.Length + 1) + ' :: ' + (@($parseErrors) | Select-Object -First 1)))
        }
    }
    Add-Check ($psErrors.Count -eq 0) 'PowerShell syntax parse of active scripts' (($psErrors | Select-Object -First 8) -join '; ')

    return [pscustomobject]@{ Checks = $script:VerifyChecks; Failures = @($script:VerifyFailures.ToArray()); PhaseNote = $PhaseNote }
}

# ---------------------------------------------------------------------------
# Main dispatch
# ---------------------------------------------------------------------------

if ($mode -eq 'Verify') {
    Write-Host '================ RenameThreeBody Verify ================'
    Write-Host ("workspace={0}" -f $RootFull)
    $vr = Invoke-PostVerify -PhaseNote 'verify'
    Write-Host ("checks={0} failures={1}" -f $vr.Checks, $vr.Failures.Count)
    foreach ($f in @($vr.Failures)) { Write-Host ("  FAIL: {0}" -f $f) }
    if ($vr.Failures.Count -eq 0) {
        Write-Host 'RESULT: VERIFY_PASS (read-only)'
        exit 0
    }
    Write-Host 'RESULT: VERIFY_FAIL (read-only)'
    exit 30
}

if ($mode -eq 'Rollback') {
    try {
        $manifestPath = Resolve-ManifestPath $Manifest
        $manifestText = [System.IO.File]::ReadAllText($manifestPath, [System.Text.Encoding]::UTF8)
        $mObj = $manifestText | ConvertFrom-Json
        if ($null -eq $mObj -or [string]$mObj.schema -ne $RunSchema) { throw ("unsupported manifest schema: {0}" -f $manifestPath) }
        $mRoot = [System.IO.Path]::GetFullPath([string]$mObj.workspaceRoot).TrimEnd('\')
        if (-not [string]::Equals($mRoot, $RootFull, [System.StringComparison]::OrdinalIgnoreCase)) { throw ("manifest workspace mismatch: {0} vs {1}" -f $mRoot, $RootFull) }
    } catch {
        Write-Host ("[RenameThreeBody] ROLLBACK PREFLIGHT ERROR: {0}" -f $_.Exception.Message)
        exit 20
    }
    $runDir = Split-Path -Parent $manifestPath
    if ($DryRun) {
        Write-Host '================ RenameThreeBody Rollback DryRun (read-only) ================'
        Write-Host ("manifest={0} status={1} runId={2}" -f $manifestPath, $mObj.status, $mObj.runId)
        foreach ($line in @(Get-RollbackPlanLines -ManifestObj $mObj)) { Write-Host ("  " + $line) }
        Write-Host 'RESULT: ROLLBACK_PLAN_ONLY (no files moved)'
        exit 0
    }
    if (-not $IsolatedFixture) {
        $blockers = @(Get-EnvironmentBlockers -Seconds $QuietSeconds)
        if ($blockers.Count -gt 0) {
            Write-Host '================ RenameThreeBody Rollback BLOCKED ================'
            foreach ($b in $blockers) { Write-Host ("  BLOCK: {0}" -f $b) }
            Write-Host 'RESULT: BLOCKED (no files moved)'
            exit 10
        }
    }
    Write-Host '================ RenameThreeBody Rollback ================'
    Write-Host ("manifest={0} status={1} runId={2}" -f $manifestPath, $mObj.status, $mObj.runId)
    try { $rb = Invoke-RollbackCore -ManifestObj $mObj -RunDir $runDir -Reason 'manual-rollback' } catch {
        Write-Host ("[RenameThreeBody] ROLLBACK ERROR: {0}" -f $_.Exception.Message); exit 30
    }
    foreach ($a in @($rb.Actions)) { Write-Host ("  OK: #{0} {1} {2}" -f $a.index, $a.op, $a.result) }
    foreach ($i in @($rb.Issues)) { Write-Host ("  ISSUE: #{0} {1} :: {2}" -f $i.index, $i.op, $i.error) }
    Write-Host ("report={0}" -f $rb.ReportPath)
    if ($rb.Ok) { Write-Host 'RESULT: ROLLBACK_OK'; exit 0 }
    Write-Host 'RESULT: ROLLBACK_INCOMPLETE'; exit 30
}

# DryRun / Execute
$envBlockers = @()
if (-not $IsolatedFixture) {
    $envBlockers = @(Get-EnvironmentBlockers -Seconds $QuietSeconds)
}
$runIdForPlan = if ($mode -eq 'Execute') { (Get-Date -Format 'yyyyMMdd-HHmmss') } else { '__RUNID__' }
if ($mode -eq 'Execute') {
    if ($envBlockers.Count -gt 0) {
        Write-Host '================ RenameThreeBody Execute BLOCKED ================'
        Write-Host ("workspace={0}" -f $RootFull)
        foreach ($b in $envBlockers) { Write-Host ("  BLOCK: {0}" -f $b) }
        Write-Host 'RESULT: BLOCKED (nothing written)'
        exit 10
    }
    $baseRunId = $runIdForPlan
    $suffix = 1
    while (Test-Path -LiteralPath (Join-Path $RootFull ("Tools\RenameThreeBody\runs\" + $runIdForPlan))) {
        $runIdForPlan = "$baseRunId-$suffix"; $suffix++
    }
}
$planResult = $null
try {
    $planResult = Build-MigrationPlan -RunId $runIdForPlan
} catch {
    $planResult = [pscustomobject]@{ Errors = @($_.Exception.Message); Ops = @(); Rewrites = @(); Isolated = @(); RedirectSummary = $null }
}
if ($mode -eq 'DryRun') {
    Write-PlanReport -PlanResult $planResult -Blockers $envBlockers -PlanOnly
    if ($planResult.Errors.Count -gt 0) { exit 20 }
    if ($envBlockers.Count -gt 0) { exit 10 }
    exit 0
}
# Execute
if ($planResult.Errors.Count -gt 0) {
    Write-PlanReport -PlanResult $planResult -Blockers $envBlockers
    Write-Host 'RESULT: EXECUTE_PREFLIGHT_FAILED (nothing written)'
    exit 20
}
Write-Host '================ RenameThreeBody Execute ================'
Write-Host ("workspace={0} runId={1}" -f $RootFull, $runIdForPlan)
$execResult = Invoke-ExecutePlan -PlanResult $planResult -RunId $runIdForPlan
if (-not $execResult.Ok) {
    Write-Host ("RESULT: EXECUTE_FAILED (auto-rollback attempted) manifest={0}" -f $execResult.ManifestPath)
    exit 30
}
Write-Host ("manifest={0}" -f $execResult.ManifestPath)
$vr = Invoke-PostVerify -PhaseNote 'post-execute'
Write-Host ("post-execute verify: checks={0} failures={1}" -f $vr.Checks, $vr.Failures.Count)
foreach ($f in @($vr.Failures)) { Write-Host ("  VERIFY FAIL: {0}" -f $f) }
if ($vr.Failures.Count -gt 0) {
    Write-Host 'RESULT: EXECUTE_COMPLETED_BUT_VERIFY_FAILED (inspect manifest; manual rollback is available, nothing was auto-rolled back after a completed write plan)'
    exit 30
}
Write-Host 'RESULT: EXECUTE_OK'
Write-Host 'Next (non-compiling checks): node Tools\export_chaoge.cjs --check; node Tools\verify_data.cjs; python -B Tools\verify_ue_static.py; powershell -File Tools\RenameThreeBody\Rename-ThreeBody.ps1 -Verify'
Write-Host 'Next (C# bindings, after other UE tasks and after manually closing editor): run Stage\CSharp\Activate-UnrealSharp.ps1 -DryRun, then real activation, then Stage\CSharp\OpenEditor-WithUnrealSharp.ps1; see Tools\RenameThreeBody\README.md.'
exit 0
