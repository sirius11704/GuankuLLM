"""Document number, format-library, and issuance-governance models."""

from datetime import datetime
from typing import List, Optional

from sqlmodel import Field, SQLModel


class DocumentNumber(SQLModel, table=True):
    """A registered outgoing-document number and its administrative scope."""

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True)
    name: str = Field(default="")
    level: str = Field(index=True)  # company | department | project
    department: Optional[str] = Field(default=None, index=True)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    description: str = Field(default="")
    is_active: bool = Field(default=True)
    is_department_open: bool = Field(default=True)
    created_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class DocumentNumberAuthorization(SQLModel, table=True):
    """An individual authorization for a document number."""

    id: Optional[int] = Field(default=None, primary_key=True)
    document_number_id: int = Field(foreign_key="documentnumber.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    granted_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.now)


class DocumentNumberFormatBinding(SQLModel, table=True):
    """The administrator-selected format for one document number and file type."""

    id: Optional[int] = Field(default=None, primary_key=True)
    document_number_id: int = Field(foreign_key="documentnumber.id", index=True)
    file_type: str = Field(index=True)  # docx | xlsx | html
    format_template_id: int = Field(foreign_key="formattemplate.id", index=True)
    created_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class FormatTemplateAuthorization(SQLModel, table=True):
    """Individual authorization for a format-library item."""

    id: Optional[int] = Field(default=None, primary_key=True)
    format_template_id: int = Field(foreign_key="formattemplate.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    granted_by: Optional[int] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.now)


class OfficialDocumentIssue(SQLModel, table=True):
    """Immutable issuance registration used by the annual/monthly reports."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    generated_file_id: Optional[int] = Field(default=None, foreign_key="generatedfile.id", index=True)
    document_number_id: Optional[int] = Field(default=None, foreign_key="documentnumber.id", index=True)
    title: str
    file_type: str = Field(default="docx")
    level: Optional[str] = Field(default=None, index=True)
    department: Optional[str] = Field(default=None, index=True)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    issued_at: datetime = Field(default_factory=datetime.now, index=True)


class SecretaryDocumentSession(SQLModel, table=True):
    """A short-lived, server-side state machine for the secretary's document flow."""

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    agent_key: str = Field(default="executive_secretary", index=True)
    status: str = Field(index=True)
    source_request: str = Field(default="")
    needs_document_number: Optional[bool] = Field(default=None)
    selected_level: Optional[str] = Field(default=None)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    document_number_id: Optional[int] = Field(default=None, foreign_key="documentnumber.id")
    format_template_id: Optional[int] = Field(default=None, foreign_key="formattemplate.id")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class DocumentNumberCreate(SQLModel):
    code: str
    name: str = ""
    level: str
    department: Optional[str] = None
    project_id: Optional[int] = None
    description: str = ""
    is_department_open: bool = True


class DocumentNumberUpdate(SQLModel):
    code: Optional[str] = None
    name: Optional[str] = None
    department: Optional[str] = None
    project_id: Optional[int] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    is_department_open: Optional[bool] = None


class DocumentNumberFormatBindingUpsert(SQLModel):
    format_template_id: int


class AuthorizationUpdate(SQLModel):
    user_ids: List[int] = []
