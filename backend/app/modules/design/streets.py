# ============================================================
# OPSYN DESIGN STREETS — app/modules/design/streets.py
# Field collection & as-built capture, phase 1 (spec: "Streets and borrowed items").
#
# An item belongs to the street it physically sits on (net_assets.street):
#   1. the engine's own stamp, attributes.road_name (output_layers.py), unless it is the engine's "UNASSIGNED";
#   2. else the nearest named road of the design's road input within REACH_M, its name read from the same
#      properties the engine looks at (street_utils._detect_street_field);
#   3. else NULL: the item is reported as unnamed (the planned geocoding fills these later).
# An item is BORROWED when its wing or FDT belongs to another street: source_street names that street (the wing's
# head FAT first, then the FDT), and is NULL when they agree. The ODK list shows a borrowed item under the street it
# sits on, labelled with its source street; the BOQ counts it where it sits.
#
# attribute() runs when a package is released (deployment.deploy) and again when an added or moved box is staged.
# It only writes rows whose street or source street changes.
# ============================================================

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# The engine's preferred street-name fields, in its order (fttx_designer/engine/street_utils.py)
STREET_KEYS = ("street_name", "street", "road_name", "name", "Street", "STREET", "ROAD_NAME", "Name")
UNNAMED = "UNASSIGNED"
REACH_M = 50.0
BOX_TYPES = ("FDT", "FAT", "CLOSURE", "POLE", "HANDHOLE")

_ROAD_NAME = "coalesce(" + ", ".join(f"NULLIF(trim(i.properties->>'{k}'), '')" for k in STREET_KEYS) + ")"


async def attribute(db: AsyncSession, design_id: Any, asset_ids: list[Any] | None = None) -> dict[str, int]:
    """Set street and source_street on the design's boxes (all, or those named). → counts named / unnamed / borrowed."""
    scope = "AND a.id = ANY(:ids)" if asset_ids is not None else ""
    params: dict[str, Any] = {"d": design_id, "types": list(BOX_TYPES), "unnamed": UNNAMED, "reach": REACH_M}
    if asset_ids is not None:
        params["ids"] = list(asset_ids)
    # 1 + 2: the engine's stamp, else the nearest named road in reach
    await db.execute(text(f"""
        WITH named AS (
            SELECT a.id,
                   coalesce(NULLIF(NULLIF(trim(a.attributes->>'road_name'), ''), :unnamed),
                            (SELECT {_ROAD_NAME} FROM design_inputs i
                             WHERE i.design_id = a.design_id AND i.layer_key = 'road' AND {_ROAD_NAME} IS NOT NULL
                               AND ST_DWithin(i.geom::geography, a.geom::geography, :reach)
                             ORDER BY i.geom::geography <-> a.geom::geography LIMIT 1)) AS street
            FROM net_assets a
            WHERE a.design_id = :d AND a.deleted_at IS NULL AND a.asset_type = ANY(:types) {scope}
        )
        UPDATE net_assets a SET street = n.street, updated_at = now()
        FROM named n WHERE a.id = n.id AND a.street IS DISTINCT FROM n.street
    """), params)
    # borrowed: the wing head's street, then the FDT's, when it differs from the item's own
    await db.execute(text(f"""
        WITH owner AS (
            SELECT a.id,
                   (SELECT h.street FROM net_assets h
                    WHERE h.design_id = a.design_id AND h.deleted_at IS NULL AND h.asset_type = 'FAT'
                      AND h.attributes->>'parent_fdt_code' = a.attributes->>'parent_fdt_code'
                      AND h.attributes->>'wing' = a.attributes->>'wing' AND h.attributes->>'sequence' = '1'
                      AND h.id <> a.id LIMIT 1) AS wing_street,
                   (SELECT f.street FROM net_assets f
                    WHERE f.design_id = a.design_id AND f.deleted_at IS NULL AND f.asset_type = 'FDT'
                      AND f.asset_code = a.attributes->>'parent_fdt_code' LIMIT 1) AS fdt_street
            FROM net_assets a
            WHERE a.design_id = :d AND a.deleted_at IS NULL AND a.asset_type = ANY(:types) {scope}
        ), source AS (
            SELECT o.id, CASE
                WHEN a.street IS NULL THEN NULL
                WHEN o.wing_street IS NOT NULL AND o.wing_street <> a.street THEN o.wing_street
                WHEN o.fdt_street IS NOT NULL AND o.fdt_street <> a.street THEN o.fdt_street
                END AS source_street
            FROM owner o JOIN net_assets a ON a.id = o.id
        )
        UPDATE net_assets a SET source_street = s.source_street, updated_at = now()
        FROM source s WHERE a.id = s.id AND a.source_street IS DISTINCT FROM s.source_street
    """), params)
    row = (await db.execute(text(f"""
        SELECT count(*) FILTER (WHERE a.street IS NOT NULL) AS named,
               count(*) FILTER (WHERE a.street IS NULL) AS unnamed,
               count(*) FILTER (WHERE a.source_street IS NOT NULL) AS borrowed
        FROM net_assets a
        WHERE a.design_id = :d AND a.deleted_at IS NULL AND a.asset_type = ANY(:types) {scope}
    """), params)).one()
    return {"named": row.named, "unnamed": row.unnamed, "borrowed": row.borrowed}


async def by_street(db: AsyncSession, design_id: Any, deployment_id: Any = None) -> list[dict[str, Any]]:
    """The boxes of a design (or one package) grouped by the street they sit on, borrowed ones labelled.
    Items with no street come last under street None."""
    rows = (await db.execute(text("""
        SELECT a.id, a.asset_code, a.proposed_code, a.asset_type, a.street, a.source_street, a.capture_status
        FROM net_assets a
        WHERE a.design_id = :d AND a.deleted_at IS NULL AND a.asset_type = ANY(:types)
          AND (CAST(:dep AS uuid) IS NULL OR a.deployment_id = :dep)
        ORDER BY a.street NULLS LAST, a.asset_type, coalesce(a.proposed_code, a.asset_code)
    """), {"d": design_id, "types": list(BOX_TYPES), "dep": deployment_id})).all()
    out: list[dict[str, Any]] = []
    for r in rows:
        if not out or out[-1]["street"] != r.street:
            out.append({"street": r.street, "items": []})
        out[-1]["items"].append({"id": str(r.id), "code": r.proposed_code or r.asset_code, "type": r.asset_type,
                                 "borrowed_from": r.source_street, "capture_status": r.capture_status})
    return out
