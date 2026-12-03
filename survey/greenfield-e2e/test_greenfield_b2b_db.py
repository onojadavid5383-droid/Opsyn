import json
from pathlib import Path

import pytest

from tests.integration.test_ug_journey_db import (
    UG, _execute, _layer, _rows, _run, a, queued, underground_on,
)

@pytest.mark.asyncio
async def test_greenfield_box_to_box(client, a, queued, underground_on):
    run_id = await _run(client, a, {**UG, "ug_design_mode": "greenfield", "homepass_field_name": "Total numb"})
    for key in ("road", "homepass"):
        data = json.loads(Path(f"/greenfield-input/{key}.geojson").read_text(encoding="utf-8-sig"))
        await _layer(client, a, run_id, key, data)
    results = await _execute(client, a, run_id, queued)
    output = Path("/greenfield-evidence")
    (output / "b2b-results.json").write_text(json.dumps(results), encoding="utf-8")
    cables = _rows(results, "b2b")
    issues = {row["Message"].split()[0] for row in _rows(results, "ug_survey_issues")
              if row["Code"] == "DUCT_ROUTE_OVER_LIMIT"}
    over = [c for c in cables if c["cable_length"] > 250]
    summary = {"total": len(cables), "over_250": len(over), "max_m": max(c["cable_length"] for c in cables),
               "coverage": _rows(results, "ug_coverage"), "over_limit": over}
    (output / "b2b-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    assert all(c["length_limit_m"] == 250 for c in cables)
    assert all(c["length_excess_m"] == pytest.approx(round(max(0, c["cable_length"] - 250), 2)) for c in cables)
    assert {c["name"] for c in over} == issues
    assert _rows(results, "ug_coverage")[0]["Served"] == 2728
    assert not any(c["Crosses_Road"] or c["Length"] > 150 for c in _rows(results, "ug_drop_checks"))
