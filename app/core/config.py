from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CV Maker API"
    app_env: str = "development"
    debug: bool = False
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 60 * 8  # 8 hours
    algorithm: str = "HS256"

    # Static admin dashboard credentials (no register)
    admin_email: str = "admin@cvmaker.com"
    admin_password: str = "change-me-admin-password"

    # Mobile app API key — send as X-API-Key (no login)
    mobile_api_key: str = "change-me-mobile-api-key"

    # Device auth: prefer X-Device-Token (JWT). Legacy X-Device-Id allowed in development.
    require_device_token: bool = False
    allow_legacy_device_id: bool = True
    device_token_expire_days: int = 365

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "cvmaker"
    db_user: str = "cvmaker"
    db_password: str = "cvmaker"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30

    # AWS S3 (or S3-compatible). Leave S3_ENDPOINT_URL empty for real AWS.
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""  # e.g. https://s3.amazonaws.com or custom; empty = AWS default
    s3_public_url: str = ""  # optional CDN / public base for object links
    s3_addressing_style: str = "auto"  # auto | virtual | path
    s3_allow_public_fallback: bool = False

    redis_url: str = "redis://localhost:6379"

    max_upload_bytes: int = 10 * 1024 * 1024
    presign_expire_seconds: int = 3600
    allowed_image_types: set[str] = {"image/jpeg", "image/png", "image/webp"}
    engine_version: str = "1.0.0"
    confidence_review_threshold: float = 0.65

    # CORS — comma-separated origins; empty = deny browser cross-origin (non-browser OK)
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173"

    # Trusted hosts — comma-separated; empty = allow all (dev)
    trusted_hosts: str = ""

    # Rate limits
    rate_limit_login_per_minute: int = 10
    rate_limit_api_per_minute: int = 120

    # Quotas / retention
    max_resumes_per_device: int = 50
    max_resume_versions: int = 20
    max_exports_per_device_per_day: int = 30
    export_ttl_hours: int = 72
    max_resume_content_bytes: int = 256 * 1024
    max_job_description_chars: int = 20_000

    # Process template OCR inline (blocks worker). Prefer false + ARQ in production.
    process_inline_default: bool = False

    # OpenAPI docs — off in production unless forced (leave unset to auto)
    enable_docs: bool | None = None

    @field_validator("enable_docs", mode="before")
    @classmethod
    def _empty_docs_to_none(cls, v):
        if v is None or v == "":
            return None
        if isinstance(v, str):
            lowered = v.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off"}:
                return False
        return v

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        password = quote_plus(self.db_password)
        user = quote_plus(self.db_user)
        return (
            f"postgresql+asyncpg://{user}:{password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def docs_enabled(self) -> bool:
        if self.enable_docs is not None:
            return self.enable_docs
        return not self.is_production

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
