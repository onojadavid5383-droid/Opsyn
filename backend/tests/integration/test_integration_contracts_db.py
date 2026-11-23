# ============================================================
# OPSYN — tests/integration/test_integration_contracts_db.py
# Chunk 6.4: the durable channel's contract (app/events/contracts.py, handover outbox v1), against PostGIS:
#   - a real handover writes exactly one outbox event in its own transaction, keyed by its batch, whose payload is
#     a valid v1 event (every key, its type, UUIDs, the summary's counts)
#   - a second event for the same batch is refused by the database (consumers dedupe by batch_id)
#   - a failing delivery is retried a minute later, recording only the exception's class (no message text, which
#     may carry data); a successful one marks it delivered and clears the error
#   - a payload that drops or retypes a v1 key is not a v1 event (the validator itself)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import datetime
import os
import uuid

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.events.contracts import HANDOVER_V1, handover_v1_problems
from app.modules.approval import service as approval
from app.modules.deployment import outbox, service as deployment
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import install_and_verify

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def handed_over(db):
    out = await ref.build(db)
    eng, admin = out.people["engineer"], out.people["admin"]
    did = await ref.new_design(db, eng, "6.4 contract handover")
    load = lambda: service.load_design(db, T, str(did))   # noqa: E731

    async def op(**b):
        return (await operations.apply_operation(db, T, eng, await load(), b))["operation"]
    x, y = ref.X0 - 0.005, ref.Y0 - 0.004
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(), None)
    items = [{"kind": "asset", "id": str(a)} for a in (fdt, fat)] + [
        {"kind": "cable", "id": str(c)} for c in (await db.execute(text(
            "SELECT id FROM net_cables WHERE design_id = :d AND deleted_at IS NULL"), {"d": did})).scalars()]
    await install_and_verify(db, T, admin, await load(), items)
    result = await deployment.promote(db, T, admin, await load())
    S.update(design=did, admin=admin, batch=uuid.UUID(result["handover"]["id"]))
    return result


async def test_a_handover_writes_one_valid_v1_event(db, handed_over):
    rows = (await db.execute(text("SELECT tenant_id, batch_id, payload, delivered_at, attempts FROM handover_outbox WHERE batch_id = :b"),
                             {"b": S["batch"]})).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.tenant_id == T and row.delivered_at is None and row.attempts == 0
    assert handover_v1_problems(row.payload) == [], handover_v1_problems(row.payload)
    p = row.payload
    assert p["batch_id"] == str(S["batch"]) and p["design_id"] == str(S["design"]) and p["actor_id"] == str(S["admin"].id)
    assert p["project_id"] == str(ref.PROJECT_A)
    assert p["summary"]["assets"] == 2 and p["summary"]["cables"] == 1
    # the batch it names is the handover's own record
    assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE id = :b AND tenant_id = :t"),
                             {"b": S["batch"], "t": T})).scalar_one() == 1


async def test_a_second_event_for_the_same_batch_is_refused(db, handed_over):
    async with db.begin_nested() as sp:
        with pytest.raises(IntegrityError):
            await db.execute(text("INSERT INTO handover_outbox(tenant_id, batch_id, payload) VALUES (:t, :b, '{}')"),
                             {"t": T, "b": S["batch"]})
        await sp.rollback()


async def test_a_failed_delivery_is_retried_later_and_records_only_the_error_class(db, handed_over, monkeypatch):
    async def fails(_db, _event):
        raise RuntimeError("secret customer data that must not be stored")
    monkeypatch.setattr(outbox, "deliver", fails)
    await db.execute(text("UPDATE handover_outbox SET next_attempt_at = clock_timestamp() WHERE delivered_at IS NULL"))
    await outbox.dispatch_pending(db, 100)
    r = (await db.execute(text("""
        SELECT attempts, last_error, delivered_at, next_attempt_at - clock_timestamp() AS wait FROM handover_outbox WHERE batch_id = :b
    """), {"b": S["batch"]})).one()
    assert r.attempts == 1 and r.delivered_at is None
    assert r.last_error == "RuntimeError"                                    # the class only, never the message
    assert datetime.timedelta(seconds=50) < r.wait <= datetime.timedelta(minutes=1)
    monkeypatch.undo()

    async def ok(_db, _event):
        return None
    monkeypatch.setattr(outbox, "deliver", ok)
    await db.execute(text("UPDATE handover_outbox SET next_attempt_at = clock_timestamp() WHERE batch_id = :b"), {"b": S["batch"]})
    await outbox.dispatch_pending(db, 100)
    r = (await db.execute(text("SELECT attempts, last_error, delivered_at FROM handover_outbox WHERE batch_id = :b"),
                          {"b": S["batch"]})).one()
    assert r.attempts == 2 and r.last_error is None and r.delivered_at is not None


def test_the_v1_validator_refuses_a_changed_payload():
    good = {"batch_id": str(uuid.uuid4()), "design_id": str(uuid.uuid4()), "design_name": "D", "project_id": str(uuid.uuid4()),
            "actor_id": str(uuid.uuid4()),
            "summary": {"assets": 1, "cables": 1, "cable_m": 12.5, "ducts": 0, "reused": 0, "modified": 0, "retired": 0,
                        "version_no": 1, "extra": "fine"}}
    assert handover_v1_problems(good) == []
    for key in HANDOVER_V1:
        assert handover_v1_problems({k: v for k, v in good.items() if k != key}), key            # a dropped key
    assert handover_v1_problems({**good, "batch_id": "not-a-uuid"})
    assert handover_v1_problems({**good, "summary": {**good["summary"], "assets": "2"}})          # a retyped count
    assert handover_v1_problems({**good, "summary": {**good["summary"], "assets": True}})
