# IF-4B.24 - Containment-schema compatibility (retargeted to 0134)

Date: 16 November 2026 (Africa/Lagos). Design: [IF-4B.24](IF-4B.24-design.md).
Evidence: `evidence/IF-4B.24/head-0134/`. The earlier 0131 run in
`evidence/IF-4B.24/` is retained unchanged as historical, superseded evidence.

## Scope and coordination

A new session took over this workstream on 16 November. The restructuring session
(`opsyn-v1-1-main-d9`) was notified before work began and replied: main is at
**0134** (0131 containment, 0132 fibre ends/splices, 0133 capacity claims/
observations, 0134 maintenance change sets + UNIQUE (tenant_id, id) on tasks);
no fc_inbox objects, grants or policies are touched; main's readiness lists
0130-0134; U24 package pinning is in main (already adopted in IF-4B.21); DC-45
refuses direct live-plant edits in `network/service.py`/`cable_service.py`.
At its request IF runs now use `opsyn-if-tests:pinned` (same image ID
`sha256:d332429f...`, built 8 Nov) and stay off `opsyn-mr-ci`/`opsyn-v11-main-*`.
**Main was not written.** No development/production migration, dependency change,
broad grant or peer-file edit.

## Changes (worktree only)

- `backend/app/modules/field_collection/readiness.py`: byte-identical to main
  (adds 0131-0134 to `SUPPORTED_REVISIONS`), so a future copy cannot undo it.
- `tests/integration/test_field_collection_schema_compatibility_db.py`: single
  reviewed `HEAD = '0134'` constant; future-stamp refusal uses `9999_unreviewed`.
- `tests/integration/test_field_collection_review_guard_db.py`: probe fix (below).
- Harness: `pilot/prepare_schema_0134.py` (read-only full capture of main's backend
  plus disposable clone), `pilot/verify_schema_0134.py`, `pilot/fingerprint_schema_0134.py`,
  `pilot/compose.schema-0134.yml`. All 17 IF compose files use the pinned image.

## Results

Source: 449 files captured from main (31 differ from 23B, including the four
migrations and readiness). Main's field_collection equals verified 23B except
the reviewed readiness line. Live inputs were re-hashed after capture.
Disposable clone `if_bridge_fb7b5c84c85946c7` from `if_discovery_c4a163563de847ce`
(0130); the source database fingerprint is unchanged after every stage.

1. **Schema cycle (pass).** Default graph: single head 0134, chain
   0130->0131->0132->0133->0134. Upgrade adds nine tables, all with forced RLS; no
   original row count/hash changes except `alembic_version`. fc_inbox tables, ACLs,
   all 21 policies and the review guard are identical to 0130; the raw role has no
   public write grants and none on the new tables. Downgrade to 0130 restores all
   145 original tables with exact rows. The only catalog delta is
   `field_defects_target_kind_check` array order (0131's downgrade rebuilds
   `('asset','cable','package')` vs 0130's `('package','asset','cable')`, same
   allowed set), identical to the retained 0131 finding. Re-upgrade's security
   catalog equals the first upgrade's.
2. **Readiness negative (pass as intended).** With 0134 removed from
   `SUPPORTED_REVISIONS` in memory, the actual host refuses startup with
   `InstallationError ... (schema_version)`; one expected error, nothing else.
3. **Review-guard regression (root-caused, fixed).** The 0131 run's single error
   reproduced 3/3 in isolation at 0134, so it was deterministic, not timing. Cause:
   main chunk 4.4 (0130, ~13 Nov) changed `deployment/submissions.accept` to enter
   via `require_any_open`, which takes the design row lock first and calls
   `_require_open` only when no package is in progress. The test watched
   `_require_open`, which the normal path no longer reaches. Product lock order did
   not regress; review still locks design first. Every IF capture since 13 Nov
   contains this; the case was not in the 23B set. The probe now watches
   `require_any_open` (ignoring the forward task's own calls) and asserts the
   review is still pending 0.5 s after entry while forward holds its locks:
   3/3 pass, restored pass.
   **Lockless negative control did not fail**: with review's design lock removed in
   memory, review still waits (another lock, most likely the target row
   `FOR UPDATE` in `accept`, serializes it). The case proves serialization and no
   deadlock but does not attribute the wait to the design lock specifically.
4. **Affected regressions.** **27/28 in the final clean run, 0 failures; the one error
   is a startup-budget refusal under host contention, passing 3/3 in isolation.**
   Six classes (28 cases) on the actual JWT/restricted-role/PostGIS host, one fresh
   0134 clone per full run (`*-clone.json` records each clone's 0130 fingerprint).
   History, all retained: first run 27/28 (`regressions-*`); a rerun on the same
   clone gave 4 failures from accumulated state (`regressions-rerun-*`, discarded as
   polluted; hence one clone per run); fresh clone 27/28 (`fresh-regressions-*`),
   the failure being an assignment-options test that read only page 1 of
   connections. Fix: `every()` follows the cursor for designs, connections, staff
   and publications, including two absence checks that could otherwise pass
   vacuously. Final run (`final-regressions-*`, clone `if_bridge_86d5c2eb5113408b`):
   every assignment-options, application, package and issuance case passes; the
   0134 startup case errored with the sanitized `startup_unavailable` (an
   unexpected exception or the 45 s startup timeout, not the readiness refusal).
   That run took 3305 s against ~1355 s before, with 6342 slow-callback warnings
   (vs 300/541) while the peer's `opsyn-v11-main-*` stack was busy. The same case
   then passed 3/3 alone on three fresh clones (`startup-1..3-*`, 165/78/52 s).
   The sanitized error hides the exact cause, so contention is the most likely,
   not a proven, explanation; it passed in both earlier full runs as well.
   Observation for the product: the connections choices list filtered after
   paging, so a page could be empty while `has_more` was true. The restructuring
   session logged this as **U31**; it is fixed in the worktree with IF-4B.25A (also for
   staff/publications). On main's unchanged code, the before-fix proof is
   `u31-*`: page 1 was `([], has_more=True)`.
5. **Lint.** Changed owned files and harness pass Ruff (`head-0134/lint.txt`).

## Not established

No physical device, live Central, browser journey or production/development
migration. Nonempty-downgrade refusal of the containment/change-set tables was not
re-exercised (the 0131 harness's guard mode was never run either). Duct intake
stays disabled: position mapping remains asset-only. This is collection
compatibility with main's migrations, not acceptance of the restructuring
workstream's containment/capacity/maintenance product milestones. IF-4B.25A
(collector directory) is drafted and waits on this. Message the restructuring
session before any copy into main.
