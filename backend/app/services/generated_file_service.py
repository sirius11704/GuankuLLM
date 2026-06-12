"""
已生成文件的业务逻辑层。
提供文件 CRUD、auto_save 钩子、格式模板管理、文件生成与下载。
"""

import json
import logging
import os
from datetime import datetime
from typing import List, Optional

from sqlmodel import Session, select, func

from app.database import engine
from app.models.generated_file import (
    GeneratedFile,
    FormatTemplate,
    FormatTemplateCreate,
    FormatTemplateUpdate,
)
from app.services.file_agent import generate_file

logger = logging.getLogger(__name__)

DEFAULT_DOCX_CONFIG_OFFICIAL = {
    "name": "公文格式",
    "file_type": "docx",
    "page_setup": {
        "margin_top": "3.7cm",
        "margin_bottom": "3.5cm",
        "margin_left": "2.8cm",
        "margin_right": "2.6cm",
        "paper_size": "A4",
    },
    "styles": [
        {
            "element": "标题",
            "font_name": "方正小标宋简体",
            "font_size": "二号（22pt）",
            "bold": False,
            "alignment": "center",
            "line_spacing": "36pt（固定值）",
        },
        {
            "element": "一级标题",
            "font_name": "黑体",
            "font_size": "三号（16pt）",
            "bold": True,
            "alignment": "left",
            "line_spacing": "28pt（固定值）",
            "outline_level": 1,
        },
        {
            "element": "二级标题",
            "font_name": "楷体_GB2312",
            "font_size": "三号（16pt）",
            "bold": True,
            "alignment": "left",
            "line_spacing": "28pt（固定值）",
            "outline_level": 2,
        },
        {
            "element": "正文",
            "font_name": "仿宋_GB2312",
            "font_size": "四号（14pt）",
            "bold": False,
            "alignment": "justify",
            "line_spacing": "28pt（固定值）",
            "first_line_indent": "2字符",
        },
    ],
    "numbering": {
        "level1": "一、二、三、...",
        "level2": "（一）（二）（三）...",
        "level3": "1. 2. 3. ...",
        "level4": "（1）（2）（3）...",
    },
}

DEFAULT_DOCX_CONFIG_REPORT = {
    "name": "通用报告格式",
    "file_type": "docx",
    "page_setup": {
        "margin_top": "2.54cm",
        "margin_bottom": "2.54cm",
        "margin_left": "3.17cm",
        "margin_right": "3.17cm",
        "paper_size": "A4",
    },
    "styles": [
        {
            "element": "标题",
            "font_name": "黑体",
            "font_size": "二号（22pt）",
            "bold": True,
            "alignment": "center",
            "line_spacing": "1.5倍行距",
        },
        {
            "element": "一级标题",
            "font_name": "黑体",
            "font_size": "三号（16pt）",
            "bold": True,
            "alignment": "left",
            "line_spacing": "1.5倍行距",
            "outline_level": 1,
        },
        {
            "element": "正文",
            "font_name": "宋体",
            "font_size": "小四（12pt）",
            "bold": False,
            "alignment": "justify",
            "line_spacing": "1.5倍行距",
            "first_line_indent": "2字符",
        },
    ],
    "numbering": {
        "level1": "一、二、三、...",
        "level2": "（一）（二）（三）...",
        "level3": "1. 2. 3. ...",
    },
}


def _seed_default_formats(session: Session) -> None:
    """确保系统预置格式存在。"""
    defaults = [
        ("公文格式", "docx", json.dumps(DEFAULT_DOCX_CONFIG_OFFICIAL, ensure_ascii=False),
         "标准公文排版格式：标题方正小标宋简体二号，正文仿宋GB2312四号，行距28磅"),
        ("通用报告格式", "docx", json.dumps(DEFAULT_DOCX_CONFIG_REPORT, ensure_ascii=False),
         "标准A4报告排版格式：标题黑体，正文宋体小四，1.5倍行距"),
    ]

    for name, file_type, config_json, description in defaults:
        existing = session.exec(
            select(FormatTemplate).where(
                FormatTemplate.name == name,
                FormatTemplate.is_system == True,
            )
        ).first()
        if not existing:
            template = FormatTemplate(
                name=name,
                file_type=file_type,
                config_json=config_json,
                description=description,
                is_active=True,
                is_system=True,
                sort_order=0,
            )
            session.add(template)
    session.commit()


class GeneratedFileService:
    """已生成文件业务服务。"""

    @staticmethod
    def auto_save(
        user_id: int,
        title: str,
        content_text: str,
        source_module: str = "",
        source_id: Optional[int] = None,
    ) -> Optional[GeneratedFile]:
        """
        AI 生成内容自动保存。
        如果内容为空或仅包含错误信息，不保存。
        """
        if not content_text or len(content_text.strip()) < 10:
            return None

        error_markers = ["Error:", "Exception:", "Traceback", "failed to", "超时", "调用失败"]
        stripped = content_text.strip()
        if any(stripped.startswith(m) for m in error_markers):
            return None

        try:
            with Session(engine) as session:
                gf = GeneratedFile(
                    user_id=user_id,
                    title=title[:200],
                    content_text=content_text,
                    source_module=source_module,
                    source_id=source_id,
                )
                session.add(gf)
                session.commit()
                session.refresh(gf)
                return gf
        except Exception as e:
            logger.error(f"auto_save failed: {e}")
            return None

    @staticmethod
    def list_user_files(
        user_id: int,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple:
        """列出指定用户的文件（分页）。返回 (files_list, total_count)。"""
        with Session(engine) as session:
            query = select(GeneratedFile).where(GeneratedFile.user_id == user_id)
            total = session.exec(select(func.count()).select_from(query.subquery())).one()
            files = session.exec(
                query.order_by(GeneratedFile.created_at.desc()).offset(offset).limit(limit)
            ).all()
            return list(files), total

    @staticmethod
    def get_file(file_id: int, user_id: Optional[int] = None) -> Optional[GeneratedFile]:
        """获取单个文件详情。如提供 user_id，仅返回该用户的文件。"""
        with Session(engine) as session:
            query = select(GeneratedFile).where(GeneratedFile.id == file_id)
            if user_id is not None:
                query = query.where(GeneratedFile.user_id == user_id)
            return session.exec(query).first()

    @staticmethod
    def delete_file(file_id: int, user_id: Optional[int] = None) -> bool:
        """删除文件。如提供 user_id，仅删除该用户的文件。"""
        with Session(engine) as session:
            query = select(GeneratedFile).where(GeneratedFile.id == file_id)
            if user_id is not None:
                query = query.where(GeneratedFile.user_id == user_id)
            gf = session.exec(query).first()
            if not gf:
                return False
            session.delete(gf)
            session.commit()
            return True

    @staticmethod
    def list_all_files(
        user_id_filter: Optional[int] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple:
        """管理员查看所有用户的文件。返回 (files_list, total_count)。"""
        with Session(engine) as session:
            query = select(GeneratedFile)
            if user_id_filter is not None:
                query = query.where(GeneratedFile.user_id == user_id_filter)
            total = session.exec(select(func.count()).select_from(query.subquery())).one()
            files = session.exec(
                query.order_by(GeneratedFile.created_at.desc()).offset(offset).limit(limit)
            ).all()
            return list(files), total

    @staticmethod
    def generate_and_save(
        file_id: int,
        user_id: int,
        file_type: str,
        format_template_id: Optional[int] = None,
    ) -> str:
        """
        为已保存的文本内容生成格式化文件。
        返回生成文件的绝对路径。
        """
        gf = GeneratedFileService.get_file(file_id, user_id=user_id)
        if not gf:
            raise ValueError(f"File not found: {file_id}")

        format_config = {}
        if file_type in ("docx", "ppt") and format_template_id:
            with Session(engine) as session:
                template = session.get(FormatTemplate, format_template_id)
                if template and template.is_active:
                    format_config = json.loads(template.config_json)
                    template.usage_count = (template.usage_count or 0) + 1
                    session.add(template)
                    session.commit()

        if not format_config and file_type == "docx":
            format_config = DEFAULT_DOCX_CONFIG_OFFICIAL

        safe_title = "".join(c for c in gf.title if c.isalnum() or c in "._- ()（）")[:50]
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output_filename = f"{timestamp}-{safe_title}"

        output_path = generate_file(
            content_text=gf.content_text,
            file_type=file_type,
            format_config=format_config,
            output_filename=output_filename,
            user_id=user_id,
        )

        with Session(engine) as session:
            db_file = session.get(GeneratedFile, file_id)
            if db_file:
                db_file.generated_path = output_path
                db_file.generated_format = file_type
                session.add(db_file)
                session.commit()

        return output_path


class FormatTemplateService:
    """格式模板管理服务。"""

    @staticmethod
    def list_templates(
        file_type: Optional[str] = None,
        active_only: bool = True,
    ) -> List[FormatTemplate]:
        """列出格式模板。active_only=True 时仅返回启用的。"""
        with Session(engine) as session:
            _seed_default_formats(session)
            query = select(FormatTemplate)
            if file_type:
                query = query.where(FormatTemplate.file_type == file_type)
            if active_only:
                query = query.where(FormatTemplate.is_active == True)
            return list(session.exec(
                query.order_by(FormatTemplate.sort_order, FormatTemplate.usage_count.desc())
            ).all())

    @staticmethod
    def list_all_templates() -> List[FormatTemplate]:
        """管理员列出全部格式模板（含停用的）。"""
        return FormatTemplateService.list_templates(active_only=False)

    @staticmethod
    def create_template(data: FormatTemplateCreate, created_by: int) -> FormatTemplate:
        """新增格式模板。"""
        with Session(engine) as session:
            template = FormatTemplate(
                name=data.name,
                file_type=data.file_type,
                config_json=data.config_json,
                description=data.description,
                sort_order=data.sort_order,
                created_by=created_by,
            )
            session.add(template)
            session.commit()
            session.refresh(template)
            return template

    @staticmethod
    def update_template(template_id: int, data: FormatTemplateUpdate) -> Optional[FormatTemplate]:
        """更新格式模板。"""
        with Session(engine) as session:
            template = session.get(FormatTemplate, template_id)
            if not template:
                return None
            update_data = data.model_dump(exclude_unset=True)
            for key, value in update_data.items():
                if value is not None:
                    setattr(template, key, value)
            template.updated_at = datetime.now()
            session.add(template)
            session.commit()
            session.refresh(template)
            return template

    @staticmethod
    def delete_template(template_id: int) -> tuple:
        """删除格式模板。is_system 模板不可删除。返回 (success: bool, error_message: str)。"""
        with Session(engine) as session:
            template = session.get(FormatTemplate, template_id)
            if not template:
                return False, "格式模板不存在"
            if template.is_system:
                return False, "系统预置格式不可删除"
            session.delete(template)
            session.commit()
            return True, ""

    @staticmethod
    def toggle_template(template_id: int) -> Optional[FormatTemplate]:
        """切换启用/停用状态。"""
        with Session(engine) as session:
            template = session.get(FormatTemplate, template_id)
            if not template:
                return None
            template.is_active = not template.is_active
            template.updated_at = datetime.now()
            session.add(template)
            session.commit()
            session.refresh(template)
            return template
