"""FDT grouping must stay geographic and FDT anchors must sit on a road the FDT serves.

Regression for a Dual-PON run where the underfilled-group merge passes sliced
their pool in road-id order and labelled every chunk with the first
fragment's road: six FDTs were anchored to the same point on a road none of
their FATs were on, 500-750 m from their own FATs, and 34 box-to-box hops
ended over the 250 m limit.
"""

from app.modules.fttx_designer.engine.domain import FAT, FDT, RoadSegment
from app.modules.fttx_designer.engine.fdt_anchor import _recompute_fdt_anchor, _refresh_primary_road
from app.modules.fttx_designer.engine.fdt_generation import (
    _dominant_road_id,
    _pool_fragments_geographically,
)
from app.modules.fttx_designer.engine.geometry_compat import QgsGeometry, QgsPointXY


def make_fat(name, xy, road_id, seq=1):
    pt = QgsPointXY(*xy)
    return FAT(
        name=name, geometry=pt, road_id=road_id, total_customers=7,
        cascade_order=seq, from_device="", to_device="", wing="A",
        fat_sequence=f"{seq:02d}", snapped_geometry=pt, offset_geometry=pt,
    )


def make_fdt(xy, road_id, fats):
    return FDT(
        name="FDT-01", geometry=QgsPointXY(*xy), total_customers=7 * len(fats),
        total_fat=len(fats), wing_a_count=0, wing_b_count=0, fdt_serial="01",
        fats=list(fats), primary_road_id=road_id, snapped_geometry=None,
    )


def road(rid, *pts):
    g = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in pts])
    return RoadSegment(id=rid, geometry=g, fid=rid, length=g.length())


def fragment(road_id, x0, n=3):
    return [make_fat(f"R{road_id}-{i}", (x0 + 20 * i, 0), road_id, seq=i) for i in range(n)]


def test_dominant_road_is_the_majority_road_and_the_preferred_road_only_wins_ties():
    fats = [make_fat("a", (0, 0), 9), make_fat("b", (1, 0), 9), make_fat("c", (2, 0), 11)]
    assert _dominant_road_id(fats, preferred=51) == 9
    assert _dominant_road_id(fats[1:], preferred=11) == 11
    assert _dominant_road_id(fats[1:], preferred=51) == 9
    assert _dominant_road_id([], preferred=51) == 51


def test_pool_order_follows_geography_not_road_id_numbers():
    # Road ids ascend west -> east -> middle; road-id order would put the far
    # east fragment between the two western ones.
    west, east, middle = fragment(1, 0), fragment(2, 2000), fragment(3, 200)
    pool = _pool_fragments_geographically([west, east, middle])

    assert sorted(id(f) for f in pool) == sorted(id(f) for f in west + east + middle)
    order = [f.road_id for f in pool]
    assert order in ([2, 2, 2, 3, 3, 3, 1, 1, 1], [1, 1, 1, 3, 3, 3, 2, 2, 2])
    # Each fragment stays contiguous in its own cascade order.
    assert [f.name for f in pool if f.road_id == 3] == ["R3-0", "R3-1", "R3-2"]


def test_primary_road_without_any_member_fat_is_replaced_by_the_dominant_road():
    fdt = make_fdt((0, 0), 51, [make_fat("a", (0, 0), 9), make_fat("b", (1, 0), 9),
                                make_fat("c", (2, 0), 11)])
    assert _refresh_primary_road(fdt) == 9

    served = make_fdt((0, 0), 11, fdt.fats)
    assert _refresh_primary_road(served) == 11


def test_anchor_lands_with_the_fats_not_on_a_stale_distant_road():
    roads = {
        9: road(9, (0, 0), (300, 0)),
        51: road(51, (800, 600), (900, 600)),   # far from every FAT
    }
    fats = [make_fat(f"f{i}", (50 + 40 * i, 5), 9, seq=i) for i in range(5)]
    fdt = make_fdt((850, 600), 51, fats)

    _recompute_fdt_anchor(fdt, roads=roads)

    assert fdt.primary_road_id == 9
    assert abs(fdt.geometry.y()) < 1e-6           # snapped onto road 9
    assert 50 <= fdt.geometry.x() <= 210          # within the FAT run
