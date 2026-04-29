import requests
import sys

BASE_URL = "http://localhost:8000/api/v1"

def login():
    try:
        # Correct URL based on backend/app/api/auth.py
        resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "password"})
        if resp.status_code != 200:
            resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "password123"})
            
        if resp.status_code != 200:
             # Try plain 'admin' password which is default in some setups or if hash fails
             resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "admin"})
        
        if resp.status_code == 200:
            return resp.json()["access_token"]
        else:
            print(f"Login failed: {resp.status_code} {resp.text}")
            return None
    except Exception as e:
        print(f"Login connection error: {e}")
        return None

def test_create_document(token):
    headers = {"Authorization": f"Bearer {token}"}
    
    # Test 1: Valid Payload
    print("--- Test 1: Valid Payload ---")
    payload = {
        "project_id": 1,
        "module_type": "Summary",
        "sub_type": "Standard",
        "title": "Test Project - Summary Report",
        "content": "[]",
        "status": "Draft"
    }
    resp = requests.post(f"{BASE_URL}/editor/documents", json=payload, headers=headers)
    print(f"Status: {resp.status_code}")
    
    # Test 2: String project_id
    print("\n--- Test 2: String project_id ---")
    payload["project_id"] = "1"
    resp = requests.post(f"{BASE_URL}/editor/documents", json=payload, headers=headers)
    print(f"Status: {resp.status_code}")
    print(f"Response: {resp.text}")

    # Test 3: Missing project_id
    print("\n--- Test 3: Missing project_id ---")
    payload_missing = payload.copy()
    del payload_missing["project_id"]
    resp = requests.post(f"{BASE_URL}/editor/documents", json=payload_missing, headers=headers)
    print(f"Status: {resp.status_code}")
    print(f"Response: {resp.text}")

    # Test 4: Extra field
    print("\n--- Test 4: Extra field ---")
    payload_extra = payload.copy()
    payload_extra["project_id"] = 1
    payload_extra["extra_field"] = "should be ignored"
    resp = requests.post(f"{BASE_URL}/editor/documents", json=payload_extra, headers=headers)
    print(f"Status: {resp.status_code}")
    # If 422, print text
    if resp.status_code == 422:
        print(f"Response: {resp.text}")

if __name__ == "__main__":
    token = login()
    if token:
        test_create_document(token)
    else:
        print("Skipping test due to login failure")
