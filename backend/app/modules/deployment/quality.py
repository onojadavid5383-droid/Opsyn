# ============================================================
# OPSYN — app/modules/deployment/quality.py
# Chunk 3.4 (DC-10): tests, evidence and separation of duties (migration 0124).
#
#   required tests   per asset type / cable category (DC-34 defaults; a tenant overrides them in
#                    tenants.settings -> 'required_tests' = {"asset": {TYPE: [kinds]}, "cable": {CATEGORY: [kinds]}})
#   field tests      PASS / FAIL with a reading, by whom, when
#   evidence         declared (size, SHA-256) then uploaded; COMPLETE only when the bytes match -- a pending
#                    placeholder never counts. DC-35: bytes kept in the database for now (MAX_BYTES each).
#   reading          (U14) a complete file can be downloaded by the project's assigned department and people: members
#                    of the project's department, the project owner, anyone assigned a task on the project (or in a
#                    department a project task is assigned to), whoever uploaded the file, and administrators. Every
#                    download is audited.
#   verification     needs deployment.verify; the installer can never verify their own item (an admin may, with a
#                    recorded reason: an explicit override, not a silent bypass); every required test of the item must
#                    have passed, and that passing test must carry COMPLETE evidence.
# ============================================================

from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.models import Design

TABLE = {"asset": "net_assets", "cable": "net_cables", "duct": "net_ducts"}
# the column (or, for a duct, the constant) that types an item: what required tests are keyed by
TYPE = {"asset": "asset_type", "cable": "cable_category", "duct": "'DUCT'"}
# DC-34 (proposed): what must be tested before an item can be verified
REQUIRED_TESTS: dict[str, dict[str, list[str]]] = {
    "asset": {"FDT": ["OPTICAL_POWER"], "FAT": ["OPTICAL_POWER"], "CLOSURE": ["SPLICE_LOSS"]},
    "cable": {"FEEDER": ["OTDR"], "DISTRIBUTION": ["OTDR"], "BOX_TO_BOX": ["OTDR"]},
    "duct": {},                                  # chunk 5.2: none by default; settings.required_tests.duct.DUCT
}
TEST_KIND = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")
MAX_BYTES = 10 * 1024 * 1024
CONTENT_TYPES = ("image/jpeg", "image/png", "application/pdf", "text/plain", "text/csv", "application/octet-stream")


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _uuid(v: Any, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(v))
    except (ValueError, TypeError):
        raise _bad(f"{what} is not a valid id") from None


async def required_tests(db: AsyncSession, tid: uuid.UUID) -> dict[str, dict[str, list[str]]]:
    own = (await db.execute(text("SELECT settings->'required_tests' FROM tenants WHERE id = :t"), {"t": tid})).scalar()
    out = {k: dict(v) for k, v in REQUIRED_TESTS.items()}
    for kind in TABLE:
        for typ, kinds in ((own or {}).get(kind) or {}).items():
            if isinstance(kinds, list) and all(isinstance(k, str) and TEST_KIND.match(k) for k in kinds):
                out[kind][typ] = kinds
    return out


async def _item(db: AsyncSession, design: Design, kind: str, item_id: Any) -> Any:
    if kind not in TABLE:
        raise _bad("kind must be asset, cable or duct")
    typ = TYPE[kind]
    row = (await db.execute(text(f"""
        SELECT id, asset_code, {typ} AS typ, lifecycle_status, installed_by, deployment_id FROM {TABLE[kind]}
        WHERE id = :id AND design_id = :d AND deleted_at IS NULL
    """), {"id": _uuid(item_id, "item"), "d": design.id})).first()
    if row is None:
        raise _bad("That is not part of this deployment", status.HTTP_404_NOT_FOUND)
    return row


async def record_test(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, kind: str, item_id: Any,
                      test_kind: str, result: str, reading: Any = None, note: str | None = None) -> dict[str, Any]:
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    row = await _item(db, design, kind, item_id)
    dep = await deployment.item_package(db, design, row.deployment_id, row.asset_code)
    if row.lifecycle_status == "CONSTRUCTION":
        raise _bad(f"{row.asset_code} isn't installed yet; test it once it is", status.HTTP_409_CONFLICT)
    test_kind = (test_kind or "").strip().upper()
    if not TEST_KIND.match(test_kind):
        raise _bad("test_kind is a short code such as OPTICAL_POWER or OTDR")
    result = (result or "").upper()
    if result not in ("PASS", "FAIL"):
        raise _bad("result is PASS or FAIL")
    if reading is not None and not isinstance(reading, dict):
        raise _bad("reading must be an object, e.g. {\"dbm\": -18.4}")
    if result == "FAIL" and not (note or "").strip():
        raise _bad("Say what failed")
    import json
    r = (await db.execute(text("""
        INSERT INTO field_tests (tenant_id, deployment_id, design_id, target_kind, target_id, test_kind, result, reading, note, tested_by)
        VALUES (:t, :dep, :d, :k, :i, :tk, :r, CAST(:rd AS jsonb), :n, :by) RETURNING id, tested_at
    """), {"t": tid, "dep": dep.id, "d": design.id, "k": kind, "i": row.id, "tk": test_kind, "r": result,
           "rd": json.dumps(reading or {}), "n": (note or "").strip() or None, "by": getattr(caller, "id", None)})).one()
    return {"id": str(r.id), "item": row.asset_code, "test_kind": test_kind, "result": result, "tested_at": r.tested_at.isoformat()}


def check_file(filename: str, content_type: str, size_bytes: int, sha256: str) -> tuple[str, str]:
    """A declared upload's name, type, size and SHA-256 (shared by item, inspection and defect evidence)."""
    name = (filename or "").strip()[:200]
    if not name:
        raise _bad("The file needs a name")
    if content_type not in CONTENT_TYPES:
        raise _bad(f"content_type must be one of {', '.join(CONTENT_TYPES)}")
    if not isinstance(size_bytes, int) or not 0 < size_bytes <= MAX_BYTES:
        raise _bad(f"size_bytes must be between 1 and {MAX_BYTES}")
    sha = (sha256 or "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise _bad("sha256 must be 64 hexadecimal characters")
    return name, sha


async def declare_evidence(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, kind: str, item_id: Any,
                           filename: str, content_type: str, size_bytes: int, sha256: str,
                           test_id: Any = None) -> dict[str, Any]:
    """Step 1 of an upload: what is coming (name, type, size, SHA-256). It counts for nothing until upload_evidence
    receives bytes that match."""
    from app.modules.deployment import service as deployment
    await deployment.require_any_open(db, design)
    row = await _item(db, design, kind, item_id)
    dep = await deployment.item_package(db, design, row.deployment_id, row.asset_code)
    name, sha = check_file(filename, content_type, size_bytes, sha256)
    test = None
    if test_id is not None:
        test = (await db.execute(text("SELECT id FROM field_tests WHERE id = :t AND target_id = :i"),
                                 {"t": _uuid(test_id, "test"), "i": row.id})).scalar()
        if test is None:
            raise _bad("That test is not of this item", status.HTTP_404_NOT_FOUND)
    r = (await db.execute(text("""
        INSERT INTO field_evidence (tenant_id, deployment_id, design_id, target_kind, target_id, test_id, filename,
                                    content_type, size_bytes, sha256, uploaded_by)
        VALUES (:t, :dep, :d, :k, :i, :test, :f, :ct, :sz, :sha, :by) RETURNING id
    """), {"t": tid, "dep": dep.id, "d": design.id, "k": kind, "i": row.id, "test": test, "f": name, "ct": content_type,
           "sz": size_bytes, "sha": sha, "by": getattr(caller, "id", None)})).scalar_one()
    return {"id": str(r), "status": "PENDING"}


async def upload_evidence(db: AsyncSession, tid: uuid.UUID, design: Design, evidence_id: Any, data: bytes) -> dict[str, Any]:
    """Step 2: the bytes. COMPLETE only when size and SHA-256 match the declaration; a mismatch leaves it PENDING."""
    e = (await db.execute(text("SELECT * FROM field_evidence WHERE id = :e AND design_id = :d FOR UPDATE"),
                          {"e": _uuid(evidence_id, "evidence"), "d": design.id})).first()
    if e is None:
        raise _bad("Evidence not found", status.HTTP_404_NOT_FOUND)
    if e.status == "COMPLETE":
        return {"id": str(e.id), "status": "COMPLETE"}
    if len(data) != e.size_bytes:
        raise _bad(f"The upload is {len(data)} bytes; {e.size_bytes} were declared. Upload the whole file again.")
    if hashlib.sha256(data).hexdigest() != e.sha256:
        raise _bad("The upload doesn't match its SHA-256: it was damaged on the way. Upload it again.")
    await db.execute(text("""
        INSERT INTO field_evidence_content (evidence_id, tenant_id, data) VALUES (:e, :t, :b)
        ON CONFLICT (evidence_id) DO UPDATE SET data = EXCLUDED.data
    """), {"e": e.id, "t": tid, "b": data})
    await db.execute(text("UPDATE field_evidence SET status = 'COMPLETE', completed_at = clock_timestamp() WHERE id = :e"),
                     {"e": e.id})
    return {"id": str(e.id), "status": "COMPLETE"}


async def may_read_evidence(db: AsyncSession, tid: uuid.UUID, caller: Any, project_id: Any, uploaded_by: Any = None) -> bool:
    """U14: the project's assigned department and people (see the header), the uploader, and administrators."""
    uid = getattr(caller, "id", None)
    if uid is None:
        return False
    if (caller.role.level if getattr(caller, "role", None) else 1) >= 5:
        return True
    if uploaded_by is not None and uploaded_by == uid:
        return True
    return (await db.execute(text("""
        WITH me AS (SELECT (SELECT department_id FROM staff_profiles WHERE user_id = :u AND tenant_id = :t LIMIT 1) AS dept)
        SELECT EXISTS (SELECT 1 FROM projects p, me WHERE p.id = :p AND p.tenant_id = :t
                         AND (p.owner_id = :u OR (me.dept IS NOT NULL AND p.department_id = me.dept)))
            OR EXISTS (SELECT 1 FROM tasks k, me WHERE k.project_id = :p AND k.tenant_id = :t
                         AND (k.assignee_user_id = :u OR (me.dept IS NOT NULL AND k.department_id = me.dept)))
    """), {"u": uid, "t": tid, "p": project_id})).scalar_one()


async def read_evidence(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, evidence_id: Any) -> dict[str, Any]:
    """The bytes of one complete evidence file, for someone allowed to read it; the download is audited."""
    from app.modules.design import audit
    e = (await db.execute(text("""
        SELECT id, filename, content_type, size_bytes, status, uploaded_by FROM field_evidence
        WHERE id = :e AND design_id = :d AND tenant_id = :t
    """), {"e": _uuid(evidence_id, "evidence"), "d": design.id, "t": tid})).first()
    if e is None:
        raise _bad("Evidence not found", status.HTTP_404_NOT_FOUND)
    if not await may_read_evidence(db, tid, caller, design.project_id, e.uploaded_by):
        raise _bad("Evidence can be downloaded by the project's assigned department and people only",
                   status.HTTP_403_FORBIDDEN)
    if e.status != "COMPLETE":
        raise _bad("This file was never uploaded completely", status.HTTP_409_CONFLICT)
    data = (await db.execute(text("SELECT data FROM field_evidence_content WHERE evidence_id = :e AND tenant_id = :t"),
                             {"e": e.id, "t": tid})).scalar()
    if data is None:
        raise _bad("The file's content is missing", status.HTTP_404_NOT_FOUND)
    await audit.summary(db, tid, design.id, "evidence_downloaded", caller, None,
                        {"evidence": str(e.id), "filename": e.filename, "size_bytes": e.size_bytes})
    return {"filename": e.filename, "content_type": e.content_type, "data": bytes(data)}


async def missing_for(db: AsyncSession, tid: uuid.UUID, kind: str, row: Any) -> list[str]:
    """What stops this item from being verified: each required test kind whose latest result isn't a PASS with complete
    evidence attached to that passing test."""
    needed = (await required_tests(db, tid))[kind].get(row.typ, [])
    out = []
    for tk in needed:
        last = (await db.execute(text("""
            SELECT id, result FROM field_tests WHERE target_id = :i AND test_kind = :k ORDER BY tested_at DESC, id DESC LIMIT 1
        """), {"i": row.id, "k": tk})).first()
        if last is None:
            out.append(f"no {tk} test")
        elif last.result != "PASS":
            out.append(f"its last {tk} test failed")
        else:
            ok = (await db.execute(text("""
                SELECT 1 FROM field_evidence WHERE test_id = :t AND status = 'COMPLETE' LIMIT 1
            """), {"t": last.id})).first()
            if ok is None:
                out.append(f"the {tk} test has no complete evidence")
    return out


async def item_quality(db: AsyncSession, tid: uuid.UUID, design: Design) -> list[dict[str, Any]]:
    """Per item: required tests, the tests recorded, evidence, and what is still missing for verification. After handover
    the items are live (no design_id); they are still found through origin_design_id, so the test record and its
    evidence stay readable (U14)."""
    out = []
    req = await required_tests(db, tid)
    for kind, typ in TYPE.items():
        rows = (await db.execute(text(f"""
            SELECT id, asset_code, {typ} AS typ, lifecycle_status, installed_by, verified_by, verify_override_reason,
                   deployment_id
            FROM {TABLE[kind]}
            WHERE (design_id = :d OR origin_design_id = :d) AND deleted_at IS NULL AND ({typ} IS NOT NULL)
            ORDER BY asset_code
        """), {"d": design.id})).all()
        for r in rows:
            if not req[kind].get(r.typ):
                continue
            tests = [dict(t._mapping) for t in (await db.execute(text("""
                SELECT t.id::text AS id, t.test_kind, t.result, t.reading, t.tested_at,
                       (SELECT count(*) FROM field_evidence e WHERE e.test_id = t.id AND e.status = 'COMPLETE') AS evidence,
                       (SELECT coalesce(json_agg(json_build_object('id', e.id::text, 'filename', e.filename, 'size_bytes', e.size_bytes)
                                                ORDER BY e.created_at), '[]'::json)
                        FROM field_evidence e WHERE e.test_id = t.id AND e.status = 'COMPLETE') AS files
                FROM field_tests t WHERE t.target_id = :i ORDER BY t.tested_at
            """), {"i": r.id})).all()]
            for t in tests:
                t["tested_at"] = t["tested_at"].isoformat()
            out.append({"kind": kind, "id": str(r.id), "code": r.asset_code, "type": r.typ, "state": r.lifecycle_status,
                        "required": req[kind][r.typ], "tests": tests, "missing": await missing_for(db, tid, kind, r),
                        "verify_override_reason": r.verify_override_reason,
                        "package_id": str(r.deployment_id) if r.deployment_id else None})
    return out
