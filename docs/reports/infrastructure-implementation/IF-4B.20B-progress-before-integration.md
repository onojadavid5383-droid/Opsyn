# IF-4B.20B — Publication administration UI: progress checkpoint

Date: 14 November 2026, Africa/Lagos. Status: **in progress; not integrated or
browser verified**. Continuous execution/shared-file handover remain authorized.
Branch/worktree/base and requirements are in the linked
[20A note](IF-4B.20A-implementation-note.md); acceptance is in the
[two-increment design](IF-4B.20-design.md).

## Implemented draft

Canonical frontend feature files contain CollectionPublicationsPage.tsx, six
behavioral UI tests and typed publication methods in collection.api.ts. The draft
selects an approved export, displays exact allowed fields/version and current
availability, prepares with a stable retry key, uses a stable attempt route,
separates PREPARED from CONFIRMED, explicitly confirms publish and retries the
same retained attempt after an uncertain response. Denied refresh hides cached
metadata; a missing export runtime leaves the retained history list available.
No credential/XML/origin/export-scope input is introduced.

The main frontend is unchanged by these draft files: no publication route, lazy
import or navigation entry is integrated yet. The new page is therefore not
available in the main application. API integration is separately verified in A.

## Verification so far

An isolated **391-file draft frontend** overlays only those three feature files
on the prior 389-file main input, excluding private dotenv/generated browser
artifacts and preserving previous captures.
[Manifest](evidence/IF-4B.20B/frontend-draft.json).
**27 tests passed**: six publication cases and 21 existing feature/transport
regressions. [Unit log](evidence/IF-4B.20B/frontend-unit.txt).
ESLint and `tsc && vite build` pass:
[lint](evidence/IF-4B.20B/frontend-lint.json),
[build](evidence/IF-4B.20B/frontend-build.json).
The build typechecks the draft; it does not register or expose the page.
Existing Vite warnings remain recorded. No real browser journey, negative/
restored publication guard, app navigation gate or publication DB outcome is
claimed for B yet.

The other workstream's later explicit IPv4 Playwright proxy setting is preserved
in main and recorded by A. Recapture the current frontend, including that change,
before integration. Do not replace it with this older draft input. Existing
frontend-design, verification/debugging and webapp-testing guidance applies;
no new skill installation or application dependency was added.

## Exact next work

1. Review current App.tsx/navigation.ts hashes against the latest shared baseline;
   make additive lazy/protected list/detail routes and publication subpage labels.
   Check the three owned destination hashes before copying draft files to main.
2. Capture a fresh combined frontend preserving all external changes, then run
   affected navigation plus full build/lint and the existing feature tests.
3. Create a separate disposable publication browser DB from the stopped prior
   browser clone. Use synthetic staff with existing forms.admin, an approved
   policy pinned to a published form/version/field set, existing pinned Linux
   Java/JAR and a private operator config. Keep secrets out of UI/evidence.
4. Run the actual configured shared factory/lifespan with controlled Central
   transport. Real UI login → valid prepare → explicit publish with simulated
   uncertain response → retry same intent → confirmed/reload. Prove one remote
   create and one local confirmation, unauthorized/other-preparer denial and
   unchanged domain evidence. Do not describe it as a physical-client pilot.
5. Execute denied-display guard negative/restored in an ignored copy, inspect
   desktop/phone screenshots, scan public evidence for secrets and preserve raw
   traces privately. Stop owned preview/backend, complete this note, then update
   plan/ledger/matrix/handoff and continue collector/issuance administration.

Working draft pointer:
`C:/Users/David/Desktop/Devop/gis/.worktrees/opsyn-infra-field-collection/.if-tools/workspace/f092dc8f3b0e4676/frontend`.
Native source pointer: `.if-tools/publication-ui/current.json` (436 files);
successful native retry DB is in `evidence/IF-4B.20A/regression-retry-database.json`.
The global `.if-tools/workspace/current.json` currently points to the unregistered
draft, not an integrated application. No migration, commit, merge, push,
production rollout or additional user approval is pending for this next work.
