"""
飞书报表推送 — API 路由

Phase 1 交付物。提供报表调度 CRUD + 立即发送。

路径前缀: {API_V1_STR}/feishu/reports

参见: docs/feishu-integration-guide.md Task 1.4
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_admin_user, get_current_user
from app.database import engine
from app.models.feishu import FeishuBotConfig
from app.models.feishu_report import (
    FeishuReportSchedule,
    FeishuReportScheduleCreate,
    FeishuReportScheduleUpdate,
)
from app.models.user import User
from app.services.feishu_report_engine import FeishuReportEngine

logger = logging.getLogger("feishu.reports")
router = APIRouter()

# ── Cron 校验 ──
_UNSUPPORTED_CRON_CHARS = frozenset("?LW#")


def _validate_cron(expr: str) -> None:
    """检查 cron 表达式是否合法。拒绝 FeishuReportEngine 不支持的 ?/L/W/# 字符。"""
    parts = expr.strip().split()
    if len(parts) != 5:
        raise HTTPException(
            status_code=400,
            detail=f"cron 表达式必须包含 5 个字段，当前 {len(parts)} 个。示例: '0 9 * * *'（每天9点）",
        )
    for i, field in enumerate(parts):
        if any(c in field for c in _UNSUPPORTED_CRON_CHARS):
            field_names = ["分", "时", "日", "月", "周"]
            raise HTTPException(
                status_code=400,
                detail=(
                    f"cron 字段 '{field_names[i]}' ({field}) 包含不支持的字符 "
                    f"({''.join(c for c in _UNSUPPORTED_CRON_CHARS if c in field)})。"
                    f"仅支持: *, 数字, 逗号(,), 连字符(-), 斜杠(/)。"
                    f"示例: '*/30 9-17 * * 1-5'（工作日9-17点每30分钟）"
                ),
            )


@router.get("/schedules")
def list_schedules(
    current_user: User = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """管理员获取所有报表调度。"""
    with Session(engine) as session:
        schedules = session.exec(
            select(FeishuReportSchedule).order_by(
                FeishuReportSchedule.report_type,
                FeishuReportSchedule.created_at.desc(),
            )
        ).all()
        return {
            "success": True,
            "data": [
                {
                    "id": s.id,
                    "bot_id": s.bot_id,
                    "report_type": s.report_type,
                    "cron_expression": s.cron_expression,
                    "target_chat_ids": s.target_chat_ids,
                    "is_enabled": s.is_enabled,
                    "last_sent_at": s.last_sent_at.isoformat() if s.last_sent_at else None,
                    "last_error": s.last_error,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in schedules
            ],
        }


@router.post("/schedules")
def create_schedule(
    body: FeishuReportScheduleCreate,
    current_user: User = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """创建新的报表调度。"""
    with Session(engine) as session:
        bot = session.get(FeishuBotConfig, body.bot_id)
        if not bot:
            raise HTTPException(status_code=404, detail="Bot 不存在")

        _validate_cron(body.cron_expression)

        try:
            parsed = json.loads(body.target_chat_ids)
            if not isinstance(parsed, list):
                raise ValueError("must be JSON array")
        except (json.JSONDecodeError, ValueError) as e:
            raise HTTPException(status_code=400, detail=f"target_chat_ids 格式错误: {e}")

        schedule = FeishuReportSchedule(
            bot_id=body.bot_id,
            report_type=body.report_type,
            cron_expression=body.cron_expression,
            target_chat_ids=body.target_chat_ids,
        )
        session.add(schedule)
        session.commit()
        session.refresh(schedule)

        logger.info("Report schedule %s created for bot %s: %s", schedule.id, body.bot_id, body.report_type)
        return {"success": True, "data": {"id": schedule.id}, "message": "报表调度已创建"}


@router.put("/schedules/{schedule_id}")
def update_schedule(
    schedule_id: int,
    body: FeishuReportScheduleUpdate,
    current_user: User = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """更新报表调度。"""
    with Session(engine) as session:
        schedule = session.get(FeishuReportSchedule, schedule_id)
        if not schedule:
            raise HTTPException(status_code=404, detail="调度不存在")

        if body.cron_expression is not None:
            _validate_cron(body.cron_expression)

        data = body.model_dump(exclude_unset=True)
        if "target_chat_ids" in data and data["target_chat_ids"] is not None:
            try:
                p = json.loads(data["target_chat_ids"])
                if not isinstance(p, list):
                    raise ValueError
            except (json.JSONDecodeError, ValueError):
                raise HTTPException(status_code=400, detail="target_chat_ids 必须是 JSON 数组")
        for k, v in data.items():
            if v is not None:
                setattr(schedule, k, v)
        schedule.updated_at = datetime.now()
        session.add(schedule)
        session.commit()
        return {"success": True, "message": "报表调度已更新"}


@router.delete("/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    current_user: User = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """删除报表调度。"""
    with Session(engine) as session:
        s = session.get(FeishuReportSchedule, schedule_id)
        if not s:
            raise HTTPException(status_code=404, detail="调度不存在")
        session.delete(s)
        session.commit()
        return {"success": True, "message": "报表调度已删除"}


@router.post("/send-now/{schedule_id}")
async def send_report_now(
    schedule_id: int,
    current_user: User = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """管理员手动触发一次报表发送。"""
    with Session(engine) as session:
        schedule = session.get(FeishuReportSchedule, schedule_id)
        if not schedule:
            raise HTTPException(status_code=404, detail="调度不存在")
        bot = session.get(FeishuBotConfig, schedule.bot_id)

    if not bot or not bot.is_enabled:
        raise HTTPException(status_code=400, detail="关联的 Bot 未启用或不存在")

    try:
        await FeishuReportEngine.execute_schedule(schedule, bot)
        return {"success": True, "message": f"报表 '{schedule.report_type}' 已发送"}
    except Exception as e:
        logger.exception("Manual send failed schedule_id=%s", schedule_id)
        raise HTTPException(status_code=500, detail=f"发送失败: {e}")


@router.get("/types")
def list_report_types(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """获取可选报表类型列表。"""
    return {
        "success": True,
        "data": [
            {"value": "daily", "label": "日报", "desc": "每日系统使用统计"},
            {"value": "weekly", "label": "周报", "desc": "每周趋势与环比"},
            {"value": "token", "label": "Token 用量", "desc": "按 Agent 分组的消耗报告"},
            {"value": "alert", "label": "告警", "desc": "Token 超预算/服务异常实时通知"},
        ],
    }
