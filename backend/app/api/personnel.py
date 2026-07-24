"""人员管理 API"""
import logging
import json
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.database import get_session
from app.models.personnel import (
    Personnel, PersonnelCreate, PersonnelRead, PersonnelUpdate,
    PersonnelAchievement, AchievementCreate, AchievementRead,
)
from app.models.user import User, UserRole
from app.models.project import Project, PersonnelPlanItem, WorkLog
from app.api import deps

logger = logging.getLogger(__name__)

router = APIRouter()


class DirectoryUserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    personnel_status: Optional[str] = None
    title: Optional[str] = None
    specialties: Optional[str] = None
    certificates: Optional[str] = None
    years_of_experience: Optional[int] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None
    feishu_binding_id: Optional[int] = None
    unbind_feishu: bool = False
    profile: Optional[dict] = None
    profile_editor_ids: Optional[list[int]] = None
    agent_keys: Optional[list[str]] = None

class ConfirmDelete(BaseModel):
    confirmation: str


@router.get("/directory")
def list_user_directory(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """The only personnel directory: canonical system users enriched with linked data."""
    from app.models.feishu import FeishuUserBinding
    from sqlalchemy.orm import selectinload

    users = session.exec(select(User).order_by(User.full_name, User.username)).all()
    bindings = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.is_active == True)).all()
    by_user = {binding.system_user_id: binding for binding in bindings if binding.system_user_id}
    plans = session.exec(select(PersonnelPlanItem).options(selectinload(PersonnelPlanItem.assigned_users))).all()
    projects = {project.id: project for project in session.exec(select(Project)).all()}
    assignments: dict[int, list[dict]] = {user.id: [] for user in users if user.id}
    for project in projects.values():
        if project.manager_id:
            assignments.setdefault(project.manager_id, []).append({"project_id": project.id, "project_name": project.name, "role": "项目经理", "responsibilities": "项目负责人"})
    for plan in plans:
        project = projects.get(plan.project_id)
        if not project:
            continue
        for assigned in plan.assigned_users:
            assignments.setdefault(assigned.id, []).append({"project_id": project.id, "project_name": project.name, "role": plan.role, "responsibilities": plan.responsibilities})
    # A user can be both the project manager and a member of a personnel-plan item.
    # The directory is project-centric, so collapse those role records into one project.
    for user_id, rows in assignments.items():
        merged: dict[int, dict] = {}
        for row in rows:
            project_id = row["project_id"]
            if project_id not in merged:
                merged[project_id] = {**row, "_roles": [row["role"]], "_responsibilities": [row["responsibilities"]]}
                continue
            if row["role"] not in merged[project_id]["_roles"]:
                merged[project_id]["_roles"].append(row["role"])
            if row["responsibilities"] and row["responsibilities"] not in merged[project_id]["_responsibilities"]:
                merged[project_id]["_responsibilities"].append(row["responsibilities"])
        assignments[user_id] = [{
            "project_id": row["project_id"], "project_name": row["project_name"],
            "role": " / ".join(row["_roles"]),
            "responsibilities": "；".join(row["_responsibilities"]),
        } for row in merged.values()]
    return [{
        "id": user.id, "username": user.username, "full_name": user.full_name, "role": user.role,
        "email": user.email, "phone": user.phone, "department": user.department, "gender": user.gender, "age": user.age,
        "personnel_status": user.personnel_status or ("在岗" if user.is_active else "停用"),
        "title": user.title, "specialties": user.specialties, "certificates": user.certificates,
        "years_of_experience": user.years_of_experience, "notes": user.notes, "is_active": user.is_active,
        "account_status": "已登录" if user.last_login_at else "未登录", "last_login_at": user.last_login_at,
        "profile": json.loads(user.profile_json or "{}"), "profile_editor_ids": json.loads(user.profile_editors_json or "[]"),
        "agent_keys": json.loads(user.agent_access_json or "[]"), "departed_at": user.departed_at,
        "feishu": ({"id": binding.id, "name": binding.feishu_name, "union_id": binding.feishu_union_id, "active": binding.is_active} if (binding := by_user.get(user.id)) else None),
        "projects": assignments.get(user.id, []),
    } for user in users]


@router.patch("/directory/{user_id}")
def update_user_directory(
    user_id: int,
    payload: DirectoryUserUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """Update the canonical user and its one-to-one Feishu relation together."""
    from app.core.security import get_password_hash
    from app.models.feishu import FeishuUserBinding

    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="System user not found")
    is_admin = current_user.role == UserRole.ADMIN
    editors = set(json.loads(user.profile_editors_json or "[]"))
    if not is_admin and current_user.id not in editors:
        raise HTTPException(status_code=403, detail="Not authorized to edit this personnel profile")
    changes = payload.model_dump(exclude_unset=True, exclude={"feishu_binding_id", "unbind_feishu", "profile", "profile_editor_ids", "agent_keys"})
    if not is_admin:
        changes = {k: v for k, v in changes.items() if k in {"department", "gender", "age", "title", "specialties", "certificates", "years_of_experience", "notes"}}
    password = changes.pop("password", None)
    for key, value in changes.items():
        setattr(user, key, value)
    if payload.profile is not None:
        user.profile_json = json.dumps(payload.profile, ensure_ascii=False)
    if is_admin and payload.profile_editor_ids is not None:
        user.profile_editors_json = json.dumps(payload.profile_editor_ids)
    if is_admin and payload.agent_keys is not None:
        user.agent_access_json = json.dumps(payload.agent_keys)
        user.agent_access_configured = True
    if password:
        user.hashed_password = get_password_hash(password)
    active = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.system_user_id == user_id, FeishuUserBinding.is_active == True)).all()
    if payload.unbind_feishu:
        for binding in active:
            binding.system_user_id = None
            binding.updated_at = datetime.now()
            session.add(binding)
    if payload.feishu_binding_id is not None:
        binding = session.get(FeishuUserBinding, payload.feishu_binding_id)
        if not binding:
            raise HTTPException(status_code=404, detail="Feishu binding not found")
        other = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.system_user_id == user_id, FeishuUserBinding.is_active == True, FeishuUserBinding.id != binding.id)).all()
        for old in other:
            old.system_user_id = None
            old.updated_at = datetime.now()
            session.add(old)
        binding.system_user_id = user_id
        binding.updated_at = datetime.now()
        session.add(binding)
    session.add(user)
    session.commit()
    return {"ok": True}

@router.delete("/directory/{user_id}")
def delete_system_user(user_id: int, payload: ConfirmDelete, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_admin_user)):
    if payload.confirmation != "DELETE":
        raise HTTPException(status_code=400, detail="Confirmation must be DELETE")
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete the current administrator")
    from app.models.feishu import FeishuUserBinding
    from app.models.project import PersonnelAssignment
    user = session.get(User, user_id)
    if not user: raise HTTPException(status_code=404, detail="System user not found")
    for binding in session.exec(select(FeishuUserBinding).where(FeishuUserBinding.system_user_id == user_id)).all(): session.delete(binding)
    for row in session.exec(select(PersonnelAssignment).where(PersonnelAssignment.user_id == user_id)).all(): session.delete(row)
    for record in session.exec(select(Personnel).where(Personnel.system_user_id == user_id)).all(): session.delete(record)
    session.delete(user); session.commit()
    return {"ok": True}


@router.post("/", response_model=PersonnelRead)
def create_personnel(
    req: PersonnelCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    # 验证 system_user_id 唯一性
    if req.system_user_id:
        existing = session.exec(
            select(Personnel).where(Personnel.system_user_id == req.system_user_id)
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"该系统用户已关联人员: {existing.name}")
    p = Personnel(**req.dict())
    session.add(p)
    session.commit(); session.refresh(p)
    # 同步飞书绑定：如果设置了 feishu_union_id，自动绑定到 FeishuUserBinding
    if req.feishu_union_id and req.system_user_id:
        _sync_feishu_binding(session, req.feishu_union_id, req.system_user_id)
    return p


@router.post("/sync-from-users")
def sync_personnel_from_users(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """将系统用户自动同步到人员库（仅同步尚未关联的用户）"""
    all_users = session.exec(select(User).where(User.is_active == True)).all()
    existing_ids = set(p.system_user_id for p in session.exec(select(Personnel)).all() if p.system_user_id)

    added = 0
    for u in all_users:
        if u.id in existing_ids:
            continue
        if u.role == UserRole.GUEST:
            continue
        p = Personnel(
            name=u.full_name or u.username,
            system_user_id=u.id,
            department="未分配",
            titles=u.title or "[]",
            qualifications=u.certificates or "[]",
        )
        session.add(p)
        added += 1
    session.commit()
    return {"synced": added, "total_users": len(all_users), "already_linked": len(existing_ids)}


@router.get("/unlinked-users")
def get_unlinked_users(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """获取尚未关联到人员库的系统用户"""
    all_users = session.exec(select(User).where(User.is_active == True, User.role != UserRole.GUEST)).all()
    linked_ids = set(p.system_user_id for p in session.exec(select(Personnel)).all() if p.system_user_id)
    unlinked = [{"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role}
                for u in all_users if u.id not in linked_ids]
    return {"unlinked": unlinked, "count": len(unlinked)}


@router.get("/consistency-check")
def check_personnel_consistency(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """
    检查项目负责人是否在人员库中
    返回不匹配的项目列表，提醒需要修改
    """
    all_projects = session.exec(select(Project)).all()
    all_personnel_names = set(p.name.strip() for p in session.exec(select(Personnel)).all())
    # Also collect names from Users for matching
    all_user_names = set(u.full_name.strip() for u in session.exec(select(User)).all())

    mismatched = []
    for proj in all_projects:
        mgr = (proj.manager_name or "").strip()
        if not mgr:
            mismatched.append({
                "id": proj.id, "name": proj.name,
                "manager_name": mgr or "(未设置)",
                "issue": "未设置负责人", "severity": "high",
            })
        elif mgr not in all_personnel_names and mgr not in all_user_names:
            mismatched.append({
                "id": proj.id, "name": proj.name,
                "manager_name": mgr,
                "issue": f"负责人「{mgr}」不在人员库中",
                "severity": "high",
            })
        elif not proj.manager_id:
            # 名字在人员库/用户表中存在，但 manager_id 为空 → 自动修复
            matched_user = session.exec(select(User).where(User.full_name == mgr)).first()
            if not matched_user:
                from app.models.personnel import Personnel as PersModel
                mp = session.exec(select(PersModel).where(PersModel.name == mgr)).first()
                if mp and mp.system_user_id:
                    matched_user = session.get(User, mp.system_user_id)
            if matched_user:
                proj.manager_id = matched_user.id
                session.add(proj)
                # 自动修复成功，不计入 mismatch
            else:
                mismatched.append({
                    "id": proj.id, "name": proj.name,
                    "manager_name": mgr,
                    "issue": f"负责人「{mgr}」无法匹配到系统用户",
                    "severity": "medium",
                })
        # 否则：manager_name 在库中 AND manager_id 已设置 → 一切正常，不计入
    session.commit()
    return {
        "total_projects": len(all_projects),
        "mismatched_count": len([m for m in mismatched if m["severity"] == "high"]),
        "mismatched": mismatched,
    }


@router.get("/", response_model=List[PersonnelRead])
def list_personnel(
    department: Optional[str] = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    stmt = select(Personnel).order_by(Personnel.name)
    if department:
        stmt = stmt.where(Personnel.department == department)
    return session.exec(stmt).all()


@router.get("/{personnel_id}", response_model=PersonnelRead)
def get_personnel(personnel_id: int, session: Session = Depends(get_session)):
    p = session.get(Personnel, personnel_id)
    if not p: raise HTTPException(status_code=404, detail="人员不存在")
    return p


@router.patch("/{personnel_id}", response_model=PersonnelRead)
def update_personnel(
    personnel_id: int, req: PersonnelUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    p = session.get(Personnel, personnel_id)
    if not p: raise HTTPException(status_code=404, detail="人员不存在")
    old_feishu = p.feishu_union_id
    for k, v in req.dict(exclude_unset=True).items():
        setattr(p, k, v)
    p.updated_at = datetime.now()
    session.add(p); session.commit(); session.refresh(p)
    # 同步飞书绑定
    _sync_personnel_feishu_binding(session, p, old_feishu)
    return p


def _sync_personnel_feishu_binding(session: Session, p: Personnel, old_feishu: str | None):
    """人员保存后同步 FeishuUserBinding：绑定 / 解绑 / 换绑"""
    from app.models.feishu import FeishuUserBinding as FUB
    new_uid = p.feishu_union_id

    # 1. 如果旧绑定存在且已变化，先解除旧绑定
    if old_feishu and old_feishu != new_uid:
        old_binding = session.exec(select(FUB).where(FUB.feishu_union_id == old_feishu)).first()
        if old_binding and old_binding.system_user_id == p.system_user_id:
            old_binding.system_user_id = None
            old_binding.updated_at = datetime.now()
            session.add(old_binding)
            session.commit()

    # 2. 如果清空了 feishu_union_id，解绑
    if not new_uid and old_feishu:
        old_binding = session.exec(select(FUB).where(FUB.feishu_union_id == old_feishu)).first()
        if old_binding and old_binding.system_user_id == p.system_user_id:
            old_binding.system_user_id = None
            old_binding.updated_at = datetime.now()
            session.add(old_binding)
            session.commit()

    # 3. 设置新绑定
    if new_uid and p.system_user_id:
        _sync_feishu_binding(session, new_uid, p.system_user_id)


def _sync_feishu_binding(session: Session, feishu_union_id: str, system_user_id: int):
    """将指定 feishu_union_id 绑定到 system_user_id"""
    from app.models.feishu import FeishuUserBinding as FUB
    from app.models.user import User as UserModel

    user = session.get(UserModel, system_user_id)
    if not user:
        return

    binding = session.exec(select(FUB).where(FUB.feishu_union_id == feishu_union_id)).first()
    existing_for_user = session.exec(
        select(FUB).where(
            FUB.system_user_id == system_user_id,
            FUB.is_active == True,
            FUB.feishu_union_id != feishu_union_id,
        )
    ).first()
    if existing_for_user:
        raise HTTPException(status_code=409, detail="该系统用户已绑定其他飞书账号；请先解绑后再绑定")
    if binding:
        binding.system_user_id = system_user_id
        binding.updated_at = datetime.now()
        session.add(binding)
    else:
        # 创建新绑定记录
        binding = FUB(
            feishu_union_id=feishu_union_id,
            feishu_name=user.full_name or user.username,
            system_user_id=system_user_id,
            is_active=True,
        )
        session.add(binding)
    session.commit()
    logger.info("Feishu binding synced | union=%s -> user=%d", feishu_union_id[-8:], system_user_id)


@router.delete("/{personnel_id}")
def delete_personnel(
    personnel_id: int, session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    p = session.get(Personnel, personnel_id)
    if not p: raise HTTPException(status_code=404, detail="人员不存在")
    for a in session.exec(select(PersonnelAchievement).where(PersonnelAchievement.personnel_id == personnel_id)).all():
        session.delete(a)
    session.delete(p); session.commit()
    return {"ok": True}


@router.get("/{personnel_id}/stats")
def get_personnel_stats(personnel_id: int, session: Session = Depends(get_session)):
    p = session.get(Personnel, personnel_id)
    if not p: raise HTTPException(status_code=404, detail="人员不存在")
    from app.models.project import WorkLog
    project_ids = set()
    if p.system_user_id:
        logs = session.exec(select(WorkLog).where(WorkLog.user_id == p.system_user_id)).all()
        for log in logs:
            if log.project_id: project_ids.add(log.project_id)
        items = session.exec(select(PersonnelPlanItem)).all()
        for item in items:
            if any(u.id == p.system_user_id for u in item.assigned_users):
                if item.project_id: project_ids.add(item.project_id)
    names = [session.get(Project, pid).name for pid in project_ids if session.get(Project, pid)]
    return {"personnel_id": personnel_id, "project_count": len(project_ids), "project_names": names}


@router.post("/{personnel_id}/achievements", response_model=AchievementRead)
def add_achievement(
    personnel_id: int, req: AchievementCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    p = session.get(Personnel, personnel_id)
    if not p: raise HTTPException(status_code=404, detail="人员不存在")
    if req.system_project_id:
        proj = session.get(Project, req.system_project_id)
        if proj:
            req.project_name = proj.name
            req.industry = proj.industry_type
            req.overview = proj.overview or ""
    existing = session.exec(select(PersonnelAchievement).where(
        PersonnelAchievement.personnel_id == personnel_id,
        PersonnelAchievement.project_name == req.project_name,
    )).first()
    if existing: raise HTTPException(status_code=400, detail="该项目业绩已存在")
    a = PersonnelAchievement(**req.dict(exclude={"id"}), personnel_id=personnel_id)
    session.add(a); session.commit(); session.refresh(a)
    return a


@router.get("/{personnel_id}/achievements", response_model=List[AchievementRead])
def list_achievements(personnel_id: int, session: Session = Depends(get_session)):
    return session.exec(select(PersonnelAchievement).where(
        PersonnelAchievement.personnel_id == personnel_id
    ).order_by(PersonnelAchievement.created_at.desc())).all()


@router.delete("/achievements/{achievement_id}")
def delete_achievement(
    achievement_id: int, session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    a = session.get(PersonnelAchievement, achievement_id)
    if not a: raise HTTPException(status_code=404, detail="业绩不存在")
    session.delete(a); session.commit()
    return {"ok": True}
