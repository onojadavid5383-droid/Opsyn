"""
Frozen design versions are immutable in the database.

Revision: 0114

A design version is frozen when its snapshot is stored (versions.freeze: the
working set is compressed into design_versions.snapshot and frozen_at is set).
Approval, BOQ baselines, release and handover all point at a frozen version, so
it must never change afterwards. Until now only the service code kept it so;
any UPDATE could rewrite it. Chunk 1.7 of docs/reports/module-restructuring.

A BEFORE UPDATE trigger refuses, on a frozen row (OLD.snapshot or
OLD.frozen_at set), any change to:
  - the frozen content: snapshot, snapshot_counts, frozen_at, boq_snapshot,
    optical_summary
  - its identity and lineage: id, tenant_id, design_id, version_no,
    parent_version_id, creation_method, created_by, created_at
  - its label once it has one (a label may still be given once, if empty:
    checkpoint and submit name the version right after freezing it)
validation_summary stays writable: it records validation runs ABOUT the
version (a frozen version under review is still validated), not its content.

Restore never edits a version; it starts a new one (versions.restore), so it
is unaffected. Unfreezing (snapshot back to NULL) is a change to the snapshot,
so it is refused too. The guard applies to every role, the restricted app role
and owners alike. SQLSTATE 55000 (object_not_in_prerequisite_state).

DELETE is out of scope: versions go only with their design or tenant (ON DELETE
CASCADE), which must keep working.
"""

from __future__ import annotations

from alembic import op

revision = "0114"
down_revision = "0113"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION design_versions_frozen_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.snapshot IS NULL AND OLD.frozen_at IS NULL THEN
                RETURN NEW;                                    -- not frozen yet: freezing it is this update
            END IF;
            IF NEW.snapshot IS DISTINCT FROM OLD.snapshot
               OR NEW.snapshot_counts IS DISTINCT FROM OLD.snapshot_counts
               OR NEW.frozen_at IS DISTINCT FROM OLD.frozen_at
               OR NEW.boq_snapshot IS DISTINCT FROM OLD.boq_snapshot
               OR NEW.optical_summary IS DISTINCT FROM OLD.optical_summary
               OR NEW.id IS DISTINCT FROM OLD.id
               OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
               OR NEW.design_id IS DISTINCT FROM OLD.design_id
               OR NEW.version_no IS DISTINCT FROM OLD.version_no
               OR NEW.parent_version_id IS DISTINCT FROM OLD.parent_version_id
               OR NEW.creation_method IS DISTINCT FROM OLD.creation_method
               OR NEW.created_by IS DISTINCT FROM OLD.created_by
               OR NEW.created_at IS DISTINCT FROM OLD.created_at
               OR (OLD.label IS NOT NULL AND NEW.label IS DISTINCT FROM OLD.label) THEN
                RAISE EXCEPTION 'design version % is frozen and cannot be changed', OLD.version_no
                    USING ERRCODE = '55000',
                          HINT = 'Restore it or save a new version instead; a frozen version is never edited.';
            END IF;
            RETURN NEW;
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER design_versions_frozen_guard BEFORE UPDATE ON design_versions
        FOR EACH ROW EXECUTE FUNCTION design_versions_frozen_guard()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS design_versions_frozen_guard ON design_versions")
    op.execute("DROP FUNCTION IF EXISTS design_versions_frozen_guard()")
