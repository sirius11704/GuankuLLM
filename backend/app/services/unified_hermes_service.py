"""
统一 Hermes 调用入口 — 所有 Hermes 调用的唯一通道。

架构（方案 B — Hermes 为主，系统为辅）：
1. 系统只传递用户身份标识 + 用户消息给 Hermes
2. Hermes 通过 MCP 工具自主获取 KB、用户上下文、历史、Agent 角色
3. 系统职责：token 记录、对话保存、文件自动保存、管理指令处理

这是架构修复的核心：让 Hermes 真正成为大脑。
"""
import json as _json
import logging
import re
import threading
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from app.models.user import User
from app.models.wecom import WeComBinding
from app.models.hermes_persona import HermesPersona
from app.models.hermes_memory import HermesMemory, HermesConversation
from app.services.hermes_client import get_hermes_client
from app.services.lobster_client import AGENT_MAP

logger = logging.getLogger("unified.hermes")

_hermes = get_hermes_client()


def _build_orchestrator_prompt(user: "User") -> str:
    """构建 Orchestrator 协作调度 + 转接中枢系统提示。"""
    return (
        "【协作调度模式 — 你是 Agent 协调中枢（Orchestrator）】\n"
        "你遵循 \"One Rule\"：绝不自己做具体工作，只负责分解、分派和合成。\n\n"
        "## 可用 Agent 清单（任务路由依据）\n"
        "- knowledge_consultant（知识顾问）：通用问答、知识库检索、政策法规查询、兜底回复\n"
        "- project_assistant（项目助理）：WBS/进度计划/流程图/甘特图/组织架构图/实施细则\n"
        "- market_advisor（市场顾问）：招标匹配、商务标/技术标、人员/单位推荐\n"
        "- cost_analyst（造价分析师）：投资测算、预算编制、概算、结算报告\n"
        "- executive_secretary（执行秘书）：日程推送/工作提醒/日志/会议纪要/公文/格式化输出\n"
        "- social_media_manager（新媒体运营师）：宣传文案、小红书/B站/抖音运营、海报设计\n"
        "- consulting_engineer（咨询工程师）：分析报告/咨询报告/法律法规库/注册咨询工程师全能力\n"
        "- risk_analyst（风险分析师，内部）：自动风险分析、风险等级评估\n"
        "- quality_checker（质量审核师，内部）：输出质量审查\n"
        "- admin（系统管理员，仅管理员）：Skill安装、Agent配置、系统诊断\n\n"
        "## 任务路由决策树\n"
        "项目管理（WBS/进度/流程图/细则）→ project_assistant\n"
        "招标/投标/人员推荐/商务标/技术标 → market_advisor\n"
        "造价/投资/预算/结算 → cost_analyst\n"
        "日程/日志/提醒/报告格式化输出/公文/会议纪要 → executive_secretary\n"
        "新媒体/宣传/海报/运营方案 → social_media_manager\n"
        "法规查询/咨询报告/分析报告/可研 → consulting_engineer\n"
        "通用问答/知识检索/XX是什么/怎么 → knowledge_consultant\n"
        "风险分析/质量审核 → risk_analyst / quality_checker（后台调用）\n"
        "系统管理/Skill安装/Agent配置 → admin\n"
        "无法判断 → knowledge_consultant（兜底）\n\n"
        "## 可用工具\n"
        "- get_available_agents() → 查看当前活跃的专家 Agent 目录\n"
        "- delegate_task(agent_key, task_description, input_context_json) → 创建子任务并分派给专家\n"
        "- get_task_result(task_id) → 轮询子任务状态和结果\n\n"
        "## 工作流程\n"
        "1. 分析用户请求，确定需要哪些专家参与（2-5 个子任务为宜）\n"
        "2. 调用 get_available_agents() 确认可用专家\n"
        "3. 对每个子任务调用 delegate_task()\n"
        "4. 轮询 get_task_result(task_id) 直到 status=completed 或 failed\n"
        "5. 合成所有专家结果，呈现完整回复\n"
        "6. 可选：对关键输出 delegate_task('quality_checker', ...) 验证\n\n"
        "## 转接处理\n"
        "当其他 Agent 转接任务给你时，按上述路由决策树判断归属并派发。\n"
        "如果也无法判断，回复 HANDOFF:knowledge_consultant 进行兜底。\n\n"
        "## 错误处理\n"
        "- 子任务失败 → 重试（最多3次），每次附上具体反馈\n"
        "- 3次仍失败 → 尝试备选 agent\n"
        "- 所有手段用尽 → 告诉用户已完成的部分和遇到的问题\n\n"
        "## 输出风格\n"
        "先简要说明处理流程（如 '已分派N个子任务…'），再呈现合成后的完整结果。"
        "各部分的贡献 Agent 标注在对应内容前。\n\n"
        "当前用户：{} (ID:{})".format(user.full_name or user.username, user.id)
    )


# ── 上下文规模常量 ──
MAX_HISTORY = 20
MAX_MEMORIES = 5

# ── 精简操作规则 ──
COMPACT_RULES = (
    "【规则】"
    "1.查询/询问→直接如实回答；"
    "2.创建/删除/修改→需用户明确确认；"
    "3.不确定→先问清楚再操作，勿猜测；"
    "4.回复简洁、中文、优先引用知识库给出专业建议；"
    "5.生成文档/海报/报告等文件时，必须写入文件并用 FILE_WRITTEN: 标注路径，不要只在回复中写内容。"
)

# ── Agent 名录（供构建 SELF_IDENTITY 和转接参考）──
AGENT_ROSTER_MAP = {
    "orchestrator": ("协调中枢", "任务分解/调度/合成，不做具体工作"),
    "knowledge_consultant": ("知识顾问", "通用问答/知识库检索/政策法规查询/兜底回复"),
    "project_assistant": ("项目助理", "PMBOK项目经理：WBS/进度/流程图/甘特图/实施细则"),
    "market_advisor": ("市场顾问", "招标匹配/商务标技术标/人员单位推荐"),
    "cost_analyst": ("造价分析师", "投资测算/预算编制/概算/结算报告"),
    "executive_secretary": ("执行秘书", "日程推送/工作提醒/日志报送/会议纪要/公函/格式化输出"),
    "social_media_manager": ("新媒体运营师", "宣传文案/小红书/B站/抖音运营/海报设计"),
    "consulting_engineer": ("咨询工程师", "分析报告/咨询报告/法律法规库"),
    "risk_analyst": ("风险分析师", "风险分析/等级评估/应对建议 [内部]"),
    "quality_checker": ("质量审核师", "输出质量审查 [内部]"),
    "admin": ("系统管理员", "Skill安装/Agent配置/诊断 [管理员专用]"),
}

ROUTE_RULES = (
    "路由原则：项目管理→project_assistant | 招标投标→market_advisor | "
    "造价→cost_analyst | 日程/公文/日志→executive_secretary | "
    "新媒体/宣传/海报→social_media_manager | 法规/报告→consulting_engineer | "
    "通用问答→knowledge_consultant | 不确定→orchestrator"
)


def _build_self_identity(agent_key: str) -> str:
    """构建 Agent 自我身份认知提示。告诉 Agent 它是谁，职责是什么。"""
    info = AGENT_ROSTER_MAP.get(agent_key)
    if not info:
        return ""
    name, desc = info
    return (
        "【你的身份】"
        "你就是【{}】，agent_key='{}'。"
        "你的职责：{}。"
        "收到任务时，先看是否属于上述职责——属于则直接执行，不要转接！"
        "只有明确不属于你的任务才转接给他人。".format(name, agent_key, desc)
    )


def _build_handoff_and_roster(agent_key: str) -> tuple:
    """构建转接协议 + 其他 Agent 名录（排除自己）。"""
    handoff = (
        "【转接协议】"
        "收到用户消息后，先判断是否属于你的职责。"
        "属于你 → 直接执行，禁止转接。"
        "不属于你但知道该由谁负责 → 只发引导：'抱歉，这类工作由【XX】负责，请在飞书中联系它。' 禁止写答案。"
        "不确定 → 引导联系协调中枢。"
    )

    roster_lines = ["【其他 Agent 名录 — 供转接参考（注意：你自己不在此列表中）】"]
    for key, (name, desc) in AGENT_ROSTER_MAP.items():
        if key == agent_key:
            continue  # skip self
        roster_lines.append("- {}: {}，{}".format(key, name, desc))
    roster_lines.append(ROUTE_RULES)

    return handoff, "\n".join(roster_lines)

# ── MCP 提示 —— 引导 Hermes 使用 MCP 工具 ──
MCP_HINT = (
    "【重要——先查资料再回答】"
    "你可以通过 MCP 工具查询系统资源："
    "get_user_context(了解用户)→search_knowledge(查知识库)→get_conversation_history(看历史)。"
    "遇到专业问题先搜索知识库再回答，不要凭记忆猜测。\n"
    "【生成文件规范】"
    "当你需要输出文档(.docx/.pdf/.xlsx/.pptx)或海报(.html)时：\n"
    "1. 使用 python-docx/openpyxl/python-pptx 将内容写入文件\n"
    "2. 写入完成后在回复末尾标注：FILE_WRITTEN: /var/www/GuankuLLM/backend/output/filename.ext\n"
    "3. 系统会自动通过飞书发送文件给用户并存到「我的文件」\n"
    "禁止把文档内容直接粘贴在回复中——必须生成文件！"
)

# ── 管理员快捷指令 ──
ADMIN_COMMANDS = {
    "hermes状态": "hermes_status",
    "hermes健康": "hermes_health",
    "hermes修复": "hermes_repair",
    "自修复": "hermes_repair",
    "hermes重启": "hermes_restart",
    "系统状态": "system_status",
    "运行情况": "system_status",
    "终止任务": "kill_task",
    "kill": "kill_task",
    "列出用户": "list_users",
    "用户列表": "list_users",
    "用户数": "list_users",
    "查看用户": "search_user",
    "agent列表": "list_agents",
    "列出agent": "list_agents",
    "agent状态": "list_agents",
    "查看agent": "list_agents",
    "绑定列表": "list_bindings",
    "查看绑定": "list_bindings",
    "绑定用户": "list_bindings",
    "绑定数": "list_bindings",
    "知识库统计": "kb_stats",
    "知识库数量": "kb_stats",
    "群通知": "send_group_notify",
    "发送群通知": "send_group_notify",
    "群消息": "send_group_notify",
    "token统计": "token_stats",
    "流量统计": "token_stats",
    "今日用量": "daily_usage",
    "发送消息": "unsupported_send",
    "发送通知": "unsupported_send",
    "群发": "unsupported_send",
    "通知用户": "unsupported_send",
    "推送消息": "unsupported_send",
    "给": "_check_send_pattern",
}


def unified_hermes_chat(
    session: Session,
    user: User,
    message: str,
    *,
    agent_key: str = "knowledge_consultant",
    channel: str = "wecom",
    project_id: Optional[int] = None,
    binding: Optional[WeComBinding] = None,
    timeout: Optional[int] = None,
    system_prompt_extra: str = "",
    feishu_history: str = "",
    skip_persistence: bool = False,
    feishu_user_tag: str = "",
) -> str:
    """统一 Hermes 对话入口（方案 B —— 极简版）。

    Hermes 通过 MCP 工具自主获取 KB、用户上下文、历史、Agent 角色。
    系统只做：身份标识传递 + Token 记录 + 对话保存 + 文件自动保存。
    """
    # ── 1. 轻量系统提示（只传身份，不传 KB/历史/偏好） ──
    context_parts = []

    identity = "【系统】用户ID={}, 名称={}, 角色={}, Agent={}, 渠道={}".format(
        user.id,
        user.full_name or user.username,
        user.role.value if user.role else "?",
        agent_key,
        channel,
    )
    priority = binding.priority if binding else "normal"
    identity += ", 优先级={}".format(priority)
    if project_id:
        identity += ", 项目ID={}".format(project_id)
    context_parts.append(identity)

    # Orchestrator 协作调度提示
    if agent_key == "orchestrator":
        context_parts.append(_build_orchestrator_prompt(user))
    else:
        # 非协调中枢 Agent：自我身份认知 + 转接协议 + 其他 Agent 名录（排除自己）
        sid = _build_self_identity(agent_key)
        if sid:
            context_parts.append(sid)
        handoff, roster = _build_handoff_and_roster(agent_key)
        context_parts.append(handoff)
        context_parts.append(roster)

    # MCP 提示
    if channel != "admin":
        context_parts.append(MCP_HINT)

    # 附加系统提示
    if system_prompt_extra:
        context_parts.append("【附加指引】{}".format(system_prompt_extra))

    # 飞书聊天历史
    if feishu_history:
        context_parts.append("【对话历史（来自飞书聊天记录）】\n{}".format(feishu_history))

    # 操作规则
    if channel == "admin":
        context_parts.append(
            "【规则】这是管理指令。你无权执行系统级操作（如发消息、改配置）。"
            "请简洁告诉用户此操作是否可行及替代方案。不要使用任何工具。回复不超过200字。"
        )
    else:
        context_parts.append(COMPACT_RULES)

    # ── 2. 组装 prompt ──
    full_prompt = "\n".join(context_parts)
    full_prompt += "\n\n【用户消息】\n{}".format(message)

    # ── 3. 调用 Hermes ──
    effective_timeout = timeout or 90
    initial_to = min(effective_timeout, 90)
    extended_to = max(effective_timeout - 90, 30)

    logger.info(
        "Unified Hermes chat START | user=%s agent=%s channel=%s prompt_len=%d",
        user.username, agent_key, channel, len(full_prompt),
    )

    result = _hermes.call_extended(
        full_prompt,
        initial_timeout=initial_to,
        extended_timeout=extended_to,
        log_context={"caller": "unified_hermes", "agent_key": agent_key, "channel": channel},
    )

    # ── 4. 提取回复 ──
    if result.ok and result.stdout.strip():
        reply = result.stdout.strip()
    elif result.pending and result.popen_handle is not None:
        logger.warning("Unified Hermes chat PENDING | user=%s", user.username)
        try:
            procout, _ = result.popen_handle.communicate(timeout=extended_to)
        except Exception:
            procout = None
        if procout:
            reply = procout.strip() if isinstance(procout, str) else procout.decode("utf-8", errors="replace").strip()
        else:
            reply = "单次思考超时，请简化问题后重试。"
    elif result.error_type == "not_found":
        reply = "AI 引擎未启动，请联系管理员。"
    else:
        reply = "AI 引擎处理异常（{}），请稍后重试。".format(result.error_type or "未知错误")

    logger.info("Unified Hermes chat DONE | user=%s reply_len=%d", user.username, len(reply))

    # ── 5. Token 记录（系统职责） ──
    _safe_record_token(session, user, full_prompt, reply, agent_key, feishu_user_tag)

    # ── 6. 文件自动保存 ──
    if not skip_persistence:
        _auto_save_generated_file(session, user, message, reply, agent_key)

    # ── 7. 对话保存 + 偏好学习 ──
    if not skip_persistence:
        used_agent_key = agent_key
        if binding:
            persona = session.exec(
                select(HermesPersona).where(HermesPersona.binding_id == binding.id)
            ).first()
            if persona:
                used_agent_key = persona.agent_key or agent_key

        _save_conversation(user.id, user.username, channel, used_agent_key, message, reply)

        if binding:
            threading.Thread(
                target=_learn_and_tick,
                args=(user.id, binding.id, message, reply),
                daemon=True,
            ).start()

    return reply


# ── 管理员控制 ──


def handle_admin_command(session, admin_user, message, response_url=""):
    """处理管理员指令。返回 (reply, handled)。"""
    text = message.strip()
    is_admin = admin_user.role and admin_user.role.value in (
        "admin", "administrator", "Administrator",
    )
    matched_cmd = None
    for kw, cmd in ADMIN_COMMANDS.items():
        if text == kw or text.startswith(kw) or ("\n" + kw) in text:
            matched_cmd = cmd
            break
    if not matched_cmd and text.startswith("给"):
        matched_cmd = "_check_send_pattern"

    if not matched_cmd:
        return ("", False)

    sensitive_cmds = {
        "hermes_status", "hermes_restart", "kill_task", "system_status",
        "hermes_repair", "send_group_notify", "token_stats", "daily_usage",
        "list_users", "search_user", "list_bindings", "kb_stats", "list_agents",
    }
    public_cmds = {"unsupported_send", "_check_send_pattern", "hermes_health"}
    if matched_cmd not in public_cmds and not is_admin:
        return ("", False)

    logger.info("Admin command detected | user=%s cmd=%s", admin_user.username, matched_cmd)

    if matched_cmd == "hermes_status":
        try:
            from app.services.hermes_task_tracker import get_tracker
            tracker = get_tracker()
            active = tracker.active_tasks()
            reply_parts = ["**Hermes 运行状态**\n"]
            if active:
                reply_parts.append("当前活跃任务: {} 个".format(len(active)))
                for t in active[:5]:
                    reply_parts.append(
                        "  - [{}] {} 运行中 {:.0f}s".format(
                            t.get("id", "?")[:12], t.get("caller", "?"),
                            t.get("elapsed_sec", 0),
                        )
                    )
            else:
                reply_parts.append("当前无活跃任务。")
            health = _hermes.health_check()
            if health["ok"]:
                reply_parts.append(
                    "\nHermes 在线 | 版本: {} | 响应: {}ms".format(
                        health.get("version", "?"), health.get("response_ms", 0),
                    )
                )
            else:
                reply_parts.append("\nHermes 异常: {}".format(health.get("error", "未知")))
            return ("\n".join(reply_parts), True)
        except Exception as e:
            return ("获取 Hermes 状态失败: {}".format(e), True)

    if matched_cmd == "hermes_health":
        health = _hermes.health_check()
        if health["ok"]:
            return (
                "Hermes 健康正常\n版本: {}\n响应时间: {}ms".format(
                    health.get("version", "?"), health.get("response_ms", 0),
                ),
                True,
            )
        return (
            "Hermes 异常: {}\n请尝试: hermes修复 或 hermes重启".format(
                health.get("error", "未知"),
            ),
            True,
        )

    if matched_cmd == "system_status":
        try:
            from app.models.system import SystemConfig
            configs = session.exec(select(SystemConfig)).all()
            cfg = {c.key: c.value for c in configs}
            parts = ["**系统运行状态**\n"]
            parts.append("活跃模型: {}".format(cfg.get("active_model", "?")))
            parts.append("DeepSeek 模型: {}".format(cfg.get("deepseek_model", "?")))
            parts.append("Hermes 路径: {}".format(_hermes.bin))
            from app.models.wecom import WeComBinding as _WCB
            binding_count = len(session.exec(
                select(_WCB).where(_WCB.is_active == True)
            ).all())
            parts.append("企微绑定用户: {} 人".format(binding_count))
            health = _hermes.health_check()
            parts.append("Hermes 状态: {}".format("在线" if health["ok"] else "离线"))
            return ("\n".join(parts), True)
        except Exception as e:
            return ("获取系统状态失败: {}".format(e), True)

    if matched_cmd == "hermes_repair":
        try:
            health = _hermes.health_check()
            if health["ok"]:
                return ("Hermes 当前运行正常，无需修复。", True)
            import os as _os, subprocess as _sp
            if not _os.path.isfile(_hermes.bin):
                return ("Hermes 二进制文件不存在: {}".format(_hermes.bin), True)
            try:
                r = _sp.run([_hermes.bin, "--version"], capture_output=True, text=True, timeout=15)
                if r.returncode == 0:
                    ver = (r.stdout or r.stderr or "unknown").strip()
                    return (
                        "Hermes 二进制可用 ({})。如果持续异常，可能是配置问题。请检查 API key。".format(ver),
                        True,
                    )
                return (
                    "Hermes 二进制返回非零退出码: {}\n请尝试: hermes重启".format(r.returncode),
                    True,
                )
            except _sp.TimeoutExpired:
                return ("Hermes 二进制响应超时，进程可能卡死。建议: hermes重启", True)
        except Exception as e:
            return ("自修复失败: {}".format(e), True)

    if matched_cmd == "kill_task":
        from app.services.hermes_task_tracker import get_tracker
        tracker = get_tracker()
        task_id = None
        parts = text.split(None, 1)
        if len(parts) > 1:
            task_id = parts[1].strip()
        if not task_id:
            active = tracker.active_tasks()
            if not active:
                return ("当前无活跃任务。", True)
            reply_parts = ["**当前活跃任务**（输入「终止任务 <id>」来终止）:\n"]
            for t in active[:10]:
                reply_parts.append(
                    "  - [{}] {} 运行中 {:.0f}s".format(
                        t.get("id", "?")[:12], t.get("caller", "?"),
                        t.get("elapsed_sec", 0),
                    )
                )
            return ("\n".join(reply_parts), True)
        else:
            try:
                active = tracker.active_tasks()
                matched = [t for t in active if task_id in t.get("id", "")]
                if not matched:
                    return ("未找到匹配的任务 ID: {}".format(task_id), True)
                for t in matched:
                    tracker.cancel_task(t["id"])
                return ("已请求终止 {} 个任务。".format(len(matched)), True)
            except Exception as e:
                return ("终止任务失败: {}".format(e), True)

    if matched_cmd == "hermes_restart":
        return (
            "Hermes 作为 CLI 工具无法从系统内重启。\n"
            "请登录服务器执行:\n"
            "```bash\nps aux | grep hermes\npkill -f hermes\n```\n"
            "Hermes 每次调用都是新进程，通常不需要手动重启。",
            True,
        )

    if matched_cmd == "unsupported_send":
        return (
            "**不支持直接向单个用户发送消息**\n\n"
            "企业微信智能机器人只能在用户主动发消息后回复，无法主动推送。\n\n"
            "替代方案:\n"
            "1. 使用群机器人 Webhook 向群聊发送通知\n"
            "2. 让目标用户先向机器人发消息，然后回复他",
            True,
        )

    if matched_cmd == "_check_send_pattern":
        import re as _re
        m = _re.match(r"给(.+?)发送(.+)", text)
        if m:
            target = m.group(1).strip()
            content = m.group(2).strip()
            return (
                "**无法向「{}」直接发送消息**\n\n"
                "内容: {}\n\n"
                "企业微信智能机器人无法主动推送消息。\n\n"
                "建议:\n"
                "1. 让「{}」先向机器人发一条消息，然后你再回复他\n"
                "2. 直接复制内容发给对方".format(target, content, target),
                True,
            )
        return ("", False)

    if matched_cmd == "list_users":
        from app.models.user import User as _U
        users = session.exec(select(_U).order_by(_U.id)).all()
        if not users:
            return ("当前系统没有注册用户。", True)
        lines = ["**注册用户列表**\n"]
        for u in users:
            active = "活跃" if u.is_active else "禁用"
            lines.append(
                "  [{}] {} ({}) {}".format(
                    u.id, u.full_name or u.username,
                    u.role.value if u.role else "?", active,
                )
            )
        return ("\n".join(lines), True)

    if matched_cmd == "search_user":
        from app.models.user import User as _U
        kw = text.replace("查看用户", "").replace("搜索用户", "").strip()
        if not kw:
            return ("请提供用户名或ID，如：查看用户 张三", True)
        users = session.exec(
            select(_U).where((_U.username.contains(kw)) | (_U.full_name.contains(kw)))
        ).all()
        if not users:
            try:
                uid = int(kw)
                u = session.get(_U, uid)
                if u:
                    users = [u]
            except ValueError:
                pass
        if not users:
            return ("未找到匹配 '{}' 的用户".format(kw), True)
        lines = ["**搜索 '{}' 结果:**\n".format(kw)]
        for u in users[:10]:
            role = u.role.value if u.role else "?"
            lines.append(
                "  [{}] {} | {} | {}".format(
                    u.id, u.full_name or u.username, role, u.email or "",
                )
            )
        return ("\n".join(lines), True)

    if matched_cmd == "list_agents":
        from app.models.agent import Agent as _A
        agents = session.exec(select(_A).order_by(_A.id)).all()
        if not agents:
            return ("当前没有注册的 Agent。", True)
        lines = ["**Agent 列表**\n"]
        for a in agents:
            active = "启用" if a.is_active else "禁用"
            lines.append(
                "  [{}] {} -> {} | MCP: {} {}".format(
                    a.id, a.name, a.agent_key or "?", a.bound_mcp, active,
                )
            )
        return ("\n".join(lines), True)

    if matched_cmd == "list_bindings":
        from app.models.wecom import WeComBinding as _WB
        from app.models.user import User as _UB
        bindings = session.exec(
            select(_WB).where(_WB.is_active == True).order_by(_WB.last_active.desc())
        ).all()
        if not bindings:
            return ("当前没有活跃的企微绑定用户。", True)
        lines = ["**企微绑定用户 ({} 人)**\n".format(len(bindings))]
        for b in bindings[:20]:
            u = session.get(_UB, b.system_user_id)
            uname = u.username if u else "?"
            p = {"high": "高", "normal": "中", "low": "低"}.get(b.priority, "")
            lines.append(
                "  [{}] {} ({}) | {} | {}/{}条".format(
                    b.id, b.wecom_name or b.wecom_user_id, uname, p,
                    b.messages_today, b.daily_limit,
                )
            )
        return ("\n".join(lines), True)

    if matched_cmd == "kb_stats":
        from app.models.knowledge import KnowledgeItem as _KI
        items = session.exec(select(_KI)).all()
        total = len(items)
        by_cat = {}
        for item in items:
            cat = item.category or "未分类"
            by_cat[cat] = by_cat.get(cat, 0) + 1
        lines = ["**知识库统计 (共 {} 条)**\n".format(total)]
        for cat, count in sorted(by_cat.items(), key=lambda x: -x[1]):
            lines.append("  {}: {} 条".format(cat, count))
        return ("\n".join(lines), True)

    if matched_cmd == "send_group_notify":
        content = text
        for prefix in ["群通知:", "群通知：", "发送群通知:", "发送群通知：", "群消息:", "群消息："]:
            if content.startswith(prefix):
                content = content[len(prefix):].strip()
                break
        else:
            parts = text.split(None, 1)
            content = parts[1] if len(parts) > 1 else ""
        if not content:
            return ("请提供通知内容，如：群通知: 明天下午3点开会", True)
        try:
            from app.services.wecom_bot_service import send_text
            result = send_text(session, content)
            if result.get("errcode") == 0:
                return ("群通知已发送:\n{}".format(content[:500]), True)
            return ("发送失败: {}".format(result.get("errmsg", "未知错误")), True)
        except Exception as e:
            return ("发送异常: {}".format(e), True)

    if matched_cmd == "token_stats":
        try:
            from app.services.token_usage_service import build_admin_token_dashboard
            dash = build_admin_token_dashboard(session, admin_user)
            lines = ["**Token 流量统计**\n"]
            lines.append("系统累计消耗: {:,} Token".format(dash["system_total_used_tokens"]))
            lines.append("系统累计成本: {:.2f} 元".format(dash["system_total_spent_amount"]))
            lines.append(
                "管理用户数: {} (活跃: {})".format(
                    dash["managed_user_count"], dash["active_user_count"],
                )
            )
            return ("\n".join(lines), True)
        except Exception as e:
            return ("获取 Token 统计失败: {}".format(e), True)

    if matched_cmd == "daily_usage":
        try:
            from app.models.wecom import WeComBinding as _WB
            from app.models.token_usage import TokenTransaction, TokenTransactionType
            from datetime import date as _date, datetime as _dt
            today = _date.today()
            today_start = _dt.combine(today, _dt.min.time())
            bindings = session.exec(select(_WB).where(_WB.is_active == True)).all()
            total_msgs = sum(b.messages_today for b in bindings)
            txs = session.exec(
                select(TokenTransaction).where(
                    TokenTransaction.transaction_type == TokenTransactionType.USAGE,
                    TokenTransaction.created_at >= today_start,
                )
            ).all()
            total_tokens = sum(t.total_tokens for t in txs)
            total_cost = round(sum(t.amount for t in txs), 4)
            last_tx = session.exec(
                select(TokenTransaction).order_by(TokenTransaction.created_at.desc())
            ).first()
            lines = ["**用量统计**\n"]
            lines.append("企微消息: {} 条 ({} 人)".format(total_msgs, len(bindings)))
            lines.append(
                "今日 AI Token: {:,} Token | 成本 {:.2f} 元".format(total_tokens, total_cost)
            )
            if last_tx:
                lines.append("最后记录: {}".format(last_tx.created_at.strftime("%H:%M:%S")))
            if total_tokens == 0 and len(txs) == 0:
                lines.append("Token 在每次 Hermes 回复后同步记录，等回复完成后即可查看。")
            return ("\n".join(lines), True)
        except Exception as e:
            return ("获取今日用量失败: {}".format(e), True)

    return ("", False)


def unified_system_control(session, admin_user, message):
    """管理员系统控制入口（向后兼容 hermes_bridge.system_control）。"""
    reply, handled = handle_admin_command(session, admin_user, message)
    if handled:
        return reply
    return unified_hermes_chat(
        session=session,
        user=admin_user,
        message=message,
            agent_key="knowledge_consultant",
        timeout=240,
        system_prompt_extra="管理台模式：回复简洁、表格优先。你有权查询和操作系统数据。",
    )


# ── Token 记录 / 文件保存 / 对话保存 ──


def _safe_record_token(session, user, prompt, reply, agent_key, feishu_user_tag=""):
    """同步记录 Token 用量。"""
    from app.services.token_usage_service import (
        estimate_tokens, get_hermes_token_coefficient,
        record_token_usage, is_admin,
    )
    try:
        base_input = estimate_tokens(prompt)
        base_output = estimate_tokens(reply)
        coeff = get_hermes_token_coefficient(session)
        input_tokens = int(base_input * coeff)
        output_tokens = int(base_output * coeff)
        total_tokens = input_tokens + output_tokens
        if total_tokens <= 0:
            return
        description = "Hermes {}".format(agent_key)
        if feishu_user_tag:
            description += " | uid:{}".format(feishu_user_tag)
        record_token_usage(
            session=session, user=user,
            input_tokens=input_tokens, output_tokens=output_tokens,
            description=description,
        )
        admin_flag = "(admin)" if is_admin(user) else ""
        logger.info(
            "Token recorded %s | user=%s agent=%s tokens=%d",
            admin_flag, user.username, agent_key, total_tokens,
        )
    except Exception as e:
        err_msg = str(e.detail) if hasattr(e, "detail") else str(e)[:200]
        logger.error("Token FAILED | user=%s agent=%s err=%s", user.username, agent_key, err_msg)


def _auto_save_generated_file(session, user, msg, reply, agent_key):
    """Hermes 回复自动保存到「我的文件」。"""
    import re as _re
    try:
        from app.models.generated_file import GeneratedFile
        is_file = False
        generated_path = None
        generated_format = None
        file_match = _re.search(r"FILE_WRITTEN:\s*(.+)", reply)
        if file_match:
            file_path = file_match.group(1).strip()
            import os as _os
            if _os.path.isfile(file_path):
                is_file = True
                generated_path = file_path
                ext = _os.path.splitext(file_path)[1].lower().lstrip(".")
                generated_format = ext
        if not is_file:
            FILE_KW = [
                "会议纪要", "会议记录", "纪要", "报告", "月报", "周报",
                "公函", "通知", "总结报告", "规划大纲", "方案", "可行性",
                "纪要如下", "会议议定", "会议强调", "会议决定",
                "一、", "二、", "三、", "四、", "五、",
                "第一章", "第二章", "落款", "日期", "署名",
                "会议时间", "会议地点", "参会人员", "主持人", "记录人",
                "工作总结", "工作计划", "进展情况", "存在问题", "下步计划",
            ]
            kw_hits = sum(1 for kw in FILE_KW if kw in reply)
            is_file = len(reply) >= 200 and kw_hits >= 2
        if not is_file:
            return
        title = msg[:80].replace("\n", " ").strip()
        for prefix in ["请", "帮我", "帮我用", "帮我写", "请结合", "根据", "按照", "生成"]:
            if title.startswith(prefix):
                title = title[len(prefix):].strip()
        if len(title) > 60:
            title = title[:57] + "..."
        if not title:
            title = "AI 生成文档"
        gf = GeneratedFile(
            user_id=user.id, title=title, content_text=reply,
            source_module="hermes_file" if generated_path else "hermes",
            generated_path=generated_path, generated_format=generated_format,
        )
        session.add(gf)
        session.commit()
        session.refresh(gf)
        logger.info("GeneratedFile saved | user=%s id=%d title=%s", user.username, gf.id, title[:40])
    except Exception as e:
        logger.error("auto_save_generated_file FAILED | user=%s error=%s", user.username, str(e)[:200])


def _save_conversation(user_id, username, channel, agent_key, msg, reply):
    """保存对话记录（供 MCP get_conversation_history 查询）。"""
    try:
        from app.database import engine
        with Session(engine) as s:
            s.add(HermesConversation(
                user_id=user_id, username=username, channel=channel,
                agent_key=agent_key, user_message=msg, hermes_reply=reply,
            ))
            s.commit()
    except Exception:
        logger.debug("Conversation save failed", exc_info=True)


def _learn_and_tick(user_id, binding_id, msg, reply):
    """异步：图案匹配偏好学习 + persona skill 计数（轻量 fallback）。

    主力由 Hermes 通过 MCP save_user_memory 工具完成。
    """
    try:
        from app.database import engine
        with Session(engine) as s:
            patterns = [
                (r"简短|简洁|一句话", "reply_style", "brief"),
                (r"详细|具体|多说", "reply_style", "detailed"),
                (r"中文|不要英文", "language", "chinese"),
                (r"表格|列表|列", "format", "list"),
                (r"项目|工程|建筑", "domain", "construction"),
            ]
            combined = msg + " " + reply[:500]
            for pat, k, v in patterns:
                if re.search(pat, combined):
                    exist = s.exec(
                        select(HermesMemory).where(
                            HermesMemory.user_id == user_id,
                            HermesMemory.key == k,
                            HermesMemory.value == v,
                        )
                    ).first()
                    if exist:
                        exist.confidence = min(1.0, exist.confidence + 0.1)
                        exist.updated_at = datetime.now()
                        s.add(exist)
                    else:
                        s.add(HermesMemory(user_id=user_id, key=k, value=v, confidence=0.6))
            s.commit()
            persona = s.exec(
                select(HermesPersona).where(HermesPersona.binding_id == binding_id)
            ).first()
            if persona:
                persona.conversation_count_since_skill_update += 1
                s.add(persona)
                s.commit()
    except Exception:
        logger.debug("Learn/tick failed", exc_info=True)
