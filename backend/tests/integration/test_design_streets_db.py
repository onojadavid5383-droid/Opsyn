# ============================================================
# OPSYN — tests/integration/test_design_streets_db.py
# Field collection & as-built capture, phase 1 (migration 0143, design/streets.py), against real PostGIS:
#   - a box takes the engine's road_name stamp; the engine's "UNASSIGNED" is no name
#   - without a stamp, the nearest named road of the design's road input within 50 m names it
#   - out of reach of every named road, it stays unnamed (NULL) and is counted as such
#   - a box whose wing head (or FDT) sits on another street is borrowed: source_street names that street
#   - a box on its own wing's street is not borrowed; a second run changes nothing
#   - by_street lists items under the street they sit on, borrowed ones labelled, unnamed last
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import json
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import streets
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
X0, Y0, D = ref.X0, ref.Y0, ref.D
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


async def box(db, design, code, kind, at, **attrs):
    return (await db.execute(text("""
        INSERT INTO net_assets (tenant_id, design_id, project_id, asset_code, asset_type, geom, lifecycle_status,
                                creation_method, attributes)
        VALUES (:t, :d, :p, :c, :k, ST_SetSRID(ST_MakePoint(:x, :y), 4326), 'APPROVED', 'MANUAL', CAST(:a AS jsonb))
        RETURNING id
    """), {"t": T, "d": design, "p": ref.PROJECT_A, "c": code, "k": kind, "x": at[0], "y": at[1],
           "a": json.dumps(attrs)})).scalar_one()


async def row(db, rid):
    return (await db.execute(text("SELECT street, source_street FROM net_assets WHERE id = :i"),
                             {"i": rid})).one()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    eng = out.people["engineer"]
    d = await ref.new_design(db, eng, "REF streets")
    S["design"] = d
    near = 0.00005                                           # ~5.5 m off the road
    S["fdt"] = await box(db, d, "STR-FDT-1", "FDT", [X0 + 0.0005, Y0 + near])                       # Ref Street 0
    S["head"] = await box(db, d, "STR-FAT-1", "FAT", [X0 + 0.0015, Y0 + near],
                          parent_fdt_code="STR-FDT-1", wing="A", sequence=1)                         # Ref Street 0
    S["second"] = await box(db, d, "STR-FAT-2", "FAT", [X0 + 0.0015, Y0 + D + near],
                            parent_fdt_code="STR-FDT-1", wing="A", sequence=2)                       # Ref Street 1
    S["stamped"] = await box(db, d, "STR-FAT-3", "FAT", [X0 + 0.0025, Y0 + near],
                             parent_fdt_code="STR-FDT-1", wing="B", sequence=1, road_name="Engine Road")
    S["far"] = await box(db, d, "STR-FAT-4", "FAT", [X0 + 0.0015, Y0 - 0.002], road_name="UNASSIGNED")
    S["pole"] = await box(db, d, "STR-POLE-1", "POLE", [X0 + 0.0015, Y0 + 2 * D + near])            # Ref Street 2
    return out


async def test_streets_and_borrowed_items_are_attributed(db, fx):
    counts = await streets.attribute(db, S["design"])
    assert counts == {"named": 5, "unnamed": 1, "borrowed": 2}, counts

    assert (await row(db, S["fdt"])).street == "Ref Street 0"
    head = await row(db, S["head"])
    assert head.street == "Ref Street 0" and head.source_street is None          # on its FDT's street
    second = await row(db, S["second"])
    assert second.street == "Ref Street 1" and second.source_street == "Ref Street 0"   # borrowed from its wing
    stamped = await row(db, S["stamped"])
    assert stamped.street == "Engine Road" and stamped.source_street == "Ref Street 0"  # the stamp wins; FDT elsewhere
    far = await row(db, S["far"])
    assert far.street is None and far.source_street is None                       # UNASSIGNED and out of reach
    pole = await row(db, S["pole"])
    assert pole.street == "Ref Street 2" and pole.source_street is None           # no wing, no FDT


async def test_a_second_run_changes_nothing(db, fx):
    async def versions():          # an UPDATE writes a new row version (new ctid), even when nothing differs
        return dict((await db.execute(text("SELECT id, ctid::text FROM net_assets WHERE design_id = :d"),
                                      {"d": S["design"]})).all())
    before = await versions()
    await streets.attribute(db, S["design"])
    assert await versions() == before


async def test_by_street_groups_items_where_they_sit(db, fx):
    groups = await streets.by_street(db, S["design"])
    names = [g["street"] for g in groups]
    assert names == ["Engine Road", "Ref Street 0", "Ref Street 1", "Ref Street 2", None]
    street1 = next(g for g in groups if g["street"] == "Ref Street 1")
    assert street1["items"] == [{"id": str(S["second"]), "code": "STR-FAT-2", "type": "FAT",
                                 "borrowed_from": "Ref Street 0", "capture_status": None}]
    assert [i["code"] for i in groups[-1]["items"]] == ["STR-FAT-4"]
