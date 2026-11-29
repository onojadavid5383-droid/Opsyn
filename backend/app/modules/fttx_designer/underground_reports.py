# ============================================================
# OPSYN — app/modules/fttx_designer/underground_reports.py
# Underground plan Phase 8 (§17, §18; test plan P8-E05 / P8-E07): the reports of a completed run, read from its
# stored results only (never recomputed), as (headers, rows) tables for JSON and CSV export.
#
#   validation           every finding: survey / design / optical issues, engine findings, the optical verdict
#   coverage             served + unserved = total customers, and the unserved homepasses with their reason
#   survey_verification  every assumption the design rests on, with its placemark: unverified or unknown chamber
#                        sizes, damaged chambers, links of assumed capacity or inferred connectivity, but only those
#                        the design uses (a chamber hosting a device, a link carrying a design cable)
#   costs / alternatives / boq   the stored ug_costs, ug_alternatives and ug_boq tables
# ============================================================
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

REPORT_KINDS = ("validation", "coverage", "survey_verification", "costs", "alternatives", "boq")

Table = Tuple[List[str], List[List[Any]]]


class ReportUnavailable(LookupError):
    """The run has no data for this report (an aerial run has no underground layers)."""


def _props(layers: Optional[Dict[str, Any]], key: str) -> Optional[List[dict]]:
    layer = (layers or {}).get(key)
    if layer is None:
        return None
    return [f.get("properties") or {} for f in layer.get("features") or []]


def _table(props: Optional[List[dict]], headers: List[str], key: str) -> Table:
    if props is None:
        raise ReportUnavailable(f"this run has no {key} layer")
    return headers, [[p.get(h) for h in headers] for p in props]


def validation_report(layers, optical_summary) -> Table:
    headers = ["Source", "Severity", "Code", "Message", "Longitude", "Latitude"]
    rows: List[List[Any]] = []
    for feature in ((layers or {}).get("ug_survey_issues") or {}).get("features") or []:
        p = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") if geometry.get("type") == "Point" else None
        lng, lat = coordinates[:2] if coordinates and len(coordinates) >= 2 else (None, None)
        rows.append(["underground", p.get("Severity"), p.get("Code"), p.get("Message"), lng, lat])
    for p in _props(layers, "validation_results") or []:
        rows.append(["engine", str(p.get("severity", "")).lower(), p.get("category"), p.get("message")])
    verdict = (optical_summary or {}).get("validation")
    if verdict:
        rows.append(["optical", "info", f"OPTICAL_{str(verdict.get('mode', '')).upper()}",
                     f"{verdict.get('reason')}; failed {verdict.get('failed_customers')}, "
                     f"invalid {verdict.get('invalid_customers')}, final-ready {verdict.get('final_ready')}"])
        for f in verdict.get("structure_findings") or []:
            rows.append(["optical", f.get("severity"), f.get("code"), f.get("message")])
    order = {"critical": 0, "error": 0, "warning": 1, "info": 2}
    rows.sort(key=lambda r: (order.get(str(r[1]).lower(), 3), str(r[2]), str(r[3])))
    return headers, [row + [None] * (len(headers) - len(row)) for row in rows]


def coverage_report(layers) -> Table:
    props = _props(layers, "ug_coverage")
    if not props:
        raise ReportUnavailable("this run has no ug_coverage layer")
    c = props[0]
    headers = ["Measure", "Value", "Detail"]
    rows = [["Total customers", c.get("Total_Customers"), ""],
            ["Served customers", c.get("Served"), ""],
            ["Unserved customers", c.get("Unserved"), c.get("Reasons") or ""]]
    for fid in str(c.get("Unserved_Homepasses") or "").split(","):
        if fid:
            rows.append(["Unserved homepass", fid, c.get("Reasons") or ""])
    return headers, rows


def survey_verification_report(layers) -> Table:
    """P8-E07: every UNKNOWN / SIZE=UNKNOWN / DAMAGED chamber and every inferred or assumed segment the design
    relies on, and nothing else."""
    chambers = _props(layers, "ug_handholes")
    if chambers is None:
        raise ReportUnavailable("this run has no underground chamber layer")
    chambers = chambers + (_props(layers, "ug_manholes") or [])
    headers = ["Placemark", "Kind", "Needs", "Detail"]
    rows: List[List[Any]] = []
    for p in chambers:
        if p.get("Status") != "existing" or not p.get("Hosted"):
            continue
        code = p.get("HH_ID") or p.get("MH_ID")
        remarks = str(p.get("Remarks") or "").split()
        size = p.get("Size_Class") or ""
        if not size or size == "UNKNOWN":
            rows.append([code, "chamber", "size verification", f"SIZE={size or 'not given'}; it hosts "
                                                                f"{p.get('Hosted')} device(s)"])
        if "DAMAGED" in remarks:
            rows.append([code, "chamber", "inspection or repair", "marked DAMAGED and used by the design"])
        if "UNKNOWN" in remarks:
            rows.append([code, "chamber", "verification", "marked UNKNOWN and used by the design"])
    for p in _props(layers, "ug_duct_routes") or []:
        if p.get("Status") != "existing" or not p.get("Design_Cables"):
            continue
        needs = []
        if p.get("Connectivity") == "inferred":
            needs.append("connectivity (inferred)")
        if p.get("Capacity_Status") in ("assumed", "unknown"):
            needs.append(f"capacity ({p.get('Capacity_Status')})")
        if needs:
            rows.append([p.get("Route_ID"), "segment", " and ".join(needs),
                         f"carries {p.get('Design_Cables')} design cable(s): {p.get('Cables')}"])
    rows.sort(key=lambda r: (str(r[0]), str(r[2])))
    return headers, rows


def build_report(kind: str, layers, optical_summary=None) -> Table:
    if kind == "validation":
        return validation_report(layers, optical_summary)
    if kind == "coverage":
        return coverage_report(layers)
    if kind == "survey_verification":
        return survey_verification_report(layers)
    if kind == "costs":
        return _table(_props(layers, "ug_costs"), ["Item", "Description", "Quantity", "Unit", "Rate", "Total",
                                                   "Currency", "Source"], "ug_costs")
    if kind == "alternatives":
        return _table(_props(layers, "ug_alternatives"), ["Rank", "Alternative", "Selected", "Profile", "Feasible",
                                                          "Violations", "Total", "Currency", "Cost_Basis",
                                                          "New_Duct_m", "Crossings", "Reused_Duct_m",
                                                          "New_Chambers", "Optical_Failed"], "ug_alternatives")
    if kind == "boq":
        return _table(_props(layers, "ug_boq"), ["Line_Key", "Section", "Item", "Status", "Quantity", "Unit",
                                                 "Basis", "Note"], "ug_boq")
    raise ValueError(kind)
