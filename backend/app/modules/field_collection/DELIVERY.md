# Manual assignment brief (IF-4B.7)

Candidate API/schema in the isolated worktree; not installed in shared Opsyn.

`POST /work-items/{id}/deliveries` with `{idempotency_key: UUID}` returns a minimal
assignment brief only to the assigned capturer with current `asbuilt.capture`.
The reviewer and an unassigned administrator receive no automatic delivery right.
Use existing JWT/tenant dependencies; strict bodies cannot choose values, source
actors, URLs, tenants or credentials. Successful replies carry `Cache-Control:
no-store` and `Pragma: no-cache`.

The packet identifies the exact form ID/version/title/XML digest, the assigned
work UUID and box code to enter in their mapped fields, plus the named GPS field
and its accuracy requirement. `entry_method` is `manual`. GPS coordinates, photos,
tests, customer lists, staff/source tokens and raw form definitions are not supplied.
This is an assignment brief for manual entry, not an ODK import file, deep link,
configuration QR code, receipt of device delivery or automatic form prefill.
An online API consumer can display/download the packet; there is no new UI here.

Before issuing the brief, require active work, current open package, exact stored
artifact/binding and unchanged target. Outside local row locks, verify the exact
published Central form, active App User, open form state and explicit form-level
`app-user` role assignment to that source actor. The role path matches the pinned
Central source and earlier real pilot. Metadata reads are capped at 1 MiB, role
lists at 1000 actors; only a Boolean access result leaves the adapter. Inherited
project/site grants are not accepted as substitutes in this initial strict path.
Missing/closed/revoked access denies delivery, provider/malformed/oversize errors
return 503, changed source/target returns 409. No source grant is created here.
The configured service credential needs permission to read form metadata/XML,
App User status and form-role assignments; missing read authority fails closed.

Then serialize the tenant/retry key before taking design, connection, work and
target locks, recheck local actor/assignment/package/provenance/target, and store
an immutable actor/time/packet/digest record in the request transaction. The
source check is a point-in-time observation; remote state can change afterward.
No provider request holds local row locks. The brief records only what Opsyn
issued, not what a device received or a technician completed.

Same key, capturer, assignment and deterministic packet reuse one record,
including concurrent requests. Reusing a key for other work/actor/content conflicts.
Every retry still checks current local and source authority; it does not act as
an unrestricted historical export. Local audit failure returns no successful
brief and rolls back the record; retry may safely create it. Append-only grants,
tenant-safe binding FK and FORCE RLS protect records in the staged database.

Manual workflow: configure/download the correct form using existing Central /
Collect provisioning; obtain the brief while authorized; enter its work reference
and box code in that form; capture actual GPS/media in the field; submit through
the assigned collector; use existing on-demand capture, forwarding and separate
review. Reusing one form across projects still relies on the exact work UUID.
The UUID is an identifier, not a bearer credential or permission to approve work.
Intake independently verifies source collector/reference/box and current state.
Previously downloaded information cannot be remotely erased when access changes.

The manual choice follows the documented Android integration model; it does not
infer generic browser prefill support. References checked 12 November 2026:
[ODK Collect API](https://docs.getodk.org/collect-api/),
[Central form assignment API](https://docs.getodk.org/central-api-form-management/#listing-all-actors-assigned-some-form-role),
[pinned App User role](https://github.com/getodk/central-backend/blob/de0d2a07fd7c9ff698cbc312e550dd40ff058340/lib/model/migrations/20190917-01-cleanup-app-user-role.js).

Native assignment delivery/prefill, actual-device/version support, client/credential
provisioning UI, discovery/worker/checkpoints and shared migration/startup remain
pending. Do not apply staging SQL to shared Opsyn or mark mobile compatibility
passed from these API/DB tests. Coordinate user-FK hardening, export retention,
current-baseline regressions and production operational controls before exposure.
