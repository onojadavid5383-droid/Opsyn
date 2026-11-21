# ============================================================
# OPSYN — deployment/quantities.py
# Chunk 4.1: reported, verified and accepted progress quantities, line by line against the released baseline.
#
# The released BOQ baseline (chunk 2.1) keeps, per line, its source features and each one's contribution
# (boq_item_sources). Progress is computed from those, never from geometry or a single percentage:
#   baseline    the released line quantity
#   reported    contributions of sources the field reports installed (INSTALLED, VERIFIED, or live after handover)
#   verified    contributions of sources verified (VERIFIED, or live after handover)
#   accepted    once the package is accepted as built: the as-built child BOQ's quantity for the same line
#   materials   chunk 4.2 (DC-36): issued, returned, installed (= reported) and unaccounted = issued − returned −
#               installed, per purchased line; positive = material out with nobody accounting for it
# In a contribution that contains a cable's route (route length, engineering metres, bulk metres), the cable's
# installed (as-built) length replaces the designed route where the field captured one -- the same substitution as the
# as-built BOQ (boq_lines "installed_length", boq_pricing installed=True), so reported and accepted reconcile.
# Allowances (slack, loops, sag) and counts contribute their baseline quantity once the source is installed.
# A reused live asset ("reference" lines) is existing plant: shown, never counted as construction progress.
# A line whose quantity isn't fully attributed to features (manual lines, template remainders) can't be measured from
# the field: its unattributed part is reported as such instead of being guessed.
# ============================================================

from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

REPORTED = ("INSTALLED", "VERIFIED", "ACTIVE")
# contributions that contain a cable's designed route (boq_lines / boq_pricing rules)
ROUTE_RULES = ("route_length", "mapping:engineering_m", "length_class:bulk")
VERIFIED = ("VERIFIED", "ACTIVE")
ZERO = Decimal("0")


def _q(v: Decimal | None) -> str | None:
    return None if v is None else str(v.quantize(Decimal("0.001")))


async def reconcile(db: AsyncSession, tid: Any, design: Any, package_id: Any = None) -> dict[str, Any]:
    """Per-line quantity states of one construction package against the released baseline. Chunk 4.4: a design can
    have several packages, all released against the same baseline; each package then answers for the part of every
    line that its own devices and cables account for (a line none of its items contributes to is not its line)."""
    from app.modules.deployment import packages
    from app.modules.deployment.service import open_deployment, packages_of
    dep = await open_deployment(db, design.id, package_id)
    pool = await packages.unreleased(db, design.id)
    shared = len(await packages_of(db, design.id)) > 1 or bool(pool["asset"] or pool["cable"])
    if dep is None or dep.boq_id is None:
        return {"package_number": dep.package_number if dep else None, "baseline": None, "lines": [], "totals": []}
    base = (await db.execute(text("SELECT id, boq_number FROM project_boq WHERE id = :b"), {"b": dep.boq_id})).one()
    built = (await db.execute(text("""
        SELECT id, boq_number, boq_status FROM project_boq WHERE as_built_deployment_id = :dep AND tenant_id = :t
    """), {"dep": dep.id, "t": tid})).first() if dep.status in ("ACCEPTED", "PROMOTED") else None

    lines = (await db.execute(text("""
        SELECT id, line_key, item_source, item_name, item_code, unit, quantity, rule, origin, group_name, purchase
        FROM boq_items WHERE boq_id = :b ORDER BY item_source, group_name, item_name, line_key
    """), {"b": base.id})).all()
    sources = (await db.execute(text("""
        SELECT s.boq_item_id, s.feature_kind, s.quantity, coalesce(a.deployment_id, c.deployment_id) AS package,
               coalesce(a.lifecycle_status, c.lifecycle_status) AS state,
               c.installed_length_m, c.route_length_m,
               s.feature_kind IN ('asset', 'cable')
                 AND ((a.id IS NULL AND c.id IS NULL) OR coalesce(a.deleted_at, c.deleted_at) IS NOT NULL) AS gone
        FROM boq_item_sources s
        LEFT JOIN net_assets a ON s.feature_kind = 'asset' AND a.id = s.feature_id AND a.tenant_id = s.tenant_id
        LEFT JOIN net_cables c ON s.feature_kind = 'cable' AND c.id = s.feature_id AND c.tenant_id = s.tenant_id
        WHERE s.boq_item_id = ANY(:ids)
    """), {"ids": [ln.id for ln in lines]})).all()
    by_line: dict[Any, list[Any]] = {}
    for s in sources:
        by_line.setdefault(s.boq_item_id, []).append(s)
    moved: dict[Any, tuple[Decimal, Decimal]] = {}                # chunk 4.2: issued, returned per baseline line
    for m in (await db.execute(text("""
        SELECT boq_item_id, sum(quantity) FILTER (WHERE kind = 'ISSUE') AS issued,
               sum(quantity) FILTER (WHERE kind = 'RETURN') AS returned
        FROM material_movements WHERE deployment_id = :dep GROUP BY boq_item_id
    """), {"dep": dep.id})).all():
        moved[m.boq_item_id] = (Decimal(m.issued or 0), Decimal(m.returned or 0))
    accepted: dict[str, Decimal] = {}
    built_lines: dict[str, Any] = {}
    if built is not None:
        for r in (await db.execute(text("""
            SELECT line_key, item_source, item_name, item_code, unit, quantity, rule, group_name
            FROM boq_items WHERE boq_id = :b
        """), {"b": built.id})).all():
            accepted[r.line_key] = Decimal(r.quantity)
            built_lines[r.line_key] = r

    out: list[dict[str, Any]] = []
    for ln in lines:
        srcs = by_line.get(ln.id, [])
        baseline = Decimal(ln.quantity)
        existing = ln.rule == "reference"
        built_items = [s for s in srcs if s.feature_kind in ("asset", "cable")]
        if shared and built_items:
            srcs = [s for s in built_items if s.package == dep.id]
            if not srcs:
                continue                                        # another package's line
            baseline = sum((Decimal(s.quantity) for s in srcs), ZERO)       # this package's share of the line
        attributed = sum((Decimal(s.quantity) for s in srcs), ZERO)
        reported = verified = ZERO
        removed = 0
        for s in srcs:
            if s.gone:
                removed += 1
                continue
            share = Decimal(s.quantity)
            if ln.rule == "length_class:bulk" and s.feature_kind == "cable" and s.route_length_m is not None:
                # DC-37: the length class's minimum spare is issued with the cable but not installed -- installed
                # metres only (the as-built BOQ's rule); unreturned spare shows as unaccounted material
                share = Decimal(s.installed_length_m if s.installed_length_m is not None else s.route_length_m)
            elif (ln.rule in ROUTE_RULES and s.feature_kind == "cable" and s.installed_length_m is not None
                    and s.route_length_m is not None):
                # the field's measured length replaces the designed route inside this contribution; allowances
                # stay as released (the as-built BOQ does the same)
                share = share - Decimal(s.route_length_m) + Decimal(s.installed_length_m)
            if s.state in REPORTED:
                reported += share
            if s.state in VERIFIED:
                verified += share
        unattributed = baseline - attributed
        acc = accepted.get(ln.line_key) if built is not None else None
        issued, returned = moved.get(ln.id, (ZERO, ZERO))
        material = None
        if not existing and ln.purchase:
            # installed material: the verified quantity, or what the field reported while verification is pending
            material = {"issued": _q(issued), "returned": _q(returned), "installed": _q(reported),
                        "unaccounted": _q(issued - returned - reported)}
        out.append({
            "id": str(ln.id), "purchase": ln.purchase, "materials": material,
            "line_key": ln.line_key, "kind": "priced" if ln.item_source == "product" else "engineering",
            "item": ln.item_name, "code": ln.item_code, "group": ln.group_name, "unit": ln.unit, "rule": ln.rule,
            "origin": ln.origin, "existing": existing, "sources": len(srcs), "removed_sources": removed,
            "baseline": _q(baseline),
            "unattributed": _q(unattributed) if unattributed != ZERO else None,
            "reported": None if existing else _q(reported),
            "verified": None if existing else _q(verified),
            "accepted": None if existing or built is None else _q(acc if acc is not None else ZERO),
            "difference": None if existing or built is None else _q((acc if acc is not None else ZERO) - baseline),
        })
    if built is not None:                                       # scope that exists only as built (added by variation)
        known = {ln.line_key for ln in lines}
        for key, r in built_lines.items():
            if key not in known and r.rule != "reference":
                q = Decimal(r.quantity)
                out.append({"id": None, "purchase": True, "materials": None,
                            "line_key": key, "kind": "priced" if r.item_source == "product" else "engineering",
                            "item": r.item_name, "code": r.item_code, "group": r.group_name, "unit": r.unit,
                            "rule": r.rule, "origin": "as_built", "existing": False, "sources": 0, "removed_sources": 0,
                            "baseline": _q(ZERO), "unattributed": None, "reported": None, "verified": None,
                            "accepted": _q(q), "difference": _q(q), "added": True})

    totals: dict[tuple[str, str], dict[str, Decimal]] = {}
    for r in out:
        if r["existing"] or r["kind"] != "engineering":
            continue                                            # priced lines restate the same quantities in products
        t = totals.setdefault((r["group"] or "", r["unit"]), {k: ZERO for k in ("baseline", "reported", "verified", "accepted")})
        for k in t:
            if r[k] is not None:
                t[k] += Decimal(r[k])
    return {
        "package_number": dep.package_number, "status": dep.status,
        "baseline": {"id": str(base.id), "boq_number": base.boq_number},
        "as_built": {"id": str(built.id), "boq_number": built.boq_number, "status": built.boq_status} if built else None,
        "lines": out,
        "totals": [{"group": g, "unit": u, **{k: _q(v) for k, v in t.items()}} for (g, u), t in sorted(totals.items())],
    }
