# Work-item issuance contract (IF-4B.5)

Candidate API and schema in the isolated worktree; not installed in shared Opsyn.

`POST /api/v1/field-collection/work-items` accepts:

```json
{
  "idempotency_key": "<new UUID, retained for retries>",
  "connection_id": "<approved tenant connection UUID>",
  "design_id": "<design UUID>",
  "target_id": "<asset UUID in that design>",
  "schema_version_id": "<published form version UUID>",
  "assigned_user_id": "<capturer UUID>",
  "reviewer_user_id": "<different reviewer UUID>",
  "central_actor_id": 123,
  "max_accuracy_m": 10,
  "position_field": "position",
  "code_field": "box_id",
  "reference_field": "work_item_ref"
}
```

The authenticated issuer needs current `deployment.update` and either current
ownership of the design's project (`projects.owner_id`) or `settings.admin`.
This is the initial narrow assignment policy for this adapter, not a universal
project-membership engine. Existing departmental RBAC still applies. A capable
but unassigned manager cannot issue; owner access alone is insufficient.
The capturer needs `asbuilt.capture`; the separate reviewer needs
`deployment.update`. All must be active, nondeleted staff in this tenant.
An issuer may also capture or review, subject to existing separation rules.
Issuance itself approves neither evidence nor deployment.

The client selects staff and a scoped Central collector ID to assign; it cannot
provide the authenticated caller, tenant, server URL/project, credentials, raw
XML/manifest, transport or arbitrary validation policy. Existing approved server
profiles resolve the target and secrets. Requests are strict; finite positive
GPS accuracy is mandatory and field names are bounded identifiers.

Exactly one registered publication for this connection/version is required,
including its stored exact XML/manifest and current published snapshot. Before
row locks, Central must report that exact form version as published, its bounded
XML digest must match, and the assigned project collector must still be active.
This uses GET only; it never publishes a form or provisions a collector. Remote
outages return 503; absent/different forms return 409; inactive collectors return
403. There is no distributed lock preventing subsequent remote revocation.

A tenant/key advisory transaction lock precedes row locks. The service rechecks
issuer/ownership under the existing design-first order, locks project and
connection for share, rechecks publication under form/version share locks,
and calls existing registration. That enforces open deployment, target membership,
field mappings, staff capabilities and reviewer separation, and captures the
current target timestamp for later stale-base detection.

Assignment, required work-reference binding and immutable issuance audit record
commit together with the request transaction. Binding records the real issuer;
it does not impersonate the reviewer. Existing separately configured legacy
bindings still require the assigned reviewer. Binding/audit failure leaves no
new assignment. Candidate tables have FORCE RLS, tenant-safe work/binding FKs
and SELECT/INSERT-only grants; coordinated user-FK hardening remains pending.

Creation and replay return 201 with safe assigned work metadata,
`reference_field`, and `reused`. Same tenant/key, issuer and normalized request
reuse one assignment, including simultaneous requests. Changed payload or issuer
returns 409. Current issuer capability/ownership is required on replay. Replay
does not contact Central, modify/reactivate work, refresh its base timestamp,
or require an open package/active connection: it returns the historical result.
A new key requests new work and must pass all current-state checks.

Issuance does not bypass assigned reads, capture or review. Existing GET/list
routes still require the corresponding capturer/reviewer assignment. Issuers
retain their result through authorized replay; no broad receipt export is added.

The published required reference field must receive the returned work UUID in
the field-client form. Client prefill/delivery, publication API/UI, worker
discovery/checkpoints and a combined live-device pilot remain pending. A required
reference is not assumed to appear automatically on a device. Apply no staging
SQL to shared Opsyn; coordinate current migrations and explicit API/runtime/inbox
registration first.
