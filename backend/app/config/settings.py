"""Application configuration loaded securely from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for MuleShield AI backend and ML pipeline."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "MuleShield AI"
    app_env: str = "development"
    debug: bool = False

    # Security
    jwt_secret_key: str = Field(
        default="dev-only-insecure-key-override-in-env",
        description="JWT signing key; override via JWT_SECRET_KEY env var.",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    # Database
    database_url: str = "sqlite:///./muleshield_local.db"

    # Paths
    model_artifacts_dir: str = str(Path(__file__).resolve().parents[2] / "artifacts" / "models")
    data_export_dir: str = str(Path(__file__).resolve().parents[2] / "artifacts" / "data")

    # Fraud scoring & simulation
    default_risk_threshold: float = 0.65
    simulation_default_seed: int = 42
    simulation_interval_seconds: float = 3.0

    # Firebase Cloud Messaging (optional)
    fcm_credentials_path: str = ""
    fcm_enabled: bool = False

    # CORS
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> List[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
