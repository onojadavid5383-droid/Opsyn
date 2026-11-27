# 4. Infrastructure field collection (IF)

**Plans:** `INFRASTRUCTURE_IMPLEMENTATION_PLAN.md` (main requirements) and
`INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md` (IF-0 … IF-5).

**Workstream:** its own branch and worktree (`feat/infra-field-collection`, `gis/.worktrees/opsyn-infra-field-collection`)
and its own session. Changes reach main only by scripted, hash-checked copies, with the user's approval each time.

**Its records:** `docs/reports/infrastructure-implementation/` (ledger, verification matrix, IF notes, evidence).

## Status

| Part | Status | Evidence |
|---|---|---|
| IF-0 … IF-4B.23B: domain, central integration, publication, intake, discovery, review, coordinator, collector UIs | **Done in its records** (each with notes, focused checks, browser journeys and privacy / DB evidence) | Its ledger. In main, the code is present and **22 field-collection test files run in the main gate** (all green at 1764) |
| IF-4B.24 onwards (compatibility, 26C onboarding, the reissue / stale-reference fix, the live ODK test) | **Done since the ledger's snapshot**, per that session's messages | Copied into main on 2026-11-20 (26C), 2026-11-21 (U32 tenant check) and 2026-11-25 (reissue). Each copy was followed by a green main gate |
| IF-5 (coordinated project / workflow / UI ownership; the main plan's business decisions) | **Planned / dependent** | Ledger row IF-5. Overlaps with the as-built plan (section 7) |
| Physical Android pilot | **Not done** (a separate, non-blocking milestone) | `ANDROID_PILOT_BASELINE_2026-11-14.md` |

## Findings

1. **FC-1 (medium, R9): `backend/contract_tests/field_collection/` (22 files) isn't in the main gate's paths.** The
   integration contracts with ODK Central (publication, inbox, receipts) are only checked in the workstream's own
   harness. A change in main can break them unseen (U23).
2. **FC-2 (medium): the copy of the ledger in main is stale.** It was last updated on 15 November, and its newer
   records stay in the worktree. Anyone reading main sees an out-of-date state, and this audit can't verify those
   steps from main alone.
3. **FC-3 (low, U44): `field-collection-unconfigured.e2e.ts` assumes an unconfigured backend,** and fails on the
   configured dev stack.
4. **FC-4 (info):** the IF / as-built split needs to be stated. As-built capture now has its own plan (section 7),
   overlapping IF-5 and this programme's chunks 3.2–3.7 (field submissions, the DEVICE_ID kind).
