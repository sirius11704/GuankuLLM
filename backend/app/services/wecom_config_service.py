"""
企业微信配置读取服务

从 SystemConfig 表读取企业微信相关配置。
智能机器人 WebSocket 模式：bot_id + bot_secret
群机器人 Webhook: webhook_key
"""
from sqlmodel import Session, select
from app.models.system import SystemConfig

WECOM_KEYS = [
    "wecom_webhook_key",
    "wecom_bot_id",
    "wecom_bot_secret",
    "wecom_enabled",
]


def get_wecom_config(session: Session) -> dict:
    """获取所有企业微信配置，返回键值字典"""
    configs = session.exec(
        select(SystemConfig).where(SystemConfig.key.in_(WECOM_KEYS))
    ).all()
    config_dict = {c.key: c.value for c in configs}
    return {k: config_dict.get(k, "") for k in WECOM_KEYS}


def is_wecom_enabled(session: Session) -> bool:
    """检查企业微信集成是否已启用"""
    cfg = get_wecom_config(session)
    return cfg.get("wecom_enabled", "false").lower() in ("true", "1", "yes")
