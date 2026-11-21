# ============================================================
# OPSYN PRICED BOQ — app/modules/design/boq_pricing.py
#
# Chunk 2.4 (DC-11, DC-21, DC-22, DC-24). Turns a design into priced
# product lines, on top of the engineering lines of boq_lines.py:
#
#   derived   each design device / cable -> the product it IS
#             (catalogue mappings, most specific rule wins). A cable whose
#             type has length classes is priced per run: the smallest class
#             that fits its actual route length plus the class minimum spare, or
#             the bulk product per metre beyond the largest class (DC-23);
#             without classes, a mapped cable product is counted in
#             engineering metres. Live assets the design reuses, changes or
#             retires and surveyed existing poles are never priced.
#   template  each template loaded into the design: linked to a feature
#             type -> every item x that feature's count in the design;
#             unlinked -> x 1. Items the user excluded (reasoned) are left out.
#   manual    reasoned additions (product, quantity).
#
# Each line: product, quantity (Decimal), unit rate and its date as the
# catalogue holds them now, exact total (half-up to 0.01). The amount is the
# sum of priced totals, no tax (DC-24). Named warnings say what is missing.
# The BOQ baseline (boq_baseline) copies all of this at submission; once the
# BOQ is decided it never changes, so a later rate change can't alter it.
# ============================================================

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalogue.rules import (
    LengthClass, Mapping, TemplateItem, classify_length, expand_template, resolve_mapping,
)
from app.modules.design import boq_lines
from app.modules.network.asset_types import ASSET_TYPES, CABLE_CATEGORIES

CENT = Decimal("0.01")
PRICED_GROUP = {"derived": "From the design", "template": "From templates", "manual": "Added by hand"}


@dataclass(frozen=True)
class Product:
    id: str
    code: str
    name: str
    unit: str
    rate: Decimal | None
    rate_date: Any
    active: bool


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    feature_kind: str | None
    feature_type: str | None
    active: bool
    items: tuple[TemplateItem, ...]


@dataclass(frozen=True)
class Adjustment:
    id: str
    kind: str                     # add | exclude
    product_id: str
    template_id: str | None
    quantity: Decimal | None
    reason: str


@dataclass
class Catalogue:
    products: dict[str, Product]
    mappings: list[Mapping]
    classes: list[LengthClass]
    templates: dict[str, Template]


@dataclass
class PricedLine:
    key: str
    origin: str                   # derived | template | manual
    product: Product
    rule: str
    quantity: Decimal = Decimal(0)
    template: Template | None = None
    note: str | None = None
    sources: list[boq_lines.Source] = field(default_factory=list)

    @property
    def rate(self) -> Decimal | None:
        return self.product.rate

    @property
    def total(self) -> Decimal | None:
        return None if self.product.rate is None else (self.quantity * self.product.rate).quantize(CENT, ROUND_HALF_UP)

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "origin": self.origin, "group": PRICED_GROUP[self.origin], "rule": self.rule,
                "product_id": self.product.id, "code": self.product.code, "item": self.product.name,
                "unit": self.product.unit, "quantity": _plain(self.quantity),
                "rate": None if self.rate is None else str(self.rate),
                "rate_date": self.product.rate_date.isoformat() if hasattr(self.product.rate_date, "isoformat")
                else self.product.rate_date,
                "total": None if self.total is None else str(self.total),
                "template_id": self.template.id if self.template else None,
                "template": self.template.name if self.template else None, "note": self.note,
                "sources": len(self.sources),
                # the design features the line counts, for "show on the map" (capped: a line can count thousands)
                "feature_ids": [s.feature_id for s in self.sources[:500]]}


@dataclass
class Priced:
    lines: list[PricedLine]
    warnings: list[dict[str, Any]]

    @property
    def amount(self) -> Decimal:
        return sum((ln.total for ln in self.lines if ln.total is not None), Decimal(0))

    def as_dict(self, currency: str | None) -> dict[str, Any]:
        return {"lines": [ln.as_dict() for ln in self.lines], "amount": str(self.amount.quantize(CENT)),
                "currency": currency, "warnings": self.warnings,
                "unpriced_lines": sum(1 for ln in self.lines if ln.total is None)}


def _plain(d: Decimal) -> str:
    """An exact quantity without trailing zeros: 2.000 -> "2", 98.40 -> "98.4" (the value is unchanged)."""
    return format(d.normalize(), "f")


def _existing(attrs: Any) -> bool:
    return boq_lines._existing(attrs)


def price(rows: boq_lines.Rows, eng_lines: list[boq_lines.Line], cat: Catalogue, loaded: list[str],
          adjustments: list[Adjustment]) -> Priced:
    """Pure: the priced lines and the warnings for one set of feature rows."""
    lines: dict[str, PricedLine] = {}
    warnings: list[dict[str, Any]] = []
    unmapped: dict[tuple[str, str], int] = {}

    def line(key: str, origin: str, product: Product, rule: str, **kw: Any) -> PricedLine:
        if key not in lines:
            lines[key] = PricedLine(key=key, origin=origin, product=product, rule=rule, **kw)
        return lines[key]

    def product(pid: str) -> Product | None:
        return cat.products.get(str(pid))

    # Engineering length per cable = route + every allowance it carries (each applied once, boq_lines)
    allowance: dict[str, Decimal] = {}
    for ln in eng_lines:
        if ln.origin == "allowance":
            for s in ln.sources:
                allowance[s.feature_id] = allowance.get(s.feature_id, Decimal(0)) + s.quantity

    # ── derived ──────────────────────────────────────────────
    counts: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for a in rows.assets:
        if a["asset_type"] == "POLE" and _existing(a.get("attributes")):
            continue                                                   # already standing: never bought
        counts.setdefault(("asset", a["asset_type"]), []).append(a)
        attrs = a.get("attributes") if isinstance(a.get("attributes"), dict) else {}
        m = resolve_mapping("asset", a["asset_type"], None, attrs, cat.mappings)
        p = product(m.product_id) if m else None
        if p is None:
            unmapped[("asset", a["asset_type"])] = unmapped.get(("asset", a["asset_type"]), 0) + 1
            continue
        ln = line(f"price|derived|{p.id}", "derived", p, "mapping")
        ln.quantity += 1
        ln.sources.append(boq_lines.Source("asset", str(a["id"]), str(a["lineage_id"]) if a.get("lineage_id") else None, Decimal(1)))
    for c in rows.cables:
        cat_, fibres = c["cable_category"], c.get("fiber_count")
        counts.setdefault(("cable", cat_), []).append(c)
        src_lineage = str(c["lineage_id"]) if c.get("lineage_id") else None
        route = (Decimal(str(c["installed_length_m"])) if rows.installed and c.get("installed_length_m") is not None
                 else boq_lines.route_m(c))
        eng = route + allowance.get(str(c["id"]), Decimal(0))
        cls = classify_length(cat_, fibres, route, cat.classes)
        if cls.length_class is not None and product(cls.length_class.product_id) is not None:
            p = product(cls.length_class.product_id)
            expected_unit = "m" if cls.bulk else "each"
            if p.unit != expected_unit:
                warnings.append({"code": "INVALID_CABLE_UNIT", "feature_id": str(c["id"]),
                                 "message": f"{p.code} must use {'meters' if cls.bulk else 'pieces'}; this cable is not priced."})
                continue
            qty = route + (Decimal(0) if rows.installed else cls.length_class.min_spare_m) if cls.bulk else Decimal(1)
            if cls.bulk:
                warnings.append({"code": "CABLE_BULK_FALLBACK", "feature_id": str(c["id"]),
                                 "message": f"Cable run of {route} m uses bulk product {p.code}, priced per meter for {qty} m including minimum spare."})
            rule = "length_class:bulk" if cls.bulk else f"length_class:{cls.length_class.max_length_m}"
            ln = line(f"price|derived|{p.id}", "derived", p, rule)
            ln.quantity += qty
            ln.sources.append(boq_lines.Source("cable", str(c["id"]), src_lineage, qty))
            continue
        if cls.length_class is None and "no bulk product" in cls.reason:
            warnings.append({"code": "BEYOND_LENGTH_CLASSES", "feature_id": str(c["id"]),
                             "message": f"A {CABLE_CATEGORIES[cat_].label.lower()} cable run of {route} m plus minimum spare exceeds its "
                                        "largest length class and no bulk product is set."})
            continue
        m = resolve_mapping("cable", cat_, fibres, {}, cat.mappings)
        p = product(m.product_id) if m else None
        if p is None:
            unmapped[("cable", cat_)] = unmapped.get(("cable", cat_), 0) + 1
            continue
        ln = line(f"price|derived|{p.id}", "derived", p, "mapping:engineering_m")
        ln.quantity += eng
        ln.sources.append(boq_lines.Source("cable", str(c["id"]), src_lineage, eng))

    # ── templates ────────────────────────────────────────────
    excluded = {(a.template_id, a.product_id) for a in adjustments if a.kind == "exclude"}
    for tid in loaded:
        t = cat.templates.get(str(tid))
        if t is None:
            continue
        if not t.active:
            warnings.append({"code": "RETIRED_TEMPLATE", "template_id": t.id,
                             "message": f"Template {t.name} is retired but still loaded in this design."})
        features = counts.get((t.feature_kind, t.feature_type), []) if t.feature_kind else []
        n = len(features) if t.feature_kind else None
        for item, (pid, qty) in zip(t.items, expand_template(t.items, n)):
            if (t.id, pid) in excluded or qty == 0:
                continue
            p = product(pid)
            if p is None:
                continue
            ln = line(f"price|template|{t.id}|{pid}", "template", p,
                      f"template:{t.feature_type}" if t.feature_kind else "template:fixed", template=t)
            ln.quantity += qty
            for f in features:
                ln.sources.append(boq_lines.Source(t.feature_kind, str(f["id"]),
                                                   str(f["lineage_id"]) if f.get("lineage_id") else None, item.quantity))

    # ── manual ───────────────────────────────────────────────
    for a in adjustments:
        if a.kind != "add":
            continue
        p = product(a.product_id)
        if p is None:
            continue
        ln = line(f"price|manual|{a.id}", "manual", p, "manual", note=a.reason)
        ln.quantity += a.quantity or Decimal(0)

    # ── warnings ─────────────────────────────────────────────
    for (kind, ftype), n in sorted(unmapped.items()):
        label = (ASSET_TYPES[ftype].label if kind == "asset" else CABLE_CATEGORIES[ftype].label + " cable")
        warnings.append({"code": "UNMAPPED", "feature_kind": kind, "feature_type": ftype, "count": n,
                         "message": f"{n} {label}{'s' if n != 1 else ''} in the design {'have' if n != 1 else 'has'} "
                                    "no product mapping, so they aren't priced."})
    out = sorted(lines.values(), key=lambda ln: (list(PRICED_GROUP).index(ln.origin), ln.product.name, ln.key))
    for ln in out:
        if ln.product.rate is None:
            warnings.append({"code": "NO_RATE", "product_id": ln.product.id,
                             "message": f"{ln.product.code} has no rate in the catalogue, so its line has no total."})
        if not ln.product.active:
            warnings.append({"code": "RETIRED_PRODUCT", "product_id": ln.product.id,
                             "message": f"{ln.product.code} is retired in the catalogue but still priced here."})
        merged: dict[str, boq_lines.Source] = {}
        for s in ln.sources:
            if s.feature_id in merged:
                merged[s.feature_id].quantity += s.quantity
            else:
                merged[s.feature_id] = boq_lines.Source(s.kind, s.feature_id, s.lineage_id, s.quantity)
        ln.sources = sorted(merged.values(), key=lambda s: s.feature_id)
    seen: set[tuple] = set()
    uniq = []
    for w in warnings:
        k = (w["code"], w.get("product_id"), w.get("feature_type"), w.get("feature_id"), w.get("template_id"))
        if k not in seen:
            seen.add(k)
            uniq.append(w)
    return Priced(out, uniq)


# ── Loaders ──────────────────────────────────────────────────

async def load_catalogue(db: AsyncSession, tid: Any, template_ids: list[str],
                         adjustments: list[Adjustment]) -> Catalogue:
    p = {"t": tid}
    mappings = [Mapping(str(r.id), r.feature_kind, r.feature_type, str(r.product_id), r.fiber_count, r.attribute_match or {},
                        r.priority, n)
                for n, r in enumerate((await db.execute(text("""
                    SELECT id, feature_kind, feature_type, fiber_count, attribute_match, product_id, priority
                    FROM product_mappings WHERE tenant_id = :t ORDER BY created_at, id
                """), p)).all())]
    classes = [LengthClass(str(r.id), r.cable_category, str(r.product_id), r.max_length_m, r.fiber_count, r.min_spare_m)
               for r in (await db.execute(text("""
                   SELECT id, cable_category, fiber_count, max_length_m, min_spare_m, product_id
                   FROM cable_length_classes WHERE tenant_id = :t
               """), p)).all()]
    templates: dict[str, Template] = {}
    if template_ids:
        items: dict[str, list[TemplateItem]] = {}
        for r in (await db.execute(text("""
            SELECT template_id::text AS tpl, product_id::text AS pid, quantity FROM product_template_items
            WHERE tenant_id = :t AND template_id = ANY(CAST(:ids AS uuid[])) ORDER BY sort_order, id
        """), {**p, "ids": template_ids})).all():
            items.setdefault(r.tpl, []).append(TemplateItem(r.pid, r.quantity))
        for r in (await db.execute(text("""
            SELECT id::text AS id, name, feature_kind, feature_type, is_active FROM product_templates
            WHERE tenant_id = :t AND id = ANY(CAST(:ids AS uuid[]))
        """), {**p, "ids": template_ids})).all():
            templates[r.id] = Template(r.id, r.name, r.feature_kind, r.feature_type, r.is_active, tuple(items.get(r.id, [])))
    wanted = ({m.product_id for m in mappings} | {c.product_id for c in classes}
              | {i.product_id for t in templates.values() for i in t.items} | {a.product_id for a in adjustments})
    products = {r.id: Product(r.id, r.product_code, r.product_name, r.unit, r.standard_cost, r.rate_updated_at, r.is_active)
                for r in (await db.execute(text("""
                    SELECT id::text AS id, product_code, product_name, unit, standard_cost, rate_updated_at, is_active
                    FROM products WHERE tenant_id = :t AND id = ANY(CAST(:ids AS uuid[]))
                """), {**p, "ids": sorted(wanted)})).all()} if wanted else {}
    return Catalogue(products, mappings, classes, templates)


def _adjustment(r: Any) -> Adjustment:
    g = r.get if isinstance(r, dict) else (lambda k: getattr(r, k))
    q = g("quantity")
    return Adjustment(str(g("id")), g("kind"), str(g("product_id")), str(g("template_id")) if g("template_id") else None,
                      Decimal(str(q)) if q is not None else None, g("reason"))


async def design_inputs(db: AsyncSession, tid: Any, design_id: Any) -> tuple[list[str], list[Adjustment]]:
    """The working set's loaded templates and adjustments."""
    p = {"d": design_id, "t": tid}
    loaded = [r for r in (await db.execute(text(
        "SELECT template_id::text FROM design_boq_templates WHERE design_id = :d AND tenant_id = :t ORDER BY loaded_at, id"),
        p)).scalars()]
    adj = [_adjustment(dict(r._mapping)) for r in (await db.execute(text("""
        SELECT id, kind, product_id, template_id, quantity, reason FROM design_boq_adjustments
        WHERE design_id = :d AND tenant_id = :t ORDER BY created_at, id
    """), p)).all()]
    return loaded, adj


def snapshot_inputs(payload: dict[str, Any]) -> tuple[list[str], list[Adjustment]]:
    """A frozen version's loaded templates and adjustments (none in snapshots from before 0118)."""
    rows = sorted(payload.get("design_boq_templates") or [], key=lambda r: (str(r.get("loaded_at")), str(r["id"])))
    adj = sorted(payload.get("design_boq_adjustments") or [], key=lambda r: (str(r.get("created_at")), str(r["id"])))
    return [str(r["template_id"]) for r in rows], [_adjustment(r) for r in adj]


async def currency(db: AsyncSession, tid: Any) -> str:
    """The tenant's base currency (DC-11): tenants.settings.currency, else NGN like the payment records."""
    cur = (await db.execute(text("SELECT settings->>'currency' FROM tenants WHERE id = :t"), {"t": tid})).scalar_one_or_none()
    return (cur or "NGN").upper()[:3]


async def priced_working_set(db: AsyncSession, tid: Any, design_id: Any, *, installed: bool = False,
                             deployment_id: Any = None) -> dict[str, Any]:
    rows = await boq_lines.load_working_rows(db, tid, design_id, deployment_id)
    rows.installed = installed
    loaded, adj = await design_inputs(db, tid, design_id)
    cat = await load_catalogue(db, tid, loaded, adj)
    return price(rows, rows.lines(), cat, loaded, adj).as_dict(await currency(db, tid))
