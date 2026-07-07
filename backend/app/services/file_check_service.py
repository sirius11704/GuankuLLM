from typing import Optional
from sqlmodel import Session, select
from app.models.project import Project
from app.models.knowledge import KnowledgeItem
from app.models.editor import FileCheckResult, FileCheckIssue
from app.services.project_service import call_llm_text, call_llm_json
from app.models.user import User
import json

def check_file_consistency(
    session: Session,
    project_id: int,
    file_content: str,
    current_user: Optional[User] = None,
) -> FileCheckResult:
    # 1. Get Project Info
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")
    
    project_info = f"""
    Project Name: {project.name}
    Location: {project.location}
    Industry: {project.industry_type}
    Status: {project.status}
    Start Date: {project.start_date}
    End Date: {project.end_date}
    Manager: {project.manager_name}
    Overview: {project.overview}
    Investment: {project.investment_scale}
    Contract Amount: {project.contract_amount}
    Construction Unit: {project.construction_unit_name}
    """
    
    # 2. Get Related Knowledge (Policies)
    # Fetch relevant policies. For now, fetch generic policies or those tagged 'Policy'.
    policies = session.exec(select(KnowledgeItem).where(KnowledgeItem.category == "Policy").limit(5)).all()
    policy_text = "\n".join([f"- {p.title}: {p.content_summary}" for p in policies])
    
    # 3. LLM Prompt
    system_prompt = "You are a professional engineering consultant auditor. Your job is to check document consistency against project data and policies."
    user_prompt = f"""
    Please audit the following document content based on the provided Project Info and Policy Database.
    
    【Project Info (Truth)】
    {project_info}
    
    【Policy Database (Rules)】
    {policy_text}
    
    【Document Content (To Check)】
    {file_content[:15000]} 
    
    Task:
    1. Check if the document matches the Project Info (e.g., is the name/location/investment/manager correct?).
    2. Check if the document complies with the policies (e.g., terminology, forbidden clauses).
    3. Return the result in JSON format (NO MARKDOWN):
    {{
        "overall_score": 85,
        "summary": "Document is mostly correct but has wrong investment amount.",
        "issues": [
            {{
                "id": 1,
                "original_text": "Investment is 500M",
                "issue_type": "Consistency",
                "description": "Project info says 600M",
                "suggestion": "Change to 600M",
                "severity": "High"
            }}
        ]
    }}
    """
    
    try:
        data = call_llm_json(
            user_prompt,
            system_prompt,
            current_user=current_user,
            session=session,
            usage_description="文件一致性审查",
            lobster_agent="document_writer",
        )
        if not data:
             return FileCheckResult(overall_score=0, summary="Analysis Failed (No JSON)", issues=[], parsed_content=file_content)
        return FileCheckResult(**data, parsed_content=file_content)
    except Exception as e:
        print(f"LLM Error: {e}")
        return FileCheckResult(overall_score=0, summary=f"Analysis Failed: {str(e)}", issues=[], parsed_content=file_content)

def fix_document_issues(
    session: Session,
    project_id: int,
    file_content: str,
    issues: list,
    current_user: Optional[User] = None,
) -> str:
    # LLM Prompt to rewrite
    system_prompt = "You are an expert document editor. Output only the fixed content."
    user_prompt = f"""
    Please fix the document based on the following issues:
    {json.dumps([i.dict() for i in issues], ensure_ascii=False)}
    
    Original Content:
    {file_content}
    
    Output the full fixed content directly. Do not include explanations.
    """
    return call_llm_text(
        user_prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="文件问题修复",
        lobster_agent="document_writer",
    )

def rewrite_file_style(
    session: Session,
    project_id: int,
    source_content: str,
    target_content: str,
    current_user: Optional[User] = None,
) -> str:
    # 1. Get Project Info
    project = session.get(Project, project_id)
    project_info = ""
    if project:
        project_info = f"Project: {project.name}, Location: {project.location}, Overview: {project.overview}"
    
    # 2. Get Related Knowledge (Policies) for context
    policies = session.exec(select(KnowledgeItem).where(KnowledgeItem.category == "Policy").limit(3)).all()
    policy_text = "\n".join([f"- {p.title}: {p.content_summary}" for p in policies])

    system_prompt = "You are an expert engineering document writer. Output only the new document content."
    user_prompt = f"""
    Task: Rewrite the Source Content to match the style, format, and structure of the Target Document, incorporating Project Info and relevant Policies.
    
    【Project Info】
    {project_info}
    
    【Policy Context】
    {policy_text}
    
    【Target Style/Format Reference (Template)】
    {target_content[:5000]}
    
    【Source Content (Requirements/Input)】
    {source_content[:10000]}
    
    Output the new document content directly.
    """
    return call_llm_text(
        user_prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="文件风格改写",
        lobster_agent="document_writer",
    )
