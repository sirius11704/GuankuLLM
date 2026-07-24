"""
feishu_push_engine.py — 飞书个人推送引擎

负责数据查询、内容生成、1:1 私聊消息发送。
复用 daemon 调度线程，每分钟 tick 检查并触发匹配的订阅。
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timedelta
from typing import Any

import httpx
from sqlmodel import Session, func, select

from app.database import engine
from app.models.feishu import FeishuBotConfig, FeishuUserBinding
from app.models.feishu_push import FeishuPushSubscription
from app.models.user import User, UserRole
from app.services.feishu_report_engine import _cron_match, _get_cached_token

logger = logging.getLogger("feishu.push_engine")

FEISHU_BASE = "https://open.feishu.cn/open-apis"
MSG_URL = f"{FEISHU_BASE}/im/v1/messages"

# ── 频率预设 → cron 映射 ──

FREQUENCY_CRON_MAP: dict[str, str] = {
    "hourly": "0 * * * *",
    "daily_9am": "0 9 * * *",
    "daily_6pm": "0 18 * * *",
    "workday_9am": "0 9 * * 1-5",
    "workday_4pm": "0 16 * * 1-5",
    "weekly_mon": "0 9 * * 1",
    "mon_wed_fri": "0 9 * * 1,3,5",
}

# ── 上次发送缓存（防重复，{subscription_id: "YYYYMMDDHHMM"}） ──
_last_fired: dict[int, str] = {}


def _ensure_default_daily_log_reminders(session: Session) -> None:
    """Create one switchable 16:00 workday reminder for each bound staff user.

    A disabled record is intentionally retained, so a user's explicit choice to
    turn the reminder off is never recreated by the scheduler.
    """
    bot = session.exec(
        select(FeishuBotConfig).where(
            FeishuBotConfig.agent_key == "executive_secretary",
            FeishuBotConfig.is_enabled == True,
        )
    ).first()
    if not bot:
        return

    bound_ids = set(session.exec(
        select(FeishuUserBinding.system_user_id).where(
            FeishuUserBinding.is_active == True,
            FeishuUserBinding.system_user_id.is_not(None),
        )
    ).all())
    if not bound_ids:
        return
    users = session.exec(
        select(User).where(
            User.id.in_(bound_ids),
            User.is_active == True,
            User.role.in_([UserRole.PROJECT_MANAGER, UserRole.ENGINEER]),
        )
    ).all()
    existing_ids = set(session.exec(
        select(FeishuPushSubscription.user_id).where(
            FeishuPushSubscription.template_type == "daily_log_reminder",
        )
    ).all())
    changed = False
    for user in users:
        if user.id in existing_ids:
            continue
        # Executive secretary is a mandatory core assistant for daily work.
        if user.agent_access_configured:
            try:
                allowed = set(json.loads(user.agent_access_json or "[]"))
            except Exception:
                allowed = set()
            if "executive_secretary" not in allowed:
                allowed.add("executive_secretary")
                user.agent_access_json = json.dumps(sorted(allowed), ensure_ascii=False)
                session.add(user)
        session.add(FeishuPushSubscription(
            user_id=user.id,
            bot_id=bot.id,
            template_type="daily_log_reminder",
            frequency="workday_4pm",
            custom_prompt=None,
        ))
        changed = True
    if changed:
        session.commit()
        logger.info("Created default daily-log reminders for newly bound staff")


# ── Async runner（APScheduler 线程无 event loop，需创建新 loop） ──

def _run_async(coro):
    """在同步线程中安全运行 async 协程。"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ── 发送消息到 1:1 私聊 ──

async def _send_to_user(
    bot: FeishuBotConfig,
    receive_id: str,
    content: str | dict,
    msg_type: str = "interactive",
    receive_id_type: str = "union_id",
) -> tuple[bool, str]:
    """Send a 1:1 message and retain the Feishu failure reason for callers."""
    token = _get_cached_token(bot.app_id, bot.app_secret)
    if not token:
        return False, "无法获取执行秘书应用凭证"

    body: dict[str, Any] = {
        "receive_id": receive_id,
        "msg_type": msg_type,
        "content": content if msg_type == "text" else json.dumps(content, ensure_ascii=False),
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                MSG_URL,
                params={"receive_id_type": receive_id_type},
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
            )
            data = resp.json()
            if data.get("code") != 0:
                logger.error("1:1 message send failed: code=%s msg=%s", data.get("code"), data.get("msg"))
                return False, f"飞书接口错误（{data.get('code')}）：{data.get('msg') or '未知错误'}"
            logger.info("1:1 message sent to %s=%s via bot %s", receive_id_type, receive_id[-12:], bot.bot_name)
            return True, ""
    except Exception as e:
        logger.error("1:1 message send error: %s", str(e)[:200])
        return False, f"飞书消息发送异常：{str(e)[:160]}"


# ── Cron 匹配 ──

def _should_fire(sub: FeishuPushSubscription) -> bool:
    """频率和自定义 cron 的匹配逻辑。

    自定义 cron_expression 优先级高于 frequency 预设。
    防重复：同一分钟内同一订阅只触发一次。
    """
    expr = sub.cron_expression or FREQUENCY_CRON_MAP.get(sub.frequency)
    if not expr:
        return False
    if not _cron_match(expr):
        return False

    now_str = datetime.now().strftime("%Y%m%d%H%M")
    if _last_fired.get(sub.id) == now_str:
        return False
    _last_fired[sub.id] = now_str
    return True


# ── 推送引擎 ──

class FeishuPushEngine:
    """飞书个人推送引擎。复用 daemon 调度线程，每分钟 tick。"""

    @classmethod
    def tick(cls) -> None:
        """APScheduler 每分钟调用，匹配所有启用的订阅，命中则通过 asyncio 发送。"""
        with Session(engine) as session:
            _ensure_default_daily_log_reminders(session)
            subs = session.exec(
                select(FeishuPushSubscription).where(
                    FeishuPushSubscription.is_enabled == True
                )
            ).all()
            for sub in subs:
                if _should_fire(sub):
                    bot = session.get(FeishuBotConfig, sub.bot_id)
                    if bot and bot.is_enabled:
                        try:
                            _run_async(cls.execute_subscription(sub, bot))
                        except Exception:
                            logger.exception("Tick failed for subscription %s", sub.id)

    @classmethod
    async def execute_subscription(
        cls, sub: FeishuPushSubscription, bot: FeishuBotConfig, *, is_test: bool = False
    ) -> bool:
        """执行单条订阅：查 binding → 按模板类型生成内容 → 发送 1:1 私聊。"""
        with Session(engine) as session:
            # 1. 查找飞书绑定
            binding = session.exec(
                select(FeishuUserBinding).where(
                    FeishuUserBinding.system_user_id == sub.user_id,
                    FeishuUserBinding.is_active == True,
                )
            ).first()

            if not binding or not binding.feishu_union_id:
                cls._record_error(session, sub, "用户未绑定有效的飞书账号")
                return False

            # Open ID is scoped to an app.  All system push messages are sent
            # by the executive secretary, so use the cross-app Union ID rather
            # than an Open ID captured by a different Feishu application.
            receive_id = binding.feishu_union_id

            # 2. 按模板类型查询数据并生成内容
            try:
                content_data = await cls._query_for_template(session, sub)
            except Exception as e:
                logger.exception("Query failed for sub %s type %s", sub.id, sub.template_type)
                cls._record_error(session, sub, f"数据查询失败: {str(e)[:200]}")
                return False

            if content_data.get("skip_send") and not is_test:
                logger.info("Push skipped: user=%s type=%s reason=%s", sub.user_id, sub.template_type, content_data.get("skip_reason", ""))
                return True

            # 3. 构建卡片 / 文本消息
            msg_type, msg_content = cls._build_message(sub.template_type, content_data)

            # 4. 发送
            success, error_message = await _send_to_user(
                bot, receive_id, msg_content, msg_type, receive_id_type="union_id"
            )

            # 5. 更新状态
            s = session.get(FeishuPushSubscription, sub.id)
            if s:
                if success and not is_test and s.frequency == "custom":
                    # A delivered one-shot reminder has no future purpose and
                    # must disappear from the user's subscription list.
                    session.delete(s)
                    session.commit()
                else:
                    if success:
                        s.last_sent_at = datetime.now()
                        if not is_test and s.template_type == "daily_log_reminder":
                            from app.models.daily_log import DailyLogDraft

                            draft = session.exec(
                                select(DailyLogDraft).where(DailyLogDraft.user_id == s.user_id)
                            ).first()
                            if draft:
                                draft.draft_date = date.today()
                                draft.updated_at = datetime.now()
                                session.add(draft)
                            else:
                                session.add(DailyLogDraft(user_id=s.user_id, draft_date=date.today()))
                    s.last_error = "" if success else error_message
                    session.add(s)
                    session.commit()

            if success:
                logger.info("Push sent: user=%s type=%s", sub.user_id, sub.template_type)
            else:
                logger.warning("Push failed: user=%s type=%s", sub.user_id, sub.template_type)
            return success

    @classmethod
    def _record_error(cls, session: Session, sub: FeishuPushSubscription, error: str) -> None:
        """记录推送错误到数据库。"""
        s = session.get(FeishuPushSubscription, sub.id)
        if s:
            s.last_error = error
            session.add(s)
            session.commit()
        logger.warning("Push skipped: user=%s type=%s error=%s", sub.user_id, sub.template_type, error)

    # ── 模板查询分发 ──

    @staticmethod
    async def _query_for_template(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """按模板类型分发查询。"""
        query_map: dict[str, Any] = {
            "daily_project": FeishuPushEngine._query_daily_project,
            "todo_reminder": FeishuPushEngine._query_todo_reminder,
            "token_usage": FeishuPushEngine._query_token_usage,
            "schedule_reminder": FeishuPushEngine._query_schedule_reminder,
            "daily_log_reminder": FeishuPushEngine._query_daily_log_reminder,
            "knowledge_update": FeishuPushEngine._query_knowledge_update,
            "custom": FeishuPushEngine._query_custom,
        }
        query_fn = query_map.get(sub.template_type)
        if not query_fn:
            return {"error": f"未知模板类型: {sub.template_type}"}
        return await query_fn(session, sub)

    # ── 各模板数据查询 ──

    @staticmethod
    async def _query_daily_project(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """查询用户参与项目的今日变更。"""
        user_id = sub.user_id
        today = date.today()
        today_str = today.isoformat()

        try:
            from app.models.project import PersonnelPlanItem, Project, Task, WorkLog

            plan_rows = session.exec(
                select(PersonnelPlanItem.project_id).where(
                    PersonnelPlanItem.actual_user_id == user_id
                )
            ).all()
            project_ids: set[int] = set(plan_rows)

            wl_rows = session.exec(
                select(WorkLog.project_id).where(WorkLog.user_id == user_id)
            ).all()
            project_ids.update(p for p in wl_rows if p)

            projects_data: list[dict[str, Any]] = []
            for pid in list(project_ids)[:5]:
                proj = session.get(Project, pid)
                if not proj:
                    continue

                pending_count = session.exec(
                    select(func.count()).select_from(Task).where(
                        Task.project_id == pid,
                        Task.assignee_id == user_id,
                        Task.is_completed == False,
                    )
                ).one() or 0

                today_changes = session.exec(
                    select(func.count()).select_from(Task).where(
                        Task.project_id == pid,
                        Task.assignee_id == user_id,
                        Task.updated_at >= f"{today_str} 00:00:00",
                        Task.updated_at <= f"{today_str} 23:59:59",
                    )
                ).one() or 0

                projects_data.append({
                    "name": proj.name,
                    "status": proj.status or "未知",
                    "today_changes": today_changes,
                    "pending_tasks": pending_count,
                })

            return {"date": today_str, "projects": projects_data}
        except Exception as e:
            return {"date": today_str, "projects": [], "error": str(e)[:200]}

    @staticmethod
    async def _query_todo_reminder(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """查询用户今日到期/即将到期的 WBS 任务。"""
        user_id = sub.user_id
        today = date.today()
        today_str = today.isoformat()

        try:
            from app.models.project import Task, Project

            overdue = session.exec(
                select(Task).where(
                    Task.assignee_id == user_id,
                    Task.is_completed == False,
                    Task.end_time <= f"{today_str} 23:59:59",
                ).order_by(Task.end_time.asc()).limit(10)
            ).all()

            future_cutoff = (today + timedelta(days=3)).isoformat()
            upcoming = session.exec(
                select(Task).where(
                    Task.assignee_id == user_id,
                    Task.is_completed == False,
                    Task.end_time > f"{today_str} 23:59:59",
                    Task.end_time <= f"{future_cutoff} 23:59:59",
                ).order_by(Task.end_time.asc()).limit(10)
            ).all()

            def _task_dict(t: Task) -> dict[str, Any]:
                proj = session.get(Project, t.project_id) if t.project_id else None
                return {
                    "name": t.name,
                    "project_name": proj.name if proj else "无项目",
                    "status": t.status,
                    "end_time": t.end_time.isoformat() if t.end_time else None,
                }

            return {
                "date": today_str,
                "overdue": [_task_dict(t) for t in overdue],
                "upcoming": [_task_dict(t) for t in upcoming],
                "total_pending": len(overdue) + len(upcoming),
            }
        except Exception as e:
            return {"date": today_str, "overdue": [], "upcoming": [], "total_pending": 0, "error": str(e)[:200]}

    @staticmethod
    async def _query_token_usage(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """查询用户 Token 消耗（今日/本月统计 + 7 天趋势）。"""
        user_id = sub.user_id
        today = date.today()
        today_str = today.isoformat()
        month_start = today.replace(day=1).isoformat()

        try:
            from app.models.token_usage import TokenTransaction

            today_tokens = session.exec(
                select(func.coalesce(func.sum(TokenTransaction.total_tokens), 0)).where(
                    TokenTransaction.user_id == user_id,
                    TokenTransaction.created_at >= f"{today_str} 00:00:00",
                    TokenTransaction.created_at <= f"{today_str} 23:59:59",
                )
            ).one() or 0

            month_tokens = session.exec(
                select(func.coalesce(func.sum(TokenTransaction.total_tokens), 0)).where(
                    TokenTransaction.user_id == user_id,
                    TokenTransaction.created_at >= f"{month_start} 00:00:00",
                )
            ).one() or 0

            trend: list[dict[str, Any]] = []
            for i in range(6, -1, -1):
                d = today - timedelta(days=i)
                ds = d.isoformat()
                daily = session.exec(
                    select(func.coalesce(func.sum(TokenTransaction.total_tokens), 0)).where(
                        TokenTransaction.user_id == user_id,
                        TokenTransaction.created_at >= f"{ds} 00:00:00",
                        TokenTransaction.created_at <= f"{ds} 23:59:59",
                    )
                ).one() or 0
                trend.append({"date": ds, "tokens": daily})

            return {
                "period": today.strftime("%Y-%m"),
                "today_tokens": today_tokens,
                "month_tokens": month_tokens,
                "trend": trend,
            }
        except Exception as e:
            return {"period": today.strftime("%Y-%m"), "today_tokens": 0, "month_tokens": 0, "trend": [], "error": str(e)[:200]}

    @staticmethod
    async def _query_schedule_reminder(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """查询用户今日日程。"""
        user_id = sub.user_id
        today = date.today()
        today_str = today.isoformat()

        try:
            from app.models.schedule import Schedule as ScheduleModel
            from app.services.daily_log_service import today_schedule_items

            if sub.target_schedule_id:
                target = session.get(ScheduleModel, sub.target_schedule_id)
                schedules = [target] if target and target.creator_id == user_id else []
                schedule_rows = [
                    {
                        "name": s.name,
                        "description": s.description,
                        "type": s.type,
                        "project_name": s.project_name,
                        "scheduled_at": s.scheduled_at.isoformat() if s.scheduled_at else None,
                        "source": "schedule",
                    }
                    for s in schedules
                ]
            else:
                agenda = today_schedule_items(session, user_id, today)
                schedule_rows = [
                    {
                        "name": item.name,
                        "description": item.description,
                        "type": item.schedule_type,
                        "project_name": item.project_name,
                        "scheduled_at": item.scheduled_at.isoformat() if item.scheduled_at else None,
                        "source": item.source,
                    }
                    for item in agenda
                ]

            return {
                "date": today_str,
                "schedules": schedule_rows,
                "count": len(schedule_rows),
            }
        except Exception as e:
            return {"date": today_str, "schedules": [], "count": 0, "error": str(e)[:200]}

    @staticmethod
    async def _query_daily_log_reminder(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """Build a personal workday reminder from the user's real schedules."""
        try:
            from app.services.daily_log_service import has_submitted_today, today_schedule_items

            if has_submitted_today(session, sub.user_id):
                return {"skip_send": True, "skip_reason": "today_log_already_submitted"}
            schedules = today_schedule_items(session, sub.user_id)
            return {
                "date": date.today().isoformat(),
                "schedules": [
                    {
                        "name": schedule.name,
                        "scheduled_at": schedule.scheduled_at.isoformat() if schedule.scheduled_at else None,
                        "source": schedule.source,
                        "project_name": schedule.project_name,
                    }
                    for schedule in schedules
                ],
            }
        except Exception as exc:
            return {"date": date.today().isoformat(), "schedules": [], "error": str(exc)[:200]}

    @staticmethod
    async def _query_knowledge_update(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """查询知识库最新变更（最近上传 + 热门内容）。"""
        today = date.today()
        today_str = today.isoformat()

        try:
            from app.models.knowledge import KnowledgeItem

            recent = session.exec(
                select(KnowledgeItem).order_by(
                    KnowledgeItem.upload_date.desc()
                ).limit(5)
            ).all()

            hot = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.call_count > 0
                ).order_by(KnowledgeItem.call_count.desc()).limit(5)
            ).all()

            def _to_dict(k: KnowledgeItem) -> dict[str, Any]:
                return {
                    "title": k.title,
                    "category": k.category,
                    "tags": k.tags,
                    "upload_date": k.upload_date.isoformat() if k.upload_date else None,
                    "call_count": k.call_count,
                }

            return {
                "date": today_str,
                "recent": [_to_dict(k) for k in recent],
                "hot": [_to_dict(k) for k in hot],
            }
        except Exception as e:
            return {"date": today_str, "recent": [], "hot": [], "error": str(e)[:200]}

    @staticmethod
    async def _query_custom(session: Session, sub: FeishuPushSubscription) -> dict[str, Any]:
        """调用 Hermes Agent（执行秘书）用 custom_prompt 生成内容。"""
        from app.services.hermes_client import get_hermes_client

        hermes = get_hermes_client()

        user = session.get(User, sub.user_id)
        user_name = user.full_name or user.username if user else "用户"

        prompt = (
            f"你是 {user_name} 的个人执行秘书。请根据以下要求生成一条推送消息内容：\n\n"
            f"{sub.custom_prompt}\n\n"
            f"请用中文回复，内容简洁明了，适合在飞书消息中直接展示。"
        )

        try:
            # Offload blocking subprocess call to thread executor
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                lambda: hermes.call(prompt, timeout=60, log_context={
                    "caller": "feishu_push_custom",
                    "user_id": str(sub.user_id),
                    "subscription_id": str(sub.id),
                }),
            )
            if result.ok:
                return {"content": result.stdout, "generated": True}
            else:
                error_msg = result.error_type or "未知错误"
                logger.warning("Hermes custom push failed for sub %s: %s", sub.id, error_msg)
                return {"content": f"AI 内容生成失败（{error_msg}），请稍后重试。", "generated": False}
        except Exception as e:
            logger.exception("Hermes call exception for sub %s", sub.id)
            return {"content": f"AI 内容生成异常: {str(e)[:100]}", "generated": False}

    # ── 消息构建 ──

    @classmethod
    def _build_message(cls, template_type: str, data: dict[str, Any]) -> tuple[str, str | dict]:
        """构建推送消息。返回 (msg_type, content)。

        - "interactive" + card dict: 用于有结构化数据的模板
        - "text" + str: 用于 custom 类型 / 无数据的回退
        """
        if cls._is_empty(data, template_type):
            empty_msg = cls._empty_message(template_type)
            return ("text", json.dumps({"text": empty_msg}, ensure_ascii=False))

        if template_type == "daily_project":
            return cls._build_daily_project_card(data)
        elif template_type == "todo_reminder":
            return cls._build_todo_reminder_card(data)
        elif template_type == "token_usage":
            return cls._build_token_usage_card(data)
        elif template_type == "schedule_reminder":
            return cls._build_schedule_reminder_card(data)
        elif template_type == "daily_log_reminder":
            return cls._build_daily_log_reminder_card(data)
        elif template_type == "knowledge_update":
            return cls._build_knowledge_update_card(data)
        elif template_type == "custom":
            content = data.get("content", "今日暂无更新。")
            return ("text", json.dumps({"text": content}, ensure_ascii=False))

        return ("text", json.dumps({"text": "今日暂无更新。"}, ensure_ascii=False))

    @staticmethod
    def _is_empty(data: dict[str, Any], template_type: str) -> bool:
        """判断查询结果是否为空。"""
        if template_type == "daily_project":
            return len(data.get("projects", [])) == 0
        elif template_type == "todo_reminder":
            return data.get("total_pending", 0) == 0
        elif template_type == "token_usage":
            return data.get("today_tokens", 0) == 0 and data.get("month_tokens", 0) == 0
        elif template_type == "schedule_reminder":
            return data.get("count", 0) == 0
        elif template_type == "daily_log_reminder":
            return False
        elif template_type == "knowledge_update":
            return len(data.get("recent", [])) == 0 and len(data.get("hot", [])) == 0
        return False

    @staticmethod
    def _empty_message(template_type: str) -> str:
        """空结果时的简短提醒。"""
        messages = {
            "daily_project": "今日暂无项目变更。",
            "todo_reminder": "今日无待办事项，继续保持！",
            "token_usage": "今日暂无 Token 使用记录。",
            "schedule_reminder": "今日无日程安排。",
            "daily_log_reminder": "请及时填写今日日志。",
            "knowledge_update": "知识库暂无更新。",
            "custom": "今日暂无更新。",
        }
        return messages.get(template_type, "今日暂无更新。")

    # ── 各模板卡片构建 ──

    @classmethod
    def _build_daily_project_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        projects = data.get("projects", [])
        date_str = data.get("date", "")
        title = f"\U0001f4cb 项目摘要 — {date_str}"

        elements: list[dict[str, Any]] = []
        for i, p in enumerate(projects[:5]):
            if i > 0:
                elements.append({"tag": "hr"})
            elements.append({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**{p.get('name', '?')}** [{p.get('status', '?')}]\n"
                        f"今日变更: {p.get('today_changes', 0)} 条 | 待办: {p.get('pending_tasks', 0)} 项"
                    ),
                },
            })

        card = {
            "header": {"template": "blue", "title": {"tag": "plain_text", "content": title}},
            "elements": elements,
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)

    @classmethod
    def _build_todo_reminder_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        overdue = data.get("overdue", [])
        upcoming = data.get("upcoming", [])
        date_str = data.get("date", "")
        title = f"✅ 待办提醒 — {date_str}"

        elements: list[dict[str, Any]] = []
        if overdue:
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": "**\U0001f534 已到期/今日截止**"},
            })
            for t in overdue:
                proj = t.get("project_name", "?")
                name = t.get("name", "?")
                end = t.get("end_time", "?")
                elements.append({
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": f"• [{proj}] {name} — {end}"},
                })
            elements.append({"tag": "hr"})

        if upcoming:
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": "**\U0001f7e1 未来 3 天到期**"},
            })
            for t in upcoming:
                proj = t.get("project_name", "?")
                name = t.get("name", "?")
                end = t.get("end_time", "?")
                elements.append({
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": f"• [{proj}] {name} — {end}"},
                })

        card = {
            "header": {"template": "orange", "title": {"tag": "plain_text", "content": title}},
            "elements": elements,
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)

    @classmethod
    def _build_token_usage_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        today_tokens = data.get("today_tokens", 0)
        month_tokens = data.get("month_tokens", 0)
        period = data.get("period", "")
        title = f"\U0001fab6 Token 用量 — {period}"

        elements: list[dict[str, Any]] = [{
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": (
                    f"**今日用量:** {today_tokens:,} tokens\n"
                    f"**本月累计:** {month_tokens:,} tokens"
                ),
            },
        }]

        trend = data.get("trend", [])
        if trend:
            elements.append({"tag": "hr"})
            trend_lines = " · ".join(
                f"{t['date'][-5:]}:{t['tokens']:,}" for t in trend[-7:]
            )
            elements.append({
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": f"\U0001f4c8 最近 7 天: {trend_lines}"}],
            })

        card = {
            "header": {"template": "blue", "title": {"tag": "plain_text", "content": title}},
            "elements": elements,
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)

    @classmethod
    def _build_schedule_reminder_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        schedules = data.get("schedules", [])
        date_str = data.get("date", "")
        title = f"\U0001f4c5 今日日程 — {date_str}"

        elements: list[dict[str, Any]] = []
        for i, s in enumerate(schedules):
            if i > 0:
                elements.append({"tag": "hr"})
            desc = s.get("description", "") or ""
            proj = s.get("project_name", "")
            occurrence = s.get("scheduled_at", "")
            content = f"**{s.get('name', '?')}**"
            if occurrence:
                content += f"\n时间: {occurrence.replace('T', ' ')[:16]}"
            if desc:
                content += f"\n{desc}"
            if proj:
                content += f"\n项目: {proj}"
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": content},
            })

        card = {
            "header": {"template": "purple", "title": {"tag": "plain_text", "content": title}},
            "elements": elements,
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)

    @classmethod
    def _build_daily_log_reminder_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        schedule_lines = []
        for schedule in data.get("schedules", []):
            occurrence = schedule.get("scheduled_at")
            time_label = occurrence.replace("T", " ")[11:16] if occurrence else "全天"
            schedule_lines.append(f"- {time_label} {schedule.get('name', '未命名日程')}")
        agenda = "\n".join(schedule_lines) if schedule_lines else "- 今日暂无已登记日程"
        card = {
            "header": {
                "template": "orange",
                "title": {"tag": "plain_text", "content": "📝 日志填写提醒"},
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            "请及时填写今日日志。\n\n"
                            "**根据日程信息，您今日的日程主要有：**\n"
                            f"{agenda}\n\n"
                            "您可以逐项跟我描述执行情况，由我完成日志编辑。"
                        ),
                    },
                },
            ],
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)

    @classmethod
    def _build_knowledge_update_card(cls, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        recent = data.get("recent", [])
        hot = data.get("hot", [])
        title = "\U0001f4da 知识库更新"

        elements: list[dict[str, Any]] = []
        if recent:
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": "**\U0001f195 最近上传**"},
            })
            for k in recent[:5]:
                elements.append({
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"• {k.get('title', '?')} [{k.get('category', '?')}]",
                    },
                })
            elements.append({"tag": "hr"})

        if hot:
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": "**\U0001f525 热门内容**"},
            })
            for k in hot[:5]:
                elements.append({
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"• {k.get('title', '?')} [{k.get('category', '?')}] — {k.get('call_count', 0)} 次",
                    },
                })

        card = {
            "header": {"template": "green", "title": {"tag": "plain_text", "content": title}},
            "elements": elements,
            "config": {"wide_screen_mode": True},
        }
        return ("interactive", card)
