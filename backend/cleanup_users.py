import sqlite3
import os

# Config
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "consulting_v2.db")

def cleanup_users():
    print(f"Cleaning up users at {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Keep only admin
    cursor.execute("DELETE FROM user WHERE username != 'admin'")
    deleted_count = cursor.rowcount
    print(f"Deleted {deleted_count} non-admin users.")
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    cleanup_users()
