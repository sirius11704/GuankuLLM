"""
MCP Tools — GuankuLLM 系统暴露给 Hermes 的 7 个工具。

Hermes 通过 MCP 协议自主调用这些工具查询知识库、用户上下文、
对话历史等，不再需要系统预组装 prompt。

每个工具函数签名统一为 (session, **params) -> dict，
由 mcp_server.py 的 JSON-RPC 端点调用。
"""
import logging
import re as _re
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from app.models.user import User, UserRole
from app.models.wecom import WeComBinding
from app.models.feishu import FeishuUserBinding, FeishuBotConfig
from app.models.hermes_persona import HermesPersona
from app.models.hermes_memory import HermesMemory, HermesConversation
from app.models.project import Project
from app.services.knowledge_service import search_knowledge_with_priority, format_knowledge_context
from app.services.token_usage_service import (
    estimate_tokens,
    get_hermes_token_coefficient,
    record_token_usage,
    is_admin,
)

logger = logging.getLogger("mcp.tools")

# ── 工具注册表（供 mcp_server 暴露 tools/list） ──

TOOL_DEFINITIONS = [
    {
        "name": "search_knowledge",
        "description": "搜索工程咨询知识库。返回标题+分类+摘要，不返回完整内容以控制 token。传空 query 可获取项目相关知识。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词，如 '公函模板'、'二类费用计算标准'",
                },
                "limit": {
                    "type": "integer",
                    "description": "返回条数上限，默认 5，最大 10",
                    "default": 5,
                },
                "project_id": {
                    "type": "integer",
                    "description": "关联项目 ID，传此参数时项目文件优先级最高",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_user_context",
        "description": "获取当前用户上下文：角色、偏好、人格配置、绑定信息。每次对话应首先调用此工具了解用户。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {
                    "type": "integer",
                    "description": "系统用户 ID",
                },
                "wecom_user_id": {
                    "type": "string",
                    "description": "企业微信用户 ID（当 user_id 未知时）",
                },
                "feishu_union_id": {
                    "type": "string",
                    "description": "飞书 union_id（当 user_id 未知时）",
                },
            },
        },
    },
    {
        "name": "get_conversation_history",
        "description": "获取用户与 Hermes 的对话历史（最近 N 轮）。可指定 agent_key 筛选特定 Bot 的历史。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "integer", "description": "系统用户 ID"},
                "limit": {"type": "integer", "description": "返回轮数，默认 10", "default": 10},
                "agent_key": {"type": "string", "description": "按 agent 筛选（可选）"},
            },
            "required": ["user_id"],
        },
    },
    {
        "name": "get_agent_role",
        "description": "获取当前 Agent 角色的结构化定义（专业领域、工作指引、输出风格）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_key": {
                    "type": "string",
                    "description": "Agent key，如 document_writer、knowledge_consultant",
                },
            },
            "required": ["agent_key"],
        },
    },
    {
        "name": "record_token_usage",
        "description": "记录本次对话的 token 消耗到系统统计表。Hermes 应在生成回复后调用此工具。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "integer", "description": "系统用户 ID"},
                "input_tokens": {"type": "integer", "description": "输入 token 数"},
                "output_tokens": {"type": "integer", "description": "输出 token 数"},
                "agent_key": {"type": "string", "description": "使用的 Agent key"},
            },
            "required": ["user_id", "input_tokens", "output_tokens"],
        },
    },
    {
        "name": "save_user_memory",
        "description": "将识别到的用户偏好保存到系统长期记忆。仅保存置信度≥0.6 的偏好。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_id": {"type": "integer", "description": "系统用户 ID"},
                "key": {"type": "string", "description": "偏好简短英文 key，如 'reply_style'"},
                "value": {"type": "string", "description": "偏好中文描述，如 '用户偏好简洁回复'"},
                "confidence": {
                    "type": "number",
                    "description": "置信度 0-1，≥0.7 为高置信",
                    "default": 0.6,
                },
                "category": {
                    "type": "string",
                    "description": "分类: preference / habit / fact / instruction",
                    "default": "preference",
                },
            },
            "required": ["user_id", "key", "value"],
        },
    },
    {
        "name": "get_project_context",
        "description": "获取项目摘要信息（名称、类型、WBS 任务数、最近日志）。当用户提及具体项目时调用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "integer", "description": "项目 ID"},
            },
            "required": ["project_id"],
        },
    },
    {
        "name": "manage_agent_skills",
        "description": "给指定 Agent 分配或移除 Skills。管理员 Agent 专用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_key": {"type": "string", "description": "目标 Agent key"},
                "action": {"type": "string", "description": "add 或 remove"},
                "skill_name": {"type": "string", "description": "Skill 名称"},
            },
            "required": ["agent_key", "action", "skill_name"],
        },
    },
    {
        "name": "delegate_task",
        "description": "创建协作子任务并将工作分派给指定的专家 Agent。由 Orchestrator 调用。返回 task_id 用于后续轮询结果。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "agent_key": {
                    "type": "string",
                    "description": "目标专家 Agent 的 key，如 project_planner、cost_analyst",
                },
                "task_description": {
                    "type": "string",
                    "description": "对子任务的描述，告诉专家 Agent 它应该做什么",
                },
                "input_context_json": {
                    "type": "string",
                    "description": "结构化的 handoff 上下文 JSON（可选），包含前置结果、约束条件、验收标准等",
                },
                "user_id": {
                    "type": "integer",
                    "description": "发起请求的用户 ID（用于 token 归属）",
                },
                "username": {
                    "type": "string",
                    "description": "用户名（冗余，方便查询）",
                },
            },
            "required": ["agent_key", "task_description"],
        },
    },
    {
        "name": "get_task_result",
        "description": "获取协作子任务的执行状态和结果。由 Orchestrator 轮询已完成任务的输出。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "integer",
                    "description": "delegate_task 返回的任务 ID",
                },
            },
            "required": ["task_id"],
        },
    },
    {
        "name": "get_available_agents",
        "description": "返回所有活跃 Agent 的目录（名称、agent_key、角色描述、专业领域）。Orchestrator 分解任务前调用以了解可用专家。",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "add_mcp_server",
        "description": "向 Hermes mcp.json 添加新的 MCP Server。管理员 Agent 专用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "server_name": {"type": "string", "description": "MCP Server 名称"},
                "server_type": {"type": "string", "description": "http 或 stdio"},
                "url": {"type": "string", "description": "HTTP URL 或 stdio 命令"},
                "headers_json": {"type": "string", "description": "HTTP headers JSON（可选）"},
            },
            "required": ["server_name", "server_type", "url"],
        },
    },
]


def _resolve_user(session, user_id=0, wecom_user_id="", feishu_union_id=""):
    """根据任一标识解析系统用户。"""
    if user_id:
        return session.get(User, user_id)
    if wecom_user_id:
        binding = session.exec(
            select(WeComBinding).where(
                WeComBinding.wecom_user_id == wecom_user_id,
                WeComBinding.is_active == True,
            )
        ).first()
        if binding:
            return session.get(User, binding.system_user_id)
    if feishu_union_id:
        fb = session.exec(
            select(FeishuUserBinding).where(
                FeishuUserBinding.feishu_union_id == feishu_union_id,
                FeishuUserBinding.is_active == True,
            )
        ).first()
        if fb and fb.system_user_id:
            return session.get(User, fb.system_user_id)
    return None


# ── 工具实现 ──


def tool_search_knowledge(session, query="", limit=5, project_id=0):
    """搜索知识库。"""
    try:
        pid = project_id if project_id else None
        actual_limit = min(max(limit, 1), 10)
        items = search_knowledge_with_priority(query, pid, session, limit=actual_limit)
        context = format_knowledge_context(items)

        results = []
        for item in items[:actual_limit]:
            results.append({
                "id": item.id,
                "title": item.title or "",
                "category": item.category or "通用文件",
                "tags": item.tags or "",
                "summary": (item.content_summary or "")[:300],
                "task_node": item.task_node or "",
            })

        return {
            "success": True,
            "count": len(results),
            "context": context,
            "items": results,
        }
    except Exception as e:
        logger.error("search_knowledge FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200], "items": []}


def tool_get_user_context(session, user_id=0, wecom_user_id="", feishu_union_id=""):
    """获取用户上下文。"""
    try:
        user = _resolve_user(session, user_id, wecom_user_id, feishu_union_id)
        if not user:
            return {
                "success": False, "error": "用户未找到",
                "preferences": [], "persona": None, "bindings": [],
            }

        uid = user.id

        # 偏好记忆（top 5 高置信度）
        mems = session.exec(
            select(HermesMemory)
            .where(HermesMemory.user_id == uid, HermesMemory.confidence >= 0.5)
            .order_by(HermesMemory.confidence.desc())
            .limit(5)
        ).all()
        preferences = [
            {
                "key": m.key, "value": m.value, "confidence": m.confidence,
                "category": m.category or "preference",
                "source": getattr(m, "source", "inferred") or "inferred",
            }
            for m in mems
        ]

        # 企微绑定
        wecom_bindings = []
        wb = session.exec(
            select(WeComBinding).where(
                WeComBinding.system_user_id == uid, WeComBinding.is_active == True,
            )
        ).first()
        if wb:
            wecom_bindings.append({
                "type": "wecom", "wecom_user_id": wb.wecom_user_id,
                "priority": wb.priority, "daily_limit": wb.daily_limit,
                "messages_today": wb.messages_today,
            })

        # 飞书绑定
        feishu_bindings = []
        fbs = session.exec(
            select(FeishuUserBinding).where(
                FeishuUserBinding.system_user_id == uid,
                FeishuUserBinding.is_active == True,
            )
        ).all()
        for fb in fbs:
            feishu_bindings.append({
                "type": "feishu", "union_id": fb.feishu_union_id,
                "name": fb.feishu_name,
            })

        # 人格配置
        persona = None
        if wb:
            p = session.exec(
                select(HermesPersona).where(HermesPersona.binding_id == wb.id)
            ).first()
            if p:
                persona = {
                    "agent_key": p.agent_key, "self_name": p.self_name,
                    "user_title": p.user_title, "capabilities": p.capabilities,
                    "custom_prompt": p.custom_prompt,
                }

        return {
            "success": True,
            "user": {
                "id": uid, "username": user.username,
                "full_name": user.full_name or user.username,
                "role": user.role.value if user.role else "Guest",
                "is_admin": user.role == UserRole.ADMIN,
            },
            "preferences": preferences,
            "persona": persona,
            "bindings": wecom_bindings + feishu_bindings,
        }
    except Exception as e:
        logger.error("get_user_context FAILED | error=%s", str(e)[:200])
        return {
            "success": False, "error": str(e)[:200],
            "preferences": [], "persona": None, "bindings": [],
        }


def tool_get_conversation_history(session, user_id=0, limit=10, agent_key=""):
    """获取对话历史。"""
    try:
        query = select(HermesConversation).where(
            HermesConversation.user_id == user_id,
        )
        if agent_key:
            query = query.where(HermesConversation.agent_key == agent_key)

        rows = session.exec(
            query.order_by(HermesConversation.created_at.desc()).limit(min(limit, 30))
        ).all()

        conversations = []
        for h in reversed(rows):
            conversations.append({
                "id": h.id,
                "agent_key": h.agent_key,
                "user_message": h.user_message[:500],
                "hermes_reply": h.hermes_reply[:800],
                "created_at": h.created_at.isoformat() if h.created_at else "",
            })

        return {
            "success": True, "count": len(conversations),
            "conversations": conversations,
        }
    except Exception as e:
        logger.error("get_conversation_history FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200], "conversations": []}


def tool_get_agent_role(session, agent_key=""):
    """获取 Agent 角色定义（含已安装Skills列表）。"""
    try:
        from app.services.lobster_client import AGENT_MAP_DETAIL, AGENT_MAP

        detail = AGENT_MAP_DETAIL.get(agent_key) if agent_key else None
        result = {
            "success": True, "agent_key": agent_key,
        }

        if detail:
            result.update({
                "role": detail["role"],
                "expertise": detail.get("expertise", ""),
                "guidelines": detail.get("guidelines", []),
                "output_style": detail.get("output_style", ""),
            })
        else:
            role_line = AGENT_MAP.get(agent_key, "专业的工程咨询助手")
            result.update({
                "role": role_line,
                "expertise": "", "guidelines": [],
                "output_style": "结构化输出，专业简洁。",
            })

        # 查询 DB Agent 记录返回已安装 skills
        try:
            import json as _j
            from sqlmodel import select as _s
            from app.models.agent import Agent as _Agent
            agent_rec = session.exec(_s(_Agent).where(_Agent.agent_key == agent_key)).first()
            if agent_rec and agent_rec.skills_json:
                result["skills"] = _j.loads(agent_rec.skills_json)
                result["bound_mcp"] = agent_rec.bound_mcp or "guanku"
        except Exception:
            result["skills"] = []
            result["bound_mcp"] = "guanku"

        return result
    except Exception as e:
        logger.error("get_agent_role FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200]}


def tool_record_token_usage(session, user_id=0, input_tokens=0,
                            output_tokens=0, agent_key=""):
    """记录 token 消耗。"""
    try:
        if user_id <= 0 or (input_tokens + output_tokens) <= 0:
            return {"success": False, "error": "无效参数"}

        user = session.get(User, user_id)
        if not user:
            return {"success": False, "error": "用户不存在"}

        description = f"Hermes MCP {agent_key}" if agent_key else "Hermes MCP"
        from app.services.token_usage_service import record_token_usage as _record
        transaction = _record(
            session=session, user=user,
            input_tokens=input_tokens, output_tokens=output_tokens,
            description=description,
        )

        return {
            "success": True,
            "message": "已记录 {} token".format(input_tokens + output_tokens),
            "transaction_id": transaction.id if transaction else 0,
        }
    except Exception as e:
        err_msg = str(e.detail) if hasattr(e, "detail") else str(e)[:200]
        logger.error("record_token_usage FAILED | error=%s", err_msg)
        return {"success": False, "error": err_msg}


def tool_save_user_memory(session, user_id=0, key="", value="",
                          confidence=0.6, category="preference"):
    """保存用户偏好记忆。"""
    try:
        if not key or not value or user_id <= 0:
            return {"success": False, "error": "缺少必填参数"}

        existing = session.exec(
            select(HermesMemory).where(
                HermesMemory.user_id == user_id,
                HermesMemory.key == key,
                HermesMemory.value == value,
            )
        ).first()

        if existing:
            existing.confidence = min(1.0, max(confidence, existing.confidence))
            existing.updated_at = datetime.now()
            session.add(existing)
            session.commit()
            return {
                "success": True, "action": "updated",
                "key": key, "confidence": existing.confidence,
            }

        mem = HermesMemory(
            user_id=user_id, key=key, value=value,
            confidence=confidence, category=category,
        )
        session.add(mem)
        session.commit()
        session.refresh(mem)
        return {
            "success": True, "action": "created",
            "id": mem.id, "key": key, "confidence": confidence,
        }
    except Exception as e:
        logger.error("save_user_memory FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200]}


def tool_get_project_context(session, project_id=0):
    """获取项目上下文。"""
    try:
        project = session.get(Project, project_id)
        if not project:
            return {"success": False, "error": "项目不存在"}

        from app.models.project import Task, WorkLog

        tasks = session.exec(
            select(Task).where(Task.project_id == project_id)
        ).all()

        logs = session.exec(
            select(WorkLog).where(WorkLog.project_id == project_id)
            .order_by(WorkLog.date.desc()).limit(5)
        ).all()

        return {
            "success": True,
            "project": {
                "id": project.id, "name": project.name,
                "location": getattr(project, "location", ""),
                "type": getattr(project, "type", ""),
                "status": getattr(project, "status", ""),
                "start_date": str(getattr(project, "start_date", "")),
                "end_date": str(getattr(project, "end_date", "")),
            },
            "task_count": len(tasks),
            "tasks": [
                {
                    "id": t.id, "name": t.name,
                    "status": getattr(t, "status", ""),
                    "assignee": getattr(t, "assignee", ""),
                }
                for t in tasks[:10]
            ],
            "recent_logs": [
                {
                    "id": log_rec.id,
                    "date": str(getattr(log_rec, "date", "")),
                    "content": (getattr(log_rec, "content", "") or "")[:300],
                }
                for log_rec in logs
            ],
        }
    except Exception as e:
        logger.error("get_project_context FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200]}


def tool_manage_agent_skills(session, agent_key="", action="", skill_name=""):
    """管理 Agent Skills：给指定 Agent 添加或移除 Skill。"""
    try:
        from app.models.agent import Agent
        import json as _json

        agent = session.exec(
            select(Agent).where(Agent.agent_key == agent_key, Agent.is_active == True)
        ).first()
        if not agent:
            return {"success": False, "error": "Agent 不存在: {}".format(agent_key)}

        skills = []
        try:
            skills = _json.loads(agent.skills_json or "[]")
        except Exception:
            skills = []

        if action == "add":
            if skill_name in skills:
                return {"success": True, "action": "noop", "message": "{} 已安装，无需重复".format(skill_name)}
            skills.append(skill_name)
            agent.skills_json = _json.dumps(skills, ensure_ascii=False)
            agent.updated_at = datetime.now()
            session.add(agent)
            session.commit()
            logger.info("Skill added to agent | agent=%s skill=%s", agent_key, skill_name)
            return {"success": True, "action": "added", "agent_key": agent_key, "skill": skill_name, "current_skills": skills}

        if action == "remove":
            if skill_name not in skills:
                return {"success": True, "action": "noop", "message": "{} 未安装".format(skill_name)}
            skills.remove(skill_name)
            agent.skills_json = _json.dumps(skills, ensure_ascii=False)
            agent.updated_at = datetime.now()
            session.add(agent)
            session.commit()
            logger.info("Skill removed from agent | agent=%s skill=%s", agent_key, skill_name)
            return {"success": True, "action": "removed", "agent_key": agent_key, "skill": skill_name, "current_skills": skills}

        return {"success": False, "error": "无效操作: {}，仅支持 add/remove".format(action)}
    except Exception as e:
        logger.error("manage_agent_skills FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200]}


def tool_add_mcp_server(session, server_name="", server_type="http", url="", headers_json=""):
    """向 hermes/mcp.json 添加新的 MCP Server 配置。"""
    try:
        from app.services.hermes_client import HERMES_MCP_CONFIG
        import json as _json, os as _os

        path = HERMES_MCP_CONFIG
        if not _os.path.isfile(path):
            return {"success": False, "error": "mcp.json 不存在: {}".format(path)}

        with open(path, "r", encoding="utf-8") as f:
            config = _json.load(f)

        if not config.get("mcpServers"):
            config["mcpServers"] = {}

        if server_name in config["mcpServers"]:
            return {"success": False, "error": "MCP Server '{}' 已存在".format(server_name)}

        entry = {"type": server_type, "url": url}
        if headers_json:
            try:
                entry["headers"] = _json.loads(headers_json)
            except _json.JSONDecodeError:
                return {"success": False, "error": "headers_json 不是合法 JSON"}

        # Backup
        backups_dir = _os.path.join(_os.path.dirname(path), ".backups")
        _os.makedirs(backups_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = _os.path.join(backups_dir, "mcp.json.{}.bak".format(ts))
        with open(path, "r", encoding="utf-8") as src:
            with open(backup_path, "w", encoding="utf-8") as dst:
                dst.write(src.read())

        config["mcpServers"][server_name] = entry

        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            _json.dump(config, f, indent=2, ensure_ascii=False)
        _os.replace(tmp, path)

        logger.info("MCP server added | name=%s type=%s url=%s", server_name, server_type, url[:60])
        return {"success": True, "action": "added", "server_name": server_name, "type": server_type}
    except Exception as e:
        logger.error("add_mcp_server FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200]}


def tool_delegate_task(session, agent_key="", task_description="", input_context_json="", user_id=0, username=""):
    """创建协作子任务，由指定 agent 执行。返回 task_id 供 get_task_result 轮询。"""
    try:
        from app.models.collaboration import CollaborationTask
        import uuid, json

        session_key = str(uuid.uuid4())

        ctx = input_context_json
        if isinstance(ctx, str) and ctx:
            try:
                parsed = json.loads(ctx)
                ctx = json.dumps(parsed, ensure_ascii=False)
            except json.JSONDecodeError:
                pass

        task = CollaborationTask(
            session_key=session_key,
            agent_key=agent_key,
            status="queued",
            input_context_json=ctx,
            user_id=user_id or 0,
            username=username or "",
        )
        session.add(task)
        session.commit()
        session.refresh(task)

        logger.info(
            "delegate_task CREATED | task_id=%s agent=%s user=%s",
            task.id, agent_key, user_id,
        )
        return {
            "success": True,
            "task_id": task.id,
            "session_key": session_key,
            "agent_key": agent_key,
            "status": "queued",
            "message": f"Task {task.id} queued for agent '{agent_key}'",
        }
    except Exception as e:
        logger.error("delegate_task FAILED | error=%s", str(e)[:200])
        try:
            session.rollback()
        except Exception:
            pass
        return {"success": False, "error": str(e)[:200]}


def tool_get_task_result(session, task_id=0):
    """获取协作子任务的执行结果。"""
    try:
        from app.models.collaboration import CollaborationTask

        task = session.get(CollaborationTask, task_id)
        if not task:
            return {"success": False, "error": f"Task {task_id} not found", "status": "unknown"}

        return {
            "success": True,
            "task_id": task.id,
            "session_key": task.session_key,
            "agent_key": task.agent_key,
            "status": task.status,
            "input_context": task.input_context_json,
            "output_result": task.output_result_json,
            "error_message": task.error_message,
            "retry_count": task.retry_count,
            "created_at": task.created_at.isoformat() if task.created_at else "",
            "updated_at": task.updated_at.isoformat() if task.updated_at else "",
        }
    except Exception as e:
        logger.error("get_task_result FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200], "status": "unknown"}


def tool_get_available_agents(session):
    """返回所有活跃 Agent 的目录。Orchestrator 用于发现可用的专家。"""
    try:
        from app.models.agent import Agent as AgentModel
        from app.services.lobster_client import AGENT_MAP_DETAIL

        agents = session.exec(
            select(AgentModel).where(AgentModel.is_active == True)
        ).all()

        result = []
        for a in agents:
            detail = AGENT_MAP_DETAIL.get(a.agent_key, {})
            result.append({
                "agent_key": a.agent_key,
                "name": a.name,
                "role_description": a.role_description or detail.get("role", ""),
                "expertise": detail.get("expertise", ""),
                "bound_mcp": a.bound_mcp or "guanku",
                "capabilities": detail.get("guidelines", []),
            })

        has_orch = any(a["agent_key"] == "orchestrator" for a in result)
        if not has_orch:
            result.append({
                "agent_key": "orchestrator",
                "name": "协调中枢",
                "role_description": "任务分解与调度中枢，将复杂请求拆解为子任务并分派给专家 Agent，汇总合成最终结果。",
                "expertise": "任务拆解、Agent 调度、结果合成",
                "bound_mcp": "guanku",
                "capabilities": ["decompose", "delegate", "synthesize"],
            })

        return {
            "success": True,
            "count": len(result),
            "agents": result,
        }
    except Exception as e:
        logger.error("get_available_agents FAILED | error=%s", str(e)[:200])
        return {"success": False, "error": str(e)[:200], "agents": []}


# ── 工具调度表 ──

TOOL_HANDLERS = {
    "search_knowledge": tool_search_knowledge,
    "get_user_context": tool_get_user_context,
    "get_conversation_history": tool_get_conversation_history,
    "get_agent_role": tool_get_agent_role,
    "record_token_usage": tool_record_token_usage,
    "save_user_memory": tool_save_user_memory,
    "get_project_context": tool_get_project_context,
    "manage_agent_skills": tool_manage_agent_skills,
    "add_mcp_server": tool_add_mcp_server,
    "delegate_task": tool_delegate_task,
    "get_task_result": tool_get_task_result,
    "get_available_agents": tool_get_available_agents,
}


def dispatch_tool(session, tool_name, params):
    """分发工具调用。"""
    handler = TOOL_HANDLERS.get(tool_name)
    if not handler:
        return {"success": False, "error": "未知工具: {}".format(tool_name)}
    try:
        return handler(session, **params)
    except TypeError as e:
        return {"success": False, "error": "参数错误: {}".format(e)}
    except Exception as e:
        logger.exception("Tool dispatch FAILED | tool=%s", tool_name)
        return {"success": False, "error": "工具执行异常: {}".format(str(e)[:200])}
