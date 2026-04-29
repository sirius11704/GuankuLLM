import requests
import json

BASE_URL = "http://localhost:8000/api/v1"

def test_create_document():
    # Login first to get token (assuming I can or mock it, but I'll try without if I can't)
    # Actually, I need a token.
    # I'll just use the backend code directly to test Pydantic model validation.
    pass

if __name__ == "__main__":
    import sys
    import os
    sys.path.append(os.path.join(os.getcwd(), "backend"))
    
    from app.models.editor import EditorDocumentCreate
    from pydantic import ValidationError
    
    payload = {
        "project_id": 1,
        "module_type": "Summary",
        "sub_type": "Standard",
        "title": "Test Project - Summary",
        "content": "[]",
        "status": "Draft"
    }
    
    print("Testing payload:", payload)
    
    try:
        doc = EditorDocumentCreate(**payload)
        print("Validation Successful!")
        print(doc)
    except ValidationError as e:
        print("Validation Failed!")
        print(e)
