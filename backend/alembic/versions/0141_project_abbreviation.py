"""Project abbreviation and device identity (chunk C.9, user 2026-11-21).

- `projects.abbreviation`: optional, 2-10 capital letters or digits. It identifies the project's devices (`FAT-KKO-0001`),
  like the auto run's project tag. It is unique within the organisation while the project holds it: the partial unique
  index refuses a second holder, even under concurrent creates.
- `projects.abbreviation_released_at`: set once all of the project's designs are handed over. The value stays on the
  project as history and is free for another project.
- `net_assets.proposed_code`: the code a device had in the design, kept when the field engineer's on-site id replaces it
  (a DEVICE_ID field submission), so the device can still be traced to its project.
- `field_submissions.kind` gains DEVICE_ID.

Follows 0140 (another session's design method). Downgrade refuses while any abbreviation, replaced code or DEVICE_ID
submission exists.
"""
from alembic import op

revision = "0141"
down_revision = "0140"
branch_labels = None
depends_on = None

OLD_KINDS = ("ASSET_POSITION", "CABLE_ROUTE", "SUBSTITUTION", "CONNECTION")
NEW_KINDS = OLD_KINDS + ("DEVICE_ID",)


def _kinds(kinds) -> str:
    return ", ".join(f"'{k}'" for k in kinds)


def upgrade():
    op.execute("""
        ALTER TABLE projects
            ADD COLUMN abbreviation varchar(10),
            ADD COLUMN abbreviation_released_at timestamptz,
            ADD CONSTRAINT ck_projects_abbreviation CHECK (abbreviation ~ '^[A-Z0-9]{2,10}$'),
            ADD CONSTRAINT ck_projects_abbreviation_released CHECK (abbreviation_released_at IS NULL OR abbreviation IS NOT NULL)
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_projects_abbreviation_held ON projects (tenant_id, abbreviation)
        WHERE abbreviation IS NOT NULL AND abbreviation_released_at IS NULL
    """)
    op.execute("ALTER TABLE net_assets ADD COLUMN proposed_code varchar(100)")
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_kind_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_kind_check CHECK (kind IN ({_kinds(NEW_KINDS)}))")


def downgrade():
    bind = op.get_bind()
    used = bind.exec_driver_sql("""
        SELECT (SELECT count(*) FROM projects WHERE abbreviation IS NOT NULL)
             + (SELECT count(*) FROM net_assets WHERE proposed_code IS NOT NULL)
             + (SELECT count(*) FROM field_submissions WHERE kind = 'DEVICE_ID')
    """).scalar()
    if used:
        raise RuntimeError(f"{used} project abbreviations, replaced device codes or device-id submissions exist; "
                           "below 0141 they can't be kept. Remove them first.")
    op.execute("ALTER TABLE field_submissions DROP CONSTRAINT field_submissions_kind_check")
    op.execute(f"ALTER TABLE field_submissions ADD CONSTRAINT field_submissions_kind_check CHECK (kind IN ({_kinds(OLD_KINDS)}))")
    op.execute("ALTER TABLE net_assets DROP COLUMN proposed_code")
    op.execute("DROP INDEX uq_projects_abbreviation_held")
    op.execute("""
        ALTER TABLE projects DROP CONSTRAINT ck_projects_abbreviation_released,
            DROP CONSTRAINT ck_projects_abbreviation, DROP COLUMN abbreviation_released_at, DROP COLUMN abbreviation
    """)
