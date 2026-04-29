from fastapi import APIRouter, Depends, HTTPException, Body, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from typing import List, Optional, Dict, Any
from urllib.parse import quote
from sqlmodel import Session, select
from app.database import get_session
from app.models.editor import (
    EditorDocument, 
    EditorDocumentCreate, 
    EditorDocumentRead, 
    EditorDocumentUpdate,
    SuggestionRequest,
    PolishRequest,
    MeetingMinutesRequest,
    FeasibilityStructureRequest,
    FeasibilityGenerateRequest,
    ReportExportRequest,
    PlanStructureRequest,
    PlanGenerateRequest,
    MonthlyStructureRequest,
    MonthlyGenerateRequest,
    MonthlyFullGenerateRequest,
    SummaryStructureRequest,
    SummaryGenerateRequest,
    FileCheckResult,
    FileCheckIssue
)
from app.models.project import Project, Task, WorkLog
from app.models.risk import RiskRecord
from app.models.knowledge import KnowledgeItem
from app.services import editor_service
from app.services.file_check_service import check_file_consistency, fix_document_issues, rewrite_file_style
from app.services.knowledge_service import search_knowledge_with_priority, format_knowledge_context
from app.services.document_parser import extract_text_from_file
from app.models.system import SystemConfig
from app.core.config import settings
from app.api import deps
from app.models.user import User
from app.models.user import UserRole
from datetime import datetime
import requests
import os
import uuid
import shutil
from app.services.api_key_service import get_api_key

router = APIRouter()

# --- Document CRUD ---

@router.get("/documents", response_model=List[EditorDocumentRead])
def get_documents(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    """
    Get all documents.
    """
    return session.exec(select(EditorDocument).order_by(EditorDocument.updated_at.desc())).all()

@router.post("/documents", response_model=EditorDocumentRead)
def create_document(
    doc: EditorDocumentCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    """
    Create a new document.
    """
    db_doc = EditorDocument.from_orm(doc)
    session.add(db_doc)
    session.commit()
    session.refresh(db_doc)
    return db_doc

@router.patch("/documents/{doc_id}", response_model=EditorDocumentRead)
def update_document(
    doc_id: int,
    doc_update: EditorDocumentUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    """
    Update a document.
    """
    db_doc = session.get(EditorDocument, doc_id)
    if not db_doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    doc_data = doc_update.dict(exclude_unset=True)
    for key, value in doc_data.items():
        setattr(db_doc, key, value)
        
    db_doc.updated_at = datetime.now()
    session.add(db_doc)
    session.commit()
    session.refresh(db_doc)
    return db_doc

@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    """
    Delete a document.
    """
    doc = session.get(EditorDocument, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    session.delete(doc)
    session.commit()
    return {"ok": True}

# --- AI Features ---

@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...), 
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Transcribe audio file using backend ASR (Aliyun DashScope/Qwen).
    """
    # 1. Save temp file
    temp_filename = f"temp_audio_{uuid.uuid4()}_{file.filename}"
    temp_path = os.path.join(settings.UPLOADS_DIR, temp_filename)
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # 2. Get Config for ASR
        # API keys are managed by server config/env; do not read stale DB key values.
        qwen_key = get_api_key(session, "qwen")
        
        if qwen_key:
            try:
                # Direct REST API call to DashScope Paraformer to avoid SDK dependency issues
                # This is a synchronous call for short audio (Paraformer Realtime/Short)
                # Official Endpoint for file upload might be complex, but let's try standard ASR REST if available
                # or fallback to SDK if installed. 
                # Since user provided a key, let's try to use it properly.
                
                # Check if dashscope is installed
                import dashscope
                dashscope.api_key = qwen_key
                
                # Use Paraformer for file transcription
                from dashscope.audio.asr import Recognition
                
                # Note: DashScope requires file path or URL. We have a local file path.
                # Format: file://...
                # Note: On Windows, file://D:/path might be interpreted incorrectly by some libs if not formatted as file:///D:/path
                # But DashScope SDK documentation suggests using local file path string directly is supported for some calls,
                # or properly formatted URL.
                # Let's try passing absolute path directly first, if that fails, we try standard file URI.
                
                abs_path = os.path.abspath(temp_path)
                
                # Check file size
                if os.path.getsize(abs_path) == 0:
                     return {"text": "【转录失败】上传的音频文件为空。"}

                # Use 'paraformer-v1' (File Transcription) via Transcription Class
                # Standard 'Recognition' class is for Short Sentence (Realtime).
                # 'Transcription' class is for long audio files and supports more formats (including WebM/Opus).
                
                from dashscope.audio.asr import Transcription
                import wave
                import audioop
                
                # Preprocess Audio using python standard libs (wave, audioop)
                # Goal: Convert to 16000Hz, Mono, 16-bit PCM WAV to ensure DashScope compatibility without ffmpeg
                try:
                    processed_filename = f"processed_{uuid.uuid4()}.wav"
                    processed_path = os.path.join(settings.UPLOADS_DIR, processed_filename)
                    
                    with wave.open(abs_path, 'rb') as wav_in:
                        params = wav_in.getparams()
                        n_channels = params.nchannels
                        sampwidth = params.sampwidth
                        framerate = params.framerate
                        n_frames = params.nframes
                        audio_data = wav_in.readframes(n_frames)
                        
                        # 1. Convert to Mono
                        if n_channels != 1:
                            # tomono(fragment, width, lfactor, rfactor)
                            audio_data = audioop.tomono(audio_data, sampwidth, 1, 0) # Take Left channel
                            n_channels = 1
                            
                        # 2. Resample to 16000Hz
                        target_rate = 16000
                        if framerate != target_rate:
                            # ratecv(fragment, width, nchannels, inrate, outrate, state[, weightA[, weightB]])
                            audio_data, _ = audioop.ratecv(audio_data, sampwidth, n_channels, framerate, target_rate, None)
                            framerate = target_rate
                            
                        # 3. Write processed file
                        with wave.open(processed_path, 'wb') as wav_out:
                            wav_out.setnchannels(1)
                            wav_out.setsampwidth(sampwidth) # Keep original bit depth (usually 2 for 16-bit)
                            wav_out.setframerate(target_rate)
                            wav_out.writeframes(audio_data)
                            
                    # Use the processed file for upload
                    upload_path = processed_path
                    
                except wave.Error as wav_err:
                    # If wave.open fails, it might not be a valid WAV or is some other format.
                    # Fallback to original file and hope for the best.
                    print(f"WAV preprocessing failed: {wav_err}, using original file.")
                    upload_path = abs_path
                except Exception as e:
                    print(f"Audio preprocessing error: {e}, using original file.")
                    upload_path = abs_path

                # Standardize path with triple slash for Windows URI
                safe_path = os.path.abspath(upload_path).replace("\\", "/")
                file_url_local = f"file:///{safe_path}"
                
                # Submit Async Task
                # DashScope Transcription (Paraformer-v1) usually requires a public URL or OSS URL.
                # Local 'file://' URIs often fail because the server cannot access the client's filesystem.
                # We try it anyway (in case of local deployment or SDK magic), but we MUST have a robust fallback.
                
                transcribe_response = None
                task_id = "N/A"
                
                try:
                    task_response = Transcription.async_call(
                        model='paraformer-v1',
                        file_urls=[file_url_local]
                    )
                    task_id = task_response.output.task_id
                    transcribe_response = Transcription.wait(task=task_id)
                except Exception as task_err:
                    print(f"Transcription Task Error: {task_err}")
                    # If async_call fails immediately, we proceed to fallback
                    pass
                
                final_response = None
                
                # Check Transcription Result
                if transcribe_response and transcribe_response.status_code == 200:
                    if transcribe_response.output['task_status'] == 'SUCCEEDED':
                        # Success flow
                        results = transcribe_response.output.get('results', [])
                        full_text = ""
                        for res in results:
                            if 'sentences' in res:
                                for sent in res['sentences']:
                                    full_text += sent.get('text', '')
                            elif 'text' in res:
                                full_text += res['text']
                        
                        if not full_text:
                            final_response = {"text": "【转录完成】但未识别到有效内容。"}
                        else:
                            final_response = {"text": full_text}
                    else:
                        # Transcription failed
                        error_msg = transcribe_response.output.get('message', '无详细信息')
                        print(f"Transcription Failed (TaskID: {task_id}, Msg: {error_msg}), attempting fallback to Recognition...")
                else:
                    if transcribe_response:
                        print(f"Transcription Request Failed: {transcribe_response.message}")
                    else:
                        print("Transcription Request Failed (No Response)")

                # Fallback Logic: If Transcription failed or didn't run
                if not final_response:
                    print("Entering Fallback Mode: Recognition (Paraformer-Realtime)")
                    
                    # Try Realtime Recognition for short audio or if file URI failed
                    rec = Recognition(model='paraformer-realtime-v1', format='wav', sample_rate=16000, callback=None)
                    
                    # Read file content
                    with open(upload_path, 'rb') as f:
                        audio_content = f.read()
                        
                    rec_result = rec.call(audio_content)
                    
                    if rec_result.status_code == 200:
                        text = ""
                        if 'sentences' in rec_result.output:
                             for s in rec_result.output['sentences']:
                                 text += s.get('text', '')
                        else:
                             text = rec_result.output.get('text', '')
                             
                        if text:
                            final_response = {"text": text}
                        else:
                            # Both failed
                            t_msg = transcribe_response.output.get('message', '') if transcribe_response else "Request Failed"
                            r_msg = rec_result.message
                            final_response = {"text": f"【转录失败】主模式: {t_msg} | 备用模式: {r_msg}"}
                    else:
                        # Both failed
                        t_msg = transcribe_response.output.get('message', '') if transcribe_response else "Request Failed"
                        r_msg = rec_result.message
                        final_response = {"text": f"【转录失败】主模式: {t_msg} | 备用模式: {r_msg}"}
                        
                # Cleanup processed file
                if upload_path != abs_path and os.path.exists(upload_path):
                    try:
                        os.remove(upload_path)
                    except:
                        pass
                
                return final_response

            except ImportError:
                # If dashscope not installed, try REST API or return message
                return {"text": "【系统提示】服务器缺少 dashscope SDK，但已配置 API Key。请在服务器执行 `pip install dashscope` 以启用真实转录。"}
            except Exception as e:
                 return {"text": f"【转录异常】{str(e)}"}
        
        else:
             return {"text": "【系统提示】未配置通义千问(Qwen) API Key。"}

    except Exception as e:
        print(f"Transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Cleanup
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass

@router.post("/monitor/api-test")
def monitor_api_connection(
    service: str = Body(..., embed=True),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN))
):
    """
    Test connectivity to external APIs (DashScope/DeepSeek).
    """
    if service == 'dashscope':
        key = get_api_key(session, "qwen")
        if not key:
            return {"status": "failed", "message": "No API Key configured"}
        # Simple HTTP check to Aliyun
        try:
            # Check model list or generic endpoint
            resp = requests.get(
                "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                headers={"Authorization": f"Bearer {key}"},
                timeout=5,
                proxies={"http": None, "https": None},
            )
            # 405 or 400 is fine, means connected. ConnectionError means blocked.
            return {"status": "success", "message": f"Connected to DashScope (Code: {resp.status_code})"}
        except Exception as e:
            return {"status": "failed", "message": str(e)}
            
    return {"status": "unknown", "message": "Unknown service"}

@router.post("/suggestions")
def get_suggestions(
    request: SuggestionRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Get AI suggestions for writing a document based on project context and user description.
    """
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base with priority
    search_query = f"{request.sub_type} {request.description}"
    relevant_items = search_knowledge_with_priority(search_query, request.project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    suggestion = editor_service.generate_letter_suggestions(
        project=project,
        sub_type=request.sub_type,
        target_audience=request.target_audience,
        description=request.description,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )
    
    return {"suggestion": suggestion}

@router.post("/polish")
def polish_content(
    request: PolishRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Polish the document content using AI.
    """
    polished_content = editor_service.polish_letter_content(
        content=request.content,
        sub_type=request.sub_type,
        target_audience=request.target_audience,
        current_user=current_user,
        session=session,
    )
    return {"polished_content": polished_content}

# --- Feasibility Report Endpoints ---

@router.post("/feasibility/structure")
def get_feasibility_structure_endpoint(
    request: FeasibilityStructureRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    structure = editor_service.get_feasibility_structure(
        report_type=request.report_type,
        project=project,
        link_project=request.link_project
    )
    return {"structure": structure}

@router.post("/feasibility/generate_section")
def generate_feasibility_section_endpoint(
    request: FeasibilityGenerateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base with priority
    search_query = f"可行性研究报告 {request.section_title} {request.user_input or ''}"
    relevant_items = search_knowledge_with_priority(search_query, request.project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    content = editor_service.generate_feasibility_section(
        project=project,
        section_title=request.section_title,
        user_input=request.user_input,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )
    return {"content": content}

# --- Project Management Plan Endpoints ---

@router.post("/plan/structure")
def get_plan_structure_endpoint(
    request: PlanStructureRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    structure = editor_service.get_plan_structure(project)
    return {"structure": structure}

@router.post("/plan/generate_section")
def generate_plan_section_endpoint(
    request: PlanGenerateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base with priority
    search_query = f"项目管理规划 {request.section_title} {request.user_input or ''}"
    relevant_items = search_knowledge_with_priority(search_query, request.project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    content = editor_service.generate_plan_section(
        project=project,
        section_title=request.section_title,
        user_input=request.user_input,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )
    return {"content": content}

# --- Monthly Report Endpoints ---

@router.post("/monthly/structure")
def get_monthly_structure_endpoint(
    request: MonthlyStructureRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    structure = editor_service.get_monthly_structure(project, request.month)
    return {"structure": structure}

@router.post("/monthly/generate")
def generate_full_monthly_endpoint(
    request: MonthlyFullGenerateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Generate FULL monthly report content based on project data.
    """
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Fetch related data
    tasks = session.exec(select(Task).where(Task.project_id == project.id)).all()
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == project.id)).all()
    risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project.id)).all()
    # For documents, we might need a specific query or pass empty for now
    documents = session.exec(select(EditorDocument).where(EditorDocument.project_id == project.id)).all()

    content = editor_service.generate_full_monthly_report(
        project=project,
        month=request.month,
        tasks=tasks,
        logs=logs,
        risks=risks,
        documents=documents
    )
    return {"content": content}

@router.post("/monthly/generate_section")
def generate_monthly_section_endpoint(
    request: MonthlyGenerateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base with priority
    search_query = f"项目月报 {request.section_title} {request.user_input or ''}"
    relevant_items = search_knowledge_with_priority(search_query, request.project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    content = editor_service.generate_monthly_section(
        project=project,
        month=request.month,
        section_title=request.section_title,
        user_input=request.user_input,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )
    return {"content": content}

# --- Summary Report Endpoints ---

@router.post("/summary/structure")
def get_summary_structure_endpoint(
    request: SummaryStructureRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    structure = editor_service.get_summary_structure(project)
    return {"structure": structure}

@router.post("/summary/generate_section")
def generate_summary_section_endpoint(
    request: SummaryGenerateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base with priority
    search_query = f"项目总结报告 {request.section_title} {request.user_input or ''}"
    relevant_items = search_knowledge_with_priority(search_query, request.project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    content = editor_service.generate_summary_section(
        project=project,
        section_title=request.section_title,
        user_input=request.user_input,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )
    return {"content": content}

# --- File Check & Rewrite ---

@router.post("/check-consistency", response_model=FileCheckResult)
async def check_consistency_endpoint(
    project_id: int = Form(...),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Check uploaded file consistency against project info and policies.
    """
    # Save temp
    temp_filename = f"check_{uuid.uuid4()}_{file.filename}"
    temp_path = os.path.join(settings.UPLOADS_DIR, temp_filename)
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        content = extract_text_from_file(temp_path)
        if not content:
            raise HTTPException(status_code=400, detail="Could not extract text from file")
            
        return check_file_consistency(
            session,
            project_id,
            content,
            current_user=current_user,
        )
    except Exception as e:
        print(f"Check error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass

@router.post("/fix-document")
async def fix_document_endpoint(
    payload: Dict[str, Any], # content, issues, project_id
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Apply AI fixes to the document based on identified issues.
    """
    project_id = payload.get("project_id")
    content = payload.get("content")
    issues_data = payload.get("issues", [])
    
    # Reconstruct issue objects
    issues = [FileCheckIssue(**i) for i in issues_data]
    
    fixed_content = fix_document_issues(
        session,
        project_id,
        content,
        issues,
        current_user=current_user,
    )
    return {"fixed_content": fixed_content}

@router.post("/rewrite-document")
async def rewrite_document_endpoint(
    project_id: int = Form(...),
    source_file: UploadFile = File(...),
    target_file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Rewrite source file content to match target file style/format.
    """
    # Save temp files
    source_path = os.path.join(settings.UPLOADS_DIR, f"source_{uuid.uuid4()}_{source_file.filename}")
    target_path = os.path.join(settings.UPLOADS_DIR, f"target_{uuid.uuid4()}_{target_file.filename}")
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)
    
    try:
        with open(source_path, "wb") as buffer:
            shutil.copyfileobj(source_file.file, buffer)
        with open(target_path, "wb") as buffer:
            shutil.copyfileobj(target_file.file, buffer)
            
        source_content = extract_text_from_file(source_path)
        target_content = extract_text_from_file(target_path)
        
        if not source_content or not target_content:
             raise HTTPException(status_code=400, detail="Could not extract text from one or both files")
             
        rewritten_content = rewrite_file_style(
            session,
            project_id,
            source_content,
            target_content,
            current_user=current_user,
        )
        return {"rewritten_content": rewritten_content}
        
    except Exception as e:
        print(f"Rewrite error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Cleanup
        for p in [source_path, target_path]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except:
                    pass
