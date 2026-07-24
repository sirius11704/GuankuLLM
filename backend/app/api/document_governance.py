"""Administrator APIs for document-number and format-library governance."""

import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlmodel import Session, select

from app.api import deps
from app.core.config import settings
from app.models.document_governance import (
    AuthorizationUpdate,
    DocumentNumber,
    DocumentNumberCreate,
    DocumentNumberFormatBindingUpsert,
    DocumentNumberUpdate,
)
from app.models.generated_file import FormatTemplate, FormatTemplateCreate, FormatTemplateUpdate
from app.models.project import Project
from app.models.user import User
from app.services.document_governance_service import (
    DocumentNumberService,
    FormatLibraryService,
    IssuanceStatisticsService,
)


router = APIRouter()


def _number_payload(number: DocumentNumber, session: Session) -> dict:
    project = session.get(Project, number.project_id) if number.project_id else None
    return {
        "id": number.id, "code": number.code, "name": number.name,
        "level": number.level, "department": number.department,
        "project_id": number.project_id, "project_name": project.name if project else None,
        "description": number.description, "is_active": number.is_active,
        "is_department_open": number.is_department_open,
        "created_at": number.created_at.isoformat(), "updated_at": number.updated_at.isoformat(),
        "granted_user_ids": DocumentNumberService.list_granted_user_ids(session, number.id),
    }


def _format_payload(template, session: Session) -> dict:
    project = session.get(Project, template.project_id) if template.project_id else None
    return {
        "id": template.id, "name": template.name, "file_type": template.file_type,
        "config_json": template.config_json, "description": template.description,
        "is_active": template.is_active, "is_system": template.is_system,
        "usage_count": template.usage_count, "scope_level": template.scope_level,
        "department": template.department,
        "project_id": template.project_id, "project_name": project.name if project else None,
        "is_department_open": template.is_department_open,
        "template_path": template.template_path, "original_filename": template.original_filename,
        "auto_captured": template.auto_captured,
        "created_at": template.created_at.isoformat(), "updated_at": template.updated_at.isoformat(),
        "granted_user_ids": FormatLibraryService.list_granted_user_ids(session, template.id),
    }


@router.get("/admin/numbers")
def list_document_numbers(
    level: Optional[str] = None,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    query = select(DocumentNumber)
    if level:
        query = query.where(DocumentNumber.level == level)
    rows = list(session.exec(query.order_by(DocumentNumber.level, DocumentNumber.code)).all())
    return {"success": True, "data": [_number_payload(row, session) for row in rows]}


@router.post("/admin/numbers")
def create_document_number(
    data: DocumentNumberCreate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        number = DocumentNumberService.create(session, data, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"success": True, "data": _number_payload(number, session)}


@router.put("/admin/numbers/{number_id}")
def update_document_number(
    number_id: int,
    data: DocumentNumberUpdate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        number = DocumentNumberService.update(session, number_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not number:
        raise HTTPException(status_code=404, detail="文号不存在")
    return {"success": True, "data": _number_payload(number, session)}


@router.put("/admin/numbers/{number_id}/authorizations")
def replace_document_number_authorizations(
    number_id: int,
    data: AuthorizationUpdate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    if not session.get(DocumentNumber, number_id):
        raise HTTPException(status_code=404, detail="文号不存在")
    DocumentNumberService.replace_grants(session, number_id, data.user_ids, current_user)
    return {"success": True, "data": {"user_ids": DocumentNumberService.list_granted_user_ids(session, number_id)}}


@router.get("/admin/numbers/{number_id}/format-bindings")
def list_number_format_bindings(
    number_id: int,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    if not session.get(DocumentNumber, number_id):
        raise HTTPException(status_code=404, detail="文号不存在")
    bindings = FormatLibraryService.list_number_bindings(session, number_id)
    return {
        "success": True,
        "data": [
            {
                "id": binding.id, "file_type": binding.file_type,
                "format_template_id": binding.format_template_id,
                "format_name": session.get(FormatTemplate, binding.format_template_id).name,
            }
            for binding in bindings
        ],
    }


@router.put("/admin/numbers/{number_id}/format-bindings/{file_type}")
def set_number_format_binding(
    number_id: int,
    file_type: str,
    data: DocumentNumberFormatBindingUpsert,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    if not session.get(DocumentNumber, number_id):
        raise HTTPException(status_code=404, detail="文号不存在")
    try:
        binding = FormatLibraryService.set_number_binding(session, number_id, file_type, data, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"success": True, "data": {"id": binding.id, "format_template_id": binding.format_template_id}}


@router.get("/admin/formats")
def list_format_templates(
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    return {"success": True, "data": [_format_payload(item, session) for item in FormatLibraryService.list_all(session)]}


@router.post("/admin/formats")
def create_format_template(
    data: FormatTemplateCreate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        template = FormatLibraryService.create(session, data, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"success": True, "data": _format_payload(template, session)}


@router.put("/admin/formats/{template_id}")
def update_format_template(
    template_id: int,
    data: FormatTemplateUpdate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        template = FormatLibraryService.update(session, template_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not template:
        raise HTTPException(status_code=404, detail="格式不存在")
    return {"success": True, "data": _format_payload(template, session)}


@router.put("/admin/formats/{template_id}/authorizations")
def replace_format_authorizations(
    template_id: int,
    data: AuthorizationUpdate,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    if not session.get(FormatTemplate, template_id):
        raise HTTPException(status_code=404, detail="格式不存在")
    FormatLibraryService.replace_grants(session, template_id, data.user_ids, current_user)
    return {"success": True, "data": {"user_ids": FormatLibraryService.list_granted_user_ids(session, template_id)}}


@router.post("/admin/formats/{template_id}/upload")
def upload_format_template_file(
    template_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    template = session.get(FormatTemplate, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="格式不存在")
    suffix = Path(file.filename or "").suffix.lower()
    expected = {"doc": {".doc", ".docx"}, "docx": {".doc", ".docx"}, "xls": {".xls", ".xlsx"}, "xlsx": {".xls", ".xlsx"}, "html": {".html", ".htm"}}
    if suffix not in expected.get(template.file_type, set()):
        raise HTTPException(status_code=400, detail="上传文件与格式类型不匹配")
    library_dir = Path(settings.RAG_STORAGE_PATH) / "format_library"
    library_dir.mkdir(parents=True, exist_ok=True)
    target = library_dir / f"{template.id}-{datetime.now():%Y%m%d%H%M%S}{suffix}"
    with target.open("wb") as output:
        shutil.copyfileobj(file.file, output)
    template.template_path = str(target)
    template.original_filename = os.path.basename(file.filename or target.name)
    template.updated_at = datetime.now()
    session.add(template)
    session.commit()
    session.refresh(template)
    return {"success": True, "data": _format_payload(template, session)}


@router.get("/admin/statistics")
def document_statistics(
    year: int,
    month: Optional[int] = None,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        return {"success": True, "data": IssuanceStatisticsService.statistics(session, year, month)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/admin/statistics/report")
def document_statistics_report(
    year: int,
    month: Optional[int] = None,
    current_user: User = Depends(deps.get_current_admin_user),
    session: Session = Depends(deps.get_session),
):
    try:
        return {"success": True, "data": IssuanceStatisticsService.report(session, year, month)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
