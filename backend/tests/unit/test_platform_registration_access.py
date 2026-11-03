"""Both tenant provisioning routes enforce operator-managed authority first."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import get_system_db
from app.core.security import create_access_token
from app.dependencies.auth import get_current_user
from main import app


@pytest.mark.parametrize("path", ["/api/v1/auth/register-tenant", "/api/v1/tenants/register"])
@pytest.mark.parametrize("identity", ["anonymous", "tenant_admin", "platform_admin", "demoted_admin"])
async def test_registration_authorizes_before_opening_system_session(monkeypatch, path, identity):
    user_id = uuid.uuid4()
    caller = SimpleNamespace(id=user_id, role=SimpleNamespace(level=1 if identity == "demoted_admin" else 5))
    monkeypatch.setattr(settings, "PLATFORM_ADMIN_USER_IDS",
                        [user_id] if identity in {"platform_admin", "demoted_admin"} else [])
    opened = []

    async def current_user():
        return caller

    async def system_db():
        opened.append(True)
        raise HTTPException(status_code=418, detail="Authorized provisioning reached database dependency")

    overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_system_db] = system_db
    headers = {} if identity == "anonymous" else {
        "Authorization": "Bearer " + create_access_token(str(user_id), {"tenant_id": str(uuid.uuid4())})
    }
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(path, json={}, headers=headers)
        expected = 401 if identity == "anonymous" else 418 if identity == "platform_admin" else 403
        assert response.status_code == expected, response.text
        assert bool(opened) == (identity == "platform_admin")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(overrides)
