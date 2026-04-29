import sqlite3
import os

DB_PATH = "consulting_v2.db"

def migrate_risk_video():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='videoriskframe'")
        if not cursor.fetchone():
            print("Table videoriskframe does not exist. It will be created by SQLModel on startup if not present, but we might need to force create or alter if it exists with old schema.")
            return

        # Check columns
        cursor.execute("PRAGMA table_info(videoriskframe)")
        columns = [info[1] for info in cursor.fetchall()]
        
        if 'risk_level' not in columns:
            print("Adding risk_level column...")
            cursor.execute("ALTER TABLE videoriskframe ADD COLUMN risk_level VARCHAR")
            
        if 'suggestion' not in columns:
            print("Adding suggestion column...")
            cursor.execute("ALTER TABLE videoriskframe ADD COLUMN suggestion VARCHAR")
            
        conn.commit()
        print("Migration successful.")
        
    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_risk_video()
