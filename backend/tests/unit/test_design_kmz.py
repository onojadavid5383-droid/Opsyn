from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from app.modules.design.kmz import design_kmz


def test_kmz_preserves_layers_geometry_and_properties():
    point = {"type": "Point", "coordinates": [3.18, 6.52]}
    outer = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    inner = [[1, 1], [1, 2], [2, 1], [1, 1]]
    archive = design_kmz("Phase 1 & 2", {
        "FAT": [{"geometry": point, "properties": {"asset_code": "FAT <01>", "capacity": 16}}],
        "FDT": [{"geometry": point, "properties": {"asset_code": "FDT-01"}}],
        "Inputs · Roads": [{"geometry": {"type": "MultiLineString", "coordinates": [[[3, 6], [4, 7]]]}}],
        "Inputs · Buildings": [{"geometry": {"type": "Polygon", "coordinates": [outer, inner]}}],
        "Empty": [],
    })

    with ZipFile(BytesIO(archive)) as kmz:
        assert kmz.namelist() == ["doc.kml"]
        root = ET.fromstring(kmz.read("doc.kml"))
    ns = {"": "http://www.opengis.net/kml/2.2"}
    assert root.findtext("Document/name", namespaces=ns) == "Phase 1 & 2"
    folders = {folder.findtext("name", namespaces=ns): folder for folder in root.findall("Document/Folder", ns)}
    assert list(folders) == ["FAT", "FDT", "Inputs · Roads", "Inputs · Buildings"]
    fat = folders["FAT"].find("Placemark", ns)
    assert fat.findtext("name", namespaces=ns) == "FAT <01>"
    assert fat.findtext("Point/coordinates", namespaces=ns) == "3.18,6.52"
    assert fat.findtext("ExtendedData/Data[@name='capacity']/value", namespaces=ns) == "16"
    assert folders["Inputs · Roads"].find("Placemark/MultiGeometry/LineString/coordinates", ns).text == "3,6 4,7"
    assert folders["Inputs · Buildings"].find("Placemark/Polygon/innerBoundaryIs/LinearRing", ns) is not None
