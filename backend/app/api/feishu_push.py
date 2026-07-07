"""
飞书个人推送订阅 — API 路由

路径前缀: {API_V1_STR}/feishu/push
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import forbid_guest, get_current_user
from app.database import engine
from app.models.feishu import FeishuBotConfig, FeishuUserBinding
from app.models.feishu_push import (
    FeishuPushSubscription,
    PushSubscriptionCreate,
    PushSubscriptionUpdate,
)
from app.models.user import User
from app.services.feishu_push_engine import FeishuPushEngine

logger = logging.getLogger("feishu.push")
router = APIRouter()

# ── 常量 ──

TEMPLATE_TYPES = [
    {"value": "daily_project", "label": "每日项目摘要", "desc": "你参与项目的今日变更（状态、新任务等）"},
    {"value": "todo_reminder", "label": "待办提醒", "desc": "今日到期/即将到期的 WBS 任务提醒"},
    {"value": "token_usage", "label": "Token 用量", "desc": "个人 Token 消耗统计（今日/本月）"},
    {"value": "schedule_reminder", "label": "日程提醒", "desc": "今日日程汇总"},
    {"value": "knowledge_update", "label": "知识库更新", "desc": "知识库最新上传与热门内容"},
    {"value": "custom", "label": "自定义推送", "desc": "AI 自由生成内容，用自然语言描述你想要的推送"},
]

FREQUENCY_OPTIONS = [
    {"value": "hourly", "label": "每小时"},
    {"value": "daily_9am", "label": "每天 9:00"},
    {"value": "daily_6pm", "label": "每天 18:00"},
    {"value": "workday_9am", "label": "工作日 9:00"},
    {"value": "weekly_mon", "label": "每周一 9:00"},
    {"value": "mon_wed_fri", "label": "周一/三/五 9:00"},
]

DEFAULT_BOT_KEY = "executive_secretary"

# ── Cron 校验（从 feishu_reports 复制，避免循环导入） ──

_UNSUPPORTED_CRON_CHARS = frozenset("?LW#")


def _validate_cron(expr: str) -> None:
    """检查 cron 表达式是否合法。"""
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
                ),
            )


def _resolve_bot(session: Session) -> FeishuBotConfig:
    """查找 executive_secretary 的可用 Bot。"""
    bot = session.exec(
        select(FeishuBotConfig).where(
            FeishuBotConfig.agent_key == DEFAULT_BOT_KEY,
            FeishuBotConfig.is_enabled == True,
        )
    ).first()
    if not bot:
        raise HTTPException(status_code=400, detail="执行秘书 Bot 未配置或未启用，请联系管理员")
    return bot


# ── 端点 ──

@router.get("/templates")
def list_templates(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """获取可用模板列表。"""
    return {"success": True, "data": TEMPLATE_TYPES}


@router.get("/frequencies")
def list_frequencies(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """获取可用频率选项。"""
    return {"success": True, "data": FREQUENCY_OPTIONS}


@router.get("/subscriptions")
def list_subscriptions(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """当前用户的所有订阅。"""
    with Session(engine) as session:
        subs = session.exec(
            select(FeishuPushSubscription)
            .where(FeishuPushSubscription.user_id == current_user.id)
            .order_by(FeishuPushSubscription.created_at.desc())
        ).all()
        return {
            "success": True,
            "data": [
                {
                    "id": s.id,
                    "user_id": s.user_id,
                    "template_type": s.template_type,
                    "frequency": s.frequency,
                    "cron_expression": s.cron_expression,
                    "custom_prompt": s.custom_prompt,
                    "is_enabled": s.is_enabled,
                    "last_sent_at": s.last_sent_at.isoformat() if s.last_sent_at else None,
                    "last_error": s.last_error,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in subs
            ],
        }


@router.post("/subscriptions")
def create_subscription(
    body: PushSubscriptionCreate,
    current_user: User = Depends(forbid_guest),
) -> Dict[str, Any]:
    """创建新的推送订阅。"""
    with Session(engine) as session:
        # 1. 校验 template_type
        valid_types = {t["value"] for t in TEMPLATE_TYPES}
        if body.template_type not in valid_types:
            raise HTTPException(status_code=400, detail=f"无效的模板类型: {body.template_type}")

        # 1b. 校验 frequency
        valid_freqs = {f["value"] for f in FREQUENCY_OPTIONS}
        if body.frequency not in valid_freqs:
            raise HTTPException(status_code=400, detail=f"无效的频率: {body.frequency}")

        # 2. custom 类型必须有 custom_prompt
        if body.template_type == "custom" and not body.custom_prompt:
            raise HTTPException(status_code=400, detail="自定义推送必须填写 custom_prompt")

        # 3. 校验 cron_expression（如果有）
        if body.cron_expression:
            _validate_cron(body.cron_expression)

        # 4. 防重复：同一用户 + 同一 template_type 只能有一条
        existing = session.exec(
            select(FeishuPushSubscription).where(
                FeishuPushSubscription.user_id == current_user.id,
                FeishuPushSubscription.template_type == body.template_type,
            )
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"你已存在 '{body.template_type}' 类型的订阅")

        # 5. 检查用户是否绑定了飞书
        binding = session.exec(
            select(FeishuUserBinding).where(
                FeishuUserBinding.system_user_id == current_user.id,
                FeishuUserBinding.is_active == True,
            )
        ).first()
        if not binding:
            raise HTTPException(status_code=400, detail="你尚未绑定飞书账号，请先在飞书中向任意 Bot 发消息完成绑定")

        # 6. 查找默认 Bot
        bot = _resolve_bot(session)

        sub = FeishuPushSubscription(
            user_id=current_user.id,
            bot_id=bot.id,
            template_type=body.template_type,
            frequency=body.frequency,
            cron_expression=body.cron_expression,
            custom_prompt=body.custom_prompt,
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)

        logger.info("Push subscription %s created for user %s: %s", sub.id, current_user.id, body.template_type)
        return {"success": True, "data": {"id": sub.id}, "message": "推送订阅已创建"}


@router.put("/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: int,
    body: PushSubscriptionUpdate,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """修改自己的订阅。"""
    with Session(engine) as session:
        sub = session.get(FeishuPushSubscription, subscription_id)
        if not sub:
            raise HTTPException(status_code=404, detail="订阅不存在")
        if sub.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权修改他人的订阅")

        if body.cron_expression is not None:
            _validate_cron(body.cron_expression)

        data = body.model_dump(exclude_unset=True)
        for k, v in data.items():
            if v is not None:
                setattr(sub, k, v)
        sub.updated_at = datetime.now()
        session.add(sub)
        session.commit()
        return {"success": True, "message": "推送订阅已更新"}


@router.delete("/subscriptions/{subscription_id}")
def delete_subscription(
    subscription_id: int,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """删除自己的订阅。"""
    with Session(engine) as session:
        sub = session.get(FeishuPushSubscription, subscription_id)
        if not sub:
            raise HTTPException(status_code=404, detail="订阅不存在")
        if sub.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权删除他人的订阅")
        session.delete(sub)
        session.commit()
        return {"success": True, "message": "推送订阅已删除"}


@router.post("/subscriptions/{subscription_id}/test")
async def test_push(
    subscription_id: int,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """立即测试一次推送。"""
    with Session(engine) as session:
        sub = session.get(FeishuPushSubscription, subscription_id)
        if not sub:
            raise HTTPException(status_code=404, detail="订阅不存在")
        if sub.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="无权测试他人的订阅")
        bot = session.get(FeishuBotConfig, sub.bot_id)

    if not bot or not bot.is_enabled:
        raise HTTPException(status_code=400, detail="关联的 Bot 未启用或不存在")

    try:
        await FeishuPushEngine.execute_subscription(sub, bot)
        return {"success": True, "message": f"测试推送 '{sub.template_type}' 已发送"}
    except Exception as e:
        logger.exception("Test push failed subscription_id=%s", subscription_id)
        raise HTTPException(status_code=500, detail=f"发送失败: {e}")
