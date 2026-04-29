import argparse
import hashlib
import os
import re
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional, Tuple


def table_exists(cur: sqlite3.Cursor, name: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,))
    return cur.fetchone() is not None


def get_columns(cur: sqlite3.Cursor, table: str) -> List[str]:
    cur.execute(f"PRAGMA table_info({table})")
    return [r[1] for r in cur.fetchall()]


def normalize_title_from_path(path: str) -> str:
    base = os.path.basename(path)
    base = re.sub(r"^[0-9a-fA-F-]{8,}[_-]+", "", base)
    base = base.replace("_", " ").strip()
    return base or "未命名文件"


def sha1_file(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_knowledge_indexes(cur: sqlite3.Cursor) -> None:
    cur.execute("CREATE INDEX IF NOT EXISTS idx_knowledgeitem_file_path ON knowledgeitem(file_path)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_knowledgeitem_title ON knowledgeitem(title)")


def merge_knowledgeitem_from_source(
    target_conn: sqlite3.Connection,
    source_path: str,
    dry_run: bool,
) -> Tuple[int, int]:
    inserted = 0
    skipped = 0

    src_conn = sqlite3.connect(source_path)
    src_cur = src_conn.cursor()
    try:
        if not table_exists(src_cur, "knowledgeitem"):
            return (0, 0)

        tgt_cur = target_conn.cursor()
        if not table_exists(tgt_cur, "knowledgeitem"):
            raise RuntimeError("target knowledgeitem table not found")

        tgt_cols = set(get_columns(tgt_cur, "knowledgeitem"))
        src_cols = set(get_columns(src_cur, "knowledgeitem"))

        common_cols = [c for c in [
            "title", "category", "content_summary", "file_path", "tags",
            "upload_date", "parsed_content", "project_id", "meta_info",
            "task_node", "is_manual", "source"
        ] if c in tgt_cols and c in src_cols]

        if "file_path" not in common_cols or "title" not in common_cols:
            common_cols = [c for c in common_cols if c != "file_path" and c != "title"]

        if not common_cols:
            return (0, 0)

        src_cur.execute(f"SELECT {', '.join(common_cols)} FROM knowledgeitem")
        rows = src_cur.fetchall()

        for row in rows:
            row_map = dict(zip(common_cols, row))
            title = row_map.get("title")
            file_path = row_map.get("file_path")
            if not title and file_path:
                title = normalize_title_from_path(file_path)

            if "file_path" in tgt_cols and file_path:
                tgt_cur.execute("SELECT 1 FROM knowledgeitem WHERE file_path=? LIMIT 1", (file_path,))
                if tgt_cur.fetchone():
                    skipped += 1
                    continue

            insert_cols = []
            insert_vals = []
            for c in common_cols:
                if c == "title" and (row_map.get("title") is None) and title is not None:
                    insert_cols.append("title")
                    insert_vals.append(title)
                    continue
                insert_cols.append(c)
                insert_vals.append(row_map.get(c))

            if "title" in tgt_cols and "title" not in insert_cols and title is not None:
                insert_cols.append("title")
                insert_vals.append(title)

            if "upload_date" in tgt_cols and "upload_date" not in insert_cols:
                insert_cols.append("upload_date")
                insert_vals.append(datetime.now().isoformat())

            if not dry_run:
                placeholders = ",".join(["?"] * len(insert_cols))
                tgt_cur.execute(f"INSERT INTO knowledgeitem ({', '.join(insert_cols)}) VALUES ({placeholders})", insert_vals)
            inserted += 1

        if not dry_run:
            target_conn.commit()

        return (inserted, skipped)
    finally:
        src_conn.close()


def index_uploads_to_knowledge(
    target_conn: sqlite3.Connection,
    uploads_dir: str,
    dry_run: bool,
    include_ext: List[str],
    exclude_dirs: List[str],
    hash_dedupe: bool,
) -> Tuple[int, int]:
    inserted = 0
    skipped = 0
    cur = target_conn.cursor()
    if not table_exists(cur, "knowledgeitem"):
        raise RuntimeError("target knowledgeitem table not found")
    cols = set(get_columns(cur, "knowledgeitem"))
    if "file_path" not in cols or "title" not in cols:
        raise RuntimeError("knowledgeitem missing required columns")

    existing_paths = set()
    cur.execute("SELECT file_path FROM knowledgeitem WHERE file_path IS NOT NULL")
    for (p,) in cur.fetchall():
        existing_paths.add(p)

    existing_hashes = set()
    if hash_dedupe and "meta_info" in cols:
        cur.execute("SELECT meta_info FROM knowledgeitem WHERE meta_info IS NOT NULL")
        for (m,) in cur.fetchall():
            if not m:
                continue
            if isinstance(m, str) and m.startswith("sha1:"):
                existing_hashes.add(m[5:])

    for root, dirs, files in os.walk(uploads_dir):
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for fn in files:
            ext = os.path.splitext(fn)[1].lower()
            if ext not in include_ext:
                continue
            abs_path = os.path.join(root, fn)
            rel_path = abs_path
            if rel_path in existing_paths:
                skipped += 1
                continue

            meta_info = None
            if hash_dedupe and "meta_info" in cols:
                try:
                    h = sha1_file(abs_path)
                    if h in existing_hashes:
                        skipped += 1
                        continue
                    meta_info = f"sha1:{h}"
                except Exception:
                    meta_info = None

            title = normalize_title_from_path(fn)
            insert_cols = ["title", "category", "content_summary", "file_path", "upload_date", "is_manual", "source"]
            insert_vals = [title, "Policy", "待解析", rel_path, datetime.now().isoformat(), 0, "File"]

            if "tags" in cols:
                insert_cols.append("tags")
                insert_vals.append("")
            if "parsed_content" in cols:
                insert_cols.append("parsed_content")
                insert_vals.append("")
            if "meta_info" in cols:
                insert_cols.append("meta_info")
                insert_vals.append(meta_info or "")
            if "task_node" in cols:
                insert_cols.append("task_node")
                insert_vals.append("文件入库")
            if "project_id" in cols:
                insert_cols.append("project_id")
                insert_vals.append(None)

            if not dry_run:
                placeholders = ",".join(["?"] * len(insert_cols))
                cur.execute(f"INSERT INTO knowledgeitem ({', '.join(insert_cols)}) VALUES ({placeholders})", insert_vals)
            inserted += 1

    if not dry_run:
        target_conn.commit()
    return (inserted, skipped)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default="/root/consulting_v2.db")
    parser.add_argument("--sources", nargs="*", default=["/root/app.db", "/root/consulting.db", "/root/test_evaluation.db"])
    parser.add_argument("--uploads-dir", default="/root/uploads")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--hash-dedupe", action="store_true")
    args = parser.parse_args()

    if not os.path.exists(args.target):
        raise SystemExit(f"Target DB not found: {args.target}")

    conn = sqlite3.connect(args.target)
    try:
        cur = conn.cursor()
        if not table_exists(cur, "knowledgeitem"):
            raise SystemExit("Target DB has no knowledgeitem table")
        ensure_knowledge_indexes(cur)
        conn.commit()

        total_ins = 0
        total_skip = 0
        for src in args.sources:
            if not os.path.exists(src):
                continue
            ins, sk = merge_knowledgeitem_from_source(conn, src, args.dry_run)
            total_ins += ins
            total_skip += sk

        include_ext = [".pdf", ".doc", ".docx", ".txt", ".md"]
        exclude_dirs = ["frames", "videos", "__pycache__", ".git", "node_modules"]
        ins2, sk2 = index_uploads_to_knowledge(conn, args.uploads_dir, args.dry_run, include_ext, exclude_dirs, args.hash_dedupe)

        print(f"merge_from_dbs_inserted={total_ins} skipped={total_skip}")
        print(f"index_uploads_inserted={ins2} skipped={sk2}")
        if args.dry_run:
            print("dry_run=True: no changes committed")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

