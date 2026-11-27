# ============================================================
# OPSYN — app/modules/infrastructure/xlsx_safety.py
# Guards for user-uploaded .xlsx files (gap remediation, Phase 4).
#
# 1. read_upload_capped(): reads at most limit+1 bytes of an
#    UploadFile, instead of `await file.read()` pulling the whole
#    body into memory and checking its size afterwards.
#    (nginx's client_max_body_size 25m is the outer bound.)
# 2. check_xlsx_archive(): an .xlsx is a ZIP of XML parts. Before
#    openpyxl opens it, reject archives that would expand into far
#    more data than they occupy (zip bombs), have absurd entry
#    counts, or carry XML DTD / entity declarations (XXE and
#    "billion laughs"). openpyxl additionally parses through
#    defusedxml once that package is installed.
# ============================================================

from __future__ import annotations

import io
import zipfile

from fastapi import HTTPException, UploadFile

MAX_ENTRIES            = 2_000              # parts in the archive
MAX_TOTAL_UNCOMPRESSED = 100 * 1024 * 1024  # 100 MB once expanded
MAX_ENTRY_RATIO        = 100                # expanded / compressed, per large part
RATIO_CHECK_MIN_BYTES  = 1024 * 1024        # small parts compress well legitimately
XML_HEAD_SCAN_BYTES    = 4096               # DTDs must precede the root element

_FORBIDDEN_XML = (b"<!DOCTYPE", b"<!ENTITY")


async def read_upload_capped(file: UploadFile, max_bytes: int) -> bytes:
    """Read `file` fully, raising 413 once more than `max_bytes` arrive."""
    size = getattr(file, "size", None)
    if isinstance(size, int) and size > max_bytes:
        raise _too_large(max_bytes)
    # One bounded read: at most max_bytes + 1 bytes ever reach memory, which
    # is enough to tell "within the limit" from "over it".
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise _too_large(max_bytes)
    return data


def _too_large(max_bytes: int) -> HTTPException:
    return HTTPException(
        status_code=413,
        detail=f"File exceeds the maximum upload size of {max_bytes // (1024 * 1024)} MB.",
    )


def check_xlsx_archive(file_bytes: bytes) -> list[str]:
    """Return problems that make this .xlsx unsafe to open ([] if fine)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(file_bytes))
    except zipfile.BadZipFile:
        return ["File is not a valid Excel (.xlsx) archive."]

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            return [f"Workbook has too many internal parts ({len(infos)})."]

        total = 0
        for info in infos:
            total += info.file_size
            if total > MAX_TOTAL_UNCOMPRESSED:
                return ["Workbook expands to more than "
                        f"{MAX_TOTAL_UNCOMPRESSED // (1024 * 1024)} MB when opened."]
            if (info.file_size >= RATIO_CHECK_MIN_BYTES
                    and info.file_size > MAX_ENTRY_RATIO * max(info.compress_size, 1)):
                return [f"Workbook part '{info.filename}' has an unsafe compression ratio."]

        for info in infos:
            if not info.filename.lower().endswith((".xml", ".rels", ".vml")):
                continue
            try:
                with zf.open(info) as part:
                    head = part.read(XML_HEAD_SCAN_BYTES)
            except Exception:
                return [f"Workbook part '{info.filename}' could not be read."]
            if any(tok in head for tok in _FORBIDDEN_XML):
                return [f"Workbook part '{info.filename}' contains a DTD or entity "
                        "declaration, which is not allowed."]
    return []
