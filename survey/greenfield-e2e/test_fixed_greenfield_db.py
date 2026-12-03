import json
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (
    UG, _digest, _execute, _layer, _outputs, _rows, _run, a, queued, underground_on,
)

ROOT = Path("/greenfield-input")
OUTPUT = Path("/greenfield-evidence")


@pytest.fixture
async def journeys(client, a, queued, underground_on, db_session):
    inputs = {key: json.loads((ROOT / f"{key}.geojson").read_text(encoding="utf-8-sig"))
              for key in ("road", "homepass")}
    config = {**UG, "ug_design_mode": "greenfield", "homepass_field_name": "Total numb"}
    results = []
    for attempt in (1, 2):
        run_id = await _run(client, a, config, name=f"Survey Greenfield {attempt}")
        for key, geojson in inputs.items():
            await _layer(client, a, run_id, key, geojson)
        result = await _execute(client, a, run_id, queued)
        (OUTPUT / f"fixed-results-{attempt}.json").write_text(json.dumps(result), encoding="utf-8")
        assert await _outputs(db_session, run_id) > 0
        mode = (await db_session.execute(
            text("SELECT config->>'ug_design_mode' FROM fttx_design_runs WHERE id = :id"), {"id": run_id}
        )).scalar_one()
        assert mode == "greenfield"
        results.append(result)
    return inputs, results


@pytest.mark.asyncio
async def test_survey_greenfield_behaviour(journeys):
    inputs, (first, second) = journeys
    drops = _rows(first, "ug_drop_checks")
    issues = Counter(row["Code"] for row in _rows(first, "ug_survey_issues"))
    hosting = _rows(first, "ug_device_hosting")
    chambers = _rows(first, "ug_handholes") + _rows(first, "ug_manholes")
    ducts = _rows(first, "ug_duct_routes")
    points = inputs["homepass"]["features"]
    demand = sum(int(feature["properties"]["Total numb"]) for feature in points)
    coverage = _rows(first, "ug_coverage")[0]
    checks = {
        "deterministic persisted results": _digest(first) == _digest(second),
        "proposed chambers only": bool(chambers) and {row["Status"] for row in chambers} == {"proposed"},
        "proposed ducts only": bool(ducts) and {row["Status"] for row in ducts} == {"proposed"},
        "coverage accounts for all homepasses": coverage["Total_Customers"] == demand and coverage["Served"] + coverage["Unserved"] == demand,
        "all homepasses served": coverage["Served"] == demand,
        "all survey points receive a drop": len({row["Customer"] for row in drops}) == len(points),
        "all homepasses accounted for in FAT hosting": sum(row["Customers"] for row in hosting if row["Device_Type"] == "FAT") == demand,
        "all devices hosted": all(row["Chamber"] for row in hosting),
        "no drop road crossings": not any(row["Crosses_Road"] for row in drops),
        "drops within 150 m": all(row["Length"] <= 150.0 for row in drops),
        "project and underground BOQ": {"PROJECT", "UNDERGROUND"} <= {row["level_type"] for row in first["boq_rows"]},
        "optical loss summary": bool(first["optical_loss_summary"]),
    }
    summary = {"checks": checks, "issues": dict(issues), "drops": len(drops), "homepasses": demand, "survey_points": len(points), "coverage": coverage,
               "chambers": len(chambers), "ducts": len(ducts), "max_drop_m": max((d["Length"] for d in drops), default=0),
               "optical_validation": _rows(first, "ug_optical_validation"), "digests": [_digest(first), _digest(second)]}
    (OUTPUT / "fixed-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    assert all(checks.values()), summary



