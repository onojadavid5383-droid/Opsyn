# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase5_network_journey_db.py
# Underground plan Phase 5 slice 2a (corridor duct network), layer L2: the real HTTP chain on PostGIS.
#   create run → upload road/homepass (+ survey) → execute → the worker body → GET results.
#
#   P5-E06   every proposed section is sized for the cables it carries: Occupied = its Cables, and the ways
#            left after the reserve hold them
#   P5-E07   every B2B and closure cable is in a duct section (or named by NO_DUCT_PATH); no drop is ever in a
#            duct, so no drop takes a crossing
#   BOQ      "Proposed Road Crossings" = the crossing sections; "Duct {n}-way" = the proposed section lengths
#            per size (surveyed ducts are not priced); a cable with both ends in one chamber needs no duct
#   §9       every proposed chamber hosts a device or is a junction / pulling chamber; sections end at chambers
#            ug_handholes returns; no proposed chamber on a surveyed one
# ============================================================
import math

import pytest

from app.modules.fttx_designer.engine.civil import reserved_ways
from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    _execute,
    _ready_ug_run,
    _rows,
    _survey,
    a,
    queued,
    underground_on,
)
from tests.unit.test_ug_phase1_run import SURVEY
from tests.unit.test_ug_phase1_survey import kml

pytestmark = pytest.mark.asyncio
M_PER_DEG = 111_320.0


def _name(p):
    return p.get("Name") or p.get("name") or p.get("Cable_ID") or p.get("cable_id")


def _boq(results):
    """{item: quantity} of the underground BOQ rows, which carry "Item: quantity unit" in street_name."""
    out = {}
    for row in results.get("boq_rows") or []:
        if row.get("level_type") != "UNDERGROUND" or ":" not in str(row.get("street_name")):
            continue
        item, rest = str(row["street_name"]).rsplit(":", 1)
        qty = rest.split()[0]
        out[item.strip()] = float(qty) if "." in qty else int(qty)
    return out


def _metres(p, q):
    (x1, y1), (x2, y2) = p[:2], q[:2]
    return math.hypot((x2 - x1) * M_PER_DEG * math.cos(math.radians((y1 + y2) / 2)), (y2 - y1) * M_PER_DEG)


def _ends(feature):
    c = feature["geometry"]["coordinates"]
    return c[0], c[-1]


async def _network_run(client, a, queued, survey=False):
    rid = await _ready_ug_run(client, a)
    if survey:
        assert (await _survey(client, a, rid, kml(SURVEY))).status_code == 201
    return await _execute(client, a, rid, queued)


def _check_network(results):
    layers = results["output_layers"]
    ducts = layers["ug_duct_routes"]["features"]
    proposed = [f for f in ducts if f["properties"]["Status"] == "proposed"]
    assert proposed, "no proposed duct network"

    # P5-E06: sized for its cables
    for f in proposed:
        p = f["properties"]
        cables = [c for c in (p["Cables"] or "").split(",") if c]
        assert cables, p
        assert p["Occupied"] == len(cables), p
        assert p["Number_of_Ways"] - reserved_ways(p["Number_of_Ways"], 25) >= len(cables), p

    # P5-E07: every network cable in a duct (or reported); no drop in any duct
    in_ducts = {c for f in ducts for c in (f["properties"].get("Cables") or "").split(",") if c}
    network = {_name(f["properties"]) for key in ("b2b", "closure_cable") for f in layers.get(key, {}).get("features", [])}
    drops = {_name(f["properties"]) for f in layers["b2c"]["features"]}
    unrouted = " ".join(i["Message"] for i in _rows(results, "ug_survey_issues") if i["Code"] == "NO_DUCT_PATH")
    host = {h["properties"]["Device"]: h["properties"]["Chamber"] for h in layers["ug_device_hosting"]["features"]}
    in_chamber = {_name(f["properties"]) for key in ("b2b", "closure_cable") for f in layers.get(key, {}).get("features", [])
                  if host.get(f["properties"]["start_device"])
                  and host.get(f["properties"]["start_device"]) == host.get(f["properties"]["end_device"])}
    assert network and None not in network
    assert [c for c in network - in_ducts - in_chamber if c not in unrouted] == []    # both ends in one chamber: no duct
    assert not in_ducts & in_chamber
    assert in_ducts <= network, in_ducts - network
    assert not in_ducts & drops

    # BOQ against the layer
    boq = _boq(results)
    crossings = [f for f in ducts if f["properties"]["Crossing"]]
    assert all(f["properties"]["Status"] == "proposed" for f in crossings)
    if crossings:
        assert boq.get("Proposed Road Crossings") == len(crossings), boq
    per_size = {}
    for f in proposed:                                   # the BOQ prices ducts to install, not surveyed ones
        w = f["properties"]["Number_of_Ways"]
        per_size[w] = per_size.get(w, 0.0) + f["properties"]["Length"]
    for ways, metres in per_size.items():
        assert boq.get(f"Duct {ways}-way") == pytest.approx(metres, abs=0.05), (ways, boq)

    # §9: chamber composition, and sections end at returned chambers
    chambers = {f["properties"]["HH_ID"]: f for f in layers["ug_handholes"]["features"]}
    hosting = {f["properties"]["Chamber"] for f in layers["ug_device_hosting"]["features"]}
    for code, f in chambers.items():
        p = f["properties"]
        if p["Status"] != "existing":
            assert code in hosting or p["Remarks"] in ("junction chamber", "pulling chamber"), p
    for f in proposed:
        p = f["properties"]
        assert p["Start_Node"] in chambers and p["End_Node"] in chambers, p
        start, end = _ends(f)
        for node, at in ((p["Start_Node"], start), (p["End_Node"], end)):
            assert _metres(chambers[node]["geometry"]["coordinates"], at) < 0.5, (p["Route_ID"], node)
    return chambers


async def test_duct_network_over_http_carries_every_network_cable(client, a, underground_on, queued):
    _check_network(await _network_run(client, a, queued))


async def test_duct_network_with_a_survey_keeps_surveyed_chambers_apart(client, a, underground_on, queued):
    chambers = _check_network(await _network_run(client, a, queued, survey=True))
    existing = [f for f in chambers.values() if f["properties"]["Status"] == "existing"]
    assert {f["properties"]["HH_ID"] for f in existing} == {n for n, _d, _xy in SURVEY}
    for f in chambers.values():
        if f["properties"]["Status"] == "existing":
            continue
        near = min(_metres(f["geometry"]["coordinates"], e["geometry"]["coordinates"]) for e in existing)
        assert near > 1.0, (f["properties"]["HH_ID"], near)
