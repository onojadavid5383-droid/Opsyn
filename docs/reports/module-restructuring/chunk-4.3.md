# Chunk 4.3: Defects and inspections

Status: complete and verified (2026-11-13). Started 2026-11-11. Migration: 0129 (head inspected at 0128).
Decisions: DC-38 (required inspections) and DC-39 (closing a blocking defect) — both the user's, 2026-11-11,
recorded in `plan-reconciliation.md` §4a.

## Acceptance criteria (ledger)

Blocking defects block acceptance; inspections are recorded with actor and evidence.

## What was built

**Migration 0129**
- `field_inspections`: package, kind (a short code, FINAL by default), PASS/FAIL, note (required on FAIL), inspector, time.
- `field_defects`: package, optional device/cable target, BLOCKING/MINOR, description, status OPEN → FIXED → VERIFIED or
  WAIVED, with who and when for every step. Check constraints keep the status and its fields consistent.
- `field_evidence` gains `inspection_id` and `defect_id` (composite tenant FKs) and may target the package itself, so
  inspections and fixes use the same declared-then-uploaded, hash-verified evidence as tests (one evidence store).
- Composite tenant FKs to the package and design; forced RLS (0107 shape) on both new tables; indexes for the package.
  Additive, no backfill. Downgrade/upgrade rehearsed on the disposable DB.

**`deployment/inspections.py`** and endpoints under `/designs/{id}/deployment/` (`inspections`, `check-evidence`,
`defects`, `defects/{id}/fix|verify|waive`):
- DC-38: acceptance needs, for each required kind (FINAL; a tenant adds kinds in `settings.required_inspections`), a
  latest inspection that passed, with complete evidence, **recorded by someone other than the person accepting**.
  Recording an inspection needs `deployment.verify`.
- DC-39: a fix needs a note and complete evidence; verification needs `deployment.verify` and **someone other than the
  fixer**; a waiver needs `asbuilt.accept` and a reason. An OPEN or FIXED blocking defect blocks acceptance; MINOR
  defects never do. Every step is audited on the design; nothing is deleted.
- `accept_asbuilt()` adds both blockers; `progress()` returns the overview (required kinds, inspections with evidence
  counts, defects, what is missing, blocking count) and folds it into `ready_to_accept`. Field work, including
  inspections and defects, closes on acceptance.

**Frontend**: typed contracts, API calls, and an "Inspections and defects" section in the Deployment drawer: what still
stops acceptance in words; record an inspection with evidence; raise a defect; record a fix (note and evidence
required); verify a fix; waive with a reason; read-only after acceptance.

**Test accounts**: a second person is now needed wherever a package is accepted.
- DB suites: `field_helpers.inspector()` (a fixed second user) and `pass_final_inspection()`; `install_and_verify`
  uses them, and the four suites that accept directly were updated.
- Browser: `create_e2e_user.py` takes the account from the environment; `e2e.inspector` was created in the dev
  database (password only in gitignored `backend/.e2e-inspector-credentials.json`; `.gitignore` now covers
  `backend/.e2e-*credentials.json`). `helpers.ts`: `apiClient('inspector')`, `passFinalInspection()`.

## Evidence (`evidence/chunk-4.3/`)

- DB suite `test_inspections_defects_db.py` (9): no inspection; rights and a failure's reason; failed inspection; pass
  without evidence; evidence declared but not uploaded; the acceptor's own inspection; a tenant's extra kind (an invalid
  code ignored); the blocking defect's whole path (bad input, MINOR doesn't block, fix without note/evidence, fixed
  still blocks, fixer and unprivileged user can't verify, who fixed and who verified persisted); waiver rights, reason
  and audit rows; field work closed after acceptance; tenant B sees nothing (opsyn_app + RLS) and cross-tenant evidence
  links are refused by the composite FKs. With every suite that accepts or hands over: **86 passed, 1 skipped**.
- Red checks on a container copy (`red-green.txt`): a fixed-but-unverified defect no longer blocking; the acceptor may
  inspect; an inspection needs no evidence; a fix needs no evidence; the fixer may verify -- each fails; real code 9
  passed. Migration 0129 down to 0128 and up again.
- Vitest: new `inspections-defects.test.tsx` (4). Full frontend **383 passed** (34 files); typecheck and build exit 0;
  lint 0 errors / 544 warnings. (After U14: 387 passed, 35 files.)
- Browser: `reference-journey.e2e.ts` now, in the UI, sees "Still needed: no FINAL inspection", raises a blocking
  defect, records its fix with evidence, is refused verifying its own fix (403; the inspector account verifies), records
  the acceptor's own FINAL inspection and is refused acceptance for it (409), then accepts after the inspector's
  inspection. `construction-package.e2e.ts` uses the inspector too. **Both pass** (3.5 and 2.4 min). Red: the section
  hidden → the journey fails at it (`browser-red.txt`); source restored.

## Fixed during the chunk

- Migration 0129 first sent three statements in one `op.execute` (asyncpg refuses multi-statement prepared
  statements): split into one per call before it was ever applied outside the disposable DB.

## Evidence download (U14, at the user's request, 2026-11-12)

Rule given by the user: evidence is downloadable by the assigned department and persons. Implemented as
`quality.may_read_evidence`: members of the **project's department** (`projects.department_id`), the **project owner**,
anyone **assigned a task on the project** and members of a department a project task is assigned to, the **uploader**
of the file, and administrators. Everyone else in the tenant is refused (403); other tenants never see the file (RLS).

- `GET /designs/{id}/deployment/evidence/{eid}/content` (`network.view` + the rule): complete files only (a pending
  upload is 409), always an attachment (`Content-Disposition: attachment`, `nosniff`, `no-store`), never inline.
  Every download is audited on the design (`evidence_downloaded`, who, file, size).
- The lists the screen reads now name each complete file (`files: [{id, filename, size_bytes}]`) for tests,
  inspections and defect fixes; `GET …/deployment` adds `can_download_evidence` for the caller.
- Screen: a download button per file in Tests and evidence, Inspections and Defects; someone not assigned sees the
  file names and the reason they can't download.
- **Also fixed:** test evidence used to disappear from the screen once a package was accepted (the Tests section was
  shown only during construction) and from the API after handover (items are then live and were looked up by
  `design_id` only). The section now stays (recording is offered only during construction) and items are also found
  through `origin_design_id`.

Evidence: `test_evidence_download_db.py` (13: each allowed person gets the exact bytes, name and type; outsiders 403;
pending 409; unknown and other-design 404; audit row with the actor; file lists; still listed and downloadable after
handover; tenant B sees no evidence rows or content). Red checks (`u14-red-green.txt`): anyone may download; the
project department ignored; no audit; a pending file served; items lost after handover -- each fails. Vitest
`evidence-files.test.tsx` (4). Browser journey: clicks "Download final.txt", the saved file equals what was uploaded;
over HTTP the fix evidence is an attachment with the right bytes; without a login 401.

## Also fixed: catalogue audit order (found by a full backend run)

`test_catalogue_db…every_change_is_audited` failed once: catalogue audit rows were stamped with `now()` (the
transaction's start), so two changes in one transaction tied and came back in either order. The rows now use
`clock_timestamp()`; the audit trail's order is the order things happened.

## Two browser failures traced to their causes (2026-11-12)

The first three full browser runs after U14 gave 1 clean run and 2 with one failure each, both in `asset-change`
(the spec that also failed once in 3.7, U10). Per-run artifacts were kept, so both were traced:

1. **The map popup could run off the map (product defect, fixed).** Run 3: the retire form opened inside the popup,
   the popup grew past the bottom of the map, the submit button was outside the visible area, and the click did not
   submit. MapLibre neither limits a popup's height nor pans to it. A person would have had to drag the map to reach the
   button. `FeaturePopup.tsx` now caps the popup at the map's height (it scrolls inside) and, whenever its size changes,
   pans the map just enough to show all of it (waiting while the map is still flying to a searched asset).
   New test in `asset-change.e2e.ts` ("in a short window", 1280x560): on the old code the popup's bottom was at 602 px
   in a 560 px window (`popup-red.txt`); now inside the map, and the form submits (`popup-green.txt`, 3 passed).
   This is the cause behind U10.
2. **The computer went into standby during run 1 (environment).** The session-restore request ended with Chrome's
   `ERR_NETWORK_IO_SUSPENDED`; Windows' power log shows "entering modern standby" at 09:14:11 and leaving at 09:25:54,
   the moment of the failure. The machine's idle standby timeout is 5 minutes on mains. This also explains the earlier
   19.8 h and 27 min runs. Runs now go with a temporary keep-awake (a process holding
   `SetThreadExecutionState`; no Windows setting is changed) -- see HANDOFF.

**Credential exposure and rotation.** While reading a trace, the browser test account's password (a typed value in
the trace) was printed into the session output. It was rotated at once: the new password signs in, the old one is
refused (401). Trace readers must mask `fill` values; saved traces under `frontend/e2e/.artifacts/` from before
10:19 on 2026-11-12 contain the old, now invalid, password.

Not counted (`evidence/chunk-4.3/not-counted/`): run 1 (standby), run 3 (popup off the map), run 2 (clean, but before
the popup fix), and the overnight backend run (the computer slept through it).

### Second set of runs (4-6, with keep-awake): three different single failures

- **Run 5: the test process crashed** (Windows 0xC0000409) inside `hybrid-recalc`, between its edit and its undo. No
  crash record in the Windows Application log; cause unknown (second occurrence, the first was in 4.2) -- U18.
- **Run 6: a consequence of run 5.** The crashed test never undid its edit, so the reference design's longest drop
  stayed redrawn by hand and the next run measured no change (confirmed in the database: 3 points, MANUAL_GEOMETRY,
  changed at the time of the crash). **Fixed:** `hybrid-recalc.e2e.ts` now puts any hand-drawn drop left on the
  engine-made reference design back straight before it starts. Proven on the dirty state itself: the spec healed it and
  passed; all 120 drops DIRECT again.
- **Run 4: the dev web server stopped answering for about 25 s** while `design-runs` opened a run's page (requests
  never reached the backend, which was healthy). Not standby (power log), not a page reload (dev server log). Cause not
  proven -- U19. What was found and changed:
  - the dev server watched `e2e/.artifacts`, so every rewrite of the test report made it tell all open pages to
    reload, and the kept copies of run artifacts added to its polling load: `vite.config.ts` now ignores that folder,
    and the copies were deleted;
  - `design-runs.e2e.ts` now waits for the run's own response before asserting, like the other journeys;
  - **other work shares the machine**: Docker test stacks from another worktree
    (`Devop\gis\.worktrees\opsyn-infra-field-collection`: `opsyn-if-bridge-test`, `opsyn-if-inbox-test`) ran yesterday
    around midday and today from 11:54, and a second Claude session (a frontend audit) started today. Full Vitest
    showed 1-2 five-second timeouts while those ran (the same suite passed cleanly earlier).

### Third set (7-9) and the move off the dev server

Runs 7 and 8 were clean (20 passed, 1 skipped). Run 9 failed in `reference-journey`: the dev web server was
unresponsive for about two minutes (one page load took 36.7 s, two `/approvals` requests got no response), and when it
came back the Vite client reloaded the page under test, closing the drawer the test had opened. Same class as run 4.
The backend was healthy throughout; the other project's Docker stacks were not running. So the unstable component is the
**Vite dev server in its container** (file polling over the Windows mount, live-reload client), not the application.

**Change: the browser suite now runs against a production build**, not the dev server.
- `playwright.config.ts` builds the current source and serves it with `vite preview` on :4173 for each run (never a
  left-over server); `OPSYN_E2E_BASE_URL` still points the suite at any other address, the dev server included.
- `vite.config.ts`: a `preview` block with the same `/api` proxy as the dev server.
- The build gets `VITE_API_BASE_URL=/api/v1`, as the dev container does.
- `docker-compose.yml` (dev stack only): `ALLOWED_ORIGINS_STR` now also lists `http://localhost:4173`. Without it the
  backend's CSRF check refused session restore from the preview's origin (found when the first preview run bounced back
  to sign-in). The backend container was recreated; no data touched.
- Effect seen at once: `design-runs` 6 s (was about 40 s), the short-window popup test 12 s (was 39 s).

This also means the journeys now test the bundle users get (no live reload, no on-demand compile).

### Final result (2026-11-13, on the code combined with the merged field-collection work)

- Runs 10-12 on the new setup each failed at one step: a race in `reference-journey.e2e.ts` itself (it reloaded the
  page before the inspection's evidence upload had finished; the slow dev server had hidden it). The spec now waits for
  the upload. The product limitation behind it is U21.
- Run 13: the test web server stopped accepting connections during the first test (no error output) -- U22. Runs 14
  and 15 were clean but predate the merge of the field-collection work, so they are not counted either.
- **Full backend CI on the combined code: 1617 passed, 8 skipped, 1 xfailed** (`backend-full-after-merge.txt`); see
  `merge-check-field-collection.md`.
- **Full browser suite on the combined code: three clean runs, 16, 17, 18: 20 passed, 1 skipped each** (6.5, 6.2,
  7.0 min; the skip is `fttx-consistency`, which needs `FTTX_E2E_INPUTS`).
- Frontend: Vitest 387 passed (35 files); typecheck and build exit 0; lint 0 errors / 544 warnings.

## Gaps left (see `unfixed-issues.md`)

- U15: tenant policies (required tests, tolerances, required inspections) are set only in `tenants.settings`; there is
  no settings screen.
- U16: the UI raises defects against the package only; the API also accepts a device or cable target.
- Any environment that runs the browser suite now needs the `e2e.inspector` account (see HANDOFF).
