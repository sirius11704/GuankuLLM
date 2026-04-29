from typing import Optional, List, Dict, Any
from datetime import datetime, date
from sqlmodel import Field, SQLModel, Relationship
import json

class ContractBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    name: str
    service_content: Optional[str] = None
    unit_name: str # Participating Unit Name
    amount: float = 0.0 # Contract Amount
    sign_date: Optional[date] = None
    management_type: str = "Direct Management" # Direct, Assist, Regulatory
    contact_person: Optional[str] = None
    contact_info: Optional[str] = None
    paid_amount: float = 0.0
    unpaid_amount: float = 0.0
    file_path: Optional[str] = None # Path to uploaded file
    
    # JSON field for payment nodes
    payment_nodes_json: str = "[]"

    @property
    def payment_nodes_data(self) -> List[Dict[str, Any]]:
        try:
            return json.loads(self.payment_nodes_json)
        except:
            return []

    @payment_nodes_data.setter
    def payment_nodes_data(self, value: List[Dict[str, Any]]):
        self.payment_nodes_json = json.dumps(value)

class Contract(ContractBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)
    
    # Relationships
    project: Optional["Project"] = Relationship(back_populates="contracts")

class ContractCreate(ContractBase):
    pass

class ContractRead(ContractBase):
    id: int
    created_at: datetime
    payment_nodes: List[Dict[str, Any]] = []
    
    class Config:
        orm_mode = True

    @classmethod
    def from_orm(cls, obj: Any) -> 'ContractRead':
        # Custom from_orm to handle payment_nodes conversion
        model = super().from_orm(obj)
        model.payment_nodes = obj.payment_nodes_data
        return model

class ContractUpdate(SQLModel):
    name: Optional[str] = None
    service_content: Optional[str] = None
    unit_name: Optional[str] = None
    amount: Optional[float] = None
    sign_date: Optional[date] = None
    management_type: Optional[str] = None
    contact_person: Optional[str] = None
    contact_info: Optional[str] = None
    paid_amount: Optional[float] = None
    unpaid_amount: Optional[float] = None
    file_path: Optional[str] = None
    payment_nodes_json: Optional[str] = None
    # Support direct list input from frontend, will be handled by logic or we add validator
    # Actually Pydantic v1 doesn't support setter in model easy way for this.
    # We will rely on manual handling in API endpoint if frontend sends list.
