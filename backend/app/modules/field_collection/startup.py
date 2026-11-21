"""Explicit managed startup boundary; no shared app or migration side effects."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import os
import ssl
from urllib.parse import urlsplit

import asyncpg
from fastapi import HTTPException

from .central import CentralAdapter
from .connections import CollectionRuntime
from .inbox import ReceiptInbox
from .publication_runtime import PublicationRuntime
from .readiness import ReadinessError, verify_installation
from .startup_config import StartupConfig


class InstallationError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__('Collection startup refused (' + code + ').')


class _Runtime:
    def __init__(self, owner):
        self.owner = owner

    def profile(self, *args):
        return self.owner._get()[0].profile(*args)

    def profiles(self, *args):
        return self.owner._get()[0].profiles(*args)

    async def adapter(self, *args):
        return await self.owner._get()[0].adapter(*args)


class _Inbox:
    def __init__(self, owner):
        self.owner = owner

    async def capture(self, *args, **kwargs):
        return await self.owner._get()[1].capture(*args, **kwargs)

    async def register_publication(self, *args, **kwargs):
        return await self.owner._get()[1].register_publication(*args, **kwargs)

    async def require_restricted_pool(self):
        return await self.owner._get()[1].require_restricted_pool()


class _Publication:
    def __init__(self, owner):
        self.owner = owner

    def policy(self, *args):
        return self.owner._get()[2].policy(*args)

    def policies(self, *args):
        return self.owner._get()[2].policies(*args)

    @property
    def validator(self):
        return self.owner._get()[2].validator

    async def validate(self, *args):
        return await self.owner._get()[2].validate(*args)


def _local_files(config):
    for profile in config.profiles:
        if profile.tls_ca_file is not None:
            ssl.create_default_context(cafile=str(profile.tls_ca_file))
    if config.validator is not None:
        validator = config.validator
        if (not validator.java_path.is_file() or not os.access(validator.java_path, os.X_OK)
                or not validator.jar_path.is_file()
                or hashlib.sha256(validator.jar_path.read_bytes()).hexdigest() != validator.jar_sha256):
            raise InstallationError('validator_unavailable')


def _dsn(value):
    if not isinstance(value, str) or not value or len(value) > 16384 or any(c.isspace() for c in value):
        raise InstallationError('secret_unavailable')
    try:
        url = urlsplit(value)
        if (url.scheme not in ('postgresql', 'postgres') or not url.hostname or not url.username
                or not url.path.strip('/') or url.fragment):
            raise ValueError
    except (ValueError, TypeError):
        raise InstallationError('secret_unavailable') from None
    return value


async def _close_pool(pool, timeout):
    try:
        await asyncio.wait_for(pool.close(), timeout)
    except Exception:
        pool.terminate()


class ManagedCollection:
    """Register once before serving; compose lifespan with the host's lifespan.

    The host owns application_sessions and must close its own engine. This
    controller owns its inbox pool and optional publication validator runner.
    Pool min_size=0 initializes it before the first connection attempt.
    """
    def __init__(self, config: StartupConfig, application_sessions, secret_provider, *,
                 pool_factory=asyncpg.create_pool, adapter_factory=CentralAdapter):
        if not isinstance(config, StartupConfig) or not callable(application_sessions) or not callable(secret_provider):
            raise ValueError('Explicit trusted startup configuration and resource providers are required.')
        self._config = config
        self._sessions = application_sessions
        self._secrets = secret_provider
        self._pool_factory = pool_factory
        self._adapter_factory = adapter_factory
        self._resources = None
        self._starting = False
        self._registered_app = None
        self.runtime = _Runtime(self)
        self.inbox = _Inbox(self)
        self.publication = _Publication(self) if config.validator is not None else None

    @property
    def ready(self):
        return self._resources is not None

    def require_ready(self):
        if not self.ready:
            raise HTTPException(503, 'Collection integration is not ready.')

    def _get(self):
        self.require_ready()
        return self._resources

    def register(self, app):
        from .router import register_collection_api
        if self._registered_app is not None:
            raise ValueError('Managed collection is already registered.')
        register_collection_api(app, self.runtime, inbox=self.inbox,
                                publication_runtime=self.publication, availability=self)
        self._registered_app = app

    @asynccontextmanager
    async def lifespan(self, app):
        if self._registered_app is not app or self._starting or self.ready:
            raise InstallationError('lifecycle_state')
        self._starting = True
        pool = None
        publication = None
        try:
            try:
                async with asyncio.timeout(self._config.startup_timeout):
                    # References are trusted server inputs, never requests.
                    dsn = _dsn(await self._secrets(self._config.inbox_dsn_ref))
                    profiles = []
                    for spec in self._config.profiles:
                        token = await self._secrets(spec.token_ref)
                        if not isinstance(token, str) or not 1 <= len(token) <= 8192:
                            raise InstallationError('secret_unavailable')
                        spec.build(token)  # Probe validity without caching startup tokens.
                        profiles.append(spec.build('approved-reference-resolved-per-operation'))
                        del token
                    references = {(str(spec.tenant_id), spec.profile_id): spec.token_ref for spec in self._config.profiles}
                    async def current_token(profile):
                        return await self._secrets(references[(profile.config.tenant_id, profile.profile_id)])
                    await asyncio.to_thread(_local_files, self._config)
                    runtime = CollectionRuntime(tuple(profiles), adapter_factory=self._adapter_factory,
                        token_provider=current_token, credential_timeout=self._config.credential_timeout)
                    publication = (PublicationRuntime(self._config.policies, self._config.validator)
                                   if self.publication is not None else None)
                    pool = self._pool_factory(dsn=dsn, min_size=0, max_size=self._config.pool_size,
                        timeout=self._config.connect_timeout, command_timeout=self._config.query_timeout,
                        server_settings={'application_name': 'opsyn-field-collection-inbox'})
                    await pool
                    async with self._sessions() as db, db.begin(), pool.acquire() as raw, raw.transaction():
                        await verify_installation(db, raw)
                    self._resources = (runtime, ReceiptInbox(pool), publication)
            except ReadinessError as error:
                raise InstallationError(error.code) from None
            except InstallationError:
                raise
            except Exception:
                raise InstallationError('startup_unavailable') from None
            yield  # Host lifespan failures retain their own exception identity.
        finally:
            self._resources = None
            try:
                if publication is not None or pool is not None:
                    async def close_resources():
                        try:
                            if publication is not None:
                                await publication.close()
                        finally:
                            if pool is not None:
                                await _close_pool(pool, self._config.close_timeout)
                    closing = asyncio.create_task(close_resources())
                    try:
                        await asyncio.shield(closing)
                    except asyncio.CancelledError:
                        await closing
                        raise
            finally:
                self._starting = False
