# Approved-reference credential lifecycle

Managed startup probes each approved token reference, validates it and discards
the token from its profile registry. Profiles retain their fixed tenant, ID,
origin allowlist, project and optional CA, with a nonsecret placeholder. On each
new source adapter, resolve that exact profile's trusted token reference again.
Callbacks are trusted server configuration; HTTP requests cannot choose a
reference, credential, tenant, origin or remote project.

Resolution defaults to a five-second deadline (operator-configurable up to
fifteen seconds). Tokens must satisfy the existing ASCII credential contract
and the 8192-character bound. Failure, missing/invalid credentials or timeout
refuses the operation without falling back to a prior value. Cancellation
propagates. The secret callback must be nonblocking and cooperate with async
cancellation. No token refresher, login/password exchange, persistent token cache
or production secret-store binding is introduced.

After resolution, re-read the tenant connection. Disabled, removed or changed
connection metadata prevents constructing a source client. Existing capability,
assignment and source/domain rechecks still apply. Source adapters close their
HTTP clients through their existing context managers; credentials are not returned
in metadata/briefs. Credentials can change for subsequent adapters without
changing immutable publication identity or duplicating an issuance/delivery.

An already constructed adapter retains the credential for that operation.
Rotating a local reference cannot recall an external request; revoke the old
provider credential there and retain/reconcile uncertain publication outcomes
through the existing intent protocol. Provider rejection prevents successful
local progress. This slice does not promise cancellation of every in-flight
provider operation or remote rollback.

Raw database credentials are resolved only for startup; use a drained, verified
managed restart to rotate the inbox DSN. Never swap an unverified live pool.
Production secret storage, rotation/runbooks, collector credentials and audit
policy remain deployment/security responsibilities. Direct legacy
`CollectionRuntime` registration without a callback deliberately retains static
operator credentials and requires restart for rotation; managed registration
always supplies the approved-reference resolver.

See [startup](STARTUP.md) and the
[implementation note](../../../../docs/reports/infrastructure-implementation/IF-4B.13-implementation-note.md).
