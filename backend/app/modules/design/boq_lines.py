# ============================================================
# OPSYN DESIGN BOQ LINES — app/modules/design/boq_lines.py
#
# The BOQ quantity rules, once (chunks 2.1, 2.2). One pure aggregator turns
# a set of feature rows into lines, each with the features it counts
# (lineage):
#
#   rows from the WORKING SET  (load_working_rows)  -> the BOQ drawer and
#                                                      the review payload
#   rows from a FROZEN VERSION (rows_from_snapshot) -> the revision-bound
#                                                      baseline (boq_baseline)
#
# so what reviewers see and what is recorded can't drift apart. Quantities
# are Decimal: counts are exact; cable metres are sums of the database's
# geodesic lengths (numeric(12,2)), never a float sum.
#
# Three cable lengths are kept apart (0116, review plan §7):
#   route        route_length_m: the designed route (design_geom once
#                released, else geom). The "route_length" BOQ line.
#   engineering  route + allowances. Each allowance is a line of its own
#                (origin "allowance"), applied once per cable end / cable:
#                  slack_per_end_m {TYPE: m}  each end of a non-drop cable at
#                                             a device of TYPE (FDT, FAT,
#                                             CLOSURE, ...)
#                  drop_service_loop_m       each drop cable (drops get no
#                                             end slack: the loop is theirs)
#                  aerial_sag_pct            % of an AERIAL cable's ROUTE
#                                             length (never of other
#                                             allowances)
#                The rules are the design's boq_allowances ({} = none: the
#                user's decision, 2026-11-06), snapshotted with each version.
#   installed    installed_length_m: the as-built geometry's length, once
#                captured. Reported (cable_lengths), never a BOQ quantity.
#
# RULE_VERSION names this rule set; a baseline stores it with the allowance
# values it used.
# ============================================================

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.network.asset_types import ASSET_TYPES, CABLE_CATEGORIES

RULE_VERSION = "boq-quantities/2"
RULES = {
    "count": "one per device in the design",
    "count:surveyed": "one per surveyed existing pole in the design (already standing, not bought)",
    "route_length": "sum of the cables' designed route length (route_length_m: geodesic metres from the geometry)",
    "installed_length": "as-built BOQ: sum of the cables' installed length (installed_length_m) where captured, else the route",
    "slack_per_end": "allowance: the set metres for each end of a non-drop cable at a device of the type",
    "drop_service_loop": "allowance: the set metres for each drop cable",
    "aerial_sag": "allowance: the set percentage of each aerial cable's route length",
    "reference": "one per live asset the design references (design_asset_refs); nothing is bought for it",
}
DEVICES, CABLE = "Devices", "Cable"
EXISTING_GROUP, RETIRE_GROUP = "Existing, not purchased", "To be retired"
REF_ITEM = {"REUSE": "reused from the network", "MODIFY": "existing, to be changed", "RETIRE": "existing, to be retired"}
GROUP_ORDER = {DEVICES: 0, CABLE: 1, EXISTING_GROUP: 2, RETIRE_GROUP: 3}
ZERO = Decimal(0)
CENT = Decimal("0.01")
MAX_SLACK_M, MAX_SAG_PCT = Decimal(1000), Decimal(100)


# ── Allowance rules ──────────────────────────────────────────

@dataclass(frozen=True)
class Allowances:
    slack_per_end_m: dict[str, Decimal] = field(default_factory=dict)
    drop_service_loop_m: Decimal = ZERO
    aerial_sag_pct: Decimal = ZERO

    def as_json(self) -> dict[str, Any]:
        """Canonical form (only what is set), as stored on designs and baselines."""
        out: dict[str, Any] = {}
        slack = {t: str(v) for t, v in sorted(self.slack_per_end_m.items()) if v}
        if slack:
            out["slack_per_end_m"] = slack
        if self.drop_service_loop_m:
            out["drop_service_loop_m"] = str(self.drop_service_loop_m)
        if self.aerial_sag_pct:
            out["aerial_sag_pct"] = str(self.aerial_sag_pct)
        return out


class AllowanceError(ValueError):
    pass


def _amount(v: Any, what: str, limit: Decimal) -> Decimal:
    if isinstance(v, bool):
        raise AllowanceError(f"{what} must be a number")
    try:
        d = Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise AllowanceError(f"{what} must be a number") from None
    if not d.is_finite() or d < 0 or d > limit:
        raise AllowanceError(f"{what} must be between 0 and {limit}")
    return d.quantize(CENT, ROUND_HALF_UP)


def parse_allowances(raw: Any) -> Allowances:
    """Validate a design's boq_allowances ({} or missing = none). AllowanceError on anything else."""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise AllowanceError("Allowances must be an object")
    unknown = sorted(set(raw) - {"slack_per_end_m", "drop_service_loop_m", "aerial_sag_pct"})
    if unknown:
        raise AllowanceError(f"Unknown allowances: {', '.join(unknown)}")
    slack_raw = raw.get("slack_per_end_m") or {}
    if not isinstance(slack_raw, dict):
        raise AllowanceError("slack_per_end_m must map a device type to metres")
    slack = {}
    for t, v in slack_raw.items():
        if t not in ASSET_TYPES:
            raise AllowanceError(f"slack_per_end_m: unknown device type '{t}'")
        slack[t] = _amount(v, f"Slack at {t}", MAX_SLACK_M)
    return Allowances(slack_per_end_m=slack,
                      drop_service_loop_m=_amount(raw.get("drop_service_loop_m", 0), "The drop service loop", MAX_SLACK_M),
                      aerial_sag_pct=_amount(raw.get("aerial_sag_pct", 0), "Aerial sag", MAX_SAG_PCT))


# ── Lines ────────────────────────────────────────────────────

@dataclass
class Source:
    kind: str                       # asset | cable | live_asset
    feature_id: str
    lineage_id: str | None
    quantity: Decimal


@dataclass
class Line:
    key: str                        # deterministic: the same features under the same rules give the same key
    group: str
    item: str
    code: str
    unit: str                       # each | m
    purchase: bool
    rule: str
    origin: str = "derived"
    quantity: Decimal = ZERO
    pieces: int | None = None
    fiber_count: int | None = None
    sources: list[Source] = field(default_factory=list)

    def add(self, src: Source) -> None:
        self.sources.append(src)
        self.quantity += src.quantity

    def as_quantity(self) -> dict[str, Any]:
        """The shape the drawer, the review payload and recalc deltas have always used (+ origin and rule)."""
        out: dict[str, Any] = {"group": self.group, "item": self.item, "code": self.code, "unit": self.unit,
                               "purchase": self.purchase}
        if self.unit == "m":
            out["quantity"] = float(self.quantity.quantize(Decimal("0.1"), ROUND_HALF_UP))
            out["pieces"] = self.pieces
            out["fiber_count"] = self.fiber_count
        else:
            out["quantity"] = int(self.quantity)
        if self.origin != "derived":
            out["origin"], out["rule"] = self.origin, self.rule
        return out


def _dec(v: Any) -> Decimal:
    return Decimal(str(v)) if v is not None else ZERO


def _existing(attrs: Any) -> bool:
    if isinstance(attrs, str):
        attrs = json.loads(attrs or "{}")
    v = (attrs or {}).get("existing")
    return v is True or str(v).lower() == "true"


def route_m(c: dict[str, Any]) -> Decimal:
    """The designed route length; snapshots from before 0116 only have length_m (then still the route)."""
    return _dec(c["route_length_m"] if c.get("route_length_m") is not None else c.get("length_m"))


def _num(v: Decimal) -> str:
    return format(v.normalize(), "f")


def _cable_item(cat: str, fibres: Any) -> str:
    return f"{CABLE_CATEGORIES[cat].label} cable" + (f", {fibres} fibres" if fibres else "")


def aggregate(assets: Iterable[dict[str, Any]], cables: Iterable[dict[str, Any]], refs: Iterable[dict[str, Any]],
              allowances: Allowances | None = None, end_types: dict[str, str] | None = None,
              installed: bool = False) -> list[Line]:
    """Pure: feature rows -> BOQ lines with lineage. Rows need: assets {id, lineage_id, asset_type, attributes};
    cables {id, lineage_id, cable_category, fiber_count, route_length_m|length_m, installation_type,
    source_asset_id, dest_asset_id}; refs {asset_id, lineage_id, asset_type, change_kind}. end_types maps a cable
    end's asset id to its type (design and live assets) for slack per end."""
    allow = allowances or Allowances()
    assets = list(assets)
    types = {str(a["id"]): a["asset_type"] for a in assets} | (end_types or {})
    lines: dict[str, Line] = {}

    def line(key: str, **kw: Any) -> Line:
        if key not in lines:
            lines[key] = Line(key=key, **kw)
        return lines[key]

    def src(kind: str, row: dict[str, Any], id_key: str, q: Decimal) -> Source:
        return Source(kind, str(row[id_key]), str(row["lineage_id"]) if row.get("lineage_id") else None, q)

    for a in assets:
        t = a["asset_type"]
        if t == "POLE" and _existing(a.get("attributes")):
            ln = line(f"asset|{t}|surveyed", group=EXISTING_GROUP, item=f"{ASSET_TYPES[t].label} (surveyed, already standing)",
                      code=t, unit="each", purchase=False, rule="count:surveyed")
        else:
            ln = line(f"asset|{t}", group=DEVICES, item=ASSET_TYPES[t].label + (" (new)" if t == "POLE" else ""),
                      code=t, unit="each", purchase=True, rule="count")
        ln.add(src("asset", a, "id", Decimal(1)))

    for c in cables:
        cat, fibres = c["cable_category"], c.get("fiber_count")
        fk = fibres if fibres is not None else ""
        item = _cable_item(cat, fibres)
        # an as-built BOQ (chunk 3.5) counts what was installed: the as-built length where captured, else the route
        built = installed and c.get("installed_length_m") is not None
        route = _dec(c["installed_length_m"]) if built else route_m(c)
        ln = line(f"cable|{cat}|{fk}", group=CABLE, item=item, code=cat, unit="m", purchase=True,
                  rule="installed_length" if installed else "route_length", fiber_count=fibres)
        ln.add(src("cable", c, "id", route))
        ln.pieces = (ln.pieces or 0) + 1

        if installed:
            continue  # actual installed quantity already includes slack, loops and sag

        # Allowances: each its own line, each applied once (per end / per cable), never on another allowance
        if cat == "DROP":
            if allow.drop_service_loop_m:
                a_ln = line(f"allow|drop_service_loop|{cat}|{fk}", group=CABLE, code=cat, unit="m", purchase=True,
                            origin="allowance", rule="drop_service_loop", fiber_count=fibres,
                            item=f"{item}: service loop ({_num(allow.drop_service_loop_m)} m per drop)")
                a_ln.add(src("cable", c, "id", allow.drop_service_loop_m))
        else:
            for end in (c.get("source_asset_id"), c.get("dest_asset_id")):
                t = types.get(str(end)) if end else None
                m = allow.slack_per_end_m.get(t) if t else None
                if m:
                    a_ln = line(f"allow|slack_per_end:{t}|{cat}|{fk}", group=CABLE, code=cat, unit="m", purchase=True,
                                origin="allowance", rule=f"slack_per_end:{t}", fiber_count=fibres,
                                item=f"{item}: slack at {ASSET_TYPES[t].label} ends ({_num(m)} m per end)")
                    a_ln.add(src("cable", c, "id", m))
        if allow.aerial_sag_pct and (c.get("installation_type") or "").upper() == "AERIAL":
            sag = (route * allow.aerial_sag_pct / 100).quantize(CENT, ROUND_HALF_UP)
            a_ln = line(f"allow|aerial_sag|{cat}|{fk}", group=CABLE, code=cat, unit="m", purchase=True,
                        origin="allowance", rule="aerial_sag", fiber_count=fibres,
                        item=f"{item}: aerial sag ({_num(allow.aerial_sag_pct)} % of route)")
            a_ln.add(src("cable", c, "id", sag))

    for r in refs:
        kind, t = r.get("change_kind") or "REUSE", r["asset_type"]
        ln = line(f"ref|{kind}|{t}", group=RETIRE_GROUP if kind == "RETIRE" else EXISTING_GROUP,
                  item=f"{ASSET_TYPES[t].label} ({REF_ITEM[kind]})", code=t, unit="each", purchase=False, rule="reference")
        ln.add(src("live_asset", r, "asset_id", Decimal(1)))

    out = sorted(lines.values(), key=lambda x: (GROUP_ORDER[x.group], x.item, x.key))
    for ln in out:
        # one source per feature and line: an allowance applied at both ends sums into one contribution
        merged: dict[str, Source] = {}
        for s in ln.sources:
            if s.feature_id in merged:
                merged[s.feature_id].quantity += s.quantity
            else:
                merged[s.feature_id] = Source(s.kind, s.feature_id, s.lineage_id, s.quantity)
        ln.sources = sorted(merged.values(), key=lambda s: s.feature_id)
    return out


def cable_lengths(cables: Iterable[dict[str, Any]], lines: list[Line]) -> list[dict[str, Any]]:
    """Per cable category and fibre count: route, allowances, engineering requirement (route + allowances) and the
    installed length of the cables captured as built so far. Strings: exact Decimals."""
    out: dict[tuple, dict[str, Any]] = {}
    for c in cables:
        k = (c["cable_category"], c.get("fiber_count"))
        e = out.setdefault(k, {"code": k[0], "fiber_count": k[1], "route_m": ZERO, "allowance_m": ZERO,
                               "installed_m": ZERO, "pieces": 0, "installed_pieces": 0})
        e["route_m"] += route_m(c)
        e["pieces"] += 1
        if c.get("installed_length_m") is not None:
            e["installed_m"] += _dec(c["installed_length_m"])
            e["installed_pieces"] += 1
    for ln in lines:
        if ln.origin == "allowance" and (ln.code, ln.fiber_count) in out:
            out[(ln.code, ln.fiber_count)]["allowance_m"] += ln.quantity
    rows = []
    for e in sorted(out.values(), key=lambda e: (e["code"], e["fiber_count"] or 0)):
        rows.append({**e, "engineering_m": str(e["route_m"] + e["allowance_m"]), "route_m": str(e["route_m"]),
                     "allowance_m": str(e["allowance_m"]),
                     "installed_m": str(e["installed_m"]) if e["installed_pieces"] else None})
    return rows


def content_hash(lines: list[Line]) -> str:
    """sha256 of the canonical lines and their sources: equal hashes = the same baseline."""
    canon = [[ln.key, ln.group, ln.item, ln.code, ln.unit, ln.purchase, ln.rule, ln.origin, str(ln.quantity),
              ln.pieces, ln.fiber_count, [[s.kind, s.feature_id, s.lineage_id, str(s.quantity)] for s in ln.sources]]
             for ln in lines]
    return hashlib.sha256(json.dumps(canon, separators=(",", ":")).encode()).hexdigest()


# ── Loaders ──────────────────────────────────────────────────

@dataclass
class Rows:
    assets: list[dict[str, Any]]
    cables: list[dict[str, Any]]
    refs: list[dict[str, Any]]
    allowances: Allowances
    end_types: dict[str, str]
    installed: bool = False          # chunk 3.5: the as-built BOQ counts installed cable lengths

    def lines(self) -> list[Line]:
        return aggregate(self.assets, self.cables, self.refs, self.allowances, self.end_types, self.installed)


async def _ref_rows(db: AsyncSession, refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reference rows + the referenced live asset's type and lineage."""
    if not refs:
        return []
    got = {r.id: r for r in (await db.execute(text(
        "SELECT id::text AS id, asset_type, lineage_id::text AS lineage_id FROM net_assets WHERE id = ANY(CAST(:ids AS uuid[]))"),
        {"ids": [str(r["asset_id"]) for r in refs]})).all()}
    out = []
    for r in refs:
        a = got.get(str(r["asset_id"]))
        if a is not None:                  # a hard-deleted live asset can't be referenced (FK RESTRICT); kept defensive
            out.append({"asset_id": str(r["asset_id"]), "change_kind": r.get("change_kind") or "REUSE",
                        "asset_type": a.asset_type, "lineage_id": a.lineage_id})
    return out


async def _end_types(db: AsyncSession, assets: list[dict[str, Any]], cables: list[dict[str, Any]]) -> dict[str, str]:
    """Types of cable ends that aren't design rows (live assets a design cable ends at)."""
    known = {str(a["id"]) for a in assets}
    ids = sorted({str(e) for c in cables for e in (c.get("source_asset_id"), c.get("dest_asset_id")) if e} - known)
    if not ids:
        return {}
    return {r.id: r.asset_type for r in (await db.execute(text(
        "SELECT id::text AS id, asset_type FROM net_assets WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids})).all()}


async def load_working_rows(db: AsyncSession, tid: Any, design_id: Any, deployment_id: Any = None) -> Rows:
    """The design's working set, only the columns the rules read (cheap enough for every edit). With `deployment_id`
    (chunk 4.4) only the items released in that construction package."""
    p = {"d": design_id, "tid": tid, "dep": deployment_id}
    assets = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT id::text AS id, lineage_id::text AS lineage_id, asset_type, attributes FROM net_assets
        WHERE design_id = :d AND tenant_id = :tid AND deleted_at IS NULL
          AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep)
    """), p)).all()]
    cables = [dict(r._mapping) for r in (await db.execute(text("""
        SELECT id::text AS id, lineage_id::text AS lineage_id, cable_category, fiber_count, length_m, route_length_m,
               installed_length_m, installation_type, source_asset_id::text AS source_asset_id,
               dest_asset_id::text AS dest_asset_id
        FROM net_cables WHERE design_id = :d AND tenant_id = :tid AND deleted_at IS NULL
          AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep)
    """), p)).all()]
    refs = [dict(r._mapping) for r in (await db.execute(text(
        "SELECT asset_id::text AS asset_id, change_kind FROM design_asset_refs WHERE design_id = :d AND tenant_id = :tid "
        "AND (CAST(:dep AS uuid) IS NULL OR deployment_id = :dep)"), p)).all()]
    raw = (await db.execute(text("SELECT boq_allowances FROM designs WHERE id = :d"), {"d": design_id})).scalar_one_or_none()
    return Rows(assets, cables, await _ref_rows(db, refs), parse_allowances(raw), await _end_types(db, assets, cables))


async def rows_from_snapshot(db: AsyncSession, payload: dict[str, Any]) -> Rows:
    """A frozen version's rows (versions.take) and the allowance rules it was frozen with (none before 0116)."""
    assets = [a for a in payload.get("assets") or [] if not a.get("deleted_at")]
    cables = [c for c in payload.get("cables") or [] if not c.get("deleted_at")]
    return Rows(assets, cables, await _ref_rows(db, payload.get("design_asset_refs") or []),
                parse_allowances(payload.get("boq_allowances")), await _end_types(db, assets, cables))
