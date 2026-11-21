# ============================================================
# OPSYN — tests/integration/test_capacity_db.py
# Chunk 5.4 against real PostGIS: design, installed, reserved, allocated and observed capacity are distinct, each with
# a source; double allocation is refused; reservations have an owner and an expiry.
#   live plant: an OLT (4 PON), a FAT (1:8), a 12-fibre cable
#   - the measures read apart, with their sources (design capacity changed on the live record names who)
#   - a port reserved for an owner until a date; someone else can't take it (reserved / allocated); the owner turns the
#     reservation into an allocation; a fibre allocated; release frees it
#   - a reservation needs an expiry in the future and at most a year ahead, and an owner; a faulty port / fibre can't be
#     claimed; a fibre number out of range is refused
#   - an expired reservation is released as "expired" and the port can be taken again
#   - the database refuses a second active claim on a port or a fibre whatever the caller
#   - observations: the latest counts, with its source; none in the future
#   - every change audited; forced RLS; tenant B can't read A's capacity
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import datetime
import os

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.network import capacity as cap
from app.modules.network import fibre_paths as fp
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import inspector, maintain

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
NOW = datetime.datetime.now(datetime.timezone.utc)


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


def measures(got):
    return {m["measure"]: (m["value"], m["source"]) for m in got["measures"]}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    S["db"], S["admin"] = db, out.people["admin"]
    x, y = ref.X0 + 0.02, ref.Y0 + 0.02
    ins = """INSERT INTO net_assets (tenant_id, asset_code, asset_type, geom, capacity, lifecycle_status, creation_method)
             VALUES (:t, :c, :ty, ST_SetSRID(ST_MakePoint(:x, :y), 4326), :cap, 'ACTIVE', 'MANUAL') RETURNING id"""
    S["olt"] = (await db.execute(text(ins), {"t": T, "c": "CP-OLT", "ty": "OLT", "x": x, "y": y, "cap": 4})).scalar_one()
    S["fat"] = (await db.execute(text(ins), {"t": T, "c": "CP-FAT", "ty": "FAT", "x": x + 0.001, "y": y, "cap": 8})).scalar_one()
    S["cable"] = (await db.execute(text("""
        INSERT INTO net_cables (tenant_id, asset_code, cable_category, geom, fiber_count, source_asset_id, dest_asset_id,
                                lifecycle_status, creation_method)
        VALUES (:t, 'CP-CBL', 'DISTRIBUTION', ST_SetSRID(ST_MakeLine(ST_MakePoint(:x, :y), ST_MakePoint(:x2, :y)), 4326), 12,
                :a, :b, 'ACTIVE', 'MANUAL') RETURNING id
    """), {"t": T, "x": x, "x2": x + 0.001, "y": y, "a": S["olt"], "b": S["fat"]})).scalar_one()
    S["ports"] = {p["label"]: p["id"] for p in (await fp.ports(db, T, S["fat"]))["ports"]}
    return out


async def test_the_five_measures_read_apart_with_their_sources(db, fx):
    got = measures(await cap.asset_capacity(db, T, S["fat"]))
    assert got["design"] == (8, "Recorded on the live record")
    assert got["installed"] == (8, "9 ports recorded on the device")         # 8 outputs serve; the input doesn't
    assert got["reserved"][0] == 0 and got["allocated"][0] == 0
    assert got["observed"] == (None, "Nothing observed yet")
    # since chunk 5.5 a capacity change to live plant comes through a maintenance change set (DC-45)
    await maintain(db, T, S["admin"], await inspector(db, T, S["admin"]),
                   [("asset", str(S["fat"]), "CAPACITY", {"capacity": 16}, "Splitter upgraded to 1:16")])
    assert measures(await cap.asset_capacity(db, T, S["fat"]))["design"][0] == 16
    assert measures(await cap.asset_capacity(db, T, S["fat"]))["design"][1].startswith("Changed by maintenance ticket MT-")
    c = measures(await cap.cable_capacity(db, T, S["cable"]))
    assert c["design"][0] == 12 and c["installed"] == (12, "12 fibres in the cable")


async def test_reserve_then_allocate_and_nobody_else_can_take_it(db, fx):
    admin, out3 = S["admin"], S["ports"]["OUT 3"]
    held = await cap.claim(db, T, admin, {"port_id": out3}, "RESERVED", "Customer 4471", "New connection",
                           (NOW + datetime.timedelta(days=14)).isoformat())
    assert (held["kind"], held["owner"]) == ("RESERVED", "Customer 4471") and held["by"]
    msg = await refused(cap.claim(db, T, admin, {"port_id": out3}, "ALLOCATED", "Customer 9000"), 409)
    assert "already reserved for Customer 4471 until" in msg
    await refused(cap.claim(db, T, admin, {"port_id": out3}, "RESERVED", "Someone else",
                            expires_at=(NOW + datetime.timedelta(days=2)).isoformat()), 409)
    given = await cap.claim(db, T, admin, {"port_id": out3}, "ALLOCATED", "customer 4471")      # the owner, any case
    assert given["kind"] == "ALLOCATED" and given["expires_at"] is None
    assert "already allocated for customer 4471" in await refused(
        cap.claim(db, T, admin, {"port_id": out3}, "ALLOCATED", "Customer 9000"), 409)
    reasons = (await db.execute(text("SELECT release_reason FROM net_capacity_claims WHERE port_id = :p ORDER BY created_at"),
                                {"p": out3})).scalars().all()
    assert reasons == ["allocated", None]
    fibre = await cap.claim(db, T, admin, {"cable_id": str(S["cable"]), "fiber_no": 7}, "ALLOCATED", "Backhaul B12")
    got = measures(await cap.asset_capacity(db, T, S["fat"]))
    assert (got["reserved"][0], got["allocated"][0]) == (0, 1)
    assert measures(await cap.cable_capacity(db, T, S["cable"]))["allocated"][0] == 1
    assert (await cap.fibre_claims(db, T, S["cable"]))[7]["owner"] == "Backhaul B12"
    await cap.release(db, T, admin, fibre["id"])
    assert await cap.fibre_claims(db, T, S["cable"]) == {}
    assert "already released" in await refused(cap.release(db, T, admin, fibre["id"]), 409)


async def test_a_reservation_needs_an_owner_and_an_expiry_within_a_year(db, fx):
    admin, out4 = S["admin"], {"port_id": S["ports"]["OUT 4"]}
    assert "needs an expiry" in await refused(cap.claim(db, T, admin, out4, "RESERVED", "X"))
    assert "in the future" in await refused(cap.claim(db, T, admin, out4, "RESERVED", "X", expires_at=(NOW - datetime.timedelta(hours=1)).isoformat()))
    assert "at most a year" in await refused(cap.claim(db, T, admin, out4, "RESERVED", "X", expires_at=(NOW + datetime.timedelta(days=400)).isoformat()))
    assert "who it is for" in await refused(cap.claim(db, T, admin, out4, "ALLOCATED", "  "))
    assert "fibres 1 to 12" in await refused(cap.claim(db, T, admin, {"cable_id": str(S["cable"]), "fiber_no": 13}, "ALLOCATED", "X"))
    await db.execute(text("UPDATE net_ports SET status = 'FAULTY' WHERE id = :p"), {"p": S["ports"]["OUT 4"]})
    assert "is faulty" in await refused(cap.claim(db, T, admin, out4, "ALLOCATED", "X"), 409)


async def test_an_expired_reservation_is_released_and_the_port_can_be_taken(db, fx):
    admin, out5 = S["admin"], S["ports"]["OUT 5"]
    held = await cap.claim(db, T, admin, {"port_id": out5}, "RESERVED", "Survey team", None,
                           (NOW + datetime.timedelta(days=1)).isoformat())
    await db.execute(text("UPDATE net_capacity_claims SET expires_at = clock_timestamp() - interval '1 minute' WHERE id = :i"),
                     {"i": held["id"]})
    assert out5 not in await cap.port_claims(db, T, S["fat"])
    assert (await db.execute(text("SELECT release_reason FROM net_capacity_claims WHERE id = :i"), {"i": held["id"]})).scalar() == "expired"
    assert (await cap.claim(db, T, admin, {"port_id": out5}, "ALLOCATED", "Customer 12"))["owner"] == "Customer 12"


async def test_the_database_refuses_a_second_active_claim(db, fx):
    for target in ({"port_id": S["ports"]["OUT 3"], "cable_id": None, "fiber_no": None},
                   {"port_id": None, "cable_id": S["cable"], "fiber_no": 2}):
        if target["cable_id"]:
            await cap.claim(db, T, S["admin"], {"cable_id": str(S["cable"]), "fiber_no": 2}, "ALLOCATED", "A")
        with pytest.raises(Exception):
            async with db.begin_nested():
                await db.execute(text("""INSERT INTO net_capacity_claims (tenant_id, port_id, cable_id, fiber_no, kind, owner)
                                         VALUES (:t, :port_id, :cable_id, :fiber_no, 'ALLOCATED', 'B')"""), {"t": T, **target})


async def test_observations_the_latest_counts_with_its_source(db, fx):
    admin = S["admin"]
    await cap.observe(db, T, admin, {"asset_id": str(S["fat"])}, 5, "field", (NOW - datetime.timedelta(days=3)).isoformat(), "Site visit")
    await cap.observe(db, T, admin, {"asset_id": str(S["fat"])}, 6, "nms", (NOW - datetime.timedelta(hours=2)).isoformat())
    value, source = measures(await cap.asset_capacity(db, T, S["fat"]))["observed"]
    assert value == 6 and source.startswith("NMS, observed") and "recorded by" in source
    assert "future" in await refused(cap.observe(db, T, admin, {"asset_id": str(S["fat"])}, 1, "field", (NOW + datetime.timedelta(days=1)).isoformat()))
    assert "source must be" in await refused(cap.observe(db, T, admin, {"cable_id": str(S["cable"])}, 1, "guess"))
    trail = (await db.execute(text("""SELECT changed_fields[1] FROM network_audit_log WHERE entity_id IN (:f, :c)
                                      AND changed_fields[1] IN ('claims', 'observed')"""), {"f": S["fat"], "c": S["cable"]})).scalars().all()
    assert trail.count("observed") == 2 and trail.count("claims") >= 4


async def test_tenant_isolation(db, fx):
    for t in ("net_capacity_claims", "net_capacity_observations"):
        assert (await db.execute(text("SELECT relrowsecurity AND relforcerowsecurity FROM pg_class WHERE relname = :t"),
                                 {"t": t})).scalar_one(), t
    await refused(cap.asset_capacity(db, ref.TENANT_B, S["fat"]), 404)
    await refused(cap.cable_capacity(db, ref.TENANT_B, S["cable"]), 404)
    await refused(cap.claim(db, ref.TENANT_B, S["admin"], {"port_id": S["ports"]["OUT 6"]}, "ALLOCATED", "X"), 404)
