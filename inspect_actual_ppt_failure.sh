#!/bin/bash
set -euo pipefail
ssh -i "$HOME/.ssh/guankullm_ed25519" -o ConnectTimeout=10 -o StrictHostKeyChecking=no root@113.44.113.199 'bash -s' <<'REMOTE'
set -euo pipefail
cd /var/www/GuankuLLM/backend
.venv/bin/python - <<'PY'
import sqlite3
from app.core.config import settings

db_path = settings.DATABASE_URL.replace("sqlite:///", "")
conn = sqlite3.connect(db_path)
rows = conn.execute(
    "select id, agent_key, bot_name, app_id, is_enabled from feishu_bot_config order by id"
).fetchall()
print("BOT_MAPPINGS", rows)
PY
.venv/bin/python - <<'PY'
from pathlib import Path
from app.services.ppt_preview_delivery import _browser_page_test

path = Path("/var/www/GuankuLLM/backend/output/计量院评估方案07/ppt/index.html")
print("ACTUAL_HTML", path, path.stat().st_size)
try:
    _browser_page_test(path)
    print("ACTUAL_HTML_BROWSER_PASS")
except ValueError as exc:
    print("ACTUAL_ORIGINAL_EXPECTED_FAILURE", exc)

import re
html = path.read_text(encoding="utf-8", errors="replace")
refs = sorted(set(re.findall(r'''(?:src|href)=["']([^"']+)|(?:fetch|import)\(["']([^"']+)''', html)))
flat = sorted({value for pair in refs for value in pair if value})
print("RESOURCE_REFS", flat[:100])
for pattern in (r"file:[^\"'\s<]+", r"/root/[^\"'\s<]+", r"/var/www/[^\"'\s<]+", r"https?://[^\"'\s<]+"):
    print("MATCHES", pattern, sorted(set(re.findall(pattern, html)))[:50])
PY
echo "DASHI_BUNDLE_COMMANDS"
cd /root/.hermes/skills/dashi-ppt/project
grep -R -n -E 'self.?contained|inline.?asset|embed.?asset|single.?html|imported-theme-runtime' scripts package.json README* 2>/dev/null | head -120 || true
echo "OUTPUT_FILES"
find "/var/www/GuankuLLM/backend/output/计量院评估方案07/ppt" -maxdepth 2 -type f -print | head -20 || true
echo "ACTUAL_DECK_OFFLINE_RETEST"
tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT
cp -a "/var/www/GuankuLLM/backend/output/计量院评估方案07/ppt" "$tmpdir/ppt"
cd /var/www/GuankuLLM/backend
.venv/bin/python - <<PY
from pathlib import Path
from app.services.ppt_preview_delivery import finalize_ppt_delivery

index = Path("$tmpdir/ppt/index.html")
reply = finalize_ppt_delivery("legacy reply", expected_index=index)
assert "FILE_WRITTEN:" in reply, reply
print("ACTUAL_SINGLE_HTML_BYTES", index.stat().st_size)
print("ACTUAL_DECK_OFFLINE_PASS")
PY
rm -rf "$tmpdir/ppt"
cp -a "/var/www/GuankuLLM/backend/output/计量院评估方案07/ppt" "$tmpdir/ppt"
.venv/bin/python - <<PY
import os
from pathlib import Path
from types import SimpleNamespace
import app.services.feishu_event_handler as handler

index = Path("$tmpdir/ppt/index.html")
observed = {}
def fake_send(app_id, app_secret, chat_id, path, name):
    observed["bytes"] = os.path.getsize(path)
    observed["marker"] = "guanku-ppt-self-contained" in Path(path).read_text(encoding="utf-8")
    return True
handler._send_file = fake_send
sent, missing = handler._send_detected_files(
    [str(index)], SimpleNamespace(app_id="test", app_secret="test"), "test-chat"
)
assert sent == ["index.html"] and not missing, (sent, missing)
assert observed["bytes"] > 1_000_000 and observed["marker"], observed
print("UPLOAD_GATE_BYTES", observed["bytes"])
print("UPLOAD_GATE_MARKER", observed["marker"])
print("REAL_UPLOAD_PATH_GATE_PASS")
PY
REMOTE
