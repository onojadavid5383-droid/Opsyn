"""Tenant admins need explicit operator authority on both registration APIs."""

import uuid

import pytest

from app.core.config import settings
from app.core.security import decode_token


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("authorized", [False, True])
async def test_registration_with_real_authenticated_admin(client, admin_token, monkeypatch,
                                                        legacy, authorized):
    user_id = uuid.UUID(decode_token(admin_token)["sub"])
    monkeypatch.setattr(settings, "PLATFORM_ADMIN_USER_IDS", [user_id] if authorized else [])
    tag = uuid.uuid4().hex[:12]
    path = "/api/v1/tenants/register" if legacy else "/api/v1/auth/register-tenant"
    payload = ({"org_name": f"Platform {tag}", "admin_email": f"{tag}@example.com",
                "admin_password": "Test-password-123"} if legacy else {
                    "org_name": f"Platform {tag}", "slug": f"platform-{tag}",
                    "first_name": "Test", "last_name": "Admin",
                    "email": f"{tag}@example.com", "password": "Test-password-123"})
    response = await client.post(path, json=payload,
                                 headers={"Authorization": f"Bearer {admin_token}"})
    assert response.status_code == (201 if authorized else 403), response.text
    if authorized:
        assert response.json()["data"]["tenant"]["name"] == f"Platform {tag}"
