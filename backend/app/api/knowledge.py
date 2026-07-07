from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, File, UploadFile, Body, BackgroundTasks
from sqlmodel import Session, select
from app.database import get_session
from app.models.knowledge import KnowledgeItem, KnowledgeItemCreate, KnowledgeItemRead, KnowledgeItemReadSummary
from app.models.skill import DistilledSkill, SkillCreate, SkillRead, SkillUpdate
from app.models.project import Project, Task, WorkLog
from app.models.supplier import Supplier
from app.services.knowledge_service import analyze_requirements, query_policy, query_project_data, analyze_and_split_document, STANDARD_TAGS, CATEGORY_PRIORITY
from app.services.token_usage_service import build_token_usage_summary
from app.services.document_parser import extract_text_from_file
import shutil
import os
import json
from pydantic import BaseModel
from app.services.project_service import call_llm_json, call_llm_text
from app.api import deps
from app.models.user import User, UserRole
from app.services.knowledge_parse_job_service import create_job as create_parse_job, get_job as get_parse_job, run_job as run_parse_job
from app.models.system import KnowledgeParseJob


def _forbid_guest_knowledge_detail(current_user: User):
    if current_user.role == UserRole.GUEST:
        raise HTTPException(status_code=403, detail="Guest account can only view knowledge file list")


def _ensure_project_query_allowed(project_id: Optional[int], current_user: User):
    if current_user.role == UserRole.GUEST and project_id not in (None, -1):
        raise HTTPException(status_code=403, detail="Guest account cannot view project knowledge details")

router = APIRouter()

# --- Manual Entry & Deduplication ---

class ManualEntryCheck(BaseModel):
    task_node: str
    content: str

class ManualEntryMerge(BaseModel):
    original_id: int
    new_content: str

@router.post("/check-similarity")
def check_similarity(
    entry: ManualEntryCheck,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    # 1. Search for items with same task_node
    similar_items = session.exec(select(KnowledgeItem).where(
        KnowledgeItem.task_node == entry.task_node
    )).all()
    
    if not similar_items:
        return {"has_similar": False, "items": []}
    
    # 2. Return summary of similar items
    return {
        "has_similar": True,
        "items": [
            {
                "id": item.id,
                "title": item.title,
                "content_summary": item.content_summary,
                "similarity_reason": "Same Task Node"
            }
            for item in similar_items
        ]
    }

@router.post("/merge")
def merge_knowledge(
    merge_req: ManualEntryMerge,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    original = session.get(KnowledgeItem, merge_req.original_id)
    if not original:
        raise HTTPException(status_code=404, detail="Original item not found")
    
    # Use LLM to merge
    system_prompt = "你是一个专业的知识库管理员，擅长整理和合并工程咨询领域的经验知识。"
    prompt = f"""
    现有知识条目内容：
    {original.parsed_content}
    
    新补充的知识内容：
    {merge_req.new_content}
    
    请将两部分内容进行智能合并：
    1. 去除重复信息。
    2. 保留所有关键细节。
    3. 整理成条理清晰的文本。
    
    只返回合并后的文本内容。
    """
    
    merged_content = call_llm_text(prompt, system_prompt, lobster_agent="knowledge_consultant")
    return {"merged_content": merged_content}

class ManualEntryCreate(BaseModel):
    task_node: str
    content: str
    title: str
    project_id: Optional[int] = None

@router.post("/create-manual")
def create_manual_entry(
    entry: ManualEntryCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    # LLM to summarize and tag
    system_prompt = "你是一个知识库助手。"
    prompt = f"""
    内容：{entry.content}
    
    请生成 JSON:
    {{
        "summary": "简短摘要(50字内)",
        "tags": ["tag1", "tag2"],
        "category": "Experience"
    }}
    """
    meta = call_llm_json(prompt, system_prompt, lobster_agent="knowledge_consultant") or {"summary": "无摘要", "tags": [], "category": "Experience"}
    
    db_item = KnowledgeItem(
        title=entry.title,
        category=meta.get("category", "Experience"),
        content_summary=meta.get("summary"),
        file_path="manual_entry", # Placeholder
        tags=",".join(meta.get("tags", [])),
        parsed_content=entry.content,
        task_node=entry.task_node,
        is_manual=True,
        source="Manual",
        project_id=entry.project_id
    )
    
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item

@router.post("/update-content/{item_id}")
def update_item_content(
    item_id: int,
    content: str = Body(..., embed=True),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
        
    item.parsed_content = content
    # Re-summarize? Optional.
    session.add(item)
    session.commit()
    return item

class KnowledgeParseSubmitRequest(BaseModel):
    mode: str = "unparsed"
    limit: int = 500
    fix_titles: bool = True
    fix_meta: bool = True
    uploads_prefix: str = "/root/uploads"

class KnowledgeParseSubmitResponse(BaseModel):
    job_id: str
    status: str
    message: str

@router.post("/parse-jobs/submit", response_model=KnowledgeParseSubmitResponse)
def submit_parse_job(
    request: KnowledgeParseSubmitRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(deps.get_current_user)
):
    if current_user.role != "Administrator":
        raise HTTPException(status_code=403, detail="Only administrator can start parse jobs")
    job = create_parse_job(current_user.id, request.dict())
    background_tasks.add_task(run_parse_job, job.id)
    return {"job_id": job.id, "status": job.status, "message": "知识库后台解析任务已受理"}

class KnowledgeParseJobStatusResponse(BaseModel):
    job_id: str
    status: str
    total: int
    processed: int
    success: int
    failed: int
    result: Optional[str] = None
    error: Optional[str] = None
    updated_at: str

@router.get("/parse-jobs/{job_id}", response_model=KnowledgeParseJobStatusResponse)
def get_parse_job_status(job_id: str, current_user: User = Depends(deps.get_current_user)):
    job = get_parse_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.user_id != current_user.id and current_user.role != "Administrator":
        raise HTTPException(status_code=403, detail="Not authorized")
    return {
        "job_id": job.id,
        "status": job.status,
        "total": job.total,
        "processed": job.processed,
        "success": job.success,
        "failed": job.failed,
        "result": job.result,
        "error": job.error,
        "updated_at": job.updated_at.isoformat()
    }

# ... existing upload code ...

class RequirementsAnalysisRequest(BaseModel):
    scenario: str

class PolicyQueryRequest(BaseModel):
    location: str
    industry: str
    query: str

class DataQueryRequest(BaseModel):
    project_id: int
    query: str

@router.post("/analyze-requirements")
def api_analyze_requirements(
    request: RequirementsAnalysisRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    # 1. Retrieve relevant knowledge from General Library (project_id is NULL)
    # We use a simple keyword matching approach (Poor Man's RAG)
    
    # Fetch all general documents (optimize this in production with vector search)
    general_docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == None)).all()
    
    knowledge_context = ""
    try:
        import jieba
        keywords = list(jieba.cut(request.scenario))
        keywords = [k for k in keywords if len(k) > 1] # Filter out single chars
        print(f"Analysis Keywords: {keywords}")
        
        relevant_chunks = []
        
        for doc in general_docs:
            if not doc.parsed_content and not doc.content_summary:
                continue
                
            score = 0
            # Simple scoring: title match is high value, content match is lower
            for k in keywords:
                if k in doc.title:
                    score += 5
                if doc.parsed_content and k in doc.parsed_content:
                    score += 1
                elif doc.content_summary and k in doc.content_summary:
                    score += 1
            
            if score > 0:
                # Prepare a summary/snippet for this doc
                snippet = f"文档标题：{doc.title}\n"
                if doc.content_summary:
                    snippet += f"摘要：{doc.content_summary}\n"
                
                # If highly relevant (score > 5), try to add some content content
                if score >= 5 and doc.parsed_content:
                    # Find first occurrence of a keyword
                    start_idx = 0
                    for k in keywords:
                        idx = doc.parsed_content.find(k)
                        if idx != -1:
                            start_idx = max(0, idx - 200)
                            break
                    snippet += f"部分内容：...{doc.parsed_content[start_idx:start_idx+800]}...\n"
                
                relevant_chunks.append((score, snippet))
        
        # Sort by score desc and take top 3
        relevant_chunks.sort(key=lambda x: x[0], reverse=True)
        top_chunks = relevant_chunks[:3]
        
        if top_chunks:
            knowledge_context = "以下是从通用知识库中检索到的相关资料：\n"
            for _, chunk in top_chunks:
                knowledge_context += f"---\n{chunk}\n"
        
        # 2. Retrieve relevant Suppliers
        target_categories = []
        if "设计" in request.scenario: target_categories.append("设计单位")
        if "施工" in request.scenario: target_categories.append("施工单位")
        if "监理" in request.scenario: target_categories.append("监理单位")
        if "勘察" in request.scenario: target_categories.append("勘察单位")
        if "咨询" in request.scenario: target_categories.append("咨询单位")
        
        supplier_query = select(Supplier).where(Supplier.rating_service >= 4.0)
        suppliers = session.exec(supplier_query.limit(20)).all()
        
        if suppliers:
            knowledge_context += "\n\n【可用供应商资源库】\n"
            knowledge_context += "（如果任务涉及外委，请优先从以下优质供应商中推荐，并说明理由）\n"
            for s in suppliers:
                is_relevant = True
                if target_categories:
                    if s.category.value not in target_categories:
                        is_relevant = False
                
                if is_relevant or s.rating_service >= 4.8:
                    knowledge_context += f"- {s.name} ({s.category.value}): 综合评分{s.rating_service}, 专长: {s.tags or '无'}\n"

    except Exception as e:
        print(f"Error retrieving knowledge context: {e}")
        # Fallback to no context
        knowledge_context = ""

    result = analyze_requirements(
        request.scenario,
        knowledge_context,
        current_user=current_user,
        session=session,
    )

    if isinstance(result, dict):
        usage_summary = build_token_usage_summary(session, current_user)
        result["token_usage_summary"] = usage_summary

    return result

@router.post("/query-policy")
def api_query_policy(
    request: PolicyQueryRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    # 1. Fetch local policy documents from Knowledge Base
    # Assuming 'category' in KnowledgeItem can be 'Policy', 'Regulation', etc.
    policy_docs = session.exec(select(KnowledgeItem).where(
        (KnowledgeItem.category == "Policy") | 
        (KnowledgeItem.category == "Regulation") |
        (KnowledgeItem.tags.contains("政策"))
    )).all()
    
    local_context = ""
    try:
        import jieba
        # Combine location, industry, query for keyword search
        search_text = f"{request.location} {request.industry} {request.query}"
        keywords = list(jieba.cut(search_text))
        keywords = [k for k in keywords if len(k) > 1]
        
        found_docs = []
        for doc in policy_docs:
            if not doc.parsed_content: continue
            
            score = 0
            for k in keywords:
                if k in doc.title: score += 5
                if k in doc.parsed_content: score += 1
            
            if score > 0:
                # Extract snippet
                snippet = f"《{doc.title}》"
                # Find most relevant chunk
                best_idx = -1
                max_matches = 0
                
                # Scan content in 500-char chunks
                content = doc.parsed_content
                step = 250
                for i in range(0, len(content), step):
                    window = content[i:i+500]
                    matches = sum(1 for k in keywords if k in window)
                    if matches > max_matches:
                        max_matches = matches
                        best_idx = i
                
                if best_idx != -1:
                    snippet += f": ...{content[best_idx:best_idx+600]}..."
                else:
                    snippet += f": {content[:300]}..."
                    
                found_docs.append((score, snippet))
        
        # Sort and take top 5
        found_docs.sort(key=lambda x: x[0], reverse=True)
        if found_docs:
            local_context = "【本地政策库参考】\n"
            for _, snippet in found_docs[:5]:
                local_context += f"{snippet}\n\n"
                
    except Exception as e:
        print(f"Error searching local policy docs: {e}")
        
    # Pass combined context (if any) to service
    # We need to modify query_policy signature or append to query
    
    # Strategy: Append local context to the query prompt inside query_policy function
    # But query_policy is in services/knowledge_service.py and takes (location, category, query)
    # We can hack it by appending to query string or modifying service. 
    # Let's modify the service call to include context.
    
    result = query_policy(
        request.location,
        request.industry,
        request.query,
        context=local_context,
        current_user=current_user,
        session=session,
    )

    if isinstance(result, dict):
        usage_summary = build_token_usage_summary(session, current_user)
        result["token_usage_summary"] = usage_summary

    return result

from app.models.editor import EditorDocument

@router.post("/query-data")
def api_query_data(
    request: DataQueryRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    tasks = session.exec(select(Task).where(Task.project_id == request.project_id)).all()
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == request.project_id)).all()
    
    # Fetch related knowledge items (documents)
    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == request.project_id)).all()
    
    # Fetch Editor Documents (e.g. Minutes, Reports generated in system)
    editor_docs = session.exec(select(EditorDocument).where(EditorDocument.project_id == request.project_id)).all()
    
    # Improved Context Retrieval: Keyword Matching (Poor Man's RAG)
    doc_context = ""
    import jieba
    # Simple keyword extraction from query
    keywords = list(jieba.cut(request.query))
    keywords = [k for k in keywords if len(k) > 1] # Filter out single chars
    
    print(f"Query keywords: {keywords}")
    
    # Process KnowledgeItems
    for doc in docs:
        if doc.parsed_content:
            # 1. Always include the first 200 chars as intro
            doc_context += f"\n--- 知识库文档《{doc.title}》 ---\n摘要: {doc.content_summary}\n"
            
            # 2. Search for keywords in the content
            content = doc.parsed_content
            found_chunks = []
            
            # If no specific keywords, just take head
            if not keywords:
                 found_chunks.append(content[:500])
            else:
                for keyword in keywords:
                    start_idx = 0
                    while True:
                        idx = content.find(keyword, start_idx)
                        if idx == -1:
                            break
                        
                        # Extract context window around keyword
                        window_start = max(0, idx - 100)
                        window_end = min(len(content), idx + 150)
                        chunk = content[window_start:window_end]
                        found_chunks.append(chunk)
                        
                        # Move forward
                        start_idx = idx + len(keyword)
                        
                        # Limit number of chunks per keyword per doc to avoid explosion
                        if len(found_chunks) > 5: 
                            break
            
            # Deduplicate chunks
            unique_chunks = list(set(found_chunks))
            
            # Add to context
            for i, chunk in enumerate(unique_chunks[:5]): # Limit to top 5 chunks per doc
                doc_context += f"...{chunk}...\n"
                
        elif doc.content_summary:
             doc_context += f"\n知识库文档《{doc.title}》摘要:\n{doc.content_summary}\n"

    # Process EditorDocuments (New Logic)
    for doc in editor_docs:
        # For EditorDocument, content is usually in `content` field (HTML or Markdown)
        # We might need to strip HTML tags if it's HTML, but for now let's assume raw text is useful enough or LLM can handle it.
        # EditorDocuments might not have `parsed_content`, they have `content`
        
        # Simple HTML strip (optional, but helpful if content is rich text)
        import re
        def strip_html(text):
            return re.sub('<[^<]+?>', '', text) if text else ""

        raw_content = strip_html(doc.content)
        
        doc_context += f"\n--- 系统生成文档《{doc.title}》({doc.module_type}) ---\n"
        
        found_chunks = []
        if not keywords:
            found_chunks.append(raw_content[:500])
        else:
             for keyword in keywords:
                start_idx = 0
                while True:
                    idx = raw_content.find(keyword, start_idx)
                    if idx == -1:
                        break
                    
                    window_start = max(0, idx - 100)
                    window_end = min(len(raw_content), idx + 150)
                    chunk = raw_content[window_start:window_end]
                    found_chunks.append(chunk)
                    
                    start_idx = idx + len(keyword)
                    if len(found_chunks) > 5: 
                        break
        
        unique_chunks = list(set(found_chunks))
        for i, chunk in enumerate(unique_chunks[:5]):
            doc_context += f"...{chunk}...\n"

    answer = query_project_data(project, request.query, tasks, logs, doc_context)
    return {"answer": answer}

from app.core.config import settings

UPLOAD_DIR = settings.UPLOADS_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
def upload_file(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    """
    Uploads a file, parses it, analyzes it with AI, and stores it in the Knowledge Base.
    Auto-categorizes and links to projects if possible.
    """
    print(f"Start uploading file: {file.filename}", flush=True)
    # Ensure safe filename
    import uuid
    safe_filename = f"{uuid.uuid4()}_{file.filename}"
    file_location = os.path.join(UPLOAD_DIR, safe_filename)
    
    try:
        with open(file_location, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
        print(f"File saved to {file_location}", flush=True)
    except Exception as e:
        print(f"Error saving file: {e}", flush=True)
        raise HTTPException(status_code=500, detail=f"File save error: {str(e)}")
    
    # 1. Parse File Content
    print(f"Extracting text from: {file.filename}", flush=True)
    try:
        parsed_text = extract_text_from_file(file_location)
        print(f"Text extraction complete. Length: {len(parsed_text) if parsed_text else 0}", flush=True)
    except Exception as e:
        print(f"Error extracting text: {e}", flush=True)
        parsed_text = ""

    if not parsed_text:
        # Fallback if parsing fails
        parsed_text = ""
        analysis_result = {
            "category": "Other",
            "title": file.filename,
            "summary": "文件解析失败，无法自动分析",
            "tags": [],
            "project_name": None,
            "meta_info": {}
        }
    else:
        # 2. V2: Hermes 拆分为多个知识点
        print(f"V2 Splitting document with AI: {file.filename}", flush=True)
        try:
            all_projects = session.exec(select(Project)).all()
            project_names = [p.name for p in all_projects]
            knowledge_items = analyze_and_split_document(file.filename, parsed_text, existing_projects=project_names)
        except Exception as e:
            print(f"AI Split Failed: {e}", flush=True)
            knowledge_items = [{"title": file.filename, "summary": "分析失败", "tags": ["咨询服务"], "category": "通用文件", "project_name": None}]

    print(f"Split into {len(knowledge_items)} items", flush=True)

    # 逐条写入知识库
    created = []
    for idx, ki in enumerate(knowledge_items):
        project_id = None
        if ki.get("project_name"):
            detected_name = ki["project_name"]
            proj = session.exec(select(Project).where(Project.name == detected_name)).first()
            if proj:
                project_id = proj.id

        tags_str = ",".join(ki.get("tags", []))
        db_item = KnowledgeItem(
            title=ki.get("title", file.filename),
            category=ki.get("category", "通用文件"),
            content_summary=ki.get("summary", ""),
            file_path=file_location,
            tags=tags_str,
            parsed_content=parsed_text if idx == 0 else "",
            project_id=project_id
        )
        session.add(db_item)
        session.commit()
        session.refresh(db_item)
        created.append(db_item)

    return {"split_count": len(created), "items": [{"id": c.id, "title": c.title, "tags": c.tags, "category": c.category} for c in created]}

class KnowledgeItemUpdate(BaseModel):
    project_id: Optional[int] = None
    category: Optional[str] = None
    title: Optional[str] = None
    tags: Optional[str] = None
    content_summary: Optional[str] = None

@router.patch("/{item_id}", response_model=KnowledgeItemRead)
def update_knowledge_item(
    item_id: int,
    item_update: KnowledgeItemUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    # Update fields
    update_data = item_update.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(item, key, value)
    
    session.add(item)
    session.commit()
    session.refresh(item)
    return item

@router.delete("/{item_id}")
def delete_knowledge_item(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    # Optional: Delete the actual file
    if os.path.exists(item.file_path):
        os.remove(item.file_path)
        
    session.delete(item)
    session.commit()
    return {"ok": True}

import mammoth
from fastapi.responses import FileResponse

from urllib.parse import quote

@router.get("/file/{item_id}")
def get_knowledge_file(
    item_id: int,
    token: Optional[str] = Query(None),
    session: Session = Depends(get_session),
    # Allow token in query param for iframe access
    # We manually verify token if it's passed in query, else use Depends
):
    # Verify Auth
    # ... (Keep existing auth logic)
    
    user = None
    if token:
        try:
            from app.core import security
            from jose import jwt
            if token.startswith("Bearer "):
                token = token.split(" ")[1]
            payload = jwt.decode(token, security.SECRET_KEY, algorithms=[security.ALGORITHM])
            user_id = int(payload.get("sub"))
            user = session.get(User, user_id)
        except Exception as e:
            print(f"Token validation failed: {e}")
            pass
            
    if not user:
         # Fallback: Just raise 401 if token invalid and no header
         raise HTTPException(status_code=401, detail="Not authenticated - Missing Token")

    _forbid_guest_knowledge_detail(user)

    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    if not os.path.exists(item.file_path):
        print(f"File not found on disk: {item.file_path}")
        # Try to recover if it's in uploads dir but path is wrong
        filename = os.path.basename(item.file_path)
        alt_path = os.path.join("uploads", filename)
        if os.path.exists(alt_path):
            print(f"Found file at alternative path: {alt_path}")
            item.file_path = alt_path
            # Optional: update DB
            # item.file_path = alt_path
            # session.add(item)
            # session.commit()
        else:
            raise HTTPException(status_code=404, detail="Physical file not found")
        
    # Determine media type
    import mimetypes
    
    # Explicit mapping for common types to ensure correct Content-Type
    mime_map = {
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.doc': 'application/msword',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        '.xls': 'application/vnd.ms-excel',
        '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        '.ppt': 'application/vnd.ms-powerpoint',
        '.pdf': 'application/pdf',
        '.txt': 'text/plain',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png'
    }
    
    ext = os.path.splitext(item.file_path)[1].lower()
    media_type = mime_map.get(ext)
    
    if not media_type:
        media_type, _ = mimetypes.guess_type(item.file_path)
    
    if not media_type:
        media_type = "application/octet-stream"
        
    # Handle filename encoding for Content-Disposition
    filename = os.path.basename(item.file_path)
    # Remove uuid prefix if present (optional, but looks nicer)
    # Assuming prefix format: uuid_realname
    if "_" in filename:
        parts = filename.split("_", 1)
        if len(parts[0]) == 36: # UUID length
            filename = parts[1]
            
    encoded_filename = quote(filename)
    
    # Use a safe ASCII filename for the fallback
    safe_ascii_filename = "downloaded_file"
    if ext:
        safe_ascii_filename += ext
    
    # Ensure absolute path
    abs_path = os.path.abspath(item.file_path)
    
    return FileResponse(
        abs_path, 
        media_type=media_type, 
        headers={
            "Content-Disposition": f"attachment; filename=\"{safe_ascii_filename}\"; filename*=utf-8''{encoded_filename}"
        }
    )

@router.get("/preview/{item_id}")
def preview_knowledge_file(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    parsed = item.parsed_content or ""

    # 物理文件不存在时回退到 parsed_content
    if not os.path.exists(item.file_path):
        return {"type": "text", "content": parsed, "fallback": True}

    ext = os.path.splitext(item.file_path)[1].lower()

    if ext == '.pdf':
        return {"type": "pdf", "url": f"/api/v1/knowledge/file/{item_id}", "content": parsed}
    elif ext in ['.docx']:
        try:
            import mammoth
            with open(item.file_path, "rb") as f:
                result = mammoth.convert_to_html(f)
            return {"type": "html", "content": result.value or parsed}
        except Exception as e:
            print(f"Mammoth error: {e}")
            return {"type": "text", "content": parsed}
    elif ext in ['.doc']:
        return {"type": "text", "content": parsed}
    elif ext == '.txt':
        try:
            with open(item.file_path, 'r', encoding='utf-8') as f:
                return {"type": "text", "content": f.read()}
        except:
            return {"type": "text", "content": parsed}
    else:
        return {"type": "text", "content": parsed}


@router.get("/stats")
def get_knowledge_stats(session: Session = Depends(get_session)):
    """知识库统计：总数、标签分布、热度加权蒸馏就绪状态"""
    import math
    all_items = session.exec(select(KnowledgeItem)).all()

    cats: dict = {}
    for item in all_items:
        cats[item.category] = cats.get(item.category, 0) + 1

    # 标签统计（热度加权：有效知识量 = Σ(1 + log₂(1 + call_count))）
    tag_raw: dict[str, int] = {}
    tag_effective: dict[str, float] = {}
    for item in all_items:
        tags = [t.strip() for t in (item.tags or "").split(",") if t.strip()]
        weight = 1 + math.log2(1 + (item.call_count or 0))
        for t in tags:
            tag_raw[t] = tag_raw.get(t, 0) + 1
            tag_effective[t] = tag_effective.get(t, 0) + weight

    top = session.exec(select(KnowledgeItem).order_by(KnowledgeItem.call_count.desc()).limit(10)).all()

    EFFECTIVE_THRESHOLD = 50
    tag_distill = {}
    for tag, raw in sorted(tag_raw.items(), key=lambda x: -tag_effective.get(x[0], 0)):
        if raw >= 3:
            eff = round(tag_effective[tag], 1)
            tag_distill[tag] = {
                "raw_count": raw,
                "effective_count": eff,
                "threshold": EFFECTIVE_THRESHOLD,
                "ready": eff >= EFFECTIVE_THRESHOLD,
                "progress": min(100, round(eff / EFFECTIVE_THRESHOLD * 100)),
                "missing": max(0, round(EFFECTIVE_THRESHOLD - eff, 1)),
                "avg_calls": round(sum(i.call_count for i in all_items if tag in (i.tags or "")) / max(raw, 1), 1),
            }

    return {
        "total": len(all_items),
        "category_counts": cats,
        "tag_raw_counts": tag_raw,
        "tag_distill": tag_distill,
        "distill_threshold": EFFECTIVE_THRESHOLD,
        "top_called": [{"id": i.id, "title": i.title, "category": i.category, "call_count": i.call_count, "tags": i.tags} for i in top],
    }


@router.post("/distill-tag")
def distill_by_tag(
    tag: str = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """按标签蒸馏：Hermes 对某标签下全部知识进行蒸馏"""
    # 找到所有包含该标签的知识
    all_items = session.exec(select(KnowledgeItem)).all()
    tagged_items = []
    for item in all_items:
        tags = [t.strip() for t in (item.tags or "").split(",") if t.strip()]
        if tag in tags:
            tagged_items.append(item)

    if len(tagged_items) < 50:
        raise HTTPException(status_code=400, detail=f"标签「{tag}」仅有 {len(tagged_items)} 条知识，需 ≥50 条")

    from app.services.project_service import call_llm_text, call_llm_json
    excerpts = []
    for item in tagged_items[:50]:
        excerpts.append(f"- {item.title}: {(item.content_summary or '')[:200]}")
    combined = "\n".join(excerpts)
    total_calls = sum(i.call_count for i in tagged_items[:50])

    prompt = f"""请将以下 {len(tagged_items)} 条知识蒸馏为一个 Hermes Skill。
标签: {tag}
知识总量: {len(tagged_items)} 条 | 总调用次数: {total_calls}
知识摘要（前 50 条）:
{combined[:12000]}
请输出: Skill 名称(kebab-case), Skill 描述, 核心能力(5-8条), 使用场景(3-5个), 安装命令"""
    try:
        result = call_llm_text(prompt, system_prompt="你是 AI 系统工程专家。请用中文。", timeout=120.0,
            current_user=current_user, session=session, usage_description=f"标签蒸馏: {tag}", lobster_agent="knowledge_consultant")

        # Hermes 分析推荐 Agent 分配
        rec_json = call_llm_json(f"Skill: {result[:3000]}\n\n推荐: assigned_agent(从 main/general_consulting/knowledge_consultant/document_writer/report_engine/project_planner/cost_analyst/risk_analysis/resource_advisor/log_manager/visual_designer/file_formatter 选), create_new(bool), new_name, reason(简短)",
            "你是AI系统工程专家。输出纯JSON。", lobster_agent="knowledge_consultant") or {}
        if not isinstance(rec_json, dict): rec_json = {}

        skill = DistilledSkill(
            name=f"skill-{tag}", description=f"从标签「{tag}」蒸馏 ({len(tagged_items)}条知识)",
            tag=tag, content=result, status="draft",
            suggested_agent=rec_json.get("assigned_agent", ""),
            create_new_agent=rec_json.get("create_new", False),
            hermes_recommendation=rec_json.get("reason", ""),
        )
        session.add(skill); session.commit(); session.refresh(skill)

        return {"tag": tag, "item_count": len(tagged_items), "skill_id": skill.id,
                "distilled_at": datetime.now().isoformat(), "content": result,
                "suggested_agent": skill.suggested_agent, "hermes_recommendation": skill.hermes_recommendation}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"蒸馏失败: {str(e)}")


@router.post("/reprocess-existing")
def reprocess_existing_files(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """对现有知识库文件中 parsed_content 非空的条目，用 V2 逻辑重新拆解"""
    items = session.exec(
        select(KnowledgeItem).where(KnowledgeItem.parsed_content != None, KnowledgeItem.parsed_content != "")
    ).all()
    if not items:
        return {"message": "没有可重新处理的知识条目"}

    # 按 file_path 去重（同一文件的多条拆分不做重复处理）
    processed_files = set()
    to_reprocess = []
    for item in items:
        if item.file_path in processed_files: continue
        if not item.parsed_content or len(item.parsed_content.strip()) < 100: continue
        processed_files.add(item.file_path)
        to_reprocess.append(item)

    # 获取项目列表
    all_projects = session.exec(select(Project)).all()
    project_names = [p.name for p in all_projects]

    total_created = 0
    total_deleted = 0
    for old_item in to_reprocess:
        try:
            # 用 V2 拆分
            knowledge_items = analyze_and_split_document(old_item.title, old_item.parsed_content or "", existing_projects=project_names)
            if len(knowledge_items) <= 1:
                continue  # 单条不处理

            # 删除该文件的所有旧条目
            old_items = session.exec(select(KnowledgeItem).where(KnowledgeItem.file_path == old_item.file_path)).all()
            for oi in old_items:
                session.delete(oi)
            session.commit()
            total_deleted += len(old_items)

            # 写入新的拆分条目
            for ki in knowledge_items:
                project_id = None
                if ki.get("project_name"):
                    detected_name = ki["project_name"]
                    proj = session.exec(select(Project).where(Project.name == detected_name)).first()
                    if proj: project_id = proj.id
                db_item = KnowledgeItem(
                    title=ki.get("title", old_item.title),
                    category=ki.get("category", "通用文件"),
                    content_summary=ki.get("summary", ""),
                    file_path=old_item.file_path,
                    tags=",".join(ki.get("tags", [])),
                    parsed_content=old_item.parsed_content,
                    project_id=project_id
                )
                session.add(db_item)
                total_created += 1
            session.commit()
        except Exception as e:
            print(f"Reprocess failed for {old_item.title}: {e}")
            session.rollback()

    return {"processed_files": len(processed_files), "total_deleted": total_deleted, "total_created": total_created, "message": f"重新拆解完成。删除了 {total_deleted} 条旧知识，创建了 {total_created} 条新知识。"}


@router.post("/distill-category")
def distill_category(
    category: str = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """Hermes 对某分类下全部知识进行蒸馏，生成 Skill"""
    items = session.exec(
        select(KnowledgeItem).where(KnowledgeItem.category == category)
    ).all()
    if len(items) < 50:
        raise HTTPException(status_code=400, detail=f"该分类仅有 {len(items)} 条知识，需 ≥50 条才能蒸馏")

    from app.services.project_service import call_llm_text
    excerpts = []
    for item in items[:50]:
        summary = item.content_summary or ""
        excerpts.append(f"- {item.title}: {summary[:200]}")
    combined = "\n".join(excerpts)
    total_calls = sum(i.call_count for i in items[:50])

    prompt = f"""请将以下 {len(items)} 条知识蒸馏为一个 Hermes Skill。

分类: {category}
知识总量: {len(items)} 条 | 总调用次数: {total_calls}

## 知识摘要（前 50 条）
{combined[:12000]}

请输出:
## Skill 名称 (kebab-case)
## Skill 描述
## 核心能力 (5-8条)
## 使用场景 (3-5个)
## 安装命令
```
hermes skills install <skill-name>
```"""
    try:
        result = call_llm_text(prompt, system_prompt="你是 AI 系统工程专家。请用中文输出。", timeout=120.0,
            current_user=current_user, session=session,
            usage_description=f"分类蒸馏: {category}", lobster_agent="knowledge_consultant")
        return {"category": category, "item_count": len(items), "distilled_at": datetime.now().isoformat(), "content": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"蒸馏失败: {str(e)}")


@router.get("/{item_id}", response_model=KnowledgeItemRead)
def get_knowledge_item(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    item = session.get(KnowledgeItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@router.get("/", response_model=List[KnowledgeItemReadSummary])
def search_knowledge(
    category: Optional[str] = None,
    query: Optional[str] = None,
    project_id: Optional[int] = Query(None, description="Project ID filter. -1 for General (no project)."),
    sort_by: Optional[str] = "date",
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _ensure_project_query_allowed(project_id, current_user)
    stmt = select(KnowledgeItem)
    
    if category and category != "all":
        stmt = stmt.where(KnowledgeItem.category == category)
        
    if project_id is not None:
        if project_id == -1:
            # General Knowledge (no project)
            stmt = stmt.where(KnowledgeItem.project_id == None)
        else:
            stmt = stmt.where(KnowledgeItem.project_id == project_id)
            
    if query:
        # Very basic search
        stmt = stmt.where(KnowledgeItem.title.contains(query))
    
    # Sorting
    if sort_by == "date":
        stmt = stmt.order_by(KnowledgeItem.upload_date.desc())

    results = session.exec(stmt).all()
    return results


# ─── Skill 管理 ───

@router.get("/skills", response_model=List[SkillRead])
def list_skills(session: Session = Depends(get_session)):
    return session.exec(select(DistilledSkill).order_by(DistilledSkill.created_at.desc())).all()


@router.get("/skills/{skill_id}", response_model=SkillRead)
def get_skill(skill_id: int, session: Session = Depends(get_session)):
    s = session.get(DistilledSkill, skill_id)
    if not s: raise HTTPException(status_code=404, detail="Skill 不存在")
    return s


@router.patch("/skills/{skill_id}", response_model=SkillRead)
def update_skill(skill_id: int, req: SkillUpdate, session: Session = Depends(get_session),
                 current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))):
    s = session.get(DistilledSkill, skill_id)
    if not s: raise HTTPException(status_code=404, detail="Skill 不存在")
    for k, v in req.dict(exclude_unset=True).items(): setattr(s, k, v)
    s.updated_at = datetime.now()
    session.add(s); session.commit(); session.refresh(s)
    return s


@router.delete("/skills/{skill_id}")
def delete_skill(skill_id: int, session: Session = Depends(get_session),
                 current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))):
    s = session.get(DistilledSkill, skill_id)
    if not s: raise HTTPException(status_code=404, detail="Skill 不存在")
    session.delete(s); session.commit()
    return {"ok": True}


@router.post("/skills/{skill_id}/execute")
def execute_skill(skill_id: int, instruction: str = Query(default=""),
                  session: Session = Depends(get_session),
                  current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))):
    s = session.get(DistilledSkill, skill_id)
    if not s: raise HTTPException(status_code=404, detail="Skill 不存在")
    inst = instruction or s.hermes_recommendation or ""
    from app.services.project_service import call_llm_text
    result = call_llm_text(f"Skill:{s.name}\n内容:{(s.content or '')[:3000]}\n指令:{inst}\n生成执行步骤。",
        system_prompt="AI系统工程专家，输出可执行步骤。", timeout=60.0,
        current_user=current_user, session=session, usage_description=f"执行Skill:{s.name}", lobster_agent="knowledge_consultant")
    s.admin_notes = (s.admin_notes or "") + f"\n[{datetime.now().isoformat()}] {inst}"
    s.status = "installed"; s.updated_at = datetime.now()
    session.add(s); session.commit()
    return {"skill_id": skill_id, "execution_result": result}
