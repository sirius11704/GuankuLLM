from typing import Optional
from sqlmodel import Field, SQLModel
from enum import Enum

class SupplierCategory(str, Enum):
    CLIENT = "建设单位" # Customer
    CONSULTING = "咨询单位"
    DESIGN = "设计单位"
    SURVEY = "勘察单位"
    SUPERVISION = "监理单位"
    CONSTRUCTION = "施工单位"
    EQUIPMENT = "设备供应单位"
    OTHER = "其他"

class SupplierBase(SQLModel):
    name: str = Field(index=True, unique=True)
    category: SupplierCategory = Field(default=SupplierCategory.OTHER)
    
    # Basic Info
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    website: Optional[str] = None
    
    business_scope: Optional[str] = None # 经营范围
    main_products: Optional[str] = None # 主要产品/服务
    
    # Ratings (1-5 or 1-10)
    rating_price: float = Field(default=0.0, description="价格竞争力评分")
    rating_service: float = Field(default=0.0, description="服务质量评分")
    rating_communication: float = Field(default=0.0, description="沟通效率评分")
    rating_credit: float = Field(default=0.0, description="信用状况评分")
    
    # AI/Analysis fields
    tags: Optional[str] = None # Comma separated tags for retrieval
    ai_summary: Optional[str] = None # AI generated summary
    
class Supplier(SupplierBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

class SupplierCreate(SupplierBase):
    pass

class SupplierRead(SupplierBase):
    id: int

class SupplierUpdate(SQLModel):
    name: Optional[str] = None
    category: Optional[SupplierCategory] = None
    contact_person: Optional[str] = None
    contact_phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    website: Optional[str] = None
    business_scope: Optional[str] = None
    main_products: Optional[str] = None
    rating_price: Optional[float] = None
    rating_service: Optional[float] = None
    rating_communication: Optional[float] = None
    rating_credit: Optional[float] = None
    tags: Optional[str] = None
    ai_summary: Optional[str] = None
