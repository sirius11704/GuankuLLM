from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form
from sqlmodel import Session, select
from app.database import get_session
from app.models.contract import Contract, ContractRead, ContractUpdate, ContractBase
from app.models.project import Project, ParticipatingUnit, Task
from app.models.knowledge import KnowledgeItem
from app.services.project_service import call_llm_json
from app.services.document_parser import extract_text_from_file
from app.services.generated_file_service import GeneratedFileService
from app.api import deps
from app.models.user import User
import shutil
import os
import json
from datetime import datetime

router = APIRouter()

UPLOAD_DIR = "uploads/contracts"
os.makedirs(UPLOAD_DIR, exist_ok=True)

def sync_participating_unit(
    session: Session, 
    project_id: int, 
    unit_name: str, 
    service_content: Optional[str], 
    contact_person: Optional[str], 
    contact_info: Optional[str]
):
    if not unit_name or unit_name == "Unknown":
        return

    # Check if exists
    statement = select(ParticipatingUnit).where(
        ParticipatingUnit.project_id == project_id,
        ParticipatingUnit.name == unit_name
    )
    existing_unit = session.exec(statement).first()
    
    if not existing_unit:
        new_unit = ParticipatingUnit(
            project_id=project_id,
            name=unit_name,
            service_content=service_content,
            contact_person=contact_person,
            contact_info=contact_info
        )
        session.add(new_unit)

@router.post("/upload", response_model=ContractRead)
def upload_contract(
    project_id: int = Form(...),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Save file
    file_ext = os.path.splitext(file.filename)[1]
    file_name = f"contract_{project_id}_{int(datetime.now().timestamp())}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, file_name)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Extract text
    text_content = extract_text_from_file(file_path)
    
    analysis = {}
    if text_content and len(text_content.strip()) > 10:
        # Analyze with LLM
        system_prompt = "你是一名合同管理专家，负责从合同文本中提取关键信息。"
        # Safe format for prompt - use concatenation or replace curly braces in content
        safe_content = text_content[:15000].replace("{", "{{").replace("}", "}}")
        
        prompt = f"""
        请从以下合同文本中提取关键信息，并以JSON格式返回：
        
        文本内容：
        {safe_content}
        
        需要提取的字段：
        - name: 合同名称 (string)
        - service_content: 服务内容摘要 (string)
        - unit_name: 合作方/单位名称 (string)
        - amount: 合同总金额 (number/string, 纯数字，单位元)
        - sign_date: 签署日期 (string, YYYY-MM-DD)
        - management_type: 管理方式 (string, 上级监管/协助管理/直接管理)
        - contact_person: 联系人 (string)
        - contact_info: 联系方式 (string)
        - payment_nodes: 付款节点列表 (array)，包含 name(节点名称), ratio(比例%), amount(金额), condition(付款条件), date(预计日期 YYYY-MM-DD)
        
        返回JSON格式。如果某字段未找到，请返回空字符串或0，不要省略字段。
        """
        
        try:
            analysis = call_llm_json(
                prompt,
                system_prompt,
                current_user=current_user,
                session=session,
                usage_description="合同上传解析",
                lobster_agent="cost_analyst",
            ) or {}
            try:
                GeneratedFileService.auto_save(
                    user_id=current_user.id if current_user else 1,
                    title=f"合同解析-{file.filename}",
                    content_text=json.dumps(analysis, ensure_ascii=False),
                    source_module="contract",
                )
            except Exception:
                pass
        except Exception as e:
            print(f"LLM analysis failed: {e}")
            analysis = {}
    else:
        print(f"Skipping LLM analysis: text content too short or empty for file {file_name}")

    def parse_amount(val):
        if not val:
            return 0.0
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str):
            try:
                clean_val = val.replace(',', '').replace('¥', '').replace('$', '').strip()
                return float(clean_val)
            except ValueError:
                return 0.0
        return 0.0

    def parse_date(val):
        if not val or not isinstance(val, str):
            return None
        formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"]
        for fmt in formats:
            try:
                return datetime.strptime(val, fmt).date()
            except ValueError:
                continue
        return None

    # Create Contract Object
    # Use payment_nodes_data setter if available, or just ignore if it fails
    # But Contract init might not accept payment_nodes directly if it's not a field.
    # So we construct manually.
    
    contract = Contract(
        project_id=project_id,
        name=analysis.get("name", file.filename),
        service_content=analysis.get("service_content", ""),
        unit_name=analysis.get("unit_name", "Unknown"),
        amount=parse_amount(analysis.get("amount")),
        sign_date=parse_date(analysis.get("sign_date")),
        management_type=analysis.get("management_type", "Direct Management"),
        contact_person=analysis.get("contact_person", ""),
        contact_info=analysis.get("contact_info", ""),
        file_path=file_path
    )
    
    # Set payment nodes via property
    if "payment_nodes" in analysis:
         contract.payment_nodes_data = analysis.get("payment_nodes", [])
    
    session.add(contract)
    
    # Sync Participating Unit
    sync_participating_unit(
        session,
        contract.project_id,
        contract.unit_name,
        contract.service_content,
        contract.contact_person,
        contract.contact_info
    )
            
    session.commit()
    session.refresh(contract)
    
    # Manual conversion for response
    c_dict = contract.dict()
    c_dict['payment_nodes'] = contract.payment_nodes_data
    return ContractRead(**c_dict)

@router.get("/{project_id}", response_model=List[ContractRead])
def get_project_contracts(project_id: int, session: Session = Depends(get_session)):
    contracts = session.exec(select(Contract).where(Contract.project_id == project_id)).all()
    
    # Manual conversion to ensure payment_nodes property is accessed and serialized
    results = []
    for c in contracts:
        # Create dict from ORM object
        c_dict = c.dict()
        # Manually populate payment_nodes from the property
        c_dict['payment_nodes'] = c.payment_nodes_data
        # Create ContractRead object
        results.append(ContractRead(**c_dict))
        
    return results

class ContractCreate(ContractBase):
    payment_nodes: Optional[List[Dict[str, Any]]] = None

@router.post("/", response_model=ContractRead)
def create_contract(contract: ContractCreate, session: Session = Depends(get_session)):
    # Handle payment_nodes separately
    payment_nodes_input = contract.payment_nodes
    
    # Create DB object from base fields
    # Exclude payment_nodes from dict as it's not in DB model directly
    contract_data = contract.dict(exclude={"payment_nodes"})
    db_contract = Contract(**contract_data)
    
    if payment_nodes_input:
        db_contract.payment_nodes_data = payment_nodes_input
        
    session.add(db_contract)
    
    # Sync Participating Unit
    sync_participating_unit(
        session, 
        db_contract.project_id, 
        db_contract.unit_name, 
        db_contract.service_content, 
        db_contract.contact_person, 
        db_contract.contact_info
    )
                
    session.commit()
    session.refresh(db_contract)
    
    # Manual conversion for response
    c_dict = db_contract.dict()
    c_dict['payment_nodes'] = db_contract.payment_nodes_data
    return ContractRead(**c_dict)

@router.patch("/{contract_id}", response_model=ContractRead)
def update_contract(contract_id: int, contract_update: Dict[str, Any], session: Session = Depends(get_session)):
    # Using Dict instead of ContractUpdate model to allow payment_nodes list input flexibility
    contract = session.get(Contract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
        
    for key, value in contract_update.items():
        if key == 'payment_nodes':
            contract.payment_nodes_data = value
        elif key == 'sign_date' and value:
             # Handle date string to date object
             if isinstance(value, str):
                 try:
                     contract.sign_date = datetime.strptime(value, "%Y-%m-%d").date()
                 except:
                     pass
        elif hasattr(contract, key):
            setattr(contract, key, value)
            
    session.add(contract)
    
    # Sync Participating Unit on Update
    if contract.unit_name:
        sync_participating_unit(
            session, 
            contract.project_id, 
            contract.unit_name, 
            contract.service_content, 
            contract.contact_person, 
            contract.contact_info
        )
        
    session.commit()
    session.refresh(contract)
    
    # Manual conversion for response
    c_dict = contract.dict()
    c_dict['payment_nodes'] = contract.payment_nodes_data
    return ContractRead(**c_dict)

@router.delete("/{contract_id}")
def delete_contract(contract_id: int, session: Session = Depends(get_session)):
    contract = session.get(Contract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
    session.delete(contract)
    session.commit()
    return {"ok": True}

@router.post("/{contract_id}/upload-file")
def upload_contract_file(
    contract_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session)
):
    contract = session.get(Contract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
        
    file_ext = os.path.splitext(file.filename)[1]
    file_name = f"contract_{contract.project_id}_{contract_id}_{int(datetime.now().timestamp())}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, file_name)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    contract.file_path = file_path
    
    # Extract text and Sync to Knowledge Base
    text_content = extract_text_from_file(file_path)
    
    knowledge_item = KnowledgeItem(
        title=contract.name,
        category="Contract",
        content_summary=f"Contract with {contract.unit_name}",
        file_path=file_path,
        parsed_content=text_content,
        project_id=contract.project_id,
        tags="Contract"
    )
    session.add(knowledge_item)
    
    session.add(contract)
    session.commit()
    return {"file_path": file_path}

# Endpoint to sync payment nodes with schedule
@router.post("/{contract_id}/sync-schedule")
def sync_payment_schedule(contract_id: int, session: Session = Depends(get_session)):
    contract = session.get(Contract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")
        
    nodes = contract.payment_nodes
    updated = False
    
    # Fetch tasks
    tasks = session.exec(select(Task).where(Task.project_id == contract.project_id)).all()
    
    for node in nodes:
        condition = node.get("condition", "")
        if not condition:
            continue
            
        # Simple heuristic matching: if condition text matches task name
        for task in tasks:
            if task.name in condition or condition in task.name:
                # Found a match
                if task.end_time:
                    node["date"] = task.end_time.strftime("%Y-%m-%d")
                    node["note"] = f"Synced with task: {task.name}"
                    updated = True
                break
                
    if updated:
        contract.payment_nodes = nodes
        session.add(contract)
        session.commit()
        
    return contract

@router.post("/match-schedule-nodes")
def match_schedule_nodes(
    project_id: int, 
    node_name: str = Form(...), 
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    if not tasks:
        return []
    
    # Prepare task list for LLM
    task_list = [{"id": t.id, "name": t.name, "date": t.end_time.strftime("%Y-%m-%d") if t.end_time else ""} for t in tasks]
    
    system_prompt = "你是一个项目管理助手，负责将合同付款节点匹配到项目进度计划中的具体任务。"
    
    prompt = f"""
    请从以下项目进度任务列表中，找出与付款节点 "{node_name}" 语义最相关的任务。
    
    任务列表：
    {json.dumps(task_list, ensure_ascii=False)}
    
    请返回前5个最相关的任务，按相关性从高到低排序。
    返回格式必须是JSON数组：
    [
        {{"id": 任务ID, "name": "任务名称", "date": "日期", "similarity": 0.95}}
    ]
    """
    
    try:
        matches = call_llm_json(
            prompt,
            system_prompt,
            current_user=current_user,
            session=session,
            usage_description="合同付款节点匹配",
            lobster_agent="cost_analyst",
        )
        try:
            GeneratedFileService.auto_save(
                user_id=current_user.id if current_user else 1,
                title=f"付款节点匹配-{node_name}",
                content_text=json.dumps(matches, ensure_ascii=False) if matches else "",
                source_module="contract",
            )
        except Exception:
            pass
        if not matches:
            return []
        return matches
    except Exception as e:
        print(f"LLM match failed: {e}")
        return []
