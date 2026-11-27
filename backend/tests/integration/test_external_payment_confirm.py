"""
/external/payment-confirm end to end, on the real database (gap remediation, Phase 2).

A customer created through /external/tasks gets a pending payment request.
Only the Finance App may confirm it, only for the exact amount, and only once;
a rejected confirmation must leave no PaymentConfirmation row behind (the
handler's savepoint), only a 'failed' ExternalTaskLog entry.

Reuses the signed-request fixtures from test_webhook_endpoints.
"""

import json
import uuid

from sqlalchemy import func, select

from app.modules.customers.models import ExternalTaskLog, PaymentConfirmation, PaymentRequest
from tests.integration.test_webhook_endpoints import (  # noqa: F401  (fixtures)
    _add_key, _dispose_app_engines, _headers, db, http, tenant,
)

CONFIRM = "/api/v1/external/payment-confirm"


async def _pending_request(http, db, tenant, amount=15000):
    await _add_key(db, tenant, "sales")
    body = json.dumps({"first_name": "Ada", "last_name": "Lovelace",
                       "email": f"ada-{uuid.uuid4().hex[:6]}@example.com",
                       "amount": amount, "currency": "NGN"}).encode()
    r = await http.post("/api/v1/external/tasks", content=body,
                        headers=_headers(tenant, "sales", body, ref=f"c-{uuid.uuid4().hex[:8]}"))
    assert r.status_code == 200, r.text
    customer_id = uuid.UUID(r.json()["customer_id"])
    pr = (await db.execute(
        select(PaymentRequest).where(PaymentRequest.customer_id == customer_id)
    )).scalar_one()
    return pr


async def _confirm(http, tenant, app_name, payload, ref=None):
    body = json.dumps(payload).encode()
    return await http.post(CONFIRM, content=body,
                           headers=_headers(tenant, app_name, body,
                                            ref=ref or f"p-{uuid.uuid4().hex[:8]}"))


async def _confirmation_count(db, pr):
    return (await db.execute(
        select(func.count()).select_from(PaymentConfirmation)
        .where(PaymentConfirmation.payment_request_id == pr.id)
    )).scalar_one()


async def test_non_finance_app_cannot_confirm(http, db, tenant):
    pr = await _pending_request(http, db, tenant)
    r = await _confirm(http, tenant, "sales",
                       {"payment_request_id": str(pr.id), "amount_paid": 15000})
    assert r.status_code == 403, r.text
    await db.refresh(pr)
    assert pr.status == "pending"


async def test_wrong_amount_rejected_and_rolled_back(http, db, tenant):
    pr = await _pending_request(http, db, tenant)
    await _add_key(db, tenant, "finance")
    ref = f"p-{uuid.uuid4().hex[:8]}"
    r = await _confirm(http, tenant, "finance",
                       {"payment_request_id": str(pr.id), "amount_paid": 7500}, ref=ref)
    assert r.status_code == 422, r.text
    assert "does not match" in r.text

    await db.refresh(pr)
    assert pr.status == "pending"
    assert await _confirmation_count(db, pr) == 0          # savepoint rolled back
    log = (await db.execute(
        select(ExternalTaskLog).where(ExternalTaskLog.external_ref_id == ref)
    )).scalar_one()
    assert log.status == "failed"                           # failure still recorded


async def test_exact_amount_confirms_once(http, db, tenant):
    pr = await _pending_request(http, db, tenant)
    await _add_key(db, tenant, "finance")
    ok = await _confirm(http, tenant, "finance",
                        {"payment_request_id": str(pr.id), "amount_paid": "15000.00"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["project_id"]
    await db.refresh(pr)
    assert pr.status == "paid"
    assert await _confirmation_count(db, pr) == 1

    # A second confirmation under a different ref must not create a second project.
    again = await _confirm(http, tenant, "finance",
                           {"payment_request_id": str(pr.id), "amount_paid": 15000})
    assert again.status_code == 422, again.text
    assert await _confirmation_count(db, pr) == 1
