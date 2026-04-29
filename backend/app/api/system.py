from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from app.database import get_session
from app.models.system import SystemConfig, AccessLog
from app.models.user import User
from app.api import deps
from pydantic import BaseModel
from datetime import datetime
from app.services.api_key_service import get_api_key, set_api_key, get_key_status, mask_key

router = APIRouter()

class ConfigUpdate(BaseModel):
    active_model: str
    deepseek_api_key: str = "" # Optional/Ignored
    deepseek_base_url: str = ""
    qwen_api_key: str = "" # Optional/Ignored
    qwen_base_url: str = ""
    gpt_api_key: str = ""
    gpt_base_url: str = ""
    gemini_api_key: str = ""
    gemini_base_url: str = ""


class ApiKeyUpdateRequest(BaseModel):
    api_key: str


class ApiKeyStatusResponse(BaseModel):
    provider: str
    configured: bool
    masked_key: str

class AccessLogRead(BaseModel):
    id: int
    timestamp: datetime
    ip_address: str
    method: str
    path: str
    status_code: int
    process_time: float
    username: str = "Anonymous"
    is_registered: bool

@router.get("/config", response_model=Dict[str, str])
def get_system_config(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    configs = session.exec(select(SystemConfig)).all()
    config_dict = {c.key: c.value for c in configs}
    
    # Defaults if missing
    defaults = {
        "active_model": "deepseek",
        "deepseek_api_key": "******", # Masked
        "deepseek_base_url": "https://api.deepseek.com",
        "qwen_api_key": "******", # Masked
        "qwen_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "gpt_api_key": "",
        "gpt_base_url": "https://api.openai.com/v1",
        "gemini_api_key": "",
        "gemini_base_url": "https://generativelanguage.googleapis.com/v1beta/openai"
    }
    
    for k, v in defaults.items():
        if k not in config_dict:
            config_dict[k] = v
    
    # Force mask API keys for security
    config_dict["deepseek_api_key"] = mask_key(get_api_key(session, "deepseek"))
    config_dict["qwen_api_key"] = mask_key(get_api_key(session, "qwen"))
    config_dict["gpt_api_key"] = mask_key(get_api_key(session, "gpt"))
    config_dict["gemini_api_key"] = mask_key(get_api_key(session, "gemini"))
            
    return config_dict

@router.post("/config")
def update_system_config(
    config: ConfigUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    # Only allow updating active_model and base_urls, ignore API keys
    data = config.dict()
    allowed_keys = ["active_model", "deepseek_base_url", "qwen_base_url", "gpt_base_url", "gemini_base_url"]
    
    for key, value in data.items():
        if key not in allowed_keys:
            continue
            
        db_config = session.get(SystemConfig, key)
        if not db_config:
            db_config = SystemConfig(key=key, value=value)
            session.add(db_config)
        else:
            db_config.value = value
            session.add(db_config)
    session.commit()
    return {"message": "Configuration updated (API Keys are managed via server config)"}


@router.get("/api-keys", response_model=List[ApiKeyStatusResponse])
def get_api_key_status(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    status = get_key_status(session)
    providers = ["deepseek", "qwen", "gpt", "gemini"]
    return [
        ApiKeyStatusResponse(
            provider=provider,
            configured=status.get(provider, False),
            masked_key=mask_key(get_api_key(session, provider)),
        )
        for provider in providers
    ]


@router.put("/api-keys/{provider}")
def rotate_provider_api_key(
    provider: str,
    payload: ApiKeyUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    set_api_key(session, provider, payload.api_key)
    return {
        "message": f"{provider} API Key updated",
        "provider": provider,
        "configured": True,
    }

@router.get("/update-log")
def get_update_log(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    try:
        with open("UPDATE_LOG.md", "r", encoding="utf-8") as f:
            content = f.read()
        
        # Parse markdown to separate versions
        import re
        lines = content.split('\n')
        logs = []
        current_log = {}
        buffer = []
        
        # Regex to match version headers like "## v0.3.3 (2026-01-12)"
        version_pattern = re.compile(r"^## (v[\d\.]+) \(([\d-]+)\)")
        
        for line in lines:
            match = version_pattern.match(line)
            if match:
                # Save previous log if exists
                if current_log:
                    current_log["content"] = "\n".join(buffer).strip()
                    logs.append(current_log)
                
                # Start new log
                current_log = {
                    "version": match.group(1),
                    "date": match.group(2),
                    "title": line.strip() # Keep full title for display
                }
                buffer = [] # Reset buffer, don't include header in content if we want separate header
                # Actually, user wants to see the log. Let's include the header in content or render separately.
                # Let's keep the header in content for ReactMarkdown to render nicely, 
                # OR we render header manually and content separately.
                # Let's put header in content so it looks like the original file but chunked.
                buffer.append(line)
            else:
                if current_log: # Only add lines if we are inside a version block
                    buffer.append(line)
        
        # Add the last log
        if current_log:
            current_log["content"] = "\n".join(buffer).strip()
            logs.append(current_log)
            
        return {"logs": logs}
    except Exception as e:
        print(f"Error parsing update log: {e}")
        return {"logs": []}

@router.get("/logs", response_model=List[AccessLogRead])
def get_access_logs(
    limit: int = 100,
    offset: int = 0,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    logs = session.exec(select(AccessLog).order_by(AccessLog.timestamp.desc()).offset(offset).limit(limit)).all()
    
    results = []
    for log in logs:
        results.append(AccessLogRead(
            id=log.id,
            timestamp=log.timestamp,
            ip_address=log.ip_address,
            method=log.method,
            path=log.path,
            status_code=log.status_code,
            process_time=log.process_time,
            username=log.username or "Anonymous",
            is_registered=log.is_registered
        ))
    return results
