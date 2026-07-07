# 已生成文件模块 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建"已生成文件"模块，支持 AI 生成内容自动保存、用户文件预览、带格式下载（docx/xlsx/ppt），管理员文件管理和格式模板管理。

**Architecture:** 后端新增 GeneratedFile/FormatTemplate 数据模型 + 独立 file_formatter Hermes Agent（格式建议+文件生成）+ API 路由；前端新增 MyFiles/FileManagement 页面 + DownloadFormatModal；在所有现有 LLM 调用点接入 auto_save 钩子。

**Tech Stack:** FastAPI + SQLModel + React/TypeScript + Ant Design + Hermes Agent (python-docx/openpyxl/python-pptx)

---

## File Map

```
新增:
  backend/app/models/generated_file.py        — GeneratedFile + FormatTemplate 模型
  backend/app/services/file_agent.py          — Hermes file_formatter Agent 调用封装
  backend/app/services/generated_file_service.py — 业务逻辑：CRUD + auto_save + 格式管理
  backend/app/api/generated_files.py          — API 路由

修改:
  backend/app/main.py:10-11                   — import + 注册路由
  backend/app/models/__init__.py:26           — import GeneratedFile, FormatTemplate
  backend/app/core/config.py:15               — 新增 RAG_STORAGE_PATH
  backend/app/services/lobster_client.py:24-48 — 新增 file_formatter agent 映射
  backend/app/services/agent_service.py       — 接入 auto_save 钩子
  backend/app/services/project_service.py     — 接入 auto_save 钩子
  backend/app/services/editor_service.py      — 接入 auto_save 钩子
  backend/app/services/evaluation_service.py  — 接入 auto_save 钩子
  backend/app/services/knowledge_service.py   — 接入 auto_save 钩子
  backend/app/services/risk_service.py        — 接入 auto_save 钩子
  backend/app/services/chat_service.py        — 接入 auto_save 钩子
  backend/app/api/contracts.py                — 接入 auto_save 钩子
  backend/app/services/training_service.py    — 接入 auto_save 钩子

前端:
  frontend/src/components/MyFiles.tsx         — 用户"我的文件"页面
  frontend/src/components/FileManagement.tsx  — 管理员"文件管理"页面
  frontend/src/components/FormatManager.tsx   — 格式管理 Tab
  frontend/src/components/DownloadFormatModal.tsx — 下载格式选择弹窗
  frontend/src/App.tsx                        — 路由 + 菜单入口
```

---

### Task 1: 数据模型 — GeneratedFile + FormatTemplate

**Files:**
- Create: `backend/app/models/generated_file.py`
- Modify: `backend/app/models/__init__.py`

- [ ] **Step 1: 创建数据模型文件**

```python
# backend/app/models/generated_file.py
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
```

- [ ] **Step 2: 在 `__init__.py` 中导入新模型**

```python
# backend/app/models/__init__.py — 在第26行 token_usage import 之后添加:
from .generated_file import (
    GeneratedFile,
    GeneratedFileCreate,
    GeneratedFileRead,
    GeneratedFileUpdate,
    FormatTemplate,
    FormatTemplateCreate,
    FormatTemplateRead,
    FormatTemplateUpdate,
    FormatSuggestRequest,
    GenerateFileRequest,
)
```

**修改位置:** `backend/app/models/__init__.py:25` (token_usage import 之后)

- [ ] **Step 3: 验证模型可被 SQLModel 发现**

Run: `cd D:/GuankuLLM-v0.0.1 && python -c "from backend.app.models.generated_file import GeneratedFile, FormatTemplate; print('OK')"`

- [ ] **Step 4: Commit**

```bash
git add backend/app/models/generated_file.py backend/app/models/__init__.py
git commit -m "feat: add GeneratedFile and FormatTemplate data models"
```

---

### Task 2: 配置 — RAG_STORAGE_PATH

**Files:**
- Modify: `backend/app/core/config.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: 添加配置项**

```python
# backend/app/core/config.py — 在 Settings 类中 UPLOADS_DIR 行之后添加:
RAG_STORAGE_PATH: str = os.path.join(ROOT_DIR, "rag_storage")
```

- [ ] **Step 2: 确保目录在启动时创建**

```python
# backend/app/main.py:107 — 在 os.makedirs(settings.UPLOADS_DIR, exist_ok=True) 之后添加:
os.makedirs(settings.RAG_STORAGE_PATH, exist_ok=True)
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/core/config.py backend/app/main.py
git commit -m "feat: add RAG_STORAGE_PATH configuration"
```

---

### Task 3: Hermes file_formatter Agent 封装

**Files:**
- Create: `backend/app/services/file_agent.py`
- Modify: `backend/app/services/lobster_client.py`

- [ ] **Step 1: 在 AGENT_MAP 中新增 file_formatter**

```python
# backend/app/services/lobster_client.py — 在 AGENT_MAP 字典中添加:
"file_formatter": "文件格式师 — 将文本内容按指定格式生成docx/xlsx/ppt文件，格式建议",
```

**修改位置:** `lobster_client.py:24` AGENT_MAP 字典中，在 `"workflow_diagram"` 之后添加。

- [ ] **Step 2: 创建 file_agent.py**

```python
# backend/app/services/file_agent.py
"""
独立的 file_formatter Hermes Agent 封装。
仅负责两件事：
1. 格式建议 — 根据名称、文件类型、场景描述返回完整格式规范 JSON
2. 文件生成 — 根据文本内容、格式类型、格式配置生成文件并写入磁盘
"""

import json
import logging
import os
from datetime import datetime
from typing import Optional

from app.core.config import settings
from app.services import lobster_client

logger = logging.getLogger(__name__)

FILE_AGENT_NAME = "file_formatter"
SUGGEST_TIMEOUT = 60.0
GENERATE_TIMEOUT = 120.0


def suggest_format(
    name: str,
    file_type: str,
    scenario_description: str = "",
) -> dict:
    """
    调用 Hermes file_formatter Agent 获取格式建议。

    Args:
        name: 格式名称，如"工程建设可行性研究报告格式"
        file_type: 文件类型 "docx" | "ppt"
        scenario_description: 适用场景描述

    Returns:
        完整格式规范 JSON dict

    Raises:
        RuntimeError: Hermes 调用失败
    """
    prompt = f"""请为以下文档格式提供完整的格式规范。

格式名称：{name}
文件类型：{file_type}
应用场景：{scenario_description}

你需要返回一个完整的 JSON 格式规范，包含以下结构：

{{
  "name": "格式名称",
  "file_type": "docx",
  "page_setup": {{
    "margin_top": "3.7cm",
    "margin_bottom": "3.5cm",
    "margin_left": "2.8cm",
    "margin_right": "2.6cm",
    "paper_size": "A4"
  }},
  "styles": [
    {{
      "element": "封面标题/一级标题/二级标题/正文/表格标题/表格内容/页眉/页码/...",
      "font_name": "字体名称",
      "font_size": "字号（如：二号22pt、四号14pt）",
      "bold": true/false,
      "alignment": "left/center/right/justify",
      "line_spacing": "行距（如：28pt固定值、1.5倍行距）",
      "first_line_indent": "首行缩进（如：2字符）",
      "spacing_before": "段前间距",
      "spacing_after": "段后间距",
      "outline_level": 0/1/2/3
    }}
  ],
  "numbering": {{
    "level1": "一、二、三、...",
    "level2": "（一）（二）（三）...",
    "level3": "1. 2. 3. ...",
    "level4": "（1）（2）（3）..."
  }},
  "description": "格式的适用场景和特点说明（100字以内）"
}}

请根据格式名称和场景描述，提供专业、详细的格式规范。确保字体名称使用中文标准名称（如"方正小标宋简体"、"仿宋_GB2312"、"黑体"、"楷体_GB2312"、"宋体"、"Times New Roman"等）。
字号请同时标注中文字号名和磅值（pt）。
只返回纯 JSON，不要添加任何解释。"""

    system_prompt = (
        "你是一位专业的文档格式设计专家，精通中国政府公文、企业报告、"
        "学术论文等各类文档的排版规范。你需要提供精确的格式参数。"
    )

    try:
        result_json = lobster_client.call_hermes_json(
            prompt=prompt,
            system_prompt=system_prompt,
            agent_name=FILE_AGENT_NAME,
            timeout=SUGGEST_TIMEOUT,
        )
        return result_json
    except Exception as e:
        logger.error(f"Format suggestion failed: {e}")
        raise RuntimeError(f"获取格式建议失败: {e}")


def generate_file(
    content_text: str,
    file_type: str,
    format_config: Optional[dict] = None,
    output_filename: Optional[str] = None,
    user_id: Optional[int] = None,
) -> str:
    """
    调用 Hermes file_formatter Agent 生成格式化文件。

    Args:
        content_text: 文本内容
        file_type: 目标文件类型 "docx" | "xlsx" | "ppt"
        format_config: 格式配置 JSON（docx/ppt 需要，xlsx 可选）
        output_filename: 输出文件名（不含扩展名），为 None 时自动生成
        user_id: 用户 ID，用于确定存储子目录

    Returns:
        生成文件的绝对路径

    Raises:
        RuntimeError: Hermes 调用失败
    """
    format_config = format_config or {}
    storage_dir = os.path.join(settings.RAG_STORAGE_PATH, "generated_files")
    if user_id is not None:
        storage_dir = os.path.join(storage_dir, str(user_id))
    os.makedirs(storage_dir, exist_ok=True)

    if output_filename is None:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output_filename = f"{timestamp}-generated"

    # 清理文件名中的非法字符
    safe_filename = "".join(c for c in output_filename if c.isalnum() or c in "._- ()（）")
    ext_map = {"docx": ".docx", "xlsx": ".xlsx", "ppt": ".pptx"}
    ext = ext_map.get(file_type, ".docx")
    output_path = os.path.join(storage_dir, f"{safe_filename}{ext}")

    format_json_str = json.dumps(format_config, ensure_ascii=False, indent=2)

    prompt = f"""请生成一个 {file_type.upper()} 文件。

══════════════════════════════════════
【输出文件路径】（必须写入此路径）
{output_path}

【文件类型】
{file_type}

【格式配置】
{format_json_str}

【文本内容】
{content_text}

【必须执行的步骤】
1. 根据文件类型选择正确的 Python 库:
   - docx → from docx import Document; from docx.shared import Pt, Cm, Inches, RGBColor
   - xlsx → from openpyxl import Workbook; from openpyxl.styles import Font, Alignment
   - ppt → from pptx import Presentation; from pptx.util import Inches, Pt

2. 按照【格式配置】中的 styles 数组逐项设置格式:
   - 遍历每个 style 元素，根据 element 字段识别目标段落类型
   - 设置 font_name, font_size（将中文字号转换为 Pt 值）, bold, alignment
   - 设置 line_spacing, first_line_indent
   - 标题元素按 outline_level 设置大纲级别
   - 如果 page_setup 存在，设置页边距和纸张大小

3. 将格式化的内容保存到【输出文件路径】

4. 完成后在回复末尾写入: FILE_WRITTEN: {output_path}

【字号换算参考】
二号 = 22pt, 小二 = 18pt, 三号 = 16pt, 小三 = 15pt
四号 = 14pt, 小四 = 12pt, 五号 = 10.5pt, 小五 = 9pt

【行距换算参考】
28磅固定值 → Pt(28)
1.5倍行距 → 1.5
单倍行距 → 1.0
双倍行距 → 2.0"""

    system_prompt = (
        "你是一个专业的文档生成工具。你需要根据提供的文本内容和格式配置，"
        "使用 Python 库生成指定格式的文件。"
        "你必须实际执行代码来生成文件，不要只是描述步骤。"
        f"生成完成后，在回复末尾注明: FILE_WRITTEN: {output_path}"
    )

    try:
        result = lobster_client.call_hermes_agent(
            prompt=prompt,
            system_prompt=system_prompt,
            agent_name=FILE_AGENT_NAME,
            timeout=GENERATE_TIMEOUT,
        )

        # 验证文件是否已写入
        if os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
            logger.info(f"File generated successfully: {output_path}")
            return output_path

        if "FILE_WRITTEN:" in result:
            written_path = result.split("FILE_WRITTEN:")[-1].strip().split("\n")[0].strip()
            if os.path.isfile(written_path) and os.path.getsize(written_path) > 0:
                logger.info(f"File found at alternate path: {written_path}")
                return written_path

        raise RuntimeError(f"Hermes reported file written but file not found. Agent response: {result[:300]}")

    except RuntimeError:
        raise
    except Exception as e:
        logger.error(f"File generation failed: {e}")
        raise RuntimeError(f"文件生成失败: {e}")
```

- [ ] **Step 3: 验证导入**

Run: `cd D:/GuankuLLM-v0.0.1 && python -c "from backend.app.services.file_agent import suggest_format, generate_file; print('OK')"`

- [ ] **Step 4: Commit**

```bash
git add backend/app/services/file_agent.py backend/app/services/lobster_client.py
git commit -m "feat: add file_formatter Hermes Agent wrapper"
```

---

### Task 4: 业务逻辑服务 — GeneratedFileService

**Files:**
- Create: `backend/app/services/generated_file_service.py`

- [ ] **Step 1: 创建 generated_file_service.py**

```python
# backend/app/services/generated_file_service.py
"""
已生成文件的业务逻辑层。
提供文件 CRUD、auto_save 钩子、格式模板管理、文件生成与下载。
"""

import logging
import os
from datetime import datetime
from typing import List, Optional

from sqlmodel import Session, select, func

from app.database import engine
from app.models.generated_file import (
    GeneratedFile,
    GeneratedFileCreate,
    GeneratedFileRead,
    FormatTemplate,
    FormatTemplateCreate,
    FormatTemplateRead,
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
    import json as json_mod

    defaults = [
        ("公文格式", "docx", json_mod.dumps(DEFAULT_DOCX_CONFIG_OFFICIAL, ensure_ascii=False),
         "标准公文排版格式：标题方正小标宋简体二号，正文仿宋GB2312四号，行距28磅"),
        ("通用报告格式", "docx", json_mod.dumps(DEFAULT_DOCX_CONFIG_REPORT, ensure_ascii=False),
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
        """列出指定用户的文件（分页）。"""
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
        """管理员查看所有用户的文件。"""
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
        """删除格式模板。is_system 模板不可删除。"""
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
```

- [ ] **Step 2: 验证导入**

Run: `cd D:/GuankuLLM-v0.0.1 && python -c "from backend.app.services.generated_file_service import GeneratedFileService, FormatTemplateService; print('OK')"`

- [ ] **Step 3: Commit**

```bash
git add backend/app/services/generated_file_service.py
git commit -m "feat: add GeneratedFileService and FormatTemplateService"
```

---

### Task 5: API 路由 — generated_files

**Files:**
- Create: `backend/app/api/generated_files.py`
- Modify: `backend/app/main.py`

- [ ] **Step 1: 创建 API 路由文件**

```python
# backend/app/api/generated_files.py
"""
已生成文件 API 路由。
用户侧: GET / — 我的文件列表, GET /{id} — 详情, DELETE /{id} — 删除
         GET /formats — 可用格式模板, POST /{id}/generate — 生成文件
         GET /download/{id} — 下载文件
管理员侧: GET /admin/all — 所有用户文件
          GET/POST/PUT/DELETE /admin/formats — 格式模板管理
          POST /admin/formats/suggest — Hermes 格式建议
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.models.user import User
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


# ─── 用户侧路由 ─────────────────────────────────────────

@router.get("/")
def list_my_files(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(deps.get_current_user),
):
    """获取当前用户的已生成文件列表。"""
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
            }
            for f in files
        ],
        "meta": {"total": total, "offset": offset, "limit": limit},
    }


@router.get("/formats")
def list_available_formats(
    file_type: Optional[str] = Query(None),
    current_user: User = Depends(deps.get_current_user),
):
    """获取可用的格式模板列表（用户侧，仅启用的）。"""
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


@router.get("/{file_id}")
def get_file_detail(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """获取单个文件详情（含完整文本内容）。"""
    gf = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not gf:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {
        "success": True,
        "data": {
            "id": gf.id,
            "title": gf.title,
            "content_text": gf.content_text,
            "source_module": gf.source_module,
            "source_id": gf.source_id,
            "generated_path": gf.generated_path,
            "generated_format": gf.generated_format,
            "created_at": gf.created_at.isoformat() if gf.created_at else None,
        },
    }


@router.delete("/{file_id}")
def delete_my_file(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """删除我的文件。"""
    ok = GeneratedFileService.delete_file(file_id, user_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=404, detail="文件不存在")
    return {"success": True, "message": "文件已删除"}


@router.post("/{file_id}/generate")
def generate_formatted_file(
    file_id: int,
    req: GenerateFileRequest,
    current_user: User = Depends(deps.get_current_user),
):
    """生成格式化文件。调用 Hermes file_formatter Agent。"""
    try:
        output_path = GeneratedFileService.generate_and_save(
            file_id=file_id,
            user_id=current_user.id,
            file_type=req.file_type,
            format_template_id=req.format_template_id,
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
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/download/{file_id}")
def download_file(
    file_id: int,
    current_user: User = Depends(deps.get_current_user),
):
    """下载生成的格式化文件。"""
    gf = GeneratedFileService.get_file(file_id, user_id=current_user.id)
    if not gf or not gf.generated_path:
        raise HTTPException(status_code=404, detail="文件尚未生成或不存在")

    import os
    if not os.path.isfile(gf.generated_path):
        raise HTTPException(status_code=404, detail="生成文件已丢失，请重新生成")

    ext_map = {"docx": "docx", "xlsx": "xlsx", "ppt": "pptx"}
    ext = ext_map.get(gf.generated_format, "docx")
    filename = f"{gf.title}.{ext}"

    return FileResponse(
        path=gf.generated_path,
        filename=filename,
        media_type="application/octet-stream",
    )


# ─── 管理员路由 ─────────────────────────────────────────

_admin_router = APIRouter()


@_admin_router.get("/all")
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
            }
            for f in files
        ],
        "meta": {"total": total, "offset": offset, "limit": limit},
    }


@_admin_router.delete("/files/{file_id}")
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

@_admin_router.get("/formats")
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


@_admin_router.post("/formats")
def admin_create_format(
    data: FormatTemplateCreate,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员新增格式模板。"""
    template = FormatTemplateService.create_template(data, created_by=current_user.id)
    return {"success": True, "data": {"id": template.id}}


@_admin_router.put("/formats/{template_id}")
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


@_admin_router.delete("/formats/{template_id}")
def admin_delete_format(
    template_id: int,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员删除格式模板。is_system 模板不可删除。"""
    ok, msg = FormatTemplateService.delete_template(template_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg or "删除失败")
    return {"success": True, "message": "格式已删除"}


@_admin_router.patch("/formats/{template_id}/toggle")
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


@_admin_router.post("/formats/suggest")
def admin_suggest_format(
    req: FormatSuggestRequest,
    current_user: User = Depends(deps.get_current_admin_user),
):
    """调用 Hermes 获取格式建议。"""
    try:
        result = suggest_format(
            name=req.name,
            file_type=req.file_type,
            scenario_description=req.scenario_description,
        )
        return {"success": True, "data": result}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))


# 挂载管理员路由
router.mount("/admin", _admin_router, name="admin")
```

- [ ] **Step 2: 在 main.py 中注册路由**

**修改 `backend/app/main.py:11` — import 添加 `, generated_files`:**
```python
from app.api import projects, suppliers, knowledge, risks, users, tasks, cost, editor, evaluation, contracts, auth, system, dashboard, chat, training, video_risk, token_usage, lobster, agents, generated_files
```

**修改 `backend/app/main.py:218` — 在 agents 路由之后添加:**
```python
app.include_router(generated_files.router, prefix=f"{settings.API_V1_STR}/generated-files", tags=["generated-files"])
```

- [ ] **Step 3: 验证路由注册**

Run: `cd D:/GuankuLLM-v0.0.1 && python -c "from backend.app.main import app; routes = [r.path for r in app.routes]; print([r for r in routes if 'generated' in r])"`
Expected: 打印包含 `generated-files` 的路由列表

- [ ] **Step 4: Commit**

```bash
git add backend/app/api/generated_files.py backend/app/main.py
git commit -m "feat: add generated-files API routes"
```

---

### Task 6: 自动保存钩子 — 各服务接入 auto_save

**Files:**
- Modify: `backend/app/services/agent_service.py`
- Modify: `backend/app/services/project_service.py`
- Modify: `backend/app/services/editor_service.py`
- Modify: `backend/app/services/evaluation_service.py`
- Modify: `backend/app/services/knowledge_service.py`
- Modify: `backend/app/services/risk_service.py`
- Modify: `backend/app/services/chat_service.py`
- Modify: `backend/app/api/contracts.py`
- Modify: `backend/app/services/training_service.py`

**注意:** 每个服务的 LLM 调用点各不相同，实施时需根据实际代码结构确定插入位置。

**通用模式：** 在每个服务的 LLM 调用返回成功结果处添加：
```python
from app.services.generated_file_service import GeneratedFileService

# 在 LLM 返回 result 之后:
try:
    GeneratedFileService.auto_save(
        user_id=<context_user_id>,
        title=f"<module_label>-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        content_text=str(result),
        source_module="<module_name>",
    )
except Exception:
    pass  # auto_save 失败不影响主流程
```

- [ ] **Step 1: agent_service.py** — 找到 agent 任务完成返回点，添加 auto_save
- [ ] **Step 2: project_service.py** — WBS/任务生成返回点
- [ ] **Step 3: editor_service.py** — 文档编辑器生成返回点
- [ ] **Step 4: evaluation_service.py** — 后评价报告生成返回点
- [ ] **Step 5: knowledge_service.py** — 知识库分析返回点
- [ ] **Step 6: risk_service.py** — 风险报告生成返回点
- [ ] **Step 7: chat_service.py** — 聊天内容生成返回点
- [ ] **Step 8: contracts.py (API)** — 合同生成返回点
- [ ] **Step 9: training_service.py** — 培训内容生成返回点

每处理一个文件后执行单文件 commit。

---

### Task 7: 前端 — 下载格式选择弹窗

**Files:**
- Create: `frontend/src/components/DownloadFormatModal.tsx`

- [ ] **Step 1: 创建 DownloadFormatModal.tsx**

```tsx
// frontend/src/components/DownloadFormatModal.tsx
import React, { useState, useEffect } from 'react';
import { Modal, Radio, Space, Button, message, Spin, Typography } from 'antd';
import { FileWordOutlined, FileExcelOutlined, FilePptOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Text } = Typography;

interface FormatTemplate {
  id: number;
  name: string;
  file_type: string;
  description: string;
  usage_count: number;
}

interface DownloadFormatModalProps {
  visible: boolean;
  fileId: number;
  fileTitle: string;
  onCancel: () => void;
  onDownloaded: () => void;
}

const FILE_TYPES = [
  { key: 'docx', label: 'Word文档', icon: <FileWordOutlined />, ext: '.docx' },
  { key: 'xlsx', label: 'Excel表格', icon: <FileExcelOutlined />, ext: '.xlsx' },
  { key: 'ppt', label: 'PPT演示', icon: <FilePptOutlined />, ext: '.pptx' },
];

const DownloadFormatModal: React.FC<DownloadFormatModalProps> = ({
  visible,
  fileId,
  fileTitle,
  onCancel,
  onDownloaded,
}) => {
  const [fileType, setFileType] = useState<string>('docx');
  const [selectedTemplate, setSelectedTemplate] = useState<number | null>(null);
  const [templates, setTemplates] = useState<FormatTemplate[]>([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    if (visible && (fileType === 'docx' || fileType === 'ppt')) {
      loadTemplates(fileType);
    }
  }, [visible, fileType]);

  const loadTemplates = async (type: string) => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/formats', {
        params: { file_type: type },
      });
      if (res.data.success) {
        setTemplates(res.data.data || []);
      }
    } catch {
      message.error('加载格式模板失败');
    } finally {
      setLoading(false);
    }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const res = await client.post(`/generated-files/${fileId}/generate`, {
        file_type: fileType,
        format_template_id: (fileType === 'docx' || fileType === 'ppt') ? selectedTemplate : null,
      });
      if (res.data.success) {
        const downloadUrl = res.data.data.download_url;
        const link = document.createElement('a');
        link.href = downloadUrl;
        link.download = '';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        message.success('文件生成成功，正在下载...');
        onDownloaded();
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '文件生成失败';
      message.error(msg);
    } finally {
      setGenerating(false);
    }
  };

  const showTemplateSelector = fileType === 'docx' || fileType === 'ppt';

  return (
    <Modal
      title={`下载: ${fileTitle}`}
      open={visible}
      onCancel={onCancel}
      footer={null}
      width={520}
      destroyOnClose
    >
      <div style={{ marginBottom: 20 }}>
        <Text strong style={{ display: 'block', marginBottom: 8 }}>选择文件类型</Text>
        <Radio.Group
          value={fileType}
          onChange={(e) => {
            setFileType(e.target.value);
            setSelectedTemplate(null);
          }}
        >
          <Space direction="vertical">
            {FILE_TYPES.map((ft) => (
              <Radio key={ft.key} value={ft.key}>
                <Space>
                  {ft.icon}
                  <span>{ft.label}</span>
                  <Text type="secondary">{ft.ext}</Text>
                </Space>
              </Radio>
            ))}
          </Space>
        </Radio.Group>
      </div>

      {showTemplateSelector && (
        <div style={{ marginBottom: 20 }}>
          <Text strong style={{ display: 'block', marginBottom: 8 }}>
            {fileType === 'docx' ? '选择文档格式模板' : '选择PPT格式模板'}
          </Text>
          {loading ? (
            <Spin size="small" />
          ) : templates.length > 0 ? (
            <Radio.Group
              value={selectedTemplate}
              onChange={(e) => setSelectedTemplate(e.target.value)}
              style={{ width: '100%' }}
            >
              <Space direction="vertical" style={{ width: '100%' }}>
                {templates.map((t) => (
                  <Radio key={t.id} value={t.id} style={{ width: '100%' }}>
                    <div>
                      <Text strong>{t.name}</Text>
                      <Text type="secondary" style={{ marginLeft: 8 }}>
                        (已用 {t.usage_count} 次)
                      </Text>
                      {t.description && (
                        <div>
                          <Text type="secondary" style={{ fontSize: 12 }}>
                            {t.description}
                          </Text>
                        </div>
                      )}
                    </div>
                  </Radio>
                ))}
              </Space>
            </Radio.Group>
          ) : (
            <Text type="secondary">暂无可用的格式模板，将使用默认格式</Text>
          )}
        </div>
      )}

      <div style={{ textAlign: 'right' }}>
        <Button onClick={onCancel} style={{ marginRight: 8 }}>
          取消
        </Button>
        <Button
          type="primary"
          onClick={handleGenerate}
          loading={generating}
          disabled={showTemplateSelector && selectedTemplate === null && templates.length > 0}
        >
          确定生成
        </Button>
      </div>
    </Modal>
  );
};

export default DownloadFormatModal;
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/DownloadFormatModal.tsx
git commit -m "feat: add DownloadFormatModal component"
```

---

### Task 8: 前端 — 用户"我的文件"页面

**Files:**
- Create: `frontend/src/components/MyFiles.tsx`

- [ ] **Step 1: 创建 MyFiles.tsx**

```tsx
// frontend/src/components/MyFiles.tsx
import React, { useState, useEffect, useCallback } from 'react';
import {
  Table, Button, Modal, Typography, Space, Tag, message, Empty,
} from 'antd';
import {
  DownloadOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined,
} from '@ant-design/icons';
import client from '../api/client';
import DownloadFormatModal from './DownloadFormatModal';

const { Text } = Typography;

interface GeneratedFile {
  id: number;
  title: string;
  source_module: string;
  created_at: string;
  generated_format: string | null;
}

const SOURCE_MODULE_LABELS: Record<string, string> = {
  agent: '智能体',
  project: '项目管理',
  editor: '文档编辑',
  evaluation: '后评价',
  knowledge: '知识库',
  risk: '风险分析',
  chat: '智能对话',
  contract: '合同管理',
  training: '培训学习',
};

const MyFiles: React.FC = () => {
  const [files, setFiles] = useState<GeneratedFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [previewVisible, setPreviewVisible] = useState(false);
  const [previewContent, setPreviewContent] = useState('');
  const [previewTitle, setPreviewTitle] = useState('');
  const [downloadModalVisible, setDownloadModalVisible] = useState(false);
  const [selectedFile, setSelectedFile] = useState<GeneratedFile | null>(null);

  const loadFiles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/', {
        params: { offset: (page - 1) * pageSize, limit: pageSize },
      });
      if (res.data.success) {
        setFiles(res.data.data || []);
        setTotal(res.data.meta?.total || 0);
      }
    } catch {
      message.error('加载文件列表失败');
    } finally {
      setLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => {
    loadFiles();
  }, [loadFiles]);

  const handlePreview = async (file: GeneratedFile) => {
    try {
      const res = await client.get(`/generated-files/${file.id}`);
      if (res.data.success) {
        setPreviewTitle(file.title);
        setPreviewContent(res.data.data.content_text || '');
        setPreviewVisible(true);
      }
    } catch {
      message.error('加载文件内容失败');
    }
  };

  const handleDelete = async (file: GeneratedFile) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除"${file.title}"吗？`,
      onOk: async () => {
        try {
          await client.delete(`/generated-files/${file.id}`);
          message.success('删除成功');
          loadFiles();
        } catch {
          message.error('删除失败');
        }
      },
    });
  };

  const handleDownload = (file: GeneratedFile) => {
    setSelectedFile(file);
    setDownloadModalVisible(true);
  };

  const columns = [
    {
      title: '标题',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
      render: (text: string) => (
        <Space>
          <FileTextOutlined style={{ color: '#3b82f6' }} />
          <Text strong>{text}</Text>
        </Space>
      ),
    },
    {
      title: '来源',
      dataIndex: 'source_module',
      key: 'source_module',
      width: 100,
      render: (mod: string) => (
        <Tag>{SOURCE_MODULE_LABELS[mod] || mod || '未知'}</Tag>
      ),
    },
    {
      title: '生成时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 180,
      render: (ts: string) => ts ? new Date(ts).toLocaleString('zh-CN') : '-',
    },
    {
      title: '已生成格式',
      dataIndex: 'generated_format',
      key: 'generated_format',
      width: 100,
      render: (fmt: string | null) => fmt ? <Tag color="green">{fmt.toUpperCase()}</Tag> : '-',
    },
    {
      title: '操作',
      key: 'actions',
      width: 200,
      render: (_: unknown, record: GeneratedFile) => (
        <Space>
          <Button type="link" size="small" icon={<EyeOutlined />}
            onClick={() => handlePreview(record)}>预览</Button>
          <Button type="link" size="small" icon={<DownloadOutlined />}
            onClick={() => handleDownload(record)}>下载</Button>
          <Button type="link" size="small" danger icon={<DeleteOutlined />}
            onClick={() => handleDelete(record)}>删除</Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text strong style={{ fontSize: 16 }}>我的文件</Text>
        <Text type="secondary">共 {total} 条记录</Text>
      </div>
      <Table
        columns={columns}
        dataSource={files}
        rowKey="id"
        loading={loading}
        pagination={{
          current: page,
          pageSize,
          total,
          onChange: (p) => setPage(p),
          showTotal: (t) => `共 ${t} 条`,
        }}
        locale={{ emptyText: <Empty description="暂无生成文件" /> }}
      />
      <Modal
        title={`预览: ${previewTitle}`}
        open={previewVisible}
        onCancel={() => setPreviewVisible(false)}
        footer={null}
        width={720}
      >
        <div style={{
          maxHeight: '60vh', overflow: 'auto', whiteSpace: 'pre-wrap',
          padding: 16, background: '#fafafa', borderRadius: 8,
          fontSize: 14, lineHeight: 1.8,
        }}>
          {previewContent || <Text type="secondary">（无内容）</Text>}
        </div>
      </Modal>
      {selectedFile && (
        <DownloadFormatModal
          visible={downloadModalVisible}
          fileId={selectedFile.id}
          fileTitle={selectedFile.title}
          onCancel={() => setDownloadModalVisible(false)}
          onDownloaded={() => { setDownloadModalVisible(false); loadFiles(); }}
        />
      )}
    </div>
  );
};

export default MyFiles;
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/MyFiles.tsx
git commit -m "feat: add MyFiles page component"
```

---

### Task 9: 前端 — 管理员"文件管理"页面

**Files:**
- Create: `frontend/src/components/FileManagement.tsx`
- Create: `frontend/src/components/FormatManager.tsx`

- [ ] **Step 1: 创建 FormatManager.tsx**

```tsx
// frontend/src/components/FormatManager.tsx
import React, { useState, useEffect, useCallback } from 'react';
import {
  Table, Button, Modal, Form, Input, Select, Switch, Space, Tag, message,
  Typography, Popconfirm, Empty,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, ThunderboltOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Text } = Typography;
const { TextArea } = Input;

interface FormatTemplate {
  id: number;
  name: string;
  file_type: string;
  config_json: string;
  description: string;
  is_active: boolean;
  is_system: boolean;
  sort_order: number;
  usage_count: number;
  created_at: string;
  updated_at: string;
}

const FormatManager: React.FC = () => {
  const [templates, setTemplates] = useState<FormatTemplate[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalVisible, setModalVisible] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<FormatTemplate | null>(null);
  const [suggesting, setSuggesting] = useState(false);
  const [form] = Form.useForm();
  const [configPreview, setConfigPreview] = useState('');

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/admin/formats');
      if (res.data.success) {
        setTemplates(res.data.data || []);
      }
    } catch {
      message.error('加载格式模板失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadTemplates(); }, [loadTemplates]);

  const handleSave = async () => {
    try {
      const values = await form.validateFields();
      const payload = { ...values, config_json: configPreview || values.config_json || '{}' };
      if (editingTemplate) {
        await client.put(`/generated-files/admin/formats/${editingTemplate.id}`, payload);
        message.success('格式模板已更新');
      } else {
        await client.post('/generated-files/admin/formats', payload);
        message.success('格式模板已创建');
      }
      setModalVisible(false);
      form.resetFields();
      setConfigPreview('');
      setEditingTemplate(null);
      loadTemplates();
    } catch (err: unknown) {
      if (err instanceof Error) message.error('保存失败: ' + err.message);
    }
  };

  const handleSuggest = async () => {
    const name = form.getFieldValue('name');
    const fileType = form.getFieldValue('file_type');
    const scenario = form.getFieldValue('description') || '';
    if (!name || !fileType) { message.warning('请先填写格式名称和文件类型'); return; }
    setSuggesting(true);
    try {
      const res = await client.post('/generated-files/admin/formats/suggest', {
        name, file_type: fileType, scenario_description: scenario,
      });
      if (res.data.success) {
        const config = JSON.stringify(res.data.data, null, 2);
        setConfigPreview(config);
        form.setFieldsValue({ config_json: config });
        message.success('Hermes 格式建议已返回');
      }
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '获取格式建议失败');
    } finally { setSuggesting(false); }
  };

  const handleToggle = async (template: FormatTemplate) => {
    try {
      await client.patch(`/generated-files/admin/formats/${template.id}/toggle`);
      message.success(template.is_active ? '已停用' : '已启用');
      loadTemplates();
    } catch { message.error('操作失败'); }
  };

  const handleDelete = async (template: FormatTemplate) => {
    try {
      await client.delete(`/generated-files/admin/formats/${template.id}`);
      message.success('格式模板已删除');
      loadTemplates();
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name', ellipsis: true },
    { title: '类型', dataIndex: 'file_type', key: 'file_type', width: 80,
      render: (t: string) => <Tag>{t.toUpperCase()}</Tag> },
    { title: '描述', dataIndex: 'description', key: 'description', ellipsis: true, width: 200 },
    { title: '使用次数', dataIndex: 'usage_count', key: 'usage_count', width: 80 },
    { title: '状态', dataIndex: 'is_active', key: 'is_active', width: 80,
      render: (active: boolean, record: FormatTemplate) =>
        <Switch checked={active} size="small" onChange={() => handleToggle(record)} /> },
    { title: '操作', key: 'actions', width: 160,
      render: (_: unknown, record: FormatTemplate) => (
        <Space>
          <Button type="link" size="small" icon={<EditOutlined />}
            onClick={() => {
              setEditingTemplate(record);
              form.setFieldsValue({ name: record.name, file_type: record.file_type,
                description: record.description, config_json: record.config_json });
              setConfigPreview(record.config_json);
              setModalVisible(true);
            }}>编辑</Button>
          {!record.is_system && (
            <Popconfirm title="确定删除此格式？" onConfirm={() => handleDelete(record)}>
              <Button type="link" size="small" danger icon={<DeleteOutlined />}>删除</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <Text strong style={{ fontSize: 16 }}>格式模板管理</Text>
        <Button type="primary" icon={<PlusOutlined />}
          onClick={() => { setEditingTemplate(null); form.resetFields(); setConfigPreview(''); setModalVisible(true); }}>
          新增格式
        </Button>
      </div>
      <Table columns={columns} dataSource={templates} rowKey="id" loading={loading}
        pagination={false} locale={{ emptyText: <Empty description="暂无格式模板" /> }} />
      <Modal
        title={editingTemplate ? '编辑格式模板' : '新增格式模板'}
        open={modalVisible}
        onCancel={() => { setModalVisible(false); form.resetFields(); setConfigPreview(''); }}
        onOk={handleSave}
        width={720}
        destroyOnClose
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="格式名称" rules={[{ required: true, message: '请输入格式名称' }]}>
            <Input placeholder="如: 工程建设可行性研究报告格式" />
          </Form.Item>
          <Form.Item name="file_type" label="文件类型" rules={[{ required: true, message: '请选择文件类型' }]}>
            <Select>
              <Select.Option value="docx">Word文档 (docx)</Select.Option>
              <Select.Option value="ppt">PPT演示 (ppt)</Select.Option>
            </Select>
          </Form.Item>
          <Form.Item name="description" label="场景描述">
            <Input placeholder="描述此格式适合什么类型的文档/场景" />
          </Form.Item>
          <Form.Item>
            <Button icon={<ThunderboltOutlined />} onClick={handleSuggest}
              loading={suggesting} type="dashed" block>
              调用 Hermes 获取格式建议
            </Button>
          </Form.Item>
          <Form.Item name="config_json" label="格式配置 JSON">
            <TextArea rows={8} placeholder="格式规范 JSON（可手动编辑或通过 Hermes 自动填充）" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default FormatManager;
```

- [ ] **Step 2: 创建 FileManagement.tsx**

```tsx
// frontend/src/components/FileManagement.tsx
import React, { useState, useEffect, useCallback } from 'react';
import {
  Tabs, Table, Button, Modal, Typography, Space, Tag, message, Select, Empty,
} from 'antd';
import {
  DownloadOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined,
} from '@ant-design/icons';
import client from '../api/client';
import FormatManager from './FormatManager';
import DownloadFormatModal from './DownloadFormatModal';

const { Text } = Typography;

interface GeneratedFile {
  id: number;
  user_id: number;
  title: string;
  source_module: string;
  created_at: string;
  generated_format: string | null;
}

interface UserOption {
  id: number;
  full_name: string;
}

const SOURCE_MODULE_LABELS: Record<string, string> = {
  agent: '智能体', project: '项目管理', editor: '文档编辑',
  evaluation: '后评价', knowledge: '知识库', risk: '风险分析',
  chat: '智能对话', contract: '合同管理', training: '培训学习',
};

const FileManagement: React.FC = () => {
  const [files, setFiles] = useState<GeneratedFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [filterUserId, setFilterUserId] = useState<number | undefined>();
  const [users, setUsers] = useState<UserOption[]>([]);
  const [previewVisible, setPreviewVisible] = useState(false);
  const [previewContent, setPreviewContent] = useState('');
  const [previewTitle, setPreviewTitle] = useState('');
  const [downloadModalVisible, setDownloadModalVisible] = useState(false);
  const [selectedFile, setSelectedFile] = useState<GeneratedFile | null>(null);
  const [activeTab, setActiveTab] = useState('files');

  useEffect(() => {
    client.get('/users/').then((res) => {
      setUsers(Array.isArray(res.data) ? res.data : []);
    }).catch(() => {});
  }, []);

  const loadFiles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/admin/all', {
        params: { user_id: filterUserId, offset: (page - 1) * pageSize, limit: pageSize },
      });
      if (res.data.success) {
        setFiles(res.data.data || []);
        setTotal(res.data.meta?.total || 0);
      }
    } catch { message.error('加载文件列表失败'); }
    finally { setLoading(false); }
  }, [page, pageSize, filterUserId]);

  useEffect(() => { if (activeTab === 'files') loadFiles(); }, [loadFiles, activeTab]);

  const handlePreview = async (file: GeneratedFile) => {
    try {
      const res = await client.get(`/generated-files/${file.id}`);
      if (res.data.success) {
        setPreviewTitle(file.title);
        setPreviewContent(res.data.data.content_text || '');
        setPreviewVisible(true);
      }
    } catch { message.error('加载文件内容失败'); }
  };

  const handleDelete = async (file: GeneratedFile) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除"${file.title}"吗？`,
      onOk: async () => {
        try {
          await client.delete(`/generated-files/admin/files/${file.id}`);
          message.success('删除成功');
          loadFiles();
        } catch { message.error('删除失败'); }
      },
    });
  };

  const columns = [
    { title: '用户ID', dataIndex: 'user_id', key: 'user_id', width: 80 },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true,
      render: (text: string) => <Space><FileTextOutlined style={{ color: '#3b82f6' }} /><Text strong>{text}</Text></Space> },
    { title: '来源', dataIndex: 'source_module', key: 'source_module', width: 100,
      render: (mod: string) => <Tag>{SOURCE_MODULE_LABELS[mod] || mod || '未知'}</Tag> },
    { title: '生成时间', dataIndex: 'created_at', key: 'created_at', width: 180,
      render: (ts: string) => ts ? new Date(ts).toLocaleString('zh-CN') : '-' },
    { title: '已生成格式', dataIndex: 'generated_format', key: 'generated_format', width: 100,
      render: (fmt: string | null) => fmt ? <Tag color="green">{fmt.toUpperCase()}</Tag> : '-' },
    { title: '操作', key: 'actions', width: 200,
      render: (_: unknown, record: GeneratedFile) => (
        <Space>
          <Button type="link" size="small" icon={<EyeOutlined />}
            onClick={() => handlePreview(record)}>预览</Button>
          <Button type="link" size="small" icon={<DownloadOutlined />}
            onClick={() => { setSelectedFile(record); setDownloadModalVisible(true); }}>下载</Button>
          <Button type="link" size="small" danger icon={<DeleteOutlined />}
            onClick={() => handleDelete(record)}>删除</Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Tabs activeKey={activeTab} onChange={setActiveTab}>
        <Tabs.TabPane tab="文件浏览" key="files">
          <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Space>
              <Text>用户筛选:</Text>
              <Select allowClear placeholder="全部用户" style={{ width: 200 }}
                value={filterUserId} onChange={(v) => { setFilterUserId(v); setPage(1); }}
                options={users.map((u) => ({ label: u.full_name, value: u.id }))}
                showSearch optionFilterProp="label" />
            </Space>
            <Text type="secondary">共 {total} 条记录</Text>
          </div>
          <Table columns={columns} dataSource={files} rowKey="id" loading={loading}
            pagination={{ current: page, pageSize, total, onChange: (p) => setPage(p),
              showTotal: (t) => `共 ${t} 条` }}
            locale={{ emptyText: <Empty description="暂无生成文件" /> }} />
        </Tabs.TabPane>
        <Tabs.TabPane tab="格式管理" key="formats">
          <FormatManager />
        </Tabs.TabPane>
      </Tabs>
      <Modal title={`预览: ${previewTitle}`} open={previewVisible}
        onCancel={() => setPreviewVisible(false)} footer={null} width={720}>
        <div style={{ maxHeight: '60vh', overflow: 'auto', whiteSpace: 'pre-wrap',
          padding: 16, background: '#fafafa', borderRadius: 8, fontSize: 14, lineHeight: 1.8 }}>
          {previewContent || <Text type="secondary">（无内容）</Text>}
        </div>
      </Modal>
      {selectedFile && (
        <DownloadFormatModal visible={downloadModalVisible} fileId={selectedFile.id}
          fileTitle={selectedFile.title} onCancel={() => setDownloadModalVisible(false)}
          onDownloaded={() => { setDownloadModalVisible(false); loadFiles(); }} />
      )}
    </div>
  );
};

export default FileManagement;
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/FormatManager.tsx frontend/src/components/FileManagement.tsx
git commit -m "feat: add FileManagement and FormatManager components"
```

---

### Task 10: 前端 — App.tsx 路由和菜单

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: 添加导入**

在 `frontend/src/App.tsx:50-51`（AgentManagement import 之后）添加:
```tsx
import MyFiles from './components/MyFiles';
import FileManagement from './components/FileManagement';
import { FolderOutlined } from '@ant-design/icons';
```

- [ ] **Step 2: 添加路由**

在 `frontend/src/App.tsx:407-408`（agents 路由之后，`*` 路由之前）添加:
```tsx
<Route path="/my-files" element={<MyFiles />} />
<Route path="/file-management" element={<FileManagement />} />
```

- [ ] **Step 3: 修改用户菜单**

替换 `frontend/src/App.tsx:124-127` 的 `userMenuItems`:
```tsx
const userMenuItems = [
  { key: 'my-files', icon: <FolderOutlined />, label: '我的文件',
    onClick: () => window.location.href = '/my-files' },
  ...(currentUserRole === UserRole.ADMIN ? [
    { key: 'file-management', icon: <FolderOutlined />, label: '文件管理',
      onClick: () => window.location.href = '/file-management' },
  ] : []),
  { key: 'password', icon: <LockOutlined />, label: '修改密码',
    onClick: () => setIsPasswordModalOpen(true) },
  { key: 'logout', icon: <LogoutOutlined />, label: '退出登录', onClick: logout },
];
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "feat: add My Files and File Management routes and menu entries"
```

---

### Task 11: 最终验证

- [ ] **Step 1: 后端启动验证**

```bash
cd D:/GuankuLLM-v0.0.1 && python -c "
from backend.app.main import app
from backend.app.models.generated_file import GeneratedFile, FormatTemplate
from backend.app.services.generated_file_service import GeneratedFileService
from backend.app.services.file_agent import generate_file
print('All imports OK')
"
```

- [ ] **Step 2: 验证数据库表创建**

```bash
cd D:/GuankuLLM-v0.0.1 && python -c "
from backend.app.database import create_db_and_tables
create_db_and_tables()
print('Database tables created OK')
"
```

- [ ] **Step 3: 验证前端 TypeScript 编译**

```bash
cd D:/GuankuLLM-v0.0.1/frontend && npx tsc --noEmit 2>&1 | head -30
```

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "chore: final verification for generated files module"
```

---

## 实施顺序总结

建议按 Task 1→11 顺序执行，每个 Task 完成后再开始下一个。

**阶段一: 后端基础 (Task 1-3)**
模型 → 配置 → Hermes Agent 封装

**阶段二: 后端逻辑 (Task 4-6)**
业务服务 → API 路由 → 自动保存钩子

**阶段三: 前端 (Task 7-10)**
下载弹窗 → 用户页面 → 管理页面 → 菜单/路由

**阶段四: 验证 (Task 11)**
全面交叉检查
