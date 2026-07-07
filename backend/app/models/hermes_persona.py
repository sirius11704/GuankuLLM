"""
Hermes 人格管理模型

- HermesPersona: 每个绑定用户的 Hermes 交互人格设置
  管理员可设置 Agent、称呼、能力介绍、自定义 prompt；
  系统每 30 轮对话自动提取用户偏好为 skill 存入 extracted_skills。
"""
from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime


class HermesPersona(SQLModel, table=True):
    """Hermes 用户人格配置

    每个 WeComBinding 对应一个 Persona。
    决定 Hermes 与该用户的交互风格、能力侧重和称呼方式。
    """
    __tablename__ = "hermes_persona"

    id: Optional[int] = Field(default=None, primary_key=True)
    binding_id: int = Field(
        foreign_key="wecom_user_binding.id",
        unique=True,
        index=True,
        description="关联的企业微信绑定 ID",
    )
    system_user_id: int = Field(
        foreign_key="user.id",
        index=True,
        description="系统用户 ID（冗余，便于查询）",
    )

    # ── 基础人格设置 ──
    agent_key: str = Field(
        default="main",
        description="路由到的 Hermes Agent: main(最高权限) / 指定 agent key",
    )
    self_name: str = Field(
        default="诚崽",
        description="Hermes 对该用户的自称",
    )
    user_title: str = Field(
        default="",
        description="对该用户的称呼，如 '易总'、'张工'",
    )
    capabilities: str = Field(
        default="[]",
        description="JSON 数组：重点展示的服务能力列表",
    )
    custom_prompt: str = Field(
        default="",
        description="管理员自定义的额外 prompt（追加到系统 prompt 末尾）",
    )

    # ── 自动提取的偏好技能 (skill) ──
    extracted_skills: str = Field(
        default="[]",
        description="JSON: [{name, content, confidence, extracted_at}] 从对话中自动提取的用户偏好",
    )
    conversation_count_since_skill_update: int = Field(
        default=0,
        description="自上次 skill 更新后的对话轮数，达到 30 触发自动提取",
    )
    skill_version: int = Field(default=0, description="skill 更新版本号")

    # ── 时间戳 ──
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
