#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
project=/root/.hermes/skills/dashi-ppt/project
find "$project" -maxdepth 4 -type f \( -name 'goal.json' -o -name '*goal*.json' -o -name 'index.html' \) -printf '%p\n' | head -50
echo 'GOAL TEMPLATE:'
sed -n '1,220p' "$project/goal.json"
echo 'SCAFFOLD USAGE:'
node "$project/scripts/goal-scaffold.mjs" --help 2>&1 || true
REMOTE
