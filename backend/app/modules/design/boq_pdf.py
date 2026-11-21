# ============================================================
# OPSYN — app/modules/design/boq_pdf.py
# Chunk 2.7 (DC-25): a BOQ as a PDF, rendered from its FROZEN record only.
#
#   render(doc) -> bytes      pure: no database, no network, no clock
#
# What it carries: the tenant's name (and logo, when the tenant's brand logo is
# an embedded PNG/JPEG data: URI -- a remote URL is never fetched from the
# server, which would be a request-forgery risk), the BOQ number, master/child
# and parent, design + version, project, status and release, the priced lines
# and amount (no tax, DC-24), the engineering quantities, the approval trail,
# and the content fingerprint (project_boq.content_hash).
#
# Determinism: reportlab's invariant mode fixes the document id and dates, the
# input is the frozen baseline, and nothing reads the time -- so two downloads
# of one BOQ are byte-identical (the 2.7 acceptance criterion). A BOQ that is
# not approved is printed with "NOT APPROVED" on every page.
# ============================================================

from __future__ import annotations

import base64
import binascii
import io
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PAGE = landscape(A4)
STATUS_WORDS = {"approved": "Approved", "submitted": "In review", "rejected": "Sent back", "withdrawn": "Withdrawn",
                "draft": "Draft"}
_DATA_URI = re.compile(r"^data:image/(png|jpe?g);base64,([A-Za-z0-9+/=\s]+)$", re.I)


def logo_bytes(logo_url: str | None) -> bytes | None:
    """The tenant logo, only from an embedded data: URI (PNG/JPEG); anything else is ignored, never fetched."""
    m = _DATA_URI.match((logo_url or "").strip())
    if not m:
        return None
    try:
        raw = base64.b64decode(re.sub(r"\s", "", m.group(2)), validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff" else None


def _money(v: Any, currency: str | None = None) -> str:
    if v is None:
        return "No rate"
    try:
        n = f"{Decimal(str(v)):,.2f}"
    except InvalidOperation:
        return str(v)
    return f"{currency} {n}" if currency else n


def _qty(v: Any) -> str:
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return str(v)
    s = f"{d:,.3f}".rstrip("0").rstrip(".")
    return s or "0"


def _date(iso: str | None) -> str:
    return (iso or "")[:10] or "—"


def _esc(s: Any) -> str:
    return (str(s if s is not None else "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(doc: dict[str, Any]) -> bytes:
    """doc = {"tenant": {"name", "logo": bytes|None}, "baseline": project_boq baseline (boq_baseline.baseline),
    "design": {name, version_no, project_name}, "request": {submitted_by, submitted_at, steps[]},
    "chain": {"parent": {boq_number}|None}}"""
    base, design, req = doc["baseline"], doc.get("design") or {}, doc.get("request") or {}
    tenant = doc.get("tenant") or {}
    parent = ((doc.get("chain") or {}).get("parent") or {}).get("boq_number")
    approved = base.get("status") == "approved"
    cur = base.get("currency")

    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=8.5, leading=11)
    small = ParagraphStyle("small", parent=body, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#4B5563"))
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8, spaceAfter=4)
    right = ParagraphStyle("right", parent=body, alignment=TA_RIGHT)

    story: list[Any] = []
    # ── Header: tenant brand ───────────────────────────────────
    name_p = Paragraph(f"<b>{_esc(tenant.get('name') or '')}</b>", ParagraphStyle("t", parent=body, fontSize=12, leading=15))
    logo = tenant.get("logo")
    if logo:
        img = Image(io.BytesIO(logo))
        scale = min(40 * mm / img.imageWidth, 16 * mm / img.imageHeight)
        img.drawWidth, img.drawHeight = img.imageWidth * scale, img.imageHeight * scale
        head = Table([[img, name_p]], colWidths=[45 * mm, None])
    else:
        head = Table([[name_p]])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [head, Spacer(1, 4 * mm)]

    kind = "Master BOQ" if base.get("role") == "master" else (f"Child BOQ of {parent}" if base.get("role") == "child" else "BOQ")
    story.append(Paragraph(f"Bill of quantities {_esc(base.get('boq_number') or '')}", h1))
    status = STATUS_WORDS.get(base.get("status"), base.get("status") or "")
    if not approved:
        story.append(Paragraph(f"<font color='#B42318'><b>NOT APPROVED</b> — {status}. Not for procurement or release.</font>", body))

    facts = [
        ["Kind", kind, "Status", status + (f", released {_date(base.get('released_at'))}" if base.get("released_at") else "")],
        ["Project", design.get("project_name") or "—", "Design", f"{design.get('name') or '—'}"
         + (f", version {design['version_no']}" if design.get("version_no") is not None else "")],
        ["Revision", str(base.get("revision") or "—"), "Rules", base.get("rule_version") or "—"],
        ["Submitted", f"{_date(req.get('submitted_at'))} by {req.get('submitted_by') or '—'}", "Currency", cur or "—"],
    ]
    ft = Table([[Paragraph(_esc(c), small if i % 2 == 0 else body) for i, c in enumerate(r)] for r in facts],
               colWidths=[22 * mm, 100 * mm, 22 * mm, None])
    ft.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [Spacer(1, 2 * mm), ft]

    # ── Priced lines ───────────────────────────────────────────
    priced = [ln for ln in base.get("lines", []) if ln.get("kind") == "priced"]
    story.append(Paragraph("Priced products", h2))
    rows = [["Code", "Product", "Group", "Quantity", "Unit", "Rate", "Rate date", "Total"]]
    for ln in priced:
        rows.append([Paragraph(_esc(ln.get("code")), body), Paragraph(_esc(ln.get("item")), body), Paragraph(_esc(ln.get("group")), small),
                     Paragraph(_qty(ln.get("quantity")), right), _esc(ln.get("unit")), Paragraph(_money(ln.get("rate")), right),
                     _date(ln.get("rate_date")), Paragraph(_money(ln.get("total")), right)])
    rows.append(["", Paragraph("<b>Amount (no tax)</b>", body), "", "", "", "", "", Paragraph(f"<b>{_money(base.get('amount'), cur)}</b>", right)])
    pt = Table(rows, colWidths=[30 * mm, 78 * mm, 34 * mm, 24 * mm, 14 * mm, 28 * mm, 22 * mm, None], repeatRows=1)
    pt.setStyle(_grid())
    story.append(pt if priced else Paragraph("No priced lines.", body))

    # ── Engineering quantities ─────────────────────────────────
    eng = [ln for ln in base.get("lines", []) if ln.get("kind") == "engineering"]
    if eng:
        story.append(Paragraph("Engineering quantities", h2))
        erows = [["Item", "Group", "Quantity", "Unit", "Rule", "Bought"]]
        for ln in eng:
            erows.append([Paragraph(_esc(ln.get("item")), body), Paragraph(_esc(ln.get("group")), small),
                          Paragraph(_qty(ln.get("quantity")), right), _esc(ln.get("unit")),
                          Paragraph(_esc(ln.get("rule")), small), "yes" if ln.get("purchase") else "no"])
        et = Table(erows, colWidths=[90 * mm, 40 * mm, 28 * mm, 14 * mm, 70 * mm, None], repeatRows=1)
        et.setStyle(_grid())
        story.append(et)

    # ── Approval trail ─────────────────────────────────────────
    steps = req.get("steps") or []
    story.append(Paragraph("Approval trail", h2))
    if steps:
        trows = [["Step", "Decision", "By", "On", "Comment"]]
        for s in steps:
            trows.append([Paragraph(_esc(s.get("label") or s.get("key")), body), _esc((s.get("status") or "").capitalize()),
                          Paragraph(_esc(s.get("decided_by") or "—"), body), _date(s.get("decided_at")),
                          Paragraph(_esc(s.get("comment") or ""), small)])
        tt = Table(trows, colWidths=[50 * mm, 26 * mm, 50 * mm, 24 * mm, None], repeatRows=1)
        tt.setStyle(_grid())
        story.append(tt)
    else:
        story.append(Paragraph("No approval steps recorded.", body))

    # ── Fingerprint ────────────────────────────────────────────
    story += [Spacer(1, 4 * mm), KeepTogether([
        Paragraph("Content fingerprint (SHA-256 of the BOQ's lines, rules and prices)", small),
        Paragraph(f"<font name='Courier'>{_esc(base.get('content_hash') or '—')}</font>", body),
    ])]

    buf = io.BytesIO()
    footer = f"{tenant.get('name') or ''} · {base.get('boq_number') or ''}" + ("" if approved else " · NOT APPROVED")

    def on_page(canvas: Any, d: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B7280"))
        canvas.drawString(d.leftMargin, 8 * mm, footer)
        canvas.drawRightString(PAGE[0] - d.rightMargin, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    SimpleDocTemplate(buf, pagesize=PAGE, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                      title=f"BOQ {base.get('boq_number') or ''}", author=tenant.get("name") or "", creator="OpSyn",
                      invariant=1, pageCompression=0).build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buf.getvalue()


def _grid() -> TableStyle:
    return TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F3F4F6")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ])
