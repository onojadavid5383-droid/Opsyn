# Chunk 0.7 — Auto-design engine defect (PF-2)

**Status: blocked on a design-rule decision (DC-1a).** Investigation complete, root cause identified with evidence. Two fix
attempts were made and reverted, and the engine is unchanged from HEAD. Per `systematic-debugging`, I stopped when each fix exposed the next
rule instead of attempting a third.

## User-visible behaviour

None changed. The auto-design engine behaves exactly as at HEAD. Added: a 2-second, database-free reproduction test
(`backend/tests/unit/test_engine_dense_grid_regression.py`, strict xfail for PF-2).

## Acceptance criteria and outcome

| Criterion | Outcome |
|---|---|
| Isolated reproduction | **Met.** Engine-only test fails with the same `B2B_ROUTING_FAILED` at 36.43 m in 1.9 s |
| Bisect | **Met, result negative.** It fails at all 7 engine snapshots (`0feb3db` → `14dfd23`). It is **not a regression**; the auto suite has never passed against any committed engine |
| Root cause from evidence | **Met.** See below (anchor, stage and candidate probes) |
| Fix + regression test; PF-2 markers removed | **Not met: blocked.** Both fixes moved the failure to another rule; reverted |
| CI green, engine tests unaffected | **Met.** `tests/unit`: 626 passed, 2 xfailed. The engine is identical to HEAD, so 0.6's full-job result stands |

## Root cause

1. `generate_fats` places 16 FATs, all within 25 m of a road.
2. `_rebalance_fats_for_capacity` fills underfilled FATs by pooling neighbours by **network** distance (reach up to 600 m). On a
   block grid, pools combine customers from **two parallel streets** about 110 m apart (probe: `customers_by_road={2: 4, 3: 3}`).
3. `create_fat_from_homepasses` tries the side-offset, road-projected and **raw centroid** positions, and takes the first
   meeting the drop (150 m) and no-crossing limits. **It never checks distance to the road.** For a cross-street pool only the centroid,
   inside the block, reaches every customer, so it's chosen. That happened 4 times here; 3 landed near an avenue and were re-anchored later.
   The 4th is 31.9 m from **every** road.
4. Routing enforces the 25 m road anchor (`cable_routing._device_road_anchor_error`) and refuses the run.

**What the fix attempts proved.** Under the current rules this layout has **no valid design**. The three rules conflict:
- **Fix 1** anchored FATs to their road → the far street's customers were out of drop reach (198 m > 151 m).
- **Fix 2** also rejected such pools in the rebalancer → the victims stayed underfilled, and the hard minimum-fill gate (7 customers,
  only one "final exception" FAT allowed) refused the run.

The three rules in conflict: **road anchor ≤ 25 m**, **straight drop ≤ 150 m**, and **minimum FAT fill 7 with at most one exception**.

## Correction to earlier reports

Chunks 0.3, 0.4 and 0.5 suggested the November engine commits (`ac5ab73`, `fe5b1d4`, `14dfd23`) probably introduced PF-2. **That
was wrong**: the defect predates them. The capability matrix carries the correction in §G.

## Decision needed: DC-1a (which rule gives)

| Option | What changes | Pros | Cons | Verified? |
|---|---|---|---|---|
| **A. Cross-street anchoring** | A FAT serving two streets may anchor to the road that best serves its customers (for example the avenue between them), with its `road_id` reassigned. This generalises what final-anchor reconciliation already does for 3 of the 4 cases | Real aerial practice (a FAT on an avenue pole serving both street faces); keeps minimum fill | Placement-algorithm change in the engine you're actively developing; affects FAT ordering and wings | No |
| **B. Underfilled FATs become flagged exceptions** | Keep fixes 1 and 2 (no off-road FATs, no unservable merges); an unrepairable underfilled FAT is a recorded **warning** instead of a hard failure | Physically valid (spare ports); smallest rule change; reuses the existing "final exception" mechanism | Relaxes a gate the engine's author made hard on purpose ("that hard gate is not the bug") | No (fixes 1 and 2 verified; the relaxation isn't) |
| **C. Change the test layout** | Make the suites' grid one the engine supports | No engine change | Hides a real limitation; block grids with premises on both streets are common | — |
| **D. Defer** | Keep the 7 strict xfails; Group 1 proceeds on the manual path | No risk now | Chunk 1.4 (existing-pole reuse on the auto path) stays blocked | — |

**Recommendation: B**, because it keeps every geometric invariant and changes only a fill-efficiency policy. But it relaxes a gate you
deliberately made hard, so it's your call. If you choose A or B, chunk 0.7 resumes with that rule:
- implement it, with the reproduction test turning green;
- remove the 7 markers;
- run the full CI job.

## Files changed

- `backend/tests/unit/test_engine_dense_grid_regression.py` (new; strict xfail)
- `docs/reports/module-restructuring/{chunk-0.7.md, capability-matrix.md §G, implementation-ledger.md}`
- `docs/reports/module-restructuring/evidence/chunk-0.7/{results.txt, attempted-fixes-1-and-2.patch}`

`backend/app/modules/fttx_designer/engine/fat_generation.py` was modified during the attempts and **restored to HEAD**.

## Skills used

- `systematic-debugging`: phase 1 evidence across component boundaries (anchor, stage and candidate probes); one hypothesis at a
  time; stopped and escalated after two fixes each exposed a new constraint.
- `verification-before-completion`: the bisect result was checked at every snapshot; each attempt's outcome was quoted; the revert was
  verified with `git status` and the unit suite.
- `opsyn-gis-lifecycle`: road-anchor and drop measurements in projected metres.

## Commands

```text
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm --no-deps tests pytest tests/unit/test_engine_dense_grid_regression.py
git archive <commit> backend | tar -x -C <scratch>/<commit>; docker run --rm -v <scratch>/<commit>/backend:/app opsyn-mr-ci-tests pytest …
docker run … python /diag/{anchor_probe,stage_probe,candidate_probe}.py     # scratchpad diagnostics, not committed
docker compose -p opsyn-mr-ci -f docker-compose.test.yml run --rm --no-deps tests pytest tests/unit   # 626 passed, 2 xfailed
```

## Environment note

Docker Desktop was stopped at the start of this session. I started it at your request; the dev stack came back up healthy.

## Next

Resume **0.7** with your choice of DC-1a (A or B). Alternatively, choose C or D, and the next chunk becomes **1.0 tenant-safe references**,
which doesn't depend on the auto path.

---

# Resumed with DC-1a = A (2026-11-05)

**Status: option A implemented and verified, CI green. PF-2 is narrowed to a second, separate defect; blocked on DC-1b.**

## What was implemented (`backend/app/modules/fttx_designer/engine/fat_generation.py`)

1. **`create_fat_from_homepasses`:**
   - It tries the FAT's own road first, as before. The centroid is a candidate only while it's within 25 m of that road.
   - With `allow_other_roads=True`, it tries the **nearest other roads** (within 150 m of the customers) and takes the first that
     serves every customer, **with that road's id**. That's the FAT on the avenue serving both street faces.
   - Its fallback never leaves the road.
2. **Scope:** only the capacity rebalancer passes `allow_other_roads=True`. `generate_fats` keeps own-road placement, because its
   clusters are single-road and it treats a cross-street assignment as an error. Applying A there broke that invariant and an
   existing engine test; scoping fixed both.
3. **Rebalancer:** keeps the road placement chose. It also gains the **drop-reach revert guard from your original script**
   (lines 4402–4481), which the port lacked: a repartition a FAT can't serve is reverted and the victim blocked.

## Verified

- **Option A works where a road can serve the pool.** All six cross-street pools on the test grid now get a road-anchored FAT
  within drop reach (maximum drops 55–125 m). There are no off-road FATs, and **`B2B_ROUTING_FAILED` no longer occurs**.
- **No regressions.** Engine unit tests: 76/76 pass. Full CI job: **1127 passed, 6 skipped, 12 xfailed, exit 0**.

## Still open: a second, separate defect (rebalancer chunking)

Two pools are dealt into chunks that span **312 m** along an avenue, so **no road position anywhere** is within 150 m of all their
customers (best: 184 m). The revert guard correctly rejects them. The two victims stay at 4 customers each, and the minimum-fill gate
(one exception only) refuses the run with `[FAT-MIN-CAPACITY]`.

Cause: `_rebalance_fats_for_capacity` sorts the pooled customers by distance from the victim and deals them out sequentially, with
no spatial coherence. The original script chunks the same way.

The 7 PF-2 strict xfails remain, with their reasons updated to the current cause. They still turn into failures once a fix lands.

## Decision needed: DC-1b

| Option | Change | Notes |
|---|---|---|
| **1. Spatially coherent chunks** (recommended) | Deal the pool's customers by road and chainage (or compact clusters), so each chunk is servable from one road point | Fixes the actual remaining cause and keeps the hard minimum-fill gate, as in your original. Engine algorithm change; unverified until built |
| 2. Flagged underfill (old option B) | Allow more than one underfilled FAT as a warning | Contradicts the original's hard gate |
| 3. Defer | Keep option A (it's an improvement) and the xfails; proceed to chunk 1.0 | Pole reuse on the auto path (1.4) stays blocked |

## Files changed in the resumption

- `backend/app/modules/fttx_designer/engine/fat_generation.py` (option A plus the ported guard; patch in `evidence/chunk-0.7/option-a.patch`)
- Reason text of the 7 PF-2 markers (`test_auto_design_db.py`, `test_recalc_db.py`, `test_reference_journey_db.py`,
  `test_engine_dense_grid_regression.py`); the markers are unchanged
- `evidence/chunk-0.7/results.txt` (appended), this report, ledger, matrix §G

Skills: `systematic-debugging` (probe before each change; scoping error traced to the `generate_fats` invariant; stopped at the
third distinct failure cause), `verification-before-completion` (`--runxfail` to show the real current errors; full CI job).

---

# Resumed with DC-1b = 1, spatially compact chunks (2026-11-05)

**Status: PF-2 fixed and verified. All 8 PF-2 markers removed; CI green. Awaiting approval.** A new, downstream finding (PF-3) is
declared and needs a decision.

## Implemented (rebalancer, `fat_generation.py`; full engine diff in `evidence/chunk-0.7/engine-final.patch`)

Each repartition tries the **established victim-distance chunking first**, so designs that already rebalanced are unchanged. Only if a
chunk can't be served does it try **spatially compact chunks**: each chunk is seeded at the remaining customer farthest from the remaining centre
and filled with that seed's nearest neighbours. If neither works, the ported revert guard restores the pool and blocks the victim.

## Verified

- **Red to green:** the engine-only PF-2 reproduction now **passes**; all 76 existing engine unit tests pass.
- **On the grid:** all 4 repartitions needed the compact chunking; the rebalancer ends with 16 FATs, 0 underfilled, 120 customers
  conserved ("Capacity: PASS").
- **Determinism:** identical FAT positions in 3 separate processes.
- **Markers:** all 8 PF-2 markers removed. The 6 auto-design and recalc tests that failed since baseline now **pass**, and the reference
  auto path runs.
- **Full CI job** (unmodified compose command): **1135 passed, 5 skipped, 5 xfailed, exit 0** (was 1127 passed, 12 xfailed).

## New finding PF-3: auto-designed reference network fails OpSyn validation

The existing-pole reuse probe got further than ever. **The pole-reuse assertion passed**: the live pole came back as one design pole
marked `existing`. Then submitting the auto design for approval was refused: `B2B_TOO_LONG`, box-to-box cables of **387 m and 290 m**
against OpSyn's 250 m limit (the engine also uses 250 m and its own validation passed, so the drawn route is likely longer than the engine's hop
measure; unverified). Declared as a strict xfail on that probe. Its two dependent pole-identity probes (D6) stay **skipped as blocked**.

Side observations, recorded and not changed:
- The error count was 1 in the full suite and 2 in isolation, which suggests engine state carries over between runs in one process.
- `MAX_FAT_TO_FAT_DISTANCE` is 250 m in the port but 150 m in your original.

## Next

PF-3 decides whether D6 (existing-pole reuse) can be proven on the auto path. Options:
- **0.8**, investigate PF-3: compare the engine's B2B hop length with the stored cable geometry, and the port's limits with the original's;
- or proceed to **1.0** (tenant-safe references), which doesn't depend on it.

Files changed in this resumption: `fat_generation.py` (compact chunking); the 8 PF-2 markers removed from 4 test files; the PF-3 marker
in `test_reference_journey_db.py`; this report, evidence, ledger and matrix.
