import json
import os
import re
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from sqlmodel import Session, select

from app.database import engine
from app.models.knowledge import KnowledgeItem
from app.models.system import KnowledgeParseJob
from app.models.user import User
from app.services.document_parser import extract_text_from_file


def create_job(user_id: int, options: Dict[str, Any]) -> KnowledgeParseJob:
    job = KnowledgeParseJob(
        user_id=user_id,
        status="queued",
        options_json=json.dumps(options or {}, ensure_ascii=False),
        total=0,
        processed=0,
        success=0,
        failed=0,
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


def get_job(job_id: str) -> Optional[KnowledgeParseJob]:
    with Session(engine) as session:
        return session.get(KnowledgeParseJob, job_id)


def _looks_garbled(text: str) -> bool:
    if not text:
        return False
    bad = 0
    total = 0
    for ch in text:
        if ch.isspace():
            continue
        total += 1
        code = ord(ch)
        if 0x0400 <= code <= 0x04FF:
            bad += 1
        elif 0x2500 <= code <= 0x257F:
            bad += 1
        elif ch in {"�"}:
            bad += 2
    if total == 0:
        return False
    return (bad / total) >= 0.35


def _extract_title_from_text(text: str) -> Optional[str]:
    if not text:
        return None
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return None
    candidates = []
    for ln in lines[:30]:
        if 6 <= len(ln) <= 60:
            if re.search(r"[\u4e00-\u9fff]", ln):
                candidates.append(ln)
    if candidates:
        candidates.sort(key=lambda x: (len(x), x.count(" ") * -1), reverse=True)
        return candidates[0]
    for ln in lines[:10]:
        if 6 <= len(ln) <= 80:
            return ln
    return None


def _normalize_meta_info(meta_info: Optional[str]) -> Optional[str]:
    if not meta_info:
        return meta_info
    s = meta_info.strip()
    if not s:
        return meta_info
    if s.startswith("{") and s.endswith("}"):
        return meta_info
    if s.startswith("sha1:"):
        h = s[5:]
        return json.dumps({"sha1": h}, ensure_ascii=False)
    return json.dumps({"raw": s}, ensure_ascii=False)


def _parse_one(item: KnowledgeItem) -> Tuple[bool, str]:
    file_path = (item.file_path or "").strip()
    if not file_path:
        return (False, "missing file_path")
    if not os.path.exists(file_path):
        return (False, f"file not found: {file_path}")
    text = extract_text_from_file(file_path) or ""
    if not text.strip():
        return (False, "empty extracted text")
    return (True, text)


def run_job(job_id: str) -> None:
    with Session(engine) as session:
        job = session.get(KnowledgeParseJob, job_id)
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
            options: Dict[str, Any] = {}
            try:
                options = json.loads(job.options_json or "{}")
            except Exception:
                options = {}

            limit = int(options.get("limit", 500))
            mode = options.get("mode", "unparsed")
            uploads_prefix = options.get("uploads_prefix", "/root/uploads")
            fix_titles = bool(options.get("fix_titles", True))
            fix_meta = bool(options.get("fix_meta", True))

            job.status = "running"
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()

            query = select(KnowledgeItem)
            if mode == "uploads_only":
                query = query.where(KnowledgeItem.file_path != None, KnowledgeItem.file_path.contains(uploads_prefix))
            elif mode == "unparsed":
                query = query.where(
                    (KnowledgeItem.parsed_content == None) |
                    (KnowledgeItem.parsed_content == "") |
                    (KnowledgeItem.content_summary == None) |
                    (KnowledgeItem.content_summary == "") |
                    (KnowledgeItem.content_summary == "待解析")
                )

            items = session.exec(query.order_by(KnowledgeItem.id.desc()).limit(limit)).all()
            job.total = len(items)
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()

            for idx, item in enumerate(items, start=1):
                try:
                    changed = False

                    if fix_meta:
                        new_meta = _normalize_meta_info(item.meta_info)
                        if new_meta != item.meta_info:
                            item.meta_info = new_meta
                            changed = True

                    need_parse = (not item.parsed_content) or (item.content_summary in (None, "", "待解析"))
                    if need_parse:
                        ok, text_or_err = _parse_one(item)
                        if ok:
                            text = text_or_err
                            item.parsed_content = text
                            item.content_summary = (text.strip().replace("\n", " "))[:200]
                            changed = True

                            if fix_titles and _looks_garbled(item.title or ""):
                                t = _extract_title_from_text(text)
                                if t:
                                    item.title = t
                                    changed = True
                        else:
                            job.failed += 1
                            job.processed += 1
                            job.updated_at = datetime.now()
                            session.add(job)
                            session.commit()
                            continue

                    if changed:
                        session.add(item)

                    job.success += 1
                    job.processed += 1

                    if idx % 10 == 0:
                        job.updated_at = datetime.now()
                        session.add(job)
                        session.commit()

                except Exception as e:
                    job.failed += 1
                    job.processed += 1
                    job.error = str(e)
                    job.updated_at = datetime.now()
                    session.add(job)
                    session.commit()

            job.status = "done"
            job.result = f"processed={job.processed} success={job.success} failed={job.failed}"
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()

        except Exception as e:
            job.status = "error"
            job.error = str(e)
            job.updated_at = datetime.now()
            session.add(job)
            session.commit()

