import sqlite3
import os

# Database path
DB_PATH = "d:\\GuankuLLM-v0.0.1\\app.db"

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        print("Checking 'worklog' table schema...")
        cursor.execute("PRAGMA table_info(worklog)")
        columns_info = cursor.fetchall()
        existing_columns = [info[1] for info in columns_info]
        
        # Map of new columns to add: name -> type
        new_columns = {
            "status": "TEXT DEFAULT 'Submitted'",
            "rejection_reason": "TEXT",
            "score": "INTEGER",
            "feedback": "TEXT",
            "suggestions": "TEXT"
        }
        
        for col_name, col_def in new_columns.items():
            if col_name not in existing_columns:
                print(f"Adding column '{col_name}' to 'worklog' table...")
                try:
                    # For DEFAULT value, we need to extract type and default
                    # Simple split for this script
                    col_type = col_def
                    cursor.execute(f"ALTER TABLE worklog ADD COLUMN {col_name} {col_type}")
                    print(f"Successfully added {col_name}")
                except Exception as e:
                    print(f"Error adding {col_name}: {e}")
            else:
                print(f"Column '{col_name}' already exists.")
            
        conn.commit()
        print("\nMigration completed successfully.")
            
    except Exception as e:
        print(f"\nMigration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
