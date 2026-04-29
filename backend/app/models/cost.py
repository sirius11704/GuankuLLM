from typing import List, Optional
from sqlmodel import SQLModel, Field

# --- Function 1: Category II Fees ---
class CategoryIIFee(SQLModel):
    name: str  # Fee Name (e.g., Design Fee)
    amount: float  # Calculated Amount
    formula: str  # Calculation Formula/Basis
    description: Optional[str] = None # Detailed description

class CategoryIIFeeResult(SQLModel):
    project_id: int
    total_investment: float
    fees: List[CategoryIIFee]

# --- Function 2: Investment Estimation ---
class InvestmentEstimationResult(SQLModel):
    project_id: int
    estimated_total_investment: float
    construction_area: Optional[float] = None # Estimated area
    unit_cost: Optional[float] = None # Estimated unit cost
    calculation_basis: str # Detailed explanation (Markdown)
    calculation_process: str # Detailed process (Markdown)

# --- Function 3: Cost Management Support ---
class CostAnalysisRequest(SQLModel):
    project_id: int
    analysis_type: str # "budget", "process", "settlement"
    # Files will be handled via UploadFile in API, not in this model directly

class CostAnalysisReport(SQLModel):
    project_id: int
    analysis_type: str
    report_content: str # Markdown report

class CostAnalysisRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    analysis_type: str  # "budget", "process", "settlement"
    report_content: str
    file_names: str # JSON list of file names used
    created_at: str # ISO format date
