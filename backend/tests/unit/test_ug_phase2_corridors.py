# ============================================================
# OPSYN — tests/unit/test_ug_phase2_corridors.py
# Underground plan Phase 2, steps 2-3: corridors and corridor IDs
# (plan §6.2-§6.4; test plan P2-E02..E06, E09). Pure geometry in metres:
# every expected count and offset below is worked out by hand.
#   residential 6 m wide + 1 m setback -> corridors 4 m from the centreline.
# ============================================================
import math

import pytest
from shapely.geometry import LineString, Point

from app.modules.fttx_designer.engine.roads.corridors import build_corridors, path_along

W, SETBACK, OFFSET = 6.0, 1.0, 4.0


def net(lines, width=W, **kw):
    return build_corridors([(i, LineString(c), width) for i, c in enumerate(lines)], SETBACK, **kw)


def never_on_a_road(network):
    return all(not c.geometry.intersects(network.surface) for c in network.corridors)


def test_p2_e02_a_straight_road_has_one_corridor_each_side():
    network = net([[(0, 0), (400, 0)]])
    assert len(network.corridors) == 2 and never_on_a_road(network)
    north, south = sorted(network.corridors, key=lambda c: -c.geometry.centroid.y)
    for corridor, y in ((north, OFFSET), (south, -OFFSET)):
        ys = {round(pt[1], 6) for pt in corridor.geometry.coords}
        assert ys == {y}                                   # parallel, exactly 4 m off the centreline
        assert 395 < corridor.length_m <= 400              # a little is cut at each dead end
        assert corridor.road_ids == (0,)
    assert north.corridor_id != south.corridor_id


def test_p2_e03_t_junction_three_corridors_round_the_corners():
    network = net([[(-200, 0), (200, 0)], [(0, 0), (0, -150)]])
    assert len(network.corridors) == 3 and never_on_a_road(network)
    north = max(network.corridors, key=lambda c: c.geometry.centroid.y)
    assert north.road_ids == (0,)                          # the far side only meets the main road
    corners = [c for c in network.corridors if c is not north]
    assert all(c.road_ids == (0, 1) for c in corners)      # each corner wraps from main road to stem
    # a corner corridor never reaches the other side of the stem
    for c in corners:
        xs = [x for x, _y in c.geometry.coords]
        assert max(xs) <= -OFFSET + 1e-6 or min(xs) >= OFFSET - 1e-6


def test_p2_e04_crossroads_four_disconnected_corridors():
    network = net([[(-150, 0), (150, 0)], [(0, -150), (0, 150)]])
    assert len(network.corridors) == 4 and never_on_a_road(network)
    quadrants = {(c.geometry.centroid.x > 0, c.geometry.centroid.y > 0) for c in network.corridors}
    assert len(quadrants) == 4


def test_p2_e05_roundabout_quadrants_and_no_corridor_on_the_island():
    ring = [(20 * math.cos(a / 32 * 2 * math.pi), 20 * math.sin(a / 32 * 2 * math.pi)) for a in range(32)]
    ring.append(ring[0])
    arms = [[(20, 0), (150, 0)], [(-20, 0), (-150, 0)], [(0, 20), (0, 150)], [(0, -20), (0, -150)]]
    network = net([ring, *arms])
    assert len(network.corridors) == 4 and never_on_a_road(network)
    island = Point(0, 0).buffer(20 - OFFSET - 0.5)
    assert all(not c.geometry.intersects(island) for c in network.corridors)
    assert len(network.excluded_areas) == 1               # the island (r ~16 m, bordered by the ring alone)


def test_p2_e06_divided_carriageway_has_no_median_corridor():
    # two 14 m motorway carriageways 20 m apart: buffers reach 8 m each, leaving a 4 m median (< 5 m strip)
    network = net([[(0, 10), (500, 10)], [(0, -10), (500, -10)]], width=14.0)
    assert len(network.corridors) == 2 and never_on_a_road(network)
    ys = sorted(round(c.geometry.centroid.y, 3) for c in network.corridors)
    assert ys == [-18.0, 18.0]                             # outer sides only: 10 + 7 + 1


def test_a_roundabout_split_into_segments_is_still_an_island():
    pts = [(20 * math.cos(a / 32 * 2 * math.pi), 20 * math.sin(a / 32 * 2 * math.pi)) for a in range(32)] + [(20, 0)]
    quarters = [pts[0:9], pts[8:17], pts[16:25], pts[24:33]]
    arms = [[(20, 0), (150, 0)], [(-20, 0), (-150, 0)], [(0, 20), (0, 150)], [(0, -20), (0, -150)]]
    assert len(net([*quarters, *arms]).corridors) == 4


def test_a_small_square_block_keeps_its_corridor():
    # a 60 x 60 m loop of four segments with arms: enclosed area ~2700 m2 but square (circularity 0.785), not an island
    loop = [[(0, 0), (60, 0)], [(60, 0), (60, 60)], [(60, 60), (0, 60)], [(0, 60), (0, 0)]]
    arms = [[(0, 0), (-100, 0)], [(60, 60), (160, 60)]]
    assert any(c.kind == "block" for c in net([*loop, *arms]).corridors)


def test_a_wide_gap_between_parallel_roads_keeps_both_corridors():
    network = net([[(0, 15), (300, 15)], [(0, -15), (300, -15)]])    # 30 m apart: a 22 m strip between
    assert len(network.corridors) == 4


def test_p2_e09_curved_road_corridor_follows_the_curve():
    arc = [(50 * math.cos(math.radians(d)), 50 * math.sin(math.radians(d))) for d in range(0, 91, 3)]
    network = net([arc])
    assert len(network.corridors) == 2 and never_on_a_road(network)
    radii = sorted({round(min(Point(p).distance(Point(0, 0)) for p in [pt]), 1)
                    for c in network.corridors for pt in c.geometry.coords})
    assert min(radii) >= 50 - OFFSET - 0.2 and max(radii) <= 50 + OFFSET + 0.2   # no chord short-cuts


def test_grid_blocks_are_their_own_corridors():
    lines = [[(0, y), (330, y)] for y in (0, 110, 220, 330)] + [[(x, 0), (x, 330)] for x in (0, 110, 220, 330)]
    network = net(lines)
    kinds = sorted(c.kind for c in network.corridors)
    assert kinds == ["block"] * 9 + ["open"] and never_on_a_road(network)
    block = next(c for c in network.corridors if c.kind == "block")
    # 4 sides of 102 m; the 5 m closing rounds each inside corner to r = 2.5, losing (2 - pi/2) x 2.5 per corner
    expected = 4 * (110 - 2 * OFFSET) - 4 * (2 - math.pi / 2) * 2.5
    assert abs(block.length_m - expected) < 0.2


def test_corridor_ids_are_stable():
    lines = [[(-150, 0), (150, 0)], [(0, -150), (0, 150)]]
    a, b = net(lines), net(list(reversed(lines)))
    assert [(c.corridor_id, round(c.geometry.centroid.x, 3), round(c.geometry.centroid.y, 3)) for c in a.corridors] == \
           [(c.corridor_id, round(c.geometry.centroid.x, 3), round(c.geometry.centroid.y, 3)) for c in b.corridors]


def test_path_along_takes_the_shorter_way_round_a_block():
    lines = [[(0, y), (330, y)] for y in (0, 110)] + [[(x, 0), (x, 110)] for x in (0, 330)]
    block = next(c for c in net(lines).corridors if c.kind == "block")
    path = path_along(block, Point(20, 4), Point(100, 4))
    assert abs(path.length - 80) < 0.5
    around = path_along(block, Point(20, 4), Point(20, 106))     # corner to corner: 102 up the short side ~ via x=4
    assert around.length < 150


@pytest.mark.parametrize("bad", [None])
def test_no_roads_no_corridors(bad):
    assert build_corridors([], SETBACK).corridors == []
