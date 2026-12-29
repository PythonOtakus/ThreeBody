[CmdletBinding()]
param(
    [ValidateSet("Release", "Debug")]
    [string]$Configuration = "Release",
    [switch]$NoBuild
)

# 朝歌营火规则 · .NET 构建与单测（使用系统 .NET 10 SDK，最大 2 并发，不写系统 PATH/注册表/全局 NuGet 缓存）。
Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }

$StageDir = $PSScriptRoot
$SourceDir = Join-Path $StageDir "Source"
$DotNetDir = 'C:\Program Files\dotnet'
$DotNetExe = Join-Path $DotNetDir "dotnet.exe"
$Project = Join-Path $SourceDir "ThreeBodyFireRules.Tests\ThreeBodyFireRules.Tests.csproj"

if (-not (Test-Path -LiteralPath $DotNetExe)) {
    Write-Host "[Build-Rules] 找不到系统 .NET SDK：$DotNetExe"
    Write-Host "[Build-Rules] 请先安装官方 .NET 10 SDK（10.0.405）。"
    exit 2
}
if (-not (Test-Path -LiteralPath $Project)) {
    Write-Host "[Build-Rules] 找不到单测项目：$Project"
    exit 2
}

$env:DOTNET_ROOT = $DotNetDir
if (-not $env:PATH.StartsWith($DotNetDir + ";", [System.StringComparison]::OrdinalIgnoreCase)) {
    $env:PATH = $DotNetDir + ";" + $env:PATH
}
$env:DOTNET_CLI_HOME = Join-Path $StageDir ".dotnet-home"
$env:NUGET_PACKAGES = Join-Path $StageDir ".nuget-packages"
$env:DOTNET_CLI_TELEMETRY_OPTOUT = "1"
$env:DOTNET_SKIP_FIRST_TIME_EXPERIENCE = "1"
$env:DOTNET_MULTILEVEL_LOOKUP = "0"
$env:DOTNET_NOLOGO = "1"
$env:MSBUILDDISABLENODEREUSE = "1"
New-Item -ItemType Directory -Path $env:DOTNET_CLI_HOME, $env:NUGET_PACKAGES -Force | Out-Null

Push-Location -LiteralPath $SourceDir
try {
    if (-not $NoBuild) {
        Write-Host "[Build-Rules] dotnet build -c $Configuration -m:2（系统 SDK 10.0.405，项目内 NuGet 缓存）"
        & $DotNetExe build $Project -c $Configuration -m:2 --nologo -v:minimal
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[Build-Rules] 构建失败，退出码 $LASTEXITCODE"
            exit $LASTEXITCODE
        }
    }

    Write-Host "[Build-Rules] 运行单测"
    & $DotNetExe run --project $Project -c $Configuration --no-build
    $testExit = $LASTEXITCODE
    Write-Host "[Build-Rules] 单测退出码：$testExit"
    exit $testExit
}
finally {
    Pop-Location
}
