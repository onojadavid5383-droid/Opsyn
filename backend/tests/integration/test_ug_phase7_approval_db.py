# ============================================================
# OPSYN — tests/integration/test_ug_phase7_approval_db.py
# Underground plan Phase 7, slice 2, against PostGIS (migration 0147):
#   specs     the tenant's optical spec: save -> active (the previous one retired), load as engine OpticalSpecs,
#             tenant-scoped, retire -> none; bodies refuse bad values and unknown fields
#   P7-E07    a different user approves a completed final run with no criticals -> approved, hash, version bump,
#             audit row; an approved run can't be deleted
#   P7-S01    self-approval 403 (whatever the role); stale version 409; criticals 409 naming them; already
#             approved 409; a run that isn't completed 409
#   P7-S02    preliminary optical results can't be approved; the decision body carries no validation mode
#   P7-S03    approve and reject write an audit row with the validation summary hash
# ============================================================
import os
import types
import uuid

import pytest
import pytest_asyncio
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.modules.fttx_designer import approval, optical_store
from app.modules.fttx_designer.engine.optical_specs import OpticalSpecs
from app.modules.fttx_designer.models import FttxDesignRun, FttxDesignRunOutput

DB_URL = os.environ.get("NETWORK_GIS_DB_URL")
pytestmark = [
    pytest.mark.skipif(not DB_URL, reason="NETWORK_GIS_DB_URL not set"),
    pytest.mark.asyncio(loop_scope="module"),
]

TENANT_A = uuid.UUID("00000000-0000-0000-0000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-0000-0000-0000000007b0")
TAG = uuid.uuid4().hex[:6].upper()
SPEC = dict(name="Datasheet set", olt_launch_power_dbm=4.5, optical_budget_class="C+", atten_1310_db_per_km=0.35,
            atten_1490_db_per_km=0.25, splice_loss_db=0.05, connector_loss_db=0.3, engineering_margin_db=2.0,
            splitter_1x2_db=3.6, splitter_1x8_db=10.5, splitter_1x9_cascade_db=2.1, splitter_1x9_local_db=16.3)


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def db():
    engine = create_async_engine(DB_URL)
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        await session.execute(text("INSERT INTO tenants (id, name, slug) VALUES (:b, 'UG P7 B', 'ug-p7-b') "
                                   "ON CONFLICT (id) DO NOTHING"), {"b": TENANT_B})
        await session.execute(text("DELETE FROM fttx_optical_specs WHERE tenant_id IN (:a, :b)"),
                              {"a": TENANT_A, "b": TENANT_B})
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="module", scope="module")
async def users(db):
    ids = (await db.execute(text("SELECT id FROM users WHERE tenant_id = :t ORDER BY id LIMIT 2"),
                            {"t": TENANT_A})).scalars().all()
    if len(ids) < 2:
        pytest.skip("the test database has fewer than two users in tenant A")
    return [types.SimpleNamespace(id=i, username=f"u{n}", staff_profile=None) for n, i in enumerate(ids)]


def spec(code, **kw):
    return optical_store.OpticalSpecIn(code=f"{code}-{TAG}", **{**SPEC, **kw})


async def make_run(db, creator, *, status="completed", optical_mode="final", issues=(), findings=(), failed=0):
    run = FttxDesignRun(id=uuid.uuid4(), tenant_id=TENANT_A, name=f"P7 {TAG}", status=status, config={},
                        created_by=creator.id,
                        result_summary={"optical_mode": optical_mode,
                                        "optical": {"total_customers": 10, "failed_customers": failed,
                                                    "invalid_customers": 0}})
    db.add(run)
    await db.flush()
    layers = {"ug_survey_issues": {"type": "FeatureCollection", "features": [
                  {"type": "Feature", "geometry": None, "properties": {"Severity": sev, "Code": code, "Message": msg}}
                  for sev, code, msg in issues]},
              "validation_results": {"type": "FeatureCollection", "features": [
                  {"type": "Feature", "geometry": None, "properties": {"severity": sev, "category": cat, "message": msg}}
                  for sev, cat, msg in findings]}}
    db.add(FttxDesignRunOutput(id=uuid.uuid4(), run_id=run.id, tenant_id=TENANT_A, output_layers=layers))
    await db.flush()
    return run


# ── optical specs ──────────────────────────────────────────────────────────────────────────────


async def test_saving_a_spec_makes_it_active_and_retires_the_previous(db):
    caller = types.SimpleNamespace(id=None, username="p7", staff_profile=None)
    first = await optical_store.save_spec(db, TENANT_A, caller, spec("OS1"))
    second = await optical_store.save_spec(db, TENANT_A, caller, spec("OS2", olt_launch_power_dbm=6.0))
    listed = await optical_store.list_specs(db, TENANT_A)
    assert listed["mode"] == "final" and listed["active"]["code"] == second["code"]
    assert {s["code"]: s["is_active"] for s in listed["specs"]}[first["code"]] is False
    loaded = await optical_store.load_optical_specs(db, TENANT_A)
    assert isinstance(loaded, OpticalSpecs) and loaded.source == second["code"]
    assert loaded.values["olt_launch_power_dbm"] == 6.0
    assert loaded.values["optical_splitter_library"]["1x9"]["roles"] == {"cascade": 2.1, "local": 16.3}
    assert await optical_store.load_optical_specs(db, TENANT_B) is None          # tenant-scoped
    actions = (await db.execute(text(
        "SELECT action FROM infrastructure_audit_log WHERE tenant_id = :t AND asset_type = 'fttx_optical_spec' "
        "AND asset_key LIKE :k ORDER BY timestamp"), {"t": TENANT_A, "k": f"%-{TAG}"})).scalars().all()
    assert actions[-2:] == ["create", "create"]


async def test_retiring_the_spec_makes_runs_preliminary_again(db):
    caller = types.SimpleNamespace(id=None, username="p7", staff_profile=None)
    await optical_store.save_spec(db, TENANT_A, caller, spec("OS3"))
    await optical_store.retire_active(db, TENANT_A, caller)
    assert await optical_store.load_optical_specs(db, TENANT_A) is None
    assert (await optical_store.list_specs(db, TENANT_A))["mode"] == "preliminary"
    with pytest.raises(HTTPException) as exc:
        await optical_store.retire_active(db, TENANT_A, caller)
    assert exc.value.status_code == 404


@pytest.mark.parametrize("bad", [dict(olt_launch_power_dbm=float("nan")), dict(olt_launch_power_dbm=30),
                                 dict(optical_budget_class="Z"), dict(splice_loss_db=-0.1),
                                 dict(engineering_margin_db=11), dict(approved=True), dict(tenant_id=str(TENANT_B))])
def test_bad_spec_bodies_are_refused(bad):
    with pytest.raises(ValidationError):
        optical_store.OpticalSpecIn(code="X", **{**SPEC, **bad})


# ── approval ───────────────────────────────────────────────────────────────────────────────────


def decision(version=1, **kw):
    return approval.DecisionIn(approval_version=version, **kw)


async def test_p7_e07_another_user_approves_a_clean_final_run(db, users):
    designer, approver = users
    run = await make_run(db, designer)
    result = await approval.decide(db, run, approver, "approve", decision(note="checked"))
    assert result["approval_status"] == "approved" and result["approval_version"] == 2
    stored = (await db.execute(select(FttxDesignRun).where(FttxDesignRun.id == run.id))).scalar_one()
    assert stored.approved_by == approver.id and stored.approval_hash == result["approval_hash"]
    assert len(stored.approval_hash) == 64
    audit = (await db.execute(text(
        "SELECT action, new_data->>'approval_hash' FROM infrastructure_audit_log WHERE tenant_id = :t "
        "AND asset_type = 'fttx_run' AND asset_id = :i ORDER BY timestamp"), {"t": TENANT_A, "i": run.id})).all()
    assert [tuple(r) for r in audit] == [("approve", result["approval_hash"])]           # P7-S03
    with pytest.raises(HTTPException) as again:
        await approval.decide(db, run, approver, "approve", decision(2))
    assert again.value.status_code == 409


async def test_an_approved_run_cant_be_deleted(db, users):
    from app.modules.fttx_designer.router import delete_run
    designer, approver = users
    run = await make_run(db, designer)
    await approval.decide(db, run, approver, "approve", decision())
    with pytest.raises(HTTPException) as exc:
        await delete_run(run.id, db, types.SimpleNamespace(id=designer.id, tenant_id=TENANT_A))
    assert exc.value.status_code == 409


async def test_p7_s01_self_approval_is_forbidden(db, users):
    designer, _ = users
    run = await make_run(db, designer)
    for action in ("approve", "reject"):
        with pytest.raises(HTTPException) as exc:
            await approval.decide(db, run, designer, action, decision())
        assert exc.value.status_code == 403


async def test_p7_s01_a_stale_version_is_refused(db, users):
    designer, approver = users
    run = await make_run(db, designer)
    await approval.decide(db, run, approver, "reject", decision(note="fix the crossings"))
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision(1))                 # reviewed before the reject
    assert exc.value.status_code == 409 and "version" in str(exc.value.detail)


async def test_p7_s01_criticals_block_approval_and_are_named(db, users):
    designer, approver = users
    run = await make_run(db, designer, issues=[("critical", "DROP_ROAD_CROSSING", "Drop F1 -> C9 crosses a road"),
                                                ("warning", "CAPACITY_ASSUMED", "fine")],
                         findings=[("ERROR", "B2B_ROUTING_FAILED", "hop X failed")])
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision())
    assert exc.value.status_code == 409
    named = exc.value.detail["criticals"]
    assert any("DROP_ROAD_CROSSING" in c for c in named) and any("B2B_ROUTING_FAILED" in c for c in named)
    assert not any("CAPACITY_ASSUMED" in c for c in named)
    rejected = await approval.decide(db, run, approver, "reject", decision(note="criticals"))
    assert rejected["approval_status"] == "rejected"                                    # rejecting is always possible


async def test_optical_failures_are_criticals_too(db, users):
    designer, approver = users
    run = await make_run(db, designer, failed=3)
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision())
    assert any(c.startswith("OPTICAL") for c in exc.value.detail["criticals"])


async def test_p7_s02_preliminary_results_cant_be_approved(db, users):
    designer, approver = users
    run = await make_run(db, designer, optical_mode="preliminary")
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision())
    assert exc.value.status_code == 409 and "preliminary" in exc.value.detail["message"]


@pytest.mark.parametrize("extra", [{"validation_mode": "final"}, {"approval_status": "approved"},
                                   {"criticals": []}, {"approved_by": str(uuid.uuid4())}])
def test_p7_s02_the_decision_body_carries_nothing_else(extra):
    with pytest.raises(ValidationError):
        approval.DecisionIn(approval_version=1, **extra)


async def test_only_a_completed_run_can_be_decided(db, users):
    designer, approver = users
    run = await make_run(db, designer, status="ready")
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision())
    assert exc.value.status_code == 409


def test_the_summary_hash_is_deterministic():
    s = {"run_id": "r", "output_id": "o", "optical_mode": "final", "optical": {"a": 1}, "criticals": ["x", "y"]}
    assert approval.summary_hash(s) == approval.summary_hash(dict(reversed(list(s.items()))))


async def test_core_plan_faults_in_the_optical_verdict_block_approval(db, users):
    designer, approver = users
    run = await make_run(db, designer)
    output = (await db.execute(select(FttxDesignRunOutput).where(FttxDesignRunOutput.run_id == run.id))).scalar_one()
    output.optical_loss_summary = {"validation": {"structure_findings": [
        {"severity": "critical", "code": "CORE_DUPLICATE", "message": "C1: core Blue-2 is given twice"},
        {"severity": "warning", "code": "NO_SPARE_CORES", "message": "C1: none spare"}]}}
    await db.flush()
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, run, approver, "approve", decision())
    named = exc.value.detail["criticals"]
    assert any("CORE_DUPLICATE" in c for c in named) and not any("NO_SPARE_CORES" in c for c in named)


async def test_the_decision_locks_the_run_row(db, users):
    # P9-S05: the version check runs under SELECT ... FOR UPDATE, so a concurrent second decision waits and then
    # sees the bumped version. Simulated here: a stale in-memory copy can't win over the stored version.
    designer, approver = users
    run = await make_run(db, designer)
    stale = types.SimpleNamespace(id=run.id, tenant_id=run.tenant_id)          # what a second request loaded
    await approval.decide(db, run, approver, "reject", decision(1, note="first"))
    with pytest.raises(HTTPException) as exc:
        await approval.decide(db, stale, approver, "approve", decision(1))
    assert exc.value.status_code == 409 and "version" in str(exc.value.detail)
