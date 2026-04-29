$ErrorActionPreference = "Stop"

$version = "v0.3.14_training"
$source = (Get-Location).Path
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$tempDir = Join-Path $env:TEMP ("GuankuLLM_Update_" + $version + "_" + $timestamp)
$zipFile = Join-Path $source ("guanku_update_" + $version + ".zip")

if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
New-Item -ItemType Directory -Path $tempDir | Out-Null

$backendDest = Join-Path $tempDir "backend"
New-Item -ItemType Directory -Path $backendDest | Out-Null
Copy-Item -Path (Join-Path $source "backend\requirements.txt") -Destination $backendDest -Force
Copy-Item -Path (Join-Path $source "backend\gunicorn_conf.py") -Destination $backendDest -Force
if (Test-Path (Join-Path $source "backend\server_migrate_v0.3.13_linux.py")) {
    Copy-Item -Path (Join-Path $source "backend\server_migrate_v0.3.13_linux.py") -Destination $backendDest -Force
}
if (Test-Path (Join-Path $source "backend\server_merge_knowledge_v0.3.13_linux.py")) {
    Copy-Item -Path (Join-Path $source "backend\server_merge_knowledge_v0.3.13_linux.py") -Destination $backendDest -Force
}
Copy-Item -Path (Join-Path $source "backend\app") -Destination $backendDest -Recurse -Force

$frontendDest = Join-Path $tempDir "frontend"
New-Item -ItemType Directory -Path $frontendDest | Out-Null
if (Test-Path (Join-Path $source "frontend\dist")) {
    Copy-Item -Path (Join-Path $source "frontend\dist") -Destination $frontendDest -Recurse -Force
} else {
    throw "frontend/dist not found. Please run 'npm run build' in frontend first."
}

Copy-Item -Path (Join-Path $source "DEPLOY_INSTRUCTIONS_v0.3.14_training.txt") -Destination $tempDir -Force

if (Test-Path $zipFile) { Remove-Item $zipFile -Force }
Compress-Archive -Path (Join-Path $tempDir "*") -DestinationPath $zipFile

Remove-Item $tempDir -Recurse -Force
Write-Host "Done. Update package created: $zipFile"
