from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from typing import List, Dict
from sqlmodel import Session, select
from app.database import get_session
from app.models.evaluation import (
    PostEvaluation, PostEvaluationRead, 
    EconomicAnalysisData, ComplianceCheckData, RiskAnalysisData,
    ComprehensiveReportInput, ComplianceItem
)
from app.models.project import Project
from app.services.evaluation_service import (
    generate_post_evaluation,
    prepare_economic_data,
    prepare_compliance_data,
    check_compliance_list_service,
    prepare_risk_data,
    generate_comprehensive_report
)
from io import BytesIO
from docx import Document
from urllib.parse import quote

router = APIRouter()

@router.get("/prepare/economic/{project_id}", response_model=EconomicAnalysisData)
def get_economic_data(project_id: int, session: Session = Depends(get_session)):
    try:
        return prepare_economic_data(session, project_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prepare/compliance/{project_id}", response_model=ComplianceCheckData)
def get_compliance_data(project_id: int, session: Session = Depends(get_session)):
    try:
        return prepare_compliance_data(session, project_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/check-compliance/{project_id}", response_model=ComplianceCheckData)
def check_compliance(project_id: int, items: List[ComplianceItem], session: Session = Depends(get_session)):
    try:
        return check_compliance_list_service(session, project_id, items)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prepare/risk/{project_id}", response_model=RiskAnalysisData)
def get_risk_data(project_id: int, session: Session = Depends(get_session)):
    try:
        return prepare_risk_data(session, project_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/generate", response_model=PostEvaluationRead)
def generate_report(input_data: ComprehensiveReportInput, session: Session = Depends(get_session)):
    try:
        return generate_comprehensive_report(session, input_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze/{project_id}", response_model=PostEvaluationRead)
def analyze_project(project_id: int, config: Dict[str, float], session: Session = Depends(get_session)):
    """Legacy Endpoint for compatibility"""
    try:
        return generate_post_evaluation(session, project_id, config)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/dashboard-stats")
def get_dashboard_stats(session: Session = Depends(get_session)):
    try:
        evals = session.exec(select(PostEvaluation)).all()
        quadrant_data = []

        for e in evals:
            p = session.get(Project, e.project_id)
            if not p:
                continue
            economic_score = float(e.economic_score or 0)
            execution_score = float(e.execution_score or 0)
            category = "瘦狗项目"
            if economic_score >= 80 and execution_score >= 80:
                category = "明星项目"
            elif economic_score >= 80:
                category = "现金牛项目"
            elif execution_score >= 80:
                category = "潜力项目"
            quadrant_data.append([
                round(economic_score, 1),
                round(execution_score, 1),
                p.name,
                category,
                e.project_id
            ])

        from app.services.evaluation_service import get_benchmark, DEFAULT_COEFFICIENTS, BASE_RATE
        from app.models.project import WorkLog
        import json

        all_projects = session.exec(select(Project)).all()
        sector_stats = {}
        sectors = ["全过程咨询", "项目可行性研究", "专项研究报告编制", "项目管理咨询", "项目专项咨询"]

        for s in sectors:
            nat_bench = get_benchmark(s, "")
            bj_bench = get_benchmark(s, "北京")
            sector_stats[s] = {
                "system_gm_sum": 0.0,
                "count": 0,
                "national_gm": nat_bench["gross_margin"],
                "beijing_gm": bj_bench["gross_margin"]
            }

        for p in all_projects:
            s = p.contract_field
            if not s or s not in sector_stats:
                continue

            p_eval = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == p.id)).first()
            contract = float(p.contract_amount or 0) * 10000
            if contract <= 0:
                continue

            total_cost = 0.0
            logs = session.exec(select(WorkLog).where(WorkLog.project_id == p.id)).all()
            for log in logs:
                role = "Engineer"
                if log.user_name and ("经理" in log.user_name):
                    role = "Project Manager"
                elif log.user_name and ("总工" in log.user_name):
                    role = "Chief Engineer"
                coeff = DEFAULT_COEFFICIENTS.get(role, 1.0)
                total_cost += float(getattr(log, "hours", 8.0) or 0) * BASE_RATE * coeff

            if p_eval and p_eval.cost_analysis_json:
                try:
                    c_data = json.loads(p_eval.cost_analysis_json)
                    if "other_costs" in c_data:
                        total_cost += sum(float(item.get("amount", 0) or 0) for item in c_data["other_costs"])
                except Exception:
                    pass

            profit = contract - total_cost
            gm = (profit / contract) * 100
            if -100 <= gm <= 100:
                sector_stats[s]["system_gm_sum"] += gm
                sector_stats[s]["count"] += 1

        bar_categories = []
        series_system = []
        series_national = []
        series_beijing = []

        for s in sectors:
            stat = sector_stats[s]
            avg_sys = stat["system_gm_sum"] / stat["count"] if stat["count"] > 0 else 0
            bar_categories.append(s)
            series_system.append(round(avg_sys, 2))
            series_national.append(stat["national_gm"])
            series_beijing.append(stat["beijing_gm"])

        return {
            "quadrant": quadrant_data,
            "bar": {
                "categories": bar_categories,
                "system": series_system,
                "national": series_national,
                "beijing": series_beijing
            }
        }
    except Exception as e:
        print(f"Evaluation dashboard stats error: {e}", flush=True)
        return {
            "quadrant": [],
            "bar": {
                "categories": [],
                "system": [],
                "national": [],
                "beijing": []
            }
        }

@router.get("/{project_id}", response_model=PostEvaluationRead)
def get_evaluation(project_id: int, session: Session = Depends(get_session)):
    evaluation = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project_id)).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return evaluation

@router.delete("/{project_id}")
def delete_evaluation(project_id: int, session: Session = Depends(get_session)):
    evaluation = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project_id)).first()
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    
    session.delete(evaluation)
    session.commit()
    return {"status": "success", "message": "Evaluation deleted"}

@router.get("/{project_id}/export-word")
def export_evaluation_word(project_id: int, session: Session = Depends(get_session)):
    evaluation = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project_id)).first()
    project = session.get(Project, project_id)
    if not evaluation or not project:
        raise HTTPException(status_code=404, detail="Evaluation or Project not found")
    
    doc = Document()
    doc.add_heading(f"{project.name} - 项目后评价报告", 0)
    
    # Add Scores
    doc.add_heading("核心指标得分", level=1)
    doc.add_paragraph(f"经济效益得分: {evaluation.economic_score:.1f}")
    doc.add_paragraph(f"执行合规得分: {evaluation.execution_score:.1f}")
    
    # Add Report Content
    content = evaluation.project_experience or ""
    
    # Simple markdown parser loop
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        
        if line.startswith('# '):
            doc.add_heading(line[2:], level=1)
        elif line.startswith('## '):
            doc.add_heading(line[3:], level=2)
        elif line.startswith('### '):
            doc.add_heading(line[4:], level=3)
        else:
            doc.add_paragraph(line)

    file_stream = BytesIO()
    doc.save(file_stream)
    file_stream.seek(0)
    
    filename = f"{project.name}_PostEvaluation.docx"
    encoded_filename = quote(filename)
    
    return StreamingResponse(
        file_stream, 
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=utf-8''{encoded_filename}"}
    )
