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

from sqlmodel import Session

from app.core.config import settings
from app.models.user import User
from app.services import lobster_client

logger = logging.getLogger(__name__)

FILE_AGENT_NAME = "file_formatter"
SUGGEST_TIMEOUT = 120.0   # 格式建议：120s（需调用LLM生成JSON规范）
GENERATE_TIMEOUT = 300.0  # 文件生成：300s（需编写+执行Python代码生成docx/xlsx/ppt）


def suggest_format(
    name: str,
    file_type: str,
    scenario_description: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> dict:
    """
    调用 Hermes file_formatter Agent 获取格式建议。

    Args:
        name: 格式名称，如"工程建设可行性研究报告格式"
        file_type: 文件类型 "docx" | "ppt"
        scenario_description: 适用场景描述
        current_user: 当前用户（用于 token 记录）
        session: 数据库会话（用于 token 记录）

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
            current_user=current_user,
            session=session,
            usage_description=f"Hermes 格式建议 - {name}",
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
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    """
    调用 Hermes file_formatter Agent 生成格式化文件。

    Args:
        content_text: 文本内容
        file_type: 目标文件类型 "docx" | "xlsx" | "ppt"
        format_config: 格式配置 JSON（docx/ppt 需要，xlsx 可选）
        output_filename: 输出文件名（不含扩展名），为 None 时自动生成
        user_id: 用户 ID，用于确定存储子目录
        current_user: 当前用户（用于 token 记录）
        session: 数据库会话（用于 token 记录）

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
   - ppt → 【禁止写 Python 代码！】请使用 dashi-ppt 技能生成 PPT（见 MCP_HINT_SECRETARY 指令）
   - ppt → 仅读取内容可用：from pptx import Presentation（只读，不生成）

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
            current_user=current_user,
            session=session,
            usage_description=f"Hermes 文件生成 - {file_type}",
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
