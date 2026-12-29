[CmdletBinding()]
param(
    [string]$UERoot = "",
    [switch]$DryRun,
    [switch]$SkipUserSolutionBuild,
    [switch]$ForceSourceOverlay
)

# 朝歌 UE5 · UnrealSharp 一次性接入脚本（真实执行；-DryRun 仅预检）。
# 行为：
#   1) 若检测到任何 UnrealEditor/UnrealEditor-Cmd 进程：真实接入以退出码 20 拒绝，绝不关闭/重启编辑器；
#   2) 校验项目内固定版官方 UnrealSharp 源码、项目内隔离 .NET 10 SDK、UE 5.9 与覆盖层基线；
#   3) 备份既有文件后，把覆盖层 C++/配置/C# 工程与官方插件安装到活动工程；
#   4) 仅在本进程内注入项目内 SDK/NuGet 环境，运行 UBT 构建（-MaxParallelActions=2）与 UAT BuildUserSolution；
#   5) 构建失败时自动恢复被覆盖的源码与 .uproject（不会改动用户未备份文件，也不会杀进程）。
# 当前阶段未执行真实接入；请在保存并手动关闭编辑器后运行本脚本（或先运行 -DryRun 预检）。

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$PinCommit = "2c1d078dd825fcaaec3fbc0fb5bc37b85c524321"
$PinArchiveSha256 = "b1ebb524bb023d42ad9f5a4a5dfd75173c51cf87ffabf023583ce1707aa64612"
$PinnedSdkVersion = "10.0.405"

$StageDir = $PSScriptRoot
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $StageDir "..\..")).Path
$OverlayDir = Join-Path $StageDir "Overlay"
$VendorDir = Join-Path $StageDir "Vendor\UnrealSharp"
$SourceRulesDir = Join-Path $StageDir "Source\ThreeBodyFireRules"
$BaseHashesPath = Join-Path $StageDir "base-hashes.json"
$DotNetDir = 'C:\Program Files\dotnet'
$DotNetExe = Join-Path $DotNetDir "dotnet.exe"
$DotNetSdkDir = Join-Path $DotNetDir ("sdk\" + $PinnedSdkVersion)
$UProject = Join-Path $ProjectRoot "ThreeBody.uproject"
$PluginDest = Join-Path $ProjectRoot "Plugins\UnrealSharp"
$PinMarkerPath = Join-Path $PluginDest "UNREALSHARP_PIN.json"

function Get-Sha256 {
    param([Parameter(Mandatory = $true)][string]$Path)
    $stream = [System.IO.File]::OpenRead($Path)
    try {
        $hasher = [System.Security.Cryptography.SHA256]::Create()
        try {
            $bytes = $hasher.ComputeHash($stream)
            return ([BitConverter]::ToString($bytes)).Replace("-", "").ToLowerInvariant()
        }
        finally {
            $hasher.Dispose()
        }
    }
    finally {
        $stream.Dispose()
    }
}

function Fail-Preflight {
    param([Parameter(Mandatory = $true)][string]$Message, [int]$Code = 30)
    Write-Host "[Activate] 预检失败：$Message"
    exit $Code
}

Write-Host "[Activate] 朝歌 UE5 · UnrealSharp 接入脚本"
Write-Host "[Activate] 暂存目录：$StageDir"
Write-Host "[Activate] 活动工程：$ProjectRoot"

# ---------- 1. 暂存完整性与版本校验 ----------
$requiredFiles = @(
    (Join-Path $VendorDir "LICENSE"),
    (Join-Path $VendorDir "UnrealSharp.uplugin"),
    (Join-Path $VendorDir "UnrealSharp.Shared.props"),
    (Join-Path $OverlayDir "ThreeBody.uproject"),
    (Join-Path $OverlayDir "Source\ThreeBody\ThreeBodyFireBridge.h"),
    (Join-Path $OverlayDir "Source\ThreeBody\ThreeBodyFireBridge.cpp"),
    (Join-Path $OverlayDir "Script\ThreeBodyGameplay.csproj"),
    (Join-Path $OverlayDir "Script\ThreeBodyFireRulesBridge.cs"),
    (Join-Path $SourceRulesDir "FireRulesProtocol.cs")
)
foreach ($path in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $path)) {
        Fail-Preflight "缺少暂存文件：$path"
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $VendorDir "README.md"))) {
    Fail-Preflight "官方 UnrealSharp README.md 缺失，暂存可能不完整"
}
if (-not (Test-Path -LiteralPath $DotNetExe) -or -not (Test-Path -LiteralPath $DotNetSdkDir)) {
    Fail-Preflight "系统 .NET SDK $PinnedSdkVersion 不完整：$DotNetDir。请先安装官方 .NET 10 SDK（10.0.405）。"
}
$uprojectObj = $null
try { $uprojectObj = Get-Content -LiteralPath (Join-Path $OverlayDir "ThreeBody.uproject") -Raw | ConvertFrom-Json } catch { }
if ($null -eq $uprojectObj) { Fail-Preflight "暂存 ThreeBody.uproject 不是合法 JSON" }
$hasUnrealSharpPlugin = $false
foreach ($plugin in $uprojectObj.Plugins) {
    if ($plugin.Name -eq "UnrealSharp" -and $plugin.Enabled) { $hasUnrealSharpPlugin = $true }
}
if (-not $hasUnrealSharpPlugin) { Fail-Preflight "暂存 ThreeBody.uproject 未启用 UnrealSharp 插件" }

# ---------- 2. UE 5.9 校验 ----------
if ([string]::IsNullOrWhiteSpace($UERoot)) { $UERoot = "C:\Users\Anantian\Epic Games\UE_5.9" }
if (-not (Test-Path -LiteralPath $UERoot)) { Fail-Preflight "找不到 UE 根目录：$UERoot" }
$UERoot = (Resolve-Path -LiteralPath $UERoot).Path
$buildBat = Join-Path $UERoot "Engine\Build\BatchFiles\Build.bat"
$uatBat = Join-Path $UERoot "Engine\Build\BatchFiles\RunUAT.bat"
$editorExe = Join-Path $UERoot "Engine\Binaries\Win64\UnrealEditor.exe"
$buildVersionPath = Join-Path $UERoot "Engine\Build\Build.version"
foreach ($path in @($buildBat, $uatBat, $editorExe, $buildVersionPath)) {
    if (-not (Test-Path -LiteralPath $path)) { Fail-Preflight "UE 安装不完整，缺少：$path" }
}
$buildVersion = Get-Content -LiteralPath $buildVersionPath -Raw | ConvertFrom-Json
if ($buildVersion.MajorVersion -ne 5 -or $buildVersion.MinorVersion -ne 9) {
    Fail-Preflight "当前 UE 版本为 $($buildVersion.MajorVersion).$($buildVersion.MinorVersion)，本暂存仅针对 UE 5.9"
}

# ---------- 3. 常驻编辑器保护 ----------
$editors = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -eq "UnrealEditor" -or $_.ProcessName -eq "UnrealEditor-Cmd" })
$editorBlocked = $editors.Count -gt 0
if ($editorBlocked) {
    $editorList = ($editors | ForEach-Object { "$($_.ProcessName):PID=$($_.Id)" }) -join ", "
    Write-Host "[Activate] 检测到运行中的 UE 进程：$editorList"
    if (-not $DryRun) {
        Write-Host "[Activate] 真实接入被阻塞（退出码 20）：请先手动保存并关闭上述编辑器，再重新运行本脚本。"
        Write-Host "[Activate] 本脚本不会关闭、重启或向编辑器发送任何操作。"
        exit 20
    }
}

# ---------- 4. 生成复制计划与冲突预检 ----------
$copyPlan = New-Object System.Collections.Generic.List[object]
$overlayFiles = @(Get-ChildItem -LiteralPath $OverlayDir -Recurse -File -Force | Sort-Object FullName)
foreach ($file in $overlayFiles) {
    $relative = $file.FullName.Substring($OverlayDir.Length).TrimStart("\")
    $copyPlan.Add([pscustomobject]@{
        RelativePath = $relative
        SourcePath = $file.FullName
        DestinationPath = (Join-Path $ProjectRoot $relative)
    })
}
$ruleFiles = @(Get-ChildItem -LiteralPath $SourceRulesDir,(Join-Path $SourceRulesDir 'Gameplay') -Filter "*.cs" -File | Sort-Object FullName)
foreach ($file in $ruleFiles) {
    $relative = "Script\FireRules\" + $file.FullName.Substring($SourceRulesDir.Length + 1)
    $copyPlan.Add([pscustomobject]@{
        RelativePath = $relative
        SourcePath = $file.FullName
        DestinationPath = (Join-Path $ProjectRoot $relative)
    })
}

$baseHashes = @{}
if (Test-Path -LiteralPath $BaseHashesPath) {
    $baseObj = Get-Content -LiteralPath $BaseHashesPath -Raw | ConvertFrom-Json
    foreach ($prop in $baseObj.PSObject.Properties) {
        $baseHashes[$prop.Name] = [string]$prop.Value
    }
}

$conflicts = New-Object System.Collections.Generic.List[string]
$preservedScriptEdits = New-Object System.Collections.Generic.List[string]
foreach ($entry in $copyPlan) {
    $relKey = $entry.RelativePath.Replace("\", "/")
    if (-not (Test-Path -LiteralPath $entry.DestinationPath)) { continue }
    $srcHash = Get-Sha256 -Path $entry.SourcePath
    $destHash = Get-Sha256 -Path $entry.DestinationPath
    if ($destHash -eq $srcHash) { continue }
    $expected = $null
    if ($baseHashes.ContainsKey($relKey)) { $expected = [string]$baseHashes[$relKey] }
    if (-not $ForceSourceOverlay) {
        if ([string]::IsNullOrEmpty($expected) -or $destHash -ne $expected) {
            if ($relKey.StartsWith("Script/", [System.StringComparison]::OrdinalIgnoreCase) -and [string]::IsNullOrEmpty($expected)) {
                # 首次接入后用户可能在 Script\ 里做过热重载修改：默认保留，绝不静默覆盖。
                $preservedScriptEdits.Add($relKey)
            }
            else {
                $conflicts.Add($relKey)
            }
        }
    }
}

$pluginConflict = $false
if (Test-Path -LiteralPath $PluginDest) {
    if (Test-Path -LiteralPath $PinMarkerPath) {
        try {
            $existingPin = Get-Content -LiteralPath $PinMarkerPath -Raw | ConvertFrom-Json
            if ([string]$existingPin.commit -ne $PinCommit) { $pluginConflict = $true }
        }
        catch { $pluginConflict = $true }
    }
    else {
        $pluginConflict = $true
    }
}

if ($conflicts.Count -gt 0 -or ($pluginConflict -and -not $ForceSourceOverlay)) {
    Write-Host "[Activate] 检测到活动工程内容既不是暂存基线也不是暂存目标，为避免覆盖你的改动而停止："
    foreach ($c in $conflicts) { Write-Host "  - 文件冲突：$c" }
    if ($pluginConflict) { Write-Host "  - 插件目录冲突：$PluginDest 不是本脚本固定版本安装（或缺少 UNREALSHARP_PIN.json）" }
    Write-Host "[Activate] 请先把这些改动合入 Stage\CSharp\Overlay，或确认后用 -ForceSourceOverlay 重新运行（会先备份既有文件）。"
    exit 31
}

$managedOut = Join-Path $ProjectRoot "Binaries\Managed\net10.0"

# ---------- DryRun：只读预检与计划 ----------
if ($DryRun) {
    Write-Host "[Activate] DRY-RUN：未写入文件、未构建、未启动任何进程。"
    Write-Host "[Activate] UE：$UERoot（$($buildVersion.MajorVersion).$($buildVersion.MinorVersion).$($buildVersion.PatchVersion)，CL $($buildVersion.Changelist)）"
    Write-Host "[Activate] UnrealSharp 固定提交：$PinCommit（归档 SHA256 $PinArchiveSha256，MIT）"
    Write-Host "[Activate] 系统 .NET SDK：$PinnedSdkVersion（$DotNetDir）"
    Write-Host "[Activate] 计划安装插件源码：$PluginDest"
    Write-Host "[Activate] 计划写入/校验覆盖文件：$($copyPlan.Count) 个（覆盖层 + Script\FireRules\*.cs = $($ruleFiles.Count) 个规则文件）"
    if ($preservedScriptEdits.Count -gt 0) {
        Write-Host "[Activate] 注意：以下活动 Script 文件已有你的修改，真实接入默认保留（-ForceSourceOverlay 才备份后覆盖）："
        foreach ($p in $preservedScriptEdits) { Write-Host "  - $p" }
    }
    Write-Host "[Activate] 将注入当前进程的隔离环境：DOTNET_ROOT/PATH 前置、UE_USE_SYSTEM_DOTNET=1、UE5Rules_DefineConstants=UE_5_8_OR_LATER、项目内 DOTNET_CLI_HOME 与 NUGET_PACKAGES"
    Write-Host "[Activate] 构建 1：`"$buildBat`" ThreeBodyEditor Win64 Development -Project=`"$UProject`" -WaitMutex -FromMsBuild -MaxParallelActions=2"
    if (-not $SkipUserSolutionBuild) {
        Write-Host "[Activate] 构建 2：`"$uatBat`" BuildUserSolution -ScriptsForProject=`"$UProject`" -Project=`"$UProject`" -OutputPath=`"$managedOut`" -TargetConfiguration=Development -TargetType=Editor -TargetPlatform=Win64 -ExtraArguments=-m:2"
    }
    if ($editorBlocked) {
        Write-Host "[Activate] 当前有 UnrealEditor 运行：真实接入会在预检阶段以退出码 20 阻塞，直到你手动关闭编辑器。"
    }
    Write-Host "[Activate] DRY-RUN 预检通过。"
    exit 0
}

# ---------- 5. 备份与写入计划（实际写入在下方 try 内，任何写入/构建失败都会自动回滚） ----------
$baseTimestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$timestamp = $baseTimestamp
$backupSuffix = 1
while (Test-Path -LiteralPath (Join-Path (Join-Path $StageDir "Backups") $timestamp)) {
    $timestamp = "$baseTimestamp-$backupSuffix"
    $backupSuffix++
}
$backupDir = Join-Path (Join-Path $StageDir "Backups") $timestamp
New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
$backedUp = New-Object System.Collections.Generic.List[string]
$createdFiles = New-Object System.Collections.Generic.List[string]
$pluginFilesBackedUp = 0

function Backup-And-Copy {
    param(
        [Parameter(Mandatory = $true)][string]$RelativePath,
        [Parameter(Mandatory = $true)][string]$SourcePath,
        [Parameter(Mandatory = $true)][string]$DestinationPath,
        [Parameter(Mandatory = $true)][string]$BackupRoot,
        [Parameter(Mandatory = $true)]$BackedUpList,
        [Parameter(Mandatory = $true)]$CreatedList
    )
    $srcHash = Get-Sha256 -Path $SourcePath
    if (Test-Path -LiteralPath $DestinationPath) {
        $destHash = Get-Sha256 -Path $DestinationPath
        if ($destHash -eq $srcHash) { return }
        $backupPath = Join-Path $BackupRoot $RelativePath
        $backupParent = Split-Path -Parent $backupPath
        New-Item -ItemType Directory -Path $backupParent -Force | Out-Null
        [System.IO.File]::Copy($DestinationPath, $backupPath, $true)
        $BackedUpList.Add($RelativePath)
    }
    else {
        $CreatedList.Add($RelativePath)
    }
    $destParent = Split-Path -Parent $DestinationPath
    New-Item -ItemType Directory -Path $destParent -Force | Out-Null
    [System.IO.File]::Copy($SourcePath, $DestinationPath, $true)
}

function Restore-Backups {
    param(
        [Parameter(Mandatory = $true)][string]$BackupRoot,
        [Parameter(Mandatory = $true)]$BackedUpList,
        [Parameter(Mandatory = $true)]$CreatedList
    )
    $restored = 0
    $removed = 0
    $failed = New-Object System.Collections.Generic.List[string]
    foreach ($relative in $BackedUpList) {
        $backupPath = Join-Path $BackupRoot $relative
        $destination = Join-Path $ProjectRoot $relative
        if (-not (Test-Path -LiteralPath $backupPath)) {
            $failed.Add("missing backup: $relative")
            continue
        }
        $destinationParent = Split-Path -Parent $destination
        New-Item -ItemType Directory -Path $destinationParent -Force | Out-Null
        [System.IO.File]::Copy($backupPath, $destination, $true)
        if ((Get-Sha256 -Path $backupPath) -ne (Get-Sha256 -Path $destination)) {
            $failed.Add("restore hash mismatch: $relative")
            continue
        }
        $restored++
    }
    # 本次新建的文件先归档到 _created，校验哈希一致后再从活动工程移除以恢复接入前可编译状态
    # （避免旧 Build.cs 编译新 Json 桥接源文件）；归档失败或校验不一致时宁可保留原文件，绝不丢失。
    foreach ($relative in $CreatedList) {
        $destination = Join-Path $ProjectRoot $relative
        if (Test-Path -LiteralPath $destination) {
            $archivePath = Join-Path (Join-Path $BackupRoot "_created") $relative
            $archiveParent = Split-Path -Parent $archivePath
            New-Item -ItemType Directory -Path $archiveParent -Force | Out-Null
            [System.IO.File]::Copy($destination, $archivePath, $true)
            if ((Get-Sha256 -Path $archivePath) -ne (Get-Sha256 -Path $destination)) {
                $failed.Add("archive hash mismatch, kept original: $relative")
                continue
            }
            [System.IO.File]::Delete($destination)
            $removed++
        }
    }
    return @{ Restored = $restored; Removed = $removed; Failed = @($failed) }
}

# ---------- 6. 仅进程内隔离环境 + 构建 ----------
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
New-Item -ItemType Directory -Path $env:DOTNET_CLI_HOME, $env:NUGET_PACKAGES -Force | Out-Null

$userDllPath = Join-Path $managedOut "ThreeBodyGameplay.dll"
$loadOrderPath = Join-Path $managedOut "UserCode.LoadOrder.json"
$nativeModulePath = Join-Path $ProjectRoot "Binaries\Win64\UnrealEditor-ThreeBody.dll"

try {
    Write-Host "[Activate] 写入覆盖层与脚本（既有不同文件先备份到 $backupDir）..."
    foreach ($entry in $copyPlan) {
        $relKey = $entry.RelativePath.Replace("\", "/")
        if ($preservedScriptEdits.Contains($relKey)) {
            Write-Host "[Activate] 保留活动 Script 修改（不覆盖）：$relKey"
            continue
        }
        Backup-And-Copy -RelativePath $entry.RelativePath -SourcePath $entry.SourcePath -DestinationPath $entry.DestinationPath -BackupRoot $backupDir -BackedUpList $backedUp -CreatedList $createdFiles
    }

    Write-Host "[Activate] 安装固定版官方 UnrealSharp 源码到 Plugins\UnrealSharp（内容相同则跳过；差异文件先备份）..."
    New-Item -ItemType Directory -Path $PluginDest -Force | Out-Null
    $vendorFiles = @(Get-ChildItem -LiteralPath $VendorDir -Recurse -File -Force)
    foreach ($file in $vendorFiles) {
        $relative = $file.FullName.Substring($VendorDir.Length).TrimStart("\")
        # Keep the staged AutomationTool project out of UnrealSharp's recursive -ScriptDir scan.
        if ($relative -eq "Build\Scripts\UnrealSharp.Automation.csproj.template") {
            $relative = "Build\Scripts\UnrealSharp.Automation.csproj"
        }
        $destination = Join-Path $PluginDest $relative
        if (Test-Path -LiteralPath $destination) {
            $srcHash = Get-Sha256 -Path $file.FullName
            $destHash = Get-Sha256 -Path $destination
            if ($destHash -eq $srcHash) { continue }
            $backupRel = "Plugins\UnrealSharp\" + $relative
            $backupPath = Join-Path $backupDir $backupRel
            $backupParent = Split-Path -Parent $backupPath
            New-Item -ItemType Directory -Path $backupParent -Force | Out-Null
            [System.IO.File]::Copy($destination, $backupPath, $true)
            if ((Get-Sha256 -Path $backupPath) -ne $destHash) {
                throw "插件文件备份哈希校验失败：$backupRel"
            }
            if (-not $backedUp.Contains($backupRel)) {
                $backedUp.Add($backupRel)
                $pluginFilesBackedUp++
            }
        }
        $destinationParent = Split-Path -Parent $destination
        New-Item -ItemType Directory -Path $destinationParent -Force | Out-Null
        [System.IO.File]::Copy($file.FullName, $destination, $true)
    }
    $pinRecord = [ordered]@{
        name = "UnrealSharp"
        commit = $PinCommit
        archiveSha256 = $PinArchiveSha256
        source = "https://github.com/UnrealSharp/UnrealSharp/archive/$PinCommit.zip"
        license = "MIT (LICENSE in this directory)"
        installedAt = (Get-Date).ToString("o")
    }
    $newPinText = ($pinRecord | ConvertTo-Json -Depth 4)
    if (Test-Path -LiteralPath $PinMarkerPath) {
        $oldPinText = [System.IO.File]::ReadAllText($PinMarkerPath)
        if ($oldPinText -ne $newPinText) {
            $pinBackupRel = "Plugins\UnrealSharp\UNREALSHARP_PIN.json"
            $pinBackupPath = Join-Path $backupDir $pinBackupRel
            $pinBackupParent = Split-Path -Parent $pinBackupPath
            New-Item -ItemType Directory -Path $pinBackupParent -Force | Out-Null
            [System.IO.File]::Copy($PinMarkerPath, $pinBackupPath, $true)
            if ((Get-Sha256 -Path $pinBackupPath) -ne (Get-Sha256 -Path $PinMarkerPath)) {
                throw "UnrealSharp 安装标记备份哈希校验失败：$pinBackupRel"
            }
            if (-not $backedUp.Contains($pinBackupRel)) {
                $backedUp.Add($pinBackupRel)
                $pluginFilesBackedUp++
            }
        }
    }
    [System.IO.File]::WriteAllText($PinMarkerPath, $newPinText, (New-Object System.Text.UTF8Encoding($false)))
    if ($pluginFilesBackedUp -gt 0) {
        Write-Host "[Activate] 已备份并更新 $pluginFilesBackedUp 个存在差异的既有插件文件（回滚可恢复）。"
    }

    $reportedVersion = (& $DotNetExe --version | Out-String).Trim()
    Write-Host "[Activate] 系统 dotnet --version = $reportedVersion（DOTNET_ROOT=$DotNetDir）"
    if ($LASTEXITCODE -ne 0 -or -not $reportedVersion.StartsWith($PinnedSdkVersion)) {
        throw "系统 .NET SDK 版本异常：期望 $PinnedSdkVersion，实际 '$reportedVersion'"
    }

    Write-Host "[Activate] 1/2 UBT 构建 ThreeBodyEditor Win64 Development（-MaxParallelActions=2）..."
    & $buildBat "ThreeBodyEditor" "Win64" "Development" "-Project=$UProject" "-WaitMutex" "-FromMsBuild" "-MaxParallelActions=2"
    if ($LASTEXITCODE -ne 0) {
        throw "UBT 构建失败，退出码 $LASTEXITCODE"
    }
    if (-not (Test-Path -LiteralPath $nativeModulePath)) {
        throw "UBT 完成但缺少游戏原生模块：$nativeModulePath"
    }

    if (-not $SkipUserSolutionBuild) {
        Write-Host "[Activate] 2/2 UAT BuildUserSolution 编译并验证 C# 桥接程序集（最大并发 2）..."
        # 注意：不要额外传 -ScriptDir=<ProjectRoot>。UE 5.9 UAT 会递归扫描该目录，连带发现
        # Stage\CSharp\Vendor\UnrealSharp 内的第二份 UnrealSharp.Automation.csproj（同名记录写同一
        # Intermediate\ScriptModules\UnrealSharp.Automation.json 导致锁定/覆盖）；-ScriptsForProject
        # 已把游戏根与构建记录根限定到工程根，并会通过 Plugins\UnrealSharp 发现已安装插件。
        $uatArgs = @(
            "BuildUserSolution",
            "-ScriptsForProject=$UProject",
            "-Project=$UProject",
            "-OutputPath=$managedOut",
            "-TargetConfiguration=Development",
            "-TargetType=Editor",
            "-TargetPlatform=Win64",
            "-ExtraArguments=-m:2"
        )
        & $uatBat @uatArgs
        if ($LASTEXITCODE -ne 0) {
            throw "UAT BuildUserSolution 失败，退出码 $LASTEXITCODE"
        }
        if (-not (Test-Path -LiteralPath $userDllPath)) {
            throw "缺少托管桥接程序集：$userDllPath"
        }
        if (-not (Test-Path -LiteralPath $loadOrderPath)) {
            throw "缺少用户程序集加载清单：$loadOrderPath"
        }
        if ((Get-Item -LiteralPath $userDllPath).Length -le 0) {
            throw "托管桥接程序集为空：$userDllPath"
        }
        $loadOrderText = [System.IO.File]::ReadAllText($loadOrderPath)
        if ($loadOrderText -notmatch '"ThreeBodyGameplay"') {
            throw "用户程序集加载清单未包含 ThreeBodyGameplay：$loadOrderPath"
        }
        Write-Host "[Activate] ThreeBodyGameplay.dll 构建成功，SHA256=$(Get-Sha256 -Path $userDllPath)"
    }
    else {
        Write-Host "[Activate] 已按 -SkipUserSolutionBuild 跳过用户程序集预构建；首次启动编辑器时 UnrealSharpCore 会自动构建。"
    }
}
catch {
    $failureMessage = $_.Exception.Message
    Write-Host "[Activate] 写入/构建/验证失败：$failureMessage"
    Write-Host "[Activate] 回滚活动工程的源码、.uproject 与被覆盖文件（备份保留：$backupDir）..."
    $rollback = Restore-Backups -BackupRoot $backupDir -BackedUpList $backedUp -CreatedList $createdFiles
    Write-Host "[Activate] 已恢复 $($rollback.Restored) 个既有文件，移除本次新建的 $($rollback.Removed) 个文件（均已在 $backupDir\_created 保留副本）。"
    if ($pluginFilesBackedUp -gt 0) {
        Write-Host "[Activate] 已按备份恢复/保留 $pluginFilesBackedUp 个既有插件差异文件的原始状态。"
    }
    if ($rollback.Failed.Count -gt 0) {
        Write-Host "[Activate] 警告：回滚校验发现 $($rollback.Failed.Count) 个问题，请检查备份目录 $backupDir："
        foreach ($failure in $rollback.Failed) { Write-Host "  - $failure" }
    }
    Write-Host "[Activate] 插件源码/构建中间目录保留未删；修正问题后可重新运行本脚本。"
    exit 1
}

# ---------- 7. 写入接入记录并提示 ----------
$record = [ordered]@{
    activatedAt = (Get-Date).ToString("o")
    projectRoot = $ProjectRoot
    engineRoot = $UERoot
    engineVersion = "$($buildVersion.MajorVersion).$($buildVersion.MinorVersion).$($buildVersion.PatchVersion)"
    unrealSharpCommit = $PinCommit
    unrealSharpArchiveSha256 = $PinArchiveSha256
    dotnetSdk = $PinnedSdkVersion
    dotnetRoot = $DotNetDir
    userSolutionBuilt = (-not $SkipUserSolutionBuild)
    nativeModule = $(if (Test-Path -LiteralPath $nativeModulePath) { $nativeModulePath } else { $null })
    nativeModuleSha256 = $(if (Test-Path -LiteralPath $nativeModulePath) { Get-Sha256 -Path $nativeModulePath } else { $null })
    userAssembly = $(if (Test-Path -LiteralPath $userDllPath) { $userDllPath } else { $null })
    userAssemblySha256 = $(if (Test-Path -LiteralPath $userDllPath) { Get-Sha256 -Path $userDllPath } else { $null })
    loadOrder = $(if (Test-Path -LiteralPath $loadOrderPath) { $loadOrderPath } else { $null })
    loadOrderSha256 = $(if (Test-Path -LiteralPath $loadOrderPath) { Get-Sha256 -Path $loadOrderPath } else { $null })
    pluginFilesBackedUp = $pluginFilesBackedUp
    backupDir = $backupDir
    backedUpFiles = @($backedUp)
    createdFiles = @($createdFiles)
}
[System.IO.File]::WriteAllText((Join-Path $StageDir "ActivationRecord.json"), ($record | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))

Write-Host ""
Write-Host "[Activate] 接入与预构建完成。后续步骤："
Write-Host "  1) 启动同一个常驻编辑器（必须用以下包装器注入项目内 .NET 10 SDK 环境；既有 Tools\OpenEditor.ps1 未修改）："
Write-Host "     powershell -NoProfile -ExecutionPolicy Bypass -File `"$StageDir\OpenEditor-WithUnrealSharp.ps1`""
Write-Host "  2) 在日志确认桥接：Select-String -Path `"$ProjectRoot\Saved\Logs\ThreeBody.log`" -Pattern `"FireBridge|UnrealSharp`""
Write-Host "     预期出现 `"[FireBridge] UnrealSharp C# 营火规则已接管`"；若无插件/失败则出现 `"[FireBridge] C++ 营火规则回退生效`"。"
Write-Host "  3) 热重载：PIE 中修改 `"$ProjectRoot\Script\FireRules\*.cs`"（位于 UnrealSharp 监视的 Script 目录内）；"
Write-Host "     营火会话由 C# 管理，FFirePlayState 保存恢复副本，重载期间/之后进度不丢。同步规则回 Stage\CSharp\Source\ThreeBodyFireRules 后可运行 Stage\CSharp\Build-Rules.ps1 回归单测。"
Write-Host "  4) 以后每次启动编辑器都请使用 OpenEditor-WithUnrealSharp.ps1，或以同等进程级 DOTNET_ROOT 环境启动；不要写入系统 PATH/注册表。"
exit 0
