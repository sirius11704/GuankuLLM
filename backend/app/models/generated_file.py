from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime


class GeneratedFileBase(SQLModel):
    user_id: int = Field(foreign_key="user.id", index=True)
    title: str
    content_text: str = Field(default="")
    source_module: str = Field(default="")
    source_id: Optional[int] = None
    generated_path: Optional[str] = None
    generated_format: Optional[str] = None


class GeneratedFile(GeneratedFileBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)


class GeneratedFileCreate(SQLModel):
    user_id: int
    title: str
    content_text: str
    source_module: str = ""
    source_id: Optional[int] = None


class GeneratedFileRead(GeneratedFileBase):
    id: int
    created_at: datetime


class GeneratedFileUpdate(SQLModel):
    title: Optional[str] = None
    content_text: Optional[str] = None


class FormatTemplateBase(SQLModel):
    name: str
    file_type: str  # "docx" | "ppt"
    config_json: str = "{}"
    description: str = ""
    is_active: bool = True
    is_system: bool = False
    created_by: Optional[int] = Field(default=None, foreign_key="user.id")
    sort_order: int = 0
    usage_count: int = 0


class FormatTemplate(FormatTemplateBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class FormatTemplateCreate(SQLModel):
    name: str
    file_type: str
    config_json: str = "{}"
    description: str = ""
    sort_order: int = 0


class FormatTemplateUpdate(SQLModel):
    name: Optional[str] = None
    file_type: Optional[str] = None
    config_json: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class FormatTemplateRead(FormatTemplateBase):
    id: int
    created_at: datetime
    updated_at: datetime


class FormatSuggestRequest(SQLModel):
    name: str
    file_type: str
    scenario_description: str = ""


class GenerateFileRequest(SQLModel):
    file_type: str  # "docx" | "xlsx" | "ppt"
    format_template_id: Optional[int] = None
