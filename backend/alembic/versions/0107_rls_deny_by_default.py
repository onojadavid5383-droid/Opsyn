"""
RLS deny-by-default -- one strict policy per tenant-scoped table.

Revision: 0107

Until now every tenant policy failed open: with app.tenant_id unset (or '')
the USING clause admitted every row, and ~90 of the policies had no WITH CHECK,
so a write for another tenant was accepted too. Three different policy shapes
had accumulated across migrations, three tables from 0099 still used the bare
`::uuid` cast that raises on '', staff_onboarding_requests had a tenant_id but
no RLS at all, and 15 tables had RLS enabled without FORCE.

After this migration, every public table with a tenant_id column (static and
dynamic form-builder tables alike), plus `tenants` keyed on its own id, has:

  * ROW LEVEL SECURITY enabled and FORCEd,
  * exactly one policy:  col = NULLIF(current_setting('app.tenant_id', true), '')::uuid
    for both USING and WITH CHECK.

An unset or empty GUC compares against NULL, so it matches nothing: no rows
are visible and no rows can be written. Code that legitimately works across
tenants (login lookup, Celery sweeps, seeding) must use a role with BYPASSRLS
instead of relying on an unset GUC -- see SYSTEM_DATABASE_URL.

Note that superusers and BYPASSRLS roles skip RLS entirely, so this migration
changes nothing for a connection made as either. It takes effect for the
restricted application role.

Tables are discovered from the catalog, never hardcoded, so nothing added
since 0029 is missed. The policies being replaced are copied into
_rls_policy_backup_0107 first, and downgrade() restores them exactly,
including each table's previous ENABLE/FORCE state.
"""

from __future__ import annotations

from alembic import op

revision      = '0107'
down_revision = '0106'

BACKUP = '_rls_policy_backup_0107'
TENANT_GUC = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE {BACKUP} (
            table_name   text    NOT NULL,
            policy_name  text,
            permissive   boolean,
            cmd          text,
            roles        text,
            qual         text,
            with_check   text,
            rls_enabled  boolean NOT NULL,
            rls_forced   boolean NOT NULL
        )
    """)
    op.execute(f"REVOKE ALL ON {BACKUP} FROM PUBLIC")

    op.execute(f"""
        DO $$
        DECLARE
            t     record;
            p     record;
            col   text;
            pname text;
            n     integer := 0;
        BEGIN
            FOR t IN
                SELECT c.oid, c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c
                JOIN pg_namespace ns ON ns.oid = c.relnamespace
                WHERE ns.nspname = 'public'
                  AND c.relkind IN ('r', 'p')
                  AND (
                        c.relname = 'tenants'
                     OR EXISTS (SELECT 1 FROM pg_attribute a
                                WHERE a.attrelid = c.oid AND a.attname = 'tenant_id'
                                  AND NOT a.attisdropped)
                  )
            LOOP
                IF t.relname = 'tenants' THEN
                    col := 'id';  pname := 'tenant_self';
                ELSE
                    col := 'tenant_id';  pname := 'tenant_isolation';
                END IF;

                -- Back up the existing policies (or the bare table state if it
                -- had none), then drop them.
                IF NOT EXISTS (SELECT 1 FROM pg_policy WHERE polrelid = t.oid) THEN
                    INSERT INTO {BACKUP} (table_name, rls_enabled, rls_forced)
                    VALUES (t.relname, t.relrowsecurity, t.relforcerowsecurity);
                END IF;
                FOR p IN
                    SELECT pol.polname, pol.polpermissive,
                           CASE pol.polcmd WHEN 'r' THEN 'SELECT' WHEN 'a' THEN 'INSERT'
                                           WHEN 'w' THEN 'UPDATE' WHEN 'd' THEN 'DELETE'
                                           ELSE 'ALL' END AS cmd,
                           CASE WHEN pol.polroles = '{{0}}' THEN 'PUBLIC'
                                ELSE (SELECT string_agg(quote_ident(r.rolname), ', ')
                                      FROM pg_roles r WHERE r.oid = ANY (pol.polroles))
                           END AS roles,
                           pg_get_expr(pol.polqual, pol.polrelid)      AS qual,
                           pg_get_expr(pol.polwithcheck, pol.polrelid) AS with_check
                    FROM pg_policy pol WHERE pol.polrelid = t.oid
                LOOP
                    INSERT INTO {BACKUP} VALUES (t.relname, p.polname, p.polpermissive, p.cmd,
                                                 p.roles, p.qual, p.with_check,
                                                 t.relrowsecurity, t.relforcerowsecurity);
                    EXECUTE format('DROP POLICY %I ON %I', p.polname, t.relname);
                END LOOP;

                EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t.relname);
                EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t.relname);
                -- Dollar-quoted: TENANT_GUC carries its own single quotes.
                EXECUTE format(
                    $fmt$CREATE POLICY %I ON %I USING (%I = {TENANT_GUC}) WITH CHECK (%I = {TENANT_GUC})$fmt$,
                    pname, t.relname, col, col
                );
                n := n + 1;
            END LOOP;

            RAISE NOTICE 'rls deny-by-default: % tables now carry one strict policy', n;
        END $$;
    """)


def downgrade() -> None:
    op.execute(f"""
        DO $$
        DECLARE
            t record;
            p record;
            d record;
        BEGIN
            FOR t IN
                SELECT DISTINCT table_name, rls_enabled, rls_forced FROM {BACKUP}
            LOOP
                -- A dynamic table dropped since the upgrade has nothing to restore.
                IF to_regclass(format('public.%I', t.table_name)) IS NULL THEN
                    CONTINUE;
                END IF;

                FOR d IN SELECT polname FROM pg_policy
                         WHERE polrelid = format('public.%I', t.table_name)::regclass
                LOOP
                    EXECUTE format('DROP POLICY %I ON %I', d.polname, t.table_name);
                END LOOP;

                FOR p IN
                    SELECT * FROM {BACKUP}
                    WHERE table_name = t.table_name AND policy_name IS NOT NULL
                LOOP
                    EXECUTE format(
                        'CREATE POLICY %I ON %I AS %s FOR %s TO %s USING (%s)%s',
                        p.policy_name, p.table_name,
                        CASE WHEN p.permissive THEN 'PERMISSIVE' ELSE 'RESTRICTIVE' END,
                        p.cmd, p.roles, p.qual,
                        CASE WHEN p.with_check IS NULL THEN ''
                             ELSE format(' WITH CHECK (%s)', p.with_check) END
                    );
                END LOOP;

                EXECUTE format('ALTER TABLE %I %s ROW LEVEL SECURITY', t.table_name,
                               CASE WHEN t.rls_enabled THEN 'ENABLE' ELSE 'DISABLE' END);
                EXECUTE format('ALTER TABLE %I %s ROW LEVEL SECURITY', t.table_name,
                               CASE WHEN t.rls_forced THEN 'FORCE' ELSE 'NO FORCE' END);
            END LOOP;
        END $$;
    """)
    op.execute(f"DROP TABLE {BACKUP}")
