# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase4_journey_db.py
# Underground plan Phase 4 (customer allocation on corridors), layer L2: the real HTTP chain on PostGIS.
#   create run → upload road/homepass → execute → the worker body → GET results, asserting the API JSON.
#
#   P4-E01/E02    over HTTP: ug_drop_checks has one row per drop, none crosses a road, every drop stays on its
#                 FAT's corridor and within the drop limit
#   P4-E08        every customer is on a FAT; the hosting layer's customer counts add up to the homepass total
#   §9.2          every FDT and FAT has exactly one hosting row, in a chamber that ug_handholes returns at the
#                 device's own position
#   P4-E03        a FAT below the minimum carries its reason, and the issue layer reports it
#   U50           an underground run is neither offered nor imported into an (aerial-only) design
# ============================================================
import uuid

import pytest
from sqlalchemy import text

from app.modules.fttx_designer.engine.config import MAX_FAT_CAPACITY, MIN_FAT_CAPACITY
from app.modules.fttx_designer.engine.strategies.underground import (
    UG_DEVICE_HOSTING_FIELDS,
    UG_DROP_CHECK_FIELDS,
)
from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    _body,
    _execute,
    _ready_ug_run,
    _rows,
    _tenant_a,
    a,
    queued,
    underground_on,
)
from tests.unit.test_engine_dense_grid_regression import CUSTOMERS

pytestmark = pytest.mark.asyncio
ALLOCATION = ("ug_device_hosting", "ug_drop_checks")


def _issues(results):
    return [p for p in _rows(results, "ug_survey_issues")]


def _point(feature):
    x, y = feature["geometry"]["coordinates"][:2]
    return round(x, 7), round(y, 7)


def _name(props):
    return props.get("Name") or props.get("name")


async def test_allocation_layers_come_back_over_http_and_agree(client, a, underground_on, queued):
    results = await _execute(client, a, await _ready_ug_run(client, a), queued)
    layers = results["output_layers"]
    for key, fields in zip(ALLOCATION, (UG_DEVICE_HOSTING_FIELDS, UG_DROP_CHECK_FIELDS)):
        assert key in layers, sorted(layers)
        assert layers[key]["features"], key
        assert all(set(fields) <= set(f["properties"]) for f in layers[key]["features"]), key

    # §9.2: every FDT, FAT and (Phase 5 slice 2) closure hosted exactly once, at a chamber ug_handholes returns at
    # that very point
    hosting = layers["ug_device_hosting"]["features"]
    devices = [f["properties"]["Device"] for f in hosting]
    assert len(devices) == len(set(devices))
    fats = {_name(f["properties"]): f for f in layers["fat"]["features"]}
    fdts = {_name(f["properties"]): f for f in layers["fdt"]["features"]}
    assert {d for d, f in zip(devices, hosting) if f["properties"]["Device_Type"] == "FAT"} == set(fats)
    assert {d for d, f in zip(devices, hosting) if f["properties"]["Device_Type"] == "FDT"} == set(fdts)
    closures = {_name(f["properties"]): f for f in layers.get("closure", {}).get("features", [])}
    assert {d for d, f in zip(devices, hosting) if f["properties"]["Device_Type"] == "CLOSURE"} == set(closures)
    placed_by_type = {"FAT": fats, "FDT": fdts, "CLOSURE": closures}
    chambers = {f["properties"]["HH_ID"]: _point(f) for f in layers["ug_handholes"]["features"]}
    for f in hosting:
        p = f["properties"]
        assert p["Chamber"], f"{p['Device']} is unhosted"
        assert chambers.get(p["Chamber"]) == _point(f), p
        placed = placed_by_type[p["Device_Type"]][p["Device"]]
        assert _point(placed) == _point(f), f"{p['Device']}: device layer and hosting layer disagree"

    # P4-E01/E02: one check per drop, no crossing, same corridor both ends, within the limit
    drops = _rows(results, "ug_drop_checks")
    assert len(drops) == len(layers["b2c"]["features"]) > 0
    assert [d for d in drops if d["Crosses_Road"]] == []
    assert [d for d in drops if d["FAT_Corridor"] != d["Customer_Corridor"]] == []
    codes = {i["Code"] for i in _issues(results)}
    assert not codes & {"DROP_ROAD_CROSSING", "DROP_TOO_LONG", "CUSTOMERS_UNSERVED", "DEVICE_UNHOSTED"}, codes

    # P4-E08: every customer on a FAT; FAT sizes within limits, or the minimum's shortfall explained (P4-E03)
    fat_rows = [f["properties"] for f in hosting if f["properties"]["Device_Type"] == "FAT"]
    assert sum(p["Customers"] for p in fat_rows) == CUSTOMERS
    assert all(p["Customers"] <= MAX_FAT_CAPACITY and p["Spare_Ports"] >= 0 for p in fat_rows)
    explained = {i["Message"].split(":")[0] for i in _issues(results) if i["Code"] == "CONTROLLED_UNDERUTILIZATION"}
    for p in fat_rows:
        if p["Underutilised_Reason"]:
            assert p["Device"] in explained, p
    low = [p for p in fat_rows if p["Customers"] < MIN_FAT_CAPACITY and not p["Underutilised_Reason"]]
    assert len(low) <= 1, low                                 # at most the single global final-FAT exception


async def test_an_underground_run_cant_be_imported_into_a_design(client, a, db_session, underground_on, queued):
    """Design auto-design is aerial-only (handover, Phase 0.5: its apply_output knows no chambers or ducts), so
    a completed underground run must be refused by import-run, not land as a design that has lost its chambers,
    its ducts and its ug_survey_issues findings (engine_findings reads validation_results only)."""
    rid = await _ready_ug_run(client, a)
    await _execute(client, a, rid, queued)
    project = uuid.uuid4()
    await db_session.execute(text(
        "INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at) "
        "VALUES (:id, :t, 'UG import probe', 'internal', 'not_started', false, now())"),
        {"id": project, "t": await _tenant_a(db_session)})
    await db_session.commit()
    r = await client.post(f"/api/v1/projects/{project}/designs", json={"name": "UG import probe"}, headers=a)
    assert r.status_code == 201, r.text[:300]
    design_id = _body(r)["id"]

    listed = _body(await client.get(f"/api/v1/designs/{design_id}/importable-runs", headers=a))
    r = await client.post(f"/api/v1/designs/{design_id}/import-run", json={"run_id": rid}, headers=a)
    config = (await db_session.execute(text("SELECT engine_config FROM designs WHERE id = :d"),
                                       {"d": design_id})).scalar_one()
    assert r.status_code in (409, 422), (r.status_code, r.text[:300])
    assert rid not in {x["id"] for x in listed}               # not offered either
    assert (config or {}).get("deployment_type") != "underground"
