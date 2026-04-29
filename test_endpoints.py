import requests

try:
    print("Testing knowledge list endpoint...")
    response = requests.get("http://localhost:8000/api/v1/knowledge/")
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text[:200]}")
except Exception as e:
    print(f"Error: {e}")

try:
    print("\nTesting projects list endpoint...")
    response = requests.get("http://localhost:8000/api/v1/projects/")
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text[:200]}")
except Exception as e:
    print(f"Error: {e}")
