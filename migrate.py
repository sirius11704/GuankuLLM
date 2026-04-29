import sqlite3
import os

db_path = r'D:\GuankuLLM-v0.0.1\consulting_v2.db'
if not os.path.exists(db_path):
    print("DB not found at", db_path)
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

tables = cursor.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
print("Tables:", tables)

try:
    cursor.execute("ALTER TABLE worklog ADD COLUMN ai_suggested_hours FLOAT;")
    print("Added ai_suggested_hours")
except Exception as e:
    print(e)

try:
    cursor.execute("ALTER TABLE worklog ADD COLUMN pm_approval_remarks VARCHAR;")
    print("Added pm_approval_remarks")
except Exception as e:
    print(e)

conn.commit()
conn.close()
