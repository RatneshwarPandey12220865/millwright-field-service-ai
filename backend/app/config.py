import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),  # the same file Docker Compose reads, or one in backend/
        env_prefix="MILLWRIGHT_",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./millwright.db"
    jwt_secret: str = "development-only-secret-change-me-now"
    session_hours: int = 12
    # Gateways on the plant floor send this key with their readings.
    ingest_key: str = "development-only-ingest-key"

    # "inline" diagnoses in a thread of the API process, "worker" leaves it to app.worker.
    diagnosis: Literal["inline", "worker"] = "inline"
    # Wait this long after the last new symptom, so a diagnosis sees the whole picture.
    settle_seconds: int = 15
    raw_hours: int = 6  # raw readings are kept this long, five-minute averages for good

    # "auto" takes DeepSeek when its key is set, then Claude when it has a credential, and
    # the offline rules otherwise.
    llm_provider: Literal["auto", "deepseek", "claude", "offline"] = "auto"
    deepseek_api_key: SecretStr = Field(SecretStr(""), validation_alias="DEEPSEEK_API_KEY")
    deepseek_model: str = "deepseek-flash"
    deepseek_effort: Literal["none", "low", "high", "max"] = "high"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "medium"

    @property
    def provider(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.deepseek_api_key:
            return "deepseek"
        if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
            return "claude"
        return "offline"

    def check_production(self) -> None:
        secrets = (self.jwt_secret, self.ingest_key)
        if self.environment == "production" and any(
            secret.startswith("development-only") for secret in secrets
        ):
            raise RuntimeError("Set MILLWRIGHT_JWT_SECRET and MILLWRIGHT_INGEST_KEY in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.check_production()
    return settings
