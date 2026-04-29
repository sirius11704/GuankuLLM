
import sys
import os
from sqlmodel import Session, select
from sqlalchemy.orm import selectinload

# Add backend to path
sys.path.append(os.path.join(os.getcwd(), "backend"))

from app.database import engine
from app.models.project import Project, Task
from app.models.user import User

def debug_read_projects():
    print("Connecting to DB...")
    with Session(engine) as session:
        print("Session created.")
        
        # Mock current user (Admin)
        admin_user = session.exec(select(User).where(User.role == "Administrator")).first()
        if not admin_user:
            # Fallback if no admin, get any user
            admin_user = session.exec(select(User)).first()
            
        print(f"Current User: {admin_user.username if admin_user else 'None'}")
        
        try:
            query = select(Project)
            # Admin sees all
            
            # Add eager load
            query = query.options(selectinload(Project.tasks))
            
            projects = session.exec(query.offset(0).limit(100)).all()
            print(f"Found {len(projects)} projects.")
            
            results = []
            for p in projects:
                print(f"Processing Project ID: {p.id}")
                try:
                    # Logic from api/projects.py
                    # We need ProjectRead schema but let's just test logic
                    
                    tasks = p.tasks
                    print(f"  Tasks count: {len(tasks) if tasks else 'None'}")
                    
                    if tasks is None:
                        all_completed = False
                    else:
                        all_completed = all(t.is_completed or t.status == "Completed" for t in tasks) if tasks else False
                    
                    print(f"  All completed: {all_completed}")
                    
                except Exception as e:
                    print(f"  Error processing project {p.id}: {e}")
                    import traceback
                    traceback.print_exc()
                    
        except Exception as e:
            print(f"Critical Error in query: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    debug_read_projects()
