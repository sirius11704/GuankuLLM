"""
企业微信智能机器人 (Smart Bot) 回调 API

处理企业微信智能机器人的回调请求：
- GET  /callback  → URL 验证（echostr 解密返回明文）
- POST /callback  → 接收消息（JSON 解密 + 异步 Hermes 处理）

在企业微信管理后台 → 智能机器人 → 设置回调 URL:
  https://guankullm.top/api/v1/wecom/callback
"""
import json
import logging
import threading
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlmodel import Session

from app.api.deps import get_session
from app.services.wecom_config_service import get_wecom_config, is_wecom_enabled
from app.services.wecom_crypto import verify_url, decrypt_message, encrypt_message

logger = logging.getLogger("wecom.api")

router = APIRouter(tags=["wecom"])


@router.get("/callback")
async def smartbot_verify_url(
    request: Request,
    session: Session = Depends(get_session),
):
    """智能机器人 URL 验证（GET 请求）

    企业微信在保存智能机器人回调配置时发送 GET 请求验证 URL。
    必须解密 echostr 并在 1 秒内返回明文。
    """
    if not is_wecom_enabled(session):
        raise HTTPException(status_code=503, detail="企业微信集成未启用")

    cfg = get_wecom_config(session)
    token = cfg.get("wecom_token", "")
    aes_key = cfg.get("wecom_encoding_aes_key", "")

    if not token or not aes_key:
        raise HTTPException(status_code=500, detail="Token 或 EncodingAESKey 未配置")

    params = request.query_params
    try:
        plain = verify_url(
            token=token,
            aes_key_b64=aes_key,
            msg_signature=params.get("msg_signature", ""),
            timestamp=params.get("timestamp", ""),
            nonce=params.get("nonce", ""),
            echostr=params.get("echostr", ""),
        )
        return PlainTextResponse(content=plain)
    except Exception as e:
        raise HTTPException(status_code=403, detail=f"URL 验证失败: {e}")


@router.post("/callback")
async def smartbot_receive_message(
    request: Request,
    session: Session = Depends(get_session),
):
    """智能机器人接收消息（POST 请求）

    企业微信 POST 加密的 JSON 到此 URL。
    解密后异步处理，必须在 5 秒内返回响应。
    """
    if not is_wecom_enabled(session):
        raise HTTPException(status_code=503, detail="企业微信集成未启用")

    cfg = get_wecom_config(session)
    aes_key = cfg.get("wecom_encoding_aes_key", "")

    if not aes_key:
        raise HTTPException(status_code=500, detail="EncodingAESKey 未配置")

    try:
        body = await request.json()
        encrypt_str = body.get("encrypt", "")
        if not encrypt_str:
            raise HTTPException(status_code=400, detail="缺少 encrypt 字段")

        # 解密消息
        plain_json = decrypt_message(aes_key, encrypt_str)
        msg = json.loads(plain_json)

        # 异步处理消息（独立 session，不共享请求 session）
        thread = threading.Thread(
            target=_process_message,
            args=(msg,),
            daemon=True,
        )
        thread.start()

        # 立即返回空加密响应（企微要求 5 秒内响应）
        empty_reply = encrypt_message(aes_key, "")
        return empty_reply

    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="消息体不是有效 JSON")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"消息处理异常: {e}")


def _process_message(msg: dict):
    """后台线程：处理解密后的智能机器人消息。

    使用独立的 DB session（不共享 FastAPI 请求 session），
    避免 gunicorn preload_app 模式下的并发问题。
    """
    from app.database import engine
    from app.services.wecom_message_service import handle_smartbot_message

    response_url = msg.get("response_url", "")
    with Session(engine) as thread_session:
        try:
            handle_smartbot_message(thread_session, msg, response_url=response_url)
        except Exception:
            logger.exception("Message processing failed | response_url=%s", response_url[:80])
