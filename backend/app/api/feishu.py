"""
Feishu channel management API.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.deps import get_current_admin_user
from app.database import get_session
from app.models.user import User
from app.models.feishu import FeishuBotConfig, FeishuUserBinding
from app.services.feishu_gateway import get_feishu_status, start_feishu_gateway, stop_feishu_gateway

import logging
logger = logging.getLogger("feishu.api")

router = APIRouter(tags=["feishu"])


@router.get("/bots")
def list_bots(db: Session = Depends(get_session), _admin: User = Depends(get_current_admin_user)):
    """List all Feishu bot configs with connection status."""
    bots = db.exec(
        select(FeishuBotConfig).order_by(FeishuBotConfig.id)
    ).all()
    status = get_feishu_status()
    result = []
    for b in bots:
        d = {
            "id": b.id,
            "agent_key": b.agent_key,
            "bot_name": b.bot_name,
            "app_id": b.app_id,
            "app_secret": b.app_secret[:4] + "****" if b.app_secret else "",
            "is_enabled": b.is_enabled,
            "created_at": b.created_at.isoformat() if b.created_at else "",
            "updated_at": b.updated_at.isoformat() if b.updated_at else "",
        }
        bot_status = status.get("bots", {}).get(b.app_id, {})
        d["is_connected"] = bot_status.get("is_connected", False)
        if bot_status.get("connected_since"):
            d["connected_since"] = bot_status["connected_since"]
        result.append(d)
    return {"success": True, "data": result}


@router.post("/bots")
def create_bot(body: dict, db: Session = Depends(get_session),
               _admin: User = Depends(get_current_admin_user)):
    """Add a new Feishu bot config. Restarts gateway."""
    existing = db.exec(
        select(FeishuBotConfig).where(FeishuBotConfig.app_id == body.get("app_id", ""))
    ).first()
    if existing:
        raise HTTPException(400, "Bot with this app_id already exists")

    cfg = FeishuBotConfig(
        agent_key=body.get("agent_key", "general_consulting"),
        bot_name=body.get("bot_name", ""),
        app_id=body.get("app_id", ""),
        app_secret=body.get("app_secret", ""),
        is_enabled=body.get("is_enabled", True),
    )
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    logger.info("Feishu bot created | name=%s agent=%s", cfg.bot_name, cfg.agent_key)

    # Daemon picks up new bot within 30s
    return {"success": True, "data": {"id": cfg.id, "bot_name": cfg.bot_name}}


@router.put("/bots/{bot_id}")
def update_bot(bot_id: int, body: dict, db: Session = Depends(get_session),
               _admin: User = Depends(get_current_admin_user)):
    """Update a Feishu bot config. Daemon auto-applies within 30s."""
    cfg = db.get(FeishuBotConfig, bot_id)
    if not cfg:
        raise HTTPException(404, "Bot not found")

    for field in ["agent_key", "bot_name", "app_id", "app_secret", "is_enabled"]:
        if field in body:
            setattr(cfg, field, body[field])
    cfg.updated_at = datetime.now()
    db.add(cfg)
    db.commit()
    logger.info("Feishu bot updated | id=%d", bot_id)

    return {"success": True, "data": {"id": cfg.id}}


@router.delete("/bots/{bot_id}")
def delete_bot(bot_id: int, db: Session = Depends(get_session),
               _admin: User = Depends(get_current_admin_user)):
    """Delete a Feishu bot config. Daemon stops worker within 30s."""
    cfg = db.get(FeishuBotConfig, bot_id)
    if not cfg:
        raise HTTPException(404, "Bot not found")
    db.delete(cfg)
    db.commit()
    logger.info("Feishu bot deleted | id=%d name=%s", bot_id, cfg.bot_name)

    return {"success": True}


@router.get("/users")
def list_bindings(db: Session = Depends(get_session), _admin: User = Depends(get_current_admin_user)):
    """List Feishu user bindings (read-only status display)."""
    bindings = db.exec(
        select(FeishuUserBinding).order_by(FeishuUserBinding.created_at.desc())
    ).all()
    result = []
    for b in bindings:
        user = db.get(User, b.system_user_id) if b.system_user_id else None
        result.append({
            "id": b.id,
            "feishu_union_id": b.feishu_union_id,
            "feishu_name": b.feishu_name,
            "system_user_id": b.system_user_id,
            "system_username": user.username if user else "",
            "is_active": b.is_active,
            "created_at": b.created_at.isoformat() if b.created_at else "",
        })
    return {"success": True, "data": result}


@router.get("/users/unbound")
def list_unbound_users(db: Session = Depends(get_session), _admin: User = Depends(get_current_admin_user)):
    """List unbound Feishu users — used by personnel binding dropdown."""
    bindings = db.exec(
        select(FeishuUserBinding)
        .where(FeishuUserBinding.system_user_id == None)
        .order_by(FeishuUserBinding.created_at.desc())
    ).all()
    result = [{
        "id": b.id,
        "feishu_union_id": b.feishu_union_id,
        "feishu_name": b.feishu_name,
        "created_at": b.created_at.isoformat() if b.created_at else "",
    } for b in bindings]
    return {"success": True, "data": result}


@router.post("/users/{binding_id}/bind")
def bind_user(binding_id: int, body: dict, db: Session = Depends(get_session),
              _admin: User = Depends(get_current_admin_user)):
    """Manually bind a Feishu user to a system user."""
    binding = db.get(FeishuUserBinding, binding_id)
    if not binding:
        raise HTTPException(404, "Binding not found")

    system_user_id = body.get("system_user_id")
    if not system_user_id:
        raise HTTPException(400, "system_user_id is required")

    user = db.get(User, system_user_id)
    if not user:
        raise HTTPException(404, "System user not found")

    existing_for_user = db.exec(
        select(FeishuUserBinding).where(
            FeishuUserBinding.system_user_id == system_user_id,
            FeishuUserBinding.is_active == True,
            FeishuUserBinding.id != binding_id,
        )
    ).first()
    if existing_for_user:
        raise HTTPException(409, "该系统用户已绑定其他飞书账号；请先解绑后再绑定")
    if binding.system_user_id and binding.system_user_id != system_user_id:
        raise HTTPException(409, "该飞书账号已绑定其他系统用户；请先解绑后再绑定")

    binding.system_user_id = system_user_id
    binding.updated_at = datetime.now()
    db.add(binding)
    db.commit()

    logger.info("Feishu user bound | union=%s -> system_user=%d",
                binding.feishu_union_id[-8:], system_user_id)
    return {"success": True}


@router.delete("/users/{binding_id}/unbind")
def unbind_user(binding_id: int, db: Session = Depends(get_session),
                _admin: User = Depends(get_current_admin_user)):
    """Unbind a Feishu user from its system user."""
    binding = db.get(FeishuUserBinding, binding_id)
    if not binding:
        raise HTTPException(404, "Binding not found")

    binding.system_user_id = None
    binding.updated_at = datetime.now()
    db.add(binding)
    db.commit()

    logger.info("Feishu user unbound | union=%s", binding.feishu_union_id[-8:])
    return {"success": True}


@router.get("/status")
def feishu_status(db: Session = Depends(get_session), _admin: User = Depends(get_current_admin_user)):
    """Get Feishu channel health + per-agent context stats."""
    bots = db.exec(
        select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)
    ).all()
    gw = get_feishu_status()

    from app.models.hermes_memory import HermesConversation
    from sqlalchemy import func as sf, text as st

    agent_stats = {}
    for bot in bots:
        ak = bot.agent_key
        total = db.exec(select(sf.count(HermesConversation.id)).where(HermesConversation.agent_key == ak)).one() or 0
        recent = db.exec(
            select(sf.count(HermesConversation.id)).where(
                HermesConversation.agent_key == ak,
                HermesConversation.created_at >= st("datetime('now', '-1 day')"),
            )
        ).one() or 0
        last = db.exec(
            select(HermesConversation).where(
                HermesConversation.agent_key == ak, HermesConversation.channel == "feishu"
            ).order_by(HermesConversation.created_at.desc())
        ).first()
        users = db.exec(
            select(sf.count(sf.distinct(HermesConversation.user_id))).where(
                HermesConversation.agent_key == ak, HermesConversation.channel == "feishu",
            )
        ).one() or 0

        gi = gw.get("bots", {}).get(bot.app_id, {})
        agent_stats[ak] = {
            "bot_name": bot.bot_name, "app_id": bot.app_id,
            "is_connected": gi.get("is_connected", False),
            "connected_since": gi.get("connected_since", ""),
            "total_conversations": total, "recent_conversations": recent,
            "last_message_at": last.created_at.isoformat() if last and last.created_at else "",
            "last_message_preview": (last.user_message or "")[:60] if last else "",
            "active_users": users, "is_enabled": bot.is_enabled,
        }

    return {
        "success": True,
        "data": {
            "configured_bots": len(bots),
            "connected_bots": gw.get("total_bots", 0),
            "bots": gw.get("bots", {}),
            "agent_stats": agent_stats,
        }
    }


@router.get("/agent-stats")
def agent_detail(db: Session = Depends(get_session), _admin: User = Depends(get_current_admin_user)):
    """Get recent Feishu conversation history."""
    from app.models.hermes_memory import HermesConversation
    recent = db.exec(
        select(HermesConversation).where(HermesConversation.channel == "feishu")
        .order_by(HermesConversation.created_at.desc()).limit(30)
    ).all()
    convs = []
    for c in recent:
        convs.append({
            "id": c.id, "username": c.username, "agent_key": c.agent_key,
            "user_message": (c.user_message or "")[:100],
            "hermes_reply": (c.hermes_reply or "")[:100],
            "created_at": c.created_at.isoformat() if c.created_at else "",
        })
    return {"success": True, "data": {"conversations": convs}}


@router.post("/restart")
def restart_gateway(_admin: User = Depends(get_current_admin_user)):
    """Restart the Feishu gateway."""
    stop_feishu_gateway()
    start_feishu_gateway()
    return {"success": True, "message": "Gateway restarted"}
