# 5. Virtual cabinet

**Plan:** `docs/plans/VIRTUAL_CABINET_IMPLEMENTATION.md`. Its opening list (1–5) is the delivered integration; then
the "Remaining implementation plan" has seven sections, each with an end-to-end behavioural test.

**Workstream report:** `docs/reports/infrastructure-implementation/virtual-cabinet.md`. Its own verdict: "Partially
implemented against the master prompt".

**Session:** offline. Code is in main; migrations 0136, 0137 and 0139.

## Delivered (plan items 1–5)

| Item | Status | Evidence |
|---|---|---|
| Live cabinet module layout with deterministic slot ids; only installed modules as ports | **Done** | 0136; `network/cabinet_layout.py`; `tests/unit/test_virtual_cabinet.py` (4 tests); `test_fibre_paths_db.py::test_approved_cabinet_layout_supports_bidirectional_tracing` |
| Layout through the maintenance proposal and publication flow | **Done** | Change sets (5.5) carry layouts; published with provenance |
| One module at a time in the inspector, explicit empty states | **Done** | The inspector's virtual cabinet views (`AssetInspector.tsx`, `CapacitySections`) |
| Fibre identity (TIA-598), patch cords, splice trays, directional traces | **Done** | 0137; `fibre_paths.py`; trace tests. **U45 found and fixed in splice editing** |
| Cabinet filter with inventory measures and server-side sorting | **Done** | `NetworkRegister.tsx`; `list_assets` sort keys `installed` / `occupied` / `available` / `utilization` |

## Remaining (plan sections 1–7): none done

| § | Section | Status | What's missing |
|---|---|---|---|
| 1 | Versioned manufacturer templates | **Missing** | No template tables; no repeat-group marking; cables can't pin a template version |
| 2 | Selective module installation and replacement | **Missing** | The installation form records **consecutive** modules from T01 only (workstream report). No selective install, no replacement with explicit connection transfer |
| 3 | Guided connection planning and directional tracing | **Partial** | Guided two-ended connection exists (`connection_work.py`, 0139, see section 6). No *planned* (design-stage) connections traced separately from commissioned ones |
| 4 | Component BOQ, deployment and as-built handover | **Missing** | Modules and trays aren't BOQ lines or as-built items. Handover is asset-level only |
| 5 | Capacity thresholds and alerts | **Missing** | No threshold settings, no crossing events or alerts. The legacy capacity alerts were retired in 6.2 with this section named as their successor |
| 6 | Registry export and persisted trace history | **Missing** | No cabinet registry export; traces aren't saved as snapshots |
| 7 | Integrated release acceptance | **Missing** | Its scenario depends on 1–6 |

## Findings

1. **VC-1 (high): the cabinet plan is half built.** Its own report says so. Section 5, capacity alerts, matters most
   operationally: since 6.2 retired the legacy alerts, **nothing warns when a cabinet fills up.**
2. **VC-2 (medium):** CAB-0002 has no verified design, installation and connection records (workstream report), so
   a real trace through it isn't possible yet. That's a data gap, not code.
3. **VC-3 (low):** sections 1–7 each need their own chunk with the plan's end-to-end test. They are scheduled after
   this audit, in order 5 → 2 → 3 → 4 → 6 → 1 → 7. Alerts come first because nothing replaces the retired ones.
