import os
import subprocess
import PyPDF2
from docx import Document
import pandas as pd
from typing import Optional

def extract_text_from_file(file_path: str) -> Optional[str]:
    ext = os.path.splitext(file_path)[1].lower()

    try:
        if ext == ".pdf":
            return extract_text_from_pdf(file_path)
        elif ext == ".docx":
            return extract_text_from_docx(file_path)
        elif ext == ".doc":
            return extract_text_from_doc(file_path)
        elif ext in [".xlsx", ".xls", ".csv"]:
            return extract_text_from_excel(file_path)
        elif ext == ".txt":
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        elif ext in (".html", ".htm"):
            return extract_text_from_html(file_path)
        elif ext in (".pptx", ".ppt"):
            return extract_text_from_pptx(file_path)
        else:
            return None
    except Exception as e:
        print(f"Error parsing file {file_path}: {e}")
        return None

def extract_text_from_pdf(file_path: str) -> str:
    text = ""
    with open(file_path, "rb") as f:
        reader = PyPDF2.PdfReader(f)
        for page in reader.pages:
            text += page.extract_text() + "\n"
    return text

def extract_text_from_docx(file_path: str) -> str:
    """Extract text from .docx (Office Open XML)."""
    doc = Document(file_path)
    text = []
    for para in doc.paragraphs:
        text.append(para.text)
    return "\n".join(text)

def extract_text_from_doc(file_path: str) -> str:
    """Extract text from .doc (legacy binary OLE or disguised .docx)."""
    # Try 1: python-docx (many .doc files are actually .docx format)
    try:
        doc = Document(file_path)
        text = [p.text for p in doc.paragraphs]
        if text and any(len(t) > 3 for t in text):
            return "\n".join(text)
    except Exception:
        pass
    # Try 2: antiword
    try:
        result = subprocess.run(
            ["antiword", "-w", "0", file_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"antiword failed: {e}")
    # Try 3: olefile raw text extraction
    try:
        import olefile, re
        ole = olefile.OleFileIO(file_path)
        text_parts = []
        for stream in ["1Table", "0Table", "WordDocument"]:
            if ole.exists(stream):
                data = ole.openstream(stream).read()
                chars = [chr(b) for b in data if 32 <= b < 127 or b in (10, 13)]
                raw = "".join(chars)
                words = re.findall(r"[A-Za-z一-鿿　-〿＀-￯]{3,}", raw)
                if words:
                    text_parts.append(" ".join(words[:5000]))
        ole.close()
        if text_parts:
            return "\n".join(text_parts)
    except Exception:
        pass
    return "(旧版 .doc 文件无法提取文字，请转换为 .docx 后重新上传)"

def extract_text_from_excel(file_path: str) -> str:
    if file_path.endswith(".csv"):
        df = pd.read_csv(file_path)
    else:
        df = pd.read_excel(file_path)
    return df.to_string()


def extract_text_from_pptx(file_path: str) -> str:
    """从 PPTX 提取文本 + 格式诊断报告。执行秘书用于理解文件内容和排版问题。"""
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu

    prs = Presentation(file_path)
    slide_w = prs.slide_width   # in EMU
    slide_h = prs.slide_height

    report: list[str] = []
    report.append("=" * 60)
    report.append(f"PPT 格式诊断报告 | 共 {len(prs.slides)} 页")
    report.append(f"幻灯片尺寸: {Emu(slide_w).inches:.1f}\" x {Emu(slide_h).inches:.1f}\"")
    report.append("=" * 60)

    overflow_issues: list[str] = []
    small_text_issues: list[str] = []

    for i, slide in enumerate(prs.slides, 1):
        slide_text: list[str] = []
        shapes_info: list[str] = []

        for shape in slide.shapes:
            left = shape.left
            top = shape.top
            w = shape.width
            h = shape.height
            left_in = Emu(left).inches if left else 0
            top_in = Emu(top).inches if top else 0
            w_in = Emu(w).inches if w else 0
            h_in = Emu(h).inches if h else 0

            # 检测出框
            edge_right = left + w
            edge_bottom = top + h
            if edge_right > slide_w + 50000:
                overflow_issues.append(
                    f"页{i} \"{shape.name}\" 右侧出框 {Emu(edge_right-slide_w).inches:.1f}\""
                )
            if edge_bottom > slide_h + 50000:
                overflow_issues.append(
                    f"页{i} \"{shape.name}\" 底部出框 {Emu(edge_bottom-slide_h).inches:.1f}\""
                )

            # 提取文本
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    txt = para.text.strip()
                    if not txt:
                        continue
                    for run in para.runs:
                        size_pt = run.font.size
                        if size_pt:
                            pt_val = size_pt / 12700  # EMU → pt
                            if pt_val < 10:
                                small_text_issues.append(
                                    f"页{i} \"{shape.name}\" 字号 {pt_val:.0f}pt 过小: \"{run.text[:40]}\""
                                )
                    slide_text.append(txt)

            pos_desc = f"  [{shape.name}] pos=({left_in:.1f}\",{top_in:.1f}\") size=({w_in:.1f}\"x{h_in:.1f}\")"
            if shape.has_text_frame:
                txt_preview = shape.text_frame.text[:60].replace("\n", " ")
                pos_desc += f" text=\"{txt_preview}\""
            shapes_info.append(pos_desc)

        report.append(f"\n--- 第{i}页 ---")
        if slide_text:
            report.append("\n".join(slide_text))
        report.append(f"\n[形状布局]")
        report.append("\n".join(shapes_info))

    # 问题汇总
    report.append(f"\n{'='*60}")
    report.append("【格式问题汇总】")
    if overflow_issues:
        report.append(f"出框问题 ({len(overflow_issues)}处):")
        for issue in overflow_issues:
            report.append(f"  ⚠ {issue}")
    if small_text_issues:
        report.append(f"字号过小 ({len(small_text_issues)}处):")
        for issue in small_text_issues[:10]:
            report.append(f"  ⚠ {issue}")
    if not overflow_issues and not small_text_issues:
        report.append("  (未检测到明显的排版问题)")
    report.append(f"{'='*60}")

    return "\n".join(report)
    """从 HTML 文件提取纯文本内容。使用内置 html.parser，无外部依赖。"""
    from html.parser import HTMLParser

    class _TextExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self._lines: list[str] = []
            self._skip_tags: set[str] = {"script", "style", "noscript", "head"}
            self._current_tag: str = ""
            self._tag_stack: list[str] = []

        def handle_starttag(self, tag, attrs):
            self._tag_stack.append(tag)

        def handle_endtag(self, tag):
            if self._tag_stack and self._tag_stack[-1] == tag:
                self._tag_stack.pop()
            # 块级元素后换行
            if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
                        "br", "hr", "section", "article", "header", "footer", "blockquote"):
                self._lines.append("")
            if tag in ("td", "th"):
                self._lines.append("\t")

        def handle_data(self, data):
            if any(t in self._tag_stack for t in ("script", "style", "noscript")):
                return
            text = data.strip()
            if text:
                self._lines.append(text)

    with open(file_path, "r", encoding="utf-8") as f:
        html = f.read()

    extractor = _TextExtractor()
    extractor.feed(html)

    result = "\n".join(extractor._lines)
    # 压缩过多的空行
    import re
    result = re.sub(r"\n{4,}", "\n\n\n", result)
    return result.strip()
