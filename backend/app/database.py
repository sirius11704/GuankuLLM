import os
import sqlite3

from sqlmodel import SQLModel, create_engine, Session
from app.core.config import settings
# Import all models so metadata is populated for create_all
from app.models import *

engine = create_engine(settings.DATABASE_URL, connect_args={"check_same_thread": False})


def _sqlite_db_path() -> str:
    prefix = "sqlite:///"
    if settings.DATABASE_URL.startswith(prefix):
        return settings.DATABASE_URL[len(prefix):]
    return settings.DATABASE_URL


def _table_exists(cursor: sqlite3.Cursor, table_name: str) -> bool:
    row = cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _table_columns(cursor: sqlite3.Cursor, table_name: str):
    return {row[1] for row in cursor.execute(f"PRAGMA table_info({table_name})").fetchall()}


def _add_column_if_missing(cursor: sqlite3.Cursor, table_name: str, column_name: str, ddl: str) -> None:
    if column_name not in _table_columns(cursor, table_name):
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {ddl}")


def _migrate_training_exam(cursor: sqlite3.Cursor) -> None:
    if not _table_exists(cursor, "trainingexam"):
        return
    _add_column_if_missing(cursor, "trainingexam", "updated_at", "updated_at DATETIME")
    _add_column_if_missing(cursor, "trainingexam", "registration_start", "registration_start DATE")
    _add_column_if_missing(cursor, "trainingexam", "registration_end", "registration_end DATE")
    _add_column_if_missing(cursor, "trainingexam", "passing_score", "passing_score INTEGER NOT NULL DEFAULT 60")
    _add_column_if_missing(cursor, "trainingexam", "lesson_point_value", "lesson_point_value INTEGER NOT NULL DEFAULT 1")
    _add_column_if_missing(cursor, "trainingexam", "mock_exam_point_value", "mock_exam_point_value INTEGER NOT NULL DEFAULT 1")
    _add_column_if_missing(cursor, "trainingexam", "is_active", "is_active BOOLEAN NOT NULL DEFAULT 1")
    cursor.execute(
        """
        UPDATE trainingexam
        SET updated_at = COALESCE(updated_at, created_at)
        WHERE updated_at IS NULL
        """
    )


def _migrate_training_material(cursor: sqlite3.Cursor) -> None:
    if not _table_exists(cursor, "trainingmaterial"):
        return
    columns = _table_columns(cursor, "trainingmaterial")
    required_columns = {
        "title",
        "description",
        "module_type",
        "content_type",
        "source_type",
        "file_path",
        "file_name",
        "file_size",
        "audience",
        "target_role",
        "duration_minutes",
        "lesson_count",
        "due_days",
        "status",
        "ai_question_enabled",
        "exam_id",
        "created_by",
        "created_at",
        "updated_at",
    }
    if required_columns.issubset(columns) and "type" not in columns and "uploaded_at" not in columns:
        return

    cursor.execute("ALTER TABLE trainingmaterial RENAME TO trainingmaterial_legacy")
    cursor.execute(
        """
        CREATE TABLE trainingmaterial (
            title VARCHAR NOT NULL,
            description VARCHAR,
            module_type VARCHAR(8) NOT NULL DEFAULT 'learning',
            content_type VARCHAR(8) NOT NULL,
            source_type VARCHAR(7) NOT NULL DEFAULT 'digital',
            file_path VARCHAR NOT NULL,
            file_name VARCHAR NOT NULL,
            file_size INTEGER NOT NULL DEFAULT 0,
            audience VARCHAR(15) NOT NULL DEFAULT 'all',
            target_role VARCHAR,
            duration_minutes INTEGER NOT NULL DEFAULT 0,
            lesson_count INTEGER NOT NULL DEFAULT 1,
            due_days INTEGER NOT NULL DEFAULT 3,
            status VARCHAR(9) NOT NULL DEFAULT 'published',
            ai_question_enabled BOOLEAN NOT NULL DEFAULT 0,
            exam_id INTEGER,
            created_by INTEGER,
            id INTEGER NOT NULL PRIMARY KEY,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    legacy_columns = _table_columns(cursor, "trainingmaterial_legacy")
    if {"title", "type", "file_path", "id", "uploaded_at"}.issubset(legacy_columns):
        cursor.execute(
            """
            INSERT INTO trainingmaterial (
                title, description, module_type, content_type, source_type, file_path, file_name,
                file_size, audience, target_role, duration_minutes, lesson_count, due_days, status,
                ai_question_enabled, exam_id, created_by, id, created_at, updated_at
            )
            SELECT
                title,
                NULL,
                CASE WHEN exam_id IS NOT NULL THEN 'exam' ELSE 'learning' END,
                COALESCE(type, 'document'),
                'digital',
                file_path,
                file_path,
                0,
                'all',
                NULL,
                0,
                1,
                3,
                'published',
                CASE WHEN COALESCE(type, 'document') = 'document' THEN 1 ELSE 0 END,
                exam_id,
                NULL,
                id,
                COALESCE(uploaded_at, CURRENT_TIMESTAMP),
                COALESCE(uploaded_at, CURRENT_TIMESTAMP)
            FROM trainingmaterial_legacy
            """
        )
    cursor.execute("DROP TABLE trainingmaterial_legacy")


def _migrate_training_question(cursor: sqlite3.Cursor) -> None:
    if not _table_exists(cursor, "trainingquestion"):
        return
    columns = _table_columns(cursor, "trainingquestion")
    required_columns = {
        "material_id",
        "exam_id",
        "question_type",
        "content",
        "options",
        "answer",
        "explanation",
        "difficulty",
        "tags",
        "enabled",
        "created_at",
    }
    if required_columns.issubset(columns) and "type" not in columns:
        return

    cursor.execute("ALTER TABLE trainingquestion RENAME TO trainingquestion_legacy")
    cursor.execute(
        """
        CREATE TABLE trainingquestion (
            material_id INTEGER,
            exam_id INTEGER,
            question_type VARCHAR(8) NOT NULL DEFAULT 'single',
            content VARCHAR NOT NULL,
            options VARCHAR,
            answer VARCHAR NOT NULL,
            explanation VARCHAR,
            difficulty VARCHAR NOT NULL DEFAULT 'medium',
            tags VARCHAR,
            enabled BOOLEAN NOT NULL DEFAULT 1,
            id INTEGER NOT NULL PRIMARY KEY,
            created_at DATETIME NOT NULL
        )
        """
    )
    legacy_columns = _table_columns(cursor, "trainingquestion_legacy")
    if {"content", "answer", "id", "created_at"}.issubset(legacy_columns):
        type_column = "type" if "type" in legacy_columns else "'single'"
        exam_id_column = "exam_id" if "exam_id" in legacy_columns else "NULL"
        options_column = "options" if "options" in legacy_columns else "NULL"
        explanation_column = "explanation" if "explanation" in legacy_columns else "NULL"
        cursor.execute(
            f"""
            INSERT INTO trainingquestion (
                material_id, exam_id, question_type, content, options, answer,
                explanation, difficulty, tags, enabled, id, created_at
            )
            SELECT
                NULL,
                {exam_id_column},
                COALESCE({type_column}, 'single'),
                content,
                {options_column},
                answer,
                {explanation_column},
                'medium',
                NULL,
                1,
                id,
                COALESCE(created_at, CURRENT_TIMESTAMP)
            FROM trainingquestion_legacy
            """
        )
    cursor.execute("DROP TABLE trainingquestion_legacy")


def migrate_legacy_training_schema() -> None:
    db_path = _sqlite_db_path()
    if not db_path or not os.path.exists(db_path):
        return
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        _migrate_training_exam(cursor)
        _migrate_training_material(cursor)
        _migrate_training_question(cursor)
        conn.commit()


def create_db_and_tables():
    migrate_legacy_training_schema()
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session
