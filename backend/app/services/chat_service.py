import json
from typing import List, Dict, Any, Generator, Iterator
from sqlmodel import Session
from app.services.project_service import call_llm_text, call_llm_json
from app.services.knowledge_service import search_knowledge_with_priority, format_knowledge_context
from app.services.generated_file_service import GeneratedFileService
from app.models.user import User

def chat_general_consulting(
    query: str,
    history: List[Dict[str, str]] = [],
    session: Session = None,
    current_user: User = None,
) -> Iterator[str]:
    """Streaming chat for general consulting. Delegates to unified_hermes_chat for consistent KB-enriched responses."""
    from app.services.unified_hermes_service import unified_hermes_chat
    try:
        reply = unified_hermes_chat(
            session=session,
            user=current_user,
            message=query,
            agent_key="knowledge_consultant",
            channel="web",
        )
    except Exception as e:
        reply = f"AI engine temporarily unavailable: {e}"
    yield reply

