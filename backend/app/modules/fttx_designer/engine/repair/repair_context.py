"""Shared work budget, progress checkpoints and state snapshots for the
wing-chain repair passes.

Every repair here is a search: for each over-limit hop, try candidate
placements in other FDTs. On a dense Dual-PON area with dozens of hops no
placement can fix, those searches are what kept a run on "Wing Assignment" for
eight minutes with no progress, no cancellation and thousands of identical
log lines. ``RepairContext`` bounds them as one stage:

  * ``spend()`` charges one expensive candidate check (an insertion search or
    a cluster placement) against a deterministic evaluation cap and a
    monotonic deadline, and raises ``RepairBudgetExhausted`` once either runs
    out. Repairs plan before they commit, so an exhausted search leaves the
    design exactly as it was.
  * ``tick()`` calls the pipeline's checkpoint at most every
    ``checkpoint_interval_s`` seconds. The pipeline's checkpoint reports
    progress and raises ``DesignCancelledError`` when the user cancelled, so
    cancellation reaches the inner loops instead of waiting for the stage to
    end.
  * ``block()`` counts refused moves by kind and reason so the caller logs one
    summary per stage instead of one line per attempt.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from ..config import WING_REPAIR_DEADLINE_S, WING_REPAIR_MAX_EVALUATIONS


class RepairBudgetExhausted(Exception):
    """The repair stage used up its evaluation cap or its deadline.

    Deliberately not an FTTXError: it is control flow inside the repair
    passes, caught there, and must never be mistaken for a validation result.
    """


@dataclass
class RepairContext:
    max_evaluations: int = WING_REPAIR_MAX_EVALUATIONS
    deadline_s: float = WING_REPAIR_DEADLINE_S
    checkpoint: Optional[Callable[[str], None]] = None
    clock: Callable[[], float] = time.monotonic
    checkpoint_interval_s: float = 2.0
    stage: str = "Wing repair"

    evaluations: int = 0
    stop_reason: Optional[str] = None
    attempted: int = 0
    committed: int = 0
    blocked: Counter = field(default_factory=Counter)
    blocked_fdts: Dict[Tuple[str, str], Counter] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.started = self.clock()
        self._last_checkpoint = self.started

    @property
    def elapsed(self) -> float:
        return self.clock() - self.started

    @property
    def exhausted(self) -> bool:
        return self.stop_reason is not None

    def progress_message(self) -> str:
        return (f"{self.stage}: {self.evaluations:,} candidate checks, "
                f"{self.elapsed:.0f}s")

    def tick(self, force: bool = False) -> None:
        """Throttled checkpoint. May raise DesignCancelledError."""
        if self.checkpoint is None:
            return
        now = self.clock()
        if force or now - self._last_checkpoint >= self.checkpoint_interval_s:
            self._last_checkpoint = now
            self.checkpoint(self.progress_message())

    def spend(self, n: int = 1) -> None:
        """Charge ``n`` candidate checks, or raise RepairBudgetExhausted."""
        self.tick()
        if self.stop_reason is None:
            if self.evaluations + n > self.max_evaluations:
                self.stop_reason = (f"evaluation cap ({self.max_evaluations:,} "
                                    f"candidate checks)")
            elif self.elapsed >= self.deadline_s:
                self.stop_reason = f"deadline ({self.deadline_s:.0f}s)"
        if self.stop_reason is not None:
            raise RepairBudgetExhausted(self.stop_reason)
        self.evaluations += n

    def block(self, kind: str, reason: str, fdt_name: str) -> None:
        key = (kind, reason)
        self.blocked[key] += 1
        self.blocked_fdts.setdefault(key, Counter())[fdt_name] += 1

    def blocked_summary(self, top: int = 5) -> List[str]:
        rows = []
        for (kind, reason), count in sorted(self.blocked.items(),
                                            key=lambda kv: (-kv[1], kv[0])):
            worst = ", ".join(f"{name} x{n}" for name, n in
                              sorted(self.blocked_fdts[(kind, reason)].items(),
                                     key=lambda kv: (-kv[1], kv[0]))[:top])
            rows.append(f"{kind} {reason}: {count} (most: {worst})")
        return rows


def default_context(ctx: Optional[RepairContext]) -> RepairContext:
    return ctx if ctx is not None else RepairContext()


# ── Whole-design snapshots ───────────────────────────────────────────────────
# The convergence loop re-runs capacity rebalancing and wing assignment on
# every pass, and those rewrite FDT anchors as well as membership. Retaining
# the best pass therefore restores every attribute of every FDT and FAT in
# place — object identity is preserved, so references held elsewhere stay
# valid — rather than trying to re-derive state from membership alone.

def _copy_attrs(obj) -> dict:
    saved = {}
    for key, value in vars(obj).items():
        if isinstance(value, list):
            value = list(value)
        elif isinstance(value, dict):
            value = dict(value)
        saved[key] = value
    return saved


def snapshot_design(fdts: List) -> tuple:
    fats = [f for fdt in fdts for f in fdt.fats]
    return (list(fdts),
            [(fdt, _copy_attrs(fdt)) for fdt in fdts],
            [(fat, _copy_attrs(fat)) for fat in fats])


def restore_design(snapshot: tuple) -> List:
    fdts, fdt_states, fat_states = snapshot
    for obj, saved in fdt_states + fat_states:
        current = vars(obj)
        current.clear()
        current.update(_copy_attrs_from(saved))
    return list(fdts)


def _copy_attrs_from(saved: dict) -> dict:
    # Restore copies, so the snapshot itself is never aliased by live objects
    # and can be restored again.
    return {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
            for k, v in saved.items()}
