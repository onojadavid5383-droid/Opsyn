"""Seed scripts run only against development/test databases (allowlist)."""

import pytest

from app.core.config import settings
from scripts._guard import ensure_seed_allowed


@pytest.mark.parametrize("env", ["production", "staging", "prod", "Production", ""])
def test_seed_refused_outside_dev_and_test(monkeypatch, env):
    monkeypatch.setattr(settings, "ENVIRONMENT", env)
    with pytest.raises(SystemExit) as exc:
        ensure_seed_allowed("seed.py")
    assert "Refusing to run seed.py" in str(exc.value)


@pytest.mark.parametrize("env", ["development", "testing"])
def test_seed_allowed_in_dev_and_test(monkeypatch, env):
    monkeypatch.setattr(settings, "ENVIRONMENT", env)
    ensure_seed_allowed("seed.py")
