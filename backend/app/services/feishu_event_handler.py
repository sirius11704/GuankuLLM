"""
feishu_event_handler.py - Lightweight Feishu message & file processing.

Key design:
- Chat history comes from Feishu IM API (not DB)
- No system user creation per Feishu user
- No conversation storage to DB
- Token usage tracked by feishu union_id
- Agent role + KB search via unified_hermes_chat (lightweight mode)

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

# ── Token cache (Phase 1: memory cache instead of per-call HTTP auth) ──
_token_store: dict[str, tuple[str, float]] = {}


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
    """Send file to Feishu chat - uploads then sends as file message."""
    if not file_name:
        file_name = os.path.basename(file_path)
    file_key = _upload_file_to_feishu(app_id, app_secret, file_path, file_name)
    if not file_key:
        return False
    token = _get_tenant_token(app_id, app_secret)
    if not token:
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
            timeout=10,
        )
        data = r.json()
        if data.get("code") == 0:
            logger.info("Feishu file sent: %s", file_name)
            return True
        logger.error("Feishu file send failed: %s", data.get("msg", ""))
        return False
    except Exception as e:
        logger.error("Feishu file send error: %s", str(e)[:200])
        return False

def _send_message(app_id, app_secret, chat_id, content, msg_type="text", card=None):
    """Send message to Feishu chat. Supports text, post, and interactive card types."""
    token = _get_tenant_token(app_id, app_secret)
    if not token:
        logger.error("Feishu: cannot get tenant token for %s", app_id)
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
        if data.get("code") != 0:
            logger.error("Feishu send failed: code=%s msg=%s", data.get("code"), data.get("msg"))
            return False
        return True
    except Exception as e:
        logger.error("Feishu send error: %s", str(e)[:200])
        return False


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


# --- Public handlers ---

def _resolve_feishu_user(session, union_id):
    """根据飞书 union_id 解析系统用户。返回 (User_or_None, is_admin_bool)。"""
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
    if not u:
        return None, False
    return u, (u.role == _UR.ADMIN)


def handle_text_message(session, user, content, config, chat_id, union_id="", chat_type="p2p"):
    """Handle text message: sender identity routing + Hermes.

    Args:
        chat_type: "p2p" for direct chat, "group" for group chat
    """
    from app.services.unified_hermes_service import unified_hermes_chat

    if not content:
        _auto_send(config.app_id, config.app_secret, chat_id, "请输入文字内容。")
        return

    logger.info("Feishu text | agent=%s union=%s len=%d", config.agent_key, union_id[-12:] if union_id else '?', len(content))

    # Resolve sender
    feishu_user, is_feishu_admin = _resolve_feishu_user(session, union_id)

    # Admin agent gate
    if config.agent_key == "admin":
        if not is_feishu_admin:
            _auto_send(config.app_id, config.app_secret, chat_id,
                       "权限不足：管理员 Agent 仅限系统管理员使用。请在人员管理中绑定飞书账号。")
            return
        calling_user = _get_or_create_admin_user(session)
    elif feishu_user and is_feishu_admin:
        calling_user = _get_or_create_admin_user(session)
    elif feishu_user:
        calling_user = feishu_user
    else:
        calling_user = _get_or_create_admin_user(session)

    # Ack
    _auto_send(config.app_id, config.app_secret, chat_id, "思考中...")

    feishu_history = _get_chat_history(config.app_id, config.app_secret, chat_id)

    # 上下文模式：根据单聊/群聊调整策略
    chat_context_note = ""  # Will be populated based on chat_type
    extra = ""
    if config.agent_key == "admin":
        extra = (
            "你是管理员 Agent，拥有最高权限。"
            "可执行 hermes skills install/search 安装 Skills。"
            "安装完成后调用 manage_agent_skills MCP 工具分配给指定 Agent。"
        )

    # 飞书场景上下文标识
    scene_tag = "[飞书群聊]" if chat_type == "group" else "[飞书单聊]"
    chat_context_note = (
        scene_tag + " "
        + ("群聊模式：请根据群聊上下文理解问题背景，回复简洁结构化，关注多人需求。"
           if chat_type == "group"
           else "单聊模式：可针对该用户个性化回复，必要时追问澄清需求。")
    )

    reply = unified_hermes_chat(
        session=session, user=calling_user, message=content,
        agent_key=config.agent_key, channel="feishu", timeout=120,
        feishu_history=feishu_history, skip_persistence=True,
        system_prompt_extra=(extra + "\n" + chat_context_note).strip(),
        feishu_user_tag=union_id,
    )

    # ── 名片指引增强：检测 Agent 转接语言，追加 Bot 搜索指引 ──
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
                reply += "\n\n💡 在飞书搜索栏输入「" + name + "」即可找到该 Bot，可直接向它发送消息"

    # ── FILE_WRITTEN 检测：Agent 生成了文件，直接发送 + 存入"我的文件" ──
    import re as _re_fw
    fw_match = _re_fw.search(r"FILE_WRITTEN:\s*(.+)", reply)
    if fw_match:
        gen_path = fw_match.group(1).strip()
        if os.path.isfile(gen_path):
            gen_name = os.path.basename(gen_path)
            sent = False
            # 1. 通过飞书发送文件（需要 bot 有 im:resource:upload 权限）
            try:
                sent = _send_file(config.app_id, config.app_secret, chat_id, gen_path, gen_name)
            except Exception as se:
                logger.warning("_send_file exception: %s", str(se)[:100])
            if sent:
                reply += "\n\n📎 文件「" + gen_name + "」已发送"
            else:
                from urllib.parse import quote as _urlquote
                dl_url = "https://guankullm.top/output/" + _urlquote(gen_name, safe="")
                reply += "\n\n⬇️ 文件「" + gen_name + "」：" + dl_url
            # 2. 存入"我的文件"
            try:
                from app.models.generated_file import GeneratedFile
                ext = os.path.splitext(gen_path)[1].lower().lstrip(".")
                gf = GeneratedFile(
                    user_id=calling_user.id,
                    title=gen_name,
                    generated_path=gen_path,
                    generated_format=ext,
                    source_module="hermes_file",
                    content_text="",
                )
                session.add(gf)
                session.commit()
                logger.info("GeneratedFile saved | user=%s path=%s", calling_user.username, gen_path)
            except Exception as gf_err:
                logger.error("GeneratedFile save failed: %s", str(gf_err)[:200])

    _auto_send(config.app_id, config.app_secret, chat_id, reply)


def handle_file_message(session, user, file_key, file_name, config, chat_id, union_id="", chat_type="p2p"):
    """Handle file message: download -> extract -> lightweight Hermes."""
    from app.services.unified_hermes_service import unified_hermes_chat

    if not file_key:
        _auto_send(config.app_id, config.app_secret, chat_id, "无法读取文件，请重试。")
        return

    _auto_send(config.app_id, config.app_secret, chat_id,
               "已收到文件《" + file_name + "》，正在分析...")

    data = _download_file(config.app_id, config.app_secret, file_key)
    if not data:
        _auto_send(config.app_id, config.app_secret, chat_id,
                   "文件下载失败（最大 20MB），请重试。")
        return

    user_dir = os.path.join(_UPLOAD_BASE, str(chat_id[-12:]))
    os.makedirs(user_dir, exist_ok=True)
    file_path = os.path.join(user_dir, file_key + "_" + file_name)
    with open(file_path, "wb") as f:
        f.write(data)

    text = _extract_text(file_path, file_name)
    if not text or len(text) < 10:
        _auto_send(config.app_id, config.app_secret, chat_id,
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

    fw2 = _re_fw.search(r"FILE_WRITTEN:\s*(.+)", reply) if '_re_fw' in dir() else None
    _auto_send(config.app_id, config.app_secret, chat_id, reply)


def handle_image_message(session, user, image_key, config, chat_id, union_id="", chat_type="p2p"):
    """Handle image message: download -> acknowledge."""
    if not image_key:
        return

    _auto_send(config.app_id, config.app_secret, chat_id, "已收到图片，正在处理...")

    data = _download_image(config.app_id, config.app_secret, image_key)
    if not data:
        _auto_send(config.app_id, config.app_secret, chat_id, "图片下载失败。")
        return

    user_dir = os.path.join(_UPLOAD_BASE, str(chat_id[-12:]))
    os.makedirs(user_dir, exist_ok=True)
    img_path = os.path.join(user_dir, image_key + ".png")
    with open(img_path, "wb") as f:
        f.write(data)

    _auto_send(config.app_id, config.app_secret, chat_id,
               "图片已保存。当前暂不支持图片 OCR 识别，如需分析图片内容请用文字描述。")
