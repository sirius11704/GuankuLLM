import sys
import os

# Add backend to path
sys.path.append(os.path.join(os.getcwd(), 'backend'))

from sqlmodel import SQLModel, create_engine
from app.core.config import settings
from app.models.evaluation import PostEvaluation

def migrate():
    print(f"Database URL: {settings.DATABASE_URL}")
    engine = create_engine(settings.DATABASE_URL)
    print("Creating tables...")
    SQLModel.metadata.create_all(engine)
    print("Done.")

if __name__ == "__main__":
    migrate()
