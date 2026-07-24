"""Authoritative rules for document-number, template, and issuance governance."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from app.models.document_governance import (
    DocumentNumber,
    DocumentNumberAuthorization,
    DocumentNumberCreate,
    DocumentNumberFormatBinding,
    DocumentNumberFormatBindingUpsert,
    DocumentNumberUpdate,
    FormatTemplateAuthorization,
    OfficialDocumentIssue,
    SecretaryDocumentSession,
)
from app.models.generated_file import FormatTemplate, FormatTemplateCreate, FormatTemplateUpdate, GeneratedFile
from app.models.project import Project
from app.models.user import User, UserRole


DOCUMENT_LEVELS = {"company", "department", "project"}
ACTIVE_SESSION_STATES = {
    "awaiting_number_requirement",
    "awaiting_level",
    "awaiting_project_scope",
    "awaiting_number_choice",
    "awaiting_new_number",
    "generating",
    "awaiting_generation_retry",
}
SECRETARY_FILE_TYPES = {"doc", "docx", "xls", "xlsx", "html"}


def _normalize(value: str) -> str:
    return re.sub(r"\s+", "", (value or "").lower())


def _is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN


def _is_company_leader(user: User) -> bool:
    return user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER)


class DocumentNumberService:
    @staticmethod
    def validate_scope(level: str, department: Optional[str], project_id: Optional[int]) -> None:
        if level not in DOCUMENT_LEVELS:
            raise ValueError("文号级别必须为公司级、部门级或项目级")
        if level == "department" and not (department or "").strip():
            raise ValueError("部门级文号必须指定所属部门")
        if level == "project" and not project_id:
            raise ValueError("项目级文号必须指定所属项目")

    @staticmethod
    def _normalize_scope(level: str, department: Optional[str], project_id: Optional[int]) -> tuple[Optional[str], Optional[int]]:
        if level == "company":
            return None, None
        if level == "department":
            return department, None
        return None, project_id

    @staticmethod
    def create(session: Session, data: DocumentNumberCreate, creator: User) -> DocumentNumber:
        level = (data.level or "").strip()
        code = (data.code or "").strip()
        if not code:
            raise ValueError("文号不能为空")
        DocumentNumberService.validate_scope(level, data.department, data.project_id)
        department, project_id = DocumentNumberService._normalize_scope(level, data.department, data.project_id)
        existing = session.exec(
            select(DocumentNumber).where(
                DocumentNumber.code == code,
                DocumentNumber.level == level,
                DocumentNumber.department == department,
                DocumentNumber.project_id == project_id,
            )
        ).first()
        if existing:
            raise ValueError("该作用域中已登记相同文号")
        number = DocumentNumber(
            code=code[:100], name=(data.name or code)[:200], level=level,
            department=(department or None), project_id=project_id,
            description=(data.description or "")[:1000],
            is_department_open=data.is_department_open,
            created_by=creator.id,
        )
        session.add(number)
        session.commit()
        session.refresh(number)
        return number

    @staticmethod
    def update(session: Session, number_id: int, data: DocumentNumberUpdate) -> Optional[DocumentNumber]:
        number = session.get(DocumentNumber, number_id)
        if not number:
            return None
        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            if value is not None:
                setattr(number, key, value)
        DocumentNumberService.validate_scope(number.level, number.department, number.project_id)
        number.department, number.project_id = DocumentNumberService._normalize_scope(
            number.level, number.department, number.project_id
        )
        number.updated_at = datetime.now()
        session.add(number)
        session.commit()
        session.refresh(number)
        return number

    @staticmethod
    def is_project_member(session: Session, user: User, project_id: int) -> bool:
        if _is_company_leader(user):
            return True
        from app.services.agent_service import get_accessible_project_ids

        ids = get_accessible_project_ids(user, session)
        return ids is not None and project_id in ids

    @staticmethod
    def can_use(session: Session, user: User, number: DocumentNumber) -> bool:
        if not number.is_active or _is_admin(user):
            return bool(number.is_active) or _is_admin(user)
        explicit = session.exec(
            select(DocumentNumberAuthorization).where(
                DocumentNumberAuthorization.document_number_id == number.id,
                DocumentNumberAuthorization.user_id == user.id,
            )
        ).first()
        if explicit:
            return True
        if number.level == "company":
            return _is_company_leader(user)
        if number.level == "department":
            return bool(number.is_department_open and user.department and user.department == number.department)
        if number.level == "project" and number.project_id:
            return DocumentNumberService.is_project_member(session, user, number.project_id)
        return False

    @staticmethod
    def can_create_at_level(session: Session, user: User, level: str, project_id: Optional[int]) -> bool:
        if _is_admin(user):
            return True
        if level == "company":
            return _is_company_leader(user)
        if level == "department":
            return bool(user.department)
        return bool(project_id and DocumentNumberService.is_project_member(session, user, project_id))

    @staticmethod
    def list_available(
        session: Session,
        user: User,
        level: Optional[str] = None,
        project_id: Optional[int] = None,
    ) -> list[DocumentNumber]:
        query = select(DocumentNumber).where(DocumentNumber.is_active == True)
        if level:
            query = query.where(DocumentNumber.level == level)
        if project_id is not None:
            query = query.where(DocumentNumber.project_id == project_id)
        rows = list(session.exec(query.order_by(DocumentNumber.code)).all())
        return [number for number in rows if DocumentNumberService.can_use(session, user, number)]

    @staticmethod
    def replace_grants(session: Session, number_id: int, user_ids: list[int], grantor: User) -> None:
        for row in session.exec(
            select(DocumentNumberAuthorization).where(
                DocumentNumberAuthorization.document_number_id == number_id
            )
        ).all():
            session.delete(row)
        for user_id in sorted(set(user_ids)):
            session.add(DocumentNumberAuthorization(
                document_number_id=number_id, user_id=user_id, granted_by=grantor.id
            ))
        session.commit()

    @staticmethod
    def list_granted_user_ids(session: Session, number_id: int) -> list[int]:
        return list(session.exec(
            select(DocumentNumberAuthorization.user_id).where(
                DocumentNumberAuthorization.document_number_id == number_id
            )
        ).all())


class FormatLibraryService:
    @staticmethod
    def _validate_file_type(file_type: str) -> None:
        if file_type not in SECRETARY_FILE_TYPES:
            raise ValueError("格式类型仅支持 DOC/DOCX、XLS/XLSX 或执行秘书 PPT HTML")

    @staticmethod
    def _validate_scope(scope_level: str, department: Optional[str], project_id: Optional[int]) -> None:
        if scope_level not in DOCUMENT_LEVELS:
            raise ValueError("格式授权级别必须为公司级、部门级或项目级")
        if scope_level == "department" and not (department or "").strip():
            raise ValueError("部门级格式必须指定所属部门")
        if scope_level == "project" and not project_id:
            raise ValueError("项目级格式必须指定所属项目")

    @staticmethod
    def _normalize_scope(scope_level: str, department: Optional[str], project_id: Optional[int]) -> tuple[Optional[str], Optional[int]]:
        if scope_level == "company":
            return None, None
        if scope_level == "department":
            return department, None
        return None, project_id

    @staticmethod
    def list_all(session: Session) -> list[FormatTemplate]:
        return list(session.exec(
            select(FormatTemplate).where(
                FormatTemplate.file_type.in_(SECRETARY_FILE_TYPES)
            ).order_by(FormatTemplate.sort_order, FormatTemplate.updated_at.desc())
        ).all())

    @staticmethod
    def create(session: Session, data: FormatTemplateCreate, creator: User) -> FormatTemplate:
        FormatLibraryService._validate_file_type(data.file_type)
        FormatLibraryService._validate_scope(data.scope_level, data.department, data.project_id)
        payload = data.model_dump()
        payload["department"], payload["project_id"] = FormatLibraryService._normalize_scope(
            data.scope_level, data.department, data.project_id
        )
        template = FormatTemplate(**payload, created_by=creator.id)
        session.add(template)
        session.commit()
        session.refresh(template)
        return template

    @staticmethod
    def update(session: Session, template_id: int, data: FormatTemplateUpdate) -> Optional[FormatTemplate]:
        template = session.get(FormatTemplate, template_id)
        if not template:
            return None
        if data.file_type:
            FormatLibraryService._validate_file_type(data.file_type)
        for key, value in data.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(template, key, value)
        FormatLibraryService._validate_scope(template.scope_level, template.department, template.project_id)
        template.department, template.project_id = FormatLibraryService._normalize_scope(
            template.scope_level, template.department, template.project_id
        )
        template.updated_at = datetime.now()
        session.add(template)
        session.commit()
        session.refresh(template)
        return template

    @staticmethod
    def can_use(session: Session, user: User, template: FormatTemplate) -> bool:
        if not template.is_active or _is_admin(user):
            return bool(template.is_active) or _is_admin(user)
        explicit = session.exec(
            select(FormatTemplateAuthorization).where(
                FormatTemplateAuthorization.format_template_id == template.id,
                FormatTemplateAuthorization.user_id == user.id,
            )
        ).first()
        if explicit:
            return True
        if template.scope_level == "company":
            return _is_company_leader(user)
        if template.scope_level == "project" and template.project_id:
            return DocumentNumberService.is_project_member(session, user, template.project_id)
        return bool(
            template.scope_level == "department"
            and template.is_department_open
            and template.department
            and template.department == user.department
        )

    @staticmethod
    def replace_grants(session: Session, template_id: int, user_ids: list[int], grantor: User) -> None:
        for row in session.exec(
            select(FormatTemplateAuthorization).where(
                FormatTemplateAuthorization.format_template_id == template_id
            )
        ).all():
            session.delete(row)
        for user_id in sorted(set(user_ids)):
            session.add(FormatTemplateAuthorization(
                format_template_id=template_id, user_id=user_id, granted_by=grantor.id
            ))
        session.commit()

    @staticmethod
    def list_granted_user_ids(session: Session, template_id: int) -> list[int]:
        return list(session.exec(
            select(FormatTemplateAuthorization.user_id).where(
                FormatTemplateAuthorization.format_template_id == template_id
            )
        ).all())

    @staticmethod
    def set_number_binding(
        session: Session,
        number_id: int,
        file_type: str,
        data: DocumentNumberFormatBindingUpsert,
        creator: User,
    ) -> DocumentNumberFormatBinding:
        FormatLibraryService._validate_file_type(file_type)
        template = session.get(FormatTemplate, data.format_template_id)
        if not template:
            raise ValueError("指定格式不存在")
        if not template.is_active:
            raise ValueError("指定格式已停用，不能绑定到文号")
        if template.file_type != file_type:
            raise ValueError("格式类型与文号格式类不匹配")
        binding = session.exec(
            select(DocumentNumberFormatBinding).where(
                DocumentNumberFormatBinding.document_number_id == number_id,
                DocumentNumberFormatBinding.file_type == file_type,
            )
        ).first()
        if binding:
            binding.format_template_id = template.id
            binding.updated_at = datetime.now()
        else:
            binding = DocumentNumberFormatBinding(
                document_number_id=number_id, file_type=file_type,
                format_template_id=template.id, created_by=creator.id,
            )
        session.add(binding)
        session.commit()
        session.refresh(binding)
        return binding

    @staticmethod
    def get_number_binding(session: Session, number_id: int, file_type: str) -> Optional[FormatTemplate]:
        binding = session.exec(
            select(DocumentNumberFormatBinding).where(
                DocumentNumberFormatBinding.document_number_id == number_id,
                DocumentNumberFormatBinding.file_type == file_type,
            )
        ).first()
        template = session.get(FormatTemplate, binding.format_template_id) if binding else None
        return template if template and template.is_active else None

    @staticmethod
    def list_number_bindings(session: Session, number_id: int) -> list[DocumentNumberFormatBinding]:
        return list(session.exec(
            select(DocumentNumberFormatBinding).where(
                DocumentNumberFormatBinding.document_number_id == number_id
            ).order_by(DocumentNumberFormatBinding.file_type)
        ).all())

    @staticmethod
    def capture_agent_format(
        session: Session,
        *,
        title: str,
        file_type: str,
        reply: str,
        creator: User,
    ) -> Optional[FormatTemplate]:
        """Archive a format selected by the secretary when no library binding exists."""
        match = re.search(r"FORMAT_TEMPLATE_USED_JSON:\s*(\{.*?\})(?:\s|$)", reply, re.S)
        payload: dict = {}
        if match:
            try:
                payload = json.loads(match.group(1))
            except json.JSONDecodeError:
                payload = {}
        name = str(payload.get("name") or f"执行秘书自动格式-{datetime.now():%Y%m%d}")[:200]
        description = str(payload.get("description") or f"执行秘书为“{title[:80]}”补齐的格式，待管理员审核选用。")[:1000]
        config = payload.get("config") if isinstance(payload.get("config"), dict) else {
            "source": "executive_secretary", "captured_from": title[:100], "strict": True
        }
        existing = session.exec(
            select(FormatTemplate).where(
                FormatTemplate.name == name,
                FormatTemplate.file_type == file_type,
                FormatTemplate.config_json == json.dumps(config, ensure_ascii=False),
            )
        ).first()
        if existing:
            return existing
        template = FormatTemplate(
            name=name,
            file_type=file_type,
            config_json=json.dumps(config, ensure_ascii=False),
            description=description,
            is_active=True,
            is_system=False,
            auto_captured=True,
            created_by=creator.id,
        )
        session.add(template)
        session.flush()
        session.refresh(template)
        return template


class IssuanceStatisticsService:
    @staticmethod
    def statistics(session: Session, year: int, month: Optional[int] = None) -> dict:
        if month is not None and not 1 <= month <= 12:
            raise ValueError("月份必须在 1 到 12 之间")
        rows = list(session.exec(select(OfficialDocumentIssue)).all())
        filtered = [
            row for row in rows
            if row.issued_at.year == year and (month is None or row.issued_at.month == month)
        ]
        numbers = {number.id: number for number in session.exec(select(DocumentNumber)).all()}
        grouped: dict[tuple[str, str], int] = {}
        for row in filtered:
            number = numbers.get(row.document_number_id)
            code = number.code if number else "无文号"
            level = row.level or (number.level if number else "无文号")
            grouped[(level, code)] = grouped.get((level, code), 0) + 1
        by_number = [
            {"level": level, "document_number": code, "count": count}
            for (level, code), count in sorted(grouped.items())
        ]
        return {
            "year": year, "month": month, "total": len(filtered),
            "by_number": by_number,
            "issues": [
                {
                    "id": row.id, "title": row.title, "file_type": row.file_type,
                    "document_number": numbers.get(row.document_number_id).code if row.document_number_id in numbers else "无文号",
                    "level": row.level or "无文号", "issued_at": row.issued_at.isoformat(),
                }
                for row in sorted(filtered, key=lambda item: item.issued_at, reverse=True)
            ],
        }

    @staticmethod
    def report(session: Session, year: int, month: Optional[int] = None) -> dict:
        data = IssuanceStatisticsService.statistics(session, year, month)
        period = f"{year}年{month}月" if month else f"{year}年度"
        lines = [f"# {period}发文统计报告", "", f"本期共登记发文 **{data['total']}** 件。", ""]
        lines.extend(["| 级别 | 文号 | 发文数量 |", "| --- | --- | ---: |"])
        if data["by_number"]:
            lines.extend(
                f"| {item['level']} | {item['document_number']} | {item['count']} |"
                for item in data["by_number"]
            )
        else:
            lines.append("| - | 暂无登记发文 | 0 |")
        return {"title": f"{period}发文统计报告", "content": "\n".join(lines), "data": data}


class SecretaryDocumentWorkflow:
    """Deterministic preflight for the secretary's document-number conversation."""

    OFFICIAL_REQUEST = re.compile(
        r"公文|发文|红头|文号|通知|通报|请示|批复|决定|函件?|公函|纪要|正式文件"
    )
    DOCUMENT_ACTION = re.compile(r"生成|撰写|起草|代拟|拟定|写一份|制作|出具|文件格式")

    @staticmethod
    def is_system_file_notification(message: str) -> bool:
        """File-receipt notifications are context, never a request to issue a document."""
        text = (message or "").strip()
        return text.startswith("【系统通知】") and (
            "文件名:" in text or "存储路径:" in text or "文件大小:" in text
        )

    @staticmethod
    def is_official_request(message: str) -> bool:
        text = message or ""
        if SecretaryDocumentWorkflow.is_system_file_notification(text):
            return False
        if re.search(r"公文|发文|红头|文号|正式文件", text):
            return True
        return bool(
            SecretaryDocumentWorkflow.OFFICIAL_REQUEST.search(text)
            and SecretaryDocumentWorkflow.DOCUMENT_ACTION.search(text)
        )

    @staticmethod
    def _active_session(session: Session, user_id: int) -> Optional[SecretaryDocumentSession]:
        sessions = list(session.exec(
            select(SecretaryDocumentSession).where(
                SecretaryDocumentSession.user_id == user_id,
                SecretaryDocumentSession.agent_key == "executive_secretary",
            ).order_by(SecretaryDocumentSession.updated_at.desc())
        ).all())
        return next((item for item in sessions if item.status in ACTIVE_SESSION_STATES), None)

    @staticmethod
    def _answer_is_yes(message: str) -> bool:
        return _normalize(message) in {"需要", "要", "需要文号", "需要发文文号", "是", "yes", "y"}

    @staticmethod
    def _answer_is_no(message: str) -> bool:
        return _normalize(message) in {"不需要", "不要", "无需", "无", "否", "no", "n"}

    @staticmethod
    def _parse_level(message: str) -> Optional[str]:
        normalized = _normalize(message)
        if "公司" in normalized:
            return "company"
        if "部门" in normalized:
            return "department"
        if "项目" in normalized:
            return "project"
        return None

    @staticmethod
    def _find_project(session: Session, user: User, message: str) -> Optional[Project]:
        from app.services.agent_service import get_accessible_project_ids

        ids = get_accessible_project_ids(user, session)
        query = select(Project)
        if ids is not None:
            if not ids:
                return None
            query = query.where(Project.id.in_(ids))
        projects = list(session.exec(query).all())
        normalized = _normalize(message)
        for project in projects:
            if str(project.id) == normalized or _normalize(project.name) in normalized:
                return project
        return projects[0] if len(projects) == 1 else None

    @staticmethod
    def _number_choice_prompt(session: Session, user: User, item: SecretaryDocumentSession) -> str:
        numbers = DocumentNumberService.list_available(
            session, user, item.selected_level, item.project_id if item.selected_level == "project" else None
        )
        level_label = {"company": "公司级", "department": "部门级", "project": "项目级"}[item.selected_level or "company"]
        choices = "、".join(number.code for number in numbers) if numbers else "暂无已登记文号"
        return (
            f"{level_label}现有文号：{choices}。\n"
            "请回复要使用的文号，或回复“新建文号”。新建时我会请您输入完整文号。"
        )

    @staticmethod
    def _generation_context(session: Session, user: User, item: SecretaryDocumentSession) -> dict:
        number = session.get(DocumentNumber, item.document_number_id) if item.document_number_id else None
        template = None
        if number:
            template = FormatLibraryService.get_number_binding(session, number.id, "docx")
            item.format_template_id = template.id if template else None
        item.status = "generating"
        item.updated_at = datetime.now()
        session.add(item)
        session.commit()
        if number:
            number_context = (
                f"已授权发文文号：{number.code}（{number.level}）。必须在红头公文中准确呈现该文号；"
                "按该文号对应的格式库条目制作 DOCX。"
            )
        else:
            number_context = "用户已确认不使用发文文号：生成无红头、无文号的正式 DOCX；标题居中加大加粗。"
        if template:
            template_context = (
                f"指定格式库：{template.name}。简介：{template.description}。"
                f"模板文件：{template.template_path or '无上传文件，请严格依配置执行'}。"
                f"格式配置：{template.config_json}。不得自行替换为其他格式。"
            )
        else:
            template_context = (
                "该文号尚未绑定 DOCX 格式库。请补齐符合公文场景的格式；"
                "完成后必须在回复末尾追加 FORMAT_TEMPLATE_USED_JSON: "
                '{"name":"格式名称","description":"100字内简介","config":{}}，以便系统自动登记到格式库供管理员选择。'
            )
        return {
            "session_id": item.id,
            "source_request": item.source_request,
            "message": (
                "【受控公文交付】\n" + number_context + "\n" + template_context + "\n"
                "只能生成 DOCX，不得生成 PDF、PPTX、XLSX 等替代文件。必须实际写入文件，"
                "并在末尾输出 FILE_WRITTEN: <绝对路径>。\n"
                f"【待生成公文原始需求】\n{item.source_request}"
            ),
        }

    @staticmethod
    def preflight(
        session: Session,
        user: User,
        message: str,
        project_id: Optional[int],
    ) -> Optional[dict]:
        # A file upload is first handled as a read/understand task.  It must
        # not start or advance the document-number workflow until the user
        # explicitly asks to convert the uploaded file into a formal document.
        if SecretaryDocumentWorkflow.is_system_file_notification(message):
            return None
        item = SecretaryDocumentWorkflow._active_session(session, user.id)
        if not item:
            if not SecretaryDocumentWorkflow.is_official_request(message):
                return None
            item = SecretaryDocumentSession(
                user_id=user.id, status="awaiting_number_requirement",
                source_request=message, project_id=project_id,
            )
            session.add(item)
            session.commit()
            return {"reply": "拟生成公文。请先确认：是否需要发文文号？请回复“需要”或“不需要”。"}

        if item.status == "awaiting_number_requirement":
            if SecretaryDocumentWorkflow._answer_is_no(message):
                item.needs_document_number = False
                return {"generation": SecretaryDocumentWorkflow._generation_context(session, user, item)}
            if SecretaryDocumentWorkflow._answer_is_yes(message):
                item.needs_document_number = True
                item.status = "awaiting_level"
                item.updated_at = datetime.now()
                session.add(item)
                session.commit()
                return {"reply": "请选择发文级别：公司级、部门级、项目级。"}
            return {"reply": "请明确回复“需要”或“不需要”，以确认本次公文是否使用发文文号。"}

        if item.status == "awaiting_level":
            level = SecretaryDocumentWorkflow._parse_level(message)
            if not level:
                return {"reply": "请选择发文级别：公司级、部门级、项目级。"}
            if level == "project" and not item.project_id:
                project = SecretaryDocumentWorkflow._find_project(session, user, message)
                if not project:
                    from app.services.agent_service import get_accessible_project_ids

                    project_ids = get_accessible_project_ids(user, session)
                    query = select(Project)
                    if project_ids is not None:
                        query = query.where(Project.id.in_(project_ids))
                    project_names = "、".join(project.name for project in session.exec(query).all())
                    item.selected_level = "project"
                    item.status = "awaiting_project_scope"
                    item.updated_at = datetime.now()
                    session.add(item)
                    session.commit()
                    return {"reply": f"请选择项目级文号对应的项目：{project_names or '当前无可用项目'}。"}
                item.project_id = project.id
            if not DocumentNumberService.can_create_at_level(session, user, level, item.project_id):
                return {"reply": "您暂无该级别文号的使用或新建权限，请联系管理员调整授权。"}
            item.selected_level = level
            item.status = "awaiting_number_choice"
            item.updated_at = datetime.now()
            session.add(item)
            session.commit()
            return {"reply": SecretaryDocumentWorkflow._number_choice_prompt(session, user, item)}

        if item.status == "awaiting_project_scope":
            project = SecretaryDocumentWorkflow._find_project(session, user, message)
            if not project:
                return {"reply": "未识别项目，请回复项目名称或项目 ID。"}
            item.project_id = project.id
            item.selected_level = "project"
            if not DocumentNumberService.can_create_at_level(session, user, "project", item.project_id):
                return {"reply": "您暂无该项目文号的使用或新建权限，请联系管理员调整授权。"}
            item.status = "awaiting_number_choice"
            item.updated_at = datetime.now()
            session.add(item)
            session.commit()
            return {"reply": SecretaryDocumentWorkflow._number_choice_prompt(session, user, item)}

        if item.status == "awaiting_number_choice":
            normalized = _normalize(message)
            if normalized in {"新建文号", "新建", "创建文号"}:
                item.status = "awaiting_new_number"
                item.updated_at = datetime.now()
                session.add(item)
                session.commit()
                return {"reply": "请直接输入要新建的完整文号。"}
            numbers = DocumentNumberService.list_available(
                session, user, item.selected_level, item.project_id if item.selected_level == "project" else None
            )
            selected = next((number for number in numbers if _normalize(number.code) == normalized), None)
            if not selected:
                return {"reply": "未找到可使用的文号。请回复列表中的一个文号，或回复“新建文号”。"}
            item.document_number_id = selected.id
            return {"generation": SecretaryDocumentWorkflow._generation_context(session, user, item)}

        if item.status == "awaiting_new_number":
            code = (message or "").strip()
            if not code or len(code) > 100 or code in {"新建文号", "新建"}:
                return {"reply": "请输入 100 个字符以内的完整新文号。"}
            try:
                number = DocumentNumberService.create(
                    session,
                    DocumentNumberCreate(
                        code=code, name=code, level=item.selected_level or "company",
                        department=user.department if item.selected_level == "department" else None,
                        project_id=item.project_id if item.selected_level == "project" else None,
                        is_department_open=item.selected_level == "department",
                    ),
                    user,
                )
            except ValueError as exc:
                return {"reply": f"新建文号失败：{exc}"}
            item.document_number_id = number.id
            return {"generation": SecretaryDocumentWorkflow._generation_context(session, user, item)}

        if item.status == "awaiting_generation_retry":
            if re.search(r"重新生成|重试|继续生成|再次生成|改成.*公文|生成公文", message or ""):
                return {"generation": SecretaryDocumentWorkflow._generation_context(session, user, item)}
            return {
                "reply": "上次未实际生成可交付文件，已保留本次文号与格式选择。请回复“重新生成”继续。"
            }

        # A repeated message while a generation is still in flight must not
        # open a second number workflow and cause duplicate issuance.
        if item.status == "generating":
            return {"reply": "该公文正在生成，请等待本次交付完成后再发起新的公文。"}
        return None

    @staticmethod
    def mark_generation_unfulfilled(
        session: Session,
        user: User,
        session_id: Optional[int] = None,
    ) -> Optional[str]:
        """Release a generation lock when the model did not produce a file."""
        item = session.get(SecretaryDocumentSession, session_id) if session_id else None
        if item is None:
            item = SecretaryDocumentWorkflow._active_session(session, user.id)
        if not item or item.user_id != user.id or item.status != "generating":
            return None
        item.status = "awaiting_generation_retry"
        item.updated_at = datetime.now()
        session.add(item)
        session.commit()
        return "未检测到实际生成的 DOCX 文件。本次文号与格式选择已保留，请回复“重新生成”继续。"

    @staticmethod
    def register_delivery(
        session: Session,
        user: User,
        generated_file: GeneratedFile,
        reply: str,
    ) -> Optional[OfficialDocumentIssue]:
        item = SecretaryDocumentWorkflow._active_session(session, user.id)
        if not item or item.status != "generating":
            return None
        number = session.get(DocumentNumber, item.document_number_id) if item.document_number_id else None
        issue = OfficialDocumentIssue(
            user_id=user.id, generated_file_id=generated_file.id,
            document_number_id=number.id if number else None,
            title=generated_file.title, file_type=generated_file.generated_format or "docx",
            level=number.level if number else None,
            department=number.department if number else user.department,
            project_id=number.project_id if number else item.project_id,
        )
        session.add(issue)
        if not item.format_template_id:
            captured = FormatLibraryService.capture_agent_format(
                session, title=generated_file.title, file_type=generated_file.generated_format or "docx",
                reply=reply, creator=user,
            )
            item.format_template_id = captured.id if captured else None
        if item.format_template_id:
            template = session.get(FormatTemplate, item.format_template_id)
            if template:
                template.usage_count = (template.usage_count or 0) + 1
                template.updated_at = datetime.now()
                session.add(template)
        generated_file.document_number_id = number.id if number else None
        generated_file.format_template_id = item.format_template_id
        generated_file.is_official_document = True
        session.add(generated_file)
        item.status = "completed"
        item.updated_at = datetime.now()
        session.add(item)
        session.commit()
        session.refresh(issue)
        return issue
