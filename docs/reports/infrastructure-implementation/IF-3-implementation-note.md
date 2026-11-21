# IF-3 implementation note — ODK Central adapter

Date: 11 November 2026 (Africa/Lagos). Status: partial; HTTP contracts and real Central API/OpenRosa pilot verified; mobile/application integration pending.

## Scope and decisions

User selected **ODK Central** and subsequently authorized provisioning a disposable local instance. They reported no acknowledgement from the other agent. Shared paths remain unchanged.

IF-R1/R2/R3/R8; main-plan §§5.1/5.3, 8.7. Acceptance for this independent adapter slice: tenant-owned allowlisted HTTPS origin/project/token, validated artifact bound to exact XML, initial publication/readback, replay without duplicate writes, conflict refusal, lost-response reconciliation and sanitized failures. This is not full IF-3 acceptance.

## Implemented

`backend/app/modules/field_collection/central.py`: async context-managed adapter using the existing httpx dependency. Scoped bearer token is not included in repr or exception output. No password login, redirects, environment proxy inheritance, application route, secret-storage implementation, DB mapping or user permission UI.

Publication checks artifact integrity, tenant/connection binding and successful ODK result for the same XML. Reads existing metadata/XML before writing. Publishes a new form with explicit `publish=true`, then verifies the downloaded bytes/version. Exact replay reuses the form; mismatched version/content or draft-only state fails without overwrite. A conflict or lost POST response triggers read reconciliation, never a blind second write. Returns publication metadata for a future owned DB integration.

`test_field_collection_central.py`: synthetic httpx MockTransport cases cover create/replay/readback, content/version conflicts, wrong tenant/unbound validation, 401/403/redirect/500 failures, lost POST response, creation conflict and configuration/secret handling. Initial missing-module red evidence is IF-3-red.txt; focused output is IF-3-contract-tests.txt. Final combined run is recorded in IF-2 evidence by the verification runner. MockTransport proves local HTTP contract behavior, not actual Central semantics or authorization enforcement.

API reference inspected: [ODK Central form management](https://docs.getodk.org/central-api-form-management/) and [authentication](https://docs.getodk.org/central-api-authentication/). Publication uses a scoped Central user session token; app-user download/submission credentials are a separate future provisioning concern.

## Fixed

Bound validation evidence to XML hash and strengthened artifact identity checks before enabling adapter publication. No unrelated source changed.

## Remaining requirements and resumption

IF-3 remains partial until an actual supported field-client upload and application integration are verified. Form upgrades/draft publication, durable publication mapping/locking, actual Opsyn RBAC, product collector provisioning/revocation, old-form policy and UI are not implemented by this bounded adapter. It refuses existing different versions rather than overwriting them. Synthetic collectors are provisioned/revoked only by the isolated pilot harness.

Config is not authorization: future application caller must enforce department/role/assignment rules, retrieve tenant-owned connection/project scope, and use an administrator-reviewed destination allowlist with appropriate network restrictions. No shared integration begins without ownership acknowledgement and stable baseline. No secrets, actual remote publication, production action or migrations performed.

Next: verify an actual supported field client, then agree shared integration. IF-4 and IF-5 remain gated. Behavioral journeys already designed in `behavioural-test-plan.md`.

## Real local pilot and corrected defects

Built and ran unmodified official Central backend source at root tag v2026.3.1 (`7d6de621955c5bb6a68e098ca10c9cbb92285cdf`), backend `de0d2a07fd7c9ff698cbc312e550dd40ff058340`. API-only harness uses its own PostgreSQL 14.24 and Caddy TLS proxy, loopback port 8443, independent network/volumes and resource limits. No full Central frontend/Enketo renderer was provisioned. Reproduction, limits and stop/start commands: [pilot README](pilot/README.md).

Executed `python docs/reports/infrastructure-implementation/pilot/run_central_pilot.py` against the actual server, not MockTransport. Checks: scoped project-manager publication; exact XML readback; publication replay; denial of a different project's access; unassigned collector cannot list form; assigned collector can download; synthetic completed instance written to a local queue before upload; OpenRosa preflight/multipart upload; repeated upload leaves one submission; two complete attachments; persisted values and attachment hashes; collector revocation denies subsequent access. [Actual results](evidence/IF-3/central-api-pilot.json). This is a protocol client, not Android/KoboCollect or GIC validation, and it never writes Opsyn inventory.

Two failures were investigated and corrected: readiness expected public project listing while current server returns 401; original 71-character form identity exceeded Central's 64-character schema limit. Added a real failing identity regression, then introduced the shared 58-character full-hash Base32 form identity and reran actual publication. [Original sanitized server error](evidence/IF-3/publication-diagnostic.json), [regression red output](IF-3-central-id-red.txt). Initial GitHub release API request hit anonymous rate limits; Git tag/commit clone succeeded. No claim of querying latest release successfully.

TLS support accepts an explicit CA certificate through `CentralConfig.tls_ca_file`, preserving certificate/hostname verification. No global trust changes or `verify=False`. Isolated runtime is stopped after final verification with volumes retained, as recorded in handoff; it can be resumed without recreating accounts or database schema. No production actions, shared schema changes or commits.
