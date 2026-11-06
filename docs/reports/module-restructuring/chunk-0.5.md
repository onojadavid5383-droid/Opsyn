# Chunk 0.5 — Plan reconciliation and revised chunk list

**Status:** complete (documents only). Awaiting approval.

## User-visible behaviour implemented

None, by design. Deliverables:
- [plan-reconciliation.md](plan-reconciliation.md):
  - a section-by-section verdict on the three historical plans;
  - 14 decisions, each with a recommended default and the chunk that needs it;
  - the revised chunk sequence.
- An updated [implementation-ledger.md](implementation-ledger.md): the provisional Group 1–6 rows are replaced by 39 numbered chunks (0.6–6.6).

## Acceptance criteria and evidence

| Criterion | Evidence |
|---|---|
| Every historical section has a verdict with reason and evidence | Reconciliation §1 (original plan, all sections and appendices), §2 (all 42 phases), §3 (FTTx integration plan) |
| Open decisions listed with defaults and timing | §4: DC-1…DC-14, covering review plan §16 plus decisions found in 0.2–0.4 (PF-2, harness, T1, dev fixture, commercial tables, separation of duties) |
| Provisional rows replaced with evidence-based chunks | Ledger: 0.6, 0.7, 1.0–1.7, 2.1–2.6, 3.1–3.7, 4.1–4.5, 5.1–5.5, 6.1–6.6, F. Generated from reconciliation §5, so both stay identical |
| First migration id from the real graph | Parsed all `backend/alembic/versions/*.py`: 92 revisions, single head `0109`, `0110` free. Every migration chunk re-checks |
| Read-only for code and data | `git status`: no changes outside `docs/reports/` since chunk 0.4 |

## Key reconciliation findings

1. **Most of the historical build plan is superseded.** Schema, models, design CRUD, auto/manual design, versions, approvals,
   deployment, promotion and their UI exist and largely pass their tests (0.3). Re-implementing phases 1–5, 21–32 or 36–39
   would build parallel replacements, which the prompt forbids.
2. **Tasks unification (historical phases 6–15) is dropped from this programme.** `task_scope` already exists and is used by
   the UI. The review plan separates work management from lifecycle records (DC-4).
3. **What remains is lifecycle control, not features:**
   - reuse instead of duplication;
   - revision-bound commercial baselines;
   - field submissions, variations and evidence;
   - acceptance;
   - idempotent, atomic handover;
   - tenant-safe references;
   - operational capacity and provenance.
4. **The FTTx integration plan is structurally done** (no QGIS, engine ported, runs, wizard). It lacks golden-output regression
   tests, which bears on PF-2, a dedicated queue (deferred to scale work) and provenance stamping (DC-13).
5. **Ordering changes against the review plan:**
   - The tenant-safe references fix (T1, proven in 0.4) moves from Group 6 to **1.0**, so later migrations don't repeat the gap.
   - The harness (0.6) and PF-2 (0.7) come before Group 1, because D6 and the reference scenario depend on the auto path.

## Correction to an earlier report

Chunk 0.2's matrix row P2 said deployment had no publish-specific permission. That was wrong:
- `asbuilt.capture` and `network.promote` exist (migrations 0093/0094) and guard those routes;
- release, install, test and verify share `deployment.update`.

The real gap is narrower: install and verify share one permission. The row is corrected in place and marked as corrected in 0.5.

## Files changed

- `docs/reports/module-restructuring/plan-reconciliation.md` (new)
- `docs/reports/module-restructuring/chunk-0.5.md` (new)
- `docs/reports/module-restructuring/implementation-ledger.md` (rows 0.6–6.6, legend, statuses)
- `docs/reports/module-restructuring/capability-matrix.md` (row P2 correction)

## Skills used

- `opsyn-gis-lifecycle`: invariants used to judge each historical proposal.
- `supabase-postgres-best-practices`: the tenant-safe FK approach moved early.
- `verification-before-completion`: every "exists" or "missing" verdict checked against code, the migration graph or test results; the
  P2 claim was re-checked and corrected.

## Commands

- Read-only greps over `backend/app`, `backend/alembic/versions`, `frontend/src`, the plan documents and `tests/`
  (permission keys, `task_scope`, QGIS imports, provenance, Celery routes, engine tests)
- Migration graph: a Python parse of `revision` and `down_revision` across 92 files → heads `['0109']`, `0110` free

## Playwright

Not applicable (no UI change).

## Limitations

- Engine golden-output parity with the original QGIS script remains unassessed.
- The optical-engine question in the FTTx plan is outside this programme and not assessed.
- Group 4–6 chunk sizes are provisional estimates of scope; each is re-checked when it starts.

## Next dependent chunk

**0.6: lifecycle suites self-contained and running in CI.** It needs DC-2 (permission to edit the existing `*_db.py` suites
and `docker-compose.test.yml`).
