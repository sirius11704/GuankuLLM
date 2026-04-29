import requests
import json

url = "http://127.0.0.1:8000/api/v1/projects/"
data = {
    "name": "Test Project",
    "location": "Beijing",
    "industry_type": "Construction",
    "manager_name": "Test Manager",
    "status": "Planning",
    "start_date": "2024-01-01",
    "end_date": "2024-12-31"
}

try:
    response = requests.post(url, json=data)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text}")
except Exception as e:
    print(f"Error: {e}")
