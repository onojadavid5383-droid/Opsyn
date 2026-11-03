"""
scripts/create_platform_admin.py -- the only way to get a first user on a fresh
production install (registration is platform-admin only; seeds refuse to run
in production). Driven exactly as an operator would run it.
"""

import asyncio
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core import database
from app.core.config import settings
from app.core.security import verify_password
from scripts.create_platform_admin import main


def _args(tag):
    return ["--org-name", f"Bootstrap {tag}", "--slug", f"boot-{tag}",
            "--email", f"ops-{tag}@example.com", "--first-name", "Ada", "--last-name", "Ops"]


async def _lookup(email):
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            return (await conn.execute(text(
                "SELECT u.id, u.password_hash, r.name, r.level, t.slug FROM users u "
                "JOIN roles r ON r.id = u.role_id JOIN tenants t ON t.id = u.tenant_id "
                "WHERE u.email = :e"), {"e": email})).first()
    finally:
        await engine.dispose()


@pytest.fixture(autouse=True)
def _fresh_app_engines():
    # main() runs its own asyncio.run(); never let it reuse a pooled
    # connection from another event loop, nor leave one behind.
    asyncio.run(database.system_engine.dispose())
    yield
    asyncio.run(database.system_engine.dispose())


def test_creates_org_and_admin_even_in_production(monkeypatch, capsys):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setenv("OPSYN_BOOTSTRAP_PASSWORD", "Bootstrap-secret-42")
    tag = uuid.uuid4().hex[:8]
    main(_args(tag))

    row = asyncio.run(_lookup(f"ops-{tag}@example.com"))
    assert row is not None
    user_id, pw_hash, role, level, slug = row
    assert (role, level, slug) == ("Admin", 5, f"boot-{tag}")
    assert verify_password("Bootstrap-secret-42", pw_hash)
    assert f"Admin user id: {user_id}" in capsys.readouterr().out


def test_refuses_duplicate_without_creating_anything(monkeypatch):
    monkeypatch.setenv("OPSYN_BOOTSTRAP_PASSWORD", "Bootstrap-secret-42")
    tag = uuid.uuid4().hex[:8]
    main(_args(tag))
    with pytest.raises(SystemExit) as exc:
        main(_args(tag))
    assert "already taken" in str(exc.value)


def test_refuses_short_password(monkeypatch):
    monkeypatch.setenv("OPSYN_BOOTSTRAP_PASSWORD", "short-pw")
    tag = uuid.uuid4().hex[:8]
    with pytest.raises(SystemExit) as exc:
        main(_args(tag))
    assert "at least 12" in str(exc.value)
    assert asyncio.run(_lookup(f"ops-{tag}@example.com")) is None


def test_password_is_never_an_argument():
    with pytest.raises(SystemExit):
        main(_args("x") + ["--password", "Bootstrap-secret-42"])


def test_runs_as_its_own_process(tmp_path):
    """Operators run it in a fresh interpreter, where nothing else has imported
    the models. The in-process tests above cannot catch a model that is never
    registered there (User -> Role once failed exactly like this)."""
    import os
    import subprocess
    import sys
    tag = uuid.uuid4().hex[:8]
    env = {**os.environ, "OPSYN_BOOTSTRAP_PASSWORD": "Bootstrap-secret-42",
           "PYTHONIOENCODING": "utf-8"}
    backend = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    proc = subprocess.run([sys.executable, "-m", "scripts.create_platform_admin", *_args(tag)],
                          cwd=backend, env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert "Admin user id:" in proc.stdout
    assert asyncio.run(_lookup(f"ops-{tag}@example.com")) is not None
