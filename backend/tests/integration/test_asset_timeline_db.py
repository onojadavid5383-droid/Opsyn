# ============================================================
# OPSYN — tests/integration/test_asset_timeline_db.py
# Chunk 5.1 against real PostGIS: one FAT's history from construction to maintenance, in order, with who did what.
#   designed in REF timeline → released in its package → installed → OPTICAL_POWER test passed → a blocking defect
#   raised, fixed, verified → a position corrected from the field → verified → accepted as built → put in service by
#   handover of its package → changed by the handover of a later maintenance design → edited directly on the live
#   record. Another tenant gets "not found"; an unknown id too.
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import hashlib
import os
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.deployment import inspections, quality
from app.modules.deployment import service as deployment
from app.modules.deployment import submissions as sub
from app.modules.design import operations, service
from app.modules.network import service as network
from app.modules.network import timeline
from app.modules.network.schemas import AssetUpdate
from scripts import seed_fttx_reference as ref
from tests.integration.field_helpers import OVERRIDE, inspector, pass_final_inspection, pass_required_tests

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]
T = ref.TENANT_A
S: dict = {}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


async def load(db, design_id=None):
    return await service.load_design(db, T, str(design_id or S["design"]))


async def approve_and_release(db, fx, design_id):
    admin, eng = fx.people["admin"], fx.people["engineer"]
    for submit in (approval.submit_design, approval.submit_boq):
        r = await submit(db, T, eng, await load(db, design_id), None)
        for _ in range(2):
            await approval.decide(db, T, admin, str(r["id"]), "APPROVE", None)
    return await deployment.deploy(db, T, admin, await load(db, design_id), None)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    insp = await inspector(db, T, admin)
    S["design"] = await ref.new_design(db, eng, "REF timeline")
    x, y = ref.X0 - 0.005, ref.Y0 - 0.005

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    S["fat"] = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", **{"from": {"asset_id": fdt}, "to": {"asset_id": S["fat"]}})
    cable = (await db.execute(text("SELECT id FROM net_cables WHERE design_id = :d"), {"d": S["design"]})).scalar_one()
    items = [{"kind": "asset", "id": fdt}, {"kind": "asset", "id": S["fat"]}, {"kind": "cable", "id": str(cable)}]
    p = await approve_and_release(db, out, S["design"])
    S["package"] = p["deployment"]["package_number"]
    await deployment.advance(db, T, admin, await load(db), items, "install", None)
    await pass_required_tests(db, T, admin, await load(db), items)
    d = await inspections.raise_defect(db, T, admin, await load(db), "BLOCKING", "FAT lid cracked", "asset", S["fat"])
    data = b"new lid"
    e = await inspections.declare_evidence(db, T, admin, await load(db), "lid.txt", "text/plain", len(data),
                                           hashlib.sha256(data).hexdigest(), defect_id=d["id"])
    await quality.upload_evidence(db, T, await load(db), e["id"], data)
    await inspections.fix_defect(db, T, admin, await load(db), d["id"], "Lid replaced")
    await inspections.verify_defect(db, T, insp, await load(db), d["id"])
    s = await sub.submit(db, T, admin, await load(db), "ASSET_POSITION", S["fat"],
                         {"geometry": {"type": "Point", "coordinates": [x + 0.00001, y + 0.0008]}})      # ~1 m: within tolerance
    await sub.accept(db, T, admin, await load(db), s["id"], "Photo checked")
    assert not (await deployment.advance(db, T, admin, await load(db), items, "verify", None, OVERRIDE))["refused"]
    await pass_final_inspection(db, T, insp, await load(db))
    await deployment.accept_asbuilt(db, T, admin, await load(db))
    await deployment.promote(db, T, admin, await load(db))
    # a later maintenance design changes the live FAT, published like a handover
    S["maint"] = await ref.new_design(db, eng, "REF timeline maintenance")
    await operations.apply_operation(db, T, eng, await load(db, S["maint"]),
                                     {"op": "ADD_ASSET", "asset_type": "POLE", "lng": x + 0.001, "lat": y})
    await operations.apply_operation(db, T, eng, await load(db, S["maint"]),
                                     {"op": "MODIFY_ASSET", "asset_id": S["fat"], "changes": {"capacity": 16}, "reason": "Splitter upgrade"})
    m = await approve_and_release(db, out, S["maint"])
    S["maint_package"] = m["deployment"]["package_number"]
    maint_items = [{"kind": "asset", "id": str(r)} for r in (await db.execute(text(
        "SELECT id FROM net_assets WHERE design_id = :d"), {"d": S["maint"]})).scalars()]
    await deployment.advance(db, T, admin, await load(db, S["maint"]), maint_items, "install", None)
    await pass_required_tests(db, T, admin, await load(db, S["maint"]), maint_items)
    await deployment.advance(db, T, admin, await load(db, S["maint"]), maint_items, "verify", None, OVERRIDE)
    await pass_final_inspection(db, T, insp, await load(db, S["maint"]))
    await deployment.accept_asbuilt(db, T, admin, await load(db, S["maint"]))
    await deployment.promote(db, T, admin, await load(db, S["maint"]))
    # and an operator edits the live record directly
    await db.execute(text("SELECT set_config('app.audit_bulk', '', true)"))
    await network.update_asset(db, T, admin, S["fat"], AssetUpdate(name="FAT by the school gate"))
    # as on a real tenant: profiles recorded by their own users (staff_profiles.created_by) -- the name lookup must
    # still read the asset's created_by, not the profile's (found on the dev stack: "more than one row returned")
    await db.execute(text("UPDATE staff_profiles SET created_by = user_id WHERE user_id IN (:a, :e)"),
                     {"a": admin.id, "e": eng.id})
    out.people["inspector"] = insp
    return out


async def test_the_fat_reads_from_design_to_maintenance_in_order(db, fx):
    got = await timeline.timeline(db, T, "asset", S["fat"])
    assert got["live"] is True and got["status"] == "ACTIVE"
    seq = [e["kind"] for e in got["events"]]
    order = ["designed", "released", "installed", "tested", "defect", "field_change", "verified", "accepted", "handover",
             "maintenance", "edit"]
    firsts = [seq.index(k) for k in order]
    assert firsts == sorted(firsts), seq                                   # each first happens in lifecycle order
    titles = [e["title"] for e in got["events"]]
    assert "Designed in REF timeline" in titles
    assert f"Released in package {S['package']}" in titles
    assert "Optical power test passed" in titles
    assert ["Blocking defect raised", "Blocking defect fixed", "Blocking defect: fix verified"] == \
        [t for t in titles if t.startswith("Blocking defect")]
    assert "Position corrected from the field" in titles
    assert f"Accepted as built with {S['package']}" in titles
    assert f"Put in service by handover of {S['package']}" in titles
    maint = next(e for e in got["events"] if e["kind"] == "maintenance")
    assert maint["title"] == f"Changed by handover of {S['maint_package']}" and maint["detail"] == "from REF timeline maintenance"
    edit = next(e for e in got["events"] if e["kind"] == "edit")
    assert edit["title"] == "Edited" and "name" in edit["detail"]
    after = [e["at"] for e in got["events"] if e["kind"] in ("handover", "maintenance", "edit")]
    assert after == sorted(after)                                          # in service onwards: by time


async def test_every_step_names_who_did_it(db, fx):
    got = await timeline.timeline(db, T, "asset", S["fat"])
    missing = [e["title"] for e in got["events"] if not e["actor"]]
    assert missing == [], missing
    verified = next(e for e in got["events"] if e["title"] == "Blocking defect: fix verified")
    fixed = next(e for e in got["events"] if e["title"] == "Blocking defect fixed")
    assert verified["actor"] != fixed["actor"]                             # DC-39: someone else verified the fix


async def test_another_tenant_or_an_unknown_id_is_not_found(db, fx):
    for tid, rid in ((ref.TENANT_B, S["fat"]), (T, str(uuid.uuid4())), (T, "not-an-id")):
        with pytest.raises(HTTPException) as exc:
            await timeline.timeline(db, tid, "asset", rid)
        assert exc.value.status_code == 404
