from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "ClauseGuard AI"
APP_VERSION = "0.2.0"

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Values come from the environment, then backend/.env, then the root .env."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        # Keep secrets out of validation error messages.
        hide_input_in_errors=True,
    )

    # No default on purpose: startup fails clearly when it is not configured.
    database_url: str
    cors_origins: str = "http://localhost:5173"
    # Optional extra allowed origin, added to cors_origins.
    frontend_origin: str | None = None
    app_env: str = "development"

    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    # A different model checks the redlines, so the author does not grade its own work.
    groq_validation_model: str = "openai/gpt-oss-20b"

    embedding_provider: str = "local"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    max_upload_mb: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [*self.cors_origins.split(","), self.frontend_origin or ""]
        cleaned = [o.strip().rstrip("/") for o in origins if o.strip()]
        return list(dict.fromkeys(cleaned))

    @property
    def llm_configured(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
