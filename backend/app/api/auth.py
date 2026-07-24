from datetime import datetime, timedelta
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session, select
from app.api import deps
from app.core import security
from app.database import get_session
from app.models.user import User
from pydantic import BaseModel

class Token(BaseModel):
    access_token: str; token_type: str; user_id: int; role: str; full_name: str; notes: str = ""; must_change_password: bool = False

router = APIRouter()

@router.post("/login", response_model=Token)
def login_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_session),
) -> Any:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    print(f"Login attempt: username={form_data.username}", flush=True) # Debug log
    user = session.exec(select(User).where(User.username == form_data.username)).first()
    
    if not user:
        print(f"User not found: {form_data.username}", flush=True)
        raise HTTPException(status_code=400, detail="Incorrect username or password")
        
    if not user.hashed_password:
        print(f"User has no password hash: {form_data.username}", flush=True)
        # Fallback for old users or dev mode: accept plain text matching if no hash (or assume empty pw)
        # But per requirements, we want strict admin/admin.
        # If user has no hashed_password, verify against plain text if we want backward compat, 
        # OR force reset.
        # For this turn, we will seed admin correctly.
        # If user typed "admin", and DB has no hash but we assumed "admin" before?
        # Let's reject if no hash, unless it's the very first run and we want to auto-fix?
        # Better: Database seeding should have fixed this.
        raise HTTPException(status_code=400, detail="Account not initialized properly")

    if not security.verify_password(form_data.password, user.hashed_password):
        print(f"Password verification failed for: {form_data.username}", flush=True)
        raise HTTPException(status_code=400, detail="Incorrect username or password")
    
    print(f"Login successful for: {form_data.username}", flush=True)
    user.last_login_at = datetime.now()
    session.add(user)
    session.commit()
    access_token_expires = timedelta(minutes=security.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = security.create_access_token(
        subject=user.id, expires_delta=access_token_expires
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": user.id,
        "role": user.role,
        "full_name": user.full_name,
        "notes": user.notes or "",
        "must_change_password": user.must_change_password,
    }
