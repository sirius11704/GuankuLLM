import json
from typing import List, Dict, Any, Optional
from app.models.user import User
from app.services.project_service import call_llm_json, call_llm_text
from app.services.generated_file_service import GeneratedFileService
from app.models.knowledge import KnowledgeItem
from app.models.project import Project, Task, WorkLog
from sqlmodel import Session, select

def analyze_uploaded_document(filename: str, content: str, existing_projects: List[str] = []) -> Dict[str, Any]:
    """
    Analyzes uploaded document content to extract metadata and categorize.
    Matches against existing_projects for auto-linking.
    """
    system_prompt = "你是一名文档分析专家，负责整理工程咨询公司的项目文档和知识库。"
    
    # Truncate content if too long to avoid token limits (naive truncation)
    # In production, use token counting
    truncated_content = content[:10000] 
    
    prompt = f"""
    文件名：{filename}
    文件内容（前10000字符）：
    {truncated_content}
    
    现有系统中的项目列表：{json.dumps(existing_projects, ensure_ascii=False)}
    
    请分析该文档，提取关键信息并分类。
    
    【重要任务：项目关联】
    请判断该文档是否属于上述"现有系统中的项目列表"中的某一个。
    - 如果文档内容或标题暗示它属于某个现有项目（支持模糊匹配，例如"工人体育场"应匹配"工体改造复建"，"某某园区"匹配"某某科技园区"），请在 "project_name" 字段返回该**现有项目的标准名称**（必须完全一致）。
    - 如果不属于任何现有项目，"project_name" 返回 null。
    
    請输出JSON格式：
    1. "category": (str) 从以下类别中选择最合适的一个：
       - "项目文件" (Project Data - 如会议记录、验收单、合同、图纸等，属于具体某个项目的过程文件)
       - "政策文件" (Policy - 国家或地方的法律法规、规范标准)
       - "专家经验" (Experience - 类似项目的复盘报告、最佳实践)
       - "管理制度" (Template/Rule - 工作模板、企业内部管理制度、文档格式)
       - "通用文件" (General - 其他通用参考资料)
    2. "title": (str) 建议的文档标题（通常是文件名去掉扩展名，或者是文档内部的正式标题）。
    3. "summary": (str) 文档内容的简要摘要（200字以内）。
    4. "tags": (List[str]) 3-5个关键标签。
    5. "project_name": (str or null) 见上述【重要任务：项目关联】说明。
    6. "meta_info": (Dict) 提取的关键结构化信息，例如：
       - 会议记录：日期、参会人、决议
       - 政策：发布机构、生效日期
       - 泛指关键键值对
       
    JSON示例：
    {{
        "category": "项目文件",
        "title": "XX项目第一次监理例会纪要",
        "summary": "记录了开工前的准备情况检查...",
        "tags": ["监理", "会议纪要", "开工"],
        "project_name": "XX市政道路工程",
        "meta_info": {{ "meeting_date": "2023-10-01", "attendees": "..." }}
    }}
    """
    
    try:
        res = call_llm_json(prompt, system_prompt, lobster_agent="knowledge_consultant")
        if not res:
             print("LLM returned None, using fallback.")
             raise Exception("LLM returned None")
        return res
    except Exception as e:
        print(f"Error in analyze_uploaded_document: {e}")
        return {
            "category": "通用文件",
            "title": filename,
            "summary": "自动分析失败",
            "tags": [],
            "project_name": None,
            "meta_info": {}
        }

def analyze_requirements(
    scenario_description: str,
    knowledge_context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> Dict[str, Any]:

    system_prompt = "你是一名资深的项目管理专家，精通PMBOK指南中的需求分析方法（如访谈、焦点小组、问卷调查、标杆对照等）。"
    
    context_part = ""
    if knowledge_context:
        context_part = f"""
    相关知识库参考资料：
    {knowledge_context}
    
    请在分析时，结合上述参考资料中的模板、经验或规范。
    """

    prompt = f"""
    用户描述场景：
    {scenario_description}
    {context_part}
    请根据PMBOK指南，对上述场景进行需求分析。
    
    请输出JSON格式，包含以下字段：
    1. "analysis" (str): 需求分析报告，包括商业需求、干系人需求、解决方案需求等。
    2. "tasks" (List[str]): 需完成的工作列表（WBS层级）。
    3. "flowchart_mermaid" (str): 建议的工作流程图，使用Mermaid graph TB语法。
    
    JSON示例：
    {{
        "analysis": "...",
        "tasks": ["...", "..."],
        "flowchart_mermaid": "graph TB\\nA-->B"
    }}
    """
    
    try:
        result = call_llm_json(
            prompt,
            system_prompt,
            current_user=current_user,
            session=session,
            usage_description="需求分析",
            lobster_agent="project_planner",
        )
        # Ensure mermaid code is clean
        if result and "flowchart_mermaid" in result:
             mermaid = result["flowchart_mermaid"]
             if "```mermaid" in mermaid:
                 mermaid = mermaid.split("```mermaid")[1].split("```")[0]
             elif "```" in mermaid:
                 mermaid = mermaid.split("```")[1]
             result["flowchart_mermaid"] = mermaid.strip()
        try:
            GeneratedFileService.auto_save(
                user_id=current_user.id if current_user else 1,
                title="需求分析报告",
                content_text=result.get("analysis", json.dumps(result, ensure_ascii=False)),
                source_module="knowledge",
            )
        except Exception:
            pass
        return result
    except Exception as e:
        print(f"Error in analyze_requirements: {e}")
        return {
            "analysis": "分析失败",
            "tasks": [],
            "flowchart_mermaid": ""
        }

def query_policy(
    location: str,
    category: str,
    query: str,
    context: str = "",
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
) -> Dict[str, Any]:
    system_prompt = "你是一名精通中国工程建设领域政策法规的咨询顾问。"
    
    prompt = f"""
    项目所在地：{location}
    项目分类：{category}
    用户查询：{query}
    
    【本地知识库参考信息】
    {context}
    
    请根据你的知识库（假设包含最新政策）以及上述本地参考信息，提供最符合要求的现行政策建议。
    
    请输出JSON格式：
    1. "answer" (str): 对用户查询的直接回答和建议。
    2. "policies" (List[Dict]): 相关政策列表，每项包含 "title" (政策名称), "summary" (摘要), "url" (如有，否则留空), "content_excerpt" (原文节选).
    
    JSON示例：
    {{
        "answer": "根据北京相关规定...",
        "policies": [
            {{ "title": "xxx管理办法", "summary": "...", "content_excerpt": "..." }}
        ]
    }}
    """
    
    return call_llm_json(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="政策查询",
        lobster_agent="knowledge_consultant",
    )

def query_project_data(project: Project, query: str, tasks: List[Task], logs: List[WorkLog], doc_context: str = "") -> str:
    # Aggregating context
    context = f"""
    项目名称：{project.name}
    位置：{project.location}
    状态：{project.status}
    概况：{project.overview}
    负责人：{project.manager_name}
    投资：{project.investment_scale}万元
    
    任务进度（部分）：
    {', '.join([f"{t.name}({t.status})" for t in tasks[:20]])}
    
    最近日志（部分）：
    {', '.join([f"{l.log_date}: {l.content}" for l in logs[:10]])}
    
    相关文档内容：
    {doc_context}
    """
    
    system_prompt = "你是该项目的智能数据助理，拥有项目的全部数据权限。"
    
    prompt = f"""
    项目上下文数据：
    {context}
    
    用户查询：{query}
    
    请根据上下文回答用户的问题。如果信息不足，请说明。
    """
    
    result = call_llm_text(prompt, system_prompt, lobster_agent="knowledge_consultant")
    try:
        GeneratedFileService.auto_save(
            user_id=1,
            title=f"项目数据查询-{project.name}",
            content_text=result,
            source_module="knowledge",
        )
    except Exception:
        pass
    return result

def search_knowledge_with_priority(query: str, project_id: Optional[int], session: Session, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Search knowledge base with strict priority rules based on project context.
    
    Scenario 1 (No Project): Policy > Management > Experience > General > Project
    Scenario 2 (With Project): Project > Policy > Management > Experience > General
    """
    import jieba
    
    # 1. Fetch all potentially relevant files (keyword match)
    # Note: In a real system with vector DB, we would use embeddings. 
    # Here we simulate with keyword matching on title/summary/tags.
    
    keywords = list(jieba.cut(query))
    keywords = [k for k in keywords if len(k) > 1]
    if not keywords:
        return []

    # Prepare SQL query
    # We fetch all candidates then rank in Python for complex logic
    # Optimization: Filter by keywords in SQL if possible, but SQLite LIKE is limited for many keywords.
    # We'll fetch all non-manual items first (assuming DB is small enough for this demo).
    # If DB is large, we MUST use Full Text Search (FTS).
    
    # For this demo, let's fetch all items to ensure we don't miss anything, then score.
    all_items = session.exec(select(KnowledgeItem)).all()
    
    candidates = []
    
    for item in all_items:
        score = 0
        # Basic Relevance Scoring
        match_count = 0
        text_to_check = (item.title or "") + (item.content_summary or "") + (item.tags or "") + (item.task_node or "")
        
        for k in keywords:
            if k in text_to_check:
                match_count += 1
        
        if match_count == 0:
            continue
            
        score = match_count * 10
        if item.title and any(k in item.title for k in keywords):
            score += 20
            
        # Priority Boosting based on Category & Scenario
        cat = item.category
        
        if project_id:
            # Scenario 2: Specified Project
            # Priority: Project > Policy > Management > Experience > General
            
            # Boost Project Files (Target Project)
            if item.project_id == project_id:
                 # High boost for current project files
                 score += 500
            elif cat == "项目文件":
                 # Other project files - low priority
                 score += 10
            
            if cat == "政策文件": score += 400
            elif cat == "管理制度": score += 300
            elif cat == "专家经验": score += 200
            elif cat == "通用文件": score += 100
            
        else:
            # Scenario 1: General Analysis
            # Priority: Policy > Management > Experience > General > Project
            if cat == "政策文件": score += 500
            elif cat == "管理制度": score += 400
            elif cat == "专家经验": score += 300
            elif cat == "通用文件": score += 200
            elif cat == "项目文件": score += 100
            
        candidates.append({
            "score": score,
            "item": item
        })
    
    # Sort by score descending
    candidates.sort(key=lambda x: x["score"], reverse=True)
    
    # Return top N items
    return [c["item"] for c in candidates[:limit]]

def format_knowledge_context(items: List[KnowledgeItem]) -> str:
    """Helper to format knowledge items into a context string for LLM."""
    if not items:
        return "暂无相关参考资料。"
        
    context = ""
    for i, item in enumerate(items, 1):
        context += f"【参考资料{i}】\n"
        context += f"标题：{item.title}\n"
        context += f"分类：{item.category}\n"
        context += f"摘要：{item.content_summary}\n"
        if item.parsed_content:
             # Limit content length
             context += f"内容节选：{item.parsed_content[:500]}...\n"
        context += "\n"
    return context

def search_knowledge_for_task(task_name: str, project_id: Optional[int], session: Session) -> Dict[str, Any]:
    """
    Intelligent search for task suggestions using priority rules.
    """
    # Use the new priority search to get top relevant items
    # Scenario 2 applies here (Specific Project)
    all_items = search_knowledge_with_priority(task_name, project_id, session, limit=20)
    
    manual_entries = [item for item in all_items if item.is_manual]
    related_files = [item for item in all_items if not item.is_manual]
    
    return {
        "manual_entries": manual_entries[:5],
        "related_files": related_files[:5]
    }

def extract_keywords_from_advice(advice: str) -> List[str]:
    """
    Use LLM to extract key deliverables or document names from the advice.
    """
    system_prompt = "你是一个文档检索助手。"
    prompt = f"""
    工作建议：
    {advice}
    
    请从中提取出建议中提到的、或者可能涉及的"文档"、"表格"、"单据"、"报告"等关键名词。
    只返回关键词列表JSON，例如 ["场地移交单", "开工报告"]。如果不涉及，返回 []。
    """
    try:
        if not advice or advice.startswith("Error calling LLM:"):
            return []
        keywords = call_llm_json(prompt, system_prompt, lobster_agent="knowledge_consultant")
        return keywords if isinstance(keywords, list) else []
    except:
        return []

def search_files_by_keywords(keywords: List[str], session: Session) -> List[KnowledgeItem]:
    if not keywords:
        return []
        
    all_files = session.exec(select(KnowledgeItem).where(KnowledgeItem.is_manual == False)).all()
    found_items = []
    
    # Clean keywords (remove book titles marks)
    cleaned_keywords = []
    for k in keywords:
        k = k.replace("《", "").replace("》", "")
        cleaned_keywords.append(k)
    
    for item in all_files:
        score = 0
        for k in cleaned_keywords:
            if k in item.title:
                score += 10
            elif item.content_summary and k in item.content_summary:
                score += 2
        
        if score > 0:
            found_items.append((score, item))
            
    found_items.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in found_items[:3]]

def generate_task_suggestion(task: Task, project_name: str, knowledge_data: Dict[str, Any]) -> Dict[str, Any]:
    manual_context = ""
    if knowledge_data["manual_entries"]:
        manual_context = "【专家经验库（高优先级）】\n"
        for item in knowledge_data["manual_entries"]:
            manual_context += f"- 任务节点：{item.task_node}\n  标题：{item.title}\n  内容：{item.parsed_content[:500]}...\n\n"

    file_context = ""
    if knowledge_data["related_files"]:
        file_context = "【相关文档资料】\n"
        for item in knowledge_data["related_files"]:
            file_context += f"- 标题：{item.title}\n  摘要：{item.content_summary}\n\n"

    system_prompt = "你是一个经验丰富的工程项目管理顾问。"
    prompt = f"""
    当前任务：{task.name}
    所属项目：{project_name}
    任务状态：{task.status}
    截止时间：{task.end_time}

    请结合以下知识库和文档资料，为该任务提供具体的工作建议。

    参考资料：
    {manual_context}
    {file_context}

    【输出要求】
    请严格按照以下JSON格式输出，不要输出其他内容：

    {{
        "problem_analysis": "问题分析：分析该任务的核心问题、难点和关键风险点",
        "execution_advice": "执行建议：给出3-5条具体可执行的操作建议，每条建议用换行分隔",
        "referenced_standards": ["引用的标准或文档1", "引用的标准或文档2"]
    }}

    【注意事项】
    1. 问题分析要简洁明了，突出重点，不超过100字
    2. 执行建议要具体可操作，避免空泛的表述，不要使用"作为...应该..."等口语化表达
    3. 引用标准只列出文档标题，不要包含多余描述
    4. 优先参考【专家经验库】中的内容
    5. 如果有相关的文档资料，在引用标准中列出文档标题
    """

    try:
        result = call_llm_json(prompt, system_prompt, lobster_agent="project_planner")
        if result and isinstance(result, dict):
            # 清理口语化表述
            result["problem_analysis"] = clean_oral_expression(result.get("problem_analysis", ""))
            result["execution_advice"] = clean_oral_expression(result.get("execution_advice", ""))
            # 确保 referenced_standards 始终是列表类型
            standards = result.get("referenced_standards", [])
            if isinstance(standards, str):
                standards = [s.strip() for s in standards.replace("、", ",").split(",") if s.strip()]
            elif not isinstance(standards, list):
                standards = []
            result["referenced_standards"] = standards
            try:
                GeneratedFileService.auto_save(
                    user_id=1,
                    title=f"任务建议-{task.name}",
                    content_text=json.dumps(result, ensure_ascii=False),
                    source_module="knowledge",
                )
            except Exception:
                pass
            return result
    except Exception as e:
        print(f"Error generating structured suggestion: {e}")

    # Rule-based fallback
    problem_analysis = f"任务「{task.name}」当前状态为{task.status}，需要明确任务目标、关键交付物和完成标准。"
    execution_advice_parts: List[str] = []
    referenced_standards: List[str] = []

    if knowledge_data["manual_entries"]:
        top_manual = knowledge_data["manual_entries"][0]
        execution_advice_parts.append(f"参考专家经验《{top_manual.title}》，梳理任务边界和关键输入")
        referenced_standards.append(top_manual.title)

    if knowledge_data["related_files"]:
        top_files = [item.title for item in knowledge_data["related_files"][:3]]
        execution_advice_parts.append(f"阅读相关资料：{'、'.join([f'《{t}》' for t in top_files])}")
        referenced_standards.extend(top_files)

    execution_advice_parts.extend([
        "将任务拆分为准备、执行、复核三个阶段，明确各阶段产出物",
        "识别关键路径和潜在风险点，提前制定应对措施",
        "完成前进行自检：目标达成度、证据完整性、结论可追溯性",
    ])

    return {
        "problem_analysis": problem_analysis,
        "execution_advice": "\n".join(execution_advice_parts),
        "referenced_standards": referenced_standards
    }


def clean_oral_expression(text: str) -> str:
    """清理LLM输出中的口语化表述"""
    if not text:
        return text

    # 删除常见的口语化前缀
    oral_patterns = [
        "作为", "首先，", "其次，", "最后，", "总的来说，", "综上所述，",
        "需要注意的是，", "值得一提的是，", "建议您", "请您",
    ]

    lines = text.split("\n")
    cleaned_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 删除口语化前缀
        for pattern in oral_patterns:
            if line.startswith(pattern):
                line = line[len(pattern):]
                break

        # 清理开头的标点符号
        line = line.lstrip("，,、。.")

        if line:
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines)
