"""
feishu_event_handler.py - Lightweight Feishu message & file processing.

Key design:
- Chat history comes from Feishu IM API (not DB)
- No system user creation per Feishu user
- No conversation storage to DB
- Token usage tracked by feishu union_id
- Agent role + KB search via unified_hermes_chat (lightweight mode)
- 文件接收后不调 Hermes（等后续文字指令再处理），内容由 Hermes 自行打开文件分析

Phase 1 enhancements:
- Token cache (memory, auto-refresh) replaces per-call HTTP auth
- _send_message supports "post" and "interactive" types alongside "text"
"""
import json
import logging
import os
import re
import time as _time
import requests
from datetime import datetime, timedelta
from sqlmodel import Session

from app.models.user import User
from app.models.feishu import FeishuBotConfig
from app.models.project import Project

logger = logging.getLogger("feishu.handler")

_UPLOAD_BASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "uploads", "feishu",
)
os.makedirs(_UPLOAD_BASE, exist_ok=True)

FEISHU_AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
FEISHU_MSG_LIST_URL = "https://open.feishu.cn/open-apis/im/v1/messages"

# Token cache (Phase 1: memory cache instead of per-call HTTP auth)
_token_store: dict[str, tuple[str, float]] = {}

# ── Rate limit tracking (防飞书限流 9499 "too many request") ──
_send_tracker: dict[str, list[float]] = {}  # app_id → [timestamps]
_SEND_WINDOW_SEC = 1.0
_MAX_SENDS_PER_WINDOW = 5
_MIN_SEND_INTERVAL = 0.3
_FEISHU_RATE_LIMIT_CODES = {9499, 99991400, 99991401, 99991402}
_RATE_LIMIT_RETRIES = 3
_RATE_LIMIT_BASE_DELAY = 1.0


def _check_send_rate(app_id: str) -> float:
    """Check if approaching Feishu rate limits. Returns seconds to wait (0 = ok)."""
    now = _time.time()
    if app_id not in _send_tracker:
        _send_tracker[app_id] = []
    _send_tracker[app_id] = [t for t in _send_tracker[app_id] if now - t < _SEND_WINDOW_SEC]
    entries = _send_tracker[app_id]
    if len(entries) >= _MAX_SENDS_PER_WINDOW:
        return _SEND_WINDOW_SEC - (now - entries[0]) + 0.1
    if entries and now - entries[-1] < _MIN_SEND_INTERVAL:
        return _MIN_SEND_INTERVAL - (now - entries[-1])
    return 0.0


def _record_send(app_id: str) -> None:
    """Record a successful send timestamp for rate tracking."""
    if app_id not in _send_tracker:
        _send_tracker[app_id] = []
    _send_tracker[app_id].append(_time.time())


def _get_tenant_token(app_id, app_secret):
    """Get Feishu tenant_access_token with in-memory cache (auto-refresh 60s before expiry)."""
    now = _time.time()
    cache_key = f"{app_id}:{app_secret[:8]}"
    entry = _token_store.get(cache_key)
    if entry:
        token, expires = entry
        if now < expires - 60:
            return token
    try:
        r = requests.post(
            FEISHU_AUTH_URL,
            json={"app_id": app_id, "app_secret": app_secret},
            timeout=10,
        )
        data = r.json()
        token = data.get("tenant_access_token", "")
        if token:
            expires_in = data.get("expire", 7200)
            _token_store[cache_key] = (token, now + expires_in)
        return token
    except Exception:
        return ""


def _get_chat_history(app_id, app_secret, chat_id, limit=20, bot_name=""):
    """Fetch recent chat history from Feishu IM API as agent-aware context.

    KEY DESIGN: Messages from THIS bot are labeled '我', messages from OTHER bots
    are labeled with their name, messages from real users are labeled '用户'.
    This prevents cross-agent hallucination where Agent A mistakes Agent B's
    past replies as its own. Each agent sees ONLY its own messages as '我'.
    """
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        return ""
    try:
        r = requests.get(
            FEISHU_MSG_LIST_URL,
            params={
                "receive_id_type": "chat_id",
                "receive_id": chat_id,
                "page_size": limit,
                "sort_type": "ByCreateTimeDesc",
            },
            headers={"Authorization": "Bearer " + token},
            timeout=10,
        )
        data = r.json()
        items = []
        if data.get("code") == 0:
            items = data.get("data", {}).get("items", [])
    except Exception as e:
        logger.warning("Feishu chat history fetch failed: %s", str(e)[:100])
        return ""

    if not items:
        return ""

    lines = []
    for msg in reversed(items):
        sender_info = msg.get("sender", {}) or {}
        sender_id = str(sender_info.get("id", "unknown"))
        sender_name = sender_info.get("name", "") or ""

        content_str = msg.get("body", {}).get("content", "{}")
        try:
            content_obj = json.loads(content_str)
            text = content_obj.get("text", "")
            if not text:
                elements = content_obj.get("elements", [])
                text = "".join(
                    el.get("text", "") if isinstance(el, dict) else str(el)
                    for el in elements
                )
        except (json.JSONDecodeError, TypeError):
            text = str(content_str)

        if not text.strip():
            continue

        # ── Agent-aware role labeling ──
        # sender_id == this bot's app_id → THIS agent's own past messages
        # sender_id starts with "cli_" but ≠ app_id → ANOTHER bot → STRIP content completely
        # otherwise → real user
        if sender_id == app_id:
            role = "我"
            lines.append("{}: {}".format(role, text[:500]))
        elif sender_id.startswith("cli_"):
            # 其他 Bot 的消息：不透露任何内容，防止跨 Agent 污染
            pass  # 完全跳过，不加入上下文
        else:
            role = "用户"
            lines.append("{}: {}".format(role, text[:500]))

    return "\n".join(lines)


def _upload_file_to_feishu(app_id, app_secret, file_path, file_name, duration=None):
    """Upload file to Feishu and return file_key. Supports doc/pdf/xlsx/pptx/image."""
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        return None
    ext = os.path.splitext(file_name)[1].lower()
    type_map = {
        ".xlsx": "xlsx", ".xls": "xlsx", ".xlsm": "xlsx",
        ".docx": "docx", ".doc": "docx",
        ".pptx": "pptx", ".ppt": "pptx",
        ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image",
        ".csv": "csv", ".txt": "txt",
        ".html": "stream", ".htm": "stream",
    }
    file_type = type_map.get(ext, "stream")
    try:
        file_size = os.path.getsize(file_path)
        with open(file_path, "rb") as f:
            r = requests.post(
                "https://open.feishu.cn/open-apis/im/v1/files",
                headers={"Authorization": "Bearer " + token},
                files={"file": (file_name, f, "application/octet-stream")},
                data={"file_type": file_type, "file_name": file_name},
                timeout=60,
            )
        data = r.json()
        if data.get("code") == 0:
            return data.get("data", {}).get("file_key", "")
        logger.error("Feishu file upload failed: %s", data.get("msg", ""))
        return None
    except Exception as e:
        logger.error("Feishu file upload error: %s", str(e)[:200])
        return None

def _send_file(app_id, app_secret, chat_id, file_path, file_name=""):
    """Send a file with the same rate-limit protection used for text replies."""
    if not file_name:
        file_name = os.path.basename(file_path)
    file_key = _upload_file_to_feishu(app_id, app_secret, file_path, file_name)
    if not file_key:
        return False

    last_code = None
    for attempt in range(_RATE_LIMIT_RETRIES + 1):
        wait = _check_send_rate(app_id)
        if wait > 0:
            _time.sleep(wait)

        token = _get_tenant_token(app_id, app_secret)
        if not token:
            logger.error("Feishu file send skipped: unable to obtain tenant token")
            return False
        try:
            r = requests.post(
                "https://open.feishu.cn/open-apis/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                json={
                    "receive_id": chat_id,
                    "msg_type": "file",
                    "content": json.dumps({"file_key": file_key}, ensure_ascii=False),
                },
                timeout=20,
            )
            data = r.json()
            code = data.get("code", -1)
            last_code = code
            if code == 0:
                _record_send(app_id)
                logger.info("Feishu file sent: %s", file_name)
                return True

            message = data.get("msg", "")
            if code in _FEISHU_RATE_LIMIT_CODES and attempt < _RATE_LIMIT_RETRIES:
                delay = min(_RATE_LIMIT_BASE_DELAY * (2 ** attempt), 30.0)
                logger.warning(
                    "Feishu file rate-limited code=%s msg=%s (attempt %d/%d), retry in %.1fs",
                    code, message, attempt + 1, 1 + _RATE_LIMIT_RETRIES, delay,
                )
                _token_store.pop(f"{app_id}:{app_secret[:8]}", None)
                _time.sleep(delay)
                continue

            logger.error("Feishu file send failed: code=%s msg=%s", code, message)
            return False
        except Exception as exc:
            logger.error(
                "Feishu file send error (attempt %d/%d): %s",
                attempt + 1, 1 + _RATE_LIMIT_RETRIES, str(exc)[:200],
            )
            if attempt < _RATE_LIMIT_RETRIES:
                _time.sleep(min(_RATE_LIMIT_BASE_DELAY * (2 ** attempt), 10.0))
                continue

    logger.error("Feishu file send FAILED after all retries | last_code=%s", last_code)
    return False

def _send_message(app_id, app_secret, chat_id, content, msg_type="text", card=None):
    """Send message to Feishu chat with rate-limit retry + backoff.

    Retries on Feishu rate limit errors (9499, 99991400-402).
    Returns True on success, False on failure.
    """
    # Pre-flight rate check
    wait = _check_send_rate(app_id)
    if wait > 0:
        _time.sleep(wait)

    last_code = -1
    for attempt in range(1 + _RATE_LIMIT_RETRIES):  # 1 initial + N retries
        token = _get_tenant_token(app_id, app_secret)
        if not token:
            logger.error("Feishu: cannot get tenant token for %s (attempt %d/%d)",
                        app_id, attempt + 1, 1 + _RATE_LIMIT_RETRIES)
            if attempt < _RATE_LIMIT_RETRIES:
                _time.sleep(2)
                continue
            return False

        try:
            if msg_type == "interactive" and card:
                msg_body = {"msg_type": "interactive", "content": json.dumps(card, ensure_ascii=False)}
            elif msg_type == "post":
                msg_body = {"msg_type": "post", "content": json.dumps(content, ensure_ascii=False)}
            else:
                msg_body = {
                    "msg_type": "text",
                    "content": json.dumps({"text": str(content)[:4000]}, ensure_ascii=False),
                }
            r = requests.post(
                "https://open.feishu.cn/open-apis/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                json={"receive_id": chat_id, **msg_body},
                timeout=10,
            )
            data = r.json()
            code = data.get("code", -1)
            last_code = code

            if code == 0:
                _record_send(app_id)
                return True

            msg = data.get("msg", "")

            # Rate limit → retry with exponential backoff
            if code in _FEISHU_RATE_LIMIT_CODES:
                delay = min(_RATE_LIMIT_BASE_DELAY * (2 ** attempt), 30.0)
                logger.warning(
                    "Feishu rate-limited code=%s msg=%s (attempt %d/%d), retry in %.1fs",
                    code, msg, attempt + 1, 1 + _RATE_LIMIT_RETRIES, delay,
                )
                _time.sleep(delay)
                # Refresh token cache on rate limit (token may have been invalidated)
                _token_store.pop(f"{app_id}:{app_secret[:8]}", None)
                continue

            # Non-retryable error
            logger.error("Feishu send failed: code=%s msg=%s", code, msg)
            return False

        except Exception as e:
            logger.error("Feishu send error (attempt %d/%d): %s",
                        attempt + 1, 1 + _RATE_LIMIT_RETRIES, str(e)[:200])
            if attempt < _RATE_LIMIT_RETRIES:
                _time.sleep(min(_RATE_LIMIT_BASE_DELAY * (2 ** attempt), 10.0))
                continue
            return False

    logger.error("Feishu send FAILED after all retries | last_code=%s", last_code)
    return False


def _extract_title(text: str) -> str:
    """Extract a short readable task label from text (for fallback notifications)."""
    clean = text.strip()
    if not clean:
        return "处理请求"
    # Take first 60 chars, avoiding mid-character cuts in CJK
    label = clean[:60]
    if len(clean) > 60:
        label += "..."
    return label


def _contains_rich_content(text: str) -> bool:
    """Check if text contains formatting that would benefit from post (rich text) display."""
    return bool(
        re.search(r"```[\s\S]*?```", text)
        or re.search(r"^\s*[-*]\s", text, re.MULTILINE)
        or re.search(r"^\s*\d+[.)]\s", text, re.MULTILINE)
        or re.search(r"https?://\S+", text)
        or len(text.split("\n")) > 5
    )


def _auto_send(app_id, app_secret, chat_id, content):
    """Auto-select best message type based on content."""
    if _contains_rich_content(content):
        lines = content.split("\n")
        sections: list[dict[str, str]] = [{"heading": "", "content": "\n".join(lines[:80])}]
        from app.services.feishu_card_builder import FeishuCardBuilder
        post_content = FeishuCardBuilder.build_post_message("Hermes 回复", sections)
        return _send_message(app_id, app_secret, chat_id, post_content, msg_type="post")
    return _send_message(app_id, app_secret, chat_id, content)


def _auto_send_safe(app_id, app_secret, chat_id, content, task_context: str = ""):
    """Send reply with safety net: on failure, notify user about truncation.

    If the main reply cannot be delivered (rate limiting, etc.), this sends
    a fallback message explaining the truncation and advising to contact admin.
    """
    ok = _auto_send(app_id, app_secret, chat_id, content)
    if ok:
        return True

    # ── Main reply failed → send fallback truncation notice ──
    logger.warning(
        "Main reply send FAILED for chat=%s (len=%d), attempting fallback notification...",
        chat_id[-10:] if chat_id else '?', len(str(content)),
    )
    # Wait for rate limit cooldown
    _time.sleep(5.0)

    ctx = ("任务: " + task_context[:60]) if task_context else "上一个任务"
    fallback = (
        "⚠️ **任务中断通知**\n\n"
        + ctx + "的回复未能送达（服务暂时不可用）。\n\n"
        "可能原因：\n"
        "· 飞书API限流 — 请稍等 1-2 分钟后重试\n"
        "· 服务网络异常 — 请检查网络后重试\n"
        "· 消息格式异常 — 请换一种方式描述需求\n\n"
        "如问题持续出现，请联系管理员排查飞书应用状态。\n\n"
        "对此造成的不便深表歉意。"
    )

    fb_ok = _send_message(app_id, app_secret, chat_id, fallback)
    if not fb_ok:
        logger.error(
            "CRITICAL: Fallback notification also failed for chat=%s",
            chat_id[-10:] if chat_id else '?',
        )
    return False


def _download_file(app_id, app_secret, message_id, file_key):
    """Download file from Feishu by message_id + file_key.

    Timeout increased to 120s for large files (70MB+ PDFs take ~50-90s on Feishu CDN).
    """
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        logger.error("Feishu file download: cannot get tenant token")
        return None
    try:
        url = (
            "https://open.feishu.cn/open-apis/im/v1/messages/"
            + message_id + "/resources/" + file_key
        )
        r = requests.get(
            url,
            params={"type": "file"},
            headers={"Authorization": "Bearer " + token},
            timeout=120,  # was 30 — too short for 60MB+ files
        )
        ct = r.headers.get("Content-Type", "")
        if "json" in ct:
            data = r.json()
            code = data.get("code", -1)
            msg = data.get("msg", "")
            if code != 0:
                logger.error(
                    "Feishu file download API error: code=%s msg=%s", code, msg,
                )
            redirect_url = data.get("data", {}).get("url", "")
            if redirect_url:
                logger.info(
                    "Feishu file download redirect | message_id=%s",
                    message_id[-20:] if message_id else '?',
                )
                fr = requests.get(redirect_url, timeout=120)
                return fr.content
            return None
        logger.info(
            "Feishu file download OK: size=%d message_id=%s",
            len(r.content), message_id[-20:] if message_id else '?',
        )
        return r.content
    except requests.exceptions.Timeout:
        logger.error(
            "Feishu file download TIMEOUT: message_id=%s file_key=%s (file too large?)",
            message_id[-20:] if message_id else '?', file_key[-20:] if file_key else '?',
        )
        return None
    except Exception as e:
        logger.error("Feishu file download err: %s", str(e)[:200])
        return None


def _download_image(app_id, app_secret, image_key):
    """Download image from Feishu by image_key."""
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        return None
    try:
        r = requests.get(
            "https://open.feishu.cn/open-apis/im/v1/images/" + image_key,
            headers={"Authorization": "Bearer " + token},
            timeout=30,
        )
        return r.content
    except Exception as e:
        logger.error("Feishu image download err: %s", str(e)[:200])
        return None


def _extract_text(file_path, file_name=""):
    """Extract text content from uploaded files (universal - all agents use this)."""
    try:
        from app.services.document_parser import extract_text_from_file
        result = extract_text_from_file(file_path)
        if result and len(result) > 10:
            return result
        return "(文件内容为空或无法识别)"
    except ImportError:
        pass
    except Exception as e:
        logger.warning("extract_text failed for %s: %s", file_name, str(e)[:100])
    return "(无法识别该文件格式)"


def _get_or_create_admin_user(session) -> User:
    """Get admin user for Feishu Hermes calls (shared identity)."""
    from sqlmodel import select
    user = session.exec(select(User).where(User.username == "admin")).first()
    return user


# Long task tracking
_USER_LONG_TASKS: dict[str, str] = {}  # union_id → task_id

_OUTPUT_DIR = "/var/www/GuankuLLM/backend/output"

# Long content HTML threshold
_HTML_LENGTH_THRESHOLD = 3000


def _save_and_send_as_html(reply: str, config, chat_id, title_hint: str = "") -> str:
    """Save long reply as HTML file and upload to Feishu. Returns summary text."""
    import time as _t

    safe_title = title_hint[:40].replace("\n", " ").replace("/", "-").replace("\\", "-").strip()
    if not safe_title:
        safe_title = "AI生成内容"
    ts = _t.strftime("%Y%m%d-%H%M%S")
    file_name = f"{safe_title}_{ts}.html"
    file_path = os.path.join(_OUTPUT_DIR, file_name)
    os.makedirs(_OUTPUT_DIR, exist_ok=True)

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{safe_title}</title>
<style>
  body {{ font-family: 'PingFang SC', 'Microsoft YaHei', sans-serif; max-width: 900px; margin: 0 auto; padding: 40px 20px; color: #1a1a1a; line-height: 1.8; }}
  h1 {{ font-size: 1.6em; border-bottom: 2px solid #2563eb; padding-bottom: 8px; margin-top: 32px; }}
  h2 {{ font-size: 1.3em; border-bottom: 1px solid #e5e7eb; padding-bottom: 6px; margin-top: 28px; }}
  h3 {{ font-size: 1.1em; margin-top: 24px; }}
  table {{ border-collapse: collapse; width: 100%; margin: 16px 0; }}
  th, td {{ border: 1px solid #d1d5db; padding: 8px 12px; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  strong {{ color: #1e40af; }}
  ul, ol {{ padding-left: 24px; }}
  li {{ margin: 4px 0; }}
  blockquote {{ border-left: 4px solid #2563eb; padding-left: 16px; color: #6b7280; margin: 16px 0; }}
  code {{ background: #f3f4f6; padding: 2px 6px; border-radius: 4px; font-size: 0.9em; }}
  pre {{ background: #1e293b; color: #e2e8f0; padding: 16px; border-radius: 8px; overflow-x: auto; }}
  .footer {{ margin-top: 40px; padding-top: 16px; border-top: 1px solid #e5e7eb; color: #9ca3af; font-size: 0.85em; }}
</style>
</head>
<body>
<pre style="white-space: pre-wrap; font-family: inherit; background: none; color: inherit; padding: 0;">{reply}</pre>
<div class="footer">
  <p>由 GuankuLLM 生成 | {ts}</p>
  <p> 将此 HTML 文件发给 <strong>执行秘书</strong>，即可生成 docx / pptx / pdf 等专业格式文件。</p>
</div>
</body>
</html>"""

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_doc)

    ok = _send_file(config.app_id, config.app_secret, chat_id, file_path, file_name)
    if ok:
        logger.info("Long reply sent as HTML: %s (%d chars)", file_name, len(reply))
        return (
            f"回复内容较长（{len(reply)} 字），已生成为 HTML 文件发送给你，内容完整无截断。\n\n"
            f" 如需 docx / pptx / pdf 等格式，请将此文件转发给 <b>执行秘书</b>，由它格式化输出。"
        )
    else:
        logger.warning("HTML file upload failed for %s, fallback to text", file_name)
        return reply


def _should_use_html(reply: str, found_paths: list) -> bool:
    """Check if reply should be sent as HTML file instead of text."""
    if found_paths:
        return False
    return len(reply) > _HTML_LENGTH_THRESHOLD


def _detect_files_and_clean_reply(reply: str) -> tuple:
    """Find all generated file paths in reply, strip from text, return (cleaned_reply, [paths]).

    Aggressively detects any file path pattern including:
    - FILE_WRITTEN: /path/file.ext (always trusted, no isfile check)
    - Any absolute path ending with known office file extensions
    - Chinese phrases like 文件已生成/保存至/输出到 + path
    """
    import re as _re_paths
    found_paths: list = []

    # Pattern 1: FILE_WRITTEN: /path/to/file.ext (agent contract — always trust)
    for m in _re_paths.finditer(r"FILE_WRITTEN:\s*([^\s\n\r,。，]+)", reply):
        p = m.group(1).strip().rstrip("。，,.")
        if p and p not in found_paths:
            found_paths.append(p)

    # Pattern 2: Catch-all — any absolute path with known office file extensions
    _ext_pat = r"docx|doc|xlsx|xls|pptx|ppt|pdf|html|csv|txt|png|jpg|jpeg"
    for m in _re_paths.finditer(
        rf"(/[^\s\n\r`\"',。，<>]+\.(?:{_ext_pat}))",
        reply, _re_paths.IGNORECASE,
    ):
        p = m.group(1).strip().rstrip("。，,`'\"")
        if p and p not in found_paths:
            found_paths.append(p)

    # Pattern 3: 文件已生成/保存/创建/写入/输出 → path
    for m in _re_paths.finditer(
        r"文件已(?:生成|保存|创建|写入|输出)[至在到：:\s]+`?`?\s*([^\s\n\r,。，]+\.\w{3,5})",
        reply,
    ):
        p = m.group(1).strip().rstrip("。，,`'\"")
        if p and os.path.isfile(p) and p not in found_paths:
            found_paths.append(p)

    # Pattern 4: 保存至/到/在 path
    for m in _re_paths.finditer(
        r"(?:保存|存放|写入|输出)[至在到]?[：:]\s*`?`?\s*([^\s\n\r,。，]+\.\w{3,5})",
        reply,
    ):
        p = m.group(1).strip().rstrip("。，,`'\"")
        if p and os.path.isfile(p) and p not in found_paths:
            found_paths.append(p)

    # Aggressively strip ALL file path mentions from reply text
    cleaned = reply
    for p in found_paths:
        cleaned = cleaned.replace(p, "")
    # Strip FILE_WRITTEN lines entirely
    cleaned = re.sub(r"\n?FILE_WRITTEN:\s*[^\n]+", "", cleaned)
    # Strip common Chinese path-mentioning phrases (whole line)
    cleaned = re.sub(
        r"\n?(?:文件已(?:生成|保存|创建|写入|输出)|(?:保存|存放|写入|输出)[至在到]?)[：:]?\s*[^\n]*\.\w{3,5}[^\n]*",
        "", cleaned,
    )
    cleaned = re.sub(r"\n?文件路径[：:]\s*[^\n]+", "", cleaned)
    # Collapse multiple blank lines
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = cleaned.strip()

    return cleaned, found_paths


def _send_detected_files(found_paths: list, config, chat_id) -> tuple:
    """Send all detected files via Feishu. Returns (sent_names, missing_names)."""
    sent_names = []
    missing_names = []
    for fp in found_paths:
        if not os.path.isfile(fp):
            missing_names.append(os.path.basename(fp))
            logger.warning("FILE_NOT_FOUND path=%s — agent claimed but file missing", fp)
            continue
        name = os.path.basename(fp)
        try:
            # Attempt to self-contain and validate Dashi PPT HTML before upload.
            # A validation failure must NOT block delivery — the file is still
            # a valid HTML deck that the user can open.
            if name.lower().endswith((".html", ".htm")):
                try:
                    from app.services.ppt_preview_delivery import prepare_ppt_html_attachment
                    prepare_ppt_html_attachment(fp)
                    logger.info(
                        "HTML upload gate passed | path=%s bytes=%d",
                        fp,
                        os.path.getsize(fp),
                    )
                except Exception as gate_err:
                    logger.warning(
                        "HTML upload gate skipped (non-blocking) | path=%s err=%s",
                        fp, str(gate_err)[:200],
                    )
            ok = _send_file(config.app_id, config.app_secret, chat_id, fp, name)
            if ok:
                sent_names.append(name)
                logger.info("Auto-sent file: %s", name)
            else:
                logger.warning("Failed to send file: %s", name)
                missing_names.append(name)
        except Exception as e:
            logger.error("File send exception for %s: %s", name, str(e)[:100])
            missing_names.append(name)
    return sent_names, missing_names


def _process_reply_files(reply: str, session, config, chat_id, calling_user) -> str:
    """Detect file paths in reply, strip them, send files, save to DB."""
    cleaned, paths = _detect_files_and_clean_reply(reply)
    # A path mentioned while analysing the user's upload is not a generated
    # deliverable.  Only an explicit FILE_WRITTEN declaration is eligible for
    # sending or saving, and only from the executive secretary.
    # Use the SAME character class as _detect_files_and_clean_reply Pattern 1
    # so that the cross-reference never rejects a path because of trailing text.
    declared_paths = {
        os.path.realpath(match.group(1).strip().strip("`").rstrip("。，,."))
        for match in re.finditer(r"(?m)^\s*FILE_WRITTEN:\s*([^\s\r\n,。，]+)", reply or "")
    }
    if config.agent_key == "executive_secretary":
        paths = [path for path in paths if os.path.realpath(path) in declared_paths]
    else:
        # Non-secretary agents may deliver only .md files in this conversation.
        paths = [
            path for path in paths
            if os.path.realpath(path) in declared_paths
            and path.lower().endswith(".md")
        ]
    if not paths:
        return cleaned

    sent, missing = _send_detected_files(paths, config, chat_id)
    if sent and not (len(sent) == 1 and sent[0].lower().endswith((".html", ".htm"))):
        cleaned += "\n\n📎 已发送文件：" + "、".join(sent)
    if missing:
        cleaned += "\n\n⚠️ 文件生成失败（未找到），请重试"

    for fp in paths:
        if not os.path.isfile(fp):
            continue
        try:
            from app.models.generated_file import GeneratedFile
            from app.services.generated_file_service import GeneratedFileService
            ext = os.path.splitext(fp)[1].lower().lstrip(".")
            name = os.path.basename(fp)
            existing = session.exec(select(GeneratedFile).where(
                GeneratedFile.user_id == calling_user.id,
                GeneratedFile.generated_path == fp,
            )).first()
            generated_file = existing
            if generated_file is None:
                if config.agent_key == "executive_secretary":
                    # Secretary files go through the full governance pipeline.
                    generated_file = GeneratedFileService.auto_save(
                        user_id=calling_user.id,
                        title=name,
                        content_text=cleaned,
                        source_module="hermes_file",
                        generated_path=fp,
                        generated_format=ext,
                        agent_key=config.agent_key,
                    )
                else:
                    # Non-secretary .md files are sent but NOT saved to "我的文件".
                    # Only the executive secretary writes to the system file library.
                    generated_file = None
            if generated_file and config.agent_key == "executive_secretary":
                from app.services.document_governance_service import SecretaryDocumentWorkflow

                SecretaryDocumentWorkflow.register_delivery(
                    session, calling_user, generated_file, reply,
                )
            if generated_file:
                logger.info(
                    "Governed generated file saved | user=%s agent=%s path=%s",
                    calling_user.username, config.agent_key, fp,
                )
        except Exception as gf_err:
            logger.error("GeneratedFile save failed: %s", str(gf_err)[:200])

    return cleaned


def _handle_long_task_if_pending(reply: str, session, config, chat_id, calling_user, union_id: str) -> None:
    """Register completion callback for long-running tasks."""
    import re as _re_lt
    m = _re_lt.search(r"\[任务ID:\s*([a-f0-9]+)\]", reply)
    if not m:
        return
    task_id = m.group(1)
    user_key = union_id or str(chat_id[-12:])
    _USER_LONG_TASKS[user_key] = task_id

    from app.services.unified_hermes_service import (
        register_completion_callback, start_completion_poller,
    )

    def _deliver_result(tid: str, result_text: str) -> None:
        """Deliver completed/timed-out task result to Feishu with safe-send fallback."""
        try:
            is_timeout = "超时" in result_text or "自动终止" in result_text
            cleaned, paths = _detect_files_and_clean_reply(result_text)
            task_label = ("长任务" + ("超时" if is_timeout else "完成"))

            sent, missing = _send_detected_files(paths, config, chat_id) if paths else ([], [])

            if is_timeout:
                _auto_send_safe(config.app_id, config.app_secret, chat_id,
                              result_text, task_label)
            elif missing:
                _auto_send_safe(
                    config.app_id,
                    config.app_secret,
                    chat_id,
                    "\u4efb\u52a1\u5df2\u5b8c\u6210\uff0c\u4f46\u9644\u4ef6\u53d1\u9001\u5931\u8d25\uff1a{}\u3002\u6587\u4ef6\u5df2\u4fdd\u5b58\u5728\u201c\u6211\u7684\u6587\u4ef6\u201d\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5\u6216\u8054\u7cfb\u7ba1\u7406\u5458\u3002".format("\u3001".join(missing)),
                    task_label,
                )
            elif paths and all(path.lower().endswith((".html", ".htm")) for path in paths):
                _auto_send_safe(config.app_id, config.app_secret, chat_id,
                              cleaned.strip() or "任务已完成！", task_label)
            elif _should_use_html(cleaned, paths):
                title_hint = cleaned[:80].strip()
                summary = _save_and_send_as_html(cleaned, config, chat_id, title_hint)
                _auto_send_safe(config.app_id, config.app_secret, chat_id,
                              " 任务已完成！\n\n" + summary, task_label)
            else:
                msg = " 任务已完成！\n\n" + cleaned[:4000]
                _auto_send_safe(config.app_id, config.app_secret, chat_id, msg, task_label)

            _USER_LONG_TASKS.pop(user_key, None)
        except Exception as _e:
            logger.error("Long task delivery err: %s", str(_e)[:200])

    register_completion_callback(task_id, _deliver_result)
    start_completion_poller(task_id)
    logger.info(
        "Long task registered | task=%s user=%s agent=%s",
        task_id, user_key, config.agent_key,
    )


def _check_and_report_progress(session, config, chat_id, calling_user, union_id: str = "") -> None:
    """Handle progress check commands."""
    from app.services.unified_hermes_service import check_long_task, _LONG_TASKS

    user_key = union_id or str(chat_id[-12:])
    task_id = ""
    for candidate_key in (union_id, str(chat_id[-12:]), str(chat_id)):
        if not candidate_key:
            continue
        tid = _USER_LONG_TASKS.get(candidate_key, "")
        if tid:
            task_id = tid
            break

    if not task_id:
        from app.services.unified_hermes_service import _LONG_TASKS_LOCK
        with _LONG_TASKS_LOCK:
            items_snapshot = list(_LONG_TASKS.items())
        for tid, task in items_snapshot:
            tag = task.get("feishu_user_tag", "")
            if tag and any(
                k and (tag == k or tag.endswith(k[-20:]) or k.endswith(tag[-20:]))
                for k in (union_id, str(chat_id[-12:]), str(chat_id)) if k
            ):
                task_id = tid
                _USER_LONG_TASKS[union_id or str(chat_id[-12:])] = tid
                break

    if not task_id:
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "当前没有正在处理的任务。")
        return

    info = check_long_task(task_id)
    if info["status"] == "running":
        elapsed = info["elapsed_sec"]
        mins = elapsed // 60
        secs = elapsed % 60
        time_str = "{}分{}秒".format(mins, secs) if mins else "{}秒".format(secs)
        _auto_send(config.app_id, config.app_secret, chat_id,
                   " 任务仍在处理中，已运行{}。完成后结果将自动发送。".format(time_str))
    elif info["status"] == "done":
        result_text = info["reply"] or ""
        cleaned, paths = _detect_files_and_clean_reply(result_text)
        sent, _ = _send_detected_files(paths, config, chat_id)
        html_only = bool(sent) and all(name.lower().endswith((".html", ".htm")) for name in sent)
        if sent and not html_only:
            cleaned += "\n\n 已发送文件：" + "、".join(sent)
        message = (cleaned.strip() or "任务已完成！") if html_only else " 任务已完成！结果如下：\n\n" + cleaned[:4000]
        _auto_send(config.app_id, config.app_secret, chat_id, message)
        _USER_LONG_TASKS.pop(user_key, None)
    elif info["status"] == "error":
        _auto_send(config.app_id, config.app_secret, chat_id,
                   " 任务处理异常：" + (info["reply"] or "未知错误"))
        _USER_LONG_TASKS.pop(user_key, None)
    else:
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "未找到该任务，可能已过期。请重新发送请求。")


# --- Public handlers ---

def _resolve_feishu_user(session, union_id):
    """Resolve system user from Feishu union_id."""
    if not union_id:
        return None, False
    from sqlmodel import select as _sel
    from app.models.feishu import FeishuUserBinding
    from app.models.user import User as _U, UserRole as _UR
    binding = session.exec(
        _sel(FeishuUserBinding).where(
            FeishuUserBinding.feishu_union_id == union_id,
            FeishuUserBinding.is_active == True,
        )
    ).first()
    if not binding or not binding.system_user_id:
        return None, False
    u = session.get(_U, binding.system_user_id)
    if not u or not u.is_active:
        return None, False
    return u, (u.role == _UR.ADMIN)


def _parse_secretary_schedule_request(content: str):
    """Recognise a direct Feishu request such as a tomorrow-morning meeting."""
    text = (content or "").strip()
    query_words = ("\u67e5\u8be2", "\u67e5\u770b", "\u6211\u7684\u65e5\u7a0b", "\u65e5\u7a0b\u5217\u8868")
    creation_words = (
        "\u63d0\u9192", "\u5b89\u6392", "\u53c2\u52a0", "\u51fa\u5e2d",
        "\u5f00\u4f1a", "\u4f1a\u8bae", "\u4f8b\u4f1a",
    )
    if not text or any(word in text for word in query_words):
        return None
    if not any(word in text for word in creation_words):
        return None

    date_match = re.search(r"(\d{4})[\u5e74\-/](\d{1,2})[\u6708\-/](\d{1,2})\u65e5?", text)
    base_date = datetime.now().date()
    if date_match:
        try:
            base_date = datetime(
                int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3))
            ).date()
        except ValueError:
            return None
    elif "\u660e\u5929" in text:
        base_date += timedelta(days=1)
    elif "\u540e\u5929" in text:
        base_date += timedelta(days=2)

    time_match = re.search(r"(\u4e0a\u5348|\u65e9\u4e0a|\u4e2d\u5348|\u4e0b\u5348|\u665a\u4e0a)?\s*(\d{1,2})(?:\u70b9|\u65f6|:)(\d{1,2})?", text)
    if not time_match:
        return None
    period, hour_text, minute_text = time_match.groups()
    hour, minute = int(hour_text), int(minute_text or 0)
    if period in {"\u4e0b\u5348", "\u665a\u4e0a"} and hour < 12:
        hour += 12
    if period == "\u4e2d\u5348" and hour < 11:
        hour += 12
    if hour > 23 or minute > 59:
        return None

    occurrence = datetime.combine(base_date, datetime.min.time()).replace(hour=hour, minute=minute)
    name_match = re.search(r"(?:\u53c2\u52a0|\u51fa\u5e2d)(.+?)(?:[\u3002\uff01!\uff0c,\uff1b;]|$)", text)
    if name_match:
        name = name_match.group(1).strip()
    else:
        name = re.sub(r"^(\u8bf7)?\u63d0\u9192\u6211", "", text)
        name = re.sub(
            r"(\u4eca\u5929|\u660e\u5929|\u540e\u5929|\u4e0a\u5348|\u65e9\u4e0a|\u4e2d\u5348|\u4e0b\u5348|\u665a\u4e0a|\d{1,2}(?:\u70b9|\u65f6|:)(?:\d{1,2})?)+",
            "",
            name,
        )
        name = re.sub(r"^(\u53c2\u52a0|\u51fa\u5e2d|\u5b89\u6392|\u521b\u5efa\u65e5\u7a0b|\u65b0\u5efa\u65e5\u7a0b)", "", name)
        name = name.strip(" \uff0c,\u3002\uff1b;\uff1a:")
    return occurrence, (name or "\u4f1a\u8bae\u65e5\u7a0b")[:100]


def _create_secretary_schedule_and_reminder(session, current_user, occurrence: datetime, name: str) -> str:
    """Create the schedule plus one executive-secretary reminder 30 minutes before it."""
    from sqlmodel import select
    from app.models.schedule import Schedule
    from app.models.feishu_push import FeishuPushSubscription

    occurrence_label = occurrence.strftime("%Y年%m月%d日 %H:%M")
    schedule = Schedule(
        name=name,
        description=f"\u7531\u6267\u884c\u79d8\u4e66\u6839\u636e\u98de\u4e66\u6307\u4ee4\u521b\u5efa\uff1a{name}",
        schedule_date=occurrence.date(),
        scheduled_at=occurrence,
        type="normal",
        creator_id=current_user.id,
        creator_name=current_user.full_name or current_user.username,
        source="feishu",
    )
    session.add(schedule)
    session.flush()

    reminder_time = occurrence - timedelta(minutes=30)
    bot = session.exec(
        select(FeishuBotConfig).where(
            FeishuBotConfig.agent_key == "executive_secretary",
            FeishuBotConfig.is_enabled == True,
        )
    ).first()
    if not bot:
        session.rollback()
        return "\u65e5\u7a0b\u672a\u521b\u5efa\uff1a\u6267\u884c\u79d8\u4e66\u672a\u914d\u7f6e\u6216\u672a\u542f\u7528\u3002"

    if reminder_time <= datetime.now():
        session.commit()
        return (
            f"\u65e5\u7a0b\u5df2\u521b\u5efa\uff1a{occurrence_label} {name}\u3002"
            "\u63d0\u9192\u65f6\u95f4\u5df2\u8fc7\uff0c\u672a\u521b\u5efa\u81ea\u52a8\u63d0\u9192\u3002"
        )

    subscription = FeishuPushSubscription(
        user_id=current_user.id,
        bot_id=bot.id,
        template_type="schedule_reminder",
        frequency="custom",
        cron_expression=(
            f"{reminder_time.minute} {reminder_time.hour} "
            f"{reminder_time.day} {reminder_time.month} *"
        ),
        target_schedule_id=schedule.id,
        custom_prompt=f"\u63d0\u9192\u60a8\uff1a{occurrence_label} \u53c2\u52a0{name}",
    )
    session.add(subscription)
    session.commit()
    return (
        f"\u65e5\u7a0b\u5df2\u521b\u5efa\uff1a{occurrence_label} {name}\u3002\n"
        f"\u6267\u884c\u79d8\u4e66\u5c06\u5728 {reminder_time.strftime('%Y年%m月%d日 %H:%M')} \u5411\u60a8\u53d1\u9001\u63d0\u9192\u3002"
    )


def _daily_log_date_from_text(content: str):
    today = datetime.now().date()
    if "昨天" in content:
        return today - timedelta(days=1)
    if "前天" in content:
        return today - timedelta(days=2)
    return today


def _find_log_subject_user(session, content: str, current_user):
    """Find an explicitly named user only; no name means the caller themself."""
    from sqlmodel import select
    from app.models.user import User

    users = session.exec(select(User).where(User.is_active == True)).all()
    names = sorted(
        (user for user in users if user.full_name and user.full_name in content),
        key=lambda user: len(user.full_name or ""),
        reverse=True,
    )
    return names[0] if names else current_user


def _resolve_daily_log_scope(session, current_user, content: str):
    """Choose a log scope only from a project explicitly named by the user."""
    from app.services.daily_log_service import assigned_projects

    text = (content or "").strip()
    selected_project = next(
        (project for project in assigned_projects(session, current_user) if project.name and project.name in text),
        None,
    )
    if selected_project:
        return "project", selected_project.id, selected_project.name
    return "department", None, None


def _upsert_daily_log_draft(session, current_user, content: str = ""):
    """Store a Feishu log proposal without creating a formal daily log."""
    from sqlmodel import select
    from app.models.daily_log import DailyLogDraft

    today = datetime.now().date()
    draft = session.exec(
        select(DailyLogDraft).where(DailyLogDraft.user_id == current_user.id)
    ).first()
    if draft and draft.draft_date != today:
        draft.draft_date = today
        draft.content = ""
        draft.log_type = "department"
        draft.project_id = None
        draft.project_name = None

    proposal = (content or "").strip(" \n：:，,。")
    if not draft:
        draft = DailyLogDraft(user_id=current_user.id, draft_date=today)

    if proposal:
        draft.content = f"{draft.content}\n{proposal}".strip() if draft.content else proposal
        log_type, project_id, project_name = _resolve_daily_log_scope(
            session, current_user, draft.content
        )
        draft.log_type = log_type
        draft.project_id = project_id
        draft.project_name = project_name

    draft.updated_at = datetime.now()
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft


def _format_daily_log_draft(session, current_user, draft, include_agenda: bool = True) -> str:
    from app.services.daily_log_service import format_schedules_for_reminder, today_schedule_items

    agenda = format_schedules_for_reminder(today_schedule_items(session, current_user.id))
    scope = draft.project_name if draft.log_type == "project" else (current_user.department or "当前部门")
    proposal = draft.content or "（尚未填写工作内容）"
    lines = [
        "我已为您建立今日日志草稿，尚未保存。",
        f"- 日志范围：{'项目日志' if draft.log_type == 'project' else '部门日志'}｜{scope}",
        f"- 草稿内容：{proposal}",
    ]
    if include_agenda:
        lines.extend(["", "根据日程信息，您今日的日程主要有：", agenda])
    lines.extend([
        "", "请继续补充或修改工作内容；确认无误后，请回复“确认提交”或“确认保存”。",
        "收到明确确认前，我不会将草稿写入日志库。",
    ])
    return "\n".join(lines)


def _secretary_save_daily_log(
    session,
    current_user,
    content: str,
    log_type: str = "department",
    project_id=None,
) -> str:
    """Persist an explicitly confirmed Feishu daily-log draft."""
    from sqlmodel import select
    from app.models.daily_log import DailyLog, DailyLogDraft
    from app.services.daily_log_service import create_daily_log, update_daily_log

    text = (content or "").strip(" \n：:，,。")
    if not text:
        return "日志草稿尚未包含工作内容，请先补充后再确认提交。"

    selected_project = session.get(Project, project_id) if log_type == "project" and project_id else None
    if log_type == "project" and not selected_project:
        return "日志草稿中的项目已失效，请重新说“我要写日志”后补充项目和工作内容。"
    try:
        log = create_daily_log(
            session=session,
            current_user=current_user,
            log_type=log_type,
            project_id=selected_project.id if selected_project else None,
            content=text,
            source="feishu",
        )
        outcome = "已完成项目日志填写" if selected_project else "已完成部门日志填写"
    except ValueError as exc:
        # Treat a later Feishu update as another entry in today's same log.
        if "已提交" not in str(exc):
            return f"日志未能保存：{exc}"
        stmt = select(DailyLog).where(
            DailyLog.user_id == current_user.id,
            DailyLog.log_date == datetime.now().date(),
            DailyLog.log_type == log_type,
        )
        if selected_project:
            stmt = stmt.where(DailyLog.project_id == selected_project.id)
        else:
            stmt = stmt.where(DailyLog.department == current_user.department)
        existing = session.exec(stmt).first()
        if not existing:
            return f"日志未能保存：{exc}"
        try:
            log = update_daily_log(session, existing, current_user, f"{existing.content}\n{text}")
            outcome = "已补充到今日已有日志"
        except (ValueError, PermissionError) as update_exc:
            return f"日志未能保存：{update_exc}"
    except PermissionError as exc:
        return f"日志未能保存：{exc}"

    draft = session.exec(
        select(DailyLogDraft).where(DailyLogDraft.user_id == current_user.id)
    ).first()
    if draft:
        session.delete(draft)
        session.commit()
    scope = log.project_name if log.log_type == "project" else (log.department or "当前部门")
    return f"{outcome}。\n- 日期：{log.log_date}\n- 范围：{scope}\n- 内容：{log.content}"


def _handle_secretary_daily_log(session, current_user, content: str):
    """Handle executive-secretary daily-log drafting and permission-aware reads."""
    from sqlmodel import select
    from app.models.daily_log import DailyLog, DailyLogDraft
    from app.services.daily_log_service import (
        _visible_log_stmt,
        completion_summary,
        format_log_list,
        format_schedules_for_reminder,
        today_schedule_items,
    )

    text = (content or "").strip()
    if not text:
        return None

    if any(word in text for word in ("先不写日志", "暂不写日志", "不写日志")):
        draft = session.exec(
            select(DailyLogDraft).where(DailyLogDraft.user_id == current_user.id)
        ).first()
        if draft:
            session.delete(draft)
            session.commit()
        return "好的，已暂不填写今日日志。需要时直接对我说“帮我写日志”即可。"

    log_words = ("日志", "日报")
    is_log_message = any(word in text for word in log_words)
    status_words = ("填报情况", "多少人没有填", "多少人未填", "未填报", "未填写", "提交情况")
    if is_log_message and any(word in text for word in status_words):
        summary = completion_summary(session, current_user, _daily_log_date_from_text(text))
        missing = "、".join(user.full_name or user.username for user in summary["missing"]) or "无"
        return (
            f"{summary['date']} 日志填报情况：已填写 {summary['submitted']}/{summary['total']} 人。\n"
            f"未填写：{missing}"
        )

    view_words = ("查看", "查询", "看一下", "看看")
    if is_log_message and any(word in text for word in view_words):
        target_user = _find_log_subject_user(session, text, current_user)
        target_day = _daily_log_date_from_text(text)
        logs = session.exec(
            _visible_log_stmt(session, current_user)
            .where(DailyLog.user_id == target_user.id, DailyLog.log_date == target_day)
            .order_by(DailyLog.updated_at.desc())
        ).all()
        return format_log_list(logs, f"{target_user.full_name or target_user.username} 在 {target_day} 的日志：")

    draft = session.exec(
        select(DailyLogDraft).where(DailyLogDraft.user_id == current_user.id)
    ).first()
    if draft and draft.draft_date != datetime.now().date():
        session.delete(draft)
        session.commit()
        draft = None

    confirmation_markers = ("确认提交", "确认保存", "确认入库", "提交这份日志", "保存这份日志")
    normalized = text.strip(" \n：:，,。")
    is_confirmation = normalized == "确认" or any(marker in normalized for marker in confirmation_markers)
    if is_confirmation and draft:
        if not draft.content:
            return "日志草稿还没有工作内容。请先描述今天完成的事项，我会更新草稿后再请您确认。"
        return _secretary_save_daily_log(
            session,
            current_user,
            draft.content,
            log_type=draft.log_type,
            project_id=draft.project_id,
        )

    write_markers = (
        "帮我写今日日志", "帮我写日志", "帮我写日报", "我要写日志", "我想写日志",
        "我需要写日志", "填写日志", "写今日日志", "写日志", "写日报",
    )
    matched_marker = next((marker for marker in write_markers if marker in text), None)
    if matched_marker:
        remainder = text.split(matched_marker, 1)[1].strip(" ：:，,。")
        proposal = "" if remainder in {"日志", "日报", "今日日志"} else remainder
        draft = _upsert_daily_log_draft(session, current_user, proposal)
        return _format_daily_log_draft(session, current_user, draft, include_agenda=True)

    if draft and draft.draft_date == datetime.now().date():
        draft = _upsert_daily_log_draft(session, current_user, text)
        return _format_daily_log_draft(session, current_user, draft, include_agenda=False)
    return None


def handle_text_message(session, user, content, config, chat_id, union_id="", chat_type="p2p"):
    """Handle text message: sender identity routing + Hermes."""
    from app.services.unified_hermes_service import unified_hermes_chat

    if not content:
        _auto_send(config.app_id, config.app_secret, chat_id, "请输入文字内容。")
        return

    logger.info("Feishu text | agent=%s union=%s len=%d", config.agent_key, union_id[-12:] if union_id else '?', len(content))

    feishu_user, is_feishu_admin = _resolve_feishu_user(session, union_id)

    if config.agent_key == "admin":
        if not is_feishu_admin:
            _auto_send(config.app_id, config.app_secret, chat_id,
                       "权限不足：管理员 Agent 仅限系统管理员使用。")
            return
        calling_user = _get_or_create_admin_user(session)
    elif feishu_user and is_feishu_admin:
        calling_user = _get_or_create_admin_user(session)
    elif feishu_user:
        calling_user = feishu_user
    else:
        _auto_send(
            config.app_id, config.app_secret, chat_id,
            "当前飞书账号尚未绑定系统用户，暂不能访问项目、知识库或生成文件。请联系管理员在系统的「通道管理 - 飞书用户」中完成绑定后重试。",
        )
        return

    if calling_user is None:
        logger.error("Feishu handler: no valid user | agent=%s", config.agent_key)
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "系统用户配置异常，请联系管理员。")
        return

    if getattr(calling_user, "agent_access_configured", False) and not is_feishu_admin:
        try:
            allowed_agents = set(__import__("json").loads(calling_user.agent_access_json or "[]"))
        except Exception:
            allowed_agents = set()
        if config.agent_key not in allowed_agents:
            _auto_send(config.app_id, config.app_secret, chat_id,
                       "您当前权限不足，如需要权限请联系管理员。")
            return

    if config.agent_key == "executive_secretary":
        daily_log_reply = _handle_secretary_daily_log(session, calling_user, content)
        if daily_log_reply is not None:
            _auto_send(config.app_id, config.app_secret, chat_id, daily_log_reply)
            return

        creation = _parse_secretary_schedule_request(content)
        if creation:
            occurrence, schedule_name = creation
            _auto_send(
                config.app_id,
                config.app_secret,
                chat_id,
                _create_secretary_schedule_and_reminder(
                    session, calling_user, occurrence, schedule_name
                ),
            )
            return

    # The executive secretary queries the schedule system of record directly.
    # This covers natural phrasing such as "我今天的日程都有什么".
    if config.agent_key == "executive_secretary" and any(word in content for word in ("日程", "安排", "今天有什么")):
        from datetime import date
        from app.services.agent_service import list_my_schedules
        query_date = date.today().isoformat() if any(marker in content for marker in ("\u4eca\u65e5", "\u4eca\u5929")) else None
        _auto_send(config.app_id, config.app_secret, chat_id, list_my_schedules(query_date, session, calling_user))
        return

    # Progress check intercept
    progress_keywords = (
        "查看进度", "查询进度", "查询状态", "看进度", "查进度", "进度查询",
        "状态查询", "任务进度", "任务状态", "还在跑吗", "跑完了吗",
        "完成了没", "好了没", "好了吗", "check progress", "进度",
    )
    if any(content.strip().startswith(kw) or content.strip() == kw or content.strip().endswith(kw)
           for kw in progress_keywords):
        _check_and_report_progress(session, config, chat_id, calling_user, union_id)
        return

    _auto_send(config.app_id, config.app_secret, chat_id, "思考中...")

    # ── Context: Redis 窗口 + 向量召回 + 当前消息 ──
    from app.services.context_manager import assemble_context, add_assistant_reply
    feishu_history = assemble_context(
        tenant_key=config.app_id, chat_id=chat_id, open_id=union_id or "anon",
        current_message=content, user_id=calling_user.id,
        chat_type=chat_type, agent_key=config.agent_key,
    )
    effective_timeout = 180  # 给 Hermes MCP 初始化留足时间

    extra = ""
    if config.agent_key == "admin":
        extra = "你是管理员 Agent，拥有最高权限。可执行 hermes skills install/search 安装 Skills。"

    scene_tag = "[飞书群聊]" if chat_type == "group" else "[飞书单聊]"
    chat_context_note = "{} | 上下文来源: Redis窗口+向量召回 | Agent: {}".format(
        scene_tag, config.agent_key)

    reply = unified_hermes_chat(
        session=session, user=calling_user, message=content,
        agent_key=config.agent_key, channel="feishu", timeout=effective_timeout,
        feishu_history=feishu_history, skip_persistence=False,
        system_prompt_extra=(extra + "\n" + chat_context_note).strip(),
        feishu_user_tag=union_id,
    )

    # ── 将 Agent 回复写入 Redis 窗口 ──
    if reply and "任务仍在处理中" not in reply:
        try:
            add_assistant_reply(config.app_id, chat_id, union_id or "anon",
                                reply, chat_type)
        except Exception:
            pass

    _handle_long_task_if_pending(reply, session, config, chat_id, calling_user, union_id)

    # Bot discovery hints
    from app.services.lobster_client import AGENT_MAP
    from sqlmodel import select as _sel
    from app.models.feishu import FeishuBotConfig as _FBC
    redirect_kw = any(kw in reply for kw in ("联系", "负责"))
    if redirect_kw:
        all_bots = {b.agent_key: b.bot_name for b in
                    session.exec(_sel(_FBC).where(_FBC.is_enabled == True)).all()}
        found = []
        for ak in AGENT_MAP:
            if ak in ("admin", "risk_analyst", "quality_checker", "orchestrator"):
                continue
            if ak in reply and ak != config.agent_key:
                name = all_bots.get(ak) or AGENT_MAP.get(ak, ak)
                if name not in found:
                    found.append(name)
        if found:
            for name in found:
                reply += "\n\n 在飞书搜索栏输入「" + name + "」即可找到该 Bot"

    reply = _process_reply_files(reply, session, config, chat_id, calling_user)

    task_label = (content[:60] + "...") if len(content) > 60 else content
    if _should_use_html(reply, []):
        title_hint = reply[:80].strip()
        summary = _save_and_send_as_html(reply, config, chat_id, title_hint)
        _auto_send_safe(config.app_id, config.app_secret, chat_id, summary, task_label)
        return

    _auto_send_safe(config.app_id, config.app_secret, chat_id, reply, task_label)


def handle_file_message(session, user, file_key, file_name, config, chat_id, union_id="", chat_type="p2p", message_id=""):
    """收到文件：下载 → 提取内容 → 传给 Agent 真正理解 → Agent 回复确认。

    Agent 理解文件后才会回复用户，不再发送假的"已理解"消息。
    大文件截断到 MAX_EXTRACT_CHARS，二进制格式告知 Agent 可用库打开。
    """
    MAX_EXTRACT_CHARS = 20000  # ~5000 tokens

    if not file_key:
        _auto_send(config.app_id, config.app_secret, chat_id, "无法读取文件，请重试。")
        return

    if not message_id:
        logger.error("Feishu file message missing message_id, cannot download file_key=%s", file_key[-20:] if file_key else '?')
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "无法读取文件（缺少消息ID），请重试。")
        return

    data = _download_file(config.app_id, config.app_secret, message_id, file_key)
    if not data:
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "文件下载失败（最大 20MB），请重试。")
        return

    # Resolve identity before persisting the file. Group chat IDs are shared,
    # so using chat_id as the directory would mix different users' uploads.
    feishu_user, is_feishu_admin = _resolve_feishu_user(session, union_id)
    calling_user = feishu_user
    if not calling_user:
        _auto_send(
            config.app_id, config.app_secret, chat_id,
            "当前飞书账号尚未绑定系统用户，暂不能上传或处理文件。请联系管理员完成绑定后重试。",
        )
        return

    safe_name = os.path.basename(file_name).replace("\x00", "") or "upload"
    user_dir = os.path.join(_UPLOAD_BASE, "user_{}".format(calling_user.id), str(chat_id[-12:]))
    os.makedirs(user_dir, exist_ok=True)
    file_path = os.path.join(user_dir, file_key + "_" + safe_name)
    with open(file_path, "wb") as f:
        f.write(data)

    file_size_kb = len(data) // 1024
    logger.info("Feishu file saved | user=%s agent=%s file=%s size=%dkB path=%s",
                calling_user.id, config.agent_key, safe_name, file_size_kb, file_path)

    # ── 提取文本内容 ──
    extracted = _extract_text(file_path, file_name) or ""
    if len(extracted) > MAX_EXTRACT_CHARS:
        extracted = extracted[:MAX_EXTRACT_CHARS] + "\n\n[已截断，完整文件路径: {}]".format(file_path)

    can_read = bool(extracted and not extracted.startswith("(无法识别") and not extracted.startswith("(文件内容为空"))

    # ── 写入 Redis 上下文窗口 ──
    try:
        from app.services.context_manager import append_to_window
        append_to_window(config.app_id, chat_id, union_id or "anon",
                         "file", "FILE:{}:{}:{}:{}".format(
                             file_path, file_name, file_size_kb, extracted[:200]),
                         chat_type)
    except Exception:
        pass

    # ── 组装上下文 ──
    from app.services.context_manager import assemble_context
    feishu_history = assemble_context(
        tenant_key=config.app_id, chat_id=chat_id, open_id=union_id or "anon",
        current_message="", user_id=calling_user.id,
        chat_type=chat_type, agent_key=config.agent_key,
    )

    # ── 构建 Agent prompt：让 Agent 真正阅读文件 ──
    if can_read:
        agent_message = (
            "【系统通知】用户刚通过飞书发给你一个文件。\n"
            "文件名: {}\n文件大小: {}KB\n存储路径: {}\n\n"
            "以下是文件内容的文本提取（来源: document_parser）。"
            "请仔细阅读后回复用户，包含以下三点：\n"
            "1) 确认已收到并理解了文件\n"
            "2) 用2-3句话总结文件的核心内容\n"
            "3) 告知用户你可以对此文件做哪些操作\n\n"
            "【文件内容】\n{}"
        ).format(file_name, file_size_kb, file_path, extracted)
    else:
        agent_message = (
            "【系统通知】用户刚通过飞书发给你一个文件。\n"
            "文件名: {}\n文件大小: {}KB\n存储路径: {}\n\n"
            "该文件格式无法自动提取文本（{}）。\n"
            "请回复用户：1) 已收到文件 2) 说明无法自动预览"
            " 3) 告知用户你可以用 python-docx 等库读取文档内容，生成 PPT 请用 dashi-ppt 技能。"
        ).format(file_name, file_size_kb, file_path, extracted or "格式不支持")

    _auto_send(config.app_id, config.app_secret, chat_id, "正在读取文件内容...")

    effective_timeout = 120
    extra = ""
    if config.agent_key == "admin":
        extra = "你是管理员 Agent，拥有最高权限。"
    scene_tag = "[飞书群聊]" if chat_type == "group" else "[飞书单聊]"
    chat_context_note = "{} | Agent: {}".format(scene_tag, config.agent_key)

    from app.services.unified_hermes_service import unified_hermes_chat
    reply = unified_hermes_chat(
        session=session, user=calling_user, message=agent_message,
        agent_key=config.agent_key, channel="feishu", timeout=effective_timeout,
        feishu_history=feishu_history, skip_persistence=False,
        system_prompt_extra=(extra + "\n" + chat_context_note).strip(),
        feishu_user_tag=union_id,
    )

    if not reply or "任务仍在处理中" in reply:
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "文件已接收《" + file_name + "》（" + str(file_size_kb) + "KB），需要我做什么？")
        return

    # ── 写入 Agent 回复到上下文窗口 ──
    try:
        from app.services.context_manager import add_assistant_reply
        add_assistant_reply(config.app_id, chat_id, union_id or "anon", reply, chat_type)
    except Exception:
        pass

    reply = _process_reply_files(reply, session, config, chat_id, calling_user)

    task_label = _extract_title(file_name) if file_name else "文件处理"
    if _should_use_html(reply, []):
        title_hint = reply[:80].strip()
        summary = _save_and_send_as_html(reply, config, chat_id, title_hint)
        _auto_send_safe(config.app_id, config.app_secret, chat_id, summary, task_label)
        return

    _auto_send_safe(config.app_id, config.app_secret, chat_id, reply, task_label)


def handle_image_message(session, user, image_key, config, chat_id, union_id="", chat_type="p2p"):
    """Handle image message: download -> acknowledge."""
    if not image_key:
        _auto_send(config.app_id, config.app_secret, chat_id, "无法读取图片，请重试。")
        return

    _auto_send(config.app_id, config.app_secret, chat_id, "已收到图片，暂不支持 OCR 识别。")
