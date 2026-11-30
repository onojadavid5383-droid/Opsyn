# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase7_optical_journey_db.py
# Underground plan Phase 7 slice 1 (optical verdict, optics in alternative selection), layer L2: the real HTTP
# chain on PostGIS, through the worker (which loads no optical specs yet, so every run is preliminary).
#
#   P7-E03   every underground run returns one ug_optical_validation row: preliminary, planning defaults, not
#            final-ready, its counts adding up; OPTICAL_VALIDATION_PRELIMINARY is reported
#   P7-S02   nothing the client sends makes it final: an unknown "confirmed" field is refused, and a config with
#            every optical setting given is still preliminary
#   P7-E02   a high engineering margin puts customers over budget: OPTICAL_BUDGET_EXCEEDED as a warning (the run
#            completes), and the alternatives all carry Optical_Failed and are infeasible, one still selected
#   P7-E05   on the defaults the alternatives carry Optical_Failed = 0 and their feasibility follows Violations
#   U55      optical settings of the wrong type (strings, NaN, inf, negative losses, unknown budget class, a
#            non-boolean switch, a bad attenuation map) are refused with 400, never crash the run
# ============================================================
import pytest

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    HOMEPASS,
    PREFIX,
    UG,
    _clean_error,
    _execute,
    _layer,
    _rows,
    _run,
    a,
    queued,
    underground_on,
)
from tests.unit.test_engine_dense_grid_regression import ROADS

pytestmark = pytest.mark.asyncio

ALL_OPTICAL = {"olt_launch_power_dbm": 4.0, "optical_budget_class": "C+", "optical_splice_loss_db": 0.05,
               "optical_connector_loss_db": 0.3, "optical_engineering_margin_db": 2.0,
               "optical_fiber_atten_db_per_km": {"1310": 0.35, "1490": 0.3, "1550": 0.25}, "optical_enabled": True}
BAD = {
    "margin string": ("optical_engineering_margin_db", "20"),
    "margin NaN": ("optical_engineering_margin_db", float("nan")),
    "margin inf": ("optical_engineering_margin_db", float("inf")),
    "margin negative": ("optical_engineering_margin_db", -50),
    "margin bool": ("optical_engineering_margin_db", True),
    "margin null": ("optical_engineering_margin_db", None),
    "launch string": ("olt_launch_power_dbm", "x"),
    "launch NaN": ("olt_launch_power_dbm", float("nan")),
    "splice negative": ("optical_splice_loss_db", -1.0),
    "connector string": ("optical_connector_loss_db", "a"),
    "class unknown": ("optical_budget_class", "Z"),
    "class number": ("optical_budget_class", 5),
    "enabled string": ("optical_enabled", "no"),
    "enabled int": ("optical_enabled", 0),
    "atten string": ("optical_fiber_atten_db_per_km", "bad"),
    "atten bad value": ("optical_fiber_atten_db_per_km", {"1310": "x"}),
    "atten negative": ("optical_fiber_atten_db_per_km", {"1310": -5}),
    "atten empty": ("optical_fiber_atten_db_per_km", {}),
    "atten missing 1490": ("optical_fiber_atten_db_per_km", {"1310": 0.35}),
    "splitters list": ("optical_splitter_library", ["1x8"]),
    "margin over range": ("optical_engineering_margin_db", 10.5),
    "launch over range": ("olt_launch_power_dbm", 16),
    "connector over range": ("optical_connector_loss_db", 2.5),
}


async def _grid(client, a, queued, **config):
    rid = await _run(client, a, {**UG, **config})
    await _layer(client, a, rid, "road", ROADS)
    await _layer(client, a, rid, "homepass", HOMEPASS)
    return await _execute(client, a, rid, queued)


def _verdict(results):
    rows = _rows(results, "ug_optical_validation")
    assert len(rows) == 1, rows
    return rows[0]


def _issues(results):
    return {(i["Code"], i["Severity"]) for i in _rows(results, "ug_survey_issues")}


async def test_every_run_is_preliminary_and_its_counts_add_up(client, a, underground_on, queued):
    results = await _grid(client, a, queued)
    v = _verdict(results)
    assert (v["Mode"], v["Specs_Source"], v["Final_Ready"]) == ("preliminary", "planning defaults", False)
    assert "preliminary" in v["Reason"]
    assert v["Customers"] == v["Passed"] + v["Marginal"] + v["Failed"] + v["Invalid"] > 0
    assert ("OPTICAL_VALIDATION_PRELIMINARY", "warning") in _issues(results)
    assert not [c for c, s in _issues(results) if c.startswith("OPTICAL") and s == "critical"]


async def test_the_client_cant_make_the_optics_final(client, a, underground_on, queued):
    for key in ("optical_confirmed", "optical_specs", "final_ready"):
        r = await client.post(f"{PREFIX}/runs", headers=a, json={"name": "p7s02", "config": {**UG, key: True}})
        assert r.status_code == 400, (key, r.status_code)
        _clean_error(r)
    results = await _grid(client, a, queued, **ALL_OPTICAL)
    v = _verdict(results)
    assert (v["Mode"], v["Final_Ready"]) == ("preliminary", False)


async def test_a_high_margin_is_a_preliminary_warning_and_rules_out_every_alternative(client, a, underground_on,
                                                                                      queued):
    results = await _grid(client, a, queued, optical_engineering_margin_db=10.0)       # the ceiling; the run still completes
    v = _verdict(results)
    assert v["Failed"] > 0 and v["Worst_Margin_dB"] < 0 and v["Final_Ready"] is False
    assert ("OPTICAL_BUDGET_EXCEEDED", "warning") in _issues(results)
    assert ("OPTICAL_BUDGET_EXCEEDED", "critical") not in _issues(results)
    alts = _rows(results, "ug_alternatives")
    assert len(alts) == 4 and sum(1 for p in alts if p["Selected"]) == 1
    for p in alts:
        assert p["Optical_Failed"] > 0 and not p["Feasible"] and "OPTICAL_BUDGET_EXCEEDED" in p["Violations"], p


async def test_on_the_defaults_the_alternatives_carry_their_optical_result(client, a, underground_on, queued):
    results = await _grid(client, a, queued)
    for p in _rows(results, "ug_alternatives"):
        assert p["Optical_Failed"] == 0, p
        assert p["Feasible"] == (not p["Violations"]) and "OPTICAL" not in (p["Violations"] or ""), p


@pytest.mark.parametrize("case", sorted(BAD))
async def test_a_bad_optical_setting_is_refused(case, client, a, underground_on):
    key, value = BAD[case]
    r = await client.post(f"{PREFIX}/runs", headers=a, json={"name": "u55", "config": {**UG, key: value}})
    assert r.status_code == 400 and key in r.text, (case, r.status_code, r.text[:200])
    _clean_error(r)
    rid = await _run(client, a)
    r = await client.put(f"{PREFIX}/runs/{rid}/config", headers=a, json={"config": {**UG, key: value}})
    assert r.status_code == 400, (case, r.status_code)
