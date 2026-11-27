"""Server-only FTTx config fields (S1, underground_aerial_integration_analysis.md §6).

``occupancy_gpkg_path`` names a file the worker opens with ``sqlite3.connect``
and writes duct rows into, for underground/drainage/hybrid runs. A run config
comes from an API caller, so a caller-supplied path must be refused on every
path that builds a config: run create, config update, rerun, a design's engine
settings, auto design, and the worker itself (a config stored before this
check fails the run instead of opening the file). An empty value is what a
client sends for "unset" and stays allowed.
"""
import datetime
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.design.auto_design import run_config
from app.modules.design.service import _validate_engine_config
from app.modules.fttx_designer.config_io import (
    SERVER_ONLY_FIELDS,
    InvalidFttxConfigError,
    config_from_dict,
)
from app.modules.fttx_designer.router import (
    RunCreate,
    RunRerunIn,
    create_run,
    rerun_failed_run,
    update_run_config,
)

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
NOW = datetime.datetime(2026, 11, 27, tzinfo=datetime.timezone.utc)
CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())

HOSTILE_PATHS = ["/app/app/main.gpkg", "../../etc/cron.d/x", "C:\\Windows\\x.gpkg", "file:///tmp/x", " "]


class _Session:
    """Records writes; a refused request must leave it untouched."""

    def __init__(self, run=None, layers=()):
        self.run, self.layers, self.added, self.commits = run, list(layers), [], 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        layers = self.layers
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: layers),
                               scalar_one_or_none=lambda: None)

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        return None

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


def _run(status="ready", config=None):
    return SimpleNamespace(
        id=uuid.uuid4(), tenant_id=TENANT, name="S1 check", status=status, config=dict(config or {}),
        progress_pct=0, progress_message=None, error_message=None, celery_task_id=None,
        result_summary=None, created_by=None, created_at=NOW, updated_at=NOW,
        started_at=None, completed_at=None)


# ── The shared config builder ───────────────────────────────────────────────

def test_occupancy_path_is_server_only():
    assert "occupancy_gpkg_path" in SERVER_ONLY_FIELDS


@pytest.mark.parametrize("path", HOSTILE_PATHS)
def test_a_supplied_path_is_refused_and_no_file_appears(path, tmp_path):
    with pytest.raises(InvalidFttxConfigError, match="managed by the server"):
        config_from_dict({"deployment_type": "underground", "occupancy_gpkg_path": path})
    target = tmp_path / "ledger.gpkg"
    with pytest.raises(InvalidFttxConfigError):
        config_from_dict({"deployment_type": "underground", "occupancy_gpkg_path": str(target)})
    assert not target.exists()


@pytest.mark.parametrize("unset", [None, ""])
def test_an_empty_value_means_unset(unset):
    config = config_from_dict({"occupancy_gpkg_path": unset, "occupancy_enabled": True})
    assert config.occupancy_gpkg_path is None


def test_other_fields_still_validate_as_before():
    assert config_from_dict({"deployment_type": "underground"}).deployment_type.value == "underground"
    with pytest.raises(InvalidFttxConfigError, match="Unknown FTTXConfig field"):
        config_from_dict({"not_a_field": 1})


# ── Every entry point refuses it ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_run_refuses_it_and_writes_nothing():
    session = _Session()
    with pytest.raises(HTTPException) as exc:
        await create_run(RunCreate(config={"occupancy_gpkg_path": "/tmp/x.gpkg"}), session, CALLER)
    assert exc.value.status_code == 400
    assert session.added == [] and session.commits == 0


@pytest.mark.asyncio
async def test_config_update_refuses_it_and_keeps_the_saved_config():
    run = _run(config={"coverage_pct": 90})
    session = _Session(run)
    with pytest.raises(HTTPException) as exc:
        await update_run_config(run.id, RunCreate(config={"occupancy_gpkg_path": "/tmp/x.gpkg"}), session, CALLER)
    assert exc.value.status_code == 400
    assert run.config == {"coverage_pct": 90} and session.commits == 0


@pytest.mark.asyncio
async def test_rerun_of_a_run_stored_with_a_path_is_refused():
    layers = [SimpleNamespace(layer_key=k, original_filename=None, feature_count=0, geojson={})
              for k in ("road", "homepass", "pole")]
    source = _run(status="failed", config={"occupancy_gpkg_path": "/tmp/x.gpkg"})
    session = _Session(source, layers)
    with pytest.raises(HTTPException) as exc:
        await rerun_failed_run(source.id, RunRerunIn(), session, CALLER)
    assert exc.value.status_code == 422
    assert session.added == [] and session.commits == 0


def test_design_engine_settings_refuse_it():
    with pytest.raises(HTTPException) as exc:
        _validate_engine_config({"occupancy_gpkg_path": "/tmp/x.gpkg"})
    assert exc.value.status_code == 422


def test_auto_design_refuses_it():
    with pytest.raises(HTTPException) as exc:
        run_config({"occupancy_gpkg_path": "/tmp/x.gpkg"})
    assert exc.value.status_code == 422
