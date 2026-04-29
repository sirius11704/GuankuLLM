import requests
import sys

# Constants
BASE_URL = "http://127.0.0.1:8000/api/v1"
USERNAME = "admin" # Adjust as needed
PASSWORD = "admin" # Corrected password from main.py seed

def login():
    try:
        response = requests.post(f"{BASE_URL}/auth/login", data={"username": USERNAME, "password": PASSWORD})
        if response.status_code == 200:
            return response.json()["access_token"]
        else:
            print(f"Login failed: {response.text}")
            return None
    except Exception as e:
        print(f"Connection failed: {e}")
        return None

def check_calendar_tasks(token):
    headers = {"Authorization": f"Bearer {token}"}
    date = "2026-01-13" # Use today's date from the context
    try:
        response = requests.get(f"{BASE_URL}/dashboard/calendar-tasks?date={date}", headers=headers)
        if response.status_code == 200:
            tasks = response.json()
            print(f"Found {len(tasks)} tasks.")
            for t in tasks:
                print(f"Task: {t.get('name')}, Project: {t.get('project_name')}")
                if "project_name" not in t:
                    print("FAIL: project_name missing!")
                else:
                    print("PASS: project_name present.")
        else:
            print(f"Request failed: {response.text}")
    except Exception as e:
        print(f"Request error: {e}")

if __name__ == "__main__":
    token = login()
    if token:
        check_calendar_tasks(token)
