"""
feishu_event_handler.py - Lightweight Feishu message & file processing.

Key design:
- Chat history comes from Feishu IM API (not DB)
- No system user creation per Feishu user
- No conversation storage to DB
- Token usage tracked by feishu union_id
- Agent role + KB search via unified_hermes_chat (lightweight mode)
"""
import json
import logging
import os
import requests
from sqlmodel import Session

from app.models.user import User
from app.models.feishu import FeishuBotConfig

logger = logging.getLogger("feishu.handler")

_UPLOAD_BASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "uploads", "feishu",
)
os.makedirs(_UPLOAD_BASE, exist_ok=True)

FEISHU_AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
FEISHU_MSG_LIST_URL = "https://open.feishu.cn/open-apis/im/v1/messages"


def _get_tenant_token(app_id, app_secret):
    """Get Feishu tenant_access_token."""
    try:
        r = requests.post(
            FEISHU_AUTH_URL,
            json={"app_id": app_id, "app_secret": app_secret},
            timeout=10,
        )
        return r.json().get("tenant_access_token", "")
    except Exception:
        return ""


def _get_chat_history(app_id, app_secret, chat_id, limit=20):
    """Fetch recent chat history from Feishu IM API as context."""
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

    # Build context from messages (chronological order)
    lines = []
    for msg in reversed(items):
        msg_type = msg.get("msg_type", "text")
        sender = msg.get("sender", {}).get("id", "unknown")
        # Check if sender is the bot (skip bot's own messages to reduce noise)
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

        role = "Bot" if sender.startswith("cli_") else "用户"
        lines.append(f"{role}: {text[:200]}")

    return "\n".join(lines)


def _send_message(app_id, app_secret, chat_id, content):
    """Send text message to Feishu chat."""
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        logger.error("Feishu: cannot get tenant token for %s", app_id)
        return False

    try:
        msg = json.dumps({"text": content[:4000]}, ensure_ascii=False)
        r = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            json={"receive_id": chat_id, "msg_type": "text", "content": msg},
            timeout=10,
        )
        data = r.json()
        if data.get("code") != 0:
            logger.error("Feishu send failed: code=%s msg=%s", data.get("code"), data.get("msg"))
            return False
        return True
    except Exception as e:
        logger.error("Feishu send error: %s", str(e)[:200])
        return False


def _download_file(app_id, app_secret, file_key):
    """Download file from Feishu by file_key."""
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        return None
    try:
        r = requests.get(
            "https://open.feishu.cn/open-apis/im/v1/messages/" + file_key + "/resources/file",
            params={"type": "file"},
            headers={"Authorization": "Bearer " + token},
            timeout=30,
        )
        ct = r.headers.get("Content-Type", "")
        if "json" in ct:
            data = r.json()
            if data.get("code") == 0:
                url = data.get("data", {}).get("url", "")
                if url:
                    fr = requests.get(url, timeout=30)
                    return fr.content
            return None
        return r.content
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


def _extract_text(file_path, file_name):
    """Extract text content from file."""
    try:
        from app.services.document_parser import extract_text_from_file
        return extract_text_from_file(file_path, file_name)
    except ImportError:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()[:10000]
        except Exception:
            return "(binary file, could not extract text)"


def _get_or_create_admin_user(session) -> User:
    """Get admin user for Feishu Hermes calls (shared identity)."""
    from sqlmodel import select
    user = session.exec(select(User).where(User.username == "admin")).first()
    return user


# --- Public handlers ---

def handle_text_message(session, user, content, config, chat_id, union_id=""):
    """Handle text message: Feishu IM history as context + lightweight Hermes."""
    from app.services.unified_hermes_service import unified_hermes_chat

    if not content:
        _send_message(config.app_id, config.app_secret, chat_id, "请输入文字内容。")
        return

    logger.info("Feishu text | agent=%s len=%d", config.agent_key, len(content))

    # Fetch chat history from Feishu IM API
    feishu_history = _get_chat_history(config.app_id, config.app_secret, chat_id)

    # Use admin as the calling user (shared Feishu bot identity)
    admin_user = _get_or_create_admin_user(session)

    # Call Hermes in lightweight mode: Feishu history replaces DB history, skip persistence
    reply = unified_hermes_chat(
        session=session,
        user=admin_user,
        message=content,
        agent_key=config.agent_key,
        channel="feishu",
        timeout=90,
        feishu_history=feishu_history,
        skip_persistence=True,
        feishu_user_tag=union_id,  # Use stable union_id for token tracking
    )

    _send_message(config.app_id, config.app_secret, chat_id, reply)


def handle_file_message(session, user, file_key, file_name, config, chat_id, union_id=""):
    """Handle file message: download -> extract -> lightweight Hermes."""
    from app.services.unified_hermes_service import unified_hermes_chat

    if not file_key:
        _send_message(config.app_id, config.app_secret, chat_id, "无法读取文件，请重试。")
        return

    _send_message(config.app_id, config.app_secret, chat_id,
                  "已收到文件《" + file_name + "》，正在分析...")

    data = _download_file(config.app_id, config.app_secret, file_key)
    if not data:
        _send_message(config.app_id, config.app_secret, chat_id,
                      "文件下载失败（最大 20MB），请重试。")
        return

    user_dir = os.path.join(_UPLOAD_BASE, str(chat_id[-12:]))
    os.makedirs(user_dir, exist_ok=True)
    file_path = os.path.join(user_dir, file_key + "_" + file_name)
    with open(file_path, "wb") as f:
        f.write(data)

    text = _extract_text(file_path, file_name)
    if not text or len(text) < 10:
        _send_message(config.app_id, config.app_secret, chat_id,
                      "文件已收到但无法提取文字内容，请确认文件格式。")
        return

    feishu_history = _get_chat_history(config.app_id, config.app_secret, chat_id)
    admin_user = _get_or_create_admin_user(session)

    user_msg = "用户上传了文件《" + file_name + "》，内容如下：\n\n" + text[:12000]

    reply = unified_hermes_chat(
        session=session,
        user=admin_user,
        message=user_msg,
        agent_key=config.agent_key,
        channel="feishu",
        timeout=120,
        feishu_history=feishu_history,
        skip_persistence=True,
        feishu_user_tag=union_id,
    )

    _send_message(config.app_id, config.app_secret, chat_id, reply)


def handle_image_message(session, user, image_key, config, chat_id, union_id=""):
    """Handle image message: download -> acknowledge."""
    if not image_key:
        return

    _send_message(config.app_id, config.app_secret, chat_id, "已收到图片，正在处理...")

    data = _download_image(config.app_id, config.app_secret, image_key)
    if not data:
        _send_message(config.app_id, config.app_secret, chat_id, "图片下载失败。")
        return

    user_dir = os.path.join(_UPLOAD_BASE, str(chat_id[-12:]))
    os.makedirs(user_dir, exist_ok=True)
    img_path = os.path.join(user_dir, image_key + ".png")
    with open(img_path, "wb") as f:
        f.write(data)

    _send_message(config.app_id, config.app_secret, chat_id,
                  "图片已保存。当前暂不支持图片 OCR 识别，如需分析图片内容请用文字描述。")
