"""Real committed PostGIS packages: concurrent publication, stale live targets, outbox visibility/delivery and RLS."""
import asyncio
import os
import uuid
from contextlib import asynccontextmanager

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401

from app.modules.approval import service as approval
from app.modules.deployment import outbox, service as deployment
from app.modules.design import operations, service
from app.modules.design.schemas import DesignCreate
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import install_and_verify

pytestmark = [pytest.mark.skipif(not os.environ.get("NETWORK_GIS_DB_URL"), reason="PostGIS required"),
              pytest.mark.asyncio(loop_scope="module")]
T = ref.TENANT_A


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def prepared():
    engine = create_async_engine(os.environ["NETWORK_GIS_DB_URL"])
    project = uuid.uuid4()
    designs = []
    async with AsyncSession(engine, expire_on_commit=False) as db:
        fx = await ref.build(db)
        admin = fx.people["admin"]
        await db.execute(text("""INSERT INTO projects(id,tenant_id,name,project_type,pipeline_status,auto_generated,updated_at)
            VALUES (:p,:t,'Handover concurrency fixture','infrastructure','not_started',false,now())"""), {"p": project, "t": T})
        for i in range(4):
            made = await service.create_design(db, T, admin, str(project), DesignCreate(name=f"Handover {i}"))
            d = await service.load_design(db, T, made.id)
            designs.append(d.id)
            a = (await operations.apply_operation(db, T, admin, d,
                {"op": "ADD_ASSET", "asset_type": "POLE", "lng": ref.X0 - 0.004, "lat": ref.Y0 - 0.004 - i * 0.0001}))["operation"]["asset_id"]
            if i in (1, 2):
                await operations.apply_operation(db, T, admin, d,
                    {"op": "MODIFY_ASSET", "asset_id": str(fx.olt), "changes": {"name": f"Handover OLT {d.id.hex[:8]} {i}"}, "reason": "Upgrade"})
            for submit in (approval.submit_design, approval.submit_boq):
                request = await submit(db, T, admin, d, None)
                for _ in range(2):
                    await approval.decide(db, T, admin, request["id"], "APPROVE", None)
            await deployment.deploy(db, T, admin, d, None)
            await install_and_verify(db, T, admin, d, [{"kind": "asset", "id": a}])
        original = (await db.execute(text("SELECT name, updated_at FROM net_assets WHERE id=:id"), {"id": fx.olt})).one()
        await db.commit()
    try:
        yield engine, designs, admin, fx.olt
    finally:
        async with AsyncSession(engine) as db:
            # This fixture deliberately commits for real concurrency; remove only its own packages and live additions.
            await db.execute(text("DELETE FROM handover_batches WHERE design_id = ANY(:ids)"), {"ids": designs})
            await db.execute(text("DELETE FROM net_assets WHERE origin_design_id = ANY(:ids)"), {"ids": designs})
            await db.execute(text("DELETE FROM notifications WHERE related_project_id=:p"), {"p": project})
            await db.execute(text("UPDATE project_boq SET as_built_deployment_id=NULL, parent_boq_id=NULL, role=NULL WHERE project_id=:p"), {"p": project})
            await db.execute(text("DELETE FROM deployments WHERE design_id = ANY(:ids)"), {"ids": designs})
            await db.execute(text("DELETE FROM project_boq WHERE project_id=:p"), {"p": project})
            await db.execute(text("DELETE FROM designs WHERE id = ANY(:ids)"), {"ids": designs})
            await db.execute(text("DELETE FROM projects WHERE id=:p"), {"p": project})
            await db.execute(text("UPDATE net_assets SET name=:name,updated_at=:at WHERE id=:id"),
                             {"id": fx.olt, "name": original.name, "at": original.updated_at})
            await db.commit()
        await engine.dispose()


async def publish(engine, design_id, admin):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        d = await service.load_design(db, T, str(design_id))
        try:
            result = await deployment.promote(db, T, admin, d)
            await db.commit()
            return result
        except HTTPException as exc:
            await db.rollback()
            return exc


async def test_simultaneous_retries_return_one_batch(prepared):
    engine, designs, admin, _ = prepared
    first, second = await asyncio.gather(publish(engine, designs[0], admin), publish(engine, designs[0], admin), return_exceptions=True)
    assert not isinstance(first, BaseException) and not isinstance(second, BaseException)
    assert isinstance(first, dict) and first == second
    async with AsyncSession(engine) as db:
        assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE design_id=:d"), {"d": designs[0]})).scalar_one() == 1
        assert (await db.execute(text("SELECT count(*) FROM handover_outbox WHERE batch_id=:b"), {"b": uuid.UUID(first["handover"]["id"])})).scalar_one() == 1


async def test_two_projects_changing_one_live_asset_require_reconciliation(prepared):
    engine, designs, admin, olt = prepared
    results = await asyncio.gather(publish(engine, designs[1], admin), publish(engine, designs[2], admin), return_exceptions=True)
    assert not any(isinstance(r, BaseException) and not isinstance(r, HTTPException) for r in results)
    assert sum(isinstance(r, dict) for r in results) == 1
    refusal = next(r for r in results if isinstance(r, HTTPException))
    assert refusal.status_code == 409 and "changed in the live network" in refusal.detail
    async with AsyncSession(engine) as db:
        batches = (await db.execute(text("SELECT design_id FROM handover_batches WHERE design_id=ANY(:ids)"), {"ids": designs[1:3]})).scalars().all()
        assert len(batches) == 1
        mapped = (await db.execute(text("SELECT result->'handover'->'id_map' FROM handover_batches WHERE design_id=:d"), {"d": batches[0]})).scalar_one()
        changed = next(item for item in mapped if item["change_kind"] == "MODIFY")
        assert changed["operational_id"] == str(olt)
        assert changed["proposed_id"] == str((await db.execute(text("SELECT id FROM design_asset_refs WHERE design_id=:d AND asset_id=:a"), {"d": batches[0], "a": olt})).scalar_one())
        assert (await db.execute(text("SELECT name FROM net_assets WHERE id=:id"), {"id": olt})).scalar_one() == f"Handover OLT {batches[0].hex[:8]} {designs.index(batches[0])}"


async def test_event_is_invisible_before_commit_then_retry_safe_through_worker(prepared, monkeypatch):
    from app.tasks import _db, handover_events
    engine, designs, admin, _ = prepared
    async with AsyncSession(engine, expire_on_commit=False) as writer:
        result = await deployment.promote(writer, T, admin, await service.load_design(writer, T, str(designs[3])))
        batch = uuid.UUID(result["handover"]["id"])
        async with AsyncSession(engine) as observer:
            assert (await observer.execute(text("SELECT count(*) FROM handover_outbox WHERE batch_id=:b"), {"b": batch})).scalar_one() == 0
        await writer.commit()

    @asynccontextmanager
    async def task_session():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            yield db

    monkeypatch.setattr(_db, "task_session", task_session)
    real_deliver = outbox.deliver

    async def fail_after_notification(db, event):
        await real_deliver(db, event)
        raise RuntimeError("notification delivery interrupted")

    # Roll back a notification written before a consumer fails; the outbox stays pending for retry.
    async with AsyncSession(engine) as db:
        before = (await db.execute(text("SELECT count(*) FROM notifications"))).scalar_one()
    with monkeypatch.context() as patch:
        patch.setattr(outbox, "deliver", fail_after_notification)
        failed = await handover_events._dispatch()
        assert failed["failed"] >= 1
    async with AsyncSession(engine) as db:
        assert (await db.execute(text("SELECT count(*) FROM notifications"))).scalar_one() == before
        assert (await db.execute(text("SELECT delivered_at FROM handover_outbox WHERE batch_id=:b"), {"b": batch})).scalar_one() is None
        await db.execute(text("UPDATE handover_outbox SET next_attempt_at=clock_timestamp() WHERE delivered_at IS NULL"))
        await db.commit()
    delivered = await handover_events._dispatch()
    assert delivered["delivered"] >= 1 and delivered["failed"] == 0
    async with AsyncSession(engine) as db:
        assert (await db.execute(text("SELECT delivered_at FROM handover_outbox WHERE batch_id=:b"), {"b": batch})).scalar_one() is not None
        after = (await db.execute(text("SELECT count(*) FROM notifications"))).scalar_one()
    assert await handover_events._dispatch() == {"delivered": 0, "failed": 0}
    async with AsyncSession(engine) as db:
        assert (await db.execute(text("SELECT count(*) FROM notifications"))).scalar_one() == after


async def test_handover_records_are_hidden_and_cross_tenant_links_refused(prepared):
    engine, designs, _, _ = prepared
    async with AsyncSession(engine) as db:
        batch = (await db.execute(text("SELECT id FROM handover_batches WHERE design_id=:d"), {"d": designs[0]})).scalar_one()
        sp = await db.begin_nested()
        try:
            await db.execute(text("DELETE FROM handover_outbox WHERE batch_id=:b"), {"b": batch})
            await db.execute(text("SET LOCAL ROLE opsyn_app"))
            await db.execute(text("SELECT set_config('app.tenant_id',:t,true)"), {"t": str(ref.TENANT_B)})
            assert (await db.execute(text("SELECT count(*) FROM handover_batches WHERE id=:b"), {"b": batch})).scalar_one() == 0
            assert (await db.execute(text("SELECT count(*) FROM handover_outbox"))).scalar_one() == 0
            with pytest.raises(DBAPIError, match="handover_event_batch_fkey"):
                await db.execute(text("INSERT INTO handover_outbox(tenant_id,batch_id,payload) VALUES (:t,:b,'{}')"), {"t": ref.TENANT_B, "b": batch})
        finally:
            await sp.rollback()
            await db.execute(text("RESET ROLE"))
