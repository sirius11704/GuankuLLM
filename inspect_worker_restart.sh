#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
echo 'SERVICE STATE:'
systemctl show guanku_backend --property=ActiveEnterTimestamp --property=ExecMainStartTimestamp --property=MainPID --no-pager
echo 'GUNICORN PROCESSES:'
ps -eo pid,lstart,args | grep '[g]unicorn.*app.main:app'
REMOTE
