#!/bin/bash
# GuankuLLM - 部署脚本: SSL证书 + 企业微信功能
# 用法: bash deploy_wecom.sh
# 前置条件: SSH key 已配置 ~/.ssh/guankullm_ed25519
set -e

SSH_CMD="ssh -i ~/.ssh/guankullm_ed25519 -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199"

echo "=== 1. 上传代码到服务器 ==="
$SSH_CMD "mkdir -p /tmp/guanku_update"

scp -i ~/.ssh/guankullm_ed25519 -o StrictHostKeyChecking=no \
    backend/app/api/wecom.py \
    backend/app/api/wecom_binding.py \
    backend/app/models/wecom.py \
    backend/app/services/wecom_bot_service.py \
    backend/app/services/wecom_config_service.py \
    backend/app/services/wecom_message_service.py \
    backend/app/api/system.py \
    backend/app/main.py \
    backend/app/models/__init__.py \
    backend/requirements.txt \
    root@113.44.113.199:/tmp/guanku_update/

echo "=== 2. 复制到目标目录 ==="
$SSH_CMD "
    mkdir -p /var/www/GuankuLLM/backend/app/api/ \
             /var/www/GuankuLLM/backend/app/models/ \
             /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/wecom.py /var/www/GuankuLLM/backend/app/api/
    cp /tmp/guanku_update/wecom_binding.py /var/www/GuankuLLM/backend/app/api/
    cp /tmp/guanku_update/wecom.py /var/www/GuankuLLM/backend/app/models/
    cp /tmp/guanku_update/wecom_bot_service.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/wecom_config_service.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/wecom_message_service.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_update/system.py /var/www/GuankuLLM/backend/app/api/
    cp /tmp/guanku_update/main.py /var/www/GuankuLLM/backend/app/
    cp /tmp/guanku_update/__init__.py /var/www/GuankuLLM/backend/app/models/
    cp /tmp/guanku_update/requirements.txt /var/www/GuankuLLM/backend/
"

echo "=== 3. 安装 Python 依赖 ==="
$SSH_CMD "
    cd /var/www/GuankuLLM/backend
    source .venv/bin/activate
    pip install wechatpy requests -q
"

echo "=== 4. 安装 certbot ==="
$SSH_CMD "
    apt-get update -qq
    apt-get install -y -qq certbot python3-certbot-nginx
"

echo "=== 5. 获取 SSL 证书 ==="
$SSH_CMD "
    certbot --nginx -d guankullm.top -d www.guankullm.top \
        --non-interactive --agree-tos -m admin@guankullm.top \
        || echo 'WARNING: certbot failed (may already have cert)'
"

echo "=== 6. 配置 nginx ==="
$SSH_CMD "cat > /etc/nginx/sites-available/guankullm" << 'NGINX_EOF'
# HTTP -> HTTPS
server {
    listen 80;
    server_name guankullm.top www.guankullm.top;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name guankullm.top www.guankullm.top;

    ssl_certificate /etc/letsencrypt/live/guankullm.top/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/guankullm.top/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;

    location /api/ {
        client_max_body_size 50M;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_buffering off;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
    }

    location /api/v1/wecom/ {
        client_max_body_size 10M;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 10s;
    }

    location / {
        root /var/www/GuankuLLM/frontend/dist;
        index index.html;
        try_files $uri $uri/ /index.html;
    }
}
NGINX_EOF

echo "=== 7. 重启服务 ==="
$SSH_CMD "
    nginx -t && systemctl reload nginx
    systemctl restart guanku_backend
"

echo "=== 8. 验证 ==="
curl -s -o /dev/null -w "HTTPS: %{http_code}\n" https://guankullm.top/
curl -s -o /dev/null -w "HTTP:  %{http_code} (should 301)\n" http://guankullm.top/
curl -s https://guankullm.top/api/v1/ | python3 -m json.tool

echo ""
echo "=== Done! Visit https://guankullm.top ==="
