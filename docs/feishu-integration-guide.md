# GuankuLLM × 飞书 深度融合开发指南

> **版本:** v1.0  
> **创建日期:** 2026-06-29  
> **状态:** 规划完成，待实施  
> **适用对象:** 后端/前端开发人员、AI Agent 开发者  
> **前置阅读:** 本文档假设读者已了解 GuankuLLM 系统架构和 Hermes Agent 运行机制

---

## 目录

1. [架构总览](#1-架构总览)
2. [当前状态分析](#2-当前状态分析)
3. [Phase 1：报表定时推送（2-3周）](#3-phase-1报表定时推送2-3周)
4. [Phase 2：交互式卡片与功能融合（4周）](#4-phase-2交互式卡片与功能融合4周)
5. [Phase 3：审批流融合（2-3周）](#5-phase-3审批流融合2-3周)
6. [技术规范](#6-技术规范)
7. [风险矩阵与缓解措施](#7-风险矩阵与缓解措施)
8. [文件变更地图](#8-文件变更地图)
9. [参考来源](#9-参考来源)
10. [附录](#10-附录)

---

## 1. 架构总览

### 1.1 设计原则

**核心不变：** 线上系统是 Hermes 的知识库与监控台，Hermes 是运转中枢。

飞书融合层是一个 **扩展通道**，不是替代品。所有数据和逻辑仍由线上系统 + Hermes 管理，飞书仅作为用户交互的延伸终端。

```
┌─────────────────────────────────────────────────────────┐
│                  线上系统（Web 端）                       │
│  Dashboard · Knowledge · Projects · Files · Settings    │
│  ┌─────────────────────────────────────────────────┐   │
│  │              Hermes Agent（运转中枢）             │   │
│  │  知识检索 · 对话推理 · 文件处理 · 报表生成        │   │
│  │  Token 追踪 · 审批路由 · Session 管理             │   │
│  └──────────────┬──────────────────────────────────┘   │
│                 │                                        │
│  ┌──────────────▼──────────────────────────────────┐   │
│  │           飞书融合层（本指南范围）                  │   │
│  │                                                   │   │
│  │  FeishuCardBuilder    报表 → 卡片 JSON 渲染       │   │
│  │  FeishuReportEngine   定时推送 + 交互式查询        │   │
│  │  FeishuCommandRouter  飞书指令 → Hermes 路由       │   │
│  │  FeishuApprovalFlow   Human-in-the-loop 审批       │   │
│  └──────────────┬──────────────────────────────────┘   │
└─────────────────┼──────────────────────────────────────┘
                  │
          ┌───────▼───────┐
          │   飞书客户端    │
          │  群聊 · 个人   │
          │  审批中心      │
          └───────────────┘
```

### 1.2 三阶段路线图

| 阶段 | 时间 | 目标 | 依赖 | 风险等级 |
|------|------|------|------|----------|
| **Phase 1** | 2-3 周 | 报表定时推送到飞书群 | 现有 `news_scheduler.py`、`feishu_event_handler.py` | 🟢 低 |
| **Phase 2** | 4 周 | 交互式卡片查询 + 飞书指令路由 | Phase 1 完成 | 🟡 中 |
| **Phase 3** | 2-3 周 | 审批流融合 + Human-in-the-loop | Phase 2 完成 | 🟡 中 |

---

## 2. 当前状态分析

### 2.1 已有能力矩阵

| 能力 | 状态 | 实现位置 | 备注 |
|------|------|----------|------|
| 多 Bot 管理 | ✅ 已实现 | `feishu_gateway.py` | 支持多个 `app_id` 并行运行，子进程隔离 |
| WebSocket 长连接 | ✅ 已实现 | `feishu_worker.py` | `lark-oapi` SDK `WSClient`，国内飞书模式 |
| 文本消息接收与回复 | ✅ 已实现 | `feishu_event_handler.py:handle_text_message()` | 完整 pipeline：历史→Hermes→回复 |
| 文件消息接收与处理 | ✅ 已实现 | `feishu_event_handler.py:handle_file_message()` | 下载 + document_parser 文本提取 + Hermes |
| 图片消息接收 | ⚠️ 部分 | `feishu_event_handler.py:handle_image_message()` | 仅下载保存，无 OCR/视觉分析 |
| 用户绑定 | ✅ 已实现 | `models/feishu.py:FeishuUserBinding` | 首次消息自动创建，支持管理员手动绑定 |
| 对话历史作为上下文 | ✅ 已实现 | `_get_chat_history()` | 每次从飞书 IM API 拉取最近 20 条消息 |
| Token 追踪 | ✅ 已实现 | `token_usage_service` | 标注 `feishu_user_tag`（union_id） |
| 管理后台 UI | ✅ 已实现 | `frontend/src/components/HermesControl.tsx` | Bot CRUD、状态监控、用户绑定面板 |
| Bot 生命周期管理 | ✅ 已实现 | `feishu_gateway.py` | 启动/停止/重启/崩溃自动恢复 |
| 管理员权限门控 | ✅ 已实现 | `feishu_event_handler.py` | `config.agent_key == "admin"` 需绑定管理员身份 |

### 2.2 关键缺口（需填补的能力）

| 缺口 | 严重程度 | 当前影响 | 解决阶段 |
|------|----------|----------|----------|
| 无交互式卡片 | 🔴 高 | 所有回复是纯文本，无法承载数据表格/图表/按钮 | Phase 1-2 |
| 仅订阅一个事件类型 | 🔴 高 | 无 `card.action.trigger`、`approval_instance`、群管理事件 | Phase 2-3 |
| 无富文本 (post) 消息 | 🟡 中 | 无法发送格式化内容（粗体/链接/代码块/彩色文本） | Phase 1 |
| 纯文本回复（msg_type 固定为 text） | 🟡 中 | `_send_message()` 始终构建 `{"msg_type": "text"}` | Phase 1 |
| 无图片内容分析 | 🟡 中 | 图片仅保存不分析（无 OCR、无视觉模型） | Phase 2 |
| 无审批集成 | 🟡 中 | 未接入 `approval/v4` API 或 `approval_instance` 事件 | Phase 3 |
| 无仪表盘卡片 | 🟡 中 | 数据无法在飞书内可视化 | Phase 1-2 |
| 无语音消息处理 | 🟢 低 | 语音消息完全忽略 | Phase 2+ |
| 手动 Token 管理 | 🟢 低 | `_get_tenant_token()` 用原始 HTTP POST 而非 SDK | Phase 1 |
| 无版本锁定 | 🟢 低 | `lark-oapi` 在 `requirements.txt` 中无版本约束 | Phase 1 |
| `Personnel.feishu_union_id` 冗余 | 🟢 低 | 与 `FeishuUserBinding` 表数据可能不一致 | Phase 2 |

### 2.3 当前事件订阅

```
当前订阅:
  ✅ im.message.receive_v1          — WebSocket 长连接模式（非 HTTP Webhook）

待订阅 (按阶段):
  Phase 2:
    card.action.trigger             — 卡片按钮点击/表单提交回调
    application.bot_menu_v6         — Bot 菜单点击
  Phase 3:
    approval_instance               — 审批状态变更（APPROVED/REJECTED/CANCELED）
    im.chat.member.user.added_v1    — 群成员加入
```

### 2.4 当前依赖

```
backend/requirements.txt  line 32:  lark-oapi    （无版本约束）
已在代码中使用:  from lark_oapi.ws import WSClient
                from lark_oapi.event import EventDispatcherHandler
```

---

## 3. Phase 1：报表定时推送（2-3周）

> **目标:** 系统各类报表通过飞书定时推送到群/个人，用户无需打开 Web 即可接收关键数据。  
> **风险:** 🟢 低 — 在现有代码基础上扩展，无新外部依赖。  
> **前置条件:** 无。

### 3.1 核心交付物

| 序号 | 交付物 | 文件 | 类型 |
|------|--------|------|------|
| 1.1 | FeishuCardBuilder | `backend/app/services/feishu_card_builder.py` | 新增 |
| 1.2 | FeishuReportEngine | `backend/app/services/feishu_report_engine.py` | 新增 |
| 1.3 | ReportSchedule 模型 | `backend/app/models/feishu_report.py` | 新增 |
| 1.4 | 报表调度 API | `backend/app/api/feishu_reports.py` | 新增 |
| 1.5 | Post 富文本消息支持 | `backend/app/services/feishu_event_handler.py` | 修改 |
| 1.6 | SDK Token 管理优化 | `backend/app/services/feishu_event_handler.py` | 修改 |
| 1.7 | 前端：报表推送配置 Tab | `frontend/src/components/HermesControl.tsx` | 修改 |
| 1.8 | 环境变量模板 | `.env.template` | 修改 |
| 1.9 | 依赖版本锁定 | `backend/requirements.txt` | 修改 |

### 3.2 详细实施步骤

---

#### Task 1.1: FeishuCardBuilder — 报表到卡片的模板引擎

**新建文件:** `backend/app/services/feishu_card_builder.py`

**功能说明:** 接收结构化报表 dict 数据，输出飞书 Card JSON 2.0。作为所有卡片生成的唯一入口，确保卡片样式一致。

**核心接口:**

```python
class FeishuCardBuilder:
    """飞书卡片 JSON 渲染引擎。
    
    所有报表卡片由此类生成，确保样式统一。
    不直接调用飞书 API（发送由 FeishuReportEngine 负责）。
    """

    # 预设模板注册表
    TEMPLATES = {
        "daily_report":         "_build_daily_report",
        "weekly_report":        "_build_weekly_report",
        "alert":                "_build_alert",
        "token_usage":          "_build_token_usage",
        "project_summary":      "_build_project_summary",
        "knowledge_hotlist":    "_build_knowledge_hotlist",
    }

    @staticmethod
    def build_card(
        template: str,
        data: dict,
        *,
        title: str = "",
        header_color: str = "blue",
        web_detail_url: str = "",
    ) -> dict:
        """构建飞书卡片 JSON。
        
        Args:
            template: 模板名，必须为 TEMPLATES 中的 key
            data: 报表数据 dict，结构由各模板定义
            title: 卡片标题（显示在 header 中）
            header_color: 标题颜色模板 blue/red/orange/green/purple
            web_detail_url: "查看详情"按钮的跳转链接
        
        Returns:
            飞书 Card JSON 2.0 dict，可直接传给 IM API
        """
        ...

    @staticmethod
    def build_post_message(
        title: str,
        sections: list[dict],
        lang: str = "zh_cn",
    ) -> dict:
        """构建飞书富文本 (post) 消息。
        
        Args:
            title: 消息标题
            sections: 段落列表，每项 {"heading": "...", "content": "..."}
            lang: 语言代码
        
        Returns:
            飞书 post 消息 content JSON dict
        """
        ...

    # ─── 内部模板方法 ───

    @classmethod
    def _build_daily_report(cls, data: dict, title: str, color: str, url: str) -> dict:
        """日报卡片模板。
        
        预期 data 结构:
        {
            "date": "2026-06-29",
            "stats": {
                "total_queries": 1247,
                "active_users": 38,
                "new_items": 12,
                "total_tokens": 154320
            },
            "hot_items": [
                {"title": "供应商风险评估指南", "type": "文档", "hits": 94},
                ...
            ],
            "by_agent": [
                {"agent": "知识顾问", "queries": 423, "tokens": 52300},
                ...
            ]
        }
        """
        ...

    @classmethod
    def _build_weekly_report(cls, data: dict, title: str, color: str, url: str) -> dict:
        """周报卡片模板。"""
        ...

    @classmethod
    def _build_alert(cls, data: dict, title: str, color: str, url: str) -> dict:
        """告警卡片模板（红色 header）。
        
        预期 data 结构:
        {
            "alert_type": "token_budget_exceeded" | "service_error" | "bot_offline",
            "severity": "critical" | "warning",
            "message": "Token 用量已达月度预算 85%",
            "detail": "本月已用 850,000 / 1,000,000 tokens",
            "suggested_actions": ["检查用量趋势", "调整预算上限"]
        }
        """
        ...

    @classmethod
    def _build_token_usage(cls, data, title, color, url):
        """Token 用量报告卡片。"""
        ...

    @classmethod
    def _build_project_summary(cls, data, title, color, url):
        """项目进度摘要卡片。"""
        ...

    @classmethod
    def _build_knowledge_hotlist(cls, data, title, color, url):
        """知识库热榜卡片。"""
        ...
```

**卡片 JSON 示例 — 日报:**

```json
{
  "config": {"wide_screen_mode": true},
  "header": {
    "template": "blue",
    "title": {"tag": "plain_text", "content": "📊 GuankuLLM 日报 — 2026-06-29"}
  },
  "elements": [
    {
      "tag": "column_set", "flex_mode": "bisect",
      "columns": [
        {
          "tag": "column", "width": "weighted", "weight": 1,
          "elements": [
            {"tag": "text", "text": {"tag": "lark_md", "content": "**📈 今日查询**\n1,247 次"}}
          ]
        },
        {
          "tag": "column", "width": "weighted", "weight": 1,
          "elements": [
            {"tag": "text", "text": {"tag": "lark_md", "content": "**👥 活跃用户**\n38 人"}}
          ]
        },
        {
          "tag": "column", "width": "weighted", "weight": 1,
          "elements": [
            {"tag": "text", "text": {"tag": "lark_md", "content": "**➕ 新增条目**\n12 条"}}
          ]
        },
        {
          "tag": "column", "width": "weighted", "weight": 1,
          "elements": [
            {"tag": "text", "text": {"tag": "lark_md", "content": "**🪙 Token**\n154,320"}}
          ]
        }
      ]
    },
    {"tag": "hr"},
    {
      "tag": "note",
      "elements": [
        {"tag": "plain_text", "content": "🔥 热度 Top3：供应商风险评估(94) · 合同模板A(87) · 项目X周报(63)"}
      ]
    },
    {
      "tag": "action", "layout": "flow",
      "actions": [
        {
          "tag": "button",
          "text": {"tag": "lark_md", "content": "📋 查看完整报表"},
          "type": "primary",
          "multi_url": {
            "url": "https://guanku.example.com/reports/2026-06-29",
            "pc_url": "https://guanku.example.com/reports/2026-06-29"
          }
        }
      ]
    }
  ]
}
```

**⚠️ 开发提醒:** 卡片 JSON 字符串最大 100KB，单卡片最多 200 个元素。大型数据集需分页或去 Web 端查看。

---

#### Task 1.2: FeishuReportEngine — 定时报表调度器

**新建文件:** `backend/app/services/feishu_report_engine.py`

**功能说明:** 扩展现有的 `news_scheduler.py` 定时机制，管理报表推送的调度、数据获取、卡片发送全流程。

**核心接口:**

```python
import asyncio
import logging
from datetime import datetime, date, timedelta
from typing import Optional
from sqlmodel import Session, select

from app.database import engine
from app.models.feishu_report import FeishuReportSchedule
from app.models.feishu import FeishuBotConfig
from app.services.feishu_card_builder import FeishuCardBuilder
from app.services.dashboard_service import DashboardService
from app.services.token_usage_service import TokenUsageService
from app.services.knowledge_service import KnowledgeService

logger = logging.getLogger(__name__)


class FeishuReportEngine:
    """飞书报表定时推送引擎。
    
    集成到现有 APScheduler 或 news_scheduler.py 中运行。
    每次 tick 检查所有启用的调度配置，匹配 cron 表达式后执行推送。
    """

    @staticmethod
    async def tick():
        """定时 tick（由调度器每分钟调用一次）。
        
        检查所有启用的报表调度，匹配 cron 后执行。
        """
        with Session(engine) as session:
            schedules = session.exec(
                select(FeishuReportSchedule).where(
                    FeishuReportSchedule.is_enabled == True
                )
            ).all()

        for schedule in schedules:
            if _cron_matches(schedule.cron_expression):
                await _execute_schedule(schedule)

    @staticmethod
    async def send_immediate(schedule_id: int):
        """立即发送指定报表（管理员手动触发）。"""
        with Session(engine) as session:
            schedule = session.get(FeishuReportSchedule, schedule_id)
            if not schedule:
                raise ValueError(f"Schedule not found: {schedule_id}")
        await _execute_schedule(schedule)

    # ─── 各类型报表数据查询 + 发送 ───

    @staticmethod
    async def _query_daily_stats() -> dict:
        """查询日报所需数据。"""
        today = date.today()
        return {
            "date": today.isoformat(),
            "stats": {
                "total_queries": await DashboardService.get_daily_query_count(today),
                "active_users": await DashboardService.get_daily_active_users(today),
                "new_items": await KnowledgeService.get_daily_new_items(today),
                "total_tokens": await TokenUsageService.get_daily_total(today),
            },
            "hot_items": await KnowledgeService.get_hot_items(today, limit=5),
            "by_agent": await TokenUsageService.get_daily_by_agent(today),
        }

    @staticmethod
    async def _query_weekly_stats() -> dict:
        """查询周报所需数据。"""
        ...

    @staticmethod
    async def _query_token_usage_stats() -> dict:
        """查询 Token 用量统计数据。"""
        ...

    @staticmethod
    async def _send_report_card(
        bot_config: FeishuBotConfig,
        chat_id: str,
        card: dict,
    ):
        """通过飞书 IM API 发送交互式卡片。

        使用当前的 tenant_access_token 调用 POST /open-apis/im/v1/messages。
        """
        ...


async def _execute_schedule(schedule: FeishuReportSchedule):
    """执行一次报表推送。"""
    # 1. 获取 Bot 配置
    with Session(engine) as session:
        bot = session.get(FeishuBotConfig, schedule.bot_id)
    if not bot or not bot.is_enabled:
        return

    # 2. 查询数据
    query_map = {
        "daily":     FeishuReportEngine._query_daily_stats,
        "weekly":    FeishuReportEngine._query_weekly_stats,
        "token":     FeishuReportEngine._query_token_usage_stats,
    }
    query_fn = query_map.get(schedule.report_type)
    if not query_fn:
        return
    data = await query_fn()

    # 3. 渲染卡片
    template_map = {
        "daily": "daily_report",
        "weekly": "weekly_report",
        "token": "token_usage",
    }
    card = FeishuCardBuilder.build_card(
        template=template_map[schedule.report_type],
        data=data,
        title=_get_report_title(schedule),
    )

    # 4. 发送到每个目标
    import json
    target_chats = json.loads(schedule.target_chat_ids)
    for chat_id in target_chats:
        try:
            await FeishuReportEngine._send_report_card(bot, chat_id, card)
        except Exception:
            logger.exception(f"Failed to send report to {chat_id}")

    # 5. 更新 last_sent_at
    with Session(engine) as session:
        sch = session.get(FeishuReportSchedule, schedule.id)
        sch.last_sent_at = datetime.now()
        session.add(sch)
        session.commit()
```

---

#### Task 1.3: FeishuReportSchedule 数据模型

**新建文件:** `backend/app/models/feishu_report.py`

```python
from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class FeishuReportSchedule(SQLModel, table=True):
    """飞书报表推送调度配置。
    
    每条记录 = 一份报表的定时推送规则。
    一个 Bot 可以有多条调度（如日报 + 周报 + 告警）。
    """
    __tablename__ = "feishu_report_schedule"

    id: int = Field(default=None, primary_key=True)
    bot_id: int = Field(foreign_key="feishu_bot_config.id", index=True)
    report_type: str = Field(max_length=50)    # "daily" | "weekly" | "token" | "alert"
    cron_expression: str = Field(max_length=100)  # "0 9 * * *" = 每天9点
    target_chat_ids: str = Field(default="[]")     # JSON 数组: ["oc_xxx", "oc_yyy"]
    is_enabled: bool = Field(default=True)
    last_sent_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class FeishuReportScheduleCreate(SQLModel):
    bot_id: int
    report_type: str
    cron_expression: str
    target_chat_ids: str = "[]"


class FeishuReportScheduleUpdate(SQLModel):
    report_type: Optional[str] = None
    cron_expression: Optional[str] = None
    target_chat_ids: Optional[str] = None
    is_enabled: Optional[bool] = None


class FeishuReportScheduleRead(SQLModel):
    id: int
    bot_id: int
    report_type: str
    cron_expression: str
    target_chat_ids: str
    is_enabled: bool
    last_sent_at: Optional[datetime]
    created_at: datetime
```

**在 `backend/app/models/__init__.py` 中注册:**

```python
# 在现有 feishu 相关 import 之后添加:
from .feishu_report import (
    FeishuReportSchedule,
    FeishuReportScheduleCreate,
    FeishuReportScheduleRead,
    FeishuReportScheduleUpdate,
)
```

---

#### Task 1.4: 报表调度 API 路由

**新建文件:** `backend/app/api/feishu_reports.py`

```python
from fastapi import APIRouter, Depends, HTTPException, Query
from app.models.user import User
from app.api import deps
from app.services.feishu_report_engine import FeishuReportEngine
# ... CRUD 端点

router = APIRouter()

# GET    /api/v1/feishu/reports/schedules     — 获取所有报表调度
# POST   /api/v1/feishu/reports/schedules     — 创建报表调度
# PUT    /api/v1/feishu/reports/schedules/{id} — 更新报表调度
# DELETE /api/v1/feishu/reports/schedules/{id} — 删除报表调度
# POST   /api/v1/feishu/reports/send-now/{id}  — 立即发送指定报表
```

**在 `backend/app/main.py` 中注册路由:**

```python
# 在 feishu 路由注册附近添加:
from app.api import feishu_reports
app.include_router(feishu_reports.router, prefix=f"{settings.API_V1_STR}/feishu/reports", tags=["feishu-reports"])
```

---

#### Task 1.5: 扩展消息发送支持 Post 富文本

**修改文件:** `backend/app/services/feishu_event_handler.py`

**改动点 1 — `_send_message()` 增加 msg_type 参数:**

```python
async def _send_message(
    self,
    content: str | dict,
    chat_id: str,
    msg_type: str = "text",      # 新增可选: "post" / "interactive"
    card: dict | None = None,    # 新增可选: msg_type="interactive" 时提供
) -> dict:
    """
    发送飞书消息。现在支持三种消息类型。

    - text (默认): 纯文本，content 为字符串，自动截断 4000 字符
    - post: 富文本，content 为 post JSON dict
    - interactive: 交互式卡片，card 参数提供 card JSON
    """
    if msg_type == "interactive" and card:
        msg_body = {"msg_type": "interactive", "content": card}
    elif msg_type == "post":
        msg_body = {"msg_type": "post", "content": content}
    else:
        msg_body = {"msg_type": "text", "content": {"text": str(content)[:4000]}}

    # 使用 TokenManager 获取 token（见 Task 1.6）
    token = await self._get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    body = {
        "receive_id": chat_id,
        **msg_body,
    }
    # ... HTTP POST to /open-apis/im/v1/messages
```

**改动点 2 — `handle_text_message()` 自动选择消息类型:**

```python
async def handle_text_message(self, event: dict):
    """处理文本消息 — 根据回复内容自动选择 text/post 格式。"""
    # ... 原有的 Hermes 调用逻辑 ...

    # 判断是否包含需要富文本呈现的内容
    if _contains_formatting(response_text):
        post_content = FeishuCardBuilder.build_post_message(
            title="Hermes 回复",
            sections=[{"heading": "", "content": response_text}],
        )
        await self._send_message(post_content, chat_id, msg_type="post")
    else:
        await self._send_message(response_text, chat_id, msg_type="text")
```

---

#### Task 1.6: SDK Token 管理优化

**修改文件:** `backend/app/services/feishu_event_handler.py`

**问题:** 当前 `_get_tenant_token()` 每次手动 POST 到 `/open-apis/auth/v3/tenant_access_token/internal`，不支持缓存和自动刷新。

**解决方案:**

```python
# 新增: 使用 lark-oapi SDK 内置 TokenManager
# 在类初始化时创建:
from lark_oapi.core.token import TokenManager

class FeishuEventHandler:
    def __init__(self, app_id: str, app_secret: str, ...):
        self.token_manager = TokenManager(app_id, app_secret)

    async def _get_token(self) -> str:
        """获取 tenant_access_token（自动缓存 + 刷新）。"""
        return self.token_manager.get_tenant_access_token()

# 删除原来的 _get_tenant_token() 方法（手动 HTTP POST 版本）
```

**同步修改 `_download_file()` 和 `_download_image()` 中的 token 获取逻辑。**

---

#### Task 1.7: 依赖版本锁定

**修改文件:** `backend/requirements.txt`

```diff
- lark-oapi
+ lark-oapi>=1.2.0,<2.0.0
```

---

#### Task 1.8: 环境变量模板

**修改文件:** `.env.template`

```bash
# 飞书报表推送（Phase 1 新增）
FEISHU_REPORT_DEFAULT_CHAT_ID=oc_xxxxxxxx     # 默认报表推送群 chat_id
FEISHU_APPROVAL_CODE=                         # Phase 3 使用
FEISHU_ADMIN_CHAT_ID=oc_xxxxxxxx              # 管理员告警群 chat_id
FEISHU_MAX_STREAMING_CHARS=9000               # Phase 2 使用
```

---

#### Task 1.9: 前端 — 报表推送配置 Tab

**修改文件:** `frontend/src/components/HermesControl.tsx`

- 在现有 Tab 的基础上新增 "报表推送" Tab
- 展示所有 `FeishuReportSchedule` 记录
- 支持创建/编辑/删除调度（选择报表类型、cron 表达式、目标群）
- 支持"立即发送"按钮

---

### 3.3 Phase 1 验收标准

实施完成后，逐项检查：

- [ ] **推送正常:** 飞书群按 cron 表达式自动收到报表卡片（日报/周报）
- [ ] **卡片格式正确:** 卡片包含 header + KPI 数据列 + 热榜 + "查看详情"按钮
- [ ] **告警触发:** Token 用量超预算 80% 时自动推送红色告警卡片
- [ ] **富文本回复:** Hermes 回复含代码块/粗体时自动使用 post 消息类型
- [ ] **Token 自动刷新:** 不再手动 POST 获取 token，SDK 自动管理
- [ ] **管理后台可配置:** 前端可 CRUD 报表调度、选择推送目标
- [ ] **立即发送:** 管理员点击"立即发送"可手动触发一次推送
- [ ] **版本锁定:** `requirements.txt` 中 `lark-oapi` 有明确版本范围

---

## 4. Phase 2：交互式卡片与功能融合（4周）

> **目标:** 用户可在飞书中通过自然语言指令 + 交互式卡片完成数据查询、知识检索等操作。  
> **风险:** 🟡 中 — 引入飞书卡片回调端点（3秒超时约束）、流式回复（客户端版本要求）。  
> **前置条件:** Phase 1 全部完成，飞书开放平台已开启卡片回调能力。

### 4.1 核心交付物

| 序号 | 交付物 | 文件 | 类型 |
|------|--------|------|------|
| 2.1 | FeishuCommandRouter | `backend/app/services/feishu_command_router.py` | 新增 |
| 2.2 | 卡片回调处理端点 | `backend/app/api/feishu_callback.py` | 新增 |
| 2.3 | CommandMapping 模型 | `backend/app/models/feishu_command.py` | 新增 |
| 2.4 | 交互式查询卡片模板 | `backend/app/services/feishu_card_builder.py` | 修改 |
| 2.5 | 流式回复（打字机效果） | `backend/app/services/feishu_event_handler.py` | 修改 |
| 2.6 | 图片 OCR 分析 | `backend/app/services/feishu_event_handler.py` | 修改 |
| 2.7 | card.action.trigger 事件注册 | `backend/app/services/feishu_worker.py` | 修改 |

### 4.2 详细实施步骤

---

#### Task 2.1: FeishuCommandRouter — 飞书指令路由

**新建文件:** `backend/app/services/feishu_command_router.py`

**功能说明:** 将用户在飞书中发送的自然语言消息分解为「意图 → 功能路由」，分发到对应的 Hermes Agent 或系统服务，返回结构化响应。

**支持两种触发方式:**
1. **Bot 斜杠命令:** 如 `/报表`、`/搜索`、`/帮助`
2. **自然语言意图识别:** 如 "本周报表"、"搜一下供应商"（通过 LLM 分类）

**命令映射表:**

| 触发方式 | 意图 | 功能 | 响应方式 |
|----------|------|------|----------|
| `/报表` / "本周报表" / "日报" | `report_query` | Dashboard 查询 | 交互式数据卡片 |
| "搜一下X" / `/搜索 X` / "查找X" | `knowledge_search` | 知识库语义检索 | 流式卡片回复 |
| "项目Y进展" / "项目Y状态" | `project_status` | 项目进度查询 | Post 富文本 + 数据卡片 |
| "我的文件" / `/文件` | `file_list` | 用户文件列表 | 交互式卡片列表 |
| `/帮助` / "help" / "你能做什么" | `help` | 功能清单 | Post 富文本 |
| "今天的用量" / "Token 统计" | `token_usage` | Token 用量查询 | 数据卡片 |
| 其他 | `general_chat` | 通用对话 | 文本/富文本回复 |

**核心接口:**

```python
class FeishuCommandRouter:
    """飞书指令 → Hermes 功能路由器。"""

    # 意图分类 prompt（send to Hermes / lightweight classifier）
    INTENT_PROMPT = """你是 GuankuLLM 的指令路由器。
    
可用功能：
- report_query: 查询报表、数据统计
- knowledge_search: 搜索知识库内容
- project_status: 查询项目进度
- file_list: 查看生成的文件
- token_usage: 查询 Token 用量
- help: 获取帮助和功能列表
- general_chat: 以上都不匹配时的通用对话

用户输入：{user_input}
返回功能名（只返回一个词，不返回其他内容）："""

    HANDLER_MAP = {
        "report_query":       "_handle_report_query",
        "knowledge_search":   "_handle_knowledge_search",
        "project_status":     "_handle_project_status",
        "file_list":          "_handle_file_list",
        "token_usage":        "_handle_token_usage",
        "help":               "_handle_help",
        "general_chat":       "_handle_general_chat",
    }

    @classmethod
    async def route(
        cls,
        user_input: str,
        feishu_user_id: str,
        chat_id: str,
        bot_config,  # FeishuBotConfig
    ) -> None:
        """解析用户消息，路由到对应处理器，发送响应。

        所有消息最终都通过 bot_config 对应的 FeishuEventHandler 发送。
        """
        # 1. 检查是否为斜杠命令
        command_intent = cls._parse_slash_command(user_input)

        # 2. 否则使用意图分类
        if not command_intent:
            command_intent = await cls._classify_intent(user_input)

        # 3. 路由到对应处理器
        handler_name = cls.HANDLER_MAP.get(command_intent, "_handle_general_chat")
        handler = getattr(cls, handler_name)
        await handler(user_input, feishu_user_id, chat_id, bot_config)

    # ─── 各处理器实现示例 ───

    @classmethod
    async def _handle_report_query(cls, user_input, feishu_id, chat_id, bot_config):
        """处理报表查询：发送交互式 Dashboard 卡片。"""
        data = await FeishuReportEngine._query_daily_stats()
        card = FeishuCardBuilder.build_card("daily_report", data,
            title="📊 GuankuLLM 日报",
            header_color="blue")
        await _send_card_message(bot_config, chat_id, card)

    @classmethod
    async def _handle_knowledge_search(cls, user_input, feishu_id, chat_id, bot_config):
        """处理知识搜索：提取查询词 → Hermes 检索 → 流式卡片回复。"""
        query = user_input.replace("搜一下", "").replace("/搜索", "").strip()
        # 调用 Hermes 流式检索 + 推理
        async for chunk in unified_hermes_chat_stream(query, ...):
            await _append_streaming_card(card_id, chunk)

    @classmethod
    async def _handle_help(cls, user_input, feishu_id, chat_id, bot_config):
        """返回功能清单。"""
        post = FeishuCardBuilder.build_post_message(
            title="🤖 Hermes 功能清单",
            sections=[
                {"heading": "📊 报表查询", "content": "输入 /报表 或\"本周报表\"查看日报/周报"},
                {"heading": "🔍 知识搜索", "content": "输入 /搜索 <关键词> 或\"搜一下XXX\""},
                {"heading": "📁 文件管理", "content": "输入 /文件 或\"我的文件\"浏览生成的文件"},
                {"heading": "🪙 Token 用量", "content": "输入 /用量 查看当前 Token 消耗"},
            ]
        )
        await _send_post_message(bot_config, chat_id, post)
```

---

#### Task 2.2: 卡片回调处理端点

**新建文件:** `backend/app/api/feishu_callback.py`

**功能说明:** 接收飞书卡片交互回调（用户点击卡片按钮/选择下拉/提交表单），在 3 秒内返回更新指令。

**⚠️ 关键技术约束（已通过研究验证）:**
- **3 秒超时:** 飞书要求回调端点必须在 3 秒内返回 HTTP 200 + 响应 JSON
- **三种响应结果:** 原地更新卡片 / 显示 Toast 通知 / 无变化
- **延时更新 token:** 复杂运算可先返回 toast，30 分钟内通过 message_id 异步更新卡片
- **10次/秒/卡片** 更新频率限制

**端点和处理逻辑:**

```python
from fastapi import APIRouter, Request
import hashlib
import json

router = APIRouter()


@router.post("/card-action")
async def handle_card_action(request: Request):
    """处理飞书卡片交互回调。

    飞书要求此端点 3 秒内返回 HTTP 200。
    """
    body = await request.json()
    challenge = body.get("challenge")
    if challenge:
        # URL 验证
        return {"challenge": challenge}

    action_value = body.get("action", {}).get("value", {})
    action_key = action_value.get("key", "")
    card_instance_id = body.get("open_id", "")

    # ─── 快速路径（缓存命中，< 3s）───

    if action_key.startswith("page_"):
        # 分页按钮
        page = int(action_key.split("_")[1])
        new_card = await _paginate_card(card_instance_id, page)
        return {"card": new_card}

    if action_key.startswith("filter_"):
        # 筛选按钮
        filter_value = action_key.split("_", 1)[1]
        new_card = await _filter_card(card_instance_id, filter_value)
        return {"card": new_card}

    if action_key == "refresh":
        # 刷新按钮 — 数据可能已变
        new_card = await _refresh_card(card_instance_id)
        return {"card": new_card}

    # ─── 慢速路径：使用延时更新 token ───

    if action_key == "full_report":
        # 生成完整报表需要时间 → 先 toast，异步更新
        asyncio.create_task(_async_generate_and_update_card(card_instance_id))
        return {"toast": {"type": "info", "content": "完整报表生成中，请稍候..."}}

    # ─── 默认：无操作 ───

    return {"toast": {"type": "info", "content": "请前往 Web 端查看详情"}}


@router.post("/approval-callback")
async def handle_approval_callback(request: Request):
    """处理飞书审批事件回调（Phase 3 使用）。"""
    body = await request.json()
    instance_code = body.get("instance_code")
    status = body.get("status")

    if status == "APPROVED":
        await _execute_approved_operation(instance_code)
    elif status == "REJECTED":
        await _notify_rejection(instance_code)

    return {"code": 0}
```

**在 `backend/app/main.py` 中注册路由:**

```python
from app.api import feishu_callback
app.include_router(feishu_callback.router, prefix=f"{settings.API_V1_STR}/feishu/callback", tags=["feishu-callback"])
```

---

#### Task 2.3: CommandMapping 数据模型

**新建文件:** `backend/app/models/feishu_command.py`

```python
from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class FeishuCommandMapping(SQLModel, table=True):
    """飞书指令 → 功能路由映射。

    允许管理员自定义指令触发词，扩展自然语言支持的指令范围。
    """
    __tablename__ = "feishu_command_mapping"

    id: int = Field(default=None, primary_key=True)
    bot_id: int = Field(foreign_key="feishu_bot_config.id", index=True)
    command: str = Field(max_length=200)        # 触发文本 e.g. "/report"
    intent: str = Field(max_length=50)           # 意图标识 e.g. "report_query"
    agent_key: str = Field(max_length=100)       # Hermes Agent key
    description: str = Field(default="")          # 帮助文档中的描述
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.now)
```

---

#### Task 2.4: 交互式查询卡片模板

**在 `FeishuCardBuilder` 中新增模板方法:**

| 模板名 | 用途 | 交互元素 | 回调 key |
|--------|------|----------|----------|
| `data_table` | 分页数据表格 | 上一页/下一页按钮 | `page_0`, `page_1` |
| `search_result` | 知识库搜索结果 | 条目展开、收藏 | `expand_123`, `fav_123` |
| `file_browser` | 生成文件浏览 | 预览、下载、删除 | `preview_1`, `download_1`, `delete_1` |
| `dashboard_filter` | Dashboard 筛选 | 时间范围下拉、项目选择 | `filter_today`, `filter_week` |
| `refreshable_dashboard` | 可刷新仪表盘 | 刷新按钮 | `refresh` |

**data_table 卡片 JSON 结构示例:**

```json
{
  "header": {"title": "📚 知识库搜索结果", "template": "blue"},
  "elements": [
    {
      "tag": "table",
      "columns": [
        {"name": "标题", "width": "auto"},
        {"name": "类型", "width": "80px"},
        {"name": "热度", "width": "60px"}
      ],
      "rows": [
        ["供应商风险评估指南", "文档", "94"],
        ["合同模板A—分析报告", "文档", "87"],
        ["项目X可行性研究", "报告", "63"],
        ["环保政策汇总2026", "政策", "58"],
        ["桥梁施工质量检查表", "模板", "41"]
      ]
    },
    {"tag": "hr"},
    {
      "tag": "action", "layout": "flow",
      "actions": [
        {"tag": "button", "text": "◀ 上一页", "value": {"key": "page_0"}},
        {"tag": "button", "text": "下一页 ▶", "value": {"key": "page_1"}},
        {"tag": "button", "text": "🔄 刷新", "value": {"key": "refresh"}}
      ]
    }
  ]
}
```

---

#### Task 2.5: 流式回复（打字机效果）

**修改文件:** `backend/app/services/feishu_event_handler.py`

**方案选择:** 使用飞书原生卡片流式更新 API（非 Channel SDK，Phase 2 时 SDK 为 Beta）。

**⚠️ 技术约束（已验证）:**
- 飞书客户端 **7.20+** 才支持流式卡片 → 需做版本检测
- 流式文本约 **10k 字符**存在静默截断 → 超长内容需分段
- 卡片更新频率 **10次/秒/卡片** → 每 100ms 发送一次增量更新即可

**实现方案:**

```python
import asyncio

class FeishuEventHandler:
    # ... 现有代码 ...

    async def send_streaming_reply(
        self,
        chat_id: str,
        generator,  # AsyncGenerator[str] — Hermes 流式输出
    ):
        """发送流式卡片回复（打字机效果）。

        步骤:
        1. 先发空白交互式卡片
        2. 逐 chunk 更新卡片文本内容（每 100ms 一次）
        3. 完成后最终化卡片（移除 loading 状态）
        """
        # 1. 发送初始卡片
        card = {
            "config": {"wide_screen_mode": True},
            "header": {"template": "blue", "title": "🤖 Hermes 思考中..."},
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": "..."}}
            ]
        }
        msg_info = await self._send_interactive_card(chat_id, card)
        card_id = msg_info["message_id"]

        # 2. 流式更新
        accumulated = ""
        last_send = 0
        async for chunk in generator:
            accumulated += chunk

            # 每 100ms 发送一次（不超过 10次/秒 限制）
            now = asyncio.get_event_loop().time()
            if now - last_send < 0.1:
                continue
            last_send = now

            # 接近 10k 截断时：终卡 + 新卡
            if len(accumulated) > 9000:
                await self._update_card_streaming(card_id, accumulated[:9000])
                await self._finalize_card(card_id)
                # 开启新卡片续写
                card = {"header": {"template": "purple", "title": "📝 续..."},
                        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": ""}}]}
                msg_info = await self._send_interactive_card(chat_id, card)
                card_id = msg_info["message_id"]
                accumulated = chunk

            else:
                await self._update_card_streaming(card_id, accumulated)

        # 3. 最终化
        await self._update_card_streaming(card_id, accumulated)
        await self._finalize_card(card_id)

    async def _send_interactive_card(self, chat_id: str, card: dict) -> dict:
        """发送交互式卡片，返回 message_id 用于后续更新。"""
        token = await self._get_token()
        resp = await self._post_json(
            f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
            headers={"Authorization": f"Bearer {token}"},
            json={"receive_id": chat_id, "msg_type": "interactive", "content": json.dumps(card)},
        )
        return resp["data"]

    async def _update_card_streaming(self, message_id: str, text: str):
        """流式更新卡片文本。"""
        # PATCH /open-apis/im/v1/messages/{message_id}/card
        ...

    async def _finalize_card(self, message_id: str):
        """最终化卡片 — 移除 loading 指示器。"""
        ...
```

**版本检测回退逻辑:**

```python
async def _check_client_version(self, chat_id: str) -> bool:
    """检查当前聊天窗口的飞书客户端是否支持流式卡片。"""
    # 从消息事件中获取 lark_version
    # 如果 < 7.20，回退到普通 text 回复
    ...
```

---

#### Task 2.6: 图片 OCR 分析

**修改文件:** `backend/app/services/feishu_event_handler.py`

**当前行为:** 下载图片到磁盘，回复固定文案 "图片已保存，暂不支持 OCR"

**增强后:**

```python
async def handle_image_message(self, event: dict):
    """处理图片消息（增强版 — OCR + 视觉分析）。"""
    chat_id = event["message"]["chat_id"]
    image_key = event["message"]["content"]["image_key"]

    # 1. 下载图片
    image_path = await self._download_image(image_key)

    # 2. OCR 文字提取（轻量路径）
    ocr_text = await self._extract_ocr_text(image_path)

    # 3. 视觉描述（如果配置了 vision model，重量路径）
    vision_desc = ""
    if self._has_vision_model:
        vision_desc = await self._analyze_image_vision(image_path)

    # 4. 构建上下文送入 Hermes
    context_parts = ["[用户发送了图片]"]
    if ocr_text:
        context_parts.append(f"[OCR 文字]\n{ocr_text}")
    if vision_desc:
        context_parts.append(f"[图片内容描述]\n{vision_desc}")

    context = "\n\n".join(context_parts)
    response = await unified_hermes_chat(context, ...)

    # 5. 回复（使用 post 富文本，分 OCR 和回答两块）
    sections = []
    if ocr_text:
        sections.append({"heading": "📷 图片文字识别", "content": ocr_text[:500]})
    sections.append({"heading": "🤖 Hermes 回复", "content": response})
    post = FeishuCardBuilder.build_post_message("图片分析结果", sections)
    await self._send_message(post, chat_id, msg_type="post")
```

---

#### Task 2.7: 注册 card.action.trigger 事件

**修改文件:** `backend/app/services/feishu_worker.py`

```python
# 在现有 im.message.receive_v1 注册之后添加:

# card.action.trigger — 卡片交互回调
def handle_card_trigger(event: dict):
    """用户在卡片上点击按钮/选择/提交时的回调。"""
    # 异步转发到 feishu_callback 的处理逻辑
    ...

EventDispatcherHandler.builder(app_id, app_secret)
    .register_p2_im_message_receive_v1(make_handler(config))
    .register_p2_card_action_trigger(handle_card_trigger)    # ← 新增
    .build()
```

### 4.3 Phase 2 验收标准

- [ ] **指令路由正常:** "搜一下X" → 知识库检索；"/报表" → Dashboard 卡片
- [ ] **卡片交互正常:** 分页按钮可在 3 秒内响应并更新卡片
- [ ] **卡片回调端点:** `/api/v1/feishu/callback/card-action` 可处理飞书回调
- [ ] **流式回复:** Hermes 推理过程中飞书卡片实时显示打字机效果
- [ ] **客户端版本检测:** 低版本自动回退到普通文本回复
- [ ] **图片 OCR:** 图片消息返回 OCR 文字 + Hermes 分析
- [ ] **指令可扩展:** 管理员可通过 CommandMapping 添加新指令
- [ ] **流式回复字符数处理:** 超长内容自动分卡续写
- [ ] **所有交互行为计入 Token 追踪**

---

## 5. Phase 3：审批流融合（2-3周）

> **目标:** 系统高危操作通过飞书审批流实现 Human-in-the-loop 控制。  
> **风险:** 🟡 中 — 需要飞书开放平台审批权限 + Admin 配置审批定义。  
> **前置条件:** Phase 2 完成，飞书审批定义 (approval_code) 已在开放平台创建。

### 5.1 核心交付物

| 序号 | 交付物 | 文件 | 类型 |
|------|--------|------|------|
| 3.1 | FeishuApprovalFlow | `backend/app/services/feishu_approval.py` | 新增 |
| 3.2 | ApprovalRecord 模型 | `backend/app/models/feishu_approval.py` | 新增 |
| 3.3 | 审批事件订阅 | `backend/app/services/feishu_worker.py` | 修改 |
| 3.4 | 高危操作接入审批 | 各 API 文件 | 修改 |
| 3.5 | Agent 中断-恢复模式 | `backend/app/services/agent_service.py` | 修改 |

### 5.2 详细实施步骤

---

#### Task 3.1: FeishuApprovalFlow — 审批流服务

**新建文件:** `backend/app/services/feishu_approval.py`

**功能说明:** 封装飞书 `approval/v4` API，提供创建审批、查询状态、处理回调的完整入口。

**核心接口:**

```python
class FeishuApprovalFlow:
    """飞书审批流服务。

    处理三种审批途径：
    1. 三方审批接入（external_approval）— 同步到飞书审批中心
    2. IM 内嵌审批按钮 — 卡片中的同意/拒绝
    3. 审批事件回调 — approval_instance 状态变更
    """

    @staticmethod
    async def create_approval(
        title: str,
        description: str,
        operation_type: str,
        operation_params: dict,
        requester_id: int,
        approver_feishu_ids: list[str],
    ) -> str:
        """创建审批实例。

        使用 approval/v4/instances API 创建审批。
        同时创建本地 ApprovalRecord 记录审批-操作映射。

        Args:
            title: 审批标题（显示在飞书中）
            description: 审批详情（显示在飞书审批页面）
            operation_type: 操作类型 batch_delete/permission_change/bot_delete/...
            operation_params: 审批通过后要执行的操作参数（JSON 可序列化）
            requester_id: 申请人系统用户 ID
            approver_feishu_ids: 审批人的飞书 open_id 列表

        Returns:
            instance_code — 飞书审批实例编号
        """
        ...

    @staticmethod
    async def handle_approval_callback(event: dict):
        """处理飞书审批事件回调。

        审批通过：执行 operation_params 中定义的操作
        审批拒绝：通知申请人，记录拒绝原因
        """
        ...

    @staticmethod
    async def send_approval_card(
        chat_id: str,
        instance_code: str,
        title: str,
        description: str,
    ):
        """发送 IM 内嵌审批卡片（同意/拒绝按钮直接在消息中）。

        ⚠️ 限制：不支持强制填写评论、表单编辑或需要签字的审批。
        这些场景需跳转飞书审批页面。
        """
        ...

    @staticmethod
    async def query_approval_status(instance_code: str) -> str:
        """查询审批状态。返回: pending/approved/rejected/canceled。"""
        ...
```

**审批操作类型定义:**

```python
# 需要审批的高危操作映射表
APPROVAL_REQUIRED_OPERATIONS = {
    "batch_delete_knowledge": {
        "label": "批量删除知识库条目",
        "approver_role": "project_admin",    # 审批人角色
        "severity": "high",
    },
    "batch_delete_files": {
        "label": "批量删除生成文件",
        "approver_role": "project_admin",
        "severity": "high",
    },
    "permission_change": {
        "label": "用户权限变更",
        "approver_role": "super_admin",
        "severity": "high",
    },
    "delete_bot_config": {
        "label": "删除 Bot 配置",
        "approver_role": "super_admin",
        "severity": "critical",
    },
    "agent_tool_execution": {
        "label": "Agent 工具执行（高危操作）",
        "approver_role": "super_admin",
        "severity": "varies",
    },
}
```

---

#### Task 3.2: ApprovalRecord 数据模型

**新建文件:** `backend/app/models/feishu_approval.py`

```python
from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class FeishuApprovalRecord(SQLModel, table=True):
    """飞书审批记录。
    
    每条记录对应一次审批请求，记录审批-操作的完整映射关系。
    审批通过后根据 operation_params 执行对应操作。
    """
    __tablename__ = "feishu_approval_record"

    id: int = Field(default=None, primary_key=True)
    instance_code: str = Field(max_length=100, index=True)  # 飞书审批实例编号
    approval_code: str = Field(max_length=100)              # 飞书审批定义 code
    title: str = Field(max_length=200)
    description: str = Field(default="")
    operation_type: str = Field(max_length=100)   # batch_delete / permission_change / ...
    operation_params: str = Field(default="{}")    # JSON: 审批通过后的操作参数
    requester_id: int = Field(foreign_key="user.id", index=True)
    status: str = Field(default="pending")         # pending / approved / rejected / canceled
    result_message: str = Field(default="")
    created_at: datetime = Field(default_factory=datetime.now)
    resolved_at: Optional[datetime] = None
```

---

#### Task 3.3: 审批事件订阅

**修改文件:** `backend/app/services/feishu_worker.py`

```python
# 在现有事件注册基础上，新增审批事件:
EventDispatcherHandler.builder(app_id, app_secret)
    .register_p2_im_message_receive_v1(make_handler(config))
    .register_p2_card_action_trigger(handle_card_trigger)        # Phase 2 新增
    .register_p2_approval_instance(handle_approval_event)        # Phase 3 新增
    .build()
```

**事件处理逻辑:**

```python
async def handle_approval_event(event: dict):
    """处理飞书审批状态变更事件。"""
    event_type = event.get("type")
    instance_code = event.get("instance_code")

    status_map = {
        "approval_instance.approved": "approved",
        "approval_instance.rejected": "rejected",
        "approval_instance.canceled": "canceled",
    }
    status = status_map.get(event_type)
    if not status:
        return

    await FeishuApprovalFlow.handle_approval_callback({
        "instance_code": instance_code,
        "status": status,
    })
```

---

#### Task 3.4: 高危操作接入审批（集成模式）

**以批量删除知识库条目为例:**

```python
# backend/app/api/knowledge.py — 新增审批版 batch_delete 端点

@router.delete("/batch/approval")
async def batch_delete_with_approval(
    request: BatchDeleteRequest,
    current_user: User = Depends(deps.get_current_user),
):
    """批量删除知识库条目 — 需飞书审批确认。

    流程:
    1. 创建飞书审批实例
    2. 推送审批通知给项目管理员
    3. 审批通过后回调执行实际删除
    """
    ids = request.ids

    # 获取审批人
    approver_ids = await _get_project_admin_feishu_ids()
    if not approver_ids:
        raise HTTPException(status_code=400, detail="未找到审批人，请先在飞书绑定管理员账号")

    # 列出将被删除的条目
    titles = await KnowledgeService.get_titles(ids)

    # 创建审批
    try:
        instance_code = await FeishuApprovalFlow.create_approval(
            title=f"批量删除 {len(ids)} 条知识库条目",
            description=(
                f"申请人：{current_user.full_name}\n"
                f"删除条目：\n" + "\n".join(f"- {t}" for t in titles[:20]) +
                ("\n...(共{len(ids)}条)" if len(ids) > 20 else "")
            ),
            operation_type="batch_delete_knowledge",
            operation_params={
                "ids": ids,
                "user_id": current_user.id,
                "endpoint": "knowledge.batch_delete",
            },
            requester_id=current_user.id,
            approver_feishu_ids=approver_ids,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建审批失败: {e}")

    # 发送审批卡片通知（可选：同时发到管理员群）
    admin_chat_id = settings.FEISHU_ADMIN_CHAT_ID
    if admin_chat_id:
        await FeishuApprovalFlow.send_approval_card(
            chat_id=admin_chat_id,
            instance_code=instance_code,
            title=f"批量删除 {len(ids)} 条知识库条目",
            description=f"申请人：{current_user.full_name}\n请前往飞书审批中心处理",
        )

    return {
        "success": True,
        "message": "删除请求已提交审批，审批通过后自动执行",
        "data": {
            "instance_code": instance_code,
            "status": "pending",
            "item_count": len(ids),
        }
    }
```

---

#### Task 3.5: Agent 中断-恢复模式

**修改文件:** `backend/app/services/agent_service.py`

**说明:** 参考 OpenAI Agents SDK 的 Human-in-the-loop 模式，当 Hermes Agent 执行高危工具调用时，先中断 run，创建审批，审批通过后从同一 run_state 恢复执行。

**核心流程:**

```
1. Agent run 开始时创建 RunState
2. 遇到需审批的 tool_call → 记录中断点 → 创建飞书审批 → 挂起 run
3. 审批通过 → 从 RunState 恢复 → 执行等待中的 tool_call → 继续推理
4. 审批拒绝 → 从 RunState 恢复 → tool_call 标记为 rejected → Agent 自行处理
```

**关键接口:**

```python
class InterruptibleAgentRun:
    """支持中断-恢复的 Agent 执行上下文。"""

    def __init__(self, agent_key: str, user_id: int):
        self.agent_key = agent_key
        self.user_id = user_id
        self.run_state: Optional[RunState] = None
        self.interruptions: list[dict] = []

    async def run(self, input_text: str):
        """执行 Agent run，在需审批的工具调用处中断。"""
        self.run_state = RunState.initialize(self.agent_key, self.user_id, input_text)

        for step in self.run_state.iter_steps():
            tool_call = step.tool_call

            if tool_call in APPROVAL_REQUIRED_TOOLS:
                # 中断
                instance_code = await FeishuApprovalFlow.create_approval(
                    title=f"Agent 操作审批: {tool_call.name}",
                    description=str(tool_call.params)[:500],
                    operation_type="agent_tool_execution",
                    operation_params={
                        "tool_call_id": tool_call.id,
                        "run_state_json": self.run_state.to_json(),
                    },
                    requester_id=self.user_id,
                    approver_feishu_ids=await _get_approvers(tool_call),
                )
                self.interruptions.append({"instance_code": instance_code, "tool_call": tool_call})
                await self._persist_run_state()
                return RunResult(status="interrupted", interruptions=self.interruptions)

            # 无审批需要的工具直接执行
            result = await tool_call.execute()
            self.run_state.record_result(tool_call.id, result)

        return await self.run_state.complete()

    @staticmethod
    async def resume(instance_code: str, approved: bool) -> RunResult:
        """从飞书审批结果恢复 Agent run。"""
        approval_record = await _get_approval(instance_code)
        params = json.loads(approval_record.operation_params)
        run_state = RunState.from_json(params["run_state_json"])

        if approved:
            tool_result = await _execute_pending_tool_call(params["tool_call_id"])
            run_state.record_result(params["tool_call_id"], tool_result)
        else:
            run_state.reject_tool(params["tool_call_id"])

        return await run_state.complete()
```

### 5.3 Phase 3 验收标准

- [ ] **审批创建正常:** 高危操作触发飞书审批实例创建
- [ ] **审批卡片正常:** IM 内嵌同意/拒绝按钮可操作
- [ ] **审批回调正常:** 审批通过后自动执行对应操作
- [ ] **审批拒绝通知:** 审批拒绝后通知申请人并记录原因
- [ ] **Agent 中断-恢复:** Agent 工具调用中断 → 审批通过 → 恢复推理
- [ ] **审批历史可查:** 管理后台可查看审批记录
- [ ] **审批超时处理:** 长时间未审批自动提升通知

---

## 6. 技术规范

### 6.1 飞书卡片限制速查表

| 约束项 | 值 | 影响 | 应对策略 |
|--------|-----|------|----------|
| 卡片 JSON 大小上限 | 100KB | 大表格/长文本需分页 | 分页卡片、大数据去 Web 端 |
| 单卡片元素数量上限 | 200 | 复杂布局需精简 | 用 note 替代 div，合并相邻元素 |
| 按钮文字长度上限 | 20 字符 | 按钮文本需极简 | "▶ 下一页"、"◀ 上一页" |
| 卡片可更新时间窗口 | 30 天 | 超期卡片不可再更新 | 日报等自然过期场景可接受 |
| 卡片更新频率上限 | 10次/秒/卡片 | 实时监控受限 | 报表推送频率够用；实时场景用 Web 端 |
| 回调响应超时 | 3 秒 | 复杂操作必须异步 | 快速路径（缓存）+ 延时 token（30分钟） |
| 流式卡片客户端版本要求 | ≥ 飞书 7.20 | 老客户端不支持 | 版本检测 + 回退到普通文本 |
| 流式卡片字符截断 | ≈10k 字符 | 长回复可能被截 | 分段 + 续写卡片 |

### 6.2 颜色规范

| 颜色模板 | Header `template` 值 | 使用场景 |
|----------|----------------------|----------|
| 蓝色 | `"blue"` | 日报、周报、数据卡片、知识搜索结果 |
| 红色 | `"red"` | 告警、异常通知、超预算预警 |
| 橙色 | `"orange"` | 审批待办、操作确认 |
| 绿色 | `"green"` | 操作成功、审批通过 |
| 紫色 | `"purple"` | 系统通知、续写卡片 |

### 6.3 事件订阅全景

```
Phase 1:  im.message.receive_v1              ✅ (已有)
Phase 2:  card.action.trigger                🆕
          application.bot_menu_v6            🆕（可选）
Phase 3:  approval_instance                  🆕
          im.chat.member.user.added_v1       🆕（可选）
```

### 6.4 环境变量速查

| 变量 | 阶段 | 用途 | 示例值 |
|------|------|------|--------|
| `FEISHU_REPORT_DEFAULT_CHAT_ID` | Phase 1 | 默认报表推送目标群 | `oc_xxxxxxxxxxxxxxxx` |
| `FEISHU_ADMIN_CHAT_ID` | Phase 1 | 管理员告警/审批通知群 | `oc_xxxxxxxxxxxxxxxx` |
| `FEISHU_APPROVAL_CODE` | Phase 3 | 飞书审批定义 code | `XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX` |
| `FEISHU_MAX_STREAMING_CHARS` | Phase 2 | 流式回复单卡最大字符数 | `9000` |

---

## 7. 风险矩阵与缓解措施

| 风险 | 概率 | 影响 | 缓解措施 | Phase |
|------|------|------|----------|-------|
| Channel SDK Beta 阶段不稳定 | 中 | 高 | Phase 1-2 使用原生 Open API；Phase 3 评估 SDK 成熟度后再决定 | P1-3 |
| 3 秒回调超时导致交互失败 | 中 | 高 | 快速路径走预缓存；慢速路径用延时 token；超时自动降级 toast 提示 | P2 |
| 流式卡片 7.20+ 版本要求 | 中 | 低 | 客户端版本检测，低版本回退普通文本；文档注明版本要求 | P2 |
| 10k 字符流式截断 | 低 | 中 | 9000 字符自动终卡 + 新建续写卡片；独立函数负责分段逻辑 | P2 |
| 审批人不在飞书或未绑定 | 中 | 中 | 超时自动提升到更高权限审批人；Web 端保有独立审批通道 | P3 |
| 飞书服务不可用 | 低 | 高 | Web 端为 fallback；消息发送失败告警通知管理员；指数退避重试 | P1-3 |
| 国内版/国际版 API 差异 | 中 | 中 | 优先适配国内版 (open.feishu.cn)；通过 `LARK_ENV` 配置切换 | P1-3 |
| `lark-oapi` SDK 版本不兼容 | 低 | 中 | 锁定大版本范围 `>=1.2.0,<2.0.0`；Phase 1 验证所有当前功能不受影响 | P1 |

---

## 8. 文件变更地图

### Phase 1

```
新增 (4 文件):
  backend/app/services/feishu_card_builder.py    ← 卡片模板引擎
  backend/app/services/feishu_report_engine.py    ← 报表调度器
  backend/app/models/feishu_report.py             ← ReportSchedule 模型
  backend/app/api/feishu_reports.py               ← 报表调度 API

修改 (7 文件):
  backend/app/services/feishu_event_handler.py    ← post 消息, TokenManager
  backend/app/models/__init__.py                  ← 注册 FeishuReportSchedule
  backend/app/main.py                             ← 注册 feishu_reports 路由
  backend/requirements.txt                        ← lark-oapi>=1.2.0,<2.0.0
  .env.template                                   ← FEISHU_ 环境变量
  frontend/src/components/HermesControl.tsx       ← "报表推送" Tab
  frontend/src/api/client.ts                      ← API client 新增端点（如需）
```

### Phase 2

```
新增 (3 文件):
  backend/app/services/feishu_command_router.py   ← 指令路由引擎
  backend/app/api/feishu_callback.py              ← 卡片 + 审批回调端点
  backend/app/models/feishu_command.py            ← CommandMapping 模型

修改 (4 文件):
  backend/app/services/feishu_card_builder.py     ← 交互式卡片模板
  backend/app/services/feishu_event_handler.py    ← OCR, 流式回复
  backend/app/services/feishu_worker.py            ← card.action.trigger 事件
  backend/app/main.py                             ← 注册 feishu_callback 路由
```

### Phase 3

```
新增 (2 文件):
  backend/app/services/feishu_approval.py          ← 审批流服务
  backend/app/models/feishu_approval.py            ← ApprovalRecord 模型

修改 (5+ 文件):
  backend/app/services/feishu_worker.py            ← approval_instance 事件
  backend/app/api/knowledge.py                    ← 批量删除接入审批
  backend/app/api/generated_files.py              ← 批量删除接入审批
  backend/app/api/feishu.py                       ← 审批记录端点
  backend/app/services/agent_service.py           ← InterruptibleAgentRun
```

---

## 9. 参考来源

### 飞书官方文档（已验证有效）
- [飞书开放平台概述](https://open.feishu.cn/document/platform-overveiw/overview) — 平台能力全景 + 应用组合搭配
- [发送消息 API — im/v1/messages](https://open.larkoffice.com/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/message/create) — 11 种消息类型参考
- [飞书卡片更新文档](https://open.larksuite.com/document/uAjLw4CM/ukzMukzMukzM/feishu-cards/update-feishu-card) — 3 种更新策略 + 双触发方式
- [飞书审批 API — approval/v4](https://open.feishu.cn/document/ukTMukTMukTM/uIjN4UjLyYDO14iM2gTN) — 审批实例 CRUD
- [飞书审批自动化解决方案](https://open.feishu.cn/solutions/detail/automation?lang=zh-CN) — IM 内嵌审批 + 三方审批
- [飞书 Channel SDK — Agent 集成](https://open.feishu.cn/document/mcp_open_tools/integrating-agents-with-feishu/integrate-feishu-channel) — 流式回复 + CardKit API
- [lark-openapi-mcp server](https://github.com/larksuite/lark-openapi-mcp) — 7 大领域预设工具集

### 参考实现
- [LangBot — lark.py](https://github.com/RockChinQ/LangBot) — 飞书流式回复 + card.action.trigger 完整实现参考
- [OpenAI — Human-in-the-Loop](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) — Agent 中断-恢复模式标准

### 项目内参考
- `DESIGN.md` — 总体系统架构
- `docs/superpowers/plans/2025-06-12-generated-files-plan.md` — 同规模功能实施计划模板
- `backend/app/services/feishu_gateway.py` — Bot 生命周期管理（理解现有架构）
- `backend/app/services/feishu_event_handler.py` — 消息处理流水线（理解现有逻辑）
- `backend/app/services/news_scheduler.py` — APScheduler 集成参考

---

## 10. 附录

### 10.1 开发进度追踪表

| Phase | Task | 状态 | 开始日期 | 完成日期 |
|-------|------|------|----------|----------|
| 1 | 1.1 FeishuCardBuilder | ⬜ 待开始 | | |
| 1 | 1.2 FeishuReportEngine | ⬜ 待开始 | | |
| 1 | 1.3 ReportSchedule 模型 | ⬜ 待开始 | | |
| 1 | 1.4 报表调度 API | ⬜ 待开始 | | |
| 1 | 1.5 Post 消息支持 | ⬜ 待开始 | | |
| 1 | 1.6 SDK Token 管理优化 | ⬜ 待开始 | | |
| 1 | 1.7 前端：报表推送 Tab | ⬜ 待开始 | | |
| 1 | 1.8 环境变量 + 版本锁定 | ⬜ 待开始 | | |
| 2 | 2.1 FeishuCommandRouter | ⬜ 待开始 | | |
| 2 | 2.2 卡片回调端点 | ⬜ 待开始 | | |
| 2 | 2.3 CommandMapping 模型 | ⬜ 待开始 | | |
| 2 | 2.4 交互式查询卡片模板 | ⬜ 待开始 | | |
| 2 | 2.5 流式回复 | ⬜ 待开始 | | |
| 2 | 2.6 图片 OCR 分析 | ⬜ 待开始 | | |
| 2 | 2.7 card.action.trigger 事件 | ⬜ 待开始 | | |
| 3 | 3.1 FeishuApprovalFlow | ⬜ 待开始 | | |
| 3 | 3.2 ApprovalRecord 模型 | ⬜ 待开始 | | |
| 3 | 3.3 审批事件订阅 | ⬜ 待开始 | | |
| 3 | 3.4 高危操作接入审批 | ⬜ 待开始 | | |
| 3 | 3.5 Agent 中断-恢复 | ⬜ 待开始 | | |

### 10.2 卡片组件 Tag 速查

| Tag | 用途 | 常见属性 |
|-----|------|----------|
| `column_set` | 多列布局容器 | `flex_mode="bisect"`, `background_style` |
| `column` | 单列 | `width`, `weight` |
| `table` | 数据表格 | `columns` (列定义数组), `rows` (数据数组) |
| `div` | 通用容器 | `text` 子元素 |
| `text` | 文本 | `tag: "lark_md"` 支持 Markdown, `tag: "plain_text"` |
| `hr` | 分割线 | 无属性 |
| `note` | 脚注（小字灰底） | `elements` 子元素数组 |
| `action` | 按钮容器 | `layout: "flow"` 流式布局 |
| `button` | 按钮 | `text`, `type: "primary"/"danger"/"default"`, `url`/`multi_url`/`value` |

### 10.3 按钮行为类型

| 类型 | 配置方式 | 效果 |
|------|----------|------|
| 跳转 URL | `"multi_url": {"url": "https://..."}` | 打开浏览器或飞书内 H5 |
| 回调（卡片内处理） | `"value": {"key": "xxx"}` | 触发 `card.action.trigger` 事件 |
| 跳转飞书内页面 | `"multi_url": {"url": "https://...feishu.cn/..."}` | 走卡片回调后在服务端处理 |

---

> **本文档是 GuankuLLM × 飞书融合功能的唯一权威开发参考。任何实施偏离需更新本文档并记录原因于对应 task 的注释中。**
>
> **每次开始 Phase 开发前，请先阅读本指南对应章节，确保理解目标、约束和依赖后再动手。**
