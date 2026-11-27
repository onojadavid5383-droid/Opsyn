# ============================================================
# OPSYN BOQ BASELINE — app/modules/design/boq_baseline.py
#
# The relational, revision-bound BOQ baseline (chunk 2.1, decision DC-5,
# migration 0115). Submitting a BOQ writes one project_boq row bound to the
# approval request AND the exact design version it counts, with one
# boq_items line per deterministic key and, per line, the features it counts
# (boq_item_sources: feature id + lineage id + contribution).
#
# The lines come from the version's FROZEN snapshot (immutable since 0114),
# through the same rules as the working-set BOQ (boq_lines). So:
#   - the baseline is the version's, not whatever the working set is later
#   - regenerating it is idempotent: same snapshot + same rules = the same
#     lines, upserted by key, with the same content hash; stale lines and
#     sources are removed, never duplicated
#   - a decided baseline (approved / rejected / withdrawn) is never changed:
#     regenerating it is allowed only if it yields the same content hash, and
#     a backfilled one (no lineage) is never regenerated (409)
# Status mirrors the approval request (submitted / approved / rejected /
# withdrawn) and is set where the request's status is set.
# ============================================================

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design import boq_lines, boq_numbering, boq_pricing
from app.modules.design.models import DesignVersion
from app.modules.design.versions import unpack

STATUS = {"PENDING": "submitted", "APPROVED": "approved", "REJECTED": "rejected", "WITHDRAWN": "withdrawn",
          "REVOKED": "revoked"}                  # field collection phase 7 (0144): an as-built BOQ approval revoked


async def lines_for_version(db: AsyncSession, version_id: Any) -> list[boq_lines.Line]:
    return (await snapshot_rows(db, version_id)).lines()


async def snapshot_payload(db: AsyncSession, version_id: Any) -> dict[str, Any]:
    v = await db.get(DesignVersion, version_id)
    if v is None or v.snapshot is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A BOQ baseline needs a frozen design version")
    return unpack(v.snapshot)


async def snapshot_rows(db: AsyncSession, version_id: Any) -> boq_lines.Rows:
    return await boq_lines.rows_from_snapshot(db, await snapshot_payload(db, version_id))


def _digest(eng_hash: str, priced: boq_pricing.Priced) -> str:
    """The engineering lines' hash, extended by the priced lines when there are any (so baselines from before 2.4,
    which have none, keep their hash)."""
    if not priced.lines:
        return eng_hash
    canon = [[ln.key, ln.origin, ln.rule, ln.product.id, str(ln.quantity), str(ln.rate), str(ln.total),
              str(ln.product.rate_date), ln.template.id if ln.template else None, ln.note,
              [[s.kind, s.feature_id, s.lineage_id, str(s.quantity)] for s in ln.sources]] for ln in priced.lines]
    return hashlib.sha256((eng_hash + json.dumps(canon, separators=(",", ":"), default=str)).encode()).hexdigest()


async def _number(db: AsyncSession, tid: uuid.UUID, project_id: Any) -> boq_numbering.Numbered:
    """The next BOQ number of the project (DC-17, DC-19, DC-27). The project row is locked, so two submissions in one
    project are numbered one after the other, never twice the same."""
    proj = (await db.execute(text("SELECT id, ticket_number FROM projects WHERE id = :p AND tenant_id = :t FOR UPDATE"),
                             {"p": project_id, "t": tid})).one()
    last = (await db.execute(text("SELECT max(sequence) FROM project_boq WHERE project_id = :p"), {"p": proj.id})).scalar_one()
    head = (await db.execute(text("""
        SELECT id FROM project_boq WHERE project_id = :p AND boq_status = 'approved' AND approval_request_id IS NOT NULL
        ORDER BY approved_at DESC NULLS LAST, sequence DESC LIMIT 1
    """), {"p": proj.id})).scalar_one_or_none()
    return boq_numbering.next_number(boq_numbering.project_prefix(proj.ticket_number, proj.id), last, head)


async def write(db: AsyncSession, tid: uuid.UUID, request: Any, project_id: Any) -> dict[str, Any]:
    """Create or regenerate the baseline of a BOQ approval request: the engineering lines and the priced lines of
    the request's frozen version, with today's catalogue rates. Idempotent; a decided baseline never changes."""
    payload = await snapshot_payload(db, request.subject_id)
    ask = getattr(request, "payload", None) or {}
    package = str(ask["deployment_id"]) if ask.get("as_built") and ask.get("deployment_id") else None
    if package and any("deployment_id" in r for r in (payload.get("assets") or []) + (payload.get("cables") or [])):
        # chunk 4.4: an as-built BOQ counts its own package's items. Snapshots from before 0130 carry no package on
        # their rows: they are of designs with a single package, and are counted whole.
        payload = {**payload, **{k: [r for r in payload.get(k) or [] if str(r.get("deployment_id")) == package]
                                 for k in ("assets", "cables", "design_asset_refs")}}
    rows = await boq_lines.rows_from_snapshot(db, payload)
    rows.installed = bool(ask.get("as_built"))      # chunk 3.5
    lines = rows.lines()
    loaded, adj = boq_pricing.snapshot_inputs(payload)
    priced = boq_pricing.price(rows, lines, await boq_pricing.load_catalogue(db, tid, loaded, adj), loaded, adj)
    digest = _digest(boq_lines.content_hash(lines), priced)
    params = json.dumps(rows.allowances.as_json())
    cur = await boq_pricing.currency(db, tid)
    amount = priced.amount.quantize(boq_pricing.CENT)
    warnings = json.dumps(priced.warnings, default=str)
    p = {"tid": tid, "r": request.id}
    existing = (await db.execute(text("SELECT id, boq_status, origin, content_hash FROM project_boq "
                                      "WHERE approval_request_id = :r"), p)).first()
    if existing is not None and existing.origin == "backfill":
        raise HTTPException(status.HTTP_409_CONFLICT, "This baseline was backfilled from the approval payload; "
                                                      "it has no feature lineage to regenerate from")
    if existing is not None and existing.boq_status != "submitted" and existing.content_hash != digest:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This baseline is {existing.boq_status}; its lines can't change")
    boq_id = existing.id if existing is not None else None
    head = {"rules": boq_lines.RULE_VERSION, "h": digest, "params": params, "cur": cur, "amount": amount, "warn": warnings}
    if boq_id is None:
        num = await _number(db, tid, project_id)
        boq_id = (await db.execute(text("""
            INSERT INTO project_boq (tenant_id, project_id, design_id, design_version_id, approval_request_id, revision,
                                     boq_number, boq_status, submitted_by, submitted_at, rule_version, content_hash, origin,
                                     rule_params, currency, total_cost, warnings, role, sequence, parent_boq_id)
            VALUES (:tid, :proj, :d, :v, :r, :rev, :no, :st, :by, :at, :rules, :h, 'submitted', CAST(:params AS jsonb),
                    :cur, :amount, CAST(:warn AS jsonb), :role, :seq, :parent)
            RETURNING id
        """), {**p, **head, "proj": project_id, "d": request.design_id, "v": request.subject_id, "rev": request.revision,
               "no": num.number, "st": STATUS.get(request.status, "submitted"), "by": request.submitted_by,
               "at": request.submitted_at, "role": num.role, "seq": num.seq, "parent": num.parent})).scalar_one()
    elif existing.boq_status == "submitted":
        await db.execute(text("""
            UPDATE project_boq SET rule_version = :rules, content_hash = :h, rule_params = CAST(:params AS jsonb),
                   currency = :cur, total_cost = :amount, warnings = CAST(:warn AS jsonb), updated_at = now()
            WHERE id = :b
        """), {**head, "b": boq_id})
    else:
        # decided and unchanged (checked above): the record stays exactly as it was decided
        return {"id": str(boq_id), "lines": len(lines), "priced": len(priced.lines), "content_hash": digest,
                "rule_version": None, "unchanged": True}

    records = [dict(key=ln.key, source="design", code=ln.code, item=ln.item, q=ln.quantity, unit=ln.unit, grp=ln.group,
                    origin=ln.origin, rule=ln.rule, buy=ln.purchase, pieces=ln.pieces, fibres=ln.fiber_count, product=None,
                    rate=None, total=None, rate_date=None, rate_source=None, template=None, note=None, sources=ln.sources)
               for ln in lines]
    records += [dict(key=ln.key, source="product", code=ln.product.code, item=ln.product.name, q=ln.quantity,
                     unit=ln.product.unit, grp=boq_pricing.PRICED_GROUP[ln.origin], origin=ln.origin, rule=ln.rule, buy=True,
                     pieces=None, fibres=None, product=ln.product.id, rate=ln.rate, total=ln.total,
                     rate_date=ln.product.rate_date, rate_source="catalogue" if ln.rate is not None else None,
                     template=ln.template.id if ln.template else None, note=ln.note, sources=ln.sources)
                for ln in priced.lines]
    keys = [r["key"] for r in records]
    await db.execute(text("DELETE FROM boq_items WHERE boq_id = :b AND NOT (line_key = ANY(:k))"), {"b": boq_id, "k": keys})
    for rec in records:
        item_id = (await db.execute(text("""
            INSERT INTO boq_items (tenant_id, boq_id, item_source, item_code, item_name, quantity, unit, line_key, group_name,
                                   origin, rule, purchase, pieces, fiber_count, product_id, unit_cost, total_cost,
                                   rate_date, rate_source, template_id, notes)
            VALUES (:tid, :b, :source, :code, :item, :q, :unit, :key, :grp, :origin, :rule, :buy, :pieces, :fibres,
                    CAST(:product AS uuid), :rate, :total, :rate_date, :rate_source, CAST(:template AS uuid), :note)
            ON CONFLICT (boq_id, line_key) DO UPDATE SET
                item_source = EXCLUDED.item_source, item_code = EXCLUDED.item_code, item_name = EXCLUDED.item_name,
                quantity = EXCLUDED.quantity, unit = EXCLUDED.unit, group_name = EXCLUDED.group_name,
                origin = EXCLUDED.origin, rule = EXCLUDED.rule, purchase = EXCLUDED.purchase, pieces = EXCLUDED.pieces,
                fiber_count = EXCLUDED.fiber_count, product_id = EXCLUDED.product_id, unit_cost = EXCLUDED.unit_cost,
                total_cost = EXCLUDED.total_cost, rate_date = EXCLUDED.rate_date, rate_source = EXCLUDED.rate_source,
                template_id = EXCLUDED.template_id, notes = EXCLUDED.notes,
                updated_at = CASE WHEN (boq_items.quantity, boq_items.item_name, boq_items.rule, boq_items.purchase,
                                        boq_items.unit_cost)
                                       IS DISTINCT FROM (EXCLUDED.quantity, EXCLUDED.item_name, EXCLUDED.rule,
                                                         EXCLUDED.purchase, EXCLUDED.unit_cost)
                                  THEN now() ELSE boq_items.updated_at END
            RETURNING id
        """), {"tid": tid, "b": boq_id, **{k: v for k, v in rec.items() if k != "sources"}})).scalar_one()
        ids = [s.feature_id for s in rec["sources"]]
        await db.execute(text("DELETE FROM boq_item_sources WHERE boq_item_id = :i AND NOT (feature_id = ANY(CAST(:f AS uuid[])))"),
                         {"i": item_id, "f": ids})
        for s in rec["sources"]:
            await db.execute(text("""
                INSERT INTO boq_item_sources (tenant_id, boq_item_id, feature_kind, feature_id, lineage_id, quantity)
                VALUES (:tid, :i, :k, :f, :l, :q)
                ON CONFLICT (boq_item_id, feature_id) DO UPDATE SET
                    feature_kind = EXCLUDED.feature_kind, lineage_id = EXCLUDED.lineage_id, quantity = EXCLUDED.quantity
            """), {"tid": tid, "i": item_id, "k": s.kind, "f": s.feature_id, "l": s.lineage_id, "q": s.quantity})
    return {"id": str(boq_id), "lines": len(lines), "priced": len(priced.lines), "content_hash": digest,
            "rule_version": boq_lines.RULE_VERSION, "amount": str(amount), "currency": cur}


async def set_status(db: AsyncSession, request_id: Any, request_status: str, by: Any = None) -> None:
    """Mirror the approval request's status on its baseline (no-op for a request without one)."""
    st = STATUS[request_status]
    await db.execute(text("""
        UPDATE project_boq SET boq_status = CAST(:s AS varchar), updated_at = now(),
               approved_by = CASE WHEN :approved THEN CAST(:by AS uuid) ELSE approved_by END,
               approved_at = CASE WHEN :approved THEN clock_timestamp() ELSE approved_at END,
               -- approved = released to finance, stores, audit and deployment (DC-18)
               released_by = CASE WHEN :approved THEN CAST(:by AS uuid) ELSE released_by END,
               released_at = CASE WHEN :approved THEN clock_timestamp() ELSE released_at END
        WHERE approval_request_id = :r
    """), {"s": st, "approved": st == "approved", "by": by, "r": request_id})


async def baseline(db: AsyncSession, tid: uuid.UUID, request_id: Any) -> dict[str, Any] | None:
    """The baseline of a request: header, lines (Decimal quantities as strings) and each line's sources."""
    b = (await db.execute(text("""
        SELECT id, design_id, design_version_id, approval_request_id, revision, boq_number, boq_status, rule_version,
               content_hash, origin, rule_params, currency, total_cost, warnings, role, sequence, released_at
        FROM project_boq WHERE approval_request_id = :r AND tenant_id = :tid
    """), {"r": request_id, "tid": tid})).first()
    if b is None:
        return None
    items = (await db.execute(text("""
        SELECT id, line_key, group_name, item_name, item_code, quantity, unit, origin, rule, purchase, pieces, fiber_count,
               item_source, product_id, unit_cost, total_cost, rate_date, rate_source, template_id, notes
        FROM boq_items WHERE boq_id = :b ORDER BY item_source, group_name, item_name, line_key
    """), {"b": b.id})).all()
    srcs: dict[Any, list[dict[str, Any]]] = {}
    for s in (await db.execute(text("""
        SELECT boq_item_id, feature_kind, feature_id::text AS feature_id, lineage_id::text AS lineage_id, quantity
        FROM boq_item_sources WHERE boq_item_id = ANY(:ids) ORDER BY feature_id
    """), {"ids": [i.id for i in items]})).all():
        srcs.setdefault(s.boq_item_id, []).append({"kind": s.feature_kind, "feature_id": s.feature_id,
                                                   "lineage_id": s.lineage_id, "quantity": str(s.quantity)})
    return {"id": str(b.id), "design_id": str(b.design_id), "design_version_id": str(b.design_version_id),
            "approval_request_id": str(b.approval_request_id), "revision": b.revision, "boq_number": b.boq_number,
            "status": b.boq_status, "rule_version": b.rule_version, "content_hash": b.content_hash, "origin": b.origin,
            "allowances": b.rule_params, "currency": b.currency, "role": b.role, "sequence": b.sequence,
            "released_at": b.released_at.isoformat() if b.released_at else None,
            "amount": None if b.total_cost is None else str(b.total_cost), "warnings": b.warnings or [],
            "rules": boq_lines.RULES,
            "lines": [{"id": str(i.id), "key": i.line_key, "group": i.group_name, "item": i.item_name, "code": i.item_code,
                       "quantity": str(i.quantity), "unit": i.unit, "origin": i.origin, "rule": i.rule,
                       "purchase": i.purchase, "pieces": i.pieces, "fiber_count": i.fiber_count,
                       "kind": "priced" if i.item_source == "product" else "engineering",
                       "product_id": str(i.product_id) if i.product_id else None,
                       "rate": None if i.unit_cost is None else str(i.unit_cost),
                       "total": None if i.total_cost is None else str(i.total_cost),
                       "rate_date": i.rate_date.isoformat() if i.rate_date else None, "rate_source": i.rate_source,
                       "template_id": str(i.template_id) if i.template_id else None, "note": i.notes,
                       "sources": srcs.get(i.id, [])} for i in items]}


async def list_baselines(db: AsyncSession, tid: uuid.UUID, status_: str | None = None, q: str | None = None,
                         project_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    """The BOQ Manager's list (chunk 2.5): every submitted BOQ, newest first, with what a reader filters on."""
    rows = (await db.execute(text("""
        SELECT b.approval_request_id::text AS request_id, b.id::text AS id, b.boq_number, b.revision, b.boq_status AS status,
               b.total_cost AS amount, b.currency, coalesce(jsonb_array_length(b.warnings), 0) AS warnings, b.origin,
               b.submitted_at, b.approved_at, b.role, b.sequence, b.released_at,
               (SELECT pb.boq_number FROM project_boq pb WHERE pb.id = b.parent_boq_id) AS parent_number,
               d.id::text AS design_id, d.name AS design_name, p.id::text AS project_id,
               p.name AS project_name, v.version_no
        FROM project_boq b
        JOIN designs d ON d.id = b.design_id
        JOIN projects p ON p.id = b.project_id
        LEFT JOIN design_versions v ON v.id = b.design_version_id
        WHERE b.tenant_id = :t AND b.approval_request_id IS NOT NULL
          AND (CAST(:st AS varchar) IS NULL OR b.boq_status = CAST(:st AS varchar))
          AND (CAST(:proj AS uuid) IS NULL OR b.project_id = CAST(:proj AS uuid))
          AND (CAST(:q AS text) IS NULL OR b.boq_number ILIKE '%' || :q || '%' OR d.name ILIKE '%' || :q || '%'
               OR p.name ILIKE '%' || :q || '%')
        ORDER BY b.submitted_at DESC NULLS LAST, b.created_at DESC
        LIMIT :lim
    """), {"t": tid, "st": status_ or None, "proj": project_id or None, "q": (q or "").strip() or None,
           "lim": max(1, min(limit, 500))})).all()
    out = []
    for r in rows:
        d = dict(r._mapping)
        d["amount"] = None if d["amount"] is None else str(d["amount"])
        for k in ("submitted_at", "approved_at", "released_at"):
            d[k] = d[k].isoformat() if d[k] else None
        out.append(d)
    return out


async def chain(db: AsyncSession, tid: uuid.UUID, baseline_id: Any) -> dict[str, Any]:
    """A BOQ's place in its project's chain (chunk 2.6): every BOQ of the project in order, its parent, and the
    changes against that parent (complete BOQs compared line by line: priced by product, engineering by line)."""
    me = (await db.execute(text("""
        SELECT id, project_id, parent_boq_id, role, sequence FROM project_boq WHERE id = :b AND tenant_id = :t
    """), {"b": baseline_id, "t": tid})).one()
    members = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT id::text AS id, approval_request_id::text AS request_id, boq_number, role, sequence, boq_status AS status,
               parent_boq_id::text AS parent_id, total_cost AS amount, currency, released_at
        FROM project_boq WHERE project_id = :p AND tenant_id = :t AND approval_request_id IS NOT NULL
        ORDER BY sequence NULLS LAST, created_at
    """), {"p": me.project_id, "t": tid})).all()]
    for m in members:
        m["amount"] = None if m["amount"] is None else str(m["amount"])
        m["released_at"] = m["released_at"].isoformat() if m["released_at"] else None
    out: dict[str, Any] = {"role": me.role, "sequence": me.sequence, "members": members, "parent": None, "changes": None}
    if me.parent_boq_id is None:
        return out
    parent = next((m for m in members if m["id"] == str(me.parent_boq_id)), None)
    out["parent"] = parent

    async def lines(bid: Any) -> list[Any]:
        return (await db.execute(text("""
            SELECT line_key, item_source, item_code, item_name, product_id, quantity, unit, unit_cost, total_cost
            FROM boq_items WHERE boq_id = :b
        """), {"b": bid})).all()
    mine, theirs = await lines(me.id), await lines(me.parent_boq_id)

    def keyed(rows: list[Any], source: str) -> dict[str, Any]:
        if source == "product":   # a product may come from the design, a template and by hand: compare per product
            agg: dict[str, dict[str, Any]] = {}
            for r in rows:
                if r.item_source != "product":
                    continue
                a = agg.setdefault(str(r.product_id), {"code": r.item_code, "item": r.item_name, "unit": r.unit,
                                                        "quantity": 0, "total": 0, "rate": r.unit_cost})
                a["quantity"] += r.quantity
                a["total"] += r.total_cost or 0
            return agg
        return {r.line_key: {"code": r.item_code, "item": r.item_name, "unit": r.unit, "quantity": r.quantity}
                for r in rows if r.item_source == "design"}

    def diff(before: dict[str, Any], after: dict[str, Any], money: bool) -> list[dict[str, Any]]:
        rows = []
        for k in sorted(set(before) | set(after), key=lambda k: (after.get(k) or before.get(k))["item"]):
            b, a = before.get(k), after.get(k)
            qb, qa = (b or {}).get("quantity", 0), (a or {}).get("quantity", 0)
            tb, ta = (b or {}).get("total", 0), (a or {}).get("total", 0)
            if qb == qa and (not money or tb == ta):
                continue
            ref = a or b
            row = {"code": ref["code"], "item": ref["item"], "unit": ref["unit"],
                   "kind": "added" if b is None else "removed" if a is None else "changed",
                   "before": str(qb), "after": str(qa), "change": str(qa - qb)}
            if money:
                row |= {"total_before": str(tb), "total_after": str(ta), "total_change": str(ta - tb),
                        "rate_before": None if b is None or b["rate"] is None else str(b["rate"]),
                        "rate_after": None if a is None or a["rate"] is None else str(a["rate"])}
            rows.append(row)
        return rows

    priced = diff(keyed(theirs, "product"), keyed(mine, "product"), True)
    eng = diff(keyed(theirs, "design"), keyed(mine, "design"), False)
    amounts = (await db.execute(text("SELECT (SELECT total_cost FROM project_boq WHERE id = :p) AS before, "
                                     "(SELECT total_cost FROM project_boq WHERE id = :m) AS after"),
                                {"p": me.parent_boq_id, "m": me.id})).one()
    out["changes"] = {"priced": priced, "engineering": eng,
                      "amount_before": None if amounts.before is None else str(amounts.before),
                      "amount_after": None if amounts.after is None else str(amounts.after),
                      "amount_change": None if amounts.before is None or amounts.after is None
                      else str(amounts.after - amounts.before)}
    return out
