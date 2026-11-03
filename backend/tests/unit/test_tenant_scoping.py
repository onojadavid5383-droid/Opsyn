"""
Tenant scoping of by-id lookups.

RLS is the backstop, but every by-id lookup must also refuse another tenant's
row on its own -- these tests pin that the application layer does, so a
regression is caught without a database.
"""

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.fttx_designer.router import _get_run_or_404

TENANT_A = uuid.UUID("00000000-0000-0000-0000-00000000000a")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-00000000000b")


class _StubSession:
    """Just enough of AsyncSession for a primary-key lookup."""

    def __init__(self, row):
        self._row = row

    async def get(self, _model, _pk):
        return self._row


@pytest.mark.asyncio
async def test_fttx_run_lookup_returns_own_tenant_run():
    run = SimpleNamespace(id=uuid.uuid4(), tenant_id=TENANT_A)
    assert await _get_run_or_404(_StubSession(run), run.id, TENANT_A) is run


@pytest.mark.asyncio
async def test_fttx_run_lookup_hides_other_tenant_run_as_404():
    run = SimpleNamespace(id=uuid.uuid4(), tenant_id=TENANT_B)
    with pytest.raises(HTTPException) as exc:
        await _get_run_or_404(_StubSession(run), run.id, TENANT_A)
    assert exc.value.status_code == 404
    assert exc.value.detail == "FTTx design run not found"


@pytest.mark.asyncio
async def test_fttx_run_lookup_missing_run_is_404():
    with pytest.raises(HTTPException) as exc:
        await _get_run_or_404(_StubSession(None), uuid.uuid4(), TENANT_A)
    assert exc.value.status_code == 404
