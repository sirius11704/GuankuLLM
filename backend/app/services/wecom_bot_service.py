"""
企业微信群机器人消息推送服务

通过 Webhook URL 向企业微信群发送文本/Markdown 消息。
Webhook Key 存储在 SystemConfig 表中。
"""
from typing import List, Optional
from sqlmodel import Session

WEBHOOK_BASE_URL = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send"


def _get_webhook_url(session: Session) -> Optional[str]:
    """从 SystemConfig 读取 Webhook Key 构建 URL"""
    from app.models.system import SystemConfig

    cfg = session.get(SystemConfig, "wecom_webhook_key")
    if not cfg or not cfg.value:
        return None
    return f"{WEBHOOK_BASE_URL}?key={cfg.value}"


def send_text(
    session: Session,
    content: str,
    mentioned_list: Optional[List[str]] = None,
) -> dict:
    """发送纯文本消息到企业微信群

    Args:
        session: 数据库会话
        content: 消息正文（最长 2048 字节）
        mentioned_list: @提醒的用户列表，["@all"] 表示 @所有人

    Returns:
        企微 API 响应 dict，含 errcode/errmsg
    """
    url = _get_webhook_url(session)
    if not url:
        return {"errcode": -1, "errmsg": "Webhook 未配置"}

    payload: dict = {
        "msgtype": "text",
        "text": {"content": content},
    }
    if mentioned_list:
        payload["text"]["mentioned_list"] = mentioned_list

    try:
        resp = requests.post(url, json=payload, timeout=10)
        return resp.json()
    except Exception as e:
        return {"errcode": -1, "errmsg": str(e)}


def send_markdown(session: Session, content: str) -> dict:
    """发送 Markdown 格式消息到企业微信群

    Args:
        session: 数据库会话
        content: Markdown 格式正文（最长 4096 字节）

    Returns:
        企微 API 响应 dict，含 errcode/errmsg
    """
    url = _get_webhook_url(session)
    if not url:
        return {"errcode": -1, "errmsg": "Webhook 未配置"}

    payload = {
        "msgtype": "markdown",
        "markdown": {"content": content},
    }

    try:
        resp = requests.post(url, json=payload, timeout=10)
        return resp.json()
    except Exception as e:
        return {"errcode": -1, "errmsg": str(e)}


def notify_admin(session: Session, message: str) -> dict:
    """向管理员发送通知（简化接口）

    在消息前添加 【GuankuLLM】 前缀标识来源。
    """
    return send_text(session, f"【GuankuLLM】\n{message}")
