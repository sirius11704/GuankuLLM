import sqlite3
import os
from passlib.context import CryptContext

# Config
# migrate_auth.py is in backend/
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
DB_PATH = os.path.join(PROJECT_ROOT, "consulting_v2.db")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password):
    return pwd_context.hash(password)

def migrate():
    print(f"Migrating database at {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Check if hashed_password column exists
    try:
        cursor.execute("SELECT hashed_password FROM user LIMIT 1")
    except sqlite3.OperationalError:
        print("Adding hashed_password column...")
        cursor.execute("ALTER TABLE user ADD COLUMN hashed_password VARCHAR")
    
    # 2. Ensure admin exists and has correct password
    # Check if admin exists
    cursor.execute("SELECT id FROM user WHERE username = 'admin'")
    admin = cursor.fetchone()
    
    admin_hash = get_password_hash("admin")
    
    if admin:
        print("Updating admin password...")
        cursor.execute("UPDATE user SET hashed_password = ? WHERE username = 'admin'", (admin_hash,))
    else:
        print("Creating admin user...")
        # We need to fill other required fields.
        # User model: username, full_name, role, email, phone, is_active, ...
        # Based on schema we saw earlier.
        cursor.execute("""
            INSERT INTO user (username, full_name, role, email, is_active, hashed_password, permissions_json, years_of_experience)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ("admin", "System Administrator", "Administrator", "admin@example.com", 1, admin_hash, "[]", 0))
        
    conn.commit()
    conn.close()
    print("Migration completed.")

if __name__ == "__main__":
    migrate()
