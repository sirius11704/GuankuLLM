"""
Agent 管理 API
CRUD + Hermes 桥接（MCP 列表、Skill 搜索/安装、AI 对话控制）
"""

import json
import subprocess
import os
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api.deps import get_session, get_current_user
from app.models.user import User
from app.models.agent import Agent, AgentCreate, AgentUpdate

router = APIRouter(prefix="/agents", tags=["agents"])

HERMES_BIN = os.environ.get(
    "HERMES_BIN",
    "/usr/local/bin/hermes",
)


# ─── Pydantic schemas ───

class SkillSearchRequest(BaseModel):
    query: str


class SkillInstallRequest(BaseModel):
    agent_id: int
    skill_name: str


class ChatControlRequest(BaseModel):
    agent_id: int
    message: str


class ChatControlResponse(BaseModel):
    reply: str
    actions_taken: List[str] = []


# ─── Helper ───

def _run_hermes(args: list, timeout: int = 60) -> dict:
    try:
        result = subprocess.run(
            [HERMES_BIN] + args + ["--accept-hooks"],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "命令超时"}
    except FileNotFoundError:
        return {"success": False, "stdout": "", "stderr": "Hermes 未安装"}
    except Exception as e:
        return {"success": False, "stdout": "", "stderr": str(e)}


def _agent_to_dict(a: Agent) -> dict:
    skills_raw = a.skills_json
    if isinstance(skills_raw, list):
        skills = skills_raw
    elif isinstance(skills_raw, str):
        try:
            skills = json.loads(skills_raw)
        except (json.JSONDecodeError, TypeError):
            skills = []
    else:
        skills = []
    return {
        "id": a.id,
        "name": a.name,
        "role_description": a.role_description,
        "agent_key": a.agent_key,
        "bound_mcp": a.bound_mcp,
        "skills": skills,
        "is_active": a.is_active,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


# ─── Agent CRUD ───

@router.get("/")
def list_agents(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return [_agent_to_dict(a) for a in session.exec(select(Agent).order_by(Agent.id)).all()]


@router.get("/{agent_id}")
def get_agent(
    agent_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    return _agent_to_dict(agent)


@router.post("/")
def create_agent(
    data: AgentCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    existing = session.exec(select(Agent).where(Agent.name == data.name)).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"名称 '{data.name}' 已存在")
    agent = Agent(
        name=data.name,
        role_description=data.role_description,
        agent_key=data.agent_key,
        bound_mcp=data.bound_mcp,
        skills_json=json.dumps(data.skills_json or [], ensure_ascii=False),
        is_active=data.is_active,
    )
    session.add(agent)
    session.commit()
    session.refresh(agent)
    return {"id": agent.id, "name": agent.name, "message": "创建成功"}


@router.put("/{agent_id}")
def update_agent(
    agent_id: int,
    data: AgentUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    if data.name is not None:
        agent.name = data.name
    if data.role_description is not None:
        agent.role_description = data.role_description
    if data.agent_key is not None:
        agent.agent_key = data.agent_key
    if data.bound_mcp is not None:
        agent.bound_mcp = data.bound_mcp
    if data.skills_json is not None:
        agent.skills_json = json.dumps(data.skills_json, ensure_ascii=False)
    if data.is_active is not None:
        agent.is_active = data.is_active
    agent.updated_at = datetime.now()
    session.add(agent)
    session.commit()
    return {"id": agent.id, "name": agent.name, "message": "更新成功"}


@router.delete("/{agent_id}")
def delete_agent(
    agent_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    agent = session.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")
    session.delete(agent)
    session.commit()
    return {"message": f"Agent '{agent.name}' 已删除"}


# ─── Hermes 桥接 ───

@router.get("/hermes/mcp-list")
def hermes_mcp_list(current_user: User = Depends(get_current_user)):
    return _run_hermes(["mcp", "list"], timeout=15)


@router.get("/hermes/skills")
def hermes_skills_list(current_user: User = Depends(get_current_user)):
    return _run_hermes(["skills", "list"], timeout=15)


@router.post("/hermes/skills/search")
def hermes_skills_search(
    req: SkillSearchRequest,
    current_user: User = Depends(get_current_user),
):
    return _run_hermes(["skills", "search", req.query], timeout=30)


@router.post("/hermes/skills/install")
def hermes_skills_install(
    req: SkillInstallRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    agent = session.get(Agent, req.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    result = _run_hermes(["skills", "install", req.skill_name], timeout=60)

    if result["success"]:
        skills: list = json.loads(agent.skills_json or "[]")
        if req.skill_name not in skills:
            skills.append(req.skill_name)
        agent.skills_json = json.dumps(skills, ensure_ascii=False)
        agent.updated_at = datetime.now()
        session.add(agent)
        session.commit()

    return {
        **result,
        "agent_id": agent.id,
        "current_skills": json.loads(agent.skills_json or "[]"),
    }


@router.post("/hermes/skills/uninstall")
def hermes_skills_uninstall(
    req: SkillInstallRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    agent = session.get(Agent, req.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    result = _run_hermes(["skills", "uninstall", req.skill_name], timeout=30)

    if result["success"]:
        skills: list = json.loads(agent.skills_json or "[]")
        if req.skill_name in skills:
            skills.remove(req.skill_name)
        agent.skills_json = json.dumps(skills, ensure_ascii=False)
        agent.updated_at = datetime.now()
        session.add(agent)
        session.commit()

    return {
        **result,
        "agent_id": agent.id,
        "current_skills": json.loads(agent.skills_json or "[]"),
    }


@router.post("/hermes/chat", response_model=ChatControlResponse)
def hermes_chat_control(
    req: ChatControlRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """管理员 Agent 对话控制。通过 unified_hermes_chat 统一入口，
    确保 Hermes 获得完整的 MCP 工具访问和 Agent 上下文。"""
    agent = session.get(Agent, req.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent 不存在")

    from app.services.unified_hermes_service import unified_hermes_chat

    # 构建带 Skill 管理指引的系统提示
    system_prompt_extra = (
        "【管理员控制台模式】\n"
        "你是系统管理员，拥有最高权限。你可以通过 MCP 工具直接查询和操作系统真实数据。\n"
        "当前管理的是 Agent「{}」(agent_key='{}')，已安装 Skills: {}。\n"
        "关键工具（必须优先使用，不要凭记忆猜测）：\n"
        "- 调用 get_available_agents → 查看所有活跃 Agent 实体及其已安装 Skills\n"
        "- 调用 manage_agent_skills → 给任意 Agent 添加/移除 Skill\n"
        "- 调用 get_agent_role → 查看任一 Agent 的详细角色定义\n"
        "- 调用 add_mcp_server → 管理 MCP Server 配置\n"
        "收到 Skill 管理请求时：先调用 get_available_agents 确认目标 Agent 存在，再操作。\n"
        "回复简洁、表格优先。操作完成后简要报告结果。"
    ).format(
        agent.name, agent.agent_key,
        json.loads(agent.skills_json or "[]"),
    )

    reply = unified_hermes_chat(
        session=session,
        user=current_user,
        message=req.message,
        agent_key="admin",
        channel="admin_console",
        timeout=240,
        system_prompt_extra=system_prompt_extra,
        skip_persistence=True,
    )

    return ChatControlResponse(
        reply=reply,
        actions_taken=["已通过 Hermes 管理员控制台处理"],
    )
