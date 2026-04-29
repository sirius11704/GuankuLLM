#!/bin/bash
# 自动修复服务器 Python 环境脚本
# 上传到服务器执行： bash fix_env.sh

echo "========================================"
echo "开始修复 Python 环境..."
echo "========================================"

cd /root/backend

# 1. 检查是否存在 .venv，如果不存在则创建
if [ ! -d ".venv" ]; then
    echo "未找到虚拟环境，正在创建..."
    # 尝试使用 python3 (通常是 3.6+ on CentOS 8 or 3.9 on Alibaba Linux)
    if command -v python3.9 &> /dev/null; then
        python3.9 -m venv .venv
    elif command -v python3.8 &> /dev/null; then
        python3.8 -m venv .venv
    else
        python3 -m venv .venv
    fi
else
    echo "虚拟环境已存在。"
fi

# 2. 重新安装依赖
echo "正在安装依赖 (这可能需要几分钟)..."
.venv/bin/pip install --upgrade pip -i https://mirrors.aliyun.com/pypi/simple/
.venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 3. 再次尝试启动
echo "尝试启动后端服务..."
pkill -f uvicorn
nohup .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > /root/backend.log 2>&1 &

echo "等待 3 秒检查状态..."
sleep 3
if ps -ef | grep -v grep | grep uvicorn > /dev/null; then
    echo "✅ 服务启动成功！"
    echo "请刷新网页验证。"
else
    echo "❌ 服务启动失败，请查看日志："
    tail -n 10 /root/backend.log
fi
