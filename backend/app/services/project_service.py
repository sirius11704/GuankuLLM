import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import httpx
try:
    from openai import OpenAI
    HAS_OPENAI_V1 = True
except ImportError:
    import openai
    HAS_OPENAI_V1 = False
from app.core.config import settings
from app.models.project import TaskCreate
from app.models.user import User

from sqlmodel import Session, select
from app.database import engine
from app.models.system import SystemConfig
from app.services.token_usage_service import try_record_token_usage
from app.services.api_key_service import get_api_key
from app.services import lobster_client
from app.services.generated_file_service import GeneratedFileService


DEFAULT_DEEPSEEK_MODEL = "deepseek-v4-pro"


def _str_to_bool(value: Optional[str], default: bool = True) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on", "enabled"}


def _get_provider_and_model(config_dict: Dict[str, str]) -> tuple:
    active_model = config_dict.get("active_model", "deepseek")
    if active_model == "qwen":
        return "qwen", config_dict.get("qwen_model") or "qwen3.5-plus"
    return "deepseek", config_dict.get("deepseek_model") or DEFAULT_DEEPSEEK_MODEL


def _build_chat_kwargs(
    provider: str,
    model: str,
    messages: List[Dict[str, str]],
    timeout: float,
    config_dict: Optional[Dict[str, str]] = None,
    with_temperature: bool = True,
) -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "timeout": timeout,
    }

    if provider != "deepseek":
        if with_temperature:
            kwargs["temperature"] = 0.3
        return kwargs

    # DeepSeek v4 thinking mode options:
    # https://api-docs.deepseek.com/zh-cn/guides/thinking_mode
    config_dict = config_dict or {}
    thinking_enabled = _str_to_bool(config_dict.get("deepseek_thinking_enabled"), default=True)
    reasoning_effort = (config_dict.get("deepseek_reasoning_effort") or "high").strip().lower()
    if reasoning_effort not in {"high", "max"}:
        reasoning_effort = "high"

    if thinking_enabled:
        kwargs["reasoning_effort"] = reasoning_effort
        kwargs["extra_body"] = {"thinking": {"type": "enabled"}}
    else:
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        if with_temperature:
            kwargs["temperature"] = 0.3

    return kwargs


def build_chat_kwargs(
    provider: str,
    model: str,
    messages: List[Dict[str, str]],
    timeout: float,
    config_dict: Optional[Dict[str, str]] = None,
    with_temperature: bool = True,
) -> Dict[str, Any]:
    return _build_chat_kwargs(
        provider=provider,
        model=model,
        messages=messages,
        timeout=timeout,
        config_dict=config_dict,
        with_temperature=with_temperature,
    )


def get_llm_client_and_model():
    """Dynamically get client and model based on system config"""
    with Session(engine) as session:
        configs = session.exec(select(SystemConfig)).all()
        config_dict = {c.key: c.value for c in configs}

    active_model = config_dict.get("active_model", "deepseek")

    http_client = httpx.Client(trust_env=False)

    if active_model == "qwen":
        with Session(engine) as session:
            api_key = get_api_key(session, "qwen")
        base_url = config_dict.get("qwen_base_url")
        if not base_url:
            base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        model = config_dict.get("qwen_model") or "qwen3.5-plus"
    else:
        with Session(engine) as session:
            api_key = get_api_key(session, "deepseek")
        base_url = config_dict.get("deepseek_base_url")
        if not base_url:
            base_url = settings.DEEPSEEK_BASE_URL
        model = config_dict.get("deepseek_model") or DEFAULT_DEEPSEEK_MODEL

    if not api_key:
        raise RuntimeError(f"No API key configured for provider: {active_model}")

    if HAS_OPENAI_V1:
        client = OpenAI(api_key=api_key, base_url=base_url, http_client=http_client)
        return client, model
    else:
        openai.api_key = api_key
        openai.api_base = base_url
        return openai, model


def _is_auth_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "authentication" in msg or "api key" in msg or "401" in msg


def _get_fallback_client_and_model() -> tuple:
    """
    Build a fallback model client opposite to current active_model.
    This avoids user-facing hard failures when one provider key is invalid.
    """
    with Session(engine) as session:
        configs = session.exec(select(SystemConfig)).all()
        config_dict = {c.key: c.value for c in configs}

    active_model = config_dict.get("active_model", "deepseek")
    http_client = httpx.Client(trust_env=False)

    if active_model == "qwen":
        # Fallback to deepseek
        with Session(engine) as session:
            fallback_api_key = get_api_key(session, "deepseek")
        fallback_base_url = config_dict.get("deepseek_base_url") or settings.DEEPSEEK_BASE_URL
        fallback_model = config_dict.get("deepseek_model") or DEFAULT_DEEPSEEK_MODEL
    else:
        # Fallback to qwen
        with Session(engine) as session:
            fallback_api_key = get_api_key(session, "qwen")
        fallback_base_url = config_dict.get("qwen_base_url") or "https://dashscope.aliyuncs.com/compatible-mode/v1"
        fallback_model = config_dict.get("qwen_model") or "qwen3.5-plus"

    if not fallback_api_key:
        raise RuntimeError("Fallback provider API key is not configured")

    if HAS_OPENAI_V1:
        fallback_client = OpenAI(api_key=fallback_api_key, base_url=fallback_base_url, http_client=http_client)
        return fallback_client, fallback_model

    openai.api_key = fallback_api_key
    openai.api_base = fallback_base_url
    return openai, fallback_model


def call_llm_json(
    prompt: str,
    system_prompt: str,
    timeout: float = 180.0,
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
    usage_description: str = "AI JSON 调用",
    lobster_agent: Optional[str] = None,
) -> Any:
    # Hermes/Lobster 路由：如果指定了 agent，尝试用 Hermes 生成 JSON
    if lobster_agent and lobster_client.HERMES_ENABLED:
        try:
            print(f"Routing to Hermes agent (JSON): {lobster_agent}")
            result = lobster_client.call_hermes_json(
                prompt=prompt,
                system_prompt=system_prompt,
                agent_name=lobster_agent,
                timeout=timeout,
            )
            print(f"Hermes JSON response received")
            return result
        except Exception as e:
            print(f"Hermes unavailable for JSON ({e}), falling back to direct LLM...")

    print("Calling LLM (JSON)...")
    try:
        with Session(engine) as cfg_session:
            configs = cfg_session.exec(select(SystemConfig)).all()
            config_dict = {c.key: c.value for c in configs}
        provider, _ = _get_provider_and_model(config_dict)
        client, model = get_llm_client_and_model()
        print(f"Using Model: {model}")

        if HAS_OPENAI_V1:
            response = client.chat.completions.create(**_build_chat_kwargs(
                provider=provider,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                timeout=timeout,
                config_dict=config_dict,
                with_temperature=False,
            ))
            try_record_token_usage(session, current_user, response, usage_description)
            content = response.choices[0].message.content
        else:
            response = client.ChatCompletion.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                stream=False,
                request_timeout=timeout,
            )
            try_record_token_usage(session, current_user, response, usage_description)
            content = response.choices[0].message['content']

        content = content.replace("```json", "").replace("```", "").strip()
        print("LLM Response received.")
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            try:
                start_obj = content.find('{')
                start_arr = content.find('[')

                start = -1
                if start_obj != -1 and start_arr != -1:
                    start = min(start_obj, start_arr)
                elif start_obj != -1:
                    start = start_obj
                elif start_arr != -1:
                    start = start_arr

                if start != -1:
                    end_obj = content.rfind('}')
                    end_arr = content.rfind(']')
                    end = max(end_obj, end_arr) + 1

                    if end > start:
                        json_str = content[start:end]
                        return json.loads(json_str)
            except Exception:
                pass

            print(f"JSON Decode Error. Raw content: {content}")
            return None
    except Exception as e:
        print(f"LLM Error: {e}")
        if not _is_auth_error(e):
            return None

        # Auth-related failure on active model, retry with fallback provider once.
        try:
            fallback_client, fallback_model = _get_fallback_client_and_model()
            fallback_provider = "deepseek" if "deepseek" in fallback_model else "qwen"
            print(f"Retrying with fallback model: {fallback_model}")

            if HAS_OPENAI_V1:
                response = fallback_client.chat.completions.create(**_build_chat_kwargs(
                    provider=fallback_provider,
                    model=fallback_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    timeout=timeout,
                    config_dict=config_dict,
                    with_temperature=False,
                ))
                try_record_token_usage(session, current_user, response, usage_description)
                content = response.choices[0].message.content
            else:
                response = fallback_client.ChatCompletion.create(
                    model=fallback_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.3,
                    stream=False,
                    request_timeout=timeout,
                )
                try_record_token_usage(session, current_user, response, usage_description)
                content = response.choices[0].message["content"]

            content = content.replace("```json", "").replace("```", "").strip()
            return json.loads(content)
        except Exception as retry_err:
            print(f"Fallback LLM Error: {retry_err}")
            return None


def call_llm_text(
    prompt: str,
    system_prompt: str,
    timeout: float = 180.0,
    current_user: Optional[User] = None,
    session: Optional[Session] = None,
    usage_description: str = "AI 文本调用",
    lobster_agent: Optional[str] = None,
) -> str:
    # Hermes/Lobster 路由：如果指定了 agent，尝试用 Hermes
    if lobster_agent and lobster_client.HERMES_ENABLED:
        try:
            print(f"Routing to Hermes agent: {lobster_agent}")
            result = lobster_client.call_hermes_agent(
                prompt=prompt,
                system_prompt=system_prompt,
                agent_name=lobster_agent,
                timeout=timeout,
            )
            print(f"Hermes response received ({len(result)} chars)")
            return result
        except Exception as e:
            print(f"Hermes unavailable ({e}), falling back to direct LLM...")

    print("Calling LLM (Text)...")
    try:
        with Session(engine) as cfg_session:
            configs = cfg_session.exec(select(SystemConfig)).all()
            config_dict = {c.key: c.value for c in configs}
        provider, _ = _get_provider_and_model(config_dict)
        client, model = get_llm_client_and_model()

        if HAS_OPENAI_V1:
            response = client.chat.completions.create(**_build_chat_kwargs(
                provider=provider,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                timeout=timeout,
                config_dict=config_dict,
                with_temperature=True,
            ))
            try_record_token_usage(session, current_user, response, usage_description)
            content = response.choices[0].message.content
        else:
            response = client.ChatCompletion.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                stream=False,
                request_timeout=timeout,
            )
            try_record_token_usage(session, current_user, response, usage_description)
            content = response.choices[0].message['content']

        print("LLM Response received.")
        try:
            GeneratedFileService.auto_save(
                user_id=current_user.id if current_user else 1,
                title=usage_description,
                content_text=content,
                source_module="project",
            )
        except Exception:
            pass
        return content
    except Exception as e:
        print(f"LLM Error: {e}")
        if not _is_auth_error(e):
            return f"Error calling LLM: {str(e)}"

        # Auth-related failure on active model, retry with fallback provider once.
        try:
            fallback_client, fallback_model = _get_fallback_client_and_model()
            fallback_provider = "deepseek" if "deepseek" in fallback_model else "qwen"
            print(f"Retrying with fallback model: {fallback_model}")

            if HAS_OPENAI_V1:
                response = fallback_client.chat.completions.create(**_build_chat_kwargs(
                    provider=fallback_provider,
                    model=fallback_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    timeout=timeout,
                    config_dict=config_dict,
                    with_temperature=True,
                ))
                try_record_token_usage(session, current_user, response, usage_description)
                content = response.choices[0].message.content
                try:
                    GeneratedFileService.auto_save(
                        user_id=current_user.id if current_user else 1,
                        title=usage_description,
                        content_text=content,
                        source_module="project",
                    )
                except Exception:
                    pass
                return content

            response = fallback_client.ChatCompletion.create(
                model=fallback_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                stream=False,
                request_timeout=timeout,
            )
            try_record_token_usage(session, current_user, response, usage_description)
            content = response.choices[0].message["content"]
            try:
                GeneratedFileService.auto_save(
                    user_id=current_user.id if current_user else 1,
                    title=usage_description,
                    content_text=content,
                    source_module="project",
                )
            except Exception:
                pass
            return content
        except Exception as retry_err:
            print(f"Fallback LLM Error: {retry_err}")
            return f"Error calling LLM: {str(retry_err)}"


def _safe_date_str(value: Optional[datetime]) -> str:
    if not value:
        return "未设置"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    return str(value)


def generate_wbs_llm(project_name: str, industry_type: str, start_date: datetime, end_date: datetime = None, overview: str = "", project_type: str = "") -> List[Dict[str, Any]]:
    system_prompt = "你是一个专业的工程咨询项目经理。请根据项目信息生成详细的WBS任务列表，返回纯JSON数组格式。"

    duration_info = ""
    if end_date:
        days = (end_date - start_date).days
        duration_info = f"项目总工期约 {days} 天，结束日期为 {end_date.strftime('%Y-%m-%d')}。"

    prompt = f"""
    项目名称：{project_name}
    行业类型：{industry_type}
    项目类型：{project_type}
    项目概况：{overview}
    开始时间：{start_date.strftime('%Y-%m-%d')}
    {duration_info}

    请生成该项目的详细WBS工作任务分解。
    要求：
    1. 返回JSON数组，每个对象包含以下字段：
       - temp_id: 临时唯一标识，如 T1, T2, T3 ...
       - name: 任务名称
       - start_offset_days: 相对项目开始日期的偏移天数（整数）
       - duration_days: 该任务持续天数（整数，至少1天）
       - temp_predecessors: 前置任务的临时ID数组，如 ["T1", "T2"]，无前置则为 []
    2. 任务要符合工程咨询项目常见流程，按时间先后顺序排列。
    3. 后续任务的 start_offset_days 应大于其前置任务的 start_offset_days。
    4. 不要输出任何JSON以外的内容。
    """

    data = call_llm_json(prompt, system_prompt, lobster_agent="project_planner")
    tasks = []
    if isinstance(data, list):
        for index, item in enumerate(data):
            if not isinstance(item, dict) or not item.get("name"):
                continue
            start_offset = int(item.get("start_offset_days", index * 3) or 0)
            duration = max(int(item.get("duration_days", 3) or 3), 1)
            task_start = start_date + timedelta(days=start_offset)
            task_end = task_start + timedelta(days=duration)
            tasks.append({
                "temp_id": item.get("temp_id") or f"T{index + 1}",
                "name": item.get("name"),
                "start_time": task_start,
                "end_time": task_end,
                "status": "Pending",
                "temp_predecessors": item.get("temp_predecessors") or [],
            })
    return tasks


def generate_wbs_from_content(project_name: str, file_content: str, start_date: datetime) -> List[Dict[str, Any]]:
    system_prompt = "你是工程项目WBS拆解专家。请根据上传内容生成可落库的任务模板，返回JSON数组。"
    prompt = f"""
    项目名称：{project_name}
    项目开始日期：{start_date.strftime('%Y-%m-%d')}
    上传内容：
    {file_content[:12000]}

    请输出JSON数组，每项包含：
    - temp_id: 临时唯一标识，如 T1
    - name: 任务名称
    - description: 任务说明
    - start_offset_days: 相对项目开始日期的偏移天数
    - duration_days: 持续天数
    - temp_predecessors: 前置任务临时ID数组
    """
    data = call_llm_json(prompt, system_prompt, timeout=240.0, lobster_agent="project_planner")
    if not isinstance(data, list):
        return []

    tasks = []
    for index, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("name"):
            continue
        start_offset = int(item.get("start_offset_days", index * 3) or 0)
        duration = max(int(item.get("duration_days", 3) or 3), 1)
        task_start = start_date + timedelta(days=start_offset)
        task_end = task_start + timedelta(days=duration)
        tasks.append({
            "temp_id": item.get("temp_id") or f"T{index + 1}",
            "name": item.get("name"),
            "description": item.get("description") or "",
            "start_time": task_start,
            "end_time": task_end,
            "status": "Not Started",
            "temp_predecessors": item.get("temp_predecessors") or [],
        })
    return tasks


def generate_personnel_plan(project_name: str, industry_type: str, tasks_summary: str) -> List[Dict[str, Any]]:
    system_prompt = "你是工程咨询项目的人力资源规划专家，请输出人员配置建议JSON。"
    prompt = f"""
    项目名称：{project_name}
    行业类型：{industry_type}
    任务摘要：
    {tasks_summary or '暂无任务清单'}

    请返回JSON数组，每项包含：
    - role: 岗位名称
    - responsibilities: 主要职责
    - count: 建议人数
    """
    data = call_llm_json(prompt, system_prompt, lobster_agent="resource_advisor")
    if not isinstance(data, list):
        return [
            {"role": "项目经理", "responsibilities": "统筹项目推进与沟通协调", "count": 1},
            {"role": "专业工程师", "responsibilities": "执行专业咨询与成果编制", "count": 2},
        ]
    return [item for item in data if isinstance(item, dict) and item.get("role")]


def generate_personnel_architecture_chart(project_name: str, personnel_list: List[Dict[str, Any]]) -> str:
    nodes = [f"A[\"{project_name}\"]"]
    edges = []
    for index, item in enumerate(personnel_list, start=1):
        role = item.get("role", f"岗位{index}")
        count = item.get("count", 1)
        node_id = f"N{index}"
        nodes.append(f"{node_id}[\"{role} x{count}\"]")
        edges.append(f"A --> {node_id}")
    return "flowchart TD\n" + "\n".join(nodes + edges)


def generate_workflow_diagram(project_name: str, industry_type: str, overview: str) -> Dict[str, str]:
    system_prompt = "你是工程咨询流程设计专家，请输出流程图JSON。"
    prompt = f"""
    项目名称：{project_name}
    行业类型：{industry_type}
    项目概况：{overview}

    请返回JSON对象：
    {{
      "mermaid_code": "flowchart TD...",
      "description": "流程说明"
    }}
    """
    data = call_llm_json(prompt, system_prompt, lobster_agent="visual_designer")
    if isinstance(data, dict) and data.get("mermaid_code"):
        return {
            "mermaid_code": data.get("mermaid_code", ""),
            "description": data.get("description", ""),
        }
    return {
        "mermaid_code": f"flowchart TD\nA[\"{project_name}\"] --> B[\"项目启动\"]\nB --> C[\"资料收集\"]\nC --> D[\"分析评估\"]\nD --> E[\"成果交付\"]",
        "description": "默认项目流程图",
    }


def generate_work_log_content(project_name: str, content: str) -> str:
    system_prompt = "你是工程项目日志助手，请补全并优化工作日志内容。"
    prompt = f"""
    项目名称：{project_name}
    原始内容：{content}

    请生成一段更完整、专业的日志内容，保留原意，突出工作成果、问题和下一步计划。
    """
    return call_llm_text(prompt, system_prompt, lobster_agent="log_manager")


def analyze_work_log(
    project_name: str,
    log_content: str,
    relevant_tasks: str,
    user_role_info: str,
    risks_summary: str,
    docs_summary: str,
) -> Dict[str, Any]:
    system_prompt = "你是工作日志审核助手。请分析日志质量并返回JSON。"
    prompt = f"""
    项目名称：{project_name}
    人员角色：{user_role_info}
    日志内容：{log_content}

    相关任务：
    {relevant_tasks}

    风险信息：
    {risks_summary}

    文档资料：
    {docs_summary}

    返回JSON对象：
    {{
      "score": 0,
      "suggested_hours": 8.0,
      "feedback": "分析反馈",
      "suggestions": "改进建议"
    }}
    """
    return call_llm_json(prompt, system_prompt, lobster_agent="log_manager") or {
        "score": 80,
        "suggested_hours": 8.0,
        "feedback": "日志内容已记录，但AI分析暂时返回默认结果。",
        "suggestions": "可进一步补充完成量、问题及明日计划。",
    }


def generate_daily_reminder(project_name: str, project_status: str, suggestions: str) -> Dict[str, Any]:
    reminder_text = f"项目《{project_name}》当前状态：{project_status or '未设置'}。"
    if suggestions:
        reminder_text += f" 近期建议：{suggestions[:120]}"
    else:
        reminder_text += " 今日请关注关键任务推进、风险跟踪与日志填报。"
    return {
        "title": f"{project_name} 每日提醒",
        "content": reminder_text,
    }


def calculate_work_log_hours(content: str) -> float:
    if not content:
        return 0.0
    length_factor = min(max(len(content) / 120.0, 1.0), 8.0)
    return round(length_factor, 1)


def suggest_tasks_from_description(project_name: str, description: str) -> List[Dict[str, Any]]:
    system_prompt = "你是专业的项目任务拆解助手。请根据项目描述输出适合的任务列表，返回JSON数组。"
    prompt = f"""
    项目名称：{project_name}
    项目描述：{description}

    请输出建议任务JSON数组，每项包含：
    - name: 任务名称
    - duration_days: 工期天数
    - depends_on: 依赖的上一个任务名称，没有则为空字符串
    """
    data = call_llm_json(prompt, system_prompt, lobster_agent="project_planner")
    tasks = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("name"):
                tasks.append(item)
    return tasks


def optimize_schedule_with_llm(tasks: List[Dict[str, Any]], project_name: str) -> List[Dict[str, Any]]:
    system_prompt = "你是资深工程项目计划优化专家。请分析任务顺序并给出优化后的任务列表，返回JSON数组。"
    prompt = f"""
    项目名称：{project_name}
    当前任务列表：
    {json.dumps(tasks, ensure_ascii=False, indent=2)}

    请在不改变核心工作内容的前提下，优化任务排序与持续时间，输出JSON数组，每项包含：
    - name
    - duration_days
    - depends_on
    - optimization_reason
    """
    data = call_llm_json(prompt, system_prompt, lobster_agent="project_planner")
    optimized = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("name"):
                optimized.append(item)
    return optimized


def suggest_resources_with_llm(project_name: str, tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    system_prompt = "你是工程咨询资源规划专家。请基于任务列表给出推荐资源分配，返回JSON数组。"
    prompt = f"""
    项目名称：{project_name}
    任务列表：
    {json.dumps(tasks, ensure_ascii=False, indent=2)}

    请输出JSON数组，每项包含：
    - task_name
    - role
    - count
    - reason
    """
    return call_llm_json(prompt, system_prompt, lobster_agent="resource_advisor") or []


def estimate_project_risk(project_name: str, industry_type: str, overview: str) -> int:
    system_prompt = "你是工程项目风险评估专家，请根据项目信息判断整体风险等级，并只输出0-100之间的整数。"
    prompt = f"""
    项目名称：{project_name}
    行业类型：{industry_type}
    项目概况：{overview}

    请综合工期、复杂度、不确定性等因素给出风险分值，只返回一个整数。
    """
    try:
        response = call_llm_text(prompt, system_prompt, timeout=10.0, lobster_agent="project_planner")
        digits = ''.join(ch for ch in response if ch.isdigit())
        score = int(digits) if digits else 50
        return max(0, min(100, score))
    except Exception:
        return 50


def generate_task_summary(task_name: str, progress_notes: str) -> str:
    system_prompt = "你是工程项目任务总结助手。请根据任务信息输出简洁、专业的总结。"
    prompt = f"""
    任务名称：{task_name}
    进展说明：{progress_notes}

    请输出100字以内的任务总结。
    """
    result = call_llm_text(prompt, system_prompt, lobster_agent="log_manager")
    return result.strip()


def generate_mermaid_from_tasks(tasks: List[Dict[str, Any]]) -> Dict[str, str]:
    system_prompt = "你是Mermaid图表生成助手。请将任务列表转换为甘特图代码，返回JSON。"
    prompt = f"""
    任务列表：
    {json.dumps(tasks, ensure_ascii=False, indent=2)}

    请返回JSON对象：
    {{
      "mermaid_code": "gantt ...",
      "description": "图表说明"
    }}
    """
    return call_llm_json(prompt, system_prompt, lobster_agent="visual_designer") or {"mermaid_code": "", "description": "生成失败"}


def rewrite_project_overview(overview: str) -> str:
    system_prompt = "你是专业的项目文案优化助手。请在保持原意的前提下，提升专业性与可读性。"
    prompt = f"请润色以下项目概况：\n{overview}"
    return call_llm_text(prompt, system_prompt, lobster_agent="document_writer")


def evaluate_worklog_quality(content: str) -> Dict[str, Any]:
    system_prompt = "你是工作日志审核助手。请分析日志质量并返回JSON。"
    prompt = f"""
    工作日志内容：
    {content}

    返回JSON对象：
    {{
      "score": 0,
      "suggested_hours": 8.0,
      "feedback": "分析反馈",
      "suggestions": "改进建议"
    }}
    """
    return call_llm_json(prompt, system_prompt, lobster_agent="log_manager") or {"score": 0, "suggested_hours": 8.0, "feedback": "分析失败", "suggestions": ""}


def recommend_engineers_for_task(task_name: str, task_description: str, candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    system_prompt = "你是工程项目人力推荐助手，请从候选人中选出最适合该任务的人员，返回JSON数组。"
    prompt = f"""
    任务名称：{task_name}
    任务说明：{task_description}
    候选人列表：
    {json.dumps(candidates, ensure_ascii=False)}
    """
    return call_llm_json(prompt, system_prompt, lobster_agent="resource_advisor") or []
