from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class AppConfig(BaseModel):
    title: str = "IT Helpdesk Agent"
    host: str = "127.0.0.1"
    port: int = 8000


class ModelConfig(BaseModel):
    provider: str = "openai-compatible"
    model: str = ""
    api_key: str = ""
    base_url: str = ""
    timeout: int = 30
    retry: int = 2
    temperature: float = 0.2
    max_tokens: int = 600


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IT_HELPDESK_", extra="ignore")

    config_path: str = Field(default="config/settings.yaml", alias="CONFIG")
    app: AppConfig = Field(default_factory=AppConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)


def _load_yaml_settings(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    yaml_path = BASE_DIR / settings.config_path
    yaml_data = _load_yaml_settings(yaml_path)
    model_data = dict(yaml_data.get("model", {}))
    if not model_data.get("api_key"):
        model_data["api_key"] = os.getenv("IT_HELPDESK_MODEL_API_KEY", "") or os.getenv("DASHSCOPE_API_KEY", "")
    return Settings(
        CONFIG=settings.config_path,
        app=yaml_data.get("app", {}),
        model=model_data,
    )
