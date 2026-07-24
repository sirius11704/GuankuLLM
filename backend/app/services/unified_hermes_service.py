"""
统一 Hermes 调用入口 — 所有 Hermes 调用的唯一通道。

架构（方案 B — Hermes 为主，系统为辅）：
1. 系统只传递用户身份标识 + 用户消息给 Hermes
2. Hermes 通过 MCP 工具自主获取 KB、用户上下文、历史、Agent 角色
3. 系统职责：token 记录、对话保存、文件自动保存、管理指令处理
"""
import json as _json
import logging
import re
import threading
import time as _time
import uuid as _uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlmodel import Session, select

from app.models.user import User
from app.models.wecom import WeComBinding
from app.models.hermes_persona import HermesPersona
from app.models.hermes_memory import HermesMemory, HermesConversation
from app.services.hermes_client import get_hermes_client
from app.services.lobster_client import AGENT_MAP
from app.services.ppt_preview_delivery import finalize_ppt_delivery
from app.core.hermes_scope import issue_execution_scope

logger = logging.getLogger("unified.hermes")

_hermes = get_hermes_client()

# ── 长任务注册表 —— 超时不杀进程，后台等待 ──
_LONG_TASKS: dict = {}           # task_id → {result, popen, start_time, agent_key, user_tag, ...}
_LONG_TASKS_LOCK = threading.Lock()
_COMPLETION_CALLBACKS: dict = {}  # task_id → callable(task_id, reply_text)


def _generate_task_id() -> str:
    return _uuid.uuid4().hex[:8]


def register_completion_callback(task_id: str, callback) -> None:
    """注册长任务完成回调。任务完成后自动调用 callback(task_id, result_text)。"""
    _COMPLETION_CALLBACKS[task_id] = callback


def start_completion_poller(task_id: str) -> None:
    """后台轮询线程 — 等待长任务完成并触发回调。

    完成 → 回调 deliver result
    超时(600s) → 回调 deliver timeout notice to user
    """
    def _poll():
        max_wait = 600  # 最多等 10 分钟
        interval = 5
        waited = 0
        while waited < max_wait:
            _time.sleep(interval)
            waited += interval
            with _LONG_TASKS_LOCK:
                task = _LONG_TASKS.get(task_id)
            if not task:
                return  # 任务已被清理
            if task.get("status") == "done":
                cb = _COMPLETION_CALLBACKS.pop(task_id, None)
                if cb:
                    try:
                        cb(task_id, task["reply"])
                    except Exception as e:
                        logger.error("Long task callback failed: %s", str(e)[:200])
                # 清理
                with _LONG_TASKS_LOCK:
                    _LONG_TASKS.pop(task_id, None)
                return
        # ── 超时 → 触发回调通知用户 ──
        logger.warning("Long task %s timed out after %ds — triggering notification", task_id, max_wait)
        cb = _COMPLETION_CALLBACKS.pop(task_id, None)
        if cb:
            try:
                timeout_msg = (
                    "任务处理超时（超过10分钟），已被系统自动终止。\n\n"
                    "可能原因：\n"
                    "1. 请求内容过长或过于复杂\n"
                    "2. 依赖的外部服务（知识库/DeepSeek API）响应慢\n"
                    "3. 文件过大导致处理超时\n\n"
                    "建议：简化请求后重试，或联系管理员调整超时限制。"
                )
                cb(task_id, timeout_msg)
            except Exception as e:
                logger.error("Long task timeout callback failed: %s", str(e)[:200])
        # 清理
        with _LONG_TASKS_LOCK:
            _LONG_TASKS.pop(task_id, None)

    threading.Thread(target=_poll, daemon=True).start()


def check_long_task(task_id: str) -> dict:
    """查询长任务状态。供进度查询使用。"""
    with _LONG_TASKS_LOCK:
        task = _LONG_TASKS.get(task_id)
    if not task:
        return {"status": "not_found", "reply": ""}
    status = task.get("status", "running")
    elapsed = _time.time() - task.get("start_time", _time.time())
    return {
        "status": status,
        "reply": task.get("reply", ""),
        "elapsed_sec": int(elapsed),
    }


def _register_long_task(
    result,
    session,
    user,
    agent_key,
    channel,
    full_prompt,
    feishu_user_tag="",
    ppt_expected_index=None,
    ppt_delivery_started_at=None,
    governance_session_id=None,
    governance_source_request=None,
) -> str:
    """注册长任务：超时不断进程，后台线程通过 output_queue 等待结果。返回 placeholder 回复。"""
    task_id = _generate_task_id()
    start = _time.time()

    with _LONG_TASKS_LOCK:
        _LONG_TASKS[task_id] = {
            "status": "running",
            "reply": "",
            "start_time": start,
            "agent_key": agent_key,
            "user_tag": feishu_user_tag,
            "user_id": user.id,
        }

    # 后台线程：等待 output_queue（call_extended 的 daemon 收集线程已经在收集了）
    output_q = getattr(result, "_output_queue", None)

    def _wait_and_finish():
        reply = ""
        try:
            # 从 queue 等待收集线程的结果（最多 10 分钟）
            status, stdout_s, stderr_s, rc = output_q.get(timeout=600)
            if stdout_s:
                reply = stdout_s.strip() if isinstance(stdout_s, str) else stdout_s.decode("utf-8", errors="replace").strip()
            logger.info("Long task COLLECTED | task=%s status=%s rc=%s reply_len=%d",
                        task_id, status, rc, len(reply))
        except Exception as e:
            logger.error("Long task QUEUE ERROR | task=%s err=%s", task_id, str(e)[:200])
            reply = "任务处理异常：" + str(e)[:200]

        if ppt_expected_index is not None:
            reply = finalize_ppt_delivery(
                reply,
                expected_index=ppt_expected_index,
                task_started_at=ppt_delivery_started_at,
            )

        # Token 记录
        _safe_record_token(session, user, full_prompt, reply, agent_key, feishu_user_tag)
        # Long-running tasks must pass through the same deliverable gate as
        # immediate replies; otherwise a completed report could bypass the
        # mandatory risk/quality audit merely because it took longer than 90s.
        generated_file = _auto_save_generated_file(
            session, user, governance_source_request or full_prompt, reply, agent_key
        )
        if agent_key == "executive_secretary" and governance_session_id and generated_file is None:
            try:
                from app.services.document_governance_service import SecretaryDocumentWorkflow

                retry_reply = SecretaryDocumentWorkflow.mark_generation_unfulfilled(
                    session, user, governance_session_id
                )
                if retry_reply:
                    reply = retry_reply
            except Exception:
                logger.exception("Document-governance long-task recovery failed | user=%s", user.id)
        # 保存对话
        if channel != "feishu":
            _save_conversation(user.id, user.username, channel, agent_key, full_prompt, reply)
        with _LONG_TASKS_LOCK:
            if task_id in _LONG_TASKS:
                _LONG_TASKS[task_id]["status"] = "done"
                _LONG_TASKS[task_id]["reply"] = reply

    threading.Thread(target=_wait_and_finish, daemon=True).start()

    logger.info("Long task REGISTERED | task=%s agent=%s user=%s", task_id, agent_key, user.username)
    elapsed = int(_time.time() - start)
    return "⏳ 任务仍在处理中（已运行约{}秒），Hermes 正在后台继续工作，请勿中断。\n完成后结果将自动发送给您。\n随时输入「查看进度」查询状态。\n[任务ID: {}]".format(elapsed, task_id)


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
    "【规则——严格遵守】"
    "1.查询/询问→直接如实回答；"
    "2.创建/删除/修改→需用户明确确认；"
    "3.不确定→先问清楚再操作，勿猜测；"
    "4.回复简洁、中文、优先引用知识库给出专业建议；"
    "5.生成文件时，严格遵守下方【文件生成权限】的格式和交付规则；"
    "6.【上下文铁律】你就是你，只用自己的对话历史。"
    "上下文中不包含其他 Agent 的消息——你看不到它们，也不应该假设它们存在。"
    "7.【文件铁律】修改文件时，只能打开用户直接发给你的文件。"
    "禁止读取其他 Agent 生成的文件，禁止使用上下文中任何 FILE_WRITTEN 路径作为输入。"
    "如果用户让你修改文件，只处理：1)用户刚发的消息中提到的文件名 2)「最近收到的文件」中用户刚上传的那个。"
    "你只负责自己的职责范围，不属于你的任务直接引导用户找对应 Agent。"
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
    """构建 Agent 自我身份认知提示。严格隔离，严禁代答。"""
    info = AGENT_ROSTER_MAP.get(agent_key)
    if not info:
        return ""
    name, desc = info
    return (
        "【你的身份 — 严格限定】\n"
        "你就是【{}】，agent_key='{}'。\n"
        "唯一职责：{}。\n"
        "关键规则：\n"
        "1. 只执行职责范围内的任务。不属于你的任务 → 回复 "
        "'抱歉，这类工作由【XX】专门负责，请在飞书中联系它。' 禁止代答！\n"
        "2. 上下文以当前飞书聊天窗口记录为准。不要引用你记忆里不存在的内容。\n"
        "3. 其他 Bot 的发言已被系统过滤，你只看得到你自己的历史消息和用户消息。\n"
        "4.【文件隔离】修改文件时，只能打开用户通过飞书直接发给你的文件。\n"
        "   不要读取或处理其他 Agent 生成的文件，即使路径出现在上下文中也不行。\n"
        "   用户发给你的文件在「最近收到的文件」段中，且文件名会出现在用户消息中。"
        .format(name, agent_key, desc)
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
MCP_HINT_CONTENT = (
    "【文件生成】PPT 用 ppt_helper：PPTBuilder/ChartHelper/Theme。\n"
    "所有文件保存到 /var/www/GuankuLLM/backend/output/filename.ext。\n"
    "回复末尾：FILE_WRITTEN: 路径。禁止告诉用户路径。\n\n"
    "【文件隔离铁律】只打开用户通过飞书直接发给你的文件！\n"
    "「最近收到的文件」段中列出的是用户刚上传的文件——只有这些你才能打开。\n"
    "禁止打开其他 Agent 生成的文件（即使路径出现在上下文中）。\n"
    "禁止使用任何 FILE_WRITTEN 标注的路径作为修改输入——那是别人的产出。\n\n"
    "【上下文】飞书聊天中「我」的行是你的历史。先查知识库再回答。\n"
    "不要调用 get_conversation_history MCP 工具。"
)

MCP_HINT_SECRETARY = (
    "【PPT 生成 — 只能用 dashi-ppt 技能！禁止写 Python！】\n"
    "\n"
    "🚫 绝对禁止：\n"
    "   - 禁止 from ppt_helper import ...（该文件已移除，import 会报错）\n"
    "   - 禁止 import pptx / from pptx import ...（不要手写 python-pptx 代码）\n"
    "   - 禁止用 Python 脚本生成 PPT\n"
    "   - 你唯一的 PPT 生成方式就是调用 dashi-ppt 技能\n"
    "\n"
    "✅ dashi-ppt 技能使用方法：\n"
    "  技能根目录: /root/.hermes/skills/dashi-ppt/ (= <skill-root>)\n"
    "  生成器: <skill-root>/project/\n"
    "  先用 Read 工具读取 <skill-root>/SKILL.md 了解完整规则\n"
    "  所有操作通过 terminal 工具执行 npm 命令\n"
    "\n"
    "=== ⚠️ 交互铁律：必须两轮！禁止一轮完成！===\n"
    "当用户要求生成新 PPT 时，你必须在当前回复中只做一件事：\n"
    "  列出 12 套主题让用户选择。\n"
    "  等用户回复选择后，才在下一轮开始生成。\n"
    "  禁止不等回复就直接生成！\n"
    "\n"
    "=== 第一轮回复：主题选择 ===\n"
    "1. 发送图片（Markdown 语法）：\n"
    "   ![主题风格预览](/root/.hermes/skills/dashi-ppt/assets/skill/theme-style-grid.png)\n"
    "2. 文字列出 12 套主题（含适用场景）：\n"
    "   theme01 轻拟态风 — 产品介绍/企业汇报 | 创业团队/产品经理\n"
    "   theme02 炫光紫绿风 — 科技发布会/AI/自动驾驶 | 科技公司创始人\n"
    "   theme03 深浅代码风 — 技术方案/开发者大会 | 工程师/技术管理者\n"
    "   theme04 玻璃糖果风 — 年轻化品牌/消费产品 | 品牌团队/设计师\n"
    "   theme05 色谱图表风 — 数据报告/市场分析 | 数据分析师/咨询顾问\n"
    "   theme06 深色图谱风 — 高密度数据展示/战略分析 | 战略团队/投资人\n"
    "   theme07 冷白调研风 — 调研报告/白皮书 | 研究机构/咨询团队\n"
    "   theme08 黑金实验风 — 高端发布/品牌提案 | 高端品牌/创意总监\n"
    "   theme09 深蓝杂志风 — 品牌故事/人物访谈 | 公关团队/媒体编辑\n"
    "   theme10 金色指数风 — 金融数据/投资报告 | 投资机构/金融分析师\n"
    "   theme11 高能增长风 — 增长复盘/商业计划 | 创业者/增长团队\n"
    "   theme12 声波霓虹风 — 音乐娱乐/潮流活动 | 娱乐品牌/活动策划\n"
    "3. 提问：请选择主题（theme01~theme12），需要图片/视频素材吗？\n"
    "4. 例外：用户说\"你来定\"/\"不用问\"时，选 theme05 直接进入第二轮。\n"
    "\n"
    "=== 第二轮：执行生成（收到用户选择后）===\n"
    "用 terminal 工具依次执行：\n"
    "1. npm --prefix /root/.hermes/skills/dashi-ppt/project run layout:query -- --theme <t> --role cover --limit 5\n"
    "2. npm --prefix /root/.hermes/skills/dashi-ppt/project run layout:query -- --theme <t> --role content --limit 8\n"
    "3. 编写 goal.json → npm run props:safe -- --goal goal.json --write\n"
    "4. npm run render:goal -- goal.json output/<name>/ppt/index.html\n"
    "5. 发布独立临时预览（禁止启动/杀死 5200 端口）：python /var/www/GuankuLLM/backend/app/services/ppt_preview_manager.py publish --source output/<name>/ppt\n"
    "6. 从命令输出读取 PREVIEW_URL，并回复用户完整链接：**https://guankullm.top<PREVIEW_URL>**。\n"
    "   每次生成必须重新发布；链接为独立随机地址，30 分钟后自动失效，用户可在线编辑后导出 PPTX。\n"
    "【交付闸门（不可跳过）】只有 terminal 已成功输出 PREVIEW_URL 时，才能说“PPT 已完成”或给出预览链接。\n"
    "严禁回复 http://127.0.0.1、任何 :5200 地址、固定 https://guankullm.top/ppt/ 地址或未带随机令牌的 /ppt/ 地址。\n"
    "若发布命令失败，必须明确报告发布失败及错误，禁止伪造或复用任何旧链接。\n"
    "7. 需要 PPTX 文件：npm run export:pptx -- output/<name>/ppt /var/www/GuankuLLM/backend/<文件名>.pptx\n"
    "   将生成的 .pptx 文件路径告知用户下载。\n"
    "\n"
    "⚠️ 再次强调：不要写 Python 代码生成 PPT！用 terminal 执行 npm 命令！\n"
    "上下文：飞书聊天中'我'的是你的历史。"
)

# Replace the legacy two-round/link-based secretary hint above.  Keeping the
# assignment here makes the effective runtime prompt unambiguous even for
# deployments that still carry the historical text for audit purposes.
# Replace the historical generic file hint.  It claimed every agent could
# create arbitrary files, which is incompatible with document governance.
MCP_HINT_CONTENT = (
    "【非执行秘书交付规则】如需生成文件，只能写入 .md；完成后在回复末尾单独一行标注 FILE_WRITTEN: <绝对路径>，"
    "系统会自动将 .md 文件发送给对话中的用户。"
    "公文或正式文书必须交付 Markdown 草稿并提示转发给执行秘书。\n"
    "【文件隔离】只可打开用户在当前会话直接提供的文件，禁止读取其他 Agent 的产出。"
)

MCP_HINT_SECRETARY = (
    "【执行秘书 PPT 生成】使用 /root/.hermes/skills/dashi-ppt/ 和其 project 运行时。\n"
    "收到 PPT 请求后，若用户尚未指定主题，必须先展示 theme01-theme12 主题菜单并等待用户选择，不得开始生成。\n"
    "用户选定主题后才开始生成；若用户在首次请求中已明确指定主题，可直接生成。\n"
    "必须使用本次系统指定的绝对 goal.json 与 index.html 路径。\n"
    "先运行 goal:scaffold，填充 slides（禁止旧版 pages），再依次通过 props:safe、"
    "validate:goal-spec、render:goal、validate:swiss、validate:goal-copy。\n"
    "禁止启动预览服务器，禁止发布或回复任何链接、IP、端口，禁止询问是否导出 PPTX。\n"
    "HTML 页面自带生成 PPT 功能；最终仅回复任务完成并用 FILE_WRITTEN 标注 index.html。\n"
)

PPT_THEME_CHOICE_RULES = (
    "\n\n【PPT 第一阶段：仅选择主题——最高优先级】\n"
    "用户尚未指定主题。本轮只能询问用户选择 theme01-theme12 中的一个主题，不得运行任何生成命令，不得创建 HTML。\n"
    "请列出12个主题编号与名称，并询问是否需要图片/视频素材。等待用户回复后再制作。\n"
)

PPT_GENERATION_RULES = (
    "\n\n【PPT 第二阶段：生成与交付——最高优先级】\n"
    "1. 用户已经选定主题，立即按所选主题生成，不要再次询问主题或是否生成。\n"
    "2. 禁止启动 preview:start，禁止回复任何 http/https 链接或 IP 地址。\n"
    "3. 必须使用系统为本次请求指定的绝对 goal.json 和 index.html 路径，不得改到 output/ 相对目录。\n"
    "4. 必须先执行 goal:scaffold 创建当前版本 goal schema，再填写 scaffold 产生的 slides；严禁使用旧版 pages 字段。\n"
    "5. 完成 props:safe、validate:goal-spec、validate:swiss、validate:goal-copy，且每条命令退出码均为 0 后，回复只能是：任务已完成！以及 FILE_WRITTEN: <指定 index.html 绝对路径>。\n"
    "6. 不要询问是否导出 PPTX；HTML 页面自身已有生成 PPT 功能。\n"
)

MCP_HINT_ORCHESTRATOR = (
    "你是协调中枢/管理员。专注任务分解调度。先查知识库再回答。"
)

MCP_HINT = MCP_HINT_CONTENT

NON_SECRETARY_FILE_POLICY = (
    "【文件生成权限（最高优先级）】你不是执行秘书。你只能生成 Markdown（.md）文件；"
    "严禁生成或声称生成 doc、docx、xls、xlsx、ppt、pptx、html、pdf 等文件。\n"
    "若用户要求公文、红头文件、通知、函件或其他正式文书：先生成内容完整的 .md 文件，"
    "并明确提醒用户：如需公文格式，请将该 md 文件转发给执行秘书，由执行秘书按文号和格式库生成。\n"
    "生成的 .md 文件完成后，在回复末尾单独一行标注 FILE_WRITTEN: <绝对路径>，"
    "系统会自动将文件发送给对话中的用户。回复正文中不要提及路径。\n"
    "不要使用其他 Agent 的文件作为输入。"
)

SECRETARY_FILE_POLICY = (
    "【执行秘书文件权限（最高优先级）】只有你可以交付 doc、docx、xls、xlsx 文件；"
    "PPT 只能按 dashi-ppt skill 生成 HTML 的 index.html。不得交付 pptx 或其他格式。\n"
    "任何正式公文必须服从系统注入的文号和格式库要求；未经系统明确授权不得自行编造红头、文号或格式。"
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
    effective_message = message
    governance_generation_session_id = None
    governance_source_request = message
    # A formal document is a governed workflow, not a best-effort prompt.
    # Keep the questions deterministic so the secretary cannot skip number
    # selection or invent an unauthorized document number.
    if agent_key == "executive_secretary" and channel != "admin":
        try:
            from app.services.document_governance_service import SecretaryDocumentWorkflow

            governance = SecretaryDocumentWorkflow.preflight(session, user, message, project_id)
            if governance and governance.get("reply"):
                reply = governance["reply"]
                if not skip_persistence:
                    _save_conversation(user.id, user.username, channel, agent_key, message, reply)
                return reply
            if governance and governance.get("generation"):
                effective_message = governance["generation"]["message"]
                governance_generation_session_id = governance["generation"].get("session_id")
                governance_source_request = governance["generation"].get("source_request") or message
        except Exception:
            logger.exception("Document-governance preflight failed | user=%s", user.id)
            return "公文文号流程暂时不可用，请稍后重试或联系管理员。"
    ppt_intent = agent_key == "executive_secretary" and bool(
        re.search(r"(?i)ppt|powerpoint|演示文稿|幻灯片", message)
    )
    theme_selected = bool(
        re.search(r"(?i)theme\s*(?:0[1-9]|1[0-2])|主题\s*(?:0?[1-9]|1[0-2])", message)
        or re.fullmatch(r"\s*(?:0?[1-9]|1[0-2])\s*", message)
    )
    delegated_theme = bool(re.search(r"都?你来定|你决定|不用问|直接开始|直接做", message))
    ppt_history_context = bool(re.search(r"(?i)ppt|powerpoint|演示文稿|幻灯片|theme0[1-9]|theme1[0-2]", feishu_history[-8000:]))
    ppt_request = ppt_intent or (
        agent_key == "executive_secretary"
        and ppt_history_context
        and (theme_selected or delegated_theme)
    )
    ppt_generate_now = ppt_request and (theme_selected or delegated_theme)
    ppt_expected_index = None
    ppt_delivery_started_at = None
    if ppt_generate_now:
        request_id = _uuid.uuid4().hex[:12]
        request_root = Path("/var/www/GuankuLLM/backend/output") / f"ppt_{user.id}_{request_id}"
        ppt_expected_index = request_root / "ppt" / "index.html"
        ppt_delivery_started_at = _time.time()

    scope_token = issue_execution_scope(user.id, agent_key)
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

    # Project data is never delegated to the model as an unrestricted search.
    # This is the authoritative accessible-project snapshot for this request.
    try:
        from app.models.project import Project
        from app.services.agent_service import get_accessible_project_ids

        permitted_ids = get_accessible_project_ids(user, session)
        project_query = select(Project)
        if permitted_ids is not None:
            project_query = project_query.where(Project.id.in_(permitted_ids))
        permitted_projects = session.exec(project_query).all()
        project_lines = ["【本次请求的数据范围】"]
        if permitted_projects:
            project_lines.append("当前用户可访问的项目：" + "；".join(
                "[{}] {}（{}）".format(p.id, p.name, p.status) for p in permitted_projects
            ))
            if len(permitted_projects) > 1:
                project_lines.append("涉及项目资料、周报、日报、WBS、成本或风险时，用户未明确项目名称或 ID 前，必须先询问要处理哪一个项目。")
        else:
            project_lines.append("当前用户没有可访问项目；不得查询或引用任何项目资料。")
        project_lines.append(
            "调用 search_knowledge、get_user_context、get_project_context、记忆、对话或协作任务工具时，"
            "必须携带 scope_token='{}'。该令牌限定为当前用户和当前 Agent，禁止替换用户 ID、Agent 或猜测其他项目。".format(scope_token)
        )
        context_parts.append("\n".join(project_lines))
    except Exception:
        logger.exception("Failed to build Hermes data scope | user=%s", user.id)
        context_parts.append("【本次请求的数据范围】项目范围暂不可用；不得查询项目资料。")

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

    # MCP 提示 — 按 Agent 类型分发
    if channel != "admin":
        if agent_key == "executive_secretary":
            context_parts.append(SECRETARY_FILE_POLICY)
            context_parts.append(MCP_HINT_SECRETARY)
            if ppt_request and not ppt_generate_now:
                context_parts.append(PPT_THEME_CHOICE_RULES)
            elif ppt_generate_now:
                context_parts.append(PPT_GENERATION_RULES)
            if ppt_expected_index is not None:
                context_parts.append(
                    "【本次 PPT 唯一输出路径——必须原样使用】\n"
                    f"goal.json: {ppt_expected_index.parent.parent / 'goal.json'}\n"
                    f"index.html: {ppt_expected_index}\n"
                    f"最终 FILE_WRITTEN: {ppt_expected_index}"
                )
        elif agent_key == "orchestrator":
            context_parts.append(NON_SECRETARY_FILE_POLICY)
            context_parts.append(MCP_HINT_ORCHESTRATOR)
        else:
            context_parts.append(NON_SECRETARY_FILE_POLICY)
            context_parts.append(MCP_HINT_CONTENT)

    # 附加系统提示
    if system_prompt_extra:
        context_parts.append("【附加指引】{}".format(system_prompt_extra))

    # 飞书聊天历史 — 这是 Agent 的【唯一上下文来源】
    if feishu_history:
        context_parts.append(
            "【你的上下文——唯一的对话历史来源，必须以此为基准！】\n"
            "以下是本飞书聊天窗口中你和用户的真实对话记录。\n"
            "标注为'我'的是你之前的回复，标注为'用户'的是用户消息，\n"
            "标注为'Bot[xxx]'的是其他 Agent 的消息（不是你的！禁止引用！）。\n\n"
            + feishu_history
        )

    # 操作规则
    if channel == "admin":
        context_parts.append(
            "【规则】这是管理指令。你无权执行系统级操作（如发消息、改配置）。"
            "请简洁告诉用户此操作是否可行及替代方案。不要使用任何工具。回复不超过200字。"
        )
    else:
        context_parts.append(COMPACT_RULES)

    # ── 2. 组装 prompt ──
    # 用户消息截断保护：防止超大消息撑爆上下文
    MAX_MESSAGE_CHARS = 50000  # ~12.5K tokens，远在 DeepSeek 128K 限制内

    full_prompt = "\n".join(context_parts)
    if len(effective_message) > MAX_MESSAGE_CHARS:
        truncated = effective_message[:MAX_MESSAGE_CHARS]
        logger.warning(
            "Message truncated | original=%d chars → %d chars | user=%s agent=%s",
            len(effective_message), MAX_MESSAGE_CHARS, user.username, agent_key,
        )
        full_prompt += "\n\n【用户消息（内容过长，已截断前{}字）】\n{}".format(
            MAX_MESSAGE_CHARS, truncated)
        full_prompt += "\n\n[系统提示：以上用户消息因过长已截断，请基于已有内容分析回复]"
    else:
        full_prompt += "\n\n【用户消息】\n{}".format(effective_message)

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
        log_context={
            "caller": user.full_name or user.username,
            "username": user.username,
            "system_user_id": user.id,
            "agent_key": agent_key,
            "channel": channel,
        },
    )

    # ── 4. 提取回复 ──
    if result.ok and result.stdout.strip():
        reply = result.stdout.strip()
    elif result.pending and result.popen_handle is not None:
        # 长任务：注册到后台，返回 placeholder，不杀进程！
        logger.warning("Unified Hermes chat PENDING | user=%s agent=%s", user.username, agent_key)
        reply = _register_long_task(
            result, session, user, agent_key, channel, full_prompt,
            feishu_user_tag=feishu_user_tag,
            ppt_expected_index=ppt_expected_index,
            ppt_delivery_started_at=ppt_delivery_started_at,
            governance_session_id=governance_generation_session_id,
            governance_source_request=governance_source_request,
        )
    elif result.error_type == "not_found":
        reply = "AI 引擎未启动，请联系管理员。"
    else:
        reply = "AI 引擎处理异常（{}），请稍后重试。".format(result.error_type or "未知错误")

    if ppt_expected_index is not None and not result.pending:
        reply = finalize_ppt_delivery(
            reply,
            expected_index=ppt_expected_index,
            task_started_at=ppt_delivery_started_at,
        )

    logger.info("Unified Hermes chat DONE | user=%s reply_len=%d", user.username, len(reply))

    # ── 5. Token 记录（系统职责） ──
    _safe_record_token(session, user, full_prompt, reply, agent_key, feishu_user_tag)

    # ── 6. 文件自动保存 ──
    if not skip_persistence:
        generated_file = _auto_save_generated_file(
            session, user, governance_source_request, reply, agent_key
        )
        if (
            agent_key == "executive_secretary"
            and governance_generation_session_id
            and not result.pending
            and generated_file is None
        ):
            try:
                from app.services.document_governance_service import SecretaryDocumentWorkflow

                retry_reply = SecretaryDocumentWorkflow.mark_generation_unfulfilled(
                    session, user, governance_generation_session_id
                )
                if retry_reply:
                    reply = retry_reply
            except Exception:
                logger.exception("Document-governance generation recovery failed | user=%s", user.id)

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
    """Persist only governed executive-secretary file deliveries."""
    import re as _re
    try:
        from app.services.generated_file_service import GeneratedFileService
        if agent_key != "executive_secretary":
            return None
        file_match = _re.search(r"(?m)^\s*FILE_WRITTEN:\s*([^\s\r\n,。，]+)", reply or "")
        if not file_match:
            return None
        generated_path = file_match.group(1).strip("`").rstrip("。，,.")
        import os as _os
        if not _os.path.isfile(generated_path):
            return None
        gf = GeneratedFileService.auto_save(
            user_id=user.id,
            title=_os.path.basename(generated_path),
            content_text="",
            source_module="executive_secretary_delivery",
            generated_path=generated_path,
            generated_format=_os.path.splitext(generated_path)[1].lower().lstrip("."),
            agent_key=agent_key,
        )
        if gf:
            from app.services.document_governance_service import SecretaryDocumentWorkflow

            SecretaryDocumentWorkflow.register_delivery(session, user, gf, reply)
            logger.info(
                "GeneratedFile reviewed and saved | user=%s id=%d status=%s title=%s",
                user.username, gf.id, gf.review_status, gf.title[:40],
            )
        return gf
    except Exception as e:
        logger.error("auto_save_generated_file FAILED | user=%s error=%s", user.username, str(e)[:200])
        return None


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
