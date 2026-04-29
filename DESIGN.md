# 工程咨询软件系统设计文档

## 1. 系统概述
本软件旨在为工程咨询行业提供全流程数字化支持，涵盖项目管理、智能查询、知识库管理、公文编辑、风险管控及项目后评价等核心功能。

## 2. 技术架构
- **前端**: React + Vite + Ant Design (企业级UI)
- **后端**: Python FastAPI (高性能，适合集成AI/数据分析功能)
- **数据库**: SQLite (初期开发) / PostgreSQL (生产环境)
- **ORM**: SQLModel (结合 Pydantic 和 SQLAlchemy)

## 3. 模块功能与数据库设计

### 3.1 项目管理辅助模块 (Project Management)
**功能**: 录入/查询项目、WBS生成、进度计划、日志管理。

**数据表设计**:
- `Project` (项目表): ID, 名称, 地点, 类型, 状态, 开始日期, 结束日期, 负责人ID
- `Task` (任务表/WBS): ID, 项目ID, 父任务ID, 名称, 负责人, 开始时间, 结束时间, 状态
- `WorkLog` (工作日志): ID, 项目ID, 用户ID, 日期, 内容, 附件路径

### 3.2 智能查询模块 (Intelligent Query)
**功能**: 需求分析、政策查询、数据查询。
*注：此模块主要依赖后端逻辑与知识库检索*

### 3.3 数据库/知识库模块 (Knowledge Base)
**功能**: 文件上传分类、供应商管理。

**数据表设计**:
- `KnowledgeItem` (知识库条目): ID, 标题, 类型(政策/经验/调研/成果), 内容摘要, 文件路径, 标签
- `Supplier` (供应商): ID, 名称, 规模, 经营范围, 联系方式, 标志性工程, 信用评级, 价格评级, 短评

### 3.4 文件编辑模块 (Document Editing)
**功能**: 公文生成、咨询报告编制。

**数据表设计**:
- `DocumentTemplate` (文档模板): ID, 类型(公函/报告), 模板内容/路径
- `GeneratedDocument` (生成文档): ID, 项目ID, 类型, 内容, 存储路径

### 3.5 风险提示系统 (Risk System)
**功能**: 风险识别、记录、分级。

**数据表设计**:
- `RiskRecord` (风险记录): ID, 项目ID, 风险类型(进度/质量/安全), 等级, 描述, 触发时间, 状态

### 3.6 项目后评价系统 (Post-Evaluation)
**功能**: 效益分析、执行效率分析。

**数据表设计**:
- `ProjectEvaluation` (项目评价): ID, 项目ID, 利润分析, 商誉影响, 战略符合度, 评价内容

## 4. 接口设计规划 (API)

### Project API
- `POST /projects/`: 创建项目
- `GET /projects/`: 获取项目列表
- `GET /projects/{id}`: 获取项目详情
- `POST /projects/{id}/tasks`: 生成/添加任务

### Knowledge API
- `POST /knowledge/upload`: 上传文件并自动分类
- `GET /knowledge/search`: 智能查询

### Supplier API
- `GET /suppliers/`: 查询供应商
- `POST /suppliers/`: 登记供应商

### Risk API
- `GET /risks/`: 获取风险提示列表

## 5. 目录结构
```
/backend
  /app
    /models       # 数据库模型
    /api          # 接口路由
    /services     # 业务逻辑(分析、生成)
    /core         # 配置
  main.py
/frontend
  /src
    /components
    /pages
    /api
```
