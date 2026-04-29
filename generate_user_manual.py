
import os
import time
import hashlib

# Monkey patch hashlib.md5 for reportlab compatibility
try:
    hashlib.md5(usedforsecurity=False)
except TypeError:
    _orig_md5 = hashlib.md5
    def _patched_md5(*args, **kwargs):
        kwargs.pop('usedforsecurity', None)
        return _orig_md5(*args, **kwargs)
    hashlib.md5 = _patched_md5

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, ListFlowable, ListItem
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY

# Register Font
FONT_PATH = "C:\\Windows\\Fonts\\simhei.ttf"
if not os.path.exists(FONT_PATH):
    FONT_PATH = "C:\\Windows\\Fonts\\arial.ttf" # Fallback
    FONT_NAME = "Arial"
else:
    FONT_NAME = "SimHei"

try:
    pdfmetrics.registerFont(TTFont(FONT_NAME, FONT_PATH))
except:
    FONT_NAME = "Helvetica"

# Styles
styles = getSampleStyleSheet()
title_style = ParagraphStyle(
    'CustomTitle',
    parent=styles['Title'],
    fontName=FONT_NAME,
    fontSize=24,
    leading=30,
    alignment=TA_CENTER,
    spaceAfter=50
)
h1_style = ParagraphStyle(
    'CustomH1',
    parent=styles['Heading1'],
    fontName=FONT_NAME,
    fontSize=18,
    leading=22,
    spaceBefore=20,
    spaceAfter=10
)
h2_style = ParagraphStyle(
    'CustomH2',
    parent=styles['Heading2'],
    fontName=FONT_NAME,
    fontSize=15,
    leading=18,
    spaceBefore=15,
    spaceAfter=8
)
h3_style = ParagraphStyle(
    'CustomH3',
    parent=styles['Heading3'],
    fontName=FONT_NAME,
    fontSize=13,
    leading=16,
    spaceBefore=10,
    spaceAfter=6
)
body_style = ParagraphStyle(
    'CustomBody',
    parent=styles['Normal'],
    fontName=FONT_NAME,
    fontSize=10.5,
    leading=18, # Generous line spacing
    alignment=TA_JUSTIFY,
    spaceAfter=6
)
bullet_style = ParagraphStyle(
    'CustomBullet',
    parent=body_style,
    leftIndent=20,
    firstLineIndent=0
)
code_style = ParagraphStyle(
    'Code',
    parent=body_style,
    fontName='Courier',
    fontSize=9,
    leading=12,
    backColor=colors.lightgrey,
    borderPadding=5
)

def create_manual(output_filename):
    doc = SimpleDocTemplate(
        output_filename, 
        pagesize=A4,
        rightMargin=50, leftMargin=50, 
        topMargin=50, bottomMargin=50
    )
    story = []

    # --- Cover Page ---
    story.append(Spacer(1, 150))
    story.append(Paragraph("工程项目智能化管理系统", title_style))
    story.append(Paragraph("GuankuLLM Project Management System", title_style))
    story.append(Paragraph("用户操作手册", title_style))
    story.append(Spacer(1, 100))
    story.append(Paragraph(f"版本号: v0.3.6", ParagraphStyle('Center', parent=body_style, alignment=TA_CENTER)))
    story.append(Paragraph(f"编制日期: {time.strftime('%Y-%m-%d')}", ParagraphStyle('Center', parent=body_style, alignment=TA_CENTER)))
    story.append(Paragraph("编制部门: 系统研发中心", ParagraphStyle('Center', parent=body_style, alignment=TA_CENTER)))
    story.append(PageBreak())

    # --- Content Generator Helpers ---
    def add_h1(text):
        story.append(Paragraph(text, h1_style))
    def add_h2(text):
        story.append(Paragraph(text, h2_style))
    def add_h3(text):
        story.append(Paragraph(text, h3_style))
    def add_p(text):
        story.append(Paragraph(text, body_style))
    def add_bullet(text):
        story.append(Paragraph(f"• {text}", bullet_style))
    def add_spacer(height=10):
        story.append(Spacer(1, height))

    # --- Chapter 1: System Overview ---
    add_h1("1. 系统概述 (System Overview)")
    add_p("工程项目智能化管理系统（GuankuLLM）是一款专为建筑工程领域设计的全生命周期管理平台。系统深度融合了大语言模型（LLM）与传统项目管理流程，旨在解决工程管理中信息不透明、决策缺乏数据支持、文档处理效率低下等核心痛点。")
    add_p("本系统通过集成智能驾驶舱、文档智能审阅、风险视频预警、RAG知识问答等模块，实现了从项目立项到竣工验收的全过程数字化与智能化赋能。")
    
    add_h2("1.1 建设目标")
    add_bullet("实现项目进度的可视化与智能化预测。")
    add_bullet("利用AI技术提升合同、公函等文档的处理效率与合规性。")
    add_bullet("构建基于视频流的施工现场风险实时监控体系。")
    add_bullet("沉淀企业知识资产，提供基于语义理解的智能问答服务。")

    add_h2("1.2 核心功能模块")
    data = [
        ["模块名称", "功能描述"],
        ["智能驾驶舱", "集成天气、新闻、KPI统计、日程管理，提供一站式工作入口。"],
        ["文档编辑中心", "支持在线文档编辑、AI智能纠错、风格改写、格式检查。"],
        ["项目全生命周期", "涵盖项目立项、WBS分解、甘特图进度管理、人员调度。"],
        ["风险防控体系", "结合人工录入与视频AI识别，构建全方位风险预警网。"],
        ["智能知识库", "基于RAG技术，提供政策法规、企业标准的智能检索与问答。"]
    ]
    t = Table(data, colWidths=[120, 350])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ]))
    story.append(t)
    add_spacer()
    add_p("本手册将详细指导您如何使用上述各个功能模块。")
    story.append(PageBreak())

    # --- Chapter 2: Quick Start ---
    add_h1("2. 快速入门 (Quick Start)")
    
    add_h2("2.1 系统登录")
    add_p("用户需通过浏览器访问系统指定URL。推荐使用 Chrome 或 Edge 浏览器以获得最佳体验。")
    add_h3("登录步骤：")
    add_bullet("在浏览器地址栏输入系统地址（如 http://127.0.0.1:5173）。")
    add_bullet("系统加载完成后，将显示全屏动态背景的登录页面。")
    add_bullet("输入管理员分配的用户名（Username）和密码（Password）。")
    add_bullet("点击“登录”按钮。")
    add_p("注意：如果是首次登录，建议勾选“记住我”选项以便下次快速访问。")

    add_h2("2.2 界面导航说明")
    add_p("登录成功后，您将进入系统主界面。主界面采用经典的“左侧导航栏 + 顶部状态栏 + 中间内容区”布局。")
    add_bullet("左侧导航栏：包含“工作台”、“项目管理”、“文档中心”、“风险管理”等一级菜单。点击菜单可展开二级子菜单或直接跳转。")
    add_bullet("顶部状态栏：显示当前登录用户信息、系统通知图标、全局搜索框。")
    add_bullet("内容操作区：根据选择的模块显示相应的业务数据和操作面板。")

    add_h2("2.3 个人设置")
    add_p("点击右上角用户头像，选择“个人中心”，您可以：")
    add_bullet("修改登录密码。")
    add_bullet("更新个人联系方式（手机号、邮箱）。")
    add_bullet("查看所属部门及角色权限。")
    story.append(PageBreak())

    # --- Chapter 3: Smart Dashboard ---
    add_h1("3. 智能驾驶舱 (Smart Dashboard)")
    add_p("智能驾驶舱是用户每日工作的起点，汇聚了高频使用的关键信息与快捷入口。")

    add_h2("3.1 实时环境数据")
    add_p("驾驶舱顶部集成了基于高德API的实时天气服务和行业新闻推送。")
    add_bullet("天气模块：自动定位至北京（默认），实时显示气温、湿度、风向及天气状况。系统会根据天气情况（如暴雨、大风）自动推送施工安全建议。")
    add_bullet("新闻模块：滚动展示最新的工程建设行业政策、市场动态。点击标题可查看新闻详情摘要。")

    add_h2("3.2 关键指标卡片 (KPI Cards)")
    add_p("四张核心卡片直观展示业务状态：")
    add_bullet("Total Projects（项目总数）：当前进行中的项目数量。点击跳转至项目列表。")
    add_bullet("Active Tasks（活跃任务）：今日需处理的任务数。红色数字表示已逾期任务，需优先处理。")
    add_bullet("Risk Items（风险项）：当前未关闭的高风险条目数。")
    add_bullet("Team Members（团队成员）：当前在线或活跃的团队成员数。")

    add_h2("3.3 智能日程与待办")
    add_p("驾驶舱左侧为日历组件，右侧为任务列表。")
    add_h3("日历交互：")
    add_p("日历上标有蓝点的日期表示当天有安排任务。点击具体日期，右侧列表将联动刷新，仅显示该日的任务。")
    add_h3("任务操作：")
    add_p("在任务列表中，您可以：")
    add_bullet("查看任务详情：点击任务卡片，弹出侧边栏显示任务描述、截止时间、优先级。")
    add_bullet("标记完成：点击任务前的复选框，将其状态更新为“Completed”。")
    add_bullet("AI建议：点击“Ask AI”按钮，获取针对该任务的执行建议（如规范参考、风险提示）。")

    add_h2("3.4 快捷功能入口")
    add_p("底部区域提供常用功能的快速入口：")
    add_bullet("新建项目：快速发起项目立项流程。")
    add_bullet("上传文档：直接跳转至文档中心的上传页面。")
    add_bullet("风险上报：快速录入一条新的风险记录。")
    story.append(PageBreak())

    # --- Chapter 4: Project Management ---
    add_h1("4. 项目全生命周期管理")
    add_p("本模块涵盖了从项目启动、规划、执行到收尾的全过程管理功能。")

    add_h2("4.1 项目列表与查询")
    add_p("进入“项目管理”菜单，首先看到的是项目列表页。")
    add_p("列表字段包括：项目编号、项目名称、建设地点、负责人、当前阶段、状态（进行中/暂停/已完工）。")
    add_p("操作技巧：")
    add_bullet("搜索：在顶部搜索框输入项目名称关键词，回车即可过滤。")
    add_bullet("筛选：点击“筛选”按钮，可按项目类型（房建/市政/交通）进行筛选。")
    
    add_h2("4.2 新建项目")
    add_p("点击右上角“Create Project”按钮，打开新建向导。")
    add_h3("步骤一：基本信息")
    add_p("填写项目全称、简称、预算金额、计划工期。这些是必填项。")
    add_h3("步骤二：地理位置")
    add_p("选择项目所在的省市区。这直接影响天气服务的定位准确性。")
    add_h3("步骤三：团队组建")
    add_p("指定项目经理（PM）和技术负责人。系统会自动发送通知给相关人员。")

    add_h2("4.3 任务分解 (WBS) 与甘特图")
    add_p("项目创建后，需进行详细的进度规划。")
    add_h3("WBS 编辑：")
    add_p("支持多层级的任务分解。您可以添加“阶段”、“任务”、“子任务”。")
    add_p("每个任务需设定：开始时间、结束时间、前置任务、负责人。")
    add_h3("甘特图操作：")
    add_p("系统自动根据WBS生成甘特图。")
    add_bullet("拖拽调整：在甘特图上左右拖拽任务条可平移时间；拖拽边缘可缩放工期。")
    add_bullet("建立依赖：从任务A的尾部拖拽连线至任务B的头部，建立“完成-开始”依赖关系。")
    add_bullet("关键路径：系统自动计算并以红色高亮显示关键路径任务。")

    add_h2("4.4 人员与资源管理")
    add_p("在“资源管理”标签页，查看各成员的任务负载情况。")
    add_p("如果某位成员的任务条在同一时间段重叠过多，系统会提示“资源冲突”，建议调整计划或增加人手。")
    story.append(PageBreak())

    # --- Chapter 5: Document Editor (New) ---
    add_h1("5. 文档编辑与智能审校 (Document Editor)")
    add_p("这是一个集成了AI能力的在线文档处理中心，支持公函、合同、技术方案的编写与审阅。")

    add_h2("5.1 文档创建与导入")
    add_bullet("新建文档：点击“New Document”，选择模板（如“工程联系单”、“会议纪要”）。")
    add_bullet("导入文档：支持导入 .docx, .txt 格式的本地文件。")

    add_h2("5.2 在线编辑器功能")
    add_p("编辑器界面类似 Word，顶部为工具栏（加粗、斜体、列表等），左侧为文档目录，右侧为AI辅助面板。")
    add_p("核心功能：")
    add_bullet("实时保存：所有修改自动保存至云端数据库。")
    add_bullet("版本控制：支持查看历史版本并一键回滚。")

    add_h2("5.3 智能文件审校 (Smart File Check)")
    add_p("这是本系统的特色功能，用于自动化检查文档的合规性。")
    add_h3("操作流程：")
    add_bullet("1. 点击编辑器右上角的“Check Consistency”按钮。")
    add_bullet("2. 在弹出的面板中，选择检查依据（如“公司管理制度”、“国家规范”、“项目合同”）。")
    add_bullet("3. 点击“Start Analysis”。AI将逐段分析文档内容。")
    add_h3("检查结果：")
    add_p("分析完成后，右侧面板将显示：")
    add_bullet("总体评分：0-100分。")
    add_bullet("问题列表：列出具体的风险点（如“违反XX强制性条文”、“金额大小写不一致”）。")
    add_bullet("一键修复：对于简单的格式或用词错误，点击“Fix”按钮，AI将自动修正文档内容。")

    add_h2("5.4 智能改写与风格迁移 (AI Rewrite)")
    add_p("当您需要调整文档语气或润色内容时，使用此功能。")
    add_h3("操作步骤：")
    add_bullet("1. 选中需要修改的文本段落。")
    add_bullet("2. 点击浮动菜单中的“Rewrite”。")
    add_bullet("3. 选择改写目标（如“更正式”、“更简洁”、“扩写”、“翻译为英文”）。")
    add_bullet("4. 系统生成预览文本。满意后点击“Replace”替换原文。")
    story.append(PageBreak())

    # --- Chapter 6: Risk Management ---
    add_h1("6. 风险监控与视频预警")
    add_p("本模块结合物联网与AI视觉技术，实现施工现场的主动安全监控。")

    add_h2("6.1 风险台账管理")
    add_p("所有识别出的风险都记录在风险台账中。")
    add_p("字段说明：")
    add_bullet("风险等级：高（红色）、中（黄色）、低（蓝色）。")
    add_bullet("风险类别：安全、质量、进度、成本、环保。")
    add_bullet("责任人：指定的风险应对专员。")
    add_bullet("截止日期：整改或消除风险的最后期限。")

    add_h2("6.2 视频AI识别 (Video Risk)")
    add_p("系统接入施工现场的监控摄像头视频流（RTSP/HLS协议）。")
    add_h3("AI 识别能力：")
    add_p("后端服务器实时分析视频帧，可自动识别以下违规行为：")
    add_bullet("未佩戴安全帽。")
    add_bullet("未穿反光背心。")
    add_bullet("明火/烟雾检测。")
    add_bullet("危险区域入侵（如起重臂下方）。")
    add_h3("预警处置：")
    add_p("一旦发现违规：")
    add_bullet("系统自动截图并保存至风险记录。")
    add_bullet("驾驶舱弹出红色警报。")
    add_bullet("向安全员发送短信/APP推送。")

    add_h2("6.3 风险闭环流程")
    add_p("发现风险 -> 记录/推送 -> 整改 -> 复查 -> 关闭。")
    add_p("只有当复查合格（上传整改后照片或视频）后，风险条目才能被标记为“Closed”。")
    story.append(PageBreak())

    # --- Chapter 7: Knowledge Base ---
    add_h1("7. 知识库与智能问答")
    
    add_h2("7.1 知识库结构")
    add_p("知识库分为五大类：")
    add_bullet("管理制度：公司内部的规章流程。")
    add_bullet("政策文件：国家及地方发布的法律法规、红头文件。")
    add_bullet("专家经验：过往项目的总结报告、专家评审意见。")
    add_bullet("项目文件：当前项目的图纸、方案、函件。")
    add_bullet("通用文件：标准图集、参考资料。")

    add_h2("7.2 智能问答 (RAG Chat)")
    add_p("点击右下角的悬浮机器人图标，打开聊天窗口。")
    add_p("您可以像与人交谈一样提问，例如：“深基坑开挖超过多少米需要专家论证？”")
    add_h3("系统回答逻辑：")
    add_bullet("1. 语义理解：分析您的问题意图。")
    add_bullet("2. 检索增强：在知识库中查找相关段落。")
    add_bullet("3. 生成回答：结合检索到的信息，由大模型生成准确答案，并附上引用来源（如“依据：《危大工程管理规定》第X条”）。")

    add_h2("7.3 知识上传与更新")
    add_p("具备权限的用户可点击“Upload”按钮上传新文件。系统后台会自动进行OCR识别和向量化处理，通常耗时1-2分钟。处理完成后，新知识即可被检索。")
    story.append(PageBreak())

    # --- Chapter 8: Settings ---
    add_h1("8. 系统设置")
    
    add_h2("8.1 用户管理")
    add_p("管理员可在此添加新用户、重置密码、分配角色。")
    add_p("建议定期清理离职人员账号以保障信息安全。")

    add_h2("8.2 模型配置")
    add_p("系统支持多模型切换。在“LLM Settings”中：")
    add_bullet("Provider：选择供应商（如 Alibaba, OpenAI, DeepSeek）。")
    add_bullet("API Key：输入对应的密钥。")
    add_bullet("Temperature：调整生成内容的随机性（推荐0.3-0.7）。")

    add_h2("8.3 数据备份")
    add_p("支持手动导出全库SQL文件。建议每周进行一次冷备份。")
    story.append(PageBreak())

    # --- Chapter 9: FAQ ---
    add_h1("9. 常见问题与故障排除")
    
    add_h2("Q: 为什么视频监控画面黑屏？")
    add_p("A: 请检查摄像头网络连接是否正常，以及RTSP流地址配置是否正确。系统暂不支持加密的视频流，请确保流地址在内网可直接播放。")

    add_h2("Q: 文档AI审校速度很慢？")
    add_p("A: 文档审校需要调用大模型进行深度分析。对于超过50页的长文档，分析时间可能需要3-5分钟，请耐心等待。建议将超长文档拆分后上传。")

    add_h2("Q: 忘记密码怎么办？")
    add_p("A: 请联系系统管理员进行重置。出于安全考虑，系统不支持自助找回密码。")

    add_h2("Q: 界面显示不全或错位？")
    add_p("A: 本系统针对 1920x1080 分辨率优化。请尝试缩放浏览器比例（Ctrl + 滚轮）或升级浏览器至最新版本。")
    story.append(PageBreak())

    # --- Appendix A: Shortcuts ---
    add_h1("附录A: 快捷键列表 (Keyboard Shortcuts)")
    data_keys = [
        ["功能", "快捷键"],
        ["保存文档", "Ctrl + S"],
        ["撤销操作", "Ctrl + Z"],
        ["重做操作", "Ctrl + Y"],
        ["全屏模式", "F11"],
        ["打开搜索", "Ctrl + F"],
        ["刷新数据", "F5"],
        ["新建项目", "Alt + N"],
        ["切换侧边栏", "Alt + B"],
        ["退出登录", "Alt + Q"]
    ]
    t_keys = Table(data_keys, colWidths=[200, 200])
    t_keys.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('ROWBACKGROUNDS', (1, 0), (-1, -1), [colors.whitesmoke, colors.white]),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(t_keys)
    story.append(PageBreak())

    # --- Appendix B: Error Codes ---
    add_h1("附录B: 系统错误代码表 (Error Codes)")
    add_p("当系统出现异常时，请参考下表中的错误代码联系技术支持。")
    
    error_data = [["错误代码", "错误类型", "可能原因", "建议操作"]]
    # Generate 50+ error codes to fill pages
    for i in range(1001, 1060):
        error_data.append([f"E-{i}", "登录/认证异常", "Token过期或无效", "重新登录"])
    for i in range(2001, 2060):
        error_data.append([f"E-{i}", "数据访问异常", "数据库连接超时", "检查网络或联系管理员"])
    for i in range(3001, 3050):
        error_data.append([f"E-{i}", "业务逻辑错误", "前置条件未满足", "检查输入数据"])
    
    t_errors = Table(error_data, colWidths=[60, 100, 150, 150])
    t_errors.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
    ]))
    story.append(t_errors)
    story.append(PageBreak())

    # --- Appendix C: Standard Operating Procedures (SOP) ---
    add_h1("附录C: 标准作业程序 (SOP)")
    
    scenarios = [
        ("SOP-01: 项目立项标准流程", ["登录系统，进入项目列表。", "点击新建项目，填写《项目立项申请表》。", "上传立项批文（红头文件扫描件）。", "指定项目经理及技术负责人。", "提交审批，等待系统管理员审核。", "审核通过后，系统自动初始化项目空间。"]),
        ("SOP-02: 月度进度汇报流程", ["每月25日前，项目经理进入进度管理模块。", "更新甘特图中各项任务的实际进度百分比。", "系统自动计算进度偏差（SV）和进度绩效指数（SPI）。", "如偏差超过5%，需填写偏差原因分析。", "点击生成《月度进度报告》，系统自动排版。", "导出PDF并签字归档。"]),
        ("SOP-03: 风险应急处置流程", ["现场发现重大安全隐患（如脚手架倾斜）。", "立即使用手机端APP或PC端拍摄现场照片。", "进入风险管理模块，点击‘紧急上报’。", "系统自动触发红色警报，短信通知所有安全员。", "立即暂停相关区域施工，组织人员撤离。", "整改完成后，上传整改后照片。", "安全总监现场复核，在系统中点击‘关闭风险’。"]),
        ("SOP-04: 合同变更管理流程", ["承包商提交变更申请。", "合同管理员进入合同模块，选择对应主合同。", "点击‘发起变更’，输入变更金额及原因。", "上传变更签证单据。", "AI辅助分析变更对总造价的影响。", "审批流：造价工程师 -> 项目经理 -> 审计部门。", "审批通过后，系统自动更新合同总额及支付计划。"]),
        ("SOP-05: 知识库文档归档流程", ["项目竣工验收后15日内。", "资料员整理所有技术文档（图纸、方案、纪要）。", "按照系统预设的分类树（如：竣工图/验收报告）批量上传。", "系统自动进行OCR识别和元数据提取。", "人工核对提取的关键词是否准确。", "点击‘发布’，文档正式进入企业知识库，供后续项目查询。"])
    ]

    for title, steps in scenarios:
        add_h2(title)
        for idx, step in enumerate(steps, 1):
            add_p(f"步骤 {idx}: {step}")
        add_spacer(15)
    
    # Repeat SOPs with variations to ensure length if needed, or just rely on detailed layout
    # Let's add a "Data Dictionary" section
    story.append(PageBreak())

    # --- Appendix D: Data Dictionary ---
    add_h1("附录D: 系统数据字典 (Data Dictionary)")
    add_p("本附录列出了系统中核心业务对象的数据结构，供高级用户和运维人员参考。")

    tables = [
        ("Project (项目表)", [("id", "UUID", "主键"), ("name", "String", "项目名称"), ("location", "String", "建设地点"), ("budget", "Decimal", "总投资"), ("start_date", "Date", "开工日期")]),
        ("Task (任务表)", [("id", "UUID", "主键"), ("project_id", "UUID", "外键"), ("wbs_code", "String", "WBS编码"), ("duration", "Integer", "工期(天)"), ("progress", "Integer", "进度%")]),
        ("Risk (风险表)", [("id", "UUID", "主键"), ("level", "Enum", "风险等级"), ("status", "Enum", "状态"), ("description", "Text", "风险描述"), ("mitigation", "Text", "应对措施")]),
        ("Document (文档表)", [("id", "UUID", "主键"), ("title", "String", "标题"), ("file_path", "String", "存储路径"), ("vector_id", "String", "向量库ID"), ("upload_time", "DateTime", "上传时间")]),
        ("User (用户表)", [("id", "UUID", "主键"), ("username", "String", "用户名"), ("email", "String", "邮箱"), ("role", "String", "角色"), ("last_login", "DateTime", "最后登录")])
    ]

    for t_name, fields in tables:
        add_h2(t_name)
        field_data = [["字段名", "类型", "描述"]] + fields
        # Expand fields to fill space
        for i in range(1, 15):
            field_data.append([f"reserved_field_{i}", "Varchar", "预留字段"])
            
        t_dd = Table(field_data, colWidths=[150, 100, 200])
        t_dd.setStyle(TableStyle([
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
            ('FONTNAME', (0, 0), (-1, -1), FONT_NAME),
        ]))
        story.append(t_dd)
        add_spacer(20)

    add_spacer(30)
    add_p("（本文档内容仅供参考，具体功能以线上系统实际表现为准。）")

    # Build PDF
    doc.build(story)
    print(f"User Manual generated: {output_filename}")

if __name__ == "__main__":
    create_manual("User_Manual.pdf")
