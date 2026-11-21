# Publication contract (IF-4B.6)

Candidate owned API/schema. Shared Opsyn startup and migrations remain unchanged.

Supply `publication_runtime=PublicationRuntime(...)` to the explicit registration
hook. Without it, publication routes return 503. A trusted `ExportPolicy` pins a
tenant, registered connection, published schema version, exact immutable field
allowlist and review reference. `ValidatorConfig` supplies local Java/JAR paths,
expected JAR SHA-256 and a bounded timeout. These are operator configuration,
never request parameters or statements supplied by a field collector. There is
no export-policy administration UI/API or dynamic shared-policy registry yet.
Published rules unsupported by mapping v1 fail closed rather than being stripped.

| Request | Authority | Outcome |
|---|---|---|
| `POST /publications` with `{policy_id,idempotency_key}` | Current `forms.admin` | Resolve approved source/target, compile, execute actual pinned ODK validator, retain immutable PREPARED intent; 201 |
| `GET /publications/{id}` | Current `forms.admin` plus preparer or `settings.admin` | Safe PREPARED/CONFIRMED status; no XML/manifest/snapshot/validator output/secrets |
| `POST /publications/{id}/publish` with `{}` | Same authority | Revalidate exact stored bytes, publish/reconcile Central, atomically register exact mapping/artifact and confirmation; 200 |

Use existing JWT, tenant, staff and department/role capability checks. All actors
must be active/nondeleted. A general form administrator cannot publish someone
else's prepared intent without `settings.admin`. This authorizes form export,
not capture, evidence acceptance, package completion or infrastructure promotion.
No literal department/role names or parallel approval engine are introduced.

Preparation makes no provider request. It retains exact XML/manifest, source and
policy fingerprints, successful validator JAR/XML identity, actor and time.
Validation runs outside row locks. Before insertion, recheck current authority,
active connection and unchanged published source; serialize retries by tenant/key.
Same key/preparer/policy returns the original intent. Changed issuer/policy or a
second key for the same connection/version conflicts; reconcile existing intent.
No source title/field changes silently rewrite a prepared artifact.

Publishing is a second request so the intent must already be durable. Read the
stored bytes and current source/policy, execute the pinned validator again, and
recheck staff/source before provider I/O. Existing Central adapter reconciles
exact published version/XML before creation and after conflicts/lost responses;
it never overwrites a different remote form/version. Provider/validator I/O
finishes before connection/version/schema row locks and the intent's advisory
serializer. The final
transaction rechecks active connection/source/actor, then registers mapping,
exact artifact and actor-stamped confirmation together. Concurrent retries yield
one confirmation; `reused` denotes local intent/result reuse, while the private
confirmation records whether Central's existing form was reused.

There is no transaction across Central and Opsyn. A lost response, database
failure, account revocation, connection disable or source change after remote
creation can leave Central published and local state PREPARED. No successful
confirmation is returned in that case. Preserve the intent and resolve current
authority/configuration; retry the same publication ID to read back exact remote
bytes and complete local registration. Never delete/recreate the remote form
blindly. In-flight remote effects cannot be rolled back by disabling transfer.
Stopping transfer prevents new authorized starts and local confirmation after
the disable commits; it cannot cancel a remote write already in progress.

Once locally CONFIRMED, authorized replay returns historical metadata without
provider/validator I/O or an active transfer link. It does not claim that Central
still hosts that form. New work issuance performs its own current remote checks.
Renaming the form after preparation does not rebuild XML. Snapshot, export-policy
or validator changes before confirmation require reconciliation. Version upgrades
over an existing Central form remain refused pending a verified draft workflow.

Intent/confirmation tables are append-only under SELECT/INSERT-only app grants,
with FORCE RLS, tenant-safe connection/version/job FKs, bounded stored artifacts,
uniqueness and reference indexes. No DDL runs on import. User-reference hardening,
migration/backfill/downgrade, transaction-response boundaries, validator resource
limits, production secret/configuration lifecycle and combined regressions must
be coordinated before exposure. Retained artifacts contain form definitions and
labels and need the normal retention/access policy; raw validator output is not
stored or returned by these endpoints.

This exports form definitions. Assignment delivery/prefill of work UUIDs to
actual clients, collectors' remote provisioning, discovery/worker/checkpoints,
UI, live combined Central/device pilot and shared installation remain pending.
