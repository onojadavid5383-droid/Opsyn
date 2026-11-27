# ============================================================
# OPSYN — tests/unit/test_tenant_plan.py   (gap remediation, Phase 3)
# PATCH /tenants/me: a tenant admin may edit name/settings but not
# the commercial plan; only a configured platform admin may.
# ============================================================

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.modules.tenants import router as tenants_router
from app.modules.tenants.schemas import TenantSettingsUpdate


def _admin(level=5):
    u = MagicMock()
    u.id = uuid.uuid4()
    u.role = SimpleNamespace(level=level)
    return u


def _tenant(plan="starter"):
    return SimpleNamespace(id=uuid.uuid4(), name="Acme", slug="acme", plan=plan)


async def _patch(caller, payload, platform_ids=()):
    tenant = _tenant(payload.plan or "starter")
    with (
        patch.object(tenants_router.tenant_service, "update_settings",
                     new_callable=AsyncMock, return_value=tenant) as update,
        patch("app.core.context.tenant_id_ctx") as ctx,
        patch("app.dependencies.auth.settings",
              SimpleNamespace(PLATFORM_ADMIN_USER_IDS=list(platform_ids))),
    ):
        ctx.get.return_value = tenant.id
        out = await tenants_router.update_tenant_settings(payload=payload, db=AsyncMock(), caller=caller)
    return out, update


@pytest.mark.asyncio
async def test_tenant_admin_cannot_change_plan():
    with pytest.raises(HTTPException) as exc:
        await _patch(_admin(), TenantSettingsUpdate(plan="enterprise"))
    assert exc.value.status_code == 403
    assert "plan" in exc.value.detail


@pytest.mark.asyncio
async def test_tenant_admin_can_change_name_and_settings():
    out, update = await _patch(_admin(), TenantSettingsUpdate(name="Acme Ltd", settings={"tz": "UTC"}))
    update.assert_awaited_once()
    assert out["success"] is True


@pytest.mark.asyncio
async def test_platform_admin_can_change_plan():
    caller = _admin()
    out, update = await _patch(caller, TenantSettingsUpdate(plan="enterprise"), platform_ids=[caller.id])
    update.assert_awaited_once()
    assert out["data"]["plan"] == "enterprise"


@pytest.mark.asyncio
async def test_platform_listed_user_below_admin_level_cannot_change_plan():
    caller = _admin(level=4)
    with pytest.raises(HTTPException) as exc:
        await _patch(caller, TenantSettingsUpdate(plan="enterprise"), platform_ids=[caller.id])
    assert exc.value.status_code == 403
