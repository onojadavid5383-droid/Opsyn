"""Narrow HTTP translation for the staged receipt review constraint.

Explicit application registration is required; importing this file installs
nothing. Other database errors retain the application's existing handling.
"""
from __future__ import annotations

import inspect

from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError


def is_receipt_guard_error(error: BaseException) -> bool:
    pending = [error]
    seen = set()
    while pending and len(seen) < 24:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if (getattr(current, 'sqlstate', None) == 'PIF01'
                and getattr(current, 'constraint_name', None) == 'if_receipt_review_guard'):
            return True
        pending.extend(value for name in ('orig', '__cause__', '__context__')
                       if isinstance(value := getattr(current, name, None), BaseException))
    return False


def register_review_guard_handler(app) -> None:
    """Register before serving requests, after the standard application handlers."""
    if getattr(app.state, 'field_collection_review_handler', False):
        return
    fallback = next((app.exception_handlers[kind] for kind in DBAPIError.__mro__
                     if kind in app.exception_handlers), app.exception_handlers.get(500))

    async def handler(request, error):
        if is_receipt_guard_error(error):
            return JSONResponse(status_code=409, content={
                'success': False, 'code': 'field_collection_review_blocked',
                'detail': 'Receipt review is blocked. Check source status, provenance and reviewer assignment.',
            })
        if fallback is not None:
            response = fallback(request, error)
            return await response if inspect.isawaitable(response) else response
        raise error

    app.add_exception_handler(DBAPIError, handler)
    app.state.field_collection_review_handler = True
