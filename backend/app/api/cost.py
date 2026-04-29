from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlmodel import Session, select
from app.database import get_session
from app.models.project import Project
from app.models.cost import CategoryIIFeeResult, InvestmentEstimationResult, CostAnalysisReport, CostAnalysisRecord
from app.services.cost_service import calculate_category_ii_fees, estimate_project_investment, generate_cost_analysis_report, extract_text_from_file
from app.services.knowledge_service import search_knowledge_with_priority, format_knowledge_context
from app.api import deps
from app.models.user import User
from datetime import datetime
import json

router = APIRouter()

@router.post("/{project_id}/calculate-fees", response_model=CategoryIIFeeResult)
def calculate_fees(
    project_id: int,
    total_investment: float,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base
    search_query = "建设工程二类费用 费率标准"
    relevant_items = search_knowledge_with_priority(search_query, project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    result = calculate_category_ii_fees(
        project.name,
        total_investment,
        project.overview or "",
        knowledge_context,
        current_user=current_user,
        session=session,
    )
    result.project_id = project_id
    return result

@router.post("/{project_id}/estimate-investment", response_model=InvestmentEstimationResult)
def estimate_investment(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Search knowledge base
    search_query = f"{project.name} 投资估算 指标"
    relevant_items = search_knowledge_with_priority(search_query, project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    result = estimate_project_investment(
        project.name,
        project.overview or "",
        knowledge_context,
        current_user=current_user,
        session=session,
    )
    result.project_id = project_id
    return result

@router.post("/{project_id}/analyze-cost", response_model=CostAnalysisReport)
async def analyze_cost(
    project_id: int, 
    analysis_type: str = Form(...),
    files: List[UploadFile] = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    file_contents = {}
    for file in files:
        content = await file.read()
        text = extract_text_from_file(content, file.filename)
        file_contents[file.filename] = text
        
    # Search knowledge base
    search_query = f"{analysis_type} 审计标准 造价规范"
    relevant_items = search_knowledge_with_priority(search_query, project_id, session)
    knowledge_context = format_knowledge_context(relevant_items)
        
    result = generate_cost_analysis_report(
        project.name,
        analysis_type,
        file_contents,
        knowledge_context,
        current_user=current_user,
        session=session,
    )
    result.project_id = project_id
    
    # Save to DB
    try:
        record = CostAnalysisRecord(
            project_id=project_id,
            analysis_type=analysis_type,
            report_content=result.report_content,
            file_names=json.dumps(list(file_contents.keys()), ensure_ascii=False),
            created_at=datetime.now().isoformat()
        )
        session.add(record)
        session.commit()
    except Exception as e:
        print(f"Failed to save analysis record: {e}")
        # We don't block return if save fails, but it's good to know.
    
    return result

@router.get("/{project_id}/analysis-result", response_model=Optional[CostAnalysisRecord])
def get_latest_analysis(
    project_id: int, 
    analysis_type: str = Query(...),
    session: Session = Depends(get_session)
):
    statement = select(CostAnalysisRecord).where(
        CostAnalysisRecord.project_id == project_id,
        CostAnalysisRecord.analysis_type == analysis_type
    ).order_by(CostAnalysisRecord.created_at.desc())
    
    result = session.exec(statement).first()
    return result
