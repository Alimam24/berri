"""All settings come from environment variables (or a .env file). See .env.example.

Nothing here is hardcoded per environment: database, secrets and Path service URLs
must be supplied by the deployment.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PATH_NAMES = ("path_1", "path_2", "path_3")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Berri Central Backend"
    environment: Literal["production", "development", "test"] = Field(
        "development", description="development | test | production"
    )
    log_level: str = "INFO"

    # Database (PostgreSQL in every real environment; tests may use SQLite)
    database_url: str = "postgresql+asyncpg://berri:berri@localhost:5432/berri_central"
    database_echo: bool = False

    # Parent authentication (JWT access tokens + rotating refresh tokens)
    jwt_secret: SecretStr = SecretStr("change-me-in-every-environment")
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "berri-central"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # Path services: one base URL and one service credential per Path. Empty URL = Path not deployed.
    path_1_base_url: str = ""
    path_2_base_url: str = ""
    path_3_base_url: str = ""
    path_1_service_token: SecretStr = SecretStr("")
    path_2_service_token: SecretStr = SecretStr("")
    path_3_service_token: SecretStr = SecretStr("")

    skill_registry_file: str = "contracts/skill-registry.json"
    recommender_target_score: float = Field(80, gt=0, le=100, allow_inf_nan=False)
    recommendation_completion_exclusion_days: int = Field(7, ge=1)
    worker_interval: float = Field(5, gt=0)
    worker_concurrency: int = Field(4, ge=1, le=32)
    deletion_retention_days: int = Field(7, ge=1)
    path_read_timeouts: dict[str, float] = {}
    path_connect_timeouts: dict[str, float] = {}

    # Path client behaviour (open item: values to be standardised in the shared specification)
    path_connect_timeout_seconds: float = 3.0
    path_read_timeout_seconds: float = 15.0
    path_max_retries: int = 2
    path_retry_backoff_seconds: float = 0.3
    path_health_timeout_seconds: float = 2.0

    # Sessions: an active session idle for longer than this is closed and a new one is started.
    session_resume_window_minutes: int = 30

    # Request limits
    max_request_body_bytes: int = 1_048_576  # 1 MiB; files go through object storage, never JSON

    cors_allow_origins: list[str] = []

    def path_base_url(self, path: str) -> str:
        return getattr(self, f"{path}_base_url")

    def path_service_token(self, path: str) -> str:
        return getattr(self, f"{path}_service_token").get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
