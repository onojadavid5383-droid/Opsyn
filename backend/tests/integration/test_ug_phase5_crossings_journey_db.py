# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase5_crossings_journey_db.py
# Underground plan Phase 5 slice 3 (crossings and installation), layer L2: the real HTTP chain on PostGIS,
# on the lone-street fixture (one 300 m street, 12 homes north, 8 south) so cables must cross it.
#
#   config   ug_installation_method / ug_crossing_method / ug_allow_motorway_crossing over POST and PUT:
#            bad values → 400, nothing stored or changed; good values kept
#   P5-E08   the uploaded road's own highway=motorway reaches the engine: no crossing duct is proposed over
#            it and the cables that need one get NO_DUCT_PATH; with ug_allow_motorway_crossing they cross.
#            A KMZ survey chamber marked NO_CROSS keeps every crossing 10 m away
#   P5-E09   crossings take ug_crossing_method, the other proposed ducts ug_installation_method
#   P5-E10   existing mode on full surveyed ducts (WAYS=1): CAPACITY_CONSTRAINT, nothing proposed
#   P5-S01   an oversized corridor network fails the run through the worker with the clean
#            [UG_NETWORK_TOO_LARGE] message: no trace, no output stored
# ============================================================
import math
import uuid

import pytest
from sqlalchemy import text

from app.modules.fttx_designer.engine.roads import corridor_graph
from app.tasks import fttx_design_run
from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    PREFIX,
    UG,
    _body,
    _clean_error,
    _execute,
    _layer,
    _outputs,
    _rows,
    _run,
    _survey,
    a,
    queued,
    underground_on,
)
from tests.unit.test_ug_phase1_survey import kml, kmz
from tests.unit.test_ug_phase4_allocation import street_fixture
from tests.unit.test_ug_phase5_modes import SURVEY as NORTH_SURVEY

pytestmark = pytest.mark.asyncio
M_PER_DEG = 111_320.0

BAD = {
    "installation trench": ("ug_installation_method", "trench"),
    "installation null": ("ug_installation_method", None),
    "installation upper": ("ug_installation_method", "DUCT"),
    "crossing drill": ("ug_crossing_method", "drill"),
    "crossing list": ("ug_crossing_method", ["hdd"]),
    "motorway string": ("ug_allow_motorway_crossing", "true"),
    "motorway int": ("ug_allow_motorway_crossing", 1),
    "motorway null": ("ug_allow_motorway_crossing", None),
}


def _street(highway=None):
    road, homes = street_fixture(12, 8)
    if highway is not None:
        road = {"type": "FeatureCollection", "features": [
            {**f, "properties": {**f["properties"], "highway": highway}} for f in road["features"]]}
    return road, {"type": "FeatureCollection", "features": homes}


async def _street_run(client, a, queued, highway=None, survey=None, name="survey.kml", **config):
    road, homes = _street(highway)
    rid = await _run(client, a, {**UG, **config})
    await _layer(client, a, rid, "road", road)
    await _layer(client, a, rid, "homepass", homes)
    if survey is not None:
        assert (await _survey(client, a, rid, survey, name)).status_code == 201
    return await _execute(client, a, rid, queued)


def _crossings(results):
    return [f for f in results["output_layers"]["ug_duct_routes"]["features"] if f["properties"]["Crossing"]]


def _codes(results):
    return [i["Code"] for i in _rows(results, "ug_survey_issues")]


def _metres(p, q):
    (x1, y1), (x2, y2) = p[:2], q[:2]
    return math.hypot((x2 - x1) * M_PER_DEG * math.cos(math.radians((y1 + y2) / 2)), (y2 - y1) * M_PER_DEG)


def _seg_point_m(p, a, b):
    """Distance in metres from point p to segment a-b (local flat approximation)."""
    k = M_PER_DEG * math.cos(math.radians(p[1]))
    px, py, ax, ay, bx, by = p[0] * k, p[1] * M_PER_DEG, a[0] * k, a[1] * M_PER_DEG, b[0] * k, b[1] * M_PER_DEG
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


# ── config ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("case", sorted(BAD))
async def test_bad_crossing_settings_are_refused_on_create_and_update(case, client, a, db_session, underground_on):
    key, value = BAD[case]
    name = f"bad crossing {uuid.uuid4().hex[:8]}"
    r = await client.post(f"{PREFIX}/runs", json={"name": name, "config": {**UG, key: value}}, headers=a)
    assert r.status_code == 400 and key in r.text, (case, r.status_code, r.text[:200])
    _clean_error(r)
    assert (await db_session.execute(text("SELECT count(*) FROM fttx_design_runs WHERE name = :n"),
                                     {"n": name})).scalar_one() == 0
    rid = await _run(client, a)
    r = await client.put(f"{PREFIX}/runs/{rid}/config", json={"config": {**UG, key: value}}, headers=a)
    assert r.status_code == 400, (case, r.status_code, r.text[:200])
    await db_session.rollback()
    stored = (await db_session.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()
    assert key not in stored


@pytest.mark.parametrize("good", [{"ug_installation_method": m} for m in ("duct", "blown", "direct_buried")]
                         + [{"ug_crossing_method": m} for m in ("hdd", "open_cut")]
                         + [{"ug_allow_motorway_crossing": b} for b in (True, False)])
async def test_good_crossing_settings_are_kept(good, client, a, db_session, underground_on):
    rid = await _run(client, a, {**UG, **good})
    stored = (await db_session.execute(text("SELECT config FROM fttx_design_runs WHERE id = :r"), {"r": rid})).scalar_one()
    assert {k: stored[k] for k in good} == good


# ── P5-E08 / P5-E09 ───────────────────────────────────────────────────────

async def test_a_residential_street_is_crossed_by_the_configured_method(client, a, underground_on, queued):
    results = await _street_run(client, a, queued, highway="residential",
                                ug_installation_method="blown", ug_crossing_method="open_cut")
    crossings = _crossings(results)
    assert crossings, "the south side needs a crossing"
    assert "NO_DUCT_PATH" not in _codes(results)
    proposed = [f["properties"] for f in results["output_layers"]["ug_duct_routes"]["features"]
                if f["properties"]["Status"] == "proposed"]
    assert {p["Installation_Method"] for p in proposed if p["Crossing"]} == {"open_cut"}
    assert {p["Installation_Method"] for p in proposed if not p["Crossing"]} == {"blown"}
    assert {p["Highway"] for p in _rows(results, "ug_road_widths")} == {"residential"}


@pytest.mark.parametrize("highway", ["motorway", " Motorway_Link "])
async def test_an_uploaded_motorway_is_never_crossed(highway, client, a, underground_on, queued):
    results = await _street_run(client, a, queued, highway=highway)
    assert {p["Highway"] for p in _rows(results, "ug_road_widths")} == {"motorway"}     # the upload kept it
    assert _crossings(results) == []
    assert "NO_DUCT_PATH" in _codes(results)
    assert "DROP_ROAD_CROSSING" not in _codes(results)


async def test_a_motorway_is_crossed_when_the_run_allows_it(client, a, underground_on, queued):
    results = await _street_run(client, a, queued, highway="motorway", ug_allow_motorway_crossing=True)
    assert _crossings(results)
    assert "NO_DUCT_PATH" not in _codes(results)


async def test_a_kmz_no_cross_chamber_keeps_crossings_away(client, a, underground_on, queued):
    flagged = [(n, d + " NO_CROSS", pos) for n, d, pos in NORTH_SURVEY]
    results = await _street_run(client, a, queued, survey=kmz({"doc.kml": kml(flagged)}), name="survey.kmz",
                                ug_design_mode="expansion")
    chambers = [f["geometry"]["coordinates"] for f in results["output_layers"]["ug_handholes"]["features"]
                if f["properties"]["Status"] == "existing"]
    assert len(chambers) == len(NORTH_SURVEY)
    crossings = _crossings(results)
    assert crossings, "the south side still needs a crossing"
    for f in crossings:
        c = f["geometry"]["coordinates"]
        near = min(_seg_point_m(ch, p, q) for ch in chambers for p, q in zip(c, c[1:]))
        assert near >= 10.0 - 0.1, (f["properties"]["Route_ID"], near)
        assert f["properties"]["Status"] == "proposed"


# ── P5-E10 ────────────────────────────────────────────────────────────────

async def test_existing_mode_on_full_ducts_is_a_capacity_constraint(client, a, underground_on, queued):
    full = [(n, d.replace("WAYS=4", "WAYS=1"), pos) for n, d, pos in NORTH_SURVEY]
    results = await _street_run(client, a, queued, survey=kml(full), ug_design_mode="existing")
    codes = _codes(results)
    assert "CAPACITY_CONSTRAINT" in codes and "NO_EXISTING_INFRASTRUCTURE" in codes
    assert {p["Status"] for p in _rows(results, "ug_duct_routes")} == {"existing"}
    assert {p["Status"] for p in _rows(results, "ug_handholes")} == {"existing"}


# ── P5-S01 through the worker ─────────────────────────────────────────────

async def test_an_oversized_network_fails_the_run_cleanly(client, a, db_session, underground_on, queued, monkeypatch):
    monkeypatch.setattr(corridor_graph, "MAX_GRAPH_NODES", 10)
    road, homes = _street()
    rid = await _run(client, a)
    await _layer(client, a, rid, "road", road)
    await _layer(client, a, rid, "homepass", homes)
    r = await client.post(f"{PREFIX}/runs/{rid}/execute", headers=a)
    assert r.status_code == 200, r.text[:300]
    task = type("T", (), {"request": type("R", (), {"id": queued[-1][1]})()})()
    try:
        await fttx_design_run._run(task, rid)
    except Exception:
        pass                                              # the worker may re-raise after recording the failure
    run = _body(await client.get(f"{PREFIX}/runs/{rid}", headers=a))
    assert run["status"] == "failed", run
    message = run["error_message"] or ""
    assert "UG_NETWORK_TOO_LARGE" in message and "split the design area" in message, message
    assert "Traceback" not in message and "/app/" not in message and "site-packages" not in message
    assert await _outputs(db_session, rid) == 0
    r = await client.get(f"{PREFIX}/runs/{rid}/results", headers=a)
    assert r.status_code in (404, 409), r.status_code
    _clean_error(r)
