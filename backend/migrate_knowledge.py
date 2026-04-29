import sqlite3
import os

# Calculate Project Root (d:\GuankuLLM-v0.0.1)
# config.py is in backend/app/core/
# ../../../ gives us the root directory
# Same logic as config.py to ensure we hit the right DB
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")

print(f"Migrating database at: {DB_PATH}")

if not os.path.exists(DB_PATH):
    print("Database file not found!")
    exit(1)

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

try:
    # Add parsed_content column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN parsed_content TEXT")
        print("Added parsed_content column")
    except sqlite3.OperationalError as e:
        print(f"parsed_content column might already exist: {e}")

    # Add project_id column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN project_id INTEGER REFERENCES project(id)")
        print("Added project_id column")
    except sqlite3.OperationalError as e:
        print(f"project_id column might already exist: {e}")

    # Add meta_info column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN meta_info TEXT")
        print("Added meta_info column")
    except sqlite3.OperationalError as e:
        print(f"meta_info column might already exist: {e}")

    # Add task_node column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN task_node TEXT")
        print("Added task_node column")
    except sqlite3.OperationalError as e:
        print(f"task_node column might already exist: {e}")

    # Add is_manual column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN is_manual BOOLEAN DEFAULT 0")
        print("Added is_manual column")
    except sqlite3.OperationalError as e:
        print(f"is_manual column might already exist: {e}")

    # Add source column
    try:
        cursor.execute("ALTER TABLE knowledgeitem ADD COLUMN source TEXT DEFAULT 'File'")
        print("Added source column")
    except sqlite3.OperationalError as e:
        print(f"source column might already exist: {e}")

    conn.commit()
    print("Migration successful")
except Exception as e:
    print(f"Migration failed: {e}")
finally:
    conn.close()
