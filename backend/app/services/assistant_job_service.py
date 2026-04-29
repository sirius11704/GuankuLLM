import json
from typing import Dict, Any, List, Optional
from sqlmodel import Session
from datetime import datetime

from app.database import engine
from app.models.system import AssistantJob
from app.models.user import User
from app.services.agent_service import chat_with_assistant

def create_job(user_id: int, query: str, history: List[Dict[str, Any]]) -> AssistantJob:
    job = AssistantJob(
        user_id=user_id,
        status="queued",
        query=query,
        history_json=json.dumps(history or [], ensure_ascii=False),
        result=None,
        error=None,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    with Session(engine) as session:
        session.add(job)
        session.commit()
        session.refresh(job)
        return job

def get_job(job_id: str) -> Optional[AssistantJob]:
    with Session(engine) as session:
        return session.get(AssistantJob, job_id)

def run_job(job_id: str) -> None:
    with Session(engine) as session:
        job = session.get(AssistantJob, job_id)
        if not job:
            return
        user = session.get(User, job.user_id)
        if not user:
            job.status = "error"
            job.error = "User not found"
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()
            return

        try:
            job.status = "running"
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()

            history = []
            try:
                history = json.loads(job.history_json or "[]")
            except Exception:
                history = []

            chunks = []
            for chunk in chat_with_assistant(job.query, history, user, session):
                if chunk:
                    chunks.append(chunk)
                    if len(chunks) % 8 == 0:
                        job.result = "".join(chunks)
                        job.updated_at = datetime.now()
                        session.add(job)
                        session.commit()

            job.result = "".join(chunks)
            job.status = "done"
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()
        except Exception as e:
            job.status = "error"
            job.error = str(e)
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()
