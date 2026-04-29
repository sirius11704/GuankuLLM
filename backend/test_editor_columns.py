from sqlmodel import Session, select, create_engine
from app.models.editor import EditorDocument
from app.core.config import settings
import os

print(f"Settings DB URL: {settings.DATABASE_URL}")

engine = create_engine(settings.DATABASE_URL)

def test_editor_columns():
    print(f"Testing connection to {settings.DATABASE_URL}")
    try:
        with Session(engine) as session:
            # Try to select the new columns specifically
            # Note: We can't select columns directly by attribute in some SQLModel versions if they are not in DB, 
            # but here we just want to see if the model definition matches DB schema without error.
            
            # Insert a dummy document with new fields
            doc = EditorDocument(
                project_id=1,
                module_type="Test",
                title="Test Doc",
                content="Test Content",
                sender="Test Sender",
                receiver="Test Receiver",
                status="Draft"
            )
            # We don't commit to avoid polluting DB, but adding to session might trigger validation
            # Actually, let's try to query. If columns are missing in DB, select * will fail or select specific column will fail.
            
            statement = select(EditorDocument).limit(1)
            results = session.exec(statement).all()
            print("Successfully queried EditorDocument table.")
            
            # Check if columns are in the cursor description (if we had a raw cursor)
            # Or just check if we can filter by them
            try:
                stmt = select(EditorDocument).where(EditorDocument.sender == "Test")
                session.exec(stmt)
                print("Successfully filtered by 'sender'.")
            except Exception as e:
                print(f"Failed to filter by sender: {e}")

            try:
                stmt = select(EditorDocument).where(EditorDocument.receiver == "Test")
                session.exec(stmt)
                print("Successfully filtered by 'receiver'.")
            except Exception as e:
                print(f"Failed to filter by receiver: {e}")
                
            try:
                stmt = select(EditorDocument).where(EditorDocument.doc_date == None)
                session.exec(stmt)
                print("Successfully filtered by 'doc_date'.")
            except Exception as e:
                print(f"Failed to filter by doc_date: {e}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_editor_columns()
