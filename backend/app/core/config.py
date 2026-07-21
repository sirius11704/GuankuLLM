import os
try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    USE_PYDANTIC_V2 = True
except ImportError:
    from pydantic import BaseSettings
    USE_PYDANTIC_V2 = False

# Calculate Project Root (d:\GuankuLLM-v0.0.1)
# config.py is in backend/app/core/
# ../../../ gives us the root directory
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DB_PATH = os.path.join(ROOT_DIR, "consulting_v2.db")
UPLOADS_DIR = os.path.join(ROOT_DIR, "uploads")

class Settings(BaseSettings):
    PROJECT_NAME: str = "Engineering Consulting Assistant"
    API_V1_STR: str = "/api/v1"
    # Use absolute path for database to ensure consistency regardless of CWD
    DATABASE_URL: str = f"sqlite:///{DB_PATH}"
    UPLOADS_DIR: str = UPLOADS_DIR
    RAG_STORAGE_PATH: str = os.path.join(ROOT_DIR, "rag_storage")
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DASHSCOPE_API_KEY: str = ""
    CORS_ALLOW_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Hermes Agent
    HERMES_BIN: str = "/usr/local/bin/hermes"
    HERMES_ENABLED: bool = True
    HERMES_TIMEOUT: int = 180

    # MCP 内部认证
    MCP_AUTH_TOKEN: str = "guankullm-internal-mcp-token"

    if USE_PYDANTIC_V2:
        model_config = SettingsConfigDict(case_sensitive=True)
    else:
        class Config:
            case_sensitive = True

settings = Settings()
