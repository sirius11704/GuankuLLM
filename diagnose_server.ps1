# 服务器诊断脚本
# 运行此脚本查看详细报错信息

$ServerIP = "121.43.249.254"
$User = "root"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "正在诊断服务器 GuankuLLM 后端状态..." -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. 检查 uvicorn 进程是否存在
Write-Host "`n[1/3] 检查进程状态..." -ForegroundColor Yellow
ssh "${User}@${ServerIP}" "ps -ef | grep uvicorn | grep -v grep"

if ($LASTEXITCODE -ne 0) {
    Write-Host "警告: 未找到 uvicorn 进程，服务未运行！" -ForegroundColor Red
} else {
    Write-Host "服务进程正在运行。" -ForegroundColor Green
}

# 2. 查看最后 50 行日志
Write-Host "`n[2/3] 查看后端日志 (最后 50 行)..." -ForegroundColor Yellow
ssh "${User}@${ServerIP}" "tail -n 50 /root/backend.log"

# 3. 检查端口占用
Write-Host "`n[3/3] 检查 8000 端口占用..." -ForegroundColor Yellow
ssh "${User}@${ServerIP}" "netstat -tuln | grep 8000"

Write-Host "`n==========================================" -ForegroundColor Cyan
Write-Host "诊断完成" -ForegroundColor Cyan
