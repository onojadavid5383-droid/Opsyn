# Shared application installation

The application factory reads `FIELD_COLLECTION_CONFIG_FILE`. Empty means
collection endpoints return HTTP 503 with setup guidance and execute no collection operations.
The narrow receipt-review error handler remains registered
for existing deployment routes and retained receipt review. A configured operator
file constructs one controller; its lifespan runs after core DB-role/Redis setup
and releases collection resources before host Redis cleanup. Startup performs
no migrations, grant repair, backfill or source-provider request.

The default Alembic graph includes immutable `if_collection_0001` after 0129 and
`if_collection_0002` for narrow core-role review access. Default schema-only
installation grants the existing `opsyn_app` role enough access for the guard on
ordinary deployment submissions; it grants no raw-inbox write access. The core
role's existing public CREATE permission for the form builder is preserved.
Custom core role names use `-x collection_application_role=...`.

Provision distinct restricted application/inbox LOGIN roles through the existing
database administration/secret process. Migration runs with the owner/system URL.
For initial explicit binding:

```sh
alembic -x collection_application_role=opsyn_app -x collection_inbox_role=opsyn_collection_raw upgrade head
```

If schema-only upgrade already ran, upgrades do not replay role grants. Bind the
existing roles explicitly with the owner environment (no passwords in arguments):

```sh
python -m app.modules.field_collection.install_roles --application-role opsyn_app --inbox-role opsyn_collection_raw
```

Binding validates restricted identities and grants only the frozen v0001 bundle;
it does not remove unknown excess privileges. Actual managed startup must still
pass the current schema/role/policy/FK/guard/grant/database preflight. Reconcile
old staging/source markers deliberately; installation refuses unknown adoption.
Do not run a collection upgrade against a development/production DB merely to
reproduce the disposable tests.

Use an absolute path to a trusted UTF-8 JSON file, at most 64 KiB, with strict
keys and no duplicate JSON keys. It contains references, never secret values:

```json
{
  "format": 1,
  "inbox_dsn_ref": "inbox.database",
  "profiles": [{
    "profile_id": "central-pilot",
    "label": "Approved ODK server",
    "tenant_id": "00000000-0000-0000-0000-000000000001",
    "origin": "https://central.test",
    "project_id": 7,
    "token_ref": "central.publisher",
    "allowed_origins": ["https://central.test"]
  }],
  "secrets": {
    "inbox.database": {"file": "/run/secrets/collection_inbox_dsn"},
    "central.publisher": {"file": "/run/secrets/central_publisher_token"}
  }
}
```

Development Compose forwards the optional FIELD_COLLECTION_CONFIG_FILE setting.
Use a container path and mount the operator file and secret files read-only with
a local Compose override. Recreate the backend service after changing the setting.

Replace the illustrative tenant/origin/project with approved installation data.
Optional `tls_ca_file`, Java/JAR paths and secret-file paths must be absolute.
References must match exactly those used by the approved configuration. A secret
may alternatively specify one `env` name beginning `OPSYN_COLLECTION_SECRET_`.
Missing/oversized secrets fail closed. Mounted files are read in bounded chunks
through a thread so filesystem reads do not block the event loop; file secrecy,
atomic replacement, filesystem availability and mount permissions are host duties.
Only trailing newlines are removed. Environment updates in a deployment normally
require restart; an already-running process does not inherit a changed env file.
Approved token files can rotate for subsequent operations; raw DSNs use verified
restart. See [credentials](CREDENTIALS.md).

For publication, configure `policies` and `validator` together. Each policy pins
`policy_id`, tenant/connection/schema-version UUIDs, reviewed `allowed_field_keys`
and a `policy_reference`; each is checked against the real published snapshot and
current field permissions. Validator settings require absolute `java_path`,
`jar_path`, `jar_sha256`, optional bounded `timeout_seconds` and `limits` from
[validation controls](VALIDATION.md). `resources` accepts only the documented
pool/startup/query/close/credential timeout settings from [startup](STARTUP.md).
The initial operator loader is not frontend policy administration or collector
provisioning, which remain separate work.

See the [implementation note](../../../../docs/reports/infrastructure-implementation/IF-4B.14-implementation-note.md)
for exact integration verification and remaining release gates.

## Production-mode binding check

The explicit owner-run role binder includes a read-only grant on
`public.alembic_version(version_num)` for the selected collection application,
because core 0108 revokes access by default. This permits exact startup preflight
without granting migration writes. Raw evidence identity receives no public
business/stamp access. Do not repair grants at runtime or use the owner as the
HTTP application role. See [migration binding](MIGRATIONS.md) and the
[IF-4B.16 evidence](../../../../docs/reports/infrastructure-implementation/IF-4B.16-implementation-note.md)
for disposable production-mode checks and remaining deployment limitations.

