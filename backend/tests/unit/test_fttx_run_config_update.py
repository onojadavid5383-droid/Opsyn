"""FTTx run config API: omitted fields persist and the homepass count field
must be a usable numeric field of the current upload (design-consistency fix,
part 2). Calls the endpoint functions directly with a stub session."""
import datetime
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.modules.fttx_designer import router as fttx_router
from app.modules.fttx_designer.homepass_field import (
    classify_value,
    homepass_field_problem,
    property_stats,
)
from app.modules.fttx_designer.router import RunCreate, execute_run, update_run_config

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
OTHER_TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000b")
NOW = datetime.datetime(2026, 11, 7, tzinfo=datetime.timezone.utc)

METADATA = {
    "project_code": "AAA-01", "region": "South West", "state": "Lagos",
    "country": "Nigeria", "coverage_pct": 90, "b2b_routing_mode": "pole_to_pole",
}


def _features(values, key="Name"):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": None,
         "properties": {"id": index, **({} if value is _ABSENT else {key: value})}}
        for index, value in enumerate(values)]}


_ABSENT = object()


def _run(status="ready", name="Kokona Estate", config=None, tenant=TENANT):
    return SimpleNamespace(
        id=uuid.uuid4(), tenant_id=tenant, name=name, status=status,
        config=dict(config if config is not None else METADATA),
        progress_pct=0, progress_message=None, error_message=None, celery_task_id=None,
        result_summary=None, created_by=None, created_at=NOW, updated_at=NOW,
        started_at=None, completed_at=None)


class _Result:
    def __init__(self, row):
        self._row = row

    def scalar_one_or_none(self):
        return self._row


class _Session:
    def __init__(self, run, homepass=None):
        self.run, self.homepass, self.commits = run, homepass, 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        return _Result(self.homepass)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


def _homepass(values, key="Name"):
    return SimpleNamespace(layer_key="homepass", geojson=_features(values, key))


CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())


# ── Omitted name ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_saving_only_config_preserves_name_and_metadata():
    run = _run()
    session = _Session(run, _homepass([3, 5]))
    body = RunCreate.model_validate({"config": {**run.config, "homepass_field_name": "Name"}})
    out = await update_run_config(run.id, body, session, CALLER)
    assert out.name == "Kokona Estate"
    assert {k: out.config[k] for k in METADATA} == METADATA
    assert out.config["homepass_field_name"] == "Name"


@pytest.mark.asyncio
@pytest.mark.parametrize("new_name, expected", [("Phase 2", "Phase 2"), (None, None)])
async def test_explicit_rename_or_clear_still_works(new_name, expected):
    run = _run()
    body = RunCreate.model_validate({"name": new_name, "config": run.config})
    out = await update_run_config(run.id, body, _Session(run), CALLER)
    assert out.name == expected


@pytest.mark.asyncio
async def test_status_gate_and_tenant_isolation_are_unchanged():
    queued = _run(status="queued")
    with pytest.raises(HTTPException) as exc:
        await update_run_config(queued.id, RunCreate(config={}), _Session(queued), CALLER)
    assert exc.value.status_code == 409
    foreign = _run(tenant=OTHER_TENANT)
    with pytest.raises(HTTPException) as exc:
        await update_run_config(foreign.id, RunCreate(config={}), _Session(foreign), CALLER)
    assert exc.value.status_code == 404


# ── Homepass count field validation ─────────────────────────────────────────

@pytest.mark.parametrize("value, kind", [
    (3, "numeric"), (2.0, "numeric"), ("4", "numeric"), (" 7 ", "numeric"),
    (0, "zero"), ("0", "zero"), (None, "missing"), ("", "missing"),
    ("Block A", "invalid"), (True, "invalid"), (-2, "invalid"), ("nan", "invalid"),
])
def test_values_are_classified_like_the_engine_reads_them(value, kind):
    assert classify_value(value) == kind


def test_mixed_data_is_counted_not_hidden():
    stats = property_stats(_features([4, "2", 0, None, "x", _ABSENT]))
    assert stats["Name"] == {"numeric": 2, "zero": 1, "missing": 2, "invalid": 1}


def test_text_only_and_absent_fields_are_rejected_but_zero_demand_is_allowed():
    assert "no numeric" in homepass_field_problem(_features(["Block A", "Block B"], "label"), "label")
    assert "not on the uploaded" in homepass_field_problem(_features([1, 2]), "units")
    assert homepass_field_problem(_features([0, 0]), "Name") is None
    assert homepass_field_problem(_features([1, 2]), None) is None   # engine default "Name"


@pytest.mark.asyncio
async def test_choosing_a_text_only_field_is_refused():
    run = _run()
    session = _Session(run, _homepass(["Block A", "Block B"], key="label"))
    body = RunCreate.model_validate({"config": {**run.config, "homepass_field_name": "label"}})
    with pytest.raises(HTTPException) as exc:
        await update_run_config(run.id, body, session, CALLER)
    assert exc.value.status_code == 400
    assert session.commits == 0 and "homepass_field_name" not in run.config


@pytest.mark.asyncio
async def test_execution_is_refused_when_the_saved_field_left_with_a_replaced_layer():
    run = _run(config={**METADATA, "homepass_field_name": "units"})
    session = _Session(run, _homepass([3, 4], key="customers"))   # replacement lacks "units"
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        with pytest.raises(HTTPException) as exc:
            await execute_run(run.id, session, CALLER)
    assert exc.value.status_code == 409 and "units" in exc.value.detail
    assert run.status == "ready" and not queue.called


@pytest.mark.asyncio
async def test_execution_proceeds_with_a_valid_numeric_string_field():
    run = _run(config={**METADATA, "homepass_field_name": "units"})
    session = _Session(run, _homepass(["3", "4"], key="units"))
    with patch.object(fttx_router.run_fttx_design_task, "apply_async") as queue:
        out = await execute_run(run.id, session, CALLER)
    assert out.status == "queued" and queue.called
