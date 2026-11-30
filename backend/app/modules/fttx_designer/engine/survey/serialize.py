"""Store a read survey as the run's ``survey`` layer, and read it back.

Uploads are parsed once, at upload time, by ``read_survey``. Only the result
is stored, as a GeoJSON FeatureCollection of points in the existing
``fttx_design_run_layers`` table, so the raw XML is never kept or parsed
again. Reader issues (ignored external references, dropped placemarks) ride
along as the foreign member ``opsyn_survey_read_issues``.

Each point keeps its own lon/lat as properties as well. The worker
reprojects the layer into the run's metric CRS for placement and routing,
while connectivity lengths stay geodesic from the surveyed WGS84 positions.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping

from .kml_reader import MAX_DESCRIPTION_CHARS, MAX_NAME_CHARS, Placemark, ReadIssue, SurveyRead

READ_ISSUES_MEMBER = "opsyn_survey_read_issues"


def survey_to_geojson(read: SurveyRead) -> Dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [pm.lon, pm.lat]},
            "properties": {"placemark": pm.index, "name": pm.name, "description": pm.description,
                           "folders": " / ".join(pm.folders), "lon": pm.lon, "lat": pm.lat},
        } for pm in read.placemarks],
        READ_ISSUES_MEMBER: [vars(i) for i in read.issues],
    }


def survey_from_geojson(fc: Mapping[str, Any]) -> SurveyRead:
    placemarks: List[Placemark] = []
    for position, feature in enumerate(fc.get("features") or []):
        props = feature.get("properties") or {}
        lon, lat = props.get("lon"), props.get("lat")
        if lon is None or lat is None:
            lon, lat = (feature.get("geometry") or {}).get("coordinates", [None, None])[:2]
        placemarks.append(Placemark(
            index=int(props.get("placemark", position)),
            name=str(props.get("name") or "")[:MAX_NAME_CHARS],
            description=str(props.get("description") or "")[:MAX_DESCRIPTION_CHARS],
            folders=tuple(p for p in str(props.get("folders") or "").split(" / ") if p),
            lon=float(lon), lat=float(lat)))
    issues = [ReadIssue(**{k: i.get(k) for k in ("code", "severity", "message", "placemark")})
              for i in fc.get(READ_ISSUES_MEMBER) or [] if isinstance(i, Mapping)]
    return SurveyRead(placemarks, issues)
