"""
Revision-bound BOQ baselines with feature lineage (decision DC-5).

Revision: 0115

Until now a submitted BOQ was opaque JSON in approval_requests.payload. Per
DC-5, the unused 0099 tables are reused and altered (no parallel tables):

project_boq: one baseline per BOQ approval request, bound to the exact design
  version it counts:
    design_version_id    -> design_versions (the frozen version; NO ACTION: a
                            design can't be hard-deleted from under a baseline,
                            tenant deletion still cascades through both)
    approval_request_id  -> approval_requests, UNIQUE (one baseline per request)
    revision, rule_version (the measurement rules that produced the lines),
    content_hash (sha256 of the canonical lines + sources: proves regeneration
    is idempotent), origin ('submitted' | 'backfill');
    boq_status also takes 'withdrawn' (the request can be withdrawn).

boq_items: one line per deterministic key within a baseline:
    line_key UNIQUE per baseline (regeneration upserts by it), group_name,
    origin ('derived' | 'allowance' | 'manual'; allowances 2.2, overrides 2.4),
    rule (how the quantity was measured), purchase (false: already standing or
    to be retired), pieces, fiber_count. quantity stays numeric(15,3) (Decimal).

boq_item_sources (new): the many-to-many lineage. Which design features (by row
  id AND lineage id, which survives promotion) or live assets a line counts, with
  each one's contribution. No FK to the features: a baseline is a record and
  must outlive later edits of the working set.

Backfill: every existing BOQ approval request gets a baseline and one line per
payload quantity (origin 'backfill', rule 'backfill:payload', no sources: the
payload never kept lineage). Verified in this migration: per request, line
count and quantity total must equal the payload's, or the upgrade fails.
"""

from __future__ import annotations

from alembic import op

revision = "0115"
down_revision = "0114"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── project_boq ──────────────────────────────────────────
    op.execute("""
        ALTER TABLE project_boq
            ADD COLUMN design_version_id   uuid,
            ADD COLUMN approval_request_id uuid,
            ADD COLUMN revision            integer,
            ADD COLUMN rule_version        varchar(40),
            ADD COLUMN content_hash        char(64),
            ADD COLUMN origin              varchar(20) NOT NULL DEFAULT 'submitted'
                CONSTRAINT ck_project_boq_origin CHECK (origin IN ('submitted', 'backfill')),
            ADD CONSTRAINT fk_project_boq_version FOREIGN KEY (tenant_id, design_version_id)
                REFERENCES design_versions (tenant_id, id),
            ADD CONSTRAINT fk_project_boq_request FOREIGN KEY (tenant_id, approval_request_id)
                REFERENCES approval_requests (tenant_id, id),
            ADD CONSTRAINT uq_project_boq_request UNIQUE (approval_request_id)
    """)
    op.execute("ALTER TABLE project_boq DROP CONSTRAINT project_boq_boq_status_check")
    op.execute("""
        ALTER TABLE project_boq ADD CONSTRAINT project_boq_boq_status_check
            CHECK (boq_status IN ('draft', 'submitted', 'approved', 'rejected', 'withdrawn'))
    """)
    op.execute("CREATE INDEX ix_project_boq_version ON project_boq (tenant_id, design_version_id)")

    # ── boq_items ────────────────────────────────────────────
    op.execute("""
        ALTER TABLE boq_items
            ADD COLUMN line_key    varchar(200),
            ADD COLUMN group_name  varchar(60),
            ADD COLUMN origin      varchar(20) NOT NULL DEFAULT 'derived'
                CONSTRAINT ck_boq_items_origin CHECK (origin IN ('derived', 'allowance', 'manual')),
            ADD COLUMN rule        varchar(60),
            ADD COLUMN purchase    boolean NOT NULL DEFAULT true,
            ADD COLUMN pieces      integer,
            ADD COLUMN fiber_count integer,
            ADD CONSTRAINT uq_boq_items_line UNIQUE (boq_id, line_key),
            ADD CONSTRAINT uq_boq_items_tenant_id UNIQUE (tenant_id, id)
    """)

    # ── boq_item_sources ─────────────────────────────────────
    op.execute("""
        CREATE TABLE boq_item_sources (
            tenant_id    uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
            boq_item_id  uuid NOT NULL,
            feature_kind varchar(12) NOT NULL CHECK (feature_kind IN ('asset', 'cable', 'live_asset')),
            feature_id   uuid NOT NULL,
            lineage_id   uuid,
            quantity     numeric(15, 3) NOT NULL CHECK (quantity >= 0),
            PRIMARY KEY (boq_item_id, feature_id),
            CONSTRAINT fk_boq_item_sources_item FOREIGN KEY (tenant_id, boq_item_id)
                REFERENCES boq_items (tenant_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_boq_item_sources_lineage ON boq_item_sources (tenant_id, lineage_id)")
    op.execute("CREATE INDEX ix_boq_item_sources_feature ON boq_item_sources (tenant_id, feature_id)")
    op.execute("ALTER TABLE boq_item_sources ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE boq_item_sources FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON boq_item_sources
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
    """)

    # ── Backfill from approval_requests.payload ──────────────
    op.execute("""
        INSERT INTO project_boq (tenant_id, project_id, design_id, design_version_id, approval_request_id, revision,
                                 boq_number, boq_status, submitted_by, submitted_at, approved_at, rule_version, origin, notes)
        SELECT r.tenant_id, d.project_id, r.design_id, r.subject_id, r.id, r.revision, 'BOQ-R' || r.revision,
               CASE r.status WHEN 'PENDING' THEN 'submitted' ELSE lower(r.status) END,
               r.submitted_by, r.submitted_at, CASE WHEN r.status = 'APPROVED' THEN r.decided_at END,
               'payload/backfill', 'backfill',
               'Backfilled from the approval request payload (migration 0115); the payload kept no feature lineage'
        FROM approval_requests r JOIN designs d ON d.id = r.design_id
        WHERE r.subject_type = 'BOQ'
          AND NOT EXISTS (SELECT 1 FROM project_boq b WHERE b.approval_request_id = r.id)
    """)
    op.execute("""
        INSERT INTO boq_items (tenant_id, boq_id, item_source, item_code, item_name, quantity, unit, line_key, group_name,
                               origin, rule, purchase, pieces, fiber_count)
        SELECT b.tenant_id, b.id, 'design', q->>'code', coalesce(q->>'item', q->>'code', '?'),
               coalesce((q->>'quantity')::numeric, 0), coalesce(q->>'unit', 'each'),
               left('backfill|' || coalesce(q->>'group', '') || '|' || coalesce(q->>'code', '') || '|' || coalesce(q->>'item', '')
                    || '|' || ordinality, 200),
               q->>'group', 'derived', 'backfill:payload', coalesce((q->>'purchase')::boolean, true),
               (q->>'pieces')::integer, (q->>'fiber_count')::integer
        FROM project_boq b
        JOIN approval_requests r ON r.id = b.approval_request_id
        CROSS JOIN LATERAL jsonb_array_elements(coalesce(r.payload->'quantities', '[]'::jsonb)) WITH ORDINALITY AS t(q, ordinality)
        WHERE b.origin = 'backfill'
    """)
    # Verify: every BOQ request has a baseline whose lines match its payload in number and total quantity
    op.execute("""
        DO $$
        DECLARE bad integer;
        BEGIN
            SELECT count(*) INTO bad FROM approval_requests r
            LEFT JOIN project_boq b ON b.approval_request_id = r.id
            WHERE r.subject_type = 'BOQ' AND (
                b.id IS NULL
                OR (SELECT count(*) FROM boq_items i WHERE i.boq_id = b.id)
                   <> jsonb_array_length(coalesce(r.payload->'quantities', '[]'::jsonb))
                OR (SELECT coalesce(sum(i.quantity), 0) FROM boq_items i WHERE i.boq_id = b.id)
                   <> (SELECT coalesce(sum(round((q->>'quantity')::numeric, 3)), 0)
                       FROM jsonb_array_elements(coalesce(r.payload->'quantities', '[]'::jsonb)) q));
            IF bad > 0 THEN
                RAISE EXCEPTION 'BOQ backfill verification failed for % approval request(s)', bad;
            END IF;
        END
        $$
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS boq_item_sources")
    op.execute("DELETE FROM boq_items WHERE boq_id IN (SELECT id FROM project_boq WHERE approval_request_id IS NOT NULL)")
    op.execute("DELETE FROM project_boq WHERE approval_request_id IS NOT NULL")
    op.execute("""
        ALTER TABLE boq_items
            DROP CONSTRAINT uq_boq_items_tenant_id, DROP CONSTRAINT uq_boq_items_line,
            DROP COLUMN fiber_count, DROP COLUMN pieces, DROP COLUMN purchase, DROP COLUMN rule,
            DROP COLUMN origin, DROP COLUMN group_name, DROP COLUMN line_key
    """)
    op.execute("DROP INDEX IF EXISTS ix_project_boq_version")
    op.execute("ALTER TABLE project_boq DROP CONSTRAINT project_boq_boq_status_check")
    op.execute("""
        ALTER TABLE project_boq ADD CONSTRAINT project_boq_boq_status_check
            CHECK (boq_status IN ('draft', 'submitted', 'approved', 'rejected'))
    """)
    op.execute("""
        ALTER TABLE project_boq
            DROP CONSTRAINT uq_project_boq_request, DROP CONSTRAINT fk_project_boq_request,
            DROP CONSTRAINT fk_project_boq_version,
            DROP COLUMN origin, DROP COLUMN content_hash, DROP COLUMN rule_version, DROP COLUMN revision,
            DROP COLUMN approval_request_id, DROP COLUMN design_version_id
    """)
