"""
已生成文件的业务逻辑层。
提供文件 CRUD、auto_save 钩子、格式模板管理、文件生成与下载。
"""

from __future__ import annotations

import json
import logging
import os
import re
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
from app.models.user import User
from app.services.file_agent import generate_file

logger = logging.getLogger(__name__)

# ─── 口语化表达清洗与文件判定 ───────────────────────────────

# 口语化开头模式：LLM 在生成文件前常会加一段说明
_PREAMBLE_PATTERNS: list[re.Pattern] = [
    re.compile(r"^好的[，。！,!.].*?\n", re.IGNORECASE),
    re.compile(r"^好的\s*\n", re.IGNORECASE),
    re.compile(r"^根据(?:您|你)的?(?:需求|要求|描述|提问|问题).*?(?:已经|已|立刻|马上|现在).*?(?:生成|完成|创建|准备|编写|撰写).*?[：:]\s*\n", re.IGNORECASE),
    re.compile(r"^我.*?为你.*?(?:生成|创建|准备|编写|撰写|整理|输出|制作).*?[：:]\s*\n", re.IGNORECASE),
    re.compile(r"^以下(?:是|为).*?(?:文件|内容|报告|表格|文档).*?[：:]\s*\n", re.IGNORECASE),
    re.compile(r"^请查收.*?(?:文件|内容|报告).*?[：:。]\s*\n", re.IGNORECASE),
    re.compile(r"^收到.*?(?:马上|立刻).*?(?:处理|生成).*?\n", re.IGNORECASE),
    re.compile(r"^(?:好的|没问题|可以|当然|OK)[!！,，。.]*\s*$", re.IGNORECASE),
    re.compile(r"^为您.*?(?:生成|准备|输出).*?\n", re.IGNORECASE),
]

# 口语化结尾模式：LLM 在生成文件后常会加一段客套话
_POSTAMBLE_PATTERNS: list[re.Pattern] = [
    re.compile(r"\n以上(?:是|为|即).*?(?:内容|文件|报告|表格|文档|WBS|分解).*?[。！!]", re.IGNORECASE),
    re.compile(r"\n希望.*?(?:帮助|有用|满意|对您).*?[。！!]", re.IGNORECASE),
    re.compile(r"\n如有.*?(?:问题|疑问|需要|不清楚|不明白).*?[。！!]", re.IGNORECASE),
    re.compile(r"\n如果.*?(?:需要|想要|觉得|认为).*?[。！!]", re.IGNORECASE),
    re.compile(r"\n请.*?(?:告知|提出|联系|随时|查看|审阅|指正).*?[。！!]", re.IGNORECASE),
    re.compile(r"\n(?:祝|祝愿|祝您).*?[。！!]?", re.IGNORECASE),
    re.compile(r"\n(?:此致|敬礼|顺颂|商祺).*", re.IGNORECASE),
]

# 明确的"文件"标志：当 LLM 明确标注这是完整文件时，视为可信信号
_FILE_INDICATOR_PATTERNS: list[re.Pattern] = [
    re.compile(r"以下是完整(?:的)?(?:文件|内容|报告|表格|文档|WBS|分解)", re.IGNORECASE),
    re.compile(r"完整(?:文件|内容|报告)(?:如下|：|:)", re.IGNORECASE),
    re.compile(r"(?:文件|报告|文档)(?:内容)?如下[：:]", re.IGNORECASE),
    re.compile(r"生成(?:的|了)(?:完整)?(?:文件|内容|报告|文档)", re.IGNORECASE),
]

# 仅限通用模块（chat/agent）：判断是否可视为"文件"的结构信号
_FILE_STRUCTURAL_MIN_HEADINGS = 3
_FILE_STRUCTURAL_MIN_LENGTH = 500
_FILE_STRUCTURAL_MIN_TABLE_PIPES = 10
_FILE_STRUCTURAL_MIN_TABLE_LENGTH = 300

# 功能性模块：这些模块的输出本身就是结构化内容，始终允许保存
_FUNCTIONAL_MODULES = frozenset({
    "project", "evaluation", "risk", "knowledge",
    "editor", "training", "contract", "contracts", "cost",
    "wbs", "file_check", "supplier",
    "hermes", "hermes_file",
})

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

    # ─── 文件判定与清洗 ─────────────────────────────────────

    @staticmethod
    def _has_file_indicators(content_text: str) -> bool:
        """检查文本中是否包含明确的"文件"信号。"""
        for pattern in _FILE_INDICATOR_PATTERNS:
            if pattern.search(content_text):
                return True
        return False

    @staticmethod
    def _has_structural_indicators(content_text: str) -> bool:
        """检查文本是否具有结构化文件特征（标题、表格、代码块等）。"""
        # 多个 markdown 标题 + 足够长 → 类似文档
        heading_count = len(re.findall(r"^#{1,4}\s", content_text, re.MULTILINE))
        if heading_count >= _FILE_STRUCTURAL_MIN_HEADINGS and len(content_text) >= _FILE_STRUCTURAL_MIN_LENGTH:
            return True

        # 含有表格（多个管道符）
        if content_text.count("|") >= _FILE_STRUCTURAL_MIN_TABLE_PIPES and len(content_text) >= _FILE_STRUCTURAL_MIN_TABLE_LENGTH:
            return True

        # 含有代码块且长度可观
        if "```" in content_text and len(content_text) >= _FILE_STRUCTURAL_MIN_LENGTH:
            return True

        return False

    @staticmethod
    def _is_file_worthy(content_text: str, source_module: str) -> bool:
        """
        判断一段 AI 生成内容是否值得保存为"文件"。

        规则:
        - 功能性模块（project, evaluation, risk, ...）：始终视为文件内容，允许保存
        - 通用模块（chat, agent）：必须通过文件信号检测才允许保存
        """
        if source_module in _FUNCTIONAL_MODULES:
            return True

        # 通用模块：必须有明确的文件信号
        if GeneratedFileService._has_file_indicators(content_text):
            return True
        if GeneratedFileService._has_structural_indicators(content_text):
            return True

        return False

    @staticmethod
    def _clean_content(content_text: str) -> str:
        """
        清洗 LLM 输出中的口语化开头和结尾，只保留核心文件内容。

        处理策略:
        1. 去除开头的口语化说明行（"好的，我已经生成了..."）
        2. 去除结尾的客套话（"以上是...，如有问题请告知"）
        3. 如果整个内容被 ```markdown / ``` 包裹，去除外层包裹
        """
        cleaned = content_text.strip()

        # 1. 去除 markdown 代码块包裹（只包裹整个内容的）
        if cleaned.startswith("```") and cleaned.endswith("```"):
            inner = cleaned[3:-3].strip()
            # 去除语言标识行（如 ```markdown）
            if "\n" in inner:
                first_line, rest = inner.split("\n", 1)
                if first_line.strip().isalpha():
                    cleaned = rest.strip()
                else:
                    cleaned = inner
            else:
                cleaned = inner

        # 2. 逐行去除口语化开头
        for _ in range(6):  # 最多去除 6 行开头废话
            matched = False
            for pattern in _PREAMBLE_PATTERNS:
                m = pattern.match(cleaned)
                if m:
                    cleaned = cleaned[m.end():].strip()
                    matched = True
                    break
            if not matched:
                break

        # 3. 去除口语化结尾（仅在末尾 20% 范围内匹配，避免误删正文）
        for _ in range(6):  # 最多去除 6 行结尾废话
            matched = False
            for pattern in _POSTAMBLE_PATTERNS:
                # 收集所有匹配，只取最后一个且位于末尾区域
                all_matches = list(pattern.finditer(cleaned))
                if not all_matches:
                    continue
                # 只保留在最后 25% 位置内的匹配
                tail_start = int(len(cleaned) * 0.75)
                tail_matches = [m for m in all_matches if m.start() >= tail_start]
                if not tail_matches:
                    continue
                # 取最后一个匹配
                last_match = tail_matches[-1]
                cleaned = cleaned[:last_match.start()].rstrip()
                matched = True
                break
            if not matched:
                break

        return cleaned.strip()

    # ─── 自动保存 ───────────────────────────────────────────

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

        保存前会:
        1. 过滤错误信息和过短内容
        2. 判断内容是否达到"文件"标准（通用模块需通过文件信号检测）
        3. 清洗口语化开头和结尾
        """
        if not content_text or len(content_text.strip()) < 10:
            return None

        error_markers = ["Error:", "Exception:", "Traceback", "failed to", "超时", "调用失败"]
        stripped = content_text.strip()
        if any(stripped.startswith(m) for m in error_markers):
            return None

        # 通用模块的文件价值判定
        if not GeneratedFileService._is_file_worthy(stripped, source_module):
            logger.info(
                "auto_save skipped: content does not meet file threshold "
                "(source_module=%s, len=%d)",
                source_module, len(stripped),
            )
            return None

        # 清洗口语化内容
        cleaned = GeneratedFileService._clean_content(stripped)
        if len(cleaned) < 10:
            return None

        try:
            with Session(engine) as session:
                gf = GeneratedFile(
                    user_id=user_id,
                    title=title[:200],
                    content_text=cleaned,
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
        current_user: Optional[User] = None,
        session: Optional[Session] = None,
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
            current_user=current_user,
            session=session,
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
