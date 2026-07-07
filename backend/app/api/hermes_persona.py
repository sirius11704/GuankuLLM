"""
Hermes 人格管理 API

管理员可为每个已绑定用户设置 Hermes 交互人格：
- 路由 Agent（main 或其他）
- 自称 / 称呼
- 重点服务能力
- 自动提取用户偏好（每 30 轮对话触发一次）
- 查看完整对话历史
"""
import json
from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, select, func

from app.api import deps
from app.api.deps import get_session
from app.models.user import User
from app.models.wecom import WeComBinding
from app.models.hermes_persona import HermesPersona
from app.models.hermes_memory import HermesConversation

router = APIRouter(prefix="/wecom/admin/personas", tags=["hermes-persona"])

# ── Schemas ──

class PersonaUpdate(BaseModel):
    agent_key: Optional[str] = None
    self_name: Optional[str] = None
    user_title: Optional[str] = None
    capabilities: Optional[str] = None  # JSON array string
    custom_prompt: Optional[str] = None


def _persona_to_read(p: HermesPersona, conv_total: int) -> dict:
    return {
        "id": p.id,
        "binding_id": p.binding_id,
        "system_user_id": p.system_user_id,
        "agent_key": p.agent_key,
        "self_name": p.self_name,
        "user_title": p.user_title,
        "capabilities": p.capabilities,
        "custom_prompt": p.custom_prompt,
        "extracted_skills": p.extracted_skills,
        "conversation_count_since_skill_update": p.conversation_count_since_skill_update,
        "skill_version": p.skill_version,
        "conversation_total": conv_total,
        "created_at": p.created_at.isoformat() if p.created_at else "",
        "updated_at": p.updated_at.isoformat() if p.updated_at else "",
    }


# ── Endpoints ──

@router.get("")
def list_personas(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """列出所有已绑定用户的人格配置（含未创建人格的绑定用户）"""
    bindings = session.exec(
        select(WeComBinding).where(WeComBinding.is_active == True)
    ).all()

    results = []
    for b in bindings:
        persona = session.exec(
            select(HermesPersona).where(HermesPersona.binding_id == b.id)
        ).first()

        user = session.get(User, b.system_user_id)

        conv_total = len(session.exec(
            select(HermesConversation).where(
                HermesConversation.user_id == b.system_user_id,
            )
        ).all()) if persona else 0

        results.append({
            "binding_id": b.id,
            "wecom_user_id": b.wecom_user_id,
            "wecom_name": b.wecom_name,
            "system_user_id": b.system_user_id,
            "username": user.username if user else "",
            "full_name": user.full_name if user else "",
            "has_persona": persona is not None,
            "persona": _persona_to_read(persona, conv_total) if persona else None,
        })

    return results


@router.get("/{persona_id}")
def get_persona(
    persona_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """获取单个人格配置详情"""
    persona = session.get(HermesPersona, persona_id)
    if not persona:
        raise HTTPException(404, "人格配置不存在")

    conv_total = len(session.exec(
        select(HermesConversation).where(
            HermesConversation.user_id == persona.system_user_id,
        )
    ).all())

    return _persona_to_read(persona, conv_total)


@router.put("/{persona_id}")
def update_persona(
    persona_id: int,
    update: PersonaUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """更新人格配置"""
    persona = session.get(HermesPersona, persona_id)
    if not persona:
        raise HTTPException(404, "人格配置不存在")

    for field in ["agent_key", "self_name", "user_title", "capabilities", "custom_prompt"]:
        val = getattr(update, field, None)
        if val is not None:
            setattr(persona, field, val)

    persona.updated_at = datetime.now()
    session.add(persona)
    session.commit()
    session.refresh(persona)

    conv_total = len(session.exec(
        select(HermesConversation).where(
            HermesConversation.user_id == persona.system_user_id,
        )
    ).all())

    return {"message": "人格配置已更新", "persona": _persona_to_read(persona, conv_total)}


@router.post("/init/{binding_id}")
def init_persona(
    binding_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """为绑定用户初始化人格配置（如果不存在则创建）"""
    binding = session.get(WeComBinding, binding_id)
    if not binding:
        raise HTTPException(404, "绑定记录不存在")

    existing = session.exec(
        select(HermesPersona).where(HermesPersona.binding_id == binding_id)
    ).first()
    if existing:
        raise HTTPException(409, "该用户已有人格配置")

    user = session.get(User, binding.system_user_id)
    default_title = user.full_name if user and user.full_name else ""

    persona = HermesPersona(
        binding_id=binding_id,
        system_user_id=binding.system_user_id,
        agent_key="main",
        self_name="诚崽",
        user_title=default_title,
        capabilities=json.dumps([
            "招标文件搜索与分析",
            "投标文件编制（商务/技术标）",
            "公函/会议纪要/可研报告生成",
            "项目风险评估",
            "人员匹配与团队组建",
        ], ensure_ascii=False),
    )
    session.add(persona)
    session.commit()
    session.refresh(persona)
    return {"message": "人格配置已创建", "persona_id": persona.id}


@router.post("/{persona_id}/extract-skills")
def extract_skills(
    persona_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """强制提取用户偏好（调用 Hermes 分析最近 30 条对话）"""
    persona = session.get(HermesPersona, persona_id)
    if not persona:
        raise HTTPException(404, "人格配置不存在")

    conversations = session.exec(
        select(HermesConversation)
        .where(HermesConversation.user_id == persona.system_user_id)
        .order_by(HermesConversation.created_at.desc())
        .limit(30)
    ).all()

    if not conversations:
        return {"message": "该用户暂无对话记录，无法提取偏好", "skills": []}

    conv_text = "\n".join([
        f"用户: {c.user_message[:200]}\nHermes: {c.hermes_reply[:200]}"
        for c in reversed(conversations)
    ])

    from app.services.hermes_client import HermesClient
    hermes = HermesClient()

    prompt = (
        f"分析以下用户与 AI 助手的对话记录，提取该用户的行为偏好。\n"
        f"用户称呼: {persona.user_title or '未知'}\n"
        f"AI 自称: {persona.self_name}\n\n"
        f"【对话记录（最近 {len(conversations)} 条）】\n{conv_text}\n\n"
        f"返回 JSON 数组 [{'{'}name, content, confidence{'}'}]。\n"
        f"name: 英文 key；content: 中文描述；confidence: 0.0-1.0。\n"
        f"只提取明确的偏好，最多 8 条。直接返回 JSON 数组。"
    )

    result = hermes.call(prompt, timeout=60, log_context={"caller": "persona_skill_extract"})

    skills = []
    if result.ok and result.stdout.strip():
        raw = result.stdout.strip()
        try:
            skills = json.loads(raw)
        except json.JSONDecodeError:
            import re
            match = re.search(r'\[[\s\S]*\]', raw)
            if match:
                try:
                    skills = json.loads(match.group())
                except json.JSONDecodeError:
                    pass

    if not skills:
        return {"message": "Hermes 未能提取到明确的偏好", "skills": []}

    now = datetime.now().isoformat()
    for s in skills:
        s["extracted_at"] = now

    persona.extracted_skills = json.dumps(skills, ensure_ascii=False)
    persona.conversation_count_since_skill_update = 0
    persona.skill_version += 1
    persona.updated_at = datetime.now()
    session.add(persona)
    session.commit()

    return {
        "message": f"已提取 {len(skills)} 条偏好",
        "skills": skills,
        "skill_version": persona.skill_version,
    }


@router.get("/{persona_id}/conversations")
def get_conversations(
    persona_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """获取该用户的完整对话历史（上下文恢复用）"""
    persona = session.get(HermesPersona, persona_id)
    if not persona:
        raise HTTPException(404, "人格配置不存在")

    query = (
        select(HermesConversation)
        .where(HermesConversation.user_id == persona.system_user_id)
        .order_by(HermesConversation.created_at.desc())
    )
    total = len(session.exec(query).all())
    rows = session.exec(query.offset(offset).limit(limit)).all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "conversations": [
            {
                "id": c.id,
                "channel": c.channel,
                "agent_key": c.agent_key,
                "user_message": c.user_message,
                "hermes_reply": c.hermes_reply,
                "created_at": c.created_at.isoformat() if c.created_at else "",
            }
            for c in rows
        ],
    }
