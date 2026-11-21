# ============================================================
# OPSYN — tests/integration/test_boq_pdf_db.py
# Chunk 2.7 (DC-25) against real PostGIS: GET /boqs/{request_id}/pdf
#   - an approved BOQ downloads as a PDF named after its number, carrying the
#     tenant's name and logo (brand data: URI), its number, the approval trail
#     and its content fingerprint
#   - two downloads are byte-identical; a later catalogue rate change does not
#     change the PDF of the approved BOQ (it is rendered from the frozen record)
#   - another tenant cannot download it (404)
# Harness as the other *_db.py suites (NETWORK_GIS_DB_URL, rolled back).
# ============================================================

import base64
import json
import os
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if os.environ.get("NETWORK_GIS_DB_URL"):
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.approval import service as approval
from app.modules.approval.router import get_boq_pdf
from app.modules.catalogue import service as cat
from app.modules.design import operations, service
from scripts import seed_fttx_reference as ref
from tests.unit.test_boq_pdf import png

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


async def load(db):
    return await service.load_design(db, T, str(S["design"]))


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def fx(db):
    out = await ref.build(db)
    admin, eng = out.people["admin"], out.people["engineer"]
    await db.execute(text("UPDATE projects SET ticket_number = 'PRJ-2026-0077' WHERE id = :p"), {"p": ref.PROJECT_A})
    await db.execute(text("""
        UPDATE tenants SET settings = jsonb_set(coalesce(settings, '{}'), '{brand}',
               coalesce(settings->'brand', '{}') || jsonb_build_object('logo_url', CAST(:logo AS text)))
        WHERE id = :t
    """), {"t": T, "logo": "data:image/png;base64," + base64.b64encode(png()).decode()})
    S["tenant"] = (await db.execute(text("SELECT name FROM tenants WHERE id = :t"), {"t": T})).scalar_one()
    S["design"] = await ref.new_design(db, eng, "REF BOQ PDF")
    x, y = ref.X0 - 0.003, ref.Y0 - 0.002

    async def op(**body):
        return (await operations.apply_operation(db, T, eng, await load(db), body))["operation"]
    fdt = (await op(op="ADD_ASSET", asset_type="FDT", lng=x, lat=y))["asset_id"]
    fat = (await op(op="ADD_ASSET", asset_type="FAT", lng=x, lat=y + 0.0008))["asset_id"]
    await op(op="DRAW_CABLE", cable_category="BOX_TO_BOX", route="straight", fiber_count=12, **{"from": {"asset_id": fdt}, "to": {"asset_id": fat}})
    S["fat"] = (await cat.create_product(db, T, admin, {"product_code": "PDF-FAT", "product_name": "PDF FAT", "unit": "each",
                                                        "standard_cost": "29547"}))["id"]
    await cat.create_mapping(db, T, admin, {"feature_kind": "asset", "feature_type": "FAT", "product_id": S["fat"]})
    d = await approval.submit_design(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, admin, str(d["id"]), "APPROVE", None)
    b = await approval.submit_boq(db, T, eng, await load(db), None)
    for _ in range(2):
        await approval.decide(db, T, admin, str(b["id"]), "APPROVE", "Rates checked")
    S["request"] = str(b["id"])
    S["hash"], S["number"] = (await db.execute(text(
        "SELECT content_hash, boq_number FROM project_boq WHERE approval_request_id = :r"), {"r": b["id"]})).one()
    return out


async def download(db, tenant=T):
    return await get_boq_pdf(S["request"], db=db, caller=SimpleNamespace(tenant_id=tenant, id=None))


async def test_an_approved_boq_downloads_as_a_branded_pdf(db, fx):
    res = await download(db)
    pdf = bytes(res.body)
    assert res.media_type == "application/pdf" and pdf.startswith(b"%PDF-")
    assert res.headers["content-disposition"] == f'attachment; filename="{S["number"]}.pdf"'
    assert S["number"] == "PRJ-2026-0077-MBOQ-0001"
    for t in (S["tenant"], S["number"], "Master BOQ", "PDF-FAT", "29,547.00", "Rates checked", S["hash"]):
        assert t.encode() in pdf, t
    assert b"/Subtype /Image" in pdf                         # the tenant's logo
    assert b"NOT APPROVED" not in pdf


async def test_two_downloads_are_identical_and_a_later_rate_change_does_not_alter_it(db, fx):
    first = bytes((await download(db)).body)
    await cat.update_product(db, T, fx.people["admin"], S["fat"], {"standard_cost": "31000"})
    second = bytes((await download(db)).body)
    assert first == second
    assert b"31,000.00" not in second


async def test_another_tenant_cannot_download_it(db, fx):
    with pytest.raises(HTTPException) as exc:
        await download(db, tenant=ref.TENANT_B)
    assert exc.value.status_code == 404
    assert json.dumps(S["number"])                           # (the number exists; the 404 is the tenant boundary)
