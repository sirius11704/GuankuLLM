"""
生成适合上传到 GitHub 的源码 ZIP（剔除虚拟环境、node_modules、历史 zip、本地数据库等）。
用法（在项目根目录执行）:
  python scripts/prepare_github_upload.py
输出默认位于项目上一级目录: ../GuankuLLM-github-source-<时间戳>.zip
"""
from __future__ import annotations

import fnmatch
import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path

# 不进入的目录名（任一层级匹配即跳过整棵子树）
SKIP_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "deploy_package",
    "uploads",
    "temp_update_v0.3.10",
    "guanku_update_v0.3.14_guest_group",
    "htmlcov",
    ".eggs",
    "*.egg-info",
}

# 按文件名模式跳过（相对仓库根的路径，POSIX 风格）
SKIP_FILE_GLOBS = (
    "*.zip",
    "*.db",
    "*.pyc",
    "*.pyo",
    "*.spec",
    "DEPLOY_INSTRUCTIONS*.txt",
    "README_DEPLOY.txt",
    "source_code_for_copyright.txt",
    ".env",
    ".env.*",
)


def should_skip_dir(name: str) -> bool:
    if name in SKIP_DIR_NAMES:
        return True
    if name.endswith(".egg-info"):
        return True
    if name.startswith("temp_update_") or name.startswith("guanku_update_"):
        return True
    if name.startswith("root@"):
        return True
    return False


def should_skip_file(rel_posix: str) -> bool:
    base = os.path.basename(rel_posix)
    if base == ".env.example":
        return False
    if base.startswith(".env"):
        return True
    for pat in SKIP_FILE_GLOBS:
        if fnmatch.fnmatch(rel_posix.replace("\\", "/"), pat) or fnmatch.fnmatch(base, pat):
            return True
    return False


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    os.chdir(root)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_zip = root.parent / f"GuankuLLM-github-source-{stamp}.zip"

    added = 0
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not should_skip_dir(d)]
            rel_dir = os.path.relpath(dirpath, root)
            if rel_dir == ".":
                rel_dir = ""
            for name in filenames:
                abs_path = os.path.join(dirpath, name)
                rel_path = os.path.relpath(abs_path, root)
                rel_posix = rel_path.replace(os.sep, "/")
                if should_skip_file(rel_posix):
                    continue
                zf.write(abs_path, arcname=rel_posix)
                added += 1

    print(f"OK: 已写入 {out_zip} ，共打包 {added} 个文件。")
    print("提示: 该包不含 .venv / node_modules / 数据库 / 历史 zip；克隆后请按 README 自行安装依赖并构建前端。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
