# IF-4B.20B — Publication administration: implementation note

Date: 14 November 2026, Africa/Lagos. Status: **integrated into the main
uncommitted application and verified in disposable scope**. Requirements and
acceptance: [main plan](../../plans/INFRASTRUCTURE_IMPLEMENTATION_PLAN.md),
[complementary plan](../../plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md),
[20 design](IF-4B.20-design.md), [20A API note](IF-4B.20A-implementation-note.md).
Branch/base/worktree are retained in [handoff](HANDOFF.md).

## Implemented behavior

CollectionPublicationsPage and typed APIs select an operator-approved export
policy, show the exact version/allowed fields, prepare with a stable retry key,
and expose retained attempts at protected list/detail routes. PREPARED remains
distinct from CONFIRMED; publication requires a separate explicit confirmation.
An uncertain response retries the same retained intent. Current denial hides
cached records; no-policy runtime still permits authorized retained history.
No credential, XML, origin or export-scope input is introduced. App.tsx and
navigation.ts have additive registration and a page-specific Form publication
detail label. All six integrated file hashes are
[recorded](evidence/IF-4B.20B/copied-files.json).

## Verification and outcomes

- **29** feature UI/transport/navigation tests pass in the final restored run;
  deliberately removing mutation-denial recognition causes one intended failure
  (28 pass), then all 29 pass restored.
  [Proof](evidence/IF-4B.20B/frontend-guard-proof.json).
- **26** affected navigation/shell/project/task regressions pass; ESLint and full
  tsc/Vite build pass. The final combined frontend has **394 files** and preserves
  the concurrent asset-history UI updates. [Manifest](evidence/IF-4B.20B/frontend-combined.json).
- **Three actual browser journeys pass**: pinned-validator prepare → separate
  confirmation → simulated lost response → same-intent recovery/reload; different
  preparer/collector denial; current publisher-permission revoke/restore.
  [Results](evidence/IF-4B.20B/browser-results.json). Real JWT/RBAC/PostGIS and the
  configured shared application lifespan run against the preserved **436-file**
  backend. Only Central transport is controlled.
- DB proof shows **one remote create/POST, one retained intent, one confirmation**,
  matching remote/prepared/mapped/retained XML hashes, actual pinned validator exit
  zero, unchanged original assets/submissions/evidence whole-table fingerprints,
  and restored publisher authority. [DB outcomes](evidence/IF-4B.20B/browser-database-outcomes.json).
- Final read-only desktop/390px phone screenshots were visually inspected:
  [desktop](evidence/IF-4B.20B/screenshots/publisher-confirmed-final.png),
  [phone](evidence/IF-4B.20B/screenshots/publisher-phone-confirmed-final.png).
  Final breadcrumbs identify Form publication and there is no narrow overflow.
- The finalizer verifies source/copy hashes, 15 immutable migration assets,
  privacy, guards and persisted outcomes. [Summary](evidence/IF-4B.20B/static-checks.json).
  Raw authenticated traces remain private; exported proof contains hashes only.

## Failures retained and corrected

The new denial-priority case initially failed because an earlier policy validator
503 masked a later mutation 403. Denial now takes display priority. The static
navigation gate rejected an optional detail segment; two explicit protected
routes corrected registration. A first browser run completed publication but
peer login failed because its synthetic example.test email was rejected. Only
that synthetic fixture was corrected to example.com; the explicit
--resume-authority run verified the remaining authority cases against the
already-confirmed attempt. The initial failure and recovery checkpoint remain
recorded; the entire first harness run is not claimed as passing. Historical
screenshots with the older detail label remain separate. Pilot Ruff's SQL lambda
was replaced by a named helper; the repository-config lint passes.

## Boundaries and next step

No schema/dependency changes, development/production migrations, commits, merge,
push or rollout. No physical ODK Collect/KoboCollect or production acceptance is
claimed. Owned loopback preview/backend are stopped; private fixture/source/DB
captures and DB/Redis remain for reproducibility. The global workspace pointer
now selects the integrated 394-file frontend, not the historical 391-file draft.
The canonical plan copies remain frozen IF-0 provenance; current decisions live
in the main checkout and [decision record](DECISIONS_2026-11-14.md).

Main's reviewed deployment-package patch changes deployment_bridge.py, delivery.py,
discovery.py and intake.py; it was preserved during this UI increment and remains
to be adopted/verified in [IF-4B.21](IF-4B.21-design.md). Readiness already supports
0130. Collector/assignment administration and remaining plan packages follow.
