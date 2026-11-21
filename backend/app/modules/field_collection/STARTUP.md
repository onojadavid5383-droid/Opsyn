# Managed collection startup contract

`ManagedCollection` is an explicitly installed boundary. Constructing or importing
it performs no database, provider or migration work. Main's shared factory
registers it when a trusted operator file is configured; see [host binding](HOST.md).
[API contract](API.md), [migration contract](MIGRATIONS.md)
and [behavioral evidence](../../../../docs/reports/infrastructure-implementation/IF-4B.11-implementation-note.md)
describe the separate installation gates.

The host supplies `StartupConfig`, its existing application-session factory and
an async secret provider taking trusted reference names. `ProfileSpec` binds each
approved tenant/profile to an HTTPS origin allowlist, remote project and token
reference; optional CA files must be absolute and loadable. Requests cannot
register profiles, origins, credentials or policies. No production secret source
is selected by this module. Tokens stay inside the runtime, not API metadata.
Configure export policies and the pinned `ValidatorConfig` together when enabling
publication; missing Java/JAR or a mismatching JAR hash refuses startup.

Compose this boundary with the host lifespan before serving requests:

```python
collection = ManagedCollection(config, application_sessions, secret_provider)

@asynccontextmanager
async def lifespan(app):
    async with existing_host_lifespan(app):
        async with collection.lifespan(app):
            yield

app = FastAPI(lifespan=lifespan)
# Retain the host's tenant middleware, JWT dependencies and domain error handlers.
collection.register(app)
```

Register once on the intended app. The router refuses collection requests with
503 before successful startup and after shutdown; normal JWT, capability,
assignment and domain-state checks still apply while ready. Restarting the same
controller after cleanup does not register duplicate routes. Concurrent/nested
lifespans are refused. This example describes composition; it does not edit the
shared host or install a migration automatically.

Preflight uses the actual host application session and newly created inbox pool.
Both must be distinct, restricted LOGIN roles without memberships or administrative
attributes. They must connect to the same database, proved by database identity
and a shared transaction advisory lock. With tenant context cleared locally,
preflight recognizes only reviewed `if_collection_0001`/`if_collection_0002` heads,
21 FORCE-RLS tables and their
single expected policy shape, 17 validated composite tenant foreign keys, exact
invoker guard body/trigger and role-specific relation/column/function privileges.
Unexpected collection views/functions and raw-role access to public business
relations are refused; extension-owned metadata is excluded. No tenant rows may
be visible without context. The frozen v0001 asset bundle is hash-checked.
The application retains public CREATE for the existing form builder; neither
runtime role may create collection objects, and raw public CREATE is refused.

Preflight performs no schema repair, DDL, backfill, source-provider request or
approval. A mismatch raises a bounded sanitized `InstallationError` code; secrets
and driver exceptions are not returned. This is a startup check, not continuous
attestation or an audit of every function/security-definer path in the database.
Database-owner and secret-provider authority remain host responsibilities.

The controller owns the inbox pool and optional publication validator runner;
shutdown cancels queued/active validation before closing the pool. Pool defaults: maximum two
connections, five-second connection timeout, fifteen-second query timeout,
forty-five-second startup timeout and five-second shutdown timeout. Configuration
enforces finite ceilings (10 connections; 15/30/60/15 seconds respectively).
Failed or cancelled startup releases the pool; shutdown first clears readiness,
then shields bounded close and terminates a pool that cannot close in time.
Host lifespan errors retain their original identity. The host owns its application
engine and request-draining policy. A custom trusted `pool_factory` must return
an awaitable asyncpg-Pool-compatible object, including `terminate()`; it is not
an async coroutine factory.

Managed [token reference resolution](CREDENTIALS.md) picks up current credentials
for each new adapter; raw DSN rotation uses verified restart. There is no unattended
identity, scheduler, token refresh/login exchange or production credentials binding
here. [Publication execution controls](VALIDATION.md)
are configured with the validator; production OS isolation and worker
authorization remain follow-up work. Native device/client compatibility,
frontend journeys, legacy adoption and combined shared installation are separate
gates; a successful preflight does not prove them.
