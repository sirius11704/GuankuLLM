import requests
import sys

BASE_URL = "http://localhost:8000/api/v1"

def login():
    try:
        resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "password"})
        if resp.status_code != 200:
             resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "password123"})
        if resp.status_code != 200:
             resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "admin", "password": "admin"})
        
        if resp.status_code == 200:
            return resp.json()["access_token"]
        return None
    except:
        return None

def test_download(token):
    # 1. Upload a dummy file first to get an ID
    headers = {"Authorization": f"Bearer {token}"}
    files = {'file': ('test_download.txt', 'This is a test file content.')}
    upload_resp = requests.post(f"{BASE_URL}/knowledge/upload", files=files, headers=headers)
    
    if upload_resp.status_code != 200:
        print(f"Upload failed: {upload_resp.status_code} {upload_resp.text}")
        return

    item_id = upload_resp.json()["id"]
    print(f"Uploaded file ID: {item_id}")

    # 2. Try download
    download_url = f"{BASE_URL}/knowledge/file/{item_id}?token={token}"
    print(f"Downloading from: {download_url}")
    
    # We don't send Authorization header here because we simulate the browser link which uses query param
    resp = requests.get(download_url, allow_redirects=False)
    
    print(f"Status: {resp.status_code}")
    print(f"Headers: {resp.headers}")
    print(f"Content-Type: {resp.headers.get('Content-Type')}")
    print(f"Content-Disposition: {resp.headers.get('Content-Disposition')}")
    
    if resp.status_code == 200:
        print(f"Content Preview: {resp.content[:50]}")
    else:
        print(f"Error Content: {resp.text[:200]}")

if __name__ == "__main__":
    token = login()
    if token:
        test_download(token)
    else:
        print("Login failed")
