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
    """
    Streaming chat service for general consulting queries.
    Simulates a "Chief Consulting Engineer".
    """
    
    # 1. RAG: Search Knowledge Base
    # Scenario 1: General Consulting (No Project ID)
    knowledge_context = ""
    if session:
        try:
            items = search_knowledge_with_priority(query, project_id=None, session=session)
            knowledge_context = format_knowledge_context(items)
        except Exception as e:
            print(f"RAG Error: {e}")
            
    system_prompt = f"""
    你是一名具有15年工作经验的注册工程咨询工程师，曾主持过多项国家重大工程项目的咨询服务工作，现在被任命为了公司的首席工程咨询智库。
    需要你解答公司咨询工作开展过程中的问题。
    
    【知识库参考信息】
    系统为你检索到了以下内部资料，请优先参考这些内容进行回答：
    {knowledge_context}
    
    你的回答风格应该是：
    1. **专业权威**：引用相关国家标准、政策法规（如发改委、住建部文件）。
    2. **经验丰富**：结合实际案例或常见误区进行解答，不仅仅是背书。
    3. **条理清晰**：使用Markdown格式，分点阐述，重点加粗。
    4. **语气亲切**：虽然是首席专家，但对公司内部同事要乐于助人，解答详尽。
    5. **结合知识库**：如果知识库中有相关内容，请明确引用（如“根据公司《xxx管理制度》...”）。
    
    请根据用户的问题，提供高质量的咨询建议。
    """
    
    # Construct conversation history for context (Simple concatenation for now, 
    # or if underlying LLM supports history natively, pass it. 
    # Our call_llm_text is simple, so we append history to prompt or use a chat API if available.
    # Assuming call_llm_text is a wrapper around a chat model, we can try to format it.)
    
    # Since call_llm_text is a simple request-response, we'll combine history into the prompt
    # or if we want streaming, we need a streaming driver.
    # The current call_llm_text in project_service seems to be non-streaming (returns str).
    # If we want streaming in the frontend, we need to implement a generator here 
    # and use a streaming capable client.
    
    # For this task, we will simulate streaming by yielding chunks if the underlying API doesn't support it,
    # OR we implement a real streaming call if the "call_llm_text" supports it.
    # Let's assume for now we return a generator that yields the full response in chunks 
    # to simulate the UX, or just return full text if backend limitation.
    
    full_prompt = ""
    for msg in history:
        full_prompt += f"{msg['role']}: {msg['content']}\n"
    full_prompt += f"user: {query}\n"
    
    # Call LLM (Non-streaming for now, simulated streaming)
    response = call_llm_text(
        full_prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="通用咨询对话",
        lobster_agent="general_consulting",
    )
    
    # Auto-save the response
    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"通用咨询-{query[:50]}",
            content_text=response,
            source_module="chat",
        )
    except Exception:
        pass

    # Simulate streaming
    yield response

