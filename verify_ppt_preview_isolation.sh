#!/bin/bash
set -euo pipefail

SSH=(ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199)
"${SSH[@]}" 'bash -s' <<'REMOTE'
set -euo pipefail
cd /var/www/GuankuLLM/backend
.venv/bin/python -m py_compile app/services/ppt_preview_manager.py app/services/ppt_preview_delivery.py app/services/unified_hermes_service.py
.venv/bin/python - <<'PY'
import tempfile
from pathlib import Path
from app.services.ppt_preview_delivery import finalize_ppt_delivery

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "output"
    deck = root / "deck" / "ppt"
    deck.mkdir(parents=True)
    valid_html = "<html><body>" + '<section class="slide">ok</section>' * 20 + "</body></html>"
    (deck / "index.html").write_text(valid_html, encoding="utf-8")
    reply = finalize_ppt_delivery(
        "http://127.0.0.1:5200/",
        expected_index=deck / "index.html",
        renderer=lambda _: None,
    )
    assert f"FILE_WRITTEN: {deck / 'index.html'}" in reply
    assert "127.0.0.1" not in reply
PY
rm -rf /tmp/ppt-preview-check-a /tmp/ppt-preview-check-b
mkdir -p /tmp/ppt-preview-check-a /tmp/ppt-preview-check-b
printf '<h1>A</h1>' > /tmp/ppt-preview-check-a/index.html
printf '<h1>B</h1>' > /tmp/ppt-preview-check-b/index.html
URL_A=$(.venv/bin/python app/services/ppt_preview_manager.py publish --source /tmp/ppt-preview-check-a --ttl-seconds 30 | awk '{print $2}')
URL_B=$(.venv/bin/python app/services/ppt_preview_manager.py publish --source /tmp/ppt-preview-check-b --ttl-seconds 30 | awk '{print $2}')
test "$URL_A" != "$URL_B"
CODE_A=$(curl -k -s -o /dev/null -w '%{http_code}' -H 'Host: guankullm.top' "https://127.0.0.1$URL_A")
CODE_B=$(curl -k -s -o /dev/null -w '%{http_code}' -H 'Host: guankullm.top' "https://127.0.0.1$URL_B")
URL_C=$(.venv/bin/python app/services/ppt_preview_manager.py publish --source /tmp/ppt-preview-check-a --ttl-seconds 2 | awk '{print $2}')
CODE_C_BEFORE=$(curl -k -s -o /dev/null -w '%{http_code}' -H 'Host: guankullm.top' "https://127.0.0.1$URL_C")
sleep 3
CODE_C_AFTER=$(curl -k -s -o /dev/null -w '%{http_code}' -H 'Host: guankullm.top' "https://127.0.0.1$URL_C")
systemctl is-active --quiet nginx
systemctl is-active --quiet guanku_backend
printf 'A=%s B=%s C_before=%s C_after=%s\n' "$CODE_A" "$CODE_B" "$CODE_C_BEFORE" "$CODE_C_AFTER"
test "$CODE_A" = 200
test "$CODE_B" = 200
test "$CODE_C_BEFORE" = 200
test "$CODE_C_AFTER" = 404
REMOTE
