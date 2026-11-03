"""
Restricted application role: opsyn_app.

Revision: 0108

Row-level security only binds roles that are neither superuser nor BYPASSRLS.
Every deployment so far connected the API as the database owner -- a superuser
in the Docker image -- so the tenant policies never applied to a single API
query. This migration creates the role the API is meant to use:

  * opsyn_app: LOGIN, NOSUPERUSER, NOBYPASSRLS, NOCREATEDB, NOCREATEROLE.
  * DML (SELECT/INSERT/UPDATE/DELETE) on every table and view in public, and
    sequence usage -- including, via default privileges, tables that later
    migrations create.
  * CREATE on schema public, because the form builder creates dynamic entity
    tables at request time. opsyn_app therefore owns those tables; FORCE ROW
    LEVEL SECURITY (build_rls) still binds it as owner. Existing dynamic tables
    are handed over so later ALTERs keep working.
  * Nothing on alembic_version or _rls_policy_backup_0107.

The password comes from OPSYN_APP_DB_PASSWORD. It is sent as a SCRAM-SHA-256
verifier computed here, so the plaintext never reaches the server or its
statement log. Without the variable the role is created NOLOGIN (or left with
its current password); the API's startup check then refuses to run until it can
connect as a non-bypassing role.

The migration role itself keeps doing migrations and becomes the
SYSTEM_DATABASE_URL role, which needs BYPASSRLS (or superuser).

Downgrade revokes every grant, returns dynamic tables to the migration role and
removes the default privileges. The role is left in place: roles are
cluster-wide and other databases on the cluster may use it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from alembic import op

revision      = '0108'
down_revision = '0107'

ROLE = 'opsyn_app'
DYNAMIC_TABLE_RE = r'^tenant_[0-9a-f]{32}_.+_data$'
NO_ACCESS = ('alembic_version', '_rls_policy_backup_0107')


def _scram_verifier(password: str, iterations: int = 4096) -> str:
    """SCRAM-SHA-256 verifier in Postgres' stored format (RFC 5802/7677)."""
    salt = secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
    client_key = hmac.new(salted, b'Client Key', hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b'Server Key', hashlib.sha256).digest()
    b64 = lambda raw: base64.b64encode(raw).decode('ascii')  # noqa: E731
    return f'SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}'


def upgrade() -> None:
    op.execute(f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} NOLOGIN;
            END IF;
        END $$;
    """)
    op.execute(f"ALTER ROLE {ROLE} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION")

    password = os.environ.get('OPSYN_APP_DB_PASSWORD', '')
    if password:
        # The verifier is base64 plus '$' and ':' -- no quote can occur in it.
        # exec_driver_sql, not op.execute: text() would read ':<base64>' as a
        # bind parameter.
        op.get_bind().exec_driver_sql(
            f"ALTER ROLE {ROLE} LOGIN PASSWORD '{_scram_verifier(password)}'"
        )

    op.execute(f"""
        DO $$
        BEGIN
            EXECUTE format('GRANT CONNECT ON DATABASE %I TO {ROLE}', current_database());
        END $$;
    """)
    op.execute(f"GRANT USAGE, CREATE ON SCHEMA public TO {ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE}")
    op.execute(f"GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {ROLE}")
    for table in NO_ACCESS:
        op.execute(f"REVOKE ALL ON {table} FROM {ROLE}")

    # Tables created by later migrations (run as this same role) are granted
    # automatically.
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
               f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
               f"GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {ROLE}")

    op.execute(f"""
        DO $$
        DECLARE t record;
        BEGIN
            FOR t IN SELECT tablename FROM pg_tables
                     WHERE schemaname = 'public' AND tablename ~ '{DYNAMIC_TABLE_RE}'
            LOOP
                EXECUTE format('ALTER TABLE %I OWNER TO {ROLE}', t.tablename);
            END LOOP;
        END $$;
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$
        DECLARE t record;
        BEGIN
            FOR t IN SELECT tablename FROM pg_tables
                     WHERE schemaname = 'public' AND tableowner = '{ROLE}'
            LOOP
                EXECUTE format('ALTER TABLE %I OWNER TO %I', t.tablename, current_user);
            END LOOP;
        END $$;
    """)
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
               f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
               f"REVOKE USAGE, SELECT, UPDATE ON SEQUENCES FROM {ROLE}")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {ROLE}")
    op.execute(f"REVOKE ALL ON SCHEMA public FROM {ROLE}")
    op.execute(f"""
        DO $$
        BEGIN
            EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM {ROLE}', current_database());
        END $$;
    """)
