# ============================================================
# OPSYN DESIGN VALIDATION SERVICE — app/modules/design/validation_service.py
#
# Structured issues for a design's working set (plan §VALIDATION CONTRACT):
# {id, severity ERROR|WARNING|INFO, code, rule, message, asset_id,
#  cable_id, geometry, metadata}. Every run replaces the design's issues.
#
# The FTTx engine's own validators are hard gates inside a run (they raise
# on the first violation), so this service applies the engine's RULE VALUES
# — from the design's FTTXConfig and capacity profile — to every object and
# reports all of them:
#
#   DROP_TOO_LONG       drop cable > max_box_to_customer_distance (+tol)  ERROR
#   B2B_TOO_LONG        box-to-box / distribution > max_box_to_box        ERROR
#   B2B_LENGTH_EXCEPTION  a box-to-box hop over the limit that the engine  WARNING
#                       documented as a costed exception (length_exception
#                       attributes) and that is no longer than documented;
#                       the engine requires engineering sign-off, which is
#                       the design review (decision DC-15, chunk 0.8)
#   FAT_OVER_CAPACITY   FAT customers > its ports (or the engine's 8)     ERROR
#   FDT_TOO_MANY_FATS   FATs fed > profile.max_fat_per_fdt                ERROR
#   FDT_OVER_CAPACITY   customers under an FDT > profile.max_fdt_capacity ERROR
#   WING_TOO_LONG       FATs in one wing > profile.max_fat_per_wing       ERROR
#   FAT_NOT_FED         FAT with no FDT feeding it, directly or up its    ERROR
#                       cascade chain (FDT → FAT → FAT …)
#   FAT_MULTIPLE_FEEDS  FAT fed from more than one box                    ERROR
#   CASCADE_LOOP        FATs feeding each other round in a loop           ERROR
#   CASCADE_FROM_TERMINAL  sequential cascading: a 1:8 (or 1:16) FAT      ERROR
#                       feeds another FAT — it ends the wing
#   CASCADE_NOT_ALLOWED one-to-many cascading: a FAT feeds another FAT    ERROR
#   FDT_TOO_MANY_WINGS  sequential: a hand-placed FDT starts more wings   ERROR
#                       than its splitter has (1:2 → 2, 1:2 dual/1:4 → 4,
#                       1:4 dual → 8); cascade_rules.py
#   FDT_NOT_FED         FDT with nothing feeding it                       WARNING
#   CABLE_UNLINKED      cable with an end not attached to an asset        WARNING
#                       (a drop needs only its FAT end; a feeder from a
#                       named pickup point only its closure end)
#   HAND_DRAWN_ROUTE    cable geometry drawn by hand, not road-routed     WARNING
#   REUSED_ASSET_GONE   a live asset the design reuses, changes or        ERROR
#                       retires was deleted, retired or is no longer in
#                       the live network
#   LIVE_ASSET_CHANGED  a live asset the design proposes to change or     ERROR
#                       retire changed in the live network since
#   RETIRED_ASSET_IN_USE  an asset proposed for retirement still carries  ERROR
#                       cables, connections or child devices (live or in
#                       this design)
#   MODIFY_BELOW_USED   proposed capacity below the asset's used capacity ERROR
#   RETIRE_NOT_ALLOWED  asset proposed for retirement is not active or   ERROR
#                       faulty (lifecycle: only those may be retired)
#   OUTSIDE_BOUNDARY    asset / cable outside the design boundary         WARNING
#   HOMEPASS_UNREACHED  homepasses beyond drop reach of every FAT         WARNING
#   NO_BOUNDARY / NO_ROADS / EMPTY_DESIGN                                  INFO
#
# A design can be submitted for review only with no ERRORs (Phase 9).
# ============================================================

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design import cascade_rules
from app.modules.fttx_designer.config_io import config_from_dict
from app.modules.fttx_designer.engine.config import MAX_CUSTOMERS_PER_FAT, get_capacity_profile

SEVERITY_ORDER = {"ERROR": 0, "WARNING": 1, "INFO": 2}


# What the design does with each referenced live asset (design_asset_refs, 0112/0113), and what has gone wrong
# with it since. Shared by validation (ERRORs) and by release and handover (409), so all three agree.
KIND_DOES = {"REUSE": "reused", "MODIFY": "to be changed", "RETIRE": "to be retired"}
ASSET_CHANGE_PROBLEMS_SQL = """
SELECT a.id AS asset_id, a.asset_code, r.change_kind,
       CASE WHEN a.deleted_at IS NOT NULL THEN 'deleted'
            WHEN a.lifecycle_status = 'RETIRED' THEN 'retired'
            WHEN a.design_id IS NOT NULL THEN 'no longer in the live network' END AS gone,
       (r.change_kind <> 'REUSE' AND a.updated_at IS DISTINCT FROM r.base_updated_at) AS stale,
       CASE WHEN r.change_kind = 'RETIRE' AND a.lifecycle_status NOT IN ('ACTIVE', 'FAULTY', 'RETIRED')
            THEN a.lifecycle_status END AS not_retirable,
       CASE WHEN r.change_kind = 'MODIFY' AND (r.proposed->>'capacity') IS NOT NULL AND a.used_capacity IS NOT NULL
                 AND (r.proposed->>'capacity')::int < a.used_capacity THEN a.used_capacity END AS used_over,
       CASE WHEN r.change_kind = 'RETIRE' THEN
         (SELECT count(*) FROM net_cables c WHERE c.tenant_id = r.tenant_id AND c.deleted_at IS NULL
              AND c.lifecycle_status <> 'RETIRED' AND (c.design_id IS NULL OR c.design_id = r.design_id)
              AND (c.source_asset_id = a.id OR c.dest_asset_id = a.id))
       + (SELECT count(*) FROM net_connections k WHERE k.tenant_id = r.tenant_id AND k.deleted_at IS NULL
              AND k.lifecycle_status <> 'RETIRED' AND (k.design_id IS NULL OR k.design_id = r.design_id)
              AND (k.source_asset_id = a.id OR k.dest_asset_id = a.id))
       + (SELECT count(*) FROM net_assets ch WHERE ch.tenant_id = r.tenant_id AND ch.deleted_at IS NULL
              AND ch.lifecycle_status <> 'RETIRED' AND (ch.design_id IS NULL OR ch.design_id = r.design_id)
              AND ch.parent_id = a.id) END AS in_use
FROM design_asset_refs r JOIN net_assets a ON a.id = r.asset_id
WHERE r.design_id = :d
ORDER BY a.asset_code
"""


async def asset_change_problems(db: AsyncSession, design_id: Any) -> list[dict[str, Any]]:
    """Every problem with the live assets the design reuses, changes or retires: {asset_id, asset_code, code, problem}.
    `problem` completes "<code> is ..." / "<code> ..." for the release and handover refusals."""
    out: list[dict[str, Any]] = []
    for r in (await db.execute(text(ASSET_CHANGE_PROBLEMS_SQL), {"d": design_id})).all():
        does = KIND_DOES[r.change_kind]
        base = {"asset_id": r.asset_id, "asset_code": r.asset_code, "change_kind": r.change_kind}
        if r.gone:
            out.append({**base, "code": "REUSED_ASSET_GONE", "problem": f"is {r.gone}",
                        "message": f"{r.asset_code} is {does} by this design but is {r.gone}; "
                                   + ("withdraw the retirement." if r.change_kind == "RETIRE"
                                      else "reference another asset or design a new one.")})
            continue
        if r.stale:
            out.append({**base, "code": "LIVE_ASSET_CHANGED", "problem": "changed in the live network since the proposal",
                        "message": f"{r.asset_code} is {does} by this design but has changed in the live network since; "
                                   "review it, withdraw the proposal and propose it again."})
        if r.not_retirable:
            out.append({**base, "code": "RETIRE_NOT_ALLOWED", "problem": f"is {r.not_retirable.lower()}",
                        "message": f"{r.asset_code} is to be retired but is {r.not_retirable.lower()}; only an active "
                                   "or faulty asset can be retired."})
        if r.used_over is not None:
            out.append({**base, "code": "MODIFY_BELOW_USED", "problem": f"already uses {r.used_over}",
                        "message": f"The proposed capacity of {r.asset_code} is below the {r.used_over} it already uses."})
        if r.in_use:
            out.append({**base, "code": "RETIRED_ASSET_IN_USE",
                        "problem": f"still carries {r.in_use} cables, connections or devices",
                        "message": f"{r.asset_code} is to be retired but still carries {r.in_use} cables, connections or "
                                   "devices (live or in this design); move or retire them first."})
    return out


def _issue(severity: str, code: str, message: str, *, rule: str | None = None, asset_id: Any = None,
           cable_id: Any = None, geom: str | None = None, **meta: Any) -> dict[str, Any]:
    return {"severity": severity, "code": code, "rule": rule, "message": message,
            "asset_id": str(asset_id) if asset_id else None, "cable_id": str(cable_id) if cable_id else None,
            "geometry": json.loads(geom) if geom else None, "metadata": meta}


async def run_checks(db: AsyncSession, tid: uuid.UUID, design: Any) -> list[dict[str, Any]]:
    cfg = config_from_dict(design.engine_config or {})
    profile = get_capacity_profile(cfg.pon_architecture)
    p = {"d": design.id, "tid": tid}
    issues: list[dict[str, Any]] = []

    counts = (await db.execute(text("""
        SELECT (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL) AS assets,
               (SELECT count(*) FROM net_cables WHERE design_id = :d AND deleted_at IS NULL) AS cables,
               (SELECT count(*) FROM design_inputs WHERE design_id = :d AND layer_key = 'road') AS roads,
               (SELECT boundary IS NOT NULL FROM designs WHERE id = :d) AS has_boundary,
               (SELECT count(*) FROM design_asset_refs WHERE design_id = :d) AS refs
    """), p)).one()
    if not counts.has_boundary:
        issues.append(_issue("INFO", "NO_BOUNDARY", "No boundary is drawn yet; the design area is not defined."))
    if not counts.roads:
        issues.append(_issue("INFO", "NO_ROADS", "No roads are uploaded; cables cannot be routed along roads."))
    # ── Live assets reused, changed or retired (chunks 1.4, 1.5c) ──
    # Checked before the empty-design return: a design may only change or retire live assets
    for r in await asset_change_problems(db, design.id):
        issues.append(_issue("ERROR", r["code"], r["message"], rule="live_asset_change", asset_id=r["asset_id"],
                             change_kind=r["change_kind"]))
    if not counts.assets and not counts.cables:
        if not counts.refs:
            issues.append(_issue("INFO", "EMPTY_DESIGN", "The design has no assets or cables yet."))
        return issues

    # ── Cable lengths (engine distance rules) ────────────────
    drop_max = cfg.max_box_to_customer_distance + cfg.drop_length_tolerance
    b2b_max = cfg.max_box_to_box_distance + cfg.drop_length_tolerance
    for r in (await db.execute(text("""
        SELECT id, asset_code, cable_category, length_m::float8 AS len, route_method,
               source_asset_id, dest_asset_id, ST_AsGeoJSON(geom, 7) AS g, attributes->>'pickup' AS pickup,
               attributes->>'length_exception' AS lx, (attributes->>'length_limit_m')::float8 AS lx_limit,
               (attributes->>'length_excess_m')::float8 AS lx_excess,
               (attributes->>'exception_cost_estimate')::float8 AS lx_cost, attributes->>'hand_drawn' AS hand
        FROM net_cables WHERE design_id = :d AND tenant_id = :tid AND deleted_at IS NULL
    """), p)).all():
        if r.cable_category == "DROP" and (r.len or 0) > drop_max:
            issues.append(_issue("ERROR", "DROP_TOO_LONG",
                                 f"Drop {r.asset_code} is {r.len:.0f} m; the limit is {cfg.max_box_to_customer_distance:.0f} m.",
                                 rule="max_box_to_customer_distance", cable_id=r.id, geom=r.g, length_m=r.len, limit_m=drop_max))
        # A hop the engine documented as a costed exception stays reviewable
        # (WARNING) only while it is no longer than documented; lengthening it
        # afterwards, or any undocumented over-length hop, is an ERROR.
        documented = (r.lx == "true" and r.lx_limit is not None and r.lx_excess is not None
                      and (r.len or 0) <= r.lx_limit + r.lx_excess + cfg.drop_length_tolerance)
        if r.cable_category in ("BOX_TO_BOX", "DISTRIBUTION") and (r.len or 0) > b2b_max and documented:
            issues.append(_issue("WARNING", "B2B_LENGTH_EXCEPTION",
                                 f"{r.asset_code} runs {r.len:.0f} m between boxes, {r.lx_excess:.0f} m over the "
                                 f"{r.lx_limit:.0f} m limit: a documented engineering exception"
                                 + (f" (estimated extra cost {r.lx_cost:,.0f})" if r.lx_cost else "")
                                 + "; it needs sign-off in review.",
                                 rule="max_box_to_box_distance", cable_id=r.id, geom=r.g, length_m=r.len,
                                 limit_m=r.lx_limit, excess_m=r.lx_excess, cost_estimate=r.lx_cost))
        elif r.cable_category in ("BOX_TO_BOX", "DISTRIBUTION") and (r.len or 0) > b2b_max:
            issues.append(_issue("ERROR", "B2B_TOO_LONG",
                                 f"{r.asset_code} runs {r.len:.0f} m between boxes; the limit is {cfg.max_box_to_box_distance:.0f} m.",
                                 rule="max_box_to_box_distance", cable_id=r.id, geom=r.g, length_m=r.len, limit_m=b2b_max))
        # A drop's far end is the customer's premises (not an asset, D5); a feeder
        # starting at a named pickup point taps the backbone there (an input)
        if r.cable_category == "DROP":
            unlinked = not r.source_asset_id
        elif r.cable_category == "FEEDER" and r.pickup:
            unlinked = not r.dest_asset_id
        else:
            unlinked = not r.source_asset_id or not r.dest_asset_id
        if unlinked:
            issues.append(_issue("WARNING", "CABLE_UNLINKED",
                                 f"{r.asset_code} is not attached to an asset at {'either end' if not r.source_asset_id and not r.dest_asset_id else 'one end'}.",
                                 cable_id=r.id, geom=r.g))
        if r.route_method == "MANUAL_GEOMETRY":
            # why (attributes.hand_drawn, operations.py): no_roads, own_path, redrawn, no_route; older cables: unknown
            issues.append(_issue("WARNING", "HAND_DRAWN_ROUTE",
                                 f"{r.asset_code} is drawn by hand, not routed along the roads; check its length before ordering cable.",
                                 rule="route_method", cable_id=r.id, geom=r.g, reason=r.hand or "unknown"))

    # ── FAT / FDT capacity and feeding (engine capacity profile) ──
    fed = (await db.execute(text("""
        SELECT a.id, a.asset_code, a.capacity, a.attributes,
               coalesce(a.used_capacity, CASE WHEN a.attributes->>'customers' ~ '^[0-9]+$'
                                               THEN (a.attributes->>'customers')::int END, 0) AS customers,
               ST_AsGeoJSON(a.geom, 7) AS g,
               (SELECT f.id FROM net_assets f WHERE f.design_id = a.design_id AND f.asset_type = 'FDT'
                  AND f.deleted_at IS NULL AND lower(f.asset_code) = lower(a.attributes->>'parent_fdt_code') LIMIT 1) AS fdt_by_code
        FROM net_assets a
        WHERE a.design_id = :d AND a.tenant_id = :tid AND a.asset_type = 'FAT' AND a.deleted_at IS NULL
    """), p)).all()
    # Every box feeding a FAT of this design: the cascade graph (FDT → FAT → FAT …)
    feeds: dict[Any, list[Any]] = {}
    for k in (await db.execute(text("""
        SELECT k.dest_asset_id AS fat, s.id, s.asset_code, s.asset_type, s.attributes, s.creation_method
        FROM net_connections k
        JOIN net_assets t ON t.id = k.dest_asset_id AND t.design_id = :d AND t.asset_type = 'FAT' AND t.deleted_at IS NULL
        JOIN net_assets s ON s.id = k.source_asset_id AND s.deleted_at IS NULL
        WHERE k.deleted_at IS NULL AND s.asset_type IN ('FDT', 'FAT', 'SPLITTER')
        ORDER BY k.created_at, k.id
    """), p)).all():
        if all(x.id != k.id for x in feeds.get(k.fat, [])):
            feeds.setdefault(k.fat, []).append(k)

    def chain_fdt(fat_id: Any) -> tuple[Any, bool]:
        """(the FDT heading this FAT's chain or None, whether the chain loops back to this FAT)."""
        seen, todo, loop = {fat_id}, [fat_id], False
        while todo:
            cur = todo.pop(0)
            srcs = feeds.get(cur, [])
            fdt = next((s for s in srcs if s.asset_type == "FDT"), None)
            if fdt is not None:
                return fdt.id, loop
            for s in srcs:
                if s.asset_type == "FAT":
                    if s.id in seen:
                        loop = loop or s.id == fat_id
                    else:
                        seen.add(s.id)
                        todo.append(s.id)
        return None, loop

    m = cascade_rules.mode(design)
    per_fdt: dict[Any, list[Any]] = {}
    for f in fed:
        limit = f.capacity or MAX_CUSTOMERS_PER_FAT
        if f.customers > limit:
            issues.append(_issue("ERROR", "FAT_OVER_CAPACITY",
                                 f"{f.asset_code} serves {f.customers} customers; it has {limit} ports.",
                                 rule="fat_capacity", asset_id=f.id, geom=f.g, customers=f.customers, limit=limit))
        head, loop = chain_fdt(f.id)
        feeder = head or f.fdt_by_code
        if loop:
            issues.append(_issue("ERROR", "CASCADE_LOOP",
                                 f"{f.asset_code} is fed round a loop of FATs; a cascade runs one way from its FDT.",
                                 rule="cascade", asset_id=f.id, geom=f.g))
        if feeder is None:
            issues.append(_issue("ERROR", "FAT_NOT_FED", f"{f.asset_code} is not fed by any FDT.", asset_id=f.id, geom=f.g))
        else:
            per_fdt.setdefault(feeder, []).append(f)
        srcs = feeds.get(f.id, [])
        if len(srcs) > 1:
            issues.append(_issue("ERROR", "FAT_MULTIPLE_FEEDS",
                                 f"{f.asset_code} is fed from {len(srcs)} boxes ({', '.join(s.asset_code for s in srcs)}); "
                                 "a FAT takes one feed.", rule="cascade", asset_id=f.id, geom=f.g))
        for s in srcs:
            if s.asset_type != "FAT":
                continue
            if m == cascade_rules.ONE_TO_MANY:
                issues.append(_issue("ERROR", "CASCADE_NOT_ALLOWED",
                                     f"{s.asset_code} feeds {f.asset_code}, but this design uses one-to-many cascading: "
                                     "every FAT is fed directly by its FDT.", rule="cascade_architecture",
                                     asset_id=f.id, geom=f.g))
            elif cascade_rules.ends_cascade(s.attributes):
                issues.append(_issue("ERROR", "CASCADE_FROM_TERMINAL",
                                     f"{s.asset_code} is a {cascade_rules.ratio_label(s.attributes)} FAT and ends the cascade, "
                                     f"but it feeds {f.asset_code}. Only a 1:9 cascades onward.", rule="cascade_architecture",
                                     asset_id=f.id, geom=f.g, source=s.asset_code))

    for r in (await db.execute(text("""
        SELECT a.id, a.asset_code, a.attributes, a.creation_method, ST_AsGeoJSON(a.geom, 7) AS g,
               EXISTS (SELECT 1 FROM net_connections k WHERE k.dest_asset_id = a.id AND k.deleted_at IS NULL) AS has_feed
        FROM net_assets a WHERE a.design_id = :d AND a.tenant_id = :tid AND a.asset_type = 'FDT' AND a.deleted_at IS NULL
    """), p)).all():
        fats = per_fdt.get(r.id, [])
        # A hand-placed FDT's limits follow its own splitter: sequential = wings x FATs per wing;
        # one to many = the profile's, doubled for a dual FDT. Engine FDTs keep the design's profile.
        max_fats, max_customers = profile.max_fat_per_fdt, profile.max_fdt_capacity
        if not cascade_rules.engine_made(r):
            wings = cascade_rules.fdt_wings(r.attributes, design)
            if m == cascade_rules.SEQUENTIAL:
                max_fats = len(wings) * profile.max_fat_per_wing
                max_customers = max_fats * MAX_CUSTOMERS_PER_FAT
                heads = [f for f in fats if any(s.id == r.id for s in feeds.get(f.id, []))]
                if len(heads) > len(wings):
                    issues.append(_issue("ERROR", "FDT_TOO_MANY_WINGS",
                                         f"{r.asset_code} starts {len(heads)} wings; its "
                                         f"{cascade_rules.ratio_label(r.attributes)}{' dual' if cascade_rules.is_dual(r.attributes) else ''} "
                                         f"splitter has {len(wings)} ({wings[0]}–{wings[-1]}).",
                                         rule="cascade_architecture", asset_id=r.id, geom=r.g, wings=len(heads), limit=len(wings)))
            elif cascade_rules.is_dual(r.attributes):
                max_fats, max_customers = max_fats * 2, max_customers * 2
        if len(fats) > max_fats:
            issues.append(_issue("ERROR", "FDT_TOO_MANY_FATS",
                                 f"{r.asset_code} feeds {len(fats)} FATs; the limit is {max_fats}.",
                                 rule="max_fat_per_fdt", asset_id=r.id, geom=r.g, fats=len(fats), limit=max_fats))
        customers = sum(f.customers for f in fats)
        if customers > max_customers:
            issues.append(_issue("ERROR", "FDT_OVER_CAPACITY",
                                 f"{r.asset_code} serves {customers} customers; its limit is {max_customers}.",
                                 rule="max_fdt_capacity", asset_id=r.id, geom=r.g, customers=customers, limit=max_customers))
        wings: dict[str, int] = {}
        for f in fats:
            w = str((f.attributes or {}).get("wing") or "")
            if w:
                wings[w] = wings.get(w, 0) + 1
        for w, n in sorted(wings.items()):
            if n > profile.max_fat_per_wing:
                issues.append(_issue("ERROR", "WING_TOO_LONG",
                                     f"Wing {w} of {r.asset_code} has {n} FATs; the limit is {profile.max_fat_per_wing}.",
                                     rule="max_fat_per_wing", asset_id=r.id, geom=r.g, wing=w, fats=n))
        if not r.has_feed:
            issues.append(_issue("WARNING", "FDT_NOT_FED", f"Nothing recorded feeds {r.asset_code}.", asset_id=r.id, geom=r.g))

    # ── Boundary ─────────────────────────────────────────────
    if counts.has_boundary:
        for r in (await db.execute(text("""
            SELECT 'asset' AS kind, a.id, a.asset_code, ST_AsGeoJSON(a.geom, 7) AS g
            FROM net_assets a JOIN designs d ON d.id = a.design_id
            WHERE a.design_id = :d AND a.tenant_id = :tid AND a.deleted_at IS NULL AND NOT ST_Covers(d.boundary, a.geom)
            UNION ALL
            SELECT 'cable', c.id, c.asset_code, ST_AsGeoJSON(c.geom, 7)
            FROM net_cables c JOIN designs d ON d.id = c.design_id
            WHERE c.design_id = :d AND c.tenant_id = :tid AND c.deleted_at IS NULL AND NOT ST_Covers(d.boundary, c.geom)
        """), p)).all():
            issues.append(_issue("WARNING", "OUTSIDE_BOUNDARY", f"{r.asset_code} lies outside the design boundary.",
                                 asset_id=r.id if r.kind == "asset" else None,
                                 cable_id=r.id if r.kind == "cable" else None, geom=r.g))

    # ── Homepasses out of drop reach (only once FATs exist) ──
    if fed:
        unreached = (await db.execute(text("""
            SELECT count(*) AS n, ST_AsGeoJSON(ST_Collect(h.geom), 7) AS g
            FROM design_inputs h
            WHERE h.design_id = :d AND h.layer_key = 'homepass'
              AND NOT EXISTS (
                  SELECT 1 FROM net_assets f
                  WHERE f.design_id = :d AND f.asset_type = 'FAT' AND f.deleted_at IS NULL
                    AND ST_DWithin(f.geom::geography, h.geom::geography, :reach))
        """), {**p, "reach": cfg.max_box_to_customer_distance})).one()
        if unreached.n:
            issues.append(_issue("WARNING", "HOMEPASS_UNREACHED",
                                 f"{unreached.n} homepasses are more than {cfg.max_box_to_customer_distance:.0f} m from every FAT.",
                                 rule="max_box_to_customer_distance", geom=unreached.g, count=int(unreached.n)))

    issues.sort(key=lambda i: (SEVERITY_ORDER[i["severity"]], i["code"], i["message"]))
    return issues


async def validate(db: AsyncSession, tid: uuid.UUID, design: Any) -> dict[str, Any]:
    """Run every check, replace the stored issues, return them with a summary."""
    issues = await run_checks(db, tid, design)
    await db.execute(text("DELETE FROM design_validation_issues WHERE design_id = :d AND tenant_id = :tid"),
                     {"d": design.id, "tid": tid})
    for i in issues:
        await db.execute(text("""
            INSERT INTO design_validation_issues
                (tenant_id, design_id, version_id, severity, code, rule, message, asset_id, cable_id, geom, metadata)
            VALUES (:tid, :d, :v, :severity, :code, :rule, :message, CAST(:asset_id AS uuid), CAST(:cable_id AS uuid),
                    CASE WHEN CAST(:g AS text) IS NULL THEN NULL ELSE ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326) END,
                    CAST(:meta AS jsonb))
        """), {"tid": tid, "d": design.id, "v": design.current_version_id, "severity": i["severity"], "code": i["code"],
               "rule": i["rule"], "message": i["message"], "asset_id": i["asset_id"], "cable_id": i["cable_id"],
               "g": json.dumps(i["geometry"]) if i["geometry"] else None, "meta": json.dumps(i["metadata"], default=str)})
    rows = await stored_issues(db, tid, design.id)
    summary = {**summarise(rows), "validated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    # The run is recorded on the current version, so "validated, no issues" is visible too
    # Merged, not replaced: an auto design version also keeps the engine's own findings there
    await db.execute(text("""
        UPDATE design_versions SET validation_summary = coalesce(validation_summary, '{}'::jsonb) || CAST(:s AS jsonb)
        WHERE id = :v
    """), {"s": json.dumps(summary), "v": design.current_version_id})
    return {"issues": rows, "summary": summary, "engine_findings": await engine_findings(db, design.current_version_id)}


async def engine_findings(db: AsyncSession, version_id: Any) -> list[dict[str, Any]]:
    """The FTTx engine's own findings from the run that produced this version (auto designs only)."""
    if not version_id:
        return []
    got = (await db.execute(text("SELECT validation_summary->'engine_findings' FROM design_versions WHERE id = :v"),
                            {"v": version_id})).scalar_one_or_none()
    return got or []


async def stored_issues(db: AsyncSession, tid: uuid.UUID, design_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (await db.execute(text("""
        SELECT id, severity, code, rule, message, asset_id, cable_id, ST_AsGeoJSON(geom, 7) AS g, metadata, created_at
        FROM design_validation_issues WHERE design_id = :d AND tenant_id = :tid
        ORDER BY CASE severity WHEN 'ERROR' THEN 0 WHEN 'WARNING' THEN 1 ELSE 2 END, code, message
    """), {"d": design_id, "tid": tid})).all()
    return [{"id": str(r.id), "severity": r.severity, "code": r.code, "rule": r.rule, "message": r.message,
             "asset_id": str(r.asset_id) if r.asset_id else None, "cable_id": str(r.cable_id) if r.cable_id else None,
             "geometry": json.loads(r.g) if r.g else None, "metadata": r.metadata or {},
             "created_at": r.created_at.isoformat()} for r in rows]


def summarise(issues: list[dict[str, Any]]) -> dict[str, int]:
    out = {"errors": 0, "warnings": 0, "info": 0}
    for i in issues:
        out[{"ERROR": "errors", "WARNING": "warnings", "INFO": "info"}[i["severity"]]] += 1
    return out
