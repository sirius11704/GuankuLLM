Write-Host "Creating update package v0.3.5..."

$source = Get-Location
$tempDir = Join-Path $source "temp_update_v0.3.5"
$zipFile = Join-Path $source "GuankuLLM_Update_v0.3.5.zip"

# Clean up
if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
if (Test-Path $zipFile) { Remove-Item $zipFile -Force }

New-Item -ItemType Directory -Path $tempDir | Out-Null

# 1. Copy Backend
Write-Host "Copying Backend..."
$backendDest = Join-Path $tempDir "backend"
New-Item -ItemType Directory -Path $backendDest | Out-Null
Copy-Item -Path "$source\backend\*" -Destination $backendDest -Recurse -Force

# Ensure UPDATE_LOG.md is in backend directory
if (Test-Path "$source\UPDATE_LOG.md") {
    Copy-Item -Path "$source\UPDATE_LOG.md" -Destination $backendDest -Force
    Write-Host "Copied UPDATE_LOG.md to backend/"
}

# Remove venv and pycache from backend copy
if (Test-Path "$backendDest\.venv") { Remove-Item "$backendDest\.venv" -Recurse -Force }
if (Test-Path "$backendDest\venv") { Remove-Item "$backendDest\venv" -Recurse -Force }
if (Test-Path "$backendDest\uploads") { Remove-Item "$backendDest\uploads" -Recurse -Force }
Get-ChildItem -Path $backendDest -Recurse -Include "__pycache__" | Remove-Item -Recurse -Force
Get-ChildItem -Path $backendDest -Recurse -Include "*.pyc" | Remove-Item -Force
Get-ChildItem -Path $backendDest -Recurse -Include "*.db" | Remove-Item -Force 

# 2. Copy Frontend Dist
Write-Host "Copying Frontend Build..."
$frontendDest = Join-Path $tempDir "frontend_dist"
New-Item -ItemType Directory -Path $frontendDest | Out-Null
if (Test-Path "$source\frontend\dist") {
    Copy-Item -Path "$source\frontend\dist\*" -Destination $frontendDest -Recurse -Force
    
    # Ensure favicon.png is in the root of frontend_dist if needed, or if it's already in dist, it's copied.
    # The original script copied favicon.png to $frontendDest\dist\favicon.png which implies a nested dist.
    # Here we just want it in the web root (frontend_dist).
    
    if (Test-Path "$source\favicon.png") {
        Copy-Item -Path "$source\favicon.png" -Destination "$frontendDest\favicon.png" -Force
        Write-Host "Copied favicon.png to frontend_dist/"
    }
} else {
    Write-Warning "frontend/dist not found! Run 'npm run build' in frontend first."
}

# 3. Copy Deployment Configs
Write-Host "Copying Deployment Configs..."
if (Test-Path "$source\deployment") {
    Copy-Item -Path "$source\deployment" -Destination $tempDir -Recurse -Force
}

# 5. Zip it
Write-Host "Compressing..."
Compress-Archive -Path "$tempDir\*" -DestinationPath $zipFile

# Cleanup
Remove-Item $tempDir -Recurse -Force

Write-Host "Update package created: $zipFile"
