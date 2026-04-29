from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from sqlmodel import Session
from app.api.deps import get_session, get_current_user
from app.services.chat_service import chat_general_consulting
from app.services.agent_service import chat_with_assistant
from app.models.user import User
from app.services.assistant_job_service import create_job, get_job, run_job

router = APIRouter(tags=["chat"])

class ChatMessage(BaseModel):
    role: str
    content: str
    tool_call_id: Optional[str] = None
    name: Optional[str] = None

class GeneralChatRequest(BaseModel):
    query: str
    history: List[ChatMessage] = []

@router.post("/general")
async def general_chat(
    request: GeneralChatRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    General Consulting Chat Endpoint.
    Returns a streaming response.
    """
    try:
        # Convert Pydantic models to dicts
        history_dicts = [msg.dict(exclude_none=True) for msg in request.history]
        
        # Generator for streaming
        def generate():
            for chunk in chat_general_consulting(
                request.query,
                history_dicts,
                session,
                current_user,
            ):
                yield chunk

        return StreamingResponse(generate(), media_type="text/plain")
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/assistant")
async def ai_assistant_chat(
    request: GeneralChatRequest, 
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """
    AI Assistant Endpoint (OpenClaw style).
    Supports tool calling and system operations.
    Returns a streaming response.
    """
    try:
        # Convert Pydantic models to dicts
        history_dicts = [msg.dict(exclude_none=True) for msg in request.history]
        
        # Generator for streaming
        def generate():
            for chunk in chat_with_assistant(request.query, history_dicts, current_user, session):
                yield chunk

        return StreamingResponse(generate(), media_type="text/plain")
        
    except Exception as e:
        print(f"Assistant Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

class AssistantSubmitResponse(BaseModel):
    job_id: str
    status: str
    message: str

@router.post("/assistant/submit", response_model=AssistantSubmitResponse)
async def assistant_submit(
    request: GeneralChatRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user)
):
    history_dicts = [msg.dict(exclude_none=True) for msg in request.history]
    job = create_job(current_user.id, request.query, history_dicts)
    background_tasks.add_task(run_job, job.id)
    return {
        "job_id": job.id,
        "status": job.status,
        "message": "任务已受理，系统正在后台处理。"
    }

class AssistantJobStatusResponse(BaseModel):
    job_id: str
    status: str
    result: Optional[str] = None
    error: Optional[str] = None
    updated_at: str

@router.get("/assistant/jobs/{job_id}", response_model=AssistantJobStatusResponse)
async def assistant_job_status(job_id: str, current_user: User = Depends(get_current_user)):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.user_id != current_user.id and current_user.role != "Administrator":
        raise HTTPException(status_code=403, detail="Not authorized")
    return {
        "job_id": job.id,
        "status": job.status,
        "result": job.result,
        "error": job.error,
        "updated_at": job.updated_at.isoformat()
    }
