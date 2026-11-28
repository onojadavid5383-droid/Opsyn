# ============================================================
# OPSYN — tests/unit/test_ug_phase2_run.py
# Underground plan Phase 2 in a run (grid fixture, no database):
#   ug_corridors   9 blocks + 1 outer corridor; none touches a road surface
#   P2-E07 (F11)   a chamber 25 m from the road keeps its coordinates and is flagged ambiguous
#   P2-E08         an L/R label that disagrees with the geometry is flagged; the geometry wins
#   §7.1           a sequence that crosses an avenue isn't linked without CROSS; with CROSS it is
#   P2-E10         survey links follow the corridor (geometry_confidence "corridor")
#   aerial         unchanged (test_aerial_golden_baseline.py)
# ============================================================
import math

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.strategies.underground import ALLOCATION_ISSUE_CODES
from app.modules.fttx_designer.engine.survey import read_survey, survey_to_geojson
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_geojson, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS
from tests.unit.test_ug_phase1_survey import kml

M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(6.611))
X0, STREET1 = 3.37, 6.611


def at(x_m, y_m):
    """lon/lat x metres east of the grid's west edge and y metres north of street 1."""
    return round(X0 + x_m / M_PER_DEG_LON, 9), round(STREET1 + y_m / M_PER_DEG_LAT, 9)


def run(survey=None):
    inputs = {"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES}}
    if survey:
        # Verified size and ways on every chamber, so only the Phase 2 issue under test is reported
        survey = [(name, f"SIZE=MEDIUM WAYS=4 {desc}".strip(), pos) for name, desc, pos in survey]
        inputs["survey"] = survey_to_geojson(read_survey(kml(survey)))
    layers, _crs = build_input_layers(inputs)
    return run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers",
                                                     "deployment_type": "underground"}), layers=layers)


def rows(result, key):
    return layer_to_rows(result.output_layers[key])


def codes(result):
    # The Phase 4 allocation findings are tested in test_ug_phase4_allocation.py; this file asserts its own
    return sorted(r["Code"] for r in rows(result, "ug_survey_issues") if r["Code"] not in ALLOCATION_ISSUE_CODES)


def test_grid_corridors():
    corridors = rows(run(), "ug_corridors")
    assert sorted(r["Kind"] for r in corridors) == ["block"] * 9 + ["open"]
    assert len({r["Corridor_ID"] for r in corridors}) == 10


def test_p2_e07_far_chamber_keeps_its_position_and_is_flagged():
    survey = [("HH-R01-L-001", "", at(20, 4)), ("HH-R01-L-002", "", at(40, 29))]     # 002 is 25 m off the road
    result = run(survey)
    assert codes(result) == ["AMBIGUOUS_ROAD_ASSOCIATION"]
    stored = {f["properties"]["HH_ID"]: f["geometry"]["coordinates"]
              for f in layer_to_geojson(result.output_layers["ug_handholes"])["features"]}
    assert abs(stored["HH-R01-L-002"][0] - at(40, 29)[0]) < 1e-7 and abs(stored["HH-R01-L-002"][1] - at(40, 29)[1]) < 1e-7
    link = [r for r in rows(result, "ug_duct_routes") if r["Status"] == "existing"]
    assert [r["Geometry_Confidence"] for r in link] == ["straight_line"]          # not forced onto a corridor


def test_p2_e08_wrong_side_label_is_flagged():
    # walking east along street 1, north is the left: these are labelled R
    survey = [("HH-R01-R-001", "", at(20, 4)), ("HH-R01-R-002", "", at(40, 4))]
    assert codes(run(survey)) == ["ROAD_SIDE_MISMATCH", "ROAD_SIDE_MISMATCH"]
    assert codes(run([("HH-R01-L-001", "", at(20, 4)), ("HH-R01-L-002", "", at(40, 4))])) == []


def test_a_sequence_across_an_avenue_is_not_linked_without_cross():
    # 95 m and 125 m: either side of avenue 1 (x = 110 m)
    plain = run([("HH-R01-L-001", "", at(95, 4)), ("HH-R01-L-002", "", at(125, 4))])
    assert codes(plain) == ["UNAUTHORISED_CROSSING"]
    assert [r for r in rows(plain, "ug_duct_routes") if r["Status"] == "existing"] == []
    crossing = run([("HH-R01-L-001", "CROSS=HH-R01-L-002:2", at(95, 4)), ("HH-R01-L-002", "", at(125, 4))])
    links = [r for r in rows(crossing, "ug_duct_routes") if r["Status"] == "existing"]
    assert [(r["Crossing"], r["Number_of_Ways"], r["Connectivity"]) for r in links] == [(True, 2, "confirmed")]
    assert codes(crossing) == []


def test_p2_e10_links_follow_the_corridor_round_a_corner():
    # 001 on street 1's north side, 002 on avenue 1's west side: same block corridor, round its corner
    result = run([("HH-R01-L-001", "", at(90, 4)), ("HH-R01-L-002", "", at(106, 20))])
    link = [r for r in rows(result, "ug_duct_routes") if r["Status"] == "existing"]
    assert len(link) == 1 and link[0]["Geometry_Confidence"] == "corridor"
    # Avenue 1 is 0.001 deg east of the grid edge (110.58 m), so the corridor's corner is at x = 106.58:
    # east 16.58 m, north 16 m, minus (2 - pi/2) x 2.5 for the rounded corner, plus the 0.58 m from 002 to it.
    corridor_x = 0.001 * M_PER_DEG_LON - 4
    expected = (corridor_x - 90) + 16 - (2 - math.pi / 2) * 2.5 + (corridor_x - 106)
    assert abs(link[0]["Length"] - expected) < 0.3
