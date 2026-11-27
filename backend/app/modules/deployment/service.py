# ============================================================
# OPSYN DEPLOYMENT — app/modules/deployment/service.py
# Network GIS Phase 10: from an approved design to the network in service.
#
#   deploy     only through the approval gate (design version AND its BOQ
#              approved, Phase 9): every row APPROVED → CONSTRUCTION, the
#              designed geometry kept in design_geom, a deployments record
#   progress   the field moves each device / cable along the lifecycle:
#                install  CONSTRUCTION → INSTALLED
#                test     INSTALLED → TESTING
#                verify   … → VERIFIED (through TESTING)
#                fail     TESTING → INSTALLED (failed test: rework; a note
#                         is required)
#              each step is a legal lifecycle transition (network/
#              lifecycle.py) and lands in the audit trail with its actor
#   as-built   where it was really installed: asbuilt_geom, which also
#              becomes geom (map, lengths); the variance report compares
#              it with design_geom (cable length, device displacement)
#   roll-ups   per state, FATs installed x / y, cable m installed / planned,
#              % verified, per FDT
#   promote    once everything is VERIFIED and no code clashes with the
#              live network: VERIFIED → ACTIVE and design_id → NULL on the
#              SAME rows (each keeps its own lineage_id; origin_design_id
#              records the design, migration 0111) — nothing is copied;
#              the live topology re-derives; the design becomes DEPLOYED
#              and the version it deployed is frozen first
# ============================================================

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.approval.service import _notify, gate, holders
from app.modules.design import audit, boq_numbering, versions
from app.modules.design.models import Design
from app.modules.network.lifecycle import can_transition

CHAIN = ("CONSTRUCTION", "INSTALLED", "TESTING", "VERIFIED")
INSTALLED = ("INSTALLED", "TESTING", "VERIFIED")
TABLE = {"asset": "net_assets", "cable": "net_cables", "duct": "net_ducts"}       # ducts: chunk 5.2
ACTIONS = {
    "install": ("INSTALLED",),
    "test": ("TESTING",),
    "verify": ("TESTING", "VERIFIED"),          # from INSTALLED it passes through TESTING
    "fail": ("INSTALLED",),
}


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


# ── Packages (chunk 4.4, migration 0130, DC-40..42) ──────────────
# A design can be built as SEVERAL packages. Every device, cable and proposed live-asset change carries the package
# it was released in (deployment_id); an item is in one package only. Releasing with no item list releases everything
# not yet released, so a design released in one go behaves exactly as before. Field steps follow the item's own
# package; acceptance, handover, inspections, defects and materials act on one package: with one package nobody has
# to name it, with several in construction the caller names it. Dependencies (upstream first) and the handover
# rule (DC-42: only handover waits for upstream packages): packages.py.

OPEN = ("IN_PROGRESS", "ACCEPTED")
# a design connection whose two ends will be live once package :dep is handed over (before its rows are moved) ...
CONNECTION_READY = """NOT EXISTS (SELECT 1 FROM net_assets e WHERE e.id IN (k.source_asset_id, k.dest_asset_id)
                AND e.design_id IS NOT NULL AND e.deployment_id IS DISTINCT FROM :dep)"""
# ... and the same once they have been moved: no end is still a design row
CONNECTION_LIVE = """NOT EXISTS (SELECT 1 FROM net_assets e WHERE e.id IN (k.source_asset_id, k.dest_asset_id)
                AND e.design_id IS NOT NULL)"""
# rows of one package while they are still the design's (before handover moves them to the live network)
IN_PACKAGE = "design_id = :d AND deployment_id = :dep"


def _package_uuid(package_id: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(package_id))
    except (ValueError, TypeError):
        raise _bad("That package id is not valid") from None


async def packages_of(db: AsyncSession, design_id: uuid.UUID) -> list[Any]:
    """Every package of the design, in release order."""
    return list((await db.execute(text("SELECT * FROM deployments WHERE design_id = :d ORDER BY package_seq, started_at"),
                                  {"d": design_id})).all())


async def open_deployment(db: AsyncSession, design_id: uuid.UUID, package_id: Any = None) -> Any:
    """The package to show or act on. A named package (of this design) wins. Otherwise: the one in construction; with
    several, the earliest released of them; with none in construction, the latest package. Reading never fails on
    ambiguity -- changing does (_require_open)."""
    if package_id is not None:
        dep = (await db.execute(text("SELECT * FROM deployments WHERE id = :p AND design_id = :d"),
                                {"p": _package_uuid(package_id), "d": design_id})).first()
        if dep is None:
            raise _bad("That package is not of this design", status.HTTP_404_NOT_FOUND)
        return dep
    all_ = await packages_of(db, design_id)
    in_construction = [p for p in all_ if p.status in OPEN]
    if in_construction:
        return in_construction[0]
    return all_[-1] if all_ else None


async def _require_open(db: AsyncSession, design: Design, accepted_ok: bool = False, package_id: Any = None) -> Any:
    """The package a change applies to: in construction (IN_PROGRESS). After acceptance (ACCEPTED) field work on a
    package is closed: only handover (accepted_ok) may continue. With several candidate packages the caller has to name
    one (409 otherwise): a change is never applied to a package nobody chose."""
    # Serialize field mutations with acceptance so no work slips into a frozen package.
    await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"),
                     {"d": design.id, "t": design.tenant_id})
    wanted = OPEN if accepted_ok else ("IN_PROGRESS",)
    if package_id is not None:
        dep = await open_deployment(db, design.id, package_id)
    else:
        all_ = await packages_of(db, design.id)
        candidates = [p for p in all_ if p.status in wanted]
        if len(candidates) > 1:
            raise _bad("This design has several packages in construction ("
                       + ", ".join(p.package_number for p in candidates) + "): say which one", status.HTTP_409_CONFLICT)
        dep = candidates[0] if candidates else next((p for p in reversed(all_) if p.status in OPEN),
                                                    all_[-1] if all_ else None)
    if dep is not None and dep.status == "ACCEPTED" and not accepted_ok:
        raise _bad("This package is accepted as built: field work on it is closed", status.HTTP_409_CONFLICT)
    if dep is None or dep.status not in wanted:
        raise _bad("This design is not being deployed", status.HTTP_409_CONFLICT)
    return dep


async def item_package(db: AsyncSession, design: Design, deployment_id: Any, code: str | None = None) -> Any:
    """The package of one device or cable, for a field change to it: that package must be in construction."""
    await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"),
                     {"d": design.id, "t": design.tenant_id})
    if deployment_id is None:
        if not [p for p in await packages_of(db, design.id) if p.status in OPEN]:
            raise _bad("This design is not being deployed", status.HTTP_409_CONFLICT)
        raise _bad(f"{code or 'This item'} is not released in any package yet", status.HTTP_409_CONFLICT)
    dep = (await db.execute(text("SELECT * FROM deployments WHERE id = :p AND design_id = :d"),
                            {"p": deployment_id, "d": design.id})).first()
    if dep is None:
        raise _bad("This design is not being deployed", status.HTTP_409_CONFLICT)
    if dep.status == "ACCEPTED":
        raise _bad("This package is accepted as built: field work on it is closed", status.HTTP_409_CONFLICT)
    if dep.status != "IN_PROGRESS":
        raise _bad("This design is not being deployed", status.HTTP_409_CONFLICT)
    return dep


async def require_any_open(db: AsyncSession, design: Design) -> None:
    """Field work is possible on this design: at least one package is in construction (else the same refusals as
    _require_open). Takes the design row lock."""
    await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"),
                     {"d": design.id, "t": design.tenant_id})
    if not any(x.status == "IN_PROGRESS" for x in await packages_of(db, design.id)):
        await _require_open(db, design)


def not_verified_words(items: int, ducts: int) -> str:
    """"3 devices and cables are not verified yet" -- naming ducts only when some are among them (chunk 5.2)."""
    if not ducts:
        return f"{items} devices and cables are not verified yet"
    return f"{items + ducts} devices, cables and ducts are not verified yet"


async def package_for_target(db: AsyncSession, design: Design, target_kind: str | None, target_id: Any) -> Any:
    """The package a field report belongs to: its device's or cable's own package; without one (a connection), the
    design's package in construction (named by nobody, so there must be exactly one)."""
    if target_kind in TABLE and target_id is not None:
        row = (await db.execute(text(f"SELECT deployment_id, asset_code FROM {TABLE[target_kind]} WHERE id = :i"),
                                {"i": target_id})).first()
        if row is not None:
            return await item_package(db, design, row.deployment_id, row.asset_code)
    return await _require_open(db, design)


async def one_package(db: AsyncSession, design: Design, package_id: Any = None) -> Any:
    """The package a package-level record (materials) is about, whatever its status: the named one, or the design's
    only one. None when the design has no package; 409 when it has several and none is named."""
    if package_id is not None:
        return await open_deployment(db, design.id, package_id)
    all_ = await packages_of(db, design.id)
    if len(all_) > 1:
        raise _bad("This design has several packages (" + ", ".join(x.package_number for x in all_)
                   + "): say which one", status.HTTP_409_CONFLICT)
    return all_[0] if all_ else None


async def release_basis(db: AsyncSession, tid: uuid.UUID, design: Design) -> dict[str, Any]:
    """What a release is made against. The first package goes through the approval gate (approved design version and
    its approved BOQ baseline). Later packages of the same design are released against that same version and
    baseline: the design's current version may by then be the as-built revision of an earlier package."""
    first = (await db.execute(text("""
        SELECT d.version_id, d.boq_id, d.boq_content_hash, b.boq_number, b.boq_status, v.version_no
        FROM deployments d LEFT JOIN project_boq b ON b.id = d.boq_id LEFT JOIN design_versions v ON v.id = d.version_id
        WHERE d.design_id = :d ORDER BY d.package_seq, d.started_at LIMIT 1
    """), {"d": design.id})).first()
    if first is None:
        g = await gate(db, tid, design)
        return {"ok": g["can_deploy"], "reasons": g["reasons"], "version_id": design.current_version_id,
                "baseline": g["baseline"], "first": True}
    reasons = []
    if first.boq_id is None:
        reasons.append("The design's first package has no BOQ baseline to release against")
    elif first.boq_status != "approved":
        reasons.append(f"The BOQ baseline {first.boq_number} is {first.boq_status}, not approved")
    return {"ok": not reasons, "reasons": reasons, "version_id": first.version_id, "first": False,
            "baseline": None if first.boq_id is None else {
                "id": str(first.boq_id), "boq_number": first.boq_number, "content_hash": first.boq_content_hash,
                "version_no": first.version_no}}


async def _require_reused_assets(db: AsyncSession, design: Design, step: str) -> None:
    """Every live asset the design reuses, changes or retires must still be as the design expects: re-checked at
    release and handover with the same rules as validation (chunks 1.4, 1.5c)."""
    from app.modules.design.validation_service import KIND_DOES, asset_change_problems
    bad = await asset_change_problems(db, design.id)
    if bad:
        raise _bad(f"Can't {step}: " + ", ".join(f"{KIND_DOES[r['change_kind']]} {r['asset_code']} {r['problem']}"
                                                  for r in bad[:10]), status.HTTP_409_CONFLICT)


# Handover applies what the design proposed for live assets (chunk 1.5c), on the live rows themselves, after
# _require_reused_assets has proven none of them changed since the proposal. The row audit trigger records each
# change with the actor; the design_asset_refs row stays as the design's record of it.
APPLY_MODIFY_SQL = """
UPDATE net_assets a SET
    name        = CASE WHEN jsonb_exists(r.proposed, 'name') THEN r.proposed->>'name' ELSE a.name END,
    description = CASE WHEN jsonb_exists(r.proposed, 'description') THEN r.proposed->>'description' ELSE a.description END,
    capacity    = CASE WHEN jsonb_exists(r.proposed, 'capacity') THEN (r.proposed->>'capacity')::int ELSE a.capacity END,
    attributes  = a.attributes || coalesce(r.proposed->'attributes', '{}'::jsonb),
    updated_at = clock_timestamp(), updated_by = :by
FROM design_asset_refs r
WHERE r.asset_id = a.id AND r.design_id = :d AND r.deployment_id = :dep AND r.change_kind = 'MODIFY'
  AND a.design_id IS NULL AND a.deleted_at IS NULL
  AND a.updated_at IS NOT DISTINCT FROM r.base_updated_at
RETURNING a.id
"""
APPLY_RETIRE_SQL = """
UPDATE net_assets a SET lifecycle_status = 'RETIRED', updated_at = clock_timestamp(), updated_by = :by
FROM design_asset_refs r
WHERE r.asset_id = a.id AND r.design_id = :d AND r.deployment_id = :dep AND r.change_kind = 'RETIRE'
  AND a.design_id IS NULL AND a.deleted_at IS NULL AND a.lifecycle_status IN ('ACTIVE', 'FAULTY')
  AND a.updated_at IS NOT DISTINCT FROM r.base_updated_at
RETURNING a.id
"""


async def deploy(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, note: str | None,
                 expected_version_id: str | None = None, expected_boq_id: str | None = None,
                 items: list[dict[str, Any]] | None = None, label: str | None = None,
                 depends_on: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Release a construction package (chunk 3.1, DC-9; several per design since 4.4, DC-40).

    The package records exactly what was released: the design version and the approved BOQ baseline (2.8 gate), with
    the baseline's fingerprint. The design row is locked first, so the basis is read and the package written against
    the same state. A client that showed the user what would be released sends that version and baseline back; if
    either changed meanwhile, release is refused (409) instead of releasing something the user didn't see.

    `items` names the devices, cables and proposed live-asset changes of this package; None releases everything not
    released yet (the whole design, the first time). Dependencies on other packages are derived from connectivity,
    `depends_on` adds more by hand ([{package_id, reason}]). A refusal leaves nothing behind (savepoint)."""
    from app.modules.deployment import packages
    await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"), {"d": design.id, "t": tid})
    await db.refresh(design)
    basis = await release_basis(db, tid, design)
    if not basis["ok"]:
        raise _bad("Not ready to deploy: " + "; ".join(basis["reasons"]), status.HTTP_409_CONFLICT)
    released = basis["baseline"]
    if expected_version_id is not None and expected_version_id != str(basis["version_id"]):
        raise _bad("The design changed since this release was prepared: review what is released and try again",
                   status.HTTP_409_CONFLICT)
    if expected_boq_id is not None and expected_boq_id != released["id"]:
        raise _bad(f"The BOQ changed since this release was prepared (now {released['boq_number']}): review what is "
                   "released and try again", status.HTTP_409_CONFLICT)
    await _require_reused_assets(db, design, "release")
    label = (label or "").strip()[:120] or None
    async with db.begin_nested():
        chosen = await packages.choose(db, design.id, items)
        if not (chosen["asset"] or chosen["cable"] or chosen["duct"]):
            if items is None and not basis["first"]:
                raise _bad("This design is already being deployed: nothing is left to release", status.HTTP_409_CONFLICT)
            raise _bad("A package needs at least one device or cable", status.HTTP_409_CONFLICT if items is None else
                       status.HTTP_422_UNPROCESSABLE_ENTITY)
        # The package number: one sequence per project, the project row locked so two releases number one after the other
        proj = (await db.execute(text("""
            SELECT p.id, p.ticket_number FROM projects p WHERE p.id = :p FOR UPDATE
        """), {"p": design.project_id})).one()
        last = (await db.execute(text("""
            SELECT max(x.package_seq) FROM deployments x JOIN designs g ON g.id = x.design_id WHERE g.project_id = :p
        """), {"p": proj.id})).scalar()
        seq = (last or 0) + 1
        number = boq_numbering.package_number(boq_numbering.project_prefix(proj.ticket_number, proj.id), seq)
        dep_id = (await db.execute(text("""
            INSERT INTO deployments (tenant_id, design_id, version_id, note, started_by, package_number, package_seq, boq_id,
                                     boq_content_hash, label)
            VALUES (:tid, :d, :v, :n, :by, :num, :seq, :b, :h, :label) RETURNING id
        """), {"tid": tid, "d": design.id, "v": basis["version_id"], "n": (note or "").strip() or None, "by": caller.id,
               "num": number, "seq": seq, "b": released["id"], "h": released["content_hash"], "label": label})).scalar_one()
        await audit.bulk(db)
        for t, ids in (("net_assets", chosen["asset"]), ("net_cables", chosen["cable"]), ("net_ducts", chosen["duct"])):
            not_approved = (await db.execute(text(f"""
                SELECT asset_code FROM {t} WHERE id = ANY(:ids) AND lifecycle_status <> 'APPROVED' ORDER BY asset_code LIMIT 5
            """), {"ids": ids})).scalars().all()
            if not_approved:
                raise _bad("Only approved items can be released; not approved: " + ", ".join(not_approved),
                           status.HTTP_409_CONFLICT)
            await db.execute(text(f"""
                UPDATE {t} SET lifecycle_status = 'CONSTRUCTION', design_geom = geom, deployment_id = :dep, updated_at = now()
                WHERE id = ANY(:ids) AND design_id = :d AND deleted_at IS NULL AND deployment_id IS NULL
            """), {"ids": ids, "d": design.id, "dep": dep_id})
        await db.execute(text("UPDATE design_asset_refs SET deployment_id = :dep WHERE id = ANY(:ids) AND design_id = :d"),
                         {"ids": chosen["change"], "d": design.id, "dep": dep_id})
        # a connection is under construction once both its ends are released
        await db.execute(text("""
            UPDATE net_connections k SET lifecycle_status = 'CONSTRUCTION'
            WHERE k.design_id = :d AND k.lifecycle_status = 'APPROVED'
              AND NOT EXISTS (SELECT 1 FROM net_assets a WHERE a.id IN (k.source_asset_id, k.dest_asset_id)
                              AND a.design_id = :d AND a.deployment_id IS NULL AND a.deleted_at IS NULL)
        """), {"d": design.id})
        # field collection phase 1: the street each released box sits on, and whether it is borrowed
        from app.modules.design import streets
        await streets.attribute(db, design.id, chosen["asset"])
        await audit.bulk(db, on=False)
        await packages.derive_dependencies(db, design.id)
        for extra in depends_on or []:
            await packages.add_dependency(db, tid, caller, design, dep_id, extra.get("package_id"), extra.get("reason"))
        await packages.refuse_cycle(db, design.id)
    counts = {"devices": len(chosen["asset"]), "cables": len(chosen["cable"]), "ducts": len(chosen["duct"]),
              "changes": len(chosen["change"])}
    await audit.summary(db, tid, design.id, "deployment_started", caller, None,
                        {"version_no": released.get("version_no"), "note": note, "package": number, "label": label,
                         "boq": released["boq_number"], "boq_content_hash": released["content_hash"], **counts})
    await _notify(db, tid, await holders(db, tid, "deployment.update"), f"Construction package released: {number}",
                  f"{design.name} is released to the field as {number}, with BOQ {released['boq_number']}.", design, caller)
    return await progress(db, tid, design, dep_id)


async def _open_reviews(db: AsyncSession, design_id: Any, dep_id: Any = None) -> tuple[int, int]:
    """Field submissions awaiting review and variations in review -- of one package when given, else of the design."""
    return tuple((await db.execute(text("""
        SELECT (SELECT count(*) FROM field_submissions s WHERE s.design_id = :d AND s.status = 'SUBMITTED'
                  AND (CAST(:dep AS uuid) IS NULL OR s.deployment_id = :dep)),
               (SELECT count(*) FROM approval_requests r WHERE r.design_id = :d AND r.subject_type = 'VARIATION'
                  AND r.status = 'PENDING' AND (CAST(:dep AS uuid) IS NULL OR EXISTS (
                      SELECT 1 FROM field_submissions s WHERE s.id = r.subject_id AND s.deployment_id = :dep)))
    """), {"d": design_id, "dep": dep_id})).one())


async def _asbuilt_boq(db: AsyncSession, dep_id: Any) -> dict[str, Any] | None:
    r = (await db.execute(text("""
        SELECT b.boq_number, b.boq_status, b.approval_request_id, b.total_cost, b.currency FROM project_boq b
        WHERE b.as_built_deployment_id = :d ORDER BY b.revision DESC LIMIT 1
    """), {"d": dep_id})).first()
    return None if r is None else {"boq_number": r.boq_number, "status": r.boq_status, "request_id": str(r.approval_request_id),
                                   "amount": None if r.total_cost is None else str(r.total_cost), "currency": r.currency}


async def _handover(db: AsyncSession, dep_id: Any) -> dict[str, Any] | None:
    result = (await db.execute(text("SELECT result FROM handover_batches WHERE deployment_id = :id"),
                              {"id": dep_id})).scalar_one_or_none()
    return result["handover"] if result else None


async def _quality(db: AsyncSession, tid: uuid.UUID, design: Design) -> list[dict[str, Any]]:
    from app.modules.deployment import quality
    return await quality.item_quality(db, tid, design)


async def _submissions(db: AsyncSession, design: Design) -> list[dict[str, Any]]:
    from app.modules.deployment import submissions
    return await submissions.listing(db, design)


# ── Progress and roll-ups ────────────────────────────────────

async def progress(db: AsyncSession, tid: uuid.UUID, design: Design, package_id: Any = None) -> dict[str, Any]:
    """One package's progress (the named one; else see open_deployment), plus the design's list of packages."""
    from app.modules.deployment import packages
    dep = await open_deployment(db, design.id, package_id)
    # one package's rows while they are the design's; with no package yet, the design's own rows (as before 4.4)
    p = {"d": design.id, "dep": dep.id if dep else None}
    by_state = (await db.execute(text("""
        SELECT 'asset' AS kind, asset_type AS sub, lifecycle_status AS state, count(*) AS n, 0::float8 AS m
        FROM net_assets WHERE design_id = :d AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep) AND deleted_at IS NULL AND parent_id IS NULL GROUP BY 1, 2, 3
        UNION ALL
        SELECT 'cable', cable_category, lifecycle_status, count(*), coalesce(sum(length_m), 0)::float8
        FROM net_cables WHERE design_id = :d AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep) AND deleted_at IS NULL GROUP BY 1, 2, 3
        UNION ALL
        SELECT 'duct', 'DUCT', lifecycle_status, count(*), coalesce(sum(length_m), 0)::float8
        FROM net_ducts WHERE design_id = :d AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep) AND deleted_at IS NULL GROUP BY 1, 2, 3
    """), p)).all()
    items = sum(r.n for r in by_state)
    installed = sum(r.n for r in by_state if r.state in INSTALLED)
    verified = sum(r.n for r in by_state if r.state == "VERIFIED")
    fats = [r for r in by_state if r.kind == "asset" and r.sub == "FAT"]
    cable_planned = round(sum(r.m for r in by_state if r.kind == "cable"), 1)
    cable_installed = round(sum(r.m for r in by_state if r.kind == "cable" and r.state in INSTALLED), 1)
    states: dict[str, int] = {}
    for r in by_state:
        states[r.state] = states.get(r.state, 0) + int(r.n)

    per_fdt = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT f.asset_code AS fdt, f.lifecycle_status AS state,
               count(a.id) AS fats,
               count(a.id) FILTER (WHERE a.lifecycle_status IN ('INSTALLED', 'TESTING', 'VERIFIED')) AS installed,
               count(a.id) FILTER (WHERE a.lifecycle_status = 'VERIFIED') AS verified
        FROM net_assets f
        LEFT JOIN net_assets a ON a.design_id = f.design_id AND a.asset_type = 'FAT' AND a.deleted_at IS NULL
             AND (lower(a.attributes->>'parent_fdt_code') = lower(f.asset_code)
                  OR EXISTS (SELECT 1 FROM net_connections k WHERE k.source_asset_id = f.id AND k.dest_asset_id = a.id))
        WHERE f.design_id = :d AND (CAST(:dep AS uuid) IS NULL OR f.deployment_id = :dep) AND f.asset_type = 'FDT' AND f.deleted_at IS NULL
        GROUP BY f.asset_code, f.lifecycle_status ORDER BY f.asset_code
    """), p)).all()]

    variance = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT 'cable' AS kind, id::text AS id, asset_code AS code,
               round(ST_Length(design_geom::geography)::numeric, 1)::float8 AS design_m,
               round(ST_Length(asbuilt_geom::geography)::numeric, 1)::float8 AS asbuilt_m,
               NULL::float8 AS moved_m
        FROM net_cables WHERE design_id = :d AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep) AND asbuilt_geom IS NOT NULL AND design_geom IS NOT NULL
        UNION ALL
        SELECT 'asset', id::text, asset_code, NULL, NULL,
               round(ST_Distance(design_geom::geography, asbuilt_geom::geography)::numeric, 1)::float8
        FROM net_assets WHERE design_id = :d AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep) AND asbuilt_geom IS NOT NULL AND design_geom IS NOT NULL
        ORDER BY 1, 3
    """), p)).all()]
    for v in variance:
        if v["kind"] == "cable" and v["design_m"]:
            v["difference_m"] = round(v["asbuilt_m"] - v["design_m"], 1)
            v["difference_pct"] = round(100 * (v["asbuilt_m"] - v["design_m"]) / v["design_m"], 1)

    blocking = items - verified
    quality = [q for q in await _quality(db, tid, design) if dep is None or q.get("package_id") == str(dep.id)]
    from app.modules.deployment import inspections
    checks = await inspections.overview(db, tid, dep.id) if dep else None
    # chunk 4.4: the design's packages, what each waits for, and what is still to release
    deps = await packages.dependencies(db, design.id)
    all_packages = []
    for x in await packages_of(db, design.id):
        n = (await db.execute(text("""
            SELECT (SELECT count(*) FROM net_assets WHERE deployment_id = :p AND deleted_at IS NULL)
                 + (SELECT count(*) FROM net_cables WHERE deployment_id = :p AND deleted_at IS NULL)
                 + (SELECT count(*) FROM net_ducts WHERE deployment_id = :p AND deleted_at IS NULL)
        """), {"p": x.id})).scalar_one()
        waits = [u for u in deps.get(x.id, [])]
        all_packages.append({"id": str(x.id), "package_number": x.package_number, "label": x.label, "status": x.status,
                             "items": n, "depends_on": waits,
                             "waiting_for": [u["package_number"] for u in waits if not u["in_service"]]})
    pool = await packages.unreleased(db, design.id)
    left = len(pool["asset"]) + len(pool["cable"]) + len(pool["duct"])
    basis = await release_basis(db, tid, design)
    waiting_for = await packages.blocking(db, dep.id) if dep else []
    reviews = sum(await _open_reviews(db, design.id, dep.id if dep else None))
    return {
        "packages": all_packages,
        "release": {"can_release": bool(basis["ok"] and left), "unreleased": left, "unreleased_changes": len(pool["change"]),
                    "reasons": basis["reasons"], "baseline": basis["baseline"],
                    "version_id": str(basis["version_id"]) if basis["version_id"] else None},
        "deployment": {"id": str(dep.id), "label": dep.label, "waiting_for": waiting_for,
                       "status": dep.status, "started_at": dep.started_at.isoformat(), "note": dep.note,
                       "package_number": dep.package_number, "boq_content_hash": dep.boq_content_hash,
                       "accepted_at": dep.accepted_at.isoformat() if dep.accepted_at else None,
                       "asbuilt_version_no": (await db.execute(text("SELECT version_no FROM design_versions WHERE id = :v"),
                                                               {"v": dep.asbuilt_version_id})).scalar() if dep.asbuilt_version_id else None,
                       "asbuilt_boq": await _asbuilt_boq(db, dep.id),
                       "handover": await _handover(db, dep.id),
                       "boq_number": (await db.execute(text("SELECT boq_number FROM project_boq WHERE id = :b"),
                                                       {"b": dep.boq_id})).scalar() if dep.boq_id else None,
                       "version_no": (await db.execute(text("SELECT version_no FROM design_versions WHERE id = :v"),
                                                       {"v": dep.version_id})).scalar() if dep.version_id else None,
                       "promoted_at": dep.promoted_at.isoformat() if dep.promoted_at else None,
                       "summary": dep.summary} if dep else None,
        "gate": await gate(db, tid, design),
        "items": items, "states": states,
        "installed": installed, "verified": verified,
        "installed_pct": round(100 * installed / items, 1) if items else 0.0,
        "verified_pct": round(100 * verified / items, 1) if items else 0.0,
        "fats": {"total": sum(r.n for r in fats), "installed": sum(r.n for r in fats if r.state in INSTALLED),
                 "verified": sum(r.n for r in fats if r.state == "VERIFIED")},
        "cable_m": {"planned": cable_planned, "installed": cable_installed},
        "per_fdt": per_fdt, "variance": variance,
        "submissions": await _submissions(db, design),
        "quality": quality,
        "inspections": checks,
        # chunk 3.5: verified work is accepted as built first (no submission or variation open), then handed over;
        # 4.3: no blocking defect open or unverified, required inspections passed with evidence (the acceptor's own
        # inspection is refused at acceptance, where the acceptor is known)
        "ready_to_accept": bool(dep and dep.status == "IN_PROGRESS" and items and blocking == 0
                                and not any(item["missing"] for item in quality)
                                and not reviews
                                and checks is not None and not checks["missing"] and checks["open_blocking"] == 0),
        # 4.4 (DC-42): an accepted package is handed over only once every package it depends on is in service
        "ready_to_promote": bool(dep and dep.status == "ACCEPTED" and items and blocking == 0 and not waiting_for),
        "not_verified": blocking,
    }


# ── Field updates ────────────────────────────────────────────

async def advance(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, items: list[dict[str, str]],
                  action: str, note: str | None, override_reason: str | None = None,
                  package_id: Any = None) -> dict[str, Any]:
    from app.modules.approval.service import can
    from app.modules.deployment import quality
    # the design row lock serializes field steps with acceptance; each item is then checked against ITS package
    await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"),
                     {"d": design.id, "t": design.tenant_id})
    in_construction = {x.id: x for x in await packages_of(db, design.id) if x.status in OPEN}
    if not any(x.status == "IN_PROGRESS" for x in in_construction.values()):
        await _require_open(db, design)          # raises: accepted as built / not being deployed
    if action not in ACTIONS:
        raise _bad(f"action must be one of {', '.join(ACTIONS)}")
    # chunk 3.4 (DC-10): verifying is its own permission; the installer never verifies their own work (an admin may,
    # only with a recorded reason -- an explicit override, not a silent bypass)
    admin = (caller.role.level if getattr(caller, "role", None) else 1) >= 5
    override = (override_reason or "").strip() or None
    if action == "verify" and not await can(db, caller, "deployment.verify"):
        raise _bad("Verifying installed work needs the 'deployment.verify' permission", status.HTTP_403_FORBIDDEN)
    if override is not None and not admin:
        raise _bad("Only an administrator can override the separation of duties", status.HTTP_403_FORBIDDEN)
    note = (note or "").strip() or None
    if action == "fail" and not note:
        raise _bad("Say what failed")
    if not items:
        raise _bad("Choose what to update")
    done, refused = [], []
    for it in items:
        kind = it.get("kind")
        if kind not in TABLE:
            raise _bad("Each item needs kind asset, cable or duct")
        try:
            rid = uuid.UUID(str(it.get("id")))
        except ValueError:
            raise _bad("An item id is not valid") from None
        typ = quality.TYPE[kind]
        row = (await db.execute(text(f"""
            SELECT id, asset_code, lifecycle_status, installed_by, {typ} AS typ, deployment_id FROM {TABLE[kind]}
            WHERE id = :id AND design_id = :d AND deleted_at IS NULL
        """), {"id": rid, "d": design.id})).first()
        if row is None:
            raise _bad("That is not part of this deployment", status.HTTP_404_NOT_FOUND)
        state, path = row.lifecycle_status, list(ACTIONS[action])
        own = in_construction.get(row.deployment_id)
        if own is None:
            refused.append({"code": row.asset_code, "state": state, "reason": "It is not released in a package yet"})
            continue
        if own.status != "IN_PROGRESS":
            refused.append({"code": row.asset_code, "state": state,
                            "reason": f"Its package {own.package_number} is accepted as built: field work on it is closed"})
            continue
        if action == "verify" and state == "TESTING":
            path = ["VERIFIED"]
        if action == "fail" and state != "TESTING":
            refused.append({"code": row.asset_code, "state": state, "reason": "Only something being tested can fail its test"})
            continue
        ok, cur = True, state
        for nxt in path:
            if not can_transition(cur, nxt):
                ok = False
                break
            cur = nxt
        if not ok:
            refused.append({"code": row.asset_code, "state": state,
                            "reason": f"{state.title()} can't be {'verified' if action == 'verify' else action + 'ed'} yet"})
            continue
        overridden = False
        if action == "verify":
            if row.installed_by is not None and row.installed_by == getattr(caller, "id", None):
                if not (admin and override):
                    refused.append({"code": row.asset_code, "state": state,
                                    "reason": "You installed it, so someone else has to verify it"
                                              + (" (or give an override reason)" if admin else "")})
                    continue
                overridden = True
            missing = await quality.missing_for(db, tid, kind, row)
            if missing:
                refused.append({"code": row.asset_code, "state": state, "reason": "Not ready to verify: " + "; ".join(missing)})
                continue
        for nxt in path:                     # one audit entry per step, with the actor
            extra = ", attributes = attributes || jsonb_build_object('field_note', CAST(:note AS text))" if note else ""
            who = (", installed_by = :by, installed_at = now()" if nxt == "INSTALLED" and action == "install"
                   else ", verified_by = :by, verified_at = now(), verify_override_reason = :why" if nxt == "VERIFIED" else "")
            await db.execute(text(f"UPDATE {TABLE[kind]} SET lifecycle_status = :s, updated_at = now(){extra}{who} WHERE id = :id"),
                             {"s": nxt, "id": rid, **({"note": note} if note else {}),
                              **({"by": getattr(caller, "id", None)} if who else {}),
                              **({"why": override if overridden else None} if nxt == "VERIFIED" else {})})
        if overridden:
            await audit.summary(db, tid, design.id, "verification_override", caller, None,
                                {"item": row.asset_code, "reason": override}, row.asset_code)
        done.append({"code": row.asset_code, "from": state, "to": path[-1]})
    return {"changed": done, "refused": refused, "progress": await progress(db, tid, design, package_id)}


async def capture_asbuilt(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, kind: str, item_id: str,
                          geometry: dict[str, Any], client_op_id: str | None = None) -> dict[str, Any]:
    """As-built capture (chunk 3.2): recorded as a field submission (ASSET_POSITION / CABLE_ROUTE) for review; the
    working rows change only when it is accepted (submissions.accept)."""
    from app.modules.deployment import submissions
    if kind not in ("asset", "cable"):
        raise _bad("As-built capture is for a device or a cable")
    await submissions.submit(db, tid, caller, design, "ASSET_POSITION" if kind == "asset" else "CABLE_ROUTE", item_id,
                             {"geometry": geometry}, client_op_id)
    own = (await db.execute(text(f"SELECT deployment_id FROM {TABLE[kind]} WHERE id = CAST(:i AS uuid)"),
                            {"i": str(item_id)})).scalar()
    return await progress(db, tid, design, own)


# ── Promote ──────────────────────────────────────────────────

async def accept_asbuilt(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, note: str | None = None,
                         package_id: Any = None, *, capture_flow: bool = False) -> dict[str, Any]:
    """As-built acceptance (chunk 3.5). Blocked until every item is verified (required tests passed with complete
    evidence, by someone other than the installer -- 3.4), no field submission awaits review and no variation is
    pending (3.2, 3.3), no blocking defect is open or unverified and every required inspection passed with evidence,
    by someone other than the acceptor (4.3). Then the design as built is frozen as revision B (the approved
    revision A is untouched), the package is ACCEPTED, and the as-built child BOQ is raised for approval.
    Chunk 4.4: all of this is per package -- its own items, submissions, variations, defects and inspections; other
    packages of the design carry on. Acceptance does not wait for upstream packages (DC-42); handover does.
    Field collection phase 7 (capture_flow, called by the as-built design approval): items captured NOT_INSTALLED and
    the cables ending at them are left out of the as-built, so they don't block it; the as-built BOQ then waits for
    the as-built BOQ approval step (asbuilt.approve_boq)."""
    from app.modules.approval.service import ASBUILT_BOQ_STEPS, BOQ_STEPS, can, submit_asbuilt_boq
    if not await can(db, caller, "asbuilt.approve_design" if capture_flow else "asbuilt.accept"):
        raise _bad("Accepting as-built needs the 'asbuilt.accept' permission", status.HTTP_403_FORBIDDEN)
    await db.execute(text("SELECT id FROM designs WHERE id = :d FOR UPDATE"), {"d": design.id})
    dep = await _require_open(db, design, package_id=package_id)
    scope = {"d": design.id, "dep": dep.id}
    blockers = []
    out_a = " AND capture_status IS DISTINCT FROM 'NOT_INSTALLED'" if capture_flow else ""
    out_c = (" AND NOT EXISTS (SELECT 1 FROM net_assets x WHERE x.id IN (net_cables.source_asset_id, net_cables.dest_asset_id)"
             " AND x.capture_status = 'NOT_INSTALLED')") if capture_flow else ""
    left_out = {str(i) for i in (await db.execute(text(f"""
        SELECT id FROM net_assets WHERE {IN_PACKAGE} AND capture_status = 'NOT_INSTALLED'
        UNION ALL
        SELECT c.id FROM net_cables c JOIN net_assets x ON x.id IN (c.source_asset_id, c.dest_asset_id)
        WHERE c.design_id = :d AND c.deployment_id = :dep AND x.capture_status = 'NOT_INSTALLED'
        UNION ALL                       -- added boxes and their cables: the accepted capture is their evidence
        SELECT id FROM net_assets WHERE {IN_PACKAGE} AND attributes->>'verified_by_capture' = 'true'
        UNION ALL
        SELECT id FROM net_cables WHERE {IN_PACKAGE} AND attributes->>'verified_by_capture' = 'true'
    """), scope)).scalars()} if capture_flow else set()
    nv = (await db.execute(text(f"""
        SELECT (SELECT count(*) FROM net_assets WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED'{out_a})
             + (SELECT count(*) FROM net_cables WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED'{out_c}),
               (SELECT count(*) FROM net_ducts WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED')
    """), scope)).one()
    if sum(nv):
        blockers.append(not_verified_words(*nv))
    pending, variations = await _open_reviews(db, design.id, dep.id)
    if pending:
        blockers.append(f"{pending} field submissions await review")
    if variations:
        blockers.append(f"{variations} variations are still in review")
    for item in await _quality(db, tid, design):
        if item["missing"] and item.get("package_id") == str(dep.id) and item.get("id") not in left_out:
            blockers.append(f"{item['code']}: {', '.join(item['missing'])}")
    # chunk 4.3: blocking defects (DC-39) and required inspections (DC-38; not inspected by the acceptor)
    from app.modules.deployment import inspections
    open_defects = await inspections.open_blocking(db, dep.id)
    if open_defects:
        blockers.append(f"{open_defects} blocking defects are open or not verified")
    blockers += await inspections.missing_inspections(db, tid, dep.id, getattr(caller, "id", None))
    if blockers:
        raise _bad("Not ready to accept: " + "; ".join(blockers), status.HTTP_409_CONFLICT)
    approved = await versions.current(db, design)
    await versions.start(db, tid, design, "MANUAL", None, approved, caller)
    b = await versions.freeze(db, design, f"As built: {dep.package_number} accepted")
    await db.execute(text("""
        UPDATE deployments SET status = 'ACCEPTED', asbuilt_version_id = :v, accepted_by = :by, accepted_at = clock_timestamp()
        WHERE id = :id
    """), {"v": b.id, "by": caller.id, "id": dep.id})
    dep = await open_deployment(db, design.id, dep.id)
    boq = await submit_asbuilt_boq(db, tid, caller, design, dep, note, steps=ASBUILT_BOQ_STEPS if capture_flow else BOQ_STEPS)
    await audit.summary(db, tid, design.id, "asbuilt_accepted", caller, None,
                        {"package": dep.package_number, "version_no": b.version_no, "approved_version_no": approved.version_no,
                         "boq_request": boq["id"], "note": note})
    return await progress(db, tid, design, dep.id)


async def promote(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, package_id: Any = None) -> dict[str, Any]:
    """Publish one package once; a savepoint also protects callers that catch a failure and keep using the session.
    Chunk 4.4: only that package's items go live (partial handover), and only once every package it depends on is in
    service (DC-42). With several accepted packages the caller names the one to hand over."""
    from app.modules.deployment import packages
    from app.modules.approval.service import can
    if design.tenant_id != tid:
        raise _bad("Design not found", status.HTTP_404_NOT_FOUND)
    if not await can(db, caller, "network.promote"):
        raise _bad("Handover needs the 'network.promote' permission", status.HTTP_403_FORBIDDEN)
    async with db.begin_nested():
        # Topology sync and identifier checks cover the tenant. Serialize publications, then lock individual live
        # targets against ordinary network edits. Consistent tenant -> design -> asset order avoids lock inversion.
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('opsyn.handover.' || CAST(:t AS text), 0))"), {"t": str(tid)})
        await db.execute(text("SELECT id FROM designs WHERE id = :d AND tenant_id = :t FOR UPDATE"), {"d": design.id, "t": tid})
        await db.refresh(design, attribute_names=["status", "current_version_id"])
        if package_id is not None:
            dep = await open_deployment(db, design.id, package_id)
        else:
            all_ = await packages_of(db, design.id)
            waiting = [x for x in all_ if x.status in OPEN]
            if len(waiting) > 1:
                raise _bad("This design has several packages in construction ("
                           + ", ".join(x.package_number for x in waiting) + "): say which one to hand over",
                           status.HTTP_409_CONFLICT)
            dep = waiting[0] if waiting else (all_[-1] if all_ else None)
        if dep and dep.status == "PROMOTED":
            prior = (await db.execute(text("SELECT result FROM handover_batches WHERE deployment_id = :id AND tenant_id = :t"),
                                      {"id": dep.id, "t": tid})).scalar_one_or_none()
            return prior if prior is not None else {"promoted": dep.summary, "design_status": "DEPLOYED", "handover": None}
        if dep is not None:
            waits = await packages.blocking(db, dep.id)
            if waits:
                raise _bad(f"{dep.package_number} can't be handed over yet: it depends on " + ", ".join(waits)
                           + (", which is" if len(waits) == 1 else ", which are") + " not in service",
                           status.HTTP_409_CONFLICT)
        scope = {"t": tid, "d": design.id, "dep": dep.id if dep else None}
        await db.execute(text("""
            SELECT a.id FROM net_assets a WHERE a.tenant_id = :t AND (
                (a.design_id = :d AND a.deployment_id = :dep)
                OR a.id IN (SELECT asset_id FROM design_asset_refs WHERE design_id = :d AND deployment_id = :dep)
                OR a.id IN (SELECT source_asset_id FROM net_cables WHERE design_id = :d AND deployment_id = :dep
                            UNION SELECT dest_asset_id FROM net_cables WHERE design_id = :d AND deployment_id = :dep
                            UNION SELECT source_asset_id FROM net_connections WHERE design_id = :d
                            UNION SELECT dest_asset_id FROM net_connections WHERE design_id = :d))
            ORDER BY a.id FOR UPDATE
        """), scope)
        # the connections that go live with this package: both ends in it or already live
        mapping = [dict(r._mapping) for r in (await db.execute(text(f"""
            SELECT 'asset' AS kind, id::text AS proposed_id, id::text AS operational_id, 'ADD' AS change_kind
            FROM net_assets WHERE {IN_PACKAGE} AND deleted_at IS NULL
            UNION ALL SELECT 'cable', id::text, id::text, 'ADD' FROM net_cables WHERE {IN_PACKAGE} AND deleted_at IS NULL
            UNION ALL SELECT 'duct', id::text, id::text, 'ADD' FROM net_ducts WHERE {IN_PACKAGE} AND deleted_at IS NULL
            UNION ALL SELECT 'connection', k.id::text, k.id::text, 'ADD' FROM net_connections k
                WHERE k.design_id = :d AND k.deleted_at IS NULL AND {CONNECTION_READY}
            UNION ALL SELECT 'asset', id::text, asset_id::text, change_kind FROM design_asset_refs WHERE {IN_PACKAGE}
            ORDER BY 1, 2
        """), {"d": design.id, "dep": scope["dep"]})).all()]
        result = await _publish(db, tid, caller, design, dep.id if dep else None)
        dep = await open_deployment(db, design.id, dep.id)
        batch_id = uuid.uuid4()
        published_at: datetime.datetime = (await db.execute(text("SELECT clock_timestamp()"))).scalar_one()
        result["handover"] = {"id": str(batch_id), "package_number": dep.package_number,
                              "version_no": result["promoted"]["version_no"], "published_at": published_at.isoformat(), "id_map": mapping}
        await db.execute(text("""
            INSERT INTO handover_batches(id,tenant_id,deployment_id,design_id,asbuilt_version_id,published_by,published_at,result)
            VALUES (:id,:t,:dep,:d,:v,:by,:at,CAST(:r AS jsonb))
        """), {"id": batch_id, "t": tid, "dep": dep.id, "d": design.id, "v": dep.asbuilt_version_id,
               "by": caller.id, "at": published_at, "r": json.dumps(result)})
        payload = {"batch_id": str(batch_id), "design_id": str(design.id), "design_name": design.name,
                   "project_id": str(design.project_id), "actor_id": str(caller.id), "summary": result["promoted"]}
        await db.execute(text("INSERT INTO handover_outbox(tenant_id,batch_id,payload) VALUES (:t,:b,CAST(:p AS jsonb))"),
                         {"t": tid, "b": batch_id, "p": json.dumps(payload)})
        return result


async def _publish(db: AsyncSession, tid: uuid.UUID, caller: Any, design: Design, package_id: Any = None) -> dict[str, Any]:
    from app.modules.network.topology import sync_derived_connections
    dep = await _require_open(db, design, accepted_ok=True, package_id=package_id)
    scope = {"d": design.id, "dep": dep.id}
    not_verified = (await db.execute(text(f"""
        SELECT (SELECT count(*) FROM net_assets WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED')
             + (SELECT count(*) FROM net_cables WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED'),
               (SELECT count(*) FROM net_ducts WHERE {IN_PACKAGE} AND deleted_at IS NULL AND lifecycle_status <> 'VERIFIED')
    """), scope)).one()
    if sum(not_verified):
        raise _bad(not_verified_words(*not_verified), status.HTTP_409_CONFLICT)
    clashes = list((await db.execute(text("""
        SELECT a.asset_code FROM net_assets a JOIN net_assets l ON l.tenant_id = a.tenant_id AND l.asset_type = a.asset_type
             AND l.asset_code = a.asset_code AND l.design_id IS NULL AND l.deleted_at IS NULL
        WHERE a.design_id = :d AND a.deployment_id = :dep AND a.deleted_at IS NULL
        UNION
        SELECT c.asset_code FROM net_cables c JOIN net_cables l ON l.tenant_id = c.tenant_id
             AND l.asset_code = c.asset_code AND l.design_id IS NULL AND l.deleted_at IS NULL
        WHERE c.design_id = :d AND c.deployment_id = :dep AND c.deleted_at IS NULL
        UNION
        SELECT u.asset_code FROM net_ducts u JOIN net_ducts l ON l.tenant_id = u.tenant_id
             AND l.asset_code = u.asset_code AND l.design_id IS NULL AND l.deleted_at IS NULL
        WHERE u.design_id = :d AND u.deployment_id = :dep AND u.deleted_at IS NULL
        ORDER BY 1 LIMIT 20
    """), scope)).scalars())
    if clashes:
        raise _bad(f"These codes are already used in the live network; rename them first: {', '.join(clashes)}",
                   status.HTTP_409_CONFLICT)
    await _require_reused_assets(db, design, "hand over")
    if dep.status != "ACCEPTED":                                    # chunk 3.5: acceptance comes before handover
        raise _bad("Accept the as-built first: it freezes the as-built revision and raises the as-built BOQ",
                   status.HTTP_409_CONFLICT)
    kinds = dict((await db.execute(text(f"SELECT change_kind, count(*) FROM design_asset_refs WHERE {IN_PACKAGE} "
                                        "GROUP BY 1"), scope)).all())
    reused = kinds.get("REUSE", 0)

    # The as-built state is the revision frozen when THIS package was accepted (chunk 3.5). While it is the design's
    # only package that revision is also the current one; with several packages a later acceptance has moved on, so
    # the package's own frozen revision is what counts.
    v = (await db.execute(text("SELECT id, version_no, frozen_at FROM design_versions WHERE id = :v AND design_id = :d"),
                          {"v": dep.asbuilt_version_id, "d": design.id})).first()
    current = await versions.current(db, design)
    others = (await db.execute(text("SELECT count(*) FROM deployments WHERE design_id = :d AND id <> :dep"), scope)).scalar_one()
    if v is None or v.frozen_at is None or (not others and current.id != v.id):
        raise _bad("The current revision differs from the accepted as-built revision", status.HTTP_409_CONFLICT)
    counts = (await db.execute(text(f"""
        SELECT (SELECT count(*) FROM net_assets WHERE {IN_PACKAGE} AND deleted_at IS NULL) AS assets,
               (SELECT count(*) FROM net_cables WHERE {IN_PACKAGE} AND deleted_at IS NULL) AS cables,
               (SELECT coalesce(sum(length_m), 0)::float8 FROM net_cables WHERE {IN_PACKAGE} AND deleted_at IS NULL) AS cable_m,
               (SELECT count(*) FROM net_ducts WHERE {IN_PACKAGE} AND deleted_at IS NULL) AS ducts
    """), scope)).one()
    # The same rows become live: lifecycle ACTIVE, no design, their own lineage kept and the design recorded
    # as their origin (one audit row each: "promote"); deployment_id stays: the package that built them
    for t in ("net_assets", "net_ducts", "net_cables"):
        await db.execute(text(f"""
            UPDATE {t} SET lifecycle_status = 'ACTIVE', origin_design_id = design_id, design_id = NULL, updated_at = now()
            WHERE {IN_PACKAGE} AND deleted_at IS NULL
        """), scope)
    # Connections are never field-stepped on their own: a connection is verified
    # once both its ends are (checked above), so walk it along the legal chain
    # CONSTRUCTION -> INSTALLED -> TESTING -> VERIFIED before it goes live (chunk
    # 1.1 -- it used to jump CONSTRUCTION -> ACTIVE, off the lifecycle graph).
    # Chunk 4.4: only the connections whose two ends are live now (in this package or handed over before) go with it;
    # the rest wait for the package of their other end.
    await audit.bulk(db)
    for step in ("INSTALLED", "TESTING", "VERIFIED"):
        await db.execute(text(f"""
            UPDATE net_connections k SET lifecycle_status = :s
            WHERE k.design_id = :d AND k.deleted_at IS NULL AND k.lifecycle_status = :from AND {CONNECTION_LIVE}
        """), {"d": design.id, "s": step, "from": CHAIN[CHAIN.index(step) - 1]})
    await audit.bulk(db, on=False)
    await db.execute(text(f"""
        UPDATE net_connections k SET lifecycle_status = 'ACTIVE', design_id = NULL, updated_at = now()
        WHERE k.design_id = :d AND k.lifecycle_status = 'VERIFIED' AND {CONNECTION_LIVE}
    """), {"d": design.id})
    # Proposed changes to live assets, all or nothing (the checks above passed, so every one must apply)
    apply = {"d": design.id, "dep": dep.id, "by": caller.id}
    modified_ids = [str(i) for i in (await db.execute(text(APPLY_MODIFY_SQL), apply)).scalars()]
    retired_ids = [str(i) for i in (await db.execute(text(APPLY_RETIRE_SQL), apply)).scalars()]
    modified, retired = len(modified_ids), len(retired_ids)
    if (modified, retired) != (kinds.get("MODIFY", 0), kinds.get("RETIRE", 0)):
        raise RuntimeError(f"handover applied {modified}/{kinds.get('MODIFY', 0)} changes and "
                           f"{retired}/{kinds.get('RETIRE', 0)} retirements")       # rolls the handover back
    await sync_derived_connections(db, tid)
    summary = {"assets": counts.assets, "cables": counts.cables, "cable_m": round(counts.cable_m, 1), "ducts": counts.ducts,
               "reused": reused, "modified": modified, "retired": retired,      # live assets: nothing created for them
               "version_no": v.version_no}
    await db.execute(text("""
        UPDATE deployments SET status = 'PROMOTED', promoted_by = :by, promoted_at = clock_timestamp(),
               summary = CAST(:s AS jsonb) WHERE id = :id
    """), {"by": caller.id, "s": json.dumps(summary), "id": dep.id})
    # The design is DEPLOYED with its last item: nothing of it left to build, release or apply (chunk 4.4)
    remaining = (await db.execute(text("""
        SELECT (SELECT count(*) FROM net_assets WHERE design_id = :d AND deleted_at IS NULL)
             + (SELECT count(*) FROM net_cables WHERE design_id = :d AND deleted_at IS NULL)
             + (SELECT count(*) FROM net_ducts WHERE design_id = :d AND deleted_at IS NULL)
             + (SELECT count(*) FROM design_asset_refs r LEFT JOIN deployments x ON x.id = r.deployment_id
                 WHERE r.design_id = :d AND (x.id IS NULL OR x.status <> 'PROMOTED'))
    """), {"d": design.id})).scalar_one()
    summary["remaining"] = remaining
    summary["package"] = dep.package_number
    if not remaining:
        design.status = "DEPLOYED"
    design.updated_at = datetime.datetime.now(datetime.timezone.utc)
    await db.flush()
    if not remaining:   # chunk C.9: the project's abbreviation is freed once all its designs are handed over
        from app.modules.projects import abbreviation
        summary["abbreviation_released"] = await abbreviation.release_if_handed_over(db, design.project_id)
    await audit.summary(db, tid, design.id, "promoted", caller, None, summary)
    if modified or retired:     # the live rows' own audit entries carry no design: record which design changed them
        await audit.summary(db, tid, design.id, "live_assets_changed", caller, None,
                            {"modified": modified_ids, "retired": retired_ids})
    # Notifications are delivered from the durable outbox after this transaction commits.
    return {"promoted": summary, "design_status": design.status}
