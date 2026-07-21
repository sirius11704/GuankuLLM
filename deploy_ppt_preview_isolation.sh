#!/bin/bash
# Deploy isolated, 30-minute PPT preview support to the production server.
set -euo pipefail

SERVER="root@113.44.113.199"
KEY="$HOME/.ssh/guankullm_ed25519"
SSH=(ssh -i "$KEY" -o ConnectTimeout=10 -o StrictHostKeyChecking=no "$SERVER")
SCP=(scp -i "$KEY" -o ConnectTimeout=10 -o StrictHostKeyChecking=no)
REMOTE_STAGE="/tmp/guanku_ppt_preview_update"
BACKUP="/var/backups/guanku/ppt_preview_$(date +%Y%m%d_%H%M%S)"

"${SSH[@]}" "rm -rf '$REMOTE_STAGE' && mkdir -p '$REMOTE_STAGE' '$BACKUP' /var/lib/guanku/ppt-previews"
"${SCP[@]}" \
  backend/app/services/ppt_preview_manager.py \
  backend/app/services/ppt_preview_delivery.py \
  backend/app/services/unified_hermes_service.py \
  backend/app/services/feishu_event_handler.py \
  hermes/agents.md \
  "$SERVER:$REMOTE_STAGE/"

"${SSH[@]}" "
  cp /var/www/GuankuLLM/backend/app/services/ppt_preview_manager.py '$BACKUP/' 2>/dev/null || true
  cp /var/www/GuankuLLM/backend/app/services/ppt_preview_delivery.py '$BACKUP/' 2>/dev/null || true
  cp /var/www/GuankuLLM/backend/app/services/unified_hermes_service.py '$BACKUP/'
  cp /var/www/GuankuLLM/backend/app/services/feishu_event_handler.py '$BACKUP/'
  cp /var/www/GuankuLLM/hermes/agents.md '$BACKUP/'
  cp /etc/nginx/sites-available/guankullm '$BACKUP/nginx-guankullm.conf'
  install -m 0644 '$REMOTE_STAGE/ppt_preview_manager.py' /var/www/GuankuLLM/backend/app/services/ppt_preview_manager.py
  install -m 0644 '$REMOTE_STAGE/ppt_preview_delivery.py' /var/www/GuankuLLM/backend/app/services/ppt_preview_delivery.py
  install -m 0644 '$REMOTE_STAGE/unified_hermes_service.py' /var/www/GuankuLLM/backend/app/services/unified_hermes_service.py
  install -m 0644 '$REMOTE_STAGE/feishu_event_handler.py' /var/www/GuankuLLM/backend/app/services/feishu_event_handler.py
  install -m 0644 '$REMOTE_STAGE/agents.md' /var/www/GuankuLLM/hermes/agents.md
  mkdir -p /etc/nginx/snippets
  printf '%s\\n' \
    'location ^~ /ppt/ {' \
    '    alias /var/lib/guanku/ppt-previews/;' \
    '    autoindex off;' \
    '    index index.html;' \
    '    add_header Cache-Control "no-store" always;' \
    '}' > /etc/nginx/snippets/guanku-ppt-preview.conf
  grep -q 'guanku-ppt-preview.conf' /etc/nginx/sites-available/guankullm || \
    sed -i '/^[[:space:]]*location \\/ {/i\\    include /etc/nginx/snippets/guanku-ppt-preview.conf;' /etc/nginx/sites-available/guankullm
  for site in /etc/nginx/sites-enabled/guankullm /etc/nginx/sites-available/guankullm; do
    [ -f \"\$site\" ] || continue
    sed -i '/location \\/ppt\\/ {.*proxy_pass http:\\/\\/127\\.0\\.0\\.1:5200.*}/c\\    include /etc/nginx/snippets/guanku-ppt-preview.conf;' \"\$site\"
  done
  chown root:www-data /var/lib/guanku/ppt-previews
  chmod 2750 /var/lib/guanku/ppt-previews
  nginx -t
  systemctl reload nginx
  cd /var/www/GuankuLLM/backend
  .venv/bin/python -m py_compile app/services/ppt_preview_manager.py app/services/ppt_preview_delivery.py app/services/unified_hermes_service.py app/services/feishu_event_handler.py
  systemctl restart guanku_backend
  systemctl is-active --quiet guanku_backend
  systemctl restart guanku_daemon
  systemctl is-active --quiet guanku_daemon
"

echo "Deployment complete. Backup: $BACKUP"
