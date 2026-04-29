#!/bin/bash
# 终极修复方案: 彻底重置环境并启动

cd /root/backend

echo "========================================"
echo "执行终极环境修复..."
echo "========================================"

# 1. 删除现有虚拟环境 (避免任何残留问题)
echo "[1/4] 清理旧环境..."
rm -rf .venv

# 2. 重新创建环境
echo "[2/4] 创建新环境..."
if command -v python3.9 &> /dev/null; then
    python3.9 -m venv .venv
elif command -v python3.8 &> /dev/null; then
    python3.8 -m venv .venv
else
    python3 -m venv .venv
fi

# 3. 安装依赖 (显式指定源)
echo "[3/4] 安装依赖 (uvicorn, fastapi)..."
.venv/bin/pip install --upgrade pip -i https://mirrors.aliyun.com/pypi/simple/
# 优先安装核心依赖，确保 uvicorn 存在
.venv/bin/pip install uvicorn fastapi -i https://mirrors.aliyun.com/pypi/simple/
# 然后安装其他依赖
.venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 4. 启动服务
echo "[4/4] 启动服务..."
pkill -f uvicorn
# 使用绝对路径执行，确保万无一失
nohup /root/backend/.venv/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info > /root/backend.log 2>&1 &

echo "等待 5 秒..."
sleep 5

if ps -ef | grep -v grep | grep uvicorn > /dev/null; then
    echo "✅ 服务启动成功！"
    exit 0
else
    echo "❌ 服务启动失败！查看日志:"
    tail -n 20 /root/backend.log
    exit 1
fi
