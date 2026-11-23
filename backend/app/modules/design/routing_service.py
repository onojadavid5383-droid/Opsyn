# ============================================================
# OPSYN DESIGN ROUTING SERVICE — app/modules/design/routing_service.py
#
# POST /designs/{id}/route: the road-graph route between two points of a
# design, computed by the FTTx engine's CableRouter (Dijkstra over the
# design's noded road inputs, device points tied in as exact vertices,
# short stubs from the road to each device). This is the ONE way a cable
# gets a ROAD_GRAPH geometry — auto design (Phase 5) and manual cable
# drawing (Phase 6) both call it (plan §2 invariant 4).
#
# Ends are given as an asset of the design / live network, or a point.
# No route → 422 with the reason; never a straight-line fallback.
# ============================================================

from __future__ import annotations

import uuid
from typing import Any

import pyproj
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.engine_bridge import ENGINE_LOCK, MissingInputs, context_for
# POST /designs/{id}/route takes "mode": "road" (default) or "pole" (route_poles: the auto
# design's pole-to-pole hop over the design's poles). Both are system routes (ROAD_GRAPH).

_GEOD = pyproj.Geod(ellps="WGS84")


async def _resolve_end(db: AsyncSession, tid: uuid.UUID, design_id: uuid.UUID, end: dict[str, Any], label: str) -> tuple[float, float, str | None]:
    if end.get("asset_id"):
        try:
            aid = uuid.UUID(str(end["asset_id"]))
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The {label} asset id is not valid")
        r = (await db.execute(text("""
            SELECT asset_code, ST_X(ST_PointOnSurface(geom)) AS lng, ST_Y(ST_PointOnSurface(geom)) AS lat
            FROM net_assets WHERE id = :id AND tenant_id = :tid AND deleted_at IS NULL
              AND (design_id = :d OR design_id IS NULL)
        """), {"id": aid, "tid": tid, "d": design_id})).first()
        if r is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"The {label} asset is not in this design or the live network")
        return float(r.lng), float(r.lat), r.asset_code
    try:
        lng, lat = float(end["lng"]), float(end["lat"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Give the {label} as an asset_id or as lng and lat")
    if not (-180 <= lng <= 180 and -90 <= lat <= 90):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The {label} point is out of range")
    return lng, lat, None


async def route(db: AsyncSession, tid: uuid.UUID, design: Any, start: dict[str, Any], end: dict[str, Any]) -> dict[str, Any]:
    from fastapi.concurrency import run_in_threadpool

    a_lng, a_lat, a_code = await _resolve_end(db, tid, design.id, start, "start")
    b_lng, b_lat, b_code = await _resolve_end(db, tid, design.id, end, "end")
    try:
        ctx = await context_for(db, tid, design)
    except MissingInputs as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))

    def _run():
        with ENGINE_LOCK:
            geom, _len = ctx.router.find_shortest_path_points(ctx.to_utm(a_lng, a_lat), ctx.to_utm(b_lng, b_lat))
        if geom is None or geom.isEmpty():
            return None
        return [ctx.to_wgs(p.x(), p.y()) for p in geom.asPolyline()]

    coords = await run_in_threadpool(_run)
    if not coords or len(coords) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"No road route joins {a_code or 'the start'} and {b_code or 'the end'}. "
                            "Check that the design's roads connect between them.")
    return _answer(coords, a_lng, a_lat, b_lng, b_lat, a_code, b_code)


def _answer(coords: list, a_lng: float, a_lat: float, b_lng: float, b_lat: float,
            a_code: str | None, b_code: str | None, how: str = "road") -> dict[str, Any]:
    lons, lats = zip(*coords)
    length = abs(_GEOD.line_length(lons, lats))
    straight = abs(_GEOD.line_length([a_lng, b_lng], [a_lat, b_lat]))
    return {
        "geometry": {"type": "LineString", "coordinates": [list(c) for c in coords]},
        "length_m": round(length, 1), "straight_line_m": round(straight, 1),
        "route_method": "ROAD_GRAPH", "route_mode": how, "from_code": a_code, "to_code": b_code,
    }


# ── Pole to pole (the auto design's aerial hop, for manual cables) ──
# A box farther than this from every pole can't be hung on the pole line.
POLE_LEAD_MAX_M = 50.0


async def _pole_points(db: AsyncSession, tid: uuid.UUID, design: Any) -> list[tuple[float, float]]:
    """Every pole the design can hang a cable on: its uploaded poles, the poles placed in it,
    and live poles in its road area."""
    rows = (await db.execute(text("""
        WITH area AS (SELECT ST_Expand(ST_Extent(geom), 0.002) AS box FROM design_inputs
                      WHERE design_id = :d AND layer_key = 'road')
        SELECT ST_X(geom) AS lng, ST_Y(geom) AS lat FROM design_inputs
        WHERE design_id = :d AND tenant_id = :tid AND layer_key = 'pole' AND GeometryType(geom) = 'POINT'
        UNION ALL
        SELECT ST_X(a.geom), ST_Y(a.geom) FROM net_assets a, area
        WHERE a.tenant_id = :tid AND a.asset_type = 'POLE' AND a.deleted_at IS NULL
          AND a.lifecycle_status <> 'RETIRED' AND GeometryType(a.geom) = 'POINT'
          AND (a.design_id = :d OR (a.design_id IS NULL AND area.box IS NOT NULL AND a.geom && area.box))
    """), {"d": design.id, "tid": tid})).all()
    return [(float(r.lng), float(r.lat)) for r in rows]


async def route_poles(db: AsyncSession, tid: uuid.UUID, design: Any, start: dict[str, Any], end: dict[str, Any]) -> dict[str, Any]:
    """Hang a cable on the pole line between two points, as the auto design's pole-to-pole mode does:
    each end leads to its nearest pole, then the cable hops pole to pole along the streets."""
    from fastapi.concurrency import run_in_threadpool

    a_lng, a_lat, a_code = await _resolve_end(db, tid, design.id, start, "start")
    b_lng, b_lat, b_code = await _resolve_end(db, tid, design.id, end, "end")
    try:
        ctx = await context_for(db, tid, design)
    except MissingInputs as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    wgs = await _pole_points(db, tid, design)
    if len(wgs) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "This design has no poles to hang the cable on. Upload or place poles, or follow the roads.")

    def _run() -> tuple[list | None, str]:
        poles: list = []
        for lng, lat in wgs:                     # one pole per spot (an uploaded pole and its placed copy)
            p = ctx.to_utm(lng, lat)
            if all(abs(p.x() - q.x()) > 0.5 or abs(p.y() - q.y()) > 0.5 for q in poles):
                poles.append(p)
        a, b = ctx.to_utm(a_lng, a_lat), ctx.to_utm(b_lng, b_lat)
        with ENGINE_LOCK:
            router = ctx.pole_router(poles)
            anchors = []
            for p, code, label in ((a, a_code, "start"), (b, b_code, "end")):
                near = min(router._support_poles, key=lambda s: router.dist_calc.distance_points(s.geometry, p))
                gap = router.dist_calc.distance_points(near.geometry, p)
                if gap > POLE_LEAD_MAX_M:
                    return None, (f"{code or 'The ' + label} is {gap:.0f} m from the nearest pole; put it on a pole "
                                  f"(within {POLE_LEAD_MAX_M:.0f} m) or follow the roads.")
                anchors.append(near)
            geom, _len = router.find_support_path_points(a, b, anchors[0].geometry, anchors[1].geometry,
                                                         anchors[0].name, anchors[1].name)
            reason = str(router.last_support_route_diagnostic.get("reason") or "")
        if geom is None or geom.isEmpty():
            return None, (f"No pole line joins {a_code or 'the start'} and {b_code or 'the end'}"
                          + (f" ({reason})" if reason else "") + ". Add poles between them, or follow the roads.")
        return [ctx.to_wgs(p.x(), p.y()) for p in geom.asPolyline()], ""

    coords, problem = await run_in_threadpool(_run)
    if not coords or len(coords) < 2:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, problem or "No pole line joins the two ends.")
    return _answer(coords, a_lng, a_lat, b_lng, b_lat, a_code, b_code, how="pole")
