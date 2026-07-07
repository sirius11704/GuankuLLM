"""
GuankuLLM Lobster/Hermes Bridge API
将系统现有 25 个 Agent Tool 暴露为 HTTP 端点，供外部 Agent 框架（Hermes/OpenClaw）远程调用。
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Any, Dict, Optional
from sqlmodel import Session
from app.api.deps import get_session, get_current_user
from app.models.user import User
from app.services.agent_service import execute_tool, TOOLS

router = APIRouter(prefix="/lobster", tags=["lobster"])


class ToolCallRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    user_id: Optional[int] = None  # Hermes 传入的目标用户 ID


class ToolCallResponse(BaseModel):
    success: bool
    result: str


@router.get("/tools/list")
def list_tools(current_user: User = Depends(get_current_user)):
    """返回所有可用的 Tool 定义（Hermes 可通过 MCP 动态注册）"""
    return {"tools": TOOLS, "count": len(TOOLS)}


@router.post("/tools/call", response_model=ToolCallResponse)
def call_tool(
    req: ToolCallRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """
    执行指定的 Tool。

    当 Hermes 传入 user_id 时，以目标用户身份执行（权限校验基于目标用户）；
    否则以当前 JWT 认证用户的身份执行。
    """
    # 确定执行用户身份
    if req.user_id is not None:
        user = session.get(User, req.user_id)
        if not user:
            raise HTTPException(status_code=404, detail=f"用户 {req.user_id} 不存在")
    else:
        user = current_user

    # 校验工具名是否在注册表中
    known_tools = {t["function"]["name"] for t in TOOLS}
    if req.tool_name not in known_tools:
        raise HTTPException(
            status_code=400,
            detail=f"未知工具: {req.tool_name}。可用工具: {sorted(known_tools)}",
        )

    try:
        result = execute_tool(req.tool_name, req.arguments, session, user)
        return ToolCallResponse(success=True, result=result)
    except Exception as e:
        return ToolCallResponse(
            success=False, result=f"执行工具 {req.tool_name} 时出错: {str(e)}"
        )
