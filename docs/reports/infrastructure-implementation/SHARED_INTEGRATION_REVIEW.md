# Shared integration coordination review

Date: 13 November 2026. The user has explicitly confirmed: **"Shared files have
been handed over."** Shared integration may proceed under the ongoing implementation
authorization, preserving existing changes. This does not authorize production rollout.

Ready owned components: namespaced `if_collection_0001` after 0129, restricted
app/raw roles, `ManagedCollection` registration/lifespan/readiness, approved
profile/export-policy/validator configuration, authenticated collection APIs,
assigned issuance/intake/discovery/jobs and separate existing domain review.
IF-4B.12 verifies publication execution resources; IF-4B.13 verifies
approved-reference credential rotation. Read the current
[complementary plan](C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/docs/plans/INFRASTRUCTURE_COMPLEMENTARY_IMPLEMENTATION_PLAN.md)
and [host contract](../../../backend/app/modules/field_collection/STARTUP.md).

| Shared boundary | Proposed installation change | Preserve and verify |
|---|---|---|
| `backend/main.py` application factory/lifespan | Explicitly construct/register the owned controller and compose its lifespan inside host setup/cleanup; retain tenant, JWT, audit and domain error handlers | Existing DB-role verification, Redis/engine shutdown, disabled/pre-ready behavior, all existing routers and tests |
| `backend/alembic.ini` and migration invocation | Agree parent lineage, then include owned version location with the existing location and OS path separator; retain the namespaced revision identity | Current linear/branch graph, no numeric revision collision, refusal of unknown staging and evidence-preserving rollback |
| `backend/app/core/config.py` / deployment-owned secret source | Bind approved nonsecret profile/policy/validator settings and trusted async secret references to the existing deployment convention | No HTTP credentials/origin/tenant injection; restricted separate raw DSN, secret rotation/restart, pinned local tooling, no secrets in logs |
| Auth/worker registration (separate follow-up) | Agree durable least-privilege delegation, expiry/revocation and tenant/session semantics before unattended scheduler wiring | Existing current-JWT staff path remains; a stored staff ID is not authentication; jobs never approve work |
| Frontend app/routes/navigation and form-builder interfaces | Allocate a field-collection administration/review namespace and entry points after backend installation | Existing RBAC, technician/manager separation, assigned scope, real browser persistence/denials; no duplicate workflow or review engine |

Main's inspected handoff still records 4.2/0128 completed and 4.3/0129 next.
The isolated tests use a preserved 389-file uncommitted 0129 snapshot; they do
not establish an acknowledged committed combined baseline. Before shared edits,
inspect the current graph/source again and record baseline hashes and the narrow
change list. Ownership handover is confirmed by the explicit user reply, not
inferred from timestamps. Existing uncommitted restructuring source must be
preserved; a committed combined baseline remains a release/review gate.

The next phase is IF-4B.14 shared application/graph/configuration integration,
then independent restore/client preparation. Validator and rotation phases have
fresh passing evidence. Production rollout, actual
client/device evidence and remaining workflow/customer/street decisions remain
their own gates.

### 15 November 2026: assignment integration and external 0131

IF-4B.23B's premature pre-typecheck copy caused the U27 disruption recorded by
the restructuring workstream. The unsupported new test option is corrected;
fresh full typecheck/build, native, feature and browser gates now pass. Future
work must stage combined snapshots and verify before shared copies. Their U27
record is preserved, not closed here. Main now has migration 0131 and its FC
readiness entry; preserve both. B's evidence is at 0130. IF-4B.24 must review
and verify compatibility in fresh disposable scope before claiming 0131 support.
