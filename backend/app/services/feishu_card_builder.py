"""
feishu_card_builder.py — 飞书卡片 JSON 渲染引擎

Phase 1 交付物。作为所有卡片生成的唯一入口，确保样式统一。
不直接调用飞书 API（发送逻辑由 FeishuReportEngine / feishu_event_handler 负责）。

参见: docs/feishu-integration-guide.md Task 1.1
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Dict, List, Union


class FeishuCardBuilder:
    """飞书卡片 JSON 2.0 渲染引擎。

    提供预设模板和通用构建方法。
    所有报表卡片由此类生成，确保 header 颜色、布局、按钮风格统一。
    """

    HEADER_BLUE = "blue"
    HEADER_RED = "red"
    HEADER_ORANGE = "orange"
    HEADER_GREEN = "green"
    HEADER_PURPLE = "purple"

    TEMPLATES: dict[str, str] = {
        "daily_report": "_build_daily_report",
        "weekly_report": "_build_weekly_report",
        "alert": "_build_alert",
        "token_usage": "_build_token_usage",
        "project_summary": "_build_project_summary",
        "knowledge_hotlist": "_build_knowledge_hotlist",
    }

    # ── 公共 API ──

    @classmethod
    def build_card(
        cls,
        template: str,
        data: dict[str, Any],
        *,
        title: str = "",
        header_color: str = "blue",
        web_detail_url: str = "",
    ) -> dict[str, Any]:
        """构建飞书卡片 JSON。

        Args:
            template: 模板名，必须为 TEMPLATES 中的 key。
            data: 报表数据 dict。
            title: 卡片标题。
            header_color: blue/red/orange/green/purple。
            web_detail_url: 「查看详情」按钮跳转链接。

        Returns:
            飞书 Card JSON 2.0 dict。
        """
        method_name = cls.TEMPLATES.get(template)
        if method_name is None:
            raise ValueError(
                f"Unknown template '{template}'. Available: {list(cls.TEMPLATES)}"
            )
        builder = getattr(cls, method_name)
        card = builder(data, title=title, color=header_color, url=web_detail_url)
        if "config" not in card:
            card["config"] = {"wide_screen_mode": True}
        return card

    @staticmethod
    def build_post_message(
        title: str,
        sections: list[dict[str, str]],
        lang: str = "zh_cn",
    ) -> dict[str, Any]:
        """构建飞书富文本 (post) 消息 content JSON。

        Args:
            title: 消息标题。
            sections: 段落列表 [{"heading": "...", "content": "..."}]。
            lang: 语言代码。

        Returns:
            飞书 post 消息 content JSON dict。
        """
        paragraphs: list[list[dict[str, Any]]] = []
        for sec in sections:
            heading = (sec.get("heading") or "").strip()
            content = (sec.get("content") or "").strip()
            group: list[dict[str, Any]] = []
            if heading:
                group.append({"tag": "text", "text": heading})
            if content:
                if heading:
                    group.append({"tag": "text", "text": "\n"})
                group.append({"tag": "text", "text": content})
            if group:
                paragraphs.append(group)

        return {lang: {"title": title, "content": paragraphs}}

    # ── 内部模板方法 ──

    @classmethod
    def _build_daily_report(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        """日报卡片。

        data.stats: {total_queries, active_users, new_items, total_tokens}
        data.hot_items: [{title, type, hits}]
        """
        title_text = title or f"📊 GuankuLLM 日报 — {data.get('date', date.today().isoformat())}"
        stats = data.get("stats", {})
        elements: list[dict[str, Any]] = []

        elements.append({
            "tag": "column_set", "flex_mode": "bisect",
            "columns": [
                cls._kpi("📈 今日查询", f"{stats.get('total_queries', 0):,} 次"),
                cls._kpi("👥 活跃用户", f"{stats.get('active_users', 0)} 人"),
                cls._kpi("➕ 新增条目", f"{stats.get('new_items', 0)} 条"),
                cls._kpi("🪙 Token", f"{stats.get('total_tokens', 0):,}"),
            ],
        })

        hot = data.get("hot_items", [])
        if hot:
            elements.append({"tag": "hr"})
            parts = [f"{item.get('title', '?')}({item.get('hits', 0)})" for item in hot[:5]]
            elements.append({
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": "🔥 Top5: " + " · ".join(parts)}],
            })

        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": color, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    @classmethod
    def _build_weekly_report(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        """周报卡片。

        data.stats: {total_queries, active_users, new_items, total_tokens}
        data.wow_change: {queries_pct, users_pct, items_pct, tokens_pct}
        """
        title_text = title or f"📊 GuankuLLM 周报"
        stats = data.get("stats", {})
        wow = data.get("wow_change", {})
        elements: list[dict[str, Any]] = []

        elements.append({
            "tag": "column_set", "flex_mode": "bisect",
            "columns": [
                cls._kpi("📈 本周查询", f"{stats.get('total_queries', 0):,} 次", wow.get("queries_pct")),
                cls._kpi("👥 活跃用户", f"{stats.get('active_users', 0)} 人", wow.get("users_pct")),
                cls._kpi("➕ 新增条目", f"{stats.get('new_items', 0)} 条", wow.get("items_pct")),
                cls._kpi("🪙 Token", f"{stats.get('total_tokens', 0):,}", wow.get("tokens_pct")),
            ],
        })

        projects = data.get("project_updates", [])
        if projects:
            elements.append({"tag": "hr"})
            lines = [f"• {p.get('name','?')} [{p.get('status','?')}] {p.get('progress_pct',0)}%" for p in projects[:5]]
            elements.append({
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": "📋 项目进度\n" + "\n".join(lines)}],
            })

        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": color, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    @classmethod
    def _build_alert(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        """告警卡片。

        data: {alert_type, severity, title, message, detail, suggested_actions}
        """
        header_color = color if color != "blue" else cls.HEADER_RED
        title_text = title or f"🚨 {data.get('title', '系统告警')}"
        severity = data.get("severity", "warning")
        emoji = "🔴" if severity == "critical" else "⚠️"
        elements: list[dict[str, Any]] = [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"{emoji} **{data.get('message', '')}**\n{data.get('detail', '')}",
                },
            }
        ]

        actions = data.get("suggested_actions", [])
        if actions:
            elements.append({"tag": "hr"})
            elements.append({
                "tag": "action", "layout": "flow",
                "actions": [
                    {"tag": "button", "text": {"tag": "lark_md", "content": a}, "type": "default",
                     "value": {"key": f"alert_{a}"}}
                    for a in actions[:3]
                ],
            })

        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": header_color, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    @classmethod
    def _build_token_usage(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        """Token 用量卡片。

        data: {period, total_tokens, budget, usage_pct, daily_avg, trend, by_agent, days_remaining}
        """
        title_text = title or f"🪙 Token 用量 — {data.get('period', '')}"
        usage_pct = data.get("usage_pct", 0)
        trend = data.get("trend", "stable")
        trend_emoji = {"up": "📈", "down": "📉", "stable": "➡️"}.get(trend, "➡️")
        header_color = cls.HEADER_RED if usage_pct >= 80 else (color or cls.HEADER_BLUE)
        elements: list[dict[str, Any]] = [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": (
                        f"**总用量:** {data.get('total_tokens', 0):,} / {data.get('budget', 0):,} tokens\n"
                        f"**使用率:** {usage_pct:.1f}% {trend_emoji}\n"
                        f"**日均:** {data.get('daily_avg', 0):,} tokens"
                    ),
                },
            }
        ]

        by_agent = data.get("by_agent", [])
        if by_agent:
            elements.append({"tag": "hr"})
            lines = [f"• {a.get('agent','?')}: {a.get('tokens',0):,} ({a.get('pct',0):.1f}%)" for a in by_agent[:8]]
            elements.append({
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": "按 Agent 分布\n" + "\n".join(lines)}],
            })

        if usage_pct >= 80:
            elements.append({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"⚠️ Token 用量已达预算 {usage_pct:.0f}%，预计 {data.get('days_remaining','?')} 天后超预算。",
                },
            })

        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": header_color, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    @classmethod
    def _build_project_summary(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        title_text = title or "📋 项目进度摘要"
        elements: list[dict[str, Any]] = []
        for p in data.get("projects", [])[:5]:
            elements.append({
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**{p.get('name','?')}** [{p.get('status','?')}] {p.get('progress_pct',0)}%",
                },
            })
            elements.append({"tag": "hr"})
        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": color or cls.HEADER_BLUE, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    @classmethod
    def _build_knowledge_hotlist(
        cls, data: dict[str, Any], *, title: str, color: str, url: str
    ) -> dict[str, Any]:
        title_text = title or "🔥 知识库热榜"
        items = data.get("items", [])
        lines = []
        for i, item in enumerate(items[:10]):
            medal = ["🥇", "🥈", "🥉"][i] if i < 3 else f"{i + 1}."
            lines.append(f"{medal} **{item.get('title','?')}** ({item.get('type','')}) — {item.get('hits',0)} 次")
        elements: list[dict[str, Any]] = [
            {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}},
        ]
        if url:
            elements.append(cls._detail_button(url))
        return {
            "header": {"template": color or cls.HEADER_BLUE, "title": {"tag": "plain_text", "content": title_text}},
            "elements": elements,
        }

    # ── 辅助 ──

    @classmethod
    def _kpi(cls, label: str, value: str, change_pct=None) -> Dict[str, Any]:
        content = f"**{label}**\n{value}"
        if change_pct is not None:
            direction = "↑" if change_pct > 0 else "↓" if change_pct < 0 else "→"
            content += f"\n{direction} {abs(change_pct):.1f}%"
        return {
            "tag": "column", "width": "weighted", "weight": 1,
            "elements": [{"tag": "text", "text": {"tag": "lark_md", "content": content}}],
        }

    @staticmethod
    def _detail_button(url: str) -> Dict[str, Any]:
        return {
            "tag": "action", "layout": "flow",
            "actions": [{
                "tag": "button",
                "text": {"tag": "lark_md", "content": "📋 查看详情"},
                "type": "primary",
                "multi_url": {"url": url, "pc_url": url},
            }],
        }


def quick_card(template: str, data: dict[str, Any], **kwargs: Any) -> str:
    """快速构建卡片 JSON 字符串。"""
    card = FeishuCardBuilder.build_card(template, data, **kwargs)
    return json.dumps(card, ensure_ascii=False)
