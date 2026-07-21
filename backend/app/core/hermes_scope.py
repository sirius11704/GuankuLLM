"""Short-lived, signed data scopes for Hermes tool calls.

The MCP service is shared by all Hermes executions.  A user/agent scope must
therefore travel with every data-bearing tool call and be verified server-side
instead of trusting IDs supplied by the model.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Optional

from app.core.config import settings


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _secret() -> bytes:
    # MCP_AUTH_TOKEN is already the deployment-specific secret used by the
    # internal MCP endpoint.  Keep the scope secret separate by derivation.
    return (settings.MCP_AUTH_TOKEN + ":hermes-execution-scope").encode("utf-8")


def issue_execution_scope(user_id: int, agent_key: str, ttl_seconds: int = 900) -> str:
    payload = {
        "uid": int(user_id),
        "agent": agent_key,
        "exp": int(time.time()) + ttl_seconds,
    }
    encoded = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _b64encode(hmac.new(_secret(), encoded.encode("ascii"), hashlib.sha256).digest())
    return encoded + "." + signature


def verify_execution_scope(token: str) -> Optional[dict[str, Any]]:
    if not token or "." not in token:
        return None
    encoded, supplied_signature = token.split(".", 1)
    expected_signature = _b64encode(
        hmac.new(_secret(), encoded.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(supplied_signature, expected_signature):
        return None
    try:
        payload = json.loads(_b64decode(encoded).decode("utf-8"))
        if int(payload.get("uid", 0)) <= 0 or int(payload.get("exp", 0)) < int(time.time()):
            return None
        if not payload.get("agent"):
            return None
        return payload
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        return None
