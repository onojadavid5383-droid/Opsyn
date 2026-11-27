"""pytest plugin (-p tenant_sweep_host): run the real field-collection startup around each test.

httpx's ASGITransport skips the app lifespan, so without this every field-collection route would
answer 503 (not started) and the sweep would neither exercise their tenant checks nor pass fairly.
Provider transport is replaced by a recorder: tenant B must never cause source I/O.
"""
import json

import httpx
import pytest

PROVIDER_CALLS = []


@pytest.fixture(autouse=True)
async def _field_collection_started():
    # Imported here: a -p plugin loads before main's conftest has prepared the environment.
    from app.modules.field_collection.central import CentralAdapter
    from main import app
    control = app.state.field_collection
    assert control is not None, 'Field-collection routes are not registered; the sweep would not cover them.'

    async def provider(request):
        PROVIDER_CALLS.append(f'{request.method} {request.url.path}')
        return httpx.Response(503)
    control._adapter_factory = lambda config: CentralAdapter(config, transport=httpx.MockTransport(provider))
    # Collection's startup guard refuses a superuser app session (runtime_role) by design, while the
    # sweep deliberately runs requests as superuser. Only startup verification gets the restricted role;
    # every request still goes through the sweep's own superuser db_session.
    import os

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    restricted = create_async_engine(os.environ['IF_SWEEP_APP_URL'], poolclass=NullPool)
    control._sessions = async_sessionmaker(restricted, expire_on_commit=False)
    try:
        async with control.lifespan(app):
            yield
    finally:
        await restricted.dispose()


def pytest_sessionfinish(session, exitstatus):
    from main import app
    routes = sorted(f'{sorted(r.methods - {"HEAD", "OPTIONS"})} {r.path}' for r in app.routes
                    if getattr(r, 'path', '').startswith('/api/v1/field-collection/'))
    with open('/tmp/tenant_sweep_field_collection.json', 'w') as f:
        json.dump({'registered_field_collection_routes': routes, 'provider_calls': PROVIDER_CALLS}, f, indent=2)
