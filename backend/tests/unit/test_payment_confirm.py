# ============================================================
# OPSYN — tests/unit/test_payment_confirm.py   (gap remediation, Phase 2)
# /external/payment-confirm: finance-only, amount/currency check,
# no double confirmation, savepoint rollback on rejection, and
# no exception text in 500 responses. DB calls are mocked.
# ============================================================

import json
import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.modules.customers import external_router
from app.modules.customers.service import CustomerService, _check_amount_paid


# ── _check_amount_paid ────────────────────────────────────────

def _pr(amount="15000.00", currency="NGN", status="pending"):
    pr = MagicMock()
    pr.amount = Decimal(amount)
    pr.currency = currency
    pr.status = status
    pr.customer_id = uuid.uuid4()
    return pr


@pytest.mark.parametrize("paid", [15000, 15000.0, "15000", "15000.00"])
def test_amount_matches(paid):
    _check_amount_paid(_pr(), {"amount_paid": paid})


@pytest.mark.parametrize("paid", [14999.99, 15000.01, 0, "7500"])
def test_amount_mismatch_rejected(paid):
    with pytest.raises(ValueError, match="does not match"):
        _check_amount_paid(_pr(), {"amount_paid": paid})


@pytest.mark.parametrize("payload", [{}, {"amount_paid": None}, {"amount_paid": True}])
def test_amount_missing_rejected(payload):
    with pytest.raises(ValueError, match="required"):
        _check_amount_paid(_pr(), payload)


def test_amount_not_a_number_rejected():
    with pytest.raises(ValueError, match="number"):
        _check_amount_paid(_pr(), {"amount_paid": "abc"})


def test_currency_mismatch_rejected():
    with pytest.raises(ValueError, match="currency"):
        _check_amount_paid(_pr(), {"amount_paid": 15000, "currency": "USD"})


def test_currency_case_insensitive():
    _check_amount_paid(_pr(), {"amount_paid": 15000, "currency": "ngn"})


# ── confirm_payment_and_create_pipeline ───────────────────────

def _db_returning(*objs):
    db = AsyncMock()
    results = []
    for o in objs:
        r = MagicMock()
        r.scalar_one_or_none.return_value = o
        results.append(r)
    db.execute.side_effect = results
    db.add = MagicMock()
    return db


@pytest.mark.asyncio
async def test_already_paid_request_rejected():
    pr = _pr(status="paid")
    with pytest.raises(ValueError, match="already been confirmed"):
        await CustomerService().confirm_payment_and_create_pipeline(
            _db_returning(pr), uuid.uuid4(), uuid.uuid4(), "finance",
            {"amount_paid": 15000}, None)
    assert pr.status == "paid"


@pytest.mark.asyncio
async def test_mismatched_amount_leaves_request_unpaid():
    pr = _pr()
    with pytest.raises(ValueError):
        await CustomerService().confirm_payment_and_create_pipeline(
            _db_returning(pr), uuid.uuid4(), uuid.uuid4(), "finance",
            {"amount_paid": 100}, None)
    assert pr.status == "pending"


# ── Router: /payment-confirm ──────────────────────────────────

def _request(body: dict):
    req = MagicMock()
    req.body = AsyncMock(return_value=json.dumps(body).encode())
    return req


def _db_with_savepoint():
    db = AsyncMock()
    db.add = MagicMock()
    sp = AsyncMock()
    sp.is_active = True
    db.begin_nested = AsyncMock(return_value=sp)
    return db, sp


async def _call(app_name="finance", body=None, db=None):
    body = body or {"payment_request_id": str(uuid.uuid4()), "amount_paid": 15000}
    return await external_router.confirm_payment(
        request=_request(body),
        x_webhook_tenant=str(uuid.uuid4()),
        x_webhook_app=app_name,
        x_webhook_signature="sha256=x",
        x_webhook_ref="REF-1",
        db=db or AsyncMock(),
    )


@pytest.mark.parametrize("app_name", ["sales", "hr", "field_tech", "integration"])
@pytest.mark.asyncio
async def test_non_finance_app_forbidden_after_signature_before_processing(app_name):
    db = AsyncMock()
    with (
        patch.object(external_router, "_resolve_tenant_and_verify", new_callable=AsyncMock) as verify,
        patch.object(external_router, "_log_external_event", new_callable=AsyncMock) as log_event,
    ):
        with pytest.raises(HTTPException) as exc:
            await _call(app_name=app_name, db=db)
    assert exc.value.status_code == 403
    verify.assert_awaited_once()          # authenticated first...
    log_event.assert_not_awaited()        # ...then refused before any write


@pytest.mark.asyncio
async def test_rejection_rolls_back_savepoint_and_returns_422():
    db, sp = _db_with_savepoint()
    log = MagicMock(id=uuid.uuid4(), status="received")
    with (
        patch.object(external_router, "_resolve_tenant_and_verify", new_callable=AsyncMock),
        patch.object(external_router, "_log_external_event", new_callable=AsyncMock, return_value=log),
        patch.object(external_router.customer_service, "confirm_payment_and_create_pipeline",
                     new_callable=AsyncMock, side_effect=ValueError("amount_paid 1 does not match")),
    ):
        with pytest.raises(HTTPException) as exc:
            await _call(db=db)
    assert exc.value.status_code == 422
    sp.rollback.assert_awaited_once()
    sp.commit.assert_not_awaited()
    assert log.status == "failed"
    db.commit.assert_awaited()


@pytest.mark.asyncio
async def test_unexpected_error_500_hides_exception_text():
    db, sp = _db_with_savepoint()
    log = MagicMock(id=uuid.uuid4(), status="received")
    with (
        patch.object(external_router, "_resolve_tenant_and_verify", new_callable=AsyncMock),
        patch.object(external_router, "_log_external_event", new_callable=AsyncMock, return_value=log),
        patch.object(external_router.customer_service, "confirm_payment_and_create_pipeline",
                     new_callable=AsyncMock, side_effect=RuntimeError("password=hunter2 at db-host")),
    ):
        with pytest.raises(HTTPException) as exc:
            await _call(db=db)
    assert exc.value.status_code == 500
    assert "hunter2" not in exc.value.detail
    assert str(log.id) in exc.value.detail
    sp.rollback.assert_awaited_once()
    assert "hunter2" in log.error          # kept server-side for diagnosis


@pytest.mark.asyncio
async def test_success_commits_savepoint():
    db, sp = _db_with_savepoint()
    log = MagicMock(id=uuid.uuid4(), status="received")
    project = MagicMock(id=uuid.uuid4(), ticket_number="PRJ-2026-0001")
    with (
        patch.object(external_router, "_resolve_tenant_and_verify", new_callable=AsyncMock),
        patch.object(external_router, "_log_external_event", new_callable=AsyncMock, return_value=log),
        patch.object(external_router.customer_service, "confirm_payment_and_create_pipeline",
                     new_callable=AsyncMock, return_value=project),
    ):
        out = await _call(db=db)
    assert out["project_id"] == str(project.id)
    sp.commit.assert_awaited_once()
    sp.rollback.assert_not_awaited()
    assert log.status == "success"
