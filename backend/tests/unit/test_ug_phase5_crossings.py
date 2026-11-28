# ============================================================
# OPSYN — tests/unit/test_ug_phase5_crossings.py
# Underground plan Phase 5, slice 3: crossings and installation (no database).
#   P5-E08   NO_CROSS is honoured; a motorway is never crossed unless config allows it; road class weighs a
#            crossing; a new crossing is always proposed
#   P5-E09   direct burial only when configured, never chosen by the engine
#   P5-E10   existing mode with full surveyed ducts -> CAPACITY_CONSTRAINT (and the customers unserved)
#   P5-S01   a corridor network over the node cap fails cleanly with UG_NETWORK_TOO_LARGE
#   P5-S03   "CONFIRMED" on a placemark named like a generated chamber ID upgrades nothing
#   reuse    an offset survey (chambers metres off the corridor) still gets no parallel new duct
#   config   the new settings refuse bad values
# ============================================================
import pytest
from shapely.geometry import LineString

from app.modules.fttx_designer.config_io import InvalidFttxConfigError, config_from_dict
from app.modules.fttx_designer.engine.errors import ValidationError
from app.modules.fttx_designer.engine.roads import corridor_graph
from app.modules.fttx_designer.engine.roads.corridor_graph import CorridorGraph, crossing_reach
from app.modules.fttx_designer.engine.roads.corridors import build_corridors
from app.modules.fttx_designer.geojson_io import layer_to_rows
from tests.unit.test_ug_phase4_allocation import X0, Y0, run, street_fixture
from tests.unit.test_ug_phase5_modes import SURVEY

OFFSET = 4.0


@pytest.fixture()
def street():
    return build_corridors([(1, LineString([(0, 0), (300, 0)]), 6.0)], 1.0)


def graph(network, anchors, cls, **kw):
    return CorridorGraph(network, anchors, reach_m=crossing_reach([6.0], 1.0),
                         roads=[(LineString([(0, 0), (300, 0)]), cls)], **kw)


# ── P5-E08: road classes and NO_CROSS ──────────────────────────────────────────────────────────


def test_p5_e08_a_motorway_is_not_crossed():
    net = build_corridors([(1, LineString([(0, 0), (300, 0)]), 6.0)], 1.0)
    assert graph(net, [(50, OFFSET), (200, -OFFSET)], "motorway").route((50, OFFSET), (200, -OFFSET)) is None


def test_p5_e08_unless_config_allows_it(street):
    g = graph(street, [(50, OFFSET), (200, -OFFSET)], "motorway", refused_classes=())
    route = g.route((50, OFFSET), (200, -OFFSET))
    assert len(route.crossings) == 1 and route.crossings[0].road_classes == ("motorway",)


@pytest.mark.parametrize("cls,factor", [("primary", 2.0), ("secondary", 1.5), ("trunk", 3.0), ("residential", 1.0)])
def test_road_class_weighs_a_new_crossing(street, cls, factor):
    g = graph(street, [(50, OFFSET), (200, -OFFSET)], cls)
    crossing = g.route((50, OFFSET), (200, -OFFSET)).crossings[0]
    assert crossing.factor == factor
    assert g.cost(crossing) == pytest.approx(crossing.length)        # used once: shared at plain length
    fresh = graph(street, [(50, OFFSET), (200, -OFFSET)], cls)
    edge = next(e for v in fresh.adj.values() for e in v if e.kind == "crossing")
    assert fresh.cost(edge) == pytest.approx(edge.length + corridor_graph.CROSSING_PENALTY_M * edge.factor)


def test_p5_e08_no_cross_chambers_keep_crossings_away():
    road, homes = street_fixture(12, 8)
    flagged = [(name, desc + " NO_CROSS", pos) for name, desc, pos in SURVEY]
    result = run(road, homes, survey=flagged, ug_design_mode="expansion")
    chambers = [f.geometry()._geom for f in result.output_layers["ug_handholes"].getFeatures()
                if f.attribute("Status") == "existing"]
    crossings = [f for f in result.output_layers["ug_duct_routes"].getFeatures() if f.attribute("Crossing")]
    assert crossings                                                  # the south side still gets served
    for f in crossings:
        assert min(f.geometry()._geom.distance(c) for c in chambers) >= 10.0 - 0.05, f.attribute("Route_ID")
        assert f.attribute("Status") == "proposed"


# ── P5-E09 / §11.4: methods ────────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def street_run():
    return run(*street_fixture(12, 8))


def test_p5_e09_the_default_is_duct_and_crossings_are_hdd(street_run):
    ducts = [r for r in layer_to_rows(street_run.output_layers["ug_duct_routes"]) if r["Status"] == "proposed"]
    assert ducts and {r["Installation_Method"] for r in ducts if not r["Crossing"]} == {"duct"}
    assert {r["Installation_Method"] for r in ducts if r["Crossing"]} == {"hdd"}


def test_p5_e09_direct_burial_and_open_cut_only_when_configured():
    result = run(*street_fixture(12, 8), ug_installation_method="direct_buried", ug_crossing_method="open_cut")
    ducts = [r for r in layer_to_rows(result.output_layers["ug_duct_routes"]) if r["Status"] == "proposed"]
    assert {r["Installation_Method"] for r in ducts if not r["Crossing"]} == {"direct_buried"}
    assert {r["Installation_Method"] for r in ducts if r["Crossing"]} == {"open_cut"}


# ── P5-E10: capacity in existing mode ──────────────────────────────────────────────────────────


def test_p5_e10_full_surveyed_ducts_are_a_capacity_constraint():
    road, homes = street_fixture(12, 8)
    full = [(name, desc.replace("WAYS=4", "WAYS=1"), pos) for name, desc, pos in SURVEY]   # 1 way, 1 reserved
    result = run(road, homes, survey=full, ug_design_mode="existing")
    codes = [r["Code"] for r in layer_to_rows(result.output_layers["ug_survey_issues"])]
    assert "CAPACITY_CONSTRAINT" in codes and "NO_EXISTING_INFRASTRUCTURE" in codes
    assert {r["Status"] for r in layer_to_rows(result.output_layers["ug_duct_routes"])} <= {"existing"}


# ── P5-S01 / P5-S03 ────────────────────────────────────────────────────────────────────────────


def test_p5_s01_an_oversized_network_fails_cleanly(monkeypatch):
    monkeypatch.setattr(corridor_graph, "MAX_GRAPH_NODES", 10)
    with pytest.raises(ValidationError, match="UG_NETWORK_TOO_LARGE"):
        run(*street_fixture(8, 8))


def test_p5_s03_confirmed_on_a_generated_id_upgrades_nothing():
    road, homes = street_fixture(12, 8)
    # a generated ID from a run with the same survey (they are numbered after the surveyed chambers)
    first = run(road, homes, survey=SURVEY)
    generated = sorted(r["HH_ID"] for r in layer_to_rows(first.output_layers["ug_handholes"])
                       if r["Status"] == "proposed")[0]
    import math
    pos = (round(X0 + 30 / (111_320.0 * math.cos(math.radians(Y0))), 9), round(Y0 + 4 / 110_574.0, 9))
    result = run(road, homes, survey=SURVEY + [(generated, "CONFIRMED WAYS=8", pos)])
    rows = {r["HH_ID"]: r for r in layer_to_rows(result.output_layers["ug_handholes"])}
    assert generated in rows and rows[generated]["Status"] == "proposed"    # still the engine's own, proposed
    assert {r["HH_ID"] for r in rows.values() if r["Status"] == "existing"} == {n for n, _d, _p in SURVEY}
    assert "INVALID_NAMING" in [r["Code"] for r in layer_to_rows(result.output_layers["ug_survey_issues"])]


# ── reuse with an offset survey ────────────────────────────────────────────────────────────────


def test_an_offset_survey_still_gets_no_parallel_new_duct():
    # chambers 6 m north of the corridor (inside the block), still associated (< 10 m)
    offset = [(name, desc, (pos[0], round(pos[1] + 6 / 110_574.0, 9))) for name, desc, pos in SURVEY]
    result = run(*street_fixture(12, 8), survey=offset, ug_design_mode="expansion")
    corridor_stretch = []
    for f in result.output_layers["ug_duct_routes"].getFeatures():
        if f.attribute("Status") == "existing" and f.attribute("Design_Cables"):
            corridor_stretch.append(f)
    assert corridor_stretch                                           # the offset survey is reused
    north = [f.geometry()._geom for f in result.output_layers["ug_corridors"].getFeatures()
             if f.geometry()._geom.centroid.y > min(g.geometry()._geom.centroid.y
                                                   for g in result.output_layers["ug_corridors"].getFeatures())]
    for f in result.output_layers["ug_duct_routes"].getFeatures():
        if f.attribute("Status") != "proposed" or f.attribute("Crossing"):
            continue
        along_north = sum(f.geometry()._geom.intersection(n.buffer(0.5)).length for n in north)
        assert along_north < 15.0, (f.attribute("Route_ID"), along_north)  # only short legs to a chamber


# ── config ─────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("key,bad", [
    ("ug_installation_method", "trench"), ("ug_installation_method", ""), ("ug_crossing_method", "jack"),
    ("ug_crossing_method", None), ("ug_allow_motorway_crossing", "yes"), ("ug_allow_motorway_crossing", 1),
])
def test_bad_crossing_settings_are_refused(key, bad):
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({key: bad})


def test_good_crossing_settings_are_kept():
    c = config_from_dict({"ug_installation_method": "blown", "ug_crossing_method": "open_cut",
                          "ug_allow_motorway_crossing": True})
    assert (c.ug_installation_method, c.ug_crossing_method, c.ug_allow_motorway_crossing) == ("blown", "open_cut", True)
