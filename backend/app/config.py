from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")

    reference_date: date = Field(default=date(2026, 12, 28), alias="REFERENCE_DATE")
    followup_date: date = Field(default=date(2027, 2, 9), alias="FOLLOWUP_DATE")
    db_path: Path = Field(default=BACKEND_ROOT / "data" / "maya.db", alias="CAREBOOK_DB_PATH")
    documents_dir: Path = Field(
        default=REPO_ROOT / "mayas-documents", alias="CAREBOOK_DOCUMENTS_DIR"
    )
    ollama_base_url: str = Field(default="http://127.0.0.1:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="qwen2.5:3b", alias="OLLAMA_MODEL")
    ollama_timeout_seconds: float = Field(default=90.0, alias="OLLAMA_TIMEOUT_SECONDS")
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://127.0.0.1:8000"]
    )
    allowed_hosts: list[str] = Field(default_factory=lambda: ["127.0.0.1"])


@lru_cache
def get_settings() -> Settings:
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]
