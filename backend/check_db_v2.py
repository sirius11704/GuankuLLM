import sqlite3
import os

# Database path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")

def check_db():
    print(f"Checking database at: {DB_PATH}")
    if not os.path.exists(DB_PATH):
        print("Database file NOT found!")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Check tables
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"Tables found: {tables}")
        
        if "participatingunit" in tables:
            print("Table 'participatingunit' exists.")
            cursor.execute("PRAGMA table_info(participatingunit)")
            columns = [info[1] for info in cursor.fetchall()]
            print(f"Columns in 'participatingunit': {columns}")
        else:
            print("Table 'participatingunit' DOES NOT exist.")

        if "contract" in tables:
            print("Table 'contract' exists.")
        else:
            print("Table 'contract' DOES NOT exist.")
            
    except Exception as e:
        print(f"Error checking DB: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    check_db()
