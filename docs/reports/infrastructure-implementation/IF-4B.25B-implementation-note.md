# IF-4B.25B - Collector selection in the assignment UI

Date: 18 November 2026 (Africa/Lagos). Design: [IF-4B.25](IF-4B.25-design.md), "B detail".
Evidence: `evidence/IF-4B.25B/`. Builds on [IF-4B.25A](IF-4B.25A-implementation-note.md)
(the directory API, now in main).

## Delivered behavior

The coordinator no longer types a numeric "Collector ID on ODK Central". After choosing a
design and an approved connection, they pick the collector's App User from that connection's
directory.
- Options read "Field crew 123 (#123)". Inactive App Users show "— inactive" and are disabled.
- A hint says names come from ODK Central and are not linked to staff accounts.
- The directory pages with its numeric cursor ("Load more collectors").
- Changing the design or the connection clears the choice.
- The confirmation shows the chosen name and ID. The frozen body and retry key behave as in 23B.
- A denied directory read (401/403/404) clears the form, like every other denied choice.
- Any other directory failure (a provider error or profile drift) is shown inline with
  "Retry collector directory". It blocks review but keeps the other choices.
- There is no manual ID fallback.

## Changes (worktree only; not yet in main)

Three files in `frontend/src/features/field-collection/`:
- `collection.assignments.api.ts`: adds the `collectors()` client and the
  `AssignmentCollector`/`CollectorChoicePage` types.
- `CollectionAssignmentsPage.tsx`: adds the picker and its inline/denied error handling.
  `useChoices` is now generic over the cursor type; the one cast is commented.
- `CollectionAssignmentsPage.test.tsx`: the existing cases use the picker, and there are
  four new cases.

Main's copies of these files were unchanged since the 23B integration (asserted at staging).
No backend change.

## Verification

Staged snapshot: main's current frontend (412 files) plus the three files, with `node_modules`
as a junction to main's (`frontend-source.json`).

1. **UI gates (pass):**
   - typecheck, ESLint (field-collection) and production build;
   - **47/47** field-collection feature tests (43 existing + 4 new);
   - **26/26** navigation regressions.
2. **Negative controls (pass as intended; restored).** Each mutation of the staged page
   failed exactly its intended test, then the bytes were restored and re-hashed:
   - offering inactive App Users as enabled;
   - keeping a 403 directory denial inline.

   See `negative-controls.json`.
3. **Real browser journey at 0134 (3/3 pass, 76 s).** The host was main's current backend
   (455 files, including the 25A copy), captured read-only, with a JWT host and real
   restricted roles on a fresh clone of the 23B browser lineage
   (`if_assignment_fce64d156e7342d3`, upgraded 0130 -> 0134). Central transport was
   controlled: App User 123 is active with the form grant, 300 is revoked.
   - **Coordinator (role 4, current project owner).**
     - The picker shows #300 disabled, and there is no number field.
     - The coordinator picks "Field crew 123 (#123)". The confirmation shows it, and the
       issued request body has `central_actor_id: 123` (201).
     - The assignment survives a reload.
     - DB check: work item `central_actor_id = 123`, with **one** issuance.
     - No horizontal overflow at phone width.
   - **Owner revoked.** The direct directory API returns 403 with no names. The new-assignment
     page offers neither the design nor any directory names. Ownership was then restored.
   - **Assigned collector (role 1).** Gets collection instructions (delivery 201), proving the
     chosen App User passes the per-form grant check at delivery.
   - 64 API responses with no 5xx; no external hosts contacted; all API traffic from the
     test origin.
   - Screenshots inspected in `screenshots/`. The open list's translucency is the shared
     glass `Select` styling, not new.

Retained history: two typecheck failures (`run1-`/`run2-typecheck-failed/`) came from
`useInfiniteQuery` typing `pageParam` as `unknown` in the now-generic hook. The fix is a
commented cast at the call site. All gates were rerun on a fresh snapshot after it.

## U30: full parallel suite (restructuring session's request)

Main's existing copy of `CollectionAssignmentsPage.test.tsx` intermittently timed out at
Vitest's 5 s default in the full parallel run (U30). Our version did the same before any fix:
in main's full `vitest run` on the staged snapshot (50 files), the longest form-filling case
failed with 456/457 (`run3-pre-u30/full-vitest-u30-timeout.txt`).

The fix is a suite-level `{ timeout: 20000 }`, with a comment citing U30. The one existing
per-test 10 s override now inherits it. Each case makes 7+ real listbox selections, which are
slow under parallel jsdom load; no assertion changed. After re-staging:
- main's full suite passed **3 times in a row, 457/457 with no timeouts** (`full-vitest-1..3.txt`);
- the folder (47/47), navigation (26/26), typecheck and lint passed;
- both negative controls were caught again.

The page and API client bytes are identical to those the browser journey ran (asserted).

## Copy into main (18 November, user-approved)

The restructuring session was messaged before and after. Main's three files still equalled
the 23B versions, and the worktree equalled the verified snapshot. Main's originals are backed
up in `evidence/IF-4B.25B/copy-into-main/main-before/`. After the copy, main's hashes equal
the verified snapshot (`copy.json`).

Checks run directly in main:
- typecheck passes;
- ESLint passes on field-collection;
- **47/47** field-collection tests pass.

App.tsx, navigation, shared components and the backend were untouched. Nothing was
committed. The restructuring session runs main's full Vitest to close U30.

## Not established

- Central transport is controlled, not a live server. No physical device.
- No provisioning, grant management or credential delivery.
- The template DB's head is unchanged (0130); its full fingerprint was asserted at clone
  time. The browser DB and the stopped host remain for inspection.
