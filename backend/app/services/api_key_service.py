from typing import Dict, Optional

from fastapi import HTTPException
from sqlmodel import Session

from app.core.config import settings
from app.models.system import SystemConfig


API_KEY_CONFIG_MAP: Dict[str, str] = {
    "deepseek": "deepseek_api_key",
    "qwen": "qwen_api_key",
    "gpt": "gpt_api_key",
    "gemini": "gemini_api_key",
}


def _normalize_provider(provider: str) -> str:
    normalized = (provider or "").strip().lower()
    if normalized not in API_KEY_CONFIG_MAP:
        raise HTTPException(status_code=400, detail="Unsupported provider")
    return normalized


def get_api_key(session: Session, provider: str) -> str:
    provider = _normalize_provider(provider)
    key_name = API_KEY_CONFIG_MAP[provider]
    stored = session.get(SystemConfig, key_name)
    if stored and stored.value:
        return stored.value.strip()

    # Env fallback keeps compatibility with existing deployments.
    if provider == "deepseek":
        return settings.DEEPSEEK_API_KEY.strip()
    if provider == "qwen":
        return settings.DASHSCOPE_API_KEY.strip()
    return ""


def set_api_key(session: Session, provider: str, key_value: str) -> None:
    provider = _normalize_provider(provider)
    normalized = (key_value or "").strip()
    if len(normalized) < 10:
        raise HTTPException(status_code=400, detail="API Key length is invalid")

    key_name = API_KEY_CONFIG_MAP[provider]
    cfg = session.get(SystemConfig, key_name)
    if cfg:
        cfg.value = normalized
        cfg.description = f"{provider} provider api key (managed by admin)"
    else:
        cfg = SystemConfig(
            key=key_name,
            value=normalized,
            description=f"{provider} provider api key (managed by admin)",
        )
    session.add(cfg)
    session.commit()


def get_key_status(session: Session) -> Dict[str, bool]:
    return {provider: bool(get_api_key(session, provider)) for provider in API_KEY_CONFIG_MAP}


def mask_key(raw: Optional[str]) -> str:
    value = (raw or "").strip()
    if not value:
        return ""
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}***{value[-4:]}"
