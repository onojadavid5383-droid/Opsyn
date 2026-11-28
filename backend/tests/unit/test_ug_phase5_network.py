# ============================================================
# OPSYN — tests/unit/test_ug_phase5_network.py
# Underground plan Phase 5, slice 2: the corridor duct network (no database).
#   graph    routes stay on a corridor; a road is crossed only by a crossing edge; crossings are shared once
#            built (§11.2 consolidate) and avoided when the same-side detour is short; NO_CROSS lines are honoured
#   P5-E07   every road crossing in the duct network carries network cables only (FDT->FAT, FAT->FAT,
#            closure->FDT); drops never cross (P4)
#   P5-E06   in a run each duct section is sized for its cables with the 25 % reserve
#   run      ducts run on corridors, off the road surface, between chambers; crossings are proposed and counted in
#            the BOQ; strict mode with a survey builds no proposed ducts
# ============================================================
import math

import pytest
from shapely.geometry import LineString, Point

from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.civil import reserved_ways
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.roads.corridor_graph import CorridorGraph, crossing_reach
from app.modules.fttx_designer.engine.roads.corridors import build_corridors
from app.modules.fttx_designer.engine.survey import read_survey, survey_to_geojson
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_rows
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS
from tests.unit.test_ug_phase1_survey import kml

WIDTH, SETBACK = 6.0, 1.0
OFFSET = WIDTH / 2 + SETBACK                    # corridors at y = +4 and y = -4


@pytest.fixture(scope="module")
def street():
    """One 300 m street along y = 0: a north corridor and a south corridor."""
    return build_corridors([(1, LineString([(0, 0), (300, 0)]), WIDTH)], SETBACK)


def graph(network, anchors=(), **kw):
    return CorridorGraph(network, anchors, reach_m=crossing_reach([WIDTH], SETBACK), **kw)


def test_one_street_has_a_corridor_each_side(street):
    ys = sorted(round(c.geometry.centroid.y) for c in street.corridors)
    assert ys == [-4, 4]


def test_a_route_on_one_side_stays_on_its_corridor(street):
    g = graph(street, [(50, OFFSET), (200, OFFSET)])
    route = g.route((50, OFFSET), (200, OFFSET))
    assert route.crossings == [] and route.length == pytest.approx(150.0, abs=0.01)
    assert LineString(route.coords()).intersection(street.surface).length == pytest.approx(0.0, abs=1e-6)


def test_a_route_to_the_other_side_crosses_once_straight_across(street):
    g = graph(street, [(50, OFFSET), (200, -OFFSET)])
    route = g.route((50, OFFSET), (200, -OFFSET))
    assert len(route.crossings) == 1
    crossing = route.crossings[0]
    assert crossing.length == pytest.approx(2 * OFFSET, abs=0.01)         # perpendicular, from a node
    # apart from the crossing itself, nothing runs over the road
    beside = [e for e in route.edges if e.kind == "corridor"]
    assert all(LineString(e.coords).intersection(street.surface).length < 1e-6 for e in beside)
    assert route.length == pytest.approx(150 + 2 * OFFSET, abs=1.0)


def test_crossings_are_shared_once_built(street):
    g = graph(street, [(50, OFFSET), (52, -OFFSET), (60, OFFSET), (58, -OFFSET)])
    first = g.route((50, OFFSET), (52, -OFFSET))
    second = g.route((60, OFFSET), (58, -OFFSET))
    assert len(first.crossings) == len(second.crossings) == 1
    # the second cable walks to the first crossing (a few metres) rather than pay for a new one
    assert second.crossings[0].id == first.crossings[0].id
    assert len(g.used_crossings) == 1


def test_no_cross_lines_are_honoured(street):
    blocked = [LineString([(0, 0.5), (300, 0.5)])]                       # NO_CROSS along the whole street
    g = graph(street, [(50, OFFSET), (200, -OFFSET)], no_cross=blocked)
    assert g.route((50, OFFSET), (200, -OFFSET)) is None                   # the only way over is blocked


def test_crossing_reach_is_the_widest_road_plus_setbacks():
    assert crossing_reach([6.0, 10.0], 1.0) == pytest.approx(10.0 + 2.0 + 2.0)


# ── in a run ───────────────────────────────────────────────────────────────────────────────────


def run(survey=None, **extra):
    inputs = {"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES}}
    if survey:
        inputs["survey"] = survey_to_geojson(read_survey(kml(survey)))
    layers, _crs = build_input_layers(inputs)
    return run_fttx_design(config=config_from_dict({"coverage_pct": 100, "homepass_field_name": "customers",
                                                     "deployment_type": "underground", **extra}), layers=layers)


@pytest.fixture(scope="module")
def grid():
    return run()


def surface_of(result):
    from shapely.ops import unary_union
    return unary_union([f.geometry()._geom.buffer(f.attribute("Width_m") / 2.0)
                        for f in result.output_layers["ug_road_widths"].getFeatures()])


def test_every_network_cable_runs_in_ducts(grid):
    chamber = {r["Device"]: r["Chamber"] for r in layer_to_rows(grid.output_layers["ug_device_hosting"])}
    rows = [r for key in ("b2b", "closure_cable") if key in grid.output_layers
            for r in layer_to_rows(grid.output_layers[key]) if r.get("name")]
    # a cable whose two ends share one chamber (a closure in its FDT's chamber) needs no duct
    cables = {r["name"] for r in rows
              if chamber.get(r["start_device"]) != chamber.get(r["end_device"])}
    in_ducts = set()
    for d in layer_to_rows(grid.output_layers["ug_duct_routes"]):
        in_ducts |= set(filter(None, (d["Cables"] or "").split(",")))
    assert cables and cables <= in_ducts
    codes = {r["Code"] for r in layer_to_rows(grid.output_layers["ug_survey_issues"])}
    assert "NO_DUCT_PATH" not in codes and "CAPACITY_CONSTRAINT" not in codes


def test_ducts_beside_the_road_never_run_over_it(grid):
    surface = surface_of(grid)
    for f in grid.output_layers["ug_duct_routes"].getFeatures():
        over = f.geometry()._geom.intersection(surface).length
        if f.attribute("Crossing"):
            assert over > 0                                                # a crossing does cross
        else:
            assert over < 0.5, (f.attribute("Route_ID"), over)


def test_p5_e07_crossings_carry_network_cables_only(grid):
    crossings = [d for d in layer_to_rows(grid.output_layers["ug_duct_routes"]) if d["Crossing"]]
    assert crossings
    for d in crossings:
        names = d["Cables"].split(",")
        assert all(n.startswith(("B2B_", "CLOSURE-")) for n in names), names
        assert d["Status"] == "proposed"
    drops = layer_to_rows(grid.output_layers["ug_drop_checks"])
    assert not any(r["Crosses_Road"] for r in drops)


def test_p5_e06_each_section_is_sized_for_its_cables(grid):
    for d in layer_to_rows(grid.output_layers["ug_duct_routes"]):
        cables = len(d["Cables"].split(",")) if d["Cables"] else 0
        assert d["Occupied"] == cables
        assert d["Number_of_Ways"] - reserved_ways(d["Number_of_Ways"], 25) >= cables, d
        smaller = [w for w in (1, 2, 4, 6, 8, 12) if w < d["Number_of_Ways"]]
        assert all(w - reserved_ways(w, 25) < cables for w in smaller), d   # the smallest that fits


def test_ducts_join_chambers_and_the_boq_counts_crossings(grid):
    chambers = {r["HH_ID"] for r in layer_to_rows(grid.output_layers["ug_handholes"])}
    ducts = layer_to_rows(grid.output_layers["ug_duct_routes"])
    assert all(d["Start_Node"] in chambers and d["End_Node"] in chambers for d in ducts)
    boq = {r["street_name"].split(":")[0]: r["street_name"] for r in layer_to_rows(grid.output_layers["boq"])
           if r["level_type"] == "UNDERGROUND"}
    assert boq["Proposed Road Crossings"] == f"Proposed Road Crossings: {sum(d['Crossing'] for d in ducts)} no."
    by_ways = {}
    for d in ducts:
        by_ways[d["Number_of_Ways"]] = by_ways.get(d["Number_of_Ways"], 0.0) + d["Length"]
    for ways, metres in by_ways.items():
        assert math.isclose(float(boq[f"Duct {ways}-way"].split(": ")[1].split(" ")[0]), round(metres, 2), abs_tol=0.05)


def test_no_chamber_is_placed_in_the_road(grid):
    surface = surface_of(grid)
    for f in grid.output_layers["ug_handholes"].getFeatures():
        assert surface.distance(f.geometry()._geom) > 0.5, f.attribute("HH_ID")


def test_strict_mode_with_a_survey_builds_no_proposed_ducts():
    at = lambda x, y: (round(3.37 + x / 110_600, 9), round(6.611 + y / 110_574, 9))      # noqa: E731
    result = run(survey=[("HH-R01-L-001", "SIZE=MEDIUM WAYS=4", at(20, 4)),
                         ("HH-R01-L-002", "SIZE=MEDIUM WAYS=4", at(40, 4))], ug_routing_mode="strict")
    assert {d["Status"] for d in layer_to_rows(result.output_layers["ug_duct_routes"])} <= {"existing"}
    assert all(r["Status"] == "existing" for r in layer_to_rows(result.output_layers["ug_handholes"]))


def test_routes_never_pass_through_a_block(grid):
    # a duct piece is on a corridor or is a crossing: never a shortcut across a block's interior
    corridors = [f.geometry()._geom for f in grid.output_layers["ug_corridors"].getFeatures()]
    for f in grid.output_layers["ug_duct_routes"].getFeatures():
        if f.attribute("Crossing"):
            continue
        line = f.geometry()._geom
        for x, y in line.coords:
            assert min(c.distance(Point(x, y)) for c in corridors) < 0.01, f.attribute("Route_ID")


def test_network_cables_are_redrawn_along_their_ducts(grid):
    # slice 2b: a box-to-box cable is drawn and measured along its duct path, so it touches the road only where
    # one of its ducts crosses it
    surface = surface_of(grid)
    crossings = {}
    for d in layer_to_rows(grid.output_layers["ug_duct_routes"]):
        if d["Crossing"]:
            for name in d["Cables"].split(","):
                crossings[name] = crossings.get(name, 0) + 1
    hosting = {r["Device"]: r for r in layer_to_rows(grid.output_layers["ug_device_hosting"])}
    for f in grid.output_layers["b2b"].getFeatures():
        line = f.geometry()._geom
        assert abs(f.attribute("cable_length") - line.length) < 0.05, f.attribute("name")
        over = line.intersection(surface).length
        assert over <= 15.0 * crossings.get(f.attribute("name"), 0) + 0.5, (f.attribute("name"), over)
        assert hosting[f.attribute("start_device")]["Chamber"] and hosting[f.attribute("end_device")]["Chamber"]


def test_u53_the_optical_trace_measures_the_cables_as_drawn_in_ducts(monkeypatch):
    from app.modules.fttx_designer.engine import pipeline
    seen = {}
    real = pipeline.build_optical_paths

    def spy(fdts, fats, b2b, *args, **kwargs):
        seen.update({c.name: c.length for c in b2b})
        return real(fdts, fats, b2b, *args, **kwargs)

    monkeypatch.setattr(pipeline, "build_optical_paths", spy)
    result = run()
    drawn = {r["name"]: r["cable_length"] for r in layer_to_rows(result.output_layers["b2b"])}
    assert seen and all(abs(seen[name] - length) < 0.05 for name, length in drawn.items())
