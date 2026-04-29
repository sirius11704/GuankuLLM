import sys
import os

# Add current dir to path to find 'app' module
sys.path.append(os.getcwd())

from sqlmodel import Session, select
from app.database import engine
from app.models.user import User, UserRole
from app.core.security import get_password_hash

def reset_admin():
    print("Connecting to database...")
    try:
        with Session(engine) as session:
            # Try to find admin by username
            user = session.exec(select(User).where(User.username == "admin")).first()
            
            if not user:
                print("Admin user 'admin' not found. Creating a new one...")
                user = User(
                    username="admin",
                    full_name="System Administrator",
                    role=UserRole.ADMIN,
                    email="admin@example.com",
                    hashed_password=get_password_hash("admin")
                )
                session.add(user)
                action = "created"
            else:
                print(f"Found existing admin user: {user.username}")
                # Reset password
                user.hashed_password = get_password_hash("admin")
                session.add(user)
                action = "reset"
            
            session.commit()
            print(f"Success! Admin password has been {action} to: admin")
            
    except Exception as e:
        print(f"Error occurred: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    reset_admin()
