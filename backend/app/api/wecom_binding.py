"""
企业微信绑定码管理 API

提供用户绑定码生成、绑定状态查询、解绑、管理员监控等功能。
"""
import random
import os
import subprocess
import time
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import Session, select
from app.api import deps
from app.api.deps import get_session, get_current_user
from app.models.user import User
from app.models.system import SystemConfig
from app.models.wecom import WeComBinding, WeComBindingCode, WeComMessageLog
from app.services.wecom_bot_service import send_text
from app.services.wecom_config_service import get_wecom_config

router = APIRouter(prefix="/wecom", tags=["wecom-binding"])


@router.get("/binding/status")
def get_binding_status(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """查询当前用户的企微绑定状态"""
    binding = session.exec(
        select(WeComBinding).where(
            WeComBinding.system_user_id == current_user.id,
            WeComBinding.is_active == True,
        )
    ).first()

    if not binding:
        return {"bound": False}

    return {
        "bound": True,
        "wecom_user_id": binding.wecom_user_id,
        "wecom_name": binding.wecom_name,
        "bound_at": binding.bound_at.isoformat() if binding.bound_at else None,
        "last_active": (
            binding.last_active.isoformat() if binding.last_active else None
        ),
    }


@router.post("/binding/generate-code")
def generate_binding_code(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """生成一次性绑定码

    6 位数字，有效期 5 分钟。
    生成后，用户在企业微信中发送 `绑定 XXXXXX` 完成绑定。
    每个用户同时只能有一个有效绑定码，生成新码会自动作废旧码。
    """
    # 作废旧码
    old_codes = session.exec(
        select(WeComBindingCode).where(
            WeComBindingCode.system_user_id == current_user.id,
            WeComBindingCode.used == False,
        )
    ).all()
    for old in old_codes:
        old.used = True
        session.add(old)

    # 生成新绑定码
    code = f"{random.randint(0, 999999):06d}"
    binding_code = WeComBindingCode(
        code=code,
        system_user_id=current_user.id,
        expires_at=datetime.now() + timedelta(minutes=5),
    )
    session.add(binding_code)
    session.commit()
    session.refresh(binding_code)

    return {
        "code": code,
        "expires_at": binding_code.expires_at.isoformat(),
        "expires_in_seconds": 300,
    }


@router.post("/binding/unbind")
def unbind_wecom(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """解绑企业微信"""
    binding = session.exec(
        select(WeComBinding).where(
            WeComBinding.system_user_id == current_user.id,
            WeComBinding.is_active == True,
        )
    ).first()

    if not binding:
        raise HTTPException(status_code=404, detail="未绑定企业微信")

    binding.is_active = False
    session.add(binding)
    session.commit()

    return {"message": "已解绑企业微信"}


@router.post("/test-webhook")
def test_webhook(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """管理员测试 Webhook 推送

    向配置的企业微信群发送测试消息，验证 Webhook 配置是否正确。
    仅管理员可用。
    """
    if current_user.role.value not in ("Administrator",):
        raise HTTPException(status_code=403, detail="仅管理员可测试 Webhook")

    result = send_text(
        session,
        f"✅ 测试消息\n"
        f"来自: {current_user.full_name or current_user.username}\n"
        f"管理台 企业微信集成测试成功！",
    )

    if result.get("errcode") == 0:
        return {"message": "测试消息已成功发送到企业微信群"}
    return {
        "message": f"发送失败: {result.get('errmsg', '未知错误')}",
        "raw_response": result,
    }


@router.post("/test-callback")
def test_callback(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """管理员测试智能机器人 WebSocket 连接

    尝试连接企业微信 WSS 并发送订阅认证，
    验证 BotID + Secret 是否有效。
    仅管理员可用。
    """
    if current_user.role.value not in ("Administrator",):
        raise HTTPException(status_code=403, detail="仅管理员可测试")

    cfg = get_wecom_config(session)
    bot_id = cfg.get("wecom_bot_id", "")
    bot_secret = cfg.get("wecom_bot_secret", "")

    if not bot_id or not bot_secret:
        return {
            "success": False,
            "message": "Bot ID 或 Secret 未配置，请先填写并保存配置。",
        }

    try:
        import websocket
        import json as _json

        ws = websocket.create_connection(
            "wss://openws.work.weixin.qq.com", timeout=10
        )
        ws.send(_json.dumps({
            "cmd": "aibot_subscribe",
            "headers": {"req_id": f"test_{int(time.time())}"},
            "body": {"bot_id": bot_id, "secret": bot_secret},
        }))
        ws.settimeout(5)
        resp = _json.loads(ws.recv())
        ws.close()

        if resp.get("errcode") == 0:
            # 确保 wecom_enabled 已打开
            enabled_cfg = session.get(SystemConfig, "wecom_enabled")
            if enabled_cfg and enabled_cfg.value != "true":
                enabled_cfg.value = "true"
                session.add(enabled_cfg)
                session.commit()

            # 重建后台长连接
            from app.services.wecom_websocket_service import stop_websocket_client, start_websocket_client
            stop_websocket_client()
            start_websocket_client()
            return {
                "success": True,
                "message": "✅ WebSocket 认证通过！后台长连接已重建，机器人现在可以接收消息。",
                "details": {
                    "mode": "websocket",
                    "wss_url": "wss://openws.work.weixin.qq.com",
                    "bot_id": bot_id[:8] + "***",
                    "auth_result": resp,
                    "reconnected": True,
                },
            }
        else:
            return {
                "success": False,
                "message": f"❌ 认证失败: {resp.get('errmsg', resp)}",
                "details": {"auth_result": resp},
            }

    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 连接测试失败: {type(e).__name__}: {str(e)[:200]}",
        }


@router.post("/admin/reconnect")
def admin_reconnect(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员手动重连 WebSocket

    重启后台 WebSocket 客户端，使用最新的 Bot ID + Secret 重新认证。
    """
    if current_user.role.value not in ("Administrator",):
        raise HTTPException(status_code=403, detail="仅管理员可操作")

    from app.services.wecom_websocket_service import stop_websocket_client, start_websocket_client

    stop_websocket_client()
    start_websocket_client()

    # 等待 3 秒看连接结果
    import time
    time.sleep(4)

    ws_cfg = session.get(SystemConfig, "wecom_ws_connected")
    connected = ws_cfg.value == "true" if ws_cfg else False

    return {
        "message": "WebSocket 已重建连接" if connected else "WebSocket 重连中，请刷新状态查看",
        "connected": connected,
    }


# ─── 管理员监控 API ───


@router.get("/admin/status")
def admin_status(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员查看企业微信连接状态"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # 今日消息数
    today_messages = len(session.exec(
        select(WeComMessageLog).where(
            WeComMessageLog.created_at >= today
        )
    ).all())

    # 活跃绑定数
    active_bindings = len(session.exec(
        select(WeComBinding).where(WeComBinding.is_active == True)
    ).all())

    # 最后活跃时间
    last_binding = session.exec(
        select(WeComBinding).where(WeComBinding.is_active == True)
        .order_by(WeComBinding.last_active.desc())
    ).first()

    # 最近消息
    last_msg = session.exec(
        select(WeComMessageLog).order_by(WeComMessageLog.created_at.desc())
    ).first()

    # WebSocket 连接状态
    ws_cfg = session.get(SystemConfig, "wecom_ws_connected")
    ws_connected = ws_cfg.value == "true" if ws_cfg else False

    # 企业微信账号信息 + 迁移历史
    corp_cfg = session.get(SystemConfig, "wecom_corp_id")
    current_corp_id = corp_cfg.value if corp_cfg else ""
    bot_cfg = session.get(SystemConfig, "wecom_bot_id")
    current_bot_id = bot_cfg.value if bot_cfg else ""
    migration_cfg = session.get(SystemConfig, "wecom_last_migration")
    migrated_at_cfg = session.get(SystemConfig, "wecom_last_migrated_at")

    # 已归档绑定数
    archived_bindings = len(session.exec(
        select(WeComBinding).where(WeComBinding.is_active == False)
    ).all())

    return {
        "online": ws_connected,
        "mode": "websocket",
        "wss_url": "wss://openws.work.weixin.qq.com",
        "current_bot_id": current_bot_id[:12] + "..." if len(current_bot_id) > 12 else current_bot_id,
        "current_corp_id": current_corp_id,
        "active_bindings": active_bindings,
        "archived_bindings": archived_bindings,
        "today_messages": today_messages,
        "last_active": last_binding.last_active.isoformat() if last_binding and last_binding.last_active else None,
        "last_message_at": last_msg.created_at.isoformat() if last_msg else None,
        "last_migration": migration_cfg.value if migration_cfg else "",
        "last_migrated_at": migrated_at_cfg.value if migrated_at_cfg else "",
    }


@router.get("/admin/bindings")
def admin_list_bindings(
    show: str = "active",
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员查看已绑定用户（含优先级和用量）

    Args:
        show: "active" (默认, 活跃绑定) | "archived" (已归档) | "all" (全部)
    """
    stmt = select(WeComBinding)
    if show == "active":
        stmt = stmt.where(WeComBinding.is_active == True)
    elif show == "archived":
        stmt = stmt.where(WeComBinding.is_active == False)

    bindings = session.exec(stmt.order_by(WeComBinding.last_active.desc())).all()

    results = []
    for b in bindings:
        user = session.get(User, b.system_user_id)
        results.append({
            "id": b.id,
            "wecom_user_id": b.wecom_user_id,
            "wecom_name": b.wecom_name,
            "wecom_corp_id": b.wecom_corp_id or "",
            "system_user_id": b.system_user_id,
            "username": user.username if user else "未知",
            "full_name": user.full_name if user else "",
            "priority": b.priority,
            "daily_limit": b.daily_limit,
            "messages_today": b.messages_today,
            "is_active": b.is_active,
            "bound_at": b.bound_at.isoformat() if b.bound_at else None,
            "last_active": b.last_active.isoformat() if b.last_active else None,
        })

    return results


@router.put("/admin/bindings/{binding_id}/priority")
def admin_set_priority(
    binding_id: int,
    priority: str = Query(..., description="high / normal / low"),
    daily_limit: int = Query(..., ge=0, le=500, description="每日消息上限"),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员设置用户优先级和日限额"""
    if priority not in ("high", "normal", "low"):
        raise HTTPException(400, "优先级必须是 high / normal / low 之一")

    binding = session.get(WeComBinding, binding_id)
    if not binding:
        raise HTTPException(404, "绑定记录不存在")

    binding.priority = priority
    binding.daily_limit = daily_limit
    session.add(binding)
    session.commit()

    return {
        "message": "更新成功",
        "priority": priority,
        "daily_limit": daily_limit,
    }


@router.get("/admin/messages")
def admin_message_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[str] = Query(None, description="按企微用户ID筛选"),
    status: str = Query("all", description="all | active | archived"),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员查看消息通信日志"""
    query = select(WeComMessageLog)

    if user_id:
        query = query.where(WeComMessageLog.wecom_user_id == user_id)

    if status == "active":
        active_ids = session.exec(
            select(WeComBinding.wecom_user_id).where(WeComBinding.is_active == True)
        ).all()
        if active_ids:
            query = query.where(WeComMessageLog.wecom_user_id.in_(active_ids))
        else:
            query = query.where(WeComMessageLog.wecom_user_id == "__none__")
    elif status == "archived":
        active_ids = session.exec(
            select(WeComBinding.wecom_user_id).where(WeComBinding.is_active == True)
        ).all()
        if active_ids:
            query = query.where(~WeComMessageLog.wecom_user_id.in_(active_ids))

    query = query.order_by(WeComMessageLog.created_at.desc())

    total = len(session.exec(query).all())
    logs = session.exec(query.offset(offset).limit(limit)).all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": l.id,
                "msgid": l.msgid,
                "wecom_user_id": l.wecom_user_id,
                "username": l.username,
                "direction": l.direction,
                "content_preview": l.content_preview,
                "chat_type": l.chat_type,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
    }


# ─── 管理员 Chat 控制台 ───


# 管理员手动重置用量

@router.post("/admin/bindings/{binding_id}/reset-daily")
def admin_reset_daily_usage(
    binding_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    binding = session.get(WeComBinding, binding_id)
    if not binding:
        raise HTTPException(status_code=404, detail="绑定记录不存在")
    old_count = binding.messages_today
    binding.messages_today = 0
    binding.last_reset_date = datetime.now()
    session.add(binding)
    session.commit()
    return {"message": f"已重置 {binding.wecom_name or binding.wecom_user_id} 的今日用量", "old_messages_today": old_count, "reset_at": datetime.now().isoformat()}


@router.post("/admin/bindings/reset-all-daily")
def admin_reset_all_daily_usage(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    active_bindings = session.exec(select(WeComBinding).where(WeComBinding.is_active == True)).all()
    if not active_bindings:
        return {"message": "没有活跃绑定用户", "reset_count": 0}
    now = datetime.now(); total_old = 0
    for b in active_bindings:
        total_old += b.messages_today
        b.messages_today = 0; b.last_reset_date = now; session.add(b)
    session.commit()
    return {"message": f"已重置 {len(active_bindings)} 个用户", "reset_count": len(active_bindings), "total_old_messages": total_old, "reset_at": now.isoformat()}

class AdminChatRequest(BaseModel):
    message: str


@router.post("/admin/chat")
def admin_chat(
    req: AdminChatRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员通过 HermesBridge 控制系统

    Hermes 可以:
    - 管理 Agent（创建/修改/启用/禁用）
    - 安装/卸载 Skill
    - 设置用户绑定、优先级、Agent 分配
    - 查看系统状态、日志、统计
    - 操作系统配置
    """
    from app.services.hermes_bridge import system_control

    reply = system_control(session, current_user, req.message)
    return {"reply": reply}
