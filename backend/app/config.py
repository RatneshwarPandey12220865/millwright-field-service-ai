from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MILLWRIGHT_", extra="ignore")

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

    llm_provider: Literal["auto", "claude", "offline"] = "auto"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high"] = "medium"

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
