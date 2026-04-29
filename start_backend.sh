#!/bin/bash
# 自动检测 Python 环境并启动后端服务
# 上传至 /root/start_backend.sh

cd /root/backend

echo "========================================"
echo "正在尝试启动后端服务..."
echo "========================================"

# 定义可能的 Python 解释器路径 (按优先级排序)
PYTHON_PATHS=(
    "/root/backend/.venv/bin/python"
    "/root/backend/.venv/bin/python3"
    "/root/.venv/bin/python"
    "/root/.venv/bin/python3"
    "python3"
    "python"
)

FOUND_PYTHON=""

for path in "${PYTHON_PATHS[@]}"; do
    if [ -f "$path" ] || command -v "$path" &> /dev/null; then
        echo "检查 Python 路径: $path -> 存在"
        # 检查是否安装了 uvicorn
        if $path -c "import uvicorn" &> /dev/null; then
            echo "✅ 在 $path 中发现 uvicorn，将使用此环境。"
            FOUND_PYTHON=$path
            break
        else
            echo "❌ 在 $path 中未找到 uvicorn 模块，跳过。"
        fi
    else
        echo "检查 Python 路径: $path -> 不存在"
    fi
done

if [ -z "$FOUND_PYTHON" ]; then
    echo "❌ 严重错误: 未找到包含 uvicorn 的有效 Python 环境！"
    echo "正在尝试自动修复环境..."
    
    # 尝试创建环境并安装
    if command -v python3 &> /dev/null; then
        python3 -m venv .venv
        .venv/bin/pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
        FOUND_PYTHON=".venv/bin/python"
    else
        echo "❌ 无法自动修复: 未找到 python3 命令。"
        exit 1
    fi
fi

# 停止旧服务
pkill -f uvicorn

# 启动新服务
echo "使用解释器: $FOUND_PYTHON"
nohup $FOUND_PYTHON -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info > /root/backend.log 2>&1 &

echo "服务已在后台启动，正在检查状态..."
sleep 3

if ps -ef | grep -v grep | grep uvicorn > /dev/null; then
    echo "✅ 服务启动成功！"
    exit 0
else
    echo "❌ 服务启动失败！查看日志:"
    tail -n 20 /root/backend.log
    exit 1
fi
