from sqlmodel import Session, select
from app.database import engine
from app.models.user import User, UserRole

def seed_engineers():
    engineers = [
        {"username": "eng_struct_1", "full_name": "张结构 (Structural)", "role": UserRole.ENGINEER},
        {"username": "eng_struct_2", "full_name": "李结构 (Structural)", "role": UserRole.ENGINEER},
        {"username": "eng_mep_1", "full_name": "王机电 (MEP)", "role": UserRole.ENGINEER},
        {"username": "eng_mep_2", "full_name": "赵机电 (MEP)", "role": UserRole.ENGINEER},
        {"username": "eng_civil_1", "full_name": "孙土木 (Civil)", "role": UserRole.ENGINEER},
        {"username": "eng_civil_2", "full_name": "周土木 (Civil)", "role": UserRole.ENGINEER},
        {"username": "eng_cost_1", "full_name": "吴造价 (Cost)", "role": UserRole.ENGINEER},
        {"username": "eng_cost_2", "full_name": "郑造价 (Cost)", "role": UserRole.ENGINEER},
        {"username": "eng_env_1", "full_name": "冯环境 (Env)", "role": UserRole.ENGINEER},
        {"username": "eng_plan_1", "full_name": "陈规划 (Planning)", "role": UserRole.ENGINEER},
    ]

    with Session(engine) as session:
        for eng in engineers:
            user = session.exec(select(User).where(User.username == eng["username"])).first()
            if not user:
                print(f"Creating {eng['full_name']}...")
                new_user = User(
                    username=eng["username"],
                    full_name=eng["full_name"],
                    role=eng["role"],
                )
                session.add(new_user)
            else:
                print(f"User {eng['username']} exists.")
        
        session.commit()
        print("Done.")

if __name__ == "__main__":
    seed_engineers()
