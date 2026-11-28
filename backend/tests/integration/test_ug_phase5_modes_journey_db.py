# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase5_modes_journey_db.py
# Underground plan Phase 5 slice 2b (design modes, surveyed duct reuse, cables along ducts), layer L2:
# the real HTTP chain on PostGIS.
#
#   config     ug_design_mode over POST /runs and PUT /runs/{id}/config: the three modes and "" / null are kept;
#              anything else → 400, nothing stored or changed
#   P5-E01     existing mode, KMZ survey on one side: only surveyed chambers and ducts, NO_EXISTING_INFRASTRUCTURE
#              reported, the BOQ prices nothing new
#   P5-E02     expansion: cables reuse surveyed ducts within their free ways; the survey's own counts stay as surveyed
#   P5-E03     greenfield: the survey is ignored (SURVEY_IGNORED_GREENFIELD) and the civil design is exactly the
#              no-survey design
#   redraw     every routed B2B / closure cable is drawn along its ducts and its cable_length is that line's length;
#              a B2B over the limit is a documented exception or DUCT_ROUTE_OVER_LIMIT; the BOQ totals follow
# ============================================================
import math
import uuid

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    PREFIX,
    UG,
    _body,
    _clean_error,
    _execute,
    _ready_ug_run,
    _rows,
    _run,
    _survey,
    a,
    queued,
    underground_on,
)
from tests.unit.test_ug_phase1_run import SURVEY
from tests.unit.test_ug_phase1_survey import kml, kmz

pytestmark = pytest.mark.asyncio
M_PER_DEG = 111_320.0
NEW_ITEMS = ("HDPE Duct (50mm)", "Proposed Handholes", "Proposed Manholes", "Pull Rope", "Warning Tape",
             "Duct Couplers", "End Caps")


def _boq(results):
    out = {}
    for row in results.get("boq_rows") or []:
        if row.get("level_type") != "UNDERGROUND" or ":" not in str(row.get("street_name")):
            continue
        item, rest = str(row["street_name"]).rsplit(":", 1)
        qty = rest.split()[0]
        out[item.strip()] = float(qty) if "." in qty else int(qty)
    return out


def _project_boq(results):
    return next(r for r in results["boq_rows"] if r.get("level_type") == "PROJECT")


def _line_m(coords):
    total = 0.0
    for (x1, y1), (x2, y2) in zip((c[:2] for c in coords), (c[:2] for c in coords[1:])):
        total += math.hypot((x2 - x1) * M_PER_DEG * math.cos(math.radians((y1 + y2) / 2)), (y2 - y1) * M_PER_DEG)
    return total


async def _mode_run(client, a, queued, mode, survey=None, name="survey.kml"):
    rid = await _ready_ug_run(client, a)
    r = await client.put(f"{PREFIX}/runs/{rid}/config", json={"config": {**UG, "ug_design_mode": mode}}, headers=a)
    assert r.status_code == 200, r.text[:300]
    if survey is not None:
        assert (await _survey(client, a, rid, survey, name)).status_code == 201
    return await _execute(client, a, rid, queued)


def _codes(results):
    return {i["Code"] for i in _rows(results, "ug_survey_issues")}


# ── config ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["existing", "expansion", "greenfield", "", None])
async def test_design_mode_values_are_kept(mode, client, a, db_session, underground_on):
    rid = await _run(client, a, {**UG, "ug_design_mode": mode})
    stored = (await db_session.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()
    assert stored["ug_design_mode"] == mode


@pytest.mark.parametrize("bad", ["Existing", "brownfield", " existing", 1, True, ["existing"], {"m": 1}])
async def test_a_bad_design_mode_is_refused_on_create_and_update(bad, client, a, db_session, underground_on):
    name = f"bad mode {uuid.uuid4().hex[:8]}"
    r = await client.post(f"{PREFIX}/runs", json={"name": name, "config": {**UG, "ug_design_mode": bad}}, headers=a)
    assert r.status_code == 400 and "ug_design_mode" in r.text, (bad, r.status_code, r.text[:200])
    _clean_error(r)
    assert (await db_session.execute(text("SELECT count(*) FROM fttx_design_runs WHERE name = :n"),
                                     {"n": name})).scalar_one() == 0
    rid = await _run(client, a, {**UG, "ug_design_mode": "expansion"})
    r = await client.put(f"{PREFIX}/runs/{rid}/config", json={"config": {**UG, "ug_design_mode": bad}}, headers=a)
    assert r.status_code == 400, (bad, r.status_code, r.text[:200])
    await db_session.rollback()
    stored = (await db_session.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()
    assert stored["ug_design_mode"] == "expansion"


# ── the three modes over HTTP ─────────────────────────────────────────────

async def test_existing_mode_with_a_kmz_survey_builds_nothing_new(client, a, underground_on, queued):
    results = await _mode_run(client, a, queued, "existing", kmz({"doc.kml": kml(SURVEY)}), "survey.kmz")
    codes = _codes(results)
    assert "NO_EXISTING_INFRASTRUCTURE" in codes and "SURVEY_IGNORED_GREENFIELD" not in codes
    assert {p["Status"] for p in _rows(results, "ug_duct_routes")} == {"existing"}
    assert {p["HH_ID"] for p in _rows(results, "ug_handholes")} == {n for n, _d, _xy in SURVEY}
    assert {p["Status"] for p in _rows(results, "ug_handholes")} == {"existing"}
    boq = _boq(results)
    assert {k: boq.get(k) for k in NEW_ITEMS} == {k: 0 for k in NEW_ITEMS}, boq
    assert not [k for k in boq if k == "Proposed Road Crossings" or k.endswith("-way")], boq
    assert boq.get("Existing Chambers Reused") == len(SURVEY)
    # the hosting layer agrees: nothing is placed in a chamber this design proposed
    assert all(not h["Chamber"] or h["Chamber"] in {n for n, _d, _xy in SURVEY}
               for h in _rows(results, "ug_device_hosting"))


@pytest.mark.xfail(strict=True, reason="U52: existing-mode BOQ still prices 1 marker tape with 0 m of new duct")
async def test_existing_mode_boq_has_no_marker_tape(client, a, underground_on, queued):
    results = await _mode_run(client, a, queued, "existing", kml(SURVEY))
    assert _boq(results).get("Marker Tape") == 0


async def test_expansion_reuses_surveyed_ducts_within_their_free_ways(client, a, underground_on, queued):
    results = await _mode_run(client, a, queued, "expansion", kml(SURVEY))
    existing_mode = await _mode_run(client, a, queued, "existing", kml(SURVEY))
    surveyed = {p["Route_ID"]: p for p in _rows(results, "ug_duct_routes") if p["Status"] == "existing"}
    assert len(surveyed) == len(SURVEY) - 1
    network = {(c.get("name") or c.get("Name")) for key in ("b2b", "closure_cable") for c in _rows(results, key)}
    reused = 0
    as_surveyed = {p["Route_ID"]: p for p in _rows(existing_mode, "ug_duct_routes")}
    for rid, p in surveyed.items():
        cables = [c for c in (p["Cables"] or "").split(",") if c]
        assert p["Design_Cables"] == len(cables), p
        assert len(cables) <= p["Usable_New"], p                       # never past the free ways
        assert set(cables) <= network, p
        for field in ("Occupied", "Blocked", "Available", "Number_of_Ways"):
            assert p[field] == as_surveyed[rid][field], (rid, field)  # the survey's own counts stay as surveyed
        reused += len(cables)
    assert reused > 0, "no surveyed duct reused"
    assert {p["Status"] for p in _rows(results, "ug_handholes")} == {"existing", "proposed"}


async def test_greenfield_ignores_the_survey_and_designs_as_without_one(client, a, underground_on, queued):
    green = await _mode_run(client, a, queued, "greenfield", kml(SURVEY))
    plain = await _mode_run(client, a, queued, "greenfield")
    assert "SURVEY_IGNORED_GREENFIELD" in _codes(green) and "SURVEY_IGNORED_GREENFIELD" not in _codes(plain)
    assert "existing" not in {p["Status"] for p in _rows(green, "ug_handholes")}
    for key in ("ug_handholes", "ug_duct_routes", "ug_device_hosting", "b2b", "closure_cable"):
        assert green["output_layers"][key] == plain["output_layers"][key], key
    assert _boq(green) == _boq(plain)


# ── cables along their ducts ──────────────────────────────────────────────

async def test_cables_are_drawn_and_measured_along_their_ducts(client, a, underground_on, queued):
    results = await _mode_run(client, a, queued, "expansion", kml(SURVEY))
    over = {i["Message"].split(" ")[0] for i in _rows(results, "ug_survey_issues") if i["Code"] == "DUCT_ROUTE_OVER_LIMIT"}
    for key in ("b2b", "closure_cable"):
        for f in results["output_layers"][key]["features"]:
            p = f["properties"]
            drawn = _line_m(f["geometry"]["coordinates"])
            assert drawn == pytest.approx(p["cable_length"], rel=0.01, abs=0.5), (p["name"], drawn, p["cable_length"])
            if key == "b2b" and p["cable_length"] > 250:
                assert p.get("length_exception") or p["name"] in over, p["name"]
    project = _project_boq(results)
    closure_m = sum(p["cable_length"] for p in _rows(results, "closure_cable"))
    assert project["closure_fdt_cable_length_m"] == pytest.approx(closure_m, abs=0.5)
