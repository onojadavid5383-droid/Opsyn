# ============================================================
# OPSYN CONFIG — app/core/config.py
# Pydantic v2 settings — ALLOWED_ORIGINS as str to avoid
# pydantic-settings JSON-parsing conflict.
# ============================================================

from pydantic_settings import BaseSettings
from pydantic import ConfigDict, Field, field_validator, model_validator
from typing import Literal
from uuid import UUID

# Fragments of the placeholder secrets shipped in templates (.env.example, the
# k8s manifest) and the usual variants of them. Matched after normalisation.
_SECRET_PLACEHOLDER_MARKERS = (
    "change-me", "changeme", "replace-this", "replace-with", "replace-me",
    "your-secret", "placeholder", "example",
)

_PUBLISHED_TEST_SECRETS = {
    "test-secret-key-minimum-32-characters-long-for-jwt-signing",
    "ci-test-secret-key-minimum-32-characters-long",
}


class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def reject_published_test_secrets(self):
        if self.ENVIRONMENT != "testing" and self.SECRET_KEY in _PUBLISHED_TEST_SECRETS:
            raise ValueError("Published test SECRET_KEY values are only allowed in ENVIRONMENT=testing.")
        return self

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        # Normalise separators so CHANGE_ME_..., change-me-..., Change Me ... and
        # changeme all match; the k8s template's "CHANGE_ME_minimum_..." used to
        # slip past a check for a literal "change-me" prefix.
        normalised = value.lower().replace("_", "-").replace(" ", "-")
        placeholder = any(marker in normalised for marker in _SECRET_PLACEHOLDER_MARKERS)
        if len(value) < 32 or placeholder or len(set(value)) < 8:
            raise ValueError(
                "SECRET_KEY must be a unique random secret of at least 32 characters "
                "(not a template placeholder). Generate one with: "
                "python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        return value

    # ── App ──────────────────────────────────────────────────
    APP_NAME:    str  = "Opsyn"
    ENVIRONMENT: str  = "development"
    DEBUG:       bool = False
    # Trusted operator JSON containing approved profiles/policies and secret
    # references. Empty disables collection operations. This file contains no credentials.
    FIELD_COLLECTION_CONFIG_FILE: str = ""
    # Operator-managed authority; tenant roles cannot grant platform access.
    # Environment value is a JSON array of existing user UUIDs. Empty denies all.
    PLATFORM_ADMIN_USER_IDS: list[UUID] = Field(default_factory=list)

    # ── Database ─────────────────────────────────────────────
    # DATABASE_URL is the restricted application role: no superuser, no
    # BYPASSRLS, so row-level security holds for every API query.
    DATABASE_URL: str
    # SYSTEM_DATABASE_URL is the privileged role (owner, BYPASSRLS) for work
    # that must cross tenants on purpose: migrations, login/registration
    # lookups, Celery sweeps and seeding. Unset means "same as DATABASE_URL",
    # which keeps a single-role setup booting only where verify_db_roles()
    # allows it (ENVIRONMENT=testing).
    SYSTEM_DATABASE_URL: str = ""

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
    # Invite activation and password reset, per client IP.
    TOKEN_REDEEM_RATE_LIMIT_ATTEMPTS: int = 10
    TOKEN_REDEEM_RATE_LIMIT_WINDOW:   int = 900

    # Export budgets (shared across API workers through Redis)
    EXPORT_MAX_ROWS: int = Field(default=5000, ge=1, le=40000)
    EXPORT_RATE_LIMIT: int = Field(default=5, ge=1, le=1000)
    EXPORT_MAX_CONCURRENT: int = Field(default=3, ge=1, le=100)
    EXPORT_MAX_DURATION_SECONDS: int = Field(default=900, ge=30, le=7200)
    # chunk 6.5 (DC-12, measured): the FTTx engine's time grows about with n^3 (10,000 homepasses: ~6 min;
    # 100,000: days). A run larger than this is refused with "split the area", instead of holding a worker for
    # days or exhausting its memory. Raise it only after measuring the engine on the target hardware.
    FTTX_MAX_RUN_HOMEPASSES: int = Field(default=15000, ge=100, le=1_000_000)
    # Underground plan Phase 0 finding P0-S02: a design run had no time limit, so a hung or pathological run held its
    # worker forever. At the homepass cap a run takes about 20 min (n^3 from the 10,000 = 6 min measurement), so
    # the default soft limit gives 3x headroom; the hard limit follows 2 min later. Enforced by prefork workers
    # (production); --pool=solo (dev) does not enforce Celery time limits.
    FTTX_RUN_SOFT_TIME_LIMIT_S: int = Field(default=3600, ge=60, le=86400)
    # Underground plan Phase 0.5: underground runs ship dark. Off: the API refuses to execute or rerun one and the
    # worker fails one it is handed; GET /fttx-designer/capabilities tells the UI which deployments it may offer.
    FTTX_UNDERGROUND_ENABLED: bool = False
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
    def SYSTEM_DB_URL(self) -> str:
        return self.SYSTEM_DATABASE_URL or self.DATABASE_URL

    @property
    def ALLOWED_ORIGINS(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS_STR.split(",") if o.strip()]


settings = Settings()
