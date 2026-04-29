import sqlite3
import os

# Database path
DB_PATH = "d:\\GuankuLLM-v0.0.1\\consulting.db"

def migrate_tasks():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Migrate 'task' table
        print("Checking 'task' table schema...")
        cursor.execute("PRAGMA table_info(task)")
        columns_info = cursor.fetchall()
        existing_columns = [info[1] for info in columns_info]
        
        new_columns = {
            "is_completed": "BOOLEAN", # SQLite uses INTEGER for BOOLEAN usually, but BOOLEAN works in declaration
            "predecessor_ids": "TEXT"
        }
        
        for col_name, col_type in new_columns.items():
            if col_name not in existing_columns:
                print(f"Adding column '{col_name}' ({col_type}) to 'task' table...")
                try:
                    cursor.execute(f"ALTER TABLE task ADD COLUMN {col_name} {col_type}")
                    print(f"Successfully added {col_name}")
                except Exception as e:
                    print(f"Error adding {col_name}: {e}")
            else:
                print(f"Column '{col_name}' already exists.")
            
        conn.commit()
        print("\nTask table migration completed successfully.")
            
    except Exception as e:
        print(f"\nMigration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_tasks()
