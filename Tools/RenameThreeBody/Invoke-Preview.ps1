[CmdletBinding()]
param(
    [string]$WorkspaceRoot = 'E:\Projects\ThreeBody',
    [string]$PreviewRoot = ''
)

# Isolated fixture preview for Tools\RenameThreeBody\Rename-ThreeBody.ps1.
# It copies a representative subset of the real workspace into a temporary
# directory, runs DryRun -> Execute -> Verify -> read-only data/static checks ->
# Rollback -> DryRun there, and verifies byte-for-byte restoration.
# It NEVER compiles C++/C#, NEVER starts/kills an editor, and NEVER writes to
# the real workspace. Writes only under PreviewRoot (temp by default).

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
try { $OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Tool = Join-Path $Here 'Rename-ThreeBody.ps1'
$RootFull = [System.IO.Path]::GetFullPath($WorkspaceRoot).TrimEnd('\')
if (-not (Test-Path -LiteralPath $RootFull -PathType Container)) { Write-Host ("Sample preview: workspace missing: {0}" -f $RootFull); exit 2 }
if (-not (Test-Path -LiteralPath $Tool -PathType Leaf)) { Write-Host ("Sample preview: tool missing: {0}" -f $Tool); exit 2 }

if ([string]::IsNullOrWhiteSpace($PreviewRoot)) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $suffix = [Guid]::NewGuid().ToString('N').Substring(0, 8)
    $PreviewRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("RenameThreeBodyPreview-$stamp-$suffix")
} else {
    $PreviewRoot = [System.IO.Path]::GetFullPath($PreviewRoot).TrimEnd('\')
}
$tempFull = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath()).TrimEnd('\')
$toolParent = [System.IO.Path]::GetFullPath((Join-Path $RootFull 'Tools\RenameThreeBody')).TrimEnd('\')
$previewAllowed = ($PreviewRoot.StartsWith($tempFull + '\', [System.StringComparison]::OrdinalIgnoreCase)) -or
                  ($PreviewRoot.StartsWith($toolParent + '\', [System.StringComparison]::OrdinalIgnoreCase))
if (-not $previewAllowed) { Write-Host ("Sample preview: PreviewRoot must be under temp or {0}: {1}" -f $toolParent, $PreviewRoot); exit 2 }
if (Test-Path -LiteralPath $PreviewRoot) { Write-Host ("Sample preview: PreviewRoot already exists, refusing to mix runs: {0}" -f $PreviewRoot); exit 2 }

$Sample = Join-Path $PreviewRoot 'workspace'
[void][System.IO.Directory]::CreateDirectory($PreviewRoot)

function Copy-TreeFromRoot {
    param([string]$Rel)
    $src = Join-Path $RootFull ($Rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $src -PathType Container)) { throw ("sample copy missing directory: {0}" -f $Rel) }
    $dst = Join-Path $Sample ($Rel -replace '/', '\')
    $parent = Split-Path -Parent $dst
    if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
    Copy-Item -LiteralPath $src -Destination $dst -Recurse -Force
}

function Copy-FileFromRoot {
    param([string]$Rel)
    $src = Join-Path $RootFull ($Rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw ("sample copy missing file: {0}" -f $Rel) }
    $dst = Join-Path $Sample ($Rel -replace '/', '\')
    $parent = Split-Path -Parent $dst
    if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
    Copy-Item -LiteralPath $src -Destination $dst -Force
}

function Write-SampleText {
    param([string]$Rel, [string]$Text)
    $dst = Join-Path $Sample ($Rel -replace '/', '\')
    $parent = Split-Path -Parent $dst
    if ($parent) { [void][System.IO.Directory]::CreateDirectory($parent) }
    [System.IO.File]::WriteAllText($dst, $Text, (New-Object System.Text.UTF8Encoding($false)))
}

function Get-Sha256File {
    param([string]$FullPath)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $stream = [System.IO.File]::OpenRead($FullPath)
    try { return ([BitConverter]::ToString($sha.ComputeHash($stream)) -replace '-', '').ToLowerInvariant() }
    finally { $stream.Dispose(); $sha.Dispose() }
}

function Get-Snapshot {
    param([string]$Base)
    $map = @{}
    $files = @(Get-ChildItem -LiteralPath $Base -Recurse -File -Force -ErrorAction SilentlyContinue | Sort-Object FullName)
    foreach ($fi in $files) {
        $rel = $fi.FullName.Substring($Base.Length + 1) -replace '\\', '/'
        if ($rel -match '(?i)^Tools/RenameThreeBody(/|$)') { continue }
        $map[$rel] = Get-Sha256File $fi.FullName
    }
    return $map
}

function Invoke-ToolInSample {
    param([string[]]$ToolArgs, [string]$LogName)
    $all = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $Tool, '-WorkspaceRoot', $Sample, '-IsolatedFixture') + $ToolArgs
    $oldEap = $ErrorActionPreference
    $lines = @()
    try {
        $ErrorActionPreference = 'Continue'
        $lines = @(& powershell @all 2>&1 | ForEach-Object { [string]$_ })
        $code = [int]$LASTEXITCODE
    } finally {
        $ErrorActionPreference = $oldEap
    }
    $text = ($lines -join "`n")
    [System.IO.File]::WriteAllText((Join-Path $PreviewRoot $LogName), $text + "`n", (New-Object System.Text.UTF8Encoding($false)))
    return [pscustomobject]@{ ExitCode = $code; Text = $text }
}

$results = New-Object System.Collections.ArrayList
function Add-Result {
    param([string]$Name, [bool]$Pass, [string]$Detail = '')
    [void]$results.Add([pscustomobject]@{ name = $Name; pass = $Pass; detail = $Detail })
    $tag = if ($Pass) { 'PASS' } else { 'FAIL' }
    Write-Host ("[{0}] {1}{2}" -f $tag, $Name, $(if ($Detail) { ' :: ' + $Detail } else { '' }))
}

try {
    # Build representative isolated fixture from real project files (read-only).
    Copy-FileFromRoot 'ChaogeUE5.uproject'
    Copy-FileFromRoot 'AGENTS.md'
    Copy-FileFromRoot 'README.md'
    Copy-FileFromRoot '.gitignore'
    Copy-TreeFromRoot 'Config'
    Copy-TreeFromRoot 'Source'
    Copy-TreeFromRoot 'Script'
    Copy-TreeFromRoot 'Stage/CSharp/Overlay'
    Copy-TreeFromRoot 'Stage/CSharp/Source'
    foreach ($f in @('Stage/CSharp/Activate-UnrealSharp.ps1', 'Stage/CSharp/Build-Rules.ps1', 'Stage/CSharp/OpenEditor-WithUnrealSharp.ps1', 'Stage/CSharp/README.md')) {
        Copy-FileFromRoot $f
    }
    Copy-TreeFromRoot 'docs/UE5'
    Copy-TreeFromRoot 'Content/Data'
    Copy-TreeFromRoot 'Content/Chaoge/Fire'
    Copy-TreeFromRoot 'Content/Chaoge/SurfaceNext'
    Copy-TreeFromRoot 'Content/Chaoge/Surface/Materials'
    Write-SampleText 'Content/Chaoge/Cast/MHC_Bo_Candidate.uasset' 'sample protected uasset bytes (do not touch)'
    Copy-FileFromRoot 'Web/js/chaoge-data.js'

    $toolsDst = Join-Path $Sample 'Tools'
    [void][System.IO.Directory]::CreateDirectory($toolsDst)
    foreach ($fi in @(Get-ChildItem -LiteralPath (Join-Path $RootFull 'Tools') -File -Force | Where-Object { $_.Extension -in @('.ps1', '.py', '.cjs', '.json') })) {
        Copy-Item -LiteralPath $fi.FullName -Destination (Join-Path $toolsDst $fi.Name) -Force
    }
    foreach ($sub in @('Cast', 'FabPass01', 'FabScene', 'ResidentReview')) {
        $src = Join-Path $RootFull ('Tools\' + $sub)
        if (Test-Path -LiteralPath $src -PathType Container) {
            Copy-Item -LiteralPath $src -Destination (Join-Path $toolsDst $sub) -Recurse -Force
        }
    }

    # Synthetic old generated artifacts exercise isolation paths.
    Write-SampleText 'Binaries/Win64/ChaogeUE5Editor.target' '{"TargetName":"ChaogeUE5Editor"}'
    Write-SampleText 'Binaries/Win64/UnrealEditor-ChaogeUE5.dll' 'old native module placeholder'
    Write-SampleText 'Binaries/Win64/UnrealEditor-ChaogeUE5.pdb' 'old native pdb placeholder'
    Write-SampleText 'Binaries/Win64/UnrealEditor-ChaogeUE5.patch_0.exe' 'old patch placeholder'
    Write-SampleText 'Binaries/Win64/UnrealEditor.modules' '{"Modules":{"ChaogeUE5":"UnrealEditor-ChaogeUE5.dll"}}'
    Write-SampleText 'Binaries/Win64/UnrealEditor.uclasses' 'old classes placeholder'
    Write-SampleText 'Binaries/Managed/net10.0/ChaogeGameplay.dll' 'old managed gameplay placeholder'
    Write-SampleText 'Binaries/Managed/net10.0/ChaogeUE5.dll' 'old managed glue placeholder'
    Write-SampleText 'Binaries/Managed/net10.0/ChaogeUE5.RuntimeGlue.dll' 'old runtime glue placeholder'
    Write-SampleText 'Binaries/Managed/net10.0/UserCode.LoadOrder.json' '{"LoadOrder":["ChaogeGameplay","ChaogeUE5.RuntimeGlue"]}'
    Write-SampleText 'Binaries/Managed/net10.0/GlueCode.LoadOrder.json' '{"LoadOrder":["ChaogeUE5"]}'
    Write-SampleText 'Intermediate/Build/BuildRules/ChaogeUE5ModuleRules.dll' 'old rules placeholder'
    Write-SampleText 'Intermediate/Build/Win64/ChaogeUE5Editor/sentinel.txt' 'old target dir'
    Write-SampleText 'Intermediate/Build/Win64/x64/ChaogeUE5Editor/sentinel.txt' 'old x64 target dir'
    Write-SampleText 'Intermediate/Build/Win64/UnrealEditor/Inc/ChaogeUE5/UHT/sentinel.h' 'old uht dir'
    Write-SampleText 'Intermediate/Build/Win64/x64/UnrealEditor/Development/ChaogeUE5/sentinel.obj' 'old obj dir'
    Write-SampleText 'Intermediate/UnrealSharp/UHT/Editor/ChaogeUE5/ChaogeUE5.csproj' '<Project />'
    Write-SampleText 'Intermediate/UnrealSharp/Build/Editor/sentinel.sln' 'old glue solution'

    $before = Get-Snapshot $Sample
    $beforeJson = @()
    foreach ($k in @($before.Keys | Sort-Object)) { $beforeJson += [pscustomobject]@{ path = $k; sha256 = $before[$k] } }
    [System.IO.File]::WriteAllText((Join-Path $PreviewRoot 'before-snapshot.json'), (($beforeJson | ConvertTo-Json -Depth 4) + "`n"), (New-Object System.Text.UTF8Encoding($false)))
    Add-Result 'fixture copied outside real workspace' $true ("files={0} root={1}" -f $before.Count, $PreviewRoot)

    $dry = Invoke-ToolInSample -ToolArgs @('-DryRun', '-HidePlan') -LogName 'dryrun.log'
    Add-Result 'DryRun exit 0' ($dry.ExitCode -eq 0) ("exit=" + $dry.ExitCode)

    $exec = Invoke-ToolInSample -ToolArgs @('-Execute') -LogName 'execute.log'
    Add-Result 'Execute exit 0' ($exec.ExitCode -eq 0) ("exit=" + $exec.ExitCode)

    $runRoot = Join-Path $Sample 'Tools\RenameThreeBody\runs'
    $manifestInfo = $null
    if (Test-Path -LiteralPath $runRoot -PathType Container) {
        $manifestInfo = @(Get-ChildItem -LiteralPath $runRoot -Recurse -Filter manifest.json -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1)
    }
    $manifestObj = $null
    if ($manifestInfo -and $manifestInfo.Count -gt 0) {
        $manifestObj = [System.IO.File]::ReadAllText($manifestInfo[0].FullName, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    }
    Add-Result 'manifest written and completed' (($null -ne $manifestObj) -and ([string]$manifestObj.status -eq 'completed')) ("status=" + $(if ($manifestObj) { $manifestObj.status } else { 'missing' }))

    Add-Result 'new uproject exists' (Test-Path -LiteralPath (Join-Path $Sample 'ThreeBody.uproject') -PathType Leaf)
    Add-Result 'old uproject absent' (-not (Test-Path -LiteralPath (Join-Path $Sample 'ChaogeUE5.uproject')))
    Add-Result 'new module dir/build exists' (Test-Path -LiteralPath (Join-Path $Sample 'Source\ThreeBody\ThreeBody.Build.cs') -PathType Leaf)
    Add-Result 'old module dir absent' (-not (Test-Path -LiteralPath (Join-Path $Sample 'Source\ChaogeUE5')))
    $newCsproj = Join-Path $Sample 'Script\ThreeBodyGameplay.csproj'
    $newCsText = if (Test-Path -LiteralPath $newCsproj) { [System.IO.File]::ReadAllText($newCsproj, [System.Text.Encoding]::UTF8) } else { '' }
    Add-Result 'C# project renamed/assembly/namespace updated' ($newCsText.Contains('ThreeBodyGameplay') -and $newCsText.Contains('ThreeBody.Gameplay'))
    $newBridge = Join-Path $Sample 'Script\ThreeBodyFireRulesBridge.cs'
    $newBridgeText = if (Test-Path -LiteralPath $newBridge) { [System.IO.File]::ReadAllText($newBridge, [System.Text.Encoding]::UTF8) } else { '' }
    Add-Result 'C# bridge renamed/UClass matches' ($newBridgeText.Contains('UThreeBodyFireRulesBridge') -and $newBridgeText.Contains('namespace ThreeBody.Gameplay'))
    Add-Result 'old RuntimeGlue isolated' (-not (Test-Path -LiteralPath (Join-Path $Sample 'Script\ChaogeUE5.RuntimeGlue')))
    $runId = if ($manifestObj) { [string]$manifestObj.runId } else { '' }
    $isoGlue = if ($runId) { Join-Path $Sample ("Tools\RenameThreeBody\backups\$runId\isolated\Script\ChaogeUE5.RuntimeGlue") } else { '' }
    Add-Result 'old RuntimeGlue backup exists' ([bool]$isoGlue -and (Test-Path -LiteralPath $isoGlue -PathType Container))
    Add-Result 'old managed DLL absent from active path' (-not (Test-Path -LiteralPath (Join-Path $Sample 'Binaries\Managed\net10.0\ChaogeGameplay.dll')))
    $isoDll = if ($runId) { Join-Path $Sample ("Tools\RenameThreeBody\backups\$runId\isolated\Binaries\Managed\net10.0\ChaogeGameplay.dll") } else { '' }
    Add-Result 'old managed DLL backup exists' ([bool]$isoDll -and (Test-Path -LiteralPath $isoDll -PathType Leaf))
    Add-Result 'Stage overlay renamed' ((Test-Path -LiteralPath (Join-Path $Sample 'Stage\CSharp\Overlay\ThreeBody.uproject') -PathType Leaf) -and -not (Test-Path -LiteralPath (Join-Path $Sample 'Stage\CSharp\Overlay\ChaogeUE5.uproject')))
    $engText = if (Test-Path -LiteralPath (Join-Path $Sample 'Config\DefaultEngine.ini')) { [System.IO.File]::ReadAllText((Join-Path $Sample 'Config\DefaultEngine.ini'), [System.Text.Encoding]::UTF8) } else { '' }
    Add-Result 'DefaultEngine GameMode + CoreRedirects present' ($engText.Contains('GlobalDefaultGameMode=/Script/ThreeBody.ThreeBodyGameMode') -and $engText.Contains('+PackageRedirects=(OldName="/Script/ChaogeUE5",NewName="/Script/ThreeBody")'))

    $protectedOk = $true
    $protectedDetail = ''
    foreach ($k in @($before.Keys | Sort-Object)) {
        if ($k.StartsWith('Content/Chaoge/', [System.StringComparison]::Ordinal) -or $k -eq 'Web/js/chaoge-data.js' -or $k -eq 'Content/Data/chaoge-terrain.bin') {
            $p = Join-Path $Sample ($k -replace '/', '\')
            if (-not (Test-Path -LiteralPath $p -PathType Leaf) -or (Get-Sha256File $p) -ne $before[$k]) { $protectedOk = $false; $protectedDetail = $k; break }
        }
    }
    Add-Result 'protected asset/data files byte-identical after Execute' $protectedOk $protectedDetail

    $verify = Invoke-ToolInSample -ToolArgs @('-Verify') -LogName 'verify.log'
    Add-Result 'tool Verify exit 0' ($verify.ExitCode -eq 0) ("exit=" + $verify.ExitCode)

    $nodeCheckOk = $false; $verifyDataOk = $false; $pyStaticOk = $false
    $nodeCheckOut = ''; $verifyDataOut = ''; $pyStaticOut = ''
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($nodeCmd) {
        Push-Location -LiteralPath $Sample
        $oldEap = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $nodeCheckOut = (@(& node Tools/export_chaoge.cjs --check 2>&1 | ForEach-Object { [string]$_ }) -join "`n"); $nodeCheckCode = [int]$LASTEXITCODE
            $verifyDataOut = (@(& node Tools/verify_data.cjs 2>&1 | ForEach-Object { [string]$_ }) -join "`n"); $verifyDataCode = [int]$LASTEXITCODE
        } finally { $ErrorActionPreference = $oldEap; Pop-Location }
        $nodeCheckOk = ($nodeCheckCode -eq 0)
        $verifyDataOk = ($verifyDataCode -eq 0)
        [System.IO.File]::WriteAllText((Join-Path $PreviewRoot 'node-export-check.log'), $nodeCheckOut + "`n", (New-Object System.Text.UTF8Encoding($false)))
        [System.IO.File]::WriteAllText((Join-Path $PreviewRoot 'node-verify-data.log'), $verifyDataOut + "`n", (New-Object System.Text.UTF8Encoding($false)))
    }
    if ($pythonCmd) {
        Push-Location -LiteralPath $Sample
        $oldEap = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $pyStaticOut = (@(& python -B Tools/verify_ue_static.py 2>&1 | ForEach-Object { [string]$_ }) -join "`n"); $pyStaticCode = [int]$LASTEXITCODE
        } finally { $ErrorActionPreference = $oldEap; Pop-Location }
        $pyStaticOk = ($pyStaticCode -eq 0)
        [System.IO.File]::WriteAllText((Join-Path $PreviewRoot 'python-verify-static.log'), $pyStaticOut + "`n", (New-Object System.Text.UTF8Encoding($false)))
    }
    Add-Result 'node export_chaoge.cjs --check exit 0' $nodeCheckOk ("exit=" + $(if ($nodeCmd) { $nodeCheckCode } else { 'node-missing' }))
    Add-Result 'node verify_data.cjs exit 0' $verifyDataOk ("exit=" + $(if ($nodeCmd) { $verifyDataCode } else { 'node-missing' }))
    Add-Result 'python verify_ue_static.py exit 0' $pyStaticOk ("exit=" + $(if ($pythonCmd) { $pyStaticCode } else { 'python-missing' }))

    # Simulate post-migration generated artifacts (like a rebuild/editor restart
    # would create under new names) without compiling anything; rollback must
    # quarantine them before restoring old generated artifacts.
    Write-SampleText 'Script/ThreeBody.RuntimeGlue/Generated.cs' '// simulated post-migration generated runtime glue'
    Write-SampleText 'Script/ManagedThreeBody.sln' 'simulated new solution'
    Write-SampleText 'Script/bin/Release/net10.0/ThreeBodyGameplay.dll' 'simulated post-migration bin'
    Write-SampleText 'Binaries/Win64/UnrealEditor-ThreeBody.dll' 'simulated post-migration native module'
    Write-SampleText 'Binaries/Win64/UnrealEditor.modules' '{"Modules":{"ThreeBody":"UnrealEditor-ThreeBody.dll"}}'
    Write-SampleText 'Binaries/Managed/net10.0/ThreeBodyGameplay.dll' 'simulated post-migration managed gameplay'
    Write-SampleText 'Binaries/Managed/net10.0/ThreeBody.RuntimeGlue.dll' 'simulated post-migration runtime glue dll'
    Write-SampleText 'Binaries/Managed/net10.0/ThreeBody.dll' 'simulated post-migration glue dll'
    Write-SampleText 'Binaries/Managed/net10.0/UserCode.LoadOrder.json' '{"LoadOrder":["ThreeBodyGameplay","ThreeBody.RuntimeGlue"]}'
    Write-SampleText 'Intermediate/UnrealSharp/UHT/Editor/ThreeBody/ThreeBody.generated.cs' '// simulated new binding'
    Write-SampleText 'Intermediate/UnrealSharp/Build/Editor/sentinel.sln' 'simulated new glue solution'
    Write-SampleText 'Stage/CSharp/Source/ThreeBodyFireRules/bin/Release/net10.0/ThreeBodyFireRules.dll' 'simulated new rules dll'

    if (-not $manifestInfo -or $manifestInfo.Count -eq 0) { throw 'manifest missing; cannot exercise rollback' }
    $rbPlan = Invoke-ToolInSample -ToolArgs @('-Rollback', '-DryRun', '-Manifest', $manifestInfo[0].FullName) -LogName 'rollback-dryrun.log'
    Add-Result 'Rollback DryRun exit 0' ($rbPlan.ExitCode -eq 0) ("exit=" + $rbPlan.ExitCode)
    $rb = Invoke-ToolInSample -ToolArgs @('-Rollback', '-Manifest', $manifestInfo[0].FullName) -LogName 'rollback.log'
    Add-Result 'Rollback exit 0' ($rb.ExitCode -eq 0) ("exit=" + $rb.ExitCode)

    $after = Get-Snapshot $Sample
    $missing = New-Object System.Collections.ArrayList
    $changed = New-Object System.Collections.ArrayList
    $extra = New-Object System.Collections.ArrayList
    foreach ($k in @($before.Keys | Sort-Object)) {
        if (-not $after.ContainsKey($k)) { [void]$missing.Add($k); continue }
        if ($after[$k] -ne $before[$k]) { [void]$changed.Add($k) }
    }
    foreach ($k in @($after.Keys | Sort-Object)) {
        if (-not $before.ContainsKey($k)) { [void]$extra.Add($k) }
    }
    Add-Result 'rollback restored every original file byte-for-byte' (($missing.Count -eq 0) -and ($changed.Count -eq 0)) ("missing=" + $missing.Count + " changed=" + $changed.Count)
    Add-Result 'rollback left no extra files outside tool backup/runs' ($extra.Count -eq 0) ("extra=" + ($extra -join ', '))
    $quarantine = if ($runId) { Join-Path $Sample ("Tools\RenameThreeBody\backups\$runId\quarantine") } else { '' }
    Add-Result 'rollback quarantine evidence exists (no delete)' ([bool]$quarantine -and (Test-Path -LiteralPath $quarantine -PathType Container))
    $postQ = if ($runId) { Join-Path $Sample ("Tools\RenameThreeBody\backups\$runId\quarantine-postmigration") } else { '' }
    $postQGlue = @()
    if ([bool]$postQ -and (Test-Path -LiteralPath $postQ -PathType Container)) {
        $postQGlue = @(Get-ChildItem -LiteralPath $postQ -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.FullName -like '*\Script\ThreeBody.RuntimeGlue\Generated.cs' })
    }
    Add-Result 'post-migration generated artifacts quarantined safely' ([bool]$postQ -and (Test-Path -LiteralPath $postQ -PathType Container) -and ($postQGlue.Count -ge 1) -and -not (Test-Path -LiteralPath (Join-Path $Sample 'Script\ThreeBody.RuntimeGlue')))

    $dry2 = Invoke-ToolInSample -ToolArgs @('-DryRun', '-HidePlan') -LogName 'dryrun-after-rollback.log'
    Add-Result 'DryRun after rollback exit 0' ($dry2.ExitCode -eq 0) ("exit=" + $dry2.ExitCode)
} catch {
    Add-Result 'preview runner exception' $false $_.Exception.Message
}

$failed = @($results.ToArray() | Where-Object { -not $_.pass })
$summary = [pscustomobject]@{
    schema = 'threebody-rename-preview-summary-v1'
    completedAt = [DateTime]::UtcNow.ToString('o')
    previewRoot = $PreviewRoot
    workspaceRoot = $RootFull
    passed = ($results.Count - $failed.Count)
    failed = $failed.Count
    results = @($results.ToArray())
}
[System.IO.File]::WriteAllText((Join-Path $PreviewRoot 'summary.json'), ($summary | ConvertTo-Json -Depth 8) + "`n", (New-Object System.Text.UTF8Encoding($false)))
Write-Host ''
Write-Host ("SUMMARY: {0} passed, {1} failed; evidence root: {2}" -f $summary.passed, $summary.failed, $PreviewRoot)
if ($failed.Count -gt 0) {
    Write-Host 'FAILED CHECKS:'
    foreach ($f in $failed) { Write-Host ("  - {0} :: {1}" -f $f.name, $f.detail) }
    exit 1
}
Write-Host 'RESULT: PREVIEW_PASS'
exit 0
