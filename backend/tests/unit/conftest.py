# Minimal conftest for unit tests — sets env vars only, no DB/Redis imports.
import os

os.environ.setdefault("DATABASE_URL",
    "postgresql+asyncpg://opsyn:opsyn@localhost:5432/opsyn_test")
os.environ.setdefault("SECRET_KEY",
    "test-secret-key-minimum-32-characters-long-for-jwt-signing")
os.environ.setdefault("ENVIRONMENT",       "testing")
os.environ.setdefault("REDIS_URL",         "redis://localhost:6379/0")
os.environ.setdefault("CELERY_BROKER_URL", "redis://localhost:6379/1")
os.environ.setdefault("SMTP_PASSWORD",     "test-smtp-password")
os.environ.setdefault("FRONTEND_URL",      "http://localhost:5173")
os.environ.setdefault("ALLOWED_ORIGINS_STR", "http://localhost:5173")


# ── Unit tests need no database ────────────────────────────────
# The root conftest builds the schema and seeds a database for every session.
# Unit tests do not touch one, so these same-named fixtures replace that setup
# here: unit tests run on a machine with no Postgres, and a broken database
# fails the integration run instead of silently skipping the unit tests too.
import pytest


@pytest.fixture(scope="session", autouse=True)
def _db_schema():
    yield


@pytest.fixture(scope="session", autouse=True)
def _seeded_database():
    yield
