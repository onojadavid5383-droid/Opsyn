"""Shared safeguards for downloadable exports."""
from __future__ import annotations

import csv
import io
import logging
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.core.config import settings
from app.core.redis_client import redis_pool
from app.core.database import get_db
from app.dependencies.auth import get_current_user
from fastapi import Depends

security_logger = logging.getLogger("opsyn.security")


def csv_safe(value):
    """Neutralize spreadsheet formula prefixes while preserving cell text."""
    if value is None:
        return ""
    value = str(value)
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def csv_bytes(rows, headers):
    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow([csv_safe(value) for value in headers])
    for row in rows:
        writer.writerow([csv_safe(value) for value in row])
    return output.getvalue().encode("utf-8")


def csv_rows_bytes(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    for row in rows:
        writer.writerow([csv_safe(value) for value in row])
    return output.getvalue().encode("utf-8")


def stream_csv(statement, headers, tenant_id, row_mapper: Callable, lease: "ExportLease",
               batch_size: int = 200, request: Request | None = None):
    """Stream server-side cursor batches from a request-owned DB session."""
    from sqlalchemy import text
    from app.core.database import AsyncSessionLocal

    async def body():
        result = None
        emitted = 0
        try:
            if request is not None:
                request.state.export_rows_streamed = 0
            yield csv_bytes([], headers)
            async with AsyncSessionLocal() as stream_db:
                if tenant_id:
                    await stream_db.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"),
                                            {"tenant": str(tenant_id)})
                await set_export_statement_timeout(stream_db)
                result = await stream_db.stream(statement.limit(settings.EXPORT_MAX_ROWS).execution_options(
                    stream_results=True, yield_per=batch_size
                ))
                async for batch in result.partitions(batch_size):
                    emitted += len(batch)
                    if request is not None:
                        request.state.export_rows_streamed = emitted
                    yield csv_rows_bytes([row_mapper(row) for row in batch])
        finally:
            if result is not None:
                await result.close()
            await lease.release()
    return body()


def csv_response(content: bytes, filename: str):
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )


@dataclass
class ExportLease:
    redis: object
    user_key: str
    global_key: str
    member: str

    async def release(self):
        await self.redis.zrem(self.user_key, self.member)
        await self.redis.zrem(self.global_key, self.member)


async def acquire_export_lease(request: Request, caller) -> ExportLease:
    """Apply user+IP hourly quotas and bounded concurrent exports in Redis."""
    client = redis_pool.client
    if client is None:
        raise HTTPException(503, "Export service is temporarily unavailable.")
    ip = request.client.host if request.client else "unknown"
    uid = str(caller.id)
    keys = [
        f"export:rate:user:{uid}",
        f"export:rate:ip:{ip}",
    ]
    try:
        for key in keys:
            count = await client.incr(key)
            if count == 1:
                await client.expire(key, 3600)
            if count > settings.EXPORT_RATE_LIMIT:
                raise HTTPException(429, "Export rate limit exceeded.", headers={"Retry-After": "3600"})
        user_key = f"export:concurrency:user:{uid}"
        global_key = "export:concurrency:global"
        member = secrets.token_urlsafe(18)
        # One Lua operation prevents races between the global and per-user caps.
        script = """
        local now = tonumber(ARGV[1]); local ttl = tonumber(ARGV[2]);
        redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now);
        redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now);
        if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[3]) or
           redis.call('ZCARD', KEYS[2]) >= tonumber(ARGV[4]) then return 0 end;
        redis.call('ZADD', KEYS[1], now + ttl, ARGV[5]);
        redis.call('ZADD', KEYS[2], now + ttl, ARGV[5]);
        redis.call('EXPIRE', KEYS[1], math.ceil(ttl / 1000));
        redis.call('EXPIRE', KEYS[2], math.ceil(ttl / 1000));
        return 1
        """
        import time
        ttl = settings.EXPORT_MAX_DURATION_SECONDS * 1000
        acquired = await client.eval(
            script, 2, user_key, global_key, int(time.time() * 1000), ttl,
            1, settings.EXPORT_MAX_CONCURRENT, member,
        )
        if not acquired:
            raise HTTPException(429, "Export concurrency limit reached.", headers={"Retry-After": "30"})
        return ExportLease(client, user_key, global_key, member)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Export service is temporarily unavailable.") from exc


async def record_export_event(request: Request, resource: str, outcome: str,
                              response_code: int, row_count=None, columns=None):
    """Persist export metadata only; never records response/file contents."""
    try:
        from app.core.database import AsyncSessionLocal
        from app.modules.audit.router import AuditLog

        raw_user_id = getattr(request.state, "user_id", None)
        raw_tenant_id = getattr(request.state, "tenant_id", None)
        try:
            user_id = uuid.UUID(str(raw_user_id)) if raw_user_id else None
        except (TypeError, ValueError):
            user_id = None
        try:
            tenant_id = uuid.UUID(str(raw_tenant_id)) if raw_tenant_id else None
        except (TypeError, ValueError):
            tenant_id = None
        allowed_filter_keys = {
            "status", "source_app", "date_from", "date_to", "actor_id", "action", "schema_id"
        }
        filters = {
            key: value[:200]
            for key, value in request.query_params.multi_items()
            if key in allowed_filter_keys
        }
        entry_status = outcome
        action = {"success": "export.success", "denied": "export.denied"}.get(outcome, "export.failed")
        async with AsyncSessionLocal() as db:
            if tenant_id:
                from sqlalchemy import text
                await db.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"),
                                 {"tenant": str(tenant_id)})
            db.add(AuditLog(
                tenant_id=tenant_id,
                actor_id=user_id,
                action=action,
                target_type=resource[:80],
                ip_address=request.client.host if request.client else None,
                user_agent=(request.headers.get("user-agent") or "")[:2000],
                request_id=str(getattr(request.state, "request_id", ""))[:100] or None,
                role_level=getattr(request.state, "role_level", None),
                endpoint=request.url.path[:255],
                filters=filters,
                columns=list(columns or []),
                row_count=max(0, int(row_count)) if row_count is not None else None,
                status=entry_status,
                after_state={"response_code": int(response_code)},
            ))
            await db.commit()
    except Exception:
        security_logger.exception("export.audit_write_failed", extra={"endpoint": request.url.path})


def leased_response(body, lease: ExportLease, *, request: Request | None = None,
                    audit_resource: str | None = None, audit_columns=None,
                    audit_rows: int | None = None, **kwargs):
    async def guarded_body():
        outcome = "success"
        try:
            if hasattr(body, "__aiter__"):
                async for item in body:
                    yield item
            else:
                for item in body:
                    yield item
        except BaseException:
            outcome = "failed"
            raise
        finally:
            close = getattr(body, "aclose", None)
            try:
                if close is not None:
                    await close()
            except Exception:
                outcome = "failed"
                security_logger.exception("export.stream_cleanup_failed")
            try:
                if request is not None and audit_resource is not None:
                    import asyncio
                    await asyncio.shield(record_export_event(
                        request, audit_resource, outcome, kwargs.get("status_code", 200),
                        getattr(request.state, "export_rows_streamed", audit_rows), audit_columns,
                    ))
            finally:
                await lease.release()
    return StreamingResponse(guarded_body(), background=BackgroundTask(lease.release), **kwargs)


async def export_guard(request: Request, caller=Depends(get_current_user)):
    lease = await acquire_export_lease(request, caller)
    try:
        yield lease
    finally:
        await lease.release()


def reject_unknown_query_params(request: Request, allowed: set[str]):
    unknown = set(request.query_params.keys()) - allowed
    if unknown:
        raise HTTPException(422, "Unknown export filter(s).")


async def set_export_statement_timeout(db):
    await db.execute(
        __import__("sqlalchemy").text("SELECT set_config('statement_timeout', :timeout, true)"),
        {"timeout": f"{settings.EXPORT_STATEMENT_TIMEOUT_MS}ms"},
    )
