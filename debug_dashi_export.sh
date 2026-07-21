#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
project=/root/.hermes/skills/dashi-ppt/project
deck=/var/www/GuankuLLM/backend/output/ppt_system_validation/ppt
out=/tmp/guanku-dashi-render-check.pptx
npm --prefix "$project" run export:pptx -- "$deck" "$out"
ls -l "$out"
rm -f "$out"
REMOTE
