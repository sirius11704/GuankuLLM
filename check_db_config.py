import sys
import os
sys.path.append(os.path.join(os.getcwd(), 'backend'))

from sqlmodel import Session, select
from app.database import engine
from app.models.system import SystemConfig

def check_db_config():
    print("Checking Database Configuration...")
    with Session(engine) as session:
        configs = session.exec(select(SystemConfig)).all()
        for c in configs:
            print(f"Key: {c.key}, Value: {c.value}")

if __name__ == "__main__":
    check_db_config()
