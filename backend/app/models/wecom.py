"""
企业微信集成数据模型
- WeComBinding: 用户绑定关系（含优先级）
- WeComBindingCode: 一次性绑定码
- WeComMessageLog: 消息通信日志
"""
from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime


class WeComBinding(SQLModel, table=True):
    """企业微信用户绑定

    将企业微信用户 ID 映射到系统用户 ID。
    管理端可设置优先级和日限额来控制响应质量和速率。
    """
    __tablename__ = "wecom_user_binding"

    id: Optional[int] = Field(default=None, primary_key=True)
    wecom_user_id: str = Field(index=True, description="企业微信用户 ID")
    wecom_name: str = Field(default="", description="企业微信显示名")
    wecom_corp_id: str = Field(default="", description="企业 ID")
    system_user_id: int = Field(foreign_key="user.id", unique=True, description="系统用户 ID")
    is_active: bool = Field(default=True, description="是否启用")
    priority: str = Field(default="normal", description="优先级: high / normal / low")
    agent_key: str = Field(default="general_consulting", description="分配的 Hermes Agent")
    daily_limit: int = Field(default=50, description="每日消息上限")
    messages_today: int = Field(default=0, description="今日已发送消息数")
    last_reset_date: Optional[datetime] = Field(default=None, description="上次重置计数器的日期")
    bound_at: datetime = Field(default_factory=datetime.now, description="绑定时间")
    last_active: datetime = Field(default_factory=datetime.now, description="最后活跃时间")


class WeComBindingCode(SQLModel, table=True):
    """一次性绑定码

    用户在 Web 端生成 6 位数字码，在企业微信中发送该码完成绑定。
    有效期 5 分钟，使用后即失效。
    """
    __tablename__ = "wecom_binding_code"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, description="6位数字绑定码")
    system_user_id: int = Field(description="发起绑定的系统用户 ID")
    used: bool = Field(default=False, description="是否已使用")
    wecom_user_id: Optional[str] = Field(default=None, description="使用此码的企微用户ID")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    expires_at: datetime = Field(description="过期时间（创建后5分钟）")
    used_at: Optional[datetime] = Field(default=None, description="使用时间")


class WeComMessageLog(SQLModel, table=True):
    """企业微信消息通信日志

    记录所有通过智能机器人的收发消息，供管理员监控和审计。
    """
    __tablename__ = "wecom_message_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    msgid: str = Field(index=True, description="企微消息 ID")
    wecom_user_id: str = Field(index=True, description="企微用户 ID")
    system_user_id: Optional[int] = Field(default=None, description="系统用户 ID")
    username: str = Field(default="", description="系统用户名（便于查询）")
    direction: str = Field(description="消息方向: incoming / outgoing")
    content: str = Field(default="", description="消息内容")
    content_preview: str = Field(default="", description="内容预览（前100字符）")
    chat_type: str = Field(default="single", description="会话类型: single / group")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
