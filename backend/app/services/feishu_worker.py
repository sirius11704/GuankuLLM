"""
feishu_worker.py — Multi-bot Feishu WebSocket worker.

Modes:
  python feishu_worker.py <app_id>   — single bot (backward compat)
  python feishu_worker.py --multi    — all enabled bots in one asyncio process

Phase 2: Uses --multi for 1 process instead of N subprocesses.
"""
import asyncio
import json
import logging
import os
import sys
import time
from typing import Any, Dict, Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [feishu-worker] %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(os.path.join(_PROJECT_ROOT, ".feishu_worker_" + str(os.getpid()) + ".log")),
    ],
)
logger = logging.getLogger("feishu.worker")


def _may_use_agent(session: Any, system_user_id: int, config: Any, chat_id: str) -> bool:
    """Enforce per-user Feishu agent authorization before any context or model work."""
    if not system_user_id:
        # An unbound account is handled by the normal handler, which explains
        # how to complete the binding.  Do not turn that case into a denial.
        return True

    from app.models.user import User, UserRole
    from app.services.feishu_event_handler import _auto_send

    user = session.get(User, system_user_id)
    if not user or user.role == UserRole.ADMIN:
        return True
    if not getattr(user, "agent_access_configured", False):
        return True

    try:
        allowed = set(json.loads(user.agent_access_json or "[]"))
    except (TypeError, ValueError):
        allowed = set()
    if config.agent_key in allowed:
        return True

    logger.warning(
        "Agent access denied | user_id=%s agent=%s", system_user_id, config.agent_key
    )
    _auto_send(
        config.app_id,
        config.app_secret,
        chat_id,
        "\u60a8\u5f53\u524d\u6743\u9650\u4e0d\u8db3\uff0c\u5982\u9700\u8981\u6743\u9650\u8bf7\u8054\u7cfb\u7ba1\u7406\u5458\u3002",
    )
    return False


def _pid_file(app_id: str) -> str:
    return os.path.join(_PROJECT_ROOT, ".feishu_pid_" + app_id.replace("/", "_"))


# ── Event handling (shared by both modes) ──

def _handle_event(config: Any, event_data: Any) -> None:
    try:
        from app.services.feishu_event_handler import (
            handle_text_message, handle_file_message, handle_image_message,
        )
        from app.database import engine
        from app.models.feishu import FeishuUserBinding
        from sqlmodel import Session, select

        evt = event_data.event
        message = evt.message
        msg_type = getattr(message, "message_type", "text") or "text"
        chat_type = getattr(message, "chat_type", "p2p") or "p2p"
        chat_id = getattr(message, "chat_id", "") or ""
        message_id = getattr(message, "message_id", "") or ""
        content_str = getattr(message, "content", "{}") or "{}"

        if not chat_id:
            return

        # DEBUG: log every incoming event to diagnose group @mention issue
        mentions_raw = getattr(message, "mentions", []) or []
        logger.info("EVENT_RAW chat_type=%s msg_type=%s chat_id=%s mentions_count=%d",
                    chat_type, msg_type, (chat_id or "")[-10:], len(mentions_raw))
        if logger.isEnabledFor(logging.DEBUG):
            for i, m in enumerate(mentions_raw):
                logger.debug("  mention[%d] keys=%s id_type=%s", i,
                            list(m.__dict__.keys()) if hasattr(m, '__dict__') else str(type(m)),
                            type(getattr(m, 'id', None)).__name__ if getattr(m, 'id', None) else 'None')

        # Group chat: only respond when @mentioned.
        if chat_type != "p2p":
            mentions = getattr(message, "mentions", []) or []
            mentioned = False
            bot_name = (config.bot_name or "").strip()

            # Strategy 1: Check mentions array by name (case-insensitive)
            for m in mentions:
                mname = (getattr(m, "name", "") or "").strip() if not isinstance(m, dict) else (m.get("name", "") or "").strip()
                if mname and bot_name and mname.lower() == bot_name.lower():
                    mentioned = True
                    logger.info("MENTION_MATCH bot=%s via name=%s", bot_name, mname)
                    break

            # Strategy 2: Content-based fallback — parse message text for @BotName
            if not mentioned and bot_name:
                try:
                    content_text = json.loads(content_str).get("text", "")
                except Exception:
                    content_text = content_str or ""
                if ("@" + bot_name) in content_text:
                    mentioned = True
                    logger.info("MENTION_MATCH bot=%s via content @mention", bot_name)
                elif any(tag in content_text for tag in ("@所有人", "@all", "@everyone")):
                    mentioned = True
                    logger.info("MENTION_MATCH bot=%s via @all/@everyone", bot_name)

            if not mentioned:
                logger.warning("GROUP_MSG_DROPPED bot=%s chat=%s mentions=%d — not @mentioned",
                               bot_name, chat_id[-10:], len(mentions))
                return

        # Dedup by message_id
        dedup_path = os.path.join(_PROJECT_ROOT, ".feishu_dedup_" + config.app_id.replace("/", "_"))
        try:
            with open(dedup_path, "r") as df:
                seen = set(df.read().strip().split("\n"))
        except Exception:
            seen = set()
        if message_id and message_id in seen:
            return
        if message_id:
            seen.add(message_id)
            if len(seen) > 200:
                seen = set(list(seen)[-200:])
            with open(dedup_path, "w") as df:
                df.write("\n".join(sorted(s for s in seen if s)))

        # Resolve sender
        sender_obj = getattr(evt, "sender", None)
        union_id = ""
        if sender_obj:
            sid = getattr(sender_obj, "sender_id", None)
            if sid:
                union_id = getattr(sid, "union_id", "") or ""

        logger.info("Event | bot=%s type=%s union=%s", config.bot_name, msg_type, union_id[-12:] if union_id else "?")

        with Session(engine) as session:
            system_user_id = 0
            if union_id:
                existing = session.exec(
                    select(FeishuUserBinding).where(FeishuUserBinding.feishu_union_id == union_id)
                ).first()
                if not existing:
                    session.add(FeishuUserBinding(feishu_union_id=union_id, feishu_name=union_id[-8:]))
                    session.commit()
                elif existing.is_active and existing.system_user_id:
                    system_user_id = existing.system_user_id

            # This is intentionally at the worker boundary: a denied request
            # must not enter conversation history, task tracking, or the LLM.
            if msg_type in {"text", "post"} and not _may_use_agent(
                session, system_user_id, config, chat_id
            ):
                return

            if msg_type == "text":
                try: text = json.loads(content_str).get("text", "")
                except Exception: text = content_str.strip()

                # Only bound users may contribute to AI context. This avoids
                # unbound messages being archived under a shared identity.
                try:
                    if system_user_id:
                        from app.services.context_manager import append_to_window, enqueue_archive
                        append_to_window(config.app_id, chat_id, union_id, "user", text, chat_type)
                        enqueue_archive(config.app_id, chat_id, system_user_id, union_id,
                                        message_id, text, "user", config.agent_key)
                except Exception:
                    pass  # 上下文写入失败不影响主流程

                handle_text_message(session, None, text, config, chat_id, union_id, chat_type=chat_type)
            elif msg_type == "post":
                # 飞书长消息自动转为 post（富文本）格式
                # content 结构: {"content": [[{"tag":"text","text":"..."}, ...], ...]}
                text = ""
                try:
                    post_obj = json.loads(content_str)
                    post_blocks = post_obj.get("content", [])
                    for para in post_blocks:
                        if isinstance(para, list):
                            for elem in para:
                                if isinstance(elem, dict) and elem.get("tag") == "text":
                                    text += elem.get("text", "")
                        elif isinstance(para, dict):
                            if para.get("tag") == "text":
                                text += para.get("text", "")
                            elif para.get("tag") == "a":
                                text += para.get("text", "") + para.get("href", "")
                except Exception:
                    text = content_str.strip()
                text = text.strip()
                if not text:
                    logger.warning("Post message with empty text, dropping")
                    return

                logger.info("Post->Text | len=%d chat=%s", len(text), chat_id[-10:])

                try:
                    if system_user_id:
                        from app.services.context_manager import append_to_window, enqueue_archive
                        append_to_window(config.app_id, chat_id, union_id, "user", text, chat_type)
                        enqueue_archive(config.app_id, chat_id, system_user_id, union_id,
                                        message_id, text, "user", config.agent_key)
                except Exception:
                    pass

                handle_text_message(session, None, text, config, chat_id, union_id, chat_type=chat_type)
            elif msg_type == "file":
                # file_key is nested in content JSON: {"file_key": "file_xxx"}
                fk = getattr(message, "file_key", "") or ""
                if not fk:
                    try:
                        fk = json.loads(content_str).get("file_key", "")
                    except Exception:
                        pass
                fn = getattr(message, "file_name", "unknown") or "unknown"
                if not fn or fn == "unknown":
                    try:
                        fn = json.loads(content_str).get("file_name", "unknown")
                    except Exception:
                        pass
                handle_file_message(
                    session, None, fk, fn, config, chat_id, union_id,
                    chat_type=chat_type, message_id=message_id,
                )
            elif msg_type == "image":
                ik = getattr(message, "image_key", "") or ""
                handle_image_message(session, None, ik, config, chat_id, union_id, chat_type=chat_type)

    except Exception as e:
        logger.error("Handler err | bot=%s err=%s", getattr(config, 'bot_name', '?'), str(e)[:300])


# ── Single bot mode ──

def run_single_bot(app_id: str) -> None:
    from lark_oapi import EventDispatcherHandler
    from lark_oapi.ws import Client as WSClient
    from app.database import engine
    from app.models.feishu import FeishuBotConfig
    from sqlmodel import Session, select

    while True:
        try:
            with Session(engine) as s:
                config = s.exec(
                    select(FeishuBotConfig).where(
                        FeishuBotConfig.app_id == app_id,
                        FeishuBotConfig.is_enabled == True,
                    )
                ).first()
            if not config:
                logger.warning("Bot disabled | app=%s", app_id[:14])
                time.sleep(30)
                continue

            def handler(event_data):
                _handle_event(config, event_data)

            dispatcher = (
                EventDispatcherHandler.builder("", "")
                .register_p2_im_message_receive_v1(handler)
                .build()
            )

            with open(_pid_file(config.app_id), "w") as pf:
                pf.write(str(os.getpid()))
            logger.info("Worker start | bot=%s agent=%s", config.bot_name, config.agent_key)

            client = WSClient(app_id=config.app_id, app_secret=config.app_secret, event_handler=dispatcher)
            client.start()

        except Exception as e:
            logger.error("Worker err | app=%s err=%s", app_id[:14], str(e)[:300])
            time.sleep(10)


# ── Multi-bot mode (single asyncio process) ──

class MultiBotManager:
    def __init__(self) -> None:
        self.configs: Dict[str, Any] = {}
        self._running = True

    @staticmethod
    def _get_bots() -> list:
        from app.database import engine
        from sqlmodel import Session, select
        from app.models.feishu import FeishuBotConfig
        with Session(engine) as s:
            return list(s.exec(
                select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)
            ).all())

    def run(self) -> None:
        asyncio.run(self._async_run())

    async def _async_run(self) -> None:
        from lark_oapi import EventDispatcherHandler
        from lark_oapi.ws import Client as WSClient

        while self._running:
            bots = self._get_bots()
            current: set[str] = set()
            tasks: list[asyncio.Task] = []

            for bot in bots:
                if not bot.app_id or not bot.app_secret:
                    continue
                current.add(bot.app_id)

                if bot.app_id in self.configs:
                    continue  # already running

                config = bot
                self.configs[bot.app_id] = config

                def make_handler(cfg=config):
                    return lambda d: _handle_event(cfg, d)

                dispatcher = (
                    EventDispatcherHandler.builder("", "")
                    .register_p2_im_message_receive_v1(make_handler())
                    .build()
                )
                client = WSClient(
                    app_id=bot.app_id, app_secret=bot.app_secret,
                    event_handler=dispatcher,
                )

                with open(_pid_file(bot.app_id), "w") as pf:
                    pf.write(str(os.getpid()))

                tasks.append(asyncio.create_task(self._run_client(bot.app_id, bot.bot_name, client)))
                logger.info("Multi-bot start: %s (@%s)", bot.bot_name, bot.agent_key)

            # Stop removed bots
            for aid in set(self.configs) - current:
                logger.info("Multi-bot stop: %s", aid[:14])
                self.configs.pop(aid, None)
                try: os.remove(_pid_file(aid))
                except Exception: pass

            await asyncio.sleep(30)

    async def _run_client(self, app_id: str, name: str, client: Any) -> None:
        loop = asyncio.get_event_loop()
        while self._running and app_id in self.configs:
            try:
                await loop.run_in_executor(None, client.start)
            except Exception as e:
                logger.error("WS %s (%s) err: %s", name, app_id[:14], str(e)[:200])
                await asyncio.sleep(5)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--multi":
        logger.info("=== Multi-bot worker starting ===")
        with open(_pid_file("__multi__"), "w") as pf:
            pf.write(str(os.getpid()))
        MultiBotManager().run()
    elif len(sys.argv) > 1:
        run_single_bot(sys.argv[1])
    else:
        logger.error("Usage: feishu_worker.py <app_id> | --multi")
        sys.exit(1)
