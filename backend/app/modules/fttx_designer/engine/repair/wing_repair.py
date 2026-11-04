"""Wing-chain repair passes, originally ported from
``FTTx Designer — dual PON integrated.py``: ``_repair_wing_membership_by_swap``
(Fix 6 — cheapest repair, same-FDT wing swap/move), ``_repair_wing_chain_continuity``
(final safety net — reorder/move/swap/cascade to fix a broken cascade hop),
``_cascade_relay_repair`` (multi-hop DFS relay used by the continuity repair
when nothing simpler works).

Bounded repair (see repair_context.py): every expensive candidate check is
charged to a shared RepairContext, every repair plans its complete result
before committing anything, and a committed repair may not add a hop over
limit to the FDTs it touches (_improves) — so the passes cannot leave a
half-applied relay behind, cannot grow the violation count, and stop cleanly
on a repeated layout, an exhausted budget or a cancellation.

Neighbour FDTs for the cascade relay are ranked by straight-line distance
between FDT anchors. (The source script called an ``_fdt_to_fdt_distance``
that was never defined and silently fell back to exactly this; the ranking is
now explicit rather than an accident of a swallowed NameError.)
"""

from __future__ import annotations

import itertools

from typing import Dict, List, Optional, Tuple

from ..config import MIN_REPAIR_GAIN_M, PON_WINGS, WING_TO_PON, CapacityProfile, PONArchitecture, CAPACITY_PROFILES
from ..domain import FAT, FDT, RoadSegment
from ..errors import ValidationError
from ..fdt_anchor import _distance_to_fdt_anchor
from ..perf_logger import PerformanceLogger
from ..spatial_utils import DistanceCalculator
from ..topology import RoadTopologyEngine
from ..wing_chain import (
    _apply_explicit_wing_order,
    _best_valid_wing_insertion,
    _optimal_wing_order,
    _ordered_wing_fats,
    _record_repair_move,
    _repair_budget_left,
    _fdt_within_reach_of,
    _straight_distance,
    _within_hop_reach,
    _wing_chain_cost,
    _wing_chain_excess,
    _wing_chain_is_valid,
    _wing_chain_objective,
    _wing_chain_violations,
    hop_reach_prune_active,
)
from ..hop_limits import _b2b_endpoint
from .repair_context import RepairBudgetExhausted, RepairContext, default_context


def _repair_wing_membership_by_swap(
    fdts: List[FDT],
    logger: PerformanceLogger,
    roads: Optional[Dict[int, 'RoadSegment']] = None,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    profile: Optional['CapacityProfile'] = None,
    max_passes: int = 6,
    ctx: Optional[RepairContext] = None,
) -> int:
    """[Fix 6] Move or swap a FAT between the two wings of ONE PON of ONE FDT.

    This is the cheapest repair in the file and it should be tried before any of
    the ones that move FATs between FDTs, because it changes nothing those
    passes care about:
      • FDT ownership is untouched, so FDT capacity cannot be violated
      • the PON boundary is never crossed (spec §A.6)
      • no other FDT is perturbed, so it cannot start an oscillation

    It targets the specific failure the angular split leaves behind: two FATs
    that are close in bearing from the anchor but far apart by road end up in
    the same wing, and no amount of re-ordering inside that wing can fix it
    (see _optimal_wing_order). Sending one of them to the sibling wing can.

    Returns the number of accepted changes.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    if not fdts:
        return 0

    def _pair_cost(fdt: FDT, wa: List[FAT], wb: List[FAT]) -> Tuple[float, float]:
        ea, ta = _wing_chain_objective(fdt, wa, dist_calc=dist_calc, topo=topo)
        eb, tb = _wing_chain_objective(fdt, wb, dist_calc=dist_calc, topo=topo)
        return max(ea, eb), ta + tb

    total_applied = 0
    for _pass in range(max_passes):
        applied_this_pass = 0

        for fdt in fdts:
            if ctx is not None:
                ctx.tick()
            for pon, (label_a, label_b) in PON_WINGS.items():
                if label_a not in profile.wings or label_b not in profile.wings:
                    continue

                wa = _optimal_wing_order(fdt, _ordered_wing_fats(fdt, label_a),
                                         dist_calc=dist_calc, topo=topo)
                wb = _optimal_wing_order(fdt, _ordered_wing_fats(fdt, label_b),
                                         dist_calc=dist_calc, topo=topo)
                if not wa and not wb:
                    continue

                base_excess, base_total = _pair_cost(fdt, wa, wb)
                if base_excess <= 0.0:
                    continue   # this PON's wings are already compliant

                best = None   # (excess, total, new_wa, new_wb, description)

                # ── candidate 1: relocate one FAT to the sibling wing ──────
                for src, dst, src_label, dst_label in (
                    (wa, wb, label_a, label_b),
                    (wb, wa, label_b, label_a),
                ):
                    if len(dst) >= profile.max_fat_per_wing:
                        continue
                    for fat in src:
                        if not _repair_budget_left(fat):
                            continue
                        new_src = _optimal_wing_order(
                            fdt, [f for f in src if f is not fat],
                            dist_calc=dist_calc, topo=topo)
                        new_dst = _optimal_wing_order(
                            fdt, list(dst) + [fat],
                            dist_calc=dist_calc, topo=topo)
                        if src_label == label_a:
                            cand_a, cand_b = new_src, new_dst
                        else:
                            cand_a, cand_b = new_dst, new_src
                        exc, tot = _pair_cost(fdt, cand_a, cand_b)
                        key = (exc, tot)
                        if best is None or key < (best[0], best[1]):
                            best = (exc, tot, cand_a, cand_b,
                                    f"move {fat.name} {src_label}->{dst_label}",
                                    (fat,))

                # ── candidate 2: exchange one FAT for another ──────────────
                for fat_a in wa:
                    for fat_b in wb:
                        if not (_repair_budget_left(fat_a) and _repair_budget_left(fat_b)):
                            continue
                        cand_a = _optimal_wing_order(
                            fdt, [f for f in wa if f is not fat_a] + [fat_b],
                            dist_calc=dist_calc, topo=topo)
                        cand_b = _optimal_wing_order(
                            fdt, [f for f in wb if f is not fat_b] + [fat_a],
                            dist_calc=dist_calc, topo=topo)
                        exc, tot = _pair_cost(fdt, cand_a, cand_b)
                        key = (exc, tot)
                        if best is None or key < (best[0], best[1]):
                            best = (exc, tot, cand_a, cand_b,
                                    f"swap {fat_a.name} <-> {fat_b.name} "
                                    f"({label_a}/{label_b})",
                                    (fat_a, fat_b))

                if best is None:
                    continue

                exc, tot, cand_a, cand_b, description, moved = best
                # [Fix 7] Require a real improvement, not any epsilon. Accepting
                # marginal gains is what let the FDT-level repairs trade the
                # same FAT back and forth for five straight passes.
                improves_excess = exc < base_excess - MIN_REPAIR_GAIN_M
                same_excess_shorter = (
                    abs(exc - base_excess) <= 1e-6 and tot < base_total - MIN_REPAIR_GAIN_M
                )
                if not (improves_excess or same_excess_shorter):
                    continue

                for fat in cand_a:
                    fat.wing = label_a
                    fat.wing_id = label_a
                for fat in cand_b:
                    fat.wing = label_b
                    fat.wing_id = label_b

                wings = {label_a: cand_a, label_b: cand_b}
                try:
                    _apply_explicit_wing_order(
                        fdt, [], [], dist_calc=dist_calc, topo=topo, roads=roads,
                        wings=wings, profile=profile,
                    )
                except ValidationError as exc_err:
                    logger.log(
                        f"WING-SWAP rejected on {fdt.name} PON{pon}: {exc_err}"
                    )
                    continue

                _record_repair_move(*moved)
                applied_this_pass += 1
                total_applied += 1
                logger.log(
                    f"WING-SWAP {fdt.name} PON{pon}: {description}; "
                    f"worst hop excess {base_excess:.1f}m -> {exc:.1f}m, "
                    f"chain total {base_total:.1f}m -> {tot:.1f}m"
                )

        if applied_this_pass == 0:
            break

    if total_applied:
        logger.log(
            f"Wing-membership swap repair complete — {total_applied} change(s)."
        )
    return total_applied


# ── Plan / commit helpers ────────────────────────────────────────────────────
# Every ownership repair below computes the complete new wing lists of every
# FDT it touches before changing anything, then commits them in one go through
# _apply_explicit_wing_order. A search that fails, runs out of budget or is
# cancelled has therefore changed nothing: no membership, order, name,
# traceability, allocation tag or move-ledger entry.

def _pon_of(fat: FAT) -> int:
    return WING_TO_PON.get(getattr(fat, 'wing', None), 1)


def _current_wings(fdt: FDT, profile: 'CapacityProfile') -> Dict[str, List[FAT]]:
    return {label: _ordered_wing_fats(fdt, label) for label in profile.wings}


def _planned_wings(
    fdt: FDT,
    profile: 'CapacityProfile',
    overrides: Optional[Dict[str, List[FAT]]] = None,
    removed: Tuple[FAT, ...] = (),
) -> Dict[str, List[FAT]]:
    """Every wing of ``fdt`` after a planned change: ``overrides`` replace
    whole wings, ``removed`` FATs leave the wings that are not overridden, and
    every other wing is carried through unchanged (never dropped)."""
    out = {id(f) for f in removed}
    overrides = overrides or {}
    return {
        label: list(overrides[label]) if label in overrides
        else [f for f in _ordered_wing_fats(fdt, label) if id(f) not in out]
        for label in profile.wings
    }


def _pon_override(pon: int, lo: List[FAT], hi: List[FAT]) -> Dict[str, List[FAT]]:
    wing_lo, wing_hi = PON_WINGS[pon]
    return {wing_lo: lo, wing_hi: hi}


def _pon_excess(fdt: FDT, pon: int, wings: Dict[str, List[FAT]],
                dist_calc=None, topo=None) -> float:
    return sum(_wing_chain_excess(fdt, wings.get(label, []), dist_calc=dist_calc, topo=topo)
               for label in PON_WINGS[pon])


def _removal_keeps_pon(fdt: FDT, fat: FAT, profile: 'CapacityProfile', ctx: RepairContext,
                       dist_calc=None, topo=None) -> bool:
    """Does taking ``fat`` out of ``fdt`` (no reorder) leave its PON's wings
    no worse? Used to prefer floor-backfill donors that lose nothing."""
    ctx.spend()
    pon = _pon_of(fat)
    before = _pon_excess(fdt, pon, _current_wings(fdt, profile), dist_calc, topo)
    after = _pon_excess(fdt, pon, _planned_wings(fdt, profile, removed=(fat,)), dist_calc, topo)
    return after <= before + 1e-6


def _potential(planned: List[Tuple[FDT, Dict[str, List[FAT]]]], dist_calc=None, topo=None) -> Tuple[int, float]:
    """(hops over a hard rule, total excess metres) over the given wings."""
    count, excess = 0, 0.0
    for fdt, wings in planned:
        for wing in wings.values():
            for _i, _f, dist, limit, _p in _wing_chain_violations(fdt, wing, dist_calc=dist_calc, topo=topo):
                count += 1
                excess += dist - limit
    return count, excess


def _improves(plan: List[Tuple[FDT, Dict[str, List[FAT]]]], profile: 'CapacityProfile',
              ctx: RepairContext, dist_calc=None, topo=None) -> bool:
    """The acceptance rule every ownership repair shares.

    Over the FDTs the plan touches, the number of hops over a hard rule must
    not rise. Untouched FDTs are unchanged, so no commit can add a violating
    hop to the design. Individual FDTs may get worse on the way — a source
    left with a gap hop, a donor giving up a FAT — and a plan may trade one
    violating hop for another with more excess: that is the allowance
    intermediate redistribution needs. Replaying the reference Dual-PON run,
    requiring total excess to fall as well (ALLOW_COUNT_NEUTRAL_REDISTRIBUTION
    = False) rejected ~110 such swaps and finished with 34 routed hops over
    limit instead of 31.

    The allowance is bounded three ways: every FAT that changes owner is
    charged to the move ledger (MAX_MOVES_PER_FAT, keyed by identity), a
    repeated layout stops the loop, and the stage's RepairContext caps the
    work.
    """
    ctx.spend()
    before = _potential([(fdt, _current_wings(fdt, profile)) for fdt, _w in plan], dist_calc, topo)
    after = _potential(plan, dist_calc, topo)
    if ALLOW_COUNT_NEUTRAL_REDISTRIBUTION:
        return after[0] <= before[0]
    return after[0] < before[0] or (after[0] == before[0] and after[1] < before[1] - 1e-6)


# See _improves. False restores the strictly falling (count, excess) rule.
ALLOW_COUNT_NEUTRAL_REDISTRIBUTION = True


def _commit_wings(fdt: FDT, wings: Dict[str, List[FAT]], profile: 'CapacityProfile',
                  roads=None, dist_calc=None, topo=None) -> None:
    _apply_explicit_wing_order(fdt, [], [], dist_calc=dist_calc, topo=topo, roads=roads,
                               wings=wings, profile=profile)


def _layout_signature(fdts: List[FDT], profile: 'CapacityProfile') -> tuple:
    """Membership and wing order by object identity — names change on every
    commit, identities do not."""
    return tuple(
        (id(fdt), tuple(tuple(id(f) for f in _ordered_wing_fats(fdt, label))
                        for label in profile.wings))
        for fdt in fdts
    )


def _detect_violations(fdts: List[FDT], profile: 'CapacityProfile', dist_calc=None, topo=None):
    found = []
    for fdt in fdts:
        for wing_label in profile.wings:
            for idx, fat, dist, limit, prev_name in _wing_chain_violations(
                fdt, _ordered_wing_fats(fdt, wing_label), dist_calc=dist_calc, topo=topo
            ):
                found.append((dist - limit, fdt, wing_label, idx, fat, dist, limit, prev_name))
    # Stable sort: equal excesses keep detection order, so the run is deterministic.
    found.sort(key=lambda item: item[0], reverse=True)
    return found


class _FailureMemo:
    """Violations a strategy has already failed to repair, and what could
    change that.

    A search for one violation only ever reaches FDTs within hop reach of the
    points involved (the stray FAT, its cluster, its source FDT) — every
    other FDT is pruned by _within_hop_reach before any check — plus the
    cascade's fixed set of nearest neighbours. Within one repair call the
    routing graph and FDT anchors do not change and move budgets only shrink,
    so the failure stands until a commit touches one of those FDTs or moves a
    FAT into reach of those points. Disabled when the reach prune is (no
    oracle), because then every FDT is a dependency.
    """

    def __init__(self, enabled: bool):
        self.enabled = enabled
        self.entries: Dict[tuple, Tuple[set, list]] = {}

    def failed(self, key: tuple) -> bool:
        return self.enabled and key in self.entries

    def record(self, key: tuple, source: FDT, points: list, fdts: List[FDT], dist_calc=None) -> None:
        if not self.enabled:
            return
        deps = {id(source)} | {id(f) for f in fdts if _fdt_within_reach_of(f, points, dist_calc)}
        deps |= {id(f) for f in sorted((f for f in fdts if f is not source),
                                       key=lambda f: _anchor_distance(source, f, dist_calc))
                 [:MAX_CASCADE_RELAY_NEIGHBOURS]}
        self.entries[key] = (deps, points)

    def invalidate(self, touched: Optional[List[FDT]], dist_calc=None) -> None:
        if touched is None:
            self.entries.clear()
            return
        for key, (deps, points) in list(self.entries.items()):
            if any(id(f) in deps or _fdt_within_reach_of(f, points, dist_calc) for f in touched):
                del self.entries[key]


def _violation_points(source: FDT, cluster: List[FAT]) -> list:
    return [p for p in [_b2b_endpoint(source)] + [_b2b_endpoint(f) for f in source.fats + cluster]
            if p is not None]


def _repair_wing_chain_continuity(
    fdts: List[FDT],
    logger: PerformanceLogger,
    roads: Optional[Dict[int, 'RoadSegment']] = None,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    max_passes: int = 20,
    profile: Optional['CapacityProfile'] = None,
    ctx: Optional[RepairContext] = None,
) -> None:
    """Final safety net: no FAT may remain after a broken wing-chain hop.

    Each pass detects the violations afresh and commits at most ONE repair,
    trying in order: same-FDT reorder, direct move, 1-for-1 relay swap,
    cluster relay, cascade relay. Every repair is planned in full and
    committed only when it does not raise the number of hops over limit in
    the FDTs it touches (_improves). Termination: a repeated layout stops the
    loop, every ownership change is charged to the per-FAT move ledger, and
    ``max_passes`` and the stage budget cap the rest. A violation every
    strategy failed on is not searched again until something that could
    change the answer changes (_FailureMemo).

    Dual-PON: violation detection covers every wing in profile.wings; repairs
    stay inside the candidate's own PON (spec §A.6) and always carry the other
    PON's wings through unchanged.

    ``ctx`` bounds the work (see repair_context.py). When it is spent, or no
    legal repair exists, the remaining hops are reported as unresolved and
    left for the final validation gates.
    """
    if not fdts:
        return

    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    ctx = default_context(ctx)
    evaluations_before, blocked_before = ctx.evaluations, sum(ctx.blocked.values())
    started = ctx.elapsed
    memos = {name: _FailureMemo(hop_reach_prune_active()) for name in ("single", "cluster", "cascade")}

    violations = _detect_violations(fdts, profile, dist_calc, topo)
    count_before = len(violations)
    excess_before = sum(v[0] for v in violations)
    repairs = 0
    seen = set()
    stop = f"pass limit ({max_passes})"

    for _pass in range(max_passes):
        if not violations:
            stop = "clean"
            break
        if ctx.exhausted:
            stop = ctx.stop_reason
            break
        state = _layout_signature(fdts, profile)
        if state in seen:
            stop = "repeated-state"
            break
        seen.add(state)

        try:
            touched = (
                _try_single_fat_repair(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                                       memos["single"])
                or _try_cluster_relay(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                                      memos["cluster"])
                or _try_cascade_relay(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                                      memos["cascade"])
            )
        except RepairBudgetExhausted:
            stop = ctx.stop_reason
            break
        if not touched:
            stop = "no legal repair"
            break
        repairs += 1
        ctx.committed += 1
        for memo in memos.values():
            memo.invalidate(touched if isinstance(touched, list) else None, dist_calc)
        violations = _detect_violations(fdts, profile, dist_calc, topo)
    else:
        if not violations:
            stop = "clean"

    excess_after = sum(v[0] for v in violations)
    logger.log(
        f"[CHAIN-REPAIR-SUMMARY] {ctx.stage}: {repairs} repair(s) committed; "
        f"violating hops {count_before} -> {len(violations)}, total excess "
        f"{excess_before:.1f}m -> {excess_after:.1f}m; "
        f"{ctx.evaluations - evaluations_before:,} candidate checks "
        f"({ctx.evaluations:,}/{ctx.max_evaluations:,} for the stage), "
        f"{ctx.elapsed - started:.1f}s; stopped: {stop}; "
        f"{sum(ctx.blocked.values()) - blocked_before} blocked move(s)."
    )
    blocked = ctx.blocked_summary()
    if blocked:
        logger.log("[FDT-MOVE-BLOCKED] stage totals: " + "; ".join(blocked))

    if not violations:
        logger.log(f"Wing-chain continuity repair complete — {repairs} repair(s).")
        return
    for _, source, wing_label, _, bad_fat, bad_dist, limit, prev_name in violations:
        bad_fat.allocation_type = "chain-unresolved-outlier"
        logger.log(
            f"WARNING CHAIN-REPAIR unresolved: {source.name} Wing {wing_label}: "
            f"{prev_name} → {bad_fat.name} = {bad_dist:.0f}m > {limit:.0f}m. "
            f"No direct move, swap, or cascade relay could reposition it "
            f"(stopped: {stop}); leaving in place and continuing export."
        )
    logger.log(
        f"Wing-chain continuity repair finished with {len(violations)} "
        f"unresolved outlier(s) after {repairs} successful repair(s)."
    )


def _try_single_fat_repair(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                           memo: Optional[_FailureMemo] = None):
    """Reorder within the FDT, else move to another FDT, else swap 1-for-1.
    Commits the first accepted repair, worst violation first, and returns the
    FDTs it changed; returns None when no violation has one."""
    memo = memo or _FailureMemo(False)
    for _, source, wing_label, _, bad_fat, bad_dist, limit, prev_name in violations:
        if bad_fat not in source.fats:
            continue
        key = (id(bad_fat), id(source))
        if memo.failed(key):
            continue
        ctx.attempted += 1
        source_pon = WING_TO_PON.get(wing_label, 1)

        # 1) Same-FDT reordering / opposite-wing placement. PON-scoped (spec
        #    §A.6). The result is fully valid, so it always lowers the count.
        same_fdt = _best_valid_wing_insertion(
            source, bad_fat, dist_calc=dist_calc, topo=topo, remove_fat=bad_fat,
            pon=source_pon, profile=profile, ctx=ctx,
        )
        if same_fdt is not None:
            _, new_a, new_b = same_fdt
            _commit_wings(source, _planned_wings(source, profile, _pon_override(source_pon, new_a, new_b)),
                          profile, roads, dist_calc, topo)
            logger.log(
                f"CHAIN-REPAIR reorder: {bad_fat.name} stayed in {source.name}; "
                f"previous hop {prev_name}→{bad_fat.name} was {bad_dist:.0f}m > {limit:.0f}m."
            )
            return [source]

        # [Fix 7] Budget applies to ownership changes only; the reorder above
        # cannot oscillate ownership and is always allowed.
        if not _repair_budget_left(bad_fat):
            ctx.block("ownership-move", "MOVE_BUDGET_EXHAUSTED", source.name)
            memo.record(key, source, _violation_points(source, [bad_fat]), fdts, dist_calc)
            continue

        # 2) Direct move to another FDT with a valid insertion point. Only when
        #    source can afford to lose one FAT and stay at or above MIN.
        directs = []
        if len(source.fats) > profile.min_fat_per_fdt:
            source_dist = _distance_to_fdt_anchor(bad_fat, source, dist_calc=dist_calc, topo=topo, roads=roads)
            for target in fdts:
                if target is source or len(target.fats) >= profile.max_fat_per_fdt:
                    continue
                insertion = _best_valid_wing_insertion(
                    target, bad_fat, dist_calc=dist_calc, topo=topo,
                    pon=source_pon, profile=profile, ctx=ctx,
                )
                if insertion is None:
                    continue
                target_cost, target_a, target_b = insertion
                target_dist = _distance_to_fdt_anchor(bad_fat, target, dist_calc=dist_calc, topo=topo, roads=roads)
                directs.append((target_cost + max(0.0, target_dist - source_dist), len(directs),
                                target, target_a, target_b))
        else:
            ctx.block("direct-move", "SOURCE_AT_OR_BELOW_MINIMUM_CAPACITY", source.name)

        for _score, _n, target, target_a, target_b in sorted(directs, key=lambda d: d[:2]):
            plan = [(source, _planned_wings(source, profile, removed=(bad_fat,))),
                    (target, _planned_wings(target, profile, _pon_override(source_pon, target_a, target_b)))]
            if not _improves(plan, profile, ctx, dist_calc, topo):
                ctx.block("direct-move", "NO_NET_IMPROVEMENT", source.name)
                continue
            src_before, dst_before = len(source.fats), len(target.fats)
            for fdt, wings in plan:
                _commit_wings(fdt, wings, profile, roads, dist_calc, topo)
            bad_fat.allocation_type = "chain-repaired"
            _record_repair_move(bad_fat)
            logger.log(
                f"[FDT-MOVE] FAT={bad_fat.name} FROM={source.name} TO={target.name} "
                f"SOURCE_BEFORE={src_before} TARGET_BEFORE={dst_before} "
                f"SOURCE_AFTER={len(source.fats)} TARGET_AFTER={len(target.fats)} "
                f"REASON=CHAIN_REPAIR_DIRECT_MOVE"
            )
            logger.log(
                f"CHAIN-REPAIR move: {bad_fat.name} {source.name} → {target.name}; "
                f"broken hop {prev_name}→{bad_fat.name} was {bad_dist:.0f}m > {limit:.0f}m."
            )
            return [source, target]

        # 3) Relay swap with a full neighbour, capacity-neutral. The return
        #    FAT keeps its own PON.
        swaps = []
        for target in fdts:
            if target is source:
                continue
            for return_fat in list(target.fats):
                if not _repair_budget_left(return_fat):
                    continue
                return_pon = _pon_of(return_fat)
                target_insert = _best_valid_wing_insertion(
                    target, bad_fat, dist_calc=dist_calc, topo=topo, remove_fat=return_fat,
                    pon=source_pon, profile=profile, ctx=ctx,
                )
                if target_insert is None:
                    continue
                source_insert = _best_valid_wing_insertion(
                    source, return_fat, dist_calc=dist_calc, topo=topo, remove_fat=bad_fat,
                    pon=return_pon, profile=profile, ctx=ctx,
                )
                if source_insert is None:
                    continue
                swaps.append((target_insert[0] + source_insert[0], len(swaps), target, return_fat,
                              return_pon, target_insert, source_insert))

        for _score, _n, target, return_fat, return_pon, (_tc, t_a, t_b), (_sc, s_a, s_b) in sorted(
                swaps, key=lambda s: s[:2]):
            plan = [(source, _planned_wings(source, profile, _pon_override(return_pon, s_a, s_b),
                                            removed=(bad_fat,))),
                    (target, _planned_wings(target, profile, _pon_override(source_pon, t_a, t_b),
                                            removed=(return_fat,)))]
            if not _improves(plan, profile, ctx, dist_calc, topo):
                ctx.block("relay-swap", "NO_NET_IMPROVEMENT", source.name)
                continue
            src_before, dst_before = len(source.fats), len(target.fats)
            for fdt, wings in plan:
                _commit_wings(fdt, wings, profile, roads, dist_calc, topo)
            bad_fat.allocation_type = "chain-relay-swap-out"
            return_fat.allocation_type = "chain-relay-swap-in"
            _record_repair_move(bad_fat, return_fat)
            logger.log(
                f"[FDT-MOVE] FAT={bad_fat.name} FROM={source.name} TO={target.name} "
                f"SOURCE_BEFORE={src_before} TARGET_BEFORE={dst_before} "
                f"SOURCE_AFTER={len(source.fats)} TARGET_AFTER={len(target.fats)} "
                f"REASON=CHAIN_REPAIR_RELAY_SWAP (paired with {return_fat.name} "
                f"{target.name}→{source.name}, capacity-neutral)"
            )
            logger.log(
                f"CHAIN-REPAIR swap: {bad_fat.name} {source.name} → {target.name}; "
                f"{return_fat.name} {target.name} → {source.name}."
            )
            return [source, target]
        memo.record(key, source, _violation_points(source, [bad_fat]), fdts, dist_calc)
    return None


def _try_cluster_relay(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                       memo: Optional[_FailureMemo] = None):
    # No single-FAT move, swap or reorder fixed any violation. When the
    # broken hop leads into a small cluster, move the whole tail.
    memo = memo or _FailureMemo(False)
    for _, source, wing_label, idx, bad_fat, _bd, _lim, _prev in violations:
        key = (id(bad_fat), id(source))
        if bad_fat not in source.fats or memo.failed(key):
            continue
        touched: List[FDT] = []
        if _cluster_relay_repair(
            source, wing_label, idx, fdts, logger,
            roads=roads, dist_calc=dist_calc, topo=topo, profile=profile, ctx=ctx,
            touched=touched,
        ):
            return touched
        cluster = _ordered_wing_fats(source, wing_label)[idx:]
        memo.record(key, source, _violation_points(source, cluster), fdts, dist_calc)
    return None


def _try_cascade_relay(violations, fdts, logger, profile, ctx, roads, dist_calc, topo,
                       memo: Optional[_FailureMemo] = None):
    # A committed cascade changes several FDTs, so the violation list is stale
    # after it: return, and let the caller detect afresh.
    memo = memo or _FailureMemo(False)
    for _, source, _wing_label, _, bad_fat, _bd, _lim, _prev in violations:
        key = (id(bad_fat), id(source))
        if bad_fat not in source.fats or memo.failed(key):
            continue
        touched: List[FDT] = []
        if _cascade_relay_repair(
            bad_fat, source, fdts, logger,
            roads=roads, dist_calc=dist_calc, topo=topo,
            max_depth=4, profile=profile, ctx=ctx, touched=touched,
        ):
            return touched
        memo.record(key, source, _violation_points(source, [bad_fat]), fdts, dist_calc)
    return None


MAX_CASCADE_RELAY_NEIGHBOURS = 8
MAX_CASCADE_RELAY_EVALUATIONS = 1500


class _CascadeBudgetExhausted(Exception):
    """The cascade DFS used up MAX_CASCADE_RELAY_EVALUATIONS insertion checks."""


def _anchor_distance(fdt_a: FDT, fdt_b: FDT, dist_calc=None) -> float:
    """Straight-line distance between two FDT anchors — the supported ranking
    for the cascade's neighbour order (it only orders the search; every
    candidate placement is still judged on the routing graph)."""
    return _straight_distance(fdt_a.geometry, fdt_b.geometry, dist_calc)


def _cascade_relay_repair(
    bad_fat: FAT,
    source: FDT,
    fdts: List[FDT],
    logger: PerformanceLogger,
    roads: Optional[Dict[int, 'RoadSegment']] = None,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    max_depth: int = 4,
    profile: Optional['CapacityProfile'] = None,
    ctx: Optional[RepairContext] = None,
    touched: Optional[List[FDT]] = None,
) -> bool:
    """Multi-hop relay: push a chain of donations toward a receiver with slack.

    Chain shape (depth k):
        bad_fat -> FDT_1 (displaces f_1) -> FDT_2 (displaces f_2) -> ... -> FDT_k
    where FDT_k has spare capacity and every step is a legal, fully valid wing
    insertion. Each FDT appears at most once; intermediates are
    capacity-neutral.

    Floor backfill: when ``source`` sits exactly at MIN, a FAT from another
    FDT above MIN that legally fits into ``source`` (with bad_fat already out)
    is planned first, so source ends at MIN rather than below it. A source
    already below MIN is refused: one FAT in for one out would leave it there.

    Planned against the current state and committed only when the whole plan —
    backfill, every relay step and the final receiver — is valid and passes
    _improves: every receiver's PON is fully valid, capacities stay within
    [MIN, MAX], every FAT keeps its PON and appears exactly once, and every
    FAT that changes owner has move budget left. On False, nothing has
    changed. RepairBudgetExhausted and DesignCancelledError propagate, also
    with nothing changed. ``touched`` (optional) receives the changed FDTs.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    ctx = default_context(ctx)
    if bad_fat not in source.fats:
        return False
    if not _repair_budget_left(bad_fat):
        ctx.block("cascade-relay", "MOVE_BUDGET_EXHAUSTED", source.name)
        return False
    floor = profile.min_fat_per_fdt
    if len(source.fats) < floor:
        ctx.block("cascade-relay", "SOURCE_BELOW_MINIMUM_CAPACITY", source.name)
        return False

    source_wings = _planned_wings(source, profile, removed=(bad_fat,))
    backfill = None
    if len(source.fats) == floor:
        backfill = _plan_floor_backfill(bad_fat, source, fdts, profile, ctx, dist_calc, topo)
        if backfill is None:
            ctx.block("cascade-relay", "SOURCE_AT_OR_BELOW_MINIMUM_CAPACITY", source.name)
            return False
        source_wings = backfill[3]

    excluded = {id(source)} | ({id(backfill[0])} if backfill else set())
    neighbours = sorted(
        [f for f in fdts if id(f) not in excluded],
        key=lambda f: _anchor_distance(source, f, dist_calc),
    )[:MAX_CASCADE_RELAY_NEIGHBOURS]

    local = [0]

    def _insertion(fdt: FDT, fat: FAT, **kwargs):
        if local[0] >= MAX_CASCADE_RELAY_EVALUATIONS:
            raise _CascadeBudgetExhausted
        local[0] += 1
        return _best_valid_wing_insertion(fdt, fat, dist_calc=dist_calc, topo=topo,
                                          profile=profile, ctx=ctx, **kwargs)

    def dfs(carry_fat: FAT, chain: list, remaining: int):
        """Yield every complete relay chain of at most ``remaining`` steps."""
        carry_pon = _pon_of(carry_fat)
        for cand in neighbours:
            if any(cand is step[0] for step in chain):
                continue
            # Case A: cand has spare capacity — absorb carry_fat, done.
            if len(cand.fats) < profile.max_fat_per_fdt:
                insert = _insertion(cand, carry_fat, pon=carry_pon)
                if insert is not None:
                    yield chain + [(cand, carry_fat, insert[1], insert[2], carry_pon)]
            if remaining <= 1:
                continue
            # Case B: cand displaces one of its own FATs of the same PON onward
            # (farthest first, fan-out capped), which must have budget left.
            cand_fats_sorted = sorted(
                [f for f in cand.fats if _pon_of(f) == carry_pon and _repair_budget_left(f)],
                key=lambda ff: _distance_to_fdt_anchor(ff, cand, dist_calc=dist_calc, topo=topo, roads=roads),
                reverse=True,
            )
            for displaced in cand_fats_sorted[:6]:
                insert = _insertion(cand, carry_fat, remove_fat=displaced, pon=carry_pon)
                if insert is None:
                    continue
                yield from dfs(displaced, chain + [(cand, carry_fat, insert[1], insert[2], carry_pon)],
                               remaining - 1)

    def _as_plan(chain: list) -> List[Tuple[FDT, Dict[str, List[FAT]]]]:
        plan = [(source, source_wings)]
        if backfill is not None:
            plan.append((backfill[0], backfill[2]))
        for i, (fdt_step, _carry, wa, wb, step_pon) in enumerate(chain):
            removed = (chain[i + 1][1],) if i + 1 < len(chain) else ()
            plan.append((fdt_step, _planned_wings(fdt_step, profile, _pon_override(step_pon, wa, wb), removed)))
        return plan

    chain = plan = None
    seen_chains = set()
    try:
        for depth in range(1, max_depth + 1):
            for candidate in dfs(bad_fat, [], depth):
                signature = tuple((id(step[0]), id(step[1])) for step in candidate)
                if signature in seen_chains:      # shorter chains reappear at each depth
                    continue
                seen_chains.add(signature)
                candidate_plan = _as_plan(candidate)
                if _improves(candidate_plan, profile, ctx, dist_calc, topo):
                    chain, plan = candidate, candidate_plan
                    break
            if chain is not None:
                break
    except _CascadeBudgetExhausted:
        ctx.block("cascade-relay", "LOCAL_SEARCH_CAP", source.name)
        return False
    if chain is None:
        ctx.block("cascade-relay", "NO_RELAY_CHAIN", source.name)
        return False

    # ── Commit the whole plan ────────────────────────────────────────────────
    src_before = len(source.fats)
    donor_before = len(backfill[0].fats) if backfill is not None else 0
    for fdt, wings in plan:
        _commit_wings(fdt, wings, profile, roads, dist_calc, topo)
    moved = [bad_fat] + [step[1] for step in chain[1:]]
    if backfill is not None:
        donor, backfill_fat = backfill[0], backfill[1]
        moved.append(backfill_fat)
        backfill_fat.allocation_type = "cascade-floor-backfill"
        logger.log(
            f"[FDT-MOVE] FAT={backfill_fat.name} FROM={donor.name} "
            f"TO={source.name} SOURCE_BEFORE={donor_before} TARGET_BEFORE={src_before} "
            f"SOURCE_AFTER={len(donor.fats)} TARGET_AFTER={len(source.fats)} "
            f"REASON=CASCADE_FLOOR_BACKFILL (frees {source.name} to donate "
            f"{bad_fat.name} without breaching the floor)"
        )
    logger.log(
        f"[FDT-MOVE] FAT={bad_fat.name} FROM={source.name} "
        f"TO=<cascade depth {len(chain)}> SOURCE_BEFORE={src_before} "
        f"SOURCE_AFTER={len(source.fats)} REASON=CHAIN_REPAIR_CASCADE_RELAY"
    )
    step_names = [f"{source.name}:{bad_fat.name}"]
    for fdt_step, incoming_fat, _wa, _wb, _pon in chain:
        incoming_fat.allocation_type = "chain-cascade-relay"
        step_names.append(f"→ {fdt_step.name}:{incoming_fat.name}")
    _record_repair_move(*moved)
    if touched is not None:
        touched.extend(fdt for fdt, _w in plan)
    logger.log("CHAIN-REPAIR cascade (depth %d): %s" % (len(chain), " ".join(step_names)))
    return True


def _plan_floor_backfill(bad_fat: FAT, source: FDT, fdts: List[FDT], profile: 'CapacityProfile',
                         ctx: RepairContext, dist_calc=None, topo=None):
    """Pick the FAT that refills ``source`` after bad_fat leaves, or None.

    Donors are FDTs above MIN, nearest first; the first donor with any legal
    candidate wins (cheapest insertion within it). The candidate must fit
    source's wings with bad_fat already removed, must have move budget left,
    and its removal must not worsen the donor's PON. Pure: returns
    ``(donor, fat, donor_wings, source_wings)`` and changes nothing.
    """
    floor = profile.min_fat_per_fdt
    donors = sorted([f for f in fdts if f is not source and len(f.fats) > floor],
                    key=lambda f: _anchor_distance(source, f, dist_calc))
    for donor in donors:
        best = None
        for cand in list(donor.fats):
            if cand is bad_fat or not _repair_budget_left(cand):
                continue
            cand_pon = _pon_of(cand)
            insertion = _best_valid_wing_insertion(
                source, cand, dist_calc=dist_calc, topo=topo, remove_fat=bad_fat,
                pon=cand_pon, profile=profile, ctx=ctx,
            )
            if insertion is None or (best is not None and insertion[0] >= best[0]):
                continue
            if not _removal_keeps_pon(donor, cand, profile, ctx, dist_calc=dist_calc, topo=topo):
                continue
            best = (insertion[0], cand, insertion[1], insertion[2], cand_pon)
        if best is not None:
            _cost, cand, wa, wb, cand_pon = best
            return (donor, cand,
                    _planned_wings(donor, profile, removed=(cand,)),
                    _planned_wings(source, profile, _pon_override(cand_pon, wa, wb), removed=(bad_fat,)))
    return None


# ── Cluster relay [B2B corrective plan, chunk 3] ─────────────────────────────
# Every other repair here moves ONE FAT. A wing whose broken hop leads into a
# small cluster (two FATs on a side road far from the rest of the wing) cannot
# be fixed that way: moving either FAT alone leaves the other stranded, and the
# owning FDT is often at MIN so a direct move is refused. On the reference run
# that left FDT-12 Wing A with a 543 m hop into a two-FAT cluster on road 20
# through every convergence pass. The cluster has to move as a unit, with the
# receiving FDT handing back as many FATs as capacity requires.

MAX_CLUSTER_RELAY_SIZE = 3


def _place_fats_in_pon(
    fdt: FDT,
    base_lo: List[FAT],
    base_hi: List[FAT],
    incoming: List[FAT],
    profile: 'CapacityProfile',
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    ctx: Optional[RepairContext] = None,
) -> Optional[Tuple[float, List[FAT], List[FAT]]]:
    """Place ``incoming`` into one PON's two wings of ``fdt`` so that BOTH
    wings satisfy every hard hop rule; return the cheapest ``(cost, lo, hi)``
    or None. Pure: nothing on ``fdt`` is mutated.

    Each FAT is inserted at the cheapest valid position, trying every arrival
    order of ``incoming`` (at most 3! = 6 orders), and each resulting wing is
    then re-sequenced hop-optimally. An incoming FAT out of hop reach of the
    anchor, the wing members and the other incoming FATs cannot be placed at
    all (_within_hop_reach), so that case returns None before any search.
    """
    for fat in incoming:
        others = base_lo + base_hi + [f for f in incoming if f is not fat]
        if not _within_hop_reach(fdt, fat, others, dist_calc):
            return None
    if ctx is not None:
        ctx.spend()
    best: Optional[Tuple[float, List[FAT], List[FAT]]] = None
    for arrival in itertools.permutations(incoming):
        lo, hi = list(base_lo), list(base_hi)
        placed = True
        for fat in arrival:
            choice = None
            for which, wing in (("lo", lo), ("hi", hi)):
                if len(wing) >= profile.max_fat_per_wing:
                    continue
                for pos in range(len(wing) + 1):
                    trial = wing[:pos] + [fat] + wing[pos:]
                    if not _wing_chain_is_valid(fdt, trial, dist_calc=dist_calc, topo=topo):
                        continue
                    cost = _wing_chain_cost(fdt, trial, dist_calc=dist_calc, topo=topo)
                    if choice is None or cost < choice[0]:
                        choice = (cost, which, trial)
            if choice is None:
                placed = False
                break
            if choice[1] == "lo":
                lo = choice[2]
            else:
                hi = choice[2]
        if not placed:
            continue
        lo = _optimal_wing_order(fdt, lo, dist_calc=dist_calc, topo=topo)
        hi = _optimal_wing_order(fdt, hi, dist_calc=dist_calc, topo=topo)
        if not (_wing_chain_is_valid(fdt, lo, dist_calc=dist_calc, topo=topo)
                and _wing_chain_is_valid(fdt, hi, dist_calc=dist_calc, topo=topo)):
            continue
        cost = (_wing_chain_cost(fdt, lo, dist_calc=dist_calc, topo=topo)
                + _wing_chain_cost(fdt, hi, dist_calc=dist_calc, topo=topo))
        if best is None or cost < best[0]:
            best = (cost, lo, hi)
    return best


def _cluster_relay_repair(
    source: FDT,
    wing_label: str,
    break_idx: int,
    fdts: List[FDT],
    logger: PerformanceLogger,
    roads: Optional[Dict[int, 'RoadSegment']] = None,
    dist_calc: Optional['DistanceCalculator'] = None,
    topo: Optional['RoadTopologyEngine'] = None,
    profile: Optional['CapacityProfile'] = None,
    ctx: Optional[RepairContext] = None,
    touched: Optional[List[FDT]] = None,
) -> bool:
    """Move the stranded tail of a wing (the FAT at ``break_idx`` and every FAT
    after it) to another FDT as one unit, taking back as many FATs as both
    FDTs' MIN/MAX capacity requires.

    Accepted only when the source's and the target's wings of that PON are all
    fully valid afterwards (length limit AND detour rule), so the relay can
    neither leave the source broken nor push the problem into the target.
    Capacity, PON scope (spec §A.6) and the per-FAT move budget are the same
    rules every other ownership repair obeys. Deterministic: candidates are
    ranked by total chain cost, then target name, then returned FAT names.
    """
    profile = profile or CAPACITY_PROFILES[PONArchitecture.SINGLE_PON]
    pon = WING_TO_PON.get(wing_label, 1)
    if pon not in PON_WINGS:
        return False
    wing_lo, wing_hi = PON_WINGS[pon]
    cluster = _ordered_wing_fats(source, wing_label)[break_idx:]
    if not cluster or len(cluster) > MAX_CLUSTER_RELAY_SIZE:
        return False
    if not all(_repair_budget_left(f) for f in cluster):
        if ctx is not None:
            ctx.block("cluster-relay", "MOVE_BUDGET_EXHAUSTED", source.name)
        return False
    k = len(cluster)
    in_cluster = {id(f) for f in cluster}
    src_lo = [f for f in _ordered_wing_fats(source, wing_lo) if id(f) not in in_cluster]
    src_hi = [f for f in _ordered_wing_fats(source, wing_hi) if id(f) not in in_cluster]

    best = None
    for target in fdts:
        if target is source:
            continue
        n_s, n_t = len(source.fats), len(target.fats)
        m_min = max(0, profile.min_fat_per_fdt - (n_s - k), n_t + k - profile.max_fat_per_fdt)
        m_max = min(k, n_t + k - profile.min_fat_per_fdt)
        if m_min > m_max:
            continue
        tgt_lo = _ordered_wing_fats(target, wing_lo)
        tgt_hi = _ordered_wing_fats(target, wing_hi)
        pool = [f for f in tgt_lo + tgt_hi if _repair_budget_left(f)]
        for m in range(m_min, m_max + 1):
            for returning in itertools.combinations(pool, m):
                out = {id(f) for f in returning}
                placed_t = _place_fats_in_pon(
                    target, [f for f in tgt_lo if id(f) not in out],
                    [f for f in tgt_hi if id(f) not in out], cluster, profile,
                    dist_calc=dist_calc, topo=topo, ctx=ctx)
                if placed_t is None:
                    continue
                placed_s = _place_fats_in_pon(
                    source, src_lo, src_hi, list(returning), profile,
                    dist_calc=dist_calc, topo=topo, ctx=ctx)
                if placed_s is None:
                    continue
                key = (placed_t[0] + placed_s[0], target.name,
                       tuple(sorted(f.name for f in returning)))
                if best is None or key < best[0]:
                    best = (key, target, list(returning), placed_t, placed_s)

    if best is None:
        return False

    _key, target, returning, (_ct, t_lo, t_hi), (_cs, s_lo, s_hi) = best
    src_before, dst_before = len(source.fats), len(target.fats)
    cluster_names = [f.name for f in cluster]
    returning_names = [f.name for f in returning]
    out_t = {id(f) for f in returning}
    source.fats = [f for f in source.fats if id(f) not in in_cluster]
    target.fats = [f for f in target.fats if id(f) not in out_t]
    _apply_explicit_wing_order(source, [], [], dist_calc=dist_calc, topo=topo, roads=roads,
                               wings={wing_lo: s_lo, wing_hi: s_hi}, profile=profile)
    _apply_explicit_wing_order(target, [], [], dist_calc=dist_calc, topo=topo, roads=roads,
                               wings={wing_lo: t_lo, wing_hi: t_hi}, profile=profile)
    for fat in cluster:
        fat.allocation_type = "chain-cluster-relay-out"
    for fat in returning:
        fat.allocation_type = "chain-cluster-relay-in"
    _record_repair_move(*cluster, *returning)
    if touched is not None:
        touched.extend([source, target])
    logger.log(
        f"[FDT-MOVE] FATS={cluster_names} FROM={source.name} TO={target.name} "
        f"SOURCE_BEFORE={src_before} TARGET_BEFORE={dst_before} "
        f"SOURCE_AFTER={len(source.fats)} TARGET_AFTER={len(target.fats)} "
        f"REASON=CHAIN_REPAIR_CLUSTER_RELAY (returned {returning_names or 'none'} "
        f"{target.name}->{source.name})"
    )
    return True
