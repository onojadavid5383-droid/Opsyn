"""
Signed, unauthenticated webhook endpoints, over HTTP.

These routes have no JWT -- the HMAC signature is the authentication -- so they
are easy to break without noticing: /external/* returned 500 on every call
(the key lookup read an attribute the model does not have) and HR staff.hired
returned 500 (the new user had no role). Each test drives the real route.

Writes go through a session joined to an outer transaction that is rolled back,
so the endpoints' own commit() calls leave nothing behind.
"""

import hashlib
import hmac
import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.modules.all_modules import Role
from app.modules.organisation.models import Department
from app.modules.staff.models import User
from app.modules.tenants.models import Tenant
from app.modules.webhooks.models import WebhookApiKey
from main import app

SECRET = "whsec-" + "3f9a" * 8


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture(autouse=True)
async def _dispose_app_engines():
    """These routes open sessions on the app's module-level engines (the system
    session for cross-tenant email checks). Their pools would otherwise hand
    the next test a connection bound to this test's closed event loop
    ("'NoneType' object has no attribute 'send'"). Kept local to this module:
    an autouse async fixture in conftest clashes with module-scoped loops.
    Disposed before as well as after: an earlier test may have left one."""
    from app.core import database

    async def _dispose():
        await database.engine.dispose()
        if database.system_engine is not database.engine:
            await database.system_engine.dispose()
    await _dispose()
    yield
    await _dispose()


@pytest.fixture
async def db(db_engine):
    async with db_engine.connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False,
                               join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


@pytest.fixture
async def http(db):
    async def override_db():
        yield db
    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
async def tenant(db):
    tag = uuid.uuid4().hex[:8]
    t = Tenant(id=uuid.uuid4(), name=f"wh {tag}", slug=f"wh-{tag}",
               plan="starter", is_active=True, settings={})
    db.add(t)
    await db.flush()
    admin_role = Role(tenant_id=t.id, name="Admin", level=5, is_system_role=True)
    staff_role = Role(tenant_id=t.id, name="Staff", level=1, is_system_role=True)
    dept = Department(tenant_id=t.id, name="Field Ops")
    db.add_all([admin_role, staff_role, dept])
    await db.flush()
    owner = User(tenant_id=t.id, username=f"owner-{tag}", email=f"owner-{tag}@example.com",
                 password_hash="x", role_id=admin_role.id, is_active=True)
    db.add(owner)
    await db.flush()
    return {"tenant": t, "owner": owner, "staff_role": staff_role, "dept": dept}


async def _add_key(db, tenant, app_name):
    db.add(WebhookApiKey(tenant_id=tenant["tenant"].id, app_name=app_name, secret_key=SECRET,
                         is_active=True, created_by=tenant["owner"].id))
    await db.flush()


def _headers(tenant, app_name, body, *, signature=None, ref=None):
    h = {"X-Webhook-Tenant": str(tenant["tenant"].id), "X-Webhook-App": app_name,
         "X-Webhook-Signature": signature or _sign(body), "Content-Type": "application/json"}
    if ref:
        h["X-Webhook-Ref"] = ref
    return h


# ── /external/* ───────────────────────────────────────────────

@pytest.mark.parametrize("path", ["/api/v1/external/tasks", "/api/v1/external/payment-confirm"])
async def test_external_bad_signature_is_401_not_500(http, db, tenant, path):
    await _add_key(db, tenant, "sales")
    body = b'{"first_name": "Ada"}'
    r = await http.post(path, content=body,
                        headers=_headers(tenant, "sales", body, signature="sha256=00"))
    assert r.status_code == 401, r.text


async def test_external_task_with_valid_signature_creates_customer(http, db, tenant):
    await _add_key(db, tenant, "sales")
    body = json.dumps({"first_name": "Ada", "last_name": "Lovelace",
                       "email": f"ada-{uuid.uuid4().hex[:6]}@example.com",
                       "amount": 15000, "currency": "NGN"}).encode()
    ref = f"ref-{uuid.uuid4().hex[:8]}"
    r = await http.post("/api/v1/external/tasks", content=body,
                        headers=_headers(tenant, "sales", body, ref=ref))
    assert r.status_code == 200, r.text
    assert r.json()["customer_id"]

    again = await http.post("/api/v1/external/tasks", content=body,
                            headers=_headers(tenant, "sales", body, ref=ref))
    assert again.status_code == 200, again.text
    assert again.json()["idempotent"] is True


async def test_external_without_key_is_401(http, db, tenant):
    body = b"{}"
    r = await http.post("/api/v1/external/tasks", content=body,
                        headers=_headers(tenant, "sales", body))
    assert r.status_code == 401, r.text


# ── /webhooks/receive  hr / staff.hired ──────────────────────

async def test_hr_staff_hired_creates_inactive_user_with_base_role(http, db, tenant):
    await _add_key(db, tenant, "hr")
    email = f"hire-{uuid.uuid4().hex[:6]}@example.com"
    body = json.dumps({"event": "staff.hired",
                       "data": {"email": email, "first_name": "Grace", "last_name": "Hopper",
                                "job_title": "Splicer", "department": "field ops"}}).encode()
    r = await http.post("/api/v1/webhooks/receive", content=body,
                        headers=_headers(tenant, "hr", body))
    assert r.status_code == 200, r.text
    user = (await db.execute(select(User).where(User.email == email))).scalar_one()
    assert user.role_id == tenant["staff_role"].id
    assert user.is_active is False
    assert user.staff_profile.department_id == tenant["dept"].id


async def test_hr_staff_hired_duplicate_email_in_other_tenant_is_409(http, db, tenant):
    await _add_key(db, tenant, "hr")
    body = json.dumps({"event": "staff.hired",
                       "data": {"email": "admin@opsyn.ng"}}).encode()   # seeded, dev tenant
    r = await http.post("/api/v1/webhooks/receive", content=body,
                        headers=_headers(tenant, "hr", body))
    assert r.status_code == 409, r.text


async def test_hr_staff_hired_never_falls_back_to_an_elevated_role(http, db, tenant):
    """With the Staff role gone only Admin is left: that must be a 422, not an HR-made admin."""
    await _add_key(db, tenant, "hr")
    await db.delete(tenant["staff_role"])
    await db.flush()
    body = json.dumps({"event": "staff.hired",
                       "data": {"email": f"x-{uuid.uuid4().hex[:6]}@example.com",
                                "department": "Field Ops"}}).encode()
    r = await http.post("/api/v1/webhooks/receive", content=body,
                        headers=_headers(tenant, "hr", body))
    assert r.status_code == 422, r.text


async def test_hr_staff_hired_without_department_is_422(http, db, tenant):
    await _add_key(db, tenant, "hr")
    body = json.dumps({"event": "staff.hired",
                       "data": {"email": f"y-{uuid.uuid4().hex[:6]}@example.com"}}).encode()
    r = await http.post("/api/v1/webhooks/receive", content=body,
                        headers=_headers(tenant, "hr", body))
    assert r.status_code == 422, r.text
    assert "department" in r.json()["detail"]


# ── /outages/webhook/smartolt ────────────────────────────────

SMARTOLT = "/api/v1/outages/webhook/smartolt"


async def _smartolt_config(db, tenant, secret=SECRET):
    from app.modules.smartolt.models import SmartOLTConfig
    db.add(SmartOLTConfig(tenant_id=tenant["tenant"].id, webhook_secret=secret))
    await db.flush()


def _smartolt_headers(tenant, body, signature=None):
    h = {"X-Webhook-Tenant": str(tenant["tenant"].id), "Content-Type": "application/json"}
    if signature is not False:
        h["X-SmartOLT-Signature"] = signature or _sign(body)
    return h


async def test_smartolt_signed_event_needs_no_login(http, db, tenant):
    """SmartOLT cannot hold an Opsyn JWT: the signature is its authentication."""
    await _smartolt_config(db, tenant)
    body = b'{"event_type": "heartbeat"}'
    r = await http.post(SMARTOLT, content=body, headers=_smartolt_headers(tenant, body))
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("signature", [False, "sha256=00"])
async def test_smartolt_missing_or_bad_signature_is_401(http, db, tenant, signature):
    await _smartolt_config(db, tenant)
    body = b'{"event_type": "alarm", "affected_subscribers": 500}'
    r = await http.post(SMARTOLT, content=body,
                        headers=_smartolt_headers(tenant, body, signature=signature))
    assert r.status_code == 401
    assert "Signature" in r.json()["detail"]


async def test_smartolt_without_configured_secret_is_401(http, db, tenant):
    await _smartolt_config(db, tenant, secret=None)
    body = b'{"event_type": "alarm"}'
    r = await http.post(SMARTOLT, content=body, headers=_smartolt_headers(tenant, body))
    assert r.status_code == 401
    assert "secret" in r.json()["detail"]


@pytest.fixture
def sent_tasks(monkeypatch):
    """Alarms dispatch Celery notifications by name; record them instead of
    needing a broker."""
    from app.core.celery_app import celery_app
    sent = []
    monkeypatch.setattr(celery_app, "send_task",
                        lambda name, *a, **kw: sent.append(name))
    return sent


async def test_smartolt_signed_alarm_creates_incident(http, db, tenant, sent_tasks):
    from app.modules.all_modules import OutageIncident
    await _smartolt_config(db, tenant)
    event_id = f"evt-{uuid.uuid4().hex[:8]}"
    body = json.dumps({"event_type": "alarm", "event_id": event_id, "olt_id": "OLT-7",
                       "affected_subscribers": 250}).encode()
    r = await http.post(SMARTOLT, content=body, headers=_smartolt_headers(tenant, body))
    assert r.status_code == 200, r.text
    incident = (await db.execute(select(OutageIncident).where(
        OutageIncident.smartolt_event_id == event_id))).scalar_one()
    assert incident.tenant_id == tenant["tenant"].id
    assert incident.severity == "critical"
    assert "notifications.send_outage_notifications" in sent_tasks

    replay = await http.post(SMARTOLT, content=body, headers=_smartolt_headers(tenant, body))
    assert replay.status_code == 200
    assert "Duplicate" in replay.json()["data"]["message"]
