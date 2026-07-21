#!/bin/bash
# GuankuLLM - Deploy: Feishu rate-limit fix + fallback notification
# Date: 2026-07-09
set -e

SSH_CMD="ssh -i ~/.ssh/guankullm_ed25519 -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199"

echo "=== 1. Upload modified files ==="
$SSH_CMD "mkdir -p /tmp/guanku_rate_limit_fix"

scp -i ~/.ssh/guankullm_ed25519 -o StrictHostKeyChecking=no \
    backend/app/services/feishu_event_handler.py \
    backend/app/services/unified_hermes_service.py \
    root@113.44.113.199:/tmp/guanku_rate_limit_fix/

echo "=== 2. Backup originals ==="
$SSH_CMD "
    TS=\$(date +%Y%m%d_%H%M%S)
    cp /var/www/GuankuLLM/backend/app/services/feishu_event_handler.py \
       /var/www/GuankuLLM/backend/app/services/feishu_event_handler.py.bak.\$TS
    cp /var/www/GuankuLLM/backend/app/services/unified_hermes_service.py \
       /var/www/GuankuLLM/backend/app/services/unified_hermes_service.py.bak.\$TS
"

echo "=== 3. Copy to target ==="
$SSH_CMD "
    cp /tmp/guanku_rate_limit_fix/feishu_event_handler.py /var/www/GuankuLLM/backend/app/services/
    cp /tmp/guanku_rate_limit_fix/unified_hermes_service.py /var/www/GuankuLLM/backend/app/services/
"

echo "=== 4. Verify Python syntax ==="
$SSH_CMD "
    cd /var/www/GuankuLLM/backend
    source .venv/bin/activate
    python -m py_compile app/services/feishu_event_handler.py && echo 'feishu_event_handler.py OK'
    python -m py_compile app/services/unified_hermes_service.py && echo 'unified_hermes_service.py OK'
"

echo "=== 5. Restart backend ==="
$SSH_CMD "systemctl restart guanku_backend"

echo "=== 6. Wait for startup ==="
sleep 3

echo "=== 7. Verify health ==="
$SSH_CMD "systemctl status guanku_backend --no-pager | head -10"
$SSH_CMD "curl -s -o /dev/null -w 'HTTP: %{http_code}\n' http://localhost:8000/api/v1/"

echo ""
echo "=== Done ==="
echo "Changes:"
echo "  1. _send_message: rate-limit retry + exponential backoff"
echo "  2. _auto_send_safe: fallback notification on send failure"
echo "  3. _download_file: timeout 30s -> 120s"
echo "  4. Poller timeout: callback notification (not silent cleanup)"
echo "  5. _deliver_result: safe-send prevents callback loss"
echo "  6. Per-bot rate: pre-flight check, 5 sends/sec max"
echo "  7. Download API: fix false ERROR on successful redirect"
echo "  8. Progress check: lock-protected iteration"
