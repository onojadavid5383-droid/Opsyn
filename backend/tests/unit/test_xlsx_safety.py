# ============================================================
# OPSYN — tests/unit/test_xlsx_safety.py   (gap remediation, Phase 4)
# Upload size cap while streaming, and zip-bomb / XXE guards that
# run before openpyxl opens an uploaded .xlsx.
# ============================================================

import io
import zipfile

import openpyxl
import pytest
from fastapi import HTTPException

from app.modules.infrastructure import xlsx_safety
from app.modules.infrastructure.xlsx_safety import check_xlsx_archive, read_upload_capped


def _real_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    wb.active.append(["box_id", "longitude", "latitude"])
    wb.active.append(["SB-1", 3.38, 6.52])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


# ── Archive checks ────────────────────────────────────────────

def test_real_workbook_passes():
    assert check_xlsx_archive(_real_xlsx()) == []


def test_not_a_zip_rejected():
    assert check_xlsx_archive(b"PK\x03\x04 garbage") != []


def test_high_compression_ratio_rejected():
    bomb = _zip({"xl/worksheets/sheet1.xml": b"\0" * (4 * 1024 * 1024)})   # ~4 KB on disk
    errs = check_xlsx_archive(bomb)
    assert errs and "compression ratio" in errs[0]


def test_total_expanded_size_capped(monkeypatch):
    monkeypatch.setattr(xlsx_safety, "MAX_TOTAL_UNCOMPRESSED", 10_000)
    data = _zip({f"xl/p{i}.bin": bytes(range(256)) * 20 for i in range(5)})  # 5 x 5 KB
    errs = check_xlsx_archive(data)
    assert errs and "expands to more than" in errs[0]


def test_too_many_entries_rejected(monkeypatch):
    monkeypatch.setattr(xlsx_safety, "MAX_ENTRIES", 3)
    errs = check_xlsx_archive(_zip({f"x{i}.xml": b"<a/>" for i in range(4)}))
    assert errs and "too many" in errs[0]


@pytest.mark.parametrize("payload", [
    b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><workbook/>',
    b'<?xml version="1.0"?><!DOCTYPE x SYSTEM "file:///etc/passwd"><workbook/>',
])
def test_dtd_and_entities_rejected(payload):
    errs = check_xlsx_archive(_zip({"[Content_Types].xml": b"<Types/>", "xl/workbook.xml": payload}))
    assert errs and "DTD or entity" in errs[0]


def test_openpyxl_uses_defusedxml():
    from openpyxl.xml import DEFUSEDXML
    assert DEFUSEDXML is True


# ── Service-level wiring ──────────────────────────────────────

def test_upload_validator_rejects_bomb_before_openpyxl():
    from app.modules.infrastructure.upload_service import validate_file
    bomb = _zip({"xl/worksheets/sheet1.xml": b"\0" * (4 * 1024 * 1024)})
    result = validate_file(bomb, "assets.xlsx")
    assert not result.valid and "compression ratio" in result.errors[0]
    assert validate_file(_real_xlsx(), "assets.xlsx").valid


@pytest.mark.asyncio
async def test_deletion_validator_now_has_size_cap_and_guard(monkeypatch):
    from app.modules.infrastructure import deletion_service, upload_service
    bomb = _zip({"xl/worksheets/sheet1.xml": b"\0" * (4 * 1024 * 1024)})
    res = await deletion_service.validate_deletion_file("cabinet", bomb, "del.xlsx")
    assert not res.valid and "compression ratio" in res.errors[0]

    monkeypatch.setattr(upload_service, "MAX_UPLOAD_SIZE_BYTES", 100)
    res = await deletion_service.validate_deletion_file("cabinet", _real_xlsx(), "del.xlsx")
    assert not res.valid and "maximum" in res.errors[0]


# ── Streaming size cap ────────────────────────────────────────

class _Upload:
    def __init__(self, data: bytes, size=None):
        self._buf = io.BytesIO(data)
        self.size = size
        self.reads = 0

    async def read(self, n=-1):
        self.reads += 1
        return self._buf.read(n)


@pytest.mark.asyncio
async def test_read_within_limit_returns_bytes():
    data = b"x" * 3_000_005
    assert await read_upload_capped(_Upload(data), len(data)) == data


@pytest.mark.asyncio
async def test_read_over_limit_rejected_and_bounded():
    up = _Upload(b"x" * 5_000_000)
    with pytest.raises(HTTPException) as exc:
        await read_upload_capped(up, 1_000_000)
    assert exc.value.status_code == 413
    assert up._buf.tell() == 1_000_001       # never read past limit + 1


@pytest.mark.asyncio
async def test_non_integer_size_attribute_ignored():
    up = _Upload(b"abc", size="unknown")
    assert await read_upload_capped(up, 10) == b"abc"


@pytest.mark.asyncio
async def test_declared_size_over_limit_rejected_without_reading():
    up = _Upload(b"x" * 10, size=10_000)
    with pytest.raises(HTTPException) as exc:
        await read_upload_capped(up, 1_000)
    assert exc.value.status_code == 413
    assert up.reads == 0
