# ============================================================
# OPSYN CONFIG — app/core/config.py
# Pydantic v2 settings — ALLOWED_ORIGINS as str to avoid
# pydantic-settings JSON-parsing conflict.
# ============================================================

from pydantic_settings import BaseSettings
from pydantic import ConfigDict, Field, field_validator
from typing import Literal


class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        if len(value) < 32 or value.lower().startswith(("replace-", "change-me")):
            raise ValueError("SECRET_KEY must be a unique secret of at least 32 characters.")
        return value

    # ── App ──────────────────────────────────────────────────
    APP_NAME:    str  = "Opsyn"
    ENVIRONMENT: str  = "development"
    DEBUG:       bool = False

    # ── Database ─────────────────────────────────────────────
    DATABASE_URL: str

    # ── Redis ────────────────────────────────────────────────
    REDIS_URL:         str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"

    # ── JWT ──────────────────────────────────────────────────
    SECRET_KEY:                   str
    ALGORITHM:                    Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES:  int = Field(default=15, ge=5, le=15)
    REFRESH_TOKEN_EXPIRE_DAYS:    int = 7
    JWT_ISSUER: str = "opsyn-api"
    JWT_AUDIENCE: str = "opsyn-web"
    SESSION_IDLE_TIMEOUT_MINUTES: int = 30
    SESSION_ABSOLUTE_TIMEOUT_DAYS: int = 7

    # ── Email ────────────────────────────────────────────────
    SMTP_HOST:     str = "smtp.sendgrid.net"
    SMTP_PORT:     int = 587
    SMTP_USER:     str = "apikey"
    SMTP_PASSWORD: str = ""
    FROM_EMAIL:    str = "no-reply@opsyn.ng"
    FROM_NAME:     str = "Opsyn Platform"

    # ── Frontend ─────────────────────────────────────────────
    FRONTEND_URL: str = "http://localhost:5173"

    # ── CORS — stored as plain comma-separated string ─────────
    # Use get_allowed_origins() to get as list
    ALLOWED_ORIGINS_STR: str = "http://localhost:5173"

    # ── Bcrypt ───────────────────────────────────────────────
    BCRYPT_ROUNDS: int = 12

    # ── Rate limiting ────────────────────────────────────────
    LOGIN_RATE_LIMIT_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW:   int = 900

    # Export budgets (shared across API workers through Redis)
    EXPORT_MAX_ROWS: int = Field(default=5000, ge=1, le=40000)
    EXPORT_RATE_LIMIT: int = Field(default=5, ge=1, le=1000)
    EXPORT_MAX_CONCURRENT: int = Field(default=3, ge=1, le=100)
    EXPORT_MAX_DURATION_SECONDS: int = Field(default=900, ge=30, le=7200)
    EXPORT_STATEMENT_TIMEOUT_MS: int = Field(default=30000, ge=1000, le=300000)
    EXPORT_ALERT_REPEAT_COUNT: int = Field(default=5, ge=2, le=100)

    # ── Monitoring ───────────────────────────────────────────
    SENTRY_DSN: str = ""

    # ── Dynamic Form Builder ─────────────────────────────────
    # Enable automatic schema migrations (requires forms.admin permission)
    ENABLE_DYNAMIC_MIGRATIONS: bool = True

    # Table naming pattern for dynamic entity tables
    # Pattern: tenant_{tenant_id}_{schema_machine_name}_data
    DYNAMIC_TABLE_PREFIX: str = "tenant"
    DYNAMIC_TABLE_SUFFIX: str = "data"

    # Migration settings
    MAX_MIGRATION_DURATION_SECONDS: int = 300  # 5 minutes timeout
    MIGRATION_WARNING_ROW_COUNT: int = 100000  # Warn if table has 100K+ rows

    # Feature flags for gradual rollout
    ENABLE_MOBILE_FORM_EXPORT: bool = True     # XForm export for KoboCollect
    ENABLE_MIGRATION_ROLLBACK: bool = True     # Allow rollback of migrations

    @property
    def ALLOWED_ORIGINS(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS_STR.split(",") if o.strip()]


settings = Settings()
