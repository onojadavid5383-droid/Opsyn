# ============================================================
# OPSYN — network/timeline.py
# Chunk 5.1: one live asset's (or cable's) history from construction to maintenance, in order, each step with who and
# when -- read from the records the lifecycle already keeps; nothing new is stored.
#
#   designed       the design it was drawn in (origin_design_id; design_id while not yet live), and its creation
#   released       the construction package it was released in (deployment_id) -- number, by whom, when
#   built          installed, each test with its result, verified (with an override reason when there was one)
#   field changes  accepted field submissions on it (moved, rerouted, substituted)
#   defects        raised on it, fixed, verified or waived
#   accepted       its package accepted as built
#   handover       every handover batch that touched it: the one that put it in service (ADD), and later ones from other
#                  designs that reused, changed or retired it (MODIFY / REUSE / RETIRE) -- the maintenance path
#   live edits     changes made directly to the live record afterwards (the audit trail, with the fields changed)
#
# Tenant-scoped throughout: every query filters on the caller's tenant; an id of another tenant is "not found".
# ============================================================

from __future__ import annotations

import datetime
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

TABLE = {"asset": "net_assets", "cable": "net_cables", "duct": "net_ducts"}       # ducts: chunk 5.2
TYPE = {"asset": "asset_type", "cable": "cable_category", "duct": "'DUCT'"}
# {col} is always qualified by the outer table's alias: unqualified, a name that users or staff_profiles also have
# (created_by, ...) binds to the inner table instead, and the lookup returns the wrong rows.
NAME = """(SELECT coalesce(nullif(trim(sp.first_name || ' ' || sp.last_name), ''), u.username)
           FROM users u LEFT JOIN staff_profiles sp ON sp.user_id = u.id WHERE u.id = {col})"""
CHANGE_WORD = {"ADD": "Put in service", "MODIFY": "Changed", "REUSE": "Reused", "RETIRE": "Retired"}
SUBMISSION_WORD = {"ASSET_POSITION": "Position corrected from the field", "CABLE_ROUTE": "Route corrected from the field",
                   "SUBSTITUTION": "Substituted in the field", "CONNECTION": "Connection changed in the field"}


def _iso(v: Any) -> str | None:
    return v.isoformat() if v is not None else None


# Order: by lifecycle phase first (a step can't precede the one it depends on, whatever the clocks say -- e.g. steps
# stamped with the transaction time vs. the audit's clock time), then by time, then by step within the build phase.
# Tests, defects and field changes come between installation and verification (verification needs them settled), in
# time order among themselves.
PHASE = {"designed": (0, 0), "released": (1, 0), "installed": (2, 0), "tested": (3, 0), "defect": (3, 0),
         "field_change": (3, 0), "verified": (4, 0), "accepted": (5, 0), "handover": (6, 0), "maintenance": (6, 0),
         "edit": (6, 0)}
EPOCH = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def _event(at: Any, kind: str, title: str, actor: str | None = None, detail: str | None = None, **ref: Any) -> dict[str, Any]:
    return {"_at": at, "at": _iso(at), "kind": kind, "title": title, "actor": actor, "detail": detail,
            **{k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in ref.items() if v is not None}}


def _key(e: dict[str, Any]) -> tuple:
    phase, step = PHASE[e["kind"]]
    return phase, e["_at"] or EPOCH, step


async def timeline(db: AsyncSession, tid: Any, kind: str, item_id: Any) -> dict[str, Any]:
    if kind not in TABLE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "kind must be asset, cable or duct")
    try:
        rid = uuid.UUID(str(item_id))
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found") from None
    typ = TYPE[kind]
    row = (await db.execute(text(f"""
        SELECT id, asset_code, {typ} AS typ, lifecycle_status, design_id, origin_design_id, deployment_id, created_at,
               installed_at, verified_at, verify_override_reason, deleted_at,
               {NAME.format(col='x.created_by')} AS created_by, {NAME.format(col='x.installed_by')} AS installed_by,
               {NAME.format(col='x.verified_by')} AS verified_by
        FROM {TABLE[kind]} x WHERE id = :i AND tenant_id = :t
    """), {"i": rid, "t": tid})).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    design_id = row.origin_design_id or row.design_id
    p = {"i": rid, "t": tid, "d": design_id, "dep": row.deployment_id}
    ev: list[dict[str, Any]] = []

    design = (await db.execute(text("""
        SELECT g.id, g.name, g.project_id, pr.name AS project FROM designs g LEFT JOIN projects pr ON pr.id = g.project_id
        WHERE g.id = :d AND g.tenant_id = :t
    """), p)).first() if design_id else None
    created = (await db.execute(text("""
        SELECT occurred_at, actor_label FROM network_audit_trail
        WHERE tenant_id = :t AND entity_id = :i AND action = 'create' ORDER BY occurred_at LIMIT 1
    """), p)).first()
    ev.append(_event(created.occurred_at if created else row.created_at, "designed",
                     f"Designed in {design.name}" if design else "Recorded in the network",
                     created.actor_label if created else row.created_by,
                     design.project if design else None,
                     design_id=design.id if design else None, project_id=design.project_id if design else None))

    pkg = (await db.execute(text(f"""
        SELECT id, package_number, label, status, started_at, accepted_at, promoted_at,
               {NAME.format(col='x.started_by')} AS started_by, {NAME.format(col='x.accepted_by')} AS accepted_by
        FROM deployments x WHERE id = :dep AND tenant_id = :t
    """), p)).first() if row.deployment_id else None
    if pkg:
        ev.append(_event(pkg.started_at, "released", f"Released in package {pkg.package_number}", pkg.started_by,
                         pkg.label, package_id=pkg.id, package_number=pkg.package_number))
    if row.installed_at:
        ev.append(_event(row.installed_at, "installed", "Installed", row.installed_by))
    for t in (await db.execute(text(f"""
        SELECT test_kind, result, note, tested_at, {NAME.format(col='x.tested_by')} AS who,
               (SELECT count(*) FROM field_evidence e WHERE e.test_id = x.id AND e.status = 'COMPLETE') AS evidence
        FROM field_tests x WHERE target_id = :i AND tenant_id = :t ORDER BY tested_at
    """), p)).all():
        ev.append(_event(t.tested_at, "tested", f"{t.test_kind.replace('_', ' ').capitalize()} test {'passed' if t.result == 'PASS' else 'failed'}", t.who,
                         "; ".join(x for x in (t.note, f"{t.evidence} evidence" if t.evidence else None) if x) or None))
    if row.verified_at:
        ev.append(_event(row.verified_at, "verified", "Verified", row.verified_by,
                         f"Override: {row.verify_override_reason}" if row.verify_override_reason else None))
    for s in (await db.execute(text(f"""
        SELECT kind, status, reviewed_at, review_note, {NAME.format(col='x.reviewed_by')} AS who,
               {NAME.format(col='x.submitted_by')} AS submitter
        FROM field_submissions x WHERE target_id = :i AND tenant_id = :t AND status = 'ACCEPTED' ORDER BY reviewed_at
    """), p)).all():
        ev.append(_event(s.reviewed_at, "field_change", SUBMISSION_WORD.get(s.kind, s.kind.title()), s.who,
                         f"Reported by {s.submitter}" + (f"; {s.review_note}" if s.review_note else "")))
    for f in (await db.execute(text(f"""
        SELECT severity, status, description, raised_at, fixed_at, verified_at, waived_at, fix_note, waive_reason,
               {NAME.format(col='x.raised_by')} AS raised_by, {NAME.format(col='x.fixed_by')} AS fixed_by,
               {NAME.format(col='x.verified_by')} AS verified_by, {NAME.format(col='x.waived_by')} AS waived_by
        FROM field_defects x WHERE target_id = :i AND tenant_id = :t ORDER BY raised_at
    """), p)).all():
        word = "Blocking defect" if f.severity == "BLOCKING" else "Minor defect"
        ev.append(_event(f.raised_at, "defect", f"{word} raised", f.raised_by, f.description))
        if f.fixed_at:
            ev.append(_event(f.fixed_at, "defect", f"{word} fixed", f.fixed_by, f.fix_note))
        if f.verified_at:
            ev.append(_event(f.verified_at, "defect", f"{word}: fix verified", f.verified_by))
        if f.waived_at:
            ev.append(_event(f.waived_at, "defect", f"{word} waived", f.waived_by, f.waive_reason))
    if pkg and pkg.accepted_at:
        ev.append(_event(pkg.accepted_at, "accepted", f"Accepted as built with {pkg.package_number}", pkg.accepted_by,
                         package_id=pkg.id, package_number=pkg.package_number))

    # every handover that touched it -- its own (ADD) and later ones from other designs (the maintenance path)
    batches = (await db.execute(text(f"""
        SELECT h.id, h.published_at, h.design_id, g.name AS design, d.package_number, d.id AS package_id,
               {NAME.format(col='h.published_by')} AS who, m->>'change_kind' AS change
        FROM handover_batches h
        CROSS JOIN LATERAL jsonb_array_elements(h.result->'handover'->'id_map') m
        JOIN deployments d ON d.id = h.deployment_id
        LEFT JOIN designs g ON g.id = h.design_id
        WHERE h.tenant_id = :t AND m->>'operational_id' = :s AND m->>'kind' = :k
        ORDER BY h.published_at
    """), {**p, "s": str(rid), "k": kind})).all()
    for b in batches:
        own = b.design_id == design_id and b.change == "ADD"
        ev.append(_event(b.published_at, "handover" if own else "maintenance",
                         CHANGE_WORD.get(b.change, b.change.title()) + f" by handover of {b.package_number}", b.who,
                         None if own else f"from {b.design}", batch_id=b.id, package_id=b.package_id,
                         package_number=b.package_number, design_id=b.design_id))
    # changes made to the live record directly (no design involved), after it went live. A handover changing a live
    # record writes the same kind of row (no design on it), but in the transaction that writes the handover's own
    # "promoted" summary -- rows of one transaction share xmin -- so those are the handover's, shown above, not edits.
    live_from = batches[0].published_at if batches else None
    for a in (await db.execute(text("""
        SELECT n.occurred_at, n.actor_label, n.action, n.changed_fields, n.new_data FROM network_audit_log n
        WHERE n.tenant_id = :t AND n.entity_id = :i AND n.design_id IS NULL
          AND n.action IN ('update', 'lifecycle', 'move', 'delete', 'maintenance')
          AND (CAST(:after AS timestamptz) IS NULL OR n.occurred_at > CAST(:after AS timestamptz))
          AND NOT EXISTS (SELECT 1 FROM network_audit_log h
                          WHERE h.tenant_id = :t AND h.entity_type = 'design' AND h.action = 'promoted'
                            AND h.xmin = n.xmin)
        ORDER BY n.occurred_at
    """), {**p, "after": live_from})).all():
        fields = [f for f in (a.changed_fields or []) if f not in ("updated_at", "updated_by")]
        if a.action == "maintenance":                    # chunk 5.5: a published maintenance change set, with provenance
            pv = (a.new_data or {}).get("provenance") or {}
            after = {k: v for k, v in (a.new_data or {}).items() if k != "provenance" and k != "geometry"}
            what = ", ".join(f"{k} {v}" for k, v in after.items()) or ("moved" if "geom" in fields else None)
            ev.append(_event(a.occurred_at, "maintenance", f"Changed by maintenance ticket {pv.get('ticket') or ''}".strip(),
                             a.actor_label, "; ".join(x for x in (what, pv.get("reason"),
                                                                  f"approved by {pv['approved_by']}" if pv.get("approved_by") else None)
                                                      if x), change_set=pv.get("change_set"), ticket=pv.get("ticket")))
            continue
        if a.action == "update" and not fields:
            continue
        title = {"update": "Edited", "lifecycle": "Status changed", "move": "Moved", "delete": "Removed"}[a.action]
        ev.append(_event(a.occurred_at, "edit", title, a.actor_label, ", ".join(fields) or None))

    ev.sort(key=_key)
    for e in ev:
        del e["_at"]
    return {"kind": kind, "id": str(row.id), "code": row.asset_code, "type": row.typ, "status": row.lifecycle_status,
            "live": row.design_id is None and row.deleted_at is None, "events": ev}
