import requests
import json
from datetime import datetime

# Config
BASE_URL = "http://localhost:8000/api/v1"
# Assuming project ID 1 exists (from previous tests)
PROJECT_ID = 1

def get_token():
    print("Logging in...")
    try:
        resp = requests.post(f"{BASE_URL}/auth/login", data={
            "username": "admin",
            "password": "admin"
        })
        if resp.status_code == 200:
            return resp.json()["access_token"]
        else:
            print(f"Login failed: {resp.text}")
            return None
    except Exception as e:
        print(f"Login error: {e}")
        return None

def test_create_document():
    token = get_token()
    if not token:
        return
        
    print(f"Testing Create Document on {BASE_URL}...")
    headers = {"Authorization": f"Bearer {token}"}
    
    # Payload matching what frontend sends
    # Note: Frontend sends content as a JSON string of the structure
    structure_mock = [{"id": "1", "title": "Test Section", "type": "rich_text", "content": "Test Content"}]
    content_str = json.dumps(structure_mock)
    
    payload = {
        "project_id": PROJECT_ID,
        "module_type": "Feasibility",
        "sub_type": "Simple",
        "title": "Test Report - Simple",
        "content": content_str,
        "status": "Draft"
        # sender, receiver, doc_date are optional and omitted
    }
    
    try:
        response = requests.post(f"{BASE_URL}/editor/documents", json=payload, headers=headers)
        
        print(f"Status Code: {response.status_code}")
        if response.status_code == 200:
            print("Success!")
            print(response.json())
        else:
            print("Failed!")
            print(response.text)
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_create_document()
