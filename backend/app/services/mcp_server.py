"""
GuankuLLM MCP Server — Hermes 的"外部知识库接口"。

在独立端口 (:9100) 启动 FastAPI 子应用，实现 MCP JSON-RPC 协议。
Hermes 通过 mcp.json 配置连接此 Server，自主调用工具查询系统资源。

核心设计：
- Hermes 是大脑 → 主动调 MCP 查 KB、用户上下文、历史
- 系统是外部知识库 → 通过 MCP 暴露查询接口
- 系统也是运行监控器 → 通过 hermes_control API 持续监控

协议参考: https://modelcontextprotocol.io/
"""
import json
import logging
import os
import threading
from typing import Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("mcp.server")

MCP_PORT = int(os.environ.get("MCP_SERVER_PORT", "9100"))


def _get_mcp_auth_token() -> str:
    """解析 MCP 认证 Token：环境变量 > pydantic settings > 默认值"""
    token = os.environ.get("MCP_AUTH_TOKEN", "")
    if token:
        return token
    try:
        from app.core.config import settings
        return settings.MCP_AUTH_TOKEN
    except Exception:
        return "guankullm-internal-mcp-token"


MCP_AUTH_TOKEN = _get_mcp_auth_token()

mcp_app = FastAPI(title="GuankuLLM MCP Server", docs_url=None, redoc_url=None)


def _verify_auth(request):
    """验证内部 MCP 请求的 Authorization header。"""
    auth = request.headers.get("Authorization", "")
    expected = "Bearer " + MCP_AUTH_TOKEN
    return auth == expected


def _get_db_session():
    """获取数据库会话（独立于主应用 session）。"""
    from app.database import engine
    from sqlmodel import Session
    return Session(engine)


# ── MCP JSON-RPC 端点 ──


@mcp_app.post("/mcp")
async def mcp_jsonrpc(request: Request):
    """MCP JSON-RPC 入口。处理 Hermes 的 tools/list 和 tools/call 请求。"""
    if not _verify_auth(request):
        return JSONResponse(
            status_code=401,
            content={
                "jsonrpc": "2.0",
                "error": {"code": -32001, "message": "Unauthorized"},
                "id": None,
            },
        )

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "error": {"code": -32700, "message": "Parse error"},
                "id": None,
            },
        )

    method = body.get("method", "")
    params = body.get("params", {})
    req_id = body.get("id")

    logger.info("MCP request | method=%s | id=%s", method, req_id)

    if method == "tools/list":
        from app.core.mcp_tools import TOOL_DEFINITIONS
        return JSONResponse({
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": TOOL_DEFINITIONS},
        })

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        session = _get_db_session()
        try:
            from app.core.mcp_tools import dispatch_tool
            result = dispatch_tool(session, tool_name, arguments)
            session.commit()
            return JSONResponse({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, ensure_ascii=False, default=str),
                        },
                    ],
                },
            })
        except Exception as e:
            session.rollback()
            logger.exception("MCP tool call FAILED | tool=%s", tool_name)
            return JSONResponse({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"success": False, "error": str(e)[:500]},
                                ensure_ascii=False,
                            ),
                        },
                    ],
                },
            })
        finally:
            session.close()

    if method == "health":
        return {"status": "ok", "port": MCP_PORT}

    return JSONResponse({
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {
            "code": -32601,
            "message": "Method not found: {}".format(method),
        },
    })


@mcp_app.get("/mcp/health")
async def mcp_health():
    """MCP Server 健康检查端点。"""
    return {"status": "ok", "port": MCP_PORT}


# ── 启动 / 停止 ──

_server_thread: Optional[threading.Thread] = None


def _run_server():
    """在独立线程中运行 MCP Server。"""
    uvicorn.run(
        mcp_app,
        host="127.0.0.1",
        port=MCP_PORT,
        log_level="warning",
        access_log=False,
    )


def start_mcp_server():
    """启动 MCP Server（后台线程）。"""
    global _server_thread

    if _server_thread and _server_thread.is_alive():
        logger.info("MCP Server already running on port %d", MCP_PORT)
        return

    _server_thread = threading.Thread(
        target=_run_server,
        name="mcp-server",
        daemon=True,
    )
    _server_thread.start()
    logger.info("MCP Server started on http://127.0.0.1:%d/mcp", MCP_PORT)


def stop_mcp_server():
    """停止 MCP Server。"""
    global _server_thread
    if _server_thread:
        logger.info("MCP Server stopped (port %d)", MCP_PORT)
        _server_thread = None
