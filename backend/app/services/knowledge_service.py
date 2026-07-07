import json
from typing import List, Dict, Any, Optional
from app.models.user import User
from app.services.project_service import call_llm_json, call_llm_text
from app.services.generated_file_service import GeneratedFileService
from app.models.knowledge import KnowledgeItem
from app.models.project import Project, Task, WorkLog
from sqlmodel import Session, select

# 标准化宽泛标签（24个），Hermes 必须从中选择，不允许自创
STANDARD_TAGS = [
    "工程管理", "质量控制", "安全管理", "进度管理", "成本管理", "合同管理",
    "设计规范", "施工工艺", "材料设备", "检测验收",
    "法规标准", "行业政策", "环境保护", "职业健康",
    "BIM技术", "智慧工地", "绿色建筑", "装配式建筑",
    "监理实务", "咨询服务", "项目管理", "风险管控",
    "投资估算", "招标采购", "竣工验收", "运维管理",
]
# 权限优先级: 政策 > 制度 > 经验 > 通用
CATEGORY_PRIORITY = {"政策文件": 4, "管理制度": 3, "专家经验": 2, "通用文件": 1}

TAGS_STR = "\n".join(f"- {t}" for t in STANDARD_TAGS)


def analyze_and_split_document(filename: str, content: str, existing_projects: List[str] = []) -> List[Dict[str, Any]]:
    """V2: Hermes 将文件按主题拆分为多条知识。标签从 STANDARD_TAGS 选择。"""
    truncated = content[:15000]
    prompt = f"""文件名：{filename}
文件内容（前15000字符）：{truncated}
现有项目列表：{json.dumps(existing_projects, ensure_ascii=False)}

## 将文件拆分为独立知识点
- 识别文件中涉及的不同主题，一个文件如有多个独立主题则拆成多条知识
- 每条知识从标准标签库中选择 1-3 个最贴切标签（不允创自创标签）
- 分配分类（仅用于权限控制：政策文件 > 管理制度 > 专家经验 > 通用文件）

标准标签库：{TAGS_STR}

输出 JSON 数组：
[{{"title":"知识标题","summary":"100字摘要","tags":["标签"],"category":"管理制度","project_name":"项目名或null"}}]
直接输出 JSON 数组。"""

    try:
        res = call_llm_json(prompt, "你是工程咨询知识管理专家。", lobster_agent="knowledge_consultant")
        if isinstance(res, list) and len(res) > 0:
            for item in res:
                valid = [t for t in item.get("tags", []) if t in STANDARD_TAGS]
                if not valid: valid = ["咨询服务"]
                item["tags"] = valid[:5]
            return res
        return [{"title": filename, "summary": "未识别到可拆分主题", "tags": ["咨询服务"], "category": "通用文件", "project_name": None}]
    except Exception as e:
        print(f"Document split failed: {e}")
        return [{"title": filename, "summary": "分析失败", "tags": ["咨询服务"], "category": "通用文件", "project_name": None}]


# 兼容旧函数
def analyze_uploaded_document(fn: str, ct: str, ep: List[str] = []) -> Dict:
    r = analyze_and_split_document(fn, ct, ep)
    return r[0]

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
        # 扩展搜索范围：包含正文内容（前2000字符），大幅提升召回率
        title_text = (item.title or "")
        summary_text = (item.content_summary or "")
        tags_text = (item.tags or "")
        task_text = (item.task_node or "")
        content_text = (item.parsed_content or "")[:2000]

        # 加权相关性评分（内容匹配主导，category 弱偏向）
        score = 0
        for k in keywords:
            if k in title_text:
                score += 30       # 标题匹配：最高权重
            if k in tags_text:
                score += 25       # 标签匹配：高权重
            if k in summary_text:
                score += 10       # 摘要匹配
            if k in content_text:
                score += 5        # 正文匹配：低权重（噪声多但覆盖面大）
            if k in task_text:
                score += 8        # 任务节点匹配

        if score == 0:
            continue

        # 全查询子串匹配标题：额外加分
        if len(query) >= 3 and query in title_text:
            score += 50

        # 类别软偏向（大幅降低权重，让内容相关性主导排序）
        cat = item.category

        if project_id:
            if item.project_id == project_id:
                score += 100      # 当前项目文件：最高偏向
            elif cat == "项目文件":
                score += 5        # 其他项目文件：弱偏向引用

            if cat == "政策文件": score += 70
            elif cat == "管理制度": score += 60
            elif cat == "专家经验": score += 50
            elif cat == "通用文件": score += 30
        else:
            if cat == "政策文件": score += 70
            elif cat == "管理制度": score += 60
            elif cat == "专家经验": score += 50
            elif cat == "通用文件": score += 30
            elif cat == "项目文件": score += 20

        candidates.append({
            "score": score,
            "item": item
        })
    
    # Sort by score descending
    candidates.sort(key=lambda x: x["score"], reverse=True)
    
    # Return top N items
    return [c["item"] for c in candidates[:limit]]

def format_knowledge_context(items: List[KnowledgeItem]) -> str:
    """格式化知识库条目为 LLM 上下文字符串。

    每个条目返回标题、分类、摘要和更多正文内容（最多2000字符，原500）。
    聊天时用 limit=5 控制总量，文档生成时可传更多条目并获取完整内容。
    """
    if not items:
        return "暂无相关参考资料。"

    CATEGORY_LABELS = {
        "政策文件": "📜 政策文件",
        "管理制度": "📋 管理制度",
        "专家经验": "🎓 专家经验",
        "通用文件": "📄 通用参考",
        "项目文件": "📁 项目文件",
        "Policy": "📜 政策",
        "Experience": "🎓 经验",
        "Template": "📋 模板",
    }

    context = ""
    for i, item in enumerate(items, 1):
        cat_label = CATEGORY_LABELS.get(item.category, item.category or "其他")
        context += f"【参考资料{i}】{cat_label}\n"
        context += f"标题：{item.title}\n"
        if item.content_summary:
            context += f"摘要：{item.content_summary}\n"
        if item.tags:
            context += f"标签：{item.tags}\n"
        if item.parsed_content:
            content_limit = min(len(item.parsed_content), 2000)
            context += f"内容：{item.parsed_content[:content_limit]}\n"
        elif item.content_summary:
            context += f"内容概述：{item.content_summary}\n"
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
