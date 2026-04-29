import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "consulting.db")

def migrate():
    print(f"Migrating database at {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='personnelassignment'")
        if not cursor.fetchone():
            print("Creating table 'personnelassignment'...")
            cursor.execute("""
            CREATE TABLE personnelassignment (
                personnel_plan_item_id INTEGER NOT NULL, 
                user_id INTEGER NOT NULL, 
                PRIMARY KEY (personnel_plan_item_id, user_id), 
                FOREIGN KEY(personnel_plan_item_id) REFERENCES personnelplanitem (id), 
                FOREIGN KEY(user_id) REFERENCES user (id)
            )
            """)
            print("Table created.")
        else:
            print("Table 'personnelassignment' already exists.")
            
        conn.commit()
        print("Migration successful.")
            
    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
