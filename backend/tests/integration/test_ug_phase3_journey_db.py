# ruff: noqa: F811  -- pytest fixtures imported from test_ug_journey_db are redefined as parameters
# ============================================================
# OPSYN — tests/integration/test_ug_phase3_journey_db.py
# Underground plan Phase 3, layer L2: the civil catalogue over real HTTP on PostGIS, and a run that uses it.
#
#   P3-E01/E04    a surveyed SIZE resolves to the tenant's own active type in a real run; capacity columns
#                 (available / reserved / usable) come back from the worker
#   P3-E08        create → list → patch → delete persists; delete only deactivates; a deactivated type is
#                 no longer used by the next run
#   P3-S02        another tenant's product reads exactly like a missing one (400), nothing stored
#   P3-S04        view-only reads, cannot write (403); every write leaves an audit row with before/after
#   P3-S05        tenant_id / id / unknown fields in a body → 422, nothing stored
#   SEC-AUTHZ-02  tenant B's admin: A's types are invisible, PATCH/DELETE with a valid body → 404, row unchanged
#   SEC-TENANT-02 tenant B's run never resolves to tenant A's types (the worker's explicit filter)
# ============================================================
import uuid

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 -- fixtures
    HOMEPASS, PREFIX, UG, _body, _execute, _layer, _login, _rows, _tenant_a, _tenant_b, _user, a, queued,
    underground_on,
)
from tests.unit.test_engine_dense_grid_regression import ROADS
from tests.unit.test_ug_phase1_survey import kml
from tests.unit.test_ug_phase2_run import at

CAT = f"{PREFIX}/catalogue"


def _chamber(code, **over):
    return {"code": code, "name": f"Journey {code}", "kind": "handhole", "size_class": "LARGE",
            "internal_length_mm": 1200, "internal_width_mm": 900, "internal_depth_mm": 1000,
            "device_slots": 7, "duct_entries": 8, **over}


def _code():
    return f"0J{uuid.uuid4().hex[:8].upper()}"          # sorts before any letter code, so it wins its size class


async def _row(db, code):
    return (await db.execute(text("SELECT * FROM ug_chamber_types WHERE code = :c"), {"c": code})).mappings().first()


async def _audits(db, item_id):
    return (await db.execute(text("SELECT action, old_data, new_data FROM infrastructure_audit_log "
                                  "WHERE asset_type = 'ug_chamber_type' AND asset_id = :i ORDER BY timestamp"),
                             {"i": item_id})).mappings().all()


SURVEY = [("HH-R01-L-001", "SIZE=LARGE WAYS=4", at(15, 4)),
          ("HH-R01-L-002", "SIZE=LARGE OCCUPIED=1 BLOCKED=1", at(35, 4)),
          ("HH-R01-L-003", "SIZE=LARGE", at(55, 4))]


async def _survey_run(client, h, queued):
    r = await client.post(f"{PREFIX}/runs", json={"name": "ug p3", "config": UG}, headers=h)
    rid = _body(r)["id"]
    await _layer(client, h, rid, "road", ROADS)
    await _layer(client, h, rid, "homepass", HOMEPASS)
    r = await client.post(f"{PREFIX}/runs/{rid}/survey", headers=h,
                          files={"file": ("s.kml", kml(SURVEY), "application/octet-stream")})
    assert r.status_code == 201, r.text[:300]
    return await _execute(client, h, rid, queued)


def _chambers(results):
    return {p["HH_ID"]: p for p in _rows(results, "ug_handholes") if p["Status"] == "existing"}


async def test_catalogue_lifecycle_is_persisted_audited_and_used_by_runs(client, a, db_session, underground_on, queued):
    code = _code()
    r = await client.post(f"{CAT}/chambers", json=_chamber(code), headers=a)
    assert r.status_code == 201, r.text[:300]
    item = _body(r)
    try:
        listing = _body(await client.get(CAT, headers=a))
        assert listing["source"] == "tenant" and code in [c["code"] for c in listing["chambers"]]

        # P3-E04 in a real run: SIZE=LARGE resolves to this tenant's type
        results = await _survey_run(client, a, queued)
        chambers = _chambers(results)
        assert {(c["Chamber_Type"], c["Catalogue_Source"]) for c in chambers.values()} == {(code, "tenant")}
        # P3-E01: WAYS=4 inherited, OCCUPIED=1 BLOCKED=1 on 002's link → available 2, reserved ceil(4×25%)=1, usable 1
        links = {(p["Start_Node"], p["End_Node"]): p for p in _rows(results, "ug_duct_routes") if p["Status"] == "existing"}
        link = links[("HH-R01-L-002", "HH-R01-L-003")]
        assert (link["Number_of_Ways"], link["Available"], link["Reserved"], link["Usable_New"]) == (4, 2, 1, 1)

        # P3-E08: patch persists, delete deactivates (row kept), and the next run stops using it
        r = await client.patch(f"{CAT}/chambers/{item['id']}", json={"name": "Renamed"}, headers=a)
        assert r.status_code == 200 and (await _row(db_session, code))["name"] == "Renamed"
        r = await client.delete(f"{CAT}/chambers/{item['id']}", headers=a)
        assert r.status_code == 200
        row = await _row(db_session, code)
        assert row is not None and row["is_active"] is False
        assert code not in {c["Chamber_Type"] for c in _chambers(await _survey_run(client, a, queued)).values()}

        # P3-S04: create, update, deactivate each audited, with before and after
        audits = await _audits(db_session, item["id"])
        assert [x["action"] for x in audits] == ["create", "update", "update"]
        assert audits[0]["old_data"] is None and audits[1]["old_data"]["name"] == f"Journey {code}"
        assert audits[1]["new_data"]["name"] == "Renamed" and audits[2]["new_data"]["is_active"] is False
    finally:
        await db_session.execute(text("UPDATE ug_chamber_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.commit()


@pytest.mark.parametrize("extra", [{"tenant_id": str(uuid.uuid4())}, {"id": str(uuid.uuid4())}, {"colour": "red"}])
async def test_bodies_refuse_extra_fields(extra, client, a, db_session):
    code = _code()
    r = await client.post(f"{CAT}/chambers", json={**_chamber(code), **extra}, headers=a)
    assert r.status_code == 422, r.text[:300]
    assert await _row(db_session, code) is None


async def test_another_tenants_product_reads_like_a_missing_one(client, a, db_session):
    tb = await _tenant_b(db_session, uuid.uuid4().hex[:6])
    theirs = (await db_session.execute(text(
        "INSERT INTO products (tenant_id, product_code, product_name, category, unit) "
        "VALUES (:t, :c, 'B chamber', 'material', 'each') RETURNING id"), {"t": tb, "c": f"B-{uuid.uuid4().hex[:6]}"})
    ).scalar_one()
    await db_session.commit()
    answers = []
    for product in (theirs, uuid.uuid4()):
        code = _code()
        r = await client.post(f"{CAT}/chambers", json=_chamber(code, product_id=str(product)), headers=a)
        answers.append((r.status_code, r.json()))
        assert await _row(db_session, code) is None
    assert answers[0] == answers[1] and answers[0][0] == 400
    # and the database refuses it too: the composite FK keeps a product inside its tenant
    with pytest.raises(Exception, match="ug_chamber_types_product_fkey"):
        async with db_session.begin_nested():
            await db_session.execute(text(
                "INSERT INTO ug_chamber_types (tenant_id, code, name, kind, size_class, internal_length_mm, "
                "internal_width_mm, internal_depth_mm, device_slots, duct_entries, product_id) "
                "VALUES (:t, :c, 'x', 'handhole', 'SMALL', 600, 600, 600, 1, 2, :p)"),
                {"t": await _tenant_a(db_session), "c": _code(), "p": theirs})


async def test_view_only_reads_but_cannot_write(client, a, db_session):
    viewer = await _login(client, await _user(db_session, await _tenant_a(db_session), 2, f"cview-{uuid.uuid4().hex[:6]}",
                                              grants=("fttx_designer.view",)))
    code = _code()
    item = _body(await client.post(f"{CAT}/chambers", json=_chamber(code), headers=a))
    try:
        assert (await client.get(CAT, headers=viewer)).status_code == 200
        assert (await client.post(f"{CAT}/chambers", json=_chamber(_code()), headers=viewer)).status_code == 403
        assert (await client.patch(f"{CAT}/chambers/{item['id']}", json={"name": "v"}, headers=viewer)).status_code == 403
        assert (await client.delete(f"{CAT}/chambers/{item['id']}", headers=viewer)).status_code == 403
        assert (await _row(db_session, code))["name"] == f"Journey {code}"
        assert len(await _audits(db_session, item["id"])) == 1
    finally:
        await db_session.execute(text("UPDATE ug_chamber_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.commit()


async def test_other_tenant_cannot_see_change_or_use_the_catalogue(client, a, db_session, underground_on, queued):
    tag = uuid.uuid4().hex[:6]
    b = await _login(client, await _user(db_session, await _tenant_b(db_session, tag), 5, f"cb-{tag}"))
    code = _code()
    chamber = _body(await client.post(f"{CAT}/chambers", json=_chamber(code), headers=a))
    duct = _body(await client.post(f"{CAT}/ducts", headers=a, json={
        "code": code, "name": "J duct", "material": "HDPE", "internal_diameter_mm": 33, "external_diameter_mm": 40,
        "ways": 4}))
    try:
        listing = _body(await client.get(CAT, headers=b))
        assert code not in str(listing) and listing["source"] == "default"
        for kind, item in (("chambers", chamber), ("ducts", duct)):
            for method, kwargs in (("PATCH", {"json": {"name": "B was here"}}), ("DELETE", {})):
                r = await client.request(method, f"{CAT}/{kind}/{item['id']}", headers=b, **kwargs)
                assert r.status_code == 404 and code not in r.text, (kind, method, r.status_code, r.text[:200])
        row = await _row(db_session, code)
        assert row["name"] == f"Journey {code}" and row["is_active"] is True
        # SEC-TENANT-02: tenant B's run resolves to the defaults, never to tenant A's active type
        chambers = _chambers(await _survey_run(client, b, queued))
        assert {c["Catalogue_Source"] for c in chambers.values()} == {"default"}
        assert code not in {c["Chamber_Type"] for c in chambers.values()}
    finally:
        await db_session.execute(text("UPDATE ug_chamber_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.execute(text("UPDATE ug_duct_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.commit()


async def test_u48_foreign_upload_is_refused_before_any_reprojection(client, a, db_session, underground_on, monkeypatch):
    """U48: another tenant's run id (or a missing one) is refused before the body is reprojected."""
    from app.modules.fttx_designer import router as fttx_router
    calls = []
    real = fttx_router.to_wgs84
    monkeypatch.setattr(fttx_router, "to_wgs84", lambda *args, **kw: calls.append(1) or real(*args, **kw))
    tag = uuid.uuid4().hex[:6]
    b = await _login(client, await _user(db_session, await _tenant_b(db_session, tag), 5, f"u48-{tag}"))
    rid = _body(await client.post(f"{PREFIX}/runs", json={"name": "u48", "config": UG}, headers=a))["id"]
    body = {"layer_key": "road", "geojson": ROADS}
    for run_id in (rid, str(uuid.uuid4())):
        r = await client.post(f"{PREFIX}/runs/{run_id}/layers/road", headers=b, json=body)
        assert r.status_code == 404, r.text[:200]
    assert calls == []
    assert (await client.post(f"{PREFIX}/runs/{rid}/layers/road", headers=a, json=body)).status_code == 201
    assert calls == [1]                                              # the owner's upload is still reprojected


async def test_duplicate_code_is_409_and_changes_nothing(client, a, db_session):
    """12c27ba: only the unique code is a 409. The first type, and its single audit row, are untouched."""
    code = _code()
    first = _body(await client.post(f"{CAT}/chambers", json=_chamber(code), headers=a))
    try:
        r = await client.post(f"{CAT}/chambers", json=_chamber(code, name="Second"), headers=a)
        assert r.status_code == 409 and code in r.text, r.text[:200]
        rows = (await db_session.execute(text("SELECT name FROM ug_chamber_types WHERE code = :c"), {"c": code})).scalars().all()
        assert rows == [f"Journey {code}"]
        assert [x["action"] for x in await _audits(db_session, first["id"])] == ["create"]
        # the same code in the duct table is a different type, not a duplicate
        r = await client.post(f"{CAT}/ducts", headers=a, json={"code": code, "name": "d", "material": "HDPE",
                                                               "internal_diameter_mm": 33, "external_diameter_mm": 40, "ways": 4})
        assert r.status_code == 201, r.text[:200]
    finally:
        await db_session.execute(text("UPDATE ug_chamber_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.execute(text("UPDATE ug_duct_types SET is_active = false WHERE code = :c"), {"c": code})
        await db_session.commit()
