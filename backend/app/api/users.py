from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from app.database import get_session
from app.models.user import User, UserCreate, UserRead, UserUpdate, UserRole

router = APIRouter()

from app.core.security import get_password_hash, verify_password
from app.api import deps
from pydantic import BaseModel
from app.services.project_service import call_llm_json
import json

class PasswordChange(BaseModel):
    old_password: str
    new_password: str

class RecommendRequest(BaseModel):
    role: str
    responsibilities: str

@router.post("/recommend", response_model=List[Dict[str, Any]])
def recommend_personnel(
    req: RecommendRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    # 1. Fetch all engineers (or all users)
    # Eager load tasks to avoid N+1 problem would be better but SQLModel relation loading is tricky without .options(selectinload)
    # For now rely on lazy loading
    users = session.exec(select(User).where(User.role == UserRole.ENGINEER)).all()
    if not users or len(users) < 2:
        # Fallback to all users if no engineers defined or too few
        users = session.exec(select(User)).all()
        
    # 2. Calculate workload and prepare profile for LLM
    user_profiles = []
    for user in users:
        # Workload: count unique projects with incomplete tasks
        active_projects = set()
        # Accessing assigned_tasks might trigger DB query
        for task in user.assigned_tasks:
            if task.status != "Completed":
                active_projects.add(task.project_id)
        
        workload = len(active_projects)
        
        profile = {
            "id": user.id,
            "name": user.full_name,
            "title": user.title or "Engineer",
            "specialties": user.specialties or "",
            "certificates": user.certificates or "",
            "workload": workload
        }
        user_profiles.append(profile)
        
    # 3. Call LLM to score
    system_prompt = "你是一个人力资源专家，负责根据岗位需求推荐合适的工程师。"
    prompt = f"""
    岗位名称：{req.role}
    岗位职责：{req.responsibilities}
    
    候选人列表：
    {json.dumps(user_profiles, ensure_ascii=False)}
    
    请根据候选人的专业(specialties)、职称(title)、证书(certificates)与岗位需求的匹配度进行打分（0-100）。
    同时考虑工作负载(workload)，负载越高（负责的项目越多），应适当降低推荐分数（例如每个在手项目扣10分）。
    
    返回JSON数组，包含前5名推荐人选：
    [
        {{"id": 用户ID, "score": 最终得分, "reason": "推荐理由"}}
    ]
    按分数降序排列。
    """
    
    recommendations = call_llm_json(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="人员推荐",
        lobster_agent="resource_advisor",
    ) or []
    
    # 4. Merge back with user details
    result = []
    for rec in recommendations:
        user = next((u for u in users if u.id == rec.get("id")), None)
        if user:
            result.append({
                "user": user,
                "score": rec.get("score", 0),
                "reason": rec.get("reason", ""),
                "workload": next((p["workload"] for p in user_profiles if p["id"] == user.id), 0)
            })
            
    return result

@router.post("/change-password")
def change_password(
    password_data: PasswordChange,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    if not verify_password(password_data.old_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect old password")
    
    current_user.hashed_password = get_password_hash(password_data.new_password)
    current_user.must_change_password = False
    session.add(current_user)
    session.commit()
    return {"message": "Password updated successfully"}

@router.post("/", response_model=UserRead)
def create_user(user: UserCreate, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)):
    # Check existing
    existing = session.exec(select(User).where(User.username == user.username)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    db_user = User.from_orm(user)
    if user.password:
        db_user.hashed_password = get_password_hash(user.password)
        
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user

@router.get("/", response_model=List[UserRead])
def read_users(
    role: Optional[UserRole] = None,
    offset: int = 0,
    limit: int = 100,
    session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)
):
    query = select(User)
    if role:
        query = query.where(User.role == role)
    users = session.exec(query.offset(offset).limit(limit)).all()
    return users

@router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: int, user_update: UserUpdate, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)):
    db_user = session.get(User, user_id)
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user_data = user_update.dict(exclude_unset=True)
    
    if "password" in user_data:
        password = user_data.pop("password")
        if password:
            db_user.hashed_password = get_password_hash(password)
            
    for key, value in user_data.items():
        setattr(db_user, key, value)
        
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user

@router.delete("/{user_id}")
def delete_user(user_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    session.delete(user)
    session.commit()
    return {"ok": True}
