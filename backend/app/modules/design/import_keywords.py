# ============================================================
# OPSYN — app/modules/design/import_keywords.py
# Chunk C.7 (DC-32): each tenant's import keywords for structure layers.
#
# OpSyn is multi-tenant and organisations name new and existing structures their own way, so the keywords are not a
# fixed list: each tenant keeps one setting per layer (pole, handhole, manhole) and manages it from the frontend, like
# the product catalogue (permission catalogue.manage). A setting names the attribute to read, the keywords meaning
# NEW (to be built and bought) and EXISTING (already in the live network: reused, not bought), matched without regard
# to case, and the attribute holding an existing structure's asset code.
#
# Rules (DC-32): a keyword can't be in both lists; an existing structure must resolve to a live asset of that type in
# the tenant (else the import is rejected naming the row -- never a guess); a feature with no keyword is reported.
# No keywords for homepasses (user, 2026-11-18): homepasses don't move to the live map.
# ============================================================

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.design.inputs import LAYER_LABELS, KeywordRule, ParsedInputs
from app.modules.network.lifecycle import LIVE_STATES

LAYERS: dict[str, str] = {"pole": "POLE", "handhole": "HANDHOLE", "manhole": "MANHOLE"}   # layer -> live asset type
MAX_KEYWORDS = 50


def _bad(msg: str, code: int = status.HTTP_422_UNPROCESSABLE_ENTITY) -> HTTPException:
    return HTTPException(code, msg)


def _layer(layer: str) -> str:
    if layer not in LAYERS:
        raise _bad(f"Import keywords are set for {', '.join(LAYERS)} (not '{layer}')", status.HTTP_404_NOT_FOUND)
    return layer


def _out(r: Any) -> dict[str, Any]:
    return {"layer_key": r.layer_key, "label": LAYER_LABELS[r.layer_key], "attribute": r.attribute,
            "new_keywords": list(r.new_keywords), "existing_keywords": list(r.existing_keywords),
            "code_attribute": r.code_attribute, "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            "updated_by": r.updated_by_name}


SELECT = """
    SELECT k.layer_key, k.attribute, k.new_keywords, k.existing_keywords, k.code_attribute, k.updated_at,
           u.username AS updated_by_name
    FROM design_import_keywords k LEFT JOIN users u ON u.id = k.updated_by
    WHERE k.tenant_id = :t
"""


async def listing(db: AsyncSession, tid: Any) -> list[dict[str, Any]]:
    """Every structure layer, with the tenant's setting or none."""
    rows = {r.layer_key: _out(r) for r in (await db.execute(text(SELECT), {"t": tid})).all()}
    return [rows.get(k) or {"layer_key": k, "label": LAYER_LABELS[k], "attribute": None, "new_keywords": [],
                            "existing_keywords": [], "code_attribute": None, "updated_at": None, "updated_by": None}
            for k in LAYERS]


def _words(value: Any, what: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(w, str) for w in value):
        raise _bad(f"{what} must be a list of words")
    out: list[str] = []
    for w in value:
        w = w.strip()
        if not w:
            continue
        if len(w) > 80:
            raise _bad(f"'{w[:20]}…' is longer than 80 characters")
        if w.lower() not in (x.lower() for x in out):
            out.append(w)
    if len(out) > MAX_KEYWORDS:
        raise _bad(f"{what}: at most {MAX_KEYWORDS} keywords")
    return out


def _name(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _bad(f"Give the {what}")
    if len(value.strip()) > 80:
        raise _bad(f"The {what} is longer than 80 characters")
    return value.strip()


async def save(db: AsyncSession, tid: Any, caller: Any, layer: str, body: dict[str, Any]) -> dict[str, Any]:
    """Create or replace the tenant's setting for one layer."""
    layer = _layer(layer)
    attribute = _name(body.get("attribute"), "attribute that says new or existing")
    code_attribute = _name(body.get("code_attribute"), "attribute holding an existing structure's asset code")
    new = _words(body.get("new_keywords"), "New keywords")
    existing = _words(body.get("existing_keywords"), "Existing keywords")
    if not new and not existing:
        raise _bad("Give at least one keyword")
    both = sorted({w.lower() for w in new} & {w.lower() for w in existing})
    if both:
        raise _bad(f"A keyword can't mean both new and existing: {', '.join(both)}")
    await db.execute(text("""
        INSERT INTO design_import_keywords (tenant_id, layer_key, attribute, new_keywords, existing_keywords,
                                            code_attribute, updated_by, updated_at)
        VALUES (:t, :l, :a, :n, :e, :c, :by, clock_timestamp())
        ON CONFLICT (tenant_id, layer_key) DO UPDATE SET
            attribute = EXCLUDED.attribute, new_keywords = EXCLUDED.new_keywords,
            existing_keywords = EXCLUDED.existing_keywords, code_attribute = EXCLUDED.code_attribute,
            updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at
    """), {"t": tid, "l": layer, "a": attribute, "n": new, "e": existing, "c": code_attribute,
           "by": getattr(caller, "id", None)})
    r = (await db.execute(text(SELECT + " AND k.layer_key = :l"), {"t": tid, "l": layer})).one()
    return _out(r)


async def remove(db: AsyncSession, tid: Any, layer: str) -> bool:
    """Drop the tenant's setting for one layer: its imports are no longer classified."""
    layer = _layer(layer)
    n = (await db.execute(text("DELETE FROM design_import_keywords WHERE tenant_id = :t AND layer_key = :l"),
                          {"t": tid, "l": layer})).rowcount
    return bool(n)


async def rule_for(db: AsyncSession, tid: Any, layer: str) -> KeywordRule | None:
    """The tenant's rule for this input layer, or None (no setting, or not a structure layer)."""
    if layer not in LAYERS:
        return None
    r = (await db.execute(text(SELECT + " AND k.layer_key = :l"), {"t": tid, "l": layer})).first()
    if r is None:
        return None
    return KeywordRule(attribute=r.attribute, new=frozenset(w.lower() for w in r.new_keywords),
                       existing=frozenset(w.lower() for w in r.existing_keywords), code_attribute=r.code_attribute)


async def resolve_existing(db: AsyncSession, tid: Any, layer: str, parsed: ParsedInputs) -> None:
    """Every structure classified EXISTING must be a live asset of the layer's type in this tenant (else a row error)."""
    if not parsed.existing or layer not in LAYERS:
        return
    codes = sorted({c for _row, c in parsed.existing})
    found = {r.asset_code.lower() for r in (await db.execute(text("""
        SELECT asset_code FROM net_assets
        WHERE tenant_id = :t AND design_id IS NULL AND deleted_at IS NULL AND asset_type = :ty
          AND lifecycle_status = ANY(:live) AND lower(asset_code) = ANY(:codes)
    """), {"t": tid, "ty": LAYERS[layer], "live": list(LIVE_STATES), "codes": [c.lower() for c in codes]})).all()}
    noun = LAYER_LABELS[layer].lower()[:-1]
    for row, code in parsed.existing:
        if code.lower() not in found:
            parsed.errors.append({"row": row, "field": "asset code",
                                  "error": f"existing {noun} '{code}' is not a live {noun} in your network"})
