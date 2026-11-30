# ============================================================
# OPSYN — tests/unit/test_ug_phase2_roads.py
# Underground plan Phase 2, step 1: road width per segment (plan §6.1).
#
#   P2-E01  the F10 width hierarchy: each source, its confidence, and that
#           changing the lane width moves only the lanes-derived roads
#   P2-S01  hostile attribute values never reach the geometry
#   SEC-INPUT-03  the new settings are bounded
#   engine  an underground run emits ug_road_widths and reports bad values;
#           aerial is untouched (test_aerial_golden_baseline.py)
# ============================================================
import copy

import pytest

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.roads import parse_width, road_width
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS


def width_of(attrs, lane_width=3.5, override="opsyn_width_m"):
    return road_width(attrs.get, lane_width, override)


@pytest.mark.parametrize("raw, metres", [
    ("7.5", 7.5), ("7.5 m", 7.5), ("7,5", 7.5), (" 12 ", 12.0), ("24 ft", 7.315), ("20'", 6.096), (12, 12.0),
    ("8 metres", 8.0),
])
def test_width_values_that_are_read(raw, metres):
    assert parse_width(raw) == metres


@pytest.mark.parametrize("raw", [
    "1e308", "-5", "NaN", "inf", "7;8", "7-8", "x" * 40, "0.5", "150", True, None, "", "wide", float("nan"),
])
def test_p2_s01_hostile_widths_are_never_used(raw):
    assert parse_width(raw) is None


# F10: one road per source (plan §6.1 hierarchy; manual override first, recorded decision)
F10 = [
    ({"highway": "residential", "width": "7.5"},                       (7.5, "osm_width", "high")),
    ({"highway": "residential", "width": "7.5 m"},                     (7.5, "osm_width", "high")),
    ({"highway": "secondary", "width:carriageway": "9.2"},             (9.2, "osm_carriageway", "high")),
    ({"highway": "tertiary", "est_width": "9"},                        (9.0, "osm_est_width", "medium")),
    ({"highway": "primary", "lanes": "3"},                             (10.5, "lanes", "medium")),
    ({"highway": "tertiary"},                                          (8.0, "class_default", "low")),
    ({"highway": "residential", "width": "7.5", "opsyn_width_m": 11},  (11.0, "manual", "high")),
    ({"highway": "motorway_link"},                                     (14.0, "class_default", "low")),
    ({"highway": "track"},                                             (3.0, "class_default", "low")),
    ({"highway": "construction"},                                      (6.0, "unknown_default", "very_low")),
    ({},                                                               (6.0, "unknown_default", "very_low")),
]


@pytest.mark.parametrize("attrs, expected", F10)
def test_p2_e01_width_hierarchy(attrs, expected):
    w = width_of(attrs)
    assert (w.width_m, w.source, w.confidence) == expected
    assert w.issues == []


def test_p2_e01_lane_width_changes_only_lane_derived_roads():
    before = [width_of(a).width_m for a, _ in F10]
    after = [width_of(a, lane_width=3.0).width_m for a, _ in F10]
    changed = [i for i, (b, a) in enumerate(zip(before, after)) if b != a]
    assert changed == [4] and after[4] == 9.0


def test_bad_values_fall_through_to_the_next_source_and_are_reported():
    w = width_of({"highway": "residential", "width": "1e308", "lanes": "two"})
    assert (w.width_m, w.source) == (6.0, "class_default")
    assert [i.split(":")[0] for i in w.issues] == ["INVALID_WIDTH", "INVALID_LANES"]


@pytest.mark.parametrize("cfg", [
    {"ug_lane_width_m": 1.0}, {"ug_lane_width_m": float("nan")}, {"ug_lane_width_m": "3.5"},
    {"ug_lane_width_m": True}, {"ug_road_edge_setback_m": -1}, {"ug_road_edge_setback_m": 1e9},
    {"ug_width_override_field": ""}, {"ug_width_override_field": "x" * 65}, {"ug_width_override_field": 7},
])
def test_new_settings_are_bounded(cfg):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict(cfg)


def test_new_settings_accept_sane_values():
    cfg = config_from_dict({"ug_lane_width_m": 3, "ug_road_edge_setback_m": 0.5, "ug_width_override_field": "w_m"})
    assert (cfg.ug_lane_width_m, cfg.ug_road_edge_setback_m, cfg.ug_width_override_field) == (3.0, 0.5, "w_m")


def test_underground_run_reports_road_widths():
    roads = copy.deepcopy(ROADS)
    for i, feature in enumerate(roads["features"]):
        feature["properties"]["highway"] = "residential" if i < 4 else "tertiary"
    roads["features"][0]["properties"]["width"] = "1e308"
    roads["features"][5]["properties"]["lanes"] = "2"
    layers, _crs = build_input_layers({"road": roads, "homepass": {"type": "FeatureCollection", "features": HOMES}})
    result = run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers",
                                                       "deployment_type": "underground"}), layers=layers)
    rows = layer_to_rows(result.output_layers["ug_road_widths"])
    assert len(rows) == 8
    by_source = sorted((r["Width_Source"], r["Width_m"]) for r in rows)
    assert by_source == sorted([("class_default", 6.0)] * 4 + [("class_default", 8.0)] * 3 + [("lanes", 7.0)])
    flagged = [r for r in rows if r["Issues"]]
    assert len(flagged) == 1 and flagged[0]["Issues"].startswith("INVALID_WIDTH")
    findings = [r["message"] for r in layer_to_rows(result.output_layers["validation_results"])]
    assert any("ROAD-WIDTH" in m and "INVALID_WIDTH" in m for m in findings)
