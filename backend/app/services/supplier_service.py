import json
from typing import Dict, Any, Optional
from sqlmodel import Session
from app.services.project_service import call_llm_json
from app.models.supplier import SupplierCreate, SupplierCategory
from app.models.user import User

def enrich_supplier_info(
    company_name: str,
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Uses LLM to enrich supplier information based on company name.
    """
    system_prompt = "你是一名专业的商业信息分析师，熟悉中国建筑与工程领域的企业信息。"
    
    prompt = f"""
    请根据你的知识库，提供关于公司“{company_name}”的详细工商信息。
    
    请尽可能补全以下信息：
    1. category: 从以下选项中选择最合适的一个：{', '.join([e.value for e in SupplierCategory])}
    2. business_scope: 简要概括其经营范围（100字以内）
    3. main_products: 主要产品或服务
    4. address: 总部地址（若不确定可填所在城市）
    5. website: 官方网站（若不确定留空）
    6. tags: 3-5个关键标签，描述其专长（如：甲级设计院, 钢结构, 智能化等）
    
    返回JSON格式：
    {{
        "category": "...",
        "business_scope": "...",
        "main_products": "...",
        "address": "...",
        "website": "...",
        "tags": "..."
    }}
    
    如果完全不了解该公司，请返回空JSON或仅推测category。
    """
    
    try:
        data = call_llm_json(
            prompt,
            system_prompt,
            timeout=60.0,
            current_user=current_user,
            session=session,
            usage_description="供应商信息补全",
            lobster_agent="resource_advisor",
        )
        if not data:
            return {}
            
        # Normalize category
        category_str = data.get("category", "")
        matched_category = SupplierCategory.OTHER
        for cat in SupplierCategory:
            if cat.value in category_str:
                matched_category = cat
                break
        
        data["category"] = matched_category
        return data
        
    except Exception as e:
        print(f"Error enriching supplier info: {e}")
        return {}
