# ============================================================
# OPSYN — tests/integration/test_field_submissions_db.py
# Chunk 3.2 against real PostGIS (migration 0122): field submissions are separate from the working rows.
#   - a captured point (device position), line (cable route), substitution and connection change each create a
#     submission and leave the working rows exactly as they were
#   - accepting applies it (geometry + as-built geometry; attributes; a connection added / removed); rejecting needs a
#     reason and applies nothing
#   - a retry with the same client operation id returns the first submission (no duplicate)
#   - a submission whose target changed since capture is stale: accepting it is refused (409)
#   - a submission can't be reviewed twice; another tenant can't see it
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import json
import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref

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


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF field submissions")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    S["xy"] = (x, y)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    S["fat2"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x + 0.0006, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,       # FAT2 fed from the FDT
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat2"]}})
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    items = [{"kind": "asset", "id": str(S[k])} for k in ("fdt", "fat", "fat2")] + [
        {"kind": "cable", "id": str(c)} for c in (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"),
                                                                    {"d": S["design"]})).scalars()]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    return out


async def snapshot(db) -> dict:
    """Everything a submission could change in the working rows."""
    d = {"d": S["design"]}
    return {
        "assets": (await db.execute(text("""
            SELECT id, ST_AsText(geom), ST_AsText(asbuilt_geom), name, capacity, attributes, updated_at
            FROM net_assets WHERE design_id = :d ORDER BY id"""), d)).all(),
        "cables": (await db.execute(text("""
            SELECT id, ST_AsText(geom), ST_AsText(asbuilt_geom), route_method, length_m, updated_at
            FROM net_cables WHERE design_id = :d ORDER BY id"""), d)).all(),
        "connections": (await db.execute(text("""
            SELECT source_asset_id, dest_asset_id FROM net_connections WHERE design_id = :d AND deleted_at IS NULL
            ORDER BY 1, 2"""), d)).all(),
    }


def point(dx=0.0, dy=0.0):
    x, y = S["xy"]
    return {"type": "Point", "coordinates": [x + 0.00001 + dx, y + 0.0008 + dy]}      # ~1.1 m: within tolerance


async def test_each_kind_of_capture_is_a_submission_that_changes_nothing(db, fx):
    admin = fx.people["admin"]
    before = await snapshot(db)
    x, y = S["xy"]
    made = [
        await sub.submit(db, T, admin, await load(db), "ASSET_POSITION", S["fat"], {"geometry": point()}, "op-pos-1"),
        await sub.submit(db, T, admin, await load(db), "CABLE_ROUTE", S["cable"],
                         {"geometry": {"type": "LineString", "coordinates": [[x, y], [x + 0.00005, y + 0.0004], [x, y + 0.0008]]}}),
        await sub.submit(db, T, admin, await load(db), "SUBSTITUTION", S["fat2"],
                         {"name": "FAT 1:16 (substituted)", "capacity": 16, "attributes": {"model": "XF-16"},
                          "reason": "1:8 out of stock"}),
        await sub.submit(db, T, admin, await load(db), "CONNECTION", None,
                         {"change": "add", "source_id": str(S["fat"]), "dest_id": str(S["fat2"])}),
    ]
    assert [m["status"] for m in made] == ["SUBMITTED"] * 4 and not any(m["duplicate"] for m in made)
    assert await snapshot(db) == before                                          # the working rows are untouched
    S["made"] = {m["kind"]: m["id"] for m in made}
    listed = await sub.listing(db, await load(db))
    assert {x["kind"] for x in listed if x["status"] == "SUBMITTED"} == {"ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION"}


async def test_a_retry_with_the_same_operation_id_returns_the_first(db, fx):
    again = await sub.submit(db, T, fx.people["admin"], await load(db), "ASSET_POSITION", S["fat"], {"geometry": point(0.001)}, "op-pos-1")
    assert again["duplicate"] and again["id"] == S["made"]["ASSET_POSITION"]
    n = (await db.execute(text("SELECT count(*) FROM field_submissions WHERE client_op_id = 'op-pos-1'"))).scalar_one()
    assert n == 1


async def test_accepting_applies_each_kind(db, fx):
    admin = fx.people["admin"]
    for kind in ("ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION"):
        await approve_variation_if_needed(db, T, admin, await load(db), S["made"][kind])        # 3.3: scope changes
        out = await sub.accept(db, T, admin, await load(db), S["made"][kind], "ok")
        assert out["status"] == "ACCEPTED"
    fat = (await db.execute(text("SELECT ST_AsGeoJSON(geom) g, ST_AsGeoJSON(asbuilt_geom) a FROM net_assets WHERE id = :i"),
                            {"i": S["fat"]})).one()
    assert json.loads(fat.g)["coordinates"] == pytest.approx(point()["coordinates"]) == json.loads(fat.a)["coordinates"]
    cab = (await db.execute(text("SELECT route_method, ST_NPoints(geom) n FROM net_cables WHERE id = :i"), {"i": S["cable"]})).one()
    assert cab.route_method == "IMPORTED" and cab.n == 3
    f2 = (await db.execute(text("SELECT name, capacity, attributes FROM net_assets WHERE id = :i"), {"i": S["fat2"]})).one()
    assert (f2.name, f2.capacity, f2.attributes["model"], f2.attributes["substitution_reason"]) == \
        ("FAT 1:16 (substituted)", 16, "XF-16", "1:8 out of stock")
    conn = (await db.execute(text("""
        SELECT count(*) FROM net_connections WHERE design_id = :d AND deleted_at IS NULL AND source_asset_id = :s AND dest_asset_id = :e
    """), {"d": S["design"], "s": S["fat"], "e": S["fat2"]})).scalar_one()
    assert conn == 1
    with pytest.raises(HTTPException) as exc:                                    # reviewed once only
        await sub.accept(db, T, admin, await load(db), S["made"]["CONNECTION"])
    assert exc.value.status_code == 409


async def test_rejecting_needs_a_reason_and_applies_nothing(db, fx):
    admin = fx.people["admin"]
    r = await sub.submit(db, T, admin, await load(db), "CONNECTION", None,
                         {"change": "remove", "source_id": str(S["fat"]), "dest_id": str(S["fat2"])})
    before = await snapshot(db)
    with pytest.raises(HTTPException) as exc:
        await sub.reject(db, T, admin, await load(db), r["id"], "  ")
    assert exc.value.status_code == 422
    out = await sub.reject(db, T, admin, await load(db), r["id"], "The link is in place: photo 14")
    assert out["status"] == "REJECTED" and out["review_note"] == "The link is in place: photo 14"
    assert await snapshot(db) == before


async def test_a_stale_submission_is_refused(db, fx):
    admin = fx.people["admin"]
    r = await sub.submit(db, T, admin, await load(db), "ASSET_POSITION", S["fdt"], {"geometry": point(-0.000005, -0.0008)})
    await db.execute(text("UPDATE net_assets SET name = 'renamed meanwhile', updated_at = clock_timestamp() WHERE id = :i"),
                     {"i": S["fdt"]})
    assert next(x for x in await sub.listing(db, await load(db)) if x["id"] == r["id"])["stale"]
    with pytest.raises(HTTPException) as exc:
        await sub.accept(db, T, admin, await load(db), r["id"])
    assert exc.value.status_code == 409 and "changed since this was captured" in exc.value.detail


async def test_invalid_captures_are_refused_by_name(db, fx):
    admin = fx.people["admin"]
    d = await load(db)
    cases = [
        ("ASSET_POSITION", S["fat"], {"geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]}}, "is a Point"),
        ("CABLE_ROUTE", S["cable"], {"geometry": {"type": "LineString", "coordinates": [[0, 0], [0, 0]]}}, "two different points"),
        ("SUBSTITUTION", S["fat"], {"name": "x"}, "needs a reason"),
        ("CONNECTION", None, {"change": "add", "source_id": str(S["fat"]), "dest_id": str(S["fat"])}, "two different devices"),
        ("ASSET_POSITION", str(uuid.uuid4()), {"geometry": point()}, "not part of this deployment"),
    ]
    for kind, target, payload, msg in cases:
        with pytest.raises(HTTPException) as exc:
            await sub.submit(db, T, admin, d, kind, target, payload)
        assert msg in exc.value.detail, (kind, exc.value.detail)


async def test_another_tenant_cannot_see_them(db, fx):
    n = (await db.execute(text("SELECT count(*) FROM field_submissions WHERE tenant_id = :t"), {"t": ref.TENANT_B})).scalar_one()
    assert n == 0
    with pytest.raises(HTTPException) as exc:                                    # the design isn't theirs
        await service.load_design(db, ref.TENANT_B, str(S["design"]))
    assert exc.value.status_code == 404


async def approve_variation_if_needed(db, tid, admin, design, sid):
    """Chunk 3.3: a submission outside tolerance needs an approved variation before acceptance (what a reviewer does)."""
    from app.modules.approval import service as _approval
    from app.modules.deployment import submissions as _sub
    s = next(x for x in await _sub.listing(db, design) if x["id"] == sid)
    if s["needs_variation"]:
        v = await _sub.raise_variation(db, tid, admin, design, sid, "Agreed on site with the client")
        for _ in range(2):
            await _approval.decide(db, tid, admin, v["variation"]["id"], "APPROVE", None)
