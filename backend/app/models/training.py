from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class TrainingAudience(str, Enum):
    ALL = "all"
    ENGINEER = "engineer"
    PROJECT_MANAGER = "project_manager"
    CUSTOM = "custom"


class TrainingContentType(str, Enum):
    DOCUMENT = "document"
    VIDEO = "video"


class TrainingModuleType(str, Enum):
    LEARNING = "learning"
    EXAM = "exam"


class TrainingMaterialSource(str, Enum):
    DIGITAL = "digital"
    PAPER = "paper"


class TrainingMaterialStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class AssignmentStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


class LearningRecordType(str, Enum):
    DOCUMENT = "document"
    VIDEO = "video"
    EXAM_LESSON = "exam_lesson"
    MOCK_EXAM = "mock_exam"
    CERTIFICATE = "certificate"
    ACHIEVEMENT = "achievement"
    PAPER = "paper"
    INTERNAL_SHARING = "internal_sharing"
    OVERDUE_PENALTY = "overdue_penalty"


class SubmissionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ExamQuestionType(str, Enum):
    SINGLE = "single"
    MULTIPLE = "multiple"
    JUDGE = "judge"


class TrainingExamBase(SQLModel):
    name: str = Field(index=True)
    description: Optional[str] = None
    exam_date: Optional[date] = None
    registration_start: Optional[date] = None
    registration_end: Optional[date] = None
    passing_score: int = 60
    lesson_point_value: int = 1
    mock_exam_point_value: int = 1
    is_active: bool = True


class TrainingExam(TrainingExamBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TrainingMaterialBase(SQLModel):
    title: str
    description: Optional[str] = None
    module_type: TrainingModuleType = Field(default=TrainingModuleType.LEARNING)
    content_type: TrainingContentType
    source_type: TrainingMaterialSource = Field(default=TrainingMaterialSource.DIGITAL)
    file_path: str
    file_name: str
    file_size: int = 0
    audience: TrainingAudience = Field(default=TrainingAudience.CUSTOM)
    target_role: Optional[str] = None
    duration_minutes: int = 0
    lesson_count: int = 1
    due_days: int = 3
    status: TrainingMaterialStatus = Field(default=TrainingMaterialStatus.PUBLISHED)
    ai_question_enabled: bool = False
    exam_id: Optional[int] = Field(default=None, foreign_key="trainingexam.id")
    created_by: Optional[int] = Field(default=None, foreign_key="user.id")


class TrainingMaterial(TrainingMaterialBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class TrainingQuestionBase(SQLModel):
    material_id: Optional[int] = Field(default=None, foreign_key="trainingmaterial.id")
    exam_id: Optional[int] = Field(default=None, foreign_key="trainingexam.id")
    question_type: ExamQuestionType = Field(default=ExamQuestionType.SINGLE)
    content: str
    options: Optional[str] = None
    answer: str
    explanation: Optional[str] = None
    difficulty: str = "medium"
    tags: Optional[str] = None
    enabled: bool = True


class TrainingQuestion(TrainingQuestionBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TrainingAssignmentBase(SQLModel):
    material_id: int = Field(foreign_key="trainingmaterial.id")
    user_id: int = Field(foreign_key="user.id")
    assigned_by: Optional[int] = Field(default=None, foreign_key="user.id")
    due_at: datetime
    status: AssignmentStatus = Field(default=AssignmentStatus.PENDING)
    is_mandatory: bool = True


class TrainingAssignment(TrainingAssignmentBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    assigned_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    last_penalty_at: Optional[date] = None


class LearningProgressBase(SQLModel):
    assignment_id: int = Field(foreign_key="trainingassignment.id")
    user_id: int = Field(foreign_key="user.id")
    material_id: int = Field(foreign_key="trainingmaterial.id")
    progress_percent: int = 0
    watched_minutes: int = 0
    completed_lessons: int = 0
    quiz_passed: bool = False
    last_accessed_at: Optional[datetime] = None


class LearningProgress(LearningProgressBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    completed_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class MockExamRecordBase(SQLModel):
    exam_id: int = Field(foreign_key="trainingexam.id")
    user_id: int = Field(foreign_key="user.id")
    score: int = 0
    total_questions: int = 0
    correct_count: int = 0
    passed: bool = False
    answers_json: str = "{}"


class MockExamRecord(MockExamRecordBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    submitted_at: datetime = Field(default_factory=datetime.utcnow)


class ExamEnrollmentBase(SQLModel):
    exam_id: int = Field(foreign_key="trainingexam.id")
    user_id: int = Field(foreign_key="user.id")
    enrolled_at: datetime = Field(default_factory=datetime.utcnow)


class ExamEnrollment(ExamEnrollmentBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)


class PointRuleBase(SQLModel):
    record_type: LearningRecordType = Field(index=True, unique=True)
    rule_name: str
    points: int
    requires_approval: bool = False
    description: Optional[str] = None
    is_penalty: bool = False


class PointRule(PointRuleBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class PointRecordBase(SQLModel):
    user_id: int = Field(foreign_key="user.id")
    record_type: LearningRecordType
    points: int
    source_id: Optional[int] = None
    source_label: Optional[str] = None
    remark: Optional[str] = None


class PointRecord(PointRecordBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AchievementSubmissionBase(SQLModel):
    user_id: int = Field(foreign_key="user.id")
    record_type: LearningRecordType
    title: str
    description: Optional[str] = None
    attachment_path: Optional[str] = None
    status: SubmissionStatus = Field(default=SubmissionStatus.PENDING)
    reviewed_by: Optional[int] = Field(default=None, foreign_key="user.id")
    review_comment: Optional[str] = None


class AchievementSubmission(AchievementSubmissionBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    reviewed_at: Optional[datetime] = None


class UserStudyPlan(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int
    exam_id: int = Field(foreign_key="trainingexam.id")
    plan_content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
