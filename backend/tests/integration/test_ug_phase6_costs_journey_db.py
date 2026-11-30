# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase6_costs_journey_db.py
# Underground plan Phase 6 slice 1 (construction costing, migration 0146), layer L2: the real HTTP chain on
# PostGIS. Rates are set the way a tenant sets them: products with a standard_cost through the product API,
# chamber / duct types and cost items through the FTTx catalogue API, then a run through the worker.
#
#   CRUD      cost items: create, list (with the product's rate as a string and the tenant currency), duplicate
#             → 409, a rate in the body → 422, product null → 400, another tenant's product → 400, DELETE
#             deactivates; a view-only user reads but can't write (403); tenant B neither sees nor touches A's
#   P6-E01    a fully priced run: every ug_costs line is quantity x rate half-up to the cent, exactly; TOTAL is
#             their sum; PER_HOMEPASS = TOTAL / served; quantities agree with the duct and chamber layers
#   P6-E05    an unpriced run reports COSTS_NOT_CONFIGURED with quantities only; a missing item gives
#             COST_RATE_MISSING and an incomplete total over the priced lines
#   P6-E06    changing a product rate after a run leaves that run's stored costs alone; the next run uses it
#   P6-E07    ug_cost_alert_per_homepass: bad values → 400; a low alert raises HIGH_COST_PER_HOMEPASS
# ============================================================
import uuid
from decimal import ROUND_HALF_UP, Decimal

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    PREFIX,
    UG,
    _body,
    _clean_error,
    _execute,
    _login,
    _ready_ug_run,
    _rows,
    _run,
    _tenant_a,
    _tenant_b,
    _user,
    a,
    queued,
    underground_on,
)

pytestmark = pytest.mark.asyncio
CAT = f"{PREFIX}/catalogue"
PRODUCTS = "/api/v1/catalogue/products"
CENT = Decimal("0.01")
ITEMS = {"TRENCH_DUCT": "45.50", "TRENCH_BLOWN": "40.00", "TRENCH_DIRECT_BURIED": "30.00", "CROSSING_HDD": "310.25",
         "CROSSING_OPEN_CUT": "150.00", "CHAMBER_INSTALL": "1200.00", "REUSE_CHAMBER": "80.00", "REUSE_DUCT": "3.10"}
DUCT_WAYS = {2: "6.35", 4: "9.80", 6: "13.15", 12: "21.40"}
CHAMBER_RATE = "2750.00"


async def _product(client, a, tag, rate, unit="m"):
    r = await client.post(PRODUCTS, headers=a, json={"product_code": f"UG6-{tag}-{uuid.uuid4().hex[:6].upper()}",
                                                     "product_name": f"UG6 {tag}", "unit": unit,
                                                     "category": "material", "standard_cost": rate})
    assert r.status_code == 201, r.text[:300]
    return _body(r)["id"]


async def _purge(db, tenant):
    """Cost items are unique per (tenant, item) even when inactive, so the journey removes them; its own priced
    types ("0P..." codes) are deactivated. Straight SQL, after a rollback: the HTTP app shares this session
    (tests/conftest.py), and a request that left it failed must not stop the clean-up."""
    await db.rollback()
    await db.execute(text("DELETE FROM ug_cost_items WHERE tenant_id = :t"), {"t": tenant})
    for table in ("ug_chamber_types", "ug_duct_types"):
        await db.execute(text(f"UPDATE {table} SET is_active = false WHERE tenant_id = :t AND code LIKE '0P%'"),
                         {"t": tenant})
    await db.commit()


@pytest.fixture
async def priced(client, a, db_session):
    """Tenant A fully priced: one chamber type, four duct types, the eight cost items. Removed afterwards."""
    tenant = await _tenant_a(db_session)
    await _purge(db_session, tenant)
    made = {"chambers": [], "ducts": [], "items": {}, "products": {}}
    tag = uuid.uuid4().hex[:6].upper()
    try:
        pid = await _product(client, a, "CH", CHAMBER_RATE, "ea")
        chamber = _body(await client.post(f"{CAT}/chambers", headers=a, json={
            "code": f"0P{tag}", "name": "Priced HH", "kind": "handhole", "size_class": "MEDIUM",
            "internal_length_mm": 900, "internal_width_mm": 900, "internal_depth_mm": 900, "device_slots": 4,
            "duct_entries": 6, "product_id": pid}))
        made["chambers"].append(chamber["id"])
        for ways, rate in DUCT_WAYS.items():
            pid = await _product(client, a, f"D{ways}", rate)
            duct = _body(await client.post(f"{CAT}/ducts", headers=a, json={
                "code": f"0P{tag}-{ways}W", "name": f"Priced {ways}W", "material": "HDPE",
                "internal_diameter_mm": 41, "external_diameter_mm": 50, "ways": ways, "product_id": pid}))
            made["ducts"].append(duct["id"])
        for code, rate in ITEMS.items():
            pid = await _product(client, a, code, rate, "ea" if code.endswith(("INSTALL", "CHAMBER")) else "m")
            r = await client.post(f"{CAT}/cost-items", headers=a, json={"item_code": code, "product_id": pid})
            assert r.status_code == 201, r.text[:300]
            made["items"][code] = _body(r)["id"]
            made["products"][code] = pid
        made["tag"] = tag
        yield made
    finally:
        await _purge(db_session, tenant)


def _costs(results):
    return {p["Item"]: p for p in _rows(results, "ug_costs")}


def _codes(results):
    return [i["Code"] for i in _rows(results, "ug_survey_issues")]


# ── CRUD over HTTP ────────────────────────────────────────────────────────

async def test_cost_item_crud_over_http(client, a, db_session, underground_on):
    tenant = await _tenant_a(db_session)
    await _purge(db_session, tenant)
    tag = uuid.uuid4().hex[:6]
    viewer = await _login(client, await _user(db_session, tenant, 1, f"p6v-{tag}", grants=("fttx_designer.view",)))
    b = await _login(client, await _user(db_session, await _tenant_b(db_session, f"p6-{tag}"), 5, f"p6b-{tag}"))
    try:
        pid = await _product(client, a, "CRUD", "12.34")
        r = await client.post(f"{CAT}/cost-items", headers=a, json={"item_code": "REUSE_DUCT", "product_id": pid})
        assert r.status_code == 201, r.text[:300]
        item = _body(r)
        listing = _body(await client.get(CAT, headers=a))
        row = next(c for c in listing["cost_items"] if c["id"] == item["id"])
        assert row["standard_cost"] == "12.34" and row["is_active"] is True
        assert isinstance(listing["currency"], str) and len(listing["currency"]) == 3

        dup = await client.post(f"{CAT}/cost-items", headers=a, json={"item_code": "REUSE_DUCT", "product_id": pid})
        assert dup.status_code == 409
        for extra in ({"rate": "1.00"}, {"standard_cost": "1.00"}, {"tenant_id": str(tenant)}):
            r = await client.post(f"{CAT}/cost-items", headers=a,
                                  json={"item_code": "TRENCH_DUCT", "product_id": pid, **extra})
            assert r.status_code == 422, (extra, r.status_code)
        r = await client.post(f"{CAT}/cost-items", headers=a, json={"item_code": "TRENCH_GOLD", "product_id": pid})
        assert r.status_code == 422
        r = await client.patch(f"{CAT}/cost-items/{item['id']}", headers=a, json={"product_id": None})
        assert r.status_code == 400
        _clean_error(r)

        # another tenant's product gives the same answer as one that doesn't exist
        b_pid = await _product(client, b, "B", "1.00")
        r_b = await client.post(f"{CAT}/cost-items", headers=a, json={"item_code": "TRENCH_DUCT", "product_id": b_pid})
        r_none = await client.post(f"{CAT}/cost-items", headers=a,
                                   json={"item_code": "TRENCH_DUCT", "product_id": str(uuid.uuid4())})
        assert r_b.status_code == r_none.status_code == 400 and r_b.json() == r_none.json()

        # view-only: reads, never writes
        assert (await client.get(CAT, headers=viewer)).status_code == 200
        assert (await client.post(f"{CAT}/cost-items", headers=viewer,
                                  json={"item_code": "TRENCH_DUCT", "product_id": pid})).status_code == 403
        assert (await client.patch(f"{CAT}/cost-items/{item['id']}", headers=viewer,
                                   json={"is_active": False})).status_code == 403
        assert (await client.delete(f"{CAT}/cost-items/{item['id']}", headers=viewer)).status_code == 403

        # tenant B: doesn't see A's, can't change it, can't use A's product
        assert item["id"] not in str(_body(await client.get(CAT, headers=b))["cost_items"])
        assert (await client.patch(f"{CAT}/cost-items/{item['id']}", headers=b,
                                   json={"is_active": False})).status_code == 404
        assert (await client.delete(f"{CAT}/cost-items/{item['id']}", headers=b)).status_code == 404
        assert (await client.post(f"{CAT}/cost-items", headers=b,
                                  json={"item_code": "REUSE_DUCT", "product_id": pid})).status_code == 400

        # DELETE deactivates; the row stays, audited
        assert (await client.delete(f"{CAT}/cost-items/{item['id']}", headers=a)).status_code == 200
        await db_session.rollback()
        active = (await db_session.execute(text("SELECT is_active FROM ug_cost_items WHERE id = :i"),
                                           {"i": item["id"]})).scalar_one()
        assert active is False
        actions = (await db_session.execute(text(
            "SELECT action FROM infrastructure_audit_log WHERE asset_type = 'ug_cost_item' AND asset_id = :i "
            "ORDER BY timestamp"), {"i": item["id"]})).scalars().all()
        assert actions == ["create", "update"]
    finally:
        await _purge(db_session, tenant)


# ── costed runs ───────────────────────────────────────────────────────────

async def test_an_unpriced_run_gives_quantities_only(client, a, db_session, underground_on, queued):
    await _purge(db_session, await _tenant_a(db_session))
    results = await _execute(client, a, await _ready_ug_run(client, a), queued)
    assert "COSTS_NOT_CONFIGURED" in _codes(results)
    costs = _costs(results)
    lines = [p for k, p in costs.items() if k not in ("TOTAL", "PER_HOMEPASS")]
    assert lines and all(p["Rate"] is None and p["Total"] is None and Decimal(p["Quantity"]) > 0 for p in lines)
    assert Decimal(costs["TOTAL"]["Total"]) == 0 and "incomplete" in costs["TOTAL"]["Description"]


async def test_a_priced_run_is_exact_and_agrees_with_the_layers(client, a, underground_on, queued, priced):
    results = await _execute(client, a, await _ready_ug_run(client, a), queued)
    codes = _codes(results)
    assert not {"COSTS_NOT_CONFIGURED", "COST_RATE_MISSING"} & set(codes), codes
    costs = _costs(results)
    currency = _body(await client.get(CAT, headers=a))["currency"]
    total = Decimal(0)
    for item, p in costs.items():
        assert p["Currency"] == currency
        if item in ("TOTAL", "PER_HOMEPASS"):
            continue
        assert p["Rate"] is not None, item
        expected = (Decimal(p["Quantity"]) * Decimal(p["Rate"])).quantize(CENT, ROUND_HALF_UP)
        assert Decimal(p["Total"]) == expected and p["Total"] == str(expected), (item, p)
        total += expected
    assert costs["TOTAL"]["Total"] == str(total.quantize(CENT)) and "incomplete" not in costs["TOTAL"]["Description"]
    served = int(costs["PER_HOMEPASS"]["Quantity"])
    assert served > 0
    assert Decimal(costs["PER_HOMEPASS"]["Total"]) == (total / served).quantize(CENT, ROUND_HALF_UP)

    # rates are the products' own
    assert costs["TRENCH_DUCT"]["Rate"] == ITEMS["TRENCH_DUCT"] and costs["CHAMBER_INSTALL"]["Rate"] == ITEMS["CHAMBER_INSTALL"]
    assert costs[f"CHAMBER:0P{priced['tag']}"]["Rate"] == CHAMBER_RATE

    # quantities agree with the layers
    ducts = [p for p in _rows(results, "ug_duct_routes") if p["Status"] == "proposed"]
    trench = sum(Decimal(str(p["Length"])) for p in ducts if not p["Crossing"])
    crossing = sum(Decimal(str(p["Length"])) for p in ducts if p["Crossing"])
    assert abs(Decimal(costs["TRENCH_DUCT"]["Quantity"]) - trench) <= Decimal("0.05")
    assert abs(Decimal(costs["CROSSING_HDD"]["Quantity"]) - crossing) <= Decimal("0.05")
    duct_m = sum(Decimal(p["Quantity"]) for k, p in costs.items() if k.startswith("DUCT:"))
    assert abs(duct_m - trench - crossing) <= Decimal("0.05")
    assert all(k.startswith(f"DUCT:0P{priced['tag']}-") for k in costs if k.startswith("DUCT:"))
    proposed_chambers = [p for p in _rows(results, "ug_handholes") if p["Status"] != "existing"]
    assert Decimal(costs["CHAMBER_INSTALL"]["Quantity"]) == len(proposed_chambers)


async def test_a_missing_rate_is_reported_and_the_total_is_incomplete(client, a, underground_on, queued, priced):
    assert (await client.delete(f"{CAT}/cost-items/{priced['items']['CROSSING_HDD']}", headers=a)).status_code == 200
    results = await _execute(client, a, await _ready_ug_run(client, a), queued)
    missing = [i for i in _rows(results, "ug_survey_issues") if i["Code"] == "COST_RATE_MISSING"]
    assert missing and "CROSSING_HDD" in missing[0]["Message"]
    costs = _costs(results)
    assert costs["CROSSING_HDD"]["Rate"] is None and costs["CROSSING_HDD"]["Total"] is None
    priced_sum = sum(Decimal(p["Total"]) for k, p in costs.items() if k not in ("TOTAL", "PER_HOMEPASS") and p["Total"])
    assert Decimal(costs["TOTAL"]["Total"]) == priced_sum and "incomplete" in costs["TOTAL"]["Description"]


async def test_a_rate_change_leaves_a_finished_run_alone(client, a, underground_on, queued, priced):
    rid = await _ready_ug_run(client, a)
    first = await _execute(client, a, rid, queued)
    assert _costs(first)["TRENCH_DUCT"]["Rate"] == "45.50"
    r = await client.patch(f"{PRODUCTS}/{priced['products']['TRENCH_DUCT']}", headers=a, json={"standard_cost": "50.00"})
    assert r.status_code == 200, r.text[:300]
    stored = _body(await client.get(f"{PREFIX}/runs/{rid}/results", headers=a))
    assert _costs(stored) == _costs(first)                          # the run keeps the rates it was costed with
    second = await _execute(client, a, await _ready_ug_run(client, a), queued)
    assert _costs(second)["TRENCH_DUCT"]["Rate"] == "50.00"
    assert Decimal(_costs(second)["TOTAL"]["Total"]) > Decimal(_costs(first)["TOTAL"]["Total"])


# ── P6-E07: the per-homepass alert ────────────────────────────────────────

@pytest.mark.parametrize("bad", [-1, "100", 1e8, True, None, float("nan")])
async def test_a_bad_cost_alert_is_refused(bad, client, a, underground_on):
    r = await client.post(f"{PREFIX}/runs", headers=a,
                          json={"name": "bad alert", "config": {**UG, "ug_cost_alert_per_homepass": bad}})
    assert r.status_code == 400 and "ug_cost_alert_per_homepass" in r.text, (bad, r.status_code, r.text[:200])
    _clean_error(r)


async def test_a_low_alert_flags_the_cost_per_homepass(client, a, underground_on, queued, priced):
    rid = await _run(client, a, {**UG, "ug_cost_alert_per_homepass": 1})
    from tests.integration.test_ug_journey_db import HOMEPASS, _layer
    from tests.unit.test_engine_dense_grid_regression import ROADS
    await _layer(client, a, rid, "road", ROADS)
    await _layer(client, a, rid, "homepass", HOMEPASS)
    results = await _execute(client, a, rid, queued)
    high = [i for i in _rows(results, "ug_survey_issues") if i["Code"] == "HIGH_COST_PER_HOMEPASS"]
    assert high and _costs(results)["PER_HOMEPASS"]["Total"] in high[0]["Message"]
    quiet = await _execute(client, a, await _ready_ug_run(client, a), queued)            # alert off by default
    assert "HIGH_COST_PER_HOMEPASS" not in _codes(quiet)
