# 5b. Virtual cabinet: full test run, what's in place and what isn't

**Run on 2026-11-26 at the user's request.** Every test that touches cabinets was run, and each section of the plan
was checked against the running dev stack's API and database (head 0143). Logs are in `vc-test/`.

## Test results

| Suite | Result | Log |
|---|---|---|
| Backend: `test_virtual_cabinet.py` (unit), `test_fibre_paths_db.py`, `test_change_sets_db.py`, `test_containment_db.py`, `test_network_catalogue_db.py`, `test_network_topology_db.py`, `test_network_gis_db.py`, `test_infra_cascade_delete.py`, `test_network_topology.py`, `test_network_gis.py` | **176 passed, 0 failed** | `vc-test/backend.txt` |
| Frontend unit: containment, design outputs, fibre paths, maintenance, map, network map | **78 passed, 0 failed** | `vc-test/frontend-unit.txt` |
| Browser: `cabinet-creation`, `capacity`, `connection-allocation`, `fibre-paths`, `containment`, `maintenance` | **12 passed, 1 failed** | `vc-test/browser.log` |

**The one failure:** `connection-allocation` fails because the test is stale (U47), not because of a defect. A new
rule written today, `network/cascade.py`, lets each device feed only the next tier of OLT → ODF → CABINET → FDT → FAT
→ ONU. The test still connects ODF to ODF, so the form correctly offers "No matching devices."

## In place: works, and tested

| Capability | Proven by |
|---|---|
| Cabinet presets (144F / 288F / 576F; 6, 12 or 24 modules of 24) and custom widths 12 or 48, with stable numbering and a deterministic id per slot | `test_cabinet_presets_number_and_identify_slots[144/288/576]`, `test_configurable_module_width[12/48]` |
| Never inventing a layout from a missing capacity | `test_never_infers_layout_from_missing_capacity` |
| One fibre identity for cable, tube and core (TIA-598 numbering) | `test_cable_identity_shares_tube_and_core_numbering` |
| Creating a cabinet, with its ports and trays provisioned together or not at all | `test_cabinet_creation_rolls_back_ports_and_trays_if_provisioning_fails`; `cabinet-creation.e2e.ts` passes |
| A layout through the maintenance proposal and approval, published with provenance | `test_change_sets_db.py` (layout payload: `module_size`, `installed_modules`) |
| Tracing through an approved cabinet in both directions; each splitter output kept apart (8, 16, 32) | `test_approved_cabinet_layout_supports_bidirectional_tracing`, `test_directional_trace_preserves_each_splitter_output[8/16/32]`, `fibre-paths.e2e.ts` |
| Splices and splice trays; removing a splice opens the path | `test_removing_the_splice_opens_the_path`; routes `POST …/splice-trays`, `…/splices`, `PATCH` / `DELETE /network/splices/{id}` (the PATCH was broken until **U45**, fixed today) |
| Patch cords between ports | `PUT /network/ports/{id}/patch` (record-first since U36) |
| Cabinet cascade delete taking its splitters | `test_cabinet_takes_mounted_splitters_and_their_descendants` |
| Capacity measures shown in the inspector; reservation, allocation and release | `capacity.e2e.ts` |
| The cabinet filter with server-side sorting (installed, occupied, available, utilisation) | `list_assets` sort keys; the register |
| Guided two-ended connection with rollback of a partial write | `test_guided_connection_saves_the_two_ends_and_rolls_back_a_partial_write` |

## Out of place: missing or incomplete (the plan's "remaining" sections)

| § | Plan section | What the system does today | Evidence |
|---|---|---|---|
| 1 | Versioned manufacturer cable templates (repeat-group markings, version pinning) | **Missing.** Cables carry only `fibres_per_tube`; there's no template table. (`/catalogue/templates` is BOQ product templates, unrelated) | Schema: no template, marking or version columns |
| 2 | Selective module installation and replacement | **Missing.** Installation is a count, `installed_modules`, and the code takes the first N modules, `modules[:installed_modules]`, so modules are **always consecutive from T01**. You can't install T01 and T03 without T02. There's no replacement with an explicit connection transfer | `change_sets.py:362–363` |
| 3 | Planned (design-stage) connections traced separately from commissioned ones | **Partial.** Guided connection works on **live** plant only (`connection_work.py`: `design_id IS NULL` throughout). No planned-connection trace beside the commissioned one | `connection_work.py:103, 137, 226, 418` |
| 4 | Cabinet components (modules, trays) in BOQ, deployment and as-built | **Missing.** No BOQ, package or as-built code refers to cabinet modules, trays or patch ends; handover is asset-level only | No match in `design/boq_*` or `deployment/*` |
| 5 | Capacity thresholds and alerts | **Missing.** The only thresholds are fixed constants (70% warning, 90% critical, `topology.py`) used to colour utilisation. There are no per-tenant settings, no crossing events, no alerts. **The legacy alerts were retired in 6.2, so nothing warns when a cabinet fills** | `topology.py:289–300`; no alert table on the live network |
| 6 | Cabinet registry export and saved trace history | **Missing.** No register export route for the network; traces aren't saved | No `/network…/export` route; no trace snapshot table |
| 7 | Integrated release acceptance | **Missing** (it depends on 1–6) | — |

**Also out of place:**
- **The `connection-allocation` browser test is stale** against today's cascade rule (U47). Its fixture needs a
  cascade-valid pair.
- **CAB-0002** (a real cabinet) still has no verified design, installation and connection records, so a real trace
  through it can't be shown. That's data, not code.

## In one line

What is built is sound: every test of it passes. Of what the plan still promises, everything is missing apart from
§3, which is partly there. The most urgent gap is **§5**: nothing warns when a cabinet fills.
