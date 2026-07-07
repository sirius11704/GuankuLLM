"""
企业微信智能机器人消息处理服务

处理智能机器人 (Smart Bot) 消息：
1. 解析 JSON 消息字段
2. 识别绑定码指令
3. 记录消息日志
4. 意图识别 → 快慢路径分离
5. 路由到 Hermes → 通过 response_url 回复
"""
import json
import logging
import os
import re
import threading
from datetime import datetime

import requests
from sqlmodel import Session, select

from app.models.user import User
from app.models.agent import Agent
from app.models.wecom import WeComBinding, WeComBindingCode, WeComMessageLog
from app.services.hermes_client import get_hermes_client, TIMEOUT_PRESETS
from app.models.hermes_memory import HermesConversation
from app.services.wecom_intent_service import detect_intent

logger = logging.getLogger("wecom.message")

_hermes = get_hermes_client()


# ── 回复 ──

def _reply(response_url: str, content: str) -> bool:
    """通过智能机器人 response_url 回复消息"""
    if not response_url:
        return False
    try:
        r = requests.post(
            response_url,
            json={"msgtype": "text", "text": {"content": content}},
            timeout=10,
        )
        return r.status_code == 200
    except Exception:
        return False


# ── 主入口 ──

def handle_smartbot_message(session: Session, msg: dict, response_url: str = ""):
    """处理智能机器人消息主入口"""
    msgid = msg.get("msgid", "")
    msgtype = msg.get("msgtype", "text")
    from_user = msg.get("from", {}).get("userid", "")
    chat_type = msg.get("chattype", "single")

    if msgtype == "text":
        content = msg.get("text", {}).get("content", "").strip()
    elif msgtype == "file":
        _handle_file_message(session, msg, from_user, chat_type, response_url)
        return
    elif msgtype == "event":
        _log_message(session, msgid, from_user, None, "", "event", chat_type, "(事件)")
        return
    elif msgtype == "image":
        _reply(response_url, "抱歉，企业微信暂不支持直接发送图片给我分析。请登录系统 https://guankullm.top/ 在「我的文件」中上传。")
        return
    else:
        return

    if not content:
        return

    _log_message(session, msgid, from_user, None, "", "incoming", chat_type, content[:200])

    # 绑定码指令（最高优先级，不走意图识别）
    m = re.match(r"^绑定\s+(\d{6})$", content)
    if m:
        _do_bind(session, from_user, m.group(1), response_url)
        return

    # 查找绑定
    binding = session.exec(
        select(WeComBinding).where(
            WeComBinding.wecom_user_id == from_user,
            WeComBinding.is_active == True,
        )
    ).first()

    if not binding:
        _reply(response_url,
               "👋 您尚未绑定系统账号。\n请先登录 Web 端 → 系统设置 → 企业微信 → 生成绑定码\n然后在聊天中发送: 绑定 123456（您的绑定码）")
        _log_message(session, msgid, from_user, None, "", "outgoing", chat_type, "[提示绑定]")
        return

    if not _check_rate_limit(binding):
        _reply(response_url, "⚠️ 您今天的消息次数已达上限，请明天再试。")
        _log_message(session, msgid, from_user, binding.system_user_id, "", "outgoing", chat_type, "[限流]")
        return

    binding.last_active = datetime.now()
    binding.messages_today += 1
    session.add(binding)
    session.commit()

    _route_message(session, binding, msgid, chat_type, content, response_url)


# ── 绑定 ──

def _do_bind(session, wecom_user_id: str, code: str, response_url: str):
    bc = session.exec(
        select(WeComBindingCode).where(
            WeComBindingCode.code == code,
            WeComBindingCode.used == False,
            WeComBindingCode.expires_at > datetime.now(),
        )
    ).first()

    if not bc:
        _reply(response_url, "❌ 绑定码无效或已过期（有效期 5 分钟），请重新生成。")
        return

    existing = session.exec(
        select(WeComBinding).where(WeComBinding.system_user_id == bc.system_user_id)
    ).first()

    # 记录当前 CorpID
    from app.models.system import SystemConfig
    corp_cfg = session.get(SystemConfig, "wecom_corp_id")
    curr_corp = corp_cfg.value if corp_cfg else ""

    if existing:
        existing.wecom_user_id = wecom_user_id
        existing.is_active = True
        existing.bound_at = datetime.now()
        existing.wecom_corp_id = curr_corp
        session.add(existing)
    else:
        session.add(WeComBinding(
            wecom_user_id=wecom_user_id,
            system_user_id=bc.system_user_id,
            wecom_corp_id=curr_corp,
        ))

    bc.used = True
    bc.wecom_user_id = wecom_user_id
    bc.used_at = datetime.now()
    session.add(bc)
    session.commit()

    _reply(response_url, "✅ 绑定成功！您现在可以通过企业微信与系统交互。\n您的优先级: 普通 | 每日限额: 50条")


# ── 速率限制 ──

def _check_rate_limit(binding: WeComBinding) -> bool:
    """检查速率限制，自动跨天重置计数器并持久化。"""
    from datetime import date as _date
    from app.database import engine as _engine
    from sqlmodel import Session as _Session
    today = _date.today()
    last_reset = binding.last_reset_date.date() if binding.last_reset_date else None
    if last_reset != today:
        # 跨天自动重置并持久化
        binding.messages_today = 0
        binding.last_reset_date = datetime.now()
        # 保存到数据库（使用独立 session 避免事务冲突）
        try:
            with _Session(_engine) as _s:
                _b = _s.get(WeComBinding, binding.id)
                if _b:
                    _b.messages_today = 0
                    _b.last_reset_date = datetime.now()
                    _s.add(_b)
                    _s.commit()
        except Exception:
            pass
    return binding.messages_today < binding.daily_limit


# ── 消息路由（核心） ──

def _route_message(session, binding, msgid, chat_type, content, response_url):
    """根据意图将消息路由到不同处理器。

    - create_agent → 快路径：直接写DB + 立即回复；慢路径：后台安装skills
    - install_skill / search_skills → Hermes 搜索 + 安装
    - general_chat → Hermes 对话
    """
    user = session.get(User, binding.system_user_id)
    user_name = user.full_name or user.username if user else "用户"

    logger.info(
        "Message routing | msgid=%s user_id=%s user=%s content_len=%d",
        msgid, binding.system_user_id, user_name, len(content),
    )

    # 意图识别
    intent = detect_intent(content)
    logger.info(
        "Intent detected | msgid=%s intent=%s confidence=%.2f params=%s",
        msgid, intent.intent, intent.confidence,
        json.dumps(intent.params, ensure_ascii=False)[:200],
    )

    if intent.intent == "create_agent":
        _handle_create_agent(session, user, binding, msgid, chat_type, intent.params, content, response_url)
    elif intent.intent in ("install_skill", "search_skills"):
        _handle_skill_operation(session, user, binding, msgid, chat_type, intent, content, response_url)
    elif intent.intent == "create_schedule":
        _handle_create_schedule(session, user, binding, msgid, chat_type, intent.params, content, response_url)
    elif intent.intent == "write_daily_log":
        _handle_write_daily_log(session, user, binding, msgid, chat_type, intent.params, content, response_url)
    else:
        _handle_general_chat(session, user, binding, msgid, chat_type, content, response_url)


# ── Agent 创建处理 ──

def _handle_create_agent(session, user, binding, msgid, chat_type, params, content, response_url):
    """处理 '创建 Agent' 意图。

    快速路径（同步）: 在 DB 中创建 Agent 记录 → 立即回复
    慢速路径（异步）: 后台搜索和安装 skills
    """
    agent_name = params.get("agent_name", "").strip()
    description = params.get("description", "").strip()
    needs_skills = params.get("needs_skills", False)
    needs_web_search = params.get("needs_web_search", False)

    logger.info(
        "Create agent request | msgid=%s name=%s needs_skills=%s needs_web=%s",
        msgid, agent_name, needs_skills, needs_web_search,
    )

    # 如果没有提取到名称，回退到 Hermes 通用对话
    if not agent_name:
        logger.warning("No agent name extracted, fallback to general chat | msgid=%s", msgid)
        _handle_general_chat(session, user, binding, msgid, chat_type, content, response_url)
        return

    # ── 快速路径：创建 DB 记录 ──
    try:
        existing = session.exec(select(Agent).where(Agent.name == agent_name)).first()
        if existing:
            _reply(response_url, f"⚠️ Agent『{agent_name}』已存在，无需重复创建。")
            _log_message(session, msgid, binding.wecom_user_id, binding.system_user_id,
                         user.username, "outgoing", chat_type, f"[Agent已存在: {agent_name}]")
            return

        # 补充描述中的联网需求
        full_desc = description
        if needs_web_search and "联网" not in full_desc:
            full_desc = description + "（支持联网搜索）"

        agent = Agent(
            name=agent_name,
            role_description=full_desc,
            agent_key="general_consulting",
            bound_mcp="guanku",
            skills_json="[]",
            is_active=True,
        )
        session.add(agent)
        session.commit()
        session.refresh(agent)
        logger.info("Agent created in DB | agent_id=%d name=%s msgid=%s", agent.id, agent_name, msgid)

    except Exception as e:
        logger.exception("Failed to create agent in DB | name=%s msgid=%s", agent_name, msgid)
        _reply(response_url, f"❌ 创建 Agent『{agent_name}』失败：{e}")
        return

    # ── 立即回复 ──
    reply_parts = [f"✅ Agent『{agent_name}』已创建成功！"]
    if full_desc:
        reply_parts.append(f"📝 角色描述：{full_desc[:150]}")
    if needs_skills:
        reply_parts.append("🔍 正在后台搜索和安装相关 Skills，完成后会通知您...")
    reply = "\n".join(reply_parts)
    _reply(response_url, reply)
    _log_message(session, msgid, binding.wecom_user_id, binding.system_user_id,
                 user.username, "outgoing", chat_type, f"[Agent已创建: {agent_name}]")

    # ── 慢速路径：后台搜索安装 skills ──
    if needs_skills:
        threading.Thread(
            target=_background_skill_setup,
            args=(agent.id, agent_name, full_desc, user.id, user_name, response_url, msgid),
            daemon=True,
        ).start()


# ── 后台 Skill 安装 ──

def _background_skill_setup(agent_id, agent_name, description, user_id, user_name, response_url, msgid):
    """后台线程：搜索和安装 skills，完成后通知用户。

    使用独立的 DB session，避免与 FastAPI 请求 session 冲突。
    """
    from app.database import engine

    logger.info("BG skill setup START | agent_id=%d name=%s msgid=%s", agent_id, agent_name, msgid)

    try:
        with Session(engine) as bg_session:
            # Step 1: 让 Hermes 搜索相关 skills
            search_prompt = (
                f"你需要为 Agent『{agent_name}』搜索相关的 skills。\n"
                f"Agent 功能描述：{description}\n\n"
                f"请执行以下操作：\n"
                f"1. 使用 `hermes skills search` 搜索与上述功能相关的 skills\n"
                f"2. 对找到的每个相关 skill，使用 `hermes skills install` 安装\n"
                f"3. 安装完成后，列出所有已安装的 skill 名称\n\n"
                f"请用 JSON 格式回复："
                f'{{"skills_found": ["skill1", "skill2"], "skills_installed": ["skill1"], "errors": []}}'
            )

            result = _hermes.call(
                search_prompt,
                timeout=TIMEOUT_PRESETS["heavy"],  # 300s，网络操作可能很慢
                log_context={"msgid": msgid, "agent_id": agent_id, "operation": "skill_setup"},
            )

            installed: list = []
            if result.ok:
                try:
                    parsed = json.loads(result.stdout)
                    installed = parsed.get("skills_installed", [])
                    if not installed:
                        installed = parsed.get("skills_found", [])
                except (json.JSONDecodeError, TypeError):
                    logger.warning(
                        "BG skill result not valid JSON | agent_id=%d output_head=%s",
                        agent_id, result.stdout[:200],
                    )

            # Step 2: 更新 Agent 的 skills_json
            if installed:
                agent = bg_session.get(Agent, agent_id)
                if agent:
                    existing_skills = json.loads(agent.skills_json or "[]")
                    for s in installed:
                        if s not in existing_skills:
                            existing_skills.append(s)
                    agent.skills_json = json.dumps(existing_skills, ensure_ascii=False)
                    agent.updated_at = datetime.now()
                    bg_session.add(agent)
                    bg_session.commit()
                    logger.info(
                        "Skills updated for agent %d: %s", agent_id, existing_skills,
                    )

            # Step 3: 通知用户
            if installed:
                msg = (
                    f"🎉 Agent『{agent_name}』技能安装完成！\n"
                    f"已安装技能：{', '.join(installed)}\n"
                    f"您现在可以通过企业微信与该 Agent 对话了。"
                )
            elif result.error_type == "timeout":
                msg = (
                    f"⏱ Agent『{agent_name}』技能搜索超时（300s）。\n"
                    f"建议：在 Web 管理台手动搜索和安装 skills。\n"
                    f"Agent 本身已创建成功，可以正常使用。"
                )
            else:
                msg = (
                    f"⚠️ Agent『{agent_name}』技能自动安装未完成。\n"
                    f"原因：{result.error_type or '未知错误'}\n"
                    f"Agent 已创建成功，您可以稍后在 Web 管理台手动安装 skills。"
                )

            _reply(response_url, msg)
            logger.info(
                "BG skill setup DONE | agent_id=%d skills_count=%d ok=%s",
                agent_id, len(installed), result.ok,
            )

    except Exception:
        logger.exception(
            "BG skill setup FAILED | agent_id=%d name=%s msgid=%s",
            agent_id, agent_name, msgid,
        )
        _reply(response_url,
               f"❌ Agent『{agent_name}』技能安装过程发生异常。\nAgent 已创建成功，请手动安装 skills。")


# ── Skill 操作处理 ──

def _handle_skill_operation(session, user, binding, msgid, chat_type, intent, content, response_url):
    """处理 skill 搜索/安装请求 — 通过 unified_hermes_service 处理。"""
    from app.services.unified_hermes_service import unified_hermes_chat

    logger.info("Skill operation | msgid=%s intent=%s", msgid, intent.intent)

    try:
        reply = unified_hermes_chat(
            session=session,
            user=user,
            message=content,
            agent_key="knowledge_consultant",
            channel="wecom",
            binding=binding,
            timeout=300,
            system_prompt_extra="用户正在搜索或安装 Hermes skills。请执行相应的操作并回复结果。",
        )
    except Exception as e:
        logger.exception("Skill op failed | msgid=%s", msgid)
        reply = f"⚠️ Skill 操作失败: {e}"

    if len(reply) > 2000:
        reply = reply[:1990] + "\n…(已截断)"

    _reply(response_url, reply)
    _log_message(session, msgid, binding.wecom_user_id, binding.system_user_id,
                 user.username, "outgoing", chat_type, reply[:200])


# ── 日程 & 日报处理 ──

def _handle_create_schedule(session, user, binding, msgid, chat_type, params, content, response_url):
    """快路径处理日程创建（不经过 Hermes LLM，毫秒级响应）"""
    from app.services.agent_service import create_schedule as agent_create_schedule

    if not user:
        _reply(response_url, "未找到对应用户，请先绑定企业微信。\n发送「绑定 XXXXXX」完成绑定（6位验证码从网页端获取）。")
        return

    result = agent_create_schedule(
        name=params.get("name", "日程"),
        schedule_date_str=params.get("schedule_date_str", ""),
        project_name=params.get("project_name"),
        description=params.get("description", content[:200]),
        schedule_type=params.get("schedule_type", "normal"),
        session=session,
        current_user=user,
    )
    _reply(response_url, result)
    logger.info("Schedule created | user=%s result=%s", user.full_name, result[:100])


def _handle_write_daily_log(session, user, binding, msgid, chat_type, params, content, response_url):
    """快路径处理日报提交"""
    from app.services.agent_service import write_daily_log as agent_write_log

    if not user:
        _reply(response_url, "未找到对应用户，请先绑定企业微信。\n发送「绑定 XXXXXX」完成绑定（6位验证码从网页端获取）。")
        return

    if not params.get("project_name"):
        _reply(response_url, "请指定项目名称，例如：写日报 北京大兴国际机场项目 内容：今天完成了监理巡查和材料验收工作。")
        return

    result = agent_write_log(
        project_name=params["project_name"],
        content=params.get("content", content),
        session=session,
        current_user=user,
    )
    _reply(response_url, result)
    logger.info("Daily log | user=%s result=%s", user.full_name, result[:100])


# ── 通用对话处理 ──

def _handle_general_chat(session, user, binding, msgid, chat_type, content, response_url):
    """通用对话：通过 unified_hermes_service 处理（始终搜索知识库，统一上下文）。

    管理员指令（hermes状态/系统状态/hermes修复/终止任务）优先本地处理。
    """
    from app.services.unified_hermes_service import unified_hermes_chat, handle_admin_command

    # 检查用户是否刚通过企业微信发送了文件（60秒内），避免 Hermes 在无文件上下文时乱回复
    from datetime import timedelta
    from app.models.wecom_file_task import WeComFileTask
    recent_file_task = session.exec(
        select(WeComFileTask).where(
            WeComFileTask.user_id == user.id,
            WeComFileTask.status == "pending_upload",
            WeComFileTask.created_at >= datetime.now() - timedelta(seconds=60),
        ).order_by(WeComFileTask.created_at.desc())
    ).first()
    if recent_file_task:
        if content not in recent_file_task.original_message:
            recent_file_task.original_message = recent_file_task.original_message + "
追加指令: " + content
            session.add(recent_file_task); session.commit()
        _reply(response_url,
            "您刚才发送了文件，我已记录您的需求：
「" + content[:100] + "」

"
            "请登录系统上传文件后，我会自动按此指令处理：
"
            "https://guankullm.top/my-files

"
            "(任务 " + str(recent_file_task.id) + "，有效 5 分钟)"
        )
        return


    # 管理员指令拦截（本地处理，不经过 Hermes）
    admin_reply, handled = handle_admin_command(session, user, content)
    if handled:
        _reply(response_url, admin_reply)
        _log_message(session, msgid, binding.wecom_user_id, binding.system_user_id,
                     "admin" if user.username else "?", "outgoing", chat_type, "[管理员指令]")
        return

    # 统一入口：知识库搜索 + Hermes
    try:
        reply = unified_hermes_chat(
            session=session,
            user=user,
            message=content,
            agent_key="general_consulting",
            channel="wecom",
            binding=binding,
        )
    except Exception as e:
        logger.exception("Unified Hermes chat failed | msgid=%s user_id=%d", msgid, user.id)
        reply = "⚠️ AI 引擎处理异常，请稍后重试。"

    if len(reply) > 2000:
        reply = reply[:1990] + "\n…(已截断)"

    _reply(response_url, reply)
    _log_message(session, msgid, binding.wecom_user_id, binding.system_user_id,
                 user.username, "outgoing", chat_type, reply[:200])


# ── 消息日志 ──

def _handle_file_message(session, msg, from_user, chat_type, response_url):
    """处理企微文件消息：关联前序文本指令，创建任务"""
    from app.models.wecom_file_task import WeComFileTask

    binding = session.exec(select(WeComBinding).where(
        WeComBinding.wecom_user_id == from_user, WeComBinding.is_active == True
    )).first()
    if not binding:
        _reply(response_url, "请先绑定系统账号。发送「绑定 XXXXXX」完成绑定。"); return

    user = session.get(User, binding.system_user_id)
    if not user:
        _reply(response_url, "未找到对应用户。"); return

    filename = msg.get("file", {}).get("file_name", "未知文件")

    # 关联 60 秒内的前序文本消息作为文件处理指令
    from datetime import timedelta
    last_conv = session.exec(
        select(HermesConversation)
        .where(HermesConversation.user_id == user.id, HermesConversation.created_at >= datetime.now() - timedelta(seconds=60))
        .order_by(HermesConversation.created_at.desc())
    ).first()

    context = "通过企业微信发送文件: " + filename
    hint = ""
    if last_conv:
        context = "用户需求: " + last_conv.user_message[:300] + "\n文件: " + filename
        hint = "\n我理解您需要对文件进行：" + last_conv.user_message[:80]

    task = WeComFileTask(
        user_id=user.id, user_name=user.full_name or user.username,
        wecom_user_id=from_user,
        original_message=context,
        action_description="根据用户需求分析文件" + filename,
        status="pending_upload",
    )
    session.add(task); session.commit()

    _reply(response_url,
        "📎 收到文件「" + filename + "」" + hint + "\n\n"
        "请登录系统上传文件：\nhttps://guankullm.top/my-files\n\n"
        "上传后 Hermes 自动按指令分析。⏰ 5分钟（任务 " + str(task.id) + "）"
    )


def _log_message(session, msgid, wecom_user_id, system_user_id, username,
                 direction, chat_type, content_preview):
    try:
        session.add(WeComMessageLog(
            msgid=msgid, wecom_user_id=wecom_user_id,
            system_user_id=system_user_id, username=username,
            direction=direction, content=content_preview,
            content_preview=content_preview[:100] if content_preview else "", chat_type=chat_type,
        ))
        session.commit()
    except Exception:
        pass
