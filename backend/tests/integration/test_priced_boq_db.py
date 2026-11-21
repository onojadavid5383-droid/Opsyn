# ============================================================
# OPSYN — tests/integration/test_priced_boq_db.py
# Chunk 2.4 against real PostGIS (migration 0118): the priced BOQ.
#   - design devices and cables are priced through the catalogue mappings;
#     a cable in engineering metres (route + allowances)
#   - a template loaded into the design brings its items x the linked
#     feature's count; an excluded item (with a reason) stays out; manual
#     items need a reason; all of it survives regeneration and versions
#   - submitting the BOQ copies rates, dates, totals, the amount (no tax),
#     the currency and the warnings into the baseline; once approved, a later
#     catalogue rate change can't alter it
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import os
from decimal import ROUND_HALF_UP, Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.catalogue import service as cat
from app.modules.design import boq_baseline, boq_pricing, operations, service, versions
from scripts import seed_fttx_reference as ref

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}
CENT = Decimal("0.01")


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


async def op(db, fx, **body):
    return (await operations.apply_operation(db, T, fx.people["engineer"], await load(db), body))["operation"]


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    S["design"] = await ref.new_design(db, eng, "REF priced BOQ")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002
    fdt = (await op(db, out, op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat1 = (await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    fat2 = (await op(db, out, op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0015))["asset_id"]
    S["fat2"] = fat2
    S["b2b"] = [(await op(db, out, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,
                          **{"from": {"asset_id": a}, "to": {"asset_id": b}}))["cable_id"] for a, b in ((fdt, fat1), (fat1, fat2))]
    await service.set_boq_allowances(db, T, eng, await load(db), {"slack_per_end_m": {"FAT": 10}})
    # The catalogue
    mk = lambda code, rate, unit="each": cat.create_product(db, T, admin, {  # noqa: E731
        "product_code": code, "product_name": code.title(), "unit": unit, "standard_cost": rate})
    for code, rate, unit in (("PB-FDT", "150000", "each"), ("PB-FAT", "29547", "each"), ("PB-B2B12", "350.25", "m"),
                             ("PB-BRACKET", "1250", "each"), ("PB-CLAMP", "75.50", "each"), ("PB-TAPE", "12", "m"),
                             ("PB-PERMIT", "50000", "each")):
        S[code] = (await mk(code, rate, unit))["id"]
    for kind, ftype, pid, fibres in (("asset", "FDT", "PB-FDT", None), ("asset", "FAT", "PB-FAT", None),
                                     ("cable", "BOX_TO_BOX", "PB-B2B12", 12)):
        await cat.create_mapping(db, T, admin, {"feature_kind": kind, "feature_type": ftype, "product_id": S[pid],
                                                "fiber_count": fibres})
    S["tpl"] = (await cat.create_template(db, T, admin, {
        "name": "PB FAT kit", "feature_kind": "asset", "feature_type": "FAT",
        "items": [{"product_id": S["PB-BRACKET"], "quantity": 1}, {"product_id": S["PB-CLAMP"], "quantity": 4},
                  {"product_id": S["PB-TAPE"], "quantity": "1.5"}]}))["id"]
    return out


async def priced(db) -> dict:
    return await boq_pricing.priced_working_set(db, T, S["design"])


def line(p, code):
    return next(ln for ln in p["lines"] if ln["code"] == code)


async def route(db, cid) -> Decimal:
    return (await db.execute(text("SELECT route_length_m FROM net_cables WHERE id = :c"), {"c": cid})).scalar_one()


async def test_design_features_are_priced_and_cables_in_engineering_metres(db, fx):
    p = await priced(db)
    assert p["currency"] == "NGN" and p["warnings"] == []
    assert (line(p, "PB-FDT")["quantity"], line(p, "PB-FDT")["total"]) == ("1", "150000.00")
    assert (line(p, "PB-FAT")["quantity"], line(p, "PB-FAT")["total"]) == ("2", "59094.00")
    # engineering metres: both routes + FAT slack on 3 FAT ends (b2b-1 one, b2b-2 two) x 10 m
    eng = await route(db, S["b2b"][0]) + await route(db, S["b2b"][1]) + 30
    b2b = line(p, "PB-B2B12")
    assert Decimal(b2b["quantity"]) == eng and b2b["rule"] == "mapping:engineering_m"
    assert Decimal(b2b["total"]) == (eng * Decimal("350.25")).quantize(CENT, ROUND_HALF_UP)


async def test_a_loaded_template_brings_its_items_per_fat_and_a_removed_one_stays_out(db, fx):
    eng = fx.people["engineer"]
    out = await service.load_boq_template(db, T, eng, await load(db), S["tpl"])
    assert [t["name"] for t in out["templates"]] == ["PB FAT kit"]
    p = await priced(db)
    assert (line(p, "PB-BRACKET")["quantity"], line(p, "PB-CLAMP")["quantity"], line(p, "PB-TAPE")["quantity"]) == (
        "2", "8", "3")                                                                       # 2 FATs in the design
    await service.add_boq_adjustment(db, T, eng, await load(db), {"kind": "exclude", "template_id": S["tpl"],
                                                                  "product_id": S["PB-TAPE"], "reason": "FAT comes taped"})
    await service.add_boq_adjustment(db, T, eng, await load(db), {"kind": "add", "product_id": S["PB-PERMIT"], "quantity": 1,
                                                                  "reason": "LGA road-crossing permit"})
    p = await priced(db)
    assert "PB-TAPE" not in [ln["code"] for ln in p["lines"]]
    permit = line(p, "PB-PERMIT")
    assert (permit["origin"], permit["note"], permit["total"]) == ("manual", "LGA road-crossing permit", "50000.00")
    # the design grows: the template follows (3 FATs -> 3 brackets); the removal and the manual line stay
    fat3 = (await op(db, fx, op="ADD_ASSET", asset_type="FAT", lng=ref.X0 - 0.003, lat=ref.Y0 - 0.0003))["asset_id"]
    await op(db, fx, op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12,   # fed: stays valid
             **{"from": {"asset_id": S["fat2"]}, "to": {"asset_id": fat3}})
    p = await priced(db)
    assert line(p, "PB-BRACKET")["quantity"] == "3" and "PB-TAPE" not in [ln["code"] for ln in p["lines"]]
    assert line(p, "PB-PERMIT")["quantity"] == "1"
    assert [w["code"] for w in p["warnings"]] == []


@pytest.mark.parametrize("body, code, says", [
    ({"kind": "add", "product_id": "PB-CLAMP", "quantity": 2}, 422, "Say why"),
    ({"kind": "add", "product_id": "PB-CLAMP", "quantity": 0, "reason": "x"}, 422, "more than 0"),
    ({"kind": "add", "product_id": "PB-CLAMP", "quantity": "1.0005", "reason": "x"}, 422, "3 decimal places"),
    ({"kind": "exclude", "product_id": "PB-PERMIT", "template": True, "reason": "x"}, 409, "isn't in that template"),
    ({"kind": "exclude", "product_id": "PB-TAPE", "template": True, "reason": "again"}, 409, "already removed"),
    ({"kind": "swap", "product_id": "PB-CLAMP", "reason": "x"}, 422, "kind must be"),
])
async def test_bad_changes_are_refused(db, fx, body, code, says):
    body = dict(body)
    body["product_id"] = S[body["product_id"]]
    if body.pop("template", False):
        body["template_id"] = S["tpl"]
    with pytest.raises(HTTPException) as exc:
        await service.add_boq_adjustment(db, T, fx.people["engineer"], await load(db), body)
    assert exc.value.status_code == code and says in exc.value.detail, exc.value.detail


async def test_the_choices_travel_with_versions(db, fx):
    eng = fx.people["engineer"]
    saved = await versions.save(db, T, eng, await load(db), "priced choices")
    choices = await service.boq_choices(db, T, await load(db))
    tpl_unload = await service.unload_boq_template(db, T, eng, await load(db), S["tpl"])
    assert tpl_unload["templates"] == [] and all(a["kind"] == "add" for a in tpl_unload["adjustments"])  # its removal went too
    await versions.restore(db, T, eng, await load(db), saved["saved"]["version_no"])
    back = await service.boq_choices(db, T, await load(db))
    assert [t["template_id"] for t in back["templates"]] == [t["template_id"] for t in choices["templates"]]
    assert sorted(a["id"] for a in back["adjustments"]) == sorted(a["id"] for a in choices["adjustments"])


async def test_submitting_copies_rates_totals_and_the_amount_and_approval_freezes_them(db, fx):
    eng, admin = fx.people["engineer"], fx.people["admin"]
    working = await priced(db)
    r = await approval.submit_design(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, admin, r["id"], "APPROVE", None)
    b = await approval.submit_boq(db, T, eng, await load(db), None)
    assert b["payload"]["amount"] == working["amount"] and b["payload"]["currency"] == "NGN"
    base = await boq_baseline.baseline(db, T, b["id"])
    pl = {ln["code"]: ln for ln in base["lines"] if ln["kind"] == "priced"}
    assert set(pl) == {ln["code"] for ln in working["lines"]}
    assert all(pl[c]["rate"] == next(w["rate"] for w in working["lines"] if w["code"] == c) for c in pl)
    assert sum(Decimal(ln["total"]) for ln in pl.values()) == Decimal(base["amount"]) == Decimal(working["amount"])
    assert pl["PB-PERMIT"]["note"] == "LGA road-crossing permit" and pl["PB-PERMIT"]["origin"] == "manual"
    assert pl["PB-BRACKET"]["template_id"] == S["tpl"] and pl["PB-FAT"]["rate_source"] == "catalogue"
    assert len([s for s in pl["PB-FAT"]["sources"]]) == 3                                   # the three FATs
    assert (base["currency"], base["warnings"]) == ("NGN", [])
    for _ in range(2):
        await approval.decide(db, T, admin, str(b["id"]), "APPROVE", None)
    S["boq"], S["amount"] = b["id"], base["amount"]
    # The catalogue rate of the FAT goes up: the approved BOQ keeps the rate it was approved with
    await cat.update_product(db, T, admin, S["PB-FAT"], {"standard_cost": "31000"})
    req = (await db.execute(text("SELECT * FROM approval_requests WHERE id = :r"), {"r": b["id"]})).one()
    with pytest.raises(HTTPException) as exc:
        await boq_baseline.write(db, T, req, (await load(db)).project_id)
    assert exc.value.status_code == 409 and "approved" in exc.value.detail
    again = await boq_baseline.baseline(db, T, b["id"])
    assert again["amount"] == S["amount"] and next(
        ln for ln in again["lines"] if ln["code"] == "PB-FAT")["rate"] == "29547.00"
    assert (await priced(db))["lines"] and line(await priced(db), "PB-FAT")["rate"] == "31000.00"   # working set: today's


async def test_choices_are_locked_once_the_design_is_approved(db, fx):
    with pytest.raises(HTTPException) as exc:
        await service.add_boq_adjustment(db, T, fx.people["engineer"], await load(db), {
            "kind": "add", "product_id": S["PB-CLAMP"], "quantity": 1, "reason": "late"})
    assert exc.value.status_code == 409


async def test_the_boq_manager_lists_it_with_its_amount_and_filters(db, fx):
    """Chunk 2.5: GET /boqs (boq_baseline.list_baselines)."""
    rows = await boq_baseline.list_baselines(db, T, q="REF priced BOQ")
    mine = [r for r in rows if r["request_id"] == str(S["boq"])]
    assert len(mine) == 1
    row = mine[0]
    assert (row["status"], row["amount"], row["currency"], row["warnings"]) == ("approved", S["amount"], "NGN", 0)
    assert row["design_name"] == "REF priced BOQ" and row["version_no"] is not None
    assert (row["boq_number"], row["role"]) == ("PRJ-0A000000-MBOQ-0001", "master")          # 2.6: the project's first BOQ
    assert [r for r in await boq_baseline.list_baselines(db, T, status_="rejected") if r["request_id"] == str(S["boq"])] == []
    assert await boq_baseline.list_baselines(db, ref.TENANT_B, q="REF priced BOQ") == []          # another tenant sees none
