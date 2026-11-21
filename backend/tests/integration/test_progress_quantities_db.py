# ============================================================
# OPSYN — tests/integration/test_progress_quantities_db.py
# Chunk 4.1 against real PostGIS: reported, verified and accepted quantities per released baseline line.
#   - before release there is nothing to reconcile; after release every line starts at 0 reported / verified
#   - installing one device reports it, not verifies it; verifying moves it to verified
#   - a cable whose field route was accepted reports its installed length (the geodesic length of the field geometry, computed
#     here on the WGS84 ellipsoid), in the engineering line AND in the priced product line mapped to it
#   - a manual line can't be measured from the field: its quantity is shown as unattributed, never guessed
#   - a reused live pole is existing plant, not construction progress
#   - after acceptance each line's accepted quantity is the as-built child BOQ's, with the difference to the baseline
#   - after handover (rows live) the numbers don't change; totals per group/unit add up from the lines
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.deployment import quantities
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import OVERRIDE, inspector, pass_final_inspection, pass_required_tests
from tests.integration.geodesy import CM, geodesic_m

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}


def close(value, expected: float) -> bool:
    return abs(float(value) - expected) <= CM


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


async def lines(db) -> dict[str, dict]:
    out = await quantities.reconcile(db, T, await load(db))
    S["last"] = out
    return {ln["line_key"]: ln for ln in out["lines"]}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0041' WHERE id = :p"), {"p": ref.PROJECT_A})
    S["design"] = await ref.new_design(db, eng, "REF progress quantities")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    S["xy"] = (x, y)

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    S["fdt"] = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
             **{"from": {"asset_id": S["fdt"]}, "to": {"asset_id": S["fat"]}})
    await op(op="REUSE_ASSET", asset_id=str(out.pole))
    S["cable"] = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    S["designed_coords"] = (await db.execute(text("SELECT ST_AsGeoJSON(geom)::json FROM net_cables WHERE id = :c"),
                                             {"c": S["cable"]})).scalar_one()["coordinates"]   # as drawn, end to end
    b2b = (await cat.create_product(db, T, admin, {"product_code": "PQ-B2B", "product_name": "B2B cable 12f", "unit": "m",
                                                   "standard_cost": "100"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "cable", "feature_type": "BOX_TO_BOX", "product_id": b2b})
    permit = (await cat.create_product(db, T, admin, {"product_code": "PQ-PERMIT", "product_name": "Road permit",
                                                      "unit": "each", "standard_cost": "5000"}))["id"]
    await service.add_boq_adjustment(db, T, eng, await load(db), {"kind": "add", "product_id": permit, "quantity": 2,
                                                                  "reason": "Two road-crossing permits"})
    S["b2b_product"], S["permit"] = str(b2b), str(permit)
    return out


async def test_before_release_there_is_nothing_to_reconcile(db, fx):
    out = await quantities.reconcile(db, T, await load(db))
    assert out["baseline"] is None and out["lines"] == []


async def test_after_release_every_line_starts_unbuilt(db, fx):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    await deployment.deploy(db, T, admin, await load(db), None)
    L = await lines(db)
    assert S["last"]["baseline"]["boq_number"] and S["last"]["as_built"] is None
    designed = geodesic_m(S["designed_coords"])
    cable = next(v for k, v in L.items() if k.startswith("cable|BOX_TO_BOX|"))
    assert close(cable["baseline"], designed) and cable["unattributed"] is None
    assert (L["asset|FDT"]["baseline"], L["asset|FAT"]["baseline"]) == ("1.000", "1.000")
    for ln in L.values():
        if not ln["existing"]:
            assert (ln["reported"], ln["verified"], ln["accepted"]) == ("0.000", "0.000", None), ln
    # the reused pole is existing plant, not progress
    pole = L["ref|REUSE|POLE"]
    assert pole["existing"] and pole["reported"] is None and pole["verified"] is None
    # the priced cable line restates the same metres; the manual permit line isn't attributable to any feature
    priced = next(v for v in L.values() if v["kind"] == "priced" and v["code"] == "PQ-B2B")
    permit = next(v for v in L.values() if v["kind"] == "priced" and v["code"] == "PQ-PERMIT")
    assert close(priced["baseline"], designed) and priced["rule"] == "mapping:engineering_m"
    assert (permit["baseline"], permit["unattributed"], permit["sources"]) == ("2.000", "2.000", 0)
    S["designed_m"] = designed


async def test_installing_reports_and_verifying_verifies(db, fx):
    admin = fx.people["admin"]
    await deployment.advance(db, T, admin, await load(db), [{"kind": "asset", "id": str(S["fdt"])}], "install", None)
    L = await lines(db)
    assert (L["asset|FDT"]["reported"], L["asset|FDT"]["verified"]) == ("1.000", "0.000")
    assert L["asset|FAT"]["reported"] == "0.000"
    items = [{"kind": "asset", "id": str(S["fat"])}, {"kind": "cable", "id": str(S["cable"])}]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    # the field reports the cable ran ~3 m further: within tolerance, accepted directly, recorded as installed length
    x, y = S["xy"]
    field = [[x, y], [x + 0.00008, y + 0.0004], [x, y + 0.0008]]
    s = await sub.submit(db, T, admin, await load(db), "CABLE_ROUTE", S["cable"], {"geometry": {"type": "LineString", "coordinates": field}})
    assert not s["needs_variation"], s["measure"]
    await sub.accept(db, T, admin, await load(db), s["id"])
    installed = geodesic_m(field)
    assert installed > S["designed_m"] + 1
    L = await lines(db)
    cable = next(v for k, v in L.items() if k.startswith("cable|BOX_TO_BOX|"))
    priced = next(v for v in L.values() if v["kind"] == "priced" and v["code"] == "PQ-B2B")
    assert close(cable["reported"], installed) and cable["verified"] == "0.000"
    assert close(priced["reported"], installed)                               # the product line follows the field
    assert close(cable["baseline"], S["designed_m"])                         # the baseline never moves
    all_items = [{"kind": "asset", "id": str(S["fdt"])}] + items
    await pass_required_tests(db, T, admin, await load(db), all_items)
    out = await deployment.advance(db, T, admin, await load(db), all_items, "verify", None, OVERRIDE)
    assert not out["refused"], out["refused"]
    L = await lines(db)
    for key in ("asset|FDT", "asset|FAT"):
        assert L[key]["verified"] == L[key]["reported"] == "1.000"
    cable = next(v for k, v in L.items() if k.startswith("cable|BOX_TO_BOX|"))
    assert cable["verified"] == cable["reported"] and close(cable["verified"], installed)
    S["installed_m"] = installed


async def test_accepted_quantities_are_the_as_built_boq_with_differences(db, fx):
    await pass_final_inspection(db, T, await inspector(db, T, fx.people["admin"]), await load(db))
    await deployment.accept_asbuilt(db, T, fx.people["admin"], await load(db))
    L = await lines(db)
    built = S["last"]["as_built"]
    assert built is not None and built["status"] == "submitted"
    cable = next(v for k, v in L.items() if k.startswith("cable|BOX_TO_BOX|"))
    assert close(cable["accepted"], S["installed_m"])
    assert abs(float(cable["difference"]) - (S["installed_m"] - S["designed_m"])) <= 0.1
    assert cable["accepted"] == cable["verified"]                             # reported/verified reconcile with as-built
    assert (L["asset|FDT"]["accepted"], L["asset|FDT"]["difference"]) == ("1.000", "0.000")
    # independent of the code under test: the as-built BOQ row itself
    row = (await db.execute(text("""
        SELECT quantity FROM boq_items WHERE boq_id = CAST(:b AS uuid) AND line_key = :k
    """), {"b": built["id"], "k": cable["line_key"]})).scalar_one()
    assert Decimal(cable["accepted"]) == Decimal(row)


async def test_after_handover_the_numbers_hold_and_totals_add_up(db, fx):
    before = {k: (v["reported"], v["verified"], v["accepted"]) for k, v in (await lines(db)).items()}
    await deployment.promote(db, T, fx.people["admin"], await load(db))
    L = await lines(db)
    assert {k: (v["reported"], v["verified"], v["accepted"]) for k, v in L.items()} == before
    for t in S["last"]["totals"]:
        rows = [v for v in L.values() if v["kind"] == "engineering" and not v["existing"]
                and (v["group"] or "") == t["group"] and v["unit"] == t["unit"]]
        for k in ("baseline", "reported", "verified", "accepted"):
            assert Decimal(t[k]) == sum((Decimal(r[k]) for r in rows if r[k] is not None), Decimal(0)), (t, k)
