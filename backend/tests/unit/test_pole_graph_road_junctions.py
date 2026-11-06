"""Pole-to-pole support graph: junctions come from the road geometry itself.

Regression for run e8ae95c2 ([B2B_ROUTING_FAILED] 65 hops, "support poles are
disconnected"). The topology engine only has nodes where road *endpoints*
coincide, so T-junctions and crossings on a road's interior, short pole-less
links between junctions, and gap connectors (negative road ids other than -1)
all split the support graph although the road router connects them.
"""
from types import SimpleNamespace

import pytest

from app.modules.fttx_designer.engine.domain import PoleStructure, RoadSegment
from app.modules.fttx_designer.engine.geometry_compat import QgsCoordinateReferenceSystem, QgsGeometry, QgsPointXY
from app.modules.fttx_designer.engine.pole_routing import build_pole_graph
from app.modules.fttx_designer.engine.spatial_utils import DistanceCalculator
from app.modules.fttx_designer.engine.structures import propose_poles_at_cable_turns


def point(x, y=0):
    return QgsPointXY(x, y)


def road(identifier, coords):
    geom = QgsGeometry.fromPolylineXY([point(*xy) for xy in coords])
    return RoadSegment(id=identifier, fid=identifier, geometry=geom, length=geom.length())


def pole(identifier, x, y=0):
    return PoleStructure(id=identifier, geometry=point(x, y))


def dist():
    return DistanceCalculator(QgsCoordinateReferenceSystem("EPSG:32631"))


def xy(points):
    return [(round(p.x(), 6), round(p.y(), 6)) for p in points]


def test_t_junction_on_a_road_interior_connects_without_a_topology_node():
    # Road 2 ends on the middle of road 1: no shared endpoint, no topology node
    roads = {1: road(1, [(-100, 0), (100, 0)]), 2: road(2, [(0, 0), (0, 100)])}
    paths = {}
    _, adjacency = build_pole_graph([pole(1, -10), pole(2, 0, 30)], roads, dist(), topology=None, edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(40)
    assert xy(paths[(0, 1)]) == [(-10, 0), (0, 0), (0, 30)]


def test_crossing_roads_connect_on_both_interiors():
    roads = {1: road(1, [(-100, 0), (100, 0)]), 2: road(2, [(0, -100), (0, 100)])}
    _, adjacency = build_pole_graph([pole(1, -10), pole(2, 0, 30), pole(3, 0, -45)], roads, dist())
    assert adjacency[0][1] == pytest.approx(40)
    assert adjacency[0][2] == pytest.approx(55)


def test_short_pole_less_link_between_two_junctions_is_walked_through():
    # Split way: road 3 is a 4 m link with no pole of its own
    roads = {1: road(1, [(-100, 0), (0, 0)]), 3: road(3, [(0, 0), (4, 0)]), 2: road(2, [(4, 0), (100, 0)])}
    paths = {}
    _, adjacency = build_pole_graph([pole(1, -20), pole(2, 30)], roads, dist(), edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(50)
    assert xy(paths[(0, 1)]) == [(-20, 0), (0, 0), (4, 0), (30, 0)]


def test_chain_of_junctions_still_respects_the_span_limit():
    roads = {1: road(1, [(-100, 0), (0, 0)]), 3: road(3, [(0, 0), (4, 0)]), 2: road(2, [(4, 0), (100, 0)])}
    _, adjacency = build_pole_graph([pole(1, -30), pole(2, 34)], roads, dist(), max_junction_span_m=60)
    assert not adjacency[0]


def test_unsupported_turn_through_a_junction_chain_stays_disconnected():
    roads = {1: road(1, [(-100, 0), (0, 0)]), 3: road(3, [(0, 0), (0, 4)]), 2: road(2, [(0, 4), (0, 100)])}
    _, adjacency = build_pole_graph([pole(1, -30), pole(2, 0, 25)], roads, dist())
    assert not adjacency[0]


def test_gap_connector_with_any_negative_road_id_is_honoured():
    # RoadTopologyEngine numbers connectors -(a * 100000 + b + 1), not -1
    roads = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(2, 0), (100, 0)])}
    connector = -(0 * 100000 + 1 + 1)
    topo = SimpleNamespace(
        _nodes={0: {"point": point(0), "edges": {1}}, 1: {"point": point(2), "edges": {2}}},
        node_points={0: point(0), 1: point(2)},
        adj={0: [(1, connector, 2)], 1: [(0, connector, 2)]},
    )
    paths = {}
    _, adjacency = build_pole_graph([pole(1, -25), pole(2, 27)], roads, dist(), topo, edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(52)
    assert xy(paths[(0, 1)]) == [(-25, 0), (0, 0), (2, 0), (27, 0)]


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


def test_route_along_a_street_without_poles_gets_span_poles_on_the_street():
    roads = {1: road(1, [(0, 0), (200, 0)])}
    poles = [pole(1, 0), pole(2, 200)]
    proposed = _hop([point(0), point(200)], roads, poles, max_span_m=60)
    stations = sorted(p.geometry.x() for p in proposed)
    assert stations and all(p.geometry.y() == 0 and p.status == "proposed" for p in proposed)
    spans = [b - a for a, b in zip([0, *stations], [*stations, 200])]
    assert max(spans) <= 60
    # and the graph is connected with them
    _, adjacency = build_pole_graph([*poles, *proposed], roads, dist())
    assert all(adjacency[i] for i in adjacency)


def test_no_span_pole_off_the_road_and_none_without_a_limit():
    roads = {1: road(1, [(0, 0), (200, 0)])}
    poles = [pole(1, 0, 100), pole(2, 200, 100)]
    assert _hop([point(0, 100), point(200, 100)], roads, poles, max_span_m=60) == []    # 100 m from any street
    assert _hop([point(0), point(200)], roads, [pole(1, 0), pole(2, 200)], max_span_m=None) == []
