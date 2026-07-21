#!/bin/bash
set -euo pipefail

ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
backup=/var/backups/guanku/ppt_preview_nginx_fix_$(date +%Y%m%d_%H%M%S)
mkdir -p "$backup"
cp /etc/nginx/sites-enabled/guankullm "$backup/guankullm"
chown root:www-data /var/lib/guanku/ppt-previews
chmod 2750 /var/lib/guanku/ppt-previews
sed -i '/location \/ppt\/ {.*proxy_pass http:\/\/127\.0\.0\.1:5200.*}/c\    include /etc/nginx/snippets/guanku-ppt-preview.conf;' /etc/nginx/sites-enabled/guankullm
printf '%s\n' \
  'location ^~ /ppt/ {' \
  '    alias /var/lib/guanku/ppt-previews/;' \
  '    autoindex off;' \
  '    index index.html;' \
  '    add_header Cache-Control "no-store" always;' \
  '}' > /etc/nginx/snippets/guanku-ppt-preview.conf
nginx -t
systemctl reload nginx
echo "Backup: $backup"
REMOTE
