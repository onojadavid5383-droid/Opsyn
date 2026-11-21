# ============================================================
# OPSYN — tests/integration/test_change_sets_db.py
# Chunk 5.5 (DC-44..46) against real PostGIS: a maintenance work item (a ticket) changes live plant only through a
# controlled change set, approved by someone else and published like a handover, keeping provenance.
#   - DC-45: the plant itself (position / route, status, capacity / fibre count, removal) can't be edited directly;
#     records (name, notes, attributes, in use) still can
#   - a change set is opened from a ticket (by number, any case); items are validated (a reason, a legal status move,
#     the right geometry, a known type; one per record and kind); frozen once submitted
#   - DC-46: its author can't approve it; a rejection needs a reason; only an approved set is published
#   - publishing applies every item in one transaction, with one audit entry each naming the ticket, the change set,
#     the reason and the approver (and no second entry from the row trigger); the timeline shows it
#   - a record changed after its item was proposed makes publishing refuse the whole set (nothing applied)
#   - retiring ends the record's derived feed connection; withdraw; forced RLS and tenant B gets "not found"
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.network import cable_service, timeline
from app.modules.network import change_sets as cs
from app.modules.network import service as network
from app.modules.network.schemas import AssetUpdate, CableUpdate
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import inspector, ticket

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


async def refused(coro, code=422):
    with pytest.raises(HTTPException) as exc:
        async with S["db"].begin_nested():
            await coro
    assert exc.value.status_code == code, exc.value.detail
    return str(exc.value.detail)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["db"], S["author"] = db, out.people["admin"]
    S["other"] = await inspector(db, T, S["author"])
    x, y = ref.X0 + 0.03, ref.Y0 + 0.03
    ins = """INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, capacity, lifecycle_status, creation_method)
             VALUES (:t, :c, :ty, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :cap, 'ACTIVE', 'MANUAL') RETURNING id"""
    S["fdt"] = str((await db.execute(text(ins), {"t": T, "c": "MS-FDT", "ty": "FDT", "x": x, "y": y, "cap": 32})).scalar_one())
    S["fat"] = str((await db.execute(text(ins), {"t": T, "c": "MS-FAT", "ty": "FAT", "x": x + 0.001, "y": y, "cap": 8})).scalar_one())
    S["old"] = str((await db.execute(text(ins), {"t": T, "c": "MS-FAT-OLD", "ty": "FAT", "x": x + 0.002, "y": y, "cap": 8})).scalar_one())
    S["cable"] = str((await db.execute(text("""
        INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, fiber_count, source_asset_id, dest_asset_id,
                                lifecycle_status, creation_method, route_method)
        VALUES (:t, 'MS-B2B', 'BOX_TO_BOX', ST_SetSRID(ST_MakeLine(ST_MakePoint(:x, :y), ST_MakePoint(:x2, :y)), 4326), 12,
                :a, :b, 'ACTIVE', 'MANUAL', 'IMPORTED') RETURNING id
    """), {"t": T, "x": x, "x2": x + 0.002, "y": y, "a": S["fdt"], "b": S["old"]})).scalar_one())
    from app.modules.network.topology import sync_derived_connections
    await sync_derived_connections(db, T)
    S["task"], S["number"] = await ticket(db, T, S["author"], "Fault on MS-FAT: water ingress")
    S["xy"] = (x, y)
    return out


async def test_the_plant_itself_is_not_edited_directly_but_records_are(db, fx):
    a = S["author"]
    for body in (AssetUpdate(lifecycle_status="FAULTY"), AssetUpdate(capacity=16),
                 AssetUpdate(geometry={"type": "Point", "coordinates": [S["xy"][0] + 0.01, S["xy"][1]]})):
        assert "maintenance change set on a ticket" in await refused(network.update_asset(db, T, a, S["fat"], body), 409)
    assert "retire it through a maintenance change set" in await refused(network.delete_asset(db, T, a, S["fat"]), 409)
    for body in (CableUpdate(fiber_count=24), CableUpdate(lifecycle_status="FAULTY")):
        assert "maintenance change set" in await refused(cable_service.update_cable(db, T, a, S["cable"], body), 409)
    assert "retire it" in await refused(cable_service.delete_cable(db, T, a, S["cable"]), 409)
    rec = await network.update_asset(db, T, a, S["fat"], AssetUpdate(name="FAT at the clinic", used_capacity=5,
                                                                         capacity=8))       # the same capacity: no change
    assert (rec.name, rec.used_capacity) == ("FAT at the clinic", 5)


async def test_a_change_set_is_drafted_from_a_ticket(db, fx):
    a = S["author"]
    assert "No open ticket" in await refused(cs.open_set(db, T, a, "NOPE-1", "x"), 404)
    got = await cs.open_set(db, T, a, S["number"].lower(), "Repair MS-FAT and re-route")
    assert (got["status"], got["ticket"], got["author"]) == ("DRAFT", S["number"], got["author"]) and got["items"] == []
    S["set"] = got["id"]
    x, y = S["xy"]
    add = lambda target, rid, kind, proposed, reason="Water ingress": cs.add_item(  # noqa: E731
        db, T, a, S["set"], target, rid, kind, proposed, reason)
    await add("asset", S["fat"], "STATUS", {"to": "faulty"})
    await add("asset", S["fat"], "CAPACITY", {"capacity": 16}, "Replaced with a 1:16 box")
    await add("asset", S["fat"], "MOVE", {"geometry": {"type": "Point", "coordinates": [x + 0.0011, y]}}, "Moved off the drain")
    await add("cable", S["cable"], "MOVE", {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.001, y + 0.0004], [x + 0.002, y]]}},
              "Re-routed round the culvert")
    got = await add("asset", S["fdt"], "TYPE", {"type": "CABINET", "capacity": 48}, "FDT replaced by a cabinet")
    assert [(i["code"], i["kind"]) for i in got["items"]] == [("MS-FAT", "STATUS"), ("MS-FAT", "CAPACITY"), ("MS-FAT", "MOVE"),
                                                             ("MS-B2B", "MOVE"), ("MS-FDT", "TYPE")]
    assert "already has a status change" in await refused(add("asset", S["fat"], "STATUS", {"to": "FAULTY"}), 409)
    assert "Say why" in await refused(add("asset", S["old"], "RETIRE", {}, "  "))
    assert "FAULTY (a fault) or ACTIVE" in await refused(add("asset", S["old"], "STATUS", {"to": "RETIRED"}))
    assert "can't become active" in await refused(add("asset", S["old"], "STATUS", {"to": "ACTIVE"}))
    assert "already has a move change" in await refused(
        add("cable", S["cable"], "MOVE", {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.002, y]]}}), 409)
    s3 = (await cs.open_set(db, T, a, S["number"], "Scratch"))["id"]
    assert "needs a LineString" in await refused(cs.add_item(
        db, T, a, s3, "cable", S["cable"], "MOVE", {"geometry": {"type": "Point", "coordinates": [x, y]}}, "r"))
    await cs.withdraw(db, T, a, s3)
    assert "Unknown device type" in await refused(add("asset", S["old"], "TYPE", {"type": "TELEPORTER"}))


async def test_review_author_cannot_approve_and_items_freeze(db, fx):
    a, o = S["author"], S["other"]
    assert "Only an approved change set" in await refused(cs.publish(db, T, a, S["set"]), 409)
    await cs.submit(db, T, a, S["set"])
    assert "only while it is a draft" in await refused(cs.add_item(db, T, a, S["set"], "asset", S["old"], "RETIRE", {}, "x"), 409)
    assert "someone else has to approve" in await refused(cs.decide(db, T, a, S["set"], "APPROVE", None), 403)
    assert "Say why it is rejected" in await refused(cs.decide(db, T, o, S["set"], "REJECT", None))
    got = await cs.decide(db, T, o, S["set"], "APPROVE", "Checked on site photos")
    assert got["status"] == "APPROVED" and got["decided"]["note"] == "Checked on site photos"


async def test_publishing_applies_everything_with_provenance(db, fx):
    a = S["author"]
    got = await cs.publish(db, T, a, S["set"])
    assert got["status"] == "PUBLISHED" and len(got["published"]["result"]["applied"]) == 5
    fat = (await db.execute(text("SELECT lifecycle_status, capacity, ST_X(geom) - :x0 AS dx FROM net_assets WHERE id = :i"),
                            {"i": S["fat"], "x0": S["xy"][0]})).one()
    assert (fat.lifecycle_status, fat.capacity, round(fat.dx, 5)) == ("FAULTY", 16, 0.0011)
    fdt = (await db.execute(text("SELECT asset_type, capacity FROM net_assets WHERE id = :i"), {"i": S["fdt"]})).one()
    assert tuple(fdt) == ("CABINET", 48)
    cab = (await db.execute(text("SELECT route_method, ST_NPoints(geom) FROM net_cables WHERE id = :i"), {"i": S["cable"]})).one()
    assert tuple(cab) == ("MANUAL_GEOMETRY", 3)
    trail = (await db.execute(text("""
        SELECT action, changed_fields, new_data->'provenance' AS pv FROM network_audit_log
        WHERE entity_id = :i AND occurred_at > (SELECT decided_at FROM net_change_sets WHERE id = :s) ORDER BY occurred_at
    """), {"i": S["fat"], "s": S["set"]})).all()
    assert [t.action for t in trail] == ["maintenance"] * 3                      # one entry per change, none from the trigger
    pv = trail[0].pv
    assert (pv["ticket"], pv["change_set"], pv["reason"]) == (S["number"], S["set"], "Water ingress") and pv["approved_by"]
    life = await timeline.timeline(db, T, "asset", S["fat"])
    m = [e for e in life["events"] if e["kind"] == "maintenance"]
    assert len(m) == 3 and m[0]["title"] == f"Changed by maintenance ticket {S['number']}"
    assert "status FAULTY" in m[0]["detail"] and "approved by" in m[0]["detail"] and m[0]["ticket"] == S["number"]


async def test_a_record_changed_since_proposed_refuses_the_whole_set(db, fx):
    a, o = S["author"], S["other"]
    s2 = (await cs.open_set(db, T, a, S["number"], "Repaired"))["id"]
    await cs.add_item(db, T, a, s2, "asset", S["fat"], "STATUS", {"to": "ACTIVE"}, "Repaired")
    await cs.add_item(db, T, a, s2, "asset", S["old"], "RETIRE", {}, "Replaced by MS-FAT")
    await cs.submit(db, T, a, s2)
    await cs.decide(db, T, o, s2, "APPROVE", None)
    await network.update_asset(db, T, a, S["fat"], AssetUpdate(description="Lid replaced"))     # a record edit meanwhile
    assert (await cs.get(db, T, s2))["items"][0]["stale"] is True
    msg = await refused(cs.publish(db, T, a, s2), 409)
    assert "MS-FAT changed since this was proposed" in msg
    states = (await db.execute(text("SELECT asset_code, lifecycle_status FROM net_assets WHERE id IN (:a, :b) ORDER BY 1"),
                               {"a": S["fat"], "b": S["old"]})).all()
    assert [tuple(r) for r in states] == [("MS-FAT", "FAULTY"), ("MS-FAT-OLD", "ACTIVE")]     # nothing applied
    await cs.withdraw(db, T, a, s2)
    assert (await cs.get(db, T, s2))["status"] == "WITHDRAWN"


async def test_retiring_ends_its_feed(db, fx):
    from tests.integration.field_helpers import maintain
    up = """SELECT count(*) FROM net_connections k JOIN net_assets d ON d.id = k.dest_asset_id
            WHERE d.id = :i AND k.deleted_at IS NULL AND k.design_id IS NULL"""
    assert (await db.execute(text(up), {"i": S["old"]})).scalar() >= 1
    await maintain(db, T, S["author"], S["other"], [("asset", S["old"], "RETIRE", {}, "Replaced"),
                                                     ("cable", S["cable"], "RETIRE", {}, "Replaced")])
    assert (await db.execute(text("SELECT lifecycle_status FROM net_assets WHERE id = :i"), {"i": S["old"]})).scalar() == "RETIRED"
    assert (await db.execute(text(up), {"i": S["old"]})).scalar() == 0
    assert "is retired" in await refused(cs.add_item(db, T, S["author"], (await cs.open_set(db, T, S["author"], S["number"], "x"))["id"],
                                                     "asset", S["old"], "STATUS", {"to": "ACTIVE"}, "r"))


async def test_listing_and_tenant_isolation(db, fx):
    mine = await cs.listing(db, T, record_id=S["fat"])
    assert {r["status"] for r in mine} >= {"PUBLISHED", "WITHDRAWN"} and all(r["ticket"] == S["number"] for r in mine)
    assert [r["id"] for r in await cs.listing(db, T, state="PUBLISHED", task_id=S["task"])][-1] == S["set"]
    for t in ("net_change_sets", "net_change_items"):
        assert (await db.execute(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = :t"),
                                 {"t": t})).scalar_one(), t
    await refused(cs.get(db, ref.TENANT_B, S["set"]), 404)
    assert await cs.listing(db, ref.TENANT_B) == []
