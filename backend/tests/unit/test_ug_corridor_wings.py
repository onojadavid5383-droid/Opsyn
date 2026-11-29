# ============================================================
# OPSYN — tests/unit/test_ug_corridor_wings.py
# Corridor-aware grouping (after Phase 9): wing ordering counts a change of corridor between consecutive FATs as
# a road crossing (wing_chain.WING_UNIT_CHANGE_PENALTY_M in the objective's length term).
#   - with corridors (underground), among compliant orders the one with fewer crossings wins unless the detour
#     costs more than the crossings it saves
#   - without corridors (aerial: no service_unit) the objective and the chosen order are exactly as before
#   - the penalty never reaches the hop-limit term (worst excess)
# ============================================================
from types import SimpleNamespace as NS

import pytest

from app.modules.fttx_designer.engine.distance_oracle import clear_distance_oracle
from app.modules.fttx_designer.engine.geometry_compat import QgsPointXY
from app.modules.fttx_designer.engine.wing_chain import (
    WING_UNIT_CHANGE_PENALTY_M, _optimal_wing_order, _unit_changes, _wing_chain_objective,
)


def device(name, x, y, unit=None):
    return NS(name=name, geometry=QgsPointXY(x, y), snapped_geometry=None, offset_geometry=None, road_id=0,
              primary_road_id=0, service_unit=unit)


@pytest.fixture(autouse=True)
def straight_lines():
    clear_distance_oracle()                 # no routing graph: distances are straight lines
    yield
    clear_distance_oracle()


FDT = device("FDT", 0, 0)


def street(units=True):
    """Two FATs on each side of a street: north (unit 1) at y = 5, south (unit 2) at y = 0."""
    n, s = (1, 2) if units else (None, None)
    return [device("S1", 10, 0, s), device("N1", 10, 5, n), device("S2", 20, 0, s), device("N2", 20, 5, n)]


def names(order):
    return [f.name for f in order]


def test_without_corridors_the_shortest_order_wins_as_before():
    order = _optimal_wing_order(FDT, street(units=False))
    excess, total = _wing_chain_objective(FDT, order)
    lengths = []
    import itertools
    for perm in itertools.permutations(street(units=False)):
        lengths.append(_wing_chain_objective(FDT, list(perm))[1])
    assert total == pytest.approx(min(lengths))
    assert _unit_changes(order) == 0                                   # no units, nothing counted


def test_with_corridors_the_order_with_fewer_crossings_wins():
    order = _optimal_wing_order(FDT, street(units=True))
    assert _unit_changes(order) == 1                                   # one side, then cross once, then the other
    assert names(order) in (["S1", "S2", "N2", "N1"], ["N1", "N2", "S2", "S1"])


def test_the_penalty_is_in_the_length_term_only():
    fats = street(units=True)
    zigzag = [fats[0], fats[1], fats[2], fats[3]]                        # S1 N1 S2 N2: three crossings
    plain = [NS(**{**vars(f), "service_unit": None}) for f in zigzag]
    excess_u, total_u = _wing_chain_objective(FDT, zigzag)
    excess_p, total_p = _wing_chain_objective(FDT, plain)
    assert excess_u == excess_p                                        # hop limits judged on real lengths
    assert total_u == pytest.approx(total_p + 3 * WING_UNIT_CHANGE_PENALTY_M)


def test_a_long_detour_still_beats_the_crossings_it_would_save():
    # the two sides 400 m apart along the street: staying on one side means doubling back far more than the
    # crossings cost, so the zig-zag stays (the dense-grid finding: one FAT per block side)
    fats = [device("S1", 10, 0, 2), device("N1", 10, 5, 1), device("S2", 410, 0, 2), device("N2", 410, 5, 1)]
    order = _optimal_wing_order(FDT, fats)
    _excess, total = _wing_chain_objective(FDT, order)
    one_side = [fats[0], fats[2], fats[3], fats[1]]                     # S1 S2 N2 N1: one crossing, 400 m back
    assert _unit_changes(order) == 2                                   # S1 N1 N2 S2: cross, run, cross back
    assert total < _wing_chain_objective(FDT, one_side)[1]
