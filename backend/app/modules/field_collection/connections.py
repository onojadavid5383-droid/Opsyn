"""Tenant connections to operator-approved Central profiles; secrets stay server-side."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
import re
from types import MappingProxyType
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .central import CentralAdapter, CentralConfig, CentralError
from .receipts import InboxScope


@dataclass(frozen=True)
class ServerProfile:
    profile_id: str
    label: str
    config: CentralConfig = field(repr=False)

    def __post_init__(self):
        if (not isinstance(self.config, CentralConfig)
                or not isinstance(self.profile_id, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', self.profile_id)
                or not isinstance(self.label, str) or not 1 <= len(self.label) <= 100
                or any(ord(c) < 32 for c in self.label) or self.config.connection_id is not None):
            raise ValueError('Approved profile identity/label is invalid or already bound to a connection.')


class CollectionRuntime:
    """Build from trusted operator configuration, never an HTTP request body.

    adapter_factory is an internal dependency for integration/testing. A public
    caller cannot choose credentials, origins, tenants, projects or transports.
    """
    def __init__(self, profiles: tuple[ServerProfile, ...], *, adapter_factory=CentralAdapter,
                 token_provider=None, credential_timeout=5):
        if ((token_provider is not None and not callable(token_provider))
                or type(credential_timeout) not in (int, float) or not 0 < credential_timeout <= 15):
            raise ValueError('A trusted token provider and bounded resolution timeout are required.')
        values = {(p.config.tenant_id, p.profile_id): p for p in profiles}
        if len(values) != len(profiles):
            raise ValueError('Duplicate tenant/profile identity.')
        self._profiles = MappingProxyType(values)
        self._factory = adapter_factory
        self._tokens = token_provider
        self._credential_timeout = credential_timeout

    def profile(self, tenant_id, profile_id):
        profile = self._profiles.get((str(tenant_id), profile_id))
        if profile is None:
            raise HTTPException(404, 'Approved collection profile not found.')
        return profile

    def profiles(self, tenant_id):
        return [{'profile_id': p.profile_id, 'label': p.label,
                 'base_url': p.config.base_url.rstrip('/'), 'project_id': p.config.project_id}
                for (tenant, _), p in sorted(self._profiles.items()) if tenant == str(tenant_id)]

    async def _credential(self, profile):
        if self._tokens is None:
            return profile.config
        try:
            token = await asyncio.wait_for(self._tokens(profile), self._credential_timeout)
            if not isinstance(token, str) or not 1 <= len(token) <= 8192:
                raise ValueError
            return replace(profile.config, bearer_token=token)
        except Exception:
            raise CentralError('Approved collection credential is unavailable.') from None

    async def adapter(self, db, tenant_id, connection_id):
        async def current():
            return (await db.execute(text('''SELECT profile_id,base_url,project_id,active FROM fc_inbox.connections
                WHERE tenant_id=:t AND id=:c'''), {'t': tenant_id, 'c': connection_id})).mappings().first()
        row = await current()
        if row is None:
            raise HTTPException(404, 'Collection connection not found.')
        if not row['active']:
            raise HTTPException(409, 'Transfer through this connection is disabled.')
        profile = self.profile(tenant_id, row['profile_id'])
        if (profile.config.base_url.rstrip('/') != row['base_url']
                or profile.config.project_id != row['project_id']):
            raise HTTPException(409, 'Approved profile changed; reconcile the connection before transfer.')
        config = await self._credential(profile)
        if self._tokens is not None:
            # Resolution may await external secret storage; disable/mapping changes
            # must stop transfer before a source client is even constructed.
            latest = await current()
            if latest is None or not latest['active'] or dict(latest) != dict(row):
                raise HTTPException(409, 'Collection connection changed during credential resolution.')
        return self._factory(replace(config, connection_id=str(connection_id)))


async def require_active_connection(db, scope: InboxScope, origin: str):
    """Call after the design lock, before work-item/receipt locks; no network I/O.

    The share lock serializes connection deactivation with a forwarding commit.
    Existing review of retained evidence does not require an active transfer link.
    """
    row = (await db.execute(text('''SELECT active,base_url FROM fc_inbox.connections
        WHERE tenant_id=:t AND id=:c AND project_id=:p FOR SHARE'''),
        {'t': UUID(scope.tenant_id), 'c': UUID(scope.connection_id), 'p': scope.project_id})).mappings().first()
    if row is None or not row['active'] or row['base_url'] != origin:
        raise HTTPException(409, 'The registered collection connection is unavailable or changed.')


async def require_collection_schema(db):
    ready = await db.scalar(text('''SELECT to_regclass('fc_inbox.connections') IS NOT NULL
        AND EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid=to_regclass('public.field_submissions')
            AND tgname='if_receipt_review_guard' AND NOT tgisinternal AND tgenabled IN ('O','A')
            AND tgfoid=to_regprocedure('fc_inbox.guard_receipt_review()'))'''))
    if not ready:
        raise HTTPException(503, 'Collection integration schema and review guard must be installed first.')
