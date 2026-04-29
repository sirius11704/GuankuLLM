import sqlite3
import os
import sys

# Database path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")

print(f"--- Starting Server DB Fix ---")
print(f"Script Location: {os.path.abspath(__file__)}")
print(f"Project Root: {ROOT_DIR}")
print(f"Target DB Path: {DB_PATH}")

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"ERROR: Database not found at {DB_PATH}")
        print("Please ensure you are in the /var/www/GuankuLLM directory and consulting_v2.db exists.")
        # Try to list files in root to help debug
        try:
            print(f"Files in {ROOT_DIR}: {os.listdir(ROOT_DIR)}")
        except Exception as e:
            print(f"Could not list directory: {e}")
        return

    print(f"Database found. Connecting...")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # 1. Migrate 'project' table
        print("Checking 'project' table schema...")
        cursor.execute("PRAGMA table_info(project)")
        columns_info = cursor.fetchall()
        existing_columns = [info[1] for info in columns_info]
        print(f"Existing columns in project: {existing_columns}")

        new_columns = {
            "project_type": "TEXT",
            "overview": "TEXT",
            "country_code": "TEXT",
            "construction_unit_name": "TEXT",
            "construction_unit_credit_code": "TEXT",
            "construction_unit_type": "TEXT",
            "construction_unit_address": "TEXT",
            "construction_unit_manager": "TEXT",
            "construction_unit_manager_contact": "TEXT",
            "approval_department": "TEXT",
            "approval_file_path": "TEXT",
            "investment_scale": "REAL",
            "investment_source": "TEXT",
            "contract_amount": "REAL",
            "fund_approval_file_path": "TEXT",
            "planning_permit_file_path": "TEXT",
            "construction_permit_file_path": "TEXT",
            "contract_field": "TEXT"
        }

        for col_name, col_type in new_columns.items():
            if col_name not in existing_columns:
                print(f"Adding column: {col_name} ({col_type})")
                try:
                    cursor.execute(f"ALTER TABLE project ADD COLUMN {col_name} {col_type}")
                    print(f"Successfully added {col_name}")
                except Exception as e:
                    print(f"Error adding {col_name}: {e}")
            else:
                print(f"Column '{col_name}' already exists.")

        # 2. Create 'participatingunit' table if not exists
        print("\nChecking 'participatingunit' table...")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='participatingunit'")
        if not cursor.fetchone():
            print("Creating 'participatingunit' table...")
            cursor.execute("""
                CREATE TABLE participatingunit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    service_content TEXT,
                    contact_person TEXT,
                    contact_info TEXT,
                    contract_file_path TEXT,
                    FOREIGN KEY (project_id) REFERENCES project (id)
                )
            """)
            print("Table 'participatingunit' created.")
        else:
            print("Table 'participatingunit' already exists.")
            
        conn.commit()
        print("\nMigration completed successfully.")
            
    except Exception as e:
        print(f"\nMigration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
