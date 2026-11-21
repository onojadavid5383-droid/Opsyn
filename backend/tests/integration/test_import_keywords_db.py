# ============================================================
# OPSYN — tests/integration/test_import_keywords_db.py   (chunk C.7, DC-32)
# Each tenant's import keywords for poles, handholes and manholes:
#   - settings: saved and listed per layer; a keyword in both lists, no keyword, or an unknown layer is refused;
#     another tenant neither sees nor uses them
#   - an import under a setting: every feature says new or existing; an existing one carries an asset code that is a
#     live asset of that type in the tenant (else the file is rejected, naming the row -- never a guess); a feature
#     with no keyword is reported; without a setting nothing changes
#   - handholes and manholes import as their own layers; the auto design leaves them to manual design, and an
#     existing-keyword pole reaches the engine as a live pole (reused, not bought)
# ============================================================

import json
import os
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

if True:
    import main  # noqa: F401 — registers every ORM mapper

from app.modules.design import auto_design, import_keywords, service
from app.modules.design.inputs import parse_input_file
from app.modules.design.schemas import DesignCreate
from tests.integration.gis_harness import a_project

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-0000000000c7")
CALLER = types.SimpleNamespace(id=uuid.UUID("00000000-0000-0000-0000-000000000002"), username="t", staff_profile=None)
X0, Y0 = 3.3600, 6.6100
TAG = uuid.uuid4().hex[:5].upper()


def fc(features):
    return json.dumps({"type": "FeatureCollection", "features": features}).encode()


def pt(i, **props):
    return {"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": [X0 + i * 0.0003, Y0]}}


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        await session.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:b, 'Keywords B', 'keywords-b') "
                                   "ON CONFLICT (id) DO NOTHING"), {"b": TENANT_B})
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


async def live(db, tid, asset_type, code, i=0):
    await db.execute(text("""
        INSERT INTO net_assets (tenant_id, asset_type, asset_code, geom, lifecycle_status)
        VALUES (:t, :ty, :c, ST_SetSRID(ST_MakePoint(:x, :y), 4326), 'ACTIVE')
    """), {"t": tid, "ty": asset_type, "c": code, "x": X0 + i * 0.0003, "y": Y0 + 0.0001})


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def world(db):
    await live(db, TENANT_A, "POLE", f"KW-POLE-{TAG}", 1)
    await live(db, TENANT_A, "HANDHOLE", f"KW-HH-{TAG}", 2)
    await live(db, TENANT_A, "FAT", f"KW-FAT-{TAG}", 3)
    await live(db, TENANT_B, "POLE", f"KW-BPOLE-{TAG}", 4)
    project = await a_project(db, TENANT_A)
    design = await service.create_design(db, TENANT_A, CALLER, str(project), DesignCreate(name="Keyword imports"))
    return {"design": design}


async def upload(db, layer, data, tid=TENANT_A, design=None):
    d = await service.load_design(db, tid, design.id)
    parsed = parse_input_file(layer, f"{layer}.geojson", data, await import_keywords.rule_for(db, tid, layer))
    await import_keywords.resolve_existing(db, tid, layer, parsed)
    return await service.save_inputs(db, tid, CALLER, d, layer, f"{layer}.geojson", "replace", parsed)


async def refused(coro):
    with pytest.raises(HTTPException) as exc:
        await coro
    return exc.value.status_code, exc.value.detail


POLE_RULE = {"attribute": "Status", "new_keywords": ["Proposed", "NEW"], "existing_keywords": ["Existing", "In service"],
             "code_attribute": "PoleID"}


# ── Settings ─────────────────────────────────────────────────

async def test_settings_are_saved_listed_and_validated(db, world):
    out = await import_keywords.save(db, TENANT_A, CALLER, "pole", {**POLE_RULE, "new_keywords": [" Proposed ", "proposed", "NEW"]})
    assert out["attribute"] == "Status" and out["new_keywords"] == ["Proposed", "NEW"]       # trimmed, no duplicates
    listing = {r["layer_key"]: r for r in await import_keywords.listing(db, TENANT_A)}
    assert set(listing) == {"pole", "handhole", "manhole"}                                     # no homepass (user)
    assert listing["pole"]["existing_keywords"] == ["Existing", "In service"] and listing["manhole"]["attribute"] is None
    code, msg = await refused(import_keywords.save(db, TENANT_A, CALLER, "pole", {**POLE_RULE, "existing_keywords": ["new"]}))
    assert code == 422 and "both new and existing: new" in msg
    code, msg = await refused(import_keywords.save(db, TENANT_A, CALLER, "pole", {**POLE_RULE, "new_keywords": [],
                                                                                 "existing_keywords": [" "]}))
    assert code == 422 and "at least one keyword" in msg
    code, _ = await refused(import_keywords.save(db, TENANT_A, CALLER, "homepass", POLE_RULE))
    assert code == 404
    code, msg = await refused(import_keywords.save(db, TENANT_A, CALLER, "pole", {**POLE_RULE, "code_attribute": ""}))
    assert code == 422 and "asset code" in msg
    # still the first setting; tenant B has none and A's doesn't apply to it
    assert (await import_keywords.rule_for(db, TENANT_A, "pole")).new == frozenset({"proposed", "new"})
    assert await import_keywords.rule_for(db, TENANT_B, "pole") is None
    assert all(r["attribute"] is None for r in await import_keywords.listing(db, TENANT_B))


# ── Imports under a setting ──────────────────────────────────

async def test_pole_import_classifies_new_and_existing(db, world):
    res = await upload(db, "pole", fc([pt(0, Status="proposed"), pt(1, status="IN SERVICE", poleid=f"kw-pole-{TAG}"),
                                       pt(2, Status=" New ")]), design=world["design"])
    assert res["status"] == "saved" and res["feature_count"] == 3, res
    rows = (await db.execute(text("SELECT properties FROM design_inputs WHERE design_id = :d AND layer_key = 'pole' "
                                  "ORDER BY properties->>'import_status'"), {"d": world["design"].id})).scalars().all()
    assert [r["import_status"] for r in rows] == ["existing", "new", "new"]
    assert rows[0]["live_asset_code"] == f"kw-pole-{TAG}"


async def test_import_is_rejected_naming_each_row(db, world):
    res = await upload(db, "pole", fc([
        pt(0, Status="Proposed"),
        pt(1, Status="maybe"),                                           # not a keyword
        pt(2),                                                           # no value
        pt(3, Status="Existing"),                                        # no code
        pt(4, Status="Existing", PoleID="KW-NOWHERE"),                   # not in the network
        pt(5, Status="Existing", PoleID=f"KW-FAT-{TAG}"),                # a FAT, not a pole
        pt(6, Status="Existing", PoleID=f"KW-BPOLE-{TAG}"),              # another tenant's pole
    ]), design=world["design"])
    assert res["status"] == "rejected" and res["feature_count"] == 0
    errors = {e["row"]: e["error"] for e in res["errors"]}
    assert set(errors) == {2, 3, 4, 5, 6, 7}, errors                     # row 1 is fine; rows are 1-based features
    assert "'maybe' in 'Status' is neither a new nor an existing keyword" in errors[2]
    assert "no value in 'Status'" in errors[3]
    assert "needs its asset code in 'PoleID'" in errors[4]
    assert all("is not a live pole in your network" in errors[r] for r in (5, 6, 7))
    # nothing was written: the earlier good import is still there
    n = (await db.execute(text("SELECT count(*) FROM design_inputs WHERE design_id = :d AND layer_key = 'pole'"),
                          {"d": world["design"].id})).scalar_one()
    assert n == 3


async def test_handholes_and_manholes_are_import_layers(db, world):
    await import_keywords.save(db, TENANT_A, CALLER, "handhole", {"attribute": "state", "new_keywords": ["planned"],
                                                                  "existing_keywords": ["built"], "code_attribute": "code"})
    res = await upload(db, "handhole", fc([pt(0, state="planned"), pt(1, state="Built", code=f"KW-HH-{TAG}")]),
                       design=world["design"])
    assert res["status"] == "saved" and res["feature_count"] == 2, res
    res = await upload(db, "handhole", fc([pt(0, state="built", code=f"KW-POLE-{TAG}")]), design=world["design"])
    assert res["status"] == "rejected" and "is not a live handhole" in res["errors"][0]["error"]
    # manholes: no setting, so no classification (as before C.7)
    res = await upload(db, "manhole", fc([pt(0, anything="x"), pt(1)]), design=world["design"])
    assert res["status"] == "saved" and res["feature_count"] == 2
    props = (await db.execute(text("SELECT properties FROM design_inputs WHERE design_id = :d AND layer_key = 'manhole'"),
                              {"d": world["design"].id})).scalars().all()
    assert all("import_status" not in p for p in props)
    # a line is not a handhole
    res = await upload(db, "handhole", fc([{"type": "Feature", "properties": {"state": "planned"},
                                            "geometry": {"type": "LineString", "coordinates": [[X0, Y0], [X0 + 0.001, Y0]]}}]),
                       design=world["design"])
    assert res["status"] == "rejected" and "Handholes must be Point" in res["errors"][0]["error"]


async def test_a_setting_removed_stops_classifying(db, world):
    assert await import_keywords.remove(db, TENANT_A, "handhole") is True
    assert await import_keywords.rule_for(db, TENANT_A, "handhole") is None
    res = await upload(db, "handhole", fc([pt(0, state="whatever")]), design=world["design"])
    assert res["status"] == "saved"


async def test_auto_design_inputs_reuse_existing_poles_and_leave_chambers_to_manual(db, world):
    roads = fc([{"type": "Feature", "properties": {}, "geometry": {"type": "LineString",
                                                                    "coordinates": [[X0 - 0.001, Y0], [X0 + 0.003, Y0]]}}])
    homes = fc([pt(0, customers=2)])
    d = await service.load_design(db, TENANT_A, world["design"].id)
    for layer, data in (("road", roads), ("homepass", homes)):
        assert (await service.save_inputs(db, TENANT_A, CALLER, d, layer, "x", "replace",
                                          parse_input_file(layer, "x.geojson", data)))["status"] == "saved"
    d = await service.load_design(db, TENANT_A, world["design"].id)
    layers, notes = await auto_design.build_run_inputs(db, TENANT_A, d)
    assert "handhole" not in layers and "manhole" not in layers
    assert any(n.startswith("1 handhole is for manual design") for n in notes), notes
    assert any(n.startswith("2 manholes are for manual design") for n in notes), notes
    existing = [f for f in layers["pole"]["features"] if f["properties"].get("import_status") == "existing"]
    assert existing and existing[0]["properties"]["live_asset_code"] == f"kw-pole-{TAG}"
    assert (f"kw-pole-{TAG}" in {c for _x, _y, c in auto_design.input_poles(layers["pole"])})
