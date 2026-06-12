"""
Lobster/Hermes Agent 客户端
将 GuankuLLM 的 LLM 调用路由到 Hermes Agent，支持自动回退。
"""

import subprocess
import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# --- 配置 ---
HERMES_BIN = os.environ.get(
    "HERMES_BIN",
    "C:/Users/64190/AppData/Local/hermes/hermes-agent/venv/Scripts/hermes.exe",
)
HERMES_TIMEOUT = int(os.environ.get("HERMES_TIMEOUT", "120"))
HERMES_ENABLED = os.environ.get("HERMES_ENABLED", "true").lower() in ("true", "1", "yes")

# Agent 映射表：将业务场景映射到 Hermes 8 Agent 角色
AGENT_MAP = {
    # Hermes 推荐 8 Agent 方案
    "project_planner": "项目规划师 — WBS拆解、任务建议、排程优化、风险评估",
    "resource_advisor": "资源规划顾问 — 人员配置、资源推荐、工程师匹配",
    "log_manager": "日志管理专员 — 日志补全、质量分析、任务总结",
    "document_writer": "商务文书师 — 公函代拟稿、管理意见、会议纪要、概述润色",
    "report_engine": "长篇报告引擎 — 可研章节、管理规划、月报、总结报告",
    "cost_analyst": "投资测算师 — 投资估算、二类费用测算",
    "visual_designer": "可视化设计师 — 流程图、组织架构图、甘特图",
    "knowledge_consultant": "知识顾问 — RAG咨询问答、知识库元数据",
    # 向后兼容别名
    "letter_draft": "商务文书师 — 公函代拟稿",
    "letter_opinion": "商务文书师 — 管理意见",
    "meeting_minutes": "商务文书师 — 会议纪要",
    "feasibility": "长篇报告引擎 — 可研报告",
    "management_plan": "长篇报告引擎 — 管理规划",
    "monthly_report": "长篇报告引擎 — 项目月报",
    "summary_report": "长篇报告引擎 — 总结报告",
    "general_consulting": "知识顾问 — 通用工程咨询",
    "risk_analysis": "项目规划师 — 风险分析",
    "wbs_generation": "项目规划师 — WBS拆解",
    "cost_estimation": "投资测算师 — 费用测算",
    "knowledge_entry": "知识顾问 — 知识库整理",
    "work_log": "日志管理专员 — 日志处理",
    "personnel_plan": "资源规划顾问 — 人员规划",
    "workflow_diagram": "可视化设计师 — 流程图",
    "file_formatter": "文件格式师 — 将文本内容按指定格式生成docx/xlsx/ppt文件，格式建议",
}


def call_hermes_agent(
    prompt: str,
    system_prompt: str = "",
    agent_name: str = "general_consulting",
    timeout: float = None,
) -> str:
    """
    通过 subprocess 调用 Hermes Agent 生成内容。

    Args:
        prompt: 用户提示词
        system_prompt: 系统提示词（会合并到 prompt 前面）
        agent_name: Agent 角色名（来自 AGENT_MAP）
        timeout: 超时秒数，默认 HERMES_TIMEOUT

    Returns:
        Hermes 生成的文本内容

    Raises:
        RuntimeError: Hermes 不可用或调用失败
    """
    if not HERMES_ENABLED:
        raise RuntimeError("Hermes is disabled (HERMES_ENABLED=false)")

    agent_role = AGENT_MAP.get(agent_name, agent_name)

    # 构建完整提示词
    full_prompt = prompt
    if system_prompt:
        full_prompt = f"【角色】你是{agent_role}。\n【要求】{system_prompt}\n\n【任务】{prompt}"
    else:
        full_prompt = f"【角色】你是{agent_role}。\n\n【任务】{prompt}"

    timeout = timeout or HERMES_TIMEOUT

    try:
        logger.info(f"Calling Hermes agent: {agent_name} (timeout={timeout}s)")
        result = subprocess.run(
            [HERMES_BIN, "-z", full_prompt, "--accept-hooks"],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )

        if result.returncode != 0:
            stderr = result.stderr[:500] if result.stderr else "unknown error"
            raise RuntimeError(f"Hermes exited with code {result.returncode}: {stderr}")

        output = result.stdout.strip()
        if not output:
            raise RuntimeError("Hermes returned empty response")

        logger.info(f"Hermes response length: {len(output)} chars")
        return output

    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Hermes timed out after {timeout}s")
    except FileNotFoundError:
        raise RuntimeError(f"Hermes binary not found at: {HERMES_BIN}")
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(f"Hermes call failed: {e}")


def call_hermes_json(
    prompt: str,
    system_prompt: str = "",
    agent_name: str = "general_consulting",
    timeout: float = None,
) -> dict:
    """
    通过 Hermes Agent 生成 JSON 结构化输出。

    与 call_hermes_agent 相同，但会：
    1. 强制要求 Hermes 输出纯 JSON（附加指令）
    2. 从返回文本中智能提取 JSON
    3. 如果 Hermes 将 JSON 写入了文件，尝试读取文件作为回退
    """
    import json
    import re as regex

    # 附加 JSON 输出强制指令，防止 Hermes 使用工具后输出自然语言
    json_directive = (
        "\n\n"
        "══════════════════════════════════════\n"
        "【最重要的输出格式指令 - 必须严格遵守】\n"
        "1. 你必须直接在回复中输出纯JSON，以 { 或 [ 作为第一个字符。\n"
        "2. 不要使用任何工具（包括 write_file、bash、代码执行等），直接在回复中输出 JSON。\n"
        "3. 不要添加任何解释性文字、不要使用 markdown 代码块、不要写 \"```json\"。\n"
        "4. 你的整个回复必须是有效的、可直接被 json.loads() 解析的 JSON。\n"
        "══════════════════════════════════════"
    )
    full_system_prompt = (system_prompt or "") + json_directive

    raw = call_hermes_agent(prompt, full_system_prompt, agent_name, timeout)

    # 尝试提取 JSON
    json_str = raw
    # 去掉可能的 markdown 代码块标记
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]

    try:
        return json.loads(json_str.strip())
    except json.JSONDecodeError:
        # 尝试从文本中找 JSON 对象/数组
        for start_char, end_char in [("{", "}"), ("[", "]")]:
            try:
                start = raw.find(start_char)
                end = raw.rfind(end_char)
                if start != -1 and end > start:
                    return json.loads(raw[start:end + 1])
            except json.JSONDecodeError:
                continue

        # 回退：检查 Hermes 是否在输出中提到了写入的 JSON 文件路径
        json_file_pattern = regex.findall(
            r'([\w\-/\\]+\.json)', raw
        )
        for file_path in json_file_pattern:
            try:
                import os
                if os.path.isfile(file_path):
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    logger.info(
                        f"Hermes wrote JSON to file, read from: {file_path}"
                    )
                    return data
            except (json.JSONDecodeError, IOError):
                continue

        raise RuntimeError(f"Hermes did not return valid JSON. Raw: {raw[:500]}")
