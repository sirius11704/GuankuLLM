
import sqlite3
import os

def migrate_db():
    db_path = r"d:\GuankuLLM-v0.0.1\consulting_v2.db"
    
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Check if columns exist in editor_document table
        cursor.execute("PRAGMA table_info(editordocument)")
        columns = [info[1] for info in cursor.fetchall()]
        
        # Add 'sender' column
        if 'sender' not in columns:
            print("Adding 'sender' column...")
            cursor.execute("ALTER TABLE editordocument ADD COLUMN sender VARCHAR")
            
        # Add 'receiver' column
        if 'receiver' not in columns:
            print("Adding 'receiver' column...")
            cursor.execute("ALTER TABLE editordocument ADD COLUMN receiver VARCHAR")
            
        # Add 'doc_date' column
        if 'doc_date' not in columns:
            print("Adding 'doc_date' column...")
            cursor.execute("ALTER TABLE editordocument ADD COLUMN doc_date DATETIME")
            
        conn.commit()
        print("Database migration completed successfully.")
        
    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_db()
