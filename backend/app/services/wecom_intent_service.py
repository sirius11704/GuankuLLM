"""
企业微信消息意图识别服务

纯正则匹配，毫秒级响应，不调用 AI。
从自然语言消息中识别用户意图并提取结构化参数。
"""
import re
from dataclasses import dataclass, field


@dataclass
class IntentResult:
    """意图识别结果"""
    intent: str  # "create_agent" | "install_skill" | "search_skills" | "general_chat" | "bind"
    params: dict = field(default_factory=dict)
    confidence: float = 0.0


# ── 正则模式 ──

_RE_CREATE_AGENT = re.compile(
    r"(?:新增|创建|新建|添加|增加|新增加?|帮我建|帮我创建|给我建)\s*(?:一个|个)?\s*[aA]gent"
)

_RE_AGENT_NAME = re.compile(
    r"[aA]gent[：:]\s*(.+?)(?:[，,。．\.\s]*(?:该|这个|主要|功能|用于|负责|可以|能够|需要|请|在|帮|使|让)|$)"
)

_RE_INSTALL_SKILL = re.compile(
    r"(?:安装|install|添加)\s*(?:skill|技能|skills)"
)

_RE_SEARCH_SKILL = re.compile(
    r"(?:搜索|查找|寻找|找|有什么|有哪些|search)\s*(?:skill|技能|skills|相关的skill|相关skill)"
)

_RE_BIND = re.compile(r"^绑定\s+\d{6}$")

_RE_WEB_SEARCH = re.compile(r"联网|上网|搜索|调研|查找|检索|查询")

_RE_NEEDS_SKILLS = re.compile(
    r"(?:安装|install|下载|添加|搜索|查找).*?(?:skill|技能|skills)"
    r"|"
    r"(?:clawhub|github|marketplace|市场).*?(?:skill|技能|安装|搜索|查找)"
    r"|"
    r"(?:skill|技能|skills).*?(?:安装|搜索|查找|下载)"
)


def detect_intent(content: str) -> IntentResult:
    """检测用户消息的意图。

    Args:
        content: 企业微信消息文本

    Returns:
        IntentResult 包含意图类型、提取的参数和置信度
    """
    content = content.strip()
    if not content:
        return IntentResult(intent="general_chat", confidence=0.0)

    # 1. 绑定码
    if _RE_BIND.match(content):
        return IntentResult(intent="bind", params={"code": content[-6:]}, confidence=1.0)

    # 2. 创建 Agent
    if _RE_CREATE_AGENT.search(content):
        params = _extract_agent_params(content)
        return IntentResult(intent="create_agent", params=params, confidence=0.9)

    # 3. 安装 Skill
    if _RE_INSTALL_SKILL.search(content):
        params = _extract_skill_params(content)
        return IntentResult(intent="install_skill", params=params, confidence=0.85)

    # 4. 搜索 Skill
    if _RE_SEARCH_SKILL.search(content):
        params = _extract_skill_params(content)
        return IntentResult(intent="search_skills", params=params, confidence=0.85)

    # 5. 新建日程
    if _RE_CREATE_SCHEDULE.search(content):
        params = _extract_schedule_params(content)
        return IntentResult(intent="create_schedule", params=params, confidence=0.9)

    # 6. 写日报
    if _RE_WRITE_DAILY_LOG.search(content):
        params = _extract_daily_log_params(content)
        return IntentResult(intent="write_daily_log", params=params, confidence=0.9)

    # 7. 默认：通用对话
    return IntentResult(intent="general_chat", params={"original_message": content}, confidence=0.5)

def _extract_schedule_params(content: str) -> dict:
    """从日程创建消息中提取参数"""
    from datetime import date as dt_date
    from dateutil.parser import parse as dt_parse
    params = {"name": content[:100], "schedule_date_str": dt_date.today().isoformat(), "description": "", "schedule_type": "normal", "project_name": None}

    if "项目" in content:
        params["schedule_type"] = "project"
        m = re.search(r"(?:项目|在)\s*([一-龥a-zA-Z]+(?:项目)?)", content)
        if m:
            params["project_name"] = m.group(1)

    m = re.search(r"(\d{4}-\d{2}-\d{2})", content)
    if m:
        params["schedule_date_str"] = m.group(1)
    else:
        # 识别相对日期
        if "明天" in content:
            params["schedule_date_str"] = (dt_date.today() + __import__("datetime").timedelta(days=1)).isoformat()
        elif "后天" in content:
            params["schedule_date_str"] = (dt_date.today() + __import__("datetime").timedelta(days=2)).isoformat()

    return params

def _extract_daily_log_params(content: str) -> dict:
    """从写日报消息中提取参数"""
    params = {"project_name": None, "content": content}

    m = re.search(r"(?:项目|在)\s*([一-龥a-zA-Z]+(?:项目)?)", content)
    if m:
        params["project_name"] = m.group(1)

    m = re.search(r"(?:内容|写)[：:\s]+(.+)$", content)
    if m:
        params["content"] = m.group(1).strip()
    else:
        params["content"] = content

    return params


def _extract_agent_params(content: str) -> dict:
    """从创建 Agent 消息中提取：名称、描述、能力需求"""
    params: dict = {
        "agent_name": "",
        "description": "",
        "needs_skills": False,
        "needs_web_search": False,
    }

    # 提取 Agent 名称
    name_match = _RE_AGENT_NAME.search(content)
    if name_match:
        name = name_match.group(1).strip()
        name = re.sub(r"[，,。．\.\s]+$", "", name)
        if len(name) > 50:
            name = name[:50]
        params["agent_name"] = name

    # 提取描述（Agent 名称之后到 "在clawhub/github" 或结束）
    if params["agent_name"]:
        escaped = re.escape(params["agent_name"])
        desc_match = re.search(
            rf"{escaped}[，,。．\.\s]*(.+?)(?:在\s*(?:clawhub|github|marketplace)|请\s*(?:在|帮|搜索|安装|查找)|$)",
            content, re.DOTALL,
        )
        if desc_match:
            desc = desc_match.group(1).strip()
            desc = re.sub(r"[，,。．\.\s]+$", "", desc)
            params["description"] = desc[:500]

    if not params["description"]:
        desc = _RE_CREATE_AGENT.sub("", content).strip()
        desc = re.sub(r"^[：:，,。．\.\s]+", "", desc)
        params["description"] = desc[:500]

    # 检测能力需求
    params["needs_web_search"] = bool(_RE_WEB_SEARCH.search(content))
    params["needs_skills"] = bool(_RE_NEEDS_SKILLS.search(content))

    return params


def _extract_skill_params(content: str) -> dict:
    """从安装/搜索 Skill 消息中提取参数"""
    params: dict = {
        "agent_name": "",
        "skill_names": [],
        "query": "",
    }

    agent_match = re.search(r"(?:给|为|帮)\s*(.+?)\s*(?:安装|搜索|查找|添加)", content)
    if agent_match:
        params["agent_name"] = agent_match.group(1).strip()

    skill_matches = re.findall(r"[Ss]kill[：:]\s*(\S+)", content)
    if skill_matches:
        params["skill_names"] = skill_matches

    query_match = re.search(r"(?:搜索|查找|寻找|找)\s*(.+?)(?:[，,。．\.]|$)", content)
    if query_match:
        params["query"] = query_match.group(1).strip()

    return params
