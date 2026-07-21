#!/bin/bash
# GuankuLLM - 部署 dashi-ppt skill 替换旧版 ppt_helper
# 用法: bash deploy_dashi_ppt.sh
set -e

SSH_CMD="ssh -i ~/.ssh/guankullm_ed25519 -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199"

echo "=== 1. 上传修改后的文件 ==="
$SSH_CMD "mkdir -p /tmp/guanku_update"

scp -i ~/.ssh/guankullm_ed25519 -o StrictHostKeyChecking=no \
    hermes/agents.md \
    backend/app/services/unified_hermes_service.py \
    backend/app/services/hermes_client.py \
    root@113.44.113.199:/tmp/guanku_update/

echo "=== 2. 备份原文件 ==="
$SSH_CMD "
    TS=\$(date +%Y%m%d_%H%M%S)
    mkdir -p /var/backups/guanku/dashi_ppt_\$TS
    cp /var/www/GuankuLLM/hermes/agents.md /var/backups/guanku/dashi_ppt_\$TS/agents.md.bak 2>/dev/null || echo 'agents.md not found at old path'
    cp /var/www/GuankuLLM/backend/app/services/unified_hermes_service.py /var/backups/guanku/dashi_ppt_\$TS/unified_hermes_service.py.bak
    cp /var/www/GuankuLLM/backend/app/services/hermes_client.py /var/backups/guanku/dashi_ppt_\$TS/hermes_client.py.bak
"

echo "=== 3. 覆盖目标文件 ==="
$SSH_CMD "
    cp /tmp/guanku_update/agents.md /var/www/GuankuLLM/hermes/
    cp /tmp/guanku_update/unified_hermes_service.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/hermes_client.py /var/www/GuankuLLM/backend/app/services/
"

echo "=== 4. 安装 dashi-ppt skill 到服务器 ==="
$SSH_CMD "
    node --version
    npm --version
    npx --registry=https://registry.npmmirror.com dashi-ppt-skill@latest
    npm --prefix /root/.claude/skills/dashi-ppt/project install
"

echo "=== 5. 验证 Python 语法 ==="
$SSH_CMD "
    cd /var/www/GuankuLLM/backend
    source .venv/bin/activate
    python -m py_compile app/services/unified_hermes_service.py && echo 'unified_hermes_service.py OK'
    python -m py_compile app/services/hermes_client.py && echo 'hermes_client.py OK'
"

echo "=== 6. 验证 dashi-ppt skill ==="
$SSH_CMD "
    ls /root/.claude/skills/dashi-ppt/SKILL.md && echo 'SKILL.md OK'
    npm --prefix /root/.claude/skills/dashi-ppt/project run layout:query -- --theme theme01 --role cover --limit 1 2>&1 | head -8
"

echo "=== 7. 重启服务 ==="
$SSH_CMD "systemctl restart guanku_backend"

echo "=== 8. 等待启动 ==="
sleep 3

echo "=== 9. 验证 ==="
$SSH_CMD "systemctl status guanku_backend --no-pager | head -10"
$SSH_CMD "curl -s -o /dev/null -w 'HTTP: %{http_code}\n' http://localhost:8000/api/v1/"

echo ""
echo "=== 部署完成 ==="
echo "飞书执行秘书现在使用 dashi-ppt skill 生成 PPT。"
