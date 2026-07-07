"""
Agent 协作任务模型 — 实现多 Agent 流水线

用于 orchestrator 分解复杂任务、分派给专家 agent、收集结果并合成的任务队列。
参考 agency-agents 的 handoff 协议设计。
"""
from typing import Optional
from datetime import datetime
from sqlmodel import Field, SQLModel


class CollaborationTask(SQLModel, table=True):
    """多 Agent 协作中的单个子任务"""
    id: Optional[int] = Field(default=None, primary_key=True)

    # ── 会话关联 ──
    session_key: str = Field(
        index=True,
        description="UUID — 将同一流水线的所有子任务绑定在一起"
    )
    parent_task_id: Optional[int] = Field(
        default=None, foreign_key="collaborationtask.id",
        description="父任务 ID，用于子任务层级"
    )

    # ── 任务标识 ──
    agent_key: str = Field(
        index=True,
        description="指定由哪个专家 agent 执行"
    )
    status: str = Field(
        default="queued",
        description="queued | running | completed | failed"
    )

    # ── 上下文与结果 ──
    input_context_json: Optional[str] = Field(
        default=None,
        description="结构化的 handoff 上下文 JSON（任务描述、前置结果、约束条件）"
    )
    output_result_json: Optional[str] = Field(
        default=None,
        description="Agent 输出结果 JSON"
    )
    error_message: Optional[str] = Field(
        default=None,
        description="失败原因"
    )

    # ── 重试与追踪 ──
    retry_count: int = Field(default=0, description="已重试次数（最大 3）")
    user_id: int = Field(foreign_key="user.id", index=True, description="Token 归属用户")
    username: Optional[str] = Field(default=None, description="用户名（冗余，方便查询）")

    # ── 时间戳 ──
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
