# 飞书个人推送订阅 — 设计文档

**日期:** 2026-07-07
**状态:** 已确认
**分支:** 待创建

---

## 1. 概述

新增"飞书个人推送订阅"模块，允许用户自行配置定时推送规则。系统按调度通过执行秘书 Bot 向用户飞书私聊发送个人化内容（预设模板或 AI 自由生成）。

### 1.1 与现有 FeishuReportSchedule 的区别

| 维度 | FeishuReportSchedule（现有） | FeishuPushSubscription（新增） |
|------|---------------------------|-------------------------------|
| 发起者 | 管理员 | 任何用户 |
| 目标 | 群聊 (chat_id) | 1:1 私聊 (open_id) |
| 内容 | 全局报表（日报/周报/Token/告警） | 个人化内容（项目摘要/待办/日程/知识库/自定义） |
| 发送 Bot | 任意已配置 Bot | 默认执行秘书 (`executive_secretary`) |

### 1.2 关键决策

| 决策点 | 选择 |
|--------|------|
| 推送内容模式 | **混合模式**：预设模板 + AI 自定义 |
| 接收目标 | **仅飞书 1:1 私聊** |
| 频率设置 | **预设选项**（每小时/每天/每周等），高级用户可选 cron |
| 发送 Bot | **执行秘书** (`executive_secretary`) |
| 预设模板 | 每日项目摘要 / 待办提醒 / Token 用量 / 日程提醒 / 知识库更新 / 自定义(AI) |

---

## 2. 数据模型

### 2.1 FeishuPushSubscription

```python
class FeishuPushSubscription(SQLModel, table=True):
    """飞书个人推送订阅 — 用户自行配置的定时推送规则。"""
    __tablename__ = "feishu_push_subscription"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    bot_id: int = Field(
        foreign_key="feishu_bot_config.id",
        description="发送 Bot，默认执行秘书",
    )
    template_type: str = Field(
        max_length=50,
        description="daily_project / todo_reminder / token_usage / schedule_reminder / knowledge_update / custom",
    )
    frequency: str = Field(
        max_length=30,
        description="hourly / daily_9am / daily_6pm / workday_9am / weekly_mon / mon_wed_fri",
    )
    cron_expression: Optional[str] = Field(
        default=None, max_length=100,
        description="高级模式下的自定义 cron，优先级高于 frequency",
    )
    custom_prompt: Optional[str] = Field(
        default=None,
        description="仅 template_type=custom 时使用，用户自然语言描述推送内容",
    )
    is_enabled: bool = Field(default=True)
    last_sent_at: Optional[datetime] = Field(default=None)
    last_error: Optional[str] = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
```

### 2.2 Pydantic 辅助模型

```python
class PushSubscriptionCreate(SQLModel):
    template_type: str
    frequency: str = "workday_9am"
    cron_expression: Optional[str] = None
    custom_prompt: Optional[str] = None

class PushSubscriptionUpdate(SQLModel):
    template_type: Optional[str] = None
    frequency: Optional[str] = None
    cron_expression: Optional[str] = None
    custom_prompt: Optional[str] = None
    is_enabled: Optional[bool] = None

class PushSubscriptionRead(SQLModel):
    id: int
    user_id: int
    template_type: str
    frequency: str
    cron_expression: Optional[str]
    custom_prompt: Optional[str]
    is_enabled: bool
    last_sent_at: Optional[datetime]
    last_error: Optional[str]
    created_at: datetime
    updated_at: datetime
```

### 2.3 频率预设映射

```python
FREQUENCY_CRON_MAP = {
    "hourly": "0 * * * *",
    "daily_9am": "0 9 * * *",
    "daily_6pm": "0 18 * * *",
    "workday_9am": "0 9 * * 1-5",
    "weekly_mon": "0 9 * * 1",
    "mon_wed_fri": "0 9 * * 1,3,5",
}
```

---

## 3. API 路由

路径前缀: `{API_V1_STR}/feishu/push`

| 方法 | 路径 | 说明 | 鉴权 |
|------|------|------|------|
| `GET` | `/subscriptions` | 当前用户订阅列表 | 登录用户 |
| `POST` | `/subscriptions` | 创建订阅 | 登录用户 |
| `PUT` | `/subscriptions/{id}` | 修改订阅 | 订阅所有者 |
| `DELETE` | `/subscriptions/{id}` | 删除订阅 | 订阅所有者 |
| `POST` | `/subscriptions/{id}/test` | 立即测试推送 | 订阅所有者 |
| `GET` | `/templates` | 可用模板列表 | 登录用户 |
| `GET` | `/frequencies` | 可用频率选项 | 登录用户 |

### 创建订阅时的默认 Bot

用户创建订阅时，API 自动查找 `agent_key = "executive_secretary"` 且 `is_enabled = True` 的 Bot 配置，填入 `bot_id`。若无可用 Bot 则返回错误提示。

---

## 4. 推送引擎

### 4.1 FeishuPushEngine

```python
class FeishuPushEngine:
    """飞书个人推送引擎。复用 daemon 调度线程，每分钟 tick。"""

    @classmethod
    def tick(cls) -> None:
        """每分钟调用，匹配所有启用的订阅，命中则通过 asyncio 发送。"""

    @classmethod
    async def execute_subscription(cls, sub: FeishuPushSubscription, bot: FeishuBotConfig) -> None:
        """执行单条订阅：查 binding → 按模板类型生成内容 → 发送 1:1 私聊。"""
```

### 4.2 模板内容生成

| template_type | 生成方式 |
|---------------|---------|
| `daily_project` | 查询用户参与项目的今日变更（状态、新任务等） |
| `todo_reminder` | 查询用户今日到期/即将到期的 WBS 任务 |
| `token_usage` | 查询用户 Token 消耗（今日/本月统计） |
| `schedule_reminder` | 查询用户今日日程 |
| `knowledge_update` | 查询用户关注知识库的最新变更 |
| `custom` | 调用 Hermes Agent（执行秘书），用 `custom_prompt` 生成内容后推送 |

### 4.3 Cron 匹配逻辑

```python
def _should_fire(sub: FeishuPushSubscription) -> bool:
    """频率和自定义 cron 的匹配逻辑。"""
    expr = sub.cron_expression or FREQUENCY_CRON_MAP.get(sub.frequency)
    if not expr:
        return False
    return _cron_match(expr)  # 复用 feishu_report_engine._cron_match
```

### 4.4 发送 1:1 私聊

```python
async def _send_to_user(bot: FeishuBotConfig, user_id: int, content: str | dict) -> bool:
    """通过 FeishuUserBinding 查 open_id，调用飞书 IM API 发 1:1 消息。"""
    # 1. 从 FeishuUserBinding 查用户的 feishu_open_id
    # 2. 获取 tenant_access_token（复用现有缓存）
    # 3. POST /im/v1/messages?receive_id_type=open_id
    # 4. 支持 text 和 interactive 两种 msg_type
```

---

## 5. 定时调度集成

在 `daemon.py` 的 `manage_schedulers()` 中新增：

```python
try:
    from app.services.feishu_push_engine import FeishuPushEngine
    scheduler.add_job(
        FeishuPushEngine.tick, "interval", minutes=1,
        id="push_tick", replace_existing=True,
    )
    logger.info("Push scheduler OK")
except Exception as e:
    logger.warning("Push scheduler: %s", e)
```

---

## 6. 文件清单

### 新增文件

| 文件 | 说明 |
|------|------|
| `backend/app/models/feishu_push.py` | 数据模型 + Pydantic schemas |
| `backend/app/api/feishu_push.py` | API 路由 |
| `backend/app/services/feishu_push_engine.py` | 推送引擎 |

### 修改文件

| 文件 | 变更 |
|------|------|
| `backend/app/models/__init__.py` | 导入新模型 |
| `backend/app/main.py` | 注册路由 |
| `backend/app/daemon.py` | 注册 push tick job |

---

## 7. 边界条件与错误处理

- **用户未绑定飞书**：跳过推送，记录 `last_error = "用户未绑定飞书"`，不重试
- **Bot 不可用**：跳过推送，记录错误，不重试
- **custom 类型 Hermes 超时**：60s 超时，记录错误，跳过本轮
- **重复订阅保护**：同一用户 + 同一 template_type 限制最多 1 条（API 层校验）
- **频率限制**：飞书 API 有频率限制，PushEngine 需内置最小时隔保护（同一用户 1 分钟内不发重复消息）
- **空结果处理**：模板查询无数据时仍发一条简短消息告知"今日暂无更新"，避免用户以为推送坏了

---

## 8. 前端（不在本次后端设计范围内，仅列要点）

- 用户侧：个人设置 → 飞书推送订阅 → 新增/编辑/删除/测试
- 模板选择：卡片式预览 + 下拉选择
- 频率选择：预设按钮组
- 自定义推送：textarea 输入自然语言描述
- 发送 Bot 显示为"执行秘书"，不可更改
