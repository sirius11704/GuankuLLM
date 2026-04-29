# GuankuLLM v0.3.12 自动化部署脚本
# 运行前请确保本地安装了 ssh 和 scp (Windows 10/11 默认自带)

$ServerIP = "121.43.249.254"
$User = "root"
$LocalFile = "guanku_update_v0.3.12.zip"
$RemotePath = "/root/"

# 1. 检查本地文件是否存在
if (-not (Test-Path $LocalFile)) {
    Write-Host "错误: 找不到本地更新包 $LocalFile" -ForegroundColor Red
    Write-Host "请先运行 create_update_v0.3.12.ps1 生成更新包" -ForegroundColor Yellow
    exit 1
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "开始部署 GuankuLLM v0.3.12" -ForegroundColor Cyan
Write-Host "目标服务器: $User@$ServerIP" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 2. 上传文件 (SCP)
Write-Host "[1/4] 上传更新包..." -ForegroundColor Green
scp $LocalFile "${User}@${ServerIP}:${RemotePath}"

if ($LASTEXITCODE -ne 0) {
    Write-Host "上传失败，请检查网络连接或 SSH 密钥/密码。" -ForegroundColor Red
    exit 1
}

# 3. 远程执行部署命令 (SSH)
Write-Host "[2/4] 解压并覆盖文件..." -ForegroundColor Green
ssh "${User}@${ServerIP}" "cd /root; unzip -o guanku_update_v0.3.12.zip -d /root/; rm guanku_update_v0.3.12.zip"

if ($LASTEXITCODE -ne 0) {
    Write-Host "解压失败。" -ForegroundColor Red
    exit 1
}

Write-Host "[3/4] 重新构建前端 (耗时较长，请耐心等待)..." -ForegroundColor Green
ssh "${User}@${ServerIP}" "cd /root/frontend; npm install; npm run build"

if ($LASTEXITCODE -ne 0) {
    Write-Host "前端构建失败。" -ForegroundColor Red
    exit 1
}

# 4. 执行终极修复脚本
Write-Host "[4/4] 彻底重置环境并启动服务..." -ForegroundColor Green

# 上传 reset_server.sh
Write-Host "上传重置脚本 reset_server.sh ..." -ForegroundColor Yellow
scp "reset_server.sh" "${User}@${ServerIP}:/root/reset_server.sh"

# 远程执行
ssh "${User}@${ServerIP}" "chmod +x /root/reset_server.sh; /root/reset_server.sh"

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ 服务启动失败！" -ForegroundColor Red
    exit 1
} else {
    Write-Host "✅ 服务启动成功！" -ForegroundColor Green
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "部署完成！" -ForegroundColor Cyan
Write-Host "请访问线上环境并强制刷新 (Ctrl+F5) 进行验证。" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
