# Chunk 0.8 — PF-3 investigation (B2B_TOO_LONG on the auto-designed reference network)

**Status: blocked on a policy decision (DC-15).** Root cause identified with evidence. **No code changed in this chunk.**

## Acceptance criteria and outcome

| Criterion | Outcome |
|---|---|
| Reproduce in isolation; compare engine length, geometry length and stored length | **Met.** All three agree, for example 289.69 / 289.8 / 289.8 m; no backtracking in any geometry (`evidence/chunk-0.8/b2b-lengths.txt`) |
| Root cause from evidence | **Met.** See below. Hypothesis 1 (geometry longer than the engine's measure) was **rejected** by that evidence |
| Fix, regression test, PF-3 marker removed, D6 probes run | **Not met: blocked** on DC-15 (policy) |
| CI green | Unchanged from 0.7 (1135 passed, 5 skipped, 5 xfailed); nothing changed |

## Root cause: integration-contract mismatch

1. **The engine** (and your original script, line 236) runs with `ALLOW_DOCUMENTED_B2B_EXCEPTIONS = True`. A box-to-box hop
   that survives every repair but exceeds 250 m becomes a **documented exception**. It's tagged `length_exception=True`, with
   `length_limit_m=250`, `length_excess_m=39.69` and `exception_cost_estimate=2579.61`. The design completes, and the engine logs
   "**These require engineering sign-off before build.**" OpSyn's FTTx run settings already expose this as the toggle
   "Allow documented cable-length exceptions".
2. **OpSyn's adapter** (`design/adapters.py:281-286`) keeps only `fdt_code, wing, tap_sequence, cable_type, cable_arch`. The
   four exception fields are **dropped**.
3. **OpSyn's validation** (`design/validation_service.py:77-90`) then sees an ordinary over-length cable and raises
   `B2B_TOO_LONG` as a blocking **ERROR**. `submit_design` refuses it, so the engineering sign-off the engine asks for can never happen.

The geometry, measurement and engine are all correct. The exception's meaning is lost at the OpSyn boundary.

Observed again: the number of exceptions depends on process context (1 in this isolated run, 1–2 earlier), which is consistent with
engine state carrying over between runs in one process (noted in 0.7, not pursued).

## Decision needed: DC-15 (how OpSyn treats a documented engine exception)

| Option | Behaviour | Notes |
|---|---|---|
| **1. Carry it through to sign-off** (recommended) | The adapter keeps the exception fields on the cable. Validation reports a documented exception as a **WARNING** `B2B_LENGTH_EXCEPTION` (excess, cost), not an ERROR, so the design can be submitted. The engineering review step is the sign-off, with the exception shown in the review. The exception counts only while the cable's current length is within `limit + documented excess`, so a manual edit that lengthens it, or any undocumented over-length cable, stays an ERROR | Matches the engine's and your original's intent ("requires engineering sign-off") and the review plan's "validation findings with approval context" |
| 2. Disable exceptions for auto design | Auto-design runs force `allow_documented_b2b_exceptions=False`; the engine then refuses such designs outright | Auto design fails on this layout again; contradicts the run toggle |
| 3. Keep blocking | No change | The D6 identity probes stay blocked |

Option 1 would need, in a resumed chunk:
- the adapter attributes;
- a validation rule (WARNING for a documented, unchanged exception; ERROR otherwise);
- tests for both, plus a manual-edit case;
- removal of the PF-3 marker;
- a run of the D6 probes.

No migration is needed, because the attributes are already JSONB.

## Files changed

Only `docs/reports/module-restructuring/{chunk-0.8.md, implementation-ledger.md, evidence/chunk-0.8/}`. The diagnostic ran from a scratch
mount outside the repo; a copy is kept as `evidence/chunk-0.8/diagnostic_test_pf3.py.txt`.

## Skills used

- `systematic-debugging`: measured every length at each boundary (engine, geometry, database) before forming a hypothesis; the first hypothesis was
  rejected by evidence; stopped at a policy conflict instead of choosing a rule.
- `verification-before-completion`: claims quoted from output and code lines.

---

# Resumed with DC-15 = 1, carry through to sign-off (2026-11-05)

**Status: implemented and verified; PF-3 resolved; CI green. Awaiting approval.**

## Implemented

| File | Change |
|---|---|
| `backend/app/modules/design/adapters.py` | `_length_exception()`: when the engine's b2b feature has `length_exception=True`, carry `length_exception`, `length_limit_m`, `length_excess_m` and `exception_cost_estimate` onto the cable's attributes. Nothing for in-limit hops |
| `backend/app/modules/design/validation_service.py` | New `B2B_LENGTH_EXCEPTION` **WARNING** (excess, cost, "needs sign-off in review") when an over-limit hop is documented and its current length is within `limit + documented excess + tolerance`. Anything else over the limit stays `B2B_TOO_LONG` **ERROR**. Header documents the new code |
| `backend/tests/unit/test_adapter_b2b_length_exception.py` (new) | Adapter carries the fields; in-limit hops carry none |
| `backend/tests/integration/test_b2b_length_exception_db.py` (new) | Undocumented → ERROR and submit refused; documented → WARNING with metadata and 0 errors; real `EDIT_CABLE_GEOM` redraw longer → ERROR again (attributes survive the edit), undo → WARNING; documented design submitted (PENDING, UNDER_REVIEW) |
| `backend/tests/integration/test_reference_journey_db.py` | PF-3 marker removed |

No migration (JSONB attributes). No frontend change: the warning appears through the existing issues list. That is **not verified in a browser** in this chunk.

## Verified

- **Red before green:** with the code stashed back to HEAD, the new tests fail where expected (adapter `KeyError`; documented case still an ERROR;
  submission refused). With the code, 6/6 pass.
- **End to end:** the reference auto journey now runs engine → adapter → DB → validation → approval → deployment → promotion with no
  skips.
- **Full CI job:** **1142 passed, 3 skipped, 6 xfailed, exit 0**. Only the static endpoint skips remain.

## D6 now proven behaviourally (gaps for chunk 1.4)

- **The approved BOQ buys the reused pole:** its items include `Pole (existing)`.
- **Promotion duplicates it:** the original `REF-POLE-EX1` stays live and intact (no data loss), *and* the design's copy `POLE-001`
  (`existing=true`, `live_asset_code=REF-POLE-EX1`) also becomes a live ACTIVE pole at the same position.

Both are strict xfails, the acceptance tests for chunk 1.4.

## Skills used

- `systematic-debugging`: a diagnostic resolved an ambiguous assertion (pytest truncation) before any conclusion.
- `verification-before-completion`: red/green, `--runxfail` and the full CI job.
- `opsyn-gis-lifecycle`: approval sign-off semantics and real PostGIS.
