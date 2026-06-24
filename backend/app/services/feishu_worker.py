"""
feishu_worker.py - Standalone subprocess for Feishu bot WebSocket.
Runs independently of gunicorn's asyncio loop.
One instance per bot app_id.
"""
import asyncio, json, logging, os, sys, time

# Setup paths
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [feishu-worker] %(levelname)s %(message)s")
logger = logging.getLogger("feishu.worker")

def main_worker(app_id):
    from lark_oapi import EventDispatcherHandler
    from lark_oapi.ws import Client as WSClient
    from app.database import engine
    from app.models.feishu import FeishuBotConfig, FeishuUserBinding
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
                logger.warning("Bot disabled | app_id=%s", app_id)
                time.sleep(30)
                continue

            def make_handler(cfg):
                def handler(event_data):
                    _handle_event(cfg, event_data)
                return handler

            dispatcher = (
                EventDispatcherHandler.builder("", "")
                .register_p2_im_message_receive_v1(make_handler(config))
                .build()
            )

            logger.info("Worker starting | bot=%s agent=%s", config.bot_name, config.agent_key)
            client = WSClient(
                app_id=config.app_id,
                app_secret=config.app_secret,
                event_handler=dispatcher,
            )
            client.start()

        except Exception as e:
            logger.error("Worker error | app=%s err=%s", app_id, str(e)[:300])
            time.sleep(10)


def _handle_event(config, event_data):
    try:
        evt = event_data.event
        message = evt.message
        msg_type = getattr(message, "message_type", "text") or "text"
        chat_type = getattr(message, "chat_type", "p2p") or "p2p"
        chat_id = getattr(message, "chat_id", "") or ""
        message_id = getattr(message, "message_id", "") or ""
        content_str = getattr(message, "content", "{}") or "{}"

        sender_obj = getattr(evt, "sender", None)
        union_id = ""
        if sender_obj:
            sid = getattr(sender_obj, "sender_id", None)
            if sid:
                union_id = getattr(sid, "union_id", "") or ""

        if not chat_id:
            return

        # Only process P2P messages (sent directly to this bot).
        # Group messages without @mention are ignored — avoids cross-bot noise.
        if chat_type != "p2p":
            mentions = getattr(message, "mentions", []) or []
            mentioned = False
            for m in mentions:
                mid = getattr(m, "id", None) if hasattr(m, "id") else m.get("id", {}) if isinstance(m, dict) else None
                if mid:
                    if hasattr(mid, "app_id") and getattr(mid, "app_id", "") == config.app_id:
                        mentioned = True
                        break
                    if isinstance(mid, dict) and mid.get("app_id") == config.app_id:
                        mentioned = True
                        break
            if not mentioned:
                return

        # Dedup by message_id
        dedup_file = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "..", "..", ".feishu_dedup_" + config.app_id.replace("/", "_"))
        try:
            with open(dedup_file, "r") as df:
                data = df.read().strip()
                seen = set(data.split("\n")) if data else set()
        except (IOError, FileNotFoundError):
            seen = set()
        if message_id and message_id in seen:
            return
        if message_id:
            seen.add(message_id)
            if len(seen) > 200:
                seen = set(list(seen)[-200:])
            with open(dedup_file, "w") as df:
                df.write("\n".join(sorted(s for s in seen if s)))

        logger.info("Worker msg | bot=%s type=%s chat=%s", config.bot_name, msg_type, chat_type)

        from app.database import engine
        from app.models.feishu import FeishuUserBinding
        from sqlmodel import Session, select

        with Session(engine) as session:
            # Auto-track user
            if union_id:
                existing = session.exec(
                    select(FeishuUserBinding).where(FeishuUserBinding.feishu_union_id == union_id)
                ).first()
                if not existing:
                    session.add(FeishuUserBinding(feishu_union_id=union_id, feishu_name=union_id[-8:]))
                    session.commit()

            from app.services.feishu_event_handler import (
                handle_text_message, handle_file_message, handle_image_message,
            )

            if msg_type == "text":
                try:
                    cobj = json.loads(content_str)
                    text = cobj.get("text", "")
                except (json.JSONDecodeError, TypeError):
                    text = content_str.strip()
                handle_text_message(session, None, text, config, chat_id, union_id)

            elif msg_type == "file":
                fk = getattr(message, "file_key", "") or ""
                fn = getattr(message, "file_name", "unknown") or "unknown"
                handle_file_message(session, None, fk, fn, config, chat_id, union_id)

            elif msg_type == "image":
                ik = getattr(message, "image_key", "") or ""
                handle_image_message(session, None, ik, config, chat_id, union_id)

    except Exception as e:
        logger.error("Worker handler err | app=%s err=%s", config.app_id if config else "?", str(e)[:300])


if __name__ == "__main__":
    app_id = sys.argv[1] if len(sys.argv) > 1 else ""
    if not app_id:
        logger.error("Usage: feishu_worker.py <app_id>")
        sys.exit(1)
    main_worker(app_id)
