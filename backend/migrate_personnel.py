import sqlite3
import os

# Database path - using absolute path to be sure
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consulting.db")

def migrate():
    print(f"Migrating database at {DB_PATH}")
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='personnelplanitem'")
        if not cursor.fetchone():
            print("Table 'personnelplanitem' does not exist.")
            return

        # Get existing columns
        cursor.execute("PRAGMA table_info(personnelplanitem)")
        columns = [info[1] for info in cursor.fetchall()]
        print(f"Existing columns: {columns}")
        
        # Add actual_user_id if missing
        if "actual_user_id" not in columns:
            print("Adding 'actual_user_id' column...")
            cursor.execute("ALTER TABLE personnelplanitem ADD COLUMN actual_user_id INTEGER")
            print("Added 'actual_user_id'.")
        else:
            print("'actual_user_id' column already exists.")
            
        # Add actual_user_name if missing
        if "actual_user_name" not in columns:
            print("Adding 'actual_user_name' column...")
            cursor.execute("ALTER TABLE personnelplanitem ADD COLUMN actual_user_name TEXT")
            print("Added 'actual_user_name'.")
        else:
            print("'actual_user_name' column already exists.")

        conn.commit()
        print("Migration successful.")
            
    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
