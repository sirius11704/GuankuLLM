"""
HermesBridge — 统一 Hermes 调用层（方案 B 简化版）。

Hermes 通过 MCP 工具自主获取 KB、用户上下文、历史。
此层只负责：身份识别 → 委托 unified_hermes_chat → skill 计数。
"""
import logging

from sqlmodel import Session, select

from app.models.user import User
from app.models.hermes_persona import HermesPersona

logger = logging.getLogger("hermes.bridge")


def chat(session, user, message, agent_key="general_consulting", channel="wecom", binding=None):
    """统一 Hermes 对话入口。

    不再拼装 prompt。由 unified_hermes_chat 传身份标识，
    Hermes 通过 MCP 自主获取上下文。
    """
    from app.services.unified_hermes_service import unified_hermes_chat

    used_agent_key = agent_key
    if binding:
        persona = session.exec(
            select(HermesPersona).where(HermesPersona.binding_id == binding.id)
        ).first()
        if persona:
            used_agent_key = persona.agent_key or agent_key

    reply = unified_hermes_chat(
        session=session, user=user, message=message,
        agent_key=used_agent_key, channel=channel, binding=binding,
    )

    # skill 计数
    if binding:
        try:
            _tick_persona_skill(session, binding.id)
        except Exception:
            pass

    return reply


def system_control(session, admin_user, message):
    """管理员 Hermes 系统控制。"""
    from app.services.unified_hermes_service import unified_system_control
    return unified_system_control(session, admin_user, message)


def chat_extended(session, user, message, agent_key="general_consulting",
                  channel="wecom", binding=None):
    """扩展调用模式（向后兼容）。返回 (reply, is_pending, proc_handle)。"""
    from app.services.unified_hermes_service import unified_hermes_chat

    used_agent_key = agent_key
    if binding:
        persona = session.exec(
            select(HermesPersona).where(HermesPersona.binding_id == binding.id)
        ).first()
        if persona:
            used_agent_key = persona.agent_key or agent_key

    reply = unified_hermes_chat(
        session=session, user=user, message=message,
        agent_key=used_agent_key, channel=channel, binding=binding,
    )
    return (reply, False, None)


# ── skill 计数（向后兼容，保留 auto-extract 功能） ──


def _tick_persona_skill(session, binding_id):
    """递增 persona 对话计数，达到 30 轮时触发 skill 提取。"""
    from app.database import engine
    from sqlmodel import Session as _Session
    with _Session(engine) as s:
        p = s.get(HermesPersona, binding_id)
        if not p:
            return
        p.conversation_count_since_skill_update += 1
        s.add(p)
        s.commit()
        if p.conversation_count_since_skill_update >= 30:
            logger.info(
                "Persona skill auto-extract triggered | binding_id=%d count=%d",
                binding_id, p.conversation_count_since_skill_update,
            )
            import threading
            threading.Thread(target=_auto_extract_skills, args=(binding_id,), daemon=True).start()


def _auto_extract_skills(binding_id):
    """后台线程：自动提取用户偏好（call Hermes to analyze conversations）。"""
    from app.database import engine
    from app.models.hermes_persona import HermesPersona as _HP
    from app.models.hermes_memory import HermesConversation
    from sqlmodel import Session as _Session, select as _select
    import json as _json, re as _re
    from datetime import datetime as _dt

    with _Session(engine) as s:
        p = s.get(_HP, binding_id)
        if not p:
            return

        conversations = s.exec(
            _select(HermesConversation)
            .where(HermesConversation.user_id == p.system_user_id)
            .order_by(HermesConversation.created_at.desc())
            .limit(30)
        ).all()

        if not conversations:
            return

        conv_text = "\n".join([
            "用户: {}\nHermes: {}".format(
                c.user_message[:200], c.hermes_reply[:200],
            )
            for c in reversed(conversations)
        ])

        from app.services.hermes_client import HermesClient
        hermes = HermesClient()
        prompt = (
            "分析以下用户与 AI 助手的对话记录，提取该用户的行为偏好。\n"
            "用户称呼: {}\nAI 自称: {}\n\n"
            "【对话记录（最近 {} 条）】\n{}\n\n"
            "返回 JSON 数组 [{{name, content, confidence}}]。"
            "name: 简短英文 key；content: 中文描述；confidence: 0.0-1.0。"
            "只提取明确的偏好，最多 8 条。直接返回 JSON 数组。".format(
                p.user_title or "未知", p.self_name, len(conversations), conv_text,
            )
        )
        result = hermes.call(prompt, timeout=60, log_context={"caller": "persona_auto_skill"})

        skills = []
        if result.ok and result.stdout.strip():
            raw = result.stdout.strip()
            try:
                skills = _json.loads(raw)
            except _json.JSONDecodeError:
                match = _re.search(r"\[[\s\S]*\]", raw)
                if match:
                    try:
                        skills = _json.loads(match.group())
                    except _json.JSONDecodeError:
                        pass

        if skills:
            now = _dt.now().isoformat()
            for sk in skills:
                sk["extracted_at"] = now
            p.extracted_skills = _json.dumps(skills, ensure_ascii=False)
            p.skill_version += 1
            logger.info(
                "Persona auto-skill extracted | binding_id=%d skills=%d version=%d",
                binding_id, len(skills), p.skill_version,
            )

        p.conversation_count_since_skill_update = 0
        p.updated_at = _dt.now()
        s.add(p)
        s.commit()
