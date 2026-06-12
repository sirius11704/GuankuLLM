import json
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from io import BytesIO
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from docx.oxml.ns import qn
from openai import OpenAI
from sqlmodel import Session
from app.core.config import settings
from app.services.project_service import get_llm_client_and_model, call_llm_text as shared_call_llm_text
from app.services.token_usage_service import try_record_token_usage
from app.models.project import Project, Task, WorkLog
from app.models.risk import RiskRecord
from app.models.knowledge import KnowledgeItem
from app.models.editor import EditorDocument
from app.models.user import User
from app.services.generated_file_service import GeneratedFileService

def call_llm_text(
    prompt: str,
    system_prompt: str,
    timeout: float = 120.0,
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
    usage_description: str = "编辑器 AI 文本调用",
    lobster_agent: Optional[str] = None,
) -> str:
    """Helper to get Text response from LLM"""
    try:
        content = shared_call_llm_text(
            prompt=prompt,
            system_prompt=system_prompt,
            timeout=timeout,
            current_user=current_user,
            session=session,
            usage_description=usage_description,
            lobster_agent=lobster_agent,
        )
        if "```markdown" in content:
            content = content.split("```markdown")[1].split("```")[0]
        elif "```" in content:
            content = content.replace("```", "")
        content = content.strip()
        try:
            GeneratedFileService.auto_save(
                user_id=current_user.id if current_user else 1,
                title=usage_description,
                content_text=content,
                source_module="editor",
            )
        except Exception:
            pass
        return content
    except Exception as e:
        print(f"LLM Error: {e}")
        return "AI 服务暂时不可用，请稍后再试。"

def polish_letter_content(
    content: str,
    sub_type: str,
    target_audience: Optional[str],
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    """Polish letter or general content"""
    system_prompt = "你是一名资深的工程公文写作专家，擅长润色和优化各类工程管理文档。"
    
    instruction = ""
    if sub_type == "Monthly":
        instruction = "这是项目月报的一部分，请使其语言更专业、客观，突出重点，保留关键数据。"
    elif sub_type == "Draft":
        instruction = f"这是一份公函代拟稿，对象是{target_audience}，请确保语气得体、格式规范。"
    else:
        instruction = "请对以下内容进行润色，使其更加专业、流畅。"
        
    prompt = f"""
    【任务】
    {instruction}
    
    【原文】
    {content}
    
    【要求】
    1. 修正语病，优化措辞。
    2. 保持原意不变，不要随意编造数据。
    3. 如果是月报，请尝试总结核心问题或亮点。
    4. 直接输出润色后的内容，不要包含“以下是润色后的内容”等废话。
    """
    
    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="公文内容润色",
        lobster_agent="document_writer",
    )

def generate_letter_suggestions(
    project: Project, 
    sub_type: str, 
    target_audience: Optional[str], 
    description: str,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的工程咨询项目经理及公文写作专家。"
    
    project_info = f"""
    项目名称：{project.name}
    项目概况：{project.overview or '暂无'}
    行业类型：{project.industry_type or '暂无'}
    项目状态：{project.status}
    """
    
    docs_context = ""
    if knowledge_context:
        docs_context = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如相关文档摘要、专家经验等）来提供建议。
    """
    
    # Context Logic
    context_instruction = ""
    if sub_type == "Draft":
        context_instruction = f"用户需要代拟一份公函，发送对象/场景为：{target_audience}。"
    elif sub_type == "Opinion":
        context_instruction = "用户需要撰写一份项目管理意见，旨在向客户（业主方）提出专业的管理建议或服务建议。"
        
    prompt = f"""
    【背景信息】
    {project_info}
    
    {docs_context}
    
    【写作需求】
    类型：{sub_type}
    {context_instruction}
    用户具体描述：{description}
    
    【任务】
    请根据上述项目背景、相关文档信息（如有）和用户需求，完成以下两部分内容：

    第一部分：【公文编写建议】
    请简要提供以下建议（300字以内）：
    1. 建议的公文标题
    2. 语体风格建议
    3. 核心内容摘要
    
    第二部分：【编写提纲】（此部分将被用户复制到编辑器中使用）
    请按照以下格式输出每一个段落的编写指导（请确保包含分隔符 ===编写提纲=== 在这两部分之间）：
    
    格式要求：
    【段落X：段落标题】
    建议内容：<详细描述该段落应包含的具体内容>
    注意事项：<该段落的写作要点或避坑指南>
    （在此处留出空行供用户填写）
    
    请确保涵盖公文的所有必要段落（如开头、正文各部分、结尾）。
    """
    
    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="公文写作建议生成",
        lobster_agent="document_writer",
    )

# --- Project Management Plan Services ---

def get_plan_structure(project: Project) -> List[Dict[str, Any]]:
    prefill_data = {
        "project_name": project.name,
        "project_location": project.location or "待补充",
        "construction_unit": project.construction_unit_name or "待补充",
        "start_date": str(project.start_date) if project.start_date else "",
        "end_date": str(project.end_date) if project.end_date else "",
    }

    return [
        {
            "id": "overview",
            "title": "一、项目概况",
            "type": "rich_text",
            "content": f"项目名称：{prefill_data['project_name']}\n建设地点：{prefill_data['project_location']}\n建设单位：{prefill_data['construction_unit']}\n建设工期：{prefill_data['start_date']} 至 {prefill_data['end_date']}\n\n项目规模及内容：\n{project.overview or ''}"
        },
        {
            "id": "goals",
            "title": "二、管理目标",
            "type": "table",
            "columns": ["目标维度", "具体目标", "考核标准"],
            "data": [
                {"col1": "进度目标", "col2": f"确保{prefill_data['end_date']}前完工", "col3": "关键节点按期完成率100%"},
                {"col1": "质量目标", "col2": "合格", "col3": "一次验收合格率100%"},
                {"col1": "成本目标", "col2": "控制在预算范围内", "col3": "无超概算情况"},
                {"col1": "安全目标", "col2": "零事故", "col3": "安全隐患整改率100%"}
            ]
        },
        {
            "id": "organization",
            "title": "三、组织架构与职责",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目管理组织架构及岗位职责"
        },
        {
            "id": "schedule_plan",
            "title": "四、进度控制计划",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目进度控制措施和计划安排"
        },
        {
            "id": "quality_plan",
            "title": "五、质量控制计划",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目质量保证体系和控制措施"
        },
        {
            "id": "cost_plan",
            "title": "六、成本控制计划",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目成本控制流程和措施"
        },
        {
            "id": "hse_plan",
            "title": "七、职业健康安全与环境管理",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成HSE管理方案"
        },
        {
            "id": "communication",
            "title": "八、沟通与信息管理",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目沟通机制和信息管理方案"
        },
        {
            "id": "risk_plan",
            "title": "九、风险管理计划",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成项目主要风险及应对措施"
        }
    ]

def generate_plan_section(
    project: Project,
    section_title: str,
    user_input: Optional[str] = None,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的项目经理，擅长编写《项目管理规划大纲》。"
    
    project_info = f"""
    项目名称：{project.name}
    概况：{project.overview or '暂无'}
    地点：{project.location or '暂无'}
    行业：{project.industry_type or '暂无'}
    """
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如标准规范、类似项目经验等）。
    """
    
    prompt = f"""
    【任务】
    请为《项目管理规划大纲》编写【{section_title}】章节的内容。
    
    【项目背景】
    {project_info}
    
    【用户提供的关键词/描述】
    {user_input or "无（请根据通用标准生成）"}
    {context_part}
    
    【要求】
    1. 内容专业、逻辑清晰，符合GB/T 50326-2017《建设工程项目管理规范》。
    2. 结合项目特点（如行业、规模）进行针对性描述。
    3. 输出格式为纯文本，可以包含小标题。
    4. 字数控制在400-600字左右。
    """

    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description=f"项目管理规划章节生成-{section_title}"
            , lobster_agent="report_engine")

def get_monthly_structure(project: Project, month: str) -> List[Dict[str, Any]]:
    """
    Define structure for monthly report (5 Sections as requested).
    """
    return [
        {
            "id": "planned_tasks",
            "title": "一、本月计划任务情况",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "根据任务分解模块生成本月计划任务"
        },
        {
            "id": "task_completion",
            "title": "二、本月任务完成情况",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "根据进度计划生成本月完成情况及提前/滞后统计"
        },
        {
            "id": "work_situation",
            "title": "三、本月工作情况",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "根据日志统计工时、效率及问题"
        },
        {
            "id": "meetings_docs",
            "title": "四、本月会议与成果文件",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "统计本月会议纪要及往来公函"
        },
        {
            "id": "next_plan",
            "title": "五、下月工作计划",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "生成下月计划任务"
        }
    ]

def generate_full_monthly_report(
    project: Project, 
    month: str, 
    tasks: List[Task], 
    logs: List[WorkLog], 
    risks: List[RiskRecord],
    documents: List[EditorDocument] = []
) -> List[Dict[str, Any]]:
    """
    Generate full monthly report content based on project data.
    """
    # 1. Prepare Data Context
    try:
        report_date = datetime.strptime(month, "%Y-%m").date()
    except:
        report_date = datetime.now().date()
        
    # --- Section 1: Planned Tasks (This Month) ---
    # Tasks where start or end date falls in this month OR spans across this month
    # Logic: (Start <= MonthEnd) AND (End >= MonthStart)
    month_start = report_date.replace(day=1)
    # Calculate month end
    if month_start.month == 12:
        month_end = month_start.replace(year=month_start.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        month_end = month_start.replace(month=month_start.month + 1, day=1) - timedelta(days=1)
        
    planned_tasks = []
    for t in tasks:
        # Convert datetime to date if needed
        t_start = t.start_time.date() if t.start_time else None
        t_end = t.end_time.date() if t.end_time else None
        
        if t_start and t_end:
            if t_start <= month_end and t_end >= month_start:
                planned_tasks.append(t)
        elif t_end: # Milestone
             if month_start <= t_end <= month_end:
                 planned_tasks.append(t)
    
    sec1_content = "【本月计划任务】\n"
    if planned_tasks:
        for t in planned_tasks:
            sec1_content += f"- {t.name} (计划: {t.start_time.date() if t.start_time else 'N/A'} ~ {t.end_time.date() if t.end_time else 'N/A'})\n"
    else:
        sec1_content += "本月无特定计划任务。\n"

    # --- Section 2: Completion Status (Early/On-time/Delayed) ---
    # Based on actual_end_time vs end_time
    early_tasks = []
    ontime_tasks = []
    delayed_tasks = []
    completed_this_month = []
    
    for t in tasks:
        # Check if completed THIS month
        if t.status == "Completed" and t.actual_end_time:
            act_end = t.actual_end_time.date()
            if month_start <= act_end <= month_end:
                completed_this_month.append(t)
                
                # Compare with plan
                plan_end = t.end_time.date() if t.end_time else None
                if plan_end:
                    if act_end < plan_end:
                        early_tasks.append(t)
                    elif act_end == plan_end:
                        ontime_tasks.append(t)
                    else:
                        delayed_tasks.append(t)
                else:
                    ontime_tasks.append(t) # No deadline = on time?

    sec2_content = f"本月共完成任务 {len(completed_this_month)} 项。\n"
    if early_tasks:
        sec2_content += f"1. 提前完成 ({len(early_tasks)}项):\n" + "\n".join([f"   - {t.name}" for t in early_tasks]) + "\n"
    if ontime_tasks:
        sec2_content += f"2. 按期完成 ({len(ontime_tasks)}项):\n" + "\n".join([f"   - {t.name}" for t in ontime_tasks]) + "\n"
    if delayed_tasks:
        sec2_content += f"3. 滞后完成 ({len(delayed_tasks)}项):\n" + "\n".join([f"   - {t.name} (滞后{(t.actual_end_time.date() - t.end_time.date()).days}天)" for t in delayed_tasks]) + "\n"
    
    # Also list tasks that SHOULD have finished but didn't (Active Delayed)
    active_delayed = []
    for t in tasks:
        if t.status != "Completed" and t.end_time:
            if t.end_time.date() < datetime.now().date() and t.end_time.date() <= month_end:
                 active_delayed.append(t)
    
    if active_delayed:
        sec2_content += f"\n4. 逾期未完任务 ({len(active_delayed)}项):\n" + "\n".join([f"   - {t.name} (截止: {t.end_time.date()})" for t in active_delayed]) + "\n"

    # --- Section 3: Work Situation (Logs) ---
    # Filter logs for this month
    month_logs = [l for l in logs if month_start <= l.log_date <= month_end]
    
    # Stats by user
    user_stats = {}
    for l in month_logs:
        if l.user_name not in user_stats:
            user_stats[l.user_name] = {"hours": 0, "logs": 0, "content": []}
        user_stats[l.user_name]["hours"] += l.hours
        user_stats[l.user_name]["logs"] += 1
        user_stats[l.user_name]["content"].append(l.content)
        
    sec3_content = "【人员工时统计】\n"
    for user, stats in user_stats.items():
        sec3_content += f"- {user}: 累计工时 {stats['hours']}小时 (填报{stats['logs']}次)\n"
    
    # AI Analysis for Efficiency (Mock/Simple Logic or call LLM)
    sec3_content += "\n【工作效率与问题分析】\n"
    if month_logs:
        sec3_content += "(此处建议使用AI根据日志内容进行深度分析，目前展示日志摘要)\n"
        sec3_content += "相关风险/问题记录：\n"
        for r in risks:
             if r.status == "Active":
                 sec3_content += f"- [风险] {r.description} ({r.level})\n"
    else:
        sec3_content += "本月无日志记录。\n"

    # --- Section 4: Meetings & Documents ---
    month_docs = [d for d in documents if month_start <= d.created_at.date() <= month_end]
    
    minutes_docs = [d for d in month_docs if d.module_type == "Minutes"]
    letter_docs = [d for d in month_docs if d.module_type == "Letter"]
    
    sec4_content = "【会议纪要】\n"
    if minutes_docs:
        for d in minutes_docs:
            sec4_content += f"- {d.title} ({d.created_at.date()})\n"
    else:
        sec4_content += "本月无会议纪要记录。\n"
        
    sec4_content += "\n【往来公函与管理建议】\n"
    if letter_docs:
        for d in letter_docs:
             sub_type = d.sub_type or "公函"
             sec4_content += f"- [{sub_type}] {d.title} ({d.created_at.date()})\n"
    else:
        sec4_content += "本月无往来公函记录。\n"
    
    # --- Section 5: Next Month Plan ---
    # Next month range
    next_month_start = month_end + timedelta(days=1)
    if next_month_start.month == 12:
        next_month_end = next_month_start.replace(year=next_month_start.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        next_month_end = next_month_start.replace(month=next_month_start.month + 1, day=1) - timedelta(days=1)
        
    next_tasks = []
    for t in tasks:
        t_start = t.start_time.date() if t.start_time else None
        if t_start and next_month_start <= t_start <= next_month_end:
            next_tasks.append(t)
            
    sec5_content = "【下月工作计划】\n"
    if next_tasks:
        for t in next_tasks:
            sec5_content += f"- {t.name} (计划开始: {t.start_time.date()})\n"
    else:
        sec5_content += "下月暂无新开计划任务。\n"

    return [
        {"id": "planned_tasks", "title": "一、本月计划任务情况", "type": "rich_text", "content": sec1_content},
        {"id": "task_completion", "title": "二、本月任务完成情况", "type": "rich_text", "content": sec2_content},
        {"id": "work_situation", "title": "三、本月工作情况", "type": "rich_text", "content": sec3_content},
        {"id": "meetings_docs", "title": "四、本月会议与成果文件", "type": "rich_text", "content": sec4_content},
        {"id": "next_plan", "title": "五、下月工作计划", "type": "rich_text", "content": sec5_content}
    ]

def generate_monthly_section(
    project: Project,
    month: str,
    section_title: str,
    user_input: Optional[str] = None,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的工程项目经理，擅长编写项目月报。"
    
    project_info = f"""
    项目名称：{project.name}
    报告月份：{month}
    概况：{project.overview or '暂无'}
    """
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如历史月报、进度计划等）。
    """
    
    prompt = f"""
    【任务】
    请为《项目月报》编写【{section_title}】章节的内容。
    
    【项目背景】
    {project_info}
    
    【用户提供的关键词/描述】
    {user_input or "无（请根据通用标准生成）"}
    {context_part}
    
    【要求】
    1. 语言简练，重点突出，数据详实。
    2. 如果是“存在问题”，请客观描述并提出可行建议。
    3. 如果是“下月计划”，请明确具体目标。
    4. 字数控制在300-500字左右。
    """

    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description=f"项目月报章节生成-{section_title}",
        lobster_agent="report_engine",
    )
    
    return call_llm_text(prompt, system_prompt, lobster_agent="report_engine")

# --- Summary Report Services ---

def get_summary_structure(project: Project) -> List[Dict[str, Any]]:
    prefill_data = {
        "project_name": project.name,
        "start_date": str(project.start_date) if project.start_date else "",
        "end_date": str(project.end_date) if project.end_date else "",
    }

    return [
        {
            "id": "overview",
            "title": "一、项目概况",
            "type": "rich_text",
            "content": f"项目名称：{prefill_data['project_name']}\n开工日期：{prefill_data['start_date']}\n竣工日期：{prefill_data['end_date']}\n\n项目主要建设内容：\n{project.overview or ''}",
            "ai_prompt": "生成项目概况总结"
        },
        {
            "id": "performance",
            "title": "二、目标达成情况",
            "type": "table",
            "columns": ["目标维度", "计划目标", "实际达成", "偏差分析"],
            "data": [
                {"col1": "工期目标", "col2": "", "col3": "", "col4": ""},
                {"col1": "质量目标", "col2": "", "col3": "", "col4": ""},
                {"col1": "成本目标", "col2": "", "col3": "", "col4": ""},
                {"col1": "安全目标", "col2": "", "col3": "", "col4": ""},
            ]
        },
        {
            "id": "execution",
            "title": "三、主要工作总结",
            "type": "rich_text",
            "content": "1. 施工组织管理：\n\n2. 技术质量管理：\n\n3. 商务合约管理：\n",
            "ai_prompt": "生成各板块工作总结"
        },
        {
            "id": "highlights",
            "title": "四、亮点与创新",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "总结项目亮点和技术创新"
        },
        {
            "id": "problems",
            "title": "五、不足与教训",
            "type": "rich_text",
            "content": "",
            "ai_prompt": "分析项目实施过程中的不足和教训"
        },
        {
            "id": "conclusion",
            "title": "六、结论与评价",
            "type": "rich_text",
            "content": "综上所述，本项目...",
            "ai_prompt": "生成项目总体评价结论"
        }
    ]

def generate_summary_section(
    project: Project,
    section_title: str,
    user_input: Optional[str] = None,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的工程项目经理，擅长编写项目竣工总结报告。"
    
    project_info = f"""
    项目名称：{project.name}
    概况：{project.overview or '暂无'}
    """
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如类似项目总结、验收报告等）。
    """
    
    prompt = f"""
    【任务】
    请为《项目总结报告》编写【{section_title}】章节的内容。
    
    【项目背景】
    {project_info}
    
    【用户提供的关键词/描述】
    {user_input or "无（请根据通用标准生成）"}
    {context_part}
    
    【要求】
    1. 总结性强，客观真实。
    2. 突出项目核心价值和经验教训。
    3. 语言专业、正式。
    4. 字数控制在400-600字左右。
    """
    
    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description=f"项目总结章节生成-{section_title}"
            , lobster_agent="report_engine")

def export_feasibility_word(report_title: str, sections: List[Dict[str, Any]]) -> BytesIO:
    doc = Document()
    
    # Set default font
    try:
        doc.styles['Normal'].font.name = u'仿宋'
        doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), u'仿宋')
    except:
        pass
    
    # Title
    heading = doc.add_heading(report_title, 0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    for section in sections:
        # Section Title
        doc.add_heading(section.get('title', '未命名章节'), level=1)
        
        sec_type = section.get('type')
        
        if sec_type == 'rich_text':
            content = section.get('content')
            if content:
                # Handle basic newlines
                for line in content.split('\n'):
                    if line.strip():
                        p = doc.add_paragraph(line.strip())
                        p.paragraph_format.first_line_indent = Pt(24) # Indent
            else:
                doc.add_paragraph("(暂无内容)")
                
        elif sec_type == 'form':
            fields = section.get('fields', [])
            for field in fields:
                p = doc.add_paragraph()
                run_label = p.add_run(f"{field.get('label', '')}：")
                run_label.bold = True
                p.add_run(f"{field.get('value', '')}")
                
        elif sec_type == 'table':
            columns = section.get('columns', [])
            data = section.get('data', [])
            
            if columns:
                table = doc.add_table(rows=1, cols=len(columns))
                table.style = 'Table Grid'
                
                # Header
                hdr_cells = table.rows[0].cells
                for i, col in enumerate(columns):
                    hdr_cells[i].text = str(col)
                    if hdr_cells[i].paragraphs:
                         # Ensure runs exist
                        if not hdr_cells[i].paragraphs[0].runs:
                            hdr_cells[i].paragraphs[0].add_run(str(col))
                        hdr_cells[i].paragraphs[0].runs[0].bold = True
                
                # Data
                for row_data in data:
                    row_cells = table.add_row().cells
                    for i in range(len(columns)):
                        key = f"col{i+1}"
                        val = row_data.get(key, "")
                        if i < len(row_cells):
                            row_cells[i].text = str(val)

    f = BytesIO()
    doc.save(f)
    f.seek(0)
    return f
    return f

def generate_meeting_minutes(
    project: Project,
    meeting_time: str,
    meeting_topic: str,
    attendees: str,
    content: str,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的会议纪要记录员，擅长将口语化的会议记录整理成规范、严谨的会议纪要。"
    
    project_info = f"项目名称：{project.name}"
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如历史会议纪要格式、相关决议等）。
    """
    
    prompt = f"""
    【任务】
    请根据提供的会议信息和会议内容，参照【标准模板】，生成一份正式的会议纪要。
    
    【基本信息】
    {project_info}
    会议时间：{meeting_time}
    会议主题：{meeting_topic}
    参会单位及人员：{attendees}
    
    {context_part}
    
    【会议内容（原始记录/录音转录）】
    {content}
    
    【标准模板参考】
    （标题）XXX项目例会会议纪要
    
    （第一段）20XX年X月X日上午，XX公司XX召开XX项目例会，部署项目建设相关工作。XX、XX等单位的负责同志参加了会议。
    
    （第二段：汇报情况）会上，XX汇报了...，XX汇报了...。
    
    （第三段：会议强调）会议强调，...。
    
    （第四段：会议议定事项）经研究，会议议定如下事项：
    一、关于XXX
    ......
    二、关于XXX
    ......
    
    （结尾）
    出席：...
    列席：...
    
    【要求】
    1. 请严格参照上述模板结构进行整理。
    2. 将【会议内容】中的口语转化为书面语。
    3. 提炼核心议题和决议，分条列出。
    4. 自动补全标题（基于项目名称和主题）。
    5. 直接输出最终的会议纪要全文，不要包含任何其他解释性文字。
    """
    
    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="会议纪要生成"
            , lobster_agent="document_writer")

# --- Feasibility Report Services ---

def get_feasibility_structure(report_type: str, project: Project, link_project: bool = False) -> List[Dict[str, Any]]:
    """
    Generate initial structure (JSON) for feasibility report.
    If link_project is True, try to pre-fill data from project.
    """
    
    # Mock data extraction (In a real scenario, this would parse documents)
    prefill_data = {}
    if link_project:
        prefill_data = {
            "project_name": project.name,
            "project_location": project.location or "待补充",
            "investment_scale": str(project.investment_scale) if project.investment_scale else "待补充",
            "construction_unit": project.construction_unit_name or "待补充",
            "start_date": str(project.start_date) if project.start_date else "",
            "end_date": str(project.end_date) if project.end_date else "",
        }

    if report_type == "Simple":
        return [
            {
                "id": "basic_info",
                "title": "一、项目基本情况",
                "type": "form",
                "fields": [
                    {"key": "project_name", "label": "项目名称", "value": prefill_data.get("project_name", "")},
                    {"key": "construction_unit", "label": "申报单位/责任主体", "value": prefill_data.get("construction_unit", "")},
                    {"key": "period", "label": "实施期限", "value": f"{prefill_data.get('start_date', '')} 至 {prefill_data.get('end_date', '')}"},
                    {"key": "investment_total", "label": "总预算(万元)", "value": prefill_data.get("investment_scale", "")},
                ]
            },
            {
                "id": "implementation",
                "title": "二、实施方案",
                "type": "rich_text",
                "content": "",
                "placeholder": "请描述项目的组织方式、管理措施、技术路线等..."
            },
            {
                "id": "schedule",
                "title": "三、进度安排",
                "type": "rich_text",
                "content": "",
                "placeholder": "请描述项目分阶段实施的时间节点和主要任务..."
            },
            {
                "id": "performance",
                "title": "四、绩效目标",
                "type": "table",
                "columns": ["一级指标", "二级指标", "指标值", "权重"],
                "data": [
                    {"col1": "产出指标", "col2": "数量指标", "col3": "", "col4": ""},
                    {"col1": "效益指标", "col2": "社会效益", "col3": "", "col4": ""}
                ]
            },
            {
                "id": "budget",
                "title": "五、经费预算",
                "type": "table",
                "columns": ["项目明细", "计量单位", "数量", "单价", "金额"],
                "data": [
                    {"col1": "工程费用", "col2": "项", "col3": "1", "col4": "", "col5": ""}
                ]
            }
        ]
    
    else: # Standard
        return [
            {
                "id": "overview",
                "title": "第一章 项目概述",
                "type": "rich_text",
                "content": f"项目名称：{prefill_data.get('project_name','')}\n建设单位：{prefill_data.get('construction_unit','')}\n建设地点：{prefill_data.get('project_location','')}\n..."
            },
            {
                "id": "background",
                "title": "第二章 规划背景与必要性",
                "type": "rich_text",
                "content": "",
                "ai_prompt": "生成项目背景和必要性分析"
            },
            {
                "id": "needs",
                "title": "第三章 需求分析",
                "type": "rich_text",
                "content": ""
            },
             {
                "id": "location",
                "title": "第四章 选址与要素保障",
                "type": "rich_text",
                "content": f"本项目选址位于{prefill_data.get('project_location','')}..."
            },
            {
                "id": "construction",
                "title": "第五章 建设方案",
                "type": "rich_text",
                "content": ""
            },
            {
                "id": "operation",
                "title": "第六章 运营方案",
                "type": "rich_text",
                "content": ""
            },
            {
                "id": "finance",
                "title": "第七章 投融资与财务分析",
                "type": "rich_text",
                "content": ""
            },
            {
                "id": "impact",
                "title": "第八章 影响效果评估",
                "type": "rich_text",
                "content": ""
            },
            {
                "id": "risks",
                "title": "第九章 风险管控",
                "type": "rich_text",
                "content": ""
            }
        ]

def generate_feasibility_section(
    project: Project,
    section_title: str,
    user_input: Optional[str] = None,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> str:
    system_prompt = "你是一个专业的工程咨询师，擅长编写可行性研究报告。"
    
    project_info = f"""
    项目名称：{project.name}
    概况：{project.overview or '暂无'}
    地点：{project.location or '暂无'}
    行业：{project.industry_type or '暂无'}
    """
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    【知识库参考依据】
    {knowledge_context}
    
    请优先参考上述知识库中的内容（如政策文件、类似案例）。
    """
    
    prompt = f"""
    【任务】
    请为《可行性研究报告》编写【{section_title}】章节的内容。
    
    【项目背景】
    {project_info}
    
    【用户提供的关键词/描述】
    {user_input or "无（请根据通用标准生成）"}
    {context_part}
    
    【要求】
    1. 内容专业、逻辑清晰，符合国家发改委可行性研究报告编制大纲要求。
    2. 如果是“建设方案”，请包含建设规模、技术方案等。
    3. 如果是“必要性”，请从政策响应、市场需求、社会效益等角度阐述。
    4. 输出格式为纯文本，可以包含小标题（如 1.1 XXX）。
    5. 字数控制在500-800字左右。
    """

    return call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description=f"可研报告章节生成-{section_title}"
            , lobster_agent="report_engine")
    
    return call_llm_text(prompt, system_prompt, lobster_agent="report_engine")
