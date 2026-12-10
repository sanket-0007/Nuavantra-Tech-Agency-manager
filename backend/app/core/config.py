"""Application settings loaded from environment / .env files."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Backend settings. All secrets come from the environment, never from code."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Nuavantra Tech API"
    app_env: str = Field(default="development")  # development | test | production
    app_version: str = "0.1.0"

    firebase_project_id: str = "nuavantra-dev"
    firebase_service_account_json_base64: str = ""
    google_application_credentials: str = ""
    use_firebase_emulators: bool = False

    allowed_origins: str = "http://localhost:5173"

    # Firebase App Check enforcement (reCAPTCHA v3 on the web). Off by default
    # so dev/emulators work without a site key; flip to true once the frontend
    # ships VITE_RECAPTCHA_V3_SITE_KEY (steps in SECURITY.md).
    app_check_enforced: bool = False

    mfa_encryption_key: str = ""

    rate_limit_auth_per_minute: int = 10
    rate_limit_api_per_minute: int = 120
    rate_limit_csv_per_minute: int = 6
    rate_limit_export_per_minute: int = 10

    log_level: str = "INFO"
    docs_enabled: bool = True

    max_request_bytes: int = 1_000_000  # 1 MB default for API endpoints
    max_csv_import_bytes: int = 2_000_000  # brief §17.2: CSV import capped at 2 MB

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @field_validator("app_env")
    @classmethod
    def _valid_env(cls, v: str) -> str:
        allowed = {"development", "test", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    get_settings.cache_clear()
