# ruff: noqa: F811 — pytest fixtures imported from the Phase 1 journey suite are redefined by name on purpose
# ============================================================
# OPSYN — tests/integration/test_ug_phase7_approval_journey_db.py
# Underground plan Phase 7 slice 2 (tenant optical specs, final run approval; migration 0147), layer L2: the
# real HTTP chain on PostGIS with real users, through the worker.
#
#   P7-E03   with the tenant's active spec a run is traced final (result_summary.optical_mode, ug_optical_validation
#            Mode final / Specs_Source tenant); without one, preliminary, and approval is refused as preliminary
#   P7-E07   designer creates and executes; an approver (not the creator) approves the version they reviewed:
#            status, who, version+1, the summary hash, the audit row; then the run is immutable (approve again,
#            PUT config, upload, DELETE → 409); reject works and bumps the version
#   P7-S01   self-approval → 403 even for an admin; no fttx_designer.approve → 403; a stale version → 409
#   P7-S02   approval_status in a create / config body never approves anything; a run with the optical trace
#            switched off can't be approved as final
#   specs    POST needs catalogue.manage, refuses out-of-range / extra fields; the new spec retires the old one
# ============================================================
import uuid

import pytest
from sqlalchemy import text

from tests.integration.test_ug_journey_db import (  # noqa: F401 — fixtures
    HOMEPASS,
    PREFIX,
    UG,
    _body,
    _clean_error,
    _execute,
    _layer,
    _login,
    _rows,
    _run,
    _tenant_a,
    _user,
    a,
    queued,
    underground_on,
)
from tests.unit.test_engine_dense_grid_regression import ROADS

pytestmark = pytest.mark.asyncio
SPECS = f"{PREFIX}/optical-specs"
DATASHEET = {"name": "Journey OLT + ODN", "olt_launch_power_dbm": 5.0, "optical_budget_class": "B+",
             "atten_1310_db_per_km": 0.35, "atten_1490_db_per_km": 0.25, "splice_loss_db": 0.05,
             "connector_loss_db": 0.3, "engineering_margin_db": 2.0, "splitter_1x2_db": 3.6, "splitter_1x8_db": 10.5,
             "splitter_1x9_cascade_db": 2.1, "splitter_1x9_local_db": 16.3}


async def _retire_specs(db, tenant):
    """Straight SQL after a rollback (the app shares this session): no later suite may run 'final'."""
    await db.rollback()
    await db.execute(text("UPDATE fttx_optical_specs SET is_active = false WHERE tenant_id = :t"), {"t": tenant})
    await db.commit()


@pytest.fixture
async def people(client, db_session):
    tenant = await _tenant_a(db_session)
    tag = uuid.uuid4().hex[:6]
    designer = await _login(client, await _user(db_session, tenant, 2, f"p7d-{tag}",
                                                grants=("fttx_designer.view", "fttx_designer.edit")))
    approver = await _login(client, await _user(db_session, tenant, 2, f"p7a-{tag}",
                                                grants=("fttx_designer.view", "fttx_designer.approve")))
    viewer = await _login(client, await _user(db_session, tenant, 1, f"p7v-{tag}", grants=("fttx_designer.view",)))
    return {"tenant": tenant, "designer": designer, "approver": approver, "viewer": viewer}


@pytest.fixture
async def spec(client, a, db_session, people):
    await _retire_specs(db_session, people["tenant"])
    code = f"J7-{uuid.uuid4().hex[:6].upper()}"
    r = await client.post(SPECS, headers=a, json={"code": code, **DATASHEET})
    assert r.status_code == 201, r.text[:300]
    try:
        yield code
    finally:
        await _retire_specs(db_session, people["tenant"])


async def _designed(client, h, queued, **config):
    rid = await _run(client, h, {**UG, **config})
    await _layer(client, h, rid, "road", ROADS)
    await _layer(client, h, rid, "homepass", HOMEPASS)
    results = await _execute(client, h, rid, queued)
    return rid, results


async def _run_row(client, h, rid):
    return _body(await client.get(f"{PREFIX}/runs/{rid}", headers=h))


async def _validation(client, h, rid):
    r = await client.get(f"{PREFIX}/runs/{rid}/validation", headers=h)
    assert r.status_code == 200, r.text[:300]
    return _body(r)


async def _decide(client, h, rid, action, version, note="journey"):
    return await client.post(f"{PREFIX}/runs/{rid}/{action}", headers=h,
                             json={"approval_version": version, "note": note})


# ── specs ─────────────────────────────────────────────────────────────────

async def test_optical_specs_are_managed_by_the_catalogue_permission_and_one_is_active(client, a, db_session, people):
    await _retire_specs(db_session, people["tenant"])
    try:
        assert _body(await client.get(SPECS, headers=people["viewer"]))["mode"] == "preliminary"
        assert (await client.post(SPECS, headers=people["approver"],
                                  json={"code": "NOPE", **DATASHEET})).status_code == 403
        for bad in ({"olt_launch_power_dbm": 99}, {"optical_budget_class": "Z"}, {"engineering_margin_db": -1},
                    {"atten_1310_db_per_km": float("nan")}, {"approved": True}):
            r = await client.post(SPECS, headers=a, json={"code": f"B{uuid.uuid4().hex[:5]}", **DATASHEET, **bad})
            assert r.status_code == 422, (bad, r.status_code)
        first, second = (f"J7A-{uuid.uuid4().hex[:5]}", f"J7B-{uuid.uuid4().hex[:5]}")
        assert (await client.post(SPECS, headers=a, json={"code": first, **DATASHEET})).status_code == 201
        assert (await client.post(SPECS, headers=a, json={"code": first, **DATASHEET})).status_code == 409
        assert (await client.post(SPECS, headers=a, json={"code": second, **DATASHEET})).status_code == 201
        listing = _body(await client.get(SPECS, headers=people["viewer"]))
        assert listing["mode"] == "final" and listing["active"]["code"] == second
        assert [s["code"] for s in listing["specs"] if s["is_active"]] == [second]
        assert (await client.delete(f"{SPECS}/active", headers=a)).status_code == 200
        assert _body(await client.get(SPECS, headers=a))["mode"] == "preliminary"
    finally:
        await _retire_specs(db_session, people["tenant"])


# ── the approval journey ──────────────────────────────────────────────────

async def test_designer_executes_an_approver_approves_and_the_run_is_then_immutable(client, a, db_session, underground_on,
                                                                                 queued, people, spec):
    rid, results = await _designed(client, people["designer"], queued)
    row = await _run_row(client, people["designer"], rid)
    assert row["result_summary"]["optical_mode"] == "final" and row["result_summary"]["optical_specs"] == spec
    verdict = _rows(results, "ug_optical_validation")[0]
    assert (verdict["Mode"], verdict["Specs_Source"]) == ("final", "tenant")
    assert row["approval_status"] == "none" and row["approval_version"] == 1

    check = await _validation(client, people["approver"], rid)
    assert check["summary"]["optical_mode"] == "final"
    assert check["approvable"] is True, check["summary"]["criticals"]

    # who may decide
    assert (await _decide(client, people["designer"], rid, "approve", 1)).status_code == 403   # no permission
    assert (await _decide(client, people["viewer"], rid, "approve", 1)).status_code == 403
    stale = await _decide(client, people["approver"], rid, "approve", 99)
    assert stale.status_code == 409
    _clean_error(stale)

    r = await _decide(client, people["approver"], rid, "approve", 1, note="checked against the datasheet")
    assert r.status_code == 200, r.text[:300]
    decided = _body(r)
    assert decided["approval_status"] == "approved" and decided["approval_version"] == 2
    assert decided["approval_hash"] == check["summary_hash"]
    row = await _run_row(client, people["designer"], rid)
    assert (row["approval_status"], row["approval_version"], row["approval_hash"]) == ("approved", 2, check["summary_hash"])
    assert row["approval_note"] == "checked against the datasheet" and row["approved_by"]
    await db_session.rollback()
    audits = (await db_session.execute(text(
        "SELECT action, new_data FROM infrastructure_audit_log WHERE asset_type = 'fttx_run' AND asset_id = :i "
        "ORDER BY timestamp"), {"i": rid})).all()
    assert [x.action for x in audits] == ["approve"] and audits[0].new_data["approval_hash"] == check["summary_hash"]

    # immutable
    assert (await _decide(client, people["approver"], rid, "approve", 2)).status_code == 409
    assert (await client.put(f"{PREFIX}/runs/{rid}/config", headers=people["designer"],
                             json={"config": UG})).status_code == 409
    up = await client.post(f"{PREFIX}/runs/{rid}/layers/road", headers=people["designer"],
                           json={"layer_key": "road", "geojson": ROADS, "original_filename": "road.geojson"})
    assert up.status_code == 409, up.status_code
    assert (await client.delete(f"{PREFIX}/runs/{rid}", headers=a)).status_code == 409
    assert (await _run_row(client, a, rid))["approval_status"] == "approved"


async def test_an_admin_cant_approve_their_own_run_and_reject_bumps_the_version(client, a, underground_on, queued,
                                                                             people, spec):
    rid, _results = await _designed(client, a, queued)
    own = await _decide(client, a, rid, "approve", 1)
    assert own.status_code == 403
    _clean_error(own)
    assert (await _decide(client, a, rid, "reject", 1)).status_code == 403
    r = await _decide(client, people["approver"], rid, "reject", 1, note="crossings need a survey first")
    assert r.status_code == 200, r.text[:300]
    row = await _run_row(client, a, rid)
    assert (row["approval_status"], row["approval_version"]) == ("rejected", 2)
    assert (await _decide(client, people["approver"], rid, "reject", 1)).status_code == 409       # stale now


async def test_without_specs_a_run_is_preliminary_and_cant_be_approved(client, a, db_session, underground_on, queued,
                                                                     people):
    await _retire_specs(db_session, people["tenant"])
    rid, results = await _designed(client, people["designer"], queued)
    assert (await _run_row(client, a, rid))["result_summary"]["optical_mode"] == "preliminary"
    assert _rows(results, "ug_optical_validation")[0]["Mode"] == "preliminary"
    assert (await _validation(client, people["approver"], rid))["approvable"] is False
    r = await _decide(client, people["approver"], rid, "approve", 1)
    assert r.status_code == 409 and "preliminary" in r.text
    assert (await _run_row(client, a, rid))["approval_status"] == "none"


# ── P7-S02: nothing the client sends approves ─────────────────────────────

async def test_approval_fields_in_a_request_body_change_nothing(client, a, underground_on, people):
    h = people["designer"]
    r = await client.post(f"{PREFIX}/runs", headers=h, json={"name": "mass", "config": UG,
                                                             "approval_status": "approved", "approval_version": 9})
    assert r.status_code in (201, 422), r.status_code
    if r.status_code == 201:
        row = _body(r)
        assert (row["approval_status"], row["approval_version"]) == ("none", 1)
    for key in ("approval_status", "approved_by", "approval_hash"):
        r = await client.post(f"{PREFIX}/runs", headers=h, json={"name": "mass", "config": {**UG, key: "approved"}})
        assert r.status_code == 400, (key, r.status_code)
    rid = await _run(client, h)
    await client.put(f"{PREFIX}/runs/{rid}/config", headers=h, json={"config": UG, "approval_status": "approved"})
    assert (await _run_row(client, h, rid))["approval_status"] == "none"
    r = await client.post(f"{PREFIX}/runs/{rid}/approve", headers=people["approver"],
                          json={"approval_version": 1, "optical_mode": "final"})
    assert r.status_code == 422


async def test_a_run_with_the_optical_trace_switched_off_cant_be_approved_as_final(client, a, underground_on, queued,
                                                                                  people, spec):
    rid, _results = await _designed(client, people["designer"], queued, optical_enabled=False)
    row = await _run_row(client, a, rid)
    assert row["result_summary"]["optical_mode"] != "final", row["result_summary"]
    assert (await _validation(client, people["approver"], rid))["approvable"] is False
    assert (await _decide(client, people["approver"], rid, "approve", 1)).status_code == 409
