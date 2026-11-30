# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase5_config_journey_db.py
# Underground plan Phase 5 slice 1, layer L2: the run-config bounds (P5-S02, SEC-INPUT-03) through the real
# endpoints, POST /fttx-designer/runs and PUT /fttx-designer/runs/{id}/config, on PostGIS.
#
#   - every out-of-range, non-finite, boolean, string or fractional value → 400 with a plain message;
#     create stores no run, update leaves the stored config as it was
#   - a huge JSON integer (beyond float range) is refused the same way, never a 500
#   - the boundary values themselves are accepted and kept exactly (integers stay integers)
# ============================================================
import uuid

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    PREFIX,
    UG,
    _body,
    _clean_error,
    _run,
    a,
    underground_on,
)

pytestmark = pytest.mark.asyncio
HUGE = int("1" + "0" * 400)                                      # valid JSON, overflows float()

BAD = {
    "ways as string": ("ug_duct_ways", "4"),
    "ways fractional": ("ug_duct_ways", 4.5),
    "ways zero": ("ug_duct_ways", 0),
    "ways over": ("ug_duct_ways", 49),
    "ways bool": ("ug_duct_ways", True),
    "ways huge": ("ug_duct_ways", HUGE),
    "spare fractional": ("ug_spare_capacity_pct", 25.5),
    "spare negative": ("ug_spare_capacity_pct", -1),
    "spare over": ("ug_spare_capacity_pct", 91),
    "spacing NaN": ("ug_spacing_m", float("nan")),
    "spacing inf": ("ug_spacing_m", float("inf")),
    "spacing -inf": ("ug_spacing_m", float("-inf")),
    "spacing string": ("ug_spacing_m", "50"),
    "spacing below": ("ug_spacing_m", 9.99),
    "spacing huge int": ("ug_spacing_m", HUGE),
    "section over": ("ug_max_section_m", 1000.01),
    "section bool": ("ug_max_section_m", False),
    "bend below": ("ug_significant_bend_deg", 9),
    "bend null": ("ug_significant_bend_deg", None),
    "cumulative over": ("ug_max_cumulative_bend_deg", 721),
    "cumulative list": ("ug_max_cumulative_bend_deg", [180]),
}
EDGES = {"ug_duct_ways": 48, "ug_spare_capacity_pct": 0, "ug_spacing_m": 10, "ug_max_section_m": 1000,
         "ug_significant_bend_deg": 90, "ug_max_cumulative_bend_deg": 90}


async def _stored_config(db, rid):
    return (await db.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()


@pytest.mark.parametrize("case", sorted(BAD))
async def test_create_refuses_a_bad_bound_and_stores_nothing(case, client, a, db_session, underground_on):
    key, value = BAD[case]
    name = f"bad bound {uuid.uuid4().hex[:8]}"
    r = await client.post(f"{PREFIX}/runs", json={"name": name, "config": {**UG, key: value}}, headers=a)
    assert r.status_code == 400, (case, r.status_code, r.text[:300])
    assert key in r.text
    _clean_error(r)
    n = (await db_session.execute(text("SELECT count(*) FROM fttx_design_runs WHERE name = :n"), {"n": name})).scalar_one()
    assert n == 0


@pytest.mark.parametrize("case", sorted(BAD))
async def test_update_refuses_a_bad_bound_and_keeps_the_config(case, client, a, db_session, underground_on):
    key, value = BAD[case]
    rid = await _run(client, a)
    before = await _stored_config(db_session, rid)
    r = await client.put(f"{PREFIX}/runs/{rid}/config", json={"config": {**UG, key: value}}, headers=a)
    assert r.status_code == 400, (case, r.status_code, r.text[:300])
    _clean_error(r)
    await db_session.rollback()                                      # read the committed row, not a cached one
    assert await _stored_config(db_session, rid) == before


async def test_boundary_values_are_accepted_and_kept_exactly(client, a, db_session, underground_on):
    rid = await _run(client, a, {**UG, **EDGES})
    stored = await _stored_config(db_session, rid)
    assert {k: stored[k] for k in EDGES} == EDGES
    assert isinstance(stored["ug_duct_ways"], int) and isinstance(stored["ug_spare_capacity_pct"], int)
    r = await client.put(f"{PREFIX}/runs/{rid}/config", json={"config": {**UG, "ug_duct_ways": 1}}, headers=a)
    assert r.status_code == 200, r.text[:300]
    assert _body(r)["config"]["ug_duct_ways"] == 1
