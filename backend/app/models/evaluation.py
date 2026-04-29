from typing import Optional, List, Dict
from sqlmodel import Field, SQLModel, Relationship
from datetime import datetime
import json

class PostEvaluationBase(SQLModel):
    project_id: int = Field(foreign_key="project.id", unique=True)
    
    # Quantitative Scores
    economic_score: float = Field(default=0.0) # Calculated based on cost vs budget
    execution_score: float = Field(default=0.0) # Compliance with document list
    
    # Analysis Data (Stored as JSON strings)
    cost_analysis_json: str = "{}" # Details of cost calculation
    compliance_analysis_json: str = "{}" # Details of missing/present docs
    risk_analysis_json: str = "{}" # Details of risk impact
    
    # Textual Report
    overview: str # Summary
    economic_analysis: str
    execution_analysis: str
    goodwill_analysis: str
    project_experience: str
    
    created_at: datetime = Field(default_factory=datetime.now)

class PostEvaluation(PostEvaluationBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    
    # Relationship
    # project: "Project" - defined in Project model with back_populates

class PostEvaluationRead(PostEvaluationBase):
    id: int

class PostEvaluationCreate(PostEvaluationBase):
    pass

# --- Step Data Models (Not stored in DB directly, used for API transfer) ---

class ContractItem(SQLModel):
    id: str # UUID
    key_term: str # e.g. "Payment Schedule"
    contract_requirement: str # "Pay 30% upon signing"
    execution_evidence: str # "Paid on 2024-01-01"
    source: str # "System Extracted" or "User Manual"

class CostItem(SQLModel):
    user_name: str
    role: str
    hours: float
    coefficient: float
    cost: float

class OtherCostItem(SQLModel):
    id: str
    description: str
    amount: float

class EconomicAnalysisData(SQLModel):
    contract_items: List[ContractItem]
    cost_items: List[CostItem]
    other_costs: List[OtherCostItem] = [] # New field for market dev & other costs
    total_cost: float
    contract_amount: float
    profit: float
    
    # Advanced Indicators
    cost_profit_ratio: float = 0.0 # 成本利润率
    gross_margin: float = 0.0 # 毛利率
    
    # Benchmarks
    industry_avg_cost_profit_ratio: float = 0.0
    industry_avg_gross_margin: float = 0.0
    system_avg_cost_profit_ratio: float = 0.0
    system_avg_gross_margin: float = 0.0

class ComplianceItem(SQLModel):
    id: str
    document_name: str
    is_required: bool
    status: str # "Found", "Missing"
    file_path: Optional[str] = None

class ComplianceCheckData(SQLModel):
    items: List[ComplianceItem]
    score: float

class RiskAnalysisItem(SQLModel):
    id: int
    risk_type: str
    description: str
    impact_analysis: str # "Caused 3 days delay"
    goodwill_impact: str # "High negative impact"

class RiskAnalysisData(SQLModel):
    risks: List[RiskAnalysisItem]
    goodwill_summary: str

class ComprehensiveReportInput(SQLModel):
    project_id: int
    economic_data: EconomicAnalysisData
    compliance_data: ComplianceCheckData
    risk_data: RiskAnalysisData
    config: Dict[str, float]
