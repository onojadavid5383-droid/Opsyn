# ============================================================
# OPSYN — tests/integration/gis_harness.py
# Shared setup for the network-GIS *_db.py suites.
#
# The suites used to borrow "any project of the tenant" from a cloned dev
# database (SELECT … LIMIT 1 + scalar_one), so on a database built from
# migrations and seeds alone they all failed (baseline PF-1, chunk 0.3 of
# docs/reports/module-restructuring). Each suite now provisions this one
# project itself, inside its own rolled-back transaction.
# ============================================================

import uuid

from sqlalchemy import text

TEST_PROJECT = uuid.UUID("0c000000-0000-4000-8000-0000000000c1")


async def a_project(db, tenant_id: uuid.UUID) -> uuid.UUID:
    """The suite's project in this tenant: created if missing, never duplicated."""
    await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at)
        VALUES (:id, :t, 'Network GIS test project', 'internal', 'not_started', false, now())
        ON CONFLICT (id) DO NOTHING
    """), {"id": TEST_PROJECT, "t": tenant_id})
    return TEST_PROJECT
