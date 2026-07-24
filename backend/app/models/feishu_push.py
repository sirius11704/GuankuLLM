"""
飞书个人推送订阅 - 数据模型

用户自行配置定时推送规则，系统按调度通过执行秘书 Bot 向用户飞书私聊发送个人化内容。
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class FeishuPushSubscription(SQLModel, table=True):
    """飞书个人推送订阅 — 用户自行配置的定时推送规则。"""
    __tablename__ = "feishu_push_subscription"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    bot_id: int = Field(
        foreign_key="feishu_bot_config.id",
        description="发送 Bot，默认执行秘书",
    )
    template_type: str = Field(
        max_length=50,
        description="daily_project / todo_reminder / token_usage / schedule_reminder / knowledge_update / custom",
    )
    frequency: str = Field(
        max_length=30,
        description="hourly / daily_9am / daily_6pm / workday_9am / weekly_mon / mon_wed_fri",
    )
    cron_expression: Optional[str] = Field(
        default=None, max_length=100,
        description="高级模式下的自定义 cron，优先级高于 frequency",
    )
    target_schedule_id: Optional[int] = Field(
        default=None,
        foreign_key="schedule.id",
        description="执行秘书创建的一次性日程提醒所对应的日程",
    )
    custom_prompt: Optional[str] = Field(
        default=None,
        description="仅 template_type=custom 时使用，用户自然语言描述推送内容",
    )
    is_enabled: bool = Field(default=True)
    last_sent_at: Optional[datetime] = Field(default=None)
    last_error: Optional[str] = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class PushSubscriptionCreate(SQLModel):
    template_type: str
    frequency: str = "workday_9am"
    cron_expression: Optional[str] = None
    custom_prompt: Optional[str] = None


class PushSubscriptionUpdate(SQLModel):
    template_type: Optional[str] = None
    frequency: Optional[str] = None
    cron_expression: Optional[str] = None
    custom_prompt: Optional[str] = None
    is_enabled: Optional[bool] = None


class PushSubscriptionRead(SQLModel):
    id: int
    user_id: int
    template_type: str
    frequency: str
    cron_expression: Optional[str]
    target_schedule_id: Optional[int]
    custom_prompt: Optional[str]
    is_enabled: bool
    last_sent_at: Optional[datetime]
    last_error: Optional[str]
    created_at: datetime
    updated_at: datetime
