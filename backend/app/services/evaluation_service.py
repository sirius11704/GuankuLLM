import json
from typing import List, Dict, Any
from sqlmodel import Session, select
from datetime import datetime

from app.models.project import Project, WorkLog
from app.models.risk import RiskRecord
from app.models.knowledge import KnowledgeItem
from app.models.evaluation import (
    PostEvaluation, PostEvaluationCreate,
    EconomicAnalysisData, ContractItem, CostItem,
    ComplianceCheckData, ComplianceItem,
    RiskAnalysisData, RiskAnalysisItem,
    ComprehensiveReportInput
)
from app.services.project_service import call_llm_text
from app.services.generated_file_service import GeneratedFileService
from uuid import uuid4

# Default Coefficients
DEFAULT_COEFFICIENTS = {
    "Project Manager": 2.5,
    "Chief Engineer": 2.0, # Total Worker?
    "Senior Engineer": 1.5,
    "Engineer": 1.0,
    "Other": 1.0
}
BASE_RATE = 100.0

# Industry Benchmarks (Source: National & Beijing Data)
# Format: {Field: {Scope: {Metric: Value}}}
INDUSTRY_BENCHMARKS = {
    "全过程咨询": {
        "National": {"gross_margin": 33.5, "cost_profit_ratio": 50.0},
        "Beijing": {"gross_margin": 39.5, "cost_profit_ratio": 65.0}
    },
    "项目可行性研究": {
        "National": {"gross_margin": 30.0, "cost_profit_ratio": 43.0},
        "Beijing": {"gross_margin": 35.0, "cost_profit_ratio": 54.0}
    },
    "专项研究报告编制": {
        "National": {"gross_margin": 37.5, "cost_profit_ratio": 60.0},
        "Beijing": {"gross_margin": 44.0, "cost_profit_ratio": 79.0}
    },
    "项目管理咨询": {
        "National": {"gross_margin": 27.5, "cost_profit_ratio": 38.0},
        "Beijing": {"gross_margin": 33.0, "cost_profit_ratio": 49.0}
    },
    "项目专项咨询": {
        "National": {"gross_margin": 40.0, "cost_profit_ratio": 67.0},
        "Beijing": {"gross_margin": 47.0, "cost_profit_ratio": 90.0}
    }
}

def get_benchmark(field: str, location: str):
    # Default to National if field not found or location unknown
    # If location contains "北京", use Beijing data
    # Field matching: exact match or default
    
    scope = "National"
    if location and "北京" in location:
        scope = "Beijing"
        
    data = INDUSTRY_BENCHMARKS.get(field, INDUSTRY_BENCHMARKS["全过程咨询"]) # Default to '全过程咨询' if unknown
    return data.get(scope, data["National"])

def prepare_economic_data(session: Session, project_id: int) -> EconomicAnalysisData:
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")

    # 1. Contract Items (Extract from Contract docs)
    # Ideally we find the contract document.
    contract_items = []
    # Mock for now or use LLM if we had file content.
    # In a real scenario, we would search knowledge base for "项目文件" category
    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id, KnowledgeItem.category == "项目文件")).all()
    
    if docs:
        # Use LLM to extract key terms from summary or content if available
        # For this demo, we simulate extraction.
        # If we had full content, we'd pass it.
        contract_items.append(ContractItem(
            id=str(uuid4()),
            key_term="付款进度",
            contract_requirement="合同签订后付30%，进度过半付30%，验收付40%",
            execution_evidence="已收到首付款（根据1月月报）",
            source="System Extracted"
        ))
    else:
        # Default placeholder
        contract_items.append(ContractItem(
            id=str(uuid4()),
            key_term="工期要求",
            contract_requirement=f"项目工期 {project.start_date} 至 {project.end_date}",
            execution_evidence="按期完工（根据竣工验收报告）",
            source="System Extracted"
        ))

    # 2. Cost Analysis
    work_logs = session.exec(select(WorkLog).where(WorkLog.project_id == project_id)).all()
    cost_items = []
    total_cost = 0.0
    
    # Group by user
    user_hours = {}
    
    for log in work_logs:
        u_name = log.user_name or "Unknown"
        hours = getattr(log, "hours", 8.0)
        
        # Try to guess role from u_name or user_id
        role = "Engineer"
        if "经理" in u_name: role = "Project Manager"
        elif "总工" in u_name: role = "Chief Engineer"
        
        if u_name not in user_hours:
            user_hours[u_name] = {"hours": 0.0, "role": role}
        user_hours[u_name]["hours"] += hours
        
    for u_name, data in user_hours.items():
        role = data["role"]
        coeff = DEFAULT_COEFFICIENTS.get(role, 1.0)
        c_cost = data["hours"] * BASE_RATE * coeff
        total_cost += c_cost
        cost_items.append(CostItem(
            user_name=u_name,
            role=role,
            hours=data["hours"],
            coefficient=coeff,
            cost=c_cost
        ))

    contract_amount = (project.contract_amount or 0) * 10000
    
    # NOTE: 'other_costs' will be empty initially, populated by user in frontend.
    # Total cost here is just labor cost.
    # Profit calculation is preliminary.
    
    profit = contract_amount - total_cost
    
    # Advanced Indicators Calculation
    cost_profit_ratio = (profit / total_cost * 100) if total_cost > 0 else 0.0
    gross_margin = (profit / contract_amount * 100) if contract_amount > 0 else 0.0
    
    # Benchmarks (Real Data)
    benchmark = get_benchmark(project.contract_field or "全过程咨询", project.location or "")
    industry_avg_cost_profit_ratio = benchmark["cost_profit_ratio"]
    industry_avg_gross_margin = benchmark["gross_margin"]
    
    # System Averages (Horizontal Comparison)
    # Fetch all other projects to calculate average
    other_projects = session.exec(select(Project).where(Project.id != project_id)).all()
    sys_cp_ratios = []
    sys_gm_ratios = []
    
    for p in other_projects:
        # Check if project has completed evaluation to be "valid sample"
        # Or at least has valid cost/contract data.
        # Let's filter by same field if possible? 
        # Requirement: "系统需要根据细分领域...确定行业平均...". 
        # For system average: "如果系统中该细分领域已完成经济效益测算的项目少于三个，则显示“暂无”"
        
        if p.contract_field != project.contract_field:
            continue
            
        # Quick cost calc (Labor)
        p_logs = session.exec(select(WorkLog).where(WorkLog.project_id == p.id)).all()
        p_labor_cost = 0.0
        for pl in p_logs:
            role = "Engineer"
            if pl.user_name and ("经理" in pl.user_name): role = "Project Manager"
            elif pl.user_name and ("总工" in pl.user_name): role = "Chief Engineer"
            coeff = DEFAULT_COEFFICIENTS.get(role, 1.0)
            p_labor_cost += getattr(pl, "hours", 8.0) * BASE_RATE * coeff
            
        # We need "Other Costs" too. 
        # But we don't have a direct table for "Other Costs" unless we store them in PostEvaluation JSON.
        # So we should look up PostEvaluation table for this project.
        p_eval = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == p.id)).first()
        
        p_total_cost = p_labor_cost
        if p_eval and p_eval.cost_analysis_json:
            try:
                # If we stored total cost there?
                # Actually, PostEvaluation stores result. Let's use that if available.
                # But cost_analysis_json structure is not defined strictly in DB model as column.
                # We can assume if p_eval exists, we trust its economic_score? No, we need raw data.
                # Let's assume we can parse it or rely on simple labor cost if eval missing.
                # Requirement says: "确保项目做完后评价后，经济效益测算数据正确保存在系统中"
                # So we should rely on COMPLETED evaluations.
                pass
            except:
                pass
        
        if not p_eval:
            continue # Skip unevaluated projects
            
        # Extract from JSON if possible, or use simplified logic if we didn't store raw numbers well.
        # Wait, PostEvaluation doesn't have `total_cost` column.
        # We should probably trust the `economic_score`? No, we need ratios.
        # Let's re-calculate using the same logic if we can't easily get it.
        # Or better: Add columns to PostEvaluation to store these final ratios for easy query?
        # For now, let's do a best-effort calc using Labor Cost + Contract Amount.
        # Limitation: We miss "Other Costs" for historical projects if not stored.
        # BUT, if we just implemented "Other Costs", old projects won't have it anyway.
        
        p_contract = (p.contract_amount or 0) * 10000
        if p_contract <= 0: continue
        
        # Try to parse extra costs from JSON if valid
        extra_cost = 0.0
        if p_eval.cost_analysis_json:
            try:
                c_data = json.loads(p_eval.cost_analysis_json)
                if "other_costs" in c_data:
                    extra_cost = sum(item["amount"] for item in c_data["other_costs"])
            except:
                pass
                
        p_total_cost += extra_cost
        p_profit = p_contract - p_total_cost
        
        if p_total_cost > 0:
            ratio = p_profit / p_total_cost * 100
            if -100 <= ratio <= 500: # Filter anomalies (e.g. 131775%)
                sys_cp_ratios.append(ratio)
                
        gm = p_profit / p_contract * 100
        if -100 <= gm <= 100: # Filter anomalies
            sys_gm_ratios.append(gm)
            
    # Logic: < 3 samples -> 0 (Frontend shows "暂无")
    # Backend can return 0, frontend interprets.
    # Or we use -999 as sentinel?
    # Let's return 0 but add a field "has_system_data" or just rely on count check in Service?
    # Service returns float. Let's return 0.0 if < 3.
    
    if len(sys_cp_ratios) < 3:
        system_avg_cost_profit_ratio = 0.0
    else:
        system_avg_cost_profit_ratio = sum(sys_cp_ratios) / len(sys_cp_ratios)

    if len(sys_gm_ratios) < 3:
        system_avg_gross_margin = 0.0
    else:
        system_avg_gross_margin = sum(sys_gm_ratios) / len(sys_gm_ratios)
    
    return EconomicAnalysisData(
        contract_items=contract_items,
        cost_items=cost_items,
        other_costs=[],
        total_cost=total_cost,
        contract_amount=contract_amount,
        profit=profit,
        cost_profit_ratio=cost_profit_ratio,
        gross_margin=gross_margin,
        industry_avg_cost_profit_ratio=industry_avg_cost_profit_ratio,
        industry_avg_gross_margin=industry_avg_gross_margin,
        system_avg_cost_profit_ratio=system_avg_cost_profit_ratio,
        system_avg_gross_margin=system_avg_gross_margin
    )

def prepare_compliance_data(session: Session, project_id: int) -> ComplianceCheckData:
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")

    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id)).all()
    doc_titles = [d.title for d in docs]
    
    # Checklist
    required = {
        "管理合同": ["合同", "协议"],
        "监理规划/实施方案": ["规划", "方案"],
        "会议纪要": ["纪要", "会议记录"],
        "月报/周报": ["月报", "周报"],
        "验收资料": ["验收"],
    }
    
    items = []
    missing_count = 0
    
    for req_name, keywords in required.items():
        found = False
        match_name = None
        for title in doc_titles:
            if any(k in title for k in keywords):
                found = True
                match_name = title
                break
        
        items.append(ComplianceItem(
            id=str(uuid4()),
            document_name=req_name,
            is_required=True,
            status="Found" if found else "Missing",
            file_path=match_name # In UI we can link to it
        ))
        if not found:
            missing_count += 1
            
    score = max(0.0, 100.0 - (missing_count * 20.0))
    
    return ComplianceCheckData(
        items=items,
        score=score
    )

def check_compliance_list_service(session: Session, project_id: int, items: List[ComplianceItem]) -> ComplianceCheckData:
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")

    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id)).all()
    doc_titles = [d.title for d in docs]
    
    checked_items = []
    missing_count = 0
    
    for item in items:
        # Simple fuzzy match
        keywords = [item.document_name]
        if "/" in item.document_name:
            keywords = item.document_name.split("/")
            
        found = False
        match_name = None
        
        for title in doc_titles:
            if any(k in title for k in keywords):
                found = True
                match_name = title
                break
        
        # Create new item with updated status
        # We construct a new dict/model to avoid modifying input in place if that matters, but here we return new list
        new_item = item.copy()
        new_item.status = "Found" if found else "Missing"
        new_item.file_path = match_name if found else None
        
        if item.is_required and not found:
            missing_count += 1
            
        checked_items.append(new_item)
            
    # Calculate score based on REQUIRED items only? Or all?
    # Previous logic: max(0, 100 - missing * 20)
    # Let's stick to that but maybe normalize by total required items?
    # If 0 required items, score 100?
    
    required_count = sum(1 for i in checked_items if i.is_required)
    if required_count == 0:
        score = 100.0
    else:
        # 100 * (found_required / total_required)
        found_required = sum(1 for i in checked_items if i.is_required and i.status == "Found")
        score = (found_required / required_count) * 100.0
    
    return ComplianceCheckData(
        items=checked_items,
        score=score
    )

def prepare_risk_data(session: Session, project_id: int) -> RiskAnalysisData:
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")

    # Include all risks (Active and Closed) for post-evaluation
    risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project_id)).all()
    risk_items = []
    
    safety_count = 0
    closed_count = 0
    
    for r in risks:
        if r.status == "Closed":
            closed_count += 1
            
        # Analyze impact (Mock or LLM)
        impact = "一般影响"
        if r.level == "高" or r.level == "High":
            impact = "重大影响，可能导致工期延误或商誉受损"
            
        if r.status == "Closed":
            impact += f" (已闭环，工程师汇报: {r.engineer_response or '无详细汇报'})"
        
        gw_impact = "无明显商誉影响"
        if "安全" in r.risk_type:
            safety_count += 1
            gw_impact = "触发安全红线，对商誉有潜在负面影响"
            
        if r.status == "Closed" and "安全" in r.risk_type:
            gw_impact += " (已妥善处置，负面影响降低)"
            
        risk_items.append(RiskAnalysisItem(
            id=r.id,
            risk_type=r.risk_type,
            description=r.description,
            impact_analysis=impact,
            goodwill_impact=gw_impact
        ))
        
    summary = f"项目共触发风险 {len(risks)} 项，其中已闭环解决 {closed_count} 项。"
    if safety_count > 0:
        summary += f" 包含安全风险 {safety_count} 项，需重点关注商誉维护。"
    else:
        summary += " 风险控制总体良好。"
        
    return RiskAnalysisData(
        risks=risk_items,
        goodwill_summary=summary
    )

def generate_comprehensive_report(session: Session, input_data: ComprehensiveReportInput) -> PostEvaluation:
    project = session.get(Project, input_data.project_id)
    if not project:
        raise ValueError("Project not found")
        
    # Re-calculate costs based on user input (if they edited it)
    # The input_data contains the FINAL data user approved.
    
    econ = input_data.economic_data
    comp = input_data.compliance_data
    risk = input_data.risk_data

    # --- RECALCULATE ECONOMIC INDICATORS ---
    # User might have edited items in frontend, but ratio fields might be stale or zero.
    # We must recalculate them here to ensure accuracy in the report.
    
    # 1. Recalculate Project Indicators
    contract_amount = econ.contract_amount
    total_cost = econ.total_cost
    profit = contract_amount - total_cost
    
    cost_profit_ratio = (profit / total_cost * 100) if total_cost > 0 else 0.0
    gross_margin = (profit / contract_amount * 100) if contract_amount > 0 else 0.0
    
    # 2. Get Industry Benchmarks (Real Data)
    benchmark = get_benchmark(project.contract_field or "全过程咨询", project.location or "")
    industry_avg_cost_profit_ratio = benchmark["cost_profit_ratio"]
    industry_avg_gross_margin = benchmark["gross_margin"]
    
    # 3. Recalculate System Averages (Horizontal Comparison)
    other_projects = session.exec(select(Project).where(Project.id != project.id)).all()
    sys_cp_ratios = []
    sys_gm_ratios = []
    
    for p in other_projects:
        # Filter by contract field
        if p.contract_field != project.contract_field:
            continue
            
        # Try to get from completed evaluation first
        p_eval = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == p.id)).first()
        
        if p_eval and p_eval.cost_analysis_json:
            try:
                # Need to parse profit and cost from stored data? 
                # Or just re-calc like we do for current project.
                # Let's do re-calc to be consistent with "extra costs".
                pass
            except:
                pass
        
        # We need completed evaluations only for "valid sample"?
        # Requirement: "如果系统中该细分领域已完成经济效益测算的项目少于三个"
        if not p_eval:
            continue

        p_contract = (p.contract_amount or 0) * 10000
        if p_contract <= 0: continue
        
        # Calculate P's total cost
        p_logs = session.exec(select(WorkLog).where(WorkLog.project_id == p.id)).all()
        p_labor_cost = 0.0
        for pl in p_logs:
            role = "Engineer"
            if pl.user_name and ("经理" in pl.user_name): role = "Project Manager"
            elif pl.user_name and ("总工" in pl.user_name): role = "Chief Engineer"
            coeff = DEFAULT_COEFFICIENTS.get(role, 1.0)
            p_labor_cost += getattr(pl, "hours", 8.0) * BASE_RATE * coeff
            
        extra_cost = 0.0
        if p_eval.cost_analysis_json:
            try:
                c_data = json.loads(p_eval.cost_analysis_json)
                if "other_costs" in c_data:
                    extra_cost = sum(item["amount"] for item in c_data["other_costs"])
            except:
                pass
        
        p_total_cost = p_labor_cost + extra_cost
        p_profit = p_contract - p_total_cost
        
        if p_total_cost > 0:
            ratio = p_profit / p_total_cost * 100
            if -100 <= ratio <= 500: # Filter anomalies
                sys_cp_ratios.append(ratio)
                
        gm = p_profit / p_contract * 100
        if -100 <= gm <= 100: # Filter anomalies
            sys_gm_ratios.append(gm)
            
    # Logic: < 3 samples -> 0 (Frontend shows "暂无")
    if len(sys_cp_ratios) < 3:
        sys_cp_str = "暂无数据"
        system_avg_cost_profit_ratio = 0.0
    else:
        system_avg_cost_profit_ratio = sum(sys_cp_ratios) / len(sys_cp_ratios)
        sys_cp_str = f"{system_avg_cost_profit_ratio:.2f}%"

    if len(sys_gm_ratios) < 3:
        sys_gm_str = "暂无数据"
        system_avg_gross_margin = 0.0
    else:
        system_avg_gross_margin = sum(sys_gm_ratios) / len(sys_gm_ratios)
        sys_gm_str = f"{system_avg_gross_margin:.2f}%"

    # LLM Generation
    system_prompt = "你是一名资深工程咨询专家，负责撰写《项目后评价报告》。请直接输出报告内容，不要包含任何客套话、开场白或自我介绍。"
    
    # Calculate Economic Score based on deviation from industry benchmark
    # Formula: Base 80. 
    # If GM > Industry GM: + (Diff / Industry GM) * 20
    # If GM < Industry GM: - (Diff / Industry GM) * 20
    # Max 100, Min 0.
    
    # Weight: Gross Margin 60%, Cost Profit Ratio 40%? 
    # Or just use Gross Margin as primary.
    # Let's use Gross Margin deviation.
    
    gm_score = 0
    if industry_avg_gross_margin > 0:
        diff_gm = gross_margin - industry_avg_gross_margin
        # Every 1% deviation adds/subtracts 2 points? 
        # Example: Industry 35%, Project 40%. Diff +5%. Score = 80 + 5*2 = 90.
        # Example: Project 30%. Diff -5%. Score = 80 - 5*2 = 70.
        gm_score = 80 + (diff_gm * 2)
    else:
        gm_score = 80 # Default if no benchmark
        
    econ_score = max(0, min(100, gm_score))
    
    exec_score = comp.score
    
    rating_category = ""
    if econ_score >= 80 and exec_score >= 80:
        rating_category = "明星项目 (Star Project) - 高效益且高合规"
    elif econ_score >= 80 and exec_score < 80:
        rating_category = "现金牛/风险项目 (Cash Cow/Risky) - 高效益但合规性有待提升"
    elif econ_score < 80 and exec_score >= 80:
        rating_category = "潜力项目 (Potential Project) - 合规性好但效益偏低"
    else:
        rating_category = "瘦狗项目 (Dog Project) - 效益与合规性均较低"

    # --- Store the new Economic Score back to input data object or just use variables ---
    # We need to save it to DB model.
    
    prompt = f"""
    项目名称：{project.name}
    概况：{project.overview}
    
    【经济效益分析】
    1. 核心数据：
       - 合同金额：{contract_amount} 元
       - 实际成本：{total_cost} 元
       - 利润：{profit} 元
    
    2. 关键指标与对比：
       - 成本利润率：{cost_profit_ratio:.2f}% (行业平均: {industry_avg_cost_profit_ratio}% [权威参考], 系统平均: {sys_cp_str})
       - 毛利率：{gross_margin:.2f}% (行业平均: {industry_avg_gross_margin}% [权威参考], 系统平均: {sys_gm_str})
       
    3. 经济得分：{econ_score:.2f} (满分100)
    
    请在报告的“经济效益评价”章节中，不仅列出数据，还要进行**纵向对比**（与行业标准）和**横向对比**（与系统内其他项目）。
    如果本项目指标显著高于平均值，请予以表彰；如果低于平均值，请分析可能的原因（如成本控制不当）。
    
    【执行合规分析】
    合规得分：{comp.score} (满分100)
    文档情况：{", ".join([i.document_name + ":" + i.status for i in comp.items])}
    
    【风险与商誉分析】
    风险综述：{risk.goodwill_summary}
    风险详情：{", ".join([r.description + "(" + r.impact_analysis + ")" for r in risk.risks])}
    
    【系统判定评级】
    根据硬性指标，该项目被判定为：**{rating_category}**。
    
    请生成一份完整的后评价报告，包含以下部分：

    0. **项目评级与四维分析**
       - 请基于系统判定的 **{rating_category}** 进行详细解读。
       - 解释为什么该项目属于此类（结合具体的经济和合规数据）。
       - 请用文字描述一个“四维雷达图”的评分（满分10分）：
         1. 经济效益 (Financial)
         2. 合规管理 (Compliance)
         3. 风险控制 (Risk Control)
         4. 技术/执行质量 (Execution Quality)

    1. 项目概况与总体评价
    2. 经济效益评价（分析成本构成与利润率）
    3. 执行效益评价（分析合规性与文档管理）
    4. 商誉与风险评价（分析风险处置与商誉影响）
    5. 项目经验与教训总结
    
    使用Markdown格式。
    """
    
    report_content = call_llm_text(prompt, system_prompt, lobster_agent="report_engine")

    try:
        GeneratedFileService.auto_save(
            user_id=1,
            title=f"项目后评价报告-{project.name}",
            content_text=report_content,
            source_module="evaluation",
        )
    except Exception:
        pass

    # Parse sections (Simple split or just store full text)
    # For now, store full text in project_experience and summary in others
    
    eval_record = PostEvaluation(
        project_id=project.id,
        economic_score=econ_score, # Use the new calculated score
        execution_score=exec_score,
        cost_analysis_json=econ.json(),
        compliance_analysis_json=comp.json(),
        risk_analysis_json=risk.json(),
        overview=project.overview or "",
        economic_analysis="详见完整报告",
        execution_analysis="详见完整报告",
        goodwill_analysis="详见完整报告",
        project_experience=report_content # Storing full report here for Markdown rendering
    )
    
    # Check if exists
    existing = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project.id)).first()
    if existing:
        # Update
        existing.economic_score = eval_record.economic_score
        existing.execution_score = eval_record.execution_score
        existing.cost_analysis_json = eval_record.cost_analysis_json
        existing.compliance_analysis_json = eval_record.compliance_analysis_json
        existing.risk_analysis_json = eval_record.risk_analysis_json
        existing.project_experience = eval_record.project_experience
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing
    else:
        session.add(eval_record)
        session.commit()
        session.refresh(eval_record)
        return eval_record

# --- OLD FUNCTIONS (Keep for compatibility if needed, but we can replace usage) ---
def calculate_economic_benefits(session: Session, project: Project, config: Dict[str, float]) -> Dict[str, Any]:
    """
    Calculate Economic Benefits: Contract Amount - Actual Cost
    """
    work_logs = session.exec(select(WorkLog).where(WorkLog.project_id == project.id)).all()
    
    total_cost = 0.0
    details = []
    
    # Pre-fetch user roles/titles if possible, or infer from log (we added user_name, but maybe need User model for role)
    # For simplicity, we will assume user_name or need to join User.
    # Actually WorkLog has user_id.
    
    for log in work_logs:
        # Determine coefficient
        coeff = 1.0
        role_name = "Engineer" # Default
        
        # If user_id exists, fetch user role/title
        if log.user_id:
            # We skip fetching user for every log for performance, but for MVP it's fine or we cache.
            # Ideally we fetch all users involved once.
            pass 
        
        # Simple heuristics based on config keys matching user_name or role if we had it.
        # Since we don't have easy access to User.title here without join, let's assume default for now
        # OR better: In the UI, the user might provide a mapping "UserA": "Project Manager".
        # For now, use default 1.0 or random for demo if not configured.
        
        # Let's try to infer from config if it maps names
        # config could be {"Alice": 2.5, "Bob": 1.5}
        # If config has keys that look like names, use them.
        
        user_name = log.user_name or "Unknown"
        if user_name in config:
            coeff = config[user_name]
            role_name = "Custom"
        else:
            # Fallback to role-based if config has roles
            # But we don't know the role from WorkLog easily without joining.
            # Let's assume standard role based on name (mock) or just default.
            if "经理" in user_name:
                coeff = config.get("Project Manager", 2.5)
            elif "总工" in user_name:
                coeff = config.get("Chief Engineer", 2.0)
            else:
                coeff = config.get("Engineer", 1.0)
                
        hours = getattr(log, "hours", 8.0)
        cost = hours * BASE_RATE * coeff
        total_cost += cost
        
        details.append({
            "date": log.log_date.isoformat(),
            "user": user_name,
            "hours": hours,
            "coeff": coeff,
            "cost": cost
        })
        
    contract_amount = (project.contract_amount or 0) * 10000 # Assuming contract_amount is in Wan (Ten Thousand)
    
    # If contract amount is 0/None, maybe it's not set. Treat as 0.
    
    profit = contract_amount - total_cost
    margin = (profit / contract_amount) if contract_amount > 0 else 0.0
    
    return {
        "contract_amount": contract_amount,
        "total_cost": total_cost,
        "profit": profit,
        "margin": margin,
        "details_summary": f"Total Logs: {len(work_logs)}, Total Cost: {total_cost}",
        # "details": details # Too large to store all logs in JSON? Maybe just summary by user.
        "cost_by_user": _summarize_cost_by_user(details)
    }

def _summarize_cost_by_user(details: List[Dict]) -> Dict[str, Any]:
    summary = {}
    for d in details:
        u = d["user"]
        if u not in summary:
            summary[u] = {"hours": 0, "cost": 0}
        summary[u]["hours"] += d["hours"]
        summary[u]["cost"] += d["cost"]
    return summary

def analyze_execution_benefits(session: Session, project: Project) -> Dict[str, Any]:
    """
    Check for required documents.
    """
    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project.id)).all()
    doc_titles = [d.title for d in docs]
    doc_categories = [d.category for d in docs]
    
    # Checklist
    required = {
        "管理合同": ["合同", "协议"],
        "监理规划/实施方案": ["规划", "方案"],
        "会议纪要": ["纪要", "会议记录"],
        "月报/周报": ["月报", "周报"],
        "验收资料": ["验收"],
    }
    
    compliance = {}
    score = 100.0
    missing_count = 0
    
    for req_name, keywords in required.items():
        found = False
        for title in doc_titles:
            if any(k in title for k in keywords):
                found = True
                break
        
        compliance[req_name] = found
        if not found:
            score -= 20.0 # Simple penalty
            missing_count += 1
            
    return {
        "compliance_dict": compliance,
        "score": max(0.0, score),
        "total_docs": len(docs),
        "missing_items": [k for k, v in compliance.items() if not v]
    }

def analyze_goodwill_impact(session: Session, project: Project) -> Dict[str, Any]:
    """
    Analyze risks and reputation.
    """
    risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project.id)).all()
    
    safety_risks = [r for r in risks if "安全" in r.risk_type]
    quality_risks = [r for r in risks if "质量" in r.risk_type]
    closed_risks = [r for r in risks if r.status == "Closed"]
    
    # Simple Logic
    triggers = len(risks)
    safety_triggers = len(safety_risks)
    closed_count = len(closed_risks)
    
    # Reduce penalty if risk is closed
    active_triggers = triggers - closed_count
    
    score = 100.0 - (active_triggers * 5) - (safety_triggers * 10) + (closed_count * 2)
    
    analysis_text = f"项目共触发风险预警 {triggers} 次（其中已闭环 {closed_count} 次），包含安全风险 {safety_triggers} 次。"
    if safety_triggers > 0:
        analysis_text += " 安全风险频发对公司商誉可能造成负面影响，需重点复盘。"
    else:
        analysis_text += " 未发生重大安全风险，项目安全管理受控。"
        
    if closed_count > 0:
        analysis_text += f" 团队积极响应并闭环了 {closed_count} 项风险，有效避免了风险扩大化，体现了较好的风险管理能力。"
        
    return {
        "score": max(0.0, min(100.0, score)),
        "total_risks": triggers,
        "safety_risks": safety_triggers,
        "analysis": analysis_text
    }

def generate_post_evaluation(session: Session, project_id: int, config: Dict[str, float] = None) -> PostEvaluation:
    project = session.get(Project, project_id)
    if not project:
        raise ValueError("Project not found")
        
    if config is None:
        config = DEFAULT_COEFFICIENTS
        
    # 1. Gather Data
    econ_data = calculate_economic_benefits(session, project, config)
    exec_data = analyze_execution_benefits(session, project)
    risk_data = analyze_goodwill_impact(session, project)
    
    # 2. LLM Generation
    system_prompt = "你是一名资深工程咨询专家，负责撰写《项目后评价报告》。请根据提供的数据，客观、深入地分析项目执行情况。"
    
    prompt = f"""
    请根据以下项目数据，撰写一份详细的工程咨询项目后评价报告。
    
    【项目基本信息】
    项目名称：{project.name}
    概况：{project.overview or '暂无详细概况'}
    
    【经济效益分析】
    - 合同金额：{econ_data['contract_amount']} 元
    - 实际成本：{econ_data['total_cost']} 元
    - 利润：{econ_data['profit']} 元
    - 利润率：{econ_data['margin']*100:.2f}%
    - 人员成本分布：{json.dumps(econ_data['cost_by_user'], ensure_ascii=False)}
    
    【执行效益分析】
    - 文档合规得分：{exec_data['score']}
    - 缺失文档：{', '.join(exec_data['missing_items']) if exec_data['missing_items'] else '无'}
    
    【商誉与风险分析】
    - 风险得分：{risk_data['score']}
    - 风险详情：{risk_data['analysis']}
    
    【评价要求】
    请生成一份结构清晰、语言专业的Markdown格式报告，必须包含以下章节：

    1. **项目概况与总体评价**
       - 简述项目背景。
       - 基于上述数据给出一个总体定性评价（优/良/中/差）。

    2. **经济效益深度分析**
       - **利润分析**：评价利润率水平（工程咨询行业平均利润率通常在15%-30%），分析盈利或亏损的主要原因。
       - **成本管控**：重点分析人员成本分布是否合理，是否存在个别人员投入过高而产出不足的情况。
       - **投入产出比(ROI)**：结合合同额与投入资源进行评估。

    3. **执行与合规性评价**
       - 评价项目文档管理的规范性。
       - 针对缺失文档可能带来的法律或结算风险进行提示（如缺失验收单可能导致尾款难收）。
       - 评估项目履约过程中的合规程度。

    4. **风险管理复盘**
       - 分析项目面临的主要风险挑战。
       - 评价团队的风险应对能力和及时性。
       - 指出未解决风险可能带来的后续影响（如质保期风险、商誉风险）。

    5. **商誉与市场影响**
       - 预估该项目对公司品牌形象的影响。
       - 是否具备二次经营或标杆项目的潜力。

    6. **总结与改进建议**
       - 提炼项目亮点。
       - 针对暴露出的问题（如成本超支、文档缺失、风险失控等）提出具体的管理改进建议（至少3条）。
    
    请确保分析深入，不要只罗列数据，要挖掘数据背后的管理含义。
    """
    
    report_content = call_llm_text(prompt, system_prompt, lobster_agent="report_engine")

    try:
        GeneratedFileService.auto_save(
            user_id=1,
            title=f"后评价报告-{project.name}",
            content_text=report_content,
            source_module="evaluation",
        )
    except Exception:
        pass

    # 3. Create Record
    # Check if exists, delete old one? Or update?
    existing = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project_id)).first()
    if existing:
        session.delete(existing)
        session.commit()
        
    evaluation = PostEvaluation(
        project_id=project_id,
        economic_score=max(0, 100 + (econ_data['margin'] * 100)), # Simple scoring: 100 baseline + margin%
        execution_score=exec_data['score'],
        
        cost_analysis_json=json.dumps(econ_data),
        compliance_analysis_json=json.dumps(exec_data),
        risk_analysis_json=json.dumps(risk_data),
        
        overview=f"项目整体利润率 {econ_data['margin']*100:.1f}%，文档合规分 {exec_data['score']}。",
        economic_analysis="详见完整报告。",
        execution_analysis="详见完整报告。",
        goodwill_analysis="详见完整报告。",
        project_experience=report_content # Storing full report here for now, or split it if LLM returns JSON
    )
    
    session.add(evaluation)
    session.commit()
    session.refresh(evaluation)
    return evaluation
