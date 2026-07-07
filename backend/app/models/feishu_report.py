"""
飞书报表推送 — 数据模型

Phase 1 交付物。管理报表定时推送的策略配置。

参见: docs/feishu-integration-guide.md Task 1.3
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class FeishuReportSchedule(SQLModel, table=True):
    """飞书报表推送调度配置。

    每条记录 = 一份报表的定时推送规则。
    一个 Bot 可以有多条调度（如日报 + 周报 + 告警）。
    """

    __tablename__ = "feishu_report_schedule"

    id: Optional[int] = Field(default=None, primary_key=True)
    bot_id: int = Field(foreign_key="feishu_bot_config.id", index=True)
    report_type: str = Field(max_length=50, description="daily / weekly / token / alert")
    cron_expression: str = Field(max_length=100, default="0 9 * * *")
    target_chat_ids: str = Field(default="[]", description="目标群 chat_id 的 JSON 数组")
    is_enabled: bool = Field(default=True)
    last_sent_at: Optional[datetime] = Field(default=None)
    last_error: str = Field(default="", max_length=500)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class FeishuReportScheduleCreate(SQLModel):
    bot_id: int
    report_type: str
    cron_expression: str = "0 9 * * *"
    target_chat_ids: str = "[]"


class FeishuReportScheduleUpdate(SQLModel):
    report_type: Optional[str] = None
    cron_expression: Optional[str] = None
    target_chat_ids: Optional[str] = None
    is_enabled: Optional[bool] = None


class FeishuReportScheduleRead(SQLModel):
    id: int
    bot_id: int
    report_type: str
    cron_expression: str
    target_chat_ids: str
    is_enabled: bool
    last_sent_at: Optional[datetime]
    last_error: str
    created_at: datetime
    updated_at: datetime
