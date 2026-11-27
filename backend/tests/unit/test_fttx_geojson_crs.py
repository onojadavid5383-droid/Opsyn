"""Uploaded FTTx layers honour a declared GeoJSON CRS.

Regression for run 594da6f2: its pickup layer was a QGIS export declaring
``urn:ogc:def:crs:EPSG::32631`` (UTM metres) while the reader assumed WGS84,
so the pickup point became (inf, inf) and the feeder cables had no geometry.
"""
import datetime
import math
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.fttx_designer.geojson_io import GeoJsonLayerError, build_input_layers, to_wgs84
from app.modules.fttx_designer.router import LayerUploadIn, upload_layer

UTM31N = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32631"}}
CRS84 = {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}
PICKUP_UTM = [530580.7535490331, 729349.9814857632]       # the saved run's pickup point


def fc(coords_list, geom_type="Point", crs=None):
    out = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": geom_type, "coordinates": c}, "properties": {"fid": i}}
        for i, c in enumerate(coords_list)]}
    if crs:
        out["crs"] = crs
    return out


def test_declared_utm_layer_is_reprojected_to_longitude_latitude():
    out = to_wgs84(fc([PICKUP_UTM], crs=UTM31N), "Pickup")
    lon, lat = out["features"][0]["geometry"]["coordinates"]
    assert 3.27 < lon < 3.28 and 6.59 < lat < 6.60      # Lagos, next to the run's roads
    assert "crs" not in out
    assert out["features"][0]["properties"] == {"fid": 0}


def test_crs84_and_undeclared_wgs84_layers_pass_through_unchanged():
    point = [3.276666, 6.594172, 0]
    assert to_wgs84(fc([point], crs=CRS84))["features"][0]["geometry"]["coordinates"] == point
    assert to_wgs84(fc([point]))["features"][0]["geometry"]["coordinates"] == point


def test_projected_coordinates_without_a_declared_crs_are_refused():
    with pytest.raises(GeoJsonLayerError, match="not a valid longitude/latitude.*Declare the file's coordinate system"):
        to_wgs84(fc([PICKUP_UTM]), "Pickup")


def test_unknown_or_empty_crs_is_refused():
    with pytest.raises(GeoJsonLayerError, match="unknown coordinate system"):
        to_wgs84(fc([[3.2, 6.5]], crs={"type": "name", "properties": {"name": "EPSG:not-a-code"}}))
    with pytest.raises(GeoJsonLayerError, match="names no coordinate system"):
        to_wgs84(fc([[3.2, 6.5]], crs={"type": "name", "properties": {}}))


def test_engine_reads_a_stored_utm_pickup_at_its_real_position():
    road = fc([[[3.2751651, 6.5931314], [3.2750932, 6.5924631]]], "LineString", crs=CRS84)
    layers, target = build_input_layers({"road": road, "pickup": fc([PICKUP_UTM], crs=UTM31N)})
    assert target.authid() == "EPSG:32631"
    point = next(layers["pickup"].getFeatures()).geometry().asPoint()
    assert math.isfinite(point.x()) and math.isfinite(point.y())
    assert point.x() == pytest.approx(PICKUP_UTM[0], abs=0.01)
    assert point.y() == pytest.approx(PICKUP_UTM[1], abs=0.01)


# ── Upload endpoint ────────────────────────────────────────────────────────

TENANT = uuid.UUID("00000000-0000-0000-0000-00000000000a")


class _Result:
    def __init__(self, row=None, rows=()):
        self._row, self._rows = row, list(rows)

    def scalar_one_or_none(self):
        return self._row

    def scalars(self):
        return SimpleNamespace(all=lambda: self._rows)


class _Session:
    def __init__(self, run):
        self.run, self.added, self.calls = run, [], 0

    async def get(self, _model, _pk):
        return self.run

    async def execute(self, _statement):
        self.calls += 1
        return _Result(None) if self.calls == 1 else _Result(rows=["road", "homepass"])

    def add(self, obj):
        obj.id = uuid.uuid4()
        obj.uploaded_at = datetime.datetime.now(datetime.timezone.utc)
        self.added.append(obj)

    async def commit(self):
        pass

    async def refresh(self, _obj):
        pass


def _run():
    return SimpleNamespace(id=uuid.uuid4(), tenant_id=TENANT, status="layers_pending", config={})


CALLER = SimpleNamespace(tenant_id=TENANT, id=uuid.uuid4())


@pytest.mark.asyncio
async def test_upload_stores_a_declared_utm_layer_as_wgs84():
    run = _run()
    session = _Session(run)
    body = LayerUploadIn(layer_key="pickup", original_filename="G_pick.geojson", geojson=fc([PICKUP_UTM], crs=UTM31N))
    out = await upload_layer(run.id, "pickup", body, session, CALLER)
    stored = session.added[0].geojson
    lon, lat = stored["features"][0]["geometry"]["coordinates"]
    assert 3.27 < lon < 3.28 and 6.59 < lat < 6.60 and "crs" not in stored
    assert out.feature_count == 1


@pytest.mark.asyncio
async def test_upload_refuses_metre_coordinates_without_a_crs():
    run = _run()
    session = _Session(run)
    body = LayerUploadIn(layer_key="pickup", original_filename="bad.geojson", geojson=fc([PICKUP_UTM]))
    with pytest.raises(HTTPException) as exc:
        await upload_layer(run.id, "pickup", body, session, CALLER)
    assert exc.value.status_code == 400 and "Pickup" in exc.value.detail
    assert session.added == []
