from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import os
import time
from app.core.config import settings
from app.core.request_context import set_request_user_id
from app.database import create_db_and_tables
from app.api import projects, suppliers, knowledge, risks, users, tasks, cost, evaluation, contracts, auth, system, dashboard, chat, training, video_risk, token_usage, lobster, agents, generated_files, document_governance, hermes_persona, hermes_control, schedules, daily_logs, personnel, file_tasks, feishu, feishu_reports, feishu_push, onboarding
from app.models.system import AccessLog
from jose import jwt, JWTError
from app.core import security
from sqlmodel import Session
from app.database import engine

app = FastAPI(title=settings.PROJECT_NAME, openapi_url=f"{settings.API_V1_STR}/openapi.json")

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    print(f"Validation Error: {exc.errors()}", flush=True)
    try:
        body = await request.body()
        print(f"Body: {body.decode()}", flush=True)
    except:
        print("Could not read body", flush=True)
        
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "body": str(exc)},
    )

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = None

    # Extract user info if available
    auth_header = request.headers.get("Authorization")
    user_id = None
    username = None
    is_registered = False

    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
        try:
            payload = jwt.decode(token, security.SECRET_KEY, algorithms=[security.ALGORITHM])
            user_id = int(payload.get("sub"))
            is_registered = True
            with Session(engine) as session:
                from app.models.user import User

                user = session.get(User, user_id)
                if user:
                    username = user.full_name or user.username
        except:
            pass

    # Expose current request user_id for downstream token accounting fallback.
    set_request_user_id(user_id)
    try:
        response = await call_next(request)
    finally:
        # Clear per-request context to avoid cross-request leakage.
        set_request_user_id(None)

    process_time = time.time() - start_time
            
    # Log to DB (Non-blocking ideally, but here sync for simplicity)
    try:
        # Filter out OPTIONS and static files to reduce noise
        if request.method != "OPTIONS" and not request.url.path.startswith("/static"):
            with Session(engine) as session:
                log_entry = AccessLog(
                    ip_address=request.client.host,
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                    process_time=process_time,
                    user_id=user_id,
                    username=username,
                    is_registered=is_registered
                )
                session.add(log_entry)
                session.commit()
    except Exception as e:
        print(f"Failed to write access log: {e}")

    print(f"Request Completed: {request.method} {request.url} - Status: {response.status_code} - Time: {process_time:.2f}s", flush=True)
    return response

# Restrict CORS to configured origins instead of wildcard.
allow_origins = [origin.strip() for origin in settings.CORS_ALLOW_ORIGINS.split(",") if origin.strip()]
if not allow_origins:
    allow_origins = ["http://localhost:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
os.makedirs(settings.RAG_STORAGE_PATH, exist_ok=True)
app.mount("/static", StaticFiles(directory=settings.UPLOADS_DIR), name="static")

@app.on_event("startup")
def on_startup():
    from app.database import _enable_db_wal
    _enable_db_wal()
    create_db_and_tables()

    # Start MCP Server (Hermes 内部工具接口)
    from app.services.mcp_server import start_mcp_server
    start_mcp_server()

    # Seed initial data — users + migration
    from app.database import engine
    from sqlmodel import Session, select
    from app.models.user import User, UserRole
    from app.core.security import get_password_hash
    
    with Session(engine) as session:
        # Check if admin exists
        admin = session.exec(select(User).where(User.username == "admin")).first()
        # Ensure admin is at id=1 for system compatibility
        import sqlalchemy as sa
        admin_at_1 = session.exec(sa.text("SELECT id FROM user WHERE id=1")).first()
        if admin and admin.id != 1 and not admin_at_1:
            # Move admin to id=1: delete current, insert at id=1
            session.delete(admin); session.commit()
            session.exec(sa.text(
                "INSERT INTO user (id, username, full_name, role, hashed_password, email, is_active, years_of_experience, permissions_json) "
                "VALUES (1, 'admin', 'System Administrator', 'ADMIN', :pwd, 'admin@example.com', 1, 0, '[]')"
            ), {'pwd': get_password_hash("admin")})
            session.commit()
            admin = session.get(User, 1)
            print("Moved admin to id=1")

        if not admin:
            # Try insert at id=1 first
            if not admin_at_1:
                session.exec(sa.text(
                    "INSERT INTO user (id, username, full_name, role, hashed_password, email, is_active, created_at) "
                    "VALUES (1, 'admin', 'System Administrator', 'Administrator', :pwd, 'admin@example.com', 1, datetime('now'))"
                ), {'pwd': get_password_hash("admin")})
                session.commit()
                admin = session.get(User, 1)
                if admin:
                    print("Created admin user at id=1")
            else:
                admin = User(
                    username="admin",
                    full_name="System Administrator",
                    role=UserRole.ADMIN,
                    hashed_password=get_password_hash("admin"),
                    email="admin@example.com"
                )
                session.add(admin)
                session.commit()
                print("Created initial admin user (auto-id)")
        else:
            admin_updated = False
            # Update admin password if it doesn't have one (migration)
            if not admin.hashed_password:
                 admin.hashed_password = get_password_hash("admin")
                 admin_updated = True
                 print("Updated admin password hash")
            if admin_updated:
                 session.add(admin)
                 session.commit()

        guest = session.exec(select(User).where(User.username == "guest_demo")).first()
        if not guest:
            guest = User(
                username="guest_demo",
                full_name="游客演示账户",
                role=UserRole.GUEST,
                hashed_password=get_password_hash("guest_demo"),
                email="guest@example.com",
                is_active=True
            )
            session.add(guest)
            session.commit()
            print("Created guest demo user")
        else:
            guest_updated = False
            if guest.role != UserRole.GUEST:
                guest.role = UserRole.GUEST
                guest_updated = True
            if not guest.hashed_password:
                guest.hashed_password = get_password_hash("guest_demo")
                guest_updated = True
            if not guest.full_name:
                guest.full_name = "游客演示账户"
                guest_updated = True
            if guest_updated:
                session.add(guest)
                session.commit()

        # Auto-sync system users to personnel table
        from app.models.personnel import Personnel
        active_users = session.exec(select(User).where(User.is_active == True, User.role != UserRole.GUEST)).all()
        existing_sync_ids = set(p.system_user_id for p in session.exec(select(Personnel)).all() if p.system_user_id)
        for u in active_users:
            if u.id not in existing_sync_ids:
                p = Personnel(
                    name=u.full_name or u.username,
                    system_user_id=u.id,
                    department="未分配",
                    titles=u.title or "[]",
                    qualifications=u.certificates or "[]",
                )
                session.add(p)
        session.commit()

        # One-time knowledge tag migration
        try:
            from app.database import _migrate_knowledge_tags
            _migrate_knowledge_tags(session)
        except Exception as e:
            print(f"Tag migration skipped: {e}")


@app.on_event("shutdown")
def on_shutdown():
    """Web 服务关闭 — 不管理任何后台进程，由 guanku_daemon 独立管理。"""
    pass


@app.get("/")
def root():
    return {"message": "Engineering Consulting Assistant API"}

app.include_router(projects.router, prefix=f"{settings.API_V1_STR}/projects", tags=["projects"])
app.include_router(tasks.router, prefix=f"{settings.API_V1_STR}/tasks", tags=["tasks"])
app.include_router(cost.router, prefix=f"{settings.API_V1_STR}/cost", tags=["cost"])
app.include_router(suppliers.router, prefix=f"{settings.API_V1_STR}/suppliers", tags=["suppliers"])
app.include_router(risks.router, prefix=f"{settings.API_V1_STR}/risks", tags=["risks"])
app.include_router(users.router, prefix=f"{settings.API_V1_STR}/users", tags=["users"])
app.include_router(evaluation.router, prefix=f"{settings.API_V1_STR}/evaluation", tags=["evaluation"])
app.include_router(contracts.router, prefix=f"{settings.API_V1_STR}/contracts", tags=["contracts"])
app.include_router(auth.router, prefix=f"{settings.API_V1_STR}/auth", tags=["auth"])
app.include_router(system.router, prefix=f"{settings.API_V1_STR}/system", tags=["system"])
app.include_router(dashboard.router, prefix=f"{settings.API_V1_STR}/dashboard", tags=["dashboard"])
app.include_router(chat.router, prefix=f"{settings.API_V1_STR}/chat", tags=["chat"])
app.include_router(training.router, prefix=f"{settings.API_V1_STR}/training", tags=["training"])
app.include_router(video_risk.router, prefix=f"{settings.API_V1_STR}/video-risk", tags=["video-risk"])
app.include_router(token_usage.router, prefix=f"{settings.API_V1_STR}/token-usage", tags=["token-usage"])
app.include_router(lobster.router, prefix=f"{settings.API_V1_STR}", tags=["lobster"])
app.include_router(agents.router, prefix=f"{settings.API_V1_STR}", tags=["agents"])
app.include_router(generated_files.router, prefix=f"{settings.API_V1_STR}/generated-files", tags=["generated-files"])
app.include_router(document_governance.router, prefix=f"{settings.API_V1_STR}/document-governance", tags=["document-governance"])
app.include_router(hermes_persona.router, prefix=f"{settings.API_V1_STR}", tags=["hermes-persona"])
app.include_router(hermes_control.router, prefix=f"{settings.API_V1_STR}", tags=["hermes-control"])
app.include_router(knowledge.router, prefix=f"{settings.API_V1_STR}/knowledge", tags=["knowledge"])
app.include_router(schedules.router, prefix=f"{settings.API_V1_STR}/schedules", tags=["schedules"])
app.include_router(daily_logs.router, prefix=f"{settings.API_V1_STR}/daily-logs", tags=["daily-logs"])
app.include_router(personnel.router, prefix=f"{settings.API_V1_STR}/personnel", tags=["personnel"])
app.include_router(file_tasks.router, prefix=f"{settings.API_V1_STR}/file-tasks", tags=["file-tasks"])
app.include_router(feishu.router, prefix=f"{settings.API_V1_STR}/feishu", tags=["feishu"])
app.include_router(feishu_reports.router, prefix=f"{settings.API_V1_STR}/feishu/reports", tags=["feishu-reports"])
app.include_router(feishu_push.router, prefix=f"{settings.API_V1_STR}/feishu/push", tags=["feishu-push"])
app.include_router(onboarding.router, prefix=f"{settings.API_V1_STR}/onboarding", tags=["onboarding"])
