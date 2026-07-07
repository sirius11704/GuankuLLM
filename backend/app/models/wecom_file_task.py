"""WeCom 待处理文件任务"""
from datetime import datetime, timedelta
from typing import Optional
from sqlmodel import SQLModel, Field


class WeComFileTask(SQLModel, table=True):
    __tablename__ = "wecom_file_task"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    user_name: str
    wecom_user_id: Optional[str] = None
    original_message: str
    action_description: Optional[str] = None
    uploaded_file_path: Optional[str] = None
    uploaded_file_name: Optional[str] = None
    status: str = Field(default="pending_upload")
    result_text: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    expires_at: datetime = Field(default_factory=lambda: datetime.now() + timedelta(minutes=5))

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at


class FileTaskRead(SQLModel):
    id: int; user_id: int; user_name: str; original_message: str
    action_description: Optional[str] = None
    uploaded_file_path: Optional[str] = None; uploaded_file_name: Optional[str] = None
    status: str; result_text: Optional[str] = None
    created_at: datetime; expires_at: datetime
