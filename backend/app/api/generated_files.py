"""
已生成文件 API 路由。
用户侧: GET / — 我的文件列表, GET /{id} — 详情, DELETE /{id} — 删除
         GET /formats — 可用格式模板, POST /{id}/generate — 生成文件
         GET /download/{id} — 下载文件
管理员侧: GET /admin/all — 所有用户文件
          GET/POST/PUT/DELETE /admin/formats — 格式模板管理
          POST /admin/formats/suggest — Hermes 格式建议
"""

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.models.user import User, UserRole
from app.models.generated_file import (
    FormatTemplateCreate,
    FormatTemplateUpdate,
    FormatSuggestRequest,
    GenerateFileRequest,
)
from app.api import deps
from app.services.generated_file_service import (
    GeneratedFileService,
    FormatTemplateService,
)
from app.services.file_agent import suggest_format

router = APIRouter()
admin_router = APIRouter()


def _legacy_feature_removed() -> None:
    raise HTTPException(
        status_code=410,
        detail="旧文件库与通用格式转换已下线，请使用执行秘书的文号与格式库流程。",
    )


@router.get("/download/{file_id}")
def download_secretary_delivery(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """The only remaining generated-file endpoint: governed secretary delivery."""
    gf = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not gf and current_user.role == UserRole.ADMIN:
        gf = GeneratedFileService.get_file(file_id)
    if not gf or gf.agent_key != "executive_secretary" or not gf.generated_path:
        raise HTTPException(status_code=404, detail="受控文件不存在")
    if not os.path.isfile(gf.generated_path):
        raise HTTPException(status_code=404, detail="受控文件已丢失")
    return FileResponse(
        path=gf.generated_path,
        filename=os.path.basename(gf.generated_path),
        media_type="application/octet-stream",
    )


@router.get("/")
def list_secretary_deliveries(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(deps.get_current_user),
):
    """Return the current user's persisted executive-secretary deliveries only."""
    files, total = GeneratedFileService.list_secretary_deliveries(
        user_id=current_user.id,
        offset=offset,
        limit=limit,
    )
    return {
        "success": True,
        "data": [
            {
                "id": file.id,
                "title": file.title,
                "source_module": "executive_secretary",
                "created_at": file.created_at.isoformat() if file.created_at else None,
                "generated_format": file.generated_format,
                "is_official_document": file.is_official_document,
                "document_number_id": file.document_number_id,
            }
            for file in files
        ],
        "meta": {"total": total, "offset": offset, "limit": limit},
    }


@router.get("/{file_id}")
def get_secretary_delivery(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """Return preview metadata for one of the current user's secretary deliveries."""
    file = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not file or file.agent_key != "executive_secretary":
        raise HTTPException(status_code=404, detail="受控文件不存在")
    preview = GeneratedFileService.read_delivery_preview(file.generated_path) if file.generated_path else ""
    return {
        "success": True,
        "data": {
            "id": file.id,
            "title": file.title,
            "content_text": preview or file.content_text or "",
            "generated_format": file.generated_format,
            "created_at": file.created_at.isoformat() if file.created_at else None,
        },
    }


@router.delete("/{file_id}")
def delete_secretary_delivery(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """Allow a user to remove their own persisted secretary delivery record."""
    file = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not file or file.agent_key != "executive_secretary":
        raise HTTPException(status_code=404, detail="受控文件不存在")
    GeneratedFileService.delete_file(file_id, user_id=current_user.id)
    return {"success": True, "message": "文件已删除"}


# ─── 用户侧路由 ─────────────────────────────────────────

@router.get("/legacy", include_in_schema=False)
def list_my_files(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(deps.get_current_user),
):
    """获取当前用户的已生成文件列表。"""
    _legacy_feature_removed()
    files, total = GeneratedFileService.list_user_files(
        user_id=current_user.id,
        offset=offset,
        limit=limit,
    )
    return {
        "success": True,
        "data": [
            {
                "id": f.id,
                "title": f.title,
                "source_module": f.source_module,
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "generated_format": f.generated_format,
                "generated_path": f.generated_path,
                "has_file": bool(f.generated_path),
                "review_status": f.review_status,
            }
            for f in files
        ],
        "meta": {"total": total, "offset": offset, "limit": limit},
    }


@router.get("/legacy/formats", include_in_schema=False)
def list_available_formats(
    file_type: Optional[str] = Query(None),
    current_user: User = Depends(deps.get_current_user),
):
    """获取可用的格式模板列表（用户侧，仅启用的）。"""
    _legacy_feature_removed()
    templates = FormatTemplateService.list_templates(
        file_type=file_type,
        active_only=True,
    )
    return {
        "success": True,
        "data": [
            {
                "id": t.id,
                "name": t.name,
                "file_type": t.file_type,
                "description": t.description,
                "usage_count": t.usage_count,
            }
            for t in templates
        ],
    }


@router.get("/legacy/{file_id}", include_in_schema=False)
def get_file_detail(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """获取单个文件详情（含完整文本内容）。如 content_text 为空则自动从文件提取。"""
    _legacy_feature_removed()
    gf = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not gf:
        raise HTTPException(status_code=404, detail="文件不存在")

    content_text = gf.content_text or ""

    # 如果 content_text 为空但文件存在，自动提取文本用于预览
    if not content_text and gf.generated_path and os.path.isfile(gf.generated_path):
        try:
            ext = (gf.generated_format or "").lower()
            fp = gf.generated_path
            if ext == "pptx" or fp.endswith(".pptx"):
                from app.services.document_parser import extract_text_from_pptx
                content_text = extract_text_from_pptx(fp)
            elif ext == "docx" or fp.endswith(".docx"):
                from app.services.document_parser import extract_text_from_docx
                content_text = extract_text_from_docx(fp)
            elif ext == "xlsx" or ext == "xls" or fp.endswith((".xlsx", ".xls")):
                from app.services.document_parser import extract_text_from_excel
                content_text = extract_text_from_excel(fp)
            elif ext == "pdf" or fp.endswith(".pdf"):
                from app.services.document_parser import extract_text_from_pdf
                content_text = extract_text_from_pdf(fp)
            elif ext in ("txt", "html", "csv", "md"):
                with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                    content_text = fh.read()[:10000]
            # 回写到 DB 方便下次预览
            if content_text and not gf.content_text:
                try:
                    gf.content_text = content_text[:5000]
                    from app.services.generated_file_service import engine
                    from sqlmodel import Session as _S
                    with _S(engine) as s:
                        s.add(gf)
                        s.commit()
                except Exception:
                    pass
        except Exception as e:
            content_text = f"[文件内容无法提取: {str(e)[:100]}]"

    return {
        "success": True,
        "data": {
            "id": gf.id,
            "title": gf.title,
            "content_text": content_text,
            "source_module": gf.source_module,
            "source_id": gf.source_id,
            "generated_format": gf.generated_format,
            "review_status": gf.review_status,
            "risk_review": gf.risk_review,
            "quality_review": gf.quality_review,
            "reviewed_at": gf.reviewed_at.isoformat() if gf.reviewed_at else None,
            "created_at": gf.created_at.isoformat() if gf.created_at else None,
        },
    }


@router.delete("/legacy/{file_id}", include_in_schema=False)
def delete_my_file(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """删除我的文件。"""
    _legacy_feature_removed()
    ok = GeneratedFileService.delete_file(file_id, user_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"success": True, "message": "文件已删除"}


@router.post("/legacy/{file_id}/generate", include_in_schema=False)
def generate_formatted_file(
    file_id: int,
    req: GenerateFileRequest,
    current_user: User = Depends(deps.get_current_user),
    session = Depends(deps.get_session),
):
    """生成格式化文件。调用 Hermes file_formatter Agent。"""
    _legacy_feature_removed()
    try:
        output_path = GeneratedFileService.generate_and_save(
            file_id=file_id,
            user_id=current_user.id,
            file_type=req.file_type,
            format_template_id=req.format_template_id,
            current_user=current_user,
            session=session,
        )
        return {
            "success": True,
            "data": {
                "output_path": output_path,
                "file_id": file_id,
                "download_url": f"/api/v1/generated-files/download/{file_id}",
            },
        }
    except ValueError as e:
        msg = str(e)
        status = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/legacy/download/{file_id}", include_in_schema=False)
def download_file(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """下载生成的格式化文件。"""
    _legacy_feature_removed()
    gf = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not gf or not gf.generated_path:
        raise HTTPException(status_code=404, detail="文件尚未生成或不存在")

    if not os.path.isfile(gf.generated_path):
        raise HTTPException(status_code=404, detail="生成文件已丢失，请重新生成")

    ext_map = {"docx": "docx", "xlsx": "xlsx", "ppt": "pptx", "html": "html", "pdf": "pdf"}
    ext = ext_map.get(gf.generated_format, "docx")
    filename = f"{gf.title}.{ext}"

    return FileResponse(
        path=gf.generated_path,
        filename=filename,
        media_type="application/octet-stream",
    )


@router.get("/legacy/output", include_in_schema=False)
def download_output_file(path: str = ""):
    """直接从 output 目录下载文件（用于 Agent 生成文件的客服端下载）。"""
    _legacy_feature_removed()
    safe_name = os.path.basename(path)
    if not safe_name or ".." in safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    file_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "output", safe_name
    )
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=file_path, filename=safe_name, media_type="application/octet-stream",
    )


# ─── 管理员路由 ─────────────────────────────────────────

@admin_router.get("/all")
def admin_list_all_files(
    user_id: Optional[int] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员查看所有用户的生成文件。"""
    files, total = GeneratedFileService.list_all_files(
        user_id_filter=user_id,
        offset=offset,
        limit=limit,
    )
    return {
        "success": True,
        "data": [
            {
                "id": f.id,
                "user_id": f.user_id,
                "title": f.title,
                "source_module": f.source_module,
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "generated_format": f.generated_format,
                "review_status": f.review_status,
            }
            for f in files
        ],
        "meta": {"total": total, "offset": offset, "limit": limit},
    }


@admin_router.delete("/files/{file_id}")
def admin_delete_file(
    file_id: int,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员删除任意文件。"""
    ok = GeneratedFileService.delete_file(file_id)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"success": True, "message": "文件已删除"}


# ─── 管理员格式模板管理 ──────────────────────────────────

@admin_router.get("/formats")
def admin_list_formats(
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员列出所有格式模板（含停用的）。"""
    templates = FormatTemplateService.list_all_templates()
    return {
        "success": True,
        "data": [
            {
                "id": t.id,
                "name": t.name,
                "file_type": t.file_type,
                "config_json": t.config_json,
                "description": t.description,
                "is_active": t.is_active,
                "is_system": t.is_system,
                "sort_order": t.sort_order,
                "usage_count": t.usage_count,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
            }
            for t in templates
        ],
    }


@admin_router.post("/formats")
def admin_create_format(
    data: FormatTemplateCreate,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员新增格式模板。"""
    template = FormatTemplateService.create_template(data, created_by=current_user.id)
    return {"success": True, "data": {"id": template.id}}


@admin_router.put("/formats/{template_id}")
def admin_update_format(
    template_id: int,
    data: FormatTemplateUpdate,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员更新格式模板。"""
    template = FormatTemplateService.update_template(template_id, data)
    if not template:
        raise HTTPException(status_code=404, detail="格式模板不存在")
    return {"success": True, "data": {"id": template.id}}


@admin_router.delete("/formats/{template_id}")
def admin_delete_format(
    template_id: int,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员删除格式模板。is_system 模板不可删除。"""
    ok, msg = FormatTemplateService.delete_template(template_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg or "删除失败")
    return {"success": True, "message": "格式已删除"}


@admin_router.patch("/formats/{template_id}/toggle")
def admin_toggle_format(
    template_id: int,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员启用/停用格式模板。"""
    template = FormatTemplateService.toggle_template(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="格式模板不存在")
    return {
        "success": True,
        "data": {"id": template.id, "is_active": template.is_active},
    }


@admin_router.post("/formats/suggest")
def admin_suggest_format(
    req: FormatSuggestRequest,
    current_user: User = Depends(deps.get_current_admin_user),
    session = Depends(deps.get_session),
):
    """调用 Hermes 获取格式建议。"""
    try:
        result = suggest_format(
            name=req.name,
            file_type=req.file_type,
            scenario_description=req.scenario_description,
            current_user=current_user,
            session=session,
        )
        return {"success": True, "data": {"_note": "Hermes 格式建议（原始输出，请审阅后保存）", "format_config": result}}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
