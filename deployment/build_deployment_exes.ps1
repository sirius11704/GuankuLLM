# 在修改 deployment 下任意 .py 工具脚本后，应重新执行本脚本生成 exe（输出到 dist/deployment-tools/）。
# 用法：在资源管理器中右键「使用 PowerShell 运行」，或在项目根目录执行:
#   powershell -ExecutionPolicy Bypass -File deployment/build_deployment_exes.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$OutDir = Join-Path (Join-Path $RepoRoot "dist") "deployment-tools"
$WorkRoot = Join-Path (Join-Path $RepoRoot "build") "pyi-deployment"
$Req = Join-Path $PSScriptRoot "requirements-build.txt"

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
New-Item -ItemType Directory -Force -Path $WorkRoot | Out-Null

Write-Host "Installing build deps from requirements-build.txt ..."
python -m pip install -q -r $Req
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

function Build-One {
    param(
        [string]$Name,
        [string]$Entry
    )
    $entryPath = Join-Path $PSScriptRoot $Entry
    $work = Join-Path $WorkRoot $Name
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    Write-Host "PyInstaller: $Name ..."
    $args = @(
        "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--distpath", $OutDir,
        "--workpath", $work,
        "--specpath", $PSScriptRoot,
        "--name", $Name,
        $entryPath
    )
    & python @args
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for $Name" }
}

Build-One "GuankuOneClickUpdate" "one_click_update_gui.py"
Build-One "GuankuRotateKey" "rotate_key_gui.py"

Write-Host "Done. Output: $OutDir"
Get-ChildItem $OutDir -Filter *.exe | ForEach-Object { Write-Host "  $($_.Name) ($([math]::Round($_.Length/1MB, 2)) MB)" }
