# ============================================================
# OPSYN DESIGN AS-BUILT BOQ — app/modules/design/asbuilt_boq.py
# Field collection & as-built capture, phase 8 (spec: "As-built output and BOQ").
#
# One construction package, counted twice by the same BOQ rules (boq_lines.aggregate: devices by type, cables by
# category and fibre count, slack and allowances per cable end):
#   proposed   what was released: every proposed box (NOT_INSTALLED included, ADDED not), every proposed cable at
#              its designed length (design_geom) -- cables a capture retired included, cables it added not
#   as built   what stands after the as-built design approval: boxes NOT_INSTALLED left out, ADDED in; cables at
#              their present length (rerouted lines), none ending at a not-installed box
# → lines with proposed / as-built / difference; the difference named: items proposed but not built (NOT_INSTALLED)
#   and items built but not proposed (ADDED); per street, boxes counted on the street where they sit (a borrowed item
#   on the street it sits on); per cable, the designed and as-built length of every cable whose length changed.
# Export is unchanged: the as-built BOQ request keeps its own lines (submit_asbuilt_boq); this comparison rides along.
# ============================================================

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design import boq_lines

BOX_TYPES = ("FDT", "FAT", "CLOSURE", "POLE", "HANDHOLE")


def _q(line: boq_lines.Line | None) -> Decimal:
    return line.quantity if line is not None else Decimal(0)


def _num(v: Decimal, unit: str) -> float | int:
    return float(v.quantize(Decimal("0.1"), ROUND_HALF_UP)) if unit == "m" else int(v)


async def _rows(db: AsyncSession, design_id: Any, deployment_id: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    p = {"d": design_id, "dep": deployment_id}
    assets = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT id::text AS id, lineage_id::text AS lineage_id, asset_type, attributes, capture_status,
               coalesce(proposed_code, asset_code) AS design_code, asset_code, street, source_street
        FROM net_assets WHERE design_id = :d AND deployment_id = :dep AND deleted_at IS NULL
    """), p)).all()]
    cables = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT id::text AS id, lineage_id::text AS lineage_id, asset_code, cable_category, fiber_count,
               installation_type, source_asset_id::text AS source_asset_id, dest_asset_id::text AS dest_asset_id,
               deleted_at IS NOT NULL AS gone, attributes ? 'retired_by_capture' AS retired,
               attributes ? 'as_built_added' AS added,
               round(coalesce(ST_Length(design_geom::geography), length_m)::numeric, 1) AS designed_m,
               length_m AS present_m
        FROM net_cables WHERE design_id = :d AND deployment_id = :dep
          AND (deleted_at IS NULL OR attributes ? 'retired_by_capture')
    """), p)).all()]
    return assets, cables


async def comparison(db: AsyncSession, design_id: Any, deployment_id: Any) -> dict[str, Any]:
    assets, cables = await _rows(db, design_id, deployment_id)
    allowances = boq_lines.parse_allowances((await db.execute(text("SELECT boq_allowances FROM designs WHERE id = :d"),
                                                              {"d": design_id})).scalar_one_or_none())
    end_types = await boq_lines._end_types(db, assets, cables)
    not_built = {a["id"] for a in assets if a["capture_status"] == "NOT_INSTALLED"}
    proposed_assets = [a for a in assets if a["capture_status"] != "ADDED"]
    built_assets = [a for a in assets if a["id"] not in not_built]
    proposed_cables = [{**c, "length_m": c["designed_m"], "route_length_m": None} for c in cables if not c["added"]]
    built_cables = [{**c, "length_m": c["present_m"], "route_length_m": None} for c in cables
                    if not c["gone"] and c["source_asset_id"] not in not_built and c["dest_asset_id"] not in not_built]
    proposed = {ln.key: ln for ln in boq_lines.aggregate(proposed_assets, proposed_cables, [], allowances, end_types)}
    built = {ln.key: ln for ln in boq_lines.aggregate(built_assets, built_cables, [], allowances, end_types)}
    order = boq_lines.GROUP_ORDER
    lines = []
    for key in sorted(set(proposed) | set(built), key=lambda k: (order.get((proposed.get(k) or built[k]).group, 9),
                                                                 (proposed.get(k) or built[k]).item)):
        ref = proposed.get(key) or built[key]
        p, b = _q(proposed.get(key)), _q(built.get(key))
        lines.append({"key": key, "group": ref.group, "item": ref.item, "code": ref.code, "unit": ref.unit,
                      "fiber_count": ref.fiber_count, "proposed": _num(p, ref.unit), "as_built": _num(b, ref.unit),
                      "difference": _num(b - p, ref.unit)})
    # per street: boxes where they sit
    streets: dict[tuple[str | None, str], dict[str, Any]] = {}
    for a in assets:
        if a["asset_type"] not in BOX_TYPES:
            continue
        s = streets.setdefault((a["street"], a["asset_type"]), {"street": a["street"], "type": a["asset_type"],
                                                                "proposed": 0, "as_built": 0, "borrowed": 0})
        s["proposed"] += a["capture_status"] != "ADDED"
        s["as_built"] += a["id"] not in not_built
        s["borrowed"] += a["source_street"] is not None and a["id"] not in not_built
    per_street = [{**s, "difference": s["as_built"] - s["proposed"]}
                  for s in sorted(streets.values(), key=lambda s: (s["street"] is None, s["street"] or "", s["type"]))]
    changed = [{"code": c["asset_code"], "category": c["cable_category"], "fiber_count": c["fiber_count"],
                "proposed_m": float(c["designed_m"]) if not c["added"] else None,
                "as_built_m": float(c["present_m"]) if not c["gone"] else None,
                "why": "retired by an added box" if c["retired"] else "added" if c["added"] else "rerouted"}
               for c in cables
               if c["retired"] or c["added"] or abs(Decimal(str(c["present_m"] or 0)) - Decimal(str(c["designed_m"] or 0))) >= Decimal("0.1")]
    return {
        "lines": lines,
        "not_installed": [{"code": a["design_code"], "type": a["asset_type"], "street": a["street"]}
                          for a in assets if a["id"] in not_built],
        "added": [{"code": a["asset_code"], "design_code": a["design_code"], "type": a["asset_type"], "street": a["street"]}
                  for a in assets if a["capture_status"] == "ADDED"],
        "streets": per_street,
        "cables": sorted(changed, key=lambda c: c["code"]),
    }


async def for_package(db: AsyncSession, tid: uuid.UUID, design: Any, deployment_id: Any) -> dict[str, Any]:
    dep = (await db.execute(text("SELECT id, package_number FROM deployments WHERE id = :p AND design_id = :d"),
                            {"p": deployment_id, "d": design.id})).first()
    if dep is None:
        from fastapi import HTTPException
        raise HTTPException(404, "Construction package not found")
    return {"package_id": str(dep.id), "package_number": dep.package_number,
            **await comparison(db, design.id, dep.id)}
