from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Body
from sqlmodel import Session, select

from app.api import deps
from app.database import get_session
from app.models.project import Project, PersonnelPlanItem
from app.models.risk import (
    RiskRecord,
    RiskRecordRead,
    RiskRecordUpdate,
    RiskLibraryItem,
    RiskLibraryItemRead,
    RiskLibraryItemCreate,
)
from app.models.user import User, UserRole
from app.services import risk_service

router = APIRouter()


def _ensure_project_permission(session: Session, project_id: int, current_user: User) -> Project:
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if current_user.role == UserRole.ADMIN:
        return project

    if current_user.role == UserRole.PROJECT_MANAGER and project.manager_id == current_user.id:
        return project

    task_project_ids = {
        pid for pid in session.exec(select(Project.id).join_from(Project, Project.tasks).where(Project.tasks.any()))
    }
    _ = task_project_ids

    assigned_project_ids = {
        pid for pid in session.exec(
            select(Project.id)
            .where(Project.id == project_id)
        )
    }
    _ = assigned_project_ids

    personnel_items = session.exec(
        select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == project_id)
    ).all()
    for item in personnel_items:
        if any(u.id == current_user.id for u in item.assigned_users):
            return project

    from app.models.project import Task

    assigned_task = session.exec(
        select(Task).where(Task.project_id == project_id, Task.assignee_id == current_user.id)
    ).first()
    if assigned_task:
        return project

    raise HTTPException(status_code=403, detail="No permission for this project")


def _get_assignable_users(session: Session, project_id: int, project: Optional[Project] = None) -> List[User]:
    from app.models.project import Task

    project = project or session.get(Project, project_id)
    if not project:
        return []

    user_map = {}

    if project.manager_id:
        manager = session.get(User, project.manager_id)
        if manager:
            user_map[manager.id] = manager

    tasks = session.exec(select(Task).where(Task.project_id == project_id, Task.assignee_id != None)).all()
    for task in tasks:
        if task.assignee_id:
            user = session.get(User, task.assignee_id)
            if user:
                user_map[user.id] = user

    personnel_items = session.exec(
        select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == project_id)
    ).all()
    for item in personnel_items:
        for assigned_user in item.assigned_users:
            user_map[assigned_user.id] = assigned_user

    return list(user_map.values())


def _enrich_risk(session: Session, risk: RiskRecord, current_user: Optional[User] = None) -> dict:
    project = session.get(Project, risk.project_id)
    assignee = session.get(User, risk.assignee_id) if getattr(risk, "assignee_id", None) else None
    reporter = session.get(User, risk.responder_id) if getattr(risk, "responder_id", None) else None
    approver_id = getattr(risk, "approver_id", None)
    approver = session.get(User, approver_id) if approver_id else None
    manager = session.get(User, project.manager_id) if project and project.manager_id else None

    result = risk.model_dump()
    approval_status = getattr(risk, "approval_status", None) or "Pending"
    is_urged = bool(getattr(risk, "is_urged", False))

    result["approval_status"] = approval_status
    result["approval_comment"] = getattr(risk, "approval_comment", None)
    result["approval_date"] = getattr(risk, "approval_date", None)
    result["initial_reported_at"] = getattr(risk, "initial_reported_at", None)
    result["closed_at"] = getattr(risk, "closed_at", None)
    result["is_urged"] = is_urged
    result["approver_id"] = approver_id
    result["assignee_name"] = assignee.full_name if assignee else None
    result["reporter_name"] = reporter.full_name if reporter else None
    result["approver_name"] = approver.full_name if approver else None
    result["project_name"] = project.name if project else None
    result["manager_id"] = project.manager_id if project else None
    result["manager_name"] = manager.full_name if manager else None

    if risk.category == "Warning":
        result["current_progress"] = "潜在风险"
    elif risk.status == "Closed":
        result["current_progress"] = "已完成"
    elif approval_status == "Rejected":
        result["current_progress"] = "已退回"
    elif risk.engineer_response:
        result["current_progress"] = "处理中" if approval_status in ["Pending", "Draft"] else "审核中"
    else:
        result["current_progress"] = "未处理"

    if current_user:
        is_assignee = risk.assignee_id == current_user.id
        is_manager = bool(project and project.manager_id == current_user.id)
        is_admin = current_user.role == UserRole.ADMIN
        assignee_is_engineer = bool(assignee and assignee.role == UserRole.ENGINEER)
        needs_pm_approval = bool(assignee_is_engineer and project and project.manager_id)
        is_triggered = risk.category == "Alert"

        result["can_response"] = bool(
            is_triggered
            and is_assignee
            and risk.status != "Closed"
            and approval_status != "Submitted"
        )
        result["can_approve"] = bool(
            is_triggered
            and is_manager
            and needs_pm_approval
            and approval_status == "Submitted"
        )
        result["can_assign"] = bool(
            is_triggered and is_manager and risk.status != "Closed"
        )
        result["can_urge"] = bool(is_triggered and is_admin and risk.status != "Closed")
    else:
        result["can_response"] = False
        result["can_approve"] = False
        result["can_assign"] = False
        result["can_urge"] = False

    return result


@router.get("/library", response_model=List[RiskLibraryItemRead])
def get_risk_library(project_id: int = None, session: Session = Depends(get_session)):
    return risk_service.get_risk_library(session, project_id)


@router.post("/library", response_model=RiskLibraryItemRead)
def add_library_item(item: RiskLibraryItemCreate, session: Session = Depends(get_session)):
    return risk_service.add_library_item(session, item)


@router.post("/analyze/{project_id}", response_model=List[RiskRecordRead])
def analyze_risks(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    _ensure_project_permission(session, project_id, current_user)
    try:
        records = risk_service.analyze_project_risks(
            session,
            project_id,
            current_user=current_user,
        )
        return [_enrich_risk(session, item, current_user) for item in records]
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")


@router.get("/records/{project_id}", response_model=List[RiskRecordRead])
def get_project_risks(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    _ensure_project_permission(session, project_id, current_user)
    statement = select(RiskRecord).where(RiskRecord.project_id == project_id).order_by(RiskRecord.created_at.desc())
    risks = session.exec(statement).all()
    return [_enrich_risk(session, r, current_user) for r in risks]


@router.get("/{risk_id}", response_model=RiskRecordRead)
def get_risk_by_id(
    risk_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    risk = session.get(RiskRecord, risk_id)
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")
    _ensure_project_permission(session, risk.project_id, current_user)
    return _enrich_risk(session, risk, current_user)


@router.get("/", response_model=List[RiskRecordRead])
def get_all_risks(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    risks = session.exec(select(RiskRecord)).all()
    if current_user.role == UserRole.ADMIN:
        return [_enrich_risk(session, risk, current_user) for risk in risks]

    filtered = []
    for risk in risks:
        try:
            _ensure_project_permission(session, risk.project_id, current_user)
            filtered.append(_enrich_risk(session, risk, current_user))
        except HTTPException:
            continue
    return filtered


@router.patch("/records/{risk_id}", response_model=RiskRecordRead)
def update_risk_record(
    risk_id: int,
    update_data: RiskRecordUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    risk = session.get(RiskRecord, risk_id)
    if not risk:
        raise HTTPException(status_code=404, detail="Risk record not found")

    project = _ensure_project_permission(session, risk.project_id, current_user)
    assignee = session.get(User, risk.assignee_id) if risk.assignee_id else None
    assignee_is_engineer = assignee and assignee.role == UserRole.ENGINEER
    is_assignee = risk.assignee_id == current_user.id
    is_manager = project.manager_id == current_user.id
    is_admin = current_user.role == UserRole.ADMIN

    data = update_data.model_dump(exclude_unset=True)

    if "engineer_response" in data:
        if not is_assignee:
            raise HTTPException(status_code=403, detail="Only assignee can report")

        response_text = (data.get("engineer_response") or "").strip()
        if not response_text:
            raise HTTPException(status_code=400, detail="Response content is required")

        risk.engineer_response = response_text
        risk.responder_id = current_user.id
        risk.response_date = data.get("response_date") or datetime.now()
        if not risk.initial_reported_at:
            risk.initial_reported_at = risk.response_date
        risk.is_urged = False

        requested_approval_status = data.get("approval_status") or "Draft"
        if requested_approval_status == "Submitted":
            if assignee_is_engineer and project.manager_id:
                risk.approval_status = "Submitted"
                risk.status = "Submitted"
            else:
                risk.approval_status = "Approved"
                risk.approver_id = current_user.id
                risk.approval_date = datetime.now()
                risk.status = "Closed"
                risk.closed_at = datetime.now()
        else:
            risk.approval_status = "Draft"
            risk.status = "Draft"

    if "approval_status" in data and data.get("approval_status") in ["Approved", "Rejected"]:
        if not is_manager:
            raise HTTPException(status_code=403, detail="Only project manager can approve")
        if not assignee_is_engineer:
            raise HTTPException(status_code=400, detail="This risk does not require manager approval")
        if risk.approval_status != "Submitted":
            raise HTTPException(status_code=400, detail="Current risk is not awaiting approval")

        risk.approval_status = data["approval_status"]
        risk.approval_comment = data.get("approval_comment")
        risk.approval_date = data.get("approval_date") or datetime.now()
        risk.approver_id = current_user.id

        if data["approval_status"] == "Approved":
            risk.status = "Closed"
            risk.closed_at = datetime.now()
        else:
            risk.status = "Returned"

    if "status" in data and data["status"] == "Closed":
        if not (is_manager or is_admin):
            raise HTTPException(status_code=403, detail="Only project manager or admin can close risk")
        risk.status = "Closed"
        risk.approval_status = data.get("approval_status") or risk.approval_status or "Approved"
        risk.approver_id = current_user.id
        risk.approval_date = datetime.now()
        risk.closed_at = datetime.now()

    if "approval_comment" in data and data.get("approval_status") not in ["Approved", "Rejected"]:
        risk.approval_comment = data.get("approval_comment")

    session.add(risk)
    session.commit()
    session.refresh(risk)
    return _enrich_risk(session, risk, current_user)


@router.get("/{risk_id}/assignable-users")
def get_risk_assignable_users(
    risk_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    risk = session.get(RiskRecord, risk_id)
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")

    project = _ensure_project_permission(session, risk.project_id, current_user)
    if current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only project manager can assign owner")

    users = _get_assignable_users(session, risk.project_id, project)
    return [
        {
            "id": u.id,
            "username": u.username,
            "full_name": u.full_name,
            "role": u.role,
        }
        for u in users
    ]


@router.post("/{risk_id}/assign")
def assign_risk(
    risk_id: int,
    assignee_id: int = Body(..., embed=True),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    risk = session.get(RiskRecord, risk_id)
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")

    project = _ensure_project_permission(session, risk.project_id, current_user)
    if current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only project manager can assign owner")

    assignable_users = _get_assignable_users(session, risk.project_id, project)
    allowed_ids = {u.id for u in assignable_users if u.id is not None}
    if assignee_id not in allowed_ids:
        raise HTTPException(status_code=400, detail="Assignee must belong to current project")

    risk.assignee_id = assignee_id
    risk.approver_id = project.manager_id if project.manager_id and assignee_id != project.manager_id else None
    risk.engineer_response = None
    risk.responder_id = None
    risk.response_date = None
    risk.approval_status = "Pending"
    risk.approval_comment = None
    risk.approval_date = None
    risk.initial_reported_at = None
    risk.closed_at = None
    risk.status = "Pending"
    risk.is_urged = False

    session.add(risk)
    session.commit()
    session.refresh(risk)
    return {"ok": True}


@router.post("/{risk_id}/urge")
def urge_risk(
    risk_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only admin can urge")

    risk = session.get(RiskRecord, risk_id)
    if not risk:
        raise HTTPException(status_code=404, detail="Risk not found")

    risk.is_urged = True
    session.add(risk)
    session.commit()
    return {"ok": True}


@router.post("/detect-daily")
def detect_daily_risks(session: Session = Depends(get_session)):
    projects = session.exec(select(Project).where(Project.status == "In Progress")).all()
    results = []
    for p in projects:
        try:
            risks = risk_service.analyze_project_risks(session, p.id)
            results.append({"project_id": p.id, "project_name": p.name, "risks_found": len(risks)})
        except Exception as e:
            results.append({"project_id": p.id, "error": str(e)})

    return {"status": "completed", "details": results}
