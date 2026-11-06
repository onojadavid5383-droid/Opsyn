# Chunk 1.5a — Browser harness on the dev stack, BOQ "existing" lines, review step check

**Status: implemented and verified; complete.** Chunk 1.5 was split (it spanned unrelated behaviours): 1.5a here; 1.5b manual
reuse in the editor; 1.5c modify and retire; 1.5d classified compare.

## Dev stack changes (authorised: DC-6 and "dedicated e2e user")

- **Dev DB migrated 0109 → 0112.** The running backend already used the new code, so features needing `design_asset_refs` were broken on
  dev until this. The 0110 cross-tenant pre-check passed on dev data. Celery restarted (engine changes).
- **E2E account** `e2e.engineer@opsyn.ng`: Admin of the otherwise empty *Development Tenant*, staff profile in a new "E2E Engineering"
  department. Created by `backend/scripts/create_e2e_user.py` (dev/test only). The password is random, never printed, and stored only in
  `backend/.e2e-credentials.json` (gitignored); `OPSYN_E2E_PASSWORD` overrides it.
  - The first attempt used `@opsyn.local`; the API rejects reserved domains (422), so it moved to the seed accounts' domain.
- **Reference fixture** seeded into the Development Tenant (3 REF assets and the design) plus "REF tenant B" (1 pole). SlimTech Fibre
  and Beta Networks are untouched (0 REF rows). The journeys ran auto design on `REF design A` through Celery.

## Code changes

| File | Change |
|---|---|
| `backend/scripts/seed_fttx_reference.py` | `person()` looked users up by **username across tenants** (it would have used SlimTech's david.onoja inside another tenant); now scoped to the fixture's tenant. Acting users configurable (`OPSYN_REF_ENGINEER/ADMIN`) |
| `backend/scripts/create_e2e_user.py` (new) | As above |
| `frontend/shared-types/index.ts` | `DesignBoqGroup` adds `'Existing, not purchased'`; `purchase?: boolean` |
| `frontend/src/features/network-map/design/DesignDrawers.tsx` | BOQ drawer renders the third group, with the line "Already standing in the network or on site. Listed for the record; not bought." Groups are labelled regions |
| `frontend/src/api/design.api.ts`, `ReviewDrawer.tsx` | `decide` sends `step_no`, the open step **as rendered** |
| `frontend/src/__tests__/review.test.tsx` | Expects the step on the call (the new contract) |
| `frontend/e2e/helpers.ts`, `boq-existing.e2e.ts`, `review-stale-step.e2e.ts` (new) | Journeys on the real dev backend |
| `frontend/playwright.config.ts` | `workers: 1`: the journeys share one stateful fixture |
| `.gitignore` | `backend/.e2e-credentials.json` |

`frontend-design` was applied within the existing design system (no restyling): plain sentence-case copy and server explanations shown as-is.

## Playwright journeys (real backend, no mocks)

1. **BOQ:** the API line `{group: "Existing, not purchased", quantity: 1, purchase: false}`; the drawer shows the group, the note and the
   reused-pole row (quantity 1), not under Devices; a fresh page load shows it again.
2. **Two reviewers on one step:** A's request carries `step_no: 1` (200); B, still showing step 1, gets **409** with an alert "already been
   decided". The API shows steps `[1 APPROVED, 2 PENDING]`, so B didn't decide step 2. After a reload B sees "Approve" for step 2. Teardown
   returns the design to editable.

**Red with the frontend at HEAD:** BOQ: the "Existing, not purchased" region isn't found. Review: the decide body has no `step_no`.

**Flakiness found and fixed in my specs.**
- Parallel workers on one fixture was the first cause → `workers: 1`.
- Intermittent "element not found" right after navigation (2 of 10 runs) at checks that depend on API data within the 5 s default →
  each journey now waits for the response that feeds the drawer (registered before navigating).
- Result: **6/6 full-suite runs green** (smoke + 2 journeys).

Artifacts: `frontend/e2e/.artifacts/` (HTML report; traces and screenshots on failure).

## Other checks

- Typecheck exit 0. Lint 0 errors (542 warnings, unchanged).
- Vitest **315 passed, 1 failed**: `auto-design.test.tsx › FTTx settings … is a controlled form`. This is **not caused by this chunk**:
  `FttxConfigFields.tsx`, `fttxSettings.ts`, the wizard page and CSS were modified on 2026-11-05 14:39–14:53 outside this work (tabs →
  accordion), and the test still expects a "Parameters" tab. Left untouched.
- Backend CI: **1177 passed, 3 skipped, 2 xfailed** (seeder tenant scoping broke nothing).

## Skills used

`webapp-testing` (reconnaissance of real selectors from code; reload checks), `frontend-design` (within the system),
`systematic-debugging` (flakiness: concurrency, then data-timing; evidence before each fix), `verification-before-completion`.
