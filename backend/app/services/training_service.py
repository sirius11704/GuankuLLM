import json
import os
import random
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta, date
from sqlmodel import Session, select
from sqlmodel import or_

from app.models.training import (
    TrainingExam, TrainingMaterial, TrainingQuestion,
    TrainingAssignment, LearningProgress, MockExamRecord,
    PointRule, PointRecord, AchievementSubmission, ExamEnrollment,
    TrainingContentType, TrainingModuleType, AssignmentStatus,
    LearningRecordType, SubmissionStatus, ExamQuestionType
)
from app.models.knowledge import KnowledgeItem
from app.models.user import User, UserRole
from app.services.project_service import call_llm_json, call_llm_text
from app.services.document_parser import extract_text_from_file
from app.services.generated_file_service import GeneratedFileService

def initialize_default_point_rules(session: Session):
    count = session.exec(select(PointRule)).first()
    if not count:
        rules = [
            PointRule(record_type=LearningRecordType.DOCUMENT, rule_name="学习文档资料", points=1, requires_approval=False),
            PointRule(record_type=LearningRecordType.VIDEO, rule_name="学习视频资料", points=1, requires_approval=False),
            PointRule(record_type=LearningRecordType.EXAM_LESSON, rule_name="完成课时", points=1, requires_approval=False),
            PointRule(record_type=LearningRecordType.MOCK_EXAM, rule_name="通过模拟考试", points=1, requires_approval=False),
            PointRule(record_type=LearningRecordType.CERTIFICATE, rule_name="取得执业资格证书", points=100, requires_approval=True),
            PointRule(record_type=LearningRecordType.ACHIEVEMENT, rule_name="取得专利/软著", points=100, requires_approval=True),
            PointRule(record_type=LearningRecordType.PAPER, rule_name="发表权威期刊论文", points=50, requires_approval=True),
            PointRule(record_type=LearningRecordType.INTERNAL_SHARING, rule_name="组织内部学习", points=20, requires_approval=True),
            PointRule(record_type=LearningRecordType.OVERDUE_PENALTY, rule_name="学习超期扣分", points=-1, requires_approval=False, is_penalty=True),
        ]
        session.add_all(rules)
        session.commit()

def get_point_rules(session: Session) -> List[PointRule]:
    initialize_default_point_rules(session)
    return session.exec(select(PointRule)).all()

def get_user_points(session: Session, user_id: int) -> int:
    records = session.exec(select(PointRecord).where(PointRecord.user_id == user_id)).all()
    return sum(r.points for r in records)

def add_points(session: Session, user_id: int, record_type: LearningRecordType, source_id: Optional[int] = None, source_label: Optional[str] = None):
    rule = session.exec(select(PointRule).where(PointRule.record_type == record_type)).first()
    if rule:
        record = PointRecord(
            user_id=user_id,
            record_type=record_type,
            points=rule.points,
            source_id=source_id,
            source_label=source_label,
            remark=rule.rule_name
        )
        session.add(record)
        session.commit()


def _load_related_knowledge_context(session: Session, text: str) -> str:
    keywords = [token.strip() for token in text.replace("\n", " ").split() if len(token.strip()) >= 4][:12]
    if not keywords:
        knowledge_items = session.exec(select(KnowledgeItem).limit(3)).all()
    else:
        conditions = []
        for keyword in keywords[:6]:
            like_value = f"%{keyword[:20]}%"
            conditions.append(KnowledgeItem.title.like(like_value))
            conditions.append(KnowledgeItem.tags.like(like_value))
            conditions.append(KnowledgeItem.parsed_content.like(like_value))

        statement = select(KnowledgeItem)
        if conditions:
            statement = statement.where(or_(*conditions))
        knowledge_items = session.exec(statement.limit(5)).all()

    snippets = []
    for item in knowledge_items:
        content = (item.parsed_content or item.content_summary or "")[:600]
        if content:
            snippets.append(f"资料标题：{item.title}\n相关内容：{content}")
    return "\n\n".join(snippets)


def _safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default

def generate_questions_for_material(session: Session, material: TrainingMaterial, current_user: User):
    if not material.file_path or not os.path.exists(material.file_path):
        return
        
    text = extract_text_from_file(material.file_path)
    if not text:
        return
        
    related_context = _load_related_knowledge_context(session, text[:3000])

    # Generate 3 questions
    prompt = f"""
    根据以下培训资料内容，并结合系统知识库中的相关资料，出具3道单选题。
    资料内容：
    {text[:5000]}

    系统知识库补充材料：
    {related_context or '无'}
    
    返回JSON格式，包含一个数组 questions，每个元素包含：
    - content: 问题题干
    - options: 选项数组 (如 ["A. xx", "B. yy", "C. zz", "D. ww"])
    - answer: 正确选项的完整文本 (例如 "A. xx")
    - explanation: 答案解析
    要求题目聚焦当前资料的核心知识点，避免模糊题和明显错误选项。
    """
    
    system_prompt = "你是一个专业的培训出题专家。严格返回JSON格式。"
    res = call_llm_json(prompt, system_prompt, current_user=current_user, session=session, lobster_agent="knowledge_consultant")
    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"培训试题-{material.title}",
            content_text=json.dumps(res, ensure_ascii=False) if res else "",
            source_module="training",
        )
    except Exception:
        pass
    
    if res and "questions" in res:
        for q in res["questions"]:
            q_obj = TrainingQuestion(
                material_id=material.id,
                question_type=ExamQuestionType.SINGLE,
                content=q.get("content", ""),
                options=json.dumps(q.get("options", []), ensure_ascii=False),
                answer=q.get("answer", ""),
                explanation=q.get("explanation", "")
            )
            session.add(q_obj)
        session.commit()

def assign_material_to_users(session: Session, material_id: int, user_ids: List[int], assigned_by: int, due_days: int):
    due_at = datetime.utcnow() + timedelta(days=due_days)
    for uid in user_ids:
        # Check if already assigned
        existing = session.exec(select(TrainingAssignment).where(TrainingAssignment.material_id == material_id, TrainingAssignment.user_id == uid)).first()
        if not existing:
            assignment = TrainingAssignment(
                material_id=material_id,
                user_id=uid,
                assigned_by=assigned_by,
                due_at=due_at
            )
            session.add(assignment)
    session.commit()


def get_target_users(session: Session, target_scope: str, custom_user_ids: Optional[List[int]] = None) -> List[int]:
    query = select(User.id).where(User.is_active == True)
    if target_scope == "project_manager":
        query = query.where(User.role == UserRole.PROJECT_MANAGER)
    elif target_scope == "engineer":
        query = query.where(User.role == UserRole.ENGINEER)
    elif target_scope == "custom":
        ids = custom_user_ids or []
        if not ids:
            return []
        query = query.where(User.id.in_(ids))
    else:
        query = query.where(User.role != UserRole.GUEST)
    return list(session.exec(query).all())

def process_overdue_materials(session: Session):
    """
    Find overdue assignments that haven't been penalized today.
    """
    now = datetime.utcnow()
    today = date.today()
    
    overdue_assignments = session.exec(
        select(TrainingAssignment)
        .where(TrainingAssignment.status != AssignmentStatus.COMPLETED)
        .where(TrainingAssignment.due_at < now)
    ).all()
    
    for assign in overdue_assignments:
        if assign.last_penalty_at != today:
            assign.status = AssignmentStatus.OVERDUE
            assign.last_penalty_at = today
            session.add(assign)
            
            add_points(session, assign.user_id, LearningRecordType.OVERDUE_PENALTY, assign.material_id, f"学习超期扣分")
            
    session.commit()


def get_assignment_progress(session: Session, assignment_id: int, user_id: int) -> LearningProgress:
    progress = session.exec(
        select(LearningProgress)
        .where(LearningProgress.assignment_id == assignment_id)
        .where(LearningProgress.user_id == user_id)
    ).first()
    if progress:
        return progress

    assignment = session.get(TrainingAssignment, assignment_id)
    if not assignment:
        raise ValueError("Assignment not found")

    progress = LearningProgress(
        assignment_id=assignment_id,
        user_id=user_id,
        material_id=assignment.material_id,
        progress_percent=0,
        watched_minutes=0,
        completed_lessons=0,
    )
    session.add(progress)
    session.commit()
    session.refresh(progress)
    return progress


def update_assignment_progress(
    session: Session,
    assignment_id: int,
    user_id: int,
    progress_percent: Optional[int] = None,
    watched_minutes: Optional[int] = None,
    completed_lessons: Optional[int] = None,
) -> Tuple[LearningProgress, bool]:
    assignment = session.get(TrainingAssignment, assignment_id)
    if not assignment or assignment.user_id != user_id:
        raise ValueError("Assignment not found")

    material = session.get(TrainingMaterial, assignment.material_id)
    if not material:
        raise ValueError("Material not found")

    progress = get_assignment_progress(session, assignment_id, user_id)
    if progress_percent is not None:
        progress.progress_percent = max(0, min(100, progress_percent))
    if watched_minutes is not None:
        progress.watched_minutes = max(progress.watched_minutes, watched_minutes)
    if completed_lessons is not None:
        progress.completed_lessons = max(progress.completed_lessons, completed_lessons)
    progress.last_accessed_at = datetime.utcnow()

    lesson_target = max(material.lesson_count, 1)
    auto_completed = False
    if material.content_type == TrainingContentType.VIDEO and progress.completed_lessons >= lesson_target:
        auto_completed = True
        progress.progress_percent = 100

    session.add(progress)
    session.commit()
    session.refresh(progress)
    return progress, auto_completed


def complete_assignment(session: Session, assignment_id: int, current_user: User, answers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    assignment = session.get(TrainingAssignment, assignment_id)
    if not assignment or assignment.user_id != current_user.id:
        raise ValueError("Assignment not found")

    material = session.get(TrainingMaterial, assignment.material_id)
    if not material:
        raise ValueError("Material not found")

    if assignment.status == AssignmentStatus.COMPLETED:
        return {"success": True, "message": "该学习任务已完成"}

    if material.ai_question_enabled:
        question_list = session.exec(select(TrainingQuestion).where(TrainingQuestion.material_id == material.id)).all()
        if not question_list:
            raise ValueError("当前资料尚未生成试题")
        submitted_answers = answers or {}
        feedback = []
        all_correct = True
        for question in question_list:
            user_answer = submitted_answers.get(str(question.id))
            is_correct = user_answer == question.answer
            if not is_correct:
                all_correct = False
            feedback.append(
                {
                    "question_id": question.id,
                    "user_answer": user_answer,
                    "correct_answer": question.answer,
                    "is_correct": is_correct,
                    "explanation": question.explanation,
                }
            )
        if not all_correct:
            return {
                "success": False,
                "message": "需全部答对才算完成学习，请根据提示修正答案后再完成学习",
                "feedback": feedback,
            }

    progress = get_assignment_progress(session, assignment_id, current_user.id)
    progress.quiz_passed = True if material.ai_question_enabled else progress.quiz_passed
    progress.progress_percent = 100
    progress.completed_lessons = max(progress.completed_lessons, material.lesson_count)
    progress.completed_at = datetime.utcnow()
    progress.updated_at = datetime.utcnow()
    session.add(progress)

    assignment.status = AssignmentStatus.COMPLETED
    assignment.completed_at = datetime.utcnow()
    session.add(assignment)
    session.commit()

    if material.module_type == TrainingModuleType.EXAM and material.content_type == TrainingContentType.VIDEO:
        record_type = LearningRecordType.EXAM_LESSON
    elif material.content_type == TrainingContentType.DOCUMENT:
        record_type = LearningRecordType.DOCUMENT
    else:
        record_type = LearningRecordType.VIDEO
    add_points(session, current_user.id, record_type, material.id, material.title)
    return {"success": True, "message": "学习完成，积分已发放", "feedback": feedback if material.ai_question_enabled else []}

def generate_mock_exam(session: Session, exam_id: int) -> List[Dict[str, Any]]:
    questions = session.exec(select(TrainingQuestion).where(TrainingQuestion.exam_id == exam_id)).all()
    if not questions:
        return []

    grouped: Dict[str, List[TrainingQuestion]] = {
        ExamQuestionType.SINGLE.value: [],
        ExamQuestionType.MULTIPLE.value: [],
        ExamQuestionType.JUDGE.value: [],
    }
    for question in questions:
        grouped[question.question_type.value].append(question)

    selected: List[TrainingQuestion] = []
    selection_rules = [
        (ExamQuestionType.SINGLE.value, 12),
        (ExamQuestionType.MULTIPLE.value, 5),
        (ExamQuestionType.JUDGE.value, 3),
    ]
    for question_type, limit in selection_rules:
        pool = grouped.get(question_type, [])
        if pool:
            selected.extend(random.sample(pool, min(limit, len(pool))))

    if not selected:
        selected = random.sample(questions, min(20, len(questions)))

    random.shuffle(selected)
    return [
        {
            "id": q.id,
            "content": q.content,
            "options": json.loads(q.options) if q.options else [],
            "type": q.question_type,
            "difficulty": q.difficulty,
        }
        for q in selected
    ]

def submit_mock_exam(session: Session, exam_id: int, user_id: int, user_answers: Dict[int, str]) -> MockExamRecord:
    exam = session.get(TrainingExam, exam_id)
    if not exam:
        raise ValueError("Exam not found")
        
    correct_count = 0
    total = len(user_answers)
    
    for q_id, ans in user_answers.items():
        q = session.get(TrainingQuestion, int(q_id))
        if q and q.answer == ans:
            correct_count += 1
            
    score = int((correct_count / total) * 100) if total > 0 else 0
    passed = score >= exam.passing_score
    
    record = MockExamRecord(
        exam_id=exam_id,
        user_id=user_id,
        score=score,
        total_questions=total,
        correct_count=correct_count,
        passed=passed,
        answers_json=json.dumps(user_answers, ensure_ascii=False)
    )
    session.add(record)
    session.commit()
    
    if passed:
        add_points(session, user_id, LearningRecordType.MOCK_EXAM, exam_id, exam.name)
        
    return record


def enroll_exam(session: Session, exam_id: int, user_id: int) -> ExamEnrollment:
    existing = session.exec(
        select(ExamEnrollment)
        .where(ExamEnrollment.exam_id == exam_id)
        .where(ExamEnrollment.user_id == user_id)
    ).first()
    if existing:
        return existing

    enrollment = ExamEnrollment(exam_id=exam_id, user_id=user_id)
    session.add(enrollment)
    session.commit()
    session.refresh(enrollment)

    exam_material_ids = session.exec(
        select(TrainingMaterial.id)
        .where(TrainingMaterial.exam_id == exam_id)
        .where(TrainingMaterial.module_type == TrainingModuleType.EXAM)
        .where(TrainingMaterial.content_type == TrainingContentType.VIDEO)
    ).all()
    if exam_material_ids:
        for material_id in exam_material_ids:
            existing_assignment = session.exec(
                select(TrainingAssignment)
                .where(TrainingAssignment.material_id == material_id)
                .where(TrainingAssignment.user_id == user_id)
            ).first()
            if not existing_assignment:
                session.add(
                    TrainingAssignment(
                        material_id=material_id,
                        user_id=user_id,
                        assigned_by=user_id,
                        due_at=datetime.utcnow() + timedelta(days=3650),
                    )
                )
        session.commit()
    return enrollment


def get_user_exam_dashboard(session: Session, user_id: int) -> List[Dict[str, Any]]:
    exams = session.exec(select(TrainingExam).where(TrainingExam.is_active == True)).all()
    enrollments = session.exec(select(ExamEnrollment).where(ExamEnrollment.user_id == user_id)).all()
    enrolled_exam_ids = {item.exam_id for item in enrollments}
    mock_records = session.exec(select(MockExamRecord).where(MockExamRecord.user_id == user_id)).all()
    today = date.today()

    lesson_materials = session.exec(
        select(TrainingMaterial)
        .where(TrainingMaterial.module_type == TrainingModuleType.EXAM)
        .where(TrainingMaterial.content_type == TrainingContentType.VIDEO)
    ).all()

    materials_by_exam: Dict[int, List[TrainingMaterial]] = {}
    for material in lesson_materials:
        if material.exam_id is None:
            continue
        materials_by_exam.setdefault(material.exam_id, []).append(material)

    progress_rows = session.exec(select(LearningProgress).where(LearningProgress.user_id == user_id)).all()
    progress_by_material = {row.material_id: row for row in progress_rows}
    assignment_rows = session.exec(select(TrainingAssignment).where(TrainingAssignment.user_id == user_id)).all()
    assignment_by_material = {row.material_id: row for row in assignment_rows}

    mock_summary: Dict[int, Dict[str, Any]] = {}
    for record in mock_records:
        existing = mock_summary.get(record.exam_id)
        if not existing or existing["submitted_at"] < record.submitted_at:
            mock_summary[record.exam_id] = {
                "best_score": max(record.score, existing["best_score"]) if existing else record.score,
                "passed": record.passed or (existing["passed"] if existing else False),
                "submitted_at": record.submitted_at,
            }
        elif record.score > existing["best_score"]:
            existing["best_score"] = record.score
            existing["passed"] = existing["passed"] or record.passed

    def _static_url(file_path: Optional[str]) -> Optional[str]:
        if not file_path:
            return None
        normalized = file_path.replace("\\", "/")
        if normalized.startswith("uploads/"):
            return f"/static/{normalized[len('uploads/'):]}"
        return normalized

    result = []
    for exam in exams:
        materials = materials_by_exam.get(exam.id or 0, [])
        lesson_items = []
        for material in materials:
            progress = progress_by_material.get(material.id)
            assignment = assignment_by_material.get(material.id)
            lesson_items.append(
                {
                    "assignment_id": assignment.id if assignment else None,
                    "material_id": material.id,
                    "title": material.title,
                    "content_type": material.content_type,
                    "file_name": material.file_name,
                    "file_url": _static_url(material.file_path),
                    "duration_minutes": material.duration_minutes,
                    "lesson_count": material.lesson_count,
                    "progress_percent": progress.progress_percent if progress else 0,
                    "completed_lessons": progress.completed_lessons if progress else 0,
                    "status": assignment.status if assignment else None,
                }
            )
        # Compute registration_open from date range
        registration_open = False
        if exam.registration_start and exam.registration_end:
            registration_open = exam.registration_start <= today <= exam.registration_end
        elif not exam.registration_start and not exam.registration_end:
            registration_open = True
        result.append(
            {
                "exam_id": exam.id,
                "name": exam.name,
                "description": exam.description,
                "registration_start": exam.registration_start,
                "registration_end": exam.registration_end,
                "exam_date": exam.exam_date,
                "passing_score": exam.passing_score,
                "enrolled": exam.id in enrolled_exam_ids,
                "registration_open": registration_open,
                "materials": lesson_items,
                "mock_exam": mock_summary.get(exam.id, {"best_score": 0, "passed": False}),
            }
        )
    return result
