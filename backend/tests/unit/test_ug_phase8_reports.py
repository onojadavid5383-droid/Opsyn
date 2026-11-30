# ============================================================
# OPSYN — tests/unit/test_ug_phase8_reports.py
# Underground plan Phase 8, slice 2 (no database):
#   P8-E05   reports from the stored results: validation, coverage (served + unserved = total), costs,
#            alternatives, boq; their numbers match the layers
#   P8-E06   the DED .docx carries the underground section; its BOQ table matches ug_boq (python-docx)
#   P8-E07   survey verification lists every unverified size / UNKNOWN / DAMAGED chamber and inferred or assumed
#            segment the design uses, and nothing else
#   P8-S01   CSV cells are formula-safe; P8-S04 download names are sanitised
# ============================================================
import os
import tempfile
import types

import pytest

from app.core.export_security import csv_bytes
from app.modules.fttx_designer import underground_reports as R
from app.modules.fttx_designer.geojson_io import json_safe, layer_to_geojson
from tests.unit.test_ug_phase4_allocation import run, street_fixture
from tests.unit.test_ug_phase5_modes import SURVEY
from tests.unit.test_ug_phase6_costing import run as grid_run


def stored(result):
    """What the worker stores: every output layer as GeoJSON."""
    return json_safe({k: layer_to_geojson(v) for k, v in result.output_layers.items()})


@pytest.fixture(scope="module")
def grid():
    result = grid_run()
    return result, stored(result)


@pytest.fixture(scope="module")
def existing():
    result = run(*street_fixture(12, 8), survey=SURVEY, ug_design_mode="existing")
    return result, stored(result)


def table(kind, layers, optical=None):
    headers, rows = R.build_report(kind, layers, optical)
    return [dict(zip(headers, r)) for r in rows]


# ── P8-E05 ─────────────────────────────────────────────────────────────────────────────────────


def test_p8_e05_coverage_adds_up(grid):
    _result, layers = grid
    rows = {r["Measure"]: r for r in table("coverage", layers)}
    assert rows["Served customers"]["Value"] + rows["Unserved customers"]["Value"] == rows["Total customers"]["Value"]
    assert rows["Unserved customers"]["Value"] == 0


def test_p8_e05_existing_mode_coverage_lists_the_cut_homepasses(existing):
    _result, layers = existing
    rows = table("coverage", layers)
    total, served, unserved = (next(r["Value"] for r in rows if r["Measure"] == m)
                               for m in ("Total customers", "Served customers", "Unserved customers"))
    assert served + unserved == total and unserved > 0
    listed = [r for r in rows if r["Measure"] == "Unserved homepass"]
    assert listed and all(r["Detail"] == "NO_EXISTING_INFRASTRUCTURE" for r in listed)


def test_p8_e05_validation_report(grid):
    result, layers = grid
    rows = table("validation", layers, result.optical_loss_summary)
    assert any(r["Source"] == "optical" and r["Code"].startswith("OPTICAL_") for r in rows)
    severities = [str(r["Severity"]).lower() for r in rows]
    rank = {"critical": 0, "error": 0, "warning": 1, "info": 2}
    assert [rank.get(s, 3) for s in severities] == sorted(rank.get(s, 3) for s in severities)


@pytest.mark.parametrize("kind,layer", [("costs", "ug_costs"), ("alternatives", "ug_alternatives"), ("boq", "ug_boq")])
def test_p8_e05_tables_match_their_layers(grid, kind, layer):
    _result, layers = grid
    assert len(table(kind, layers)) == len(layers[layer]["features"])


def test_aerial_runs_have_only_the_validation_report():
    from tests.unit import test_aerial_golden_baseline as golden
    result = golden._run({})
    layers = stored(result)
    assert table("validation", layers, result.optical_loss_summary)
    for kind in ("coverage", "survey_verification", "costs", "alternatives", "boq"):
        with pytest.raises(R.ReportUnavailable):
            R.build_report(kind, layers)


# ── P8-E07 ─────────────────────────────────────────────────────────────────────────────────────


def test_p8_e07_survey_verification_lists_what_the_design_relies_on_and_nothing_else():
    survey = list(SURVEY)
    survey[1] = (survey[1][0], "SIZE=UNKNOWN WAYS=4", survey[1][2])
    survey[5] = (survey[5][0], "SIZE=LARGE WAYS=4 DAMAGED", survey[5][2])
    result = run(*street_fixture(12, 8), survey=survey, ug_design_mode="expansion")
    layers = stored(result)
    rows = table("survey_verification", layers)
    hosted = {p["properties"]["HH_ID"] for p in layers["ug_handholes"]["features"]
              if p["properties"]["Status"] == "existing" and p["properties"]["Hosted"]}
    carrying = {p["properties"]["Route_ID"] for p in layers["ug_duct_routes"]["features"]
                if p["properties"]["Status"] == "existing" and p["properties"]["Design_Cables"]}
    for r in rows:                                                        # nothing the design doesn't use
        assert (r["Kind"] == "chamber" and r["Placemark"] in hosted) or \
               (r["Kind"] == "segment" and r["Placemark"] in carrying)
    segments = {r["Placemark"] for r in rows if r["Kind"] == "segment"}
    inferred = {p["properties"]["Route_ID"] for p in layers["ug_duct_routes"]["features"]
                if p["properties"]["Route_ID"] in carrying and p["properties"]["Connectivity"] == "inferred"}
    assert segments == inferred and inferred                              # every relied-on assumption
    unsized_hosting = {p["properties"]["HH_ID"] for p in layers["ug_handholes"]["features"]
                       if p["properties"]["HH_ID"] in hosted and p["properties"]["Size_Class"] in ("", "UNKNOWN", None)}
    assert unsized_hosting <= {r["Placemark"] for r in rows if r["Needs"] == "size verification"}


# ── P8-E06 ─────────────────────────────────────────────────────────────────────────────────────


def test_p8_e06_the_ded_report_carries_the_underground_boq(grid):
    docx = pytest.importorskip("docx")
    from app.modules.fttx_designer.ded_report import generate_ded_report
    result, layers = grid
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "report.docx")
        generate_ded_report(layers, path, optical_summary=json_safe(result.optical_loss_summary),
                            project_identity=result.project_identity, include_maps=False)
        document = docx.Document(path)
    headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
    assert "Underground civil design" in headings and "Bill of quantities" in headings
    boq_tables = [t for t in document.tables if [c.text for c in t.rows[0].cells][:3] == ["Section", "Item", "Status"]]
    assert len(boq_tables) == 1
    body = [[c.text for c in row.cells] for row in boq_tables[0].rows[1:]]
    expected = [[str(p["properties"][h]) if p["properties"][h] is not None else "" for h in
                 ("Section", "Item", "Status", "Quantity", "Unit", "Basis", "Note")]
                for p in layers["ug_boq"]["features"]]
    assert body == expected


# ── P8-S01 / S04 ───────────────────────────────────────────────────────────────────────────────


def test_p8_s01_csv_cells_are_formula_safe():
    text = csv_bytes([["=HYPERLINK(\"http://x\")", "+1", "-2", "@SUM(A1)", "ok"]], ["a", "b", "c", "d", "e"]).decode()
    assert "\"'=HYPERLINK" in text and "\"'+1\"" in text and "\"'-2\"" in text and "\"'@SUM" in text


@pytest.mark.parametrize("name", ["../../etc/passwd", "evil\r\nSet-Cookie: x=1", "a/b\\c", "\x00\x1b[31m", ""])
def test_p8_s04_download_names_are_sanitised(name):
    from app.modules.fttx_designer.router import _safe_filename_stem
    stem = _safe_filename_stem({"project_name": name}, types.SimpleNamespace(name=None))
    assert stem and all(ch.isalnum() or ch in "_-" for ch in stem)
