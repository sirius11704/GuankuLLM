#!/bin/bash
# GuankuLLM - 部署 Hermes 超时体验改进
# 用法: bash deploy_hermes_timeout.sh
set -e

SSH_CMD="ssh -i ~/.ssh/guankullm_ed25519 -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199"

echo "=== 1. 上传修改后的文件 ==="
$SSH_CMD "mkdir -p /tmp/guanku_update"

scp -i ~/.ssh/guankullm_ed25519 -o StrictHostKeyChecking=no \
    backend/app/services/hermes_client.py \
    backend/app/services/hermes_bridge.py \
    backend/app/services/wecom_websocket_service.py \
    backend/app/services/wecom_message_service.py \
    root@113.44.113.199:/tmp/guanku_update/

echo "=== 2. 备份原文件 ==="
$SSH_CMD "
    mkdir -p /var/www/GuankuLLM/backend/backups/hermes_improvements
    cp /var/www/GuankuLLM/backend/app/services/hermes_client.py \
       /var/www/GuankuLLM/backend/backups/hermes_improvements/hermes_client.py.bak
    cp /var/www/GuankuLLM/backend/app/services/hermes_bridge.py \
       /var/www/GuankuLLM/backend/backups/hermes_improvements/hermes_bridge.py.bak
    cp /var/www/GuankuLLM/backend/app/services/wecom_websocket_service.py \
       /var/www/GuankuLLM/backend/backups/hermes_improvements/wecom_websocket_service.py.bak
    cp /var/www/GuankuLLM/backend/app/services/wecom_message_service.py \
       /var/www/GuankuLLM/backend/backups/hermes_improvements/wecom_message_service.py.bak
"

echo "=== 3. 覆盖目标文件 ==="
$SSH_CMD "
    cp /tmp/guanku_update/hermes_client.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/hermes_bridge.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/wecom_websocket_service.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/wecom_message_service.py /var/www/GuankuLLM/backend/app/services/
"

echo "=== 4. 验证语法 ==="
$SSH_CMD "
    cd /var/www/GuankuLLM/backend
    source .venv/bin/activate
    python -c \"
import ast
files = [
    'app/services/hermes_client.py',
    'app/services/hermes_bridge.py',
    'app/services/wecom_websocket_service.py',
    'app/services/wecom_message_service.py',
]
for f in files:
    try:
        ast.parse(open(f, encoding='utf-8').read())
        print(f'SYNTAX OK: {f}')
    except SyntaxError as e:
        print(f'SYNTAX ERROR in {f}: {e}')
\"
"

echo "=== 5. 重启服务 ==="
$SSH_CMD "systemctl restart guanku_backend"

echo "=== 6. 验证服务状态 ==="
sleep 3
$SSH_CMD "systemctl status guanku_backend --no-pager -l | head -10"

echo ""
echo "=== Done! ==="
echo "Changes:"
echo "  1. Accepted msg: added 'processing, please wait...'"
echo "  2. Timeout msg: now says 'thinking timeout, building reply, est X min...'"
echo "  3. Hermes no longer killed on first timeout — continues in background then auto-replies"
echo "  4. Both WebSocket and POST callback paths updated"
