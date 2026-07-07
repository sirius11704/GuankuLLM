"""
Hermes 对话记忆模型

- HermesConversation: 每个用户与 Hermes 的完整对话历史（跨 Agent 上下文合并）
- HermesMemory: 从对话中提取的用户偏好和习惯
"""
from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime


class HermesConversation(SQLModel, table=True):
    """用户-Hermes 对话记录

    每次对话保存一条，支持跨 Agent 上下文合并。
    管理员可查看任意用户的完整对话历史。
    """
    __tablename__ = "hermes_conversation"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, description="系统用户 ID")
    username: str = Field(default="", description="用户名（冗余，方便查询）")
    channel: str = Field(default="wecom", description="渠道: web / wecom / admin")
    agent_key: str = Field(default="general_consulting", description="使用的 Hermes Agent")
    user_message: str = Field(default="", description="用户消息")
    hermes_reply: str = Field(default="", description="Hermes 回复")
    created_at: datetime = Field(default_factory=datetime.now)


class HermesMemory(SQLModel, table=True):
    """用户偏好记忆

    从对话中自动提取用户偏好，下次对话时自动注入上下文。
    管理员可查看和编辑。
    """
    __tablename__ = "hermes_memory"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    category: str = Field(default="preference", description="preference / habit / fact / instruction")
    key: str = Field(description="偏好 key")
    value: str = Field(description="偏好 value")
    confidence: float = Field(default=0.5)
    source: str = Field(default="inferred", description="来源: inferred / user_correction / admin / mcp_tool")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
