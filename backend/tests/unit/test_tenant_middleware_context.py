"""Every request establishes its own tenant scope and restores the caller."""

import uuid

import pytest
from starlette.requests import Request
from starlette.responses import Response

from app.core.context import tenant_id_ctx
from app.core.security import create_access_token
from app.middleware.tenant_middleware import TenantMiddleware


@pytest.mark.parametrize("path", ["/health", "/api/v1/auth/login", "/api/docs", "/api/v1/auth/activate"])
@pytest.mark.parametrize("fail", [False, True])
async def test_request_clears_inherited_context_and_restores_it(path, fail):
    inherited = uuid.uuid4()
    token = tenant_id_ctx.set(inherited)
    request = Request({"type": "http", "path": path, "headers": []})

    async def endpoint(request):
        assert tenant_id_ctx.get() is None
        if fail:
            raise RuntimeError("endpoint failed")
        return Response()

    try:
        middleware = TenantMiddleware(None)
        if fail:
            with pytest.raises(RuntimeError, match="endpoint failed"):
                await middleware.dispatch(request, endpoint)
        else:
            await middleware.dispatch(request, endpoint)
        assert tenant_id_ctx.get() == inherited
    finally:
        tenant_id_ctx.reset(token)


async def test_authenticated_logout_keeps_tenant_context():
    tenant = uuid.uuid4()
    jwt = create_access_token(str(uuid.uuid4()), {"tenant_id": str(tenant)})
    request = Request({"type": "http", "path": "/api/v1/auth/logout",
                       "headers": [(b"authorization", f"Bearer {jwt}".encode())]})

    async def endpoint(request):
        assert tenant_id_ctx.get() == tenant
        return Response()

    await TenantMiddleware(None).dispatch(request, endpoint)
