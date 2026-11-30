# ============================================================
# OPSYN — tests/unit/test_ug_phase4_allocation.py
# Underground plan Phase 4: customer allocation on corridors (no database).
#   INT-07   the new unit_of hooks in generate_fats / _rebalance_fats_for_capacity: a constant unit is
#            exactly today's aerial design (and aerial itself passes none: test_aerial_golden_baseline.py)
#   P4-E01   drops never cross a road (drop lines over the road polygons), every FAT serves one corridor
#   P4-E02   FAT sizes 7-8 except recorded exceptions; drops <= 150 m measured along their route
#   P4-E03   an isolated corridor gets an under-filled FAT with CONTROLLED_UNDERUTILIZATION, reason, spare ports
#   P4-E04   reaching the minimum is never done with a crossing
#   P4-E06   single and dual PON both design underground
#   P4-E08   served + listed-unserved = total
#   §9.2     FDTs and FATs are hosted in chambers on corridors: existing reused first; strict mode adds none
# ============================================================
import math

import pytest
from shapely.geometry import LineString

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine import pipeline
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.strategies import underground as U
from app.modules.fttx_designer.engine.survey import read_survey, survey_to_geojson
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_geojson, layer_to_rows
from tests.unit import test_aerial_golden_baseline as golden
from tests.unit.test_engine_dense_grid_regression import CUSTOMERS, HOMES, ROADS
from tests.unit.test_ug_phase1_survey import kml

X0, Y0 = 3.37, 6.61
DEG = 0.00009                                   # about 10 m


def street_fixture(north, south):
    """F12-like: one 300 m street with ``north`` homes on one side and ``south`` on the other."""
    road = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"name": "Lone Street"},
         "geometry": {"type": "LineString", "coordinates": [[X0, Y0], [X0 + 0.0027, Y0]]}}]}
    homes = [{"type": "Feature", "properties": {"customers": 1},
              "geometry": {"type": "Point", "coordinates": [round(X0 + 0.0003 + k * 0.00018, 7), round(Y0 + side * DEG, 7)]}}
             for side, n in ((1, north), (-1, south)) for k in range(n)]
    return road, homes


def run(road=ROADS, homes=HOMES, survey=None, **extra):
    inputs = {"road": road, "homepass": {"type": "FeatureCollection", "features": homes}}
    if survey:
        inputs["survey"] = survey_to_geojson(read_survey(kml(survey)))
    layers, _crs = build_input_layers(inputs)
    config = {"coverage_pct": 100, "homepass_field_name": "customers", "deployment_type": "underground", **extra}
    return run_fttx_design(config=config_from_dict(config), layers=layers)


def rows(result, key):
    return layer_to_rows(result.output_layers[key])


def codes(result):
    return [r["Code"] for r in rows(result, "ug_survey_issues")]


@pytest.fixture(scope="module")
def grid():
    return run()


# ── INT-07: the hooks are inert when every customer is one unit ─────────────────────────────────


def test_int07_a_constant_unit_reproduces_the_aerial_design(monkeypatch):
    plain = golden.canonical(golden.stored_output(golden._run({})))
    real_generate, real_rebalance = pipeline.generate_fats, pipeline._rebalance_fats_for_capacity
    monkeypatch.setattr(pipeline, "generate_fats", lambda *a, **k: real_generate(*a, **{**k, "unit_of": lambda hp: 0}))
    monkeypatch.setattr(pipeline, "_rebalance_fats_for_capacity",
                        lambda *a, **k: real_rebalance(*a, **{**k, "unit_of": lambda hp: 0}))
    # A constant unit changes one thing by design: a FAT left below minimum is a controlled
    # under-utilisation instead of the single global exception. The dense grid has none left, so the
    # stored design must be identical.
    assert golden.canonical(golden.stored_output(golden._run({}))) == plain


def test_aerial_runs_have_no_allocation_layers():
    result = golden._run({})
    assert not any(key.startswith("ug_") for key in result.output_layers)


# ── P4-E01 / E02 / E08 on the dense grid ────────────────────────────────────────────────────────


def test_p4_e01_no_drop_crosses_a_road(grid):
    drops = rows(grid, "ug_drop_checks")
    assert len(drops) == CUSTOMERS
    assert [d for d in drops if d["Crosses_Road"]] == []
    assert "DROP_ROAD_CROSSING" not in codes(grid)
    # every FAT serves one corridor: its own
    assert all(d["FAT_Corridor"] == d["Customer_Corridor"] for d in drops)


def features(result, key):
    return list(result.output_layers[key].getFeatures())          # geometries in the run's metric CRS


def test_p4_e01_measured_on_the_road_polygons(grid):
    # Independently of the engine's flag: rebuild each road polygon from its centreline and measured width,
    # and measure every drop over them. A homepass that itself lies on the surface is reported as such
    # (HOMEPASS_ON_ROAD_SURFACE); its last leg in is the only part allowed over a road.
    from shapely.ops import unary_union
    surface = unary_union([f.geometry()._geom.buffer(f.attribute("Width_m") / 2.0)
                           for f in features(grid, "ug_road_widths")])
    on_surface = {r["Message"].split(" ")[0] for r in rows(grid, "ug_survey_issues")
                  if r["Code"] == "HOMEPASS_ON_ROAD_SURFACE"}
    for f in features(grid, "ug_drop_checks"):
        line = f.geometry()._geom
        if f.attribute("Customer") in on_surface:
            line = LineString(line.coords[:-1])
        assert line.intersection(surface).length <= U.DROP_CROSSING_TOLERANCE_M, f.attribute("Customer")


def test_p4_e02_fat_sizes_and_routed_drop_lengths(grid):
    hosting = [r for r in rows(grid, "ug_device_hosting") if r["Device_Type"] == "FAT"]
    for fat in hosting:
        assert fat["Customers"] <= 8
        assert fat["Customers"] >= 7 or fat["Underutilised_Reason"], fat
    drops = rows(grid, "ug_drop_checks")
    assert max(d["Length"] for d in drops) <= 151.0
    assert "DROP_TOO_LONG" not in codes(grid)


def test_p4_e08_every_customer_served_or_listed(grid):
    hosting = [r for r in rows(grid, "ug_device_hosting") if r["Device_Type"] == "FAT"]
    assert sum(r["Customers"] for r in hosting) == CUSTOMERS
    assert "CUSTOMERS_UNSERVED" not in codes(grid)


# ── §9.2 hosting ────────────────────────────────────────────────────────────────────────────────


def test_every_device_is_hosted_on_a_corridor_chamber(grid):
    hosting = rows(grid, "ug_device_hosting")
    assert {r["Device_Type"] for r in hosting} == {"FDT", "FAT", "CLOSURE"}
    assert all(r["Chamber"] for r in hosting)
    hosted = {}
    for r in hosting:
        hosted[r["Chamber"]] = hosted.get(r["Chamber"], 0) + 1
    chambers = {r["HH_ID"]: r for r in rows(grid, "ug_handholes")}
    for code, n in hosted.items():
        assert chambers[code]["Hosted"] == n          # explicit hosting, not a position match
    # hosting points lie on their corridor, off the road
    corridors = {f.attribute("Corridor_ID"): f.geometry()._geom for f in features(grid, "ug_corridors")}
    for f in features(grid, "ug_device_hosting"):
        assert corridors[f.attribute("Corridor_ID")].distance(f.geometry()._geom) < 0.01, f.attribute("Device")


def test_an_existing_chamber_with_room_is_reused():
    road, homes = street_fixture(8, 8)
    first = run(road, homes)
    fat = next(f for f in layer_to_geojson(first.output_layers["ug_device_hosting"])["features"]
               if f["properties"]["Device_Type"] == "FAT")
    lon, lat = fat["geometry"]["coordinates"]
    second = run(road, homes, survey=[("HH-R01-L-001", "SIZE=LARGE WAYS=4", (lon, lat))])
    reused = [r for r in rows(second, "ug_device_hosting") if r["Chamber"] == "HH-R01-L-001"]
    assert reused and all(r["Reused"] for r in reused)
    surveyed = next(r for r in rows(second, "ug_handholes") if r["HH_ID"] == "HH-R01-L-001")
    assert surveyed["Hosted"] == len(reused)


def test_strict_mode_with_a_survey_proposes_no_chambers_for_devices():
    road, homes = street_fixture(8, 8)
    far = (round(X0 + 0.0026, 7), round(Y0 + 0.00004, 7))
    result = run(road, homes, survey=[("HH-R01-L-001", "SIZE=MEDIUM WAYS=4", far)], ug_routing_mode="strict")
    assert all(r["Status"] == "existing" for r in rows(result, "ug_handholes"))
    assert "DEVICE_UNHOSTED" in codes(result)


# ── P4-E03 / E04: an isolated corridor ──────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def lone_street():
    return run(*street_fixture(8, 3))


def test_p4_e03_isolated_corridor_is_a_controlled_underutilisation(lone_street):
    fats = sorted((r for r in rows(lone_street, "ug_device_hosting") if r["Device_Type"] == "FAT"),
                  key=lambda r: r["Customers"])
    assert [r["Customers"] for r in fats] == [3, 8]
    small = fats[0]
    assert small["Spare_Ports"] == 5
    assert "corridor" in small["Underutilised_Reason"] and "road" in small["Underutilised_Reason"]
    assert codes(lone_street).count("CONTROLLED_UNDERUTILIZATION") == 1


def test_p4_e04_the_minimum_is_not_reached_by_crossing(lone_street):
    drops = rows(lone_street, "ug_drop_checks")
    assert len(drops) == 11
    assert [d for d in drops if d["Crosses_Road"]] == []
    by_fat = {}
    for d in drops:
        by_fat.setdefault(d["FAT"], set()).add(d["Customer_Corridor"])
    assert all(len(units) == 1 for units in by_fat.values())       # no FAT serves both sides
    assert len({next(iter(u)) for u in by_fat.values()}) == 2


# ── P4-E06: single and dual PON ─────────────────────────────────────────────────────────────────


def test_p4_e06_dual_pon_designs_underground_without_crossings():
    result = run(pon_architecture="dual_pon")
    drops = rows(result, "ug_drop_checks")
    assert len(drops) == CUSTOMERS and not any(d["Crosses_Road"] for d in drops)
    assert len(rows(result, "fdt")) <= len(rows(run(), "fdt"))


# ── the placement rule ──────────────────────────────────────────────────────────────────────────


def test_minimax_position_balances_the_longest_drop_on_a_line():
    from shapely.geometry import Point
    line = LineString([(0, 0), (100, 0)])
    customers = [Point(10, 5), Point(60, 5), Point(90, 15)]
    t = U._minimax_position(line, 0.0, customers)
    # longest drops: 10 -> t - 10 + 5, 90 -> 90 - t + 15; balanced at t = 55
    assert math.isclose(t, 55.0, abs_tol=1e-6)


def test_minimax_position_goes_round_a_closed_corridor():
    from shapely.geometry import Point
    ring = LineString([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)])
    customers = [Point(5, -2), Point(-2, 5)]                  # either side of the ring's start
    t = U._minimax_position(ring, 200.0, customers)
    assert min(t, ring.length - t) < 6                         # near the start, not half way round


def test_minimax_position_without_customers_keeps_the_device_where_it_is():
    assert U._minimax_position(LineString([(0, 0), (10, 0)]), 4.0, []) == 4.0


def test_host_position_keeps_drops_local_across_winding_corridor_legs():
    from shapely.geometry import Point

    corridor = LineString([(0, 0), (0, 400), (20, 400), (20, 0)])
    customers = [Point(0, 5), Point(20, 5)]
    current = Point(0, 5)
    old_position = corridor.interpolate(U._minimax_position(corridor, corridor.project(current), customers))
    assert max(p.distance(old_position) for p in customers) > 151

    position = U._host_position(corridor, current, customers, 151)
    assert corridor.distance(position) == 0
    assert max(p.distance(position) for p in customers) == pytest.approx(20)
