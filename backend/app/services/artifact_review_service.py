"""Mandatory internal review gate for deliverable-style Agent output."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from sqlmodel import Session

from app.models.user import User


_REVISION_MARKERS = re.compile(
    r"\b(?:REVISE|RESTRUCTURE|FAIL|NEEDS[ _-]?WORK|BLOCK)\b|需(?:要)?修改|不通过|退回",
    re.IGNORECASE,
)


def is_artifact_candidate(
    content: str,
    *,
    title: str = "",
    source_module: str = "",
    generated_path: Optional[str] = None,
) -> bool:
    """Keep everyday Q&A out of the review path while catching deliverables."""
    if generated_path:
        return True
    text = f"{title}\n{content}".lower()
    if source_module in {"wbs", "hermes_file", "file_agent"} and len(content.strip()) >= 80:
        return True
    markers = (
        ".md", ".docx", ".pdf", ".ppt", ".xlsx", "markdown",
        "文件", "文档", "报告", "方案", "纪要", "公文", "交付", "wbs",
        "report", "deliverable", "document", "proposal",
    )
    if any(marker in text for marker in markers) and len(content.strip()) >= 80:
        return True
    return len(content) >= 600 and (
        content.count("\n#") >= 2 or content.count("|") >= 8 or "```" in content
    )


def _run_reviewer(
    *,
    reviewer: str,
    prompt: str,
    user: User,
    session: Session,
) -> str:
    from app.services.lobster_client import call_hermes_agent

    return call_hermes_agent(
        prompt=prompt,
        system_prompt=(
            "这是后台强制审核，不得调用任何写文件、修改数据或对外发送工具。"
            "只审查已提供的成果内容，使用中文给出结论和可操作的改进点。"
        ),
        agent_name=reviewer,
        timeout=120,
        current_user=user,
        session=session,
        usage_description=f"Hermes artifact review | {reviewer}",
    )


def review_artifact(
    session: Session,
    user: User,
    *,
    title: str,
    content: str,
    source_module: str,
    generated_path: Optional[str] = None,
) -> dict[str, Any]:
    """Run both internal reviewers before an artifact is recorded/published.

    The implementation is intentionally fail-visible: even when an internal
    reviewer is temporarily unavailable, the persisted artifact carries a
    ``review_failed`` state and exact reason rather than looking approved.
    """
    excerpt = (content or "").strip()[:12000]
    context = (
        f"成果标题：{title}\n来源Agent/模块：{source_module or 'unknown'}\n"
        f"文件路径：{generated_path or '文本成果'}\n\n"
        f"待审成果：\n{excerpt}"
    )
    risk_prompt = (
        "请作为风险分析师审核下列待交付成果。识别技术、合规、数据、"
        "项目管理与表述风险；给出风险等级及必须修正项。"
        "首行必须为 RISK_VERDICT: PASS 或 RISK_VERDICT: REVISE。\n\n" + context
    )
    quality_prompt = (
        "请作为质量审核师审核下列待交付成果。检查完整性、事实一致性、"
        "结构、格式、可直接使用性以及是否覆盖请求。"
        "首行必须为 VERDICT: PASS、VERDICT: REVISE 或 VERDICT: RESTRUCTURE。\n\n" + context
    )

    try:
        risk_review = _run_reviewer(
            reviewer="risk_analyst", prompt=risk_prompt, user=user, session=session,
        )
    except Exception as exc:  # Preserve a traceable blocked state.
        risk_review = f"审核调用失败：{str(exc)[:500]}"
    try:
        quality_review = _run_reviewer(
            reviewer="quality_checker", prompt=quality_prompt, user=user, session=session,
        )
    except Exception as exc:  # Preserve a traceable blocked state.
        quality_review = f"审核调用失败：{str(exc)[:500]}"

    reviews = f"{risk_review}\n{quality_review}"
    if "审核调用失败" in reviews:
        status = "review_failed"
    elif _REVISION_MARKERS.search(reviews):
        status = "review_attention"
    else:
        status = "reviewed_passed"
    return {
        "review_status": status,
        "risk_review": risk_review[:6000],
        "quality_review": quality_review[:6000],
        "reviewed_at": datetime.now(),
    }
