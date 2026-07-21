"""
飞书通道数据模型

- FeishuBotConfig: 每个 Bot 的身份凭证和应用配置
- FeishuUserBinding: 飞书用户 ←→ 系统用户绑定
"""
from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime


class FeishuBotConfig(SQLModel, table=True):
    """飞书 Bot 配置 — 每个 agent 角色对应一个飞书自建应用

    管理员在 Web 后台配置 App ID / App Secret，
    系统自动建立 WebSocket 长连接并路由消息。
    """
    __tablename__ = "feishu_bot_config"

    id: Optional[int] = Field(default=None, primary_key=True)
    agent_key: str = Field(
        index=True,
        description="绑定的 Hermes Agent key: knowledge_consultant / document_writer / project_planner 等",
    )
    bot_name: str = Field(
        default="",
        description="Bot 显示名称：知识顾问 / 文档助手 / 项目助理",
    )
    app_id: str = Field(
        default="",
        description="飞书自建应用 App ID (cli_xxx)",
    )
    app_secret: str = Field(
        default="",
        description="飞书自建应用 App Secret",
    )
    is_enabled: bool = Field(
        default=True,
        description="是否启用该 Bot",
    )
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class FeishuUserBinding(SQLModel, table=True):
    """飞书用户 ←→ 系统用户绑定

    用户首次给任意 Bot 发消息时自动创建待绑定记录，
    管理员完成一对一绑定后才能访问系统数据。
    基于飞书 union_id（租户级统一 ID）识别用户身份。
    """
    __tablename__ = "feishu_user_binding"

    id: Optional[int] = Field(default=None, primary_key=True)
    feishu_union_id: str = Field(
        index=True,
        description="飞书 union_id（租户级统一 ID，跨所有 Bot 一致）",
    )
    feishu_open_id: str = Field(
        default="",
        description="飞书 open_id（per-app，首次交互的 Bot）",
    )
    feishu_name: str = Field(
        default="",
        description="飞书用户显示名",
    )
    system_user_id: Optional[int] = Field(
        default=None,
        foreign_key="user.id",
        index=True,
        description="绑定的系统用户 ID；为空表示待管理员绑定，不能访问业务数据",
    )
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
