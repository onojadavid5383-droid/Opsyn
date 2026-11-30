# ============================================================
# OPSYN — tests/unit/test_ug_phase1_survey.py
# Underground plan Phase 1: survey import and connectivity
# (docs/plans/underground_e2e_test_plan.md §6 Phase 1, §4 fixtures).
#
#   P1-E01..E10  behaviour on hand-built surveys (F01-F05, F11-style)
#   M01..M14     the hostile-file pack, through read_survey/build_survey_model
#
# Expected values are written by hand: chambers 80 m apart along a parallel
# 4 m north of an east-west road at lat 6.5 (geodesic length checked to ±0.5 m).
# ============================================================
import io
import math
import socket
import zipfile
from xml.sax.saxutils import escape

import pytest

from app.modules.fttx_designer.engine.survey import SurveyFileError, build_survey_model, read_survey
from app.modules.fttx_designer.engine.survey import kml_reader

LAT0, LON0 = 6.50, 3.50
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(LAT0))


def ll(x_m, y_m=4.0):
    return round(LON0 + x_m / M_PER_DEG_LON, 9), round(LAT0 + y_m / M_PER_DEG_LAT, 9)


def kml(placemarks, folder=None, extra=""):
    body = "".join(
        f"<Placemark><name>{escape(name)}</name><description>{escape(desc)}</description>"
        f"<Point><coordinates>{lon},{lat},0</coordinates></Point></Placemark>"
        for name, desc, (lon, lat) in placemarks)
    if folder:
        body = f"<Folder><name>{folder}</name>{body}</Folder>"
    return (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2">'
            f"<Document><name>survey</name>{extra}{body}</Document></kml>").encode()


def kmz(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def model_of(placemarks, **kw):
    return build_survey_model(read_survey(kml(placemarks, **kw)))


def codes(model, severity=None):
    return [i.code for i in model.issues if severity in (None, i.severity)]


def seg(model, a, b):
    return next((s for s in model.segments if {s.start, s.end} == {a, b}), None)


F01 = [
    ("HH-R01-L-001", "WAYS=4", ll(0)),
    ("HH-R01-L-002", "", ll(80)),
    ("HH-R01-L-003", "NEXT_WAYS=2", ll(160)),
    ("HH-R01-L-004", "", ll(240)),
    ("HH-R01-L-005", "", ll(320)),
]


# ── P1-E01..E02: sequential chambers → candidate ducts ─────────────────────

def test_p1_e01_sequential_chambers_become_inferred_segments():
    model = model_of(F01)
    assert list(model.chambers) == [c[0] for c in F01]
    for name, _desc, (lon, lat) in F01:                         # surveyed coordinates untouched (§17.2)
        assert (model.chambers[name].lon, model.chambers[name].lat) == (lon, lat)
    pairs = [(s.start, s.end) for s in model.segments]
    assert pairs == [("HH-R01-L-001", "HH-R01-L-002"), ("HH-R01-L-002", "HH-R01-L-003"),
                     ("HH-R01-L-003", "HH-R01-L-004"), ("HH-R01-L-004", "HH-R01-L-005")]
    assert [s.total_ways for s in model.segments] == [4, 4, 2, 2]          # D2: NEXT_WAYS inherits downstream
    assert all(abs(s.length_m - 80.0) < 0.5 for s in model.segments)
    assert {(s.connectivity, s.capacity_status, s.geometry_confidence) for s in model.segments} == {
        ("inferred", "surveyed", "straight_line")}
    assert codes(model, "critical") == [] and codes(model, "warning") == []


def test_p1_e02_kmz_and_nested_folders_read_the_same():
    plain = model_of(F01)
    zipped = build_survey_model(read_survey(kmz({"doc.kml": kml(F01, folder="R01"), "files/photo.jpg": b"x"})))
    as_tuples = lambda m: [(s.start, s.end, s.total_ways, round(s.length_m, 3)) for s in m.segments]  # noqa: E731
    assert as_tuples(zipped) == as_tuples(plain)


def test_without_any_ways_the_config_default_is_an_assumption():
    model = build_survey_model(read_survey(kml([(n, "", p) for n, _d, p in F01])), default_ways=6)
    assert {(s.total_ways, s.capacity_status) for s in model.segments} == {(6, "assumed")}


# ── P1-E03..E06: gaps, BREAK/END, explicit links, crossings ─────────────────

def test_p1_e03_missing_number_warns_and_never_fabricates_a_chamber():
    model = model_of([F01[0], F01[1], F01[3], F01[4]])
    assert "HH-R01-L-003" not in model.chambers and len(model.chambers) == 4
    gap = [i for i in model.issues if i.code == "MISSING_SEQUENCE"]
    assert len(gap) == 1 and gap[0].severity == "warning" and "HH-R01-L-003" in gap[0].message
    across = seg(model, "HH-R01-L-002", "HH-R01-L-004")               # D1: still linked, inferred
    assert across.connectivity == "inferred" and abs(across.length_m - 160.0) < 0.5
    assert all("HH-R01-L-003" not in (s.start, s.end) for s in model.segments)


def test_p1_e04_break_and_end_stop_links():
    with_break = model_of([F01[0], F01[1], ("HH-R01-L-003", "BREAK", ll(160)), F01[3], F01[4]])
    assert seg(with_break, "HH-R01-L-003", "HH-R01-L-004") is None
    assert seg(with_break, "HH-R01-L-002", "HH-R01-L-003") and seg(with_break, "HH-R01-L-004", "HH-R01-L-005")
    with_end = model_of([F01[0], F01[1], ("HH-R01-L-003", "END", ll(160)), F01[3], F01[4]])
    assert seg(with_end, "HH-R01-L-003", "HH-R01-L-004") is None
    assert seg(with_end, "HH-R01-L-004", "HH-R01-L-005") is None         # nothing past END
    assert codes(with_end).count("CHAMBER_AFTER_END") == 2


R02 = [("HH-R02-L-001", "", ll(160, 60)), ("HH-R02-L-002", "", ll(160, 140))]


def test_p1_e05_explicit_branch_is_confirmed_and_only_explicit_links_join_routes():
    branched = model_of([F01[0], F01[1], ("HH-R01-L-003", "NEXT_WAYS=2 CONNECT=HH-R02-L-001:4", ll(160)),
                         F01[3], F01[4], *R02])
    link = seg(branched, "HH-R01-L-003", "HH-R02-L-001")
    assert (link.total_ways, link.connectivity, link.source, link.crossing) == (4, "confirmed", "connect", False)
    plain = model_of([*F01, *R02])
    assert all(s.start[:6] == s.end[:6] for s in plain.segments)         # never R01 <-> R02 without CONNECT


def test_p1_e06_crossing_is_one_confirmed_two_way_segment():
    south = [(f"HH-R01-R-00{i + 1}", "CROSS=HH-R01-L-003:2" if i == 2 else "", ll(80 * i, -4)) for i in range(5)]
    model = model_of([*F01, *south])
    crossings = [s for s in model.segments if s.crossing]
    assert len(crossings) == 1
    c = crossings[0]
    assert {c.start, c.end} == {"HH-R01-R-003", "HH-R01-L-003"}
    assert (c.total_ways, c.connectivity, c.source) == (2, "confirmed", "cross") and abs(c.length_m - 8.0) < 0.2


def test_an_explicit_link_to_the_next_chamber_confirms_it_instead_of_duplicating():
    model = model_of([("HH-R01-L-001", "WAYS=4 CONNECT=HH-R01-L-002:6", ll(0)), F01[1]])
    assert len(model.segments) == 1
    assert (model.segments[0].total_ways, model.segments[0].connectivity) == (6, "confirmed")


# ── P1-E07..E10: validation, normalisation, determinism, route isolation ───

def test_p1_e07_survey_validation_codes():
    model = model_of([
        ("HH-R01-L-001", "WAYS=4 OCCUPIED=3 BLOCKED=2", ll(0)),          # 3 + 2 > 4
        ("HH-R01-L-002", "BREAK CONNECT=HH-R01-L-003:4", ll(80)),        # contradictory
        ("HH-R01-L-003", "", ll(160)),
        ("HH-R01-L-003", "", ll(170)),                                   # duplicate
        ("HH-R01-L-004", "CROSS=HH-R01-R-009:2", ll(400)),               # missing target; 240 m from 003
        ("HH-R1-X-1", "", ll(500)),                                      # invalid name
        ("HH-R01-L-005", "WAYS=-1", ll(480)),                            # invalid keyword
    ])
    found = {i.code: i.severity for i in model.issues}
    assert found["INVALID_OCCUPANCY"] == "critical"
    assert found["CONTRADICTORY_CONNECTION"] == "warning"
    assert found["DUPLICATE_CHAMBER_ID"] == "critical"
    assert found["MISSING_CONNECTION_TARGET"] == "critical"
    assert found["EXCESSIVE_SEPARATION"] == "warning"
    assert found["INVALID_NAMING"] == "critical"
    assert found["INVALID_KEYWORD"] == "critical"
    bad = seg(model, "HH-R01-L-001", "HH-R01-L-002")
    assert bad.capacity_status == "invalid" and bad.available is None    # never negative availability
    assert model.chambers["HH-R01-L-003"].lon == ll(160)[0]              # the first duplicate is kept


def test_p1_e08_harmless_formatting_is_normalised_and_reported():
    model = model_of([("hh-r01-l-1", "WAYS=4", ll(0)), ("HH_R01_L_002", "", ll(80)), (" HH-R01-L-003 ", "", ll(160))])
    assert list(model.chambers) == ["HH-R01-L-001", "HH-R01-L-002", "HH-R01-L-003"]
    # The first two are reported; surrounding whitespace is XML text whitespace, trimmed by the reader itself.
    assert codes(model).count("NAME_NORMALISED") == 2 and codes(model, "critical") == []
    assert model.chambers["HH-R01-L-001"].lat == ll(0)[1]


def test_p1_e09_same_survey_same_model():
    a, b = model_of(F01), model_of(F01)
    assert [vars(s) for s in a.segments] == [vars(s) for s in b.segments]
    assert [vars(i) for i in a.issues] == [vars(i) for i in b.issues]


def test_p1_e10_routes_never_join_by_proximity():
    model = model_of([("HH-R01-L-005", "", ll(320)), ("HH-R02-L-001", "", ll(325))])
    assert model.segments == []


def test_prose_in_a_description_is_not_an_instruction():
    model = model_of([("HH-R01-L-001", "confirmed by Ade; break the kerb carefully. Ways=8", ll(0)), F01[1]])
    s = model.segments[0]
    assert (s.connectivity, s.capacity_status) == ("inferred", "assumed")
    assert codes(model, "critical") == []


def test_non_chamber_points_are_kept_for_later_phases():
    model = model_of([*F01[:2], ("HP-0001", "", ll(40, 20)), ("Drain", "DRAINAGE NO_DIG", ll(60, 10))])
    assert [p.name for p in model.points] == ["HP-0001", "Drain"]
    assert model.points[1].keywords.flags == {"DRAINAGE", "NO_DIG"}


# ── Hostile files (M-series) ───────────────────────────────────────────────

def test_m01_xxe_is_refused():
    xml = (b'<?xml version="1.0"?><!DOCTYPE k [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
           b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>&x;</name>'
           b"<Point><coordinates>3.5,6.5</coordinates></Point></Placemark></Document></kml>")
    with pytest.raises(SurveyFileError, match="DTD or entity"):
        read_survey(xml)


def test_m02_billion_laughs_is_refused_before_expansion():
    lol = "".join(f'<!ENTITY l{i} "{("&l%d;" % (i - 1)) * 10}">' for i in range(1, 10))
    xml = f'<?xml version="1.0"?><!DOCTYPE k [<!ENTITY l0 "lol">{lol}]><kml><Document><name>&l9;</name></Document></kml>'
    with pytest.raises(SurveyFileError):
        read_survey(xml.encode())


def test_m03_zip_bomb_is_refused():
    with pytest.raises(SurveyFileError, match="compression ratio|expands"):
        read_survey(kmz({"doc.kml": kml(F01), "pad.bin": b"\0" * (2 * 1024 * 1024)}))


@pytest.mark.parametrize("entry", ["../evil.kml", "/etc/evil.kml", "..\\..\\evil.kml", "C:/evil.kml"])
def test_m04_paths_outside_the_archive_are_refused(entry):
    with pytest.raises(SurveyFileError, match="outside the archive"):
        read_survey(kmz({"doc.kml": kml(F01), entry: b"x"}))


def test_m04_symlink_entries_are_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("doc.kml", kml(F01))
        link = zipfile.ZipInfo("link.kml")
        link.external_attr = (0o120777 << 16)
        z.writestr(link, "/etc/passwd")
    with pytest.raises(SurveyFileError, match="symbolic link"):
        read_survey(buf.getvalue())


def test_m05_external_references_are_listed_and_never_fetched(monkeypatch):
    def no_network(*_a, **_k):
        raise AssertionError("the survey reader opened a network connection")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    extra = ("<NetworkLink><Link><href>http://169.254.169.254/latest/meta-data</href></Link></NetworkLink>"
             "<GroundOverlay><Icon><href>file:///etc/passwd</href></Icon></GroundOverlay>")
    read = read_survey(kml(F01, extra=extra))
    assert [i.code for i in read.issues] == ["IGNORED_EXTERNAL_REFERENCE", "IGNORED_EXTERNAL_REFERENCE"]
    assert len(read.placemarks) == 5


def test_m06_nested_archives_are_ignored_and_root_kml_is_required():
    inner = kmz({"doc.kml": kml([("HH-R09-L-001", "", ll(0))])})
    read = read_survey(kmz({"doc.kml": kml(F01), "inner.kmz": inner}))
    assert [p.name for p in read.placemarks] == [c[0] for c in F01]
    with pytest.raises(SurveyFileError, match="no .kml document at its root"):
        read_survey(kmz({"files/doc.kml": kml(F01)}))


def test_m07_too_many_placemarks_is_refused(monkeypatch):
    monkeypatch.setattr(kml_reader, "MAX_PLACEMARKS", 3)
    with pytest.raises(SurveyFileError, match="more than 3 placemarks"):
        read_survey(kml(F01))


@pytest.mark.parametrize("coords", ["nan,6.5", "inf,6.5", "3.5,91", "181,6.5", "", "3.5", "3.5,6.5 3.6,6.6"])
def test_m08_invalid_coordinates_are_critical_and_dropped(coords):
    xml = (f'<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>HH-R01-L-001</name>'
           f"<Point><coordinates>{coords}</coordinates></Point></Placemark></Document></kml>").encode()
    read = read_survey(xml)
    assert read.placemarks == []
    assert [(i.code, i.severity) for i in read.issues] == [("INVALID_COORDINATES", "critical")]


def test_m09_m10_markup_and_formulas_are_kept_as_plain_text():
    names = ['<img src=x onerror=alert(1)>', '=HYPERLINK("http://x","y")']
    model = model_of([(n, "<script>alert(1)</script>", ll(i * 10)) for i, n in enumerate(names)])
    assert [p.name for p in model.points] == names
    assert model.points[0].keywords.flags == set()


@pytest.mark.parametrize("name", ["HH-R01-L-00l", "HH\u2010R01-L-001", "HH-R01\u200b-L-001", "НН-R01-L-001"])
def test_m11_lookalike_names_are_refused_not_reinterpreted(name):
    model = model_of([(name, "WAYS=4", ll(0)), ("HH-R01-L-002", "", ll(80))])
    assert list(model.chambers) == ["HH-R01-L-002"]
    assert ("INVALID_NAMING" in codes(model)) == (name[:2] == "HH")     # Cyrillic НН is just "not a chamber" text


def test_m12_non_kml_files_are_refused_and_declared_encodings_honoured():
    with pytest.raises(SurveyFileError, match="not a KML or KMZ"):
        read_survey(b"%PDF-1.4 fake")
    with pytest.raises(SurveyFileError, match="not a KML or KMZ"):
        read_survey(b"MZ\x90\x00 executable")
    utf16 = '<?xml version="1.0" encoding="UTF-16"?>' + kml(F01).decode().split("?>", 1)[1]
    assert len(read_survey(utf16.encode("utf-16")).placemarks) == 5
    latin = ('<?xml version="1.0" encoding="ISO-8859-1"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
             '<Placemark><name>Café</name><Point><coordinates>3.5,6.5</coordinates></Point></Placemark>'
             "</Document></kml>").encode("latin-1")
    assert read_survey(latin).placemarks[0].name == "Café"


def test_m13_connect_only_resolves_inside_this_survey():
    model = model_of([("HH-R01-L-001", "CONNECT=HH-R77-L-001:4", ll(0))])
    assert codes(model) == ["MISSING_CONNECTION_TARGET"] and model.segments == []


@pytest.mark.parametrize("desc, code", [
    ("WAYS=-1", "INVALID_KEYWORD"), ("WAYS=10000", "INVALID_KEYWORD"), ("BLOCKED=abc", "INVALID_KEYWORD"),
    ("WAYS=0", "INVALID_KEYWORD"), ("SIZE=HUGE", "INVALID_KEYWORD"), ("COLOUR=RED", "INVALID_KEYWORD"),
    ("WAYS=4 OCCUPIED=5", "INVALID_OCCUPANCY"),
])
def test_m14_out_of_range_keywords(desc, code):
    model = model_of([("HH-R01-L-001", desc, ll(0)), ("HH-R01-L-002", "", ll(80))])
    assert code in codes(model, "critical")
    assert all(s.available is None or s.available >= 0 for s in model.segments)


def test_long_text_is_capped():
    read = read_survey(kml([("HH-R01-L-001", "x" * 10_000, ll(0))]))
    assert len(read.placemarks[0].description) == kml_reader.MAX_DESCRIPTION_CHARS
