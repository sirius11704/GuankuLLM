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
