from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from app.database import get_session
from app.models.supplier import Supplier, SupplierCreate, SupplierRead, SupplierUpdate, SupplierCategory
from app.services.supplier_service import enrich_supplier_info
from app.api import deps
from app.models.user import User

router = APIRouter()

@router.post("/", response_model=SupplierRead)
def create_supplier(supplier: SupplierCreate, session: Session = Depends(get_session)):
    db_supplier = Supplier.from_orm(supplier)
    session.add(db_supplier)
    session.commit()
    session.refresh(db_supplier)
    return db_supplier

@router.get("/", response_model=List[SupplierRead])
def read_suppliers(
    category: Optional[SupplierCategory] = None,
    name: Optional[str] = None,
    offset: int = 0,
    limit: int = 100,
    session: Session = Depends(get_session)
):
    query = select(Supplier)
    if category:
        query = query.where(Supplier.category == category)
    if name:
        query = query.where(Supplier.name.contains(name))
        
    suppliers = session.exec(query.offset(offset).limit(limit)).all()
    return suppliers

@router.get("/{supplier_id}", response_model=SupplierRead)
def read_supplier(supplier_id: int, session: Session = Depends(get_session)):
    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return supplier

@router.patch("/{supplier_id}", response_model=SupplierRead)
def update_supplier(supplier_id: int, supplier_update: SupplierUpdate, session: Session = Depends(get_session)):
    db_supplier = session.get(Supplier, supplier_id)
    if not db_supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    
    supplier_data = supplier_update.dict(exclude_unset=True)
    for key, value in supplier_data.items():
        setattr(db_supplier, key, value)
        
    session.add(db_supplier)
    session.commit()
    session.refresh(db_supplier)
    return db_supplier

@router.delete("/{supplier_id}")
def delete_supplier(supplier_id: int, session: Session = Depends(get_session)):
    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    session.delete(supplier)
    session.commit()
    return {"ok": True}

@router.post("/enrich-info")
def api_enrich_supplier(
    company_name: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Auto-complete supplier info using AI.
    """
    info = enrich_supplier_info(
        company_name,
        current_user=current_user,
        session=session,
    )
    return info
