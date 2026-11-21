# ============================================================
# OPSYN — tests/unit/test_boq_pdf.py
# Chunk 2.7 (DC-25): the BOQ PDF renderer (pure).
#   - two renders of one frozen BOQ are byte-identical
#   - it carries the tenant name, BOQ number, kind and parent, design/version,
#     priced lines and amount (no tax), approval trail and fingerprint
#   - a BOQ that is not approved says so; an approved one doesn't
#   - the logo is taken only from an embedded PNG/JPEG data: URI (never a URL)
# The PDF is written uncompressed, so its text can be found in the bytes.
# ============================================================

import base64
import struct
import zlib

from app.modules.design import boq_pdf


def png(w=4, h=2) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x10\x80\xc0" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


HASH = "9f2c" * 16


def doc(status="approved", logo=None):
    return {
        "tenant": {"name": "SlimTech Fibre", "logo": logo},
        "baseline": {
            "boq_number": "PRJ-2026-0042-BOQ-0002", "status": status, "role": "child", "revision": 2,
            "rule_version": "boq-quantities/2", "currency": "NGN", "amount": "109698.00", "content_hash": HASH,
            "released_at": "2026-11-07T10:00:00+00:00" if status == "approved" else None,
            "lines": [
                {"kind": "priced", "code": "E2E-FAT-1", "item": "FAT 1:8", "group": "From the design", "quantity": "2",
                 "unit": "each", "rate": "29547.00", "total": "59094.00", "rate_date": "2026-11-06"},
                {"kind": "priced", "code": "PERMIT", "item": "LGA road-crossing permit", "group": "Added by hand",
                 "quantity": "1", "unit": "each", "rate": "50000.00", "total": "50000.00", "rate_date": "2026-11-06"},
                {"kind": "engineering", "item": "Box-to-box cable, 12 fibres", "group": "Cables", "quantity": "245.37",
                 "unit": "m", "rule": "route_length", "purchase": True},
            ],
        },
        "design": {"name": "Ikeja A", "version_no": 7, "project_name": "Ikeja rollout"},
        "request": {"submitted_by": "manager.test", "submitted_at": "2026-11-07T09:00:00+00:00", "steps": [
            {"label": "Engineering review", "status": "approved", "decided_by": "david.onoja", "decided_at": "2026-11-07T09:30:00+00:00"},
            {"label": "Commercial approval", "status": "approved", "decided_by": "david.onoja", "decided_at": "2026-11-07T10:00:00+00:00",
             "comment": "Rates checked"},
        ]},
        "chain": {"parent": {"boq_number": "PRJ-2026-0042-MBOQ-0001"}},
    }


def test_two_renders_are_byte_identical():
    a, b = boq_pdf.render(doc()), boq_pdf.render(doc())
    assert a.startswith(b"%PDF-") and a == b


def test_it_carries_the_frozen_boq():
    pdf = boq_pdf.render(doc())
    for text in ("SlimTech Fibre", "PRJ-2026-0042-BOQ-0002", "Child BOQ of PRJ-2026-0042-MBOQ-0001", "Ikeja rollout",
                 "Ikeja A, version 7", "E2E-FAT-1", "29,547.00", "59,094.00", "NGN 109,698.00", "Amount \\(no tax\\)",
                 "Engineering review", "Commercial approval", "Rates checked", "Box-to-box cable, 12 fibres", "245.37", HASH):
        assert text.encode() in pdf, text
    assert b"NOT APPROVED" not in pdf


def test_a_boq_that_is_not_approved_says_so():
    pdf = boq_pdf.render(doc(status="submitted"))
    assert b"NOT APPROVED" in pdf and b"In review" in pdf


def test_the_logo_comes_only_from_an_embedded_image():
    p = png()
    assert boq_pdf.logo_bytes("data:image/png;base64," + base64.b64encode(p).decode()) == p
    assert boq_pdf.logo_bytes("https://evil.example/logo.png") is None         # never fetched
    assert boq_pdf.logo_bytes("data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=") is None
    assert boq_pdf.logo_bytes("data:image/png;base64," + base64.b64encode(b"not an image").decode()) is None
    assert boq_pdf.logo_bytes(None) is None
    with_logo = boq_pdf.render(doc(logo=p))
    assert b"/Subtype /Image" in with_logo and with_logo == boq_pdf.render(doc(logo=p))
    assert b"/Subtype /Image" not in boq_pdf.render(doc())
