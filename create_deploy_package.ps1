Write-Host "Starting optimized packaging process..."

$source = Get-Location
$tempDir = Join-Path $source "temp_deploy_staging"
$zipFile = Join-Path $source "deploy.zip"

# 1. Clean up previous runs
if (Test-Path $tempDir) { Remove-Item $tempDir -Recurse -Force }
if (Test-Path $zipFile) { Remove-Item $zipFile -Force }

New-Item -ItemType Directory -Path $tempDir | Out-Null

# 2. Use Robocopy for fast copying with exclusions
# /E :: copy subdirectories, including Empty ones.
# /XD :: eXclude Directories matching given names/paths.
# /XF :: eXclude Files matching given names/paths.
# /NFL /NDL /NJH /NJS :: No logging (silent).
Write-Host "Copying files (excluding node_modules, .venv, etc)..."
$roboArgs = @(
    $source.Path,
    $tempDir,
    "/E",
    "/XD", "node_modules", ".venv", ".git", "__pycache__", "dist", ".vscode", ".idea", "temp_deploy_staging",
    "/XF", "*.pyc", "*.DS_Store", "deploy.zip", "consulting_v2.db",
    "/NFL", "/NDL", "/NJH", "/NJS"
)

# Run robocopy (exit code 1 is success/files copied)
& robocopy @roboArgs
if ($LASTEXITCODE -gt 7) { 
    Write-Error "Robocopy failed with exit code $LASTEXITCODE"
    exit
}

# 3. Zip the staged folder
Write-Host "Compressing files..."
Compress-Archive -Path "$tempDir\*" -DestinationPath $zipFile

# 4. Cleanup
Remove-Item $tempDir -Recurse -Force

Write-Host "------------------------------------------------"
Write-Host "Success! Deployment package created at:"
Write-Host $zipFile
Write-Host "------------------------------------------------"
