from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.dependencies.auth import require_admin
from app.modules.catalogue import service


async def test_product_update_commits_before_success_response(monkeypatch):
    from app.modules.catalogue.router import update_product
    saved = {"id": str(uuid4()), "product_name": "Updated cable"}
    monkeypatch.setattr(service, "update_product", AsyncMock(return_value=saved))
    db = AsyncMock()
    caller = SimpleNamespace(tenant_id=uuid4())
    result = await update_product(saved["id"], {"product_name": "Updated cable"}, db, caller)
    db.commit.assert_awaited_once()
    assert result == {"success": True, "data": saved}


@pytest.mark.parametrize("level,allowed", [(4, False), (5, True)])
async def test_delete_admin_gate(level, allowed):
    caller = SimpleNamespace(role=SimpleNamespace(level=level))
    if allowed:
        assert await require_admin()(caller) is caller
    else:
        with pytest.raises(HTTPException) as exc:
            await require_admin()(caller)
        assert exc.value.status_code == 403


@pytest.mark.parametrize("linked,conflict", [(False, False), (True, False), (False, True)])
async def test_delete_product_audit_and_reference_protection(monkeypatch, linked, conflict):
    tid, pid = uuid4(), uuid4()
    old = SimpleNamespace(id=pid, product_code="CAB-123", _mapping={"id": pid, "product_code": "CAB-123"})
    product = AsyncMock(return_value=old)
    audit = AsyncMock()
    monkeypatch.setattr(service, "_product", product)
    monkeypatch.setattr(service, "_audit", audit)
    result = MagicMock()
    result.first.return_value = (1,) if linked else None
    db = AsyncMock()
    db.execute.side_effect = [result, IntegrityError("delete", {}, Exception()) if conflict else MagicMock()]
    sp = AsyncMock()
    db.begin_nested.return_value = sp
    if linked or conflict:
        with pytest.raises(HTTPException) as exc:
            await service.delete_product(db, tid, None, str(pid))
        assert exc.value.status_code == 409
        audit.assert_not_awaited()
        if conflict:
            sp.rollback.assert_awaited_once()
    else:
        await service.delete_product(db, tid, None, str(pid))
        sp.commit.assert_awaited_once()
        audit.assert_awaited_once()
        assert audit.call_args.args[6] == "delete"
        assert db.execute.call_args.args[1] == {"t": tid, "id": pid}
    product.assert_awaited_once_with(db, tid, str(pid))
