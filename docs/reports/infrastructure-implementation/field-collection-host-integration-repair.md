# Field collection host integration repair

23 November 2026 (Africa/Lagos).

The main development backend returned 404 for Assigned work, Connections, Form publications,
Assignments, Collector setup and My ODK setup. Backend logs captured 404s on the corresponding
API requests. The running database was at 0141 and had no dedicated collection inbox login.
The host registers the operational integration only with trusted operator configuration, and
development Compose did not forward FIELD_COLLECTION_CONFIG_FILE. Main also lacked the worktree's
readiness updates for 0140 through 0142.

Main now includes the canonical readiness file and forwards the optional operator file setting.
Without configuration, the known collection endpoints return a non-cacheable 503 with setup
guidance. Connections displays its permission guidance only on 401 or 403. The host
installation guide describes the operator file, restricted inbox login and secret mounts.

## Verification

- Chromium signed in to the running main frontend and visited all six screens through
  collection navigation. Each request and explicit retry returned 503 with setup guidance.
  The generic 404 and the misleading Connections permission message were absent.
  Run the regression from frontend with OPSYN_E2E_BASE_URL=http://localhost:5173 and
  npx playwright test field-collection-unconfigured.e2e.ts.
- Field collection Vitest passed 63 of 63.
- A disposable clone of the prior onboarding fixture upgraded from if_collection_0004 to 0142.
  The managed host passed full startup readiness with the restricted app and inbox roles.
  The first authenticated smoke confirmed Assigned work returned 200 and Connections correctly
  returned 403 for the coordinator without settings administration privileges.

- A second disposable clone granted the synthetic coordinator settings.admin and forms.admin.
  All seven authenticated read endpoints returned 200: work-items, profiles, connections,
  publications, issued-assignments, issuance-options/designs and me/collector-identities.
  Publication policies returned the expected 503 because this fixture has no pinned validator.
- Frontend typecheck, focused router/readiness Ruff and git diff --check passed. Broader
  main.py Ruff flagged two pre-existing unused imports.

No schema migrations or role changes ran against the existing development database, and the
tests did not contact Central. Operational access on the existing stack still requires an
approved operator file, the dedicated restricted inbox login and secret sources.
