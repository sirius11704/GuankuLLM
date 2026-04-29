from contextvars import ContextVar
from typing import Optional


_request_user_id: ContextVar[Optional[int]] = ContextVar("request_user_id", default=None)


def set_request_user_id(user_id: Optional[int]) -> None:
    _request_user_id.set(user_id)


def get_request_user_id() -> Optional[int]:
    return _request_user_id.get()

