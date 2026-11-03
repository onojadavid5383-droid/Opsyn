"""SECRET_KEY must refuse template placeholders, whatever their spelling."""

import secrets

import pytest
from pydantic import ValidationError

from app.core.config import Settings

DB = "postgresql+asyncpg://u:p@localhost:5432/db"


def _settings(secret_key: str) -> Settings:
    return Settings(DATABASE_URL=DB, SECRET_KEY=secret_key, _env_file=None)


@pytest.mark.parametrize("value", [
    "CHANGE_ME_minimum_32_character_secret_key",                    # k8s manifest
    "replace-this-with-a-real-secret-key-of-at-least-32-characters",  # .env.example
    "change-me-change-me-change-me-change-me",
    "ChangeMe-0123456789abcdef0123456789abcdef",
    "Replace With Your Own 32+ Character Value Now",
    "your_secret_key_goes_here_and_is_at_least_32",
    "example-0123456789abcdef0123456789abcdef",
    "a" * 64,                                                        # no entropy
    secrets.token_hex(8),                                            # too short
])
def test_placeholder_or_weak_secret_is_refused(value):
    with pytest.raises(ValidationError, match="SECRET_KEY must be a unique random secret"):
        _settings(value)


@pytest.mark.parametrize("value", [
    secrets.token_hex(32),
    secrets.token_urlsafe(48),
    "test-secret-key-minimum-32-characters-long-for-jwt-signing",   # tests/conftest.py
    "ci-test-secret-key-minimum-32-characters-long",                # .github/workflows/ci.yml
])
def test_real_secret_is_accepted(value):
    assert _settings(value).SECRET_KEY == value


@pytest.mark.parametrize("env", ["development", "staging", "production", "prod", ""])
@pytest.mark.parametrize("key", [
    "test-secret-key-minimum-32-characters-long-for-jwt-signing",
    "ci-test-secret-key-minimum-32-characters-long",
])
def test_published_test_secrets_are_rejected_outside_testing(env, key):
    with pytest.raises(ValidationError, match="only allowed in ENVIRONMENT=testing"):
        Settings(DATABASE_URL=DB, SECRET_KEY=key, ENVIRONMENT=env, _env_file=None)


@pytest.mark.parametrize("env", ["development", "staging", "production", "testing"])
def test_random_secret_works_in_each_environment(env):
    secret = secrets.token_hex(32)
    assert Settings(DATABASE_URL=DB, SECRET_KEY=secret, ENVIRONMENT=env,
                    _env_file=None).SECRET_KEY == secret
