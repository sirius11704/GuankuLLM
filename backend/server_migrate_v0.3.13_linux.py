import os
import sqlite3
from typing import Dict, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")

def table_exists(cursor: sqlite3.Cursor, table: str) -> bool:
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cursor.fetchone() is not None

def get_existing_columns(cursor: sqlite3.Cursor, table: str):
    cursor.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cursor.fetchall()}

def add_columns(cursor: sqlite3.Cursor, table: str, columns: Dict[str, str]):
    existing = get_existing_columns(cursor, table)
    for col, col_def in columns.items():
        if col in existing:
            continue
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"DB not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        if table_exists(cursor, "project"):
            add_columns(cursor, "project", {
                "contract_field": "TEXT",
            })

        if table_exists(cursor, "editordocument"):
            add_columns(cursor, "editordocument", {
                "created_at": "TEXT",
                "updated_at": "TEXT",
                "sub_type": "TEXT",
                "target_audience": "TEXT",
                "sender": "TEXT",
                "receiver": "TEXT",
                "doc_date": "TEXT",
            })

        if table_exists(cursor, "contract"):
            add_columns(cursor, "contract", {
                "created_at": "TEXT",
                "service_content": "TEXT",
                "sign_date": "TEXT",
                "management_type": "TEXT",
                "contact_person": "TEXT",
                "contact_info": "TEXT",
                "paid_amount": "REAL DEFAULT 0.0",
                "unpaid_amount": "REAL DEFAULT 0.0",
                "file_path": "TEXT",
                "payment_nodes_json": "TEXT DEFAULT '[]'",
            })

        if table_exists(cursor, "riskrecord"):
            add_columns(cursor, "riskrecord", {
                "created_at": "TEXT",
                "analysis_content": "TEXT",
                "suggestion": "TEXT",
                "engineer_response": "TEXT",
                "responder_id": "INTEGER",
                "response_date": "TEXT",
                "trigger_count": "INTEGER DEFAULT 0",
                "status": "TEXT DEFAULT 'Active'",
                "category": "TEXT DEFAULT 'Warning'",
            })

        if table_exists(cursor, "knowledgeitem"):
            add_columns(cursor, "knowledgeitem", {
                "upload_date": "TEXT",
                "parsed_content": "TEXT",
                "project_id": "INTEGER",
                "meta_info": "TEXT",
                "task_node": "TEXT",
                "is_manual": "INTEGER DEFAULT 0",
                "source": "TEXT DEFAULT 'File'",
            })

        if table_exists(cursor, "task"):
            add_columns(cursor, "task", {
                "is_completed": "INTEGER DEFAULT 0",
                "predecessor_ids": "TEXT",
                "assignee_name": "TEXT",
                "actual_start_time": "TEXT",
                "actual_end_time": "TEXT",
            })

        if table_exists(cursor, "worklog"):
            add_columns(cursor, "worklog", {
                "status": "TEXT DEFAULT 'Submitted'",
                "rejection_reason": "TEXT",
                "score": "INTEGER",
                "feedback": "TEXT",
                "suggestions": "TEXT",
            })

        if table_exists(cursor, "assistantjob"):
            add_columns(cursor, "assistantjob", {
                "updated_at": "TEXT",
                "history_json": "TEXT DEFAULT '[]'",
                "result": "TEXT",
                "error": "TEXT",
            })

        conn.commit()
        print("Migration done.")
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
