# Chunk 1.2 — Approval decisions concurrency-safe and revision-checked

**Status: implemented and verified; complete under the continuous-execution authorisation.**

## What changed

| File | Change |
|---|---|
| `backend/app/modules/approval/service.py` | `decide` locks the request and its open step (`SELECT … FOR UPDATE`), so simultaneous decisions are serialised. An optional `step_no` (the step the reviewer saw) is checked against the open step, giving 409 if it has moved on. A request whose `subject_id` is no longer the design's `current_version_id` is **stale**, giving 409 |
| `backend/app/modules/approval/router.py` | `DecideRequest.step_no: Optional[int]` (≥ 1), passed through; older clients still work |
| `backend/tests/integration/test_approval_concurrency_db.py` (new) | Two real connections deciding the same step at once; a stale request after reopen |

## Evidence

- **The race existed (HEAD, scratch test, 3/3 runs):** two concurrent decisions on step 1 **both** returned success. The second silently
  overwrote the first's decider and time, with duplicate audit entries and notifications.
- **Fixed:** exactly one decision lands and the other gets 409; steps end `[(1, APPROVED), (2, PENDING)]`. 8/8 runs.
- **Stale request:** at HEAD the decision `DID NOT RAISE`; now 409 "This request is for an earlier version of the design", and the request
  stays PENDING.
- **Regression:** approval, deployment, reference-journey and B2B-exception suites: 26 passed, 4 xfailed.
- **Full CI: 1170 passed, 3 skipped, 5 xfailed, exit 0.**

Test-side defects found and fixed while verifying:
- an ambiguous column in the verification query;
- `asyncio.gather` re-raising before the second session finished (now `return_exceptions=True`);
- cleanup deleting the test project, which approval notifications reference: the cleanup rolled back and left a design behind, which made
  the test alternate. Now only the design is deleted; 0 leftovers.

## Carried gap

The review UI doesn't send `step_no` yet. Without it, the lock still prevents two writes to the same step, but the second reviewer's
decision would apply to the **next** step. Wiring the UI is assigned to **chunk 1.5**, the first browser-tested chunk.

## Skills used

`systematic-debugging` (each test failure traced to its cause before changing anything), `verification-before-completion` (a race shown at
HEAD before the fix; repetition), `supabase-postgres-best-practices` (row locks: `lock-short-transactions`).
