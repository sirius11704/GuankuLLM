"""Dedicated Feishu WebSocket listener for employee onboarding."""
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.database import engine
from app.models.onboarding import FeishuOnboardingConfig, OnboardingRequest
from sqlmodel import Session, select

logger = logging.getLogger("feishu.onboarding")
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _value(source, key, default=""):
    return getattr(source, key, default) if source is not None else default


def _send_text(app_id: str, app_secret: str, open_id: str, text: str) -> bool:
    if not open_id:
        return False
    try:
        token_response = requests.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": app_id, "app_secret": app_secret}, timeout=10,
        ).json()
        token = token_response.get("tenant_access_token")
        if not token:
            logger.error("Could not obtain tenant token: %s", token_response.get("code"))
            return False
        response = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/messages",
            params={"receive_id_type": "open_id"},
            headers={"Authorization": f"Bearer {token}"},
            json={"receive_id": open_id, "msg_type": "text", "content": json.dumps({"text": text})},
            timeout=10,
        ).json()
        if response.get("code", 0) != 0:
            logger.error("Could not send onboarding message: %s", response)
            return False
        return True
    except Exception as exc:
        logger.exception("Onboarding message send failed: %s", exc)
        return False


def _handle_user_created(event_data) -> None:
    """Create/reopen a one-time request and invite the newly added member."""
    event = _value(event_data, "event")
    # contact.user.created_v3 places its member payload in ``object``.
    # Keep ``user`` as a compatibility fallback for older SDK payloads.
    user = _value(event, "object") or _value(event, "user")
    union_id = _value(user, "union_id")
    open_id = _value(user, "open_id")
    name = _value(user, "name")
    if not union_id:
        logger.warning(
            "Employee-created event has no union_id; fields=%s",
            list(getattr(user, "__dict__", {}).keys()),
        )
        return

    with Session(engine) as session:
        config = session.exec(select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)).first()
        if not config:
            return
        request = session.exec(select(OnboardingRequest).where(OnboardingRequest.feishu_union_id == union_id)).first()
        if request and request.status == "approved":
            return
        if request is None:
            import secrets
            request = OnboardingRequest(
                feishu_union_id=union_id,
                token=secrets.token_urlsafe(32),
                expires_at=datetime.now() + timedelta(days=7),
            )
        request.feishu_open_id = open_id or request.feishu_open_id
        request.feishu_name = name or request.feishu_name
        request.status = "pending_profile"
        request.expires_at = datetime.now() + timedelta(days=7)
        request.updated_at = datetime.now()
        session.add(request)
        session.commit()
        token = request.token
        app_id, app_secret = config.app_id, config.app_secret

    url = f"https://guankullm.top/onboarding/{token}"
    _send_text(
        app_id, app_secret, open_id,
        "欢迎加入。请在 7 天内完成系统账号登记：\n"
        f"{url}\n"
        "提交后将由管理员审核并为您开通账号。",
    )
    logger.info("Onboarding invitation created for %s", union_id[-8:])

def _handle_user_deleted(event_data) -> None:
    event = _value(event_data, "event")
    user = _value(event, "object") or _value(event, "user")
    union_id = _value(user, "union_id")
    if not union_id:
        return
    from app.models.feishu import FeishuUserBinding
    from app.models.user import User
    with Session(engine) as session:
        binding = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.feishu_union_id == union_id)).first()
        if binding and binding.system_user_id:
            system_user = session.get(User, binding.system_user_id)
            if system_user:
                system_user.departed_at = datetime.now()
                session.add(system_user); session.commit()
                logger.warning("Feishu member departed; system account requires deletion: %s", system_user.username)


def run() -> None:
    from lark_oapi import EventDispatcherHandler
    from lark_oapi.ws import Client as WSClient

    while True:
        try:
            with Session(engine) as session:
                config = session.exec(select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)).first()
            if not config or not config.app_id or not config.app_secret:
                time.sleep(30)
                continue
            dispatcher = (
                EventDispatcherHandler.builder("", "")
                .register_p2_contact_user_created_v3(_handle_user_created)
                .register_p2_contact_user_deleted_v3(_handle_user_deleted)
                .build()
            )
            with open(os.path.join(_ROOT, ".feishu_pid_onboarding"), "w") as pid_file:
                pid_file.write(str(os.getpid()))
            logger.info("Onboarding listener starting")
            WSClient(app_id=config.app_id, app_secret=config.app_secret, event_handler=dispatcher).start()
        except Exception as exc:
            logger.exception("Onboarding listener failed: %s", exc)
            time.sleep(10)


if __name__ == "__main__":
    run()
