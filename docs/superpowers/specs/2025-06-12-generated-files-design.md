# 已生成文件模块 — 设计文档

**日期:** 2025-06-12
**状态:** 设计已确认
**关联需求:** 为每个账户提供已生成文件的管理、预览和带格式下载功能

---

## 1. 概述

### 1.1 目标

构建"已生成文件"模块，实现：

- 所有 AI 生成内容自动保存为生成文件记录（文本内容存数据库）
- 用户可在"我的文件"中查看、预览自己的生成文件
- 用户可选择文件类型（docx/xlsx/ppt）和格式模板，由独立 Hermes Agent 生成带格式文件并下载
- docx/PPT 的格式模板由管理员通过 Hermes Agent 获取建议后管理
- 管理员"文件管理"可按用户名查看所有人生成的文件
- 生成的文件存入本地 RAG 目录，成为知识库资产

### 1.2 远期架构兼容

- 文件存储路径与本地 RAG 目录对齐，通过 WireGuard 隧道访问
- 线上（云端）仅存数据库元信息，文件实体存本地
- 沉积数据支持管理员定期整理扩充本地 RAG 库

---

## 2. 数据模型

### 2.1 `GeneratedFile` 表

```python
class GeneratedFile(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    title: str                          # 文件标题
    content_text: str                   # AI 原始文本内容（核心：后续任何格式均基于此生成）
    source_module: str                  # 来源模块 (project/editor/chat/evaluation/...)
    source_id: int | None = None        # 来源记录 ID
    generated_path: str | None = None   # 最后一次生成的文件路径（在本地 RAG 目录）
    generated_format: str | None = None # 最后一次生成的文件类型 (docx/xlsx/ppt)
    created_at: datetime = Field(default_factory=datetime.now)
```

### 2.2 `FormatTemplate` 表

```python
class FormatTemplate(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str                           # 格式名称，如"工程建设可行性研究报告格式"
    file_type: str                      # 文件类型: docx | ppt
    config_json: str                    # 完整格式规范 JSON
    description: str = ""               # 适用场景描述
    is_active: bool = True              # 是否启用
    is_system: bool = False             # 是否为系统预置（不可删除）
    created_by: int | None = None       # 创建者（管理员）
    sort_order: int = 0                 # 排序权重
    usage_count: int = 0               # 被使用次数
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
```

### 2.3 系统预置格式

系统启动时自动创建以下预置格式（`is_system=True`）：

| 名称 | 类型 | 说明 |
|------|------|------|
| 公文格式 | docx | 标题:方正小标宋简体二号, 正文:仿宋GB2312四号, 行距28磅, 页边距3.7/3.5/2.8/2.6 |
| 通用报告格式 | docx | 标准 A4 报告排版 |

其余格式由管理员通过 Hermes Agent 动态建议后自行添加。

---

## 3. 架构与组件

### 3.1 视角分离

| 视角 | 路由 | 页面组件 | 说明 |
|------|------|---------|------|
| 普通用户 | `/my-files` | `MyFiles.tsx` | 查看自己的文件，预览、下载 |
| 管理员 | `/file-management` | `FileManagement.tsx` | 含两个Tab：文件浏览（按用户筛选）+ 格式管理 |

### 3.2 后端路由

```
/api/v1/generated-files
├── GET    /                         — 当前用户的文件列表（分页）
├── GET    /{id}                     — 文件详情（含 content_text）
├── DELETE /{id}                     — 删除文件
├── GET    /formats?file_type=docx   — 获取可用格式模板列表（用户侧，仅返回 is_active=True 的）
└── POST   /{id}/generate            — 生成格式化文件
       Body: { file_type: "docx", format_template_id: 3 }
       → 调用 file_formatter Agent → 写入本地RAG目录 → 更新 generated_path → 返回下载链接

/api/v1/generated-files/admin
├── GET    /all                      — 管理员查看所有用户的文件（可按 user_id 筛选，分页）
└── (格式管理)
    ├── GET    /formats              — 格式模板列表（管理视图，含 is_active=False 的）
    ├── POST   /formats              — 新增格式模板
    ├── PUT    /formats/{id}         — 编辑格式模板
    ├── DELETE /formats/{id}         — 删除格式模板（is_system=True 不可删）
    ├── PATCH  /formats/{id}/toggle  — 启用/停用格式
    ├── PUT    /formats/{id}/reorder — 调整排序
    └── POST   /formats/suggest      — 调用 Hermes Agent 获取格式建议
           Body: { name, file_type, scenario_description }
           → 调用 file_formatter Agent 职责1 → 返回完整格式规范 JSON

/api/v1/generated-files/download
└── GET    /{id}                     — 下载文件（读取本地 RAG 路径文件，返回 FileResponse）
```

### 3.3 Hermes `file_formatter` Agent

独立 Agent，仅负责两件事：

**职责1：格式建议**（管理员触发）
```
输入: { name, file_type: "docx"|"ppt", scenario_description }
输出: 完整格式规范 JSON
      {
        "name": "...",
        "file_type": "docx",
        "page_setup": { margin_top, margin_bottom, margin_left, margin_right, paper_size },
        "styles": [
          { element, font_name, font_size, bold, alignment, line_spacing,
            first_line_indent, spacing_before, spacing_after, ... }
        ],
        "numbering": { level1, level2, level3, level4 },
        "description": "..."
      }
```

**职责2：文件生成**（用户下载触发）
```
输入: { content_text, file_type, format_config_json }
处理: 在 Hermes 本地环境使用 python-docx / openpyxl / python-pptx 按规范生成文件
输出: 文件写入本地 RAG 目录 → 返回文件路径
```

### 3.4 后端服务分层

```
api/generated_files.py                — 路由层（薄），参数校验，权限校验
services/generated_file_service.py    — 业务层：CRUD、调用 Hermes、格式管理
services/file_agent.py                — Hermes 调用封装（file_formatter Agent）
models/generated_file.py              — SQLModel 模型定义
```

---

## 4. 用户交互流程

### 4.1 普通用户下载流程

```
1. 点击头像下拉菜单 → "我的文件"
2. 进入 MyFiles 页面，展示文件列表（表格：标题、来源模块、生成时间）
3. 点击某条记录 → 展开预览区，显示 content_text 纯文本内容
4. 点击"下载"按钮
   ┌─────────────────────────────────┐
   │  下载格式选择                     │
   │  ┌─────────────────────────────┐ │
   │  │ 文件类型: [docx] [xlsx] [ppt] │ │
   │  │                             │ │
   │  │ 格式模板: (选docx时显示)      │ │
   │  │ [公文格式]                   │ │
   │  │ [通用报告格式]               │ │
   │  │ [工程建设可行性研究报告格式]   │ │
   │  │ ... （从 FormatTemplate 表拉取）│
   │  │                             │ │
   │  │         [确定生成]            │ │
   │  └─────────────────────────────┘ │
   └─────────────────────────────────┘
5. 确认 → 后端调用 Hermes file_formatter Agent 生成文件
6. 生成完成后自动触发浏览器下载
```

### 4.2 管理员格式管理流程

```
1. 点击头像下拉菜单 → "文件管理"
2. 进入 FileManagement 页面，含两个 Tab：

   Tab1 [文件浏览]
   ┌──────────────────────────────────────┐
   │ 用户名筛选: [下拉选择用户]   [搜索]    │
   │ 文件列表（全部用户 + 分页）            │
   │ 可预览 / 下载 / 删除 / 分类标注        │
   └──────────────────────────────────────┘

   Tab2 [格式管理]
   ┌──────────────────────────────────────┐
   │ [+ 新增格式]                          │
   │                                      │
   │ 现有格式列表：                         │
   │ ┌──────────────────────────────────┐ │
   │ │ 名称 | 类型 | 使用次数 | 状态 | 操作 │
   │ │ 公文格式 | docx | 156 | 启用 | ...  │ │
   │ │ 通用报告 | docx | 42  | 启用 | ...  │ │
   │ │ ...                              │ │
   │ └──────────────────────────────────┘ │
   │                                      │
   │ 点击"新增格式" → 弹出表单：             │
   │ ┌──────────────────────────────────┐ │
   │ │ 格式名称: [_____________]         │ │
   │ │ 文件类型: [docx ▼] [ppt]         │ │
   │ │ 场景描述: [_____________]         │ │
   │ │                                  │ │
   │ │ [调用Hermes获取格式建议]           │ │
   │ │ → 返回格式规范JSON展示区           │ │
   │ │ → 管理员审阅，可手动调整           │ │
   │ │                                  │ │
   │ │ [保存到格式库]                     │ │
   │ └──────────────────────────────────┘ │
   └──────────────────────────────────────┘
```

---

## 5. AI 生成内容自动保存钩子

所有调用 Hermes/LLM 生成内容的服务需要接入保存钩子。

### 5.1 触发位置

在以下服务的 LLM 调用返回后，自动调用 `GeneratedFileService.auto_save()`：

| 服务 | 触发点 | source_module |
|------|--------|---------------|
| `agent_service.py` | 所有 agent 任务完成后 | "agent" |
| `project_service.py` | WBS/任务生成后 | "project" |
| `editor_service.py` | 文档编辑器生成后 | "editor" |
| `evaluation_service.py` | 后评价报告生成后 | "evaluation" |
| `knowledge_service.py` | 知识库分析输出后 | "knowledge" |
| `risk_service.py` | 风险报告生成后 | "risk" |
| `chat_service.py` | 聊天生成内容后 | "chat" |
| `contracts.py` (API) | 合同生成后 | "contract" |
| `training_service.py` | 培训内容生成后 | "training" |

### 5.2 保存接口

```python
# services/generated_file_service.py

class GeneratedFileService:
    @staticmethod
    def auto_save(
        user_id: int,
        title: str,
        content_text: str,
        source_module: str,
        source_id: int | None = None,
    ) -> GeneratedFile:
        """AI 生成内容自动保存"""
```

各服务在 AI 生成完成后调用此接口。如果生成内容为空或仅返回错误信息，不保存。

---

## 6. 文件存储策略

```
{RAG_ROOT}/generated_files/{user_id}/
├── 2025-06-12-143022-公文格式-某某项目可行性研究.docx
├── 2025-06-12-150530-通用报告格式-项目月报.docx
├── 2025-06-12-163045-default-数据分析.xlsx
└── ...
```

- `RAG_ROOT` 从 `settings.RAG_STORAGE_PATH` 环境变量读取
- 文件名格式：`{timestamp}-{格式简称}-{文件标题}.{扩展名}`
- 数据库 `generated_path` 存相对路径

---

## 7. 前端变更清单

### 7.1 新增文件

| 文件 | 说明 |
|------|------|
| `frontend/src/components/MyFiles.tsx` | 普通用户"我的文件"页面 |
| `frontend/src/components/FileManagement.tsx` | 管理员"文件管理"页面（含Tab） |
| `frontend/src/components/FormatManager.tsx` | 格式管理Tab内容（格式列表+新增/编辑表单） |
| `frontend/src/components/DownloadFormatModal.tsx` | 下载格式选择弹窗（选类型→选模板→确认） |

### 7.2 修改文件

| 文件 | 修改内容 |
|------|---------|
| `frontend/src/App.tsx` | 添加路由 `/my-files`、`/file-management`；用户菜单增加入口；管理员菜单增加"文件管理" |
| `frontend/src/components/Dashboard.tsx` | 可选择性在工作台展示最近生成文件卡片 |

### 7.3 后端新增文件

| 文件 | 说明 |
|------|------|
| `backend/app/models/generated_file.py` | GeneratedFile + FormatTemplate 模型 |
| `backend/app/api/generated_files.py` | API 路由 |
| `backend/app/services/generated_file_service.py` | 业务逻辑层 |
| `backend/app/services/file_agent.py` | Hermes file_formatter Agent 封装 |

### 7.4 后端修改文件

| 文件 | 修改内容 |
|------|---------|
| `backend/app/main.py` | 注册 generated_files 路由 |
| `backend/app/models/__init__.py` | 导入新模型 |
| `backend/app/core/config.py` | 新增 `RAG_STORAGE_PATH` 配置项 |
| 各 `backend/app/services/*.py` | 在 LLM 生成返回后调用 `auto_save()` |

---

## 8. 关键约束与边界

1. **content_text 不设长度限制** — 完整保留 AI 生成文本，后续可基于此内容重生成任何格式
2. **文件只在下载时生成** — 首次保存仅存文本到数据库，不生成本地文件，按需生成
3. **格式模板与用户无关** — 所有用户共享同一套格式模板库，由管理员维护
4. **is_system 模板不可删除** — 仅可启用/停用，保证基础格式始终可用
5. **API 需鉴权** — 用户只能看自己的文件；管理员路由需验证 `role == ADMIN`
6. **Hermes 调用需超时** — 文件生成和格式建议均设置合理超时（格式建议 60s，文件生成 120s）

---

## 9. 测试要点

- [ ] `auto_save()` 在各服务中被正确调用
- [ ] 用户只能查看/删除自己的文件
- [ ] 管理员可以查看所有用户的文件
- [ ] 管理员可 CRUD 格式模板，is_system 模板不可删除
- [ ] Hermes format_suggest 返回符合规范的 JSON
- [ ] Hermes file_generate 成功生成 docx/xlsx/ppt 文件
- [ ] 文件下载返回正确的 Content-Type 和文件名
- [ ] 文件生成失败时有清晰错误提示，不阻塞用户
- [ ] 分页查询正常工作

---

## 10. 部署注意事项

- `RAG_STORAGE_PATH` 环境变量需在服务器和本地均正确配置
- Hermes Agent 所在环境需安装 `python-docx`、`openpyxl`、`python-pptx`
- WireGuard 隧道需在 Hermes 调用文件生成时保持连通
- 字体文件（方正小标宋、仿宋GB2312 等）需在 Hermes 运行环境中预装
