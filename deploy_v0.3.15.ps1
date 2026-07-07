# GuankuLLM v0.3.15 - Dashboard可视化升级 自动化部署脚本
# Dashboard: DataV-inspired professional visualization redesign
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "GuankuLLM v0.3.15 - Dashboard Visualization Upgrade" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$ServerIP = "113.44.113.199"
$User = "root"
$LocalFile = "guanku_dashboard_update_v0.3.15.tar.gz"
$RemotePath = "/root/"
$SSHKey = "$env:USERPROFILE\.ssh\guankullm_ed25519"

if (-not (Test-Path $LocalFile)) {
    Write-Host "Creating deployment package..." -ForegroundColor Yellow
    tar -czf $LocalFile backend/app/api/dashboard.py frontend/dist/ frontend/src/components/Dashboard.tsx frontend/src/types/index.ts
    if (-not (Test-Path $LocalFile)) {
        Write-Host "ERROR: Cannot find or create $LocalFile" -ForegroundColor Red
        exit 1
    }
}

Write-Host "[1/4] Uploading to $ServerIP..." -ForegroundColor Green
scp -i $SSHKey -o StrictHostKeyChecking=no $LocalFile "${User}@${ServerIP}:${RemotePath}"
if ($LASTEXITCODE -ne 0) { Write-Host "Upload failed." -ForegroundColor Red; exit 1 }

Write-Host "[2/4] Extracting and deploying files..." -ForegroundColor Green
ssh -i $SSHKey "${User}@${ServerIP}" "cd /root; tar -xzf $LocalFile; rm $LocalFile"
if ($LASTEXITCODE -ne 0) { Write-Host "Extraction failed." -ForegroundColor Red; exit 1 }

Write-Host "[3/4] Restarting backend service..." -ForegroundColor Green
ssh -i $SSHKey "${User}@${ServerIP}" "systemctl restart guanku_backend && systemctl status guanku_backend --no-pager -l | head -5"
if ($LASTEXITCODE -ne 0) { Write-Host "Service restart failed." -ForegroundColor Red; exit 1 }

Write-Host "[4/4] Reloading nginx..." -ForegroundColor Green
ssh -i $SSHKey "${User}@${ServerIP}" "nginx -t && nginx -s reload"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "DEPLOYMENT COMPLETE!" -ForegroundColor Green
Write-Host "" -ForegroundColor White
Write-Host "Dashboard changes deployed:" -ForegroundColor Yellow
Write-Host "  - 6 DataV-style KPI cards with gauge animations" -ForegroundColor Yellow
Write-Host "  - Industry contract distribution chart" -ForegroundColor Yellow
Write-Host "  - Project status donut chart" -ForegroundColor Yellow
Write-Host "  - Investment source rose chart" -ForegroundColor Yellow
Write-Host "  - Monthly project trend analysis" -ForegroundColor Yellow
Write-Host "  - Top10 regional revenue bar chart" -ForegroundColor Yellow
Write-Host "  - Risk overview + project progress leaderboard" -ForegroundColor Yellow
Write-Host "  - Agent runtime status dashboard" -ForegroundColor Yellow
Write-Host "  - Enhanced real-stats API with analytics aggregation" -ForegroundColor Yellow
Write-Host "" -ForegroundColor White
Write-Host "Visit the site and Ctrl+F5 to see the new dashboard." -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
