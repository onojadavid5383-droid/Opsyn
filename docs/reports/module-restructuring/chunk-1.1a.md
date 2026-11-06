# Chunk 1.1a — PF-4: intermittent test_design_db failure

**Status: root cause found, fixed and verified (option A). Complete under the continuous-execution authorisation.**

## Root cause

Engine road ids are **0-based feature ids**. The hydrator assigned each FAT its road with

    road_id=ctx.nearest_road_id(pt) or -1          # design/hydrator.py:105

and in Python `0 or -1` is `-1`. A FAT whose nearest road happened to be feature 0 lost its road, and the street BOQ counted it as
"UNASSIGNED". Design inputs load in random-UUID order within a shared `created_at`, so **which** road got id 0 changed every run. With 8
roads in the test, the test's street was road 0 about 1 run in 8, which matches the observed 1-in-6-to-8 failure rate.

## How it was found

The first round of hypotheses (road order, hash seed, working-set order) was rejected on pass/fail counts. Those counts turned out to be
**statistically too weak**: 10 passes is still about 16% likely with the bug present. So I instrumented the decision instead. A scratch
plugin (outside the repo) logged every FAT's assigned road, its two nearest roads and the road-id→name map. The second traced run failed:

| | Street 0's road id | FAT-D-01 and FAT-D-02 assigned road | nearest-road lookup returned |
|---|---|---|---|
| failing run | **0** | **−1** → "UNASSIGNED" | **0** (correct) |
| passing run | 5 | 5 | 5; while FAT-D-03, nearest road **0** that run, got −1 (didn't affect the assertion) |

## Fix (same defect class, two places)

| File | Change |
|---|---|
| `backend/app/modules/design/hydrator.py` | `road_id if road_id is not None else -1` |
| `backend/app/modules/fttx_designer/engine/fat_generation.py` | rebalancer `_majority_road_id(...) or target.road_id` → explicit `is not None`. A majority on road 0 was discarded. **This one is inherited from your original script (line 4191)**, so the original carries the same latent bug |

A sweep of the design module and the engine for `…_id or …` fallbacks found no other integer-id instances; the remaining hits are strings or UUIDs.

## Evidence

- **Regression test** `backend/tests/unit/test_hydrator_road_zero.py`: **red at HEAD** (`assert [-1] == [0]`), green with the fix.
- `test_design_db.py`: **30 consecutive runs, 0 failures** (at the old rate, 30 straight passes would be about 2% likely).
- Engine unit tests: green (39 passed with the regression test).
- **Full CI job: 1168 passed, 3 skipped, 5 xfailed, exit 0.**

## Notes

- Input load order is still random-UUID based. It no longer matters for this bug, but engine road ids still differ between runs. The rebalancer
  fix may also explain the run-to-run variation in B2B exceptions seen in 0.7 and 0.8; that's not verified. A deterministic input order would remove the
  variation entirely; it's recorded as a follow-up for Group 6, not done here.
- The earlier draft of this report (blocked, three rejected hypotheses) is superseded by this one.

## Skills used

- `systematic-debugging`: admitted not knowing, then gathered evidence at the decision point rather than repeating underpowered pass/fail
  experiments; one fix for one root cause, swept for the same class.
- `verification-before-completion`: red/green; 30-run repetition; full CI.
