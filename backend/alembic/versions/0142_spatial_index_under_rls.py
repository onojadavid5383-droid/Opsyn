"""Let the spatial index work under row-level security (chunk 6.5, measured against DC-12).

Every tenant table has forced RLS (0107). PostgreSQL only uses a WHERE condition inside an index scan, ahead of a
security policy, when its operator is LEAKPROOF. PostGIS's bounding-box operator `&&` (geometry_overlaps) is not
marked so, so as the application role every spatial filter (map tiles, bounding-box lists and searches) skipped the
GiST index and scanned the whole tenant. At 5 million features a street-level tile took seconds instead of
milliseconds (evidence/chunk-6.5).

`geometry_overlaps` compares two bounding boxes and returns true or false; it reveals nothing about a row the
policy hides. Its only error is for mixed SRIDs, and every OpSyn geometry is EPSG:4326. Marking it LEAKPROOF is the
documented PostGIS remedy.

ALTER FUNCTION ... LEAKPROOF needs a superuser. A migration run by a non-superuser owner leaves the function as it is,
with a NOTICE; the release runbook (6.6) has the DBA step. Downgrade marks it NOT LEAKPROOF again (same rule).
"""
from alembic import op

revision = "0142"
down_revision = "0141"
branch_labels = None
depends_on = None


def _set(leakproof: bool) -> None:
    word = "LEAKPROOF" if leakproof else "NOT LEAKPROOF"
    op.execute(f"""
        DO $$
        BEGIN
            IF (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
                ALTER FUNCTION geometry_overlaps(geometry, geometry) {word};
            ELSE
                RAISE NOTICE 'geometry_overlaps(geometry, geometry) left as it is: % needs a superuser (see the release runbook)',
                    '{word}';
            END IF;
        END $$
    """)


def upgrade():
    _set(True)


def downgrade():
    _set(False)
