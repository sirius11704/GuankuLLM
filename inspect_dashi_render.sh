#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
project=/root/.hermes/skills/dashi-ppt/project
echo 'RENDER OUTPUT LOGIC:'
grep -n -E 'writeFile|outputPath|index.html|render failed|渲染失败|内容已跳过|script|stylesheet' "$project/scripts/render-goal-deck.jsx" | head -120
echo 'VALIDATORS:'
grep -n -E 'process.argv|index.html|error|failed|skip' "$project/scripts/validate-swiss-deck.mjs" "$project/scripts/validate-goal-copy.mjs" | head -120
REMOTE
