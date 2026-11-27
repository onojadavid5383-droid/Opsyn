# 2. FTTx Designer web integration

**Plans:**
- `FTTx_Designer_Web_Integration_Plan.md` (2026-09-21, amended 2026-11-02: no QGIS at runtime; every generated
  document identifies OpSyn);
- `FTTx_Implementation_Gates.md` (gates 0–7, each with exit evidence and an owner review record);
- `FTTx_Design_Consistency_Fix_Prompt.md` and `FTTx_Stalled_Wing_Repair_Fix_Prompt.md`.

**No per-gate review records were found** (the gates file's template) in `docs/reports` or `docs/implementation`.
The status below comes from the code and tests, not from gate approvals. The gates file warns: "do not infer that a
file's presence means its gate is complete".

| Gate | Exit evidence asked | Status | Evidence |
|---|---|---|---|
| 0 Baseline and decisions | Snapshot, decision log, inventory | **Not assessable** | No gate-0 record; decisions appear in the restructuring plan-reconciliation (the optical engine, DC-13) |
| 1 Engine foundation, QGIS-free | Imports outside QGIS; adapter tests; no QGIS/PyQt references in shipped paths | **Done** | `engine/geometry_compat/` replaces `qgis.core` / `qgis.analysis`. The only "qgis" / "PyQt" strings in `app/` are docstrings describing what was replaced (`errors.py`, `geometry_compat/__init__.py`, `perf_logger.py`) |
| 2 Pipeline port with golden comparison | Per-module golden tests; final outputs compared with the source | **Partial** | Regression and consistency tests exist (`test_engine_dense_grid_regression.py`, `test_b2b_planning_consistency.py`, `test_pole_routing_consistency.py`, `test_validation_engine.py`). No source-to-port golden comparison report found. U1 (a shim `clone()`) is open |
| 3 Persistence, tenancy, run lifecycle | Cross-tenant denial on every route and task; cancellation; state transitions | **Done** | FTTx routes covered by the 6.1 tenant sweep; `cancellation.py`; `fttx_design_run.py`; auto-design tests |
| 4 Export provenance and document registry | Every artifact identifies OpSyn, hashed and registered; exporter inventory | **Missing, by decision** | No `core/provenance.py` or registry table. Declared outside the restructuring programme (DC-13) and never scheduled elsewhere |
| 5 Frontend upload, run, results | The four-step flow, validation, run monitor, downloads | **Done** | Folded into the project's Design tab (C.5); `/fttx-designer*` leads into the project; `design-runs.e2e.ts` |
| 6 QGIS-free DED report and maps | DED report and consistent map images without QGIS, with provenance | **Done, different route** | `ded_report.py` uses python-docx; maps with geopandas, contextily and matplotlib (not the plan's Leaflet print page and Playwright). A basemap fetch failure degrades to a map without basemap. **Provenance missing** (gate 4) |
| 7 Production readiness and scale | Dedicated queue; measured limits; target-scale run | **Done in 6.5, target not met** | `design_runs` queue and `celery-design`; measured runtime and memory. 100,000 homepasses isn't feasible (R1); runs over 15,000 refused |

## Fix prompts

| Prompt | Status | Evidence |
|---|---|---|
| Design consistency | **Done, tested** | `test_b2b_planning_consistency.py`, `test_pole_routing_consistency.py` (pole routing changed again on 2026-11-25 by another session; U43) |
| Stalled-wing repair | **Done, untested at scale** | The repair passes exist (`repair/wing_repair.py`). 6.5 shows they dominate run time (288 s of 429 s at 5k) and grow superlinearly (R1) |

## Findings

1. **FTTX-1 (high, carried as R1):** the engine's wing repair makes runs grow about with n³. The plan's target scale
   isn't reachable without algorithm work.
2. **FTTX-2 (medium): there is no document provenance (gate 4).** The amended plan requires every generated
   document to identify OpSyn and be verifiable against a registry. DED reports, BOQ PDFs and exports don't carry
   that. It's unscheduled since DC-13.
3. **FTTX-3 (low): no gate review records,** so the "owner approves each gate" control left no trail.
