#!/usr/bin/env python3
# ============================================================
# OPSYN FTTx REFERENCE FIXTURE — scripts/seed_fttx_reference.py
# The small deterministic network the GIS lifecycle work is proven on
# (docs/reports/module-restructuring, chunk 0.4).
#
#   Tenant A (the dev tenant from scripts/seed.py; run that first)
#     project "REF lifecycle project" and design "REF design A" with
#     survey inputs: a 3x3 block grid of roads plus a feeder road, and
#     premises every ~20 m along the east-west streets (the engine's
#     density gates refuse sparse layouts)
#     live plant (ACTIVE): OLT REF-OLT-01 with PON ports 1-4 (1 in use),
#     closure REF-CLO-01, existing pole REF-POLE-EX1 beside Ref Street 1,
#     feeder cable REF-FDR-01 OLT -> closure (24 fibres) and the FEED
#     connection the topology derives from its endpoints
#   Tenant B "REF tenant B": its own live pole with the SAME code at the
#     same place, for cross-tenant negatives
#
# Everything goes through the application's services except what has no
# service: the tenant B row, the project row and the OLT's ports.
#
# Idempotent: rows are found by fixed id or by their live code and reused,
# so a second build changes nothing. The tests build it inside a rolled-back
# transaction; main() commits it to a dev or test database.
#
# Usage: python -m scripts.seed_fttx_reference
# ============================================================

from __future__ import annotations

import asyncio
import json
import os
import sys
import types
import uuid
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.modules.design import service as design_service
from app.modules.design.inputs import parse_input_file
from app.modules.design.schemas import DesignCreate
from app.modules.network import cable_service
from app.modules.network import service as network_service
from app.modules.network.schemas import AssetCreate, CableCreate

TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")     # scripts/seed.py DEV_TENANT_ID
TENANT_B = uuid.UUID("0b000000-0000-4000-8000-00000000000b")
PROJECT_A = uuid.UUID("0a000000-0000-4000-8000-0000000000a1")
DESIGN_NAME = "REF design A"
# Acting users: scripts/seed.py's users in test databases; a dev database sets these (e.g. to e2e.engineer)
ENGINEER = os.environ.get("OPSYN_REF_ENGINEER", "manager.test")
ADMIN = os.environ.get("OPSYN_REF_ADMIN", "david.onoja")

# Survey area: a 3x3 grid of ~110 m blocks, away from every other suite's area
X0, Y0, D = 3.4200, 6.4400, 0.001
FEEDER_ROAD = [[X0 - 0.003, Y0 + D], [X0, Y0 + D]]
ROAD_LINES = (
    [(f"Ref Street {i}", [[X0, Y0 + i * D], [X0 + 3 * D, Y0 + i * D]]) for i in range(4)]
    + [(f"Ref Avenue {i}", [[X0 + i * D, Y0], [X0 + i * D, Y0 + 3 * D]]) for i in range(4)]
    + [("Ref Feeder Road", FEEDER_ROAD)]
)
PREMISES = [
    ([X0 + 0.00012 + k * 0.00018, Y0 + i * D + side * 0.00009], 2 if k % 5 == 0 else 1)
    for i in range(4) for side in (-1, 1) if not (i == 0 and side < 0) and not (i == 3 and side > 0) for k in range(16)
]
CUSTOMERS = sum(c for _, c in PREMISES)

OLT_AT = [X0 - 0.003, Y0 + D + 0.00003]
CLOSURE_AT = [X0 - 0.0002, Y0 + D + 0.00003]
POLE_AT = [X0 + 0.0015, Y0 + D + 0.00002]
FEEDER_LINE = [OLT_AT, [X0 - 0.0015, Y0 + D + 0.00003], CLOSURE_AT]
PON_PORTS = 4


@dataclass
class Reference:
    olt: uuid.UUID
    closure: uuid.UUID
    pole: uuid.UUID
    feeder: uuid.UUID
    pole_b: uuid.UUID
    project: uuid.UUID
    design: uuid.UUID
    people: dict = field(default_factory=dict)


def _fc(features: list[dict]) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


async def person(db: AsyncSession, username: str) -> types.SimpleNamespace:
    """A caller as the services expect it, from a user of the fixture's tenant (never another tenant's user)."""
    r = (await db.execute(text("""
        SELECT u.id, u.username, u.role_id, r.level, sp.department_id FROM users u JOIN roles r ON r.id = u.role_id
        LEFT JOIN staff_profiles sp ON sp.user_id = u.id WHERE u.username = :n AND u.tenant_id = :t
    """), {"n": username, "t": TENANT_A})).first()
    if r is None:
        raise RuntimeError(f"User {username} is missing in tenant {TENANT_A}: run scripts/seed.py (test) or "
                           "scripts/create_e2e_user.py with OPSYN_REF_ENGINEER/OPSYN_REF_ADMIN set (dev)")
    return types.SimpleNamespace(id=r.id, username=r.username, role_id=r.role_id, role=types.SimpleNamespace(level=r.level),
                                 staff_profile=types.SimpleNamespace(department_id=r.department_id) if r.department_id else None)


async def _live(db: AsyncSession, tid: uuid.UUID, table: str, code: str) -> uuid.UUID | None:
    return (await db.execute(text(f"""
        SELECT id FROM {table} WHERE tenant_id = :t AND asset_code = :c AND design_id IS NULL AND deleted_at IS NULL
    """), {"t": tid, "c": code})).scalar_one_or_none()


async def _asset(db: AsyncSession, tid: uuid.UUID, who, code: str, asset_type: str, at: list[float], **extra) -> uuid.UUID:
    found = await _live(db, tid, "net_assets", code)
    if found:
        return found
    out = await network_service.create_asset(db, tid, who, AssetCreate(
        asset_code=code, asset_type=asset_type, name=code, lifecycle_status="ACTIVE",
        geometry={"type": "Point", "coordinates": at}, **extra))
    return uuid.UUID(out.id)


async def new_design(db: AsyncSession, who, name: str) -> uuid.UUID:
    """A design in the reference project with the survey inputs (roads, premises) and a boundary drawn from them."""
    out = await design_service.create_design(db, TENANT_A, who, str(PROJECT_A), DesignCreate(name=name))
    d = await design_service.load_design(db, TENANT_A, out.id)
    roads = _fc([{"type": "Feature", "properties": {"name": n}, "geometry": {"type": "LineString", "coordinates": c}}
                 for n, c in ROAD_LINES])
    homes = _fc([{"type": "Feature", "properties": {"Customers": c}, "geometry": {"type": "Point", "coordinates": p}}
                 for p, c in PREMISES])
    await design_service.save_inputs(db, TENANT_A, who, d, "road", "ref_roads.geojson", "replace",
                                     parse_input_file("road", "ref_roads.geojson", roads))
    await design_service.save_inputs(db, TENANT_A, who, d, "homepass", "ref_premises.geojson", "replace",
                                     parse_input_file("homepass", "ref_premises.geojson", homes))
    await design_service.boundary_from_inputs(db, TENANT_A, who, out.id)
    return d.id


async def build(db: AsyncSession) -> Reference:
    eng, admin = await person(db, ENGINEER), await person(db, ADMIN)

    # Tenant B and the project have no service; fixed ids keep them single
    await db.execute(text("""
        INSERT INTO tenants (id, name, slug) VALUES (:id, 'REF tenant B', 'ref-tenant-b') ON CONFLICT (id) DO NOTHING
    """), {"id": TENANT_B})
    await db.execute(text("""
        INSERT INTO projects (id, tenant_id, name, project_type, pipeline_status, auto_generated, updated_at, created_by)
        VALUES (:id, :t, 'REF lifecycle project', 'internal', 'not_started', false, now(), :by)
        ON CONFLICT (id) DO NOTHING
    """), {"id": PROJECT_A, "t": TENANT_A, "by": eng.id})

    # Live plant in tenant A
    olt = await _asset(db, TENANT_A, admin, "REF-OLT-01", "OLT", OLT_AT)
    closure = await _asset(db, TENANT_A, admin, "REF-CLO-01", "CLOSURE", CLOSURE_AT)
    pole = await _asset(db, TENANT_A, admin, "REF-POLE-EX1", "POLE", POLE_AT)
    for n in range(1, PON_PORTS + 1):
        await db.execute(text("""
            INSERT INTO net_ports (tenant_id, asset_id, port_label, port_no, port_type, direction, total_capacity,
                                   used_capacity, status)
            VALUES (:t, :a, :l, :n, 'PON', 'OUT', 1, :u, :s) ON CONFLICT (asset_id, port_label) DO NOTHING
        """), {"t": TENANT_A, "a": olt, "l": f"PON-{n}", "n": n, "u": 1 if n == 1 else 0, "s": "USED" if n == 1 else "FREE"})
    feeder = await _live(db, TENANT_A, "net_cables", "REF-FDR-01")
    if feeder is None:
        out = await cable_service.create_cable(db, TENANT_A, admin, CableCreate(
            asset_code="REF-FDR-01", cable_category="FEEDER", name="REF-FDR-01", lifecycle_status="ACTIVE",
            fiber_count=24, installation_type="AERIAL", source_asset_id=str(olt), dest_asset_id=str(closure),
            geometry={"type": "LineString", "coordinates": FEEDER_LINE}))
        feeder = uuid.UUID(out.id)

    # Tenant B: the same code at the same place, its own row
    pole_b = await _asset(db, TENANT_B, admin, "REF-POLE-EX1", "POLE", POLE_AT)

    # The design and its survey inputs (inputs only on first creation:
    # replacing them again would add a new input generation)
    design = (await db.execute(text("""
        SELECT id FROM designs WHERE tenant_id = :t AND project_id = :p AND name = :n AND deleted_at IS NULL
    """), {"t": TENANT_A, "p": PROJECT_A, "n": DESIGN_NAME})).scalar_one_or_none()
    if design is None:
        design = await new_design(db, eng, DESIGN_NAME)

    await db.flush()
    return Reference(olt=olt, closure=closure, pole=pole, feeder=feeder, pole_b=pole_b, project=PROJECT_A,
                     design=design, people={"engineer": eng, "admin": admin})


async def main() -> None:
    import main as _app  # noqa: F401 — registers every ORM mapper (Task → Department, …), as the test suites do
    from app.core.database import SystemSessionLocal
    from scripts._guard import ensure_seed_allowed
    ensure_seed_allowed("seed_fttx_reference")
    async with SystemSessionLocal() as db:
        ref = await build(db)
        await db.commit()
    print(f"FTTx reference fixture ready: design {ref.design} in project {ref.project}")


if __name__ == "__main__":
    asyncio.run(main())
