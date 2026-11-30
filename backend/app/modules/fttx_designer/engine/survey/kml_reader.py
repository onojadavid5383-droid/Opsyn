"""Read a Google Earth survey (.kml or .kmz) into point placemarks (plan §5.1).

The file is untrusted input from a browser upload (test plan §4.2, M01-M14):

- XML goes through ``defusedxml`` with DTDs, entities and external references
  forbidden (XXE, "billion laughs").
- A KMZ is opened in memory only. Nothing is extracted to disk, so path names
  inside it can't write anywhere. It is still refused when it has too many
  entries, expands too far, compresses suspiciously well, or names a path
  outside the archive root (M03, M04).
- Only the main ``.kml`` is read. Nested archives are ignored (M06).
- ``NetworkLink``/``href`` targets are listed as issues and never fetched (M05).
- Coordinates must be finite longitude/latitude (M08). Names and descriptions
  are length-capped text (M09, P1-S17).

The size of the upload itself is capped by the caller before this runs
(``read_upload_capped``).
"""
from __future__ import annotations

import io
import math
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

MAX_PLACEMARKS = 50_000
MAX_KMZ_ENTRIES = 200
MAX_KMZ_TOTAL_UNCOMPRESSED = 50 * 1024 * 1024
MAX_KMZ_ENTRY_RATIO = 100
KMZ_RATIO_CHECK_MIN_BYTES = 1024 * 1024
MAX_NAME_CHARS = 256
MAX_DESCRIPTION_CHARS = 4096


class SurveyFileError(ValueError):
    """The file can't be read safely as a survey; nothing from it may be used."""


@dataclass
class Placemark:
    index: int                 # position in the file, 0-based
    name: str
    description: str
    folders: Tuple[str, ...]   # enclosing Folder/Document names, outermost first
    lon: float
    lat: float


@dataclass
class ReadIssue:
    code: str                  # e.g. IGNORED_EXTERNAL_REFERENCE, INVALID_COORDINATES
    severity: str              # "critical" | "warning" | "info"
    message: str
    placemark: Optional[str] = None


@dataclass
class SurveyRead:
    placemarks: List[Placemark] = field(default_factory=list)
    issues: List[ReadIssue] = field(default_factory=list)


def read_survey(data: bytes, filename: str = "") -> SurveyRead:
    """Parse KML or KMZ bytes. Raises ``SurveyFileError`` when the whole file must be refused."""
    if data[:4] == b"PK\x03\x04":
        xml = _kml_from_kmz(data)
    elif _looks_like_xml(data):
        xml = data
    else:
        raise SurveyFileError(f"{filename or 'The file'} is not a KML or KMZ survey file.")
    try:
        root = SafeET.fromstring(xml, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except DefusedXmlException as exc:
        raise SurveyFileError("The survey contains a DTD or entity declaration, which is not allowed.") from exc
    except SafeET.ParseError as exc:
        raise SurveyFileError(f"The survey is not well-formed XML: {exc}") from exc
    result = SurveyRead()
    _walk(root, (), result)
    return result


def _looks_like_xml(data: bytes) -> bool:
    head = data[:512].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):          # UTF-16: decode is explicit in the XML declaration
        return True
    return head.startswith(b"<")


def _kml_from_kmz(data: bytes) -> bytes:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise SurveyFileError("The KMZ is not a valid archive.") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_KMZ_ENTRIES:
            raise SurveyFileError(f"The KMZ has too many entries ({len(infos)}).")
        total = 0
        for info in infos:
            name = info.filename
            if name.startswith(("/", "\\")) or ".." in name.replace("\\", "/").split("/") or ":" in name:
                raise SurveyFileError(f"The KMZ entry '{name[:80]}' points outside the archive.")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise SurveyFileError(f"The KMZ entry '{name[:80]}' is a symbolic link.")
            total += info.file_size
            if total > MAX_KMZ_TOTAL_UNCOMPRESSED:
                raise SurveyFileError("The KMZ expands to more than 50 MB.")
            if info.file_size >= KMZ_RATIO_CHECK_MIN_BYTES and info.file_size > MAX_KMZ_ENTRY_RATIO * max(info.compress_size, 1):
                raise SurveyFileError(f"The KMZ entry '{name[:80]}' has an unsafe compression ratio.")
        kml = [i for i in infos if i.filename.lower().endswith(".kml") and "/" not in i.filename.strip("/")]
        chosen = next((i for i in kml if i.filename.lower() == "doc.kml"), kml[0] if kml else None)
        if chosen is None:
            raise SurveyFileError("The KMZ holds no .kml document at its root.")
        with archive.open(chosen) as part:
            body = part.read(MAX_KMZ_TOTAL_UNCOMPRESSED + 1)
        if len(body) > MAX_KMZ_TOTAL_UNCOMPRESSED:
            raise SurveyFileError("The KMZ expands to more than 50 MB.")
        return body


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(elem, name: str):
    for c in elem:
        if _local(c.tag) == name:
            return c
    return None


def _text(elem, name: str, cap: int) -> str:
    c = _child(elem, name)
    value = "".join(c.itertext()).strip() if c is not None else ""
    return value[:cap]


def _walk(elem, folders: Tuple[str, ...], out: SurveyRead) -> None:
    for c in elem:
        kind = _local(c.tag)
        if kind in ("Folder", "Document"):
            label = _text(c, "name", MAX_NAME_CHARS)
            _walk(c, folders + ((label,) if label else ()), out)
        elif kind == "Placemark":
            _placemark(c, folders, out)
        elif kind == "NetworkLink":
            href = _href(c)
            out.issues.append(ReadIssue("IGNORED_EXTERNAL_REFERENCE", "info",
                                        f"A network link{f' to {href!r}' if href else ''} was ignored; surveys are read from the file only."))
        elif kind in ("GroundOverlay", "ScreenOverlay", "PhotoOverlay"):
            out.issues.append(ReadIssue("IGNORED_EXTERNAL_REFERENCE", "info", f"A {kind} was ignored."))


def _href(elem) -> str:
    for node in elem.iter():
        if _local(node.tag) == "href" and node.text:
            return node.text.strip()[:200]
    return ""


def _placemark(elem, folders: Tuple[str, ...], out: SurveyRead) -> None:
    if len(out.placemarks) >= MAX_PLACEMARKS:
        raise SurveyFileError(f"The survey has more than {MAX_PLACEMARKS:,} placemarks; split it into smaller files.")
    name = _text(elem, "name", MAX_NAME_CHARS)
    description = _text(elem, "description", MAX_DESCRIPTION_CHARS)
    point = next((n for n in elem.iter() if _local(n.tag) == "Point"), None)
    if point is None:
        shape = next((_local(n.tag) for n in elem.iter() if _local(n.tag) in ("LineString", "Polygon", "MultiGeometry")), "none")
        out.issues.append(ReadIssue("IGNORED_NON_POINT", "info",
                                    f"Placemark '{name}' is a {shape} geometry; surveys capture points, so it was ignored.", name))
        return
    coords = _text(point, "coordinates", 200)
    parsed = _lon_lat(coords)
    if parsed is None:
        out.issues.append(ReadIssue("INVALID_COORDINATES", "critical",
                                    f"Placemark '{name}' has no valid longitude/latitude ({coords[:60]!r}).", name))
        return
    out.placemarks.append(Placemark(len(out.placemarks), name, description, folders, *parsed))


def _lon_lat(text: str) -> Optional[Tuple[float, float]]:
    parts = text.replace("\n", " ").strip().split()
    if len(parts) != 1:
        return None
    values = parts[0].split(",")
    if len(values) < 2:
        return None
    try:
        lon, lat = float(values[0]), float(values[1])
    except ValueError:
        return None
    if not (math.isfinite(lon) and math.isfinite(lat)) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    return lon, lat
