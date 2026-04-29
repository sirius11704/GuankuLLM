$ErrorActionPreference = "Stop"

$version = "v0.3.13"
$source = (Get-Location).Path
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$tempDir = Join-Path $env:TEMP ("GuankuLLM_Update_" + $version + "_" + $timestamp)
$zipFile = Join-Path $source ("guanku_update_" + $version + ".zip")

if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
New-Item -ItemType Directory -Path $tempDir | Out-Null

Write-Host "Packaging update $version ..."

# Backend (full backend folder excluding venv/__pycache__/uploads)
$backendDest = Join-Path $tempDir "backend"
New-Item -ItemType Directory -Path $backendDest | Out-Null
Copy-Item -Path (Join-Path $source "backend\requirements.txt") -Destination $backendDest -Force
Copy-Item -Path (Join-Path $source "backend\gunicorn_conf.py") -Destination $backendDest -Force

Copy-Item -Path (Join-Path $source "backend\app") -Destination $backendDest -Recurse -Force

# Frontend dist only
$frontendDest = Join-Path $tempDir "frontend"
New-Item -ItemType Directory -Path $frontendDest | Out-Null
if (Test-Path (Join-Path $source "frontend\dist")) {
    Copy-Item -Path (Join-Path $source "frontend\dist") -Destination $frontendDest -Recurse -Force
} else {
    throw "frontend/dist not found. Please run 'npm run build' in frontend first."
}

if (Test-Path (Join-Path $source "favicon.png")) {
    Copy-Item -Path (Join-Path $source "favicon.png") -Destination (Join-Path $frontendDest "dist\favicon.png") -Force
}

# Deployment configs (optional but helpful)
if (Test-Path (Join-Path $source "deployment")) {
    Copy-Item -Path (Join-Path $source "deployment") -Destination $tempDir -Recurse -Force
}

# Deploy instructions
Copy-Item -Path (Join-Path $source "DEPLOY_INSTRUCTIONS_v0.3.13.txt") -Destination $tempDir -Force
if (Test-Path (Join-Path $source "README_DEPLOY.txt")) {
    Copy-Item -Path (Join-Path $source "README_DEPLOY.txt") -Destination $tempDir -Force
}

# Clean previous zip if exists
if (Test-Path $zipFile) { Remove-Item $zipFile -Force }

Write-Host "Compressing to $zipFile ..."
Compress-Archive -Path (Join-Path $tempDir "*") -DestinationPath $zipFile

Remove-Item $tempDir -Recurse -Force

Write-Host "Done. Update package created: $zipFile"
