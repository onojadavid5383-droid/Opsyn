# ============================================================
# OPSYN CONTEXT — app/core/context.py
# Python contextvars for per-request tenant isolation.
# TenantMiddleware sets these before any endpoint runs.
# get_db() reads tenant_id_ctx to inject SET LOCAL app.tenant_id.
# ============================================================

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional
import uuid

# Set by TenantMiddleware on every authenticated request.
# get_db() reads this to scope every DB session to the correct tenant.
tenant_id_ctx: ContextVar[Optional[uuid.UUID]] = ContextVar(
    "tenant_id_ctx", default=None
)


@contextmanager
def tenant_scope(tenant_id: Optional[uuid.UUID]):
    """Scope sessions opened inside the block to `tenant_id`, then restore the
    caller's context -- for helpers that open their own session mid-request."""
    token = tenant_id_ctx.set(tenant_id)
    try:
        yield
    finally:
        tenant_id_ctx.reset(token)
