import os
import sqlite3


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")


RISK_COLUMNS = {
    "approval_status": "TEXT DEFAULT 'Pending'",
    "approval_comment": "TEXT",
    "approval_date": "DATETIME",
    "initial_reported_at": "DATETIME",
    "closed_at": "DATETIME",
}


def migrate_risk_workflow():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='riskrecord'")
        if not cursor.fetchone():
            print("Table riskrecord does not exist. It will be created by SQLModel on startup.")
            return

        cursor.execute("PRAGMA table_info(riskrecord)")
        existing_columns = [info[1] for info in cursor.fetchall()]

        for column_name, column_def in RISK_COLUMNS.items():
            if column_name not in existing_columns:
                print(f"Adding column '{column_name}' to 'riskrecord' table...")
                cursor.execute(f"ALTER TABLE riskrecord ADD COLUMN {column_name} {column_def}")
            else:
                print(f"Column '{column_name}' already exists.")

        conn.commit()
        print("Risk workflow migration successful.")
    except Exception as exc:
        conn.rollback()
        print(f"Risk workflow migration failed: {exc}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate_risk_workflow()
