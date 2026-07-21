"""
Context Manager — Redis 短期窗口 + MySQL 全量归档 + ChromaDB 向量检索

架构：
1. 飞书回调 → Redis 写窗口 → 异步落 MySQL + ChromaDB → return 200
2. LLM 调用前 → Redis 窗口 + ChromaDB top3-5 向量召回 → 组装 context
3. Key: conv:single:{tenant}:{open_id} / conv:group:{tenant}:{chat_id}:{open_id}

依赖: redis, chromadb, sqlmodel
启动前需预下载 ChromaDB 嵌入模型（见 deploy 步骤）
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime
from typing import Optional

import redis as _redis

logger = logging.getLogger("context.manager")

# ── Redis 连接 ──
_redis_pool: Optional[_redis.Redis] = None
REDIS_HOST = os.environ.get("CONTEXT_REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.environ.get("CONTEXT_REDIS_PORT", "6379"))
WINDOW_SIZE = int(os.environ.get("CONTEXT_WINDOW_SIZE", "15"))
WINDOW_TTL = int(os.environ.get("CONTEXT_WINDOW_TTL", "86400"))

# ── ChromaDB ──
_chroma_client = None
_chroma_collections: dict[str, object] = {}
CHROMA_PATH = os.environ.get("CONTEXT_CHROMA_PATH", "/var/www/GuankuLLM/chroma_db")
VECTOR_TOP_K = int(os.environ.get("CONTEXT_VECTOR_TOP_K", "5"))


def _get_redis() -> Optional[_redis.Redis]:
    global _redis_pool
    if _redis_pool is None:
        try:
            _redis_pool = _redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=0,
                                        decode_responses=True, socket_timeout=3)
            _redis_pool.ping()
            logger.info("Redis OK")
        except Exception as e:
            logger.warning("Redis unavailable: %s", str(e)[:100])
            _redis_pool = None
    return _redis_pool


def _get_chroma_collection(tenant_key: str):
    global _chroma_client, _chroma_collections
    if tenant_key in _chroma_collections:
        return _chroma_collections[tenant_key]
    try:
        import chromadb
        if _chroma_client is None:
            os.makedirs(CHROMA_PATH, exist_ok=True)
            _chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
        safe = tenant_key.replace("/", "_").replace(":", "_")
        coll = _chroma_client.get_or_create_collection(
            name=f"ctx_{safe}",
            metadata={"tenant_key": tenant_key, "hnsw:space": "cosine"},
        )
        _chroma_collections[tenant_key] = coll
        logger.info("ChromaDB ready | tenant=%s count=%d", tenant_key[:20], coll.count())
        return coll
    except Exception as e:
        logger.warning("ChromaDB unavailable: %s", str(e)[:100])
        return None


# ═══════════════ Redis 窗口 ═══════════════

def _redis_key(chat_type: str, tenant_key: str, chat_id: str,
               open_id: str = "", thread_id: str = "") -> str:
    safe = tenant_key.replace(":", "_").replace("/", "_")
    if chat_type == "group":
        if thread_id:
            return f"conv:group:{safe}:{chat_id}:{thread_id}"
        return f"conv:group:{safe}:{chat_id}:{open_id or 'anon'}"
    return f"conv:single:{safe}:{open_id or chat_id}"


def append_to_window(tenant_key: str, chat_id: str, open_id: str,
                     role: str, content: str, chat_type: str = "p2p",
                     thread_id: str = "") -> list[dict]:
    """追加消息到 Redis 窗口。飞书回调入口——极快，不阻塞。"""
    key = _redis_key(chat_type, tenant_key, chat_id, open_id, thread_id)
    r = _get_redis()
    if not r:
        return []
    try:
        raw = r.get(key)
        window = json.loads(raw) if raw else []
        window.append({"role": role, "content": content[:2000],
                       "ts": int(time.time())})
        if len(window) > WINDOW_SIZE:
            window = window[-WINDOW_SIZE:]
        r.setex(key, WINDOW_TTL, json.dumps(window, ensure_ascii=False))
        return window
    except Exception:
        return []


def get_window(tenant_key: str, chat_id: str, open_id: str = "",
               chat_type: str = "p2p", thread_id: str = "") -> list[dict]:
    """读取 Redis 窗口"""
    key = _redis_key(chat_type, tenant_key, chat_id, open_id, thread_id)
    r = _get_redis()
    if not r:
        return []
    try:
        raw = r.get(key)
        return json.loads(raw) if raw else []
    except Exception:
        return []


def add_assistant_reply(tenant_key: str, chat_id: str, open_id: str,
                        reply_text: str, chat_type: str = "p2p") -> None:
    """Agent 回复后追加到窗口"""
    append_to_window(tenant_key, chat_id, open_id, "assistant",
                     reply_text[:2000], chat_type)


# ═══════════════ 后台归档（MySQL + ChromaDB） ═══════════════

_archive_queue: list[dict] = []
_archive_lock = threading.Lock()
_archive_started = False


def enqueue_archive(tenant_key: str, chat_id: str, user_id: int, open_id: str,
                    message_id: str, content: str, role: str = "user",
                    agent_key: str = "") -> None:
    """消息入队，后台批量写 MySQL + ChromaDB。不阻塞飞书回调。"""
    global _archive_started
    with _archive_lock:
        _archive_queue.append({
            "tenant_key": tenant_key, "chat_id": chat_id,
            "user_id": user_id, "open_id": open_id,
            "message_id": message_id, "content": content,
            "role": role, "agent_key": agent_key, "ts": time.time(),
        })
    if not _archive_started:
        _archive_started = True
        threading.Thread(target=_archive_worker, daemon=True, name="ctx-archive").start()


def _archive_worker() -> None:
    while True:
        time.sleep(2)
        batch = []
        with _archive_lock:
            if _archive_queue:
                batch = list(_archive_queue)
                _archive_queue.clear()
        if not batch:
            continue
        try:
            _batch_archive(batch)
        except Exception as e:
            logger.error("Archive batch failed: %s (%d items)", str(e)[:200], len(batch))


def _batch_archive(batch: list[dict]) -> None:
    from app.database import engine
    from app.models.hermes_memory import HermesConversation
    from sqlmodel import Session

    # MySQL
    with Session(engine) as session:
        for item in batch:
            try:
                conv = HermesConversation(
                    user_id=item["user_id"],
                    username=str(item["open_id"])[-12:],
                    channel="feishu",
                    agent_key=item.get("agent_key", ""),
                    user_message=item["content"] if item["role"] == "user" else "",
                    hermes_reply=item["content"] if item["role"] == "assistant" else "",
                )
                session.add(conv)
            except Exception:
                pass
        session.commit()

    # ChromaDB
    for item in batch:
        if item["role"] not in ("user", "assistant"):
            continue
        try:
            coll = _get_chroma_collection(item["tenant_key"])
            if coll:
                coll.add(
                    ids=[item["message_id"] or f"{int(time.time()*1000)}"],
                    documents=[item["content"][:2000]],
                    metadatas=[{
                        "chat_id": item["chat_id"], "user_id": str(item["user_id"]),
                        "role": item["role"], "timestamp": int(item["ts"]),
                    }],
                )
        except Exception:
            pass


# ═══════════════ 上下文组装 ═══════════════

def assemble_context(tenant_key: str, chat_id: str, open_id: str,
                     current_message: str, user_id: int = 0,
                     chat_type: str = "p2p", agent_key: str = "",
                     thread_id: str = "") -> str:
    """组装 LLM 上下文：Redis 窗口 + ChromaDB 向量召回 + 当前消息"""
    parts = []

    # 1. Redis 窗口
    window = get_window(tenant_key, chat_id, open_id, chat_type, thread_id)
    if not window:
        window = _mysql_fallback(user_id, agent_key)

    if window:
        lines = ["【当前对话（最近{}轮）】".format(len(window))]
        for msg in window:
            if msg.get("role") == "file":
                continue  # 文件单独列在下面
            if msg["role"] == "assistant":
                label = "Agent"
            else:
                label = "用户"
            lines.append("{}: {}".format(label, msg["content"][:500]))
        parts.append("\n".join(lines))

    # 2. ChromaDB 向量召回（跨会话相关历史）
    try:
        coll = _get_chroma_collection(tenant_key)
        if coll and coll.count() > 0:
            where = {"chat_id": chat_id}
            if user_id:
                # Group chat IDs are shared. Recall must remain in the
                # requesting system user's own history.
                where = {"$and": [{"chat_id": chat_id}, {"user_id": str(user_id)}]}
            results = coll.query(
                query_texts=[current_message[:500]],
                n_results=min(VECTOR_TOP_K, coll.count()),
                where=where,
            )
            docs = (results.get("documents") or [[]])[0]
            metas = (results.get("metadatas") or [[]])[0]
            if docs:
                recalled = []
                for doc, meta in zip(docs, metas):
                    ts = meta.get("timestamp", 0)
                    t = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M") if ts else ""
                    recalled.append("[{}] {}".format(t, doc[:400]))
                parts.append("【历史相关（向量召回）】\n" + "\n".join(recalled))
    except Exception:
        pass

    # 3. 最近收到的文件（Agent 可打开分析）
    file_entries = [m for m in window if m.get("role") == "file"]
    if file_entries:
        recent = file_entries[-5:]
        lines = ["【最近收到的文件——你可用 python-docx/openpyxl 读取 Word/Excel，PPT 相关操作请使用 dashi-ppt 技能】"]
        for fe in recent:
            p = fe.get("content", "").replace("FILE:", "").split(":", 3)
            if len(p) >= 3:
                lines.append("  - {} ({}KB, {}) path={}".format(p[1], p[2], p[3] if len(p) > 3 else "", p[0]))
        parts.append("\n".join(lines))

    # 4. 当前消息
    parts.append("【用户消息】\n{}".format(current_message))

    return "\n\n".join(parts)


def _mysql_fallback(user_id: int, agent_key: str = "") -> list[dict]:
    try:
        from app.database import engine
        from app.models.hermes_memory import HermesConversation
        from sqlmodel import Session, select

        with Session(engine) as session:
            q = select(HermesConversation).where(HermesConversation.user_id == user_id)
            if agent_key:
                q = q.where(HermesConversation.agent_key == agent_key)
            rows = session.exec(q.order_by(HermesConversation.created_at.desc()).limit(10)).all()
            window = []
            for r in reversed(rows):
                if r.user_message:
                    window.append({"role": "user", "content": r.user_message[:500], "ts": 0})
                if r.hermes_reply:
                    window.append({"role": "assistant", "content": r.hermes_reply[:500], "ts": 0})
            return window
    except Exception:
        return []
