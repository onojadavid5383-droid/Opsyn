"""Versioned narrow review grants for shared deployment submissions, including disabled collection."""
import re

from sqlalchemy import text


def validate_role(bind, application_role, *, require_login=False):
    if not isinstance(application_role, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,62}', application_role):
        raise ValueError('An explicit restricted application role is required.')
    role = bind.execute(text('''SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb,rolreplication,rolcanlogin,
        oid IN (SELECT member FROM pg_auth_members) AS memberships FROM pg_roles WHERE rolname=:name'''),
        {'name': application_role}).mappings().first()
    if role is None or (require_login and not role['rolcanlogin']) or any(role[key] for key in
            ('rolsuper', 'rolbypassrls', 'rolcreaterole', 'rolcreatedb', 'rolreplication', 'memberships')):
        raise ValueError('Shared review requires an existing restricted role without memberships.')
    owned = bind.execute(text('''SELECT EXISTS(SELECT 1 FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
        WHERE n.nspname='fc_inbox' AND r.rolname=:name) OR EXISTS(SELECT 1 FROM pg_class c
        JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_roles r ON r.oid=c.relowner
        WHERE n.nspname='fc_inbox' AND r.rolname=:name)'''), {'name': application_role}).scalar()
    if owned:
        raise ValueError('The application role must not own collection objects.')
    return bind.dialect.identifier_preparer.quote(application_role)


def grant_review_access(bind, application_role):
    quoted = validate_role(bind, application_role)
    for sql in (
        f'GRANT USAGE ON SCHEMA fc_inbox TO {quoted}',
        f'GRANT SELECT ON fc_inbox.dispatches,fc_inbox.work_items,fc_inbox.receipts TO {quoted}',
        f'GRANT UPDATE (status) ON fc_inbox.receipts TO {quoted}',
        f'GRANT EXECUTE ON FUNCTION fc_inbox.guard_receipt_review() TO {quoted}',
    ):
        bind.exec_driver_sql(sql)


def application_role(config):
    """Explicit operator override, owned installer roles, then the existing 0108 role."""
    value = config.attributes.get('field_collection_application_role')
    if value:
        return value
    roles = config.attributes.get('field_collection_roles')
    return roles['application'] if roles is not None else 'opsyn_app'
