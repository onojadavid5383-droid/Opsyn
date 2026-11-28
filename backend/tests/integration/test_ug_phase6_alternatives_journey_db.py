# ruff: noqa: F811 — pytest fixtures imported from other journey suites are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase6_alternatives_journey_db.py
# Underground plan Phase 6 slice 2 (duct-network alternatives, optimisation profiles), layer L2: the real HTTP
# chain on PostGIS, through the worker.
#
#   config   ug_optimisation_profile over POST and PUT: the three profiles kept; anything else → 400
#   P6-E03   per profile, ug_alternatives has the four alternatives ranked 1-4, one selected (rank 1), feasible
#            before infeasible; the selected row's figures are the built network's (ducts, crossings, chambers,
#            reuse); minimum_cost picks the lowest feasible total, maximum_reuse the most reuse
#   P6-E02   unpriced: Cost_Basis "length proxy", Total = new trench m + 5 x crossing m + 10 m per new chamber;
#            priced: Cost_Basis "priced" in the tenant currency, and the selected Total is ug_costs' TOTAL
#   P6-E05   HIGH_COST_PER_HOMEPASS: with one alert between two designs' costs per homepass, the dearer is
#            flagged and the other isn't
# ============================================================
from decimal import Decimal

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    HOMEPASS,
    PREFIX,
    UG,
    _body,
    _clean_error,
    _execute,
    _layer,
    _rows,
    _run,
    _survey,
    a,
    queued,
    underground_on,
)
from tests.integration.test_ug_phase6_costs_journey_db import CAT, _purge, priced  # noqa: F401 — fixture
from tests.unit.test_engine_dense_grid_regression import ROADS
from tests.unit.test_ug_phase1_run import SURVEY
from tests.unit.test_ug_phase1_survey import kml
from tests.unit.test_ug_phase4_allocation import street_fixture

pytestmark = pytest.mark.asyncio
NAMES = {"shared_crossings", "fewer_crossings", "maximum_reuse", "shortest_new"}
PROFILES = ("minimum_cost", "maximum_reuse", "balanced")


async def _grid_run(client, a, queued, survey=True, road=ROADS, homes=HOMEPASS, **config):
    rid = await _run(client, a, {**UG, **config})
    await _layer(client, a, rid, "road", road)
    await _layer(client, a, rid, "homepass", homes)
    if survey:
        assert (await _survey(client, a, rid, kml(SURVEY))).status_code == 201
    return await _execute(client, a, rid, queued)


def _alts(results):
    return sorted(_rows(results, "ug_alternatives"), key=lambda p: p["Rank"])


def _selected(results):
    chosen = [p for p in _rows(results, "ug_alternatives") if p["Selected"]]
    assert len(chosen) == 1, chosen
    return chosen[0]


def _built(results):
    ducts = _rows(results, "ug_duct_routes")
    proposed = [p for p in ducts if p["Status"] == "proposed"]
    return {"New_Duct_m": sum(p["Length"] for p in proposed if not p["Crossing"]),
            "Crossings": sum(1 for p in proposed if p["Crossing"]),
            "Crossing_m": sum(p["Length"] for p in proposed if p["Crossing"]),
            "Reused_Duct_m": sum(p["Length"] for p in ducts if p["Status"] == "existing" and p["Cables"]),
            "New_Chambers": sum(1 for p in _rows(results, "ug_handholes") if p["Status"] != "existing")}


def _per_homepass(results):
    return Decimal(next(p for p in _rows(results, "ug_costs") if p["Item"] == "PER_HOMEPASS")["Total"])


# ── config ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("bad", ["cheapest", "Balanced", "", None, 1, ["balanced"]])
async def test_a_bad_profile_is_refused(bad, client, a, db_session, underground_on):
    r = await client.post(f"{PREFIX}/runs", headers=a, json={"name": "bad profile",
                                                             "config": {**UG, "ug_optimisation_profile": bad}})
    assert r.status_code == 400 and "ug_optimisation_profile" in r.text, (bad, r.status_code, r.text[:200])
    _clean_error(r)
    rid = await _run(client, a, {**UG, "ug_optimisation_profile": "minimum_cost"})
    r = await client.put(f"{PREFIX}/runs/{rid}/config", headers=a,
                         json={"config": {**UG, "ug_optimisation_profile": bad}})
    assert r.status_code == 400
    await db_session.rollback()
    stored = (await db_session.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()
    assert stored["ug_optimisation_profile"] == "minimum_cost"


# ── P6-E03 / P6-E02 unpriced ──────────────────────────────────────────────

@pytest.mark.parametrize("profile", PROFILES)
async def test_each_profile_ranks_the_alternatives_and_builds_the_selected_one(profile, client, a, db_session,
                                                                               underground_on, queued):
    await _purge(db_session, (await db_session.execute(text(
        "SELECT tenant_id FROM users WHERE email = 'admin@opsyn.ng'"))).scalar_one())
    results = await _grid_run(client, a, queued, ug_optimisation_profile=profile)
    alts = _alts(results)
    assert [p["Rank"] for p in alts] == [1, 2, 3, 4] and {p["Alternative"] for p in alts} == NAMES
    assert {p["Profile"] for p in alts} == {profile}
    assert [p["Selected"] for p in alts] == [True, False, False, False]
    feasible = [p["Feasible"] for p in alts]
    assert feasible == sorted(feasible, reverse=True)                 # feasible first, always
    for p in alts:
        assert bool(p["Violations"]) == (not p["Feasible"]), p
        assert "optimal" not in (p["Description"] or "").lower()

    chosen, built = _selected(results), _built(results)
    for field, value in built.items():
        assert chosen[field] == pytest.approx(value, abs=0.05), (field, chosen[field], value)

    # unpriced: the length proxy, exactly
    assert {p["Cost_Basis"] for p in alts} == {"length proxy"}
    proxy = (Decimal(str(chosen["New_Duct_m"])) + 5 * Decimal(str(chosen["Crossing_m"]))
             + 10 * chosen["New_Chambers"])
    assert abs(Decimal(chosen["Total"]) - proxy) <= Decimal("0.01")

    ok = [p for p in alts if p["Feasible"]]
    if profile == "minimum_cost" and ok:
        assert Decimal(chosen["Total"]) == min(Decimal(p["Total"]) for p in ok)
    if profile == "maximum_reuse" and ok:
        assert chosen["Reused_Duct_m"] == max(p["Reused_Duct_m"] for p in ok)


# ── P6-E02 priced ─────────────────────────────────────────────────────────

async def test_a_priced_run_selects_on_the_rate_card(client, a, underground_on, queued, priced):
    results = await _grid_run(client, a, queued, ug_optimisation_profile="minimum_cost")
    alts = _alts(results)
    currency = _body(await client.get(CAT, headers=a))["currency"]
    assert {p["Cost_Basis"] for p in alts} == {"priced"} and {p["Currency"] for p in alts} == {currency}
    total = next(p for p in _rows(results, "ug_costs") if p["Item"] == "TOTAL")["Total"]
    assert _selected(results)["Total"] == total
    ok = [p for p in alts if p["Feasible"]]
    assert Decimal(total) == min(Decimal(p["Total"]) for p in ok)


# ── P6-E05 ────────────────────────────────────────────────────────────────

async def test_the_cost_alert_flags_the_dearer_design_only(client, a, underground_on, queued, priced):
    """Two designs (the dense grid, a five-home street) priced on one rate card; an alert between their costs per
    homepass flags the dearer one and not the other. (The street is the cheaper here: the grid needs many more
    junction chambers and crossings per homepass.)"""
    road, homes = street_fixture(3, 2)
    street = {"road": road, "homes": {"type": "FeatureCollection", "features": homes}}
    grid = {"road": ROADS, "homes": HOMEPASS}
    per = {name: _per_homepass(await _grid_run(client, a, queued, survey=False, **inputs))
           for name, inputs in (("grid", grid), ("street", street))}
    assert per["grid"] != per["street"], per
    alert = float((per["grid"] + per["street"]) / 2)
    dearer = max(per, key=per.get)
    for name, inputs in (("grid", grid), ("street", street)):
        results = await _grid_run(client, a, queued, survey=False, ug_cost_alert_per_homepass=alert, **inputs)
        codes = {i["Code"] for i in _rows(results, "ug_survey_issues")}
        assert ("HIGH_COST_PER_HOMEPASS" in codes) == (name == dearer), (name, per, alert)
