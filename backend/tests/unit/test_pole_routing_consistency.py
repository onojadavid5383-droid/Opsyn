"""Pole-to-pole routing consistency (FTTx design consistency fix, part 3).

Each fixture reproduces a defect seen in the source before the fix:

* a long pole route was silently replaced by a shorter road path that no
  support graph backed, and the cable was still labelled pole-to-pole;
* span densification measured gaps between 12 m proximity envelopes rather
  than between actual supports, so a 72 m span passed a 60 m setting;
* any pole within 12 m counted as support, even on a disconnected street;
* a bend inside one road feature skipped the turn check that the same bend
  split across two road features gets;
* the junction corridor search kept only the shortest path to each node, so
  an unsupported shortcut hid a longer supported alternative.
"""
from types import SimpleNamespace

import pytest

from app.modules.fttx_designer.engine.cable_routing import CableRouter
from app.modules.fttx_designer.engine.domain import PoleStructure, RoadSegment
from app.modules.fttx_designer.engine.geometry_compat import (
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsPointXY,
)
from app.modules.fttx_designer.engine.pole_routing import build_pole_graph
from app.modules.fttx_designer.engine.spatial_utils import DistanceCalculator
from app.modules.fttx_designer.engine.structures import propose_poles_at_cable_turns


def point(x, y=0.0):
    return QgsPointXY(x, y)


def road(identifier, coords):
    geom = QgsGeometry.fromPolylineXY([point(*xy) for xy in coords])
    return RoadSegment(id=identifier, fid=identifier, geometry=geom, length=geom.length())


def pole(identifier, x, y=0.0, name=""):
    return PoleStructure(id=identifier, geometry=point(x, y), name=name)


def dist():
    return DistanceCalculator(QgsCoordinateReferenceSystem("EPSG:32631"))


def xy(points):
    return [(round(p.x(), 6), round(p.y(), 6)) for p in points]


# ── 1. No silent road substitution ─────────────────────────────────────────

def _router_with_support_graph(poles, roads, road_path):
    """A CableRouter whose road router would offer ``road_path``."""
    router = CableRouter.__new__(CableRouter)
    router.dist_calc = dist()
    router.roads = roads
    router.b2b_routing_mode = "pole_to_pole"
    router._building_shapes, router._building_tree = [], None
    router._road_shapes, router._road_tree = [], None
    router.topology_engine = None
    router.max_device_road_anchor_distance = 15.0
    router._support_edge_paths = {}
    router._support_max_span_m = 60.0
    router.last_support_route_diagnostic = {}
    router.support_component_ids = {}
    router._support_poles, router._support_adjacency = build_pole_graph(
        poles, roads, router.dist_calc, edge_paths=router._support_edge_paths)
    calls = []

    def find_shortest_path_points(*args, **kwargs):
        calls.append((args, kwargs))
        return road_path, road_path.length()

    router.find_shortest_path_points = find_shortest_path_points
    return router, calls


def test_a_shorter_road_path_never_replaces_a_valid_pole_route():
    # U-shaped street, every corner carries a pole: 230 m of supported route
    # between two boxes 30 m apart (ratio 7.7, above the old 2.5 trigger).
    roads = {1: road(1, [(0, 0), (0, 100), (30, 100), (30, 0)])}
    poles = [pole(1, 0, 0, "P1"), pole(2, 0, 50), pole(3, 0, 100), pole(4, 30, 100),
             pole(5, 30, 50), pole(6, 30, 0, "P6")]
    shortcut = QgsGeometry.fromPolylineXY([point(0, 0), point(30, 0)])
    router, _calls = _router_with_support_graph(poles, roads, shortcut)

    geometry, length = router.find_support_path_points(
        point(0, 0), point(30, 0), point(0, 0), point(30, 0), "P1", "P6",
        start_road_id=1, end_road_id=1)

    assert length == pytest.approx(230.0)
    assert (0.0, 100.0) in xy(geometry.asPolyline())
    assert (30.0, 100.0) in xy(geometry.asPolyline())


def test_a_disconnected_support_graph_is_reported_even_when_a_road_path_exists():
    roads = {1: road(1, [(0, 0), (100, 0)]), 2: road(2, [(200, 0), (300, 0)])}
    poles = [pole(1, 10, 0, "P1"), pole(2, 210, 0, "P2")]
    road_path = QgsGeometry.fromPolylineXY([point(10, 0), point(210, 0)])
    router, _calls = _router_with_support_graph(poles, roads, road_path)

    geometry, length = router.find_support_path_points(
        point(10, 0), point(210, 0), point(10, 0), point(210, 0), "P1", "P2")

    assert geometry.isEmpty() and length == 0.0
    assert "disconnected" in router.last_support_route_diagnostic["reason"]


# ── 1b. Pole mode: straight spans between device poles, never over buildings ─

def _polygon(ring):
    from shapely.geometry import Polygon
    return QgsGeometry(Polygon(ring))


def _route(roads, poles, start, end, start_name, end_name, buildings=()):
    router, _ = _router_with_support_graph(poles, roads, QgsGeometry())
    if buildings:
        router.set_building_footprints([_polygon(ring) for ring in buildings])
    by_name = {p.name: p.geometry for p in poles}
    geometry, length = router.find_support_path_points(
        start, end, by_name[start_name], by_name[end_name], start_name, end_name)
    return router, geometry, length


def test_cable_hops_every_pole_on_its_side_and_skips_only_cross_street_zigzags():
    # Poles stand on both sides of a straight street between the FDT's pole
    # and the FAT's pole. The cable hops the poles on its own side; a pole
    # across the street from both neighbours would zig-zag it over the road.
    roads = {1: road(1, [(-10, 0), (130, 0)])}
    poles = [pole(1, 0, 6, "FDT-P"), pole(2, 30, -6), pole(3, 60, 6), pole(4, 90, -6), pole(5, 120, 6, "FAT-P")]
    router, geometry, length = _route(roads, poles, point(1, 7), point(119, 7), "FDT-P", "FAT-P")
    assert xy(geometry.asPolyline()) == [(1, 7), (60, 6), (119, 7)]
    assert length == pytest.approx(geometry.length())
    assert router.last_support_route_diagnostic["support_chain"] == [0, 1, 2, 3, 4]
    assert router.last_support_route_diagnostic["span_poles"] == [0, 2, 4]


def test_consecutive_hops_meet_at_the_device_on_the_middle_pole():
    roads = {1: road(1, [(-10, 0), (100, 0)])}
    poles = [pole(1, 0, 6, "A"), pole(2, 40, 6, "B"), pole(3, 80, 6, "C")]
    device = point(40, 8)
    _, incoming, _ = _route(roads, poles, point(0, 7), device, "A", "B")
    _, outgoing, _ = _route(roads, poles, device, point(80, 7), "B", "C")

    assert xy(incoming.asPolyline()) == [(0, 7), (40, 8)]
    assert xy(outgoing.asPolyline()) == [(40, 8), (80, 7)]


def test_cable_is_carried_by_every_pole_it_passes():
    # One side of the street: no pole is strung past, the corner included.
    roads = {1: road(1, [(-100, 0), (0, 0), (0, 100)])}
    poles = [pole(1, -50, 5, "A"), pole(2, -20, 5), pole(3, -5, 5), pole(4, -5, 30), pole(5, -5, 70, "B")]
    _, geometry, _ = _route(roads, poles, point(-50, 5), point(-5, 70), "A", "B")
    assert xy(geometry.asPolyline()) == [(-50, 5), (-20, 5), (-5, 5), (-5, 30), (-5, 70)]


def test_pole_on_a_curve_is_kept_when_the_straight_span_would_leave_the_street():
    # 39 degree bend: below the corner rule, but the straight span between
    # the end poles would run ~19 m from the road -- through the frontage.
    roads = {1: road(1, [(0, 0), (50, 0), (100, 40)])}
    poles = [pole(1, 0, 5, "A"), pole(2, 50, 5), pole(3, 100, 45, "B")]
    _, geometry, _ = _route(roads, poles, point(0, 5), point(100, 45), "A", "B")
    assert (50.0, 5.0) in xy(geometry.asPolyline())


def test_no_span_crosses_a_building_footprint():
    # A building juts into the pole line between the middle and last pole:
    # neither the long span nor the short one may be strung straight over it.
    roads = {1: road(1, [(-10, 0), (100, 0)])}
    poles = [pole(1, 0, 6, "A"), pole(2, 40, 6), pole(3, 80, 6, "B")]
    building = [(55, 5), (65, 5), (65, 20), (55, 20), (55, 5)]
    _, geometry, _ = _route(roads, poles, point(0, 6), point(80, 6), "A", "B", buildings=[building])
    footprint = _polygon(building)
    assert not geometry.intersects(footprint)
    assert (40.0, 6.0) in xy(geometry.asPolyline())


def test_without_buildings_in_the_way_the_cable_still_hops_the_middle_pole():
    roads = {1: road(1, [(-10, 0), (100, 0)])}
    poles = [pole(1, 0, 6, "A"), pole(2, 40, 6), pole(3, 80, 6, "B")]
    _, geometry, _ = _route(roads, poles, point(0, 6), point(80, 6), "A", "B")
    assert xy(geometry.asPolyline()) == [(0, 6), (40, 6), (80, 6)]


# ── 2. Span densification measures real support-to-support spans ───────────

def _hop(route_points, roads, poles, max_span_m):
    start, end = route_points[0], route_points[-1]
    fat = SimpleNamespace(name="FAT-01A-01", from_device="FDT-01", to_device="", wing="A", geometry=end,
                          snapped_geometry=end, offset_geometry=None, road_id=1)
    fdt = SimpleNamespace(name="FDT-01", primary_road_id=1, geometry=start, snapped_geometry=start, fats=[fat])
    path = QgsGeometry.fromPolylineXY(route_points)
    router = SimpleNamespace(find_shortest_path_points=lambda *a, **k: (path, path.length()),
                             route_stats={}, route_failures=[], route_anchor_misses=[])
    logger = SimpleNamespace(log=lambda message: None)
    return propose_poles_at_cable_turns([fdt], [fat], router, poles, roads, dist(), logger, max_span_m=max_span_m)


def _spans_on_line(length, proposed):
    stations = sorted([0.0, length, *(p.geometry.x() for p in proposed)])
    return [b - a for a, b in zip(stations, stations[1:])]


def test_72_m_span_with_a_60_m_setting_gets_a_proposed_pole():
    roads = {1: road(1, [(0, 0), (72, 0)])}
    proposed = _hop([point(0), point(72)], roads, [pole(1, 0), pole(2, 72)], max_span_m=60)
    assert proposed, "a 72 m span exceeds the 60 m densification setting"
    assert max(_spans_on_line(72, proposed)) <= 60 + 1e-6
    assert all(p.status == "proposed" and p.geometry.y() == 0 for p in proposed)


@pytest.mark.parametrize("length, expect_proposal", [
    (60.0, False),    # exactly at the setting: allowed
    (60.5, True),     # just above it
    (62.5, True),     # between two 5 m sampling boundaries
    (120.0, True),    # two full spans need one intermediate support
])
def test_span_threshold_policy_is_exact(length, expect_proposal):
    roads = {1: road(1, [(0, 0), (length, 0)])}
    proposed = _hop([point(0), point(length)], roads, [pole(1, 0), pole(2, length)], max_span_m=60)
    assert bool(proposed) is expect_proposal
    assert max(_spans_on_line(length, proposed)) <= 60 + 1e-6


def test_pole_on_a_disconnected_parallel_street_does_not_count_as_support():
    # Road 2 runs 10 m away, parallel and unconnected; its pole is within
    # the 12 m radius of the planned route but cannot carry the cable.
    roads = {1: road(1, [(0, 0), (200, 0)]), 2: road(2, [(0, 10), (200, 10)])}
    poles = [pole(1, 0), pole(2, 200), pole(3, 100, 10)]
    proposed = _hop([point(0), point(200)], roads, poles, max_span_m=60)
    assert all(p.geometry.y() == 0 for p in proposed)
    assert max(_spans_on_line(200, proposed)) <= 60 + 1e-6


def test_pole_beside_the_same_street_still_counts_as_support():
    # Poles are offset from the centre-line; 4 m off the route still supports it.
    roads = {1: road(1, [(0, 0), (100, 0)])}
    proposed = _hop([point(0), point(100)], roads, [pole(1, 0), pole(2, 100), pole(3, 50, 4)], max_span_m=60)
    assert proposed == []


# ── 3. Same physical bend, same decision, whatever the segmentation ─────────

def test_unsupported_bend_inside_one_road_matches_the_split_road_decision():
    poles = [pole(1, -30), pole(2, 0, 25)]
    single = {1: road(1, [(-100, 0), (0, 0), (0, 100)])}
    split = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(0, 0), (0, 100)])}
    _, single_adjacency = build_pole_graph(poles, single, dist())
    _, split_adjacency = build_pole_graph(poles, split, dist())
    assert not split_adjacency[0]
    assert single_adjacency == split_adjacency


def test_supported_bend_inside_one_road_matches_the_split_road_decision():
    poles = [pole(1, -30), pole(2, 0, 25), pole(3, 2, 2)]   # corner pole beside the bend
    single = {1: road(1, [(-100, 0), (0, 0), (0, 100)])}
    split = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(0, 0), (0, 100)])}
    _, single_adjacency = build_pole_graph(poles, single, dist())
    _, split_adjacency = build_pole_graph(poles, split, dist())
    assert set(single_adjacency[2]) == {0, 1}
    assert set(single_adjacency) == set(split_adjacency)
    for node in single_adjacency:
        assert set(single_adjacency[node]) == set(split_adjacency[node])


def test_gentle_curve_on_one_road_stays_connected():
    # 20 degree deflections are below the 40 degree corner rule.
    roads = {1: road(1, [(0, 0), (30, 0), (58, 10), (84, 25)])}
    _, adjacency = build_pole_graph([pole(1, 0), pole(2, 84, 25)], roads, dist())
    assert 1 in adjacency[0]


# ── 4. A longer supported alternative is not lost to an unsupported shortcut ─

def test_longer_supported_corridor_survives_an_unsupported_shorter_one():
    roads = {
        1: road(1, [(-50, 0), (0, 0)]),                  # S sits here
        2: road(2, [(0, 0), (40, 0)]),                   # straight on
        3: road(3, [(40, 0), (40, 30)]),                 # T sits here, 5 m up
        4: road(4, [(0, 0), (25, 10), (40, 5)]),         # shortcut, 40 degree kink at (25, 10)
    }
    poles = [pole(1, -15), pole(2, 40, 5)]
    paths = {}
    _, adjacency = build_pole_graph(poles, roads, dist(), max_junction_span_m=65, edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(60.0)
    assert xy(paths[(0, 1)]) == [(-15, 0), (0, 0), (40, 0), (40, 5)]


def test_corridor_search_still_respects_the_span_cap_for_alternatives():
    roads = {
        1: road(1, [(-50, 0), (0, 0)]),
        2: road(2, [(0, 0), (40, 0)]),
        3: road(3, [(40, 0), (40, 30)]),
        4: road(4, [(0, 0), (25, 10), (40, 5)]),
    }
    poles = [pole(1, -15), pole(2, 40, 5)]
    _, adjacency = build_pole_graph(poles, roads, dist(), max_junction_span_m=59)
    assert not adjacency[0]
