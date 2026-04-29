Write-Host "Creating update package..."

$source = Get-Location
$tempDir = Join-Path $source "temp_update_staging"
$zipFile = Join-Path $source "GuankuLLM_Update_Fix.zip"

# Clean up
if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
if (Test-Path $zipFile) { Remove-Item $zipFile -Force }

New-Item -ItemType Directory -Path $tempDir | Out-Null

# 1. Copy Backend
Write-Host "Copying Backend..."
$backendDest = Join-Path $tempDir "backend"
New-Item -ItemType Directory -Path $backendDest | Out-Null
Copy-Item -Path "$source\backend\*" -Destination $backendDest -Recurse -Force
# Remove venv and pycache from backend copy
if (Test-Path "$backendDest\.venv") { Remove-Item "$backendDest\.venv" -Recurse -Force }
if (Test-Path "$backendDest\venv") { Remove-Item "$backendDest\venv" -Recurse -Force }
if (Test-Path "$backendDest\uploads") { Remove-Item "$backendDest\uploads" -Recurse -Force }
Get-ChildItem -Path $backendDest -Recurse -Include "__pycache__" | Remove-Item -Recurse -Force
Get-ChildItem -Path $backendDest -Recurse -Include "*.pyc" | Remove-Item -Force

# 2. Copy Frontend Dist
Write-Host "Copying Frontend Build..."
$frontendDest = Join-Path $tempDir "frontend"
New-Item -ItemType Directory -Path $frontendDest | Out-Null
$distDest = Join-Path $frontendDest "dist"
if (Test-Path "$source\frontend\dist") {
    Copy-Item -Path "$source\frontend\dist" -Destination $frontendDest -Recurse -Force
} else {
    Write-Warning "frontend/dist not found! Run 'npm run build' in frontend first."
}

# 3. Copy Deployment Configs
Write-Host "Copying Deployment Configs..."
$deployDest = Join-Path $tempDir "deployment"
Copy-Item -Path "$source\deployment" -Destination $tempDir -Recurse -Force

# 4. Copy Favicon
Copy-Item -Path "$source\favicon.png" -Destination $tempDir -Force

# 5. Zip it
Write-Host "Compressing..."
Compress-Archive -Path "$tempDir\*" -DestinationPath $zipFile

# Cleanup
Remove-Item $tempDir -Recurse -Force

Write-Host "Update package created: $zipFile"
