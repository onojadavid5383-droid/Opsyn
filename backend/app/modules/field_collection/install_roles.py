"""Explicit owner CLI for binding existing restricted roles after schema-only upgrade."""
import argparse
import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from .migration_support import _grant_roles, load_bundle
from .installation_v0002 import grant_review_access, validate_role
from .readiness import SUPPORTED_REVISIONS


def bind_roles(connection, application, inbox):
    if application == inbox:
        raise ValueError('Application and raw inbox roles must be distinct.')
    versions = connection.execute(text('SELECT version_num FROM public.alembic_version')).scalars().all()
    if len(versions) != 1 or versions[0] not in SUPPORTED_REVISIONS:
        raise ValueError('Upgrade the approved collection schema before role binding.')
    _, tables = load_bundle()
    # Validate both identities before the first grant; raw must remain a
    # non-owner role without memberships or administrative capabilities.
    quoted_application = validate_role(connection, application, require_login=True)
    validate_role(connection, inbox, require_login=True)
    # Existing raw grants are never silently revoked. Managed readiness must
    # reject extra effective rights before admitting collection traffic.
    grant_review_access(connection, application)
    _grant_roles(connection, {'application': application, 'inbox': inbox}, tables)
    # Core 0108 deliberately revokes all migration-table rights. The selected
    # collection application needs only this stamp for its fail-closed startup
    # preflight; never grant mutation rights or any access to the raw identity.
    connection.exec_driver_sql(f'GRANT SELECT (version_num) ON public.alembic_version TO {quoted_application}')
    return versions[0]


async def run(application, inbox):
    from app.core.config import settings
    engine = create_async_engine(settings.SYSTEM_DB_URL)
    try:
        async with engine.begin() as connection:
            revision = await connection.run_sync(lambda sync: bind_roles(sync, application, inbox))
    finally:
        await engine.dispose()
    print(json.dumps({'collection_roles_bound': True, 'application_role': application,
                      'inbox_role': inbox, 'revision': revision, 'startup_readiness_still_required': True}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--application-role', required=True)
    parser.add_argument('--inbox-role', required=True)
    args = parser.parse_args()
    asyncio.run(run(args.application_role, args.inbox_role))
