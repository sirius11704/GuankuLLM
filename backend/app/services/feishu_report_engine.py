"""
feishu_report_engine.py — 飞书报表定时推送引擎

Phase 1 交付物。集成到现有 APScheduler，负责报表数据查询、卡片渲染、消息发送。

参见: docs/feishu-integration-guide.md Task 1.2
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import date, datetime, timedelta
from typing import Any, Optional

import httpx
from sqlmodel import Session, select

from app.database import engine
from app.models.feishu import FeishuBotConfig
from app.models.feishu_report import FeishuReportSchedule
from app.services.feishu_card_builder import FeishuCardBuilder

logger = logging.getLogger("feishu.report_engine")

FEISHU_BASE = "https://open.feishu.cn/open-apis"
AUTH_URL = f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal"
MSG_URL = f"{FEISHU_BASE}/im/v1/messages"

_token_cache: dict[str, tuple[str, float]] = {}


# ── Token 缓存 ──

def _get_cached_token(app_id: str, app_secret: str) -> str:
    """获取 tenant_access_token（内存缓存，提前 60s 刷新）。"""
    now = datetime.now().timestamp()
    key = f"{app_id}:{app_secret[:8]}"
    cached = _token_cache.get(key)
    if cached:
        token, expires_at = cached
        if now < expires_at - 60:
            return token
    try:
        resp = httpx.post(AUTH_URL, json={"app_id": app_id, "app_secret": app_secret}, timeout=10.0)
        data = resp.json()
        token = data.get("tenant_access_token", "")
        if token:
            expires_in = data.get("expire", 7200)
            _token_cache[key] = (token, now + expires_in)
        return token
    except Exception as e:
        logger.error("Token fetch failed for %s: %s", app_id[-8:], str(e)[:100])
        return ""


# ── Budget 配置 ──
_BUDGET_CACHE: dict[str, tuple[int, float]] = {}  # key → (value, expires_at)


def _get_token_budget() -> int:
    """从 SystemConfig 读取 token 预算，带 60s 内存缓存。"""
    from app.database import engine
    from sqlmodel import Session, select
    from app.models.system import SystemConfig

    cache_key = "feishu_token_budget"
    now = time.time()
    cached = _BUDGET_CACHE.get(cache_key)
    if cached:
        val, expires = cached
        if now < expires:
            return val

    try:
        with Session(engine) as s:
            cfg = s.exec(
                select(SystemConfig).where(SystemConfig.key == cache_key)
            ).first()
            if cfg and cfg.value:
                val = int(cfg.value)
            else:
                val = 1_000_000
                # Auto-seed default
                s.add(SystemConfig(key=cache_key, value=str(val)))
                s.commit()
    except Exception:
        val = 1_000_000

    _BUDGET_CACHE[cache_key] = (val, now + 60)
    return val


# ── 消息发送 ──

async def _send_card_message(bot: FeishuBotConfig, chat_id: str, card: dict[str, Any]) -> bool:
    """发送交互式卡片到飞书群。"""
    token = _get_cached_token(bot.app_id, bot.app_secret)
    if not token:
        return False

    body = {
        "receive_id": chat_id,
        "msg_type": "interactive",
        "content": json.dumps(card, ensure_ascii=False),
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                MSG_URL,
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
            )
            data = resp.json()
            if data.get("code") != 0:
                logger.error("Card send failed: code=%s msg=%s", data.get("code"), data.get("msg"))
                return False
            logger.info("Card sent to %s via bot %s", chat_id, bot.bot_name)
            return True
    except Exception as e:
        logger.error("Card send error: %s", str(e)[:200])
        return False


# ── 报表引擎 ──

class FeishuReportEngine:
    """飞书报表定时推送引擎。"""

    @classmethod
    async def execute_schedule(cls, schedule: FeishuReportSchedule, bot: FeishuBotConfig) -> None:
        """执行一次报表推送：查询 → 渲染 → 发送。"""
        query_map = {
            "daily": cls._query_daily, "weekly": cls._query_weekly,
            "token": cls._query_token, "alert": cls._query_token,
        }
        template_map = {
            "daily": "daily_report", "weekly": "weekly_report",
            "token": "token_usage", "alert": "alert",
        }

        query_fn = query_map.get(schedule.report_type)
        template = template_map.get(schedule.report_type, "daily_report")
        if not query_fn:
            return

        data = await query_fn()

        # 告警阈值判断
        if schedule.report_type == "alert":
            usage_pct = data.get("usage_pct", 0)
            if usage_pct < 80:
                logger.info("Alert threshold not met (%.1f%%), skip.", usage_pct)
                return
            data.update({
                "alert_type": "token_budget_exceeded",
                "severity": "critical" if usage_pct >= 95 else "warning",
                "title": f"Token 用量已达 {usage_pct:.0f}%",
                "message": f"本月已用 {data['total_tokens']:,} / {data['budget']:,} tokens",
                "detail": f"日均 {data['daily_avg']:,}，预计 {data['days_remaining']} 天后超预算。",
                "suggested_actions": ["检查用量趋势", "调整预算上限"],
            })

        card = FeishuCardBuilder.build_card(template=template, data=data,
            header_color="red" if schedule.report_type == "alert" else "blue")

        targets: list[str] = json.loads(schedule.target_chat_ids)
        if not targets:
            return

        success = sum(1 for chat_id in targets if await _send_card_message(bot, chat_id, card))

        with Session(engine) as session:
            s = session.get(FeishuReportSchedule, schedule.id)
            if s:
                s.last_sent_at = datetime.now()
                s.last_error = "" if success == len(targets) else f"{success}/{len(targets)} sent"
                session.add(s)
                session.commit()

        logger.info("Report %s: %s/%s targets ok", schedule.report_type, success, len(targets))

    @classmethod
    def tick(cls) -> None:
        """APScheduler 每分钟调用，检查并触发匹配的调度。"""
        with Session(engine) as session:
            schedules = session.exec(
                select(FeishuReportSchedule).where(FeishuReportSchedule.is_enabled == True)
            ).all()
            for sched in schedules:
                if _cron_match(sched.cron_expression):
                    bot = session.get(FeishuBotConfig, sched.bot_id)
                    if bot and bot.is_enabled:
                        try:
                            asyncio.ensure_future(cls.execute_schedule(sched, bot))
                        except Exception:
                            logger.exception("Tick failed for schedule %s", sched.id)

    # ── 各类型数据查询 ──

    @staticmethod
    async def _query_daily() -> dict[str, Any]:
        today = date.today()
        return {
            "date": today.isoformat(),
            "stats": {
                "total_queries": await _day_queries(today),
                "active_users": await _day_users(today),
                "new_items": await _day_new_items(today),
                "total_tokens": await _day_tokens(today),
            },
            "hot_items": await _hot_items(5),
        }

    @staticmethod
    async def _query_weekly() -> dict[str, Any]:
        today = date.today()
        ws = today - timedelta(days=today.weekday())
        lws = ws - timedelta(days=7)
        tw = await _range_stats(ws, today)
        lw = await _range_stats(lws, ws - timedelta(days=1))

        def pct(a: int, b: int) -> float:
            return round((a - b) / b * 100, 1) if b else 0.0

        return {
            "week_start": ws.isoformat(), "week_end": today.isoformat(),
            "stats": tw,
            "wow_change": {
                "queries_pct": pct(tw.get("total_queries", 0), lw.get("total_queries", 0)),
                "users_pct": pct(tw.get("active_users", 0), lw.get("active_users", 0)),
                "items_pct": pct(tw.get("new_items", 0), lw.get("new_items", 0)),
                "tokens_pct": pct(tw.get("total_tokens", 0), lw.get("total_tokens", 0)),
            },
            "project_updates": [],
        }

    @staticmethod
    async def _query_token() -> dict[str, Any]:
        import calendar
        today = date.today()
        ms = today.replace(day=1)
        days_in = calendar.monthrange(today.year, today.month)[1]
        passed = today.day

        monthly = await _range_tokens(ms, today)
        daily_avg = monthly // max(passed, 1)
        budget = _get_token_budget()
        usage_pct = round(monthly / budget * 100, 1) if budget else 0
        remaining = max(days_in - passed, 0)
        days_left = str((budget - monthly) // daily_avg) if daily_avg and budget > monthly else "N/A"

        return {
            "period": today.strftime("%Y-%m"), "total_tokens": monthly, "budget": budget,
            "usage_pct": usage_pct, "daily_avg": daily_avg, "trend": "stable",
            "by_agent": await _tokens_by_agent(ms, today), "days_remaining": days_left,
        }


# ── 纯数据查询辅助 ──

async def _day_queries(day: date) -> int:
    try:
        from sqlmodel import func
        from app.models.system import AccessLog
        with Session(engine) as s:
            ds = day.isoformat()
            return s.exec(select(func.count()).select_from(AccessLog).where(
                AccessLog.created_at >= f"{ds} 00:00:00",
                AccessLog.created_at <= f"{ds} 23:59:59",
            )).one() or 0
    except Exception:
        return 0


async def _day_users(day: date) -> int:
    try:
        from sqlmodel import func, distinct
        from app.models.token_usage import TokenTransaction
        with Session(engine) as s:
            ds = day.isoformat()
            return s.exec(select(func.count(distinct(TokenTransaction.user_id))).where(
                TokenTransaction.created_at >= f"{ds} 00:00:00",
                TokenTransaction.created_at <= f"{ds} 23:59:59",
            )).one() or 0
    except Exception:
        return 0


async def _day_new_items(day: date) -> int:
    try:
        from sqlmodel import func
        from app.models.knowledge import KnowledgeItem
        with Session(engine) as s:
            ds = day.isoformat()
            return s.exec(select(func.count()).select_from(KnowledgeItem).where(
                KnowledgeItem.created_at >= f"{ds} 00:00:00",
                KnowledgeItem.created_at <= f"{ds} 23:59:59",
            )).one() or 0
    except Exception:
        return 0


async def _day_tokens(day: date) -> int:
    try:
        from sqlmodel import func
        from app.models.token_usage import TokenTransaction
        with Session(engine) as s:
            ds = day.isoformat()
            return s.exec(select(func.coalesce(func.sum(TokenTransaction.tokens_used), 0)).where(
                TokenTransaction.created_at >= f"{ds} 00:00:00",
                TokenTransaction.created_at <= f"{ds} 23:59:59",
            )).one() or 0
    except Exception:
        return 0


async def _hot_items(limit: int = 5) -> list[dict[str, Any]]:
    try:
        from app.models.knowledge import KnowledgeItem
        with Session(engine) as s:
            items = s.exec(
                select(KnowledgeItem).order_by(KnowledgeItem.view_count.desc()).limit(limit)
            ).all()
            return [{"title": i.title or "?", "type": i.category or "文档", "hits": i.view_count or 0} for i in items]
    except Exception:
        return []


async def _range_stats(start: date, end: date) -> dict[str, int]:
    q, u, ni, tk = 0, 0, 0, 0
    d = start
    while d <= end:
        q += await _day_queries(d)
        ni += await _day_new_items(d)
        tk += await _day_tokens(d)
        d += timedelta(days=1)
    u = await _day_users(end) or 1  # 近似：取最后一天活跃用户
    return {"total_queries": q, "active_users": u, "new_items": ni, "total_tokens": tk}


async def _range_tokens(start: date, end: date) -> int:
    total = 0
    d = start
    while d <= end:
        total += await _day_tokens(d)
        d += timedelta(days=1)
    return total


async def _tokens_by_agent(month_start: date, today: date) -> list[dict[str, Any]]:
    try:
        from sqlmodel import func
        from app.models.token_usage import TokenTransaction
        with Session(engine) as s:
            rows = s.exec(
                select(
                    TokenTransaction.agent_key,
                    func.coalesce(func.sum(TokenTransaction.tokens_used), 0),
                )
                .where(
                    TokenTransaction.created_at >= f"{month_start.isoformat()} 00:00:00",
                    TokenTransaction.created_at <= f"{today.isoformat()} 23:59:59",
                )
                .group_by(TokenTransaction.agent_key)
                .order_by(func.coalesce(func.sum(TokenTransaction.tokens_used), 0).desc())
                .limit(8)
            ).all()
            total = sum(r[1] for r in rows)
            return [
                {"agent": r[0] or "未知", "tokens": r[1], "pct": round(r[1] / total * 100, 1) if total else 0}
                for r in rows
            ]
    except Exception:
        return []


# ── Cron 匹配 ──

def _cron_match(expr: str) -> bool:
    try:
        parts = expr.strip().split()
        if len(parts) != 5:
            return False
        now = datetime.now()
        vals = {"minute": now.minute, "hour": now.hour, "day": now.day, "month": now.month, "dow": now.isoweekday() % 7}
        keys = ["minute", "hour", "day", "month", "dow"]
        for key, field in zip(keys, parts):
            if field == "*":
                continue
            nv = vals[key]
            matched = False
            for part in field.split(","):
                part = part.strip()
                if "/" in part:
                    base, step = part.split("/")
                    step = int(step)
                    start = int(base) if base != "*" else 0
                    if (nv - start) % step == 0:
                        matched = True
                elif "-" in part:
                    lo, hi = part.split("-")
                    if int(lo) <= nv <= int(hi):
                        matched = True
                elif nv == int(part):
                    matched = True
            if not matched:
                return False
        return True
    except Exception:
        return False


# ── 调度器注册（复用 news_scheduler 的 BackgroundScheduler）──

def register_with_scheduler() -> None:
    """注册 tick job 到已有的 news_scheduler（避免多调度器线程冲突）。"""
    try:
        from app.services.news_scheduler import SCHEDULER
        if SCHEDULER is None:
            logger.warning("news_scheduler not started yet, deferring report tick registration")
            return
        if SCHEDULER.get_job("feishu_report_tick") is None:
            SCHEDULER.add_job(
                FeishuReportEngine.tick, "interval", minutes=1,
                id="feishu_report_tick", replace_existing=True,
            )
            logger.info("Feishu report tick registered on news_scheduler (1 min interval)")
    except Exception as e:
        logger.warning("Failed to register on news_scheduler: %s", e)
