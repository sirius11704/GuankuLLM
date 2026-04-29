from typing import Optional
from sqlmodel import Field, SQLModel
from datetime import datetime

class DocumentTemplateBase(SQLModel):
    name: str
    type: str # Letter, Report
    content_path: str
    description: Optional[str] = None

class DocumentTemplate(DocumentTemplateBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

class DocumentTemplateCreate(DocumentTemplateBase):
    pass

class DocumentTemplateRead(DocumentTemplateBase):
    id: int

class GeneratedDocumentBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    type: str
    title: str
    storage_path: str
    created_at: datetime = Field(default_factory=datetime.now)

class GeneratedDocument(GeneratedDocumentBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

class GeneratedDocumentCreate(GeneratedDocumentBase):
    pass

class GeneratedDocumentRead(GeneratedDocumentBase):
    id: int
