"""
Agent 管理模型
管理 Hermes Agent 的注册信息，包括绑定的 MCP 工作流和已安装的 Skills。
"""

from typing import Optional, List
from sqlmodel import Field, SQLModel, Column, JSON
from datetime import datetime


class Agent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True, description="Agent 名称")
    role_description: str = Field(default="", description="角色描述")
    agent_key: str = Field(
        default="", description="对应 lobster_client.AGENT_MAP 中的 key"
    )
    bound_mcp: str = Field(
        default="manager_mcp", description="绑定的 MCP Server 名称"
    )
    skills_json: str = Field(
        default="[]", sa_column=Column(JSON), description="已安装的 Skills 列表"
    )
    is_active: bool = Field(default=True, description="是否启用")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class AgentCreate(SQLModel):
    name: str
    role_description: str = ""
    agent_key: str = ""
    bound_mcp: str = "guanku"
    skills_json: Optional[List[str]] = None
    is_active: bool = True


class AgentUpdate(SQLModel):
    name: Optional[str] = None
    role_description: Optional[str] = None
    agent_key: Optional[str] = None
    bound_mcp: Optional[str] = None
    skills_json: Optional[List[str]] = None
    is_active: Optional[bool] = None
