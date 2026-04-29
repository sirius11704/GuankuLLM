from sqlmodel import Session, select, create_engine
from app.models.project import PersonnelPlanItem
from app.core.config import settings
import os

# Override DB URL to be absolute to avoid CWD ambiguity
# But we want to test what the app uses.
# The app uses settings.DATABASE_URL
print(f"Settings DB URL: {settings.DATABASE_URL}")

engine = create_engine(settings.DATABASE_URL)

def test_column():
    print(f"Testing connection to {settings.DATABASE_URL}")
    try:
        with Session(engine) as session:
            # Try to select the column specifically
            statement = select(PersonnelPlanItem.actual_user_id).limit(1)
            results = session.exec(statement).all()
            print("Successfully queried actual_user_id.")
            
            # Try to select all
            statement = select(PersonnelPlanItem).limit(1)
            results = session.exec(statement).all()
            print(f"Successfully queried objects: {len(results)}")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_column()
