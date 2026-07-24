import json
from typing import List, Dict, Any, Optional, Iterator
from sqlmodel import Session, select
from app.database import engine
from app.models.user import User, UserRole
from app.models.project import Project, Task
from app.models.knowledge import KnowledgeItem
from app.models.supplier import Supplier
from app.services.project_service import get_llm_client_and_model, HAS_OPENAI_V1, build_chat_kwargs
from app.services.token_usage_service import try_record_token_usage
from app.services.knowledge_service import search_knowledge_with_priority, format_knowledge_context
import datetime
import openai # Fallback import

from app.models.editor import EditorDocument
import re
from app.models.project import WorkLog
from app.models.risk import RiskRecord
from app.services import editor_service
from app.models.contract import Contract
from app.models.system import SystemConfig
from difflib import SequenceMatcher
from app.services.generated_file_service import GeneratedFileService
from app.models.schedule import Schedule

# --- Tool Definitions (Functions) ---

def normalize_text(text: str) -> str:
    return re.sub(r"[\s\-_—,，。；;：:（）()【】\[\]{}<>\"'“”‘’/\\|]+", "", (text or "").lower())

def extract_keywords(text: str) -> List[str]:
    t = (text or "").strip()
    if not t:
        return []
    try:
        import jieba
        tokens = list(jieba.cut_for_search(t))
    except Exception:
        tokens = re.split(r"[\s,，。；;：:（）()【】\[\]{}<>\"'“”‘’/\\|]+", t)

    stop = {"项目", "代拟稿", "公函", "往来", "生成", "写一篇", "写", "帮我", "请", "一份", "一篇", "关于"}
    kws = []
    for tok in tokens:
        tok = tok.strip()
        if len(tok) < 2:
            continue
        if tok in stop:
            continue
        kws.append(tok)
    # Dedup preserve order
    seen = set()
    out = []
    for k in kws:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out

def get_accessible_project_ids(current_user: User, session: Session) -> Optional[set]:
    if current_user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
        return None
    managed_ids = session.exec(select(Project.id).where(Project.manager_id == current_user.id)).all()
    from app.services.authorization_service import is_project_member
    member_ids = [p.id for p in session.exec(select(Project)).all()
                  if p.id is not None and is_project_member(p.id, current_user.id, session)]
    ids = set([x for x in managed_ids if x is not None] + member_ids)
    return ids

def score_project_match(project_name: str, query: str, keywords: List[str]) -> float:
    pn = project_name or ""
    pn_norm = normalize_text(pn)
    q_norm = normalize_text(query)
    if not pn_norm or not q_norm:
        base = 0.0
    else:
        base = SequenceMatcher(None, pn_norm, q_norm).ratio()

    hit = 0.0
    for k in keywords:
        if k and k in pn:
            hit += 1.0
    # Prefer direct substring containment
    if q_norm and q_norm in pn_norm:
        base += 0.6
    return base + hit * 0.8

def find_project_by_name(project_name: str, session: Session) -> Optional[Project]:
    name = (project_name or "").strip()
    if not name:
        return None

    statement = select(Project).where(Project.name.contains(name))
    project = session.exec(statement).first()
    if project:
        return project

    all_projects = session.exec(select(Project)).all()
    for p in all_projects:
        if name in p.name or p.name in name:
            return p

    # Fuzzy fallback: keyword + similarity
    kws = extract_keywords(name)
    best = None
    best_score = 0.0
    for p in all_projects:
        s = score_project_match(p.name, name, kws)
        if s > best_score:
            best_score = s
            best = p

    # Threshold to avoid random match for very short queries
    if best and (best_score >= 1.2 or (len(name) >= 4 and best_score >= 0.9)):
        return best
    return None

def user_can_access_project(project: Project, current_user: User, session: Session) -> bool:
    from app.services.authorization_service import can_read_project
    return can_read_project(project, current_user, session)

def infer_project_from_query(query: str, session: Session, current_user: User) -> Optional[Project]:
    q = (query or "").strip()
    if not q:
        return None
    accessible_ids = get_accessible_project_ids(current_user, session)
    projects = session.exec(select(Project)).all()
    kws = extract_keywords(q)

    candidates = []
    for p in projects:
        if accessible_ids is not None and p.id not in accessible_ids:
            continue
        s = score_project_match(p.name, q, kws)
        candidates.append((s, p))

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_score, best_project = candidates[0]

    # Require some evidence: at least one keyword hit or reasonable similarity
    if best_score >= 1.6 or (len(kws) >= 2 and best_score >= 1.2):
        return best_project
    return None

def parse_date(value: Optional[str]) -> Optional[datetime.date]:
    if not value:
        return None
    v = value.strip()
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"):
        try:
            return datetime.datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    return None

def find_user_by_name(name: str, session: Session) -> Optional[User]:
    q = (name or "").strip()
    if not q:
        return None
    user = session.exec(select(User).where(User.username == q)).first()
    if user:
        return user
    user = session.exec(select(User).where(User.full_name == q)).first()
    if user:
        return user
    user = session.exec(select(User).where(User.username.contains(q))).first()
    if user:
        return user
    user = session.exec(select(User).where(User.full_name.contains(q))).first()
    return user

def is_project_manager(project: Project, current_user: User) -> bool:
    if current_user.role == UserRole.ADMIN:
        return True
    return project.manager_id == current_user.id

def list_projects(session: Session, current_user: User) -> str:
    """List all accessible projects."""
    statement = select(Project)
    accessible_ids = get_accessible_project_ids(current_user, session)
    if accessible_ids is not None:
        statement = statement.where(Project.id.in_(accessible_ids))
    projects = session.exec(statement).all()
    if not projects:
        return "当前没有任何项目。"
    
    result = "当前系统中的项目列表：\n"
    for p in projects:
        result += f"- [ID: {p.id}] {p.name} (行业: {p.industry_type}, 阶段: {p.status})\n"
    return result

def get_project_details(project_id: int, session: Session, current_user: User) -> str:
    """Get detailed information about a specific project."""
    project = session.get(Project, project_id)
    if not project:
        return f"未找到 ID 为 {project_id} 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"
    
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    task_str = "\n".join([f"  - [Task ID: {t.id}] {t.name} (状态: {t.status}, 负责人: {t.assignee_name})" for t in tasks])
    
    result = f"项目详情 [ID: {project.id}]:\n"
    result += f"- 名称: {project.name}\n"
    result += f"- 描述: {project.overview or project.description or '无'}\n"
    result += f"- 行业: {project.industry_type}\n"
    result += f"- 状态: {project.status}\n"
    result += f"- 负责人: {project.manager_name}\n"
    result += f"- 任务列表:\n{task_str}\n"
    return result

def create_project(name: str, industry_type: str, description: str, session: Session, current_user: User) -> str:
    """Create a new project. (Requires ADMIN or PROJECT_MANAGER role)"""
    if current_user.role not in [UserRole.ADMIN, UserRole.PROJECT_MANAGER]:
        return "权限不足：只有管理员或项目经理可以创建项目。"
    
    new_project = Project(
        name=name,
        industry_type=industry_type,
        location="待补充", # ProjectBase requires location
        overview=description,
        status="Active",
        manager_id=current_user.id,
        manager_name=current_user.full_name or current_user.username,
    )
    session.add(new_project)
    session.commit()
    session.refresh(new_project)
    return f"成功创建项目: {new_project.name} [ID: {new_project.id}]"

def create_letter_draft(project_name: str, description: str, target_audience: str, session: Session, current_user: User) -> str:
    """为特定项目生成公函代拟稿并保存到系统。"""
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    system_prompt = "你是一个专业的工程咨询公文写作专家。"
    prompt = f"""
    项目名称：{project.name}
    公函目标对象：{target_audience}
    公函需求描述：{description}
    
    请代拟一份专业的工程往来公函。
    格式要求：
    1. 包含正式的标题。
    2. 包含称呼、正文、落款（落款日期使用今天：{datetime.date.today()}）。
    3. 语言专业、严谨。
    
    仅返回公函正文内容。
    """
    
    content = editor_service.call_llm_text(
        prompt,
        system_prompt,
        timeout=60.0,
        current_user=current_user,
        session=session,
        usage_description="AI 助手生成公函代拟稿",
        lobster_agent="document_writer",
    )
    
    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Letter",
        sub_type="Draft",
        target_audience=target_audience,
        title=f"关于{project.name}的代拟稿_{datetime.date.today()}",
        content=content,
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)
    
    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"公函代拟稿-{project.name}",
            content_text=content,
            source_module="editor",
        )
    except Exception:
        pass

    return f"成功为项目【{project.name}】生成代拟稿（可编辑草稿）！\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 往来公函 -> 代拟稿\n\n生成内容预览：\n{content[:200]}..."

def create_letter_opinion(project_name: str, description: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    receiver = project.construction_unit_name or "建设单位"
    sender = "北京诺士诚国际工程项目管理有限公司"

    system_prompt = "你是一名资深工程咨询项目经理，擅长撰写正式公函与项目管理意见。"
    prompt = f"""
    项目名称：{project.name}
    发文单位：{sender}
    收文单位：{receiver}
    需求描述：{description}

    请生成一份“项目管理意见”类往来公函，要求：
    1. 格式规范，包含标题、称呼、正文、落款（含日期：{datetime.date.today()}）。
    2. 内容围绕需求描述，提出清晰的管理建议、责任分工、时间要求。
    3. 语气专业、客观、可执行。

    仅返回公函正文内容。
    """
    content = editor_service.call_llm_text(
        prompt,
        system_prompt,
        timeout=60.0,
        current_user=current_user,
        session=session,
        usage_description="AI 助手生成管理意见",
        lobster_agent="document_writer",
    )

    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Letter",
        sub_type="Opinion",
        target_audience="General",
        title=f"管理意见 - {sender} - {datetime.date.today().strftime('%Y%m%d')}",
        content=content,
        status="Draft",
        sender=sender,
        receiver=receiver,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"管理意见-{project.name}",
            content_text=content,
            source_module="editor",
        )
    except Exception:
        pass

    return f"已为项目【{project.name}】生成《管理意见》（可编辑草稿）。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 往来公函 -> 管理意见"

def create_meeting_minutes_doc(project_name: str, meeting_time: str, meeting_topic: str, attendees: str, content: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    search_query = f"会议纪要 {meeting_topic} {content[:200]}"
    relevant_items = search_knowledge_with_priority(search_query, project.id, session)
    knowledge_context = format_knowledge_context(relevant_items)

    minutes_text = editor_service.generate_meeting_minutes(
        project=project,
        meeting_time=meeting_time,
        meeting_topic=meeting_topic,
        attendees=attendees,
        content=content,
        knowledge_context=knowledge_context,
        current_user=current_user,
        session=session,
    )

    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Minutes",
        sub_type="Standard",
        title=f"{meeting_topic} - 会议纪要",
        content=minutes_text,
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"会议纪要-{meeting_topic}",
            content_text=minutes_text,
            source_module="editor",
        )
    except Exception:
        pass

    return f"会议纪要已生成并保存。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 会议纪要"

def create_feasibility_report_doc(project_name: str, report_type: str, auto_fill: bool, user_input: Optional[str], session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    structure = editor_service.get_feasibility_structure(report_type=report_type, project=project, link_project=True)
    if auto_fill:
        for sec in structure:
            if sec.get("type") == "rich_text":
                section_title = sec.get("title", "")
                search_query = f"可行性研究报告 {section_title} {user_input or ''}"
                relevant_items = search_knowledge_with_priority(search_query, project.id, session)
                knowledge_context = format_knowledge_context(relevant_items)
                sec["content"] = editor_service.generate_feasibility_section(
                    project=project,
                    section_title=section_title,
                    user_input=user_input,
                    knowledge_context=knowledge_context,
                    current_user=current_user,
                    session=session,
                )

    title = "简易可行性研究报告" if report_type == "Simple" else "标准可行性研究报告"
    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Feasibility",
        sub_type=report_type,
        title=f"{project.name} - {title}",
        content=json.dumps(structure, ensure_ascii=False),
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"可行性研究报告-{project.name}",
            content_text=json.dumps(structure, ensure_ascii=False),
            source_module="editor",
        )
    except Exception:
        pass

    return f"可行性研究报告已生成并保存。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 可行性研究报告"

def create_management_plan_doc(project_name: str, auto_fill: bool, user_input: Optional[str], session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    structure = editor_service.get_plan_structure(project)
    if auto_fill:
        for sec in structure:
            if sec.get("type") == "rich_text" and sec.get("ai_prompt"):
                section_title = sec.get("title", "")
                search_query = f"项目管理规划 {section_title} {user_input or ''}"
                relevant_items = search_knowledge_with_priority(search_query, project.id, session)
                knowledge_context = format_knowledge_context(relevant_items)
                sec["content"] = editor_service.generate_plan_section(
                    project=project,
                    section_title=section_title,
                    user_input=user_input,
                    knowledge_context=knowledge_context,
                    current_user=current_user,
                    session=session,
                )

    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Plan",
        sub_type="Standard",
        title=f"{project.name} - 项目管理规划大纲",
        content=json.dumps(structure, ensure_ascii=False),
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"项目管理规划-{project.name}",
            content_text=json.dumps(structure, ensure_ascii=False),
            source_module="editor",
        )
    except Exception:
        pass

    return f"项目管理规划已生成并保存。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 项目管理规划"

def create_monthly_report_doc(project_name: str, month: str, auto_fill: bool, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    if auto_fill:
        tasks = session.exec(select(Task).where(Task.project_id == project.id)).all()
        logs = session.exec(select(WorkLog).where(WorkLog.project_id == project.id)).all()
        risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project.id)).all()
        documents = session.exec(select(EditorDocument).where(EditorDocument.project_id == project.id)).all()
        structure = editor_service.generate_full_monthly_report(
            project=project,
            month=month,
            tasks=tasks,
            logs=logs,
            risks=risks,
            documents=documents
        )
    else:
        structure = editor_service.get_monthly_structure(project, month)

    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Monthly",
        sub_type="Standard",
        title=f"{project.name} - {month}月报",
        content=json.dumps(structure, ensure_ascii=False),
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"项目月报-{project.name}-{month}",
            content_text=json.dumps(structure, ensure_ascii=False),
            source_module="editor",
        )
    except Exception:
        pass

    return f"项目月报已生成并保存。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 项目月报"

def create_summary_report_doc(project_name: str, auto_fill: bool, user_input: Optional[str], session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称是否正确。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    structure = editor_service.get_summary_structure(project)
    if auto_fill:
        for sec in structure:
            if sec.get("type") == "rich_text":
                section_title = sec.get("title", "")
                search_query = f"项目总结报告 {section_title} {user_input or ''}"
                relevant_items = search_knowledge_with_priority(search_query, project.id, session)
                knowledge_context = format_knowledge_context(relevant_items)
                sec["content"] = editor_service.generate_summary_section(
                    project=project,
                    section_title=section_title,
                    user_input=user_input,
                    knowledge_context=knowledge_context,
                    current_user=current_user,
                    session=session,
                )

    new_doc = EditorDocument(
        project_id=project.id,
        module_type="Summary",
        sub_type="Standard",
        title=f"{project.name} - 项目总结报告",
        content=json.dumps(structure, ensure_ascii=False),
        status="Draft",
        sender=current_user.full_name or current_user.username,
        doc_date=datetime.datetime.now()
    )
    session.add(new_doc)
    session.commit()
    session.refresh(new_doc)

    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"项目总结报告-{project.name}",
            content_text=json.dumps(structure, ensure_ascii=False),
            source_module="editor",
        )
    except Exception:
        pass

    return f"项目总结报告已生成并保存。\n- 文档标题：{new_doc.title}\n- 文档 ID：{new_doc.id}\n- 查看位置：文件编辑 -> 项目总结报告"

def list_editor_documents(module_type: Optional[str], project_name: Optional[str], limit: int, session: Session, current_user: User) -> str:
    query = select(EditorDocument).order_by(EditorDocument.updated_at.desc())
    if module_type:
        query = query.where(EditorDocument.module_type == module_type)
    if project_name:
        project = find_project_by_name(project_name, session)
        if project:
            query = query.where(EditorDocument.project_id == project.id)
    docs = session.exec(query.limit(limit)).all()
    if not docs:
        return "未找到相关文档。"
    lines = []
    for d in docs:
        lines.append(f"- [ID: {d.id}] {d.title} (类型: {d.module_type}/{d.sub_type}, 更新时间: {d.updated_at})")
    return "文档列表：\n" + "\n".join(lines)

def search_knowledge(query: str, session: Session, current_user: User) -> str:
    """Search the knowledge base for information."""
    # A generic query may use shared references, but must not surface project
    # documents until the user has selected an authorized project.
    items = [
        item for item in search_knowledge_with_priority(query, project_id=None, session=session)
        if item.project_id is None
    ]
    if not items:
        return "未在知识库中找到相关信息。"
    
    result = "知识库搜索结果：\n"
    for item in items:
        result += f"- [{item.type}] {item.title}: {item.content[:200]}...\n"
    return result

def list_suppliers(session: Session, current_user: User) -> str:
    """List all registered suppliers."""
    suppliers = session.exec(select(Supplier)).all()
    if not suppliers:
        return "当前没有供应商记录。"
    
    result = "供应商列表：\n"
    for s in suppliers:
        result += f"- [ID: {s.id}] {s.name} (类别: {s.category})\n"
    return result

def list_tasks_by_project(project_name: str, status: Optional[str], assignee: Optional[str], limit: int, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    query = select(Task).where(Task.project_id == project.id)
    if status:
        query = query.where(Task.status == status)
    if assignee:
        u = find_user_by_name(assignee, session)
        if u:
            query = query.where(Task.assignee_id == u.id)
        else:
            query = query.where((Task.assignee_name != None) & (Task.assignee_name.contains(assignee)))
    tasks = session.exec(query.limit(limit)).all()
    if not tasks:
        return "未找到符合条件的任务。"
    lines = []
    for t in tasks:
        lines.append(f"- [Task ID: {t.id}] {t.name} (状态: {t.status}, 负责人: {t.assignee_name or '未分配'}, 计划: {t.start_time.date() if t.start_time else 'N/A'}~{t.end_time.date() if t.end_time else 'N/A'})")
    return f"项目【{project.name}】任务列表：\n" + "\n".join(lines)

def create_task_for_project_by_name(project_name: str, task_name: str, assignee: Optional[str], start_date: Optional[str], end_date: Optional[str], session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not is_project_manager(project, current_user):
        return "权限不足：只有该项目的项目经理或管理员可以创建任务。"

    assignee_user = find_user_by_name(assignee, session) if assignee else None
    start_d = parse_date(start_date)
    end_d = parse_date(end_date)
    start_dt = datetime.datetime.combine(start_d, datetime.time.min) if start_d else None
    end_dt = datetime.datetime.combine(end_d, datetime.time.min) if end_d else None

    task = Task(
        name=task_name,
        project_id=project.id,
        start_time=start_dt,
        end_time=end_dt,
        status="Pending",
        is_completed=False
    )
    try:
        from app.services.project_assignment_service import assign_task_or_default_reminder
        assign_task_or_default_reminder(
            session, task, project, assignee_user.id if assignee_user else None,
        )
    except ValueError as exc:
        return f"无法创建任务：{exc}"
    session.add(task)
    session.commit()
    session.refresh(task)
    return f"已创建任务并写入系统。\n- 项目：{project.name}\n- Task ID：{task.id}\n- 任务：{task.name}\n- 负责人：{task.assignee_name or '未分配'}\n- 查看位置：项目管理 -> 任务分解(WBS)"

def complete_task_by_name(project_name: str, task_name: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    task = session.exec(select(Task).where(Task.project_id == project.id, Task.name.contains(task_name)).order_by(Task.id.desc())).first()
    if not task:
        return f"未找到任务：{task_name}"

    if current_user.role != UserRole.ADMIN and not is_project_manager(project, current_user) and task.assignee_id != current_user.id:
        return "权限不足：只有管理员、项目经理或该任务负责人可以完成任务。"

    task.status = "Completed"
    task.is_completed = True
    task.actual_end_time = datetime.datetime.now()
    if not task.actual_start_time:
        task.actual_start_time = task.start_time or datetime.datetime.now()
    session.add(task)
    session.commit()
    session.refresh(task)
    return f"任务已标记为完成。\n- 项目：{project.name}\n- Task ID：{task.id}\n- 任务：{task.name}\n- 查看位置：项目管理 -> 任务分解(WBS)"

def update_task_status_by_id(task_id: int, status: str, session: Session, current_user: User) -> str:
    task = session.get(Task, task_id)
    if not task:
        return f"未找到 Task ID={task_id} 的任务。"
    project = session.get(Project, task.project_id) if task.project_id else None
    if project and not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    if current_user.role != UserRole.ADMIN and project and not is_project_manager(project, current_user) and task.assignee_id != current_user.id:
        return "权限不足：只有管理员、项目经理或该任务负责人可以更新状态。"

    task.status = status
    task.is_completed = (status == "Completed")
    if status == "Completed":
        task.actual_end_time = datetime.datetime.now()
        if not task.actual_start_time:
            task.actual_start_time = task.start_time or datetime.datetime.now()
    session.add(task)
    session.commit()
    session.refresh(task)
    return f"任务状态已更新。\n- Task ID：{task.id}\n- 任务：{task.name}\n- 新状态：{task.status}"

def list_risks_by_project(project_name: str, only_active: bool, limit: int, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    query = select(RiskRecord).where(RiskRecord.project_id == project.id)
    if only_active:
        query = query.where(RiskRecord.status == "Active")
    risks = session.exec(query.order_by(RiskRecord.created_at.desc()).limit(limit)).all()
    if not risks:
        return "未发现风险记录。"
    lines = []
    for r in risks:
        lines.append(f"- [Risk ID: {r.id}] {r.risk_type}/{r.level} ({r.category})：{r.description} (状态: {r.status})")
    return f"项目【{project.name}】风险列表：\n" + "\n".join(lines) + "\n查看位置：风险预警监控 / 风险填报页面"

def respond_risk_by_id(risk_id: int, response: str, session: Session, current_user: User) -> str:
    risk = session.get(RiskRecord, risk_id)
    if not risk:
        return f"未找到 Risk ID={risk_id} 的风险记录。"
    project = session.get(Project, risk.project_id)
    if not project or not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    risk.engineer_response = response
    risk.responder_id = current_user.id
    risk.response_date = datetime.datetime.now()
    session.add(risk)
    session.commit()
    session.refresh(risk)
    return f"风险响应已提交。\n- 项目：{project.name}\n- Risk ID：{risk.id}\n- 查看位置：风险预警监控 / 风险填报页面"

def create_manual_risk(project_name: str, risk_type: str, level: str, description: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not is_project_manager(project, current_user) and current_user.role != UserRole.ENGINEER:
        return "权限不足：无法创建风险记录。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    record = RiskRecord(
        project_id=project.id,
        risk_type=risk_type,
        category="Warning",
        level=level,
        description=description,
        status="Active",
        trigger_count=1
    )
    session.add(record)
    session.commit()
    session.refresh(record)
    return f"风险已创建。\n- 项目：{project.name}\n- Risk ID：{record.id}\n- 查看位置：风险预警监控 / 风险填报页面"

def list_contracts_by_project(project_name: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"
    contracts = session.exec(select(Contract).where(Contract.project_id == project.id).order_by(Contract.created_at.desc())).all()
    if not contracts:
        return "未找到合同记录。"
    lines = []
    for c in contracts:
        lines.append(f"- [Contract ID: {c.id}] {c.name} | 合作方: {c.unit_name} | 金额: {c.amount} | 已付: {c.paid_amount} | 未付: {c.unpaid_amount}")
    return f"项目【{project.name}】合同列表：\n" + "\n".join(lines) + "\n查看位置：合同管理"

def create_contract_for_project(project_name: str, name: str, unit_name: str, amount: float, sign_date: Optional[str], service_content: Optional[str], session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not is_project_manager(project, current_user):
        return "权限不足：只有该项目的项目经理或管理员可以创建合同。"
    sign_d = parse_date(sign_date)
    contract = Contract(
        project_id=project.id,
        name=name,
        unit_name=unit_name,
        amount=float(amount or 0.0),
        sign_date=sign_d,
        service_content=service_content or "",
        paid_amount=0.0,
        unpaid_amount=float(amount or 0.0)
    )
    session.add(contract)
    session.commit()
    session.refresh(contract)
    return f"合同已创建。\n- 项目：{project.name}\n- Contract ID：{contract.id}\n- 查看位置：合同管理"

def update_contract_payment(contract_id: int, paid_amount: float, unpaid_amount: float, session: Session, current_user: User) -> str:
    contract = session.get(Contract, contract_id)
    if not contract:
        return f"未找到 Contract ID={contract_id} 的合同。"
    project = session.get(Project, contract.project_id)
    if not project or not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"
    if not is_project_manager(project, current_user):
        return "权限不足：只有该项目的项目经理或管理员可以更新合同付款信息。"
    contract.paid_amount = float(paid_amount or 0.0)
    contract.unpaid_amount = float(unpaid_amount or 0.0)
    session.add(contract)
    session.commit()
    session.refresh(contract)
    return f"合同付款信息已更新。\n- Contract ID：{contract.id}\n- 已付：{contract.paid_amount}\n- 未付：{contract.unpaid_amount}"

def estimate_project_investment_by_name(project_name: str, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"
    from app.services.cost_service import estimate_project_investment
    relevant_items = search_knowledge_with_priority(f"{project.name} 投资估算 指标", project.id, session)
    knowledge_context = format_knowledge_context(relevant_items)
    result = estimate_project_investment(project.name, project.overview or "", knowledge_context)
    return f"投资估算完成。\n- 项目：{project.name}\n- 估算结果：{result.estimated_investment}\n- 依据：{result.basis}\n查看位置：费用测算 -> 投资估算"

def calculate_category_ii_fees_by_name(project_name: str, total_investment: float, session: Session, current_user: User) -> str:
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"
    from app.services.cost_service import calculate_category_ii_fees
    relevant_items = search_knowledge_with_priority("建设工程二类费用 费率标准", project.id, session)
    knowledge_context = format_knowledge_context(relevant_items)
    result = calculate_category_ii_fees(project.name, float(total_investment), project.overview or "", knowledge_context)
    return f"二类费用测算完成。\n- 项目：{project.name}\n- 总投资：{total_investment}\n- 结果：{result.fee_details}\n查看位置：费用测算 -> 二类费用测算"

def create_manual_knowledge_entry(task_node: str, title: str, content: str, project_name: Optional[str], session: Session, current_user: User) -> str:
    project_id = None
    if project_name:
        project = find_project_by_name(project_name, session)
        if project:
            if not user_can_access_project(project, current_user, session):
                return "权限不足：您无权访问该项目。"
            project_id = project.id
    from app.services.project_service import call_llm_json
    system_prompt = "你是一个知识库助手。"
    prompt = f"""
    内容：{content}
    
    请生成 JSON:
    {{
        "summary": "简短摘要(50字内)",
        "tags": ["tag1", "tag2"],
        "category": "Experience"
    }}
    """
    meta = call_llm_json(prompt, system_prompt, lobster_agent="knowledge_consultant") or {"summary": "无摘要", "tags": [], "category": "Experience"}
    item = KnowledgeItem(
        title=title,
        category=meta.get("category", "Experience"),
        content_summary=meta.get("summary", ""),
        file_path="manual_entry",
        tags=",".join(meta.get("tags", [])),
        parsed_content=content,
        task_node=task_node,
        is_manual=True,
        source="Manual",
        project_id=project_id
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    where = "知识库（通用）" if not project_id else f"知识库（项目：{project_name}）"
    return f"已写入知识库。\n- 条目ID：{item.id}\n- 标题：{item.title}\n- 位置：{where}"

# ─── 日程 & 日志工具 ───

def create_schedule(
    name: str,
    schedule_date_str: str,
    project_name: Optional[str],
    description: Optional[str],
    schedule_type: str,
    session: Session,
    current_user: User,
    scheduled_at: Optional[datetime.datetime] = None,
) -> str:
    """创建日程（不录入WBS，属于后评价纠错补充）"""
    project_id = None
    resolved_project_name = project_name
    if project_name:
        project = find_project_by_name(project_name, session)
        if project:
            project_id = project.id
            resolved_project_name = project.name

    sd = scheduled_at.date() if scheduled_at else parse_date(schedule_date_str)
    if not sd:
        sd = datetime.date.today()
    occurrence = scheduled_at or datetime.datetime.combine(sd, datetime.time.min)

    schedule = Schedule(
        name=name,
        description=description or "",
        project_id=project_id,
        project_name=resolved_project_name,
        schedule_date=sd,
        scheduled_at=occurrence,
        type=schedule_type or "normal",
        creator_id=current_user.id,
        creator_name=current_user.full_name or current_user.username,
        source="hermes",
    )
    session.add(schedule)
    session.commit()
    session.refresh(schedule)
    return f"日程已创建。\n- 日程ID：{schedule.id}\n- 名称：{schedule.name}\n- 时间：{occurrence.strftime('%Y-%m-%d %H:%M')}\n- 类型：{'项目日程' if schedule_type == 'project' else '普通日程'}\n- 项目：{resolved_project_name or '无'}"


def list_my_schedules(date_str: Optional[str], session: Session, current_user: User) -> str:
    """Query the single personal agenda shared by Feishu, logs and the web."""
    target_day = parse_date(date_str) if date_str else None
    if date_str and not target_day:
        return "未能识别日程日期，请使用“今天”“明天”或具体日期重新查询。"
    from app.services.daily_log_service import today_schedule_items

    target_day = target_day or datetime.date.today()
    agenda = today_schedule_items(session, current_user.id, target_day)
    if not agenda:
        return f"{target_day.isoformat()} 暂无日程或WBS任务安排。"
    lines = []
    for item in agenda:
        time_label = item.scheduled_at.strftime("%H:%M") if item.scheduled_at else "全天"
        source_label = "WBS任务" if item.source == "wbs" else (
            "项目日程" if item.schedule_type == "project" else "普通日程"
        )
        reminder_label = (
            f" | 提醒对象：{item.reminder_user_name}"
            if item.source == "wbs" and item.reminder_user_name else ""
        )
        lines.append(
            f"- [{source_label} ID:{item.id}] {target_day} {time_label} | "
            f"{item.name} | {item.project_name or '无项目'}{reminder_label}"
        )
    return f"您 {target_day.isoformat()} 的日程与WBS任务：\n" + "\n".join(lines)


def write_daily_log(project_name: str, content: str, session: Session, current_user: User) -> str:
    """写工作日报（保存到项目管理日志系统）"""
    project = find_project_by_name(project_name, session)
    if not project:
        return f"未找到名为 '{project_name}' 的项目，请确认项目名称。"
    if not user_can_access_project(project, current_user, session):
        return "权限不足：您无权访问该项目。"

    today = date.today()
    log_entry = WorkLog(
        project_id=project.id,
        user_id=current_user.id,
        user_name=current_user.full_name or current_user.username,
        log_date=today,
        content=content,
        hours=8.0,
        status="Submitted",
    )
    session.add(log_entry)
    session.commit()
    session.refresh(log_entry)
    return f"日报已提交。\n- 项目：{project.name}\n- 日志ID：{log_entry.id}\n- 日期：{today}\n- 状态：已提交"


def check_daily_log_status(session: Session, current_user: User) -> str:
    """检查今日日志状态"""
    today = date.today()
    log = session.exec(
        select(WorkLog).where(
            WorkLog.user_id == current_user.id,
            WorkLog.log_date == today,
            WorkLog.status.in_(["Submitted", "Saved"]),
        )
    ).first()
    if log:
        return f"今日日志已完成。\n- 日志ID：{log.id}\n- 项目：{log.project_id}\n- 状态：{log.status}"
    return "今日尚未提交工作日志，请及时填写日报。"


# --- Tool Mapping ---

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_projects",
            "description": "获取系统中的所有项目列表",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_details",
            "description": "获取特定项目的详细信息，包括任务列表",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_id": {"type": "integer", "description": "项目的唯一标识 ID"},
                },
                "required": ["project_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_project",
            "description": "创建一个新项目。只有管理员或项目经理权限可以执行此操作。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "项目名称"},
                    "industry_type": {"type": "string", "description": "行业类型，如：房建、市政、水利、交通、能源、环保、信息工程等"},
                    "description": {"type": "string", "description": "项目简要描述"},
                },
                "required": ["name", "industry_type", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "在系统知识库中搜索相关文档、政策、标准或案例信息",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词或问题描述"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_suppliers",
            "description": "获取系统中的所有供应商列表",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_letter_draft",
            "description": "为特定项目生成公函代拟稿并保存到系统中的‘文件编辑-往来公函’模块。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "description": {"type": "string", "description": "公函内容的具体描述和要求"},
                    "target_audience": {"type": "string", "description": "公函的发送对象，例如：建设单位、施工单位、设计单位、规自委等"},
                },
                "required": ["project_name", "description", "target_audience"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_letter_opinion",
            "description": "为特定项目生成往来公函-管理意见，并保存到系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "description": {"type": "string", "description": "管理意见的具体描述和要求"},
                },
                "required": ["project_name", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_meeting_minutes_doc",
            "description": "生成会议纪要并保存到系统的‘文件编辑-会议纪要’模块。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "meeting_time": {"type": "string", "description": "会议时间，例如 2026-03-18 10:00"},
                    "meeting_topic": {"type": "string", "description": "会议主题"},
                    "attendees": {"type": "string", "description": "参会单位及人员"},
                    "content": {"type": "string", "description": "会议原始记录/录音转写内容"},
                },
                "required": ["project_name", "meeting_time", "meeting_topic", "attendees", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_feasibility_report_doc",
            "description": "生成可行性研究报告（结构或自动填充）并保存到系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "report_type": {"type": "string", "description": "Simple 或 Standard"},
                    "auto_fill": {"type": "boolean", "description": "是否自动填充章节内容"},
                    "user_input": {"type": "string", "description": "用户补充说明（可选）"},
                },
                "required": ["project_name", "report_type", "auto_fill"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_management_plan_doc",
            "description": "生成项目管理规划大纲（结构或自动填充）并保存到系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "auto_fill": {"type": "boolean", "description": "是否自动填充章节内容"},
                    "user_input": {"type": "string", "description": "用户补充说明（可选）"},
                },
                "required": ["project_name", "auto_fill"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_monthly_report_doc",
            "description": "生成项目月报（结构或自动填充）并保存到系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "month": {"type": "string", "description": "YYYY-MM"},
                    "auto_fill": {"type": "boolean", "description": "是否自动填充月报内容"},
                },
                "required": ["project_name", "month", "auto_fill"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_summary_report_doc",
            "description": "生成项目总结报告（结构或自动填充）并保存到系统。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "auto_fill": {"type": "boolean", "description": "是否自动填充章节内容"},
                    "user_input": {"type": "string", "description": "用户补充说明（可选）"},
                },
                "required": ["project_name", "auto_fill"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_editor_documents",
            "description": "列出文件编辑中心的文档，可按类型或项目筛选。",
            "parameters": {
                "type": "object",
                "properties": {
                    "module_type": {"type": "string", "description": "Letter/Minutes/Feasibility/Plan/Monthly/Summary（可选）"},
                    "project_name": {"type": "string", "description": "项目名称或关键词（可选）"},
                    "limit": {"type": "integer", "description": "返回条数，默认20"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_tasks_by_project",
            "description": "列出某项目任务，可按状态/负责人筛选。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "status": {"type": "string", "description": "任务状态，如 Pending/In Progress/Completed（可选）"},
                    "assignee": {"type": "string", "description": "负责人姓名或用户名（可选）"},
                    "limit": {"type": "integer", "description": "返回条数，默认50"},
                },
                "required": ["project_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_task_for_project_by_name",
            "description": "在指定项目中创建任务（WBS）。仅项目经理/管理员可执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "task_name": {"type": "string", "description": "任务名称"},
                    "assignee": {"type": "string", "description": "负责人姓名或用户名（可选）"},
                    "start_date": {"type": "string", "description": "开始日期 YYYY-MM-DD（可选）"},
                    "end_date": {"type": "string", "description": "结束日期 YYYY-MM-DD（可选）"},
                },
                "required": ["project_name", "task_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "complete_task_by_name",
            "description": "按项目+任务名将任务标记为完成。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "task_name": {"type": "string", "description": "任务名称或关键词"},
                },
                "required": ["project_name", "task_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_task_status_by_id",
            "description": "按 Task ID 更新任务状态。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer", "description": "任务ID"},
                    "status": {"type": "string", "description": "新状态，如 Pending/In Progress/Completed"},
                },
                "required": ["task_id", "status"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_risks_by_project",
            "description": "列出某项目风险记录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "only_active": {"type": "boolean", "description": "仅显示Active风险，默认true"},
                    "limit": {"type": "integer", "description": "返回条数，默认20"},
                },
                "required": ["project_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "respond_risk_by_id",
            "description": "对指定风险记录提交响应。",
            "parameters": {
                "type": "object",
                "properties": {
                    "risk_id": {"type": "integer", "description": "风险ID"},
                    "response": {"type": "string", "description": "响应内容"},
                },
                "required": ["risk_id", "response"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_manual_risk",
            "description": "手工创建风险记录（用于补充识别）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "risk_type": {"type": "string", "description": "风险类型，如 进度风险/质量风险/安全风险/成本风险/其他"},
                    "level": {"type": "string", "description": "高/中/低"},
                    "description": {"type": "string", "description": "风险描述"},
                },
                "required": ["project_name", "risk_type", "level", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_contracts_by_project",
            "description": "列出某项目的合同列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                },
                "required": ["project_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_contract_for_project",
            "description": "为项目创建合同（不含上传解析）。仅项目经理/管理员可执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "name": {"type": "string", "description": "合同名称"},
                    "unit_name": {"type": "string", "description": "合作方/单位名称"},
                    "amount": {"type": "number", "description": "合同金额（元）"},
                    "sign_date": {"type": "string", "description": "签署日期 YYYY-MM-DD（可选）"},
                    "service_content": {"type": "string", "description": "服务内容摘要（可选）"},
                },
                "required": ["project_name", "name", "unit_name", "amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_contract_payment",
            "description": "更新合同的已付/未付金额。",
            "parameters": {
                "type": "object",
                "properties": {
                    "contract_id": {"type": "integer", "description": "合同ID"},
                    "paid_amount": {"type": "number", "description": "已付金额"},
                    "unpaid_amount": {"type": "number", "description": "未付金额"},
                },
                "required": ["contract_id", "paid_amount", "unpaid_amount"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "estimate_project_investment_by_name",
            "description": "对项目进行投资估算（AI）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                },
                "required": ["project_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_category_ii_fees_by_name",
            "description": "对项目进行二类费用测算（AI）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "total_investment": {"type": "number", "description": "总投资（万元或元，按你的输入原样用于计算）"},
                },
                "required": ["project_name", "total_investment"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_manual_knowledge_entry",
            "description": "新增知识库专家经验（手工录入）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_node": {"type": "string", "description": "任务节点/主题"},
                    "title": {"type": "string", "description": "标题"},
                    "content": {"type": "string", "description": "正文内容"},
                    "project_name": {"type": "string", "description": "关联项目（可选）"},
                },
                "required": ["task_node", "title", "content"],
            },
        },
    },
    # ─── 日程 & 日志工具定义 ───
    {
        "type": "function",
        "function": {
            "name": "create_schedule",
            "description": "创建日程（普通日程或项目日程），不录入WBS进度计划，属于后评价纠错补充。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "日程名称"},
                    "schedule_date_str": {"type": "string", "description": "日程日期 YYYY-MM-DD"},
                    "project_name": {"type": "string", "description": "关联项目名称（可选）"},
                    "description": {"type": "string", "description": "日程描述（可选）"},
                    "schedule_type": {"type": "string", "description": "normal 或 project"},
                },
                "required": ["name", "schedule_date_str", "schedule_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_my_schedules",
            "description": "查询我的日程安排。",
            "parameters": {
                "type": "object",
                "properties": {
                    "date_str": {"type": "string", "description": "日期 YYYY-MM-DD（可选）"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_daily_log",
            "description": "写工作日报（保存到项目管理日志系统）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_name": {"type": "string", "description": "项目名称或关键词"},
                    "content": {"type": "string", "description": "工作日报内容"},
                },
                "required": ["project_name", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_daily_log_status",
            "description": "检查今日是否已经提交工作日报。",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]

def execute_tool(name: str, arguments: Dict[str, Any], session: Session, current_user: User) -> str:
    """Execute the specified tool with arguments."""
    try:
        if name == "list_projects":
            return list_projects(session, current_user)
        elif name == "get_project_details":
            return get_project_details(arguments["project_id"], session, current_user)
        elif name == "create_project":
            return create_project(arguments["name"], arguments["industry_type"], arguments["description"], session, current_user)
        elif name == "search_knowledge":
            return search_knowledge(arguments["query"], session, current_user)
        elif name == "list_suppliers":
            return list_suppliers(session, current_user)
        elif name == "create_letter_draft":
            return create_letter_draft(arguments["project_name"], arguments["description"], arguments["target_audience"], session, current_user)
        elif name == "create_letter_opinion":
            return create_letter_opinion(arguments["project_name"], arguments["description"], session, current_user)
        elif name == "create_meeting_minutes_doc":
            return create_meeting_minutes_doc(arguments["project_name"], arguments["meeting_time"], arguments["meeting_topic"], arguments["attendees"], arguments["content"], session, current_user)
        elif name == "create_feasibility_report_doc":
            return create_feasibility_report_doc(arguments["project_name"], arguments["report_type"], arguments["auto_fill"], arguments.get("user_input"), session, current_user)
        elif name == "create_management_plan_doc":
            return create_management_plan_doc(arguments["project_name"], arguments["auto_fill"], arguments.get("user_input"), session, current_user)
        elif name == "create_monthly_report_doc":
            return create_monthly_report_doc(arguments["project_name"], arguments["month"], arguments["auto_fill"], session, current_user)
        elif name == "create_summary_report_doc":
            return create_summary_report_doc(arguments["project_name"], arguments["auto_fill"], arguments.get("user_input"), session, current_user)
        elif name == "list_editor_documents":
            return list_editor_documents(arguments.get("module_type"), arguments.get("project_name"), int(arguments.get("limit", 20)), session, current_user)
        elif name == "list_tasks_by_project":
            return list_tasks_by_project(arguments["project_name"], arguments.get("status"), arguments.get("assignee"), int(arguments.get("limit", 50)), session, current_user)
        elif name == "create_task_for_project_by_name":
            return create_task_for_project_by_name(arguments["project_name"], arguments["task_name"], arguments.get("assignee"), arguments.get("start_date"), arguments.get("end_date"), session, current_user)
        elif name == "complete_task_by_name":
            return complete_task_by_name(arguments["project_name"], arguments["task_name"], session, current_user)
        elif name == "update_task_status_by_id":
            return update_task_status_by_id(int(arguments["task_id"]), arguments["status"], session, current_user)
        elif name == "list_risks_by_project":
            return list_risks_by_project(arguments["project_name"], bool(arguments.get("only_active", True)), int(arguments.get("limit", 20)), session, current_user)
        elif name == "respond_risk_by_id":
            return respond_risk_by_id(int(arguments["risk_id"]), arguments["response"], session, current_user)
        elif name == "create_manual_risk":
            return create_manual_risk(arguments["project_name"], arguments["risk_type"], arguments["level"], arguments["description"], session, current_user)
        elif name == "list_contracts_by_project":
            return list_contracts_by_project(arguments["project_name"], session, current_user)
        elif name == "create_contract_for_project":
            return create_contract_for_project(arguments["project_name"], arguments["name"], arguments["unit_name"], float(arguments["amount"]), arguments.get("sign_date"), arguments.get("service_content"), session, current_user)
        elif name == "update_contract_payment":
            return update_contract_payment(int(arguments["contract_id"]), float(arguments["paid_amount"]), float(arguments["unpaid_amount"]), session, current_user)
        elif name == "estimate_project_investment_by_name":
            return estimate_project_investment_by_name(arguments["project_name"], session, current_user)
        elif name == "calculate_category_ii_fees_by_name":
            return calculate_category_ii_fees_by_name(arguments["project_name"], float(arguments["total_investment"]), session, current_user)
        elif name == "create_manual_knowledge_entry":
            return create_manual_knowledge_entry(arguments["task_node"], arguments["title"], arguments["content"], arguments.get("project_name"), session, current_user)
        elif name == "create_schedule":
            return create_schedule(arguments["name"], arguments["schedule_date_str"], arguments.get("project_name"), arguments.get("description"), arguments["schedule_type"], session, current_user)
        elif name == "list_my_schedules":
            return list_my_schedules(arguments.get("date_str"), session, current_user)
        elif name == "write_daily_log":
            return write_daily_log(arguments["project_name"], arguments["content"], session, current_user)
        elif name == "check_daily_log_status":
            return check_daily_log_status(session, current_user)
        else:
            return f"未知工具: {name}"
    except Exception as e:
        return f"执行工具 {name} 时出错: {str(e)}"

# --- Agent Logic ---

def parse_dsml_tool_calls(text: str) -> List[Dict[str, Any]]:
    """
    Fallback parser for < | DSML | ... > tool call format.
    Supports optional spaces around | symbols.
    """
    tool_calls = []
    # Pattern to match < | DSML | invoke name="tool_name"> ... </ | DSML | invoke>
    # Allowing for spaces around |
    invoke_pattern = re.compile(
        r'<[\s]*\|[\s]*DSML[\s]*\|[\s]*invoke(?:[\s]+name|_name)="([^"]+)">([\s\S]*?)<[\s]*/[\s]*\|[\s]*DSML[\s]*\|[\s]*invoke>'
    )
    param_pattern = re.compile(r'<[\s]*\|[\s]*DSML[\s]*\|[\s]*parameter name="([^"]+)"[^>]*>([\s\S]*?)<[\s]*/[\s]*\|[\s]*DSML[\s]*\|[\s]*parameter>')
    
    for match in invoke_pattern.finditer(text):
        name = match.group(1)
        params_text = match.group(2)
        arguments = {}
        for p_match in param_pattern.finditer(params_text):
            p_name = p_match.group(1)
            p_value = p_match.group(2).strip()
            # Try to convert to int if possible, else keep string
            if p_value.isdigit():
                arguments[p_name] = int(p_value)
            else:
                arguments[p_name] = p_value
        
        tool_calls.append({
            "id": f"call_{uuid.uuid4().hex[:8]}",
            "type": "function",
            "function": {
                "name": name,
                "arguments": json.dumps(arguments)
            }
        })
    return tool_calls

import uuid

def extract_letter_draft_args_from_query(query: str) -> Optional[Dict[str, str]]:
    q = query.strip()
    if not q:
        return None

    intent_keywords = ["代拟稿", "往来公函", "公函", "函", "起草", "生成", "拟稿"]
    if not any(k in q for k in intent_keywords):
        return None

    if "代拟稿" not in q and "往来公函" not in q and "公函" not in q:
        return None

    project_name = ""
    m = re.search(r"生成(.+?)代拟稿", q)
    if m:
        project_name = m.group(1).strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*代拟稿", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)代拟稿", q)
        if m:
            project_name = m.group(1).strip(" ，,。；;：:")

    description = q
    m = re.search(r"(内容为|内容是|内容：|内容:)([\s\S]+)$", q)
    if m:
        description = m.group(2).strip()

    target_audience = "建设单位"
    for kw in ["建设单位", "施工单位", "设计单位", "监理单位", "规自委", "发改委", "业主", "甲方", "主管部门"]:
        if kw in q:
            target_audience = kw
            break

    return {"project_name": project_name, "description": description, "target_audience": target_audience}

def extract_letter_opinion_args_from_query(query: str) -> Optional[Dict[str, str]]:
    q = query.strip()
    if not q:
        return None
    if "管理意见" not in q:
        return None
    project_name = ""
    m = re.search(r"生成(.+?)管理意见", q)
    if m:
        project_name = m.group(1).strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*管理意见", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        return None
    description = q
    m = re.search(r"(内容为|内容是|内容：|内容:)([\s\S]+)$", q)
    if m:
        description = m.group(2).strip()
    return {"project_name": project_name, "description": description}

def extract_monthly_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q or "月报" not in q:
        return None
    project_name = ""
    m = re.search(r"生成(.+?)(\d{4}-\d{2})月报", q)
    month = None
    if m:
        project_name = m.group(1).strip(" ，,。；;：:")
        month = m.group(2)
    if not month:
        m = re.search(r"(\d{4}-\d{2})月报", q)
        if m:
            month = m.group(1)
    if not month:
        month = datetime.date.today().strftime("%Y-%m")
    if not project_name:
        m = re.search(r"生成(.+?)月报", q)
        if m:
            project_name = m.group(1).strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*月报", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        return None
    return {"project_name": project_name, "month": month, "auto_fill": True}

def extract_summary_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q or ("总结报告" not in q and "项目总结" not in q):
        return None
    project_name = ""
    m = re.search(r"生成(.+?)(总结报告|项目总结)", q)
    if m:
        project_name = m.group(1).strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*总结", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        return None
    user_input = None
    m = re.search(r"(内容为|内容是|内容：|内容:)([\s\S]+)$", q)
    if m:
        user_input = m.group(2).strip()
    return {"project_name": project_name, "auto_fill": True, "user_input": user_input}

def extract_task_create_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return None
    if not any(k in q for k in ["创建任务", "新增任务", "添加任务"]):
        return None
    if "项目" not in q:
        return None

    project_name = ""
    m = re.search(r"在(.+?)项目", q)
    if m:
        project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"为(.+?)项目", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*(创建任务|新增任务|添加任务)", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        return None

    task_name = ""
    m = re.search(r"(创建任务|新增任务|添加任务)[:：\s]*(.+)$", q)
    if m:
        task_name = m.group(2).strip()
        task_name = re.split(r"(负责人|负责人：|负责人:|计划|开始|截止|到|至)", task_name)[0].strip(" ，,。；;：:")
    if not task_name:
        return None

    assignee = None
    m = re.search(r"负责人[:：\s]*([^\s，,。；;]+)", q)
    if m:
        assignee = m.group(1).strip()

    start_date = None
    end_date = None
    m = re.search(r"(\d{4}-\d{2}-\d{2})\s*(至|~|-|到)\s*(\d{4}-\d{2}-\d{2})", q)
    if m:
        start_date = m.group(1)
        end_date = m.group(3)

    return {"project_name": project_name, "task_name": task_name, "assignee": assignee, "start_date": start_date, "end_date": end_date}

def extract_task_complete_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return None
    if "完成任务" not in q:
        return None
    project_name = ""
    m = re.search(r"在(.+?)项目", q)
    if m:
        project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        m = re.search(r"(.+?)项目.*完成任务", q)
        if m:
            project_name = (m.group(1) + "项目").strip(" ，,。；;：:")
    if not project_name:
        return None
    task_name = ""
    m = re.search(r"完成任务[:：\s]*(.+)$", q)
    if m:
        task_name = m.group(1).strip(" ，,。；;：:")
    if not task_name:
        return None
    return {"project_name": project_name, "task_name": task_name}

def extract_risk_respond_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip()
    if not q:
        return None
    m = re.search(r"(风险ID|Risk ID|risk_id)[:：\s]*([0-9]+)", q, re.IGNORECASE)
    if not m:
        return None
    risk_id = int(m.group(2))
    response = None
    m2 = re.search(r"(回复|响应|处置|措施)[:：\s]*([\s\S]+)$", q)
    if m2:
        response = m2.group(2).strip()
    m3 = re.search(r"(内容为|内容是|内容：|内容:)([\s\S]+)$", q)
    if m3:
        response = m3.group(2).strip()
    if not response:
        return None
    return {"risk_id": risk_id, "response": response}

def extract_schedule_create_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    """识别新建日程意图"""
    q = query.strip()
    if not q:
        return None
    if not any(k in q for k in ["新建日程", "创建日程", "安排日程", "添加日程", "日程", "安排会议", "预约"]):
        return None

    name = q
    schedule_type = "normal"
    if "项目" in q:
        schedule_type = "project"

    # 提取日期
    schedule_date_str = date.today().isoformat()
    m = re.search(r"(\d{4}-\d{2}-\d{2})", q)
    if m:
        schedule_date_str = m.group(1)

    # 提取项目名
    project_name = None
    if schedule_type == "project":
        m = re.search(r"项目[:：\s]*([一-龥a-zA-Z0-9]+)", q)
        if m:
            project_name = m.group(1)

    description = q
    m = re.search(r"(描述|内容|备注|说明)[:：\s]+(.+)$", q)
    if m:
        description = m.group(2).strip()

    return {
        "name": name[:100],
        "schedule_date_str": schedule_date_str,
        "project_name": project_name,
        "description": description,
        "schedule_type": schedule_type,
    }

def extract_daily_log_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    """识别写日报意图"""
    q = query.strip()
    if not q:
        return None
    if not any(k in q for k in ["写日报", "提交日志", "今日日志", "工作日报", "提交日报", "日报"]):
        return None

    project_name = None
    content = q

    m = re.search(r"(项目|在)([一-龥a-zA-Z0-9]+项目)", q)
    if m:
        project_name = m.group(2)
    if not project_name:
        m = re.search(r"([一-龥a-zA-Z]+项目)[\s，,。；;：:]", q)
        if m:
            project_name = m.group(1)

    m = re.search(r"(内容|写)[:：\s]+(.+)$", q)
    if m:
        content = m.group(2).strip()
    else:
        content = q.replace("写日报", "").replace("提交日志", "").replace("工作日报", "").strip()

    if not project_name:
        return None

    return {"project_name": project_name, "content": content or q}

def extract_list_schedules_args_from_query(query: str) -> Optional[Dict[str, Any]]:
    """识别查看日程意图"""
    q = query.strip()
    if not q:
        return None
    if not any(k in q for k in ["查看日程", "我的日程", "今日日程", "日程列表", "今天有什么"]):
        return None
    date_str = None
    m = re.search(r"(\d{4}-\d{2}-\d{2})", q)
    if m:
        date_str = m.group(1)
    return {"date_str": date_str}

def chat_with_assistant(query: str, history: List[Dict[str, str]], current_user: User, session: Session) -> Iterator[str]:
    """
    Core agent loop with tool calling support.
    """
    client, model = get_llm_client_and_model()
    config_rows = session.exec(select(SystemConfig)).all()
    config_dict = {c.key: c.value for c in config_rows}
    provider = "deepseek" if "deepseek" in (model or "").lower() else "qwen"

    direct_args = extract_letter_draft_args_from_query(query)
    if direct_args:
        inferred_project_name = direct_args.get("project_name") or ""
        if not inferred_project_name:
            inferred = infer_project_from_query(query, session, current_user)
            if inferred:
                inferred_project_name = inferred.name
        if not inferred_project_name:
            yield "未在指令中识别到明确项目名称，且无法根据描述匹配到项目。建议在指令中补充项目关键词（如“工人体育馆”或“北京工人体育馆改造复建项目”）。"
            return

        yield f"收到指令，正在生成并保存代拟稿...\n（已自动匹配项目：{inferred_project_name}）\n"
        result = create_letter_draft(
            inferred_project_name,
            direct_args["description"],
            direct_args["target_audience"],
            session,
            current_user
        )
        yield result
        return

    direct_opinion = extract_letter_opinion_args_from_query(query)
    if direct_opinion:
        yield "收到指令，正在生成并保存管理意见...\n"
        yield create_letter_opinion(direct_opinion["project_name"], direct_opinion["description"], session, current_user)
        return

    direct_monthly = extract_monthly_args_from_query(query)
    if direct_monthly:
        yield "收到指令，正在生成并保存项目月报...\n"
        yield create_monthly_report_doc(direct_monthly["project_name"], direct_monthly["month"], True, session, current_user)
        return

    direct_summary = extract_summary_args_from_query(query)
    if direct_summary:
        yield "收到指令，正在生成并保存项目总结报告...\n"
        yield create_summary_report_doc(direct_summary["project_name"], True, direct_summary.get("user_input"), session, current_user)
        return

    direct_task_create = extract_task_create_args_from_query(query)
    if direct_task_create:
        yield "收到指令，正在创建任务...\n"
        yield create_task_for_project_by_name(
            direct_task_create["project_name"],
            direct_task_create["task_name"],
            direct_task_create.get("assignee"),
            direct_task_create.get("start_date"),
            direct_task_create.get("end_date"),
            session,
            current_user
        )
        return

    direct_task_complete = extract_task_complete_args_from_query(query)
    if direct_task_complete:
        yield "收到指令，正在标记任务完成...\n"
        yield complete_task_by_name(direct_task_complete["project_name"], direct_task_complete["task_name"], session, current_user)
        return

    direct_risk_resp = extract_risk_respond_args_from_query(query)
    if direct_risk_resp:
        yield "收到指令，正在提交风险响应...\n"
        yield respond_risk_by_id(direct_risk_resp["risk_id"], direct_risk_resp["response"], session, current_user)
        return

    direct_schedule = extract_schedule_create_args_from_query(query)
    if direct_schedule:
        yield f"收到指令，正在创建{'项目' if direct_schedule.get('schedule_type') == 'project' else '普通'}日程...\n"
        yield create_schedule(
            direct_schedule["name"],
            direct_schedule["schedule_date_str"],
            direct_schedule.get("project_name"),
            direct_schedule.get("description"),
            direct_schedule.get("schedule_type", "normal"),
            session,
            current_user,
        )
        return

    direct_list_schedules = extract_list_schedules_args_from_query(query)
    if direct_list_schedules:
        yield list_my_schedules(direct_list_schedules.get("date_str"), session, current_user)
        return

    direct_daily_log = extract_daily_log_args_from_query(query)
    if direct_daily_log:
        yield "收到指令，正在提交工作日报...\n"
        yield write_daily_log(direct_daily_log["project_name"], direct_daily_log["content"], session, current_user)
        return

    system_prompt = f"""
    你是一个集成了工程咨询系统操作能力的AI助手。
    你的名字叫“管库AI助手”，功能类似于 OpenClaw，可以帮助用户操作系统。
    
    【当前用户信息】
    - 用户名: {current_user.full_name or current_user.username}
    - 角色: {current_user.role}
    
    【核心能力】
    1. **回答咨询**: 基于知识库和自身经验，回答工程咨询相关的专业问题。
    2. **操作系统**: 用户可以直接要求你执行操作。
    3. **权限感知**: 你只能执行用户权限范围内的操作。
    4. **任务反馈**: 在执行操作后，必须清晰地向用户反馈执行结果。
    
    【重要：工具调用规范】
    - 如果需要调用工具，请使用系统提供的工具调用机制。
    - **严禁**直接将工具调用代码（如 < | DSML | ... > 或 JSON 格式）作为文本返回给用户。
    - 如果你使用了工具，在工具返回结果后，你应该根据结果向用户解释发生了什么。
    """
    
    messages = [{"role": "system", "content": system_prompt}]
    for h in history:
        # Clean up history messages
        msg = {"role": h["role"], "content": h["content"]}
        if "name" in h: msg["name"] = h["name"]
        if "tool_call_id" in h: msg["tool_call_id"] = h["tool_call_id"]
        messages.append(msg)
    messages.append({"role": "user", "content": query})
    
    try:
        # Step 1: Initial LLM call
        if HAS_OPENAI_V1:
            request_kwargs = build_chat_kwargs(
                provider=provider,
                model=model,
                messages=messages,
                timeout=120.0,
                config_dict=config_dict,
                with_temperature=True,
            )
            request_kwargs["tools"] = TOOLS
            request_kwargs["tool_choice"] = "auto"
            response = client.chat.completions.create(**request_kwargs)
            try_record_token_usage(session, current_user, response, "AI 助手工具规划")
            
            response_message = response.choices[0].message
            content = response_message.content or ""
            tool_calls = response_message.tool_calls
            
            # Fallback for models that output DSML tags in content instead of tool_calls
            if not tool_calls and "DSML" in content:
                print("Detected DSML tags in content, parsing manually...")
                dsml_tool_calls = parse_dsml_tool_calls(content)
                if dsml_tool_calls:
                    # Convert simple dict to ToolCall object-like
                    from types import SimpleNamespace
                    tool_calls = []
                    for dtc in dsml_tool_calls:
                        tc = SimpleNamespace()
                        tc.id = dtc["id"]
                        tc.type = "function"
                        tc.function = SimpleNamespace()
                        tc.function.name = dtc["function"]["name"]
                        tc.function.arguments = dtc["function"]["arguments"]
                        tool_calls.append(tc)
                    # Clear the leaked DSML content from the message we'll append to history
                    response_message.content = "正在执行操作..." 
            
            if tool_calls:
                # Step 2: Handle tool calls
                messages.append(response_message)
                
                for tool_call in tool_calls:
                    function_name = tool_call.function.name
                    function_args = json.loads(tool_call.function.arguments)
                    
                    print(f"Agent is calling tool: {function_name} with {function_args}")
                    tool_result = execute_tool(function_name, function_args, session, current_user)
                    
                    messages.append({
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": function_name,
                        "content": tool_result,
                    })
                
                # Step 3: Final response
                final_response = client.chat.completions.create(**build_chat_kwargs(
                    provider=provider,
                    model=model,
                    messages=messages,
                    timeout=120.0,
                    config_dict=config_dict,
                    with_temperature=True,
                ))
                try_record_token_usage(session, current_user, final_response, "AI 助手最终响应")
                final_content = final_response.choices[0].message.content or ""
                try:
                    GeneratedFileService.auto_save(
                        user_id=current_user.id if current_user else 1,
                        title=f"AI助手对话-{query[:50]}",
                        content_text=final_content,
                        source_module="agent",
                    )
                except Exception:
                    pass
                chunk_size = 20
                for i in range(0, len(final_content), chunk_size):
                    yield final_content[i:i+chunk_size]
            else:
                # No tools needed, direct response
                try:
                    GeneratedFileService.auto_save(
                        user_id=current_user.id if current_user else 1,
                        title=f"AI助手对话-{query[:50]}",
                        content_text=content,
                        source_module="agent",
                    )
                except Exception:
                    pass
                chunk_size = 20
                for i in range(0, len(content), chunk_size):
                    yield content[i:i+chunk_size]
        else:
            # Older openai usage (Non-streaming tools is safer)
            # Old openai doesn't support 'tools' as easily as V1. 
            # We'll use function calling if supported, or just fallback to text
            try:
                # Map TOOLS to old functions format
                functions = [t["function"] for t in TOOLS]
                
                response = client.ChatCompletion.create(
                    model=model,
                    messages=messages,
                    functions=functions,
                    function_call="auto",
                    temperature=0.3
                )
                try_record_token_usage(session, current_user, response, "AI 助手工具规划")
                
                response_message = response.choices[0].message
                if response_message.get("function_call"):
                    function_name = response_message.function_call.name
                    function_args = json.loads(response_message.function_call.arguments)
                    
                    print(f"Agent is calling function (legacy): {function_name}")
                    tool_result = execute_tool(function_name, function_args, session, current_user)
                    
                    messages.append(response_message)
                    messages.append({
                        "role": "function",
                        "name": function_name,
                        "content": tool_result,
                    })
                    
                    final_response = client.ChatCompletion.create(
                        model=model,
                        messages=messages,
                        temperature=0.3
                    )
                    try_record_token_usage(session, current_user, final_response, "AI 助手最终响应")
                    content = final_response.choices[0].message['content']
                else:
                    content = response_message['content']

                try:
                    GeneratedFileService.auto_save(
                        user_id=current_user.id if current_user else 1,
                        title=f"AI助手对话-{query[:50]}",
                        content_text=content,
                        source_module="agent",
                    )
                except Exception:
                    pass
                chunk_size = 20
                for i in range(0, len(content), chunk_size):
                    yield content[i:i+chunk_size]
            except Exception as e:
                print(f"Legacy Tool Error: {e}")
                # Fallback to simple chat if tool calling fails on old version
                response = client.ChatCompletion.create(
                    model=model,
                    messages=messages,
                    temperature=0.3
                )
                try_record_token_usage(session, current_user, response, "AI 助手直接响应")
                content = response.choices[0].message['content']
                yield content
                
    except Exception as e:
        print(f"Assistant Error: {e}")
        yield f"AI 助手遇到错误: {str(e)}"
