import json
from typing import List, Optional
from sqlmodel import Session, select
from datetime import datetime

from app.models.project import Project, Task, WorkLog
from app.models.risk import RiskRecord, RiskLibraryItem, RiskLibraryItemCreate
from app.models.knowledge import KnowledgeItem
from app.models.user import User, UserRole
from app.services.project_service import call_llm_json
from app.services.generated_file_service import GeneratedFileService


def get_risk_library(session: Session, project_id: Optional[int] = None) -> List[RiskLibraryItem]:
    """
    Get risk library items: Global items + project items.
    """
    count = session.exec(select(RiskLibraryItem)).first()
    if not count:
        seed_risks = [
            RiskLibraryItem(risk_type="进度风险", level="高", description="关键路径工期滞后超过10%", source="System"),
            RiskLibraryItem(risk_type="进度风险", level="中", description="劳动力供应不足导致局部停工", source="System"),
            RiskLibraryItem(risk_type="质量风险", level="高", description="隐蔽工程验收不合格", source="System"),
            RiskLibraryItem(risk_type="质量风险", level="中", description="进场材料未按规定复检", source="System"),
            RiskLibraryItem(risk_type="安全风险", level="高", description="深基坑监测数据异常", source="System"),
            RiskLibraryItem(risk_type="安全风险", level="高", description="高处作业未系安全带", source="System"),
            RiskLibraryItem(risk_type="成本风险", level="中", description="主要材料价格波动超过预算5%", source="System"),
            RiskLibraryItem(risk_type="政策风险", level="中", description="环保督查导致临时停工", source="System"),
        ]
        for item in seed_risks:
            session.add(item)
        session.commit()

    statement = select(RiskLibraryItem).where(
        (RiskLibraryItem.project_id == None) | (RiskLibraryItem.project_id == project_id)
    )
    return session.exec(statement).all()


def add_library_item(session: Session, item: RiskLibraryItemCreate) -> RiskLibraryItem:
    db_item = RiskLibraryItem.from_orm(item)
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


def _pick_default_assignee(project: Project, tasks: List[Task]):
    task_assignees = [task.assignee for task in tasks if getattr(task, "assignee", None)]
    engineer = next((u for u in task_assignees if u.role == UserRole.ENGINEER), None)
    if engineer:
        return engineer.id, project.manager_id
    return project.manager_id, None


def analyze_project_risks(
    session: Session,
    project_id: int,
    current_user: Optional[User] = None,
) -> List[RiskRecord]:
    """
    Analyze project risks using LLM and update RiskRecord table.
    仅对进行中的项目执行风险监测。
    """
    project = session.get(Project, project_id)
    if not project:
        raise ValueError(f"Project {project_id} not found")

    active_statuses = {"In Progress", "Ongoing", "进行中"}
    if project.status not in active_statuses:
        existing_active = session.exec(select(RiskRecord).where(
            RiskRecord.project_id == project_id,
            RiskRecord.status != "Closed"
        )).all()
        for record in existing_active:
            session.delete(record)
        session.commit()
        return []

    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == project_id).order_by(WorkLog.log_date.desc()).limit(10)).all()
    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id)).all()
    library_items = get_risk_library(session, project_id)

    tasks_info = "\n".join([
        f"- {t.name}: {t.status}, {t.start_time.date() if t.start_time else 'N/A'}~{t.end_time.date() if t.end_time else 'N/A'}"
        for t in tasks
    ])
    logs_info = "\n".join([f"- {l.log_date}: {l.content}" for l in logs])
    docs_info = "\n".join([f"- {d.title}: {d.content_summary}" for d in docs])
    library_info = "\n".join([f"- [{i.risk_type}/{i.level}] {i.description}" for i in library_items])

    system_prompt = "你是一名工程项目风险管理专家，负责识别和分析项目风险。"

    prompt = f"""
    【项目信息】
    名称：{project.name}
    概况：{project.overview}
    状态：{project.status}

    【项目任务与进度】
    {tasks_info}

    【近期日志】
    {logs_info}

    【项目文档摘要】
    {docs_info}

    【风险库参考（重点关注）】
    {library_info}

    【任务】
    请结合上述信息，分析该项目当前存在的风险。
    1. 区分“风险提示”（Alert）和“风险预警”（Warning）。
       - Alert (Triggered): 风险已经发生（如工期已滞后、发生安全事故）。
       - Warning (Potential): 仅存在可能性（如进度偏慢但未超期、有隐患）。
    2. 优先匹配“风险库”中的条目。
    3. 为每个风险提供详细的分析。分析内容必须包含以下四个方面：
       - 成因分析：为什么会出现这个风险？
       - 触发条件：在什么情况下风险会实际发生？
       - 潜在后果：风险发生后会造成什么具体影响？
       - 预防与应对：应该如何预防或解决？
    4. 风险等级（Level）判定原则：
       - 对于“风险预警（Warning）”类别的风险，除非有明确证据表明其后果极其严重，否则请将其等级定为“中”或“低”。
       - “高”风险应主要保留给“风险提示（Alert）”类或迫在眉睫的严重隐患。

    请输出JSON列表：
    [
        {{
            "risk_type": "进度风险" | "质量风险" | "安全风险" | "成本风险" | "其他",
            "category": "Alert" | "Warning",
            "level": "高" | "中" | "低",
            "description": "简短的风险标题/描述",
            "analysis_content": "【成因分析】...\\n【触发条件】...\\n【潜在后果】...",
            "suggestion": "【预防与应对】..."
        }}
    ]
    """

    auto_risks = []
    today = datetime.now().date()
    for t in tasks:
        if t.status != "Completed" and t.end_time:
            end_date = t.end_time.date() if isinstance(t.end_time, datetime) else t.end_time
            if end_date < today:
                auto_risks.append({
                    "risk_type": "进度风险",
                    "category": "Alert",
                    "level": "高",
                    "description": f"任务【{t.name}】已逾期，计划结束时间：{end_date}",
                    "analysis_content": "【成因分析】当前日期已超过计划结束日期，且任务状态未标记为完成。\n【触发条件】时间流逝且任务未完成。\n【潜在后果】可能影响后续依赖任务的开始，导致整个项目工期延误。",
                    "suggestion": "【预防与应对】立即督促责任人加快进度，分析滞后原因；检查是否需要调整后续计划。"
                })

    try:
        result = call_llm_json(
            prompt,
            system_prompt,
            current_user=current_user,
            session=session,
            usage_description="项目风险分析",
            lobster_agent="project_planner",
        )
        try:
            GeneratedFileService.auto_save(
                user_id=current_user.id if current_user else 1,
                title=f"风险分析-{project.name}",
                content_text=json.dumps(result, ensure_ascii=False) if result else "",
                source_module="risk",
            )
        except Exception:
            pass
        llm_risks = []
        if result:
            llm_risks = result if isinstance(result, list) else result.get("risks", [])
        if llm_risks is None:
            llm_risks = []
        combined_risks = auto_risks + llm_risks
        if not combined_risks:
            return []

        existing_active = session.exec(select(RiskRecord).where(
            RiskRecord.project_id == project_id,
            RiskRecord.status != "Closed"
        )).all()
        for record in existing_active:
            session.delete(record)

        default_assignee_id, _ = _pick_default_assignee(project, tasks)

        new_records = []
        for r in combined_risks:
            if not isinstance(r, dict):
                continue

            category = r.get("category", "Warning")
            status = "Pending" if category == "Alert" else "Ignored"
            record = RiskRecord(
                project_id=project_id,
                risk_type=r.get("risk_type", "其他"),
                category=category,
                level=r.get("level", "低"),
                description=r.get("description", "未知风险"),
                analysis_content=r.get("analysis_content", ""),
                suggestion=r.get("suggestion", ""),
                status=status,
                trigger_count=1,
                assignee_id=default_assignee_id if category == "Alert" else None,
            )
            session.add(record)
            new_records.append(record)

        session.commit()
        for record in new_records:
            session.refresh(record)
        return new_records
    except Exception as e:
        print(f"Risk analysis failed: {e}")
        if auto_risks:
            try:
                existing_active = session.exec(select(RiskRecord).where(
                    RiskRecord.project_id == project_id,
                    RiskRecord.status != "Closed"
                )).all()
                for record in existing_active:
                    session.delete(record)

                default_assignee_id, _ = _pick_default_assignee(project, tasks)
                new_records = []
                for r in auto_risks:
                    category = r.get("category", "Warning")
                    status = "Pending" if category == "Alert" else "Ignored"
                    record = RiskRecord(
                        project_id=project_id,
                        risk_type=r.get("risk_type", "其他"),
                        category=category,
                        level=r.get("level", "低"),
                        description=r.get("description", "未知风险"),
                        analysis_content=r.get("analysis_content", ""),
                        suggestion=r.get("suggestion", ""),
                        status=status,
                        trigger_count=1,
                        assignee_id=default_assignee_id if category == "Alert" else None,
                    )
                    session.add(record)
                    new_records.append(record)
                session.commit()
                for record in new_records:
                    session.refresh(record)
                return new_records
            except Exception as db_e:
                print(f"Database error saving auto-risks: {db_e}")
                return []

        return []
