# 飞书权限与运行中心 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将项目成员权限、飞书一对一身份、可审计运行中心与 Token 统计落实为统一后端规则，并下线企业微信。

**Architecture:** 后端新增一个可复用的授权服务，所有项目读取、写入和飞书 Agent 调用均使用它。调用日志和任务运行记录使用数据库持久化，Hermes 中心以管理员 API 读取真实数据。前端仅根据服务端已授权的 API 呈现能力。

**Tech Stack:** FastAPI、SQLModel、SQLite、React、TypeScript、Ant Design、pytest。

---

### Task 1: 权限基础与数据迁移

**Files:**
- Modify: `backend/app/models/user.py`
- Modify: `backend/app/models/project.py`
- Create: `backend/app/models/operations.py`
- Create: `backend/app/services/authorization_service.py`
- Modify: `backend/app/main.py`
- Test: `backend/test_authorization_service.py`

- [ ] **Step 1: 写入角色、项目成员与调用记录的失败测试**
- [ ] **Step 2: 新增 `COMPANY_LEADER`、`ProjectMember`、`InvocationLog` 与 `TaskRun` 模型，并在启动时建表**
- [ ] **Step 3: 实现 `can_read_project`、`can_write_project`、`can_manage_project_members` 与 `can_access_hermes`；工程师只查 `ProjectMember`，项目经理查 `Project.manager_id`**
- [ ] **Step 4: 运行 `pytest backend/test_authorization_service.py -v`，预期通过**

### Task 2: 收口项目、人员和 Agent 权限

**Files:**
- Modify: `backend/app/api/projects.py`
- Modify: `backend/app/api/personnel.py`
- Modify: `backend/app/api/dashboard.py`
- Modify: `backend/app/services/agent_service.py`
- Modify: `backend/app/core/mcp_tools.py`
- Test: `backend/test_project_scope.py`

- [ ] **Step 1: 写入工程师不能因任务分配读项目、项目经理仅能写负责项目、领导只能读的失败测试**
- [ ] **Step 2: 将上述模块的局部角色判断替换为授权服务调用，并为项目成员提供受权维护接口**
- [ ] **Step 3: 管理员唯一可写 `manager_id`；项目经理可以维护人员分工但不能改该字段**
- [ ] **Step 4: 运行 `pytest backend/test_project_scope.py -v`，预期通过**

### Task 3: 飞书身份门禁、调用审计与 Token 记录

**Files:**
- Modify: `backend/app/models/feishu.py`
- Modify: `backend/app/api/feishu.py`
- Modify: `backend/app/services/feishu_worker.py`
- Modify: `backend/app/services/feishu_event_handler.py`
- Create: `backend/app/services/invocation_service.py`
- Test: `backend/test_feishu_authorization.py`

- [ ] **Step 1: 写入未绑定、停用、冲突绑定不调用 Agent 的失败测试**
- [ ] **Step 2: 为有效绑定增加数据库唯一约束和事务内冲突检查；拒绝事件写审计**
- [ ] **Step 3: 在飞书入口创建/完成 `InvocationLog`，记录真实姓名、范围、任务、模型、输入/输出/总 Token 和错误**
- [ ] **Step 4: 运行 `pytest backend/test_feishu_authorization.py -v`，预期通过**

### Task 4: 并发任务与 Hermes 飞书运营视图

**Files:**
- Modify: `backend/app/services/hermes_task_tracker.py`
- Modify: `backend/app/api/hermes_control.py`
- Modify: `frontend/src/components/HermesControl.tsx`
- Modify: `frontend/src/components/TokenUsagePage.tsx`
- Test: `backend/test_task_run.py`

- [ ] **Step 1: 写入多任务并发、心跳、超时和 Token 汇总失败测试**
- [ ] **Step 2: 用 `TaskRun` 替换单一 `running` 槽位，并让长任务更新心跳和终态**
- [ ] **Step 3: 增加管理员运行和飞书 Token API；所有非管理员返回 403**
- [ ] **Step 4: Hermes 中心显示真实姓名、任务状态、卡顿、飞书 Token；流量统计页显示暂时停用**
- [ ] **Step 5: 运行 `pytest backend/test_task_run.py -v` 和前端构建，预期通过**

### Task 5: 企业微信彻底下线与前端角色收口

**Files:**
- Modify: `backend/app/main.py`
- Delete: `backend/app/api/wecom.py`
- Delete: `backend/app/api/wecom_binding.py`
- Delete: `backend/app/services/wecom_*.py`
- Delete: `backend/app/models/wecom*.py`
- Modify: `frontend/src/App.tsx`
- Delete: `frontend/src/components/WeComBindingWidget.tsx`
- Modify: `frontend/src/context/UserContext.tsx`
- Modify: `frontend/src/types/index.ts`
- Test: `backend/test_wecom_removed.py`

- [ ] **Step 1: 写入企业微信路由不再注册、角色菜单正确隐藏的失败测试**
- [ ] **Step 2: 删除企业微信运行代码和入口；清理启动注册、配置、部署脚本和文档引用**
- [ ] **Step 3: 加入公司领导枚举与 UI 路由守卫；禁止 Hermes 与系统设置**
- [ ] **Step 4: 运行后端测试与 `npm --prefix frontend run build`，预期通过**

### Task 6: 集成验证与提交

**Files:**
- Modify: `docs/superpowers/specs/2026-07-21-feishu-permission-operations-design.md`

- [ ] **Step 1: 运行权限、飞书、任务和移除测试全套**
- [ ] **Step 2: 运行 Python 编译检查与前端生产构建**
- [ ] **Step 3: 审查变更，确保未包含用户已有的未提交文件**
- [ ] **Step 4: 按功能粒度提交本轮新增文件**
