# ============================================================
# OPSYN — tests/unit/test_ug_phase1_run.py
# Underground plan Phase 1, end to end without a database: a survey uploaded
# through POST .../survey (endpoint function, stub session) and a design run
# that uses it (the worker's three engine calls).
#
#   P1-E01/E11  surveyed chambers are existing structures at their surveyed
#               positions; survey links are existing ducts with their
#               connectivity; aerial is untouched (golden test, same suite)
#   §3.1        strict mode adds no civil infrastructure
#   §18.3       the BOQ buys proposed items only; reused ones are counted apart
#   P1-S        upload route: deployment and status gates, size cap, hostile
#               file, filename sanitising, nothing stored on refusal, survey
#               can't be written through the JSON layer route
# ============================================================
import datetime
import io
import math
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.modules.fttx_designer import router as fttx_router
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.pipeline import run_fttx_design
from app.modules.fttx_designer.engine.strategies.underground import DESIGN_ISSUE_CODES
from app.modules.fttx_designer.engine.survey import read_survey, survey_from_geojson, survey_to_geojson
from app.modules.fttx_designer.engine.survey.serialize import READ_ISSUES_MEMBER
from app.modules.fttx_designer.geojson_io import build_input_layers, layer_to_geojson, layer_to_rows
from app.modules.fttx_designer.router import LayerUploadIn, upload_layer, upload_survey
from app.modules.fttx_designer.underground_reports import validation_report
from tests.unit.test_engine_dense_grid_regression import HOMES, ROADS
from tests.unit.test_ug_phase1_survey import kml, kmz

# Five chambers 4 m north of grid street 1 (lat 6.611), 20 m apart from 15 m to 95 m: all inside the first
# block (avenues at 0 and 110 m), so on one corridor. Phase 2: a link across an avenue would cross a road.
LAT = 6.611 + 4 / 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(6.611))
# SIZE=MEDIUM on every chamber: verified sizes, so only the issue a test is about is reported (Phase 3)
SURVEY = [(f"HH-R01-L-00{k + 1}", "SIZE=MEDIUM " + ("WAYS=4 CONFIRMED" if k == 0 else ("NEXT_WAYS=2" if k == 2 else "")),
           (round(3.37 + (15 + k * 20) / M_PER_DEG_LON, 9), round(LAT, 9))) for k in range(5)]
GRID = {"coverage_pct": 100, "homepass_field_name": "customers", "deployment_type": "underground"}


def _design(extra=None, survey=SURVEY):
    fc = survey_to_geojson(read_survey(kml(survey)))
    layers, _crs = build_input_layers({"road": ROADS, "homepass": {"type": "FeatureCollection", "features": HOMES},
                                       "survey": fc})
    return run_fttx_design(config=config_from_dict({**GRID, **(extra or {})}), layers=layers)


@pytest.fixture(scope="module")
def assisted():
    return _design()


def _rows(result, key):
    return layer_to_rows(result.output_layers[key])


def test_surveyed_chambers_are_existing_and_stay_where_surveyed(assisted):
    existing = [r for r in _rows(assisted, "ug_handholes") if r["Status"] == "existing"]
    assert [r["HH_ID"] for r in existing] == [s[0] for s in SURVEY]
    stored = layer_to_geojson(assisted.output_layers["ug_handholes"])          # back in WGS84
    by_id = {f["properties"]["HH_ID"]: f["geometry"]["coordinates"] for f in stored["features"]}
    for name, _d, (lon, lat) in SURVEY:
        assert abs(by_id[name][0] - lon) < 1e-7 and abs(by_id[name][1] - lat) < 1e-7    # ~1 cm


def test_survey_links_are_existing_ducts_with_their_connectivity(assisted):
    survey = [r for r in _rows(assisted, "ug_duct_routes") if r["Status"] == "existing"]
    assert [(r["Start_Node"], r["End_Node"]) for r in survey] == [
        (SURVEY[k][0], SURVEY[k + 1][0]) for k in range(4)]
    assert [r["Number_of_Ways"] for r in survey] == [4, 4, 2, 2]
    assert [r["Connectivity"] for r in survey] == ["confirmed", "inferred", "inferred", "inferred"]
    assert {r["Capacity_Status"] for r in survey} == {"surveyed"}
    assert {r["Geometry_Confidence"] for r in survey} == {"corridor"}          # Phase 2: along the corridor
    assert all(abs(r["Length"] - 20.0) < 0.5 for r in survey)
    assert {r["Available"] for r in survey} == {4, 2}


def test_proposed_chambers_skip_surveyed_positions(assisted):
    rows = _rows(assisted, "ug_handholes")
    proposed = [r for r in rows if r["Status"] == "proposed"]
    # Phase 5 slice 2: proposed chambers host a device, join duct sections or split long ones; never one on a
    # surveyed chamber's position (a surveyed chamber with room hosts instead, plan §9.2)
    hosting = {r["Chamber"] for r in _rows(assisted, "ug_device_hosting") if r["Chamber_Status"] == "proposed"}
    assert hosting <= {r["HH_ID"] for r in proposed}
    assert {r["Remarks"] for r in proposed if r["HH_ID"] not in hosting} <= {"junction chamber", "pulling chamber"}
    surveyed = [f.geometry()._geom for f in assisted.output_layers["ug_handholes"].getFeatures()
                if f.attribute("Status") == "existing"]
    for f in assisted.output_layers["ug_handholes"].getFeatures():
        if f.attribute("Status") == "proposed":
            assert all(f.geometry()._geom.distance(s) > 0.5 for s in surveyed), f.attribute("HH_ID")


def test_boq_buys_only_proposed_and_counts_reuse_apart(assisted):
    civil = {r["street_name"].split(":")[0]: r["street_name"] for r in _rows(assisted, "boq") if r["level_type"] == "UNDERGROUND"}
    proposed = sum(1 for r in _rows(assisted, "ug_handholes") if r["Status"] == "proposed")
    assert civil["Proposed Handholes"] == f"Proposed Handholes: {proposed} no."
    assert civil["Existing Chambers Reused"] == "Existing Chambers Reused: 5 no."
    reused_m = sum(r["Length"] for r in _rows(assisted, "ug_duct_routes") if r["Status"] == "existing")
    assert civil["Existing Duct Reused"] == f"Existing Duct Reused: {round(reused_m, 2)} m"


def test_strict_mode_uses_the_survey_only():
    strict = _design({"ug_routing_mode": "strict"})
    rows = _rows(strict, "ug_handholes")
    assert {r["Status"] for r in rows} == {"existing"} and len(rows) == 5
    assert {r["Status"] for r in _rows(strict, "ug_duct_routes")} == {"existing"}


def test_survey_issues_reach_the_run():
    result = _design(survey=[SURVEY[0], SURVEY[1], SURVEY[3], SURVEY[4]])          # 003 missing
    issues = [r for r in _rows(result, "ug_survey_issues") if r["Code"] not in DESIGN_ISSUE_CODES]
    assert [(r["Severity"], r["Code"]) for r in issues] == [("warning", "MISSING_SEQUENCE")]
    findings = [r["message"] for r in _rows(result, "validation_results")]
    assert any("SURVEY MISSING_SEQUENCE" in m for m in findings)

    layers = {"ug_survey_issues": layer_to_geojson(result.output_layers["ug_survey_issues"])}
    headers, rows = validation_report(layers, None)
    gap = next(dict(zip(headers, row)) for row in rows if row[2] == "MISSING_SEQUENCE")
    assert (gap["Longitude"], gap["Latitude"]) == pytest.approx(SURVEY[1][2], abs=1e-7)


def test_serialised_survey_round_trips():
    read = read_survey(kml(SURVEY, extra="<NetworkLink><Link><href>http://x/</href></Link></NetworkLink>"))
    fc = survey_to_geojson(read)
    assert fc[READ_ISSUES_MEMBER][0]["code"] == "IGNORED_EXTERNAL_REFERENCE"
    back = survey_from_geojson(fc)
    assert [vars(p) for p in back.placemarks] == [vars(p) for p in read.placemarks]
    assert [vars(i) for i in back.issues] == [vars(i) for i in read.issues]


# ── Upload route ───────────────────────────────────────────────────────────

NOW = datetime.datetime(2026, 11, 27, tzinfo=datetime.timezone.utc)
TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")
CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())


def _run(status="layers_pending", config=None):
    return SimpleNamespace(id=uuid.uuid4(), tenant_id=TENANT, name="s", status=status,
                           config=dict(config if config is not None else {"deployment_type": "underground"}))


class _Session:
    def __init__(self, run, keys=("road", "homepass")):
        self.run, self.keys, self.added, self.commits = run, list(keys), [], 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        keys = self.keys
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalars=lambda: SimpleNamespace(all=lambda: keys))

    def add(self, obj):
        obj.id, obj.uploaded_at = uuid.uuid4(), NOW
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


def _file(data: bytes, name="survey.kml"):
    return UploadFile(file=io.BytesIO(data), filename=name)


@pytest.mark.asyncio
async def test_upload_stores_parsed_placemarks_and_previews_the_survey():
    run = _run()
    session = _Session(run)
    out = await upload_survey(run.id, _file(kmz({"doc.kml": kml(SURVEY)}), "../../etc/Survey R01.kmz"), session, CALLER)
    assert (out.chambers, out.segments, out.issues) == (5, 4, [])
    stored = session.added[0]
    assert stored.layer_key == "survey" and stored.tenant_id == TENANT and stored.feature_count == 5
    assert stored.original_filename == "Survey R01.kmz"                     # no directories kept
    assert b"<kml" not in str(stored.geojson).encode()                      # parsed result only, never raw XML
    assert run.status == "ready" and session.commits == 1


@pytest.mark.asyncio
async def test_upload_reports_survey_issues():
    run = _run()
    out = await upload_survey(run.id, _file(kml([SURVEY[0], ("HH-R01-L-00l", "", SURVEY[1][2])])), _Session(run), CALLER)
    assert [(i.code, i.severity) for i in out.issues] == [("INVALID_NAMING", "critical")]


@pytest.mark.asyncio
@pytest.mark.parametrize("run, code", [
    (_run(config={"deployment_type": "aerial"}), 409),
    (_run(config={}), 409),
    (_run(status="running"), 409),
])
async def test_upload_gates(run, code):
    session = _Session(run)
    with pytest.raises(HTTPException) as exc:
        await upload_survey(run.id, _file(kml(SURVEY)), session, CALLER)
    assert exc.value.status_code == code and session.added == [] and session.commits == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [
    b"%PDF-1.4 not a survey",
    b'<?xml version="1.0"?><!DOCTYPE k [<!ENTITY x SYSTEM "file:///etc/passwd">]><kml>&x;</kml>',
    kmz({"doc.kml": kml(SURVEY), "../escape.kml": b"x"}),
])
async def test_hostile_files_are_refused_and_nothing_is_stored(data):
    run = _run()
    session = _Session(run)
    with pytest.raises(HTTPException) as exc:
        await upload_survey(run.id, _file(data), session, CALLER)
    assert exc.value.status_code == 400 and session.added == [] and session.commits == 0


@pytest.mark.asyncio
async def test_oversized_upload_is_refused_before_parsing(monkeypatch):
    monkeypatch.setattr(fttx_router, "_SURVEY_MAX_BYTES", 100)
    monkeypatch.setattr(fttx_router, "read_survey", lambda *a, **k: pytest.fail("parsed an oversized file"))
    run = _run()
    with pytest.raises(HTTPException) as exc:
        await upload_survey(run.id, _file(kml(SURVEY)), _Session(run), CALLER)
    assert exc.value.status_code == 413


@pytest.mark.asyncio
async def test_the_json_layer_route_cannot_write_a_survey():
    run = _run()
    body = LayerUploadIn(layer_key="survey", geojson=survey_to_geojson(read_survey(kml(SURVEY))))
    with pytest.raises(HTTPException) as exc:
        await upload_layer(run.id, "survey", body, _Session(run), CALLER)
    assert exc.value.status_code == 400
