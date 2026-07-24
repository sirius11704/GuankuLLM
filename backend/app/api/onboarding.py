"""Feishu employee onboarding: public profile submission and administrator approval."""
from datetime import datetime, timedelta
import secrets
import requests
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.api import deps
from app.core.security import get_password_hash
from app.database import get_session
from app.models.feishu import FeishuBotConfig, FeishuUserBinding
from app.models.onboarding import FeishuOnboardingConfig, OnboardingRequest
from app.models.project import PersonnelPlanItem, Project
from app.models.user import User, UserRole

router = APIRouter()
DEPARTMENTS = ["总裁办", "行政企划部", "人力部", "财务部", "市场部", "工程部", "全过程咨询部"]

class ProfileSubmission(BaseModel):
    full_name: str = Field(min_length=2, max_length=50)
    department: str
    password: str = Field(min_length=8, max_length=128)
    project_name: str = ""
    position: str = ""

class Approval(BaseModel):
    full_name: str
    department: str
    role: UserRole
    matched_project_id: Optional[int] = None
    position: str = ""
    agent_keys: list[str] = []


def _notify_reviewer(session: Session, request: OnboardingRequest) -> bool:
    """Send the reviewer a web approval prompt through the onboarding app."""
    config = session.exec(
        select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)
    ).first()
    if not config or not config.reviewer_user_id:
        return False
    binding = session.exec(
        select(FeishuUserBinding).where(
            FeishuUserBinding.system_user_id == config.reviewer_user_id
        )
    ).first()
    if not binding or not binding.feishu_union_id:
        return False
    from app.services.feishu_onboarding_worker import _send_text
    try:
        token_response = requests.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": config.app_id, "app_secret": config.app_secret}, timeout=10,
        ).json()
        token = token_response.get("tenant_access_token")
        user_response = requests.get(
            f"https://open.feishu.cn/open-apis/contact/v3/users/{binding.feishu_union_id}",
            params={"user_id_type": "union_id"},
            headers={"Authorization": f"Bearer {token}"}, timeout=10,
        ).json()
        open_id = user_response.get("data", {}).get("user", {}).get("open_id", "")
    except Exception:
        return False
    if not open_id:
        return False
    return _send_text(
        config.app_id,
        config.app_secret,
        open_id,
        f"New account application awaiting review: {request.full_name} ({request.department}).\n"
        "Open https://guankullm.top → System Settings → Feishu Onboarding to review it.",
    )

def _username(name: str, session: Session) -> str:
    try:
        from pypinyin import lazy_pinyin
        base = "".join(lazy_pinyin(name)).lower()
    except Exception:
        base = "".join(ch for ch in name.lower() if ch.isascii() and ch.isalnum()) or "user"
    candidate, i = base[:24], 2
    while session.exec(select(User).where(User.username == candidate)).first():
        candidate = f"{base[:20]}{i}"; i += 1
    return candidate

@router.get("/public/{token}")
def get_public_request(token: str, session: Session = Depends(get_session)):
    req = session.exec(select(OnboardingRequest).where(OnboardingRequest.token == token)).first()
    if not req or req.expires_at < datetime.now() or req.status not in {"pending_profile", "returned"}:
        raise HTTPException(404, "登记链接无效或已过期")
    return {"full_name": req.full_name, "department_options": DEPARTMENTS, "projects": [{"id": p.id, "name": p.name} for p in session.exec(select(Project)).all()]}

@router.post("/public/{token}")
def submit_public_request(token: str, data: ProfileSubmission, session: Session = Depends(get_session)):
    if data.department not in DEPARTMENTS:
        raise HTTPException(400, "所属部门不在允许范围")
    req = session.exec(select(OnboardingRequest).where(OnboardingRequest.token == token)).first()
    if not req or req.expires_at < datetime.now() or req.status not in {"pending_profile", "returned"}:
        raise HTTPException(404, "登记链接无效或已过期")
    req.full_name, req.department = data.full_name.strip(), data.department
    req.password_hash = get_password_hash(data.password)
    req.requested_project_name, req.requested_position = data.project_name.strip(), data.position.strip()
    req.status, req.submitted_at, req.updated_at = "pending_review", datetime.now(), datetime.now()
    matches = session.exec(select(Project).where(Project.name.contains(req.requested_project_name))).all() if req.requested_project_name else []
    if len(matches) == 1: req.matched_project_id = matches[0].id
    session.add(req); session.commit()
    _notify_reviewer(session, req)
    return {"ok": True, "message": "信息已提交，等待管理员审核"}

@router.get("/requests")
def list_requests(session: Session = Depends(get_session), _admin: User = Depends(deps.get_current_admin_user)):
    rows = session.exec(select(OnboardingRequest).order_by(OnboardingRequest.created_at.desc())).all()
    projects = {p.id: p.name for p in session.exec(select(Project)).all()}
    return [{"id": r.id, "status": r.status, "full_name": r.full_name, "department": r.department, "feishu_name": r.feishu_name, "requested_project_name": r.requested_project_name, "requested_position": r.requested_position, "matched_project_id": r.matched_project_id, "matched_project_name": projects.get(r.matched_project_id, ""), "created_at": r.created_at, "submitted_at": r.submitted_at} for r in rows]

@router.post("/requests/{request_id}/approve")
def approve_request(request_id: int, data: Approval, session: Session = Depends(get_session), _admin: User = Depends(deps.get_current_admin_user)):
    req = session.get(OnboardingRequest, request_id)
    if not req or req.status != "pending_review": raise HTTPException(400, "申请不可审核")
    if data.department not in DEPARTMENTS: raise HTTPException(400, "所属部门不合法")
    if data.matched_project_id and not session.get(Project, data.matched_project_id): raise HTTPException(400, "项目不存在")
    user = User(username=_username(data.full_name, session), full_name=data.full_name, department=data.department, role=data.role, hashed_password=req.password_hash, must_change_password=True, agent_access_json=__import__('json').dumps(data.agent_keys), agent_access_configured=True)
    session.add(user); session.flush()
    binding = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.feishu_union_id == req.feishu_union_id)).first()
    if binding is None: binding = FeishuUserBinding(feishu_union_id=req.feishu_union_id, feishu_open_id=req.feishu_open_id, feishu_name=req.feishu_name)
    binding.system_user_id, binding.is_active, binding.updated_at = user.id, True, datetime.now(); session.add(binding)
    if data.matched_project_id and data.position:
        item = PersonnelPlanItem(project_id=data.matched_project_id, role=data.position, responsibilities="入职登记确认", count=1)
        item.assigned_users = [user]; session.add(item)
    req.full_name, req.department, req.approved_role, req.matched_project_id, req.requested_position = data.full_name, data.department, data.role, data.matched_project_id, data.position
    req.system_user_id, req.status, req.reviewed_at, req.updated_at = user.id, "approved", datetime.now(), datetime.now(); session.add(req)
    session.commit()
    from app.services.feishu_onboarding_worker import _send_text
    config = session.exec(select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)).first()
    bots = {b.agent_key: b.bot_name for b in session.exec(select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)).all()}
    names = [bots.get(key, key) for key in data.agent_keys]
    if config:
        _send_text(config.app_id, config.app_secret, req.feishu_open_id, f"您的账号已创建。系统登录地址：guankullm.top\n系统账号：{user.username}\n密码：请使用您登记时设置的密码\n可用 Agent：{'、'.join(names) or '暂未配置'}\n请在飞书左上角搜索栏搜索对应 Agent 名称后发送消息。首次登录后请及时修改密码。")
    return {"ok": True, "username": user.username, "system_user_id": user.id}

@router.post("/requests/create")
def create_request(feishu_union_id: str, feishu_name: str = "", feishu_open_id: str = "", session: Session = Depends(get_session), _admin: User = Depends(deps.get_current_admin_user)):
    """Admin fallback for existing unbound Feishu members; event handler will call the same lifecycle."""
    req = session.exec(select(OnboardingRequest).where(OnboardingRequest.feishu_union_id == feishu_union_id)).first()
    if req and req.status not in {"expired", "returned"}: raise HTTPException(409, "该成员已有进行中的登记")
    if not req:
        req = OnboardingRequest(feishu_union_id=feishu_union_id, token=secrets.token_urlsafe(32), expires_at=datetime.now() + timedelta(days=7))
    req.feishu_name, req.feishu_open_id, req.status, req.expires_at, req.updated_at = feishu_name, feishu_open_id, "pending_profile", datetime.now()+timedelta(days=7), datetime.now()
    session.add(req); session.commit(); session.refresh(req)
    return {"ok": True, "token": req.token, "url": f"/onboarding/{req.token}"}
