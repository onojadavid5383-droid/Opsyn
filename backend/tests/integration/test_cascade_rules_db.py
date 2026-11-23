# ============================================================
# OPSYN — tests/integration/test_cascade_rules_db.py
# Manual design cascading rules (cascade_rules.py) against real PostGIS:
#   sequential: FDT 1:2 → wings A/B of 1:9 → 1:9 → 1:9 → 1:8, drawn in any
#   order, every FAT gets its FDT, wing and position; a 1:8 can't feed on;
#   a FAT takes one feed; no loops; an FDT starts only its splitter's wings;
#   one to many: FATs fed straight from the FDT, never FAT → FAT;
#   a pre-rules design's broken chain is reported, not just "not fed".
# Harness as the other DB tests: NETWORK_GIS_DB_URL, rolled back at the end.
# ============================================================

import os
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import operations, service, validation_service
from app.modules.design.schemas import DesignCreate, DesignUpdate
from tests.integration.gis_harness import a_project

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT = uuid.UUID("00000000-0000-0000-0000-000000000001")
CALLER = types.SimpleNamespace(id=uuid.UUID("00000000-0000-0000-0000-000000000002"), username="t", staff_profile=None)
X0, Y0 = 3.4100, 6.6500

FDT_12 = {"splitter_ratio": "1:2", "dual": False, "equipment_variant": "1x2 FDT"}
FDT_12_DUAL = {"splitter_ratio": "1:2", "dual": True, "equipment_variant": "1x2 dual FDT"}
FAT_19 = {"splitter_ratio": "1:9", "dual": False, "equipment_variant": "1x9 FAT"}
FAT_18 = {"splitter_ratio": "1:8", "dual": False, "equipment_variant": "1x8 FAT"}
FAT_116 = {"splitter_ratio": "1:16", "dual": False, "equipment_variant": "1x16 FAT"}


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


async def new_design(db, name, cascade):
    project = await a_project(db, TENANT)
    out = await service.create_design(db, TENANT, CALLER, str(project),
                                      DesignCreate(name=name, engine_config={"cascade_architecture": cascade}))
    return await service.load_design(db, TENANT, out.id)


async def op(db, design, **body):
    return await operations.apply_operation(db, TENANT, CALLER, design, body)


async def add(db, design, t, attrs, k):
    r = await op(db, design, op="ADD_ASSET", asset_type=t, lng=X0 + k * 0.0003, lat=Y0, attributes=attrs)
    return r["operation"]["asset_id"]


async def link(db, design, a, b):
    return await op(db, design, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight",
                    **{"from": {"asset_id": a}, "to": {"asset_id": b}})


async def refused(db, design, a, b, needle):
    sp = await db.begin_nested()
    try:
        with pytest.raises(HTTPException) as e:
            await link(db, design, a, b)
        assert needle in e.value.detail, e.value.detail
    finally:
        await sp.rollback()


async def stamps(db, ids):
    rows = (await db.execute(text("SELECT id, attributes FROM net_assets WHERE id = ANY(:ids)"),
                             {"ids": [uuid.UUID(i) for i in ids]})).all()
    by = {str(r.id): r.attributes for r in rows}
    return [(by[i].get("parent_fdt_code"), by[i].get("wing"), by[i].get("sequence")) for i in ids]


async def codes(db, design):
    v = await validation_service.validate(db, TENANT, design)
    return [i["code"] for i in v["issues"]]


async def test_sequential_wings_any_order(db):
    d = await new_design(db, "Sequential block", "pcc")
    fdt = await add(db, d, "FDT", FDT_12, 0)
    a = [await add(db, d, "FAT", FAT_19, k) for k in (1, 2, 3)] + [await add(db, d, "FAT", FAT_18, 4)]
    # Wing A drawn from its tail first: the chain only gets its FDT once its head is linked
    await link(db, d, a[2], a[3])
    await link(db, d, a[1], a[2])
    await link(db, d, a[0], a[1])
    assert "FAT_NOT_FED" in await codes(db, d)
    await link(db, d, fdt, a[0])
    code = (await db.execute(text("SELECT asset_code FROM net_assets WHERE id = :i"), {"i": uuid.UUID(fdt)})).scalar_one()
    assert await stamps(db, a) == [(code, "A", 1), (code, "A", 2), (code, "A", 3), (code, "A", 4)]
    assert not {"FAT_NOT_FED", "WING_TOO_LONG", "CASCADE_FROM_TERMINAL"} & set(await codes(db, d))

    # Wing B, then the 1:2 has no third wing
    b = await add(db, d, "FAT", FAT_19, 5)
    await link(db, d, fdt, b)
    assert (await stamps(db, [b]))[0][1:] == ("B", 1)
    extra = await add(db, d, "FAT", FAT_19, 6)
    await refused(db, d, fdt, extra, "starts 2 wings")

    # A 1:8 ends the wing; a 1:9 has one cascade port; a FAT takes one feed; no loops; at most 4 per wing
    await refused(db, d, a[3], extra, "ends the cascade")
    await refused(db, d, a[0], extra, "one cascade port")
    await refused(db, d, b, a[1], "already fed by")
    await refused(db, d, a[2], extra, "one cascade port")
    tail = await add(db, d, "FAT", FAT_19, 7)
    await link(db, d, b, tail)
    await refused(db, d, tail, b, "already fed by")

    # Cutting the head off a wing takes the FDT and wing off the whole chain
    await op(db, d, op="DISCONNECT", source_id=fdt, dest_id=a[0])
    assert await stamps(db, a) == [(None, None, None)] * 4
    assert (await codes(db, d)).count("FAT_NOT_FED") == 5     # the four cut off, and the spare never linked


async def test_dual_fdt_has_four_wings(db):
    d = await new_design(db, "Dual block", "pcc")
    fdt = await add(db, d, "FDT", FDT_12_DUAL, 0)
    heads = [await add(db, d, "FAT", FAT_19, k) for k in (1, 2, 3, 4)]
    for h in heads:
        await link(db, d, fdt, h)
    assert [s[1] for s in await stamps(db, heads)] == ["A", "B", "C", "D"]
    await refused(db, d, fdt, await add(db, d, "FAT", FAT_19, 5), "starts 4 wings")


async def test_one_to_many(db):
    d = await new_design(db, "Direct block", "legacy")
    fdt = await add(db, d, "FDT", FDT_12, 0)
    fats = [await add(db, d, "FAT", FAT_116, k) for k in (1, 2, 3)]
    for f in fats:
        await link(db, d, fdt, f)
    assert [s[1:] for s in await stamps(db, fats)] == [(None, 1), (None, 2), (None, 3)]
    await refused(db, d, fats[0], await add(db, d, "FAT", FAT_19, 4), "one-to-many")
    assert (await codes(db, d)).count("FAT_NOT_FED") == 1     # only the refused spare; the three are fed directly

    # Switching the design to sequential re-derives wings (and flags the third wing of a 1:2)
    await service.update_design(db, TENANT, CALLER, str(d.id), DesignUpdate(engine_config={"cascade_architecture": "pcc"}))
    d = await service.load_design(db, TENANT, str(d.id))
    assert [s[1] for s in await stamps(db, fats)] == ["A", "B", "X3"]
    assert "FDT_TOO_MANY_WINGS" in await codes(db, d)


async def test_a_pre_rules_broken_chain_is_explained(db):
    """The rules refuse these links now; a design drawn before them is reported (as in 'mile 2 rollout')."""
    d = await new_design(db, "Old block", "pcc")
    fdt = await add(db, d, "FDT", FDT_12, 0)
    f6, f7 = await add(db, d, "FAT", FAT_18, 1), await add(db, d, "FAT", FAT_19, 2)
    await link(db, d, fdt, f7)
    for s, t in ((f7, f6), (f6, f7)):          # written straight to the table, as older builds allowed
        await db.execute(text("""
            INSERT INTO net_connections (tenant_id, design_id, source_asset_id, dest_asset_id, connection_type, lifecycle_status)
            VALUES (:tid, :d, :s, :t, 'FEED', 'DESIGNED')
            ON CONFLICT DO NOTHING
        """), {"tid": TENANT, "d": d.id, "s": uuid.UUID(s), "t": uuid.UUID(t)})
    got = set(await codes(db, d))
    assert {"FAT_MULTIPLE_FEEDS", "CASCADE_FROM_TERMINAL"} <= got and "FAT_NOT_FED" not in got
