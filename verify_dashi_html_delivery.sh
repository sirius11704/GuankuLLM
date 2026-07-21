#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
project=/root/.hermes/skills/dashi-ppt/project
target=/var/www/GuankuLLM/backend/output/ppt_system_validation
rm -rf "$target"
mkdir -p "$target/ppt"
npm --prefix "$project" run goal:scaffold -- --title "系统渲染验证" --goal "验证 HTML 与 PPTX 导出" --theme theme05 --pages 3 --out "$target/goal.json"
npm --prefix "$project" run props:safe -- --goal "$target/goal.json" --write
npm --prefix "$project" run validate:goal-spec -- "$target/goal.json"
npm --prefix "$project" run render:goal -- "$target/goal.json" "$target/ppt/index.html"
npm --prefix "$project" run validate:swiss -- "$target/ppt/index.html"
cd /var/www/GuankuLLM/backend
.venv/bin/python - <<'PY'
from pathlib import Path
from app.services.ppt_preview_delivery import finalize_ppt_delivery

index = Path('/var/www/GuankuLLM/backend/output/ppt_system_validation/ppt/index.html')
reply = finalize_ppt_delivery('http://127.0.0.1:5200/', expected_index=index)
assert reply == f'任务已完成！\nFILE_WRITTEN: {index}', reply
print(f'HTML_BYTES={index.stat().st_size}')
print('HEADLESS_RENDER=passed')
PY
rm -rf "$target"
REMOTE
