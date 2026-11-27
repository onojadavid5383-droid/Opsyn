# IF-4B.26 - Collector form-access provisioning (design)

Date: 18 November 2026 (Africa/Lagos). Status: **design; decisions taken 18 Nov (below); A and B verified in the worktree ([note](IF-4B.26-implementation-note.md))**.
Requirements: complementary plan package C ("collector provisioning") and F, and the IF-4B.25
design's follow-ups ("explicit provisioning, least-privilege per-form grants ... revocation and
uncertain remote-write recovery").

## Problem

Since 25B, the coordinator picks an existing Central App User. Delivery then refuses the work
unless that App User already holds the exact form's grant (`collector_form_access`), and
granting it still happens by hand in Central. This chunk makes the grant, and its revocation,
an explicit, audited Opsyn action that is least-privilege and safe when a response is lost.

## Scope (26A)

- **Grant:** "Give *Field crew 123* access to *Assigned intake v1*". It is allowed only for
  the App User and exact published form bound to an **issued, active assignment**, never for
  an arbitrary actor/form pair. In Central it is
  `POST /v1/projects/{p}/forms/{form}/assignments/app-user/{actor}`.
- **Revoke:** the inverse (`DELETE` on the same path). It is offered when the assignment is
  inactive or closed, or explicitly. It is refused while another active assignment still needs
  the same pair (the grant is shared).
- **Uncertain outcome:** follow the `ensure_published` pattern. Read first; write once; on a
  lost response or error, read back. Never repeat a blind write. The outcome is
  CONFIRMED / ALREADY / UNCERTAIN (retry reconciles by readback, never a second blind write).
- **Durable intent and audit:** a local row is written *before* the remote write (idempotency
  key, who, which pair, why) and updated with the outcome. History is never rewritten.
- **Out of scope:** App User creation, tokens, QR codes and credential delivery (26C, separate
  behavioral gates; tokens never enter normal metadata). Project-level roles, bulk grants and
  unattended workers (package D) are also out.

## Schema (needs coordination)

New table `fc_inbox.collector_grants`:
- tenant_id; id;
- connection_id + project_id (FK to connections);
- form_id + form_version (FK to publications);
- central_actor_id; action GRANT|REVOKE; work_item_id (FK);
- requested_by (users FK); idempotency_key (UNIQUE per tenant);
- outcome PENDING|CONFIRMED|ALREADY|UNCERTAIN;
- created_at / resolved_at.

It gets forced RLS and the tenant policy, has no raw-role grants, and app-role
SELECT/INSERT/UPDATE(outcome, resolved_at) only. It is delivered as namespaced migration
`if_collection_0003` with `down_revision='0134'`; downgrade drops it only when it is empty.
Readiness adds it to `SUPPORTED_REVISIONS`. This inserts into main's linear chain, so the
restructuring session's next migration must chain after it. Agree on that before writing it.

## Decisions (user, 18 November)

Taken: (1) issuing coordinator, (2) explicit action, (3) coordinated `if_collection_0003`.
The options as put to the user:

1. **Who may grant or revoke?** Recommended: the same authority that issued the work (current
   project owner with `deployment.update`, or settings admin), limited to their own active
   assignments. Alternative: settings admin only, treating remote access as connection
   administration.
2. **When?** Recommended: an explicit action on the issued assignment, with confirmation
   (like issuance), so the remote write is never a side effect. Alternative: automatically at
   issuance, one step but a hidden remote write.

## Acceptance (26A)

- **Unit HTTP contracts:** path/role exactness; read-first reuse; lost response -> readback
  confirmed or uncertain; 409/403/5xx; never a second blind write.
- **Real JWT/restricted-role/PostGIS journeys:**
  - grant -> delivery succeeds for that App User;
  - revoke -> delivery 403;
  - replay with the same key changes nothing;
  - shared-grant revoke is refused;
  - owner/capability/tenant loss is checked before and after provider I/O;
  - cross-tenant 404s, run through our sweep slice.
- **Negative control:** remove the post-I/O recheck in memory; the owner-loss case must fail.
- **Migration:** round trip on a fresh clone; nonempty downgrade refused; fingerprint and
  forced-RLS proof.
- **26B (later):** UI on the assignment detail, with a real browser journey.
