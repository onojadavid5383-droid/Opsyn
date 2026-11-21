"""Serialize the design's geographic layers as a Google Earth KMZ."""

from collections.abc import Iterable
from io import BytesIO
import json
import re
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


def _text(parent: ET.Element, tag: str, value: Any) -> None:
    # Uploaded feature properties can contain characters forbidden by XML 1.0.
    ET.SubElement(parent, tag).text = _xml_value(value)


def _xml_value(value: Any) -> str:
    return re.sub(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(value))


def _coordinates(positions: Iterable[list[float]]) -> str:
    return " ".join(",".join(map(str, position[:3])) for position in positions)


def _geometry(parent: ET.Element, geometry: dict[str, Any]) -> None:
    kind = geometry["type"]
    if kind == "GeometryCollection":
        container = ET.SubElement(parent, "MultiGeometry")
        for part in geometry["geometries"]:
            _geometry(container, part)
        return

    coordinates = geometry["coordinates"]
    if kind.startswith("Multi"):
        container = ET.SubElement(parent, "MultiGeometry")
        for part in coordinates:
            _geometry(container, {"type": kind[5:], "coordinates": part})
    elif kind == "Polygon":
        polygon = ET.SubElement(parent, kind)
        for index, ring in enumerate(coordinates):
            boundary = ET.SubElement(polygon, "innerBoundaryIs" if index else "outerBoundaryIs")
            _text(ET.SubElement(boundary, "LinearRing"), "coordinates", _coordinates(ring))
    elif kind in {"Point", "LineString"}:
        _text(ET.SubElement(parent, kind), "coordinates",
              _coordinates([coordinates] if kind == "Point" else coordinates))
    else:
        raise ValueError(f"Unsupported GeoJSON geometry: {kind}")


def design_kmz(name: str, layers: dict[str, list[dict[str, Any]]]) -> bytes:
    root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = ET.SubElement(root, "Document")
    _text(document, "name", name)
    for label, features in layers.items():
        if not features:
            continue
        folder = ET.SubElement(document, "Folder")
        _text(folder, "name", label)
        for feature in features:
            properties = feature.get("properties") or {}
            placemark = ET.SubElement(folder, "Placemark")
            _text(placemark, "name", properties.get("asset_code") or properties.get("name") or label)
            if properties:
                extended = ET.SubElement(placemark, "ExtendedData")
                for key, value in properties.items():
                    if value is None:
                        continue
                    data = ET.SubElement(extended, "Data", name=_xml_value(key))
                    _text(data, "value", json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value)
            if feature.get("geometry"):
                _geometry(placemark, feature["geometry"])

    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as kmz:
        kmz.writestr("doc.kml", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    return archive.getvalue()
