"""Support graph joins must follow real road corridors and physical spans."""
from collections import defaultdict
from types import SimpleNamespace

import pytest

from app.modules.fttx_designer.engine.domain import PoleStructure, RoadSegment
from app.modules.fttx_designer.engine.geometry_compat import QgsCoordinateReferenceSystem, QgsGeometry, QgsPointXY
from app.modules.fttx_designer.engine.pole_routing import build_pole_graph, route_between_supports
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
    return DistanceCalculator(QgsCoordinateReferenceSystem('EPSG:32631'))


def topology(junction):
    return SimpleNamespace(_nodes={0: {'point': junction, 'edges': {1, 2}}}, adj=defaultdict(list), node_points={0: junction})


@pytest.mark.parametrize('span_limit,connected', [(60, True), (59, False)])
def test_straight_junction_uses_configured_span_limit(span_limit, connected):
    roads = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(0, 0), (100, 0)])}
    paths = {}
    poles, adjacency = build_pole_graph([pole(1, -30), pole(2, 30)], roads, dist(), topology(point(0)), max_junction_span_m=span_limit, edge_paths=paths)
    assert (1 in adjacency[0]) is connected
    if connected:
        assert adjacency[0][1] == pytest.approx(60)
        assert [(p.x(), p.y()) for p in paths[(0, 1)]] == [(-30, 0), (0, 0), (30, 0)]


def test_unsupported_sharp_turn_stays_disconnected():
    roads = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(0, 0), (0, 100)])}
    _, adjacency = build_pole_graph([pole(1, -30), pole(2, 0, 30)], roads, dist(), topology(point(0)), max_junction_span_m=60)
    assert not adjacency[0]


def test_one_corner_support_connects_incident_corridor_with_geometry_weight():
    roads = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(0, 0), (0, 100)])}
    paths = {}
    poles, adjacency = build_pole_graph([pole(1, -10), pole(2, 0, 30)], roads, dist(), topology(point(0)), edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(40)
    geometry = route_between_supports(poles, adjacency, dist(), point(-10), point(0, 30), point(-10), point(0, 30), edge_paths=paths)
    # The corridor (40 m along the roads) decides that the poles connect; the
    # aerial cable spans straight from pole to pole.
    assert geometry.length() == pytest.approx((10 ** 2 + 30 ** 2) ** 0.5)
    assert [(p.x(), p.y()) for p in geometry.asPolyline()] == [(-10, 0), (0, 30)]


def test_support_matching_can_use_the_same_limit_as_device_snapping():
    roads = {1: road(1, [(0, 0), (100, 0)])}
    _, adjacency = build_pole_graph([pole(1, 10, 20), pole(2, 50, 20)], roads, dist(), max_road_match_m=25)
    assert 1 in adjacency[0]
    _, narrow = build_pole_graph([pole(1, 10, 20), pole(2, 50, 20)], roads, dist(), max_road_match_m=15)
    assert not narrow[0]


def test_virtual_collinear_gap_preserves_repaired_geometry():
    roads = {1: road(1, [(-100, 0), (0, 0)]), 2: road(2, [(2, 0), (100, 0)])}
    topo = SimpleNamespace(_nodes={0: {'point': point(0), 'edges': {1}}, 1: {'point': point(2), 'edges': {2}}}, node_points={0: point(0), 1: point(2)}, adj={0: [(1, -1, 2)], 1: [(0, -1, 2)]})
    paths = {}
    _, adjacency = build_pole_graph([pole(1, -25), pole(2, 27)], roads, dist(), topo, edge_paths=paths)
    assert adjacency[0][1] == pytest.approx(52)
    assert [(p.x(), p.y()) for p in paths[(0, 1)]] == [(-25, 0), (0, 0), (2, 0), (27, 0)]


def test_three_vertex_b2b_route_proposes_its_real_corner():
    start, corner, end = point(-30), point(0), point(0, 30)
    fat = SimpleNamespace(name='FAT-01A-01', from_device='FDT-01', to_device='', wing='A', geometry=end, snapped_geometry=end, offset_geometry=None, road_id=2)
    fdt = SimpleNamespace(name='FDT-01', primary_road_id=1, geometry=start, snapped_geometry=start, fats=[fat])
    path = QgsGeometry.fromPolylineXY([start, corner, end])
    router = SimpleNamespace(find_shortest_path_points=lambda *args, **kwargs: (path, 60.0), route_stats={}, route_failures=[], route_anchor_misses=[])
    logger = SimpleNamespace(log=lambda message: None)
    proposed = propose_poles_at_cable_turns([fdt], [fat], router, [pole(1, -30), pole(2, 0, 30)], {}, dist(), logger)
    assert len(proposed) == 1
    assert dist().distance_points(proposed[0].geometry, corner) == 0
