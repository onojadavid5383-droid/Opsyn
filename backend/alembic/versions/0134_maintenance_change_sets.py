"""Maintenance change sets: controlled changes to live plant, from a ticket, with provenance (chunk 5.5, DC-44..46).

- `net_change_sets`: opened from a ticket in Tasks (DC-44: `task_id`, required), with a title; DRAFT → SUBMITTED →
  APPROVED → PUBLISHED, or REJECTED / WITHDRAWN. Who did each step and when; the approver must not be the author
  (DC-46, CHECK). Published sets keep what was applied (`result`: per item, before and after).
- `net_change_items`: one proposed change to one live device or cable: MOVE, STATUS (faulty / repaired / ...),
  CAPACITY, TYPE (replacing equipment with another type), RETIRE; the proposed values, the reason, and the record's
  `updated_at` when proposed (`base_updated_at`): a change to the record since then makes publishing refuse.
  One item per (set, record, kind).
- `tasks` gains UNIQUE (tenant_id, id) so the ticket reference is tenant-safe (composite FK).
Forced RLS and composite tenant FKs. Follows 0133. Downgrade refuses while any change set exists.
"""
from alembic import op

revision = "0134"
down_revision = "0133"
branch_labels = None
depends_on = None

RLS = (
    "ALTER TABLE {t} ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE {t} FORCE ROW LEVEL SECURITY",
    """CREATE POLICY tenant_isolation ON {t}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""",
)
STATES = ("DRAFT", "SUBMITTED", "APPROVED", "PUBLISHED", "REJECTED", "WITHDRAWN")
KINDS = ("MOVE", "STATUS", "CAPACITY", "TYPE", "RETIRE")


def upgrade() -> None:
    op.execute("ALTER TABLE tasks ADD CONSTRAINT uq_tasks_tenant_id UNIQUE (tenant_id, id)")
    states = ", ".join(f"'{s}'" for s in STATES)
    kinds = ", ".join(f"'{k}'" for k in KINDS)
    op.execute(f"""
        CREATE TABLE net_change_sets (
            id            uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id     uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id       uuid          NOT NULL,
            title         varchar(200)  NOT NULL CHECK (length(btrim(title)) > 0),
            status        varchar(12)   NOT NULL DEFAULT 'DRAFT' CHECK (status IN ({states})),
            created_by    uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at    timestamptz   NOT NULL DEFAULT clock_timestamp(),
            submitted_by  uuid          REFERENCES users(id) ON DELETE SET NULL,
            submitted_at  timestamptz,
            decided_by    uuid          REFERENCES users(id) ON DELETE SET NULL,
            decided_at    timestamptz,
            decision_note text,
            published_by  uuid          REFERENCES users(id) ON DELETE SET NULL,
            published_at  timestamptz,
            result        jsonb,
            CONSTRAINT uq_net_change_sets_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT net_change_sets_other_approver CHECK (decided_by IS NULL OR decided_by IS DISTINCT FROM created_by),
            CONSTRAINT net_change_sets_task_fkey FOREIGN KEY (tenant_id, task_id)
                REFERENCES tasks (tenant_id, id) ON DELETE RESTRICT
        )
    """)
    op.execute("CREATE INDEX ix_net_change_sets_task ON net_change_sets (task_id)")
    op.execute("CREATE INDEX ix_net_change_sets_status ON net_change_sets (tenant_id, status)")
    op.execute(f"""
        CREATE TABLE net_change_items (
            id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id        uuid          NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            change_set_id    uuid          NOT NULL,
            asset_id         uuid,
            cable_id         uuid,
            kind             varchar(10)   NOT NULL CHECK (kind IN ({kinds})),
            proposed         jsonb         NOT NULL DEFAULT '{{}}'::jsonb,
            reason           text          NOT NULL CHECK (length(btrim(reason)) > 0),
            base_updated_at  timestamptz   NOT NULL,
            created_by       uuid          REFERENCES users(id) ON DELETE SET NULL,
            created_at       timestamptz   NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT net_change_items_one_target CHECK (num_nonnulls(asset_id, cable_id) = 1),
            CONSTRAINT uq_net_change_items UNIQUE NULLS NOT DISTINCT (change_set_id, asset_id, cable_id, kind),
            CONSTRAINT net_change_items_set_fkey FOREIGN KEY (tenant_id, change_set_id)
                REFERENCES net_change_sets (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_change_items_asset_fkey FOREIGN KEY (tenant_id, asset_id)
                REFERENCES net_assets (tenant_id, id) ON DELETE CASCADE,
            CONSTRAINT net_change_items_cable_fkey FOREIGN KEY (tenant_id, cable_id)
                REFERENCES net_cables (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_net_change_items_set ON net_change_items (change_set_id)")
    op.execute("CREATE INDEX ix_net_change_items_asset ON net_change_items (asset_id) WHERE asset_id IS NOT NULL")
    op.execute("CREATE INDEX ix_net_change_items_cable ON net_change_items (cable_id) WHERE cable_id IS NOT NULL")
    for t in ("net_change_sets", "net_change_items"):
        for stmt in RLS:
            op.execute(stmt.format(t=t))


def downgrade() -> None:
    used = op.get_bind().exec_driver_sql("SELECT count(*) FROM net_change_sets").scalar()
    if used:
        raise RuntimeError(f"{used} maintenance change sets exist; below 0134 they can't be kept. "
                           "Nothing is deleted to make that fit")
    op.execute("DROP TABLE net_change_items")
    op.execute("DROP TABLE net_change_sets")
    op.execute("ALTER TABLE tasks DROP CONSTRAINT uq_tasks_tenant_id")
