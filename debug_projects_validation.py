
import sys
import os
from sqlmodel import Session, select
from sqlalchemy.orm import selectinload

# Add backend to path
sys.path.append(os.path.join(os.getcwd(), "backend"))

from app.database import engine
from app.models.project import Project, ProjectRead

def debug_validate_projects():
    print("Connecting to DB...")
    with Session(engine) as session:
        print("Session created.")
        
        try:
            query = select(Project)
            query = query.options(selectinload(Project.tasks))
            
            projects = session.exec(query).all()
            print(f"Found {len(projects)} projects.")
            
            for p in projects:
                print(f"Validating Project ID: {p.id}")
                try:
                    # Logic from api/projects.py
                    tasks = p.tasks
                    if tasks is None:
                        all_completed = False
                    else:
                        all_completed = all(t.is_completed or t.status == "Completed" for t in tasks) if tasks else False
                    
                    # Create dict
                    p_dict = p.dict()
                    p_dict['all_tasks_completed'] = all_completed
                    
                    # Validate
                    ProjectRead.validate(p_dict)
                    print("  Validation OK")
                    
                except Exception as e:
                    print(f"  Validation FAILED for project {p.id}: {e}")
                    # Print fields that might be issue
                    print(f"  Name: {p.name}, Location: {p.location}, Industry: {p.industry_type}")
                    
        except Exception as e:
            print(f"Critical Error: {e}")

if __name__ == "__main__":
    debug_validate_projects()
