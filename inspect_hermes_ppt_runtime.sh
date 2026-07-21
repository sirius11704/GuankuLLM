#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
echo 'HERMES CONFIG REFERENCES:'
grep -n -E 'PROJECT_DIR|project_dir|HERMES_PROJECT|agents\.md' /var/www/GuankuLLM/backend/app/services/hermes_client.py /var/www/GuankuLLM/backend/app/core/config.py 2>/dev/null
echo 'RUNNING HERMES PROJECT OVERRIDE:'
for pid in $(pgrep -f 'gunicorn.*app.main:app'); do
  tr '\0' '\n' < "/proc/$pid/environ" | grep '^HERMES_PROJECT_DIR=' || true
done
echo 'PPT PROMPT OCCURRENCES:'
for file in /var/www/GuankuLLM/hermes/agents.md /root/.hermes/agents.md; do
  [ -f "$file" ] || continue
  echo "FILE=$file"
  grep -n -E '127\.0\.0\.1:5200|preview:start|ppt_preview_manager|PREVIEW_URL' "$file" || true
done
echo 'DASHI SKILL PREVIEW REFERENCES:'
grep -n -E '127\.0\.0\.1:5200|preview:start|/ppt/' /root/.hermes/skills/dashi-ppt/SKILL.md 2>/dev/null || true
REMOTE
