[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Execute,
    [switch]$Verify,
    [switch]$Rollback,
    [string]$Manifest = '',
    [string]$WorkspaceRoot = 'E:\Projects\ThreeBody',
    [ValidateRange(0, 86400)]
    [int]$QuietSeconds = 120
)

# ChaogeUE5 -> 仓库根目录 + 网页版 -> Web/ 一次性迁移脚本
# 设计原则：
#   * 默认/显式 -DryRun 完全只读，不创建目录、不写清单、不移动文件。
#   * -Execute 必须显式指定；先做完整预检（编辑器/构建进程、静默期、固定路径集合、哈希、大小写冲突），
#     任一阻断项存在即退出，不写任何文件。
#   * 所有文件操作只有两类：把已存在路径 move 到不存在的目标（绝不覆盖），或在确认不存在的路径 create 新文件。
#   * 不执行 git 命令，不触碰 .git，不提交、不重置、不删除/清理任何用户文件。
#   * -Rollback 按 move-manifest.json 逆序回退；新产生的文件移入 quarantine 而不是删除。
#   * -Verify 迁移后只读复核（语法、结构、路径引用、Stage 隔离、只读校验脚本）。

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
try { $OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

# ---------------------------------------------------------------------------
# 模式解析
# ---------------------------------------------------------------------------
$mode = ''
$previewOnly = $false
if ($Rollback) {
    if ($Execute -or $Verify) { Write-Host '[Relocate] ERROR: -Rollback 不能与 -Execute/-Verify 同用（可加 -DryRun 预览）。'; exit 2 }
    $mode = 'Rollback'
    $previewOnly = [bool]$DryRun
} elseif ($Verify) {
    if ($Execute) { Write-Host '[Relocate] ERROR: -Verify 不能与 -Execute 同用。'; exit 2 }
    $mode = 'Verify'
    $previewOnly = [bool]$DryRun
} elseif ($Execute) {
    if ($DryRun) { Write-Host '[Relocate] ERROR: -Execute 与 -DryRun 不能同时使用。'; exit 2 }
    $mode = 'Execute'
} else {
    $mode = 'DryRun'
    $DryRun = $true
}

$RootFull = [System.IO.Path]::GetFullPath($WorkspaceRoot).TrimEnd('\')
$ExpectedRoot = 'E:\Projects\ThreeBody'
if (-not [string]::Equals($RootFull, $ExpectedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    Write-Host ("[Relocate] ERROR: 工作区必须是 {0}，收到 {1}" -f $ExpectedRoot, $RootFull)
    exit 20
}
if (-not (Test-Path -LiteralPath $RootFull -PathType Container)) {
    Write-Host ("[Relocate] ERROR: 工作区不存在: {0}" -f $RootFull)
    exit 20
}

$ExpectedHashes = [ordered]@{
    'README.md'                                      = 'fe15464c2e9021a9f434863674bf38064354d8de2aba273adb30d147a6fb2932'
    '.gitignore'                                     = '2ad9f489769991e062099dcb37302607a33b7dbced29cb806e765a324aa27eba'
    '.gitattributes'                                 = '6c61951f722281bbce252faf7449f3982461f18c2c532647258e42580a3ed689'
    'ChaogeUE5/README.md'                            = '89a866377e854766b41843235780330ea4a4f36d39e2769092fc2916394fa274'
    'ChaogeUE5/.gitignore'                           = '662233f444d857fe48a46825f2d984dac3b228d8236a1964e27b7ee2f9028dc9'
    'ChaogeUE5/ChaogeUE5.uproject'                   = '1cb3c74977e60bde6cdd821219d635215c01bbdd268117da7e61e25ad22da60f'
    'ChaogeUE5/Tools/export_chaoge.cjs'              = 'b256f772e92818e181e58dc4a951610b6260aa83a54d99252f1299f5034bb4f3'
    'ChaogeUE5/Tools/verify_data.cjs'                = '0e5a9445732647720908f1a8b4c992e22d74bbb93f8919a1f0e0bad59c41dd4b'
    'ChaogeUE5/Tools/render_preview.py'              = '7f1223d29bffa3cce750d8cfb71467026257ca25b97a080551eb5051e8765d02'
    'ChaogeUE5/Tools/verify_ue_static.py'            = '957e1b18386eb126e7f0bc6043aa198c8579f084d7e17765a937b53e924fb284'
    'ChaogeUE5/Tools/EditorPIE.py'                   = '51bd3a706945bf380dd935a5294d6e0887c48df7cbf795df5d0ec9e0a34cc359'
    'ChaogeUE5/Docs/DATA_FORMAT.md'                  = '843079073bc155ac99a36f3e1ff7b564cb8eddf22df46c2cf1c8eb76604aed1b'
    'ChaogeUE5/Docs/CAST_REFERENCE.md'               = 'bbc06a8eb36d5f506b3264865e3ef00e7a6e2aa9ff5d10c727e224760da8b04b'
    'ChaogeUE5/Docs/LowSpec.md'                      = '5acd7b9357081391eff690fd2aaf6030548b26fd51de8ecd943e1fbe2547b074'
    'ChaogeUE5/Tools/ResidentReview/README.md'       = '209e9783949598345000c98f93065812000a42eb0972fa69260710b32df62303'
    'tools/README.md'                                = '11a8d5d2c53471b80d1e0e7ca38892cfb977bf271ab3d40cd2b8ddbf0ef54d55'
}

$ExpectedRootEntries = @(
    '.git', '.gitattributes', '.gitignore', 'LICENSE', 'README.md',
    'index.html', 'js', 'css', 'assets', 'docs', 'tools',
    'reference', 'releases', '_archive', 'ChaogeUE5'
)
$ExpectedSourceEntries = @(
    '.gitignore', 'AGENTS.md', 'Binaries', 'ChaogeUE5.uproject', 'Config',
    'Content', 'DerivedDataCache', 'Docs', 'Intermediate', 'README.md',
    'Saved', 'Source', 'Stage', 'Tools'
)
$RootFileEntries = @('.gitattributes', '.gitignore', 'LICENSE', 'README.md', 'index.html')
$SourceFileEntries = @('.gitignore', 'AGENTS.md', 'ChaogeUE5.uproject', 'README.md')

# ---------------------------------------------------------------------------
# 通用工具（全部校验绝对路径在工作区内）
# ---------------------------------------------------------------------------
function Get-WorkspacePath {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    if ([string]::IsNullOrWhiteSpace($RelPath)) { throw '空相对路径' }
    $norm = ($RelPath -replace '/', '\').Trim()
    if ($norm.EndsWith('\')) { $norm = $norm.TrimEnd('\') }
    if ([System.IO.Path]::IsPathRooted($norm)) { throw ("不是相对路径: {0}" -f $RelPath) }
    $segments = $norm.Split('\')
    foreach ($s in $segments) {
        if ($s -eq '' -or $s -eq '.' -or $s -eq '..') { throw ("非法相对路径段: {0}" -f $RelPath) }
    }
    $full = [System.IO.Path]::GetFullPath((Join-Path $RootFull $norm))
    $prefix = $RootFull + '\'
    if (-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw ("路径越出工作区: {0} -> {1}" -f $RelPath, $full)
    }
    return $full
}

function Get-NormRel {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    $n = (($RelPath -replace '/', '\').Trim()).Trim('\')
    $full = Get-WorkspacePath $n
    return $full.Substring($RootFull.Length + 1)
}

function Get-ManifestRel {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    return ((Get-NormRel $RelPath) -replace '\\', '/')
}

function Get-BytesSha256 {
    param([byte[]]$Data)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($Data)) -replace '-', '').ToLowerInvariant()
    } finally { $sha.Dispose() }
}

function Get-FileSha256 {
    param([Parameter(Mandatory = $true)][string]$FullPath)
    return Get-BytesSha256 ([System.IO.File]::ReadAllBytes($FullPath))
}

function Read-Utf8Text {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    $full = Get-WorkspacePath $RelPath
    $bytes = [System.IO.File]::ReadAllBytes($full)
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        return [System.Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3)
    }
    return [System.Text.Encoding]::UTF8.GetString($bytes)
}

function Convert-TextToBytes {
    param([Parameter(Mandatory = $true)][string]$Text)
    return (New-Object System.Text.UTF8Encoding($false)).GetBytes($Text)
}

function Replace-Counted {
    param(
        [Parameter(Mandatory = $true)][string]$Text,
        [Parameter(Mandatory = $true)][string]$Old,
        [Parameter(Mandatory = $true)][string]$New,
        [Parameter(Mandatory = $true)][int]$Expected
    )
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
        throw ("替换次数不符（期望 {0}，实际 {1}）: {2}" -f $Expected, $count, $Old)
    }
    return $sb.ToString()
}

function Get-ProcessBlockers {
    $list = New-Object System.Collections.ArrayList
    foreach ($n in @('UnrealEditor', 'UnrealEditor-Cmd', 'UnrealEditor-Win64-DebugGame', 'ChaogeUE5', 'UnrealBuildTool', 'ShaderCompileWorker', 'UnrealPak', 'UnrealVersionSelector')) {
        $procs = @(Get-Process -Name $n -ErrorAction SilentlyContinue)
        foreach ($p in $procs) {
            $pathText = ''
            try { if ($p.Path) { $pathText = ' path=' + $p.Path } } catch { }
            [void]$list.Add(("进程 {0} PID={1}{2}" -f $n, $p.Id, $pathText))
        }
    }
    try {
        $all = @(Get-CimInstance Win32_Process -ErrorAction Stop)
        $byId = @{}
        foreach ($p in $all) { $byId[[int]$p.ProcessId] = $p }
        # 跳过本进程及其祖先进程（例如调用本脚本的交互式 PowerShell/工具宿主）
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
            $pidValue = [int]$p.ProcessId
            if ($selfChain.Contains($pidValue)) { continue }
            $name = [string]$p.Name
            $cmd = [string]$p.CommandLine
            if ([string]::IsNullOrEmpty($cmd)) { continue }
            if ($name -match '^(dotnet|MSBuild|cl|link)\.exe$') {
                $lower = $cmd.ToLowerInvariant()
                if ($lower.Contains('e:\projects\threebody') -or $lower.Contains('chaogeue5')) {
                    [void]$list.Add(("构建相关进程 {0} PID={1}" -f $name, $pidValue))
                }
            } elseif ($name -match '^(powershell|pwsh)\.exe$' -and $cmd -match '(?i)(?:-File\s+|&\s*)["'']?[^"''\r\n]*Relocate\.ps1' -and $cmd -notmatch '(?i)opencode-cli') {
                [void]$list.Add(("另一个迁移脚本进程 {0} PID={1}" -f $name, $pidValue))
            }
        }
    } catch {
        [void]$list.Add(("无法读取进程命令行进行构建进程检查: {0}" -f $_.Exception.Message))
    }
    return @($list.ToArray())
}

function Get-QuietBlockers {
    param([int]$Seconds)
    if ($Seconds -le 0) { return @() }
    $cutoff = [DateTime]::UtcNow.AddSeconds(-$Seconds)
    $recent = New-Object System.Collections.ArrayList
    $files = @(Get-ChildItem -LiteralPath $RootFull -Recurse -Force -File -ErrorAction SilentlyContinue)
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($RootFull.Length + 1)
        if ($rel -match '(?i)^\.git\\') { continue }
        if ($rel -match '(?i)^(ChaogeUE5\\Tools\\Relocate|Tools\\Relocate)\\') { continue }
        if ($f.LastWriteTimeUtc -gt $cutoff) {
            [void]$recent.Add([pscustomobject]@{ Rel = $rel; Utc = $f.LastWriteTimeUtc })
        }
    }
    $result = @()
    foreach ($r in @($recent | Sort-Object Utc -Descending | Select-Object -First 8)) {
        $result += ("{0} 最近写入 {1:yyyy-MM-dd HH:mm:ss}Z" -f $r.Rel, $r.Utc)
    }
    if ($recent.Count -gt 8) {
        $result += ("另有 {0} 个文件在静默窗口内被修改" -f ($recent.Count - 8))
    }
    return $result
}

function Get-OldPathReferenceWarnings {
    param([string[]]$BaseRels, [string[]]$ExcludeRels = @())
    $exclude = New-Object 'System.Collections.Generic.HashSet[string]'
    foreach ($e in $ExcludeRels) { [void]$exclude.Add((Get-ManifestRel $e).ToLowerInvariant()) }
    $patterns = @(
        'E:\Projects\ThreeBody\ChaogeUE5', 'E:/Projects/ThreeBody/ChaogeUE5',
        'ChaogeUE5/Stage/', 'ChaogeUE5/Content/', 'ChaogeUE5/Tools/', 'ChaogeUE5/Saved/', 'ChaogeUE5/Docs/', 'ChaogeUE5/README.md'
    )
    $exts = @('.ps1', '.py', '.cjs', '.js', '.json', '.md', '.txt', '.ini', '.cs', '.h', '.cpp', '.patch')
    $out = New-Object System.Collections.ArrayList
    foreach ($baseRel in $BaseRels) {
        $baseFull = Get-WorkspacePath $baseRel
        if (-not (Test-Path -LiteralPath $baseFull -PathType Container)) { continue }
        $files = @(Get-ChildItem -LiteralPath $baseFull -Recurse -Force -File -ErrorAction SilentlyContinue | Where-Object {
            $rel = $_.FullName.Substring($RootFull.Length + 1)
            ($exts -contains $_.Extension) -and
            ($rel -notmatch '(?i)\\Relocate\\') -and
            ($rel -notmatch '(?i)\\(__pycache__|Vendor|Downloads|DotNet|\.dotnet-home|\.nuget-packages|bin|obj|Baseline|Overlay)\\')
        })
        foreach ($f in $files) {
            $rel = $f.FullName.Substring($RootFull.Length + 1)
            if ($exclude.Contains((Get-ManifestRel $rel).ToLowerInvariant())) { continue }
            $lines = @()
            try { $lines = [System.IO.File]::ReadAllLines($f.FullName) } catch { continue }
            for ($ln = 0; $ln -lt $lines.Length; $ln++) {
                $hit = $null
                foreach ($pat in $patterns) {
                    if ($lines[$ln].Contains($pat)) { $hit = $pat; break }
                }
                if ($null -ne $hit) {
                    [void]$out.Add(("{0}:{1}: 含旧路径引用 [{2}]" -f $rel, ($ln + 1), $hit))
                    break
                }
            }
            if ($out.Count -ge 25) { break }
        }
        if ($out.Count -ge 25) { break }
    }
    if ($out.Count -ge 25) { [void]$out.Add('（仅列前 25 条，可能还有更多）') }
    return @($out.ToArray())
}

# ---------------------------------------------------------------------------
# 迁移前结构与哈希预检
# ---------------------------------------------------------------------------
function Test-PreLayoutStructure {
    $blockers = New-Object System.Collections.ArrayList
    $rootAudit = Get-ChildItem -LiteralPath $RootFull -Force
    $rootNames = @($rootAudit | ForEach-Object { $_.Name })
    if (-not (Test-Path -LiteralPath (Join-Path $RootFull '.git') -PathType Container)) {
        [void]$blockers.Add('缺少根 .git 目录')
    }
    foreach ($n in $ExpectedRootEntries) {
        if ($rootNames -notcontains $n) { [void]$blockers.Add(("缺少预期根条目: {0}" -f $n)) }
    }
    foreach ($n in $rootNames) {
        if ($ExpectedRootEntries -notcontains $n) { [void]$blockers.Add(("根目录出现未预期条目: {0}" -f $n)) }
    }
    foreach ($g in @($rootAudit | Group-Object { $_.Name.ToLowerInvariant() })) {
        if ($g.Count -gt 1) { [void]$blockers.Add(("根目录大小写冲突: {0}" -f (($g.Group | ForEach-Object { $_.Name }) -join ', '))) }
    }
    foreach ($e in $rootAudit) {
        $isDir = $e.PSIsContainer
        $expectFile = ($RootFileEntries -contains $e.Name)
        if ($expectFile -and $isDir) { [void]$blockers.Add(("应为文件但实际是目录: {0}" -f $e.Name)) }
        if ((-not $expectFile) -and (-not $isDir) -and ($e.Name -ne '.git')) { [void]$blockers.Add(("应为目录但实际是文件: {0}" -f $e.Name)) }
        if (($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            [void]$blockers.Add(("根条目为重解析点/链接，拒绝处理: {0}" -f $e.Name))
        }
    }
    if (Test-Path -LiteralPath (Join-Path $RootFull 'Web')) {
        [void]$blockers.Add('Web 目标已存在，拒绝继续')
    }

    $srcFull = Get-WorkspacePath 'ChaogeUE5'
    if (-not (Test-Path -LiteralPath $srcFull -PathType Container)) {
        [void]$blockers.Add('缺少 ChaogeUE5 源目录')
        return @($blockers.ToArray())
    }
    $srcAudit = Get-ChildItem -LiteralPath $srcFull -Force
    $srcNames = @($srcAudit | ForEach-Object { $_.Name })
    foreach ($n in $ExpectedSourceEntries) {
        if ($srcNames -notcontains $n) { [void]$blockers.Add(("缺少预期 ChaogeUE5 条目: {0}" -f $n)) }
    }
    foreach ($n in $srcNames) {
        if ($ExpectedSourceEntries -notcontains $n) { [void]$blockers.Add(("ChaogeUE5 出现未预期条目: {0}" -f $n)) }
    }
    foreach ($g in @($srcAudit | Group-Object { $_.Name.ToLowerInvariant() })) {
        if ($g.Count -gt 1) { [void]$blockers.Add(("ChaogeUE5 大小写冲突: {0}" -f (($g.Group | ForEach-Object { $_.Name }) -join ', '))) }
    }
    foreach ($e in $srcAudit) {
        $isDir = $e.PSIsContainer
        $expectFile = ($SourceFileEntries -contains $e.Name)
        if ($expectFile -and $isDir) { [void]$blockers.Add(("ChaogeUE5 应为文件但实际是目录: {0}" -f $e.Name)) }
        if ((-not $expectFile) -and (-not $isDir)) { [void]$blockers.Add(("ChaogeUE5 应为目录但实际是文件: {0}" -f $e.Name)) }
        if (($e.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
            [void]$blockers.Add(("ChaogeUE5 条目为重解析点/链接，拒绝处理: {0}" -f $e.Name))
        }
    }

    $relocFull = Get-WorkspacePath 'ChaogeUE5/Tools/Relocate'
    if (-not (Test-Path -LiteralPath $relocFull -PathType Container)) {
        [void]$blockers.Add('缺少 ChaogeUE5/Tools/Relocate 目录')
    } else {
        $relocNames = @(Get-ChildItem -LiteralPath $relocFull -Force | ForEach-Object { $_.Name })
        $expectedReloc = @('Relocate.ps1', 'README.md')
        foreach ($n in $relocNames) {
            if ($expectedReloc -notcontains $n) { [void]$blockers.Add(("Tools/Relocate 出现未预期条目（上次残留？）: {0}" -f $n)) }
        }
        foreach ($n in $expectedReloc) {
            if ($relocNames -notcontains $n) { [void]$blockers.Add(("缺少 Relocate 文件: {0}" -f $n)) }
        }
        if (Test-Path -LiteralPath (Join-Path $relocFull 'runs')) { [void]$blockers.Add('Tools/Relocate/runs 已存在，拒绝覆盖历史运行记录') }
        if (Test-Path -LiteralPath (Join-Path $relocFull 'backup')) { [void]$blockers.Add('Tools/Relocate/backup 已存在，拒绝覆盖历史备份') }
        if (Test-Path -LiteralPath (Join-Path $relocFull 'quarantine')) { [void]$blockers.Add('Tools/Relocate/quarantine 已存在，拒绝覆盖历史隔离区') }
    }

    # 目标关键路径若已存在则明确报冲突（大小写不敏感由 Windows 文件系统保证）
    foreach ($rel in @('Web', 'docs', 'docs/UE5', 'Tools', 'README.md', '.gitignore', 'Web/index.html', 'Web/README.md', 'Web/.gitignore', 'Web/.gitattributes')) {
        # 这些路径中部分当前存在（docs/tools/README/.gitignore）将先被移走；这里只报告 Web 及最终新路径的即时存在情况，
        # 真正的按序冲突由虚拟计划模拟逐一检查。
        if ($rel -like 'Web*' -or $rel -eq 'docs/UE5') {
            if (Test-Path -LiteralPath (Get-WorkspacePath $rel)) {
                [void]$blockers.Add(("预设目标已存在: {0}" -f $rel))
            }
        }
    }
    return @($blockers.ToArray())
}

function Test-ExpectedInputHashes {
    $blockers = New-Object System.Collections.ArrayList
    foreach ($key in $ExpectedHashes.Keys) {
        $full = Get-WorkspacePath $key
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
            [void]$blockers.Add(("缺少预检输入文件: {0}" -f $key))
            continue
        }
        $actual = Get-FileSha256 $full
        if ($actual -ne $ExpectedHashes[$key]) {
            [void]$blockers.Add(("输入文件已被修改，拒绝处理: {0} (期望 {1}, 实际 {2})" -f $key, $ExpectedHashes[$key], $actual))
        }
    }
    return @($blockers.ToArray())
}

# ---------------------------------------------------------------------------
# 路径引用修复：生成新文件字节（在预检阶段只读计算）
# ---------------------------------------------------------------------------
function Get-NewExportText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/export_chaoge.cjs'
    $t = Replace-Counted $t '../js/chaoge-data.js' '@@WEB@@/chaoge-data.js' 1
    $oldBlock = "const REPO = path.resolve(PROJECT, '..');`nconst CHECK_ONLY = process.argv.includes('--check');`nconst DATA_PATH = path.join(REPO, 'js', 'chaoge-data.js');"
    $newBlock = "const WEB_ROOT = path.join(PROJECT, 'Web');`nconst CHECK_ONLY = process.argv.includes('--check');`nconst DATA_PATH = path.join(WEB_ROOT, 'js', 'chaoge-data.js');"
    $t = Replace-Counted $t $oldBlock $newBlock 1
    $t = Replace-Counted $t 'js/chaoge-data.js' 'Web/js/chaoge-data.js' 3
    $t = Replace-Counted $t 'js/chaoge-world.js' 'Web/js/chaoge-world.js' 6
    $t = Replace-Counted $t 'js/chaoge-water.js' 'Web/js/chaoge-water.js' 1
    $t = Replace-Counted $t '@@WEB@@/' 'Web/js/' 1
    $t = Replace-Counted $t "docs: { sourceDoc: 'docs/朝歌之路-箱庭式动作冒险策划案.md', implDoc: 'docs/朝歌地图-实现说明.md' }" "docs: { sourceDoc: 'Web/docs/朝歌之路-箱庭式动作冒险策划案.md', implDoc: 'Web/docs/朝歌地图-实现说明.md' }" 1
    if ($t -match "const REPO = path\.resolve\(PROJECT, '\.\.'\)") { throw 'exporter 仍残留旧 REPO 逻辑' }
    return $t
}

function Get-NewVerifyDataText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/verify_data.cjs'
    $t = Replace-Counted $t ' * 对照：../js/chaoge-data.js（只读源）' ' * 对照：Web/js/chaoge-data.js（只读源）' 1
    $oldBlock = "const REPO = path.resolve(PROJECT, '..');`nconst D = require(path.join(REPO, 'js', 'chaoge-data.js'));"
    $newBlock = "const WEB_ROOT = path.join(PROJECT, 'Web');`nconst D = require(path.join(WEB_ROOT, 'js', 'chaoge-data.js'));"
    $t = Replace-Counted $t $oldBlock $newBlock 1
    $t = Replace-Counted $t "const srcSha = sha256File(path.join(REPO, 'js', 'chaoge-data.js'));" "const srcSha = sha256File(path.join(WEB_ROOT, 'js', 'chaoge-data.js'));" 1
    $t = Replace-Counted $t "'source sha256 与当前 js/chaoge-data.js 一致'" "'source sha256 与当前 Web/js/chaoge-data.js 一致'" 1
    $t = Replace-Counted $t '（与 js/chaoge-world.js 实际调用一致）' '（与 Web/js/chaoge-world.js 实际调用一致）' 1
    if ($t -match '\bREPO\b') { throw 'verify_data 仍残留旧 REPO 逻辑' }
    return $t
}

function Get-NewRenderPreviewText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/render_preview.py'
    $t = Replace-Counted $t 'OUT = ROOT / "Docs"' 'OUT = ROOT / "docs" / "UE5"' 1
    $t = Replace-Counted $t 'WROTE Docs/terrain-preview.png, Docs/route-map.svg' 'WROTE docs/UE5/terrain-preview.png, docs/UE5/route-map.svg' 1
    $t = Replace-Counted $t '数据源 js/chaoge-data.js</text>' '数据源 Web/js/chaoge-data.js</text>' 1
    return $t
}

function Get-NewVerifyUeStaticText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/verify_ue_static.py'
    $t = Replace-Counted $t 'check((ROOT / "Docs" / "SmokeTest.md").exists(), "Docs/SmokeTest.md 使用与证据说明存在")' 'check((ROOT / "docs" / "UE5" / "SmokeTest.md").exists(), "docs/UE5/SmokeTest.md 使用与证据说明存在")' 1
    return $t
}

function Get-NewEditorPieText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/EditorPIE.py'
    $t = Replace-Counted $t 'py E:/Projects/ThreeBody/ChaogeUE5/Tools/EditorPIE.py' 'py E:/Projects/ThreeBody/Tools/EditorPIE.py' 1
    $t = Replace-Counted $t 'ROOT = r"E:/Projects/ThreeBody/ChaogeUE5"' 'ROOT = r"E:/Projects/ThreeBody"' 1
    return $t
}

function Get-NewDataFormatText {
    $t = Read-Utf8Text 'ChaogeUE5/Docs/DATA_FORMAT.md'
    $t = Replace-Counted $t '../js/chaoge-data.js' '@@WEB@@/chaoge-data.js' 1
    $t = Replace-Counted $t '../js/chaoge-world.js' '@@WEB@@/chaoge-world.js' 1
    $t = Replace-Counted $t 'js/chaoge-data.js' 'Web/js/chaoge-data.js' 2
    $t = Replace-Counted $t 'js/chaoge-world.js' 'Web/js/chaoge-world.js' 2
    $t = Replace-Counted $t 'js/chaoge-app.js' 'Web/js/chaoge-app.js' 1
    $t = Replace-Counted $t '@@WEB@@/' 'Web/js/' 2
    if ($t.Contains('@@WEB@@')) { throw 'DATA_FORMAT 路径占位符未替换完' }
    return $t
}

function Get-NewCastReferenceText {
    $t = Read-Utf8Text 'ChaogeUE5/Docs/CAST_REFERENCE.md'
    $t = Replace-Counted $t 'docs/朝歌之路-箱庭式动作冒险策划案.md' 'Web/docs/朝歌之路-箱庭式动作冒险策划案.md' 1
    $t = Replace-Counted $t 'ChaogeUE5/Stage/Hero/README.md' 'Stage/Characters/Hero/README.md' 1
    $t = Replace-Counted $t 'ChaogeUE5/README.md' 'README.md' 1
    $t = Replace-Counted $t 'ChaogeUE5/Content/Chaoge/Cast/MHC_Bo_Candidate.uasset' 'Content/Chaoge/Cast/MHC_Bo_Candidate.uasset' 1
    if ($t -match 'ChaogeUE5/') { throw 'CAST_REFERENCE 仍有旧 ChaogeUE5/ 相对路径' }
    return $t
}

function Get-NewLowSpecDocText {
    $t = Read-Utf8Text 'ChaogeUE5/Docs/LowSpec.md'
    $t = Replace-Counted $t '在 `ChaogeUE5` 项目根目录执行：' '在仓库根目录（UE5 项目根目录，`ChaogeUE5.uproject` 所在目录）执行：' 1
    $t = Replace-Counted $t '脚本位于 `ChaogeUE5\Tools\LowSpec.ps1`，项目文件固定解析为上级目录的 `ChaogeUE5\ChaogeUE5.uproject`。' '脚本位于 `Tools\LowSpec.ps1`，项目文件固定解析为上级目录的 `ChaogeUE5.uproject`。' 1
    $t = Replace-Counted $t '强制指向 `ChaogeUE5\Saved\LowSpec\DDC` 下' '强制指向 `Saved\LowSpec\DDC` 下' 1
    $t = Replace-Counted $t '删除 `ChaogeUE5\Saved\LowSpec` 即可' '删除 `Saved\LowSpec` 即可' 1
    if ($t.Contains('ChaogeUE5\Tools') -or $t.Contains('ChaogeUE5\Saved')) { throw 'LowSpec 文档仍残留旧路径' }
    return $t
}

function Get-NewResidentReviewReadmeText {
    $t = Read-Utf8Text 'ChaogeUE5/Tools/ResidentReview/README.md'
    $t = Replace-Counted $t 'E:/Projects/ThreeBody/ChaogeUE5/' 'E:/Projects/ThreeBody/' 2
    $t = Replace-Counted $t 'E:\Projects\ThreeBody\ChaogeUE5' 'E:\Projects\ThreeBody' 1
    $t = Replace-Counted $t 'ChaogeUE5/Saved/ResidentReview/' 'Saved/ResidentReview/' 1
    if ($t.Contains('E:/Projects/ThreeBody/ChaogeUE5') -or $t.Contains('ChaogeUE5/Saved')) { throw 'ResidentReview README 仍残留旧路径' }
    return $t
}

function Get-NewWebToolsReadmeText {
    $t = Read-Utf8Text 'tools/README.md'
    $t = Replace-Counted $t '所有命令都在仓库根目录执行。脚本内的路径基于自身位置解析，克隆到任意目录均可使用。' '所有命令都在 `Web/` 目录（网页版根目录）执行。脚本内的路径基于自身位置解析，克隆到任意目录均可使用。' 1
    $t = Replace-Counted $t '- `tools/out/`、`_archive/`、`releases/`、`reference/` 已列入 `.gitignore`。' '- `tools/out/`、`_archive/`、`releases/`（均位于 `Web/` 内）与仓库根目录的 `reference/` 已列入 `.gitignore`。' 1
    return $t
}

function Build-TransformedFiles {
    $map = @{}
    $specs = @(
        @{ Final = 'Tools/export_chaoge.cjs';              Orig = 'ChaogeUE5/Tools/export_chaoge.cjs';              Fn = 'Get-NewExportText' },
        @{ Final = 'Tools/verify_data.cjs';                Orig = 'ChaogeUE5/Tools/verify_data.cjs';                Fn = 'Get-NewVerifyDataText' },
        @{ Final = 'Tools/render_preview.py';              Orig = 'ChaogeUE5/Tools/render_preview.py';              Fn = 'Get-NewRenderPreviewText' },
        @{ Final = 'Tools/verify_ue_static.py';            Orig = 'ChaogeUE5/Tools/verify_ue_static.py';            Fn = 'Get-NewVerifyUeStaticText' },
        @{ Final = 'Tools/EditorPIE.py';                   Orig = 'ChaogeUE5/Tools/EditorPIE.py';                   Fn = 'Get-NewEditorPieText' },
        @{ Final = 'docs/UE5/DATA_FORMAT.md';              Orig = 'ChaogeUE5/Docs/DATA_FORMAT.md';                  Fn = 'Get-NewDataFormatText' },
        @{ Final = 'docs/UE5/CAST_REFERENCE.md';           Orig = 'ChaogeUE5/Docs/CAST_REFERENCE.md';               Fn = 'Get-NewCastReferenceText' },
        @{ Final = 'docs/UE5/LowSpec.md';                  Orig = 'ChaogeUE5/Docs/LowSpec.md';                      Fn = 'Get-NewLowSpecDocText' },
        @{ Final = 'Tools/ResidentReview/README.md';       Orig = 'ChaogeUE5/Tools/ResidentReview/README.md';       Fn = 'Get-NewResidentReviewReadmeText' },
        @{ Final = 'Web/tools/README.md';                  Orig = 'tools/README.md';                                Fn = 'Get-NewWebToolsReadmeText' }
    )
    foreach ($s in $specs) {
        $text = & $s.Fn
        $bytes = Convert-TextToBytes $text
        $map[$s.Final] = [pscustomobject]@{
            FinalRel = $s.Final
            OrigRel = $s.Orig
            OrigHash = $ExpectedHashes[$s.Orig]
            Bytes = $bytes
            Sha256 = (Get-BytesSha256 $bytes)
            BytesCount = $bytes.Length
        }
    }
    return $map
}

function Get-MergedReadmeText {
    $web = Read-Utf8Text 'README.md'
    $ue = Read-Utf8Text 'ChaogeUE5/README.md'
    if (-not $web.EndsWith("`n")) { $web += "`n" }
    if (-not $ue.EndsWith("`n")) { $ue += "`n" }
    $header = @'
# 三体 · 仓库总览（UE5 工程根 + Web 网页版）

> 本文件由 `Tools/Relocate/Relocate.ps1` 在迁移时生成：**原网页版 README 与 ChaogeUE5 工程 README 两份原文均完整保留在下方**（网页版原文也保留在 `Web/README.md`）。

## 迁移后的目录

| 路径 | 内容 |
|---|---|
| `ChaogeUE5.uproject`、`Source/`、`Config/`、`Content/`、`Binaries/`、`Intermediate/`、`Saved/`、`DerivedDataCache/` | UE5 工程根（仓库根目录；项目名/模块名 `ChaogeUE5` 未变） |
| `AGENTS.md`、`Tools/` | UE5 工作约定与工具（`Tools/OpenEditor.ps1`、`LowSpec.ps1`、`SmokeTest.ps1`、`build_ue.ps1`、`verify_all.ps1`、导出/校验脚本、`ResidentReview/`、`Relocate/`） |
| `docs/UE5/` | 原 `ChaogeUE5/Docs/` 的 UE 迁移、数据格式、验证与 LowSpec 文档 |
| `Stage/` | 原 `ChaogeUE5/Stage/` 本地暂存与分工目录（保留原样；不在 UE 的 `Content`/`Source`/`Config`/`Plugins` 扫描路径内） |
| `Web/` | 网页版独立目录：`index.html`、`js/`、`css/`、`assets/`、`docs/`、`tools/`、`README.md`、`releases/`、`_archive/` |
| `Web/docs/` | 原仓库根 `docs/`（网页页面、共享策划案/地图说明、素材与提示词） |
| `Web/releases/`、`Web/_archive/` | 原根目录下的历史网页压缩包与历史归档（本地保留，已忽略） |
| `reference/` | 原著参考，保留在仓库根目录（已忽略） |
| `LICENSE`、`.gitattributes` | 保留在仓库根目录（`.gitattributes` 规则另复制一份到 `Web/.gitattributes` 以匹配 `Web/assets/*.js` 等路径） |
| `Tools/Relocate/` | 迁移脚本、`runs/<runId>/move-manifest.json` 移动清单、备份与回退说明 |

## 运行入口（迁移后）

- 网页版：用启用了 WebGL 的桌面 Edge/Chrome 打开 `Web/index.html`；网页工具命令在 `Web/` 目录执行（详见 `Web/README.md`、`Web/tools/README.md`、`Web/docs/`）。
- UE5：先完全关闭旧编辑器/构建进程，再用 `Tools\OpenEditor.ps1`（或 `Tools\LowSpec.ps1`、`Tools\build_ue.ps1`）从仓库根打开 `ChaogeUE5.uproject`。`OpenEditor.ps1`、`LowSpec.ps1`、`SmokeTest.ps1`、`build_ue.ps1` 仍按脚本所在目录的上一级解析项目根，项目名/目标名 `ChaogeUE5` / `ChaogeUE5Editor` 未改。
- 数据导出/校验：在仓库根执行 `node Tools\export_chaoge.cjs`、`node Tools\verify_data.cjs`、`python Tools\verify_ue_static.py`；导出器已改为读取 `Web/js/chaoge-data.js`，`render_preview.py` 输出到 `docs/UE5/`。`Tools\Relocate\Relocate.ps1 -Verify` 可做只读复核。
- 下方旧 README 原文中的 `E:\Projects\ThreeBody\ChaogeUE5`、`ChaogeUE5/`、`Docs/`、`../docs/`、`../js/` 等为迁移前历史路径表述；以本总览和 `Tools/Relocate/README.md` 的迁移后路径为准。

---

## 网页版 README（原仓库根 README.md 原文，完整保留）

'@
    $middle = @'

---

## ChaogeUE5 工程 README（原 ChaogeUE5/README.md 原文，完整保留）

'@
    return (($header -replace "`r`n", "`n") + $web + ($middle -replace "`r`n", "`n") + $ue)
}

function Get-MergedGitignoreText {
    $web = Read-Utf8Text '.gitignore'
    $ue = Read-Utf8Text 'ChaogeUE5/.gitignore'
    if (-not $web.EndsWith("`n")) { $web += "`n" }
    if (-not $ue.EndsWith("`n")) { $ue += "`n" }
    $head = "# 三体仓库 / UE5 根工程 .gitignore`n# 合并自原根目录 .gitignore 与 ChaogeUE5/.gitignore；两处原文均完整保留在下方并追加迁移后的路径规则。`n`n## ===== 原根目录 .gitignore（原文完整保留）=====`n"
    $extra = "`n## 迁移后网页版路径（对应原根目录规则）`n/Web/releases/`n/Web/_archive/`n/Web/tools/out/`n`n## ===== 原 ChaogeUE5/.gitignore（原文完整保留，现作用于仓库根=UE 工程根）=====`n"
    return ($head + $web + $extra + $ue)
}

# ---------------------------------------------------------------------------
# 虚拟计划（仅内存）：保证顺序执行时无覆盖、无同名/大小写冲突
# ---------------------------------------------------------------------------
$script:Plan = New-Object System.Collections.ArrayList

function Test-VirtualExists {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    $cur = ($RelPath -replace '/', '\').Trim('\')
    for ($i = $script:Plan.Count - 1; $i -ge 0; $i--) {
        $p = $script:Plan[$i]
        $opName = [string]$p.op
        if ($opName -eq 'move') {
            $dst = ([string]$p.dst -replace '/', '\')
            $src = ([string]$p.src -replace '/', '\')
            if ($cur -ieq $dst -or $cur.StartsWith($dst + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
                $suffix = $cur.Substring($dst.Length)
                $cur = $src + $suffix
            } elseif ($cur -ieq $src -or $cur.StartsWith($src + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
                return $false
            }
        } elseif ($opName -eq 'create_dir') {
            $dst = ([string]$p.path -replace '/', '\')
            if ($cur -ieq $dst) { return $true }
            if ($cur.StartsWith($dst + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return $false }
        } elseif ($opName -eq 'create') {
            $dst = ([string]$p.dst -replace '/', '\')
            if ($cur -ieq $dst) { return $true }
            if ($cur.StartsWith($dst + '\', [System.StringComparison]::OrdinalIgnoreCase)) { return $false }
        } elseif ($opName -eq 'run_exporter') {
            foreach ($o in @($p.outputs)) {
                $od = ([string]$o -replace '/', '\')
                if ($cur -ieq $od) { return $true }
            }
        }
    }
    return (Test-Path -LiteralPath (Get-WorkspacePath $cur))
}

function Add-PlanCreateDir {
    param([Parameter(Mandatory = $true)][string]$RelPath)
    $rel = Get-NormRel $RelPath
    if (Test-VirtualExists $rel) { return }
    $parent = Split-Path -Parent $rel
    if ($parent -and -not (Test-VirtualExists $parent)) { Add-PlanCreateDir $parent }
    $op = [pscustomobject]@{ op = 'create_dir'; path = $rel; abs = (Get-WorkspacePath $rel) }
    [void]$script:Plan.Add($op)
}

function Add-PlanMove {
    param(
        [Parameter(Mandatory = $true)][string]$SrcRel,
        [Parameter(Mandatory = $true)][string]$DstRel,
        [Parameter(Mandatory = $true)][ValidateSet('file', 'dir')][string]$Kind
    )
    $src = Get-NormRel $SrcRel
    $dst = Get-NormRel $DstRel
    $absSrc = Get-WorkspacePath $src
    $absDst = Get-WorkspacePath $dst
    if (-not (Test-VirtualExists $src)) { throw ("MOVE 源不存在（或已被前序操作移走）: {0}" -f $src) }
    if (Test-VirtualExists $dst) { throw ("NAMECONFLICT 目标已存在: {0}" -f $dst) }
    $parent = Split-Path -Parent $dst
    if ($parent -and -not (Test-VirtualExists $parent)) { Add-PlanCreateDir $parent }
    if (Test-VirtualExists $dst) { throw ("NAMECONFLICT 目标创建父目录后仍存在: {0}" -f $dst) }
    # DryRun 阶段磁盘仍是迁移前状态；源/目标的实际存在性与类型由虚拟模拟判定，
    # 真正执行时每一项都会在 Move-Item 前重新逐项检查磁盘。
    $op = [pscustomobject]@{ op = 'move'; src = $src; dst = $dst; kind = $Kind; absSrc = $absSrc; absDst = $absDst; sha256 = '' }
    [void]$script:Plan.Add($op)
}

function Add-PlanCreateFile {
    param(
        [Parameter(Mandatory = $true)][string]$DstRel,
        [Parameter(Mandatory = $true)][byte[]]$Data,
        [Parameter(Mandatory = $true)][string]$Note
    )
    $dst = Get-NormRel $DstRel
    $absDst = Get-WorkspacePath $dst
    if (Test-VirtualExists $dst) { throw ("NAMECONFLICT 新建文件目标已存在: {0}" -f $dst) }
    $parent = Split-Path -Parent $dst
    if ($parent -and -not (Test-VirtualExists $parent)) { Add-PlanCreateDir $parent }
    if (Test-VirtualExists $dst) { throw ("NAMECONFLICT 新建文件父目录创建后目标仍存在: {0}" -f $dst) }
    # 实际磁盘是否已存在由执行阶段逐项检查；DryRun 只做虚拟顺序检查。
    $op = [pscustomobject]@{
        op = 'create'; dst = $dst; absDst = $absDst; note = $Note
        data = $Data; sha256 = (Get-BytesSha256 $Data); bytes = $Data.Length
    }
    [void]$script:Plan.Add($op)
}

function Add-PlanRunExporter {
    param([Parameter(Mandatory = $true)][string[]]$Outputs)
    $normOutputs = @()
    foreach ($o in $Outputs) { $normOutputs += (Get-NormRel $o) }
    $op = [pscustomobject]@{ op = 'run_exporter'; command = 'node Tools/export_chaoge.cjs'; outputs = $normOutputs; cwd = $RootFull }
    [void]$script:Plan.Add($op)
}

function Build-Plan {
    param(
        [Parameter(Mandatory = $true)][hashtable]$Transformed,
        [Parameter(Mandatory = $true)][string]$MergedReadmeText,
        [Parameter(Mandatory = $true)][string]$MergedGitignoreText
    )
    $script:Plan = New-Object System.Collections.ArrayList
    $gitAttrBytes = [System.IO.File]::ReadAllBytes((Get-WorkspacePath '.gitattributes'))

    Add-PlanCreateDir 'Web'
    Add-PlanMove 'index.html' 'Web/index.html' 'file'
    Add-PlanMove 'js' 'Web/js' 'dir'
    Add-PlanMove 'css' 'Web/css' 'dir'
    Add-PlanMove 'assets' 'Web/assets' 'dir'
    Add-PlanMove 'docs' 'Web/docs' 'dir'
    Add-PlanMove 'tools' 'Web/tools' 'dir'
    Add-PlanMove 'releases' 'Web/releases' 'dir'
    Add-PlanMove '_archive' 'Web/_archive' 'dir'
    Add-PlanMove 'README.md' 'Web/README.md' 'file'
    Add-PlanMove '.gitignore' 'Web/.gitignore' 'file'
    Add-PlanCreateFile 'Web/.gitattributes' $gitAttrBytes 'copy root .gitattributes'

    Add-PlanCreateDir 'ChaogeUE5/Tools/Relocate/backup/originals'
    Add-PlanMove 'ChaogeUE5/README.md' 'ChaogeUE5/Tools/Relocate/backup/originals/ChaogeUE5-README.md' 'file'
    Add-PlanMove 'ChaogeUE5/.gitignore' 'ChaogeUE5/Tools/Relocate/backup/originals/ChaogeUE5-.gitignore' 'file'

    Add-PlanCreateDir 'docs'
    Add-PlanMove 'ChaogeUE5/Docs' 'docs/UE5' 'dir'
    Add-PlanMove 'ChaogeUE5/Tools' 'Tools' 'dir'

    $topMoves = @(
        @{ Name = 'AGENTS.md'; Kind = 'file' },
        @{ Name = 'Binaries'; Kind = 'dir' },
        @{ Name = 'ChaogeUE5.uproject'; Kind = 'file' },
        @{ Name = 'Config'; Kind = 'dir' },
        @{ Name = 'Content'; Kind = 'dir' },
        @{ Name = 'DerivedDataCache'; Kind = 'dir' },
        @{ Name = 'Intermediate'; Kind = 'dir' },
        @{ Name = 'Saved'; Kind = 'dir' },
        @{ Name = 'Source'; Kind = 'dir' },
        @{ Name = 'Stage'; Kind = 'dir' }
    )
    foreach ($m in $topMoves) {
        Add-PlanMove ("ChaogeUE5/" + $m.Name) $m.Name $m.Kind
    }

    Add-PlanCreateFile 'README.md' (Convert-TextToBytes $MergedReadmeText) 'merged README (original web + UE5 READMEs)'
    Add-PlanCreateFile '.gitignore' (Convert-TextToBytes $MergedGitignoreText) 'merged .gitignore'

    $editOrder = @(
        'Tools/export_chaoge.cjs',
        'Tools/verify_data.cjs',
        'Tools/render_preview.py',
        'Tools/verify_ue_static.py',
        'Tools/EditorPIE.py',
        'docs/UE5/DATA_FORMAT.md',
        'docs/UE5/CAST_REFERENCE.md',
        'docs/UE5/LowSpec.md',
        'Tools/ResidentReview/README.md',
        'Web/tools/README.md'
    )
    foreach ($finalRel in $editOrder) {
        if (-not $Transformed.ContainsKey($finalRel)) { throw ("缺少路径修复产物: {0}" -f $finalRel) }
        $info = $Transformed[$finalRel]
        $backupRel = 'Tools/Relocate/backup/edits/' + $finalRel
        Add-PlanMove $finalRel $backupRel 'file'
        Add-PlanCreateFile $finalRel $info.Bytes ('path-repair sha256=' + $info.Sha256)
    }

    $reexportRels = @(
        'Content/Data/chaoge-world.json',
        'Content/Data/chaoge-terrain.bin',
        'Source/ChaogeUE5/Generated/ChaogeWorldData.h',
        'Source/ChaogeUE5/Generated/ChaogeWorldData.cpp',
        'Tools/export-summary.json'
    )
    foreach ($rel in $reexportRels) {
        Add-PlanMove $rel ('Tools/Relocate/backup/pre-reexport/' + $rel) 'file'
    }
    Add-PlanRunExporter -Outputs $reexportRels

    # 计划完成后的最小一致性断言
    foreach ($rel in @('Web/index.html', 'Web/docs', 'Web/tools', 'Web/README.md', 'Web/.gitignore', 'Web/.gitattributes',
                        'ChaogeUE5.uproject', 'Source', 'Content', 'Tools/OpenEditor.ps1', 'docs/UE5/SmokeTest.md',
                        'Stage/Fab/FabStaging.uproject', 'README.md', '.gitignore')) {
        if (-not (Test-VirtualExists $rel)) { throw ("计划完成后缺少预期路径: {0}" -f $rel) }
    }
    foreach ($rel in @('ChaogeUE5/Docs', 'ChaogeUE5/Tools', 'ChaogeUE5/Stage', 'ChaogeUE5/README.md', 'ChaogeUE5/.gitignore', 'index.html', 'js', 'css', 'assets', 'releases', '_archive')) {
        if (Test-VirtualExists $rel) { throw ("计划完成后旧路径仍存在: {0}" -f $rel) }
    }
}

function Write-PlanDryRun {
    param([hashtable]$Transformed, [string[]]$EnvBlockers, [string[]]$Warnings = @())
    Write-Host '================ ChaogeUE5 迁移 DryRun（只读，未做任何修改） ================'
    Write-Host ("工作区: {0}" -f $RootFull)
    Write-Host ("运行目录(执行时才会创建): Tools\Relocate\runs\<runId>\" )
    $moves = @($script:Plan | Where-Object { $_.op -eq 'move' })
    $creates = @($script:Plan | Where-Object { $_.op -eq 'create' })
    $dirs = @($script:Plan | Where-Object { $_.op -eq 'create_dir' })
    $runs = @($script:Plan | Where-Object { $_.op -eq 'run_exporter' })
    Write-Host ("计划操作: move={0}, create_file={1}, create_dir={2}, run_exporter={3}" -f $moves.Count, $creates.Count, $dirs.Count, $runs.Count)
    Write-Host '--- 移动清单（src -> dst，均为工作区内绝对路径校验后收敛的相对路径）---'
    $i = 1
    foreach ($op in $script:Plan) {
        if ($op.op -eq 'move') {
            Write-Host ("  [{0:D2}] MOVE   {1}  ->  {2}  ({3})" -f $i, (Get-ManifestRel $op.src), (Get-ManifestRel $op.dst), $op.kind)
            $i++
        } elseif ($op.op -eq 'create') {
            Write-Host ("  [{0:D2}] CREATE {1}  sha256={2} bytes={3}  # {4}" -f $i, (Get-ManifestRel $op.dst), $op.sha256, $op.bytes, $op.note)
            $i++
        } elseif ($op.op -eq 'run_exporter') {
            Write-Host ("  [{0:D2}] RUN    {1}  (cwd=工作区根，写出 {2} 个产物；执行前已将旧产物备份到 backup/pre-reexport)" -f $i, $op.command, @($op.outputs).Count)
            $i++
        }
    }
    Write-Host '--- 计划新建目录（仅列出，不创建）---'
    Write-Host ('  ' + (@($dirs | ForEach-Object { Get-ManifestRel $_.path }) -join ', '))
    Write-Host '--- 路径引用修复（旧原件移入 Tools/Relocate/backup/edits/ 后写新文件）---'
    foreach ($k in @($Transformed.Keys | Sort-Object)) {
        $t = $Transformed[$k]
        Write-Host ("  {0}  orig={1}  new={2}  bytes {3}->{4}" -f $k, $t.OrigHash.Substring(0, 12), $t.Sha256.Substring(0, 12), $t.BytesCount, $t.Bytes.Length)
    }
    Write-Host '--- 其他文件中的旧路径引用（只读提示，不阻断、不修改）---'
    if (@($Warnings).Count -eq 0) {
        Write-Host '  无'
    } else {
        foreach ($w in @($Warnings)) { Write-Host ('  WARN: ' + $w) }
    }
    Write-Host '--- 环境预检阻断项 ---'
    if (@($EnvBlockers).Count -eq 0) {
        Write-Host '  无（若全部通过，DryRun 退出码 0）'
    } else {
        foreach ($b in @($EnvBlockers)) { Write-Host ('  BLOCK: ' + $b) }
    }
    Write-Host '所有源/目标绝对路径均已校验位于工作区内；不存在覆盖、删除、git 命令或 UE 启动。'
    if (@($EnvBlockers).Count -gt 0) {
        Write-Host 'DRY-RUN RESULT: BLOCKED（只读规划已完成；按上方阻断项处理后才能 -Execute）'
    } else {
        Write-Host 'DRY-RUN RESULT: READY（未写入；可人工复核后再 -Execute）'
    }
    Write-Host '=========================================================================='
}

# ---------------------------------------------------------------------------
# 清单与执行
# ---------------------------------------------------------------------------
function Write-JsonFile {
    param([Parameter(Mandatory = $true)][string]$FullPath, [Parameter(Mandatory = $true)]$Object)
    $json = ($Object | ConvertTo-Json -Depth 10) + "`n"
    [System.IO.File]::WriteAllText($FullPath, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function New-ManifestObject {
    return [pscustomobject]@{
        schema = 'chaoge-relocate-manifest-v1'
        runId = $script:RunId
        workspaceRoot = $RootFull
        scriptPathBefore = 'ChaogeUE5/Tools/Relocate/Relocate.ps1'
        scriptPathAfter = 'Tools/Relocate/Relocate.ps1'
        startedUtc = $script:StartedUtc
        finishedUtc = $null
        status = 'in_progress'
        error = ''
        operations = @()
        createdDirs = @()
        externalCommands = @()
        backups = [pscustomobject]@{
            originals = 'Tools/Relocate/backup/originals'
            edits = 'Tools/Relocate/backup/edits'
            preReexport = 'Tools/Relocate/backup/pre-reexport'
        }
        verification = $null
    }
}

function Save-Manifest {
    $obj = New-ManifestObject
    $obj.operations = @($script:Journal.ToArray())
    $obj.createdDirs = @($script:CreatedDirs.ToArray())
    $obj.externalCommands = @($script:ExternalCommands.ToArray())
    if ($null -ne $script:LastVerification) { $obj.verification = $script:LastVerification }
    if ($script:HasError) { $obj.error = $script:LastError }
    Write-JsonFile -FullPath $script:ManifestPath -Object $obj
}

function Invoke-ExternalCommand {
    param([string]$Exe, [string[]]$Arguments, [string]$Label)
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $Exe @Arguments 2>&1 | ForEach-Object { [string]$_ }
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $old
    }
    return [pscustomobject]@{ Label = $Label; Code = [int]$code; Output = (@($out) -join "`n") }
}

function Invoke-ExecutePlan {
    param(
        [Parameter(Mandatory = $true)]$Plan,
        [hashtable]$Transformed
    )

    $runStamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $script:RunId = $runStamp
    $script:StartedUtc = [DateTime]::UtcNow.ToString('o')

    # 运行目录在迁移前位于源 Relocate 下；随 Tools 目录整体移动后路径变为 Tools/Relocate/runs/<runId>
    $preRunDir = Get-WorkspacePath ("ChaogeUE5/Tools/Relocate/runs/" + $script:RunId)
    if (Test-Path -LiteralPath $preRunDir) { throw ("运行目录已存在，拒绝覆盖: {0}" -f $preRunDir) }
    [void][System.IO.Directory]::CreateDirectory($preRunDir)
    $script:RunDir = $preRunDir
    $script:ManifestPath = Join-Path $preRunDir 'move-manifest.json'
    [System.IO.File]::WriteAllText($script:ManifestPath, "{`n}`n", (New-Object System.Text.UTF8Encoding($false)))

    $script:Journal = New-Object System.Collections.ArrayList
    $script:CreatedDirs = New-Object System.Collections.ArrayList
    $script:ExternalCommands = New-Object System.Collections.ArrayList
    $script:LastVerification = $null
    $script:HasError = $false
    $script:LastError = ''
    $script:ToolsMoved = $false
    Save-Manifest

    $opIndex = 0
    foreach ($op in $Plan) {
        $opIndex++
        if ($op.op -eq 'create_dir') {
            $abs = Get-WorkspacePath $op.path
            if (Test-Path -LiteralPath $abs) {
                if (-not (Test-Path -LiteralPath $abs -PathType Container)) { throw ("新建目录路径已是文件: {0}" -f $op.path) }
            } else {
                [void][System.IO.Directory]::CreateDirectory($abs)
                [void]$script:CreatedDirs.Add((Get-ManifestRel $op.path))
            }
        } elseif ($op.op -eq 'move') {
            $absSrc = Get-WorkspacePath $op.src
            $absDst = Get-WorkspacePath $op.dst
            if (-not (Test-Path -LiteralPath $absSrc)) { throw ("MOVE 源消失: {0}" -f $op.src) }
            if (Test-Path -LiteralPath $absDst) { throw ("NAMECONFLICT 目标在执行时已存在: {0}" -f $op.dst) }
            if ($op.kind -eq 'file' -and -not (Test-Path -LiteralPath $absSrc -PathType Leaf)) { throw ("MOVE 期望文件但实际非文件: {0}" -f $op.src) }
            if ($op.kind -eq 'dir' -and -not (Test-Path -LiteralPath $absSrc -PathType Container)) { throw ("MOVE 期望目录但实际非目录: {0}" -f $op.src) }
            $srcSha = ''
            if ($op.kind -eq 'file') {
                $srcSha = Get-FileSha256 $absSrc
                if ($op.sha256 -and $srcSha -ne $op.sha256) { throw ("MOVE 文件在执行前已被修改: {0}" -f $op.src) }
            }
            $parent = Split-Path -Parent $absDst
            if ($parent -and -not (Test-Path -LiteralPath $parent -PathType Container)) {
                [void][System.IO.Directory]::CreateDirectory($parent)
            }
            $entry = [pscustomobject]@{
                index = $script:Journal.Count + 1
                op = 'move'
                src = (Get-ManifestRel $op.src)
                dst = (Get-ManifestRel $op.dst)
                srcAbs = $absSrc
                dstAbs = $absDst
                kind = $op.kind
                sha256 = $srcSha
                status = 'done'
            }
            [void]$script:Journal.Add($entry)
            Save-Manifest
            Move-Item -LiteralPath $absSrc -Destination $absDst -ErrorAction Stop
            if (-not (Test-Path -LiteralPath $absDst)) { throw ("MOVE 后目标不存在: {0}" -f $op.dst) }
            if (Test-Path -LiteralPath $absSrc) { throw ("MOVE 后源仍存在: {0}" -f $op.src) }
            if ((($op.src -replace '/', '\') -ieq 'ChaogeUE5\Tools') -and (($op.dst -replace '/', '\') -ieq 'Tools')) {
                $script:ToolsMoved = $true
                $script:RunDir = Get-WorkspacePath ("Tools/Relocate/runs/" + $script:RunId)
                $script:ManifestPath = Join-Path $script:RunDir 'move-manifest.json'
                if (-not (Test-Path -LiteralPath $script:ManifestPath -PathType Leaf)) { throw 'Tools 移动后找不到 move-manifest.json' }
                Save-Manifest
            }
        } elseif ($op.op -eq 'create') {
            $absDst = Get-WorkspacePath $op.dst
            if (Test-Path -LiteralPath $absDst) { throw ("NAMECONFLICT 新建文件目标在执行时已存在: {0}" -f $op.dst) }
            $parent = Split-Path -Parent $absDst
            if ($parent -and -not (Test-Path -LiteralPath $parent -PathType Container)) {
                [void][System.IO.Directory]::CreateDirectory($parent)
            }
            $entry = [pscustomobject]@{
                index = $script:Journal.Count + 1
                op = 'create'
                dst = (Get-ManifestRel $op.dst)
                dstAbs = $absDst
                encoding = 'utf8-no-bom-bytes'
                bytes = $op.bytes
                sha256 = $op.sha256
                note = $op.note
                status = 'done'
            }
            [void]$script:Journal.Add($entry)
            Save-Manifest
            [System.IO.File]::WriteAllBytes($absDst, $op.data)
            $actual = Get-FileSha256 $absDst
            if ($actual -ne $op.sha256) { throw ("CREATE 后哈希不符: {0}" -f $op.dst) }
        } elseif ($op.op -eq 'run_exporter') {
            if (-not $script:ToolsMoved) { throw '内部错误：Tools 移动前遇到 run_exporter' }
            $cmd = [pscustomobject]@{ command = $op.command; cwd = $op.cwd; startedUtc = [DateTime]::UtcNow.ToString('o'); exitCode = $null; output = '' }
            [void]$script:ExternalCommands.Add($cmd)
            Save-Manifest
            $res = Invoke-ExternalCommand -Exe 'node' -Arguments @('Tools/export_chaoge.cjs') -Label 'export_chaoge.cjs'
            $cmd.exitCode = $res.Code
            $cmd.output = $res.Output
            if ($res.Code -ne 0) {
                # 失败时仍记录已经产生的新产物，便于回退时移入 quarantine
                foreach ($rel in @($op.outputs)) {
                    $abs = Get-WorkspacePath $rel
                    if (Test-Path -LiteralPath $abs -PathType Leaf) {
                        $entry = [pscustomobject]@{ index = $script:Journal.Count + 1; op = 'create'; dst = (Get-ManifestRel $rel); dstAbs = $abs; encoding = 'generated-by-exporter'; bytes = (Get-Item -LiteralPath $abs).Length; sha256 = (Get-FileSha256 $abs); note = 'exporter partial/failed output'; status = 'done' }
                        [void]$script:Journal.Add($entry)
                    }
                }
                Save-Manifest
                throw ("导出器运行失败，退出码 {0}: {1}" -f $res.Code, $res.Output)
            }
            foreach ($rel in @($op.outputs)) {
                $abs = Get-WorkspacePath $rel
                if (-not (Test-Path -LiteralPath $abs -PathType Leaf)) { throw ("导出器未生成产物: {0}" -f $rel) }
                $entry = [pscustomobject]@{ index = $script:Journal.Count + 1; op = 'create'; dst = (Get-ManifestRel $rel); dstAbs = $abs; encoding = 'generated-by-exporter'; bytes = (Get-Item -LiteralPath $abs).Length; sha256 = (Get-FileSha256 $abs); note = 'exporter output (old file backed up to pre-reexport)'; status = 'done' }
                [void]$script:Journal.Add($entry)
            }
            Save-Manifest
        } else {
            throw ("未知计划操作: {0}" -f $op.op)
        }
    }
    Write-Host ("[Relocate] 计划操作完成，共写入 manifest 操作 {0} 条。" -f $script:Journal.Count)
}

# ---------------------------------------------------------------------------
# 只读迁移后复核
# ---------------------------------------------------------------------------
function Invoke-PostVerify {
    param([switch]$Quiet)
    $pass = 0
    $fails = New-Object System.Collections.ArrayList
    $details = New-Object System.Collections.ArrayList
    function Check-Cond {
        param([bool]$Cond, [string]$Name)
        if ($Cond) { $script:VerifyPass++ }
        else { [void]$script:VerifyFails.Add($Name) }
    }
    $script:VerifyPass = 0
    $script:VerifyFails = New-Object System.Collections.ArrayList

    $needFiles = @(
        '.gitattributes', '.gitignore', 'LICENSE', 'README.md', 'AGENTS.md',
        'ChaogeUE5.uproject', 'Tools/OpenEditor.ps1', 'Tools/LowSpec.ps1', 'Tools/SmokeTest.ps1',
        'Tools/build_ue.ps1', 'Tools/verify_all.ps1', 'Tools/export_chaoge.cjs', 'Tools/verify_data.cjs',
        'Tools/export-summary.json', 'Tools/verify_ue_static.py', 'Tools/render_preview.py', 'Tools/EditorPIE.py',
        'Tools/ResidentReview/resident_mcp.py', 'docs/UE5/SmokeTest.md', 'docs/UE5/DATA_FORMAT.md',
        'docs/UE5/CAST_REFERENCE.md', 'docs/UE5/LowSpec.md', 'docs/UE5/terrain-preview.png', 'docs/UE5/route-map.svg',
        'Web/index.html', 'Web/README.md', 'Web/.gitignore', 'Web/.gitattributes',
        'Web/docs/朝歌之路-箱庭式动作冒险策划案.md', 'Web/docs/朝歌地图-实现说明.md', 'Web/docs/演出回放.html',
        'Web/docs/media/chaoge/terrain.png', 'Web/tools/README.md',
        'Content/Data/chaoge-world.json', 'Content/Data/chaoge-terrain.bin',
        'Source/ChaogeUE5/Generated/ChaogeWorldData.h', 'Source/ChaogeUE5/Generated/ChaogeWorldData.cpp',
        'ChaogeUE5.uproject'
    )
    foreach ($rel in $needFiles) { Check-Cond (Test-Path -LiteralPath (Get-WorkspacePath $rel) -PathType Leaf) ("文件存在: " + $rel) }
    foreach ($rel in @('.git', 'reference', 'Web/js', 'Web/css', 'Web/assets', 'Web/docs', 'Web/tools', 'Web/releases', 'Web/_archive',
                         'docs/UE5', 'Stage/Fab/FabStaging.uproject', 'Stage/CSharp/Vendor/UnrealSharp/UnrealSharp.uplugin',
                         'Tools/Relocate/Relocate.ps1', 'Tools/Relocate/README.md', 'Binaries', 'Config', 'Content', 'Source', 'Saved', 'Intermediate')) {
        Check-Cond (Test-Path -LiteralPath (Get-WorkspacePath $rel)) ("路径存在: " + $rel)
    }
    Check-Cond (Test-Path -LiteralPath (Join-Path $RootFull '.git') -PathType Container) '根 .git 保留'
    Check-Cond (-not (Test-Path -LiteralPath (Get-WorkspacePath 'ChaogeUE5/Docs'))) '旧 ChaogeUE5/Docs 已迁走'
    Check-Cond (-not (Test-Path -LiteralPath (Get-WorkspacePath 'ChaogeUE5/Tools'))) '旧 ChaogeUE5/Tools 已迁走'
    Check-Cond (-not (Test-Path -LiteralPath (Get-WorkspacePath 'ChaogeUE5/README.md'))) '旧 ChaogeUE5/README.md 已迁走'

    # 哈希/内容不丢失
    Check-Cond ((Get-FileSha256 (Get-WorkspacePath '.gitattributes')) -eq $ExpectedHashes['.gitattributes']) '.gitattributes 原文未改'
    Check-Cond ((Get-FileSha256 (Get-WorkspacePath 'ChaogeUE5.uproject')) -eq $ExpectedHashes['ChaogeUE5/ChaogeUE5.uproject']) 'ChaogeUE5.uproject 内容未改（项目名不变）'
    Check-Cond ((Get-FileSha256 (Get-WorkspacePath 'Web/README.md')) -eq $ExpectedHashes['README.md']) 'Web/README.md 保留原根 README 原文'
    if (Test-Path -LiteralPath (Get-WorkspacePath 'Tools/Relocate/backup/originals/ChaogeUE5-README.md')) {
        $ueReadmeOrig = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/Relocate/backup/originals/ChaogeUE5-README.md'), [System.Text.Encoding]::UTF8)
        $webReadmeOrig = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Web/README.md'), [System.Text.Encoding]::UTF8)
        $merged = [System.IO.File]::ReadAllText((Get-WorkspacePath 'README.md'), [System.Text.Encoding]::UTF8)
        Check-Cond ($merged.Contains($ueReadmeOrig)) '根 README 完整包含原 UE5 README 原文'
        Check-Cond ($merged.Contains($webReadmeOrig)) '根 README 完整包含原网页 README 原文'
    } else {
        Check-Cond $false '原 UE5 README 备份存在（用于核对合并未丢内容）'
    }
    $gi = [System.IO.File]::ReadAllText((Get-WorkspacePath '.gitignore'), [System.Text.Encoding]::UTF8)
    foreach ($token in @('/reference/', '/Web/releases/', '/Web/_archive/', '/Web/tools/out/', 'Binaries/', 'Intermediate/', 'Saved/', 'DerivedDataCache/', '.vs/', '*.VC.db')) {
        Check-Cond ($gi.Contains($token)) ('.gitignore 含规则: ' + $token)
    }

    # 路径引用修复
    $exportText = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/export_chaoge.cjs'), [System.Text.Encoding]::UTF8)
    Check-Cond ($exportText.Contains("const WEB_ROOT = path.join(PROJECT, 'Web');") -and $exportText.Contains("path.join(WEB_ROOT, 'js', 'chaoge-data.js')")) '导出器从 Web/js/chaoge-data.js 读取源数据'
    Check-Cond ((-not $exportText.Contains("const REPO = path.resolve(PROJECT, '..');")) -and (-not $exportText.Contains('../js/chaoge-data.js'))) '导出器无旧上级目录硬编码'
    Check-Cond ($exportText.Contains("sourceDoc: 'Web/docs/朝歌之路-箱庭式动作冒险策划案.md'")) '导出器 docs 路径指向 Web/docs'
    $verifyText = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/verify_data.cjs'), [System.Text.Encoding]::UTF8)
    Check-Cond ($verifyText.Contains("const WEB_ROOT = path.join(PROJECT, 'Web');") -and (-not $verifyText.Contains("const REPO = path.resolve(PROJECT, '..');"))) 'verify_data 从 Web 解析源数据'
    $renderText = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/render_preview.py'), [System.Text.Encoding]::UTF8)
    Check-Cond ($renderText.Contains('OUT = ROOT / "docs" / "UE5"')) 'render_preview 输出 docs/UE5'
    $ueStaticText = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/verify_ue_static.py'), [System.Text.Encoding]::UTF8)
    Check-Cond ($ueStaticText.Contains('ROOT / "docs" / "UE5" / "SmokeTest.md"')) 'verify_ue_static 检查 docs/UE5/SmokeTest.md'
    $editorPie = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/EditorPIE.py'), [System.Text.Encoding]::UTF8)
    Check-Cond ($editorPie.Contains('ROOT = r"E:/Projects/ThreeBody"') -and (-not $editorPie.Contains('ThreeBody/ChaogeUE5'))) 'EditorPIE 指向新项目根'
    $openEditor = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/OpenEditor.ps1'), [System.Text.Encoding]::UTF8)
    Check-Cond ($openEditor.Contains("`$ProjectRoot = Split-Path -Parent `$PSScriptRoot") -and $openEditor.Contains("`$ProjectName = 'ChaogeUE5'")) 'OpenEditor 相对解析新项目根且项目名不变'
    $lowSpec = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/LowSpec.ps1'), [System.Text.Encoding]::UTF8)
    Check-Cond ($lowSpec.Contains("`$projectRoot = Split-Path -Parent `$PSScriptRoot") -and $lowSpec.Contains("`$ProjectName = 'ChaogeUE5'")) 'LowSpec 相对解析新项目根且项目名不变'
    $resident = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/ResidentReview/resident_mcp.py'), [System.Text.Encoding]::UTF8)
    Check-Cond ($resident.Contains('UE_ROOT = HERE.parent.parent') -and $resident.Contains('PROJECT_FILE = UE_ROOT / "ChaogeUE5.uproject"')) 'ResidentReview 相对解析新项目根'
    $rrReadme = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Tools/ResidentReview/README.md'), [System.Text.Encoding]::UTF8)
    Check-Cond ($rrReadme.Contains('E:/Projects/ThreeBody/') -and (-not $rrReadme.Contains('E:/Projects/ThreeBody/ChaogeUE5'))) 'ResidentReview 文档路径已更新'

    # Stage 隔离 / 避免被 UE 扫描
    Check-Cond (-not (Test-Path -LiteralPath (Join-Path $RootFull 'Plugins'))) '根目录无 Plugins/（Stage 插件不会被当作项目插件扫描）'
    foreach ($scanRoot in @('Content', 'Source', 'Config')) {
        $scanFull = Get-WorkspacePath $scanRoot
        if (Test-Path -LiteralPath $scanFull -PathType Container) {
            $bad = @(Get-ChildItem -LiteralPath $scanFull -Recurse -Force -ErrorAction SilentlyContinue | Where-Object {
                $_.Name -in @('FabStaging.uproject', 'UnrealSharp.uplugin', 'UnrealSharp.uplugin', 'ChaogeUE5.uproject') -or ($_.PSIsContainer -and $_.Name -eq 'Stage')
            })
            Check-Cond ($bad.Count -eq 0) ("UE 扫描路径 {0}/ 内无 Stage 标记/嵌套工程/重复插件" -f $scanRoot)
        }
    }
    $allDescriptors = @(Get-ChildItem -LiteralPath $RootFull -Recurse -Force -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Extension -in @('.uproject', '.uplugin') -and $_.FullName -notmatch '(?i)^E:\\Projects\\ThreeBody\\\.git\\' -and $_.FullName -notmatch '(?i)^E:\\Projects\\ThreeBody\\Tools\\Relocate\\'
    })
    $badDescriptors = @($allDescriptors | Where-Object {
        $r = $_.FullName.Substring($RootFull.Length + 1)
        $r -ne 'ChaogeUE5.uproject' -and -not $r.StartsWith('Stage\', [System.StringComparison]::OrdinalIgnoreCase)
    })
    Check-Cond ($badDescriptors.Count -eq 0) ('Stage 之外的嵌套 .uproject/.uplugin 仅允许根 ChaogeUE5.uproject（发现: ' + (($badDescriptors | ForEach-Object { $_.FullName.Substring($RootFull.Length + 1) }) -join ', ') + '）')

    # Web 入口引用存在性（只检查静态 src/href 相对路径）
    if (Test-Path -LiteralPath (Get-WorkspacePath 'Web/index.html') -PathType Leaf) {
        $indexHtml = [System.IO.File]::ReadAllText((Get-WorkspacePath 'Web/index.html'), [System.Text.Encoding]::UTF8)
        $refs = [regex]::Matches($indexHtml, '(?:src|href)="([^"]+)"')
        $missingRefs = @()
        foreach ($m in $refs) {
            $u = $m.Groups[1].Value
            if ($u -match '^(?:https?:|data:|#|mailto:|javascript:)' -or $u.StartsWith('/')) { continue }
            $clean = ($u -split '[?#]')[0]
            if ([string]::IsNullOrWhiteSpace($clean)) { continue }
            $candidate = [System.IO.Path]::GetFullPath((Join-Path (Get-WorkspacePath 'Web') $clean))
            if (-not $candidate.StartsWith((Get-WorkspacePath 'Web') + '\', [System.StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path -LiteralPath $candidate)) {
                $missingRefs += $u
            }
        }
        Check-Cond ($missingRefs.Count -eq 0) ('Web/index.html 静态相对引用均存在' + $(if ($missingRefs.Count) { ': 缺失 ' + ($missingRefs -join ', ') } else { '' }))
    } else {
        Check-Cond $false 'Web/index.html 存在（用于静态引用核对）'
    }

    # 外部只读校验工具
    $node = Get-Command node -ErrorAction SilentlyContinue
    $python = Get-Command python -ErrorAction SilentlyContinue
    Check-Cond ($null -ne $node) 'node 可用'
    Check-Cond ($null -ne $python) 'python 可用'
    if ($null -ne $node) {
        $jsFiles = @()
        foreach ($rel in @('Tools/export_chaoge.cjs', 'Tools/verify_data.cjs')) { $jsFiles += Get-WorkspacePath $rel }
        $jsFiles += @(Get-ChildItem -LiteralPath (Get-WorkspacePath 'Web/tools') -File -Filter *.cjs -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        $jsFiles += @(Get-ChildItem -LiteralPath (Get-WorkspacePath 'Web/tools/checks') -File -Filter *.cjs -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        foreach ($js in $jsFiles) {
            $r = Invoke-ExternalCommand -Exe 'node' -Arguments @('--check', $js) -Label ('node --check ' + $js.Substring($RootFull.Length + 1))
            Check-Cond ($r.Code -eq 0) ($r.Label + ' 通过' + $(if ($r.Code -ne 0) { ': ' + $r.Output } else { '' }))
        }
        $r = Invoke-ExternalCommand -Exe 'node' -Arguments @('Tools/export_chaoge.cjs', '--check') -Label 'node Tools/export_chaoge.cjs --check'
        [void]$details.Add($r)
        Check-Cond ($r.Code -eq 0) ('export_chaoge.cjs --check 通过（只读）' + $(if ($r.Code -ne 0) { ': ' + $r.Output } else { '' }))
        $r = Invoke-ExternalCommand -Exe 'node' -Arguments @('Tools/verify_data.cjs') -Label 'node Tools/verify_data.cjs'
        [void]$details.Add($r)
        Check-Cond ($r.Code -eq 0) ('verify_data.cjs 通过（只读）' + $(if ($r.Code -ne 0) { ': ' + $r.Output } else { '' }))
    }
    if ($null -ne $python) {
        $pyFiles = @()
        $pyFiles += @(Get-ChildItem -LiteralPath (Get-WorkspacePath 'Tools') -File -Filter *.py -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        $pyFiles += @(Get-ChildItem -LiteralPath (Get-WorkspacePath 'Tools/ResidentReview') -File -Filter *.py -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
        foreach ($py in $pyFiles) {
            $r = Invoke-ExternalCommand -Exe 'python' -Arguments @('-c', "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8-sig').read())", $py) -Label ('python ast.parse ' + $py.Substring($RootFull.Length + 1))
            Check-Cond ($r.Code -eq 0) ($r.Label + ' 通过' + $(if ($r.Code -ne 0) { ': ' + $r.Output } else { '' }))
        }
        $r = Invoke-ExternalCommand -Exe 'python' -Arguments @('Tools/verify_ue_static.py') -Label 'python Tools/verify_ue_static.py'
        [void]$details.Add($r)
        Check-Cond ($r.Code -eq 0) ('verify_ue_static.py 静态校验通过（只读）' + $(if ($r.Code -ne 0) { ': ' + $r.Output } else { '' }))
    }

    # PowerShell 语法只读解析
    foreach ($rel in @('Tools/OpenEditor.ps1', 'Tools/LowSpec.ps1', 'Tools/SmokeTest.ps1', 'Tools/build_ue.ps1', 'Tools/verify_all.ps1', 'Tools/Relocate/Relocate.ps1')) {
        $p = Get-WorkspacePath $rel
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { Check-Cond $false ("PowerShell 脚本存在: " + $rel); continue }
        $tokens = $null
        $errs = $null
        [void][System.Management.Automation.Language.Parser]::ParseFile($p, [ref]$tokens, [ref]$errs)
        Check-Cond (@($errs).Count -eq 0) ("PowerShell 语法解析通过: " + $rel + $(if (@($errs).Count) { ' -> ' + (($errs | ForEach-Object { $_.Message }) -join '; ') } else { '' }))
    }

    $result = [pscustomobject]@{
        checkedUtc = [DateTime]::UtcNow.ToString('o')
        passed = $script:VerifyPass
        failed = $script:VerifyFails.Count
        failures = @($script:VerifyFails.ToArray())
        commands = @($details.ToArray() | ForEach-Object { [pscustomobject]@{ label = $_.Label; exitCode = $_.Code; output = $_.Output } })
    }
    if (-not $Quiet) {
        Write-Host '================ 迁移后只读复核 ================'
        Write-Host ("通过 {0} 项，失败 {1} 项" -f $result.passed, $result.failed)
        $warns = @(Get-OldPathReferenceWarnings -BaseRels @('Tools', 'Stage'))
        $result | Add-Member -NotePropertyName warnings -NotePropertyValue @($warns) -Force
        if ($warns.Count -gt 0) {
            Write-Host '提示（未修改的在研/历史文件中仍有旧路径引用，不计入失败）：'
            foreach ($w in $warns) { Write-Host ('  WARN: ' + $w) }
        }
        if ($result.failed -gt 0) {
            foreach ($f in $result.failures) { Write-Host ('  FAIL: ' + $f) }
            foreach ($c in @($details)) {
                if ($c.Code -ne 0) {
                    Write-Host ("  --- {0} 退出码 {1} ---" -f $c.Label, $c.Code)
                    Write-Host ($c.Output)
                }
            }
        } else {
            Write-Host '全部只读复核通过（未启动 UE、未改 .git、未提交）。'
        }
        Write-Host '================================================'
    }
    return $result
}

# ---------------------------------------------------------------------------
# 回退
# ---------------------------------------------------------------------------
function Resolve-ManifestPath {
    param([string]$PathText)
    if ([string]::IsNullOrWhiteSpace($PathText)) { throw '必须通过 -Manifest 指定 move-manifest.json' }
    $full = $PathText
    if (-not [System.IO.Path]::IsPathRooted($full)) {
        $full = [System.IO.Path]::GetFullPath((Join-Path $RootFull $full))
    } else {
        $full = [System.IO.Path]::GetFullPath($full)
    }
    $prefix = $RootFull + '\'
    if (-not $full.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) { throw ("Manifest 必须位于工作区内: {0}" -f $full) }
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { throw ("Manifest 不存在: {0}" -f $full) }
    return $full
}

function Invoke-RollbackMode {
    $manifestFull = Resolve-ManifestPath $Manifest
    $m = Get-Content -LiteralPath $manifestFull -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($m.schema -ne 'chaoge-relocate-manifest-v1') { throw ('未知 manifest schema: ' + $m.schema) }
    if (-not [string]::Equals(([string]$m.workspaceRoot).TrimEnd('\'), $RootFull, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Manifest 工作区与当前不符' }
    $runId = [string]$m.runId
    if ([string]::IsNullOrWhiteSpace($runId)) { throw 'Manifest 缺少 runId' }
    $ops = @($m.operations)
    $doneOps = @($ops | Where-Object { $_.status -eq 'done' })
    $reverse = @($doneOps | Sort-Object { [int]$_.index } -Descending)

    # 回退前也必须无编辑器/构建进程；显式给 QuietSeconds 时再做静默检查
    $blockers = @(Get-ProcessBlockers)
    if ($PSBoundParameters.ContainsKey('QuietSeconds') -and $QuietSeconds -gt 0) {
        $blockers += @(Get-QuietBlockers -Seconds $QuietSeconds)
    }
    if ($blockers.Count -gt 0) {
        foreach ($b in $blockers) { Write-Host ('[Rollback] BLOCK: ' + $b) }
        Write-Host '[Rollback] 检测到阻断项，未做任何回退。'
        exit 20
    }

    if ($previewOnly) {
        Write-Host ("[Rollback] DRY-RUN 预览 manifest={0}，将逆序回退 {1} 条已完成操作；新文件移入 Tools/Relocate/quarantine/{2}/，不删除。" -f $manifestFull, $reverse.Count, $runId)
        foreach ($p in $reverse) {
            if ($p.op -eq 'create') { Write-Host ("  UNDO CREATE {0} -> quarantine" -f $p.dst) }
            elseif ($p.op -eq 'move') { Write-Host ("  UNDO MOVE   {0} -> {1}" -f $p.dst, $p.src) }
        }
        exit 0
    }

    $toolsAtRoot = Test-Path -LiteralPath (Get-WorkspacePath 'Tools/Relocate')
    $toolsAtSource = Test-Path -LiteralPath (Get-WorkspacePath 'ChaogeUE5/Tools/Relocate')
    if ($toolsAtRoot) { $quarantineRelBase = 'Tools/Relocate/quarantine' }
    elseif ($toolsAtSource) { $quarantineRelBase = 'ChaogeUE5/Tools/Relocate/quarantine' }
    else { throw '既未找到 Tools/Relocate 也未找到 ChaogeUE5/Tools/Relocate，无法确定回退隔离区位置' }
    $quarantineRoot = Get-WorkspacePath ($quarantineRelBase + '/' + $runId)
    if (Test-Path -LiteralPath $quarantineRoot) { throw ("隔离区已存在，拒绝覆盖: {0}" -f $quarantineRoot) }
    [void][System.IO.Directory]::CreateDirectory($quarantineRoot)

    $reportOps = New-Object System.Collections.ArrayList
    $seq = 0
    foreach ($p in $reverse) {
        $seq++
        if ($p.op -eq 'create') {
            $dst = Get-WorkspacePath ([string]$p.dst)
            if (-not (Test-Path -LiteralPath $dst -PathType Leaf)) { throw ("回退 CREATE 目标不存在: {0}" -f $p.dst) }
            $baseName = Split-Path -Leaf $dst
            $qPath = Join-Path $quarantineRoot ("op{0:D3}_{1}" -f [int]$p.index, $baseName)
            if (Test-Path -LiteralPath $qPath) { throw ("隔离区目标已存在: {0}" -f $qPath) }
            Move-Item -LiteralPath $dst -Destination $qPath -ErrorAction Stop
            [void]$reportOps.Add([pscustomobject]@{ step = $seq; action = 'undo_create'; from = $p.dst; to = ('Tools/Relocate/quarantine/' + $runId + '/op' + ('{0:D3}' -f [int]$p.index) + '_' + $baseName); status = 'done' })
        } elseif ($p.op -eq 'move') {
            $src = Get-WorkspacePath ([string]$p.src)
            $dst = Get-WorkspacePath ([string]$p.dst)
            if (-not (Test-Path -LiteralPath $dst)) { throw ("回退 MOVE 当前目标不存在: {0}" -f $p.dst) }
            if (Test-Path -LiteralPath $src) {
                $isContainer = Test-Path -LiteralPath $src -PathType Container
                if ($isContainer -and @(Get-ChildItem -LiteralPath $src -Force -ErrorAction SilentlyContinue).Count -eq 0) {
                    # 前向迁移新建的空目录挡在原路径：移入隔离区而不是删除（例如恢复根 docs 目录时）
                    $emptyDirLeaf = Split-Path -Leaf $src
                    $emptyDirQ = Join-Path $quarantineRoot ("emptydir_step{0:D3}_{1}" -f $seq, $emptyDirLeaf)
                    if (Test-Path -LiteralPath $emptyDirQ) { throw ("隔离区空目录目标已存在: {0}" -f $emptyDirQ) }
                    [void][System.IO.Directory]::CreateDirectory($quarantineRoot)
                    Move-Item -LiteralPath $src -Destination $emptyDirQ -ErrorAction Stop
                    [void]$reportOps.Add([pscustomobject]@{ step = $seq; action = 'quarantine_empty_dir'; from = $p.src; to = ($quarantineRelBase + '/emptydir_step' + ('{0:D3}' -f $seq) + '_' + $emptyDirLeaf); status = 'done' })
                } else {
                    throw ("回退 MOVE 原源路径已被占用: {0}" -f $p.src)
                }
            }
            $parent = Split-Path -Parent $src
            if ($parent -and -not (Test-Path -LiteralPath $parent -PathType Container)) { throw ("回退 MOVE 原父目录不存在: {0}" -f $parent) }
            Move-Item -LiteralPath $dst -Destination $src -ErrorAction Stop
            if ((($p.src -replace '\', '/') -ieq 'ChaogeUE5/Tools') -and (($p.dst -replace '\', '/') -ieq 'Tools')) {
                $quarantineRelBase = 'ChaogeUE5/Tools/Relocate/quarantine'
                $quarantineRoot = Get-WorkspacePath ($quarantineRelBase + '/' + $runId)
            }
            [void]$reportOps.Add([pscustomobject]@{ step = $seq; action = 'undo_move'; from = $p.dst; to = $p.src; status = 'done' })
        }
    }
    $runDirRelBase = ''
    if (Test-Path -LiteralPath (Get-WorkspacePath ("ChaogeUE5/Tools/Relocate/runs/" + $runId)) -PathType Container) {
        $runDirRelBase = "ChaogeUE5/Tools/Relocate/runs/" + $runId
        $finalQuarantine = 'ChaogeUE5/Tools/Relocate/quarantine/' + $runId
    } elseif (Test-Path -LiteralPath (Get-WorkspacePath ("Tools/Relocate/runs/" + $runId)) -PathType Container) {
        $runDirRelBase = "Tools/Relocate/runs/" + $runId
        $finalQuarantine = 'Tools/Relocate/quarantine/' + $runId
    } else {
        throw ("回退后找不到运行目录 runs/{0}" -f $runId)
    }
    $reportPath = Get-WorkspacePath ($runDirRelBase + "/rollback-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".json")
    if (Test-Path -LiteralPath $reportPath) { throw ("回退报告已存在: {0}" -f $reportPath) }
    $report = [pscustomobject]@{
        schema = 'chaoge-rollback-report-v1'
        runId = $runId
        manifest = $manifestFull
        completedUtc = [DateTime]::UtcNow.ToString('o')
        operations = @($reportOps.ToArray())
        quarantinedFilesRoot = $finalQuarantine
        note = '未删除任何新建文件；空目录可能保留。'
    }
    Write-JsonFile -FullPath $reportPath -Object $report
    Write-Host ("[Rollback] 完成 {0} 步逆序回退；新建文件保留在 {1}" -f $reportOps.Count, $finalQuarantine)
    Write-Host ("[Rollback] 报告: {0}" -f $reportPath)
    exit 0
}

# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
try {
    if ($mode -eq 'Rollback') {
        Invoke-RollbackMode
        exit 0
    }
    if ($mode -eq 'Verify') {
        $res = Invoke-PostVerify
        if ($res.failed -gt 0) { exit 30 }
        exit 0
    }

    # DryRun / Execute 前置检查
    $structBlockers = @(Test-PreLayoutStructure)
    if ($structBlockers.Count -gt 0) {
        foreach ($b in $structBlockers) { Write-Host ('[Relocate] PREFLIGHT BLOCK: ' + $b) }
        Write-Host '[Relocate] 结构/路径预检未通过，已停止（未做任何修改）。'
        if ($mode -eq 'DryRun') { exit 20 } else { exit 20 }
    }
    $hashBlockers = @(Test-ExpectedInputHashes)
    if ($hashBlockers.Count -gt 0) {
        foreach ($b in $hashBlockers) { Write-Host ('[Relocate] PREFLIGHT BLOCK: ' + $b) }
        Write-Host '[Relocate] 输入文件哈希预检未通过，已停止（未做任何修改）。'
        exit 20
    }
    foreach ($cmdName in @('node', 'python')) {
        if (-not (Get-Command $cmdName -ErrorAction SilentlyContinue)) {
            Write-Host ("[Relocate] PREFLIGHT BLOCK: 找不到 {0}，无法完成导出器重跑与只读复核。" -f $cmdName)
            if ($mode -eq 'Execute') { exit 20 }
        }
    }

    $transformed = Build-TransformedFiles
    $mergedReadme = Get-MergedReadmeText
    $mergedGitignore = Get-MergedGitignoreText
    Build-Plan -Transformed $transformed -MergedReadmeText $mergedReadme -MergedGitignoreText $mergedGitignore

    $envBlockers = New-Object System.Collections.ArrayList
    foreach ($b in @(Get-ProcessBlockers)) { [void]$envBlockers.Add($b) }
    foreach ($b in @(Get-QuietBlockers -Seconds $QuietSeconds)) { [void]$envBlockers.Add($b) }
    $envArray = @($envBlockers.ToArray())

    if ($mode -eq 'DryRun') {
        $fixedOrigins = @($transformed.Values | ForEach-Object { $_.OrigRel })
        $oldRefWarnings = @(Get-OldPathReferenceWarnings -BaseRels @('ChaogeUE5/Tools', 'ChaogeUE5/Stage') -ExcludeRels $fixedOrigins)
        Write-PlanDryRun -Transformed $transformed -EnvBlockers $envArray -Warnings $oldRefWarnings
        if ($envArray.Count -gt 0) { exit 10 }
        exit 0
    }

    # Execute
    if ($envArray.Count -gt 0) {
        Write-Host '[Relocate] EXECUTE BLOCKED（预检未通过，未创建运行目录、未做任何修改）：'
        foreach ($b in $envArray) { Write-Host ('  BLOCK: ' + $b) }
        exit 20
    }
    Write-Host ("[Relocate] 预检通过：环境无阻断项，开始执行 {0} 个计划操作（实际可逆操作 {1} 个）。" -f $script:Plan.Count, @($script:Plan | Where-Object { $_.op -in @('move', 'create', 'run_exporter') }).Count)
    $script:ManifestPath = $null
    $script:HasError = $false
    $script:LastError = ''
    $err = $null
    try {
        Invoke-ExecutePlan -Plan $script:Plan -Transformed $transformed
        Write-Host '[Relocate] 开始只读迁移后复核（不启动 UE）。'
        $vres = Invoke-PostVerify
        $script:LastVerification = $vres
        if ($vres.failed -gt 0) {
            $script:HasError = $true
            $script:LastError = 'post-verification failed'
            Save-Manifest
            Write-Host ('[Relocate] 迁移操作已完成，但只读复核失败 {0} 项。未自动回退；请查看上方失败项后执行 -Rollback。' -f $vres.failed)
            Write-Host ("[Relocate] 清单: {0}" -f $script:ManifestPath)
            exit 30
        }
        Save-Manifest
        Write-Host ("[Relocate] 迁移完成并通过只读复核。清单: {0}" -f $script:ManifestPath)
        Write-Host ("[Relocate] 回退命令: powershell -NoProfile -ExecutionPolicy Bypass -File `"{0}\Tools\Relocate\Relocate.ps1`" -Rollback -Manifest `"{1}`"" -f $RootFull, $script:ManifestPath)
        exit 0
    } catch {
        $err = $_.Exception.Message
        try {
            $script:HasError = $true
            $script:LastError = $err
            if ($script:ManifestPath -and (Test-Path -LiteralPath (Split-Path -Parent $script:ManifestPath))) {
                Save-Manifest
            }
        } catch { }
        Write-Host ('[Relocate] ERROR: 执行中断: ' + $err)
        if ($script:ManifestPath) { Write-Host ("[Relocate] 已记录清单: {0}" -f $script:ManifestPath) }
        Write-Host '[Relocate] 未自动删除或回退；请根据清单人工核对后用 -Rollback。'
        exit 20
    }
} catch {
    Write-Host ('[Relocate] ERROR: ' + $_.Exception.Message)
    exit 20
}
