import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consulting.db")

def check_table():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='participatingunit'")
        if cursor.fetchone():
            print("Table 'participatingunit' exists.")
            cursor.execute("PRAGMA table_info(participatingunit)")
            columns = [info[1] for info in cursor.fetchall()]
            print(f"Columns: {columns}")
        else:
            print("Table 'participatingunit' does NOT exist.")
            
    except Exception as e:
        print(f"Error: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    check_table()
