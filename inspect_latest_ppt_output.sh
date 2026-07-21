#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
latest=$({ find /var/www/GuankuLLM/hermes /root/.hermes/skills/dashi-ppt /root/.claude/skills/dashi-ppt -path '*/ppt/index.html' -type f -printf '%T@ %p\n' 2>/dev/null || true; } | sort -nr | sed -n '1s/^[^ ]* //p')
echo "LATEST=$latest"
if [ -n "$latest" ]; then
  dir=$(dirname "$latest")
  ls -la "$dir"
  wc -c "$latest"
  grep -n -E '渲染失败|内容已跳过|render failed|script src=|link rel=|fetch\(|/assets/' "$latest" | head -80 || true
fi
echo 'DASHI PACKAGE SCRIPTS:'
node -e "const p=require('/root/.hermes/skills/dashi-ppt/project/package.json'); console.log(JSON.stringify(p.scripts,null,2))"
REMOTE
