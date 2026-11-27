# ============================================================
# OPSYN — app/modules/network/live_metrics.py   (chunk 6.2, DC-3: the legacy registry is retired)
# The operational figures that used to count the legacy registry (infrastructure_nodes, infra_ports) now count the
# live network:
#   - a node is a live network device: a core or distribution asset type that is equipment, not a place
#     (POP / site / room / rack are places; poles, chambers and customer equipment are not nodes)
#   - a site is a live POP or site
#   - live: in the live network (no design, not deleted) and in a live lifecycle state; active: ACTIVE or VERIFIED
#     (a FAULTY device is live but not available)
#   - port utilisation: allocated serving ports / serving ports, the 5.4 capacity measures (asset_capacity):
#     splitter inputs and uplinks don't serve customers and are not counted
# ============================================================

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.network.asset_types import ASSET_TYPES
from app.modules.network.lifecycle import LIVE_STATES

PLACES = ("POP", "SITE", "ROOM", "RACK")
NODE_TYPES: tuple[str, ...] = tuple(t.code for t in ASSET_TYPES.values()
                                    if t.tier in ("core", "distribution") and t.code not in PLACES)
SITE_TYPES = ("POP", "SITE")
ACTIVE = ("ACTIVE", "VERIFIED")
NOT_SERVING = ("SPLITTER_IN", "FDT_IN", "UPLINK")

_LIVE = "a.design_id IS NULL AND a.deleted_at IS NULL AND a.lifecycle_status = ANY(:live)"
_P = {"live": list(LIVE_STATES), "nodes": list(NODE_TYPES), "sites": list(SITE_TYPES), "active": list(ACTIVE),
      "not_serving": list(NOT_SERVING)}

# per tenant (tenant_id, numerator, denominator): used by the hourly metric snapshots, which sweep every tenant
NODE_AVAILABILITY_SQL = f"""
    SELECT a.tenant_id,
           count(*) FILTER (WHERE a.lifecycle_status = ANY(:active)) AS num,
           count(*) AS den
    FROM net_assets a WHERE {_LIVE} AND a.asset_type = ANY(:nodes)
    GROUP BY a.tenant_id
"""
PORT_UTILISATION_SQL = f"""
    SELECT a.tenant_id, count(x.id) AS num, count(p.id) AS den
    FROM net_assets a
    JOIN net_ports p ON p.asset_id = a.id AND p.port_type <> ALL(:not_serving)
    LEFT JOIN net_capacity_claims x ON x.port_id = p.id AND x.released_at IS NULL AND x.kind = 'ALLOCATED'
    WHERE {_LIVE}
    GROUP BY a.tenant_id
"""
SNAPSHOT_PARAMS = _P


async def node_counts(db: AsyncSession, tid: Any) -> dict[str, int]:
    r = (await db.execute(text(f"""
        SELECT count(*) FILTER (WHERE a.asset_type = ANY(:nodes)) AS total_nodes,
               count(*) FILTER (WHERE a.asset_type = ANY(:nodes) AND a.lifecycle_status = ANY(:active)) AS active_nodes,
               count(*) FILTER (WHERE a.asset_type = ANY(:sites) AND a.lifecycle_status = ANY(:active)) AS active_sites
        FROM net_assets a WHERE a.tenant_id = :t AND {_LIVE}
    """), {**_P, "t": tid})).one()
    return {"total_nodes": r.total_nodes, "active_nodes": r.active_nodes, "active_sites": r.active_sites}


async def device_utilisation(db: AsyncSession, tid: Any, limit: int | None = None) -> list[dict[str, Any]]:
    """Live devices with serving ports, most used first: used = allocated serving ports, total = serving ports."""
    rows = (await db.execute(text(f"""
        SELECT a.id, a.asset_code, a.asset_type, a.name, a.lifecycle_status,
               count(x.id) AS used, count(p.id) AS total
        FROM net_assets a
        JOIN net_ports p ON p.asset_id = a.id AND p.port_type <> ALL(:not_serving)
        LEFT JOIN net_capacity_claims x ON x.port_id = p.id AND x.released_at IS NULL AND x.kind = 'ALLOCATED'
        WHERE a.tenant_id = :t AND {_LIVE}
        GROUP BY a.id
        ORDER BY count(x.id)::float / count(p.id) DESC, a.asset_code
        {"LIMIT :lim" if limit else ""}
    """), {**_P, "t": tid, "lim": limit})).all()
    return [{"id": str(r.id), "asset_code": r.asset_code, "asset_type": r.asset_type, "name": r.name or r.asset_code,
             "status": r.lifecycle_status, "used": r.used, "total": r.total,
             "utilisation_pct": round(r.used / r.total * 100) if r.total else 0} for r in rows]
