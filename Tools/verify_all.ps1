param(
    [switch]$SkipPreview
)
# 朝歌 UE5 统一验证入口：导出复现校验 → 数据校验 → 生成预览 → 静态校验。
# 不联网、不安装依赖、不改动仓库根目录的网页版文件。
$ErrorActionPreference = "Stop"
try { chcp 65001 | Out-Null } catch { }
$env:PYTHONIOENCODING = "utf-8"
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { Write-Host "找不到 python，可用 py 启动器手动运行 Tools/verify_data.cjs 与 Tools/verify_ue_static.py"; exit 2 }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Write-Host "找不到 node，无法运行导出/数据校验。"; exit 2 }

Write-Host "===== 1/4 导出可复现校验（不写入）====="
& node Tools/export_chaoge.cjs --check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "===== 2/4 数据一致性校验 ====="
& node Tools/verify_data.cjs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "===== 3/4 预览图与路线 SVG ====="
if (-not $SkipPreview) {
    & $python Tools/render_preview.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "===== 4/4 C++/工程静态校验 ====="
& $python Tools/ensure_utf8_bom.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python Tools/verify_ue_static.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "全部自动验证通过（注意：本脚本不包含 UE5 编译和运行测试；那需要本机 UE5，使用 Tools/build_ue.ps1）。"
