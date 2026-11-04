# Fix prompt: FTTx design stalls during wing-chain repair

Implement a focused fix for excessive runtime and ownership churn in the FTTx wing-chain repair stage. Study the existing engine and tests before changing code. Preserve existing uncommitted edits in `engine/wing_chain.py` and `backend/tests/unit/test_b2b_planning_consistency.py`.

## Observed evidence and limits

The supplied Celery log spans 2026-11-03 15:05:26 through 15:06:46. It reports many `WING_HOP_UNFIXABLE_BY_ORDER` warnings, followed by repeated `FDT-MOVE-BLOCKED` messages at the Dual-PON minimum of 14 FATs, `CASCADE_FLOOR_BACKFILL`, cascade relays and direct moves. These show active computation rather than prove a deadlock or infinite loop. The attachment contains no final exception or task outcome. Reproduce or instrument the workload before claiming the exact production cause. Do not assume the current checkout exactly matches the deployed worker.

## Code to inspect

- `backend/app/modules/fttx_designer/engine/repair/wing_repair.py`: `_repair_wing_chain_continuity`, `_cascade_relay_repair`, `_cluster_relay_repair`.
- `backend/app/modules/fttx_designer/engine/wing_chain.py`: move ledger, insertion feasibility and chain objective helpers; retain the existing local pruning changes.
- `backend/app/modules/fttx_designer/engine/pipeline.py`: five-pass final convergence, repeated continuity repair and progress/cancellation checkpoints.
- `backend/app/modules/fttx_designer/engine/final_settle.py`: post-snap and post-route repair callers.
- `backend/app/tasks/fttx_design_run.py`: progress delivery and terminal task state handling.
- `backend/tests/unit/test_b2b_planning_consistency.py`: existing network fixtures, bounded cascade search and routing repair regressions.

## Findings to address

1. `_cascade_relay_repair` commits floor backfill before finding a complete relay plan. If DFS fails or exhausts its budget, it returns False but leaves the backfill committed. This contradicts failure-as-no-change semantics and can create churn invisible to the caller's `applied` flag.
2. Cascade backfill and relay commits do not check or record the shared per-FAT ownership move budget. Direct moves, swaps and cluster relays use that ledger, so cascades bypass its termination protection.
3. The cascade evaluation cap covers DFS insertion checks only. The preceding donor/backfill scan, direct-move scans, pairwise swaps and cluster combinations can still perform substantial work. Per-candidate limits multiply across violations, 20 continuity passes, five convergence passes and final settling.
4. The cascade sweep keeps processing a violation list captured before earlier cascades changed ownership/order. It should restart detection after a successful commit.
5. Progress stays at Wing Assignment while long repair searches run. Cancellation is checked by pipeline `_update_progress`, outside these inner loops.
6. Cascade `anchor_dist` calls undefined `_fdt_to_fdt_distance`, catches the resulting exception and silently falls back. Replace this with an explicit supported distance strategy; do not invent a network-distance API.

## Implementation requirements

- Plan backfill and the complete relay against temporary state. Commit only after validating the whole proposed result. A failed search, exhausted budget or cancellation must leave ownership, wing order, sequences, traceability, allocation metadata and move ledger unchanged. If using snapshots/rollback, preserve object identity and restore every field affected by the apply helpers; prefer pure planning where practical.
- Validate the donor after removal, the source after backfill plus removal, all intermediate receivers and the final receiver. Preserve all FATs exactly once, capacity limits, wing/PON limits and each FAT's PON assignment. Preserve untouched PON wings. Handle initially underfilled sources explicitly: adding one FAT is not sufficient justification to donate one if that leaves the source below the floor.
- Check move budgets for every FAT whose owner changes, including backfill donors and displaced relay members. Charge each committed ownership change exactly once. Failed plans cost no moves. Do not reset the ledger inside repair loops or final settling.
- Add a shared bounded repair context, or an equivalent small abstraction, covering expensive candidate checks across direct moves, swaps, backfill, clusters and DFS. Combine a deterministic evaluation cap with a monotonic elapsed-time deadline. Check before expensive operations and recursion; one complete bounded operation may finish before the next check. Do not rely solely on a larger Celery timeout or smaller loop counters.
- Keep existing useful search pruning and deterministic tie-breaking. Avoid pruning that can reject a legal repair without a valid geometric/network lower bound. Do not globally cache insertion results across ownership, endpoint or graph changes without a correct invalidation key.
- Restart violation detection after a committed cascade. Track stable membership/wing/order signatures using identities or immutable IDs rather than mutable display names. Detect repeated states and lack of objective improvement. Reject or stop cycling plans; document any bounded allowance needed for intermediate redistribution. Retain the best valid state instead of silently worsening the layout.
- Wire a throttled checkpoint callback into long repair searches and every caller, including final settling. Surface stage/pass, elapsed time and evaluation counts; check cancellation promptly. Ensure cancellation exceptions propagate through fallback handlers and task cleanup. Preserve compatibility with existing callers and test doubles using optional arguments.
- On budget exhaustion, stop searching cleanly, emit one structured summary with the reason and unresolved hop details, and let existing final validation determine success/failure. Keep strict hop, detour, capacity and PON validation. Do not turn an invalid design into a successful export, raise distance limits, relax the minimum of 14, or create extra FDTs just to conceal the stall.
- Aggregate repeated blocked-move warnings per stage/pass instead of flooding logs. Include attempted/committed repairs, objective before/after, budget use, elapsed time and stop reason.

## Regression coverage and validation

Extend the existing tests with meaningful cases:

1. A legal floor backfill exists but no complete cascade does: False return and identical full state/ledger before and after.
2. Exhaustion and cancellation after a tentative backfill: identical state, cancellation propagated.
3. Successful backfill plus cascade: every FAT occurs once, all affected capacities and PON partitions remain valid, all moved FATs charged once.
4. A bad FAT, donor or displaced FAT with exhausted move budget cannot move.
5. Backfill and unsuccessful direct/swap/cluster work consume the shared budget; assert bounded evaluations without depending on wall-clock timing. Use a fake monotonic clock for deadline tests.
6. A reversible ownership cycle or stale violation snapshot terminates without repeated redistribution and retains the best valid result.
7. A realistic many-FDT Dual-PON case with most FDTs at 14 and numerous impossible 250 m hops completes the repair stage within its configured work budget and reports unresolved violations truthfully.
8. Progress checkpoints fire during inner repair work; cancellation reaches the existing cancelled terminal state. Existing final validation still rejects invalid layouts.

Run the relevant existing engine/unit tests plus these regressions in the repository's supported Python/QGIS environment. Inspect test setup and dependencies first. Report unavailable dependencies honestly. If the original uploaded layers are available, replay them and compare stage runtime, candidate counts, ownership changes and final validation outcome; otherwise state that production reproduction remains unverified.

Deliver the focused code change, regression results and a short explanation of the confirmed causes, limits and remaining data-dependent infeasibility. Avoid unrelated module restructuring or frontend redesign.
