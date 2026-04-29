from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime
import uuid


class AssistantJob(SQLModel, table=True):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex, primary_key=True)
    user_id: int = Field(index=True)
    status: str = Field(default="queued", index=True)
    query: str
    history_json: str = "[]"
    result: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class KnowledgeParseJob(SQLModel, table=True):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex, primary_key=True)
    user_id: int = Field(index=True)
    status: str = Field(default="queued", index=True)
    options_json: str = "{}"
    total: int = 0
    processed: int = 0
    success: int = 0
    failed: int = 0
    result: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class SystemConfig(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str
    description: Optional[str] = None


class DashboardTaskSuggestion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    task_id: int = Field(index=True)
    advice: str = Field(default="")
    related_files_json: str = Field(default="[]")
    manual_entries_json: str = Field(default="[]")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class AccessLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    timestamp: datetime = Field(default_factory=datetime.now)
    ip_address: str
    method: str
    path: str
    status_code: int
    process_time: float
    user_id: Optional[int] = None
    username: Optional[str] = None
    is_registered: bool = False


# Default Configuration Keys
# active_model: "deepseek" or "qwen"
# deepseek_api_key
# deepseek_base_url
# qwen_api_key
# qwen_base_url
