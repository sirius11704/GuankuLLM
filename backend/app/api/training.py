from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Body
from fastapi.responses import FileResponse
from sqlmodel import Session, select
from pydantic import BaseModel
import os
import shutil
from datetime import datetime, date
import json
import mimetypes
from urllib.parse import quote

from app.database import get_session
from app.api import deps
from app.models.user import User, UserRole
from app.models.training import (
    TrainingExam, TrainingMaterial, TrainingQuestion,
    TrainingAssignment, PointRule, PointRecord, AchievementSubmission,
    MockExamRecord, ExamEnrollment,
    TrainingContentType, TrainingModuleType, AssignmentStatus, SubmissionStatus,
    LearningRecordType
)
from app.services import training_service

router = APIRouter()


class PointRuleUpdate(BaseModel):
    points: int


class PointRuleCreateRequest(BaseModel):
    record_type: LearningRecordType
    rule_name: str
    points: int
    requires_approval: bool = False
    description: Optional[str] = None
    is_penalty: bool = False


class ExamCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    registration_start: Optional[date] = None
    registration_end: Optional[date] = None
    exam_date: Optional[date] = None
    passing_score: int = 60
    lesson_point_value: int = 1
    mock_exam_point_value: int = 1
    is_active: bool = True


class ProgressUpdateRequest(BaseModel):
    progress_percent: Optional[int] = None
    watched_minutes: Optional[int] = None
    completed_lessons: Optional[int] = None


class SubmissionReviewRequest(BaseModel):
    approve: bool
    review_comment: Optional[str] = None


def _save_upload(file: UploadFile, upload_dir: str) -> str:
    os.makedirs(upload_dir, exist_ok=True)
    file_name = f"{int(datetime.utcnow().timestamp())}_{file.filename}"
    file_path = os.path.join(upload_dir, file_name)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return file_path


def _to_static_url(file_path: Optional[str]) -> Optional[str]:
    if not file_path:
        return None
    normalized = file_path.replace("\\", "/")
    if normalized.startswith("uploads/"):
        return f"/static/{normalized[len('uploads/'):]}"
    return normalized


def _material_payload(session: Session, material: TrainingMaterial) -> Dict[str, Any]:
    question_count = len(
        session.exec(
            select(TrainingQuestion).where(TrainingQuestion.material_id == material.id)
        ).all()
    )
    return {
        **material.dict(),
        "file_url": _to_static_url(material.file_path),
        "question_count": question_count,
    }


# ----------------- ADMIN ROUTES -----------------

@router.get("/admin/point-rules", response_model=List[PointRule])
def get_point_rules(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    return training_service.get_point_rules(session)


@router.post("/admin/point-rules")
def create_point_rule(payload: PointRuleCreateRequest, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    existing = session.exec(select(PointRule).where(PointRule.record_type == payload.record_type)).first()
    if existing:
        raise HTTPException(status_code=400, detail="该积分规则已存在，请直接修改分值")
    rule = PointRule(
        record_type=payload.record_type,
        rule_name=payload.rule_name,
        points=payload.points,
        requires_approval=payload.requires_approval,
        description=payload.description,
        is_penalty=payload.is_penalty,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule


@router.put("/admin/point-rules/{rule_id}")
def update_point_rule(rule_id: int, payload: PointRuleUpdate, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    rule = session.get(PointRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    rule.points = payload.points
    session.add(rule)
    session.commit()
    return {"ok": True}


@router.get("/admin/materials")
def get_admin_materials(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    materials = session.exec(
        select(TrainingMaterial)
        .where(TrainingMaterial.module_type == TrainingModuleType.LEARNING)
        .order_by(TrainingMaterial.created_at.desc())
    ).all()
    return [_material_payload(session, material) for material in materials]


@router.post("/admin/materials")
def upload_learning_material(
    title: str = Form(...),
    description: Optional[str] = Form(None),
    content_type: str = Form(...),
    source_type: str = Form("digital"),
    target_roles: str = Form(...),
    custom_user_ids: Optional[str] = Form(None),
    due_days: int = Form(3),
    duration_minutes: int = Form(0),
    lesson_count: int = Form(1),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")

    file_path = _save_upload(file, "uploads/training")
    ai_question_enabled = content_type == "document"
    custom_ids = json.loads(custom_user_ids) if custom_user_ids else []

    material = TrainingMaterial(
        title=title,
        description=description,
        content_type=TrainingContentType(content_type),
        module_type=TrainingModuleType.LEARNING,
        source_type=source_type,
        file_path=file_path,
        file_name=file.filename,
        file_size=getattr(file, "size", 0) or 0,
        audience=target_roles,
        due_days=due_days,
        duration_minutes=duration_minutes,
        lesson_count=max(lesson_count, 1),
        ai_question_enabled=ai_question_enabled,
        created_by=current_user.id
    )
    session.add(material)
    session.commit()
    session.refresh(material)

    if ai_question_enabled:
        training_service.generate_questions_for_material(session, material, current_user)

    user_ids = training_service.get_target_users(session, target_roles, custom_ids)
    training_service.assign_material_to_users(session, material.id, user_ids, current_user.id, due_days)
    return _material_payload(session, material)


@router.get("/admin/exams", response_model=List[TrainingExam])
def get_admin_exams(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    return session.exec(select(TrainingExam).order_by(TrainingExam.created_at.desc())).all()


@router.post("/admin/exams")
def create_exam(exam: ExamCreateRequest, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    exam_obj = TrainingExam(
        name=exam.name,
        description=exam.description,
        registration_start=exam.registration_start,
        registration_end=exam.registration_end,
        exam_date=exam.exam_date,
        passing_score=exam.passing_score,
        lesson_point_value=exam.lesson_point_value,
        mock_exam_point_value=exam.mock_exam_point_value,
        is_active=exam.is_active,
    )
    session.add(exam_obj)
    session.commit()
    session.refresh(exam_obj)
    return exam_obj


@router.post("/admin/exams/{exam_id}/materials")
def upload_exam_material(
    exam_id: int,
    title: str = Form(...),
    description: Optional[str] = Form(None),
    content_type: str = Form(...),
    duration_minutes: int = Form(0),
    lesson_count: int = Form(1),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")

    exam = session.get(TrainingExam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    file_path = _save_upload(file, "uploads/training")
    material = TrainingMaterial(
        title=title,
        description=description,
        content_type=TrainingContentType(content_type),
        module_type=TrainingModuleType.EXAM,
        exam_id=exam_id,
        file_path=file_path,
        file_name=file.filename,
        file_size=getattr(file, "size", 0) or 0,
        duration_minutes=duration_minutes,
        lesson_count=max(lesson_count, 1),
        created_by=current_user.id
    )
    session.add(material)
    session.commit()
    session.refresh(material)

    if content_type == "document":
        training_service.generate_questions_for_material(session, material, current_user)
        generated = session.exec(select(TrainingQuestion).where(TrainingQuestion.material_id == material.id)).all()
        for question in generated:
            question.exam_id = exam_id
            session.add(question)
        session.commit()

    return _material_payload(session, material)


@router.get("/admin/exams/{exam_id}/materials")
def get_exam_materials(exam_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    exam = session.get(TrainingExam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    materials = session.exec(
        select(TrainingMaterial)
        .where(TrainingMaterial.exam_id == exam_id)
        .order_by(TrainingMaterial.created_at.desc())
    ).all()
    return [_material_payload(session, material) for material in materials]


@router.get("/admin/stats")
def get_training_admin_stats(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")

    training_service.initialize_default_point_rules(session)

    materials = session.exec(select(TrainingMaterial)).all()
    assignments = session.exec(select(TrainingAssignment)).all()
    exams = session.exec(select(TrainingExam)).all()
    submissions = session.exec(select(AchievementSubmission)).all()
    point_records = session.exec(select(PointRecord)).all()
    users = session.exec(select(User).where(User.role != UserRole.GUEST)).all()
    enrollments = session.exec(select(ExamEnrollment)).all()
    mock_records = session.exec(select(MockExamRecord)).all()

    material_summary = {
        "learning": len([item for item in materials if item.module_type == TrainingModuleType.LEARNING]),
        "exam": len([item for item in materials if item.module_type == TrainingModuleType.EXAM]),
        "document": len([item for item in materials if item.content_type == TrainingContentType.DOCUMENT]),
        "video": len([item for item in materials if item.content_type == TrainingContentType.VIDEO]),
    }
    assignment_summary = {
        "pending": len([item for item in assignments if item.status == AssignmentStatus.PENDING]),
        "in_progress": len([item for item in assignments if item.status == AssignmentStatus.IN_PROGRESS]),
        "completed": len([item for item in assignments if item.status == AssignmentStatus.COMPLETED]),
        "overdue": len([item for item in assignments if item.status == AssignmentStatus.OVERDUE]),
    }
    pending_review = len([item for item in submissions if item.status == SubmissionStatus.PENDING])
    total_points = sum(item.points for item in point_records)

    point_totals: Dict[int, int] = {}
    for record in point_records:
        point_totals[record.user_id] = point_totals.get(record.user_id, 0) + record.points

    user_ranking = sorted(
        [
            {
                "user_id": user.id,
                "user_name": user.full_name or user.username,
                "role": user.role,
                "points": point_totals.get(user.id or 0, 0),
            }
            for user in users
        ],
        key=lambda item: item["points"],
        reverse=True,
    )[:10]

    user_point_growth = []
    point_records_by_user: Dict[int, List[PointRecord]] = {}
    for record in point_records:
        point_records_by_user.setdefault(record.user_id, []).append(record)

    auto_learning_types = {
        LearningRecordType.DOCUMENT,
        LearningRecordType.VIDEO,
        LearningRecordType.EXAM_LESSON,
        LearningRecordType.MOCK_EXAM,
    }
    submission_types = {
        LearningRecordType.CERTIFICATE,
        LearningRecordType.ACHIEVEMENT,
        LearningRecordType.PAPER,
        LearningRecordType.INTERNAL_SHARING,
    }

    for user in users:
        records = point_records_by_user.get(user.id or 0, [])
        learning_points = sum(record.points for record in records if record.record_type in auto_learning_types)
        submission_points = sum(record.points for record in records if record.record_type in submission_types)
        penalty_points = sum(record.points for record in records if record.record_type == LearningRecordType.OVERDUE_PENALTY)
        other_points = sum(
            record.points
            for record in records
            if record.record_type not in auto_learning_types
            and record.record_type not in submission_types
            and record.record_type != LearningRecordType.OVERDUE_PENALTY
        )
        last_record = max(records, key=lambda item: item.created_at) if records else None
        user_point_growth.append(
            {
                "user_id": user.id,
                "user_name": user.full_name or user.username,
                "role": user.role,
                "total_points": sum(record.points for record in records),
                "learning_points": learning_points,
                "submission_points": submission_points,
                "penalty_points": penalty_points,
                "other_points": other_points,
                "change_count": len(records),
                "last_change_at": last_record.created_at if last_record else None,
            }
        )

    exam_stats = []
    for exam in exams:
        exam_id = exam.id or 0
        exam_enrollments = [row for row in enrollments if row.exam_id == exam_id]
        exam_records = [row for row in mock_records if row.exam_id == exam_id]
        exam_materials = [row for row in materials if row.exam_id == exam_id]
        exam_stats.append(
            {
                "exam_id": exam_id,
                "name": exam.name,
                "enrolled_count": len(exam_enrollments),
                "mock_exam_count": len(exam_records),
                "passed_count": len([row for row in exam_records if row.passed]),
                "material_count": len(exam_materials),
            }
        )

    return {
        "material_summary": material_summary,
        "assignment_summary": assignment_summary,
        "total_exams": len(exams),
        "pending_review": pending_review,
        "point_rule_count": len(training_service.get_point_rules(session)),
        "total_points": total_points,
        "user_ranking": user_ranking,
        "exam_stats": exam_stats,
        "user_point_growth": sorted(user_point_growth, key=lambda item: item["total_points"], reverse=True),
    }


@router.get("/admin/submissions")
def get_submissions(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    subs = session.exec(select(AchievementSubmission).order_by(AchievementSubmission.created_at.desc())).all()
    results = []
    for item in subs:
        user = session.get(User, item.user_id)
        reviewer_name = None
        if item.reviewed_by:
            reviewer = session.get(User, item.reviewed_by)
            reviewer_name = reviewer.full_name or reviewer.username if reviewer else None
        results.append(
            {
                **item.dict(),
                "user_name": user.full_name or user.username if user else "Unknown",
                "attachment_url": _to_static_url(item.attachment_path),
                "reviewer_name": reviewer_name,
            }
        )
    return results


@router.post("/admin/submissions/{sub_id}/approve")
def approve_submission(sub_id: int, payload: SubmissionReviewRequest, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized")
    sub = session.get(AchievementSubmission, sub_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")
    if sub.status != SubmissionStatus.PENDING:
        raise HTTPException(status_code=400, detail="该审核记录已处理，不能重复执行审核")

    sub.status = SubmissionStatus.APPROVED if payload.approve else SubmissionStatus.REJECTED
    sub.reviewed_by = current_user.id
    sub.review_comment = payload.review_comment
    sub.reviewed_at = datetime.utcnow()
    session.add(sub)
    session.commit()

    if payload.approve:
        existing_record = session.exec(
            select(PointRecord)
            .where(PointRecord.user_id == sub.user_id)
            .where(PointRecord.record_type == sub.record_type)
            .where(PointRecord.source_id == sub.id)
        ).first()
        if not existing_record:
            training_service.add_points(session, sub.user_id, sub.record_type, sub.id, sub.title)

    return {"ok": True}


# ----------------- USER ROUTES -----------------

@router.get("/dashboard")
def get_user_dashboard(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    training_service.process_overdue_materials(session)
    points = training_service.get_user_points(session, current_user.id)
    assignments = session.exec(
        select(TrainingAssignment, TrainingMaterial)
        .join(TrainingMaterial)
        .where(TrainingAssignment.user_id == current_user.id)
    ).all()

    pending = []
    overdue = []
    completed = []

    for assign, mat in assignments:
        progress = training_service.get_assignment_progress(session, assign.id, current_user.id)
        overdue_days = 0
        if assign.status == AssignmentStatus.OVERDUE and assign.due_at:
            overdue_days = max((datetime.utcnow().date() - assign.due_at.date()).days, 0)
        item = {
            "assignment_id": assign.id,
            "material_id": mat.id,
            "title": mat.title,
            "description": mat.description,
            "type": mat.content_type,
            "module_type": mat.module_type,
            "file_name": mat.file_name,
            "file_path": mat.file_path,
            "file_url": _to_static_url(mat.file_path),
            "due_at": assign.due_at,
            "status": assign.status,
            "has_questions": mat.ai_question_enabled,
            "question_count": len(session.exec(select(TrainingQuestion).where(TrainingQuestion.material_id == mat.id)).all()),
            "progress_percent": progress.progress_percent,
            "completed_lessons": progress.completed_lessons,
            "lesson_count": mat.lesson_count,
            "duration_minutes": mat.duration_minutes,
            "source_type": mat.source_type,
            "overdue_days": overdue_days,
        }
        if assign.status == AssignmentStatus.COMPLETED:
            completed.append(item)
        elif assign.status == AssignmentStatus.OVERDUE:
            overdue.append(item)
        else:
            pending.append(item)

    return {
        "points": points,
        "point_rules": [rule.dict() for rule in training_service.get_point_rules(session)],
        "pending": pending,
        "overdue": overdue,
        "completed": completed,
        "exams": training_service.get_user_exam_dashboard(session, current_user.id)
    }


@router.get("/materials/{material_id}/questions")
def get_material_questions(material_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    material = session.get(TrainingMaterial, material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    if current_user.role != UserRole.ADMIN:
        assignment = session.exec(
            select(TrainingAssignment)
            .where(TrainingAssignment.material_id == material_id)
            .where(TrainingAssignment.user_id == current_user.id)
        ).first()
        if not assignment:
            raise HTTPException(status_code=403, detail="Not authorized")

    questions = session.exec(select(TrainingQuestion).where(TrainingQuestion.material_id == material_id)).all()
    return [
        {
            "id": q.id,
            "content": q.content,
            "options": json.loads(q.options) if q.options else [],
            "answer": q.answer,
            "explanation": q.explanation,
        }
        for q in questions
    ]


@router.get("/materials/{material_id}/file")
def get_training_material_file(
    material_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    material = session.get(TrainingMaterial, material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    if current_user.role != UserRole.ADMIN:
        if material.module_type == TrainingModuleType.LEARNING:
            assignment = session.exec(
                select(TrainingAssignment)
                .where(TrainingAssignment.material_id == material_id)
                .where(TrainingAssignment.user_id == current_user.id)
            ).first()
            if not assignment:
                raise HTTPException(status_code=403, detail="Not authorized")
        else:
            enrolled = False
            if material.exam_id:
                enrollment = session.exec(
                    select(ExamEnrollment)
                    .where(ExamEnrollment.exam_id == material.exam_id)
                    .where(ExamEnrollment.user_id == current_user.id)
                ).first()
                enrolled = enrollment is not None
            assignment = session.exec(
                select(TrainingAssignment)
                .where(TrainingAssignment.material_id == material_id)
                .where(TrainingAssignment.user_id == current_user.id)
            ).first()
            if not enrolled and not assignment:
                raise HTTPException(status_code=403, detail="Not authorized")

    if not material.file_path or not os.path.exists(material.file_path):
        raise HTTPException(status_code=404, detail="Physical file not found")

    media_type, _ = mimetypes.guess_type(material.file_path)
    if not media_type:
        media_type = "application/octet-stream"

    encoded_filename = quote(material.file_name or os.path.basename(material.file_path))
    safe_name = os.path.basename(material.file_name or material.file_path)
    abs_path = os.path.abspath(material.file_path)

    return FileResponse(
        abs_path,
        media_type=media_type,
        headers={
            "Content-Disposition": f"inline; filename=\"{safe_name}\"; filename*=utf-8''{encoded_filename}"
        },
    )


@router.get("/point-records")
def get_point_records(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    records = session.exec(
        select(PointRecord)
        .where(PointRecord.user_id == current_user.id)
        .order_by(PointRecord.created_at.desc())
    ).all()
    return {
        "total_points": training_service.get_user_points(session, current_user.id),
        "records": [record.dict() for record in records],
    }


@router.post("/assignments/{assignment_id}/complete")
def complete_assignment(
    assignment_id: int,
    answers: Optional[Dict[str, str]] = Body(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    try:
        return training_service.complete_assignment(session, assignment_id, current_user, answers)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/assignments/{assignment_id}/progress")
def update_assignment_progress(
    assignment_id: int,
    payload: ProgressUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    try:
        progress, auto_completed = training_service.update_assignment_progress(
            session,
            assignment_id,
            current_user.id,
            progress_percent=payload.progress_percent,
            watched_minutes=payload.watched_minutes,
            completed_lessons=payload.completed_lessons,
        )
        if auto_completed:
            training_service.complete_assignment(session, assignment_id, current_user)
        return {
            "progress_percent": progress.progress_percent,
            "watched_minutes": progress.watched_minutes,
            "completed_lessons": progress.completed_lessons,
            "auto_completed": auto_completed,
        }
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/exams/available")
def get_available_exams(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    return training_service.get_user_exam_dashboard(session, current_user.id)


@router.post("/exams/{exam_id}/enroll")
def enroll_exam(exam_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    exam = session.get(TrainingExam, exam_id)
    if not exam or not exam.is_active:
        raise HTTPException(status_code=404, detail="Exam not found")
    enrollment = training_service.enroll_exam(session, exam_id, current_user.id)
    return {"ok": True, "enrollment_id": enrollment.id}


@router.post("/exams/{exam_id}/mock")
def start_mock_exam(exam_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    return training_service.generate_mock_exam(session, exam_id)


@router.post("/exams/{exam_id}/mock/submit")
def submit_mock_exam(exam_id: int, answers: Dict[int, str] = Body(...), session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    record = training_service.submit_mock_exam(session, exam_id, current_user.id, answers)
    return {
        "score": record.score,
        "passed": record.passed,
        "correct_count": record.correct_count,
        "total": record.total_questions
    }


@router.post("/submissions")
def submit_achievement(
    title: str = Form(...),
    record_type: str = Form(...),
    description: str = Form(None),
    file: UploadFile = File(None),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    file_path = None
    if file:
        upload_dir = "uploads/achievements"
        os.makedirs(upload_dir, exist_ok=True)
        file_name = f"{int(datetime.utcnow().timestamp())}_{file.filename}"
        file_path = os.path.join(upload_dir, file_name)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    sub = AchievementSubmission(
        user_id=current_user.id,
        record_type=LearningRecordType(record_type),
        title=title,
        description=description,
        attachment_path=file_path
    )
    session.add(sub)
    session.commit()
    return {"ok": True}


@router.get("/submissions/me")
def get_my_submissions(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    submissions = session.exec(
        select(AchievementSubmission)
        .where(AchievementSubmission.user_id == current_user.id)
        .order_by(AchievementSubmission.created_at.desc())
    ).all()
    results = []
    for submission in submissions:
        reviewer_name = None
        if submission.reviewed_by:
            reviewer = session.get(User, submission.reviewed_by)
            reviewer_name = reviewer.full_name or reviewer.username if reviewer else None
        results.append(
            {
                **submission.dict(),
                "attachment_url": _to_static_url(submission.attachment_path),
                "reviewer_name": reviewer_name,
            }
        )
    return results
