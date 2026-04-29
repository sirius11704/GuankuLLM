import sqlite3
import os

# Database path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # 1. Migrate 'project' table
        print("Checking 'project' table schema...")
        cursor.execute("PRAGMA table_info(project)")
        columns_info = cursor.fetchall()
        existing_columns = [info[1] for info in columns_info]
        
        # Map of new columns to add: name -> type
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
            "contract_field": "TEXT",
            "fund_approval_file_path": "TEXT",
            "planning_permit_file_path": "TEXT",
            "construction_permit_file_path": "TEXT"
        }
        
        for col_name, col_type in new_columns.items():
            if col_name not in existing_columns:
                print(f"Adding column '{col_name}' ({col_type}) to 'project' table...")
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
