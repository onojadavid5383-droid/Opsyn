"""Re-settle wing order and membership on the FINAL cable endpoints.

Every ordering and wing-repair decision in the convergence loop is made before
``snap_to_structures()``. Snapping then moves each FAT onto a pole and gives it
a frontage offset, which is the point the box-to-box cable actually terminates
on (``_b2b_endpoint``). On the reference run that moved hops by up to 43 m and
left FDT-19 Wing A shipping an order that was 3 m over the hop limit while a
compliant order existed for the final positions.

``settle_wings_on_final_endpoints`` re-runs the existing ordering and repair
passes once the final endpoints exist and the routing graph has been rebuilt
for them, so the order that is routed is the order that is optimal for the
positions being routed. It reuses the same objective, the same repair move
ledger and the same capacity rules as the convergence loop; it adds no new
acceptance rule of its own.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

from . import runtime_config as rc
from .config import CAPACITY_PROFILES, CascadeArchitecture, PONArchitecture
from .domain import FAT, FDT, CableSegment
from .hop_limits import _b2b_endpoint, b2b_hop_limit, is_b2b_detour
from .repair.repair_context import RepairContext, default_context
from .repair.wing_repair import _repair_wing_chain_continuity, _repair_wing_membership_by_swap
from .structures import _point_side_of_road, calculate_offset_point
from .wing_assignment import create_fdt_wing_cascades
from .wing_chain import _ordered_wing_fats

MAX_POST_SNAP_SETTLE_ROUNDS = 2
MAX_POST_ROUTE_REPAIR_ATTEMPTS = 2


def _endpoint_key(fat: FAT) -> Optional[Tuple[float, float]]:
    pt = _b2b_endpoint(fat)
    if pt is None:
        return None
    return (round(pt.x(), 6), round(pt.y(), 6))


def _ownership_signature(fdts: List[FDT]) -> tuple:
    return tuple(sorted(
        (fdt.name, tuple(sorted(id(f) for f in fdt.fats))) for fdt in fdts
    ))


def _order_signature(fdts: List[FDT], wings) -> Dict[Tuple[str, str], Tuple[int, ...]]:
    return {
        (fdt.name, label): tuple(id(f) for f in _ordered_wing_fats(fdt, label))
        for fdt in fdts for label in wings
    }


def _refresh_wing_dependent_offsets(fats: List[FAT], previous_wing: Dict[int, str],
                                    roads, dist_calc) -> int:
    """Recompute the frontage offset of a FAT whose wing label changed, where
    the label actually decides the offset.

    calculate_offset_point() takes the side of the road from the pole's own
    position and only falls back to the wing label when the pole sits exactly
    on the centre-line. Only that case can move an endpoint here; every other
    FAT keeps the endpoint snap_to_structures() validated against its drops.
    """
    changed = 0
    for fat in fats:
        if previous_wing.get(id(fat)) == fat.wing:
            continue
        road = (roads or {}).get(fat.road_id)
        base = fat.snapped_geometry
        if road is None or base is None or fat.offset_geometry is None:
            continue
        if _point_side_of_road(base, road.geometry) != 0:
            continue
        fat.offset_geometry = calculate_offset_point(base, road.geometry, fat.wing, dist_calc)
        changed += 1
    return changed


def settle_wings_on_final_endpoints(
    fdts: List[FDT],
    logger,
    rebuild_graph: Callable[[], None],
    roads=None,
    dist_calc=None,
    topo=None,
    profile=None,
    cascade_architecture: Optional[CascadeArchitecture] = None,
    max_rounds: int = MAX_POST_SNAP_SETTLE_ROUNDS,
    ctx: Optional[RepairContext] = None,
) -> Dict[str, int]:
    """Re-order and repair every wing against the final cable endpoints.

    ``rebuild_graph`` must rebuild the routing graph for the devices' current
    endpoints and refresh the distance oracle; it is called before the first
    round and again whenever a round moved an endpoint, so the graph used for
    routing always matches the endpoints being routed.

    Bounded: at most ``max_rounds`` rounds. A round that moves no endpoint is
    final, because the graph it was decided on is the graph that will route.
    """
    summary = {'rounds': 0, 'reordered_wings': 0, 'swaps': 0,
               'ownership_changed': 0, 'endpoints_moved': 0}
    if cascade_architecture == CascadeArchitecture.LEGACY or not fdts:
        return summary

    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    ctx = default_context(ctx)
    logger.start_module("Post-Snap Wing Settle")
    rebuild_graph()
    for _round in range(max_rounds):
        summary['rounds'] += 1
        all_fats = [f for fdt in fdts for f in fdt.fats]
        order_before = _order_signature(fdts, profile.wings)
        owners_before = _ownership_signature(fdts)
        wing_before = {id(f): f.wing for f in all_fats}
        endpoints_before = {id(f): _endpoint_key(f) for f in all_fats}

        create_fdt_wing_cascades(fdts, logger, cascade_architecture=cascade_architecture,
                                 dist_calc=dist_calc, topo=topo, profile=profile)
        swaps = _repair_wing_membership_by_swap(
            fdts, logger, roads=roads, dist_calc=dist_calc, topo=topo, profile=profile,
            ctx=ctx)
        owners_mid = _ownership_signature(fdts)
        _repair_wing_chain_continuity(fdts, logger, roads=roads, dist_calc=dist_calc,
                                      topo=topo, profile=profile, ctx=ctx)
        if swaps or _ownership_signature(fdts) != owners_mid:
            create_fdt_wing_cascades(fdts, logger, cascade_architecture=cascade_architecture,
                                     dist_calc=dist_calc, topo=topo, profile=profile)

        order_after = _order_signature(fdts, profile.wings)
        summary['reordered_wings'] += sum(
            1 for key, ids in order_after.items() if order_before.get(key) != ids)
        summary['swaps'] += swaps
        if _ownership_signature(fdts) != owners_before:
            summary['ownership_changed'] += 1

        all_fats = [f for fdt in fdts for f in fdt.fats]
        _refresh_wing_dependent_offsets(all_fats, wing_before, roads, dist_calc)
        moved = sum(1 for f in all_fats if _endpoint_key(f) != endpoints_before.get(id(f)))
        summary['endpoints_moved'] += moved
        if not moved:
            break
        # An endpoint moved, so the graph no longer matches what will be
        # routed. Rebuild it; the next round (if any) re-decides on it.
        rebuild_graph()

    logger.log(
        f"[POST-SNAP-SETTLE] {summary['rounds']} round(s): "
        f"{summary['reordered_wings']} wing order(s) changed, "
        f"{summary['swaps']} wing swap(s), "
        f"{summary['ownership_changed']} round(s) with FDT ownership changes, "
        f"{summary['endpoints_moved']} endpoint(s) moved."
    )
    logger.end_module("Post-Snap Wing Settle")
    return summary


# ── Bounded repair of violations found only after routing ───────────────────

def routed_hop_violations(cables: List[CableSegment], dist_calc) -> List[Tuple[CableSegment, str]]:
    """Routed box-to-box cables the final gates would reject, and why.

    Mirrors validate_box_to_box_cable_constraints (per-hop limit from
    b2b_hop_limit(hop_seq - 1) plus DROP_LENGTH_TOLERANCE) and
    audit_b2b_detours (is_b2b_detour on the cable's own end vertices), so the
    repair loop stops exactly when the gates would pass.
    """
    bad: List[Tuple[CableSegment, str]] = []
    for cable in cables or []:
        hop_seq = (getattr(cable, 'core_info', None) or {}).get('hop_seq', 1)
        try:
            hop_index = max(0, int(hop_seq) - 1)
        except (TypeError, ValueError):
            hop_index = 0
        length = float(cable.length)
        if length > b2b_hop_limit(hop_index) + rc.DROP_LENGTH_TOLERANCE:
            bad.append((cable, 'length'))
            continue
        geom = getattr(cable, 'geometry', None)
        if geom is None or geom.isEmpty():
            continue
        pts = geom.asPolyline()
        if len(pts) >= 2 and is_b2b_detour(length, dist_calc.distance_points(pts[0], pts[-1])):
            bad.append((cable, 'detour'))
    return bad


def _point_key(pt) -> Optional[Tuple[float, float]]:
    return (round(pt.x(), 6), round(pt.y(), 6)) if pt is not None else None


def _fdt_signature(fdt: FDT, wings) -> tuple:
    """Everything a routed cable of this FDT depends on: its own endpoint,
    its members, their wing order, and every member endpoint."""
    return (
        _point_key(_b2b_endpoint(fdt)),
        tuple(
            (label, tuple((id(f), _endpoint_key(f)) for f in _ordered_wing_fats(fdt, label)))
            for label in wings
        ),
    )


def repair_routed_violations(
    fdts: List[FDT],
    cables: List[CableSegment],
    logger,
    route_fdts: Callable[[List[FDT]], List[CableSegment]],
    rebuild_graph: Callable[[], None],
    oracle=None,
    roads=None,
    dist_calc=None,
    topo=None,
    profile=None,
    cascade_architecture: Optional[CascadeArchitecture] = None,
    max_attempts: int = MAX_POST_ROUTE_REPAIR_ATTEMPTS,
    ctx: Optional[RepairContext] = None,
) -> Tuple[List[CableSegment], Dict[str, object]]:
    """Repair, re-route and re-check hops that only failed once routed.

    Each attempt: (1) records every routed length with the oracle, so the
    planner sees what the router actually built where its path differs from
    the graph's shortest path; (2) runs the existing wing-swap repair on the
    FDTs owning a violation and the continuity repair (which may involve
    neighbours) under the shared hop rules; (3) re-routes exactly the FDTs
    whose members, order or endpoints changed — no other cable is touched,
    and no cable of a changed FDT survives.

    Bounded by ``max_attempts``; stops early when nothing changes, a state
    repeats, or an attempt fails to reduce the violations. Never relaxes a
    rule: whatever still violates is left for the authoritative gates.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    ctx = default_context(ctx)
    summary: Dict[str, object] = {'attempts': 0, 'rerouted_fdts': 0, 'initial': 0,
                                  'final': 0, 'stopped': 'clean'}
    bad = routed_hop_violations(cables, dist_calc)
    summary['initial'] = summary['final'] = len(bad)
    if cascade_architecture == CascadeArchitecture.LEGACY or not bad:
        return cables, summary

    logger.start_module("Post-Routing B2B Repair")
    seen_states = set()
    stopped = 'attempt-limit'
    for _attempt in range(max_attempts):
        if oracle is not None:
            for cable in cables:
                pts = cable.geometry.asPolyline() if cable.geometry is not None else []
                if len(pts) >= 2:
                    oracle.record_routed_length(pts[0], pts[-1], cable.length)

        state = tuple(_fdt_signature(f, profile.wings) for f in fdts)
        if state in seen_states:
            stopped = 'repeated-state'
            break
        seen_states.add(state)

        before = {fdt.name: _fdt_signature(fdt, profile.wings) for fdt in fdts}
        owners = {c.fdt_id for c, _kind in bad}
        affected = [fdt for fdt in fdts if fdt.name in owners]
        all_fats = [f for fdt in fdts for f in fdt.fats]
        wing_before = {id(f): f.wing for f in all_fats}
        endpoints_before = {id(f): _endpoint_key(f) for f in all_fats}

        _repair_wing_membership_by_swap(affected, logger, roads=roads, dist_calc=dist_calc,
                                        topo=topo, profile=profile, ctx=ctx)
        _repair_wing_chain_continuity(fdts, logger, roads=roads, dist_calc=dist_calc,
                                      topo=topo, profile=profile, ctx=ctx)
        changed = [fdt for fdt in fdts
                   if _fdt_signature(fdt, profile.wings) != before[fdt.name]]
        if not changed:
            stopped = 'no-progress'
            break
        create_fdt_wing_cascades(changed, logger, cascade_architecture=cascade_architecture,
                                 dist_calc=dist_calc, topo=topo, profile=profile)
        all_fats = [f for fdt in fdts for f in fdt.fats]
        _refresh_wing_dependent_offsets(all_fats, wing_before, roads, dist_calc)
        if any(_endpoint_key(f) != endpoints_before.get(id(f)) for f in all_fats):
            rebuild_graph()

        changed_names = {fdt.name for fdt in changed}
        rerouted = route_fdts(changed)
        by_fdt: Dict[str, List[CableSegment]] = {}
        for cable in [c for c in cables if c.fdt_id not in changed_names] + rerouted:
            by_fdt.setdefault(cable.fdt_id, []).append(cable)
        cables = [c for fdt in fdts for c in by_fdt.get(fdt.name, [])]
        summary['attempts'] += 1
        summary['rerouted_fdts'] += len(changed)

        previous = len(bad)
        bad = routed_hop_violations(cables, dist_calc)
        logger.log(
            f"[POST-ROUTE-REPAIR] attempt {summary['attempts']}: re-routed "
            f"{len(changed)} FDT(s) ({', '.join(sorted(changed_names))}); "
            f"violating hops {previous} -> {len(bad)}"
        )
        if not bad:
            stopped = 'clean'
            break
        if len(bad) >= previous:
            stopped = 'no-improvement'
            break

    summary['final'] = len(bad)
    summary['stopped'] = 'clean' if not bad else stopped
    logger.log(
        f"[POST-ROUTE-REPAIR] {summary['initial']} violating hop(s) -> "
        f"{summary['final']} after {summary['attempts']} attempt(s) "
        f"(limit {max_attempts}, stopped: {summary['stopped']})."
    )
    logger.end_module("Post-Routing B2B Repair")
    return cables, summary
