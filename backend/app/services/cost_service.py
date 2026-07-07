import json
from typing import List, Dict, Any, Optional
from io import BytesIO
import pandas as pd
import pypdf
import docx
from datetime import datetime
from fastapi import UploadFile
from sqlmodel import Session

from app.services.project_service import call_llm_json, call_llm_text
from app.services.generated_file_service import GeneratedFileService
from app.models.cost import CategoryIIFee, CategoryIIFeeResult, InvestmentEstimationResult, CostAnalysisReport
from app.models.user import User

def extract_text_from_file(file_content: bytes, filename: str) -> str:
    """Extract text from PDF, Excel, or Word file content."""
    text = ""
    try:
        if filename.lower().endswith('.pdf'):
            pdf_file = BytesIO(file_content)
            reader = pypdf.PdfReader(pdf_file)
            for page in reader.pages:
                text += page.extract_text() + "\n"
        elif filename.lower().endswith(('.xlsx', '.xls')):
            excel_file = BytesIO(file_content)
            try:
                # Try reading with openpyxl (default for xlsx)
                xls = pd.ExcelFile(excel_file, engine='openpyxl')
            except Exception:
                # Fallback or if it's xls, try xlrd (if installed) or just default
                # Note: xlrd >= 2.0 only supports .xls
                try:
                    excel_file.seek(0)
                    xls = pd.ExcelFile(excel_file) 
                except ImportError as e:
                    if "xlrd" in str(e):
                        return f"Error: Missing 'xlrd' library for .xls files. Please upload .xlsx files or install xlrd."
                    raise e
            
            for sheet_name in xls.sheet_names:
                df = pd.read_excel(xls, sheet_name=sheet_name)
                text += f"Sheet: {sheet_name}\n"
                text += df.to_string() + "\n"
        elif filename.lower().endswith('.docx'):
            docx_file = BytesIO(file_content)
            doc = docx.Document(docx_file)
            for para in doc.paragraphs:
                text += para.text + "\n"
            # Also extract tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = [cell.text for cell in row.cells]
                    text += " | ".join(row_text) + "\n"
        elif filename.lower().endswith('.doc'):
            text = "错误：暂不支持 .doc 格式，请将其转换为 .docx 格式后重新上传。"
        else:
            text = f"Unsupported file format: {filename}"
    except Exception as e:
        text = f"Error reading file {filename}: {str(e)}"
    
    # Truncate if too long for context window (rough limit)
    return text[:50000] 

def calculate_category_ii_fees(
    project_name: str,
    total_investment: float,
    project_overview: str,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> CategoryIIFeeResult:
    system_prompt = "你是一名资深的工程造价咨询专家，精通北京市现行的工程建设费用计算规则（如504号文等）。"
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的费率标准和计算规则。
    """

    prompt = f"""
    项目名称：{project_name}
    总投资额：{total_investment} 万元
    项目概况：{project_overview}
    {context_part}
    
    请根据上述信息，按照北京市现行标准测算以下二类费用：
    1. 建设单位管理费
    2. 设计费
    3. 勘察费
    4. 清单编制费
    5. 造价咨询费
    6. 监理费
    7. 竣工结算费
    8. 竣工决算费
    
    要求：
    1. 根据项目概况智能推断项目类型和复杂系数。
    2. 计算基数为总投资额（或建安工程费，若未提供则按总投资估算）。
    3. 返回JSON格式，包含每个费用的名称(name)、金额(amount, 单位：万元，保留2位小数)、计算公式/依据(formula)。
    
    返回JSON示例：
    [
        {{ "name": "建设单位管理费", "amount": 12.34, "formula": "依据京建法[20xx]xxx号，按费率x%计算..." }},
        ...
    ]
    """
    
    data = call_llm_json(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="二类费用测算",
        lobster_agent="cost_analyst",
    )
    fees = []
    if data and isinstance(data, list):
        for item in data:
            fees.append(CategoryIIFee(
                name=item.get("name", "未知费用"),
                amount=float(item.get("amount", 0)),
                formula=item.get("formula", "暂无依据"),
                description=item.get("description", "")
            ))
            
    return CategoryIIFeeResult(
        project_id=0, # Placeholder
        total_investment=total_investment,
        fees=fees
    )

def estimate_project_investment(
    project_name: str,
    overview: str,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> InvestmentEstimationResult:
    system_prompt = "你是一名资深的工程投资估算专家，熟悉北京市各类建筑项目的单方造价指标。"
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的造价指标和类似项目经验。
    """

    prompt = f"""
    项目名称：{project_name}
    项目建设概况：{overview}
    {context_part}
    
    请估算该项目的总投资。
    
    步骤要求：
    1. 分析项目类型（如学校、医院、住宅、办公等）。
    2. 若概况中未提供建设面积，请根据功能指标（如学位数、床位数、工位数等）结合常规建设标准推算建设面积。
    3. 结合北京市当前同类项目的单方造价指标，测算建安工程费，并估算总投资。
    4. 提供详细的计算依据和计算过程。
    
    返回JSON格式：
    {{
        "estimated_total_investment": float (单位：万元),
        "construction_area": float (单位：平方米，若无法推算可为null),
        "unit_cost": float (单位：元/平方米，若无法推算可为null),
        "calculation_basis": "string (详细计算依据)",
        "calculation_process": "string (详细计算过程)"
    }}
    """
    
    data = call_llm_json(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="项目投资估算",
        lobster_agent="cost_analyst",
    )
    if not data:
        return InvestmentEstimationResult(
            project_id=0,
            estimated_total_investment=0,
            calculation_basis="AI估算失败",
            calculation_process="无法解析LLM返回结果"
        )
        
    return InvestmentEstimationResult(
        project_id=0,
        estimated_total_investment=float(data.get("estimated_total_investment", 0)),
        construction_area=data.get("construction_area"),
        unit_cost=data.get("unit_cost"),
        calculation_basis=data.get("calculation_basis", ""),
        calculation_process=data.get("calculation_process", "")
    )

def generate_cost_analysis_report(
    project_name: str,
    analysis_type: str,
    file_contents: Dict[str, str],
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> CostAnalysisReport:
    system_prompt = "你是一名拥有20年经验的资深工程造价审计专家，严谨、客观、专业。你的分析报告将作为正式审计依据。"
    
    task_desc = ""
    # ... (Keep existing task_desc logic)
    if analysis_type == "budget":
        task_desc = """
        【概算管理分析】
        输入文件内容：
        1. 设计任务书 (Design Brief)
        2. 概算文件 (Budget Document)
        
        任务：
        分析设计任务书中的设计内容与概算文件中列出的项目。
        判断概算文件是否全部落实了设计任务书中的设计需求。
        如果有缺项或不符，请详细列出。
        """
    elif analysis_type == "process":
        task_desc = """
        【过程中管理分析】
        输入文件内容：
        1. 填价清单 (Priced BoQ)
        2. 过程文件 (进度款申请/设计变更/工程洽商)
        
        任务：
        提取过程文件中的项目与单价。
        与填价清单中对应项的价格进行对比。
        识别价格偏差、新增项等问题。
        """
    elif analysis_type == "settlement":
        task_desc = """
        【结算管理分析】
        输入文件内容：
        1. 概算文件 (Budget Document)
        2. 结算文件 (Settlement Document)
        
        任务：
        全方位对比总价格、分项价格。
        详细列出增加项、减少项及其金额。
        分析造价变化原因（基于文件内容）。
        """
        
    current_date = datetime.now().strftime("%Y年%m月%d日")
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请在分析时结合上述参考资料，特别是相关的审计标准和造价规范。
    """

    prompt = f"""
    项目名称：{project_name}
    分析类型：{analysis_type}
    当前报告出具日期：{current_date}
    
    {task_desc}
    {context_part}
    
    文件内容提取如下：
    {json.dumps(file_contents, ensure_ascii=False)}
    
    请生成一份极具专业性的对比分析报告（Markdown格式）。
    
    【核心要求】
    1. 杜绝模糊推测，所有分析必须基于提供的文件内容。
    2. **审计依据**：必须明确引用国家及北京市现行的工程审计标准、造价管理规范（如《建设工程工程量清单计价规范》、《北京市建设工程计价依据》等），请根据具体分析内容自动匹配最相关的标准，并在报告开头明确列出。
    3. 对于发现的每一个问题，必须明确指出：
       - **问题位置**：在原文件的具体章节、页码或条款（如果提取文本中包含相关标记）。
       - **问题描述**：详细描述差异、缺失或错误之处。
       - **潜在影响**：该问题对造价、工期或合规性的具体影响。
    
    【报告结构】
    1. **基本信息**：
       - 报告出具时间：{current_date}
       - 审计/分析依据：(由LLM根据分析内容列出具体的国家/北京市现行标准)
    2. **对比概述**：简要说明对比的文件及总体结论。
    3. **详细对比与问题清单**（重点）：
       请使用表格形式列出，包含列：序号、问题点/差异项、原文件位置、详细描述、潜在影响、建议措施。
    4. **风险提示**：基于对比结果，提示可能的造价失控风险或合规风险。
    5. **专业建议**：针对发现的问题，给出具体的整改或处理建议。
    """
    
    report_content = call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="造价分析报告生成",
        lobster_agent="cost_analyst",
    )

    # 自动保存造价分析报告
    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"造价分析报告-{project_name}",
            content_text=report_content,
            source_module="cost",
        )
    except Exception:
        pass

    return CostAnalysisReport(
        project_id=0,
        analysis_type=analysis_type,
        report_content=report_content
    )
