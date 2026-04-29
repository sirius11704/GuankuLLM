from typing import Generator, Optional, Iterable
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from pydantic import ValidationError
from sqlmodel import Session
from app.database import get_session
from app.models.user import User, UserRole
from app.core import security
from app.core.config import settings

# auto_error=False allows us to handle the missing token manually.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

def get_current_user(
    session: Session = Depends(get_session),
    token: Optional[str] = Depends(oauth2_scheme)
) -> User:
    if not token:
        print("DEBUG: Authorization header missing or no token provided.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated - Missing Token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = jwt.decode(
            token, security.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = payload.get("sub")
        if token_data is None:
            print(f"DEBUG: Token validation failed - No sub in payload. Token: {token[:10]}...")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials - Missing Sub",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except (JWTError, ValidationError) as e:
        print(f"DEBUG: Token validation exception: {e}. Token: {token[:10]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials - Invalid Token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        user_id = int(token_data)
        user = session.get(User, user_id)
    except ValueError:
         print(f"DEBUG: Token sub is not int: {token_data}")
         raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID format",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user:
        print(f"DEBUG: User not found for id: {token_data}")
        # Note: We return 401 here too to avoid leaking user existence, 
        # or 404 if we prefer clarity for the app. 
        # User sees 401 in log, so let's stick to 401 for consistency or 404 if we want to be specific.
        # Previous code used 404. Let's use 401 to force re-login.
        raise HTTPException(status_code=401, detail="User not found")
    
    return user

def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user

def get_current_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != UserRole.ADMIN:
         raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The user doesn't have enough privileges",
        )
    return current_user


def require_roles(*roles: UserRole):
    allowed_roles = set(roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The user doesn't have enough privileges",
            )
        return current_user

    return _checker


def forbid_guest(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role == UserRole.GUEST:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Guest account is read-only",
        )
    return current_user
