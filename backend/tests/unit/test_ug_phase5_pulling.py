# ============================================================
# OPSYN — tests/unit/test_ug_phase5_pulling.py
# Underground plan Phase 5, first slice: pulling limits and duct sizing (no database).
#   P5-E04   a 400 m straight duct gets intermediate chambers, every section <= 150 m
#   P5-E05   bends of 50 + 60 + 80 deg (190) between chambers -> EXCESSIVE_CUMULATIVE_BEND, a chamber at the
#            bend, each section <= 180 deg
#   P5-E06   5 cables with a 25 % reserve -> the smallest duct that fits (8-way), never 4-way; blocked ways
#            are never spare
#   P5-S02   the new settings reject 0, negative, NaN, absurd and wrong-type values
#   run      on the dense grid every proposed duct section is within both limits; surveyed ducts unchanged
# ============================================================
import math

import pytest

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.civil import (
    DEFAULT_DUCTS, DuctType, PullingLimits, bends, duct_capacity, plan_sections, point_at, size_duct, split_path,
)
from app.modules.fttx_designer.engine.civil.pulling import _deflection
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS


def length(coords):
    return sum(math.dist(p, q) for p, q in zip(coords, coords[1:]))


def turned(start, headings_and_lengths):
    """A path from ``start``: each (heading in degrees, metres) leg in turn."""
    pts = [start]
    for heading, metres in headings_and_lengths:
        x, y = pts[-1]
        pts.append((x + metres * math.cos(math.radians(heading)), y + metres * math.sin(math.radians(heading))))
    return pts


# ── P5-E04 ─────────────────────────────────────────────────────────────────────────────────────


def test_p5_e04_a_400_m_straight_duct_is_split_into_sections_within_150_m():
    path = [(0.0, 0.0), (400.0, 0.0)]
    plan = plan_sections(path)
    assert len(plan.breaks) == 2                                   # ceil(400 / 150) = 3 sections
    pieces = split_path(path, plan.breaks)
    assert [round(length(p), 6) for p in pieces] == [round(400 / 3, 6)] * 3
    assert [c for c, _m, _at in plan.issues] == ["SECTION_TOO_LONG"]


def test_a_section_at_exactly_the_maximum_is_not_split():
    assert plan_sections([(0.0, 0.0), (150.0, 0.0)]).breaks == []


# ── P5-E05 ─────────────────────────────────────────────────────────────────────────────────────


def test_p5_e05_cumulative_bend_over_180_gets_a_chamber_at_the_bend():
    # 40 m legs, turning 50, then 60, then 80 deg: 190 deg in all, 160 m long (no length split)
    path = turned((0.0, 0.0), [(0, 40), (50, 40), (110, 40), (190, 40)])
    plan = plan_sections(path)
    assert [round(d) for _a, d in plan.bends] == [50, 60, 80]
    assert [c for c, _m, _at in plan.issues] == ["EXCESSIVE_CUMULATIVE_BEND"]
    assert plan.breaks == [pytest.approx(120.0)]                   # at the 80 deg bend
    for piece in split_path(path, plan.breaks):
        assert sum(d for _a, d in bends(piece)) <= 180.0


def test_a_rounded_corner_drawn_in_short_segments_is_one_bend():
    # a 90 deg corner as 8 segments of 1 m: one bend of 90, not eight of 11.25
    arc = [(0.0, 0.0), (20.0, 0.0)]
    heading = 0.0
    for _ in range(8):
        heading += 11.25
        x, y = arc[-1]
        arc.append((x + math.cos(math.radians(heading)), y + math.sin(math.radians(heading))))
    arc.append((arc[-1][0], arc[-1][1] + 20.0))
    found = bends(arc)
    assert len(found) == 1 and found[0][1] == pytest.approx(90.0)


def test_deflection_is_the_change_of_direction():
    assert _deflection((0, 0), (1, 0), (2, 0)) == pytest.approx(0.0)
    assert _deflection((0, 0), (1, 0), (1, 1)) == pytest.approx(90.0)
    assert _deflection((0, 0), (1, 0), (0, 0.0001)) == pytest.approx(180.0, abs=0.01)


def test_stricter_limits_are_honoured():
    path = [(0.0, 0.0), (100.0, 0.0)]
    assert len(plan_sections(path, PullingLimits(max_section_m=40.0)).breaks) == 2


def test_split_path_and_point_at_agree():
    path = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)]
    pieces = split_path(path, [50.0, 150.0])
    assert [p[-1] for p in pieces[:-1]] == [point_at(path, 50.0), point_at(path, 150.0)]
    assert pieces[1] == [(50.0, 0.0), (100.0, 0.0), (100.0, 50.0)]


# ── P5-E06 ─────────────────────────────────────────────────────────────────────────────────────


def test_p5_e06_five_cables_need_an_8_way_duct():
    chosen = size_duct(5, DEFAULT_DUCTS, 25)
    assert chosen is not None and chosen.ways == 8                 # 6-way leaves 4 usable after the 2 reserved
    assert size_duct(3, DEFAULT_DUCTS, 25).ways == 4               # 4-way: 1 reserved, 3 usable
    assert size_duct(0, DEFAULT_DUCTS, 25).ways == 1


def test_no_catalogue_duct_is_big_enough():
    assert size_duct(20, DEFAULT_DUCTS, 25) is None                # 12-way: 3 reserved, 9 usable
    with pytest.raises(ValueError):
        size_duct(-1, DEFAULT_DUCTS)


def test_ties_go_to_the_smaller_duct():
    a = DuctType("BIG", "HDPE", 90, 110, 4)
    b = DuctType("SLIM", "HDPE", 40, 50, 4)
    assert size_duct(2, [a, b]).code == "SLIM"


def test_blocked_ways_are_never_spare():
    assert duct_capacity(8, 2, 3, 25)["usable_new"] == 1           # 8 - 2 - 3 = 3 available, 2 reserved


# ── P5-S02 ─────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("key,bad", [
    ("ug_max_section_m", 0), ("ug_max_section_m", -5), ("ug_max_section_m", float("nan")),
    ("ug_max_section_m", 1e9), ("ug_max_section_m", "150"), ("ug_max_section_m", True),
    ("ug_significant_bend_deg", 0), ("ug_significant_bend_deg", 180),
    ("ug_max_cumulative_bend_deg", 0), ("ug_max_cumulative_bend_deg", float("inf")),
    ("ug_spacing_m", 0), ("ug_spacing_m", -80),
    ("ug_spare_capacity_pct", -1), ("ug_spare_capacity_pct", 95), ("ug_spare_capacity_pct", 25.5),
    ("ug_duct_ways", 0), ("ug_duct_ways", 1000), ("ug_duct_ways", "4"),
])
def test_p5_s02_bad_settings_are_refused(key, bad):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({key: bad})


def test_p5_s02_good_settings_are_kept():
    config = config_from_dict({"ug_max_section_m": 120, "ug_significant_bend_deg": 30,
                               "ug_max_cumulative_bend_deg": 270, "ug_spacing_m": 60,
                               "ug_spare_capacity_pct": 30, "ug_duct_ways": 8})
    assert (config.ug_max_section_m, config.ug_spare_capacity_pct, config.ug_duct_ways) == (120.0, 30, 8)
    assert isinstance(config.ug_duct_ways, int)


# ── in a run ───────────────────────────────────────────────────────────────────────────────────


def _run(**extra):
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES}})
    return run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers",
                                                     "deployment_type": "underground", **extra}), layers=layers)


@pytest.fixture(scope="module")
def strict_limits():
    return _run(ug_max_section_m=60)


def test_every_proposed_section_is_within_the_limits(strict_limits):
    for f in strict_limits.output_layers["ug_duct_routes"].getFeatures():
        if f.attribute("Status") == "existing":
            continue
        coords = list(f.geometry()._geom.coords)
        assert length(coords) <= 60.0 + 1e-6, f.attribute("Route_ID")
        assert sum(d for _a, d in bends(coords)) <= 180.0 + 1e-6, f.attribute("Route_ID")


def test_pulling_chambers_are_proposed_and_join_their_sections(strict_limits):
    chambers = {r["HH_ID"]: r for r in layer_to_rows(strict_limits.output_layers["ug_handholes"])}
    pulling = {code for code, r in chambers.items() if r["Remarks"] == "pulling chamber"}
    assert pulling and all(chambers[c]["Status"] == "proposed" for c in pulling)
    ducts = layer_to_rows(strict_limits.output_layers["ug_duct_routes"])
    ends = {d["Start_Node"] for d in ducts} | {d["End_Node"] for d in ducts}
    assert pulling <= ends
    boq = {r["street_name"].split(":")[0]: r["street_name"] for r in layer_to_rows(strict_limits.output_layers["boq"])
           if r["level_type"] == "UNDERGROUND"}
    proposed = sum(1 for r in chambers.values() if r["Status"] == "proposed")
    assert boq["Proposed Handholes"] == f"Proposed Handholes: {proposed} no."


def test_default_limits_change_less_than_strict_ones(strict_limits):
    default = _run()
    count = lambda result: sum(1 for r in layer_to_rows(result.output_layers["ug_handholes"])   # noqa: E731
                               if r["Remarks"] == "pulling chamber")
    assert count(default) < count(strict_limits)
