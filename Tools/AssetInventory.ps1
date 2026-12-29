#requires -Version 7.0
[CmdletBinding(DefaultParameterSetName='Verify')]
param(
    [Parameter(ParameterSetName='Verify')]
    [ValidateSet('All','Content','Stage','Web','docs')]
    [string]$Scope = 'All',
    [Parameter(Mandatory,ParameterSetName='Update')]
    [switch]$Update
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = Join-Path $root 'Manifests/SHA256.tsv'
$header = "sha256`tbytes`tpath"
$entries = [Collections.Generic.Dictionary[string,string]]::new([StringComparer]::Ordinal)
$lines = [IO.File]::ReadLines($manifest)
$first = $true
foreach ($line in $lines) {
    if ($first) {
        if ($line -cne $header) { throw 'Unexpected asset inventory header' }
        $first = $false
        continue
    }
    $parts = $line.Split("`t")
    if ($parts.Count -ne 3 -or $parts[0] -cnotmatch '^[a-f0-9]{64}$' -or
        $parts[1] -notmatch '^\d+$' -or $parts[2] -cnotmatch '^(Content|Stage|Web|docs)/.+' -or
        $parts[2] -match '[:\\]|(^|/)\.{1,2}(/|$)') { throw "Invalid asset record: $line" }
    $entries.Add($parts[2], $line)
}
if (!$entries.Count) { throw 'Empty asset inventory' }

function Get-InventoryCandidates([string]$ExcludeFile) {
    $paths = git -C $root -c core.longpaths=true -c core.quotePath=false ls-files --others --exclude-from=$ExcludeFile
    if ($LASTEXITCODE) { throw 'Git inventory failed' }
    return $paths
}

if ($Update) {
    # Compare two sets of untracked files. Never index builds, backups or private references.
    $ignore = Join-Path $root '.gitignore'
    $rules = [IO.File]::ReadAllText($ignore) -split '(?m)^# Local asset packages', 2
    if ($rules.Count -ne 2) { throw 'Missing asset boundary in .gitignore' }
    $temp = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($temp, $rules[0])
        $assets = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
        foreach ($path in Get-InventoryCandidates $temp) {
            if ($path -cmatch '^(Content|Stage|Web|docs)/') { [void]$assets.Add($path) }
        }
        foreach ($path in Get-InventoryCandidates $ignore) {
            [void]$assets.Remove($path)
            if (([IO.FileInfo]::new((Join-Path $root $path))).Length -ge 1MB) {
                throw "Classify this large file in .gitignore before updating: $path"
            }
        }
    } finally { [IO.File]::Delete($temp) }
    foreach ($path in $entries.Keys) {
        if (!$assets.Contains($path)) { throw "Missing or reclassified asset. Review its inventory row first: $path" }
    }
    $paths = [string[]]@($assets)
} else {
    $paths = [string[]]@($entries.Keys | Where-Object { $Scope -eq 'All' -or $_.StartsWith("$Scope/", [StringComparison]::OrdinalIgnoreCase) })
}
if (!$paths.Count) { throw 'No matching assets' }
[Array]::Sort($paths, [StringComparer]::Ordinal)
$bad = 0
$output = [Collections.Generic.List[string]]::new()
$output.Add($header)
foreach ($path in $paths) {
    $full = Join-Path $root $path
    $file = [IO.FileInfo]::new($full)
    if (!$file.Exists) { Write-Warning "Missing: $path"; $bad++; continue }
    $size = $file.Length
    $stamp = $file.LastWriteTimeUtc
    if (!$Update -and $size -ne [long]$entries[$path].Split("`t")[1]) {
        Write-Warning "Size mismatch: $path"; $bad++; continue
    }
    $hash = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash.ToLowerInvariant()
    $file.Refresh()
    if (!$file.Exists -or $file.Length -ne $size -or $stamp -ne $file.LastWriteTimeUtc) { throw "Changed during read: $path" }
    $row = "$hash`t$size`t$path"
    if ($Update) { $output.Add($row) }
    elseif ($entries[$path] -cne $row) { Write-Warning "SHA256 mismatch: $path"; $bad++ }
}
if ($bad) { throw "$bad failed out of $($paths.Count) assets" }
if ($Update) {
    $next = "$manifest.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllText($next, ($output -join "`n") + "`n")
    [IO.File]::Move($next, $manifest, $true)
}
Write-Output "$($PSCmdlet.ParameterSetName) OK ($($paths.Count) assets)"
