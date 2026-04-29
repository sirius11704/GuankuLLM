$source = Get-Location
$tempDir = Join-Path $source "temp_update_v0.3.12"
$zipFile = Join-Path $source "guanku_update_v0.3.12.zip"

# Clean up
if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
if (Test-Path $zipFile) { Remove-Item $zipFile -Force }

New-Item -ItemType Directory -Path $tempDir | Out-Null

# Define files to copy (Relative paths)
$files = @(
    "backend\app\core\config.py",
    "backend\app\services\project_service.py",
    "backend\app\api\system.py",
    "backend\app\models\knowledge.py",
    "frontend\src\components\SystemSettings.tsx",
    "UPDATE_LOG.md"
)

foreach ($file in $files) {
    $srcPath = Join-Path $source $file
    $destPath = Join-Path $tempDir $file
    $destDir = Split-Path $destPath -Parent
    
    if (!(Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir | Out-Null
    }
    
    Copy-Item $srcPath $destPath
}

# Zip
Compress-Archive -Path "$tempDir\*" -DestinationPath $zipFile

# Cleanup
Remove-Item $tempDir -Recurse -Force

Write-Host "Update package v0.3.12 created: $zipFile"
