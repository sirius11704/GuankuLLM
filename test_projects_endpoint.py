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

def test_projects(token):
    headers = {"Authorization": f"Bearer {token}"}
    print("Requesting /projects/ ...")
    resp = requests.get(f"{BASE_URL}/projects/", headers=headers)
    print(f"Status: {resp.status_code}")
    if resp.status_code != 200:
        print(f"Error: {resp.text}")
    else:
        data = resp.json()
        print(f"Got {len(data)} projects")
        if len(data) > 0:
            print(f"First project: {data[0]['name']}")

if __name__ == "__main__":
    token = login()
    if token:
        test_projects(token)
    else:
        print("Login failed")
