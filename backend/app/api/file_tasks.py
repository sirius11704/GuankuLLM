"""WeCom 文件任务 API"""
from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlmodel import Session, select
from app.database import get_session
from app.models.wecom_file_task import WeComFileTask, FileTaskRead
from app.models.user import User, UserRole
from app.api import deps

router = APIRouter()


@router.get("/", response_model=List[FileTaskRead])
def list_my_tasks(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    return session.exec(
        select(WeComFileTask).where(WeComFileTask.user_id == current_user.id)
        .order_by(WeComFileTask.created_at.desc()).limit(20)
    ).all()


@router.get("/pending", response_model=List[FileTaskRead])
def get_pending_tasks(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """获取当前用户的待上传任务"""
    return session.exec(
        select(WeComFileTask).where(
            WeComFileTask.user_id == current_user.id,
            WeComFileTask.status == "pending_upload",
            WeComFileTask.expires_at > datetime.now(),
        ).order_by(WeComFileTask.created_at.desc())
    ).all()


@router.post("/{task_id}/upload")
async def upload_file_for_task(
    task_id: int, file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """为待处理任务上传文件，触发 Hermes 自动处理"""
    task = session.get(WeComFileTask, task_id)
    if not task: raise HTTPException(status_code=404, detail="任务不存在")
    if task.user_id != current_user.id: raise HTTPException(status_code=403, detail="只能上传自己的文件")
    if task.status != "pending_upload": raise HTTPException(status_code=400, detail=f"任务状态为 {task.status}，无法上传")
    if task.is_expired:
        task.status = "expired"; session.add(task); session.commit()
        raise HTTPException(status_code=400, detail="任务已超时，请重新通过企业微信发送文件")

    import os, uuid, shutil
    from app.core.config import settings
    safe_name = f"wecom_{uuid.uuid4().hex[:8]}_{file.filename}"
    upload_dir = os.path.join(settings.UPLOADS_DIR, "wecom_tasks")
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, safe_name)
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    task.uploaded_file_path = file_path; task.uploaded_file_name = file.filename; task.status = "processing"
    session.add(task); session.commit()

    import threading
    threading.Thread(target=_process_uploaded_file, args=(task_id,), daemon=True).start()
    return {"task_id": task_id, "status": "processing", "message": "文件已上传，Hermes 正在分析..."}


@router.get("/{task_id}", response_model=FileTaskRead)
def get_task(task_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    task = session.get(WeComFileTask, task_id)
    if not task: raise HTTPException(status_code=404, detail="任务不存在")
    if task.user_id != current_user.id: raise HTTPException(status_code=403, detail="无权访问")
    return task


def _process_uploaded_file(task_id: int):
    """后台处理上传的文件"""
    import time
    from app.database import engine
    from app.services.document_parser import extract_text_from_file
    from app.services.project_service import call_llm_text

    time.sleep(1)
    with Session(engine) as s:
        task = s.get(WeComFileTask, task_id)
        if not task or not task.uploaded_file_path: return
        try:
            text = extract_text_from_file(task.uploaded_file_path) or ""
            user = s.get(User, task.user_id)
            prompt = f"""用户需求: {task.original_message}
操作描述: {task.action_description or ''}
文件名: {task.uploaded_file_name}
文件内容:\n{(text or '无法解析')[:8000]}

请分析此文件并完成用户需求。"""
            result = call_llm_text(prompt, system_prompt="你是工程咨询AI助手。请用中文。", timeout=180.0,
                current_user=user, session=s, usage_description=f"WeCom文件处理: {task.uploaded_file_name}",
                lobster_agent="knowledge_consultant")
            task.result_text = result; task.status = "done"
            s.add(task); s.commit()

            from app.services.generated_file_service import GeneratedFileService
            GeneratedFileService.auto_save(user_id=task.user_id, title=f"企微文件分析: {task.uploaded_file_name or '文件'}", content_text=result, source_module="wecom")
        except Exception as e:
            task.status = "done"; task.result_text = f"处理异常: {str(e)[:500]}"
            s.add(task); s.commit()
