"""Verbatim port of the wing-chain cascade-ordering math and the repair move
ledger from ``FTTx Designer — dual PON integrated.py``: the repair move
ledger (``reset_repair_move_ledger``, ``_repair_budget_left``,
``_record_repair_move``), ``_ordered_wing_fats``, ``_wing_chain_violations``,
``_wing_chain_objective``, ``_optimal_wing_order``, ``_wing_chain_is_valid``,
``_wing_chain_cost``, ``_apply_explicit_wing_order``,
``_best_valid_wing_insertion``, ``_current_wings_without``.

Split into its own module because it is shared by ``wing_assignment.py``
(``create_fdt_wing_cascades`` calls ``_optimal_wing_order``/
``_wing_chain_violations``) and by ``repair/wing_repair.py`` (a later
sub-phase — ``_repair_wing_membership_by_swap``/``_repair_wing_chain_continuity``
call ``_apply_explicit_wing_order``/``_wing_chain_cost``/
``_best_valid_wing_insertion``), so it must not depend on either.

Note: ``DROP_LENGTH_TOLERANCE`` is one of the 8 tunables the pipeline
overrides per-run (see runtime_config.py's docstring) — read through
``runtime_config.DROP_LENGTH_TOLERANCE``.
"""

from __future__ import annotations

import itertools
from typing import Dict, List, Optional, Tuple

from . import runtime_config as rc
from .config import MAX_MOVES_PER_FAT, PON_WINGS, CapacityProfile, PONArchitecture, CAPACITY_PROFILES
from . import distance_oracle as _distance_oracle_mod
from .distance_oracle import _network_distance
from .domain import FAT, FDT, RoadSegment
from .errors import ValidationError
from .fdt_generation import _apply_fat_traceability
from .hop_limits import (
    _b2b_endpoint,
    b2b_detour_allowed_length,
    b2b_detour_excess,
    b2b_hop_limit,
)
from .cascade import _project_tag
from .homepass_assignment import _parse_homepass_value
from .spatial_utils import DistanceCalculator
from .topology import RoadTopologyEngine

# ── Repair move ledger [Fix 7] ───────────────────────────────────────────────
# Relay repair, chain repair and wing-swap repair all move FATs, and on the
# reference run they were undoing each other: FAT-09A-02 was swapped
# FDT-09 <-> FDT-19 twice inside one pass and then moved directly, while
# FAT-21A-02 appeared in 28 separate repair actions. Every pass reported
# stable=False and the loop exhausted its budget. A shared budget makes the
# churn terminate.
#
# Keyed by object identity, not name: every ownership change renames the FAT
# (_apply_explicit_wing_order rewrites fat.name from its new FDT and wing), so
# a name-keyed ledger handed every moved FAT a fresh budget.
_REPAIR_MOVE_LEDGER: Dict[int, int] = {}


def reset_repair_move_ledger() -> None:
    _REPAIR_MOVE_LEDGER.clear()


def _repair_budget_left(fat: 'FAT') -> bool:
    return _REPAIR_MOVE_LEDGER.get(id(fat), 0) < MAX_MOVES_PER_FAT


def _record_repair_move(*fats) -> None:
    for fat in fats:
        if fat is not None:
            _REPAIR_MOVE_LEDGER[id(fat)] = _REPAIR_MOVE_LEDGER.get(id(fat), 0) + 1


def _fat_sequence_number(fat: FAT) -> int:
    try:
        return int(getattr(fat, 'fat_sequence', '') or 999)
    except Exception:
        return 999


def _ordered_wing_fats(fdt: FDT, wing_label: str) -> List[FAT]:
    """Return one wing in its current cascade order, preserving list order as fallback."""
    order_index = {id(fat): idx for idx, fat in enumerate(fdt.fats)}
    return sorted(
        [fat for fat in fdt.fats if fat.wing == wing_label],
        key=lambda fat: (_fat_sequence_number(fat), order_index.get(id(fat), 9999)),
    )


def _wing_chain_violations(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> List[Tuple[int, FAT, float, float, str]]:
    """Return FATs whose cascade hop breaks the physical cable-length rule.

    Each item is ``(index, fat, distance, limit, previous_device_name)``.

    [Fix 4] Limits come from b2b_hop_limit() so this agrees with the routing
    warning and the hard validation gate by construction.
    [Fix 5] Endpoints come from _b2b_endpoint() so the distance measured here
    is the same run the cable router will build.

    A hop that is short enough but is an implausible detour (is_b2b_detour —
    the rule the final audit fails the design on) is a violation too; its
    ``limit`` is then the routed length at which that hop's straight-line span
    becomes a detour. Before this, a 229 m hop across a block from a FAT 87 m
    away passed every planning check and was only rejected after routing.
    """
    violations: List[Tuple[int, FAT, float, float, str]] = []
    if not wing_fats:
        return violations

    fdt_pt = _b2b_endpoint(fdt)
    if not fdt_pt:
        return violations

    prev_pt, prev_road, prev_name = fdt_pt, fdt.primary_road_id, fdt.name
    for idx, fat in enumerate(wing_fats):
        fat_pt = _b2b_endpoint(fat)
        hop_limit = b2b_hop_limit(idx)
        hop_dist = _network_distance(
            prev_pt,
            fat_pt,
            road_a_id=prev_road,
            road_b_id=fat.road_id,
            topo=topo,
            dist_calc=dist_calc,
        )
        if hop_dist > hop_limit + rc.DROP_LENGTH_TOLERANCE:
            violations.append((idx, fat, hop_dist, hop_limit, prev_name))
        else:
            straight = _straight_distance(prev_pt, fat_pt, dist_calc)
            if b2b_detour_excess(hop_dist, straight) > 0.0:
                violations.append((idx, fat, hop_dist,
                                   b2b_detour_allowed_length(straight), prev_name))
        prev_pt, prev_road, prev_name = fat_pt, fat.road_id, fat.name
    return violations


def _straight_distance(pt_a, pt_b, dist_calc: Optional['DistanceCalculator'] = None) -> float:
    """Straight-line span between two endpoints, measured the way the final
    detour audit measures it."""
    if dist_calc is not None:
        return dist_calc.distance_points(pt_a, pt_b)
    return ((pt_a.x() - pt_b.x()) ** 2 + (pt_a.y() - pt_b.y()) ** 2) ** 0.5


# Corridor-aware grouping (underground): a wing order that moves between two FATs on different corridors
# needs a road crossing, so it costs this much more in the order's length term. Only FATs that both carry a
# service_unit (set by the pipeline for underground runs) are compared; aerial FATs have none, so aerial
# objectives are exactly as before. The term never reaches a reported length or a hop-limit check.
WING_UNIT_CHANGE_PENALTY_M = 60.0


def _unit_changes(wing_fats: List[FAT]) -> int:
    units = [getattr(f, "service_unit", None) for f in wing_fats]
    return sum(1 for a, b in zip(units, units[1:]) if a is not None and b is not None and a != b)


def _wing_chain_objective(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> Tuple[float, float]:
    """[Fix 2] Objective for choosing a wing's cascade order.

    NOTE the name: a pre-existing ``_wing_chain_cost`` further down this file
    returns a bare total length and is still used by the wing-split search.
    This one returns a (worst_excess, total) tuple. They must not share a name —
    the later definition would shadow the earlier one and every caller here
    would silently get the wrong objective, or crash unpacking a float.

    Returns ``(worst_excess, total_length)``:
      worst_excess  largest amount by which any single hop breaks a hard hop
                    rule — overshoots its length limit, or is a detour by
                    b2b_detour_excess() — 0.0 if the chain is fully compliant.
                    This is the primary term because both validation gates are
                    per-hop, not sums, and it is what makes a compliant order
                    beat a shorter one that the final audit would reject.
      total_length  total chain length, the tiebreaker among compliant orders
                    so we do not pay extra cable for no reason.
    """
    if not wing_fats:
        return 0.0, 0.0

    fdt_pt = _b2b_endpoint(fdt)
    if not fdt_pt:
        return float('inf'), float('inf')

    worst_excess = 0.0
    total = 0.0
    prev_pt = fdt_pt
    prev_road = fdt.primary_road_id
    for idx, fat in enumerate(wing_fats):
        fat_pt = _b2b_endpoint(fat)
        hop = _network_distance(
            prev_pt, fat_pt,
            road_a_id=prev_road, road_b_id=fat.road_id,
            topo=topo, dist_calc=dist_calc,
        )
        total += hop
        excess = max(hop - b2b_hop_limit(idx),
                     b2b_detour_excess(hop, _straight_distance(prev_pt, fat_pt, dist_calc)))
        if excess > worst_excess:
            worst_excess = excess
        prev_pt = fat_pt
        prev_road = fat.road_id
    changes = _unit_changes(wing_fats)
    if changes:
        total += changes * WING_UNIT_CHANGE_PENALTY_M
    return worst_excess, total


def _optimal_wing_order(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> List[FAT]:
    """[Fix 2] Order one wing so the longest hop is as short as possible.

    Replaces the radial sort ``sorted(wing, key=_dist_from_fdt)`` that used to
    decide cascade order. That sort made consecutive chain members RADIAL
    neighbours, which says nothing about road distance between them: two FATs
    at a similar radius but on different branches ended up adjacent in the
    chain, and the cable between them ran back through the FDT junction and out
    again. The fingerprint on the reference run was unmistakable — 26 of 48
    wings had their longest hop as the LAST hop, where chance is about 12, and
    16 of 23 gate violations sat at hop 3 or 4.

    With MAX_FAT_PER_WING = 4 the permutation space is at most 24 orders per
    wing, so this is solved exactly rather than heuristically. The greedy
    nearest-neighbour walk that v16 deleted is deliberately NOT restored: it was
    removed for producing zig-zag cascades, and that objection was partly right
    even though it was diagnosed against a broken distance function. Exhaustive
    search over a 4-element set is both cheaper to reason about and strictly
    better than greedy.

    Above the exhaustive threshold (only reachable if MAX_FAT_PER_WING is
    raised) it falls back to greedy nearest-hop plus 2-opt, which is the same
    objective approached heuristically rather than a different objective.
    """
    n = len(wing_fats)
    if n <= 1:
        return list(wing_fats)

    if n <= 6:
        best_order = None
        best_cost = None
        for perm in itertools.permutations(wing_fats):
            cost = _wing_chain_objective(fdt, list(perm), dist_calc=dist_calc, topo=topo)
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_order = list(perm)
        return best_order if best_order is not None else list(wing_fats)

    # ── Heuristic path for oversized wings ───────────────────────────────
    fdt_pt = _b2b_endpoint(fdt)

    def _hop(a_pt, a_road, fat):
        return _network_distance(
            a_pt, _b2b_endpoint(fat),
            road_a_id=a_road, road_b_id=fat.road_id,
            topo=topo, dist_calc=dist_calc,
        )

    remaining = list(wing_fats)
    order: List[FAT] = []
    cur_pt, cur_road = fdt_pt, fdt.primary_road_id
    while remaining:
        nxt = min(remaining, key=lambda f: _hop(cur_pt, cur_road, f))
        order.append(nxt)
        remaining.remove(nxt)
        cur_pt, cur_road = _b2b_endpoint(nxt), nxt.road_id

    best_cost = _wing_chain_objective(fdt, order, dist_calc=dist_calc, topo=topo)
    improved = True
    while improved:
        improved = False
        for i in range(len(order) - 1):
            for j in range(i + 1, len(order)):
                cand = order[:i] + list(reversed(order[i:j + 1])) + order[j + 1:]
                cand_cost = _wing_chain_objective(fdt, cand, dist_calc=dist_calc, topo=topo)
                if cand_cost < best_cost:
                    order, best_cost, improved = cand, cand_cost, True
    return order


def _wing_chain_excess(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> float:
    """Total metres by which the wing's hops break the hard hop rules (length
    limit or detour); 0.0 for a compliant wing."""
    return sum(dist - limit for _i, _f, dist, limit, _p in
               _wing_chain_violations(fdt, wing_fats, dist_calc=dist_calc, topo=topo))


def _wing_chain_is_valid(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> bool:
    return not _wing_chain_violations(fdt, wing_fats, dist_calc=dist_calc, topo=topo)


def _wing_chain_cost(
    fdt: FDT,
    wing_fats: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> float:
    # [Fix 5] Same endpoints as _wing_chain_violations/_wing_chain_objective:
    # the frontage-offset point the cable terminates on. Measuring this cost to
    # snapped_geometry instead ranked insertions by a different run than the
    # one the validity check (and the router) used.
    if not wing_fats:
        return 0.0
    total = 0.0
    fdt_pt = _b2b_endpoint(fdt)
    first = wing_fats[0]
    total += _network_distance(
        fdt_pt,
        _b2b_endpoint(first),
        road_a_id=fdt.primary_road_id,
        road_b_id=first.road_id,
        topo=topo,
        dist_calc=dist_calc,
    )
    for idx in range(1, len(wing_fats)):
        prev_fat = wing_fats[idx - 1]
        fat = wing_fats[idx]
        total += _network_distance(
            _b2b_endpoint(prev_fat),
            _b2b_endpoint(fat),
            road_a_id=prev_fat.road_id,
            road_b_id=fat.road_id,
            topo=topo,
            dist_calc=dist_calc,
        )
    return total


def _apply_explicit_wing_order(
    fdt: FDT,
    wing_a: List[FAT],
    wing_b: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    roads: Optional[Dict[int, 'RoadSegment']] = None,
    wings: Optional[Dict[str, List[FAT]]] = None,
    profile: Optional['CapacityProfile'] = None,
) -> None:
    """Persist a known-valid wing order without re-sorting by FDT distance.

    Backward-compatible: every existing call site passes ``wing_a``/``wing_b``
    positionally and is untouched (behaves identically to before). Dual-PON
    callers pass ``wings={"A": [...], "B": [...], "C": [...], "D": [...]}``
    instead (C/D omitted or empty under Single-PON) — when ``wings`` is given
    it takes precedence over the positional ``wing_a``/``wing_b`` args.
    fdt.fats is stored PON-major (A,B,C,D) — never interleaved.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    if wings is None:
        wings = {"A": wing_a, "B": wing_b}
    # Any wing this architecture has that the caller didn't mention (e.g. a
    # legacy positional A/B-only call on a Dual-PON FDT) is preserved as-is
    # from the FDT's current membership — never silently emptied. This is
    # what makes every pre-existing positional call site safe to leave
    # untouched even once Dual-PON is active.
    for wing_label in profile.wings:
        if wing_label not in wings:
            wings[wing_label] = _ordered_wing_fats(fdt, wing_label)

    for wing_label in wings:
        if len(wings[wing_label]) > profile.max_fat_per_wing:
            raise ValidationError(
                f"{fdt.name}: wing {wing_label} overflow "
                f"({len(wings[wing_label])} > {profile.max_fat_per_wing})"
            )
        if wing_label not in profile.wings and wings[wing_label]:
            raise ValidationError(
                f"{fdt.name}: wing {wing_label} not valid for architecture "
                f"with wings {profile.wings}"
            )

    for wing_label in profile.wings:
        for seq, fat in enumerate(wings.get(wing_label, []), start=1):
            fat.wing = wing_label
            fat.wing_id = wing_label
            fat.parent_fdt = fdt.name
            fat.logical_fdt = fdt.name
            fat.fdt_serial = fdt.fdt_serial
            fat.fat_sequence = f"{seq:02d}"
            fat.fat_full_code = _project_tag("FAT", f"{fdt.fdt_serial}{wing_label}", f"{seq:02d}")
            fat.name = fat.fat_full_code

    fdt.wing_a_count = len(wings.get("A", []))
    fdt.wing_b_count = len(wings.get("B", []))
    fdt.wing_c_count = len(wings.get("C", []))
    fdt.wing_d_count = len(wings.get("D", []))
    fdt.fats = [fat for label in profile.wings for fat in wings.get(label, [])]
    fdt.total_fat = len(fdt.fats)
    fdt.total_customers = sum(_parse_homepass_value(f.total_customers) for f in fdt.fats)
    _apply_fat_traceability(fdt, dist_calc=dist_calc, topo=topo, roads=roads)


def _within_hop_reach(
    fdt: FDT,
    candidate: FAT,
    members: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
) -> bool:
    """False only when no insertion of ``candidate`` into ``fdt`` can be valid.

    Every insertion position makes the FDT anchor or a wing member the hop
    into ``candidate``. With the oracle live, _network_distance never returns
    less than the straight line between the same endpoints, so a candidate
    farther than the longest hop limit from all of them fails every position.
    Repair passes call _best_valid_wing_insertion for every FDT in the area,
    almost all of them kilometres away; this skips those without changing any
    result. The legacy topology fallback carries no such bound, so no pruning
    happens without the oracle.
    """
    if not hop_reach_prune_active():
        return True
    cand_pt = _b2b_endpoint(candidate)
    fdt_pt = _b2b_endpoint(fdt)
    if cand_pt is None or fdt_pt is None:
        return True
    reach = _hop_reach()
    for pt in [fdt_pt] + [_b2b_endpoint(f) for f in members]:
        if pt is None or _straight_distance(pt, cand_pt, dist_calc) <= reach:
            return True
    return False


def hop_reach_prune_active() -> bool:
    """The straight-line lower bound holds only on the oracle path."""
    return _distance_oracle_mod._DISTANCE_ORACLE is not None


def _hop_reach() -> float:
    return max(b2b_hop_limit(0), b2b_hop_limit(1)) + rc.DROP_LENGTH_TOLERANCE


def _fdt_within_reach_of(fdt: FDT, points, dist_calc=None) -> bool:
    """True when the FDT's anchor or any member is within hop reach of any of
    ``points`` — i.e. the FDT could take part in a hop touching them."""
    reach = _hop_reach()
    own = [p for p in [_b2b_endpoint(fdt)] + [_b2b_endpoint(f) for f in fdt.fats] if p is not None]
    return any(_straight_distance(a, b, dist_calc) <= reach for a in own for b in points)


def _best_valid_wing_insertion(
    fdt: FDT,
    candidate: FAT,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    remove_fat: Optional[FAT] = None,
    pon: int = 1,
    profile: Optional['CapacityProfile'] = None,
    ctx=None,
) -> Optional[Tuple[float, List[FAT], List[FAT]]]:
    """Find the lowest-cost valid wing order after inserting ``candidate``.

    Scoped to ``pon``'s two wings only (PON_WINGS[pon]) — a Dual-PON repair
    never considers wings outside the candidate's already-resolved PON (spec
    §A.6). Default ``pon=1`` reproduces the original A/B-only search exactly.

    ``ctx`` (a repair.repair_context.RepairContext) is charged one evaluation
    for every search that survives the reach prune, and raises
    RepairBudgetExhausted when the stage budget is spent.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    wing_lo, wing_hi = PON_WINGS[pon]
    base_lo = [fat for fat in _ordered_wing_fats(fdt, wing_lo)
               if fat is not candidate and fat is not remove_fat]
    base_hi = [fat for fat in _ordered_wing_fats(fdt, wing_hi)
               if fat is not candidate and fat is not remove_fat]
    if not _within_hop_reach(fdt, candidate, base_lo + base_hi, dist_calc):
        return None
    if ctx is not None:
        ctx.spend()
    best: Optional[Tuple[float, List[FAT], List[FAT]]] = None

    for wing_label, base in [(wing_lo, base_lo), (wing_hi, base_hi)]:
        if len(base) >= profile.max_fat_per_wing:
            continue
        for pos in range(len(base) + 1):
            trial = base[:pos] + [candidate] + base[pos:]
            trial_lo = trial if wing_label == wing_lo else list(base_lo)
            trial_hi = trial if wing_label == wing_hi else list(base_hi)
            if not _wing_chain_is_valid(fdt, trial_lo, dist_calc=dist_calc, topo=topo):
                continue
            if not _wing_chain_is_valid(fdt, trial_hi, dist_calc=dist_calc, topo=topo):
                continue
            cost = (
                _wing_chain_cost(fdt, trial_lo, dist_calc=dist_calc, topo=topo)
                + _wing_chain_cost(fdt, trial_hi, dist_calc=dist_calc, topo=topo)
            )
            if best is None or cost < best[0]:
                best = (cost, trial_lo, trial_hi)
    return best


def _current_wings_without(
    fdt: FDT,
    removed: Optional[FAT],
    pon: int = 1,
) -> Tuple[List[FAT], List[FAT]]:
    """Return the two wings of ``pon`` (default PON1 = A/B, unchanged from
    the original behaviour) with ``removed`` filtered out."""
    wing_lo, wing_hi = PON_WINGS[pon]
    return (
        [fat for fat in _ordered_wing_fats(fdt, wing_lo) if fat is not removed],
        [fat for fat in _ordered_wing_fats(fdt, wing_hi) if fat is not removed],
    )


def _hop_is_feasible(
    pt_a,
    road_a: Optional[int],
    pt_b,
    road_b: Optional[int],
    hop_index: int,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> bool:
    """One box-to-box hop passes both hard hop rules: the length limit (with
    the same tolerance as _wing_chain_violations) and the detour rule."""
    hop = _network_distance(pt_a, pt_b, road_a_id=road_a, road_b_id=road_b,
                            topo=topo, dist_calc=dist_calc)
    if hop > b2b_hop_limit(hop_index) + rc.DROP_LENGTH_TOLERANCE:
        return False
    return b2b_detour_excess(hop, _straight_distance(pt_a, pt_b, dist_calc)) == 0.0


def _unreachable_members(
    fdt: FDT,
    members: List[FAT],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> List[FAT]:
    """FATs that no chain rooted at ``fdt`` could ever reach.

    Builds the graph whose edges are the feasible hops (FDT->FAT under the
    first-hop rule, FAT->FAT under the cascade-hop rule) and returns the
    members not connected to the FDT anchor. Any member returned here breaks
    a hop rule in EVERY wing order and wing split, so it is a necessary
    condition for a valid design, cheap enough (<= 9 nodes) to check on every
    candidate ownership move — including the FDT-level passes that run before
    wings exist (boundary enforcement, relay repair).
    """
    anchor = _b2b_endpoint(fdt)
    if anchor is None or not members:
        return []
    reached: List[FAT] = []
    frontier: List[FAT] = []
    pending = list(members)
    for fat in list(pending):
        if _hop_is_feasible(anchor, fdt.primary_road_id, _b2b_endpoint(fat), fat.road_id,
                            0, dist_calc=dist_calc, topo=topo):
            pending.remove(fat)
            reached.append(fat)
            frontier.append(fat)
    while frontier and pending:
        src = frontier.pop()
        for fat in list(pending):
            if _hop_is_feasible(_b2b_endpoint(src), src.road_id, _b2b_endpoint(fat), fat.road_id,
                                1, dist_calc=dist_calc, topo=topo):
                pending.remove(fat)
                reached.append(fat)
                frontier.append(fat)
    return pending


def _ownership_change_keeps_reachability(
    changes: List[Tuple[FAT, FDT, FDT]],
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
) -> bool:
    """Shared feasibility check for a FAT ownership move or swap.

    ``changes`` lists ``(fat, from_fdt, to_fdt)``. The change is acceptable
    only if no affected FDT ends up with MORE members that no chain can reach
    than it has now — so a move can never manufacture an over-length or
    detour hop, while a move that leaves an already-broken FDT no worse is
    still allowed.
    """
    affected: Dict[int, FDT] = {}
    for _fat, src, dst in changes:
        affected[id(src)] = src
        affected[id(dst)] = dst
    moving_out = {id(f) for f, _s, _d in changes}
    for fdt in affected.values():
        after = [f for f in fdt.fats if id(f) not in moving_out]
        after += [f for f, _s, dst in changes if dst is fdt]
        before_bad = len(_unreachable_members(fdt, list(fdt.fats), dist_calc=dist_calc, topo=topo))
        after_bad = len(_unreachable_members(fdt, after, dist_calc=dist_calc, topo=topo))
        if after_bad > before_bad:
            return False
    return True
