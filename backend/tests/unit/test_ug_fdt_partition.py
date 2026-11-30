# ============================================================
# OPSYN — tests/unit/test_ug_fdt_partition.py
# Corridor-aware FDT partition (after Phase 9): when the capacity rebalancer pools FDTs and re-splits them,
# underground single-PON pools are split into compact clusters (repair.capacity_repair.compact_partition) when
# that reaches less than the radial "ring" slicing, which put FATs from opposite sides of the pool into one FDT.
#   - compact_partition keeps clusters together and gives each chunk its size; deterministic
#   - _partition_reach is the centre-to-farthest-member distance the choice is made on
#   - dense grid, underground single PON: no box-to-box hop over 250 m any more (was one documented 425 m
#     exception), 3 FDTs as before
#   - dual PON and aerial keep the previous split (aerial golden: test_aerial_golden_baseline.py)
# ============================================================
from types import SimpleNamespace as NS

import pytest

from app.modules.fttx_designer.engine.geometry_compat import QgsPointXY
from app.modules.fttx_designer.engine.repair.capacity_repair import _partition_reach, compact_partition
from app.modules.fttx_designer.geojson_io import layer_to_rows
from tests.unit.test_ug_phase6_costing import run as grid_run


def fat(name, x, y):
    return NS(name=name, geometry=QgsPointXY(x, y), snapped_geometry=None)


def dist(a, b):
    return ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5


CALC = NS(distance_points=dist)


def names(chunks):
    return [sorted(f.name for f in c) for c in chunks]


def test_two_far_clusters_are_never_mixed():
    west = [fat(f"W{i}", i * 10, 0) for i in range(4)]
    east = [fat(f"E{i}", 1000 + i * 10, 0) for i in range(4)]
    chunks = compact_partition(west + east, [4, 4], dist)
    assert sorted(names(chunks)) == [["E0", "E1", "E2", "E3"], ["W0", "W1", "W2", "W3"]]


def test_chunk_sizes_follow_the_sizes_given():
    fats = [fat(f"F{i}", (i % 6) * 50, (i // 6) * 50) for i in range(18)]
    chunks = compact_partition(fats, [8, 8, 2], dist)
    assert [len(c) for c in chunks] == [8, 8, 2]
    assert sorted(f.name for c in chunks for f in c) == sorted(f.name for f in fats)


def test_a_small_remainder_is_one_tight_group_not_two_far_ends():
    # three rows 110 m apart (like the grid's streets): the remainder must not take one FAT from each end row
    rows = [[fat(f"R{r}-{i}", i * 60, r * 110) for i in range(6)] for r in range(3)]
    fats = [f for row in rows for f in row]
    chunks = compact_partition(fats, [8, 8, 2], dist)
    small = next(c for c in chunks if len(c) == 2)
    a, b = (f.geometry for f in small)
    assert dist(a, b) <= 60.0 + 1e-6


def test_deterministic():
    fats = [fat(f"F{i}", (i * 37) % 200, (i * 53) % 170) for i in range(14)]
    assert names(compact_partition(fats, [7, 7], dist)) == names(compact_partition(list(fats), [7, 7], dist))


def test_partition_reach_is_centre_to_farthest_member():
    chunk = [fat("A", 0, 0), fat("B", 100, 0)]
    assert _partition_reach([chunk], CALC) == pytest.approx(50.0)
    assert _partition_reach([[], chunk, [fat("C", 0, 0)]], CALC) == pytest.approx(50.0)


@pytest.fixture(scope="module")
def single():
    return grid_run()


def test_the_grid_has_no_box_to_box_hop_over_the_limit(single):
    long = [r for r in layer_to_rows(single.output_layers["b2b"]) if r["cable_length"] > 250]
    assert long == []
    assert len(layer_to_rows(single.output_layers["fdt"])) == 3


def test_dual_pon_keeps_its_previous_split():
    result = grid_run(pon_architecture="dual_pon")
    assert len(layer_to_rows(result.output_layers["fdt"])) == 2
